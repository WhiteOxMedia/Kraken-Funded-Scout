"""Paper-forward fast book on the Scout watch-list path (ZECUSD alone).

Rule (Anthony's fast rule, 1m bars):
  * Buy after a +2.5% close move over 24 minutes
    (close[t] >= close[t-24] * 1.025).
  * Watch row at the signal close.  Wait up to 180 minutes for the watch
    net to reach +$0.10 (after the coin's own round-trip spread cost).
  * Enter at the push price (bar open when it gaps through the push level,
    else the push level itself).
  * Goal +1.50%, stop -1.00%, hold 180 minutes (stop first on a same-minute
    tie; timeout at the close of the 180th bar after entry).
  * One position, full $1,000 slot; ZECUSD alone.
  * Cost: own coin round-trip spread from spread_table.json, charged once
    on exit.

Paper only: sent:false, phone_push:false, no live config/order change,
no phone push of any kind.

Whole-year test by Rambo (2026-01-01..2026-12-23, Anthony's real money
rule on the corrected $1,000 funded principal): 13 paychecks, 1.111 a
month, net $1,008.  The three-coin set made 10 paychecks, 0.855 a month,
$500 net.  The candidate entry (+3.5% over 48 minutes) lost: 11 paychecks,
0.940 a month, $896 net.  This book keeps the entry that runs now.

Usage:
  python watch_list_fast_zec_forward.py --once
  python watch_list_fast_zec_forward.py --loop --interval 15
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
for _p in (str(HERE), str(LIVE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import spread_table as st  # noqa: E402

DB_PATH = Path(os.environ.get("PAPER_FORWARD_DB")
               or r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
LOG_PATH = HERE / "logs" / "watch_list_fast_zec_forward.log"
PID_PATH = HERE / "fast_zec_watch_list.pid"
PASS_RULE_PATH = HERE / "watch_list_fast_zec_forward_pass_rule_2026_12_23.md"

BOOK_KEY = "watchpath_fast_zec_w24_x2p5_g1p5_s1_h180"
COINS = ("ZECUSD",)
COIN_RANK = {c: i for i, c in enumerate(COINS)}
PAIRS = {"ZECUSD": "ZEC/USD"}
MODEL_ID = "fast_zec_solo_w24_x2p5_g1p5_s1_h180_paper"
LOOP_S = 15.0

STAKE = 1000.0
SLOT_USD = 1000.0
FULL_SLOT_USD = 1000.0
W_MIN = 24
MOVE_FRAC = 0.025
PUSH_USD = 0.10
WAIT_MIN = 180
GOAL_FRAC = 0.015
STOP_FRAC = 0.01
HOLD_MIN = 180
FEE_FALLBACK_PCT = 0.08

SLOT_RULE_TEXT = "full $1,000 slot; one position; ZECUSD alone"
TIE_RULE_TEXT = "single coin; no cross-coin tie"
RULE_TEXT = (
    "ZECUSD alone 1m: buy on a +2.5% close move over 24 minutes; "
    "watch row at signal close; wait up to 180m for watch net >= $0.10; "
    "enter at the push price; goal +1.5%, stop -1.0%, hold 180m (stop first "
    "on a same-minute tie); one position, full $1,000 slot; own coin "
    "round-trip spread cost from spread_table.json."
)
EXPECTED = {
    "tape_days": 356,
    "tape_start": "2026-01-01",
    "tape_end": "2026-12-23",
    "basis": "Anthony's real money rule on the corrected $1,000 funded principal",
    "paychecks": 13,
    "per_month": 1.111,
    "net_after_fees_usd": 1008.0,
    "candidate_entry_3p5_w48": {
        "paychecks": 11,
        "per_month": 0.940,
        "net_after_fees_usd": 896.0,
        "result": "lost",
    },
    "three_coin_comparison": {
        "paychecks": 10,
        "per_month": 0.855,
        "net_after_fees_usd": 500.0,
    },
    "source": "Tests by Rambo on whole year 2026-01-01..2026-12-23",
}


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


def cost_pct_for(coin: str) -> float:
    """Own coin round-trip spread percent from spread_table.json."""
    try:
        v = float(st.roundtrip_pct(PAIRS[coin]))
        if v > 0:
            return round(v, 6)
    except Exception:
        pass
    return FEE_FALLBACK_PCT


def cost_pcts() -> dict:
    return {c: cost_pct_for(c) for c in COINS}


def paths_for():
    return {
        "state": HERE / f"paper_forward_{BOOK_KEY}_state.json",
        "events": HERE / f"paper_forward_{BOOK_KEY}_events.jsonl",
        "tally": HERE / f"paper_forward_{BOOK_KEY}_tally.json",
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
        "# Fast paper-forward pass rule (watch-list path, ZECUSD alone)",
        "",
        f"Written: {now_iso()}. Paper only; sent:false; phone_push:false; no live config change.",
        "",
        "## Book",
        "",
        f"- Book key: `{BOOK_KEY}`",
        f"- Rail: {', '.join(COINS)} (ZECUSD alone)",
        f"- Tally file: `paper_forward_{BOOK_KEY}_tally.json`",
        f"- State file: `paper_forward_{BOOK_KEY}_state.json`",
        f"- Events file: `paper_forward_{BOOK_KEY}_events.jsonl`",
        f"- Runner: `watch_list_fast_zec_forward.py --loop`",
        "",
        "## Rule (Anthony's fast rule)",
        "",
        f"- Entry signal: +2.5% close move over 24 minutes "
        f"(close[t] >= close[t-24] * 1.025) on Kraken 1m bars.",
        "- Watch row at the signal close. Wait up to 180 minutes for the watch "
        "net to reach +$0.10 (after the coin's own round-trip spread cost).",
        "- Enter at the push price (bar open above the level, else the push level).",
        f"- Exit: goal +1.50% (+ entry * 1.015), stop -1.00% (entry * 0.99), "
        f"hold 180 minutes (scan bars 1..180 after entry; stop first on a "
        f"same-minute tie; timeout at the close of the 180th bar).",
        "- Size: one position, full $1,000 slot.",
        "- Slot rule: full $1,000 slot; one position; ZECUSD alone.",
        "- Cost: own coin round-trip spread from `spread_table.json`, charged "
        "once on exit.",
        "",
        "## Expected comparison (tests by Rambo, whole year 2026-01-01..2026-12-23)",
        "",
        "- Corrected $1,000 funded principal; Anthony's real money rule.",
        "- ZEC alone: 13 paychecks, 1.111 a month, net $1,008 after fees.",
        "- Three-coin set: 10 paychecks, 0.855 a month, net $500.",
        "- Candidate +3.5%/48m entry lost: 11 paychecks, 0.940 a month, net $896.",
        "- This book keeps the entry that runs now (+2.5%/24m).",
        "",
        "## Status",
        "",
        "- Recording only: no phone push of any kind. `paper_only:true`, "
        "`sent:false`, `phone_push:false`, `live_config_changed:false`.",
        "- No live rule, bot, collector, scanner or phone push path is changed.",
        "",
    ]
    PASS_RULE_PATH.write_text("\n".join(lines), encoding="utf-8")


def new_state(latest_ts: int, latest_prices: dict, spreads: dict) -> dict:
    now = time.time()
    return {
        "book": BOOK_KEY,
        "coins": list(COINS),
        "pairs": dict(PAIRS),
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
        "last_prices": dict(latest_prices),
        "spread_rt_pct": dict(spreads),
        "fee_model": "contest_pair_spread",
        "fee_round_trip_pct_by_coin": dict(spreads),
        "stake_usd": STAKE,
        "slot_usd": SLOT_USD,
        "slot_rule": SLOT_RULE_TEXT,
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
        "win_rate": None,
        "avg_win_usd": None,
        "avg_loss_usd": None,
        "trades_per_week": 0.0,
        "days_running": 0.0,
        "settings": {
            "coins": list(COINS),
            "tie_order": list(COINS),
            "window_min": W_MIN,
            "move_pct": MOVE_FRAC * 100.0,
            "push_usd": PUSH_USD,
            "wait_cap_min": WAIT_MIN,
            "goal_pct": GOAL_FRAC * 100.0,
            "stop_pct": STOP_FRAC * 100.0,
            "hold_min": HOLD_MIN,
            "one_position": True,
            "slot_usd": SLOT_USD,
            "slot_rule": SLOT_RULE_TEXT,
            "tie_rule": TIE_RULE_TEXT,
            "fee_model": "own coin round-trip spread from spread_table.json",
            "fee_round_trip_pct_by_coin": dict(spreads),
            "chart": "1m",
            "entry": ("watch row at signal close; wait up to 180m for watch "
                      "net >= $0.10; enter at the push price"),
            "exit": ("goal +1.5%, stop -1.0%, hold 180m; stop first on a "
                     "same-minute tie"),
        },
        "rule_text": RULE_TEXT,
        "expected": EXPECTED,
        "open": None,
        "watch": {},
        "trades": [],
        "signals_armed": 0,
        "push_threshold_hit": 0,
        "watch_expired": 0,
        "signals_skipped_watch_active": 0,
        "entries_skipped_open": 0,
    }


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


def open_position(state: dict, watch: dict, bar: dict, push_px: float,
                  push_offset_s: float) -> None:
    coin = watch["coin"]
    ts = int(bar["ts"])
    entry_px = float(push_px)
    if entry_px <= 0:
        return
    balance = float(state["balance"])
    notional = SLOT_USD
    fee_pct = float(watch.get("cost_rt_pct")
                    or state.get("spread_rt_pct", {}).get(coin)
                    or FEE_FALLBACK_PCT)
    cost_rt = fee_pct / 100.0
    trade_id = int(state.get("closed_trades") or 0) + 1
    push_ts_s = int(ts) + int(round(float(push_offset_s)))
    push_net = notional * (entry_px / float(watch["watch_price"]) - 1.0) - notional * cost_rt
    pos = {
        "trade_id": trade_id,
        "coin": coin,
        "pair": PAIRS[coin],
        "book": BOOK_KEY,
        "model_id": MODEL_ID,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "signal_bar_ts": int(watch["signal_bar_ts"]),
        "signal_iso": watch["signal_iso"],
        "watch_ts": int(watch["signal_bar_ts"]),
        "watch_iso": watch["signal_iso"],
        "watch_price": round(float(watch["watch_price"]), 10),
        "close_24m_ago": watch.get("close_24m_ago"),
        "move_pct": watch.get("move_pct"),
        "push_threshold_px": round(float(watch["push_threshold_px"]), 10),
        "push_ts": int(push_ts_s),
        "push_iso": ts_iso(push_ts_s),
        "push_price": round(entry_px, 10),
        "push_offset_s": round(float(push_offset_s), 4),
        "push_net_usd": round(push_net, 6),
        "push_minutes": round((int(push_ts_s) - int(watch["signal_bar_ts"])) / 60.0, 4),
        "entry_ts": ts,
        "entry_iso": ts_iso(ts),
        "entry_px": round(entry_px, 10),
        "notional_usd": round(notional, 2),
        "slot_rule": SLOT_RULE_TEXT,
        "stop_px": round(entry_px * (1.0 - STOP_FRAC), 10),
        "goal_px": round(entry_px * (1.0 + GOAL_FRAC), 10),
        "hold_minutes": HOLD_MIN,
        "timeout_ts": ts + HOLD_MIN * 60,
        "timeout_iso": ts_iso(ts + HOLD_MIN * 60),
        "bars_held": 0,
        "balance_before": balance,
        "fee_round_trip_pct": fee_pct,
    }
    state["open"] = pos
    state["push_threshold_hit"] = int(state.get("push_threshold_hit") or 0) + 1
    log_event({
        "event": "push_entry", "trade_id": trade_id, "coin": coin,
        "pair": PAIRS[coin],
        "signal_bar_ts": pos["signal_bar_ts"], "signal_iso": pos["signal_iso"],
        "watch_price": pos["watch_price"], "move_pct": pos["move_pct"],
        "push_threshold_px": pos["push_threshold_px"],
        "push_ts": pos["push_ts"], "push_iso": pos["push_iso"],
        "push_price": pos["push_price"], "push_net_usd": pos["push_net_usd"],
        "push_minutes": pos["push_minutes"],
        "entry_ts": pos["entry_ts"], "entry_iso": pos["entry_iso"],
        "entry_px": pos["entry_px"], "notional_usd": pos["notional_usd"],
        "stop_px": pos["stop_px"], "goal_px": pos["goal_px"],
        "timeout_iso": pos["timeout_iso"],
        "balance_before": pos["balance_before"],
        "slot_rule": SLOT_RULE_TEXT,
    })
    log(f"PUSH/ENTRY {BOOK_KEY} {coin} price={entry_px:.10g} push={pos['push_iso']} "
        f"signal={pos['signal_iso']} notional=${notional:.2f} "
        f"stop={pos['stop_px']:.10g} goal={pos['goal_px']:.10g}")


def close_trade(state: dict, pos: dict, exit_px: float, exit_ts: int,
                reason: str, outcome: str) -> None:
    coin = pos["coin"]
    entry_px = float(pos["entry_px"])
    notional = float(pos["notional_usd"])
    balance_before = float(state["balance"])
    fee_pct = float(pos.get("fee_round_trip_pct") or FEE_FALLBACK_PCT)
    fee_rt = fee_pct / 100.0
    gross_pct = exit_px / entry_px - 1.0
    gross = notional * gross_pct
    cost = notional * fee_rt
    net = gross - cost
    balance_after = balance_before + net
    trade = {
        "trade_id": pos["trade_id"],
        "book": BOOK_KEY,
        "coin": coin,
        "pair": PAIRS[coin],
        "model_id": MODEL_ID,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "signal_bar_ts": pos.get("signal_bar_ts"),
        "signal_iso": pos.get("signal_iso"),
        "watch_ts": pos.get("watch_ts"),
        "watch_iso": pos.get("watch_iso"),
        "watch_price": pos.get("watch_price"),
        "close_24m_ago": pos.get("close_24m_ago"),
        "move_pct": pos.get("move_pct"),
        "push_ts": int(pos["push_ts"]),
        "push_iso": pos["push_iso"],
        "push_price": round(float(pos["push_price"]), 10),
        "push_minutes": pos.get("push_minutes"),
        "push_net_usd": pos.get("push_net_usd"),
        "entry_ts": int(pos["entry_ts"]),
        "entry_iso": pos["entry_iso"],
        "entry_px": round(entry_px, 10),
        "exit_ts": int(exit_ts),
        "exit_iso": ts_iso(exit_ts),
        "exit_px": round(float(exit_px), 10),
        "reason": reason,
        "outcome": outcome,
        "hold_minutes": round((int(exit_ts) - int(pos["entry_ts"])) / 60.0, 2),
        "bars_held": int(pos.get("bars_held") or 0),
        "notional_usd": round(notional, 2),
        "slot_rule": SLOT_RULE_TEXT,
        "stop_px": round(float(pos["stop_px"]), 10),
        "goal_px": round(float(pos["goal_px"]), 10),
        "fee_round_trip_pct": fee_pct,
        "cost_usd": round(cost, 6),
        "gross_pnl": round(gross, 6),
        "net_pnl": round(net, 6),
        "net_result_usd": round(net, 2),
        "net_pct": round((gross_pct - fee_rt) * 100.0, 4),
        "balance_before": round(balance_before, 4),
        "balance_after": round(balance_after, 4),
    }
    state["balance"] = balance_after
    state["realized_pnl"] = float(state.get("realized_pnl") or 0.0) + net
    state["closed_trades"] = int(state.get("closed_trades") or 0) + 1
    if net > 0:
        state["wins"] = int(state.get("wins") or 0) + 1
    else:
        state["losses"] = int(state.get("losses") or 0) + 1
    peak = max(float(state.get("peak_balance") or STAKE), balance_before, balance_after)
    state["peak_balance"] = peak
    state["max_drawdown_realised_usd"] = max(
        float(state.get("max_drawdown_realised_usd") or 0.0), max(0.0, peak - balance_after))
    state["worst_balance"] = min(float(state.get("worst_balance") or STAKE), balance_after)
    state["trades"] = list(state.get("trades") or []) + [trade]
    state["open"] = None
    log_event({
        "event": "exit", "trade_id": trade["trade_id"], "coin": coin,
        "pair": PAIRS[coin], "entry_ts": trade["entry_ts"],
        "entry_iso": trade["entry_iso"], "entry_px": trade["entry_px"],
        "exit_ts": trade["exit_ts"], "exit_iso": trade["exit_iso"],
        "exit_px": trade["exit_px"], "reason": reason, "outcome": outcome,
        "notional_usd": trade["notional_usd"], "gross_pnl": trade["gross_pnl"],
        "cost_usd": trade["cost_usd"], "net_pnl": trade["net_pnl"],
        "net_result_usd": trade["net_result_usd"],
        "balance_before": trade["balance_before"],
        "balance_after": trade["balance_after"],
        "trade": trade,
    })
    log(f"EXIT {BOOK_KEY} {coin} {outcome} {reason} price={exit_px:.10g} "
        f"net=${net:+.2f} bal=${balance_after:.2f} entry={trade['entry_iso']} "
        f"exit={trade['exit_iso']}")


def step_bar(state: dict, ts: int, bars: dict, close_24m: dict,
             spreads: dict) -> None:
    """Process one closed 1m timestamp for ZECUSD alone:
    exits, push fills, then new signals."""
    # 1. Exit management for an open position.
    pos = state.get("open")
    if pos is not None and ts > int(pos["entry_ts"]):
        bar = bars.get(pos["coin"])
        if bar is not None:
            l = float(bar["low"]); h = float(bar["high"]); c = float(bar["close"])
            entry_px = float(pos["entry_px"])
            notional = float(pos["notional_usd"])
            fee_rt = float(pos.get("fee_round_trip_pct") or FEE_FALLBACK_PCT) / 100.0
            pos["bars_held"] = int(pos.get("bars_held") or 0) + 1
            peak = float(state.get("peak_balance") or STAKE)
            mark = float(state["balance"]) + notional * min(
                0.0, (l / entry_px - 1.0) - fee_rt)
            state["max_drawdown_marked_usd"] = max(
                float(state.get("max_drawdown_marked_usd") or 0.0),
                max(0.0, peak - mark))
            state["worst_balance"] = min(float(state.get("worst_balance") or STAKE), mark)
            hit_stop = l <= float(pos["stop_px"])
            hit_goal = h >= float(pos["goal_px"])
            idx = (ts - int(pos["entry_ts"])) // 60
            if hit_stop:
                close_trade(state, pos, float(pos["stop_px"]), ts, "stop", "stop")
            elif hit_goal:
                close_trade(state, pos, float(pos["goal_px"]), ts, "goal", "goal")
            elif idx >= HOLD_MIN or ts >= int(pos["timeout_ts"]):
                close_trade(state, pos, c, ts, "time", "time")

    # 2. Push fills for armed ZECUSD watch rows.  One coin, no cross-coin tie.
    watch = state.get("watch") or {}
    candidates = []
    for coin in COINS:
        w = watch.get(coin)
        if not w:
            continue
        bar = bars.get(coin)
        if bar is None:
            continue
        if ts < int(w.get("add_ts") or 0):
            continue
        if ts > int(w.get("expire_ts") or 0):
            continue
        o = float(bar["open"]); h = float(bar["high"])
        thr = float(w["push_threshold_px"])
        push_px = None
        offset_s = 0.0
        if o >= thr - 1e-12:
            push_px = o
        elif h >= thr - 1e-12:
            push_px = min(max(thr, o), h)
            denom = h - o
            frac = (thr - o) / denom if denom > 0 else 0.0
            offset_s = max(0.0, min(60.0, frac * 60.0))
        if push_px is not None:
            candidates.append((round(ts + offset_s, 4), COIN_RANK[coin], coin,
                               w, bar, float(push_px), offset_s))
    candidates.sort(key=lambda x: (x[0], x[1]))
    for push_ts_s, _rank, coin, w, bar, push_px, offset_s in candidates:
        if state.get("open") is None:
            state["watch"][coin] = None
            open_position(state, w, bar, push_px, offset_s)
        else:
            state["watch"][coin] = None
            state["entries_skipped_open"] = int(state.get("entries_skipped_open") or 0) + 1
            log_event({
                "event": "signal_skipped_position_open", "coin": coin,
                "signal_bar_ts": w.get("signal_bar_ts"),
                "signal_iso": w.get("signal_iso"),
                "push_price": round(push_px, 10),
                "push_iso": ts_iso(ts),
                "reason": "a position was already open; this ZECUSD push did not fill",
            })

    # 3. Expire watch rows that did not push inside the 180-minute window.
    for coin in COINS:
        w = state.get("watch", {}).get(coin)
        if not w:
            continue
        if ts >= int(w.get("expire_ts") or 0) and coin not in [
                c[2] for c in candidates if c[3] is w]:
            state["watch"][coin] = None
            state["watch_expired"] = int(state.get("watch_expired") or 0) + 1
            log_event({
                "event": "watch_expire", "coin": coin,
                "signal_bar_ts": w.get("signal_bar_ts"),
                "signal_iso": w.get("signal_iso"),
                "watch_price": w.get("watch_price"),
                "expire_ts": w.get("expire_ts"),
                "expire_iso": w.get("expire_iso"),
                "reason": "no push inside 180m window; no trade",
            })

    # 4. New signals on this closed bar's close.
    for coin in COINS:
        bar = bars.get(coin)
        if bar is None:
            continue
        c = float(bar["close"])
        prev24 = close_24m.get(coin)
        if prev24 is None or prev24 <= 0:
            continue
        if c < float(prev24) * (1.0 + MOVE_FRAC) - 1e-12:
            continue
        if state.get("watch", {}).get(coin):
            state["signals_skipped_watch_active"] = int(
                state.get("signals_skipped_watch_active") or 0) + 1
            continue
        fee_pct = float(spreads.get(coin) or FEE_FALLBACK_PCT)
        cost_rt = fee_pct / 100.0
        thr = c * (1.0 + (PUSH_USD + SLOT_USD * cost_rt) / SLOT_USD)
        w = {
            "coin": coin,
            "pair": PAIRS[coin],
            "signal_bar_ts": int(ts),
            "signal_iso": ts_iso(ts),
            "watch_price": round(c, 10),
            "close_24m_ago": round(float(prev24), 10),
            "move_pct": round((c / float(prev24) - 1.0) * 100.0, 4),
            "push_usd": PUSH_USD,
            "cost_rt_pct": fee_pct,
            "push_threshold_px": round(thr, 10),
            "add_ts": int(ts) + 60,
            "expire_ts": int(ts) + WAIT_MIN * 60,
            "expire_iso": ts_iso(int(ts) + WAIT_MIN * 60),
            "created_at": now_iso(),
        }
        state.setdefault("watch", {})[coin] = w
        state["signals_armed"] = int(state.get("signals_armed") or 0) + 1
        log_event({
            "event": "signal_armed", "coin": coin, "pair": PAIRS[coin],
            "signal_bar_ts": int(ts), "signal_iso": ts_iso(ts),
            "close": c, "close_24m_ago": float(prev24),
            "move_pct": w["move_pct"],
            "watch_price": w["watch_price"],
            "push_threshold_px": w["push_threshold_px"],
            "push_usd": PUSH_USD, "cost_rt_pct": fee_pct,
            "expire_ts": w["expire_ts"], "expire_iso": w["expire_iso"],
            "reason": "+2.5% close move over 24 minutes; watch row added; wait up to 180m for $0.10 push",
        })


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
    realized_win_rate = (round(len(wins) / n, 4) if n else None)
    avg_win = round(sum(wins) / len(wins), 2) if wins else None
    avg_loss = round(sum(losses) / len(losses), 2) if losses else None
    p = paths_for()
    return {
        "generated_at": now_iso(),
        "tally_written_at": now_iso(),
        "kind": "watch_list_fast_zec_paper_forward_tally",
        "book": BOOK_KEY,
        "coins": list(COINS),
        "pairs": dict(PAIRS),
        "tie_order": list(COINS),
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
        "started_at": state.get("started_at"),
        "started_ts": state.get("started_ts"),
        "start_bar_ts": state.get("start_bar_ts"),
        "last_check_at": state.get("last_check_at"),
        "last_processed_1m_ts": state.get("last_processed_1m_ts"),
        "last_processed_1m_iso": (ts_iso(state["last_processed_1m_ts"])
                                  if state.get("last_processed_1m_ts") else None),
        "last_prices": state.get("last_prices"),
        "heartbeat": {
            "path": f"logs/paper_forward_{BOOK_KEY}.hb",
            "timestamp": hb_ts,
            "age_s": round(time.time() - hb_ts, 1) if hb_ts else None,
            "interval_s": LOOP_S,
        },
        "pid": pid,
        "fee_model": "contest_pair_spread",
        "fee_round_trip_pct_by_coin": state.get("fee_round_trip_pct_by_coin")
        or state.get("spread_rt_pct"),
        "stake_usd": STAKE,
        "slot_usd": SLOT_USD,
        "slot_cap_usd": FULL_SLOT_USD,
        "slot_rule": SLOT_RULE_TEXT,
        "start_balance": float(state.get("start_balance") or STAKE),
        "balance": round(bal, 2),
        "peak_balance": round(peak, 2),
        "worst_balance": round(float(state.get("worst_balance") or STAKE), 2),
        "realized_pnl": round(float(state.get("realized_pnl") or 0.0), 2),
        "closed_trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": realized_win_rate,
        "win_rate_pct": (round(realized_win_rate * 100.0, 1)
                         if realized_win_rate is not None else None),
        "avg_win_usd": avg_win,
        "avg_loss_usd": avg_loss,
        "trades_per_week": round(n / (days / 7.0), 3),
        "days_running": round(days, 3),
        "rule_text": RULE_TEXT,
        "settings": state.get("settings"),
        "expected": EXPECTED,
        "counters": {
            "signals_armed": int(state.get("signals_armed") or 0),
            "push_threshold_hit": int(state.get("push_threshold_hit") or 0),
            "watch_expired": int(state.get("watch_expired") or 0),
            "signals_skipped_watch_active": int(
                state.get("signals_skipped_watch_active") or 0),
            "entries_skipped_open": int(state.get("entries_skipped_open") or 0),
        },
        "open_position": state.get("open"),
        "watch_rows": state.get("watch") or {},
        "trades": trades,
        "recent_trades": trades[-20:],
    }


def _latest_price(con, coin: str, ts: int):
    try:
        row = con.execute(
            "select close from ohlcv1m where pair=? and ts<=? order by ts desc limit 1",
            (coin, int(ts))).fetchone()
        if row and row[0] is not None:
            return float(row[0])
    except Exception:
        pass
    return None


def cycle():
    ensure_pass_rule_doc()
    p = paths_for()
    try:
        p["hb"].parent.mkdir(exist_ok=True)
        p["hb"].write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass
    spreads = cost_pcts()
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        cutoff = ((int(time.time()) - 60) // 60) * 60
        latest_by_coin = {}
        for coin in COINS:
            row = con.execute(
                "select max(ts) from ohlcv1m where pair=? and ts<=?",
                (coin, int(cutoff))).fetchone()
            if row and row[0] is not None:
                latest_by_coin[coin] = int(row[0])
        if not latest_by_coin:
            return None
        latest_ts = max(latest_by_coin.values())
        latest_prices = {c: _latest_price(con, c, latest_ts) for c in COINS}
        state = load_state()
        if state is None:
            state = new_state(latest_ts, latest_prices, spreads)
            log_event({
                "event": "start",
                "reason": ("paper forward fast ZECUSD-alone book started on the "
                           "watch-list path; recording only; paper only; "
                           "sent:false; phone_push:false; no live config change"),
                "status": "paper_forward",
                "coins": list(COINS), "tie_order": list(COINS),
                "start_balance": STAKE, "settings": state["settings"],
                "expected": EXPECTED, "start_bar_ts": latest_ts,
                "start_bar_iso": ts_iso(latest_ts), "started_at": state["started_at"],
            })
            log(f"start {BOOK_KEY} coins={','.join(COINS)} balance=${STAKE:.0f} "
                f"at={state['started_at']} last_bar={ts_iso(latest_ts)} "
                f"prices={latest_prices}")
        else:
            last_ts = int(state.get("last_processed_1m_ts") or 0)
            if latest_ts > last_ts:
                first_ts = last_ts + 60
                rows_by_coin = {}
                ts_set = set()
                for coin in COINS:
                    rows = con.execute(
                        "select ts,open,high,low,close,volume from ohlcv1m "
                        "where pair=? and ts>=? and ts<=? order by ts",
                        (coin, first_ts, latest_ts)).fetchall()
                    d = {}
                    for r in rows:
                        bar = {
                            "ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                            "low": float(r[3]), "close": float(r[4]),
                            "volume": float(r[5]) if r[5] is not None else 0.0,
                        }
                        if (bar["open"] <= 0 or bar["close"] <= 0
                                or bar["high"] < bar["low"]):
                            continue
                        d[bar["ts"]] = bar
                        ts_set.add(bar["ts"])
                    rows_by_coin[coin] = d
                for ts in sorted(ts_set):
                    bars = {c: rows_by_coin[c][ts] for c in COINS
                            if ts in rows_by_coin.get(c, {})}
                    close_24m = {}
                    for coin in bars.keys():
                        prev = con.execute(
                            "select close from ohlcv1m where pair=? and ts<=? "
                            "order by ts desc limit 1",
                            (coin, int(ts) - W_MIN * 60)).fetchone()
                        if prev and prev[0] is not None:
                            close_24m[coin] = float(prev[0])
                    step_bar(state, int(ts), bars, close_24m,
                             state.get("spread_rt_pct") or spreads)
                    state["last_processed_1m_ts"] = int(ts)
                state["spread_rt_pct"] = spreads
            state["last_prices"] = latest_prices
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
                log(f"fast book paper loop already running pid={old}; exiting")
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
                    log(f"cycle {BOOK_KEY} status={t['status']} "
                        f"bal=${t['balance']:.2f} trades={t['closed_trades']} "
                        f"open={'yes' if t.get('open_position') else 'no'} "
                        f"watch={sum(1 for v in (t.get('watch_rows') or {}).values() if v)} "
                        f"last_bar={t.get('last_processed_1m_iso')}")
            except Exception as exc:
                log(f"cycle error: {type(exc).__name__}: {exc}")
            time.sleep(max(1.0, float(args.interval)))
    else:
        t = cycle()
        print(json.dumps({
            "status": t.get("status") if t else "no_data",
            "book": BOOK_KEY,
            "coins": list(COINS),
            "started_at": t.get("started_at") if t else None,
            "tally_file": t.get("tally_file") if t else None,
            "balance": t.get("balance") if t else None,
            "closed_trades": t.get("closed_trades") if t else None,
        }, indent=2))


if __name__ == "__main__":
    main()
