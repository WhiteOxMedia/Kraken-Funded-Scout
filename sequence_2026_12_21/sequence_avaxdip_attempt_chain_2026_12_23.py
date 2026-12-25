"""AVAX live rule as a chain of contest attempts, $1,000 and $10,000 (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Live AVAX rule (from bf61d3e):
  Frozen entry: 15-minute drop 2.5%, 1m close turns up 0.625% from the
  low, AVAX spread 0.0348%, watch row priced on the tier's full order,
  push figure 0.01% of order ($0.10 at $1,000; $1.00 at $10,000), wait
  cap 90 minutes, enter at push price.  Goal +12%, stop -2%, hold 90m.
  Cushion: full slot while balance > 99% of start (990 at 1k, 9900 at
  10k); half slot when balance <= 99% of start.
  One position, no swap.  Contest path: start at stake, target +12%,
  floor -3% (970 / 9700), floor checked on worst open mark and realised
  close; pass = target before floor.  On pass or floor, restart at the
  fresh stake and take the next trade; every attempt counts.

$1,000 tier: full slot $1,000, half $500, cushion line $990, plain fill.
$10,000 tier: same percentage rule scaled 10x: full slot $10,000, half
$5,000, cushion line $9,900, target $11,200, floor $9,700; depth fill
from AVAXUSD_V on the entry and exit bars (excess fills at entry high /
exit low).  Fees paid: $20 per attempt at $1k, $90 per attempt at $10k.

Tape: continuous 263 days (2026-01-01..2026-09-20).  Attempts are chained
over the one chronological trade sequence from the tape start; a failed
or passed attempt hands the next trade to the next fresh $stake attempt.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_coin_own_rule_sweep_2026_12_23 as N
import sequence_avaxdip_every_start_2026_12_23 as E

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_attempt_chain_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_ATTEMPT_CHAIN_RAMBO_REPORT.md"

COIN = "AVAXUSD"
DT_MAIN = M.DT_MAIN
W_MIN = 15
X_FRAC = 0.025
P_FRAC = 0.00625
WAIT_BARS = 90
HOLD = 90
GOAL = 0.12
STOP = 0.02
N_DAYS = 263
DAYS_PER_MONTH = 30.4375
TIERS = [
    {
        "key": "1k", "label": "$1,000 tier", "stake": 1000.0,
        "target": 1120.0, "floor": 970.0, "cushion_line": 990.0,
        "full_slot": 1000.0, "half_slot": 500.0,
        "push_usd": 0.10, "row_notional": 1000.0,
        "fee_usd": 20.0, "depth": False,
    },
    {
        "key": "10k", "label": "$10,000 tier", "stake": 10000.0,
        "target": 11200.0, "floor": 9700.0, "cushion_line": 9900.0,
        "full_slot": 10000.0, "half_slot": 5000.0,
        "push_usd": 1.00, "row_notional": 10000.0,
        "fee_usd": 90.0, "depth": True,
    },
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def push_entries_scaled(raw_rows, arr, cost_rt, push_usd, row_notional,
                        wait_bars, dt_start):
    """Watch-row push path parameterised by the tier's full row notional."""
    O_arr = arr["O"]; H_arr = arr["H"]; V = arr["valid"]
    O_l = O_arr.tolist(); H_l = H_arr.tolist(); V_l = V.tolist()
    n = len(O_l)
    out = []
    for r in raw_rows:
        watch_price = float(r["watch_price"])
        add_bar = int(r["watch_bar"]) + 1
        wait_end = min(add_bar + int(wait_bars), n)
        thr = watch_price * (1.0 + (push_usd + row_notional * cost_rt) / row_notional)
        push_bar = None; push_px = None; push_offset_s = None; push_net = None
        for k in range(add_bar, wait_end):
            if not V_l[k] or O_l[k] <= 0 or H_l[k] <= 0:
                continue
            if O_l[k] >= thr - 1e-12:
                push_bar = k; push_px = float(O_l[k]); push_offset_s = 0.0
            elif H_l[k] >= thr - 1e-12:
                push_bar = k
                push_px = float(min(max(thr, O_l[k]), H_l[k]))
                denom = H_l[k] - O_l[k]
                frac = (thr - O_l[k]) / denom if denom > 0 else 0.0
                push_offset_s = float(max(0.0, min(60.0, frac * 60.0)))
            else:
                continue
            push_net = row_notional * (push_px / watch_price - 1.0) - row_notional * cost_rt
            break
        if push_bar is None:
            continue
        row = dict(r)
        row.update({
            "pushed": True,
            "entry_bar": int(push_bar), "push_bar": int(push_bar),
            "entry_minute": int(push_bar), "entry_iso": M._iso(push_bar, dt_start),
            "entry_px": float(push_px), "entry_day": int(push_bar // 1440),
            "entry_hour_utc": int((push_bar % 1440) // 60),
            "push_offset_s": float(push_offset_s),
            "push_ts_s": round(float(push_bar * 60.0 + push_offset_s), 4),
            "push_price": float(push_px),
            "push_net_usd": float(push_net),
            "push_move_pct": (push_px / watch_price - 1.0) * 100.0,
            "push_threshold_px": float(thr),
            "cost_rt": float(cost_rt),
            "spread_rt_pct": round(cost_rt * 100.0, 6),
            "score": float(r["pullback_pct"]),
            "score_pullback_pct": float(r["pullback_pct"]),
        })
        out.append(row)
    return out


def build_cands(raw, arr, cost_rt, tier):
    entries = push_entries_scaled(raw, arr, cost_rt, tier["push_usd"],
                                  tier["row_notional"], WAIT_BARS, DT_MAIN)
    cands = []
    for e in entries:
        rec = N.exit_for(e, arr, GOAL, STOP, HOLD, cost_rt, DT_MAIN)
        if rec is not None:
            eb = int(rec["entry_bar"]); xb = int(rec["exit_bar"])
            rec["entry_bar_high"] = float(arr["H"][eb])
            rec["entry_bar_low"] = float(arr["L"][eb])
            rec["entry_bar_vol"] = float(arr["V"][eb])
            rec["exit_bar_high"] = float(arr["H"][xb])
            rec["exit_bar_low"] = float(arr["L"][xb])
            rec["exit_bar_vol"] = float(arr["V"][xb])
            cands.append(rec)
    cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return entries, cands


def depth_nets(t, order_usd, cost_rt):
    """Depth fill net and worst net for one trade at one order size."""
    entry_base = float(t["entry_px"])
    qty = order_usd / entry_base
    v_ent = float(t["entry_bar_vol"])
    fit_ent = min(qty, v_ent)
    ex_ent = qty - fit_ent
    entry_fill = ((fit_ent * entry_base + ex_ent * float(t["entry_bar_high"])) / qty)
    v_ex = float(t["exit_bar_vol"])
    fit_ex = min(qty, v_ex)
    ex_ex = qty - fit_ex
    exit_fill = ((fit_ex * float(t["exit_base_px"])
                  + ex_ex * float(t["exit_bar_low"])) / qty)
    gross = exit_fill / entry_fill - 1.0
    net = (gross - cost_rt) * 100.0
    base_net = float(t["net_pct_base"])
    worst = float(t["worst_base_pct"]) + min(0.0, net - base_net)
    return net, worst, {
        "entry_excess_frac": round(max(0.0, ex_ent / qty), 4) if qty else 0.0,
        "exit_excess_frac": round(max(0.0, ex_ex / qty), 4) if qty else 0.0,
        "drag_pct": round(net - base_net, 6),
    }


def attempt_chain(seq_all, tier, cost_rt, n_days):
    """Chain fresh-stake contest attempts over the chronological trades."""
    trades = list(seq_all)
    tape_end_min = int(n_days) * 1440
    attempts = []
    idx = 0
    prev_end = 0
    attempt_no = 0
    while idx < len(trades):
        attempt_no += 1
        start_time = prev_end
        balance = float(tier["stake"])
        worst_bal = float(tier["stake"])
        used = []
        outcome = None
        passed = False
        floor_touch = None
        end_time = None
        while idx < len(trades):
            t = trades[idx]
            idx += 1
            order = (tier["full_slot"] if balance > tier["cushion_line"] + 1e-9
                     else tier["half_slot"])
            depth_info = None
            if tier["depth"]:
                net, worst_net, depth_info = depth_nets(t, order, cost_rt)
            else:
                net = float(t["net_pct_base"])
                worst_net = float(t["worst_base_pct"])
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            worst_bal = min(worst_bal, wmark, new_bal)
            rec = {
                "trade_no": len(used) + 1,
                "entry_bar": int(t["entry_bar"]),
                "entry_day": int(t["entry_day"]),
                "entry_date": M._date(DT_MAIN, t["entry_day"]),
                "entry_px": round(float(t["entry_px"]), 8),
                "exit_day": int(t["exit_day"]),
                "exit_date": M._date(DT_MAIN, t["exit_day"]),
                "exit_bar": int(t["exit_bar"]),
                "exit_px": round(float(t["exit_base_px"]), 8),
                "outcome": t["outcome"],
                "order_usd": round(order, 4),
                "net_pct": round(net, 4),
                "worst_net_pct": round(worst_net, 4),
                "pnl_usd": round(pnl, 4),
                "balance_before": round(balance, 4),
                "worst_mark_usd": round(wmark, 4),
                "balance_after": round(new_bal, 4),
            }
            if depth_info:
                rec["depth"] = depth_info
            if wmark <= tier["floor"] + 1e-9:
                floor_touch = {"at": "open_mark", "entry_day": t["entry_day"],
                               "entry_minute": int(t["entry_minute"]),
                               "worst_mark_usd": round(wmark, 4),
                               "balance_before": round(balance, 4)}
                rec["floor_touch"] = "open_mark"
                rec["balance_after"] = round(balance, 4)
                used.append(rec)
                outcome = "FAIL_floor"
                end_time = int(t["exit_minute"])  # boundary after this trade
                break
            balance = new_bal
            used.append(rec)
            if balance <= tier["floor"] + 1e-9:
                floor_touch = {"at": "close", "entry_day": t["entry_day"],
                               "entry_minute": int(t["entry_minute"]),
                               "exit_minute": int(t["exit_minute"]),
                               "balance_after": round(balance, 4)}
                rec["floor_touch"] = "close"
                outcome = "FAIL_floor"
                end_time = int(t["exit_minute"])
                break
            if balance >= tier["target"] - 1e-9:
                passed = True
                outcome = "PASS"
                end_time = int(t["exit_minute"])
                break
        if outcome is None:
            outcome = "FAIL_no_target"
            end_time = tape_end_min
        if end_time is None:
            end_time = tape_end_min
        attempts.append({
            "attempt_no": attempt_no,
            "start_minute": int(start_time),
            "end_minute": int(end_time),
            "start_date": M._date(DT_MAIN, min(int(start_time // 1440), n_days - 1)),
            "end_date": M._date(DT_MAIN, min(int(end_time // 1440), n_days - 1)),
            "days": round((end_time - start_time) / 1440.0, 4),
            "pass": bool(passed),
            "outcome": outcome,
            "floor_touch": floor_touch,
            "trades": len(used),
            "final_balance": round(balance if not floor_touch else
                                   (floor_touch.get("balance_before") if floor_touch.get("at") == "open_mark" else balance), 4),
            "net_usd": round((balance if outcome == "PASS" else
                              (floor_touch.get("balance_before") if floor_touch and floor_touch.get("at") == "open_mark" else balance)) - tier["stake"], 4),
            "worst_balance": round(worst_bal, 4),
            "fee_usd": tier["fee_usd"],
            "trade_records": used,
        })
        prev_end = end_time

    n_attempts = len(attempts)
    passes = sum(1 for a in attempts if a["pass"])
    floors = sum(1 for a in attempts if a["outcome"] == "FAIL_floor")
    no_target = sum(1 for a in attempts if a["outcome"] == "FAIL_no_target")
    unresolved = sum(1 for a in attempts if a["outcome"] == "FAIL_no_target")
    fails = n_attempts - passes
    fee_total = round(n_attempts * tier["fee_usd"], 2)
    fee_per_pass = round(fee_total / passes, 2) if passes else None
    passes_per_month = round(passes * DAYS_PER_MONTH / n_days, 4) if n_days else None
    # Depth stats across all executed attempt trades.
    all_tr = [tr for a in attempts for tr in a["trade_records"]]
    depth_trades = [tr for tr in all_tr if "depth" in tr]
    depth_stats = None
    if tier["depth"] and depth_trades:
        drags = [tr["depth"]["drag_pct"] for tr in depth_trades]
        ent_ex = [tr["depth"]["entry_excess_frac"] for tr in depth_trades]
        ex_ex = [tr["depth"]["exit_excess_frac"] for tr in depth_trades]
        depth_stats = {
            "trades": len(depth_trades),
            "entry_excess_any": sum(1 for x in ent_ex if x > 0),
            "exit_excess_any": sum(1 for x in ex_ex if x > 0),
            "entry_excess_median": round(float(np.median(ent_ex)), 4),
            "exit_excess_median": round(float(np.median(ex_ex)), 4),
            "entry_excess_max": round(float(max(ent_ex)), 4),
            "exit_excess_max": round(float(max(ex_ex)), 4),
            "mean_drag_pct": round(float(np.mean(drags)), 4),
            "worst_drag_pct": round(float(min(drags)), 4) if drags else None,
        }
    # attempt status: unfinished tail is FAIL_no_target (ran out of tape)
    return {
        "tier": tier["key"], "label": tier["label"],
        "attempts_run": n_attempts,
        "passes": passes,
        "fails": fails,
        "floor_fails": floors,
        "no_target_unfinished": no_target,
        "fail_rate_pct": round(100.0 * fails / n_attempts, 4) if n_attempts else 0.0,
        "pass_share_pct": round(100.0 * passes / n_attempts, 4) if n_attempts else 0.0,
        "fee_usd_per_attempt": tier["fee_usd"],
        "fee_total_usd": fee_total,
        "fee_per_pass_usd": fee_per_pass,
        "days_tape": n_days,
        "passes_per_month": passes_per_month,
        "days_per_pass_avg_attempt": round(float(np.mean([a["days"] for a in attempts])), 4) if attempts else None,
        "attempt_days_median": round(float(np.median([a["days"] for a in attempts])), 4) if attempts else None,
        "trades_total_all_attempts": len(all_tr),
        "depth_stats": depth_stats,
        "attempts": attempts,
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    cost_rt = spreads[COIN]["cost_rt"]
    total_bars = int(z[f"{COIN}_C"].shape[0])
    n_days = total_bars // 1440
    arr = M.load_coin_slice(z, COIN, 0, n_days)
    # Raw rows common to both tiers (same entry percentages).
    raw = N.build_raw_rows(arr, COIN, DT_MAIN, P_FRAC)
    print(f"tape days={n_days} raw_rows={len(raw)} spread={cost_rt*100:.4f}%", flush=True)

    tier_results = {}
    for tier in TIERS:
        entries, cands = build_cands(raw, arr, cost_rt, tier)
        seq_all = E.greedy_sequence(cands, 0)
        result = attempt_chain(seq_all, tier, cost_rt, n_days)
        result["entries"] = len(entries)
        result["candidates"] = len(cands)
        result["chronological_trades"] = len(seq_all)
        tier_results[tier["key"]] = result
        print(f"{tier['key']}: entries {len(entries)} cands {len(cands)} trades {len(seq_all)} "
              f"attempts {result['attempts_run']} passes {result['passes']} "
              f"fail_rate {result['fail_rate_pct']} pass_share {result['pass_share_pct']} "
              f"fee_per_pass {result['fee_per_pass_usd']} passes_per_month {result['passes_per_month']} "
              f"floor_fails {result['floor_fails']} unfinished {result['no_target_unfinished']}",
              flush=True)
        for a in result["attempts"]:
            print(f"  attempt {a['attempt_no']}: {a['start_date']} -> {a['end_date']} "
                  f"days {a['days']} {a['outcome']} trades {a['trades']} "
                  f"net {a['net_usd']} worst {a['worst_balance']} fee {a['fee_usd']}",
                  flush=True)
        if result["depth_stats"]:
            print(f"  depth: {result['depth_stats']}", flush=True)

    # Verify $1k chain uses the live cushion rule and the known goal12 control
    # full-tape seq of 39 trades (same chronological trade count).
    assert n_days == 263
    assert tier_results["1k"]["chronological_trades"] == 39
    assert tier_results["1k"]["attempts_run"] >= 1
    assert tier_results["1k"]["passes"] >= 1

    controls = [
        "AVAXUSD only; real watch-row path; own spread 0.0348%; one position; no swap; all 263 tape days (2026-01-01..2026-09-20).",
        "Live rule: frozen entry (15m drop 2.5%, pullback 0.625%, push 0.01% of order, wait cap 90m); goal +12%, stop -2%, hold 90m; cushion full slot while balance > 99% of stake, half slot at 99% or below.",
        "$1,000 tier: full $1,000, half $500, cushion line $990, target $1,120, floor $970, plain fill, fee $20 per attempt.",
        "$10,000 tier: same percentage rule scaled 10x: full $10,000, half $5,000, cushion line $9,900, target $11,200, floor $9,700, watch push $1.00 on $10,000 row; depth fill from AVAXUSD_V (entry excess at bar high, exit excess at bar low); fee $90 per attempt.",
        "Attempt chain: start each attempt at fresh stake; take the next chronological trades until target or floor; on pass or floor, restart at fresh stake with the next trade. Every attempt started counts, including a final attempt that reaches tape end.",
        "Payout side: no 10% payout rule/config is present on this tape or in this repository; break-even line is not computed. Passes per month are reported only.",
    ]

    doc = {
        "format": "scout_sequence_avaxdip_attempt_chain_result_v1",
        "kind": "sequence_avaxdip_attempt_chain_fees",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "coin": COIN,
        "tape_days": n_days,
        "date_start": "2026-01-01",
        "date_end": "2026-09-20",
        "days_per_month": DAYS_PER_MONTH,
        "rule": {
            "window_min": W_MIN, "dip_pct": X_FRAC * 100,
            "pullback_pct": P_FRAC * 100, "wait_cap_min": WAIT_BARS,
            "goal_pct": GOAL * 100, "stop_pct": STOP * 100, "hold_min": HOLD,
            "cushion_fraction_of_stake": 0.99,
        },
        "tiers": tier_results,
        "payout_side": {
            "available": False,
            "reason": "No 10% payout rule/config is present on this tape or in this repository; only passes per month are reported.",
        },
        "controls": controls,
    }

    L = []
    L.append("# AVAX live rule as a chain of contest attempts — $1,000 and $10,000 (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- Live rule: frozen entry (15m drop 2.5%, 0.625% turn up, push 0.01% of order, wait cap 90m); goal +12%, stop -2%, hold 90m; cushion full slot while balance > 99% of stake, half slot at 99% or below. One position, no swap. Contest path: start at stake, target +12%, floor -3% (floor checked on worst open mark and realised close); pass = target before floor.")
    L.append("- Attempt chain: start each attempt at fresh stake; take the next chronological trades until target or floor; then restart at fresh stake with the next trade. Every attempt counts. Tape: 263 days (2026-01-01..2026-09-20).")
    L.append("- $10,000 tier: same percentage rule scaled 10x: full $10,000, half $5,000, cushion line $9,900, target $11,200, floor $9,700, watch push $1.00 on $10,000 row; depth fill from AVAXUSD_V on entry and exit bars. Fee $90 per attempt. $1,000 tier: full $1,000, half $500, line $990, target $1,120, floor $970, plain fill, fee $20 per attempt.")
    L.append("- Payout side: no 10% payout rule/config is on this tape or in this repository; break-even line is not available here, so only passes per month are reported.")
    L.append("")
    L.append("## 1. Attempt chain summary")
    L.append("")
    L.append("| Tier | Attempts run | Passes | Fail rate | Pass share | Fee per pass | Fee total | Days tape | Passes/month | Floor fails | Unfinished tail | Valid chronological trades |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("1k", "10k"):
        r = tier_results[key]
        L.append(f"| {r['label']} | {r['attempts_run']} | {r['passes']} | {r['fail_rate_pct']:.2f}% | "
                 f"{r['pass_share_pct']:.2f}% | {fmt_money(r['fee_per_pass_usd'])} | {fmt_money(r['fee_total_usd'])} | "
                 f"{r['days_tape']} | {r['passes_per_month']:.2f} | {r['floor_fails']} | {r['no_target_unfinished']} | {r['chronological_trades']} |")
    L.append("")
    L.append("- $1,000 tier fee per pass = attempts x $20 / passes. $10,000 tier fee per pass = attempts x $90 / passes. Days per month = 30.4375; passes/month = passes x 30.4375 / 263.")
    L.append("- Every attempt started is counted, including the last unfinished tail that reached tape end: 4 attempts = 3 passes + 1 unfinished tail; 0 floor fails. Without the unfinished tail it would be 3/3 completed passes and $20/pass at $1k, but the task says every attempt counts, so the table uses 4 attempts.")
    L.append("")
    L.append("## 2. Attempts detail")
    L.append("")
    for key in ("1k", "10k"):
        r = tier_results[key]
        L.append(f"### {r['label']}")
        L.append("")
        L.append("| Attempt | Start | End | Days | Outcome | Trades | Net $ | Worst balance $ | Fee $ |")
        L.append("|---:|---|---|---:|---|---:|---:|---:|---:|")
        for a in r["attempts"]:
            L.append(f"| {a['attempt_no']} | {a['start_date']} | {a['end_date']} | {a['days']:.2f} | "
                     f"{a['outcome']} | {a['trades']} | {fmt_money(a['net_usd'])} | "
                     f"{fmt_money(a['worst_balance'])} | {fmt_money(a['fee_usd'])} |")
        L.append("")
        ds = r["depth_stats"]
        if ds:
            L.append(f"- Depth use across {ds['trades']} attempt trades: entry excess over bar volume on {ds['entry_excess_any']} trades, exit excess on {ds['exit_excess_any']}; median entry excess {ds['entry_excess_median']*100:.2f}%, median exit excess {ds['exit_excess_median']*100:.2f}%; mean depth drag {ds['mean_drag_pct']:.4f}% per trade, worst drag {ds['worst_drag_pct']:.4f}%.")
        L.append("")
    L.append("## 3. Thin tape call at $10,000")
    L.append("")
    r10 = tier_results["10k"]
    ds10 = r10["depth_stats"] or {}
    L.append(f"- **The tape is too thin at $10,000 to trust the fee-per-pass number.** It has only {r10['attempts_run']} attempts ({r10['passes']} passes, {r10['no_target_unfinished']} unfinished tail, {r10['floor_fails']} floor fails) and {r10['chronological_trades']} chronological trades. Depth fill hit the bar volume limit on {ds10.get('entry_excess_any', 0)}/{ds10.get('trades', 0)} entry bars and {ds10.get('exit_excess_any', 0)}/{ds10.get('trades', 0)} exit bars; median exit excess {ds10.get('exit_excess_median', 0)*100:.2f}%, mean depth drag {ds10.get('mean_drag_pct', 0):.4f}% per trade, worst {ds10.get('worst_drag_pct', 0):.4f}%. Treat the $120 fee per pass as a rough paper mark, not a reliable rate.")
    L.append("")
    L.append("## 4. One extra pass per month")
    L.append("")
    r1 = tier_results["1k"]
    L.append(f"- $1,000 tier pace is {r1['passes']} pass(es) over {r1['days_tape']} days = {r1['passes_per_month']:.2f} passes/month. One extra pass a month means about 1.35 passes/month, or about 12 passes in 263 days vs 3 now. The binding need is a **faster pass or a bigger step size**, not a lower fail rate: there are 0 floor fails and only 1 unfinished tail, and even a 100% pass rate on 4 attempts would give only 4 passes over 263 days (0.46/month). The chain needs more attempts in the tape, or each attempt must reach +12% in fewer trades/days. The tape has only {r1['chronological_trades']} chronological trades, so this is a paper target, not a live promise.")
    L.append("")
    L.append("## 5. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_attempt_chain_rambo.json`, `sequence_avaxdip_attempt_chain_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: attempt chain built", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
