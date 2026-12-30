"""Paper-forward Kraken Funded $100,000 10-slot paper book (13 coins).

Plan (Anthony, 2026-12-23):
  * Kraken Funded $100,000 from day one; principal $100,000.
  * Ten slots of $10,000. One open trade per coin; at most ten open trades.
  * Entry: any of the 13 funded coins on a +2.5% close move over 24 minutes.
    The signal is read on the close of a closed 1m bar. The entry fills at
    the open of the next 1m bar for that coin. No future data is used.
  * Exit: goal +5%, stop -1.0%, hold 180 minutes (stop first on a same-bar
    tie; timeout at the close of the 180th minute).
  * Re-arm: when a slot's trade closes, the slot waits for the next bar open.
    It enters there at that bar's open only if the +2.5%/24m signal is still
    on at the last closed bar; otherwise the slot becomes free.
  * Funded rule: compound to +24% of the $100,000 principal ($124,000),
    take a 12% paycheck ($12,000), keep 12% as cushion ($12,000).
    Loss line is $3,000 under the start ($97,000): challenge lost, $1,000
    fee, restart at $100,000. The fee is charged only on a challenge loss
    and restart.
  * Cost: each coin's own round-trip spread from spread_table.json, charged
    once on exit.

Paper only: sent:false, phone_push:false, no live config/order change, no
phone push of any kind. This module has no push path and imports no push,
network or scanner module.

Usage:
  python watch_list_funded100k_forward.py --once
  python watch_list_funded100k_forward.py --loop --interval 15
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
LOG_PATH = HERE / "logs" / "watch_list_funded100k_forward.log"
PID_PATH = HERE / "funded100k_watch_list.pid"
PASS_RULE_PATH = HERE / "watch_list_funded100k_forward_pass_rule_2026_12_23.md"

BOOK_KEY = "watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180"
MODEL_ID = "funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_paper"
COINS = (
    "XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
    "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD",
)
COIN_RANK = {c: i for i, c in enumerate(COINS)}
PAIRS = {
    "XRPUSD": "XRP/USD", "SOLUSD": "SOL/USD", "HYPEUSD": "HYPE/USD",
    "SUIUSD": "SUI/USD", "AVAXUSD": "AVAX/USD", "UNIUSD": "UNI/USD",
    "ADAUSD": "ADA/USD", "NEARUSD": "NEAR/USD", "TAOUSD": "TAO/USD",
    "TRXUSD": "TRX/USD", "BTCUSD": "BTC/USD", "ETHUSD": "ETH/USD",
    "ZECUSD": "ZEC/USD",
}
LOOP_S = 15.0

STAKE = 100000.0
PRINCIPAL = 100000.0
SLOT_COUNT = 10
SLOT_USD = 10000.0
W_MIN = 24
MOVE_FRAC = 0.025
GOAL_FRAC = 0.05
STOP_FRAC = 0.01
HOLD_MIN = 180
FEE_USD = 1000.0
LOSS_LINE_USD = 97000.0
PAYOUT_TARGET_USD = 124000.0
PAYCHECK_USD = 12000.0
CUSHION_USD = 12000.0
FEE_FALLBACK_PCT = 0.08

SLOT_RULE_TEXT = (
    "10 slots of $10,000; one open trade per coin; at most 10 open trades; "
    "unused slots stay in cash"
)
TIE_RULE_TEXT = (
    "earliest signal bar first; same-bar tie: larger 24m move first, then "
    "funded13 coin order"
)
RULE_TEXT = (
    "13 funded coins 1m: +2.5% close move over 24 minutes; signal on a closed "
    "bar; enter at the next 1m bar open; goal +5%, stop -1.0%, hold 180m "
    "(stop first on a same-bar tie); 10 slots of $10,000, one open trade per "
    "coin; a closed slot re-arms at the next bar open if the signal is still "
    "on; own coin round-trip spread cost from spread_table.json."
)
FUNDED_RULE_TEXT = (
    "Kraken Funded $100,000 from day one; principal $100,000; compound to "
    "+24% ($124,000); take a 12% paycheck ($12,000); keep 12% cushion "
    "($12,000); loss line $3,000 under the start ($97,000); $1,000 fee only "
    "when a challenge is lost and restarted."
)

EXPECTED = {
    "plan": "Kraken Funded $100,000 from day one, 10 slots of $10,000 on 13 coins",
    "source": "Anthony's surviving plan, 2026-12-23",
    "forward_only": True,
    "seeded_from_old_tape": False,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ts_iso(ts) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def log(msg: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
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


def paths_for() -> dict:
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


def stamp(row: dict) -> dict:
    """Force the paper-only flags on a row."""
    row["paper_only"] = True
    row["sent"] = False
    row["phone_push"] = False
    row["live_config_changed"] = False
    return row


def log_event(row: dict) -> None:
    p = paths_for()
    row = dict(row)
    row.setdefault("at", now_iso())
    row.setdefault("book", BOOK_KEY)
    row.setdefault("model_id", MODEL_ID)
    stamp(row)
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
        "# Funded $100,000 10-slot paper-forward pass rule (watch-list path)",
        "",
        f"Written: {now_iso()}. Paper only; sent:false; phone_push:false; no live config change.",
        "",
        "## Book",
        "",
        f"- Book key: `{BOOK_KEY}`",
        f"- Model id: `{MODEL_ID}`",
        f"- Rail: {', '.join(COINS)} (13 funded coins)",
        f"- Tally file: `paper_forward_{BOOK_KEY}_tally.json`",
        f"- State file: `paper_forward_{BOOK_KEY}_state.json`",
        f"- Events file: `paper_forward_{BOOK_KEY}_events.jsonl`",
        "- Runner: `watch_list_funded100k_forward.py --loop`",
        "- Start: newest closed 1m bar on the live feed at first run; forward only; no old tape seed.",
        "",
        "## Rule (surviving plan)",
        "",
        "- Kraken Funded $100,000 from day one; principal $100,000.",
        "- 10 slots of $10,000; one open trade per coin; at most 10 open trades.",
        "- Entry signal: +2.5% close move over 24 minutes on 1m bars "
        "(close[t] >= close[t-24m] * 1.025), using closed bars only.",
        "- Entry: the next 1m bar open for that coin after the signal bar close.",
        f"- Exit: goal +5.0% (entry x 1.05), stop -1.0% (entry x 0.99), "
        f"hold 180 minutes (scan from the entry bar; stop first on a same-bar "
        f"tie; timeout at the close of the 180th minute).",
        "- Re-arm: after a slot's trade closes, the slot waits for the next bar "
        "open; it enters at that bar open only if the +2.5%/24m signal is still "
        "on at the last closed bar; else the slot becomes free.",
        "- Cost: own coin round-trip spread from `spread_table.json`, charged once on exit.",
        "",
        "## Funded rule",
        "",
        "- Payout target: +24% of the $100,000 principal = $124,000.",
        "- Paycheck: 12% of principal = $12,000 on each payout target hit.",
        "- Cushion: keep 12% = $12,000; account continues at $112,000 after the paycheck.",
        "- Loss line: $3,000 under the start = $97,000 (closed balance and worst open mark).",
        "- Fee: $1,000 only when a challenge is lost and restarted at $100,000.",
        "",
        "## Status",
        "",
        "- Recording only: no phone push of any kind. `paper_only:true`, "
        "`sent:false`, `phone_push:false`, `live_config_changed:false` on every row.",
        "- No live rule, bot, collector, scanner, console, Rainforest job or phone push path is changed.",
        "",
    ]
    PASS_RULE_PATH.write_text("\n".join(lines), encoding="utf-8")


def _new_slot(slot_id: int) -> dict:
    row = {
        "slot_id": slot_id,
        "state": "free",
        "coin": None,
        "pair": None,
        "trade_id": None,
        "entry_ts": None,
        "entry_iso": None,
        "entry_px": None,
        "goal_px": None,
        "stop_px": None,
        "goal_pct": GOAL_FRAC * 100.0,
        "stop_pct": STOP_FRAC * 100.0,
        "hold_min": HOLD_MIN,
        "notional_usd": SLOT_USD,
        "signal_bar_ts": None,
        "signal_iso": None,
        "signal_close": None,
        "close_24m_ago": None,
        "move_pct": None,
        "entry_source": None,
        "exit_ts": None,
        "exit_iso": None,
        "exit_px": None,
        "exit_reason": None,
        "exit_outcome": None,
        "rearm_after_ts": None,
        "rearm_after_iso": None,
        "rearm_status": None,
        "rearm_ts": None,
        "rearm_iso": None,
        "rearm_coin": None,
    }
    return stamp(row)


def new_state(latest_ts: int, latest_prices: dict, spreads: dict) -> dict:
    now = time.time()
    return stamp({
        "book": BOOK_KEY,
        "coins": list(COINS),
        "pairs": dict(PAIRS),
        "model_id": MODEL_ID,
        "status": "paper_forward",
        "started_at": now_iso(),
        "started_ts": now,
        "start_bar_ts": int(latest_ts),
        "start_bar_iso": ts_iso(latest_ts),
        "forward_only": True,
        "seeded_from_old_tape": False,
        "last_processed_1m_ts": int(latest_ts),
        "last_check_at": now_iso(),
        "last_prices": dict(latest_prices),
        "spread_rt_pct": dict(spreads),
        "fee_model": "own coin round-trip spread from spread_table.json",
        "fee_round_trip_pct_by_coin": dict(spreads),
        "stake_usd": STAKE,
        "start_balance": STAKE,
        "principal_usd": PRINCIPAL,
        "slot_count": SLOT_COUNT,
        "slot_usd": SLOT_USD,
        "slot_rule": SLOT_RULE_TEXT,
        "tie_rule": TIE_RULE_TEXT,
        "account_balance": STAKE,
        "balance": STAKE,
        "peak_balance": STAKE,
        "worst_balance": STAKE,
        "equity_mark": STAKE,
        "realized_pnl": 0.0,
        "max_drawdown_realised_usd": 0.0,
        "max_drawdown_marked_usd": 0.0,
        "closed_trades": 0,
        "trade_seq": 0,
        "wins": 0,
        "losses": 0,
        "win_rate": None,
        "avg_win_usd": None,
        "avg_loss_usd": None,
        "challenge_no": 1,
        "challenges_started": 1,
        "contests_passed": 0,
        "contests_lost": 0,
        "paychecks_taken": 0,
        "withdrawn_usd": 0.0,
        "cushion_kept_usd": 0.0,
        "cushion_usd": 0.0,
        "fees_paid_usd": 0.0,
        "fee_count": 0,
        "loss_line_usd": LOSS_LINE_USD,
        "payout_target_usd": PAYOUT_TARGET_USD,
        "paycheck_usd": PAYCHECK_USD,
        "cushion_target_usd": CUSHION_USD,
        "slots": [_new_slot(i + 1) for i in range(SLOT_COUNT)],
        "pending_entries": [],
        "last_signal": {},
        "trades": [],
        "counters": {
            "signals_seen": 0,
            "signals_armed": 0,
            "signals_skipped_coin_open": 0,
            "signals_skipped_pending": 0,
            "signals_skipped_no_slot": 0,
            "signals_expired": 0,
            "slot_entries": 0,
            "slot_exits": 0,
            "slot_rearms_on": 0,
            "slot_rearms_off": 0,
            "paychecks": 0,
            "fees": 0,
            "challenge_restarts": 0,
        },
        "settings": {
            "coins": list(COINS),
            "coin_count": len(COINS),
            "slots": SLOT_COUNT,
            "slot_usd": SLOT_USD,
            "window_min": W_MIN,
            "entry_move_pct": MOVE_FRAC * 100.0,
            "goal_pct": GOAL_FRAC * 100.0,
            "stop_pct": STOP_FRAC * 100.0,
            "hold_min": HOLD_MIN,
            "principal_usd": PRINCIPAL,
            "payout_target_usd": PAYOUT_TARGET_USD,
            "paycheck_usd": PAYCHECK_USD,
            "cushion_usd": CUSHION_USD,
            "loss_line_usd": LOSS_LINE_USD,
            "fee_usd": FEE_USD,
            "slot_rule": SLOT_RULE_TEXT,
            "tie_rule": TIE_RULE_TEXT,
            "fee_model": "own coin round-trip spread from spread_table.json",
            "fee_round_trip_pct_by_coin": dict(spreads),
            "entry": "signal on closed bar close; enter at next 1m bar open",
            "exit": "goal +5%, stop -1.0%, hold 180m; stop first on same-bar tie",
            "rearm": "next bar open after close, only if +2.5%/24m signal still on",
            "funded_rule": FUNDED_RULE_TEXT,
        },
        "rule_text": RULE_TEXT,
        "funded_rule_text": FUNDED_RULE_TEXT,
        "expected": EXPECTED,
        "open_position": None,
        "open_positions": [],
    })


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
    state["open_positions"] = open_positions(state)
    state["open_position"] = _open_summary(state.get("open_positions") or [])
    state["balance"] = float(state.get("account_balance") or 0.0)
    state["cushion_usd"] = max(0.0, float(state.get("account_balance") or 0.0) - PRINCIPAL)
    write_json(paths_for()["state"], state)


def open_positions(state: dict) -> list[dict]:
    return [s for s in (state.get("slots") or []) if s.get("state") == "open"]


def _open_summary(positions: list[dict]):
    if not positions:
        return None
    p = positions[0]
    out = dict(p)
    out["side"] = "BUY"
    out["pair"] = p.get("pair") or PAIRS.get(p.get("coin"), p.get("coin"))
    out["entry"] = p.get("entry_px")
    out["open_count"] = len(positions)
    return stamp(out)


def _slot_for(state: dict, slot_id: int) -> dict | None:
    for s in state.get("slots") or []:
        if int(s.get("slot_id") or 0) == int(slot_id):
            return s
    return None


def _coin_open(state: dict, coin: str) -> bool:
    return any(s.get("state") == "open" and s.get("coin") == coin
               for s in state.get("slots") or [])


def _pending_for_coin(state: dict, coin: str) -> dict | None:
    for p in state.get("pending_entries") or []:
        if p.get("coin") == coin:
            return p
    return None


def open_position(state: dict, slot: dict, bar: dict, entry_px: float,
                  signal_info: dict, source: str, spreads: dict) -> None:
    coin = signal_info.get("coin") or slot.get("rearm_coin") or slot.get("coin")
    if not coin or entry_px is None or entry_px <= 0:
        return
    ts = int(bar["ts"])
    entry_px = float(entry_px)
    fee_pct = float(spreads.get(coin) or FEE_FALLBACK_PCT)
    slot_id = int(slot.get("slot_id") or 0) or 1
    state["trade_seq"] = int(state.get("trade_seq") or 0) + 1
    trade_id = int(state["trade_seq"])
    slot.clear()
    slot.update(_new_slot(slot_id))
    stamp(slot)
    slot.update({
        "state": "open",
        "coin": coin,
        "pair": PAIRS.get(coin, coin),
        "trade_id": trade_id,
        "entry_ts": ts,
        "entry_iso": ts_iso(ts),
        "entry_px": round(entry_px, 10),
        "goal_px": round(entry_px * (1.0 + GOAL_FRAC), 10),
        "stop_px": round(entry_px * (1.0 - STOP_FRAC), 10),
        "notional_usd": SLOT_USD,
        "signal_bar_ts": signal_info.get("signal_bar_ts"),
        "signal_iso": signal_info.get("signal_iso")
        or (ts_iso(signal_info["signal_bar_ts"]) if signal_info.get("signal_bar_ts") else None),
        "signal_close": signal_info.get("signal_close"),
        "close_24m_ago": signal_info.get("close_24m_ago"),
        "move_pct": signal_info.get("move_pct"),
        "entry_source": source,
        "fee_round_trip_pct": fee_pct,
        "bars_held": 0,
        "timeout_ts": ts + HOLD_MIN * 60,
        "timeout_iso": ts_iso(ts + HOLD_MIN * 60),
    })
    stamp(slot)
    state["counters"]["slot_entries"] = int(
        (state.get("counters") or {}).get("slot_entries") or 0) + 1
    log_event({
        "event": "slot_entry",
        "slot_id": slot["slot_id"],
        "trade_id": trade_id,
        "coin": coin,
        "pair": slot["pair"],
        "entry_source": source,
        "signal_bar_ts": slot.get("signal_bar_ts"),
        "signal_iso": slot.get("signal_iso"),
        "signal_close": slot.get("signal_close"),
        "close_24m_ago": slot.get("close_24m_ago"),
        "move_pct": slot.get("move_pct"),
        "entry_ts": slot["entry_ts"],
        "entry_iso": slot["entry_iso"],
        "entry_px": slot["entry_px"],
        "goal_pct": GOAL_FRAC * 100.0,
        "goal_px": slot["goal_px"],
        "stop_pct": STOP_FRAC * 100.0,
        "stop_px": slot["stop_px"],
        "hold_min": HOLD_MIN,
        "notional_usd": SLOT_USD,
        "slot_state": "open",
        "slot_rule": SLOT_RULE_TEXT,
    })
    log(f"ENTRY slot={slot['slot_id']} {coin} source={source} price={entry_px:.10g} "
        f"goal={slot['goal_px']:.10g} stop={slot['stop_px']:.10g} "
        f"signal={slot['signal_iso']} entry={slot['entry_iso']}")


def close_position(state: dict, slot: dict, exit_px: float, exit_ts: int,
                   reason: str, outcome: str) -> dict | None:
    coin = slot.get("coin")
    entry_px = float(slot.get("entry_px") or 0.0)
    if not coin or entry_px <= 0:
        return None
    notional = float(slot.get("notional_usd") or SLOT_USD)
    balance_before = float(state.get("account_balance") or STAKE)
    fee_pct = float(slot.get("fee_round_trip_pct") or FEE_FALLBACK_PCT)
    fee_rt = fee_pct / 100.0
    exit_px = float(exit_px)
    gross_pct = exit_px / entry_px - 1.0
    gross = notional * gross_pct
    cost = notional * fee_rt
    net = gross - cost
    balance_after = balance_before + net
    hold_minutes = round((int(exit_ts) - int(slot.get("entry_ts") or exit_ts)) / 60.0, 2)
    trade = stamp({
        "event": "trade_closed",
        "trade_id": slot.get("trade_id"),
        "slot_id": slot.get("slot_id"),
        "book": BOOK_KEY,
        "model_id": MODEL_ID,
        "coin": coin,
        "pair": PAIRS.get(coin, coin),
        "entry_source": slot.get("entry_source"),
        "signal_bar_ts": slot.get("signal_bar_ts"),
        "signal_iso": slot.get("signal_iso"),
        "signal_close": slot.get("signal_close"),
        "close_24m_ago": slot.get("close_24m_ago"),
        "move_pct": slot.get("move_pct"),
        "entry_ts": int(slot.get("entry_ts") or 0),
        "entry_iso": slot.get("entry_iso"),
        "entry_px": round(entry_px, 10),
        "goal_pct": GOAL_FRAC * 100.0,
        "goal_px": round(float(slot.get("goal_px") or 0.0), 10),
        "stop_pct": STOP_FRAC * 100.0,
        "stop_px": round(float(slot.get("stop_px") or 0.0), 10),
        "exit_ts": int(exit_ts),
        "exit_iso": ts_iso(exit_ts),
        "exit_px": round(exit_px, 10),
        "reason": reason,
        "outcome": outcome,
        "hold_minutes": hold_minutes,
        "bars_held": int(slot.get("bars_held") or 0),
        "notional_usd": round(notional, 2),
        "slot_rule": SLOT_RULE_TEXT,
        "fee_round_trip_pct": fee_pct,
        "cost_usd": round(cost, 6),
        "gross_pnl": round(gross, 6),
        "net_pnl": round(net, 6),
        "net_result_usd": round(net, 2),
        "net_pct": round((gross_pct - fee_rt) * 100.0, 4),
        "balance_before": round(balance_before, 4),
        "balance_after": round(balance_after, 4),
        "rearm_after_ts": int(exit_ts) + 60,
        "rearm_after_iso": ts_iso(int(exit_ts) + 60),
    })
    state["account_balance"] = balance_after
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
        float(state.get("max_drawdown_realised_usd") or 0.0),
        max(0.0, peak - balance_after))
    state["worst_balance"] = min(float(state.get("worst_balance") or STAKE), balance_after)
    state["trades"] = list(state.get("trades") or []) + [trade]
    state["counters"]["slot_exits"] = int(
        (state.get("counters") or {}).get("slot_exits") or 0) + 1
    slot.update({
        "state": "rearm_pending",
        "exit_ts": int(exit_ts),
        "exit_iso": ts_iso(exit_ts),
        "exit_px": round(exit_px, 10),
        "exit_reason": reason,
        "exit_outcome": outcome,
        "rearm_after_ts": int(exit_ts) + 60,
        "rearm_after_iso": ts_iso(int(exit_ts) + 60),
        "rearm_status": "pending",
        "rearm_coin": coin,
        "rearm_ts": None,
        "rearm_iso": None,
    })
    # Keep the last trade's exit values on the slot row.
    stamp(slot)
    log_event({
        "event": "slot_exit",
        "slot_id": slot.get("slot_id"),
        "trade_id": trade.get("trade_id"),
        "coin": coin,
        "pair": PAIRS.get(coin, coin),
        "entry_ts": trade.get("entry_ts"),
        "entry_iso": trade.get("entry_iso"),
        "entry_px": trade.get("entry_px"),
        "goal_px": trade.get("goal_px"),
        "stop_px": trade.get("stop_px"),
        "exit_ts": trade.get("exit_ts"),
        "exit_iso": trade.get("exit_iso"),
        "exit_px": trade.get("exit_px"),
        "reason": reason,
        "outcome": outcome,
        "hold_minutes": hold_minutes,
        "notional_usd": trade.get("notional_usd"),
        "cost_usd": trade.get("cost_usd"),
        "gross_pnl": trade.get("gross_pnl"),
        "net_pnl": trade.get("net_pnl"),
        "net_result_usd": trade.get("net_result_usd"),
        "balance_before": trade.get("balance_before"),
        "balance_after": trade.get("balance_after"),
        "rearm_after_ts": trade.get("rearm_after_ts"),
        "rearm_after_iso": trade.get("rearm_after_iso"),
        "slot_state": "rearm_pending",
    })
    log(f"EXIT slot={slot.get('slot_id')} {coin} {outcome} {reason} "
        f"price={exit_px:.10g} net=${net:+.2f} bal=${balance_after:.2f} "
        f"rearm_after={ts_iso(int(exit_ts) + 60)}")
    return trade


def _process_rearms(state: dict, ts: int, bars: dict, spreads: dict) -> None:
    """At a bar open, re-arm closed slots if the +2.5%/24m signal is still on."""
    last_sig = state.get("last_signal") or {}
    for slot in state.get("slots") or []:
        if slot.get("state") != "rearm_pending":
            continue
        after = int(slot.get("rearm_after_ts") or 0)
        if ts < after:
            continue
        coin = slot.get("rearm_coin") or slot.get("coin")
        bar = bars.get(coin) if coin else None
        if bar is None:
            # Wait for the next real bar open for this coin.
            continue
        sig = last_sig.get(coin) or {}
        still_on = bool(sig.get("on")) and sig.get("bar_ts") is not None
        slot["rearm_status"] = "signal_on" if still_on else "signal_off"
        if not still_on:
            slot.update({
                "state": "free",
                "coin": None,
                "pair": None,
                "rearm_status": "signal_off",
                "rearm_ts": int(ts),
                "rearm_iso": ts_iso(ts),
            })
            stamp(slot)
            state["counters"]["slot_rearms_off"] = int(
                (state.get("counters") or {}).get("slot_rearms_off") or 0) + 1
            log_event({
                "event": "slot_rearm",
                "slot_id": slot.get("slot_id"),
                "coin": coin,
                "pair": PAIRS.get(coin, coin),
                "armed": False,
                "reason": "signal off",
                "rearm_bar_ts": int(ts),
                "rearm_bar_iso": ts_iso(ts),
                "last_signal": sig,
                "slot_state": "free",
            })
            continue
        if _coin_open(state, coin):
            slot.update({"state": "free", "rearm_status": "coin_already_open",
                         "rearm_ts": int(ts), "rearm_iso": ts_iso(ts)})
            stamp(slot)
            continue
        sig_info = {
            "coin": coin,
            "signal_bar_ts": sig.get("bar_ts"),
            "signal_iso": sig.get("bar_iso"),
            "signal_close": sig.get("close"),
            "close_24m_ago": sig.get("close_24m_ago"),
            "move_pct": sig.get("move_pct"),
        }
        slot["rearm_status"] = "armed"
        slot["rearm_ts"] = int(ts)
        slot["rearm_iso"] = ts_iso(ts)
        state["counters"]["slot_rearms_on"] = int(
            (state.get("counters") or {}).get("slot_rearms_on") or 0) + 1
        entry = float(bar.get("open") or 0.0)
        log_event({
            "event": "slot_rearm",
            "slot_id": slot.get("slot_id"),
            "coin": coin,
            "pair": PAIRS.get(coin, coin),
            "armed": True,
            "reason": "signal still on at next bar open",
            "rearm_bar_ts": int(ts),
            "rearm_bar_iso": ts_iso(ts),
            "rearm_price": round(entry, 10),
            "last_signal": sig,
            "slot_state": "open",
        })
        open_position(state, slot, bar, entry, sig_info, "rearm", spreads)
        slot.update({
            "rearm_ts": int(ts),
            "rearm_iso": ts_iso(ts),
            "rearm_status": "armed",
            "rearm_coin": coin,
        })
        stamp(slot)


def _process_pending_entries(state: dict, ts: int, bars: dict,
                             spreads: dict) -> None:
    """Fill queued signals at this bar open, earliest signal first."""
    pending = list(state.get("pending_entries") or [])
    if not pending:
        return
    for p in pending:
        if int(p.get("enter_after_ts") or 0) > int(ts):
            continue
        coin = p.get("coin")
        bar = bars.get(coin)
        if bar is None:
            continue
        state["pending_entries"].remove(p)
        if _coin_open(state, coin):
            state["counters"]["signals_skipped_coin_open"] = int(
                (state.get("counters") or {}).get("signals_skipped_coin_open") or 0) + 1
            continue
        sig = (state.get("last_signal") or {}).get(coin) or {}
        if not sig.get("on") or sig.get("bar_ts") is None:
            state["counters"]["signals_expired"] = int(
                (state.get("counters") or {}).get("signals_expired") or 0) + 1
            log_event({
                "event": "signal_expired",
                "coin": coin,
                "pair": PAIRS.get(coin, coin),
                "signal_bar_ts": p.get("signal_bar_ts"),
                "signal_iso": p.get("signal_iso"),
                "signal_close": p.get("signal_close"),
                "reason": "signal off at next bar open",
                "entry_bar_ts": int(ts),
                "entry_bar_iso": ts_iso(ts),
            })
            continue
        free = [s for s in state.get("slots") or [] if s.get("state") == "free"]
        if not free:
            state["counters"]["signals_skipped_no_slot"] = int(
                (state.get("counters") or {}).get("signals_skipped_no_slot") or 0) + 1
            log_event({
                "event": "signal_skipped_no_slot",
                "coin": coin,
                "pair": PAIRS.get(coin, coin),
                "signal_bar_ts": p.get("signal_bar_ts"),
                "signal_iso": p.get("signal_iso"),
                "signal_close": p.get("signal_close"),
                "entry_bar_ts": int(ts),
                "entry_bar_iso": ts_iso(ts),
                "reason": "all 10 slots are in use",
            })
            continue
        slot = free[0]
        sig_info = {
            "coin": coin,
            "signal_bar_ts": p.get("signal_bar_ts"),
            "signal_iso": p.get("signal_iso"),
            "signal_close": p.get("signal_close"),
            "close_24m_ago": p.get("close_24m_ago"),
            "move_pct": p.get("move_pct"),
        }
        open_position(state, slot, bar, float(bar.get("open") or 0.0),
                      sig_info, "signal", spreads)


def _mark_equity_low(state: dict, ts: int, bars: dict) -> float:
    """Worst open-mark equity at this bar's low plus closed balance."""
    equity = float(state.get("account_balance") or 0.0)
    for slot in open_positions(state):
        bar = bars.get(slot.get("coin"))
        entry = float(slot.get("entry_px") or 0.0)
        notional = float(slot.get("notional_usd") or SLOT_USD)
        fee_rt = float(slot.get("fee_round_trip_pct") or FEE_FALLBACK_PCT) / 100.0
        if entry <= 0:
            continue
        low = float(bar.get("low")) if bar is not None and bar.get("low") is not None else entry
        equity += notional * min(0.0, (low / entry - 1.0) - fee_rt)
    return equity


def take_paycheck(state: dict, ts: int, balance_before: float) -> None:
    """Contest pass / payout target reached: paycheck 12%, keep 12% cushion."""
    balance_after = balance_before - PAYCHECK_USD
    state["account_balance"] = balance_after
    state["balance"] = balance_after
    state["contests_passed"] = int(state.get("contests_passed") or 0) + 1
    state["paychecks_taken"] = int(state.get("paychecks_taken") or 0) + 1
    state["withdrawn_usd"] = float(state.get("withdrawn_usd") or 0.0) + PAYCHECK_USD
    state["cushion_kept_usd"] = float(state.get("cushion_kept_usd") or 0.0) + CUSHION_USD
    cushion_before = max(0.0, balance_before - PRINCIPAL)
    cushion_after = max(0.0, balance_after - PRINCIPAL)
    state["cushion_usd"] = cushion_after
    state["counters"]["paychecks"] = int(
        (state.get("counters") or {}).get("paychecks") or 0) + 1
    payout_no = int(state.get("paychecks_taken") or 0)
    log_event({
        "event": "contest_pass",
        "challenge_no": int(state.get("challenge_no") or 1),
        "payout_no": payout_no,
        "target_usd": PAYOUT_TARGET_USD,
        "balance_before": round(balance_before, 4),
        "balance_after": round(balance_after, 4),
        "principal_usd": PRINCIPAL,
        "reason": "+24% of the $100,000 principal reached",
    })
    log_event({
        "event": "paycheck",
        "challenge_no": int(state.get("challenge_no") or 1),
        "payout_no": payout_no,
        "amount_usd": PAYCHECK_USD,
        "percent_of_principal": 12.0,
        "balance_before": round(balance_before, 4),
        "balance_after": round(balance_after, 4),
        "withdrawn_total_usd": round(float(state.get("withdrawn_usd") or 0.0), 4),
        "ts": int(ts),
        "iso": ts_iso(ts),
    })
    log_event({
        "event": "cushion_move",
        "challenge_no": int(state.get("challenge_no") or 1),
        "payout_no": payout_no,
        "target_usd": CUSHION_USD,
        "cushion_before_usd": round(cushion_before, 4),
        "cushion_after_usd": round(cushion_after, 4),
        "cushion_kept_total_usd": round(float(state.get("cushion_kept_usd") or 0.0), 4),
        "balance_after": round(balance_after, 4),
        "reason": "keep 12% cushion above the $100,000 principal",
    })
    log(f"CONTEST PASS payout={payout_no} balance=${balance_before:.2f} -> "
        f"${balance_after:.2f} paycheck=${PAYCHECK_USD:.2f} cushion=${cushion_after:.2f}")


def fail_challenge(state: dict, ts: int, bars: dict, equity_low: float) -> None:
    """Loss line hit: close open slots, charge $1,000 fee, restart at $100,000."""
    old_challenge = int(state.get("challenge_no") or 1)
    # Close any open slots at this bar's close (or entry if no bar).
    for slot in list(open_positions(state)):
        bar = bars.get(slot.get("coin"))
        exit_px = float(bar.get("close")) if bar is not None and bar.get("close") else float(slot.get("entry_px") or 0.0)
        close_position(state, slot, exit_px, ts, "loss_line", "loss_line")
    balance_at_loss = float(state.get("account_balance") or 0.0)
    state["worst_balance"] = min(float(state.get("worst_balance") or STAKE),
                                 equity_low, balance_at_loss)
    state["fees_paid_usd"] = float(state.get("fees_paid_usd") or 0.0) + FEE_USD
    state["fee_count"] = int(state.get("fee_count") or 0) + 1
    state["contests_lost"] = int(state.get("contests_lost") or 0) + 1
    state["counters"]["fees"] = int((state.get("counters") or {}).get("fees") or 0) + 1
    state["counters"]["challenge_restarts"] = int(
        (state.get("counters") or {}).get("challenge_restarts") or 0) + 1
    log_event({
        "event": "fee",
        "challenge_no": old_challenge,
        "amount_usd": FEE_USD,
        "reason": "challenge lost and restarted",
        "balance_at_loss": round(balance_at_loss, 4),
        "equity_low": round(float(equity_low), 4),
        "loss_line_usd": LOSS_LINE_USD,
        "fees_paid_total_usd": round(float(state.get("fees_paid_usd") or 0.0), 4),
        "ts": int(ts),
        "iso": ts_iso(ts),
    })
    # Clear all slots and pending work for the fresh challenge.
    for slot in state.get("slots") or []:
        sid = int(slot.get("slot_id") or 0)
        slot.clear()
        slot.update(_new_slot(sid))
        stamp(slot)
    state["pending_entries"] = []
    state["account_balance"] = STAKE
    state["balance"] = STAKE
    state["equity_mark"] = STAKE
    state["challenge_no"] = old_challenge + 1
    state["challenges_started"] = int(state.get("challenges_started") or 1) + 1
    log_event({
        "event": "challenge_restart",
        "from_challenge_no": old_challenge,
        "challenge_no": int(state["challenge_no"]),
        "start_balance": STAKE,
        "principal_usd": PRINCIPAL,
        "fee_usd": FEE_USD,
        "ts": int(ts),
        "iso": ts_iso(ts),
    })
    log(f"CHALLENGE LOST #{old_challenge} equity_low=${equity_low:.2f} "
        f"fee=${FEE_USD:.2f} -> restart #{state['challenge_no']} ${STAKE:.2f}")


def step_bar(state: dict, ts: int, bars: dict, close_24m: dict,
             spreads: dict) -> None:
    """Process one closed 1m timestamp for the 13 funded coins."""
    ts = int(ts)
    # 1. At the bar open: re-arm closed slots first, then fill queued signals.
    _process_rearms(state, ts, bars, spreads)
    _process_pending_entries(state, ts, bars, spreads)

    # 2. Exits for every open slot, including a same-bar entry (stop first).
    for slot in list(open_positions(state)):
        coin = slot.get("coin")
        bar = bars.get(coin)
        if bar is None:
            continue
        entry_ts = int(slot.get("entry_ts") or ts)
        if ts < entry_ts:
            continue
        low = float(bar["low"])
        high = float(bar["high"])
        close_px = float(bar["close"])
        slot["bars_held"] = int(slot.get("bars_held") or 0) + 1
        idx = (ts - entry_ts) // 60
        hit_stop = low <= float(slot.get("stop_px") or 0.0) + 1e-12
        hit_goal = high >= float(slot.get("goal_px") or 0.0) - 1e-12
        if hit_stop:
            close_position(state, slot, float(slot["stop_px"]), ts, "stop", "stop")
        elif hit_goal:
            close_position(state, slot, float(slot["goal_px"]), ts, "goal", "goal")
        elif idx >= HOLD_MIN or ts >= int(slot.get("timeout_ts") or 0):
            close_position(state, slot, close_px, ts, "time", "time")

    # 3. Funded rules on closed balance and worst open mark.
    while float(state.get("account_balance") or 0.0) >= PAYOUT_TARGET_USD:
        take_paycheck(state, ts, float(state.get("account_balance") or 0.0))
    equity_low = _mark_equity_low(state, ts, bars)
    state["equity_mark"] = equity_low
    state["max_drawdown_marked_usd"] = max(
        float(state.get("max_drawdown_marked_usd") or 0.0),
        max(0.0, float(state.get("peak_balance") or STAKE) - equity_low))
    state["worst_balance"] = min(float(state.get("worst_balance") or STAKE), equity_low)
    if equity_low <= LOSS_LINE_USD or float(state.get("account_balance") or 0.0) <= LOSS_LINE_USD:
        fail_challenge(state, ts, bars, equity_low)

    # 4. Record the last closed-bar signal and queue new signals for next open.
    for coin, bar in bars.items():
        if coin not in PAIRS:
            continue
        c = float(bar["close"])
        prev24 = close_24m.get(coin)
        on = bool(prev24 is not None and prev24 > 0
                  and c >= float(prev24) * (1.0 + MOVE_FRAC) - 1e-12)
        move_pct = round((c / float(prev24) - 1.0) * 100.0, 4) if on or (
            prev24 is not None and prev24 > 0) else None
        state.setdefault("last_signal", {})[coin] = stamp({
            "coin": coin,
            "pair": PAIRS[coin],
            "bar_ts": ts,
            "bar_iso": ts_iso(ts),
            "close": round(c, 10),
            "close_24m_ago": round(float(prev24), 10) if prev24 else None,
            "move_pct": move_pct,
            "on": on,
        })
        if on:
            state["counters"]["signals_seen"] = int(
                (state.get("counters") or {}).get("signals_seen") or 0) + 1
            if _coin_open(state, coin):
                state["counters"]["signals_skipped_coin_open"] = int(
                    (state.get("counters") or {}).get("signals_skipped_coin_open") or 0) + 1
                continue
            if _pending_for_coin(state, coin):
                state["counters"]["signals_skipped_pending"] = int(
                    (state.get("counters") or {}).get("signals_skipped_pending") or 0) + 1
                continue
            pending = stamp({
                "coin": coin,
                "pair": PAIRS[coin],
                "signal_bar_ts": ts,
                "signal_iso": ts_iso(ts),
                "signal_close": round(c, 10),
                "close_24m_ago": round(float(prev24), 10),
                "move_pct": move_pct,
                "enter_after_ts": ts + 60,
                "enter_after_iso": ts_iso(ts + 60),
                "created_at": now_iso(),
            })
            state.setdefault("pending_entries", []).append(pending)
            state["counters"]["signals_armed"] = int(
                (state.get("counters") or {}).get("signals_armed") or 0) + 1
            log_event({
                "event": "signal_armed",
                "coin": coin,
                "pair": PAIRS[coin],
                "signal_bar_ts": ts,
                "signal_iso": ts_iso(ts),
                "close": round(c, 10),
                "close_24m_ago": round(float(prev24), 10),
                "move_pct": move_pct,
                "enter_after_ts": ts + 60,
                "enter_after_iso": ts_iso(ts + 60),
                "reason": "+2.5% close move over 24 minutes; enter at next 1m bar open",
            })

    # Sort pending entries deterministically for the next bar open.
    state["pending_entries"] = sorted(
        state.get("pending_entries") or [],
        key=lambda p: (int(p.get("signal_bar_ts") or 0),
                       -float(p.get("move_pct") or 0.0),
                       COIN_RANK.get(p.get("coin"), 99)),
    )
    state["last_processed_1m_ts"] = ts


def build_tally(state: dict) -> dict:
    trades = list(state.get("trades") or [])
    n = len(trades)
    nets = [float(t.get("net_pnl") or 0.0) for t in trades]
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x <= 0]
    now = time.time()
    days = max(1e-9, (now - float(state.get("started_ts") or now)) / 86400.0)
    bal = float(state.get("account_balance") or STAKE)
    positions = open_positions(state)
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
    slots = [stamp(dict(s)) for s in (state.get("slots") or [])]
    tally = stamp({
        "generated_at": now_iso(),
        "tally_written_at": now_iso(),
        "kind": "watch_list_funded100k_10slot_paper_forward_tally",
        "book": BOOK_KEY,
        "coins": list(COINS),
        "pairs": dict(PAIRS),
        "tie_order": list(COINS),
        "model_id": MODEL_ID,
        "status": state.get("status"),
        "paper_forward_path": "watch-list path",
        "forward_only": True,
        "seeded_from_old_tape": False,
        "tally_file": p["tally"].name,
        "state_file": p["state"].name,
        "events_file": p["events"].name,
        "started_at": state.get("started_at"),
        "started_ts": state.get("started_ts"),
        "start_bar_ts": state.get("start_bar_ts"),
        "start_bar_iso": state.get("start_bar_iso"),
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
        "fee_model": state.get("fee_model"),
        "fee_round_trip_pct_by_coin": state.get("fee_round_trip_pct_by_coin"),
        "stake_usd": STAKE,
        "principal_usd": PRINCIPAL,
        "slot_count": SLOT_COUNT,
        "slot_usd": SLOT_USD,
        "slot_rule": SLOT_RULE_TEXT,
        "tie_rule": TIE_RULE_TEXT,
        "start_balance": float(state.get("start_balance") or STAKE),
        "balance": round(bal, 2),
        "account_balance": round(bal, 2),
        "peak_balance": round(float(state.get("peak_balance") or STAKE), 2),
        "worst_balance": round(float(state.get("worst_balance") or STAKE), 2),
        "equity_mark": round(float(state.get("equity_mark") or bal), 2),
        "realized_pnl": round(float(state.get("realized_pnl") or 0.0), 2),
        "max_drawdown_realised_usd": round(
            float(state.get("max_drawdown_realised_usd") or 0.0), 2),
        "max_drawdown_marked_usd": round(
            float(state.get("max_drawdown_marked_usd") or 0.0), 2),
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
        "challenge_no": int(state.get("challenge_no") or 1),
        "challenges_started": int(state.get("challenges_started") or 1),
        "contests_passed": int(state.get("contests_passed") or 0),
        "contests_lost": int(state.get("contests_lost") or 0),
        "paychecks_taken": int(state.get("paychecks_taken") or 0),
        "withdrawn_usd": round(float(state.get("withdrawn_usd") or 0.0), 2),
        "cushion_kept_usd": round(float(state.get("cushion_kept_usd") or 0.0), 2),
        "cushion_usd": round(max(0.0, bal - PRINCIPAL), 2),
        "fees_paid_usd": round(float(state.get("fees_paid_usd") or 0.0), 2),
        "fee_count": int(state.get("fee_count") or 0),
        "net_after_fees_usd": round(
            float(state.get("withdrawn_usd") or 0.0)
            - float(state.get("fees_paid_usd") or 0.0), 2),
        "loss_line_usd": LOSS_LINE_USD,
        "payout_target_usd": PAYOUT_TARGET_USD,
        "paycheck_usd": PAYCHECK_USD,
        "cushion_target_usd": CUSHION_USD,
        "rule_text": RULE_TEXT,
        "funded_rule_text": FUNDED_RULE_TEXT,
        "settings": state.get("settings"),
        "expected": EXPECTED,
        "counters": dict(state.get("counters") or {}),
        "slots": slots,
        "open_positions": [stamp(dict(x)) for x in positions],
        "open_position": _open_summary(positions),
        "pending_entries": [stamp(dict(x)) for x in (state.get("pending_entries") or [])],
        "last_signal": state.get("last_signal") or {},
        "trades": [stamp(dict(t)) for t in trades],
        "recent_trades": [stamp(dict(t)) for t in trades[-20:]],
    })
    return tally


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


def cycle(now_ts: float | None = None):
    """One forward cycle: start on the newest closed bar, then process only new bars."""
    ensure_pass_rule_doc()
    p = paths_for()
    try:
        p["hb"].parent.mkdir(exist_ok=True)
        p["hb"].write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass
    spreads = cost_pcts()
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        now = float(now_ts if now_ts is not None else time.time())
        cutoff = ((int(now) - 60) // 60) * 60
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
                "reason": ("paper forward Kraken Funded $100,000 10-slot book "
                           "started on the watch-list path at the newest closed "
                           "1m bar; forward only; no old tape seed; recording "
                           "only; paper only; sent:false; phone_push:false; "
                           "no live config change"),
                "status": "paper_forward",
                "coins": list(COINS),
                "slot_count": SLOT_COUNT,
                "slot_usd": SLOT_USD,
                "start_balance": STAKE,
                "principal_usd": PRINCIPAL,
                "settings": state["settings"],
                "expected": EXPECTED,
                "start_bar_ts": latest_ts,
                "start_bar_iso": ts_iso(latest_ts),
                "started_at": state["started_at"],
                "slots": state["slots"],
            })
            log(f"start {BOOK_KEY} coins={len(COINS)} slots={SLOT_COUNT}x${SLOT_USD:.0f} "
                f"balance=${STAKE:.0f} at={state['started_at']} "
                f"last_bar={ts_iso(latest_ts)}")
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
                        if int(bar["ts"]) <= last_ts:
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
                log(f"funded $100k paper loop already running pid={old}; exiting")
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
                        f"bal=${t['balance']:.2f} open={len(t.get('open_positions') or [])} "
                        f"slots_free={sum(1 for s in (t.get('slots') or []) if s.get('state') == 'free')} "
                        f"trades={t['closed_trades']} checks={t.get('paychecks_taken')} "
                        f"fees=${t.get('fees_paid_usd'):.0f} "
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
            "start_bar_iso": t.get("start_bar_iso") if t else None,
            "tally_file": t.get("tally_file") if t else None,
            "balance": t.get("balance") if t else None,
            "slot_count": SLOT_COUNT,
            "closed_trades": t.get("closed_trades") if t else None,
        }, indent=2))


if __name__ == "__main__":
    main()
