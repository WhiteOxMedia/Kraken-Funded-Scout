"""Paper-only forward books for three Scout watch-list survivors.

Books (fresh $1,000 each, no compounding, paper only):
  watchpath_uni_p100_w180_c30   UNIUSD  push $1.00, 180m window, rule trail 0.5%, 30% confidence
  watchpath_ondo_p050_w60_c40   ONDOUSD push $0.50,  60m window, rule trail (none), 40% confidence, THIN
  watchpath_sol_p100_w120_notrail SOLUSD push $1.00, 120m window, NO trail, confidence floor off

The path is the same Scout watch-list path the console uses:
  closed rule signal -> green-light confidence check -> watch row at signal price
  -> wait on 5m bars until net PnL reaches the push figure inside the window
  -> enter at push time and push price
  -> fixed goal / rule or no trail / rule stop / hold cap, 5% risk size.

Read-only Kraken 1m cache DB; no orders; sent:false; phone_push:false;
no live config or live book change. Separate PID, logs, heartbeat, state,
events, and tally files from the eight running family_rel books.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
for p in (str(HERE), str(LIVE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import family_relatives_2026_12_21 as fr  # noqa: E402
import new_coins_gate_fix_2026_12_21 as gf  # noqa: E402
from family_rel_paper_books import load_dense_1m, resample_chart, pid_alive  # noqa: E402
import spread_table as st  # noqa: E402
from config import TradingConfig  # noqa: E402
from strategy import disable_deep_analysis, evaluate_strategy  # noqa: E402

DB_PATH = Path(os.environ.get("PAPER_FORWARD_DB")
               or r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
LOG_PATH = HERE / "logs" / "watch_list_paper_books.log"
PID_PATH = HERE / "watch_list_paper_books.pid"
TALLY_ALL_PATH = HERE / "watch_list_paper_books_tally.json"
PASS_RULE_PATH = HERE / "watch_list_forward_pass_rule_2026_12_21.md"

STAKE = 1000.0
RISK_PCT = 0.05                     # same 5% risk sizing as the sweep
LOOP_S = 15.0
DENVER = ZoneInfo("America/Denver")


def rotation_window_min(ts):
    """Console rotation window at this timestamp: 4h Denver blocks, 60-180m."""
    dt = datetime.fromtimestamp(int(ts), DENVER)
    mins_left = (4 - (dt.hour % 4)) * 60 - dt.minute
    return float(min(180.0, max(60.0, float(mins_left))))
MIN_CLOSED_TRADES = 20
CONSECUTIVE_LOSS_LIMIT = 3
LOOKBACK_HOURS = 252                # enough for 200h console confidence + rule history

BOOKS = {
    "watchpath_uni_p100_w180_c30": {
        "coin": "UNIUSD", "pair": "UNI/USD", "relative": 5,
        "model_id": "watchpath_uni_p100_w180_c30_paper",
        "chart": "1h", "chart_minutes": 60, "bar_minutes": 5,
        "hold_hours": 12, "hold_bars5": 144, "spacing_chart_bars": 13,
        "params": {"threshold": 0.009, "bar": "1h"},
        "goal": 0.02, "trail": 0.005, "trail_mode": "rule",
        "push_usd": 1.00, "window_min": 180, "conf_floor": 30.0,
        "thin": False,
        "setting": ("push $1.00, 180m window, rule trail 0.5%, 30% confidence; "
                    "1h rise-dip-rise hump 0.9%, goal 2%, stop dip low, hold 12h, 5% risk"),
        "entry_rule": ("On each closed 1h bar: rise-dip-rise hump at 0.9% "
                       "(same relative-5 rule). Add watch row at signal close if "
                       "console confidence >= 30%. Push when watch net reaches $1.00; "
                       "enter at push price inside 180m, else no trade."),
        "exit_rule": ("Fixed goal +2%; rule trail 0.5% under high after +0.5%; "
                      "stop = dip bar low x 0.999; max hold 12h; 5% risk size."),
        "backtest": {"tune_net": 28.18, "tune_n": 13, "test_net": 115.17,
                     "test_n": 29, "shuffle_max": 107.76, "shuffle_test_n": 29},
    },
    "watchpath_ondo_p050_w60_c40": {
        "coin": "ONDOUSD", "pair": "ONDO/USD", "relative": 6,
        "model_id": "watchpath_ondo_p050_w60_c40_paper",
        "chart": "5m", "chart_minutes": 5, "bar_minutes": 5,
        "hold_hours": 1, "hold_bars5": 12, "spacing_chart_bars": 13,
        "params": {"spike": 0.02, "pullback": 0.008, "bar": "5m"},
        "goal": 0.03, "trail": None, "trail_mode": "rule",
        "push_usd": 0.50, "window_min": 60, "conf_floor": 40.0,
        "thin": True,
        "thin_reason": "Backtest had only 1 test trade; treat as thin until proven.",
        "setting": ("push $0.50, 60m window, rule trail (none), 40% confidence; "
                    "5m spike 2% / pullback 0.8%, goal 3%, stop pullback low, hold 60m, 5% risk; THIN"),
        "entry_rule": ("On each closed 5m bar: spike up 2% in last 6 bars, pullback "
                       "0.8% (relative-6 rule). Add watch row at signal close if "
                       "console confidence >= 40%. Push when watch net reaches $0.50; "
                       "enter at push price inside 60m, else no trade."),
        "exit_rule": ("Fixed goal +3%; rule trail is none; stop = pullback low x 0.999; "
                      "max hold 60m; 5% risk size."),
        "backtest": {"tune_net": 26.98, "tune_n": 2, "test_net": 18.98,
                     "test_n": 1, "shuffle_max": 15.73, "shuffle_test_n": 1},
    },
    "watchpath_sol_p100_w120_notrail": {
        "coin": "SOLUSD", "pair": "SOL/USD", "relative": 2,
        "model_id": "watchpath_sol_p100_w120_notrail_paper",
        "chart": "1h", "chart_minutes": 60, "bar_minutes": 5,
        "hold_hours": 24, "hold_bars5": 288, "spacing_chart_bars": 25,
        "params": {"trend": "1d up", "dip": 0.01, "trigger": "hl", "bar": "1h"},
        "goal": 0.03, "trail": None, "trail_mode": "none",
        "push_usd": 1.00, "window_min": 120, "conf_floor": None,
        "thin": False,
        "setting": ("push $1.00, 120m window, NO trail, confidence floor off; "
                    "1h 1d up dip 1% first higher low, goal 3%, stop pullback low, hold 24h, 5% risk"),
        "entry_rule": ("On each closed 1h bar: 1d trend up, prior hour high dipped "
                       "1%, first higher low (relative-2 rule). No confidence floor. "
                       "Add watch row at signal close; push when watch net reaches $1.00; "
                       "enter at push price inside 120m, else no trade."),
        "exit_rule": ("Fixed goal +3%; NO trail (passing variant; the rule trail failed); "
                      "stop = pullback low x 0.999; max hold 24h; 5% risk size."),
        "backtest": {"tune_net": 274.87, "tune_n": 83, "test_net": 235.19,
                     "test_n": 73, "shuffle_max": 187.57, "shuffle_test_n": 73},
    },
}

_CONF_CFG = None


def _conf_cfg():
    global _CONF_CFG
    if _CONF_CFG is None:
        cfg = TradingConfig()
        cfg.candle_interval = 60
        cfg.lookback_candles = 200
        cfg.min_confidence = 0.0
        _CONF_CFG = cfg
    return _CONF_CFG


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ts_iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%SZ} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def paths_for(book_key):
    return {
        "state": HERE / f"paper_forward_{book_key}_state.json",
        "events": HERE / f"paper_forward_{book_key}_events.jsonl",
        "tally": HERE / f"paper_forward_{book_key}_tally.json",
        "hb": HERE / "logs" / f"paper_forward_{book_key}.hb",
        "log": HERE / "logs" / f"paper_forward_{book_key}.log",
    }


def write_json(path, doc):
    tmp = str(path) + ".tmp"
    Path(tmp).write_text(json.dumps(doc, indent=1, ensure_ascii=False),
                         encoding="utf-8")
    Path(tmp).replace(path)


def log_event(book_key, row):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    row = dict(row)
    row.setdefault("at", now_iso())
    row.setdefault("book", book_key)
    row.setdefault("coin", cfg["coin"])
    row.setdefault("model_id", cfg["model_id"])
    row.setdefault("relative", cfg["relative"])
    row["paper_only"] = True
    row["sent"] = False
    row["phone_push"] = False
    row["live_config_changed"] = False
    with open(p["events"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")


def forward_pass_rule(cfg):
    b = cfg["backtest"]
    bench = float(b["shuffle_max"]) / float(b["shuffle_test_n"])
    return {
        "text": ("Pass only when ALL are true after at least 20 closed trades: "
                 "(1) both halves of the closed trades pay (first floor(n/2) trades "
                 "net > 0 and remaining trades net > 0); (2) the book's net per "
                 "closed trade beats the 20-shuffle test maximum per trade from "
                 "its backtest. Any 3 consecutive losing closed trades moves the "
                 "book to watch-list only with no size (watch_only=true, "
                 "size_enabled=false) until manually reset."),
        "min_closed_trades": MIN_CLOSED_TRADES,
        "halves": "first floor(n/2) closed trades vs remaining closed trades; both net > 0",
        "shuffle_benchmark_per_trade": round(bench, 4),
        "shuffle_benchmark_source": ("backtest 20-shuffle test max / backtest test trade count"),
        "backtest_shuffle_max_usd": b["shuffle_max"],
        "backtest_shuffle_test_n": b["shuffle_test_n"],
        "consecutive_loss_limit": CONSECUTIVE_LOSS_LIMIT,
        "watch_only_action": "watch list only, no size (no new position opens)",
    }


def ensure_pass_rule_doc():
    lines = [
        "# Watch-list forward paper books — pass rule written before first trade",
        "",
        f"Written: {now_iso()}. Paper only; sent:false; phone_push:false; no live config change.",
        "",
        "## Forward pass rule (same for all books)",
        "",
        "A book **passes only if all three are true**:",
        "",
        f"1. It has at least **{MIN_CLOSED_TRADES} closed trades**.",
        "2. **Both halves pay**: split the closed trades at floor(n/2). Net PnL of the first half "
        "must be > 0 and net PnL of the second half must be > 0.",
        "3. **It beats its shuffle**: the book's net PnL per closed trade must be greater than "
        "the 20-shuffle test maximum per trade from its own backtest variant.",
        "",
        "A book that closes **3 losing trades in a row** goes to **watch-list only, no size** "
        "(`watch_only=true`, `size_enabled=false`). Later signals are watched but no position "
        "is opened until the book is manually reset.",
        "",
        "The shuffle benchmark is scaled per trade so the 20-trade forward floor is compared "
        "with the shuffle on the same unit: backtest 20-shuffle test maximum divided by the "
        "backtest test trade count.",
        "",
        "## Books and pre-written benchmarks",
        "",
        "| Book key | Coin | Push | Window | Trail | Confidence floor | Thin | Shuffle max (backtest) | Backtest test trades | Shuffle benchmark per trade |",
        "|---|---|---:|---:|---|---:|---|---:|---:|---:|",
    ]
    for key, cfg in BOOKS.items():
        rule = forward_pass_rule(cfg)
        if cfg["trail_mode"] == "none":
            trail = "none"
        elif cfg.get("partial_at_goal"):
            trail = f"half at goal, trail {cfg['trail']*100:g}%"
        else:
            trail = "rule " + (f"{cfg['trail']*100:g}%" if cfg["trail"] else "(none)")
        conf = "off" if cfg["conf_floor"] is None else f"{cfg['conf_floor']:.0f}%"
        win = ("console rotation" if cfg.get("window_min") is None
               else f"{cfg['window_min']}m")
        lines.append(
            f"| `{key}` | {cfg['coin']} | ${cfg['push_usd']:.2f} | {win} | "
            f"{trail} | {conf} | {'YES' if cfg['thin'] else 'no'} | "
            f"${cfg['backtest']['shuffle_max']:.2f} | {cfg['backtest']['shuffle_test_n']} | "
            f"${rule['shuffle_benchmark_per_trade']:.4f} |")
    if any(str(c.get("entry_family") or "") == "champion_mover"
           for c in BOOKS.values()):
        start_note = (
            "Each book gets a fresh $1,000 start balance. Champion mover books use "
            "0.08% contest round-trip cost; exits and stops are the selected survivor "
            "setting (racer active exits, fixed goal/stop/hold, or variant 2 half at "
            "goal plus trail on the rest). Variant 2 books also use the selected "
            "per-coin cooldown. Position size is 5% risk notional capped at $1,000.")
    else:
        start_note = (
            "Each book gets a fresh $1,000 start balance. Trades use the fixed goal exit at 5% risk "
            "notional (`min($1000, $50 / stop_fraction)`) and the live contest pair spread cost.")
    lines.extend([
        "",
        "## Start",
        "",
        start_note,
        "Runner loop and heartbeat are 15 seconds, the same as the eight running family books. "
        "This runner uses its own PID, state, event, tally, heartbeat, and log files; the eight "
        "running books are not touched.",
        "",
        "The console does not read these paper books. Live score is in each "
        f"`paper_forward_<key>_tally.json` and the combined `{TALLY_ALL_PATH.name}`.",
        "",
    ])
    PASS_RULE_PATH.write_text("\n".join(lines), encoding="utf-8")


def console_confidence_from_1m(bars1m, signal_close_ts):
    """Console strategy confidence on the last 200 1h candles.

    Matches the sweep: console strategy.evaluate_strategy, 1h candles,
    flat volume (the backtest tapes carried no volume).
    """
    disable_deep_analysis()
    cfg = _conf_cfg()
    ts = bars1m["TS"].astype(np.int64)
    mask = ts < int(signal_close_ts)
    if not mask.any():
        return 0.0
    n = int(mask.sum())
    idx_hour = (ts[:n] // 3600) * 3600
    starts = np.r_[0, np.nonzero(np.diff(idx_hour))[0] + 1]
    ends = np.r_[starts[1:], n] - 1
    OO = bars1m["O"][:n][starts]
    OH = np.maximum.reduceat(bars1m["H"][:n], starts)
    OL = np.minimum.reduceat(bars1m["L"][:n], starts)
    OC = bars1m["C"][:n][ends]
    if len(OC) < 30:
        return 0.0
    lo = max(0, len(OC) - 200)
    o = OO[lo:].astype(float); h = OH[lo:].astype(float)
    l = OL[lo:].astype(float); c = OC[lo:].astype(float)
    df = pd.DataFrame({"open": o, "high": h, "low": l, "close": c,
                       "volume": np.ones(len(c), dtype=float)})
    try:
        sig = evaluate_strategy(df, cfg)
        return round(float(sig.confidence), 2)
    except Exception:
        return 0.0


def rt_frac_for(cfg):
    if cfg.get("fee_rt_pct") is not None:
        return float(cfg["fee_rt_pct"]) / 100.0
    return float(st.roundtrip_pct(cfg["pair"])) / 100.0


def push_thr(cfg, watch_entry):
    return watch_entry * (1.0 + (float(cfg["push_usd"]) + STAKE * rt_frac_for(cfg)) / STAKE)


def new_state(book_key, con, latest):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    now = time.time()
    last_price = None
    last_5m_ts = 0
    start = ((int(latest) - LOOKBACK_HOURS * 3600) // 3600) * 3600
    b1 = load_dense_1m(con, cfg["coin"], start, int(latest))
    if b1 is not None:
        b5 = resample_chart(b1, 5)
        if b5 is not None and len(b5["TS"]):
            last_5m_ts = int(b5["TS"][-1])
            last_price = float(b5["C"][-1])
    rt_pct = rt_frac_for(cfg) * 100.0
    state = {
        "book": book_key,
        "coin": cfg["coin"],
        "pair": cfg["pair"],
        "relative": cfg["relative"],
        "model_id": cfg["model_id"],
        "status": "paper_forward",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "contest_pair_spread",
        "fee_round_trip_pct": rt_pct,
        "fee_side_pct": rt_pct / 2.0,
        "fee_label": "contest pair round-trip spread (contest_account.pnl_net_usd)",
        "stake_usd": STAKE,
        "risk_pct": RISK_PCT,
        "start_balance": STAKE,
        "balance": STAKE,
        "realized_pnl": 0.0,
        "closed_trades": 0,
        "wins": 0,
        "losses": 0,
        "loss_streak": 0,
        "max_loss_streak": 0,
        "watch_only": False,
        "size_enabled": True,
        "watch_only_reason": None,
        "chart": cfg["chart"],
        "params": cfg["params"],
        "setting": cfg["setting"],
        "rule": cfg["setting"],
        "entry_rule": cfg["entry_rule"],
        "exit_rule": cfg["exit_rule"],
        "goal": cfg["goal"],
        "trail": cfg["trail"],
        "trail_mode": cfg["trail_mode"],
        "horizon_bars": cfg["hold_bars5"],
        "hold_hours": cfg["hold_hours"],
        "push_usd": cfg["push_usd"],
        "window_min": cfg["window_min"],
        "conf_floor": cfg["conf_floor"],
        "thin": bool(cfg["thin"]),
        "thin_reason": cfg.get("thin_reason"),
        "pass_rule": forward_pass_rule(cfg),
        "started_at": now_iso(),
        "started_ts": now,
        "last_5m_bar_ts": last_5m_ts,
        "last_candidate_chart_ts": None,
        "last_live_1m_ts": int(latest),
        "last_price": last_price,
        "last_check_at": now_iso(),
        "open": None,
        "watch": None,
        "cooldown_until_ts": 0,
        "cooldown_min": int(cfg.get("cooldown_min") or 0),
        "partial_at_goal": bool(cfg.get("partial_at_goal")),
        "trades": [],
        "skipped_active": 0,
        "skipped_cooldown": 0,
        "rejected_conf": 0,
        "no_push": 0,
        "watch_added": 0,
    }
    write_json(p["state"], state)
    log_event(book_key, {
        "event": "start",
        "reason": ("paper forward watch-list book started on live Kraken 1m feed; "
                   "paper only; no phone push; no live rule change"),
        "status": "paper_forward",
        "start_balance": STAKE,
        "stake_usd": STAKE,
        "thin": bool(cfg["thin"]),
        "thin_reason": cfg.get("thin_reason"),
        "settings": {"push_usd": cfg["push_usd"], "window_min": cfg["window_min"],
                     "trail_mode": cfg["trail_mode"], "trail": cfg["trail"],
                     "conf_floor": cfg["conf_floor"],
                     "cooldown_min": int(cfg.get("cooldown_min") or 0),
                     "partial_at_goal": bool(cfg.get("partial_at_goal"))},
        "pass_rule": forward_pass_rule(cfg),
        "started_at": state["started_at"],
        "last_price": last_price,
        "last_closed_5m_bar_ts": last_5m_ts,
    })
    win_txt = ("console" if cfg.get("window_min") is None
               else f"{cfg['window_min']}m")
    log(f"start {book_key} {cfg['coin']} push=${cfg['push_usd']:.2f} "
        f"window={win_txt} trail={cfg['trail_mode']} "
        f"conf={cfg['conf_floor']} balance=${STAKE:.0f}")
    return state


def load_state(book_key):
    p = paths_for(book_key)
    try:
        s = json.loads(p["state"].read_text(encoding="utf-8"))
        if isinstance(s, dict) and s.get("model_id") == BOOKS[book_key]["model_id"]:
            return s
    except Exception:
        pass
    return None


def save_state(book_key, state):
    state["last_check_at"] = now_iso()
    write_json(paths_for(book_key)["state"], state)


def close_trade(book_key, state, pos, exit_px, exit_ts, reason, outcome):
    cfg = BOOKS[book_key]
    entry_px = float(pos["entry_px"])
    rt_frac = float(state["fee_round_trip_pct"]) / 100.0
    notional = float(pos["notional_usd"])
    partial_done = bool(pos.get("partial_done"))
    if partial_done:
        partial_px = float(pos["partial_px"])
        gross_pct = 0.5 * (partial_px / entry_px - 1.0) + 0.5 * (exit_px / entry_px - 1.0)
    else:
        partial_px = None
        gross_pct = exit_px / entry_px - 1.0
    gross = notional * gross_pct
    cost = notional * rt_frac
    net = gross - cost
    trade_id = pos["trade_id"]
    trade = {
        "trade_id": trade_id,
        "coin": cfg["coin"],
        "book": book_key,
        "model_id": cfg["model_id"],
        "relative": cfg["relative"],
        "entry_ts": int(pos["entry_ts"]),
        "entry_iso": ts_iso(pos["entry_ts"]),
        "exit_ts": int(exit_ts),
        "exit_iso": ts_iso(exit_ts),
        "entry_px": round(entry_px, 10),
        "exit_px": round(float(exit_px), 10),
        "notional_usd": round(notional, 2),
        "watch_size_usd": float(pos.get("watch_size_usd") or STAKE),
        "gross_pnl": round(gross, 6),
        "cost_usd": round(cost, 6),
        "net_pnl": round(net, 6),
        "net_result_usd": round(net, 2),
        "outcome": outcome,
        "exit_reason": reason,
        "partial_at_goal": bool(cfg.get("partial_at_goal")),
        "partial_done": partial_done,
        "partial_px": round(partial_px, 10) if partial_px is not None else None,
        "partial_iso": ts_iso(pos["partial_ts"]) if pos.get("partial_ts") else None,
        "partial_ts": int(pos["partial_ts"]) if pos.get("partial_ts") else None,
        "bars_held": int(pos.get("bars_held") or 0),
        "stop_px": round(float(pos.get("stop_px") or pos["stop0"]), 10),
        "goal_pct": cfg["goal"],
        "trail_mode": cfg["trail_mode"],
        "push_usd": cfg["push_usd"],
        "window_min": cfg["window_min"],
        "conf_floor": cfg["conf_floor"],
        "console_conf": pos.get("console_conf"),
        "push_ts": int(pos.get("push_ts") or pos["entry_ts"]),
        "push_price": round(float(pos["entry_px"]), 10),
        "watch_entry": round(float(pos.get("watch_entry") or entry_px), 10),
        "push_net_usd": pos.get("push_net_usd"),
        "push_minutes": pos.get("push_minutes"),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
    }
    state["balance"] = float(state["balance"]) + net
    state["realized_pnl"] = float(state["realized_pnl"]) + net
    state["closed_trades"] = int(state["closed_trades"]) + 1
    if net > 0:
        state["wins"] = int(state["wins"]) + 1
        state["loss_streak"] = 0
    else:
        state["losses"] = int(state["losses"]) + 1
        state["loss_streak"] = int(state.get("loss_streak") or 0) + 1
        state["max_loss_streak"] = max(int(state.get("max_loss_streak") or 0),
                                       int(state["loss_streak"]))
    state["trades"].append(trade)
    state["open"] = None
    log_event(book_key, {
        "event": "exit",
        "trade_id": trade_id,
        "entry_ts": trade["entry_ts"], "entry_iso": trade["entry_iso"],
        "exit_ts": trade["exit_ts"], "exit_iso": trade["exit_iso"],
        "entry_px": trade["entry_px"], "exit_px": trade["exit_px"],
        "notional_usd": trade["notional_usd"],
        "partial_done": trade["partial_done"], "partial_px": trade["partial_px"],
        "partial_iso": trade["partial_iso"],
        "gross_pnl": trade["gross_pnl"], "cost_usd": trade["cost_usd"],
        "net_pnl": trade["net_pnl"], "net_result_usd": trade["net_result_usd"],
        "balance_after": round(float(state["balance"]), 4),
        "outcome": outcome, "reason": reason, "bars_held": trade["bars_held"],
        "loss_streak": state["loss_streak"],
        "watch_only": state["watch_only"],
    })
    log(f"exit {book_key} {cfg['coin']} {outcome} {reason} "
        f"net=${net:+.2f} bal=${state['balance']:.2f} "
        f"entry={trade['entry_iso']} exit={trade['exit_iso']}")
    if int(state["loss_streak"]) >= CONSECUTIVE_LOSS_LIMIT and not state["watch_only"]:
        state["watch_only"] = True
        state["size_enabled"] = False
        state["status"] = "watch_only"
        state["watch_only_reason"] = f"{CONSECUTIVE_LOSS_LIMIT} consecutive losing trades"
        log_event(book_key, {
            "event": "watch_only",
            "reason": state["watch_only_reason"],
            "loss_streak": state["loss_streak"],
            "action": "watch list only, no size; no new position opens until manual reset",
        })
        log(f"WATCH-ONLY {book_key} {cfg['coin']} after {state['loss_streak']} losses")


def check_exit(pos, bar, cfg):
    """Return (exit_px, outcome, reason) or None. Same ordering as the sweep."""
    if int(bar["ts"]) <= int(pos["entry_bar_open_ts"]):
        return None
    pos["bars_held"] = int(pos.get("bars_held") or 0) + 1
    entry = float(pos["entry_px"])
    stop0 = float(pos["stop0"])
    trail = cfg["trail"]
    level = stop0
    if pos.get("trail_active"):
        level = max(stop0, float(pos["trail_px"]))
    O, H, L, C = (float(bar["O"]), float(bar["H"]),
                  float(bar["L"]), float(bar["C"]))
    if L <= level:
        px = min(O, level)
        why = "trail" if pos.get("trail_active") and float(pos["trail_px"]) > stop0 * 1.0000001 else "stop"
        pos["stop_px"] = level
        return px, "trail" if why == "trail" else "stop", f"{why} hit"
    target = entry * (1.0 + cfg["goal"]) if cfg["goal"] else None
    if target is not None and H >= target:
        px = max(O, target)
        return px, "goal", f"goal hit +{cfg['goal']*100:g}%"
    if H > float(pos["high"]):
        pos["high"] = H
    if trail is not None and float(pos["high"]) >= entry * (1.0 + float(trail)):
        pos["trail_active"] = True
        pos["trail_px"] = max(float(pos.get("trail_px") or stop0),
                              float(pos["high"]) * (1.0 - float(trail)))
    if int(pos["bars_held"]) >= int(cfg["hold_bars5"]):
        return C, "timeout", f"hold cap {cfg['hold_hours']}h"
    return None


def check_exit_partial(pos, bar, cfg):
    """Variant 2 exit: stop, sell half at goal, trail rest by cfg trail.

    Returns None (hold), ("partial", partial_px), ("partial_exit", partial_px,
    exit_px, outcome, reason), or ("exit", exit_px, outcome, reason).
    """
    if int(bar["ts"]) <= int(pos["entry_bar_open_ts"]):
        return None
    pos["bars_held"] = int(pos.get("bars_held") or 0) + 1
    entry = float(pos["entry_px"])
    stop0 = float(pos["stop0"])
    O, H, L, C = (float(bar["O"]), float(bar["H"]),
                  float(bar["L"]), float(bar["C"]))
    partial_done = bool(pos.get("partial_done"))
    if partial_done:
        level = max(stop0, float(pos.get("trail_px") or stop0))
    else:
        level = stop0
    if L <= level:
        px = min(O, level)
        if partial_done:
            trail_hit = float(pos.get("trail_px") or 0.0) > stop0 * 1.0000001
            return ("exit", px, "goal+trail" if trail_hit else "goal+stop",
                    "trail hit after half at goal" if trail_hit else "stop hit after half at goal")
        return ("exit", px, "stop", "stop hit")
    if not partial_done:
        target = entry * (1.0 + float(cfg["goal"]))
        if H >= target:
            partial_px = max(O, target)
            pos["partial_done"] = True
            pos["partial_px"] = partial_px
            pos["partial_ts"] = int(bar.get("exit_ts") or int(bar["ts"]) + 300)
            pos["remaining_frac"] = 0.5
            pos["high"] = max(float(pos.get("high") or entry), H)
            tr = float(cfg["trail"])
            pos["trail_active"] = True
            pos["trail_px"] = max(stop0, float(pos["high"]) * (1.0 - tr))
            if int(pos["bars_held"]) >= int(cfg["hold_bars5"]):
                return ("partial_exit", partial_px, C, "goal+timeout",
                        f"half at goal +{cfg['goal']*100:g}%, rest hold cap {cfg['hold_hours']}h")
            return ("partial", partial_px)
    elif H > float(pos.get("high") or entry):
        pos["high"] = H
        pos["trail_px"] = max(stop0, H * (1.0 - float(cfg["trail"])))
    if int(pos["bars_held"]) >= int(cfg["hold_bars5"]):
        return ("exit", C, "goal+timeout" if partial_done else "timeout",
                f"hold cap {cfg['hold_hours']}h")
    return None


def champion_mover_signal(chart, cfg):
    """Champion mover signal on closed 5m bars (paper only).

    Direction up: 6h close-to-close move >= t6 and 5m move >= t5.
    Direction dip: 6h move <= -t6 and 5m move <= -t5.
    """
    p = cfg.get("params") or {}
    direction = str(p.get("direction") or "up").lower()
    t6 = float(p.get("t6") or 0.02)
    t5 = float(p.get("t5") or 0.0005)
    C = chart["C"]
    OK = chart["OK"]
    n = len(C)
    sig = np.zeros(n, dtype=bool)
    if n <= 72:
        return sig
    valid = OK[72:] & OK[71:-1] & OK[:-72]
    valid &= np.isfinite(C[72:]) & np.isfinite(C[71:-1]) & np.isfinite(C[:-72])
    valid &= (C[72:] > 0) & (C[71:-1] > 0) & (C[:-72] > 0)
    r6 = np.zeros(n, dtype=float)
    r5 = np.zeros(n, dtype=float)
    r6[72:] = C[72:] / C[:-72] - 1.0
    r5[72:] = C[72:] / C[71:-1] - 1.0
    if direction == "dip":
        sig[72:] = valid & (r6[72:] <= -t6 + 1e-12) & (r5[72:] <= -t5 + 1e-12)
    else:
        sig[72:] = valid & (r6[72:] >= t6 - 1e-12) & (r5[72:] >= t5 - 1e-12)
    return sig


def process_new_5m(book_key, state, bars5, bars1m):
    cfg = BOOKS[book_key]
    chart = bars5 if cfg["chart"] == "5m" else gf.bars_for_chart(bars5, "1h")
    if cfg.get("entry_family") == "champion_mover":
        sig = champion_mover_signal(chart, cfg)
        stop_arr = np.full(len(chart["C"]), np.nan)
    else:
        try:
            sig_cfg = gf.build_cfg(cfg["relative"], cfg["chart"], chart,
                                   dict(cfg["params"]))
            sig = sig_cfg["sig"] & chart["OK"]
            stop_arr = sig_cfg["stop_at_sig"]
        except Exception as exc:
            log(f"signal config error {book_key}: {type(exc).__name__}: {exc}")
            sig = np.zeros(len(chart["C"]), dtype=bool)
            stop_arr = np.full(len(chart["C"]), np.nan)
    chart_sec = int(cfg["chart_minutes"]) * 60
    close_to_idx = {int(t) + chart_sec: i for i, t in enumerate(chart["TS"])}
    bar_sec = 300
    new_idx = np.nonzero(bars5["TS"].astype(np.int64) > int(state.get("last_5m_bar_ts") or 0))[0]
    if len(new_idx) == 0:
        state["last_live_1m_ts"] = int(bars1m["TS"][-1]) if bars1m is not None else state.get("last_live_1m_ts")
        return False
    changed = False
    for bi in new_idx:
        bar_open = int(bars5["TS"][bi])
        bar_close = bar_open + bar_sec
        bar = {"ts": bar_open, "exit_ts": bar_close,
               "O": float(bars5["O"][bi]), "H": float(bars5["H"][bi]),
               "L": float(bars5["L"][bi]), "C": float(bars5["C"][bi]),
               "OK": bool(bars5["OK"][bi])}

        # 1. Manage an open position on this closed 5m bar.
        pos = state.get("open")
        if pos is not None:
            if cfg.get("partial_at_goal"):
                res = check_exit_partial(pos, bar, cfg)
                if res is not None:
                    if res[0] == "partial":
                        partial_px = float(res[1])
                        log_event(book_key, {
                            "event": "partial_exit",
                            "trade_id": pos["trade_id"],
                            "partial_ts": int(pos["partial_ts"]),
                            "partial_iso": ts_iso(pos["partial_ts"]),
                            "partial_px": round(partial_px, 10),
                            "fraction": 0.5,
                            "reason": f"half sold at goal +{cfg['goal']*100:g}%; rest trails {cfg['trail']*100:g}%",
                            "trail_px": round(float(pos.get("trail_px") or 0.0), 10),
                        })
                        log(f"partial {book_key} {cfg['coin']} half@goal px={partial_px:.10g} "
                            f"trail={pos.get('trail_px'):.10g}")
                    else:
                        if res[0] == "partial_exit":
                            partial_px = float(res[1]); exit_px = float(res[2])
                            outcome = res[3]; reason = res[4]
                            log_event(book_key, {
                                "event": "partial_exit",
                                "trade_id": pos["trade_id"],
                                "partial_ts": int(pos["partial_ts"]),
                                "partial_iso": ts_iso(pos["partial_ts"]),
                                "partial_px": round(partial_px, 10),
                                "fraction": 0.5,
                                "reason": f"half sold at goal +{cfg['goal']*100:g}%; rest hold cap",
                            })
                        else:
                            exit_px = float(res[1]); outcome = res[2]; reason = res[3]
                        close_trade(book_key, state, pos, exit_px, bar_close, reason, outcome)
            else:
                res = check_exit(pos, bar, cfg)
                if res is not None:
                    exit_px, outcome, reason = res
                    close_trade(book_key, state, pos, exit_px, bar_close, reason, outcome)

        # 2. Manage the active watch row while flat.
        if state.get("open") is None and state.get("watch") is not None:
            w = state["watch"]
            if bar_open >= int(w["add_ts"]) and bar_open < int(w["expire_ts"]):
                thr = float(w["thr_price"])
                O, H = bar["O"], bar["H"]
                push_px = None
                push_offset = 0.0
                if O >= thr:
                    push_px = O
                elif H >= thr and H > O:
                    push_px = min(max(thr, O), H)
                    push_offset = max(0.0, min(300.0, (thr - O) / (H - O) * 300.0))
                elif H >= thr:
                    push_px = thr
                if push_px is not None:
                    push_ts = bar_open + int(round(push_offset))
                    push_net = STAKE * (push_px / float(w["entry"]) - 1.0) - STAKE * (float(state["fee_round_trip_pct"]) / 100.0)
                    if not state.get("size_enabled", True):
                        log_event(book_key, {
                            "event": "watch_only_push_skipped",
                            "watch_added_ts": w["add_ts"],
                            "push_ts": push_ts, "push_iso": ts_iso(push_ts),
                            "push_price": round(push_px, 10),
                            "reason": "watch_only: no size; signal stays on watch list",
                        })
                        state["watch"] = None
                        state["no_push"] = int(state.get("no_push") or 0) + 1
                    else:
                        entry_px = float(push_px)
                        if cfg.get("stop_pct") is not None:
                            stop_px = entry_px * (1.0 - float(cfg["stop_pct"]))
                        else:
                            stop_px = float(w.get("stop_px") or 0.0)
                            if not np.isfinite(stop_px) or stop_px <= 0:
                                stop_px = entry_px * 0.95
                        stop_frac = (entry_px - stop_px) / entry_px if entry_px > 0 else 0.0
                        notional = (min(STAKE, (RISK_PCT * STAKE) / stop_frac)
                                    if stop_frac > 1e-6 else STAKE)
                        pos = {
                            "trade_id": f"{book_key}:{int(push_ts)}",
                            "signal_bar_ts": int(w["signal_bar_ts"]),
                            "signal_close": float(w["entry"]),
                            "watch_added_ts": int(w["add_ts"]),
                            "watch_entry": float(w["entry"]),
                            "push_ts": int(push_ts),
                            "entry_ts": int(push_ts),
                            "entry_bar_open_ts": bar_open,
                            "entry_px": entry_px,
                            "stop0": stop_px,
                            "stop_px": stop_px,
                            "high": entry_px,
                            "trail_active": False,
                            "trail_px": stop_px,
                            "bars_held": 0,
                            "notional_usd": notional,
                            "watch_size_usd": STAKE,
                            "push_net_usd": round(push_net, 2),
                            "push_minutes": round((push_ts - int(w["add_ts"])) / 60.0, 2),
                            "console_conf": w.get("console_conf"),
                        }
                        state["open"] = pos
                        state["watch"] = None
                        state["cooldown_until_ts"] = (
                            int(push_ts) + int(cfg.get("cooldown_min") or 0) * 60)
                        log_event(book_key, {
                            "event": "buy",
                            "trade_id": pos["trade_id"],
                            "signal_ts": pos["signal_bar_ts"],
                            "signal_iso": ts_iso(pos["signal_bar_ts"]),
                            "watch_added_ts": pos["watch_added_ts"],
                            "watch_added_iso": ts_iso(pos["watch_added_ts"]),
                            "watch_entry": round(float(w["entry"]), 10),
                            "push_ts": pos["push_ts"],
                            "push_iso": ts_iso(pos["push_ts"]),
                            "push_price": round(entry_px, 10),
                            "push_net_usd": pos["push_net_usd"],
                            "push_minutes": pos["push_minutes"],
                            "entry_ts": pos["entry_ts"],
                            "entry_iso": ts_iso(pos["entry_ts"]),
                            "entry_px": round(entry_px, 10),
                            "stop_px": round(stop_px, 10),
                            "notional_usd": round(notional, 2),
                            "watch_size_usd": STAKE,
                            "conf_floor": cfg["conf_floor"],
                            "console_conf": pos["console_conf"],
                            "balance_after": round(float(state["balance"]), 4),
                            "reason": ("watch row reached push figure inside window; "
                                       "BUY at push time and push price"),
                            "rule": cfg["setting"],
                        })
                        log(f"buy {book_key} {cfg['coin']} push={ts_iso(push_ts)} "
                            f"px={entry_px:.10g} stop={stop_px:.10g} notional=${notional:.2f} "
                            f"push_net=${push_net:.2f}")
                elif bar_close >= int(w["expire_ts"]):
                    state["watch"] = None
                    state["no_push"] = int(state.get("no_push") or 0) + 1
                    log_event(book_key, {
                        "event": "watch_expire",
                        "watch_added_ts": w["add_ts"],
                        "watch_added_iso": ts_iso(w["add_ts"]),
                        "expire_ts": w["expire_ts"],
                        "expire_iso": ts_iso(w["expire_ts"]),
                        "reason": "no push inside window; no trade",
                    })
            elif bar_close >= int(w["expire_ts"]):
                state["watch"] = None
                state["no_push"] = int(state.get("no_push") or 0) + 1
                log_event(book_key, {
                    "event": "watch_expire",
                    "watch_added_ts": w["add_ts"],
                    "watch_added_iso": ts_iso(w["add_ts"]),
                    "expire_ts": w["expire_ts"],
                    "expire_iso": ts_iso(w["expire_ts"]),
                    "reason": "no push inside window; no trade",
                })

        # 3. New green-light signal on a chart bar that closed at this 5m close.
        idx = close_to_idx.get(bar_close)
        if idx is not None and bar_close > float(state.get("started_ts") or 0):
            chart_ts = int(chart["TS"][idx])
            spacing_sec = int(cfg["spacing_chart_bars"]) * chart_sec
            last_cand = state.get("last_candidate_chart_ts")
            is_spaced = (last_cand is None or
                         chart_ts - int(last_cand) >= spacing_sec)
            cd_min = int(cfg.get("cooldown_min") or 0)
            cd_until = int(state.get("cooldown_until_ts") or 0)
            cd_blocked = bool(cd_min > 0 and bar_close < cd_until)
            if bool(sig[idx]) and is_spaced and cd_blocked:
                state["skipped_cooldown"] = int(state.get("skipped_cooldown") or 0) + 1
                log_event(book_key, {
                    "event": "signal_skipped_cooldown",
                    "signal_ts": chart_ts, "signal_iso": ts_iso(chart_ts),
                    "cooldown_min": cd_min, "cooldown_until_ts": cd_until,
                    "cooldown_until_iso": ts_iso(cd_until),
                    "reason": "signal arrived inside per-coin cooldown; no watch row",
                })
            if bool(sig[idx]) and is_spaced and not cd_blocked:
                state["last_candidate_chart_ts"] = chart_ts
                if state.get("open") is not None or state.get("watch") is not None:
                    state["skipped_active"] = int(state.get("skipped_active") or 0) + 1
                    log_event(book_key, {
                        "event": "signal_skipped_active",
                        "signal_ts": chart_ts, "signal_iso": ts_iso(chart_ts),
                        "reason": "position or watch row already active",
                    })
                else:
                    conf = None
                    if cfg["conf_floor"] is not None:
                        conf = console_confidence_from_1m(bars1m, bar_close)
                    if cfg["conf_floor"] is not None and float(conf) < float(cfg["conf_floor"]):
                        state["rejected_conf"] = int(state.get("rejected_conf") or 0) + 1
                        log_event(book_key, {
                            "event": "signal_rejected",
                            "signal_ts": chart_ts, "signal_iso": ts_iso(chart_ts),
                            "console_conf": conf,
                            "conf_floor": cfg["conf_floor"],
                            "reason": "console green-light confidence below book floor; no watch row",
                        })
                        log(f"reject {book_key} {cfg['coin']} bar={ts_iso(chart_ts)} "
                            f"conf={conf:.1f} < {cfg['conf_floor']:.1f}")
                    else:
                        entry = float(chart["C"][idx])
                        if cfg.get("stop_pct") is not None:
                            stop_px = entry * (1.0 - float(cfg["stop_pct"]))
                        else:
                            stop_px = float(stop_arr[idx])
                            if not np.isfinite(stop_px) or stop_px <= 0:
                                stop_px = entry * 0.95
                        if cfg.get("window_min") is None:
                            window_m = rotation_window_min(bar_close)
                        else:
                            window_m = float(cfg["window_min"])
                        watch = {
                            "signal_bar_ts": chart_ts,
                            "entry": entry,
                            "add_ts": bar_close,
                            "expire_ts": bar_close + int(round(window_m * 60)),
                            "stop_px": stop_px,
                            "thr_price": push_thr(cfg, entry),
                            "push_usd": cfg["push_usd"],
                            "window_min": window_m,
                            "window_cap_min": cfg.get("window_min"),
                            "conf_floor": cfg["conf_floor"],
                            "console_conf": conf,
                            "size_enabled": bool(state.get("size_enabled", True)),
                            "created_at": now_iso(),
                        }
                        state["watch"] = watch
                        state["watch_added"] = int(state.get("watch_added") or 0) + 1
                        log_event(book_key, {
                            "event": "watch_add",
                            "signal_ts": chart_ts,
                            "signal_iso": ts_iso(chart_ts),
                            "watch_entry": round(entry, 10),
                            "stop_px": round(stop_px, 10),
                            "expire_ts": watch["expire_ts"],
                            "expire_iso": ts_iso(watch["expire_ts"]),
                            "push_usd": cfg["push_usd"],
                            "thr_price": round(watch["thr_price"], 10),
                            "conf_floor": cfg["conf_floor"],
                            "console_conf": conf,
                            "thin": bool(cfg["thin"]),
                            "size_enabled": watch["size_enabled"],
                            "reason": ("rule signal -> green-light confidence gate -> "
                                       "watch row added like console auto-watch"),
                            "window_min": window_m,
                            "window_cap_min": cfg.get("window_min"),
                        })
                        log(f"watch {book_key} {cfg['coin']} bar={ts_iso(chart_ts)} "
                            f"entry={entry:.10g} conf={conf if conf is not None else '-'} "
                            f"push=${cfg['push_usd']:.2f} window={window_m:g}m")
        state["last_5m_bar_ts"] = bar_open
        changed = True
    state["last_live_1m_ts"] = int(bars1m["TS"][-1]) if bars1m is not None else state.get("last_live_1m_ts")
    return changed


def forward_score(book_key, state):
    cfg = BOOKS[book_key]
    trades = state.get("trades") or []
    n = len(trades)
    nets = [float(t.get("net_pnl") or 0.0) for t in trades]
    half = n // 2
    h1 = sum(nets[:half]) if n else 0.0
    h2 = sum(nets[half:]) if n else 0.0
    total = sum(nets)
    b = cfg["backtest"]
    bench_rate = float(b["shuffle_max"]) / float(b["shuffle_test_n"])
    bench_total = bench_rate * n
    both_pay = bool(n >= MIN_CLOSED_TRADES and h1 > 0 and h2 > 0)
    beats = bool(n >= MIN_CLOSED_TRADES and total > bench_total)
    reasons = []
    if n < MIN_CLOSED_TRADES:
        reasons.append(f"needs {MIN_CLOSED_TRADES - n} more closed trades")
    else:
        if not both_pay:
            reasons.append(f"both halves do not pay (first {h1:+.2f}, second {h2:+.2f})")
        if not beats:
            reasons.append(f"net/trade {total/n:+.4f} <= shuffle benchmark {bench_rate:.4f}")
    if state.get("watch_only"):
        reasons.append("watch_only after 3 consecutive losses; no size")
    passed = bool(n >= MIN_CLOSED_TRADES and both_pay and beats and not state.get("watch_only"))
    return {
        "status": ("pass" if passed else ("pending" if n < MIN_CLOSED_TRADES else "fail")),
        "closed_trades": n,
        "min_closed_trades": MIN_CLOSED_TRADES,
        "first_half_trades": half,
        "second_half_trades": n - half,
        "first_half_net": round(h1, 2),
        "second_half_net": round(h2, 2),
        "both_halves_pay": both_pay if n >= MIN_CLOSED_TRADES else None,
        "total_net": round(total, 2),
        "book_net_per_trade": round(total / n, 4) if n else None,
        "shuffle_benchmark_per_trade": round(bench_rate, 4),
        "shuffle_benchmark_total_for_closed_trades": round(bench_total, 2),
        "beats_shuffle": beats if n >= MIN_CLOSED_TRADES else None,
        "passes": passed,
        "fail_reasons": reasons,
    }


def update_tally(book_key, state):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    hb_ts = None
    try:
        hb_ts = float(p["hb"].read_text(encoding="utf-8").strip())
    except Exception:
        pass
    pid = None
    try:
        pid = int(PID_PATH.read_text(encoding="utf-8").strip())
    except Exception:
        pass
    try:
        hb_age = round(time.time() - hb_ts, 1) if hb_ts else None
    except Exception:
        hb_age = None
    trades = state.get("trades") or []
    tally = {
        "generated_at": now_iso(),
        "book": book_key,
        "coin": cfg["coin"],
        "pair": cfg["pair"],
        "relative": cfg["relative"],
        "model_id": cfg["model_id"],
        "status": state.get("status"),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "thin": bool(cfg["thin"]),
        "thin_reason": cfg.get("thin_reason"),
        "settings": {
            "push_usd": cfg["push_usd"],
            "window_min": cfg["window_min"],
            "trail_mode": cfg["trail_mode"],
            "trail": cfg["trail"],
            "conf_floor": cfg["conf_floor"],
            "goal": cfg["goal"],
            "hold_hours": cfg["hold_hours"],
            "risk_pct": RISK_PCT,
            "chart": cfg["chart"],
            "entry_family": cfg.get("entry_family", "rule"),
            "stop_pct": cfg.get("stop_pct"),
            "cooldown_min": int(cfg.get("cooldown_min") or 0),
            "partial_at_goal": bool(cfg.get("partial_at_goal")),
        },
        "started_at": state.get("started_at"),
        "started_ts": state.get("started_ts"),
        "last_check_at": state.get("last_check_at"),
        "heartbeat": {"path": f"logs/paper_forward_{book_key}.hb",
                      "timestamp": hb_ts, "age_s": hb_age,
                      "interval_s": LOOP_S},
        "pid": pid,
        "fee_model": "contest_pair_spread",
        "fee_round_trip_pct": state.get("fee_round_trip_pct"),
        "fee_side_pct": state.get("fee_side_pct"),
        "stake_usd": float(state.get("stake_usd") or STAKE),
        "start_balance": float(state.get("start_balance") or STAKE),
        "balance": round(float(state["balance"]), 2),
        "realized_pnl": round(float(state["realized_pnl"]), 2),
        "closed_trades": len(trades),
        "wins": int(state.get("wins") or 0),
        "losses": int(state.get("losses") or 0),
        "win_rate": (round(int(state.get("wins") or 0) / max(1, len(trades)), 4)
                     if trades else None),
        "loss_streak": int(state.get("loss_streak") or 0),
        "max_loss_streak": int(state.get("max_loss_streak") or 0),
        "watch_only": bool(state.get("watch_only")),
        "size_enabled": bool(state.get("size_enabled", True)),
        "watch_only_reason": state.get("watch_only_reason"),
        "open_position": state.get("open"),
        "watch_row": state.get("watch"),
        "counters": {
            "watch_added": int(state.get("watch_added") or 0),
            "no_push": int(state.get("no_push") or 0),
            "rejected_conf": int(state.get("rejected_conf") or 0),
            "skipped_active": int(state.get("skipped_active") or 0),
            "skipped_cooldown": int(state.get("skipped_cooldown") or 0),
        },
        "forward_pass_rule": state.get("pass_rule") or forward_pass_rule(cfg),
        "forward_score": forward_score(book_key, state),
        "backtest_reference": cfg["backtest"],
        "recent_trades": [
            {k: t.get(k) for k in ("trade_id", "entry_iso", "exit_iso", "entry_px",
                                   "exit_px", "notional_usd", "net_result_usd",
                                   "outcome", "exit_reason")}
            for t in trades[-10:]
        ],
    }
    write_json(p["tally"], tally)
    return tally


def cycle_book(book_key, con):
    cfg = BOOKS[book_key]
    p = paths_for(book_key)
    try:
        p["hb"].parent.mkdir(exist_ok=True)
        p["hb"].write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass
    cutoff = ((int(time.time()) - 60) // 60) * 60
    row = con.execute(
        "select max(ts) from ohlcv1m where pair=? and ts<=?",
        (cfg["coin"], int(cutoff))).fetchone()
    latest = int(row[0]) if row and row[0] is not None else None
    if latest is None:
        state = load_state(book_key)
        if state is None:
            row5 = con.execute(
                "select max(ts) from ohlcv5m where pair=?",
                (cfg["coin"],)).fetchone()
            latest5 = int(row5[0]) if row5 and row5[0] is not None else None
            if latest5 is None:
                return None
            state = new_state(book_key, con, latest5)
        tally = update_tally(book_key, state)
        save_state(book_key, state)
        return tally
    state = load_state(book_key)
    if state is None:
        state = new_state(book_key, con, latest)
        tally = update_tally(book_key, state)
        save_state(book_key, state)
        return tally
    if latest > int(state.get("last_live_1m_ts") or 0):
        start = ((int(latest) - LOOKBACK_HOURS * 3600) // 3600) * 3600
        b1 = load_dense_1m(con, cfg["coin"], start, latest)
        if b1 is not None:
            b5 = resample_chart(b1, 5)
            if b5 is not None:
                process_new_5m(book_key, state, b5, b1)
        r2 = con.execute(
            "select close from ohlcv1m where pair=? and ts=?",
            (cfg["coin"], latest)).fetchone()
        if r2 and r2[0] is not None:
            state["last_price"] = float(r2[0])
    tally = update_tally(book_key, state)
    save_state(book_key, state)
    return tally


def write_combined_tally(tallies):
    doc = {
        "generated_at": now_iso(),
        "kind": "watch_list_paper_forward_tally",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "contest_pair_spread",
        "one_book_per_coin": True,
        "start_balance_per_book": STAKE,
        "loop_interval_s": LOOP_S,
        "forward_pass_rule": {
            "text": ("Pass only when ALL are true after at least 20 closed trades: "
                     "both halves of closed trades pay; net per closed trade beats "
                     "the 20-shuffle test maximum per trade from the book's backtest. "
                     "3 consecutive losing trades -> watch-list only, no size."),
            "min_closed_trades": MIN_CLOSED_TRADES,
            "consecutive_loss_limit": CONSECUTIVE_LOSS_LIMIT,
        },
        "books": tallies,
    }
    write_json(TALLY_ALL_PATH, doc)


def load_extra_books(path):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("books"), dict):
        doc = doc["books"]
    if not isinstance(doc, dict):
        raise RuntimeError("extra books file must be a key -> config object")
    return doc


def main():
    global BOOKS, PID_PATH, TALLY_ALL_PATH, LOG_PATH, PASS_RULE_PATH
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=LOOP_S)
    ap.add_argument("--extra-books", default="")
    ap.add_argument("--only-extra", action="store_true")
    ap.add_argument("--pid-file", default="")
    ap.add_argument("--tally-file", default="")
    ap.add_argument("--log-file", default="")
    ap.add_argument("--pass-rule-file", default="")
    args = ap.parse_args()
    if args.pid_file:
        PID_PATH = Path(args.pid_file)
    if args.tally_file:
        TALLY_ALL_PATH = Path(args.tally_file)
    if args.log_file:
        LOG_PATH = Path(args.log_file)
    if args.pass_rule_file:
        PASS_RULE_PATH = Path(args.pass_rule_file)
    if args.extra_books:
        extra = load_extra_books(args.extra_books)
        BOOKS = extra if args.only_extra else {**BOOKS, **extra}
    if args.loop and PID_PATH.exists():
        try:
            old = int(PID_PATH.read_text(encoding="utf-8").strip())
            if old != os.getpid() and pid_alive(old):
                log(f"watch-list paper loop already running pid={old}; exiting")
                return
        except Exception:
            pass
    if args.loop:
        PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
    ensure_pass_rule_doc()
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    con.execute("PRAGMA busy_timeout=10000")
    log(f"watch-list paper books start pid={os.getpid()} books={len(BOOKS)} "
        f"loop={LOOP_S}s")
    for key, cfg in BOOKS.items():
        win_txt = ("console" if cfg.get("window_min") is None
                   else f"{cfg['window_min']}m")
        log(f"book {key} {cfg['coin']} push=${cfg['push_usd']:.2f} "
            f"window={win_txt} trail={cfg['trail_mode']} "
            f"conf={cfg['conf_floor']} thin={cfg['thin']}")
    while True:
        tallies = {}
        for key in BOOKS:
            try:
                t = cycle_book(key, con)
                if t is not None:
                    tallies[key] = t
            except Exception as exc:
                log(f"cycle error {key}: {type(exc).__name__}: {exc}")
        if tallies:
            write_combined_tally(tallies)
        if not args.loop or args.once:
            break
        time.sleep(max(5.0, float(args.interval)))
    con.close()


if __name__ == "__main__":
    main()
