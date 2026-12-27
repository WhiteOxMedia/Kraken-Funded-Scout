"""AVAX dip head-to-head challenger on the $1,000 contest watch-list path.

Batch: rambo (Rambo).  Paper only.  sent:false.  No live rule, book,
console field or bot changed.

Base and path
-------------
AVAX/USD 1m bars, same tape `race_bars_back.npz` as prior AVAX checks:
  main  = days 0..223 (2026-01-01..2026-08-12, 224 days)
  unseen = days 224..262 (2026-08-13..2026-09-20, 39 days), own slice
Rule: 15-minute drop 2.5% (close <= close 15m ago * 0.975), track lowest
1m close, turn up at low * 1.00625 (0.625%), entry at the open of the next
1m bar (the push price).  Goal +5%, stop -2%, hold 90 minutes, stop first
on a same-bar tie, one position, $1,000 start, $1,000 order, 0.08% round
trip cost per closed trade.
Scout watch-list path (same as watch_list_avax_dip_forward.py): turn-up
close adds the watch row; the push/entry is the next 1m open at the push
price.

Score
-----
The AVAX watch-list code has no single "signal score" scalar.  The closest
existing score it computes and stores on every open/trade row is
`pullback_pct`: the turn-up percent from the dip low at the signal close
(`watch_list_avax_dip_forward.py` update_dip / open_position).  The open
position keeps the pullback_pct of the signal that opened it; the
challenger gets its own pullback_pct.  Higher = stronger turn-up.  No new
score formula is invented.

Head-to-head rule
-----------------
No swap (control): a new signal whose entry bar is before the open trade's
exit bar is skipped (15 of 48 main-tape signals in the base run).
Challenger variant: when a new signal arrives while a trade is open, compare
its pullback_pct with the open position's pullback_pct.  If the challenger
beats it by the variant margin (0% = strictly higher; 10/25/50% = at least
open score * (1 + margin)), the old trade exits at the open of the
challenger's entry bar (push time/price) and the challenger enters at that
same open (push price).  Otherwise the challenger is skipped.  Old trade
pays 0.08% round-trip cost at the swap exit; new trade pays 0.08% at its
own exit.  Base is single-coin AVAX, so every swap is an AVAX-to-AVAX roll.

Reports for every variant:
  - 45-start judge on main tape: fresh $1,000 every 5th day (days 0..220),
    target $1,120 (+12%), floor $970 (-3%), pass = target before any floor
    touch; starts, passes, median days, floor touches, swaps.
  - Main-tape walk from $1,000 day 0: net PnL, trades, swaps, outcomes.
  - Unseen 39-day slice separately: full walk net/final/worst/trades/swaps
    and the 8-start judge the slice allows (days 0..35 every 5).
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_headtohead_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_HEADTOHEAD_RAMBO_REPORT.md"

N_TUNED = 224
N_UNSEEN = 39
UNSEEN_START = 224
W_MIN = 15
X_FRAC = 0.025
P_FRAC = 0.00625
GOAL_FRAC = 0.05
STOP_FRAC = 0.02
HOLD_MIN = 90
COST_RT = 0.0008
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
RISK_PCT = 0.05
START_STEP = 5
DT_TUNED = datetime(2026, 1, 1, tzinfo=timezone.utc)
DT_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)

VARIANTS = [
    {"key": "no_swap", "label": "No swap (control)", "margin": None},
    {"key": "swap_0pct", "label": "Swap if challenger score is higher (margin 0%)", "margin": 0.0},
    {"key": "swap_10pct", "label": "Swap if challenger beats open score by 10%", "margin": 0.10},
    {"key": "swap_25pct", "label": "Swap if challenger beats open score by 25%", "margin": 0.25},
    {"key": "swap_50pct", "label": "Swap if challenger beats open score by 50%", "margin": 0.50},
]


def _date(dt, day):
    return (dt + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(bar, dt):
    return (dt + timedelta(minutes=int(bar))).isoformat()


def load_slice(start_day, days):
    z = np.load(str(TAPE))
    i0 = start_day * 1440
    i1 = (start_day + days) * 1440
    arr = {}
    for k in ("O", "H", "L", "C", "V"):
        arr[k] = np.asarray(z[f"AVAXUSD_{k}"][i0:i1], dtype=np.float64)
    ok = np.asarray(z["AVAXUSD_OK"][i0:i1]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def base_exit(arr, entry_bar, entry_px):
    """90-minute rule exit from entry bar at entry_px (goal/stop/time)."""
    H = arr["H"]; L = arr["L"]; C = arr["C"]
    n = len(C)
    idx0 = int(entry_bar) + 1
    idx1 = min(idx0 + HOLD_MIN, n)
    M = idx1 - idx0
    if M <= 0 or entry_px <= 0:
        return None
    hh = H[idx0:idx1]
    ll = L[idx0:idx1]
    cc = C[idx0:idx1]
    stop_px = entry_px * (1.0 - STOP_FRAC)
    goal_px = entry_px * (1.0 + GOAL_FRAC)
    hs = ll <= stop_px
    hg = hh >= goal_px
    si = int(np.argmax(hs)) if hs.any() else M
    gi = int(np.argmax(hg)) if hg.any() else M
    cap = M - 1
    if si <= cap and si <= gi:
        off = si
        ex_px = stop_px
        outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi
        ex_px = goal_px
        outcome = "goal"
    else:
        off = cap
        ex_px = float(cc[cap])
        outcome = "time"
    exit_bar = idx0 + off
    gross = ex_px / entry_px - 1.0
    lowest = float(np.min(ll[:off + 1]))
    worst_g = min(gross, lowest / entry_px - 1.0)
    return {
        "exit_bar": int(exit_bar),
        "exit_px": float(ex_px),
        "outcome": outcome,
        "net_pct": (gross - COST_RT) * 100.0,
        "worst_pct": (worst_g - COST_RT) * 100.0,
    }


def build_signals(arr, dt_start):
    """Same signal state machine as watch_list_avax_dip_forward / gen_signals.

    Records the existing watch-list fields used by the open/trade rows:
    drop_pct and pullback_pct.  The score used for head-to-head is the
    existing pullback_pct field.
    """
    C_arr = arr["C"]
    O_arr = arr["O"]
    V = arr["valid"]
    C_l = C_arr.tolist()
    O_l = O_arr.tolist()
    V_l = V.tolist()
    n = len(C_l)
    out = []
    i = W_MIN
    while i < n - 1:
        if not V_l[i] or not V_l[i - W_MIN]:
            i += 1
            continue
        if C_l[i] <= C_l[i - W_MIN] * (1.0 - X_FRAC) + 1e-12:
            armed = i
            armed_close = C_l[i]
            close_15m = C_l[i - W_MIN]
            drop_pct = (armed_close / close_15m - 1.0) * 100.0
            low = armed_close
            low_bar = i
            j = i + 1
            while j < n:
                if not V_l[j]:
                    j += 1
                    continue
                cj = C_l[j]
                if cj < low:
                    low = cj
                    low_bar = j
                elif cj >= low * (1.0 + P_FRAC) - 1e-12:
                    te = j + 1
                    if te < n and V_l[te] and O_l[te] > 0:
                        pullback_pct = (cj / low - 1.0) * 100.0
                        ex = base_exit(arr, te, O_l[te])
                        if ex is not None:
                            out.append({
                                "signal_no": len(out) + 1,
                                "armed_bar": int(armed),
                                "armed_iso": _iso(armed, dt_start),
                                "armed_close": round(armed_close, 8),
                                "close_15m_ago": round(close_15m, 8),
                                "drop_pct": round(drop_pct, 4),
                                "sig_bar": int(j),
                                "sig_iso": _iso(j, dt_start),
                                "watch_price": round(cj, 8),
                                "dip_low": round(low, 8),
                                "low_bar": int(low_bar),
                                "pullback_pct": round(pullback_pct, 4),
                                "score": round(pullback_pct, 4),
                                "entry_bar": int(te),
                                "entry_minute": int(te),
                                "entry_iso": _iso(te, dt_start),
                                "entry_px": float(O_l[te]),
                                "entry_day": int(te // 1440),
                                "exit_bar": ex["exit_bar"],
                                "exit_minute": ex["exit_bar"],
                                "exit_day": int(ex["exit_bar"] // 1440),
                                "exit_px": ex["exit_px"],
                                "outcome": ex["outcome"],
                                "net_pct_base": ex["net_pct"],
                                "worst_base_pct": ex["worst_pct"],
                            })
                    i = j + 1
                    break
                j += 1
            else:
                break
            continue
        i += 1
    return out


def challenger_wins(ch_score, open_score, margin):
    if margin is None:
        return False
    if float(margin) == 0.0:
        return float(ch_score) > float(open_score) + 1e-12
    return float(ch_score) >= float(open_score) * (1.0 + float(margin)) - 1e-12


def _trade_record(sig, exit_bar, exit_px, outcome, net_pct, worst_pct,
                  swap_in, swap_out):
    return {
        "signal_no": int(sig["signal_no"]),
        "entry_bar": int(sig["entry_bar"]),
        "entry_minute": int(sig["entry_bar"]),
        "entry_t": int(sig["entry_bar"]),
        "entry_px": float(sig["entry_px"]),
        "entry_fill_px": float(sig["entry_px"]),
        "entry_day": int(sig["entry_bar"] // 1440),
        "entry_hour_utc": int((sig["entry_bar"] % 1440) // 60),
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_bar),
        "exit_day": int(exit_bar // 1440),
        "exit_base_px": float(exit_px),
        "exit_px": float(exit_px),
        "outcome": outcome,
        "net_pct_base": float(net_pct),
        "worst_base_pct": float(worst_pct),
        "score": float(sig["score"]),
        "swap_in": bool(swap_in),
        "swap_out": bool(swap_out),
    }


def run_sequence(signals, arr, start_min, margin):
    """Build the executed trade sequence from start_min with swap margin."""
    L_arr = arr["L"]
    O_arr = arr["O"]
    executed = []
    open_trade = None
    swaps = 0
    challenges = 0
    skipped = 0
    for sig in signals:
        if sig["entry_bar"] < int(start_min):
            continue
        if open_trade is None:
            open_trade = {"sig": sig, "swap_in": False,
                          "exit_bar": sig["exit_bar"]}
            continue
        if sig["entry_bar"] >= open_trade["exit_bar"]:
            osig = open_trade["sig"]
            executed.append(_trade_record(
                osig, osig["exit_bar"], osig["exit_px"], osig["outcome"],
                osig["net_pct_base"], osig["worst_base_pct"],
                open_trade["swap_in"], False))
            open_trade = {"sig": sig, "swap_in": False,
                          "exit_bar": sig["exit_bar"]}
            continue
        # New signal arrives while a trade is open: head-to-head challenge.
        challenges += 1
        osig = open_trade["sig"]
        if challenger_wins(sig["score"], osig["score"], margin):
            t = int(sig["entry_bar"])
            exit_px = float(O_arr[t])
            entry_px = float(osig["entry_px"])
            gross = exit_px / entry_px - 1.0
            lows = L_arr[int(osig["entry_bar"]) + 1:t]
            if len(lows):
                worst_g = min(gross, float(np.min(lows)) / entry_px - 1.0)
            else:
                worst_g = gross
            net_pct = (gross - COST_RT) * 100.0
            worst_pct = (worst_g - COST_RT) * 100.0
            executed.append(_trade_record(
                osig, t, exit_px, "swap_exit", net_pct, worst_pct,
                open_trade["swap_in"], True))
            swaps += 1
            open_trade = {"sig": sig, "swap_in": True,
                          "exit_bar": sig["exit_bar"]}
        else:
            skipped += 1
    if open_trade is not None:
        osig = open_trade["sig"]
        executed.append(_trade_record(
            osig, osig["exit_bar"], osig["exit_px"], osig["outcome"],
            osig["net_pct_base"], osig["worst_base_pct"],
            open_trade["swap_in"], False))
    meta = {
        "raw_signals_available": len([s for s in signals
                                     if s["entry_bar"] >= int(start_min)]),
        "challenges": challenges,
        "swaps": swaps,
        "skipped": skipped,
        "trades_total_sequence": len(executed),
    }
    return executed, meta


def _walk(seq, target, floor):
    return C.walk(seq, start=START_BAL, target=target, floor=floor,
                  slot=ORDER_USD, risk_pct=RISK_PCT, stop_pct=STOP_FRAC,
                  depth=False, cap_slot=True)


def full_tape_stats(seq, arr_meta, dt_start):
    if not seq:
        return {
            "trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
            "net_usd": 0.0, "final_balance": START_BAL,
            "worst_balance": START_BAL, "worst_drawdown_usd": 0.0,
            "outcomes": {}, "swaps": 0, "swap_in_trades": 0,
            "trades_list": [],
        }
    w = _walk(seq, 1e18, -1e18)
    used = seq[:len(w["trades"])]
    pnls = [r["pnl_usd"] for r in w["trades"]]
    wins = sum(1 for p in pnls if p > 0)
    outcomes = dict(collections.Counter(t["outcome"] for t in used))
    tl = []
    for i, (tr, rec) in enumerate(zip(used, w["trades"]), 1):
        tl.append({
            "trade_no": i,
            "signal_no": tr["signal_no"],
            "entry_date": _date(dt_start, tr["entry_day"]),
            "entry_day": tr["entry_day"],
            "entry_bar": tr["entry_bar"],
            "entry_px": round(tr["entry_px"], 6),
            "exit_date": _date(dt_start, tr["exit_day"]),
            "exit_day": tr["exit_day"],
            "exit_bar": tr["exit_bar"],
            "exit_px": round(tr["exit_base_px"], 6),
            "outcome": tr["outcome"],
            "score_pullback_pct": round(tr["score"], 4),
            "swap_in": bool(tr["swap_in"]),
            "swap_out": bool(tr["swap_out"]),
            "net_pct": round(tr["net_pct_base"], 4),
            "pnl_usd": round(rec["pnl_usd"], 4),
            "balance_before": round(rec["balance_before"], 4),
            "worst_mark_usd": round(rec["worst_mark_usd"], 4),
            "balance_after": round(rec["balance_after"], 4),
        })
    return {
        "trades": len(used),
        "wins": wins,
        "losses": len(used) - wins,
        "win_rate": round(wins / len(used), 4) if used else 0.0,
        "net_usd": round(float(w["final_balance"]) - START_BAL, 2),
        "final_balance": round(float(w["final_balance"]), 4),
        "worst_balance": round(float(w["worst_balance"]), 4),
        "worst_drawdown_usd": round(float(w["worst_drawdown_usd"]), 4),
        "outcomes": outcomes,
        "swaps": sum(1 for t in used if t["swap_in"]),
        "swap_exits": sum(1 for t in used if t["swap_out"]),
        "trades_list": tl,
    }


def judge_starts(signals, arr, dt_start, start_days, margin, label):
    rows = []
    for s in start_days:
        start_min = int(s) * 1440
        seq, meta = run_sequence(signals, arr, start_min, margin)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": _date(dt_start, s),
                "pass": False, "result": "FAIL_no_trades", "days": None,
                "worst_balance": START_BAL, "final_balance": START_BAL,
                "floor_touch": None, "trades_executed": 0,
                "swaps": 0, "challenges": int(meta["challenges"]),
                "skipped": int(meta["skipped"]),
            })
            continue
        w = _walk(seq, TARGET_BAL, FLOOR_BAL)
        used = seq[:len(w["trades"])]
        swaps_run = sum(1 for t in used if t["swap_in"])
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - start_min) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - start_min) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s),
            "start_date": _date(dt_start, s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "worst_balance": round(float(w["worst_balance"]), 4),
            "final_balance": round(float(w["final_balance"]), 4),
            "floor_touch": w["floor_touch"],
            "trades_executed": int(w["trades_executed"]),
            "swaps": int(swaps_run),
            "challenges": int(meta["challenges"]),
            "skipped": int(meta["skipped"]),
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    total_swaps = sum(r["swaps"] for r in rows)
    total_challenges = sum(r["challenges"] for r in rows)
    total_skipped = sum(r["skipped"] for r in rows)
    return {
        "label": label,
        "starts": len(rows),
        "step_days": START_STEP,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "total_swaps": int(total_swaps),
        "avg_swaps_per_run": round(total_swaps / len(rows), 3) if rows else 0.0,
        "total_challenges": int(total_challenges),
        "total_skipped": int(total_skipped),
        "mean_worst_balance": round(float(np.mean([r["worst_balance"] for r in rows])), 2) if rows else None,
        "min_worst_balance": round(float(min(r["worst_balance"] for r in rows)), 2) if rows else None,
        "per_start": rows,
    }


def evaluate_variant(v, raw_t, arr_t, raw_u, arr_u):
    seq_t, meta_t = run_sequence(raw_t, arr_t, 0, v["margin"])
    full_t = full_tape_stats(seq_t, arr_t, DT_TUNED)
    judge_t = judge_starts(raw_t, arr_t, DT_TUNED,
                           list(range(0, N_TUNED, START_STEP)), v["margin"],
                           "main 45-start")
    seq_u, meta_u = run_sequence(raw_u, arr_u, 0, v["margin"])
    full_u = full_tape_stats(seq_u, arr_u, DT_UNSEEN)
    judge_u = judge_starts(raw_u, arr_u, DT_UNSEEN,
                           list(range(0, N_UNSEEN, START_STEP)), v["margin"],
                           "unseen 8-start")
    return {
        "key": v["key"],
        "label": v["label"],
        "margin": v["margin"],
        "main": {
            "raw_signals": len(raw_t),
            "full_tape": full_t,
            "start_judge": judge_t,
            "challenges_full_tape": int(meta_t["challenges"]),
            "skipped_full_tape": int(meta_t["skipped"]),
            "full_tape_swaps": int(meta_t["swaps"]),
        },
        "unseen": {
            "raw_signals": len(raw_u),
            "full_tape": full_u,
            "start_judge": judge_u,
            "challenges_full_tape": int(meta_u["challenges"]),
            "skipped_full_tape": int(meta_u["skipped"]),
            "full_tape_swaps": int(meta_u["swaps"]),
        },
    }


def clean(o):
    return C.clean(o)


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_report(doc):
    L = []
    L.append("# AVAX dip — head-to-head challenger on the $1,000 contest watch-list path (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field or bot changed.")
    L.append("- Base rule: AVAX/USD 1m, 15-minute drop 2.5%, turn up 0.625% from the low, entry at next 1m open (push price), goal 5%, stop 2%, hold 90 minutes, one position, $1,000 order, 0.08% round trip cost.")
    L.append("- Tape: `race_bars_back.npz`. Main = 224 days (2026-01-01..2026-08-12). Unseen = 39 days (2026-08-13..2026-09-20), loaded as its own slice.")
    L.append("- Scout watch-list path: turn-up close adds the watch row; the push/entry is the next 1m open at the push price (same as `watch_list_avax_dip_forward.py`).")
    L.append("- Score used: the AVAX code has no single signal-score scalar. I used the existing `pullback_pct` field that `watch_list_avax_dip_forward.py` computes at the turn-up and stores on each open/trade row: the percent move up from the dip low at the signal close. Higher = stronger turn-up. The open position keeps the score of its entry signal; the challenger gets its own score. No new score formula was made.")
    L.append("- Swap rule: when a new signal's entry bar is before the open trade's exit bar, compare the two scores. If the challenger clears the margin, the old trade exits at the open of the challenger's entry bar (push time/price) and the challenger enters at that same open (push price). Otherwise the challenger is skipped. Each closed trade pays 0.08% round trip. All swaps are AVAX-to-AVAX rolls because the base rule is one coin.")
    L.append("- Margins: 0% means strictly higher score. 10%, 25% and 50% mean challenger score >= open score x (1 + margin).")
    L.append("")
    L.append("## 1. Variant table — main tape (224 days)")
    L.append("")
    L.append("Start judge: 45 starts, fresh $1,000 every 5th day (days 0..220), target $1,120 (+12%), floor $970 (-3%), pass = target before any floor touch. Net PnL is the full-tape walk from $1,000 day 0 at $1,000 order.")
    L.append("")
    L.append("| Variant | Starts | Passes | Median days | Floor touches | Total swaps (45 runs) | Avg swaps/run | Main net PnL $ | Main trades | Main swaps |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in doc["variant_order"]:
        r = doc["variants"][key]
        j = r["main"]["start_judge"]
        ft = r["main"]["full_tape"]
        L.append(f"| {r['label']} | {j['starts']} | {j['pass_n']} | {fmt_days(j['median_days'])} | "
                 f"{j['floor_touches']} | {j['total_swaps']} | {j['avg_swaps_per_run']:.3f} | "
                 f"{fmt_money(ft['net_usd'])} | {ft['trades']} | {ft['swaps']} |")
    L.append("")
    L.append("- Total swaps (45 runs) counts swaps across all 45 fresh-start runs; the same swap can appear in several overlapping starts. Main swaps is the single full-tape run from day 0.")
    L.append("")
    L.append("## 2. Unseen 39 days (2026-08-13..2026-09-20)")
    L.append("")
    L.append("The 39-day slice allows 8 starts (days 0..35 every 5). The slice is shorter than the 70-90 day median pass time, so the 8-start judge cannot produce a pass. Use the full-slice net, final balance, worst balance and swaps as the unseen check.")
    L.append("")
    L.append("| Variant | Unseen net $ | Final $ | Worst $ | Trades | Swaps | 8-start passes | Floor touches | Median days |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in doc["variant_order"]:
        r = doc["variants"][key]
        u = r["unseen"]["full_tape"]
        ju = r["unseen"]["start_judge"]
        L.append(f"| {r['label']} | {fmt_money(u['net_usd'])} | {fmt_money(u['final_balance'])} | "
                 f"{fmt_money(u['worst_balance'])} | {u['trades']} | {u['swaps']} | "
                 f"{ju['pass_n']}/{ju['starts']} | {ju['floor_touches']} | {fmt_days(ju['median_days'])} |")
    L.append("")
    L.append("## 3. Winner and unseen check")
    L.append("")
    w = doc["winner"]
    c = doc["variants"]["no_swap"]
    L.append(f"- **Winner: {w['label']}** (rank by 45-start passes, then main-tape net PnL, then fewer floor touches and swaps).")
    L.append(f"- Winner main tape: {w['main_start_judge']['pass_n']}/45 passes, median {fmt_days(w['main_start_judge']['median_days'])} days, "
             f"{w['main_start_judge']['floor_touches']} floor touches, net {fmt_money(w['main_full_net_usd'])}, "
             f"{w['main_full_swaps']} swaps (avg {w['main_start_judge']['avg_swaps_per_run']:.3f} per run).")
    L.append(f"- Winner unseen: net {fmt_money(w['unseen_full_net_usd'])}, final {fmt_money(w['unseen_final_balance'])}, "
             f"worst {fmt_money(w['unseen_worst_balance'])}, {w['unseen_full_trades']} trades, {w['unseen_full_swaps']} swaps; "
             f"8-start passes {w['unseen_start_judge']['pass_n']}/8, floor touches {w['unseen_start_judge']['floor_touches']}.")
    L.append(f"- No-swap control unseen: net {fmt_money(c['unseen']['full_tape']['net_usd'])}, final {fmt_money(c['unseen']['full_tape']['final_balance'])}, "
             f"worst {fmt_money(c['unseen']['full_tape']['worst_balance'])}, {c['unseen']['full_tape']['trades']} trades, 0 swaps; "
             f"8-start passes {c['unseen']['start_judge']['pass_n']}/8, floor touches {c['unseen']['start_judge']['floor_touches']}.")
    L.append(f"- Plain answer: **{doc['winner_answer']}**")
    L.append("- Margins 0% and 10% trigger swaps but lose to the control on the main tape: fewer 45-start passes (30 vs 31), more floor touches (2 vs 1), lower net PnL and more trades. Margins 25% and 50% never trigger a swap, so they equal the control. On unseen days every variant ties the control with 0 swaps.")
    L.append("- Variants with zero swaps on both tapes acted exactly like the no-swap control because no challenger cleared the margin.")
    L.append("")
    L.append("## 4. Controls and limits")
    L.append("")
    L.append(f"- No-swap control cross-check against Rocky's 90-minute baseline: main net {fmt_money(c['main']['full_tape']['net_usd'])} (expected $309.57), "
             f"45-start passes {c['main']['start_judge']['pass_n']}/45 (expected 31/45), median {fmt_days(c['main']['start_judge']['median_days'])} (expected 76.25), "
             f"floor touches {c['main']['start_judge']['floor_touches']} (expected 1), unseen net {fmt_money(c['unseen']['full_tape']['net_usd'])} (expected $56.53), unseen trades {c['unseen']['full_tape']['trades']} (expected 8), "
             f"unseen 8-start passes {c['unseen']['start_judge']['pass_n']}/8, floor touches {c['unseen']['start_judge']['floor_touches']}.")
    L.append(f"- Raw signals: main {len(doc['raw_signals_main'])}; unseen {len(doc['raw_signals_unseen'])}. In the no-swap control, {doc['control_skipped_main']} of 48 main signals are skipped while a position is open.")
    L.append("- The base is single-coin AVAX, so a swap can only roll from AVAX to a newer AVAX signal; there is no second coin to rotate into on this tape. The swap exit is booked at the open of the challenger entry bar (same bar and price as the new entry).")
    L.append("- Pullback score is the existing turn-up % field; it is not the console `strategy.evaluate_strategy` confidence (that live file is not on this branch and the AVAX dip book does not call it).")
    L.append("- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. 39 unseen days is a small sample (12 raw signals).")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_headtohead_rambo.json`, `sequence_avaxdip_headtohead_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr_t = load_slice(0, N_TUNED)
    arr_u = load_slice(UNSEEN_START, N_UNSEEN)
    raw_t = build_signals(arr_t, DT_TUNED)
    raw_u = build_signals(arr_u, DT_UNSEEN)

    et_t, _ = S.gen_signals(arr_t, W_MIN, X_FRAC, 0.25, N_TUNED * 1440, 1)
    et_u, _ = S.gen_signals(arr_u, W_MIN, X_FRAC, 0.25, N_UNSEEN * 1440, 1)
    assert [int(x) for x in et_t] == [s["entry_bar"] for s in raw_t], "main signal mismatch"
    assert [int(x) for x in et_u] == [s["entry_bar"] for s in raw_u], "unseen signal mismatch"
    print(f"signals main={len(raw_t)} unseen={len(raw_u)}", flush=True)

    vals = {}
    order = []
    for v in VARIANTS:
        r = evaluate_variant(v, raw_t, arr_t, raw_u, arr_u)
        vals[v["key"]] = r
        order.append(v["key"])
        j = r["main"]["start_judge"]
        ft = r["main"]["full_tape"]
        ju = r["unseen"]["start_judge"]
        u = r["unseen"]["full_tape"]
        print(f"{v['key']:12s} main pass={j['pass_n']}/45 med={j['median_days']} floor={j['floor_touches']} "
              f"swaps45={j['total_swaps']} avg={j['avg_swaps_per_run']} net=${ft['net_usd']:.2f} "
              f"trades={ft['trades']} swaps={ft['swaps']} | unseen net=${u['net_usd']:.2f} "
              f"final=${u['final_balance']:.2f} worst=${u['worst_balance']:.2f} trades={u['trades']} "
              f"swaps={u['swaps']} pass8={ju['pass_n']}/8 floor8={ju['floor_touches']}", flush=True)

    ctrl = vals["no_swap"]
    ct = ctrl["main"]["full_tape"]
    cj = ctrl["main"]["start_judge"]
    cu = ctrl["unseen"]["full_tape"]
    cju = ctrl["unseen"]["start_judge"]
    assert len(raw_t) == 48 and ct["trades"] == 33, (len(raw_t), ct["trades"])
    assert abs(ct["net_usd"] - 309.57) < 0.05, ct["net_usd"]
    assert abs(ct["worst_balance"] - 996.7962) < 0.02, ct["worst_balance"]
    assert cj["pass_n"] == 31 and cj["floor_touches"] == 1, (cj["pass_n"], cj["floor_touches"])
    assert abs(cj["median_days"] - 76.25) < 0.02, cj["median_days"]
    assert len(raw_u) == 12 and cu["trades"] == 8, (len(raw_u), cu["trades"])
    assert abs(cu["net_usd"] - 56.53) < 0.05, cu["net_usd"]
    assert abs(cu["worst_balance"] - 992.7597) < 0.02, cu["worst_balance"]
    assert cju["pass_n"] == 0 and cju["floor_touches"] == 0, (cju["pass_n"], cju["floor_touches"])
    print("control cross-check: OK (matches 90-minute baseline)", flush=True)

    # Winner: main 45-start passes, then main full-tape net, fewer floor touches,
    # then fewer swaps (so a no-benefit swap variant does not win a tie).
    def rank_key(k):
        r = vals[k]
        j = r["main"]["start_judge"]
        ft = r["main"]["full_tape"]
        return (j["pass_n"], ft["net_usd"], -j["floor_touches"], -ft["swaps"])

    best_key = max(order, key=rank_key)
    best = vals[best_key]
    best_u = best["unseen"]["full_tape"]
    ctrl_u_net = cu["net_usd"]
    diff = round(float(best_u["net_usd"]) - float(ctrl_u_net), 2)
    if best_key == "no_swap":
        unseen_rel = "ties"
        beaters = [k for k in order if k != "no_swap"
                   and float(vals[k]["unseen"]["full_tape"]["net_usd"]) - float(ctrl_u_net) > 0.005]
        if beaters:
            winner_answer = ("No swap (control) wins the main-tape judge, but swap variants beat the control on unseen days: "
                             + ", ".join(f"{vals[k]['label']} ({fmt_money(vals[k]['unseen']['full_tape']['net_usd'])})" for k in beaters)
                             + ".")
        else:
            winner_answer = ("No swap (control) wins on the main-tape judge. On unseen days NO swap variant beats the no-swap control: "
                             f"every swap variant ties the control at unseen net {fmt_money(ctrl_u_net)} vs {fmt_money(ctrl_u_net)}, "
                             f"final {fmt_money(cu['final_balance'])}, worst {fmt_money(cu['worst_balance'])}, 8 trades, 0 swaps, "
                             "8-start passes 0/8 and 0 floor touches.")
    elif diff > 0.005:
        unseen_rel = "beats"
        winner_answer = (f"{best['label']} wins on the main-tape judge. It BEATS the no-swap control on unseen days: "
                         f"unseen net {fmt_money(best_u['net_usd'])} vs {fmt_money(ctrl_u_net)} (difference {fmt_money(diff)}), "
                         f"final {fmt_money(best_u['final_balance'])} vs {fmt_money(cu['final_balance'])}.")
    elif diff < -0.005:
        unseen_rel = "loses to"
        winner_answer = (f"{best['label']} wins on the main-tape judge. It LOSES TO the no-swap control on unseen days: "
                         f"unseen net {fmt_money(best_u['net_usd'])} vs {fmt_money(ctrl_u_net)} (difference {fmt_money(diff)}), "
                         f"final {fmt_money(best_u['final_balance'])} vs {fmt_money(cu['final_balance'])}.")
    else:
        unseen_rel = "ties"
        winner_answer = (f"{best['label']} wins on the main-tape judge. It TIES the no-swap control on unseen days: "
                         f"unseen net {fmt_money(best_u['net_usd'])} vs {fmt_money(ctrl_u_net)}.")

    for k in order:
        r = vals[k]
        r["vs_control_unseen_net_usd"] = round(float(r["unseen"]["full_tape"]["net_usd"]) - float(ctrl_u_net), 2)
        r["beats_control_unseen"] = bool(r["vs_control_unseen_net_usd"] > 0.005)
        r["unseen_relation_to_control"] = (
            "beats" if r["vs_control_unseen_net_usd"] > 0.005 else
            ("loses" if r["vs_control_unseen_net_usd"] < -0.005 else "ties"))

    winner = {
        "key": best["key"],
        "label": best["label"],
        "main_start_judge": best["main"]["start_judge"],
        "main_full_net_usd": best["main"]["full_tape"]["net_usd"],
        "main_full_swaps": best["main"]["full_tape"]["swaps"],
        "unseen_full_net_usd": best_u["net_usd"],
        "unseen_final_balance": best_u["final_balance"],
        "unseen_worst_balance": best_u["worst_balance"],
        "unseen_full_trades": best_u["trades"],
        "unseen_full_swaps": best_u["swaps"],
        "unseen_start_judge": best["unseen"]["start_judge"],
        "unseen_vs_control_net_usd": diff,
        "unseen_vs_control": unseen_rel,
    }

    doc = {
        "format": "scout_sequence_avaxdip_headtohead_result_v1",
        "kind": "sequence_avaxdip_headtohead_challenger",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "tape": {
            "file": "race_bars_back.npz",
            "coin": "AVAXUSD",
            "main": {"start": "2026-01-01", "end": "2026-08-12", "days": N_TUNED},
            "unseen": {"start": "2026-08-13", "end": "2026-09-20",
                       "ends_at": "2026-09-21T00:00:00Z", "days": N_UNSEEN,
                       "loaded_as_own_slice": True},
            "cost_rt": COST_RT,
        },
        "rule": {
            "entry": "turn-up close adds watch row; push/entry at next 1m open at push price",
            "window_min": W_MIN,
            "drop_pct": X_FRAC * 100.0,
            "pullback_pct": P_FRAC * 100.0,
            "goal_pct": GOAL_FRAC * 100.0,
            "stop_pct": STOP_FRAC * 100.0,
            "hold_min": HOLD_MIN,
            "positions": 1,
            "start_balance": START_BAL,
            "order_usd": ORDER_USD,
            "risk_pct": RISK_PCT * 100.0,
            "tie_rule": "stop first on same-bar tie",
            "target_balance": TARGET_BAL,
            "floor_balance": FLOOR_BAL,
        },
        "path": {
            "name": "Scout watch-list path for AVAX dip ($1,000 contest)",
            "source": "sandbox/watch_list_avax_dip_forward.py",
            "watch": "turn-up close at low * 1.00625 after a 15m 2.5% drop",
            "move": "next 1m open after the turn-up close",
            "push": "enter at that next 1m open; that open is the push price",
            "push_figure_usd": None,
            "note": "The AVAX dip watch-list forward book enters at the next 1m open; it does not wait for a separate $0.10 push move like the 5m family harness.",
        },
        "score_used": {
            "name": "pullback_pct",
            "definition": "turn-up percent from dip low at signal close: (signal_close / dip_low - 1) * 100",
            "source": "existing field in sandbox/watch_list_avax_dip_forward.py update_dip/open_position/trade record",
            "higher_is_better": True,
            "open_position_score": "pullback_pct of the signal that opened the position",
            "challenger_score": "pullback_pct of the new signal",
            "not_used": "console strategy.evaluate_strategy confidence (live file not on this branch; AVAX dip book does not call it) and drop_pct (kept in JSON for reference only)",
        },
        "swap_rule": {
            "trigger": "new signal entry bar < open trade exit bar",
            "margin_0": "challenger score > open score (strict)",
            "margin_positive": "challenger score >= open score * (1 + margin)",
            "old_exit": "open of challenger entry bar (same bar and price as new entry)",
            "new_entry": "same open (push price)",
            "cost": "0.08% round trip charged once per closed trade; old trade pays on swap exit",
            "scope": "one coin AVAX; every swap is an AVAX-to-AVAX roll",
        },
        "raw_signals_main": [
            {k: s[k] for k in ("signal_no", "armed_bar", "drop_pct", "sig_bar",
                               "entry_bar", "entry_px", "pullback_pct", "score",
                               "exit_bar", "outcome")}
            for s in raw_t
        ],
        "raw_signals_unseen": [
            {k: s[k] for k in ("signal_no", "armed_bar", "drop_pct", "sig_bar",
                               "entry_bar", "entry_px", "pullback_pct", "score",
                               "exit_bar", "outcome")}
            for s in raw_u
        ],
        "control_skipped_main": int(ctrl["main"]["skipped_full_tape"]),
        "variant_order": order,
        "variants": vals,
        "winner": winner,
        "winner_answer": winner_answer,
        "unseen_control_net_usd": ctrl_u_net,
        "unseen_control_final_balance": cu["final_balance"],
        "unseen_control_worst_balance": cu["worst_balance"],
    }

    out = json.loads(json.dumps(clean(doc), default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON, flush=True)
    print("wrote", OUT_MD, flush=True)
    print("winner:", winner_answer, flush=True)
    print("elapsed", round(time.time() - t0, 2), flush=True)


if __name__ == "__main__":
    main()
