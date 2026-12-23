"""Paper-forward AVAX dip book on the Scout watch-list path.

Rule (AVAXUSD, 1m):
  * 15-minute window: close <= close 15 minutes earlier * 0.975 (2.5% drop).
  * Track the lowest 1m close after the drop.  Turn up when a close is at or
    above the low * 1.00625 (0.625% pullback from the low).
  * Push/enter at the open of the next 1m bar (the next open is the push price).
  * Goal +12%, stop -2%, hold cap 90 minutes (scan bars 1..90 after entry;
    stop first on a same-minute tie; timeout at the close of the 90th bar).
  * One position, cushion slot: full $1,000 slot while balance > $990;
    half $500 slot at $990 or below (floor is $970).
  * Cost 0.08% round trip, charged once on exit.

Paper only: sent:false, phone_push:false, no live config/order change.

Red flags (from the forecast sheet):
  * 3 losing trades in a row -> pause.
  * $50 drop from peak equity (marked or realised) -> pause.
  * More than 8 entries in a seven-day window (a 9th entry) -> pause.
A pause writes a note, stops new pushes/entries, and is not auto-cleared.

Usage:
  python watch_list_avax_dip_forward.py --once
  python watch_list_avax_dip_forward.py --loop --interval 15
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("PAPER_FORWARD_DB")
               or r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
LOG_PATH = HERE / "logs" / "watch_list_avax_dip_forward.log"
PID_PATH = HERE / "avax_dip_watch_list.pid"
PASS_RULE_PATH = HERE / "watch_list_avax_dip_forward_pass_rule_2026_12_23_g12_cushion.md"

BOOK_KEY = "watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion"
COIN = "AVAXUSD"
PAIR = "AVAX/USD"
MODEL_ID = BOOK_KEY + "_paper"
LOOP_S = 15.0

STAKE = 1000.0
FULL_SLOT_USD = 1000.0
HALF_SLOT_USD = 500.0
CUSHION_LINE_USD = 990.0
STOP_FRAC = 0.02
GOAL_FRAC = 0.12
HOLD_MIN = 90
W_MIN = 15
X_FRAC = 0.025
PF_FRAC = 0.25
P_FRAC = X_FRAC * PF_FRAC  # 0.00625
FEE_RT_PCT = 0.08
FEE_RT_FRAC = FEE_RT_PCT / 100.0

LOSS_STREAK_LIMIT = 3
DRAWDOWN_LIMIT_USD = 50.0
WEEK_TRADE_LIMIT = 8
WEEK_SECONDS = 7 * 86400

SLOT_RULE_TEXT = (
    "cushion slot: full $1,000 slot while balance > $990; half $500 slot at "
    "$990 or below"
)
EXPECTED = {
    "trades_per_week": 1.03,
    "win_rate_pct": 69.7,
    "avg_win_usd": 16.29,
    "avg_loss_usd": -10.66,
    "median_days_to_12pct": 56.25,
    "start_balance": 1000.0,
    "source": (
        "Rule tests 2026-12-23 on 263 start days: goal 12% 170/263 passes, "
        "median 55.75 days, mean net $119.52, 6 floor touches (goal 5%: 170/263, "
        "median 75.26 days, mean net $118.00); $990 cushion 171/263 passes, "
        "median 56.25 days, mean net $120.01, 5 floor touches. Trade rate, "
        "win rate and average win/loss stay from the old forecast sheet."
    ),
    "rule_tests_2026_12_23": {
        "starts": 263,
        "goal_5_old": {"passes": 170, "median_days": 75.26,
                       "mean_net_usd": 118.0, "floor_touches": 6},
        "goal_12_full_slot": {"passes": 170, "median_days": 55.75,
                              "mean_net_usd": 119.52, "floor_touches": 6},
        "goal_12_cushion": {"passes": 171, "median_days": 56.25,
                            "mean_net_usd": 120.01, "floor_touches": 5},
    },
}
RULE_TEXT = (
    "AVAXUSD 1m: 15m drop 2.5% (close <= close 15m ago * 0.975), track lowest "
    "1m close, turn up at low * 1.00625, push/entry at next 1m open at the push "
    "price; goal 12%, stop 2%, hold 90m, one position, cushion slot: full "
    "$1,000 slot while balance > $990, half $500 slot at $990 or below; 0.08% "
    "round trip cost."
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ts_iso(ts) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def log(msg: str) -> None:
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{now_iso()} {msg}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def paths_for():
    return {
        "state": HERE / f"paper_forward_{BOOK_KEY}_state.json",
        "events": HERE / f"paper_forward_{BOOK_KEY}_events.jsonl",
        "tally": HERE / f"paper_forward_{BOOK_KEY}_tally.json",
        "pause_note": HERE / f"paper_forward_{BOOK_KEY}_PAUSE_NOTE.md",
        "hb": HERE / "logs" / f"paper_forward_{BOOK_KEY}.hb",
        "log": LOG_PATH,
    }


def write_json(path: Path, doc) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def log_event(row: dict) -> None:
    p = paths_for()
    row = dict(row)
    row.setdefault("at", now_iso())
    row.setdefault("book", BOOK_KEY)
    row.setdefault("coin", COIN)
    row.setdefault("pair", PAIR)
    row.setdefault("model_id", MODEL_ID)
    row["paper_only"] = True
    row["sent"] = False
    row["phone_push"] = False
    row["live_config_changed"] = False
    with p["events"].open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")


def pid_alive(pid: int) -> bool:
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"],
            capture_output=True, text=True, timeout=8
        ).stdout.lower()
        return str(int(pid)) in out and "python" in out
    except Exception:
        return False


def ensure_pass_rule_doc() -> None:
    if PASS_RULE_PATH.exists():
        # Keep the book-specific rule written before the first trade; only
        # rewrite when missing.
        return
    lines = [
        "# AVAX dip paper-forward pass rule (watch-list path, goal 12 + cushion)",
        "",
        f"Written: {now_iso()}. Paper only; sent:false; phone_push:false; no live config change.",
        "",
        "## Previous books kept as records (not deleted, not run)",
        "",
        "- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90` (goal 5%, hold 90m, 0 trades).",
        "- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60` (goal 5%, hold 60m, 0 trades).",
        "",
        f"- Book key: `{BOOK_KEY}`",
        f"- Tally file: `paper_forward_{BOOK_KEY}_tally.json`",
        f"- State file: `paper_forward_{BOOK_KEY}_state.json`",
        f"- Events file: `paper_forward_{BOOK_KEY}_events.jsonl`",
        f"- Pause note: `paper_forward_{BOOK_KEY}_PAUSE_NOTE.md`",
        "",
        "## Rule (from the forecast sheet)",
        "",
        f"- Pair: {PAIR} ({COIN}) on Kraken 1m bars.  One position only.",
        "- Entry: close <= close 15 minutes ago * 0.975 (2.5% drop). Track the lowest 1m close; "
        "turn up when a close >= low * 1.00625 (0.625% pullback). Push/entry at the open of the "
        "next 1m bar; that next open is the push price.",
        "- Exit: goal +12% (+ entry * 1.12), stop -2% (entry * 0.98), hold 90 minutes "
        "(scan bars 1..90 after entry; stop first on a same-minute tie; timeout at the close "
        "of the 90th bar).",
        "- Size: one position, cushion slot: full $1,000 slot while balance > $990; "
        "half $500 slot at $990 or below (floor is $970).",
        "- Cost: 0.08% round trip, charged once on exit.",
        "",
        "## Red flags (pause book, write a note, no push)",
        "",
        f"- {LOSS_STREAK_LIMIT} losing trades in a row.",
        f"- ${DRAWDOWN_LIMIT_USD:.0f} drop from peak equity (marked or realised).",
        f"- More than {WEEK_TRADE_LIMIT} trades in a seven-day window (a 9th entry is blocked).",
        "",
        "A pause is not auto-cleared.  The open position, if any, keeps its own goal/stop/hold "
        "exit; no new pushes or entries are made while paused.",
        "",
        "## Expected comparison (263-start-day tests 2026-12-23)",
        "",
        "- Goal 12% + cushion: 171/263 passes, median 56.25 days, mean net $120.01, "
        "5 floor touches.",
        "- Goal 12% full slot: 170/263 passes, median 55.75 days, mean net $119.52, "
        "6 floor touches.",
        "- Old goal 5% record: 170/263 passes, median 75.26 days, mean net $118.00, "
        "6 floor touches.",
        f"- Old forecast sheet: about {EXPECTED['trades_per_week']:.2f} trades a week, "
        f"{EXPECTED['win_rate_pct']:.1f}% wins, average win ${EXPECTED['avg_win_usd']:.2f}, "
        f"average loss ${abs(EXPECTED['avg_loss_usd']):.2f}.",
        "",
    ]
    PASS_RULE_PATH.write_text("\n".join(lines), encoding="utf-8")


def new_state(latest_ts: int, latest_price: float | None) -> dict:
    now = time.time()
    state = {
        "book": BOOK_KEY,
        "coin": COIN,
        "pair": PAIR,
        "model_id": MODEL_ID,
        "status": "paper_forward",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "started_at": now_iso(),
        "started_ts": now,
        "start_bar_ts": int(latest_ts),
        "last_processed_1m_ts": int(latest_ts),
        "last_check_at": now_iso(),
        "last_price": latest_price,
        "fee_model": "forecast_round_trip",
        "fee_round_trip_pct": FEE_RT_PCT,
        "fee_side_pct": FEE_RT_PCT / 2.0,
        "stake_usd": STAKE,
        "slot_cap_usd": FULL_SLOT_USD,
        "slot_rule": SLOT_RULE_TEXT,
        "cushion_line_usd": CUSHION_LINE_USD,
        "full_slot_usd": FULL_SLOT_USD,
        "half_slot_usd": HALF_SLOT_USD,
        "start_balance": STAKE,
        "balance": STAKE,
        "peak_balance": STAKE,
        "worst_balance": STAKE,
        "realized_pnl": 0.0,
        "max_drawdown_realised_usd": 0.0,
        "max_drawdown_marked_usd": 0.0,
        "closed_trades": 0,
        "wins": 0,
        "losses": 0,
        "loss_streak": 0,
        "max_loss_streak": 0,
        "win_rate": None,
        "avg_win_usd": None,
        "avg_loss_usd": None,
        "trades_per_week": 0.0,
        "days_to_12pct": None,
        "days_to_12pct_iso": None,
        "paused": False,
        "paused_at": None,
        "pause_reason": None,
        "pause_note_file": None,
        "red_flag": None,
        "settings": {
            "window_min": W_MIN,
            "drop_pct": X_FRAC * 100.0,
            "pullback_from_low_pct": P_FRAC * 100.0,
            "goal_pct": GOAL_FRAC * 100.0,
            "stop_pct": STOP_FRAC * 100.0,
            "hold_min": HOLD_MIN,
            "one_position": True,
            "slot_usd": FULL_SLOT_USD,
            "slot_rule": SLOT_RULE_TEXT,
            "cushion_line_usd": CUSHION_LINE_USD,
            "full_slot_usd": FULL_SLOT_USD,
            "half_slot_usd": HALF_SLOT_USD,
            "fee_round_trip_pct": FEE_RT_PCT,
            "chart": "1m",
            "entry": "next 1m open at the push price",
            "tie_rule": "stop first",
        },
        "rule_text": RULE_TEXT,
        "expected": EXPECTED,
        "open": None,
        "pending_entry": None,
        "dip": None,
        "weekly_entries": [],
        "trades": [],
        "signals_armed": 0,
        "signals_turned_up": 0,
        "entries_skipped_open": 0,
        "entries_skipped_paused": 0,
        "entries_skipped_week_limit": 0,
        "signals_skipped_next_open_missing": 0,
    }
    return state


def load_state() -> dict | None:
    try:
        s = json.loads(paths_for()["state"].read_text(encoding="utf-8"))
        if isinstance(s, dict) and s.get("model_id") == MODEL_ID:
            return s
    except Exception:
        pass
    return None


def save_state(state: dict) -> None:
    state["last_check_at"] = now_iso()
    write_json(paths_for()["state"], state)


def entries_last_7d(state: dict, now_ts: float | None = None) -> int:
    now_ts = time.time() if now_ts is None else float(now_ts)
    cutoff = now_ts - WEEK_SECONDS
    return sum(1 for t in (state.get("weekly_entries") or []) if float(t) >= cutoff)


def trigger_pause(state: dict, reason: str, details: dict) -> None:
    if state.get("paused"):
        return
    state["paused"] = True
    state["status"] = "paused_red_flag"
    state["paused_at"] = now_iso()
    state["pause_reason"] = reason
    freq = {
        "at": state["paused_at"],
        "reason": reason,
        "details": details,
        "balance": round(float(state["balance"]), 2),
        "peak_balance": round(float(state.get("peak_balance") or STAKE), 2),
        "loss_streak": int(state.get("loss_streak") or 0),
        "drawdown_from_peak_usd": round(
            float(state.get("peak_balance") or STAKE) - float(state["balance"]), 2),
        "entries_last_7d": entries_last_7d(state, time.time()),
        "action": "book paused; note written; no new push or entry",
    }
    state["red_flag"] = freq
    state["pending_entry"] = None
    state["dip"] = None
    p = paths_for()
    p["pause_note"].write_text(
        "\n".join([
            f"# AVAX dip forward book paused - {reason}",
            "",
            f"- Written: {state['paused_at']}",
            f"- Book key: `{BOOK_KEY}`",
            f"- Reason: **{reason}**",
            f"- Details: `{json.dumps(details, ensure_ascii=False, sort_keys=True)}`",
            f"- Balance: ${float(state['balance']):.2f} (peak ${float(state.get('peak_balance') or STAKE):.2f})",
            f"- Loss streak: {int(state.get('loss_streak') or 0)}",
            f"- Entries in last 7 days: {freq['entries_last_7d']}",
            f"- Open position: {json.dumps(state.get('open'), ensure_ascii=False) if state.get('open') else 'none'}",
            "- Action: book paused; no new push and no new entry. Open position, if any, keeps its own goal/stop/hold exit.",
            "- Paper only; sent:false; phone_push:false; no live config change.",
            f"- Tally file: `{p['tally'].name}`",
            "",
        ]), encoding="utf-8")
    state["pause_note_file"] = p["pause_note"].name
    log_event({"event": "pause_red_flag", "reason": reason, "red_flag": freq})
    log(f"PAUSE {BOOK_KEY} {reason} details={details} balance=${float(state['balance']):.2f}")


def update_dip(state: dict, bar: dict, close_15m: float | None) -> None:
    """Advance the dip state machine on one closed 1m bar."""
    ts = int(bar["ts"])
    close = float(bar["close"])
    dip = state.get("dip")
    if dip is None:
        if close_15m is None or close_15m <= 0:
            return
        if close <= close_15m * (1.0 - X_FRAC) + 1e-12:
            state["dip"] = {
                "armed_ts": ts,
                "armed_iso": ts_iso(ts),
                "armed_close": close,
                "close_15m_ago": close_15m,
                "drop_pct": round((close / close_15m - 1.0) * 100.0, 4),
                "low": close,
                "low_ts": ts,
                "low_iso": ts_iso(ts),
            }
            state["signals_armed"] = int(state.get("signals_armed") or 0) + 1
            log_event({"event": "signal_armed", "bar_ts": ts, "bar_iso": ts_iso(ts),
                       "close": close, "close_15m_ago": close_15m,
                       "drop_pct": round((close / close_15m - 1.0) * 100.0, 4)})
        return
    low = float(dip["low"])
    if close < low:
        dip["low"] = close
        dip["low_ts"] = ts
        dip["low_iso"] = ts_iso(ts)
        return
    if close >= low * (1.0 + P_FRAC) - 1e-12:
        # Turn-up close at this bar.  Entry is the open of the next 1m bar.
        pending = {
            "signal_bar_ts": ts,
            "signal_iso": ts_iso(ts),
            "signal_close": close,
            "dip_low": low,
            "dip_low_ts": dip.get("low_ts"),
            "dip_low_iso": dip.get("low_iso"),
            "dip_armed_ts": dip.get("armed_ts"),
            "dip_armed_iso": dip.get("armed_iso"),
            "dip_armed_close": dip.get("armed_close"),
            "close_15m_ago": dip.get("close_15m_ago"),
            "pullback_pct": round((close / low - 1.0) * 100.0, 4),
        }
        state["pending_entry"] = pending
        state["dip"] = None
        state["signals_turned_up"] = int(state.get("signals_turned_up") or 0) + 1
        log_event({"event": "signal_turn_up", "bar_ts": ts, "bar_iso": ts_iso(ts),
                   "close": close, "dip_low": low,
                   "pullback_pct": pending["pullback_pct"],
                   "next_open_expected_ts": ts + 60})
        log(f"TURN-UP {COIN} bar={ts_iso(ts)} close={close:.8g} low={low:.8g} pullback={pending['pullback_pct']:.3f}%")
        return


def open_position(state: dict, pending: dict, bar: dict) -> None:
    entry_px = float(bar["open"])
    entry_ts = int(bar["ts"])
    if entry_px <= 0:
        return
    balance = float(state["balance"])
    slot = (FULL_SLOT_USD if balance > CUSHION_LINE_USD + 1e-9
            else HALF_SLOT_USD)
    notional = slot
    trade_id = int(state.get("closed_trades") or 0) + 1
    pos = {
        "trade_id": trade_id,
        "coin": COIN,
        "pair": PAIR,
        "book": BOOK_KEY,
        "model_id": MODEL_ID,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "push_ts": entry_ts,
        "push_iso": ts_iso(entry_ts),
        "push_price": round(entry_px, 10),
        "entry_ts": entry_ts,
        "entry_iso": ts_iso(entry_ts),
        "entry_px": round(entry_px, 10),
        "signal_bar_ts": pending.get("signal_bar_ts"),
        "signal_iso": pending.get("signal_iso"),
        "signal_close": pending.get("signal_close"),
        "watch_ts": pending.get("signal_bar_ts"),
        "watch_iso": pending.get("signal_iso"),
        "watch_price": pending.get("signal_close"),
        "dip_low": pending.get("dip_low"),
        "dip_low_ts": pending.get("dip_low_ts"),
        "dip_low_iso": pending.get("dip_low_iso"),
        "dip_armed_ts": pending.get("dip_armed_ts"),
        "dip_armed_iso": pending.get("dip_armed_iso"),
        "dip_armed_close": pending.get("dip_armed_close"),
        "close_15m_ago": pending.get("close_15m_ago"),
        "pullback_pct": pending.get("pullback_pct"),
        "notional_usd": round(notional, 2),
        "slot_rule": SLOT_RULE_TEXT,
        "entry_bar_open_ts": entry_ts,
        "entry_ts_ms": entry_ts * 1000,
        "stop_px": round(entry_px * (1.0 - STOP_FRAC), 10),
        "goal_px": round(entry_px * (1.0 + GOAL_FRAC), 10),
        "hold_minutes": HOLD_MIN,
        "timeout_ts": entry_ts + HOLD_MIN * 60,
        "timeout_iso": ts_iso(entry_ts + HOLD_MIN * 60),
        "bars_held": 0,
        "balance_before": balance,
        "entry_fee_usd": round(notional * FEE_RT_FRAC / 2.0, 6),
        "fee_round_trip_pct": FEE_RT_PCT,
    }
    state["open"] = pos
    state["weekly_entries"] = list(state.get("weekly_entries") or []) + [entry_ts]
    log_event({"event": "push_entry", "trade_id": trade_id,
               "push_ts": pos["push_ts"], "push_iso": pos["push_iso"],
               "push_price": pos["push_price"], "entry_ts": pos["entry_ts"],
               "entry_iso": pos["entry_iso"], "entry_px": pos["entry_px"],
               "signal_bar_ts": pos["signal_bar_ts"], "signal_iso": pos["signal_iso"],
               "signal_close": pos["signal_close"], "dip_low": pos["dip_low"],
               "dip_low_iso": pos["dip_low_iso"], "pullback_pct": pos["pullback_pct"],
               "notional_usd": pos["notional_usd"], "stop_px": pos["stop_px"],
               "goal_px": pos["goal_px"], "timeout_iso": pos["timeout_iso"],
               "balance_before": pos["balance_before"]})
    log(f"PUSH/ENTRY {BOOK_KEY} {COIN} price={entry_px:.8g} at={pos['entry_iso']} "
        f"(turn-up {pos['signal_iso']}) notional=${notional:.2f} stop={pos['stop_px']:.8g} goal={pos['goal_px']:.8g}")


def close_trade(state: dict, pos: dict, exit_px: float, exit_ts: int,
                reason: str, outcome: str) -> None:
    entry_px = float(pos["entry_px"])
    notional = float(pos["notional_usd"])
    balance_before = float(state["balance"])
    gross_pct = exit_px / entry_px - 1.0
    gross = notional * gross_pct
    cost = notional * FEE_RT_FRAC
    net = gross - cost
    balance_after = balance_before + net
    prev_streak = int(state.get("loss_streak") or 0)
    if net > 0:
        new_streak = 0
    else:
        new_streak = prev_streak + 1
    trade = {
        "trade_id": pos["trade_id"],
        "book": BOOK_KEY,
        "coin": COIN,
        "pair": PAIR,
        "model_id": MODEL_ID,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "push_ts": int(pos["push_ts"]),
        "push_iso": pos["push_iso"],
        "push_price": round(float(pos["push_price"]), 10),
        "entry_ts": int(pos["entry_ts"]),
        "entry_iso": pos["entry_iso"],
        "entry_px": round(entry_px, 10),
        "signal_bar_ts": pos.get("signal_bar_ts"),
        "signal_iso": pos.get("signal_iso"),
        "watch_ts": pos.get("watch_ts"),
        "watch_iso": pos.get("watch_iso"),
        "watch_price": pos.get("watch_price"),
        "signal_close": pos.get("signal_close"),
        "dip_low": pos.get("dip_low"),
        "dip_low_ts": pos.get("dip_low_ts"),
        "dip_low_iso": pos.get("dip_low_iso"),
        "dip_armed_ts": pos.get("dip_armed_ts"),
        "dip_armed_iso": pos.get("dip_armed_iso"),
        "pullback_pct": pos.get("pullback_pct"),
        "exit_ts": int(exit_ts),
        "exit_iso": ts_iso(exit_ts),
        "exit_px": round(float(exit_px), 10),
        "reason": reason,
        "outcome": outcome,
        "hold_minutes": round((int(exit_ts) - int(pos["entry_ts"])) / 60.0, 2),
        "bars_held": int(pos.get("bars_held") or 0),
        "notional_usd": round(notional, 2),
        "stake_usd": STAKE,
        "slot_rule": SLOT_RULE_TEXT,
        "stop_px": round(float(pos["stop_px"]), 10),
        "goal_px": round(float(pos["goal_px"]), 10),
        "fee_round_trip_pct": FEE_RT_PCT,
        "cost_usd": round(cost, 6),
        "gross_pnl": round(gross, 6),
        "net_pnl": round(net, 6),
        "net_result_usd": round(net, 2),
        "net_pct": round((gross_pct - FEE_RT_FRAC) * 100.0, 4),
        "balance_before": round(balance_before, 4),
        "balance_after": round(balance_after, 4),
        "loss_streak_after": new_streak,
    }
    state["balance"] = balance_after
    state["realized_pnl"] = float(state.get("realized_pnl") or 0.0) + net
    state["closed_trades"] = int(state.get("closed_trades") or 0) + 1
    if net > 0:
        state["wins"] = int(state.get("wins") or 0) + 1
        state["loss_streak"] = 0
    else:
        state["losses"] = int(state.get("losses") or 0) + 1
        state["loss_streak"] = new_streak
        state["max_loss_streak"] = max(int(state.get("max_loss_streak") or 0), new_streak)
    peak = max(float(state.get("peak_balance") or STAKE), balance_before, balance_after)
    state["peak_balance"] = peak
    dd_real = max(0.0, peak - balance_after)
    state["max_drawdown_realised_usd"] = max(
        float(state.get("max_drawdown_realised_usd") or 0.0), dd_real)
    state["worst_balance"] = min(float(state.get("worst_balance") or STAKE), balance_after)
    state["trades"] = list(state.get("trades") or []) + [trade]
    state["open"] = None
    if state.get("days_to_12pct") is None and balance_after >= STAKE * 1.12:
        days = (int(exit_ts) - float(state["started_ts"])) / 86400.0
        state["days_to_12pct"] = round(days, 2)
        state["days_to_12pct_iso"] = ts_iso(exit_ts)
    log_event({"event": "exit", "trade_id": trade["trade_id"],
               "push_ts": trade["push_ts"], "push_iso": trade["push_iso"],
               "push_price": trade["push_price"], "entry_ts": trade["entry_ts"],
               "entry_iso": trade["entry_iso"], "entry_px": trade["entry_px"],
               "exit_ts": trade["exit_ts"], "exit_iso": trade["exit_iso"],
               "exit_px": trade["exit_px"], "reason": reason, "outcome": outcome,
               "notional_usd": trade["notional_usd"], "gross_pnl": trade["gross_pnl"],
               "cost_usd": trade["cost_usd"], "net_pnl": trade["net_pnl"],
               "net_result_usd": trade["net_result_usd"],
               "balance_before": trade["balance_before"],
               "balance_after": trade["balance_after"],
               "loss_streak": state["loss_streak"],
               "trade": trade})
    log(f"EXIT {BOOK_KEY} {COIN} {outcome} {reason} price={exit_px:.8g} "
        f"net=${net:+.2f} bal=${balance_after:.2f} entry={trade['entry_iso']} exit={trade['exit_iso']}")
    if state.get("loss_streak", 0) >= LOSS_STREAK_LIMIT:
        trigger_pause(state, "3_losses_in_a_row", {
            "loss_streak": state["loss_streak"],
            "trade_id": trade["trade_id"], "net_result_usd": trade["net_result_usd"],
            "balance_after": round(balance_after, 2)})
    elif peak - balance_after >= DRAWDOWN_LIMIT_USD:
        trigger_pause(state, "drawdown_50_from_peak", {
            "peak_balance": round(peak, 2),
            "balance": round(balance_after, 2),
            "drawdown_usd": round(peak - balance_after, 2),
            "trade_id": trade["trade_id"]})


def step_bar(state: dict, bar: dict, close_15m: float | None) -> None:
    """Process one closed AVAXUSD 1m bar in order: entry, exit, dip watch."""
    ts = int(bar["ts"]); o = float(bar["open"]); h = float(bar["high"])
    l = float(bar["low"]); c = float(bar["close"])

    # 1. Entry from a turn-up close on the prior bar (next 1m open = push price).
    pending = state.get("pending_entry")
    if pending:
        sig_ts = int(pending.get("signal_bar_ts") or 0)
        if ts == sig_ts + 60:
            state["pending_entry"] = None
            if state.get("paused"):
                state["entries_skipped_paused"] = int(state.get("entries_skipped_paused") or 0) + 1
            elif state.get("open") is not None:
                state["entries_skipped_open"] = int(state.get("entries_skipped_open") or 0) + 1
                log_event({"event": "signal_skipped_position_open",
                           "signal_bar_ts": sig_ts, "signal_iso": ts_iso(sig_ts)})
            elif entries_last_7d(state, ts) >= WEEK_TRADE_LIMIT:
                state["entries_skipped_week_limit"] = int(state.get("entries_skipped_week_limit") or 0) + 1
                trigger_pause(state, "more_than_8_trades_in_week", {
                    "entries_last_7d": entries_last_7d(state, ts),
                    "new_entry_would_be": entries_last_7d(state, ts) + 1,
                    "week_limit": WEEK_TRADE_LIMIT,
                    "signal_bar_ts": sig_ts, "next_open_ts": ts})
            elif o > 0:
                open_position(state, pending, bar)
            else:
                state["signals_skipped_next_open_missing"] = int(
                    state.get("signals_skipped_next_open_missing") or 0) + 1
        elif ts > sig_ts + 60:
            state["pending_entry"] = None
            state["signals_skipped_next_open_missing"] = int(
                state.get("signals_skipped_next_open_missing") or 0) + 1
            log_event({"event": "signal_skipped_next_open_missing",
                       "signal_bar_ts": sig_ts, "signal_iso": ts_iso(sig_ts),
                       "next_bar_ts": ts})

    # 2. Exit management for an open position (bars 1..90 after entry).
    pos = state.get("open")
    if pos is not None and ts > int(pos["entry_ts"]):
        entry_px = float(pos["entry_px"])
        notional = float(pos["notional_usd"])
        pos["bars_held"] = int(pos.get("bars_held") or 0) + 1
        peak = float(state.get("peak_balance") or STAKE)
        mark = float(state["balance"]) + notional * min(
            0.0, (l / entry_px - 1.0) - FEE_RT_FRAC)
        dd_mark = max(0.0, peak - mark)
        state["max_drawdown_marked_usd"] = max(
            float(state.get("max_drawdown_marked_usd") or 0.0), dd_mark)
        state["worst_balance"] = min(float(state.get("worst_balance") or STAKE), mark)
        if not state.get("paused") and dd_mark >= DRAWDOWN_LIMIT_USD - 1e-9:
            trigger_pause(state, "drawdown_50_from_peak", {
                "peak_balance": round(peak, 2),
                "marked_equity": round(mark, 2),
                "drawdown_usd": round(dd_mark, 2),
                "low": l, "bar_ts": ts, "bar_iso": ts_iso(ts),
                "trade_id": pos.get("trade_id")})
        hit_stop = l <= float(pos["stop_px"])
        hit_goal = h >= float(pos["goal_px"])
        idx = (ts - int(pos["entry_ts"])) // 60
        if hit_stop:
            close_trade(state, pos, float(pos["stop_px"]), ts, "stop", "stop")
        elif hit_goal:
            close_trade(state, pos, float(pos["goal_px"]), ts, "goal", "goal")
        elif idx >= HOLD_MIN or ts >= int(pos["timeout_ts"]):
            close_trade(state, pos, c, ts, "time", "time")

    # 3. Advance the dip state machine on this closed bar unless paused.
    if not state.get("paused"):
        update_dip(state, bar, close_15m)
    state["last_processed_1m_ts"] = ts
    state["last_price"] = c


def build_tally(state: dict) -> dict:
    trades = list(state.get("trades") or [])
    n = len(trades)
    nets = [float(t.get("net_pnl") or 0.0) for t in trades]
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x <= 0]
    now = time.time()
    days = max(1e-9, (now - float(state.get("started_ts") or now)) / 86400.0)
    peak = float(state.get("peak_balance") or STAKE)
    bal = float(state["balance"])
    hb_ts = None
    try:
        hb_ts = float(paths_for()["hb"].read_text(encoding="utf-8").strip())
    except Exception:
        pass
    try:
        pid = int(PID_PATH.read_text(encoding="utf-8").strip())
    except Exception:
        pid = None
    red_flags_now = {
        "loss_streak_limit": LOSS_STREAK_LIMIT,
        "drawdown_limit_usd": DRAWDOWN_LIMIT_USD,
        "weekly_trade_limit": WEEK_TRADE_LIMIT,
        "weekly_window_days": 7,
        "loss_streak": int(state.get("loss_streak") or 0),
        "max_loss_streak": int(state.get("max_loss_streak") or 0),
        "drawdown_from_peak_usd": round(peak - bal, 2),
        "max_drawdown_marked_usd": round(float(state.get("max_drawdown_marked_usd") or 0.0), 2),
        "max_drawdown_realised_usd": round(float(state.get("max_drawdown_realised_usd") or 0.0), 2),
        "entries_last_7d": entries_last_7d(state, now),
        "paused": bool(state.get("paused")),
        "pause_reason": state.get("pause_reason"),
        "paused_at": state.get("paused_at"),
    }
    realized_win_rate = (round(len(wins) / n, 4) if n else None)
    avg_win = round(sum(wins) / len(wins), 2) if wins else None
    avg_loss = round(sum(losses) / len(losses), 2) if losses else None
    p = paths_for()
    tally = {
        "generated_at": now_iso(),
        "tally_written_at": now_iso(),
        "kind": "watch_list_avax_dip_paper_forward_tally",
        "book": BOOK_KEY,
        "coin": COIN,
        "pair": PAIR,
        "model_id": MODEL_ID,
        "status": state.get("status"),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "paper_forward_path": "watch-list path",
        "tally_file": p["tally"].name,
        "state_file": p["state"].name,
        "events_file": p["events"].name,
        "pause_note_file": state.get("pause_note_file"),
        "started_at": state.get("started_at"),
        "started_ts": state.get("started_ts"),
        "start_bar_ts": state.get("start_bar_ts"),
        "last_check_at": state.get("last_check_at"),
        "last_processed_1m_ts": state.get("last_processed_1m_ts"),
        "last_processed_1m_iso": (ts_iso(state["last_processed_1m_ts"])
                                  if state.get("last_processed_1m_ts") else None),
        "last_price": state.get("last_price"),
        "heartbeat": {
            "path": f"logs/paper_forward_{BOOK_KEY}.hb",
            "timestamp": hb_ts,
            "age_s": round(time.time() - hb_ts, 1) if hb_ts else None,
            "interval_s": LOOP_S,
        },
        "pid": pid,
        "fee_model": "forecast_round_trip",
        "fee_round_trip_pct": FEE_RT_PCT,
        "fee_side_pct": FEE_RT_PCT / 2.0,
        "stake_usd": STAKE,
        "slot_cap_usd": FULL_SLOT_USD,
        "slot_rule": SLOT_RULE_TEXT,
        "cushion_line_usd": CUSHION_LINE_USD,
        "full_slot_usd": FULL_SLOT_USD,
        "half_slot_usd": HALF_SLOT_USD,
        "start_balance": float(state.get("start_balance") or STAKE),
        "balance": round(bal, 2),
        "peak_balance": round(peak, 2),
        "worst_balance": round(float(state.get("worst_balance") or STAKE), 2),
        "realized_pnl": round(float(state.get("realized_pnl") or 0.0), 2),
        "closed_trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": realized_win_rate,
        "win_rate_pct": round(realized_win_rate * 100.0, 1) if realized_win_rate is not None else None,
        "avg_win_usd": avg_win,
        "avg_loss_usd": avg_loss,
        "loss_streak": int(state.get("loss_streak") or 0),
        "max_loss_streak": int(state.get("max_loss_streak") or 0),
        "trades_per_week": round(n / (days / 7.0), 3),
        "days_running": round(days, 3),
        "days_to_12pct": state.get("days_to_12pct"),
        "days_to_12pct_iso": state.get("days_to_12pct_iso"),
        "paused": bool(state.get("paused")),
        "pause_reason": state.get("pause_reason"),
        "paused_at": state.get("paused_at"),
        "red_flag": state.get("red_flag"),
        "red_flags": red_flags_now,
        "rule_text": RULE_TEXT,
        "settings": state.get("settings"),
        "expected": EXPECTED,
        "comparison": {
            "trades_per_week": {"actual": round(n / (days / 7.0), 3),
                                "expected": EXPECTED["trades_per_week"]},
            "win_rate_pct": {"actual": round(realized_win_rate * 100.0, 1) if realized_win_rate is not None else None,
                             "expected": EXPECTED["win_rate_pct"]},
            "avg_win_usd": {"actual": avg_win, "expected": EXPECTED["avg_win_usd"]},
            "avg_loss_usd": {"actual": avg_loss, "expected": EXPECTED["avg_loss_usd"]},
            "median_days_to_12pct": {"actual": state.get("days_to_12pct"),
                                     "expected": EXPECTED["median_days_to_12pct"]},
        },
        "counters": {
            "signals_armed": int(state.get("signals_armed") or 0),
            "signals_turned_up": int(state.get("signals_turned_up") or 0),
            "entries_skipped_open": int(state.get("entries_skipped_open") or 0),
            "entries_skipped_paused": int(state.get("entries_skipped_paused") or 0),
            "entries_skipped_week_limit": int(state.get("entries_skipped_week_limit") or 0),
            "signals_skipped_next_open_missing": int(
                state.get("signals_skipped_next_open_missing") or 0),
        },
        "open_position": state.get("open"),
        "dip_state": state.get("dip"),
        "pending_entry": state.get("pending_entry"),
        "trades": trades,
        "recent_trades": trades[-20:],
    }
    return tally


def cycle():
    ensure_pass_rule_doc()
    p = paths_for()
    try:
        p["hb"].parent.mkdir(exist_ok=True)
        p["hb"].write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        cutoff = ((int(time.time()) - 60) // 60) * 60
        row = con.execute(
            "select ts, close from ohlcv1m where pair=? and ts<=? order by ts desc limit 1",
            (COIN, cutoff)).fetchone()
        if not row:
            return None
        latest_ts = int(row[0]); latest_px = float(row[1])
        state = load_state()
        if state is None:
            state = new_state(latest_ts, latest_px)
            log_event({"event": "start", "reason": (
                "paper forward AVAX dip book started on the watch-list path; "
                "paper only; sent:false; no phone push; no live config change"),
                "status": "paper_forward", "start_balance": STAKE,
                "settings": state["settings"], "expected": EXPECTED,
                "start_bar_ts": latest_ts, "start_bar_iso": ts_iso(latest_ts),
                "started_at": state["started_at"]})
            log(f"start {BOOK_KEY} {COIN} balance=${STAKE:.0f} at={state['started_at']} "
                f"last_bar={ts_iso(latest_ts)} price={latest_px}")
        else:
            last_ts = int(state.get("last_processed_1m_ts") or 0)
            if latest_ts > last_ts:
                rows = con.execute(
                    "select ts,open,high,low,close,volume from ohlcv1m "
                    "where pair=? and ts>? and ts<=? order by ts",
                    (COIN, last_ts, latest_ts)).fetchall()
                for r in rows:
                    bar = {"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                           "low": float(r[3]), "close": float(r[4]),
                           "volume": float(r[5]) if r[5] is not None else 0.0}
                    if bar["open"] <= 0 or bar["close"] <= 0 or bar["high"] < bar["low"]:
                        continue
                    prev = con.execute(
                        "select close from ohlcv1m where pair=? and ts<=? order by ts desc limit 1",
                        (COIN, bar["ts"] - W_MIN * 60)).fetchone()
                    close_15m = float(prev[0]) if prev and prev[0] is not None else None
                    step_bar(state, bar, close_15m)
            state["last_price"] = latest_px
        save_state(state)
        tally = build_tally(state)
        write_json(p["tally"], tally)
        return tally
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=LOOP_S)
    args = ap.parse_args()
    if args.loop and PID_PATH.exists():
        try:
            old = int(PID_PATH.read_text(encoding="utf-8").strip())
            if old != os.getpid() and pid_alive(old):
                log(f"AVAX dip paper loop already running pid={old}; exiting")
                return
        except Exception:
            pass
    if args.loop or args.once:
        try:
            PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass
    if args.loop:
        while True:
            try:
                t = cycle()
                if t:
                    log(f"cycle {BOOK_KEY} status={t['status']} bal=${t['balance']:.2f} "
                        f"trades={t['closed_trades']} open={'yes' if t.get('open_position') else 'no'} "
                        f"paused={t['paused']} last_bar={t.get('last_processed_1m_iso')}")
            except Exception as exc:
                log(f"cycle error: {type(exc).__name__}: {exc}")
            time.sleep(max(1.0, float(args.interval)))
    else:
        t = cycle()
        print(json.dumps({
            "status": t.get("status") if t else "no_data",
            "book": BOOK_KEY,
            "started_at": t.get("started_at") if t else None,
            "tally_file": t.get("tally_file") if t else None,
            "balance": t.get("balance") if t else None,
            "closed_trades": t.get("closed_trades") if t else None,
            "paused": t.get("paused") if t else None,
        }, indent=2))


if __name__ == "__main__":
    main()
