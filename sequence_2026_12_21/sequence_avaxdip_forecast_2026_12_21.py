"""AVAX dip forecast sheet for live forward test (Rambo).

Paper only.  No book started.  No live file changed.

Rule: AVAXUSD dip, stop 2.0%, full size, 5% risk, $1,000 slot cap.
Entry: 15-minute window, 2.5% drop, bounce 0.625% from the low, entry at
next 1m open (the turn-up push price), goal 5%, stop 2%, hold cap 60 min,
one position, cost 0.08% round trip.

Main tape: race_bars_back.npz first 224 days 2026-01-01..2026-08-12.
Unseen 39 days: last 39 days 2026-08-13..2026-09-21 of the same file.
"""
from __future__ import annotations

import collections
import json
import math
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_dip_relatives_2026_12_21 as R

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_forecast_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md"
TAPE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
N_DAYS = 224
T_END = N_DAYS * 1440
UNSEEN_START_DAY = 224
UNSEEN_DAYS = 39
UNSEEN_T_END = UNSEEN_DAYS * 1440
COST_RT = S.COST_RT
W_MIN = 15
X_PCT = 2.5
PF = 0.25
P_PCT = X_PCT * PF  # 0.625%
G_PCT = 5.0
STOP_PCT = 2.0
H_MIN = 60
RISK_PCT = 0.05
SLOT_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
ORDER_USD = 1000.0


def date_of(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def month_of(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m")


def load_avax_slice(start_day=0, end_day=263):
    z = np.load(str(TAPE))
    i0 = start_day * 1440
    i1 = end_day * 1440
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


def entries(arr):
    n = len(arr["C"])
    return S.gen_signals(arr, W_MIN, X_PCT / 100.0, PF, n, 1)


def simulate_exits(arr, ent_t, ent_px, goal_pct, stop_pct, hold_min):
    n = len(arr["C"])
    H_arr = arr["H"]; L_arr = arr["L"]; C_arr = arr["C"]
    O_arr = arr["O"]; V_arr = arr["V"]
    G = goal_pct / 100.0
    X = stop_pct / 100.0
    out = []
    for ti in range(len(ent_t)):
        t = int(ent_t[ti])
        px = float(ent_px[ti])
        if t < 0 or t >= n or not np.isfinite(px) or px <= 0:
            continue
        idx0 = t + 1
        idx1 = min(idx0 + int(hold_min), n)
        M = idx1 - idx0
        if M <= 0:
            continue
        hh = H_arr[idx0:idx1]
        ll = L_arr[idx0:idx1]
        cc = C_arr[idx0:idx1]
        hit_s = ll <= px * (1.0 - X)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        hit_g = hh >= px * (1.0 + G)
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        cap = M - 1
        if si <= cap and si <= gi:
            off = si
            exit_base = px * (1.0 - X)
            oc = "stop"
        elif gi <= cap and gi < si:
            off = gi
            exit_base = px * (1.0 + G)
            oc = "goal"
        else:
            off = cap
            exit_base = float(cc[cap])
            oc = "time"
        exit_bar = idx0 + off
        gross = exit_base / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / px - 1.0)
        out.append({
            "entry_t": t, "entry_minute": t, "entry_px": px,
            "exit_bar": exit_bar, "exit_minute": exit_bar,
            "exit_base_px": exit_base, "outcome": oc,
            "day": int(t // 1440),
            "gross_base": gross,
            "net_pct_base": (gross - COST_RT) * 100.0,
            "worst_base_pct": (worst_gross - COST_RT) * 100.0,
            "worst_gross": worst_gross,
            "entry_day": int(t // 1440),
            "exit_day": int(exit_bar // 1440),
            "entry_hour_utc": int((t % 1440) // 60),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def select_seq(raw, start_minute=0):
    out = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < start_minute:
            continue
        if t["entry_minute"] < last_exit:
            continue
        out.append(t)
        last_exit = t["exit_minute"]
    return out


def trade_usd(t, order_usd=ORDER_USD):
    return order_usd * t["net_pct_base"] / 100.0


def main_stats(seq, days=N_DAYS):
    n = len(seq)
    pnls = [trade_usd(t) for t in seq]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    entries_days = [t["entry_day"] for t in seq]
    entry_min = [t["entry_minute"] for t in seq]
    gaps_entry = [entry_min[i + 1] - entry_min[i] for i in range(n - 1)]
    flat_gaps = [seq[i + 1]["entry_minute"] - seq[i]["exit_minute"]
                 for i in range(n - 1)]
    distinct_days = len(set(entries_days))
    # weekly buckets: 32 blocks of 7 days
    n_weeks = days // 7
    weekly_counts = [0] * n_weeks
    for d in entries_days:
        w = min(int(d // 7), n_weeks - 1)
        weekly_counts[w] += 1
    # balance path at $1,000 order with worst open mark
    balance = START_BAL
    peak = START_BAL
    worst_bal = START_BAL
    worst_mark_equity = START_BAL
    max_dd_mark = 0.0
    max_dd_real = 0.0
    max_dd_pct = 0.0
    equity_curve = []
    floor_touch = None
    target_touch = None
    losing_run = 0
    max_losing_run = 0
    losing_runs = []
    for t in seq:
        net = t["net_pct_base"]
        worst_net = t["worst_base_pct"]
        wmark = balance + ORDER_USD * min(0.0, worst_net / 100.0)
        new_bal = balance + trade_usd(t)
        if wmark <= FLOOR_BAL + 1e-9 and floor_touch is None:
            floor_touch = {"entry_day": t["entry_day"],
                           "entry_date": date_of(t["entry_day"]),
                           "entry_minute": t["entry_minute"],
                           "worst_mark_usd": round(wmark, 4),
                           "balance_before": round(balance, 4)}
        if new_bal >= TARGET_BAL - 1e-9 and target_touch is None:
            target_touch = {"entry_day": t["entry_day"],
                            "exit_day": t["exit_day"],
                            "exit_date": date_of(t["exit_day"]),
                            "balance_after": round(new_bal, 4)}
        worst_bal = min(worst_bal, wmark, new_bal)
        peak_before = max(peak, balance)
        max_dd_mark = max(max_dd_mark, peak_before - min(wmark, new_bal))
        max_dd_real = max(max_dd_real, peak - min(balance, new_bal))
        peak = max(peak, new_bal)
        worst_mark_equity = min(worst_mark_equity, min(wmark, new_bal))
        equity_curve.append({"entry_day": t["entry_day"],
                             "entry_date": date_of(t["entry_day"]),
                             "pnl_usd": round(trade_usd(t), 4),
                             "balance_before": round(balance, 4),
                             "worst_mark_usd": round(wmark, 4),
                             "balance_after": round(new_bal, 4)})
        if trade_usd(t) < 0:
            losing_run += 1
            max_losing_run = max(max_losing_run, losing_run)
        else:
            if losing_run > 0:
                losing_runs.append(losing_run)
            losing_run = 0
        balance = new_bal
    if losing_run > 0:
        losing_runs.append(losing_run)
    # drawdown percent of peak
    peak = START_BAL
    for t in seq:
        worst_net = t["worst_base_pct"]
        wmark = balance  # compute from curve below differently
    # use equity curve for marked dd pct
    bal = START_BAL
    pk = START_BAL
    for t in seq:
        wmark = bal + ORDER_USD * min(0.0, t["worst_base_pct"] / 100.0)
        pk_before = max(pk, bal)
        if pk_before > 0:
            max_dd_pct = max(max_dd_pct, 100.0 * (pk_before - min(wmark, bal + trade_usd(t))) / pk_before)
        pk = max(pk, bal + trade_usd(t))
        bal = bal + trade_usd(t)
    # monthly table
    months = []
    total = 0.0
    for m in range(1, 9):
        label = f"2026-{m:02d}"
        ts = [t for t in seq if month_of(t["entry_day"]) == label]
        p = [trade_usd(t) for t in ts]
        net = sum(p)
        total += net
        months.append({
            "month": label,
            "month_name": (datetime(2026, m, 1).strftime("%b")),
            "trades": len(ts),
            "wins": sum(1 for x in p if x > 0),
            "losses": sum(1 for x in p if x <= 0),
            "net_usd": round(net, 2),
            "mean_net_pct": round(sum(t["net_pct_base"] for t in ts) / len(ts), 4) if ts else 0.0,
            "sum_net_pct": round(sum(t["net_pct_base"] for t in ts), 4),
        })
    outcomes = collections.Counter(t["outcome"] for t in seq)
    return {
        "days": days,
        "trades": n,
        "raw_signals": None,
        "avg_days_between_raw_signals": None,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / n, 4) if n else 0.0,
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else 0.0,
        "biggest_win_usd": round(max(wins), 2) if wins else 0.0,
        "biggest_loss_usd": round(min(losses), 2) if losses else 0.0,
        "total_net_usd": round(sum(pnls), 2),
        "avg_net_usd_per_trade": round(float(np.mean(pnls)), 2) if pnls else 0.0,
        "avg_trades_per_week": round(n / (days / 7.0), 3),
        "avg_trades_per_month": round(n / (days / (365.25 / 12.0)), 3),
        "avg_days_between_entries": round((entry_min[-1] - entry_min[0]) / (n - 1) / 1440.0, 2) if n > 1 else None,
        "avg_days_per_trade_including_edges": round(days / n, 2) if n else None,
        "longest_gap_between_entries_days": round(max(gaps_entry) / 1440.0, 2) if gaps_entry else None,
        "longest_flat_gap_exit_to_entry_days": round(max(flat_gaps) / 1440.0, 2) if flat_gaps else None,
        "days_with_entry": distinct_days,
        "share_days_with_entry": round(distinct_days / days, 4) if days else 0.0,
        "weekly_counts": weekly_counts,
        "weekly_mean": round(float(np.mean(weekly_counts)), 3),
        "weekly_median": round(float(np.median(weekly_counts)), 3),
        "weekly_p90": round(float(np.percentile(weekly_counts, 90)), 3),
        "weekly_p95": round(float(np.percentile(weekly_counts, 95)), 3),
        "weekly_max": int(max(weekly_counts)),
        "longest_losing_run": int(max_losing_run),
        "losing_runs": losing_runs,
        "worst_balance": round(worst_bal, 2),
        "final_balance": round(balance, 2),
        "worst_drawdown_marked_usd": round(max_dd_mark, 2),
        "worst_drawdown_realised_usd": round(max_dd_real, 2),
        "worst_drawdown_pct_of_peak": round(max_dd_pct, 2),
        "floor_touch": floor_touch,
        "target_touch": target_touch,
        "outcomes": dict(outcomes),
        "month_table": months,
        "top_trade_days": equity_curve[:0],
    }


def walk_39(seq):
    """Full 39-day walk from $1,000, $1,000 order, no early stop."""
    balance = START_BAL
    worst_bal = START_BAL
    peak = START_BAL
    max_dd = 0.0
    floor_touch = None
    target_touch = None
    trades = []
    losing_run = 0
    max_losing_run = 0
    for t in seq:
        net = t["net_pct_base"]
        worst_net = t["worst_base_pct"]
        wmark = balance + ORDER_USD * min(0.0, worst_net / 100.0)
        new_bal = balance + trade_usd(t)
        worst_bal = min(worst_bal, wmark, new_bal)
        peak_before = max(peak, balance)
        max_dd = max(max_dd, peak_before - min(wmark, new_bal))
        peak = max(peak, new_bal)
        if wmark <= FLOOR_BAL + 1e-9 and floor_touch is None:
            floor_touch = {"at": "open_mark", "entry_day": t["entry_day"],
                           "entry_date": date_of(t["entry_day"]),
                           "worst_mark_usd": round(wmark, 4),
                           "balance_before": round(balance, 4)}
        if new_bal <= FLOOR_BAL + 1e-9 and floor_touch is None:
            floor_touch = {"at": "close", "entry_day": t["entry_day"],
                           "exit_day": t["exit_day"],
                           "balance_after": round(new_bal, 4)}
        if new_bal >= TARGET_BAL - 1e-9 and target_touch is None:
            target_touch = {"entry_day": t["entry_day"],
                            "exit_day": t["exit_day"],
                            "exit_date": date_of(t["exit_day"]),
                            "balance_after": round(new_bal, 4)}
        if trade_usd(t) < 0:
            losing_run += 1
            max_losing_run = max(max_losing_run, losing_run)
        else:
            losing_run = 0
        trades.append({
            "entry_day": t["entry_day"], "entry_date": date_of(t["entry_day"]),
            "exit_day": t["exit_day"], "exit_date": date_of(t["exit_day"]),
            "entry_px": round(float(t["entry_px"]), 6),
            "exit_px": round(float(t["exit_base_px"]), 6),
            "outcome": t["outcome"],
            "net_pct": round(float(net), 4),
            "pnl_usd": round(trade_usd(t), 2),
            "balance_before": round(balance, 2),
            "worst_mark_usd": round(wmark, 2),
            "balance_after": round(new_bal, 2),
        })
        balance = new_bal
    return {
        "days": UNSEEN_DAYS,
        "start": date_of(UNSEEN_START_DAY),
        "end": date_of(UNSEEN_START_DAY + UNSEEN_DAYS - 1),
        "start_balance": START_BAL,
        "final_balance": round(balance, 2),
        "worst_balance": round(worst_bal, 2),
        "trades": len(seq),
        "wins": sum(1 for t in seq if t["net_pct_base"] > 0),
        "losses": sum(1 for t in seq if t["net_pct_base"] <= 0),
        "net_usd": round(balance - START_BAL, 2),
        "profit_pct": round(100.0 * (balance / START_BAL - 1.0), 2),
        "worst_drawdown_marked_usd": round(max_dd, 2),
        "longest_losing_run": int(max_losing_run),
        "floor_touch": floor_touch,
        "target_touch": target_touch,
        "pass_contest": bool(target_touch is not None and (
            floor_touch is None or (
                (target_touch["exit_day"] * 1440 + 0) <
                (floor_touch["entry_day"] * 1440 + 0)))),
        "trade_list": trades,
        "outcomes": dict(collections.Counter(t["outcome"] for t in seq)),
    }


def fmt(x, d=2):
    if x is None:
        return "-"
    return f"{x:,.{d}f}"


def build_report(doc):
    L = []
    u = doc["unseen_39"]
    L.append("# AVAX dip forecast sheet for live forward test (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only; no book started; no live file changed.")
    L.append("- Rule: AVAXUSD dip, stop 2.0%, full size, 5% risk, $1,000 slot cap, cost 0.08% round trip.")
    L.append("")
    L.append("## 1. Plain-steps sheet (copy by hand on a phone)")
    L.append("")
    for line in doc["plain_sheet"]["steps"]:
        L.append(f"- {line}")
    L.append("")
    L.append("## 2. Expected behaviour on the 224-day main tape")
    L.append("")
    e = doc["expected"]
    L.append(f"- Trades: {e['trades']} in {e['days']} days; raw signals: {e['raw_signals']}.")
    L.append(f"- Average: {e['avg_trades_per_week']:.2f} trades per week; {e['avg_trades_per_month']:.2f} trades per month (30.44 days); {e['avg_days_between_entries']:.2f} days between taken entries (one trade every {e['avg_days_per_trade_including_edges']:.2f} days including the two edges); all raw signals average {e['avg_days_between_raw_signals']:.2f} days apart.")
    L.append(f"- Longest gap between entries: {e['longest_gap_between_entries_days']:.2f} days; longest flat gap after an exit: {e['longest_flat_gap_exit_to_entry_days']:.2f} days.")
    L.append(f"- Days with a trade entry: {e['days_with_entry']} / {e['days']} ({100 * e['share_days_with_entry']:.1f}%).")
    L.append(f"- Win rate: {100 * e['win_rate']:.1f}% ({e['wins']} wins, {e['losses']} losses).")
    L.append(f"- Average win: ${e['avg_win_usd']:.2f}; average loss: -${abs(e['avg_loss_usd']):.2f}; biggest win: ${e['biggest_win_usd']:.2f}; biggest loss: -${abs(e['biggest_loss_usd']):.2f}.")
    L.append(f"- Total net: ${e['total_net_usd']:.2f} (${e['avg_net_usd_per_trade']:.2f} per trade) at $1,000 order; outcomes: {e['outcomes']}.")
    L.append(f"- Worst balance: ${e['worst_balance']:.2f}; worst marked drawdown: ${e['worst_drawdown_marked_usd']:.2f}; worst realised drawdown: ${e['worst_drawdown_realised_usd']:.2f}; longest losing run: {e['longest_losing_run']}.")
    L.append("")
    L.append("## 3. Red flags for the live forward test")
    L.append("")
    rf = doc["red_flags"]
    L.append(f"- Trade count per week: worry above **{rf['weekly_trade_worry_above']} trades in one week** (historical weekly mean {e['weekly_mean']:.2f}, p95 {e['weekly_p95']:.2f}, max {e['weekly_max']}).")
    L.append(f"- Losing run: stop after **{rf['losing_run_stop_at']} losses in a row** (historical longest {e['longest_losing_run']}).")
    L.append(f"- Drawdown: stop if equity falls **${rf['drawdown_stop_usd']:.0f} from its peak** (historical worst marked ${e['worst_drawdown_marked_usd']:.2f}, realised ${e['worst_drawdown_realised_usd']:.2f}; {e['worst_drawdown_pct_of_peak']:.2f}% of peak).")
    L.append(f"- {rf['note']}")
    L.append("")
    L.append(f"## 4. 39 unseen days rerun ({u['start']}..{u['end']})")
    L.append("")
    u = doc["unseen_39"]
    L.append(f"- Start ${u['start_balance']:,.0f}; final **${u['final_balance']:,.2f}**; worst **${u['worst_balance']:,.2f}**; trades **{u['trades']}** ({u['wins']} wins, {u['losses']} losses); net ${u['net_usd']:.2f} ({u['profit_pct']:.2f}%).")
    L.append(f"- Floor touch: {u['floor_touch'] if u['floor_touch'] else 'none'}; target touch: {u['target_touch'] if u['target_touch'] else 'none'}; outcomes: {u['outcomes']}.")
    L.append("")
    L.append("## 5. Month table on the main tape (at $1,000 order)")
    L.append("")
    L.append("| Month | Trades | Wins | Losses | Net $ | Mean net % / trade |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for m in e["month_table"]:
        note = " (1-12 only)" if m["month"] == "2026-08" else ""
        L.append(f"| {m['month']} ({m['month_name']}){note} | {m['trades']} | {m['wins']} | {m['losses']} | {m['net_usd']:.2f} | {m['mean_net_pct']:.2f} |")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_forecast_rambo.json`, `sequence_avaxdip_forecast_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr = load_avax_slice(0, N_DAYS)
    et, ep = entries(arr)
    raw = simulate_exits(arr, et, ep, G_PCT, STOP_PCT, H_MIN)
    seq = select_seq(raw, 0)
    print("main raw", len(et), "trades", len(seq), flush=True)
    e = main_stats(seq, N_DAYS)
    e["raw_signals"] = len(et)
    e["avg_days_between_raw_signals"] = (round((int(et[-1]) - int(et[0])) / (len(et) - 1) / 1440.0, 2)
                                         if len(et) > 1 else None)
    print("main stats", {k: e[k] for k in (
        "trades", "wins", "losses", "win_rate", "avg_win_usd", "avg_loss_usd",
        "avg_trades_per_week", "avg_trades_per_month",
        "avg_days_between_entries", "longest_gap_between_entries_days",
        "longest_flat_gap_exit_to_entry_days", "share_days_with_entry",
        "weekly_counts", "weekly_mean", "weekly_p95", "weekly_max",
        "longest_losing_run", "worst_drawdown_marked_usd",
        "worst_drawdown_realised_usd", "worst_balance")}, flush=True)
    print("month", e["month_table"], flush=True)

    # Red-flag thresholds, based on history with simple round numbers.
    weekly_worry = max(3, int(e["weekly_max"]))
    # Stop on one more loss than the worst run seen on the 224-day tape.
    losing_stop = int(e["longest_losing_run"]) + 1
    dd_stop = float(math.ceil((e["worst_drawdown_marked_usd"] + 1.0) / 10.0) * 10.0)
    red_flags = {
        "weekly_trade_worry_above": weekly_worry,
        "weekly_trade_worry_actual_at_or_above": weekly_worry + 1,
        "weekly_trade_basis": f"historical weekly counts mean {e['weekly_mean']}, p95 {e['weekly_p95']}, max {e['weekly_max']}",
        "losing_run_stop_at": losing_stop,
        "losing_run_basis": f"historical longest losing run {e['longest_losing_run']}",
        "drawdown_stop_usd": dd_stop,
        "drawdown_basis": f"historical worst marked drawdown ${e['worst_drawdown_marked_usd']:.2f} (realised ${e['worst_drawdown_realised_usd']:.2f})",
        "note": "A flag is a signal to pause and review, not an automatic live order. No live file changed.",
    }

    # 39 unseen days slice.
    arr39 = load_avax_slice(UNSEEN_START_DAY, UNSEEN_START_DAY + UNSEEN_DAYS)
    et39, ep39 = entries(arr39)
    raw39 = simulate_exits(arr39, et39, ep39, G_PCT, STOP_PCT, H_MIN)
    seq39 = select_seq(raw39, 0)
    u = walk_39(seq39)
    print("unseen39", {k: u[k] for k in (
        "start", "end", "final_balance", "worst_balance", "trades",
        "wins", "losses", "floor_touch", "target_touch", "pass_contest")}, flush=True)

    plain_steps = [
        "Pair: AVAX/USD on Kraken Funded. One position only.",
        "Entry condition: look back 15 minutes. Price must fall 2.5% or more from the close 15 minutes ago (close <= close 15m ago * 0.975).",
        "After that drop, track the lowest 1-minute close. Wait for the turn up: a 1-minute close at or above that low plus 0.625% (low * 1.00625).",
        "Entry price: buy at the open of the next 1-minute bar after the turn-up close. That next open is the push price used in these tests. If the next open is not available, skip.",
        "Take profit: sell at entry * 1.05 (+5%). Example: entry $10.00 -> goal $10.50.",
        "Stop loss: sell at entry * 0.98 (-2%). Example: entry $10.00 -> stop $9.80.",
        "Time exit: sell at the close of the 60th minute after entry if neither goal nor stop hit first.",
        "Size at $1,000 balance: order $1,000. Rule: order = min($1,000 slot, 5% * balance / 2% stop). At $1,000 balance that is $2,500 before the slot cap, so the order is $1,000. Never more than one position.",
        "Fee: 0.08% round trip is included in all results. Example on $1,000 order: goal +$49.20 after fee; stop -$20.80 after fee.",
        "Tie rule: if both stop and goal are in the same minute, the stop is used first. Skip any new signal while a trade is open.",
    ]

    doc = {
        "format": "scout_sequence_avaxdip_forecast_result_v1",
        "kind": "sequence_avaxdip_forecast_forward_sheet",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "tape": {
            "file": "race_bars_back.npz",
            "main_start": "2026-01-01",
            "main_end": "2026-08-12",
            "main_days": N_DAYS,
            "unseen_start": "2026-08-13",
            "unseen_end": "2026-09-20",
            "unseen_days": UNSEEN_DAYS,
            "cost_rt": COST_RT,
        },
        "setup": {
            "coin": "AVAXUSD",
            "pattern": "dip",
            "window_min": W_MIN,
            "entry_move_pct": X_PCT,
            "pullback_frac": PF,
            "pullback_pct": P_PCT,
            "goal_pct": G_PCT,
            "stop_pct": STOP_PCT,
            "hold_min": H_MIN,
            "positions": 1,
            "risk_pct": RISK_PCT,
            "slot_usd": SLOT_USD,
            "fill": "next 1m open; plain fill",
            "tie_rule": "stop first on same-bar tie",
            "cost_rt": COST_RT,
        },
        "plain_sheet": {"steps": plain_steps},
        "expected": e,
        "red_flags": red_flags,
        "unseen_39": u,
        "verdict": (
            f"AVAX dip stop 2.0% forecast: {e['trades']} trades in 224 days "
            f"({e['avg_trades_per_week']:.2f}/week, {e['avg_trades_per_month']:.2f}/month), "
            f"win rate {100 * e['win_rate']:.1f}%, avg win ${e['avg_win_usd']:.2f}, "
            f"avg loss -${abs(e['avg_loss_usd']):.2f}; 39 unseen days: final "
            f"${u['final_balance']:.2f}, worst ${u['worst_balance']:.2f}, "
            f"{u['trades']} trades. Paper only; no live change."),
    }
    out = json.loads(json.dumps(doc, default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print(doc["verdict"])
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
