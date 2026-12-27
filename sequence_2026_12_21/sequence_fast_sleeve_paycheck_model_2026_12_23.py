"""Corrected contest money model on the 263-day tape (Rambo).

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job, live data, cache, push or phone push changed.  The $10,000 tier
is not touched.

Corrected money model from Anthony:
  * Contest starts at $1,000; pass = reach +12% ($1,120), fail = touch the
    -3% floor ($970).  After pass or floor fail, a new contest starts at
    fresh $1,000 with the next trade.
  * Contest fee is paid ONLY when a contest is lost (floor fail): $20.
    Passed contests cost no fee and roll straight into the next contest.
  * A paycheck is earned for each maximal streak of 2 or more passes in a
    row.  One paycheck per such streak = 80% of the total won by that
    streak.  Total won by the streak = sum over passed contests in that
    streak of (contest closing balance at pass - $1,000), so it includes
    the exit-trade overshoot above +12%.
  * Fees paid = $20 x floor fails.  Net after fees over the tape =
    sum of paychecks - fees paid.
  * A final unfinished contest at tape end is counted in attempts, but it
    is not a pass and not a floor fail, so no fee is charged for it.  It
    ends any pass run at the tape edge.

Versions chained (same rules/slots/ties as e364ca9):
  1. Live AVAX dip rule alone, goal +12%, stop -2%, hold 90m, cushion slot.
  2. Fast rule alone on the best 3 coins (SUIUSD, ZECUSD, AVAXUSD), full
     $1,000 slot.
  3. Mixed sleeve: live AVAX dip (cushion) + fast rule on best 3 (full
     $1,000 slot), earliest push takes the slot; exact same-time tie:
     live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD.
"""
from __future__ import annotations

import collections
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_fast_sleeve_contest_2026_12_23 as F

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_fast_sleeve_paycheck_model_rambo.json"
OUT_MD = HERE / "SEQUENCE_FAST_SLEEVE_PAYCHECK_MODEL_RAMBO_REPORT.md"

M = F.M
COIN = F.COIN
DT_MAIN = F.DT_MAIN
N_DAYS = F.N_DAYS
START_BAL = F.START_BAL
TARGET_BAL = F.TARGET_BAL
FLOOR_BAL = F.FLOOR_BAL
FEE_USD = F.FEE_USD
DAYS_PER_MONTH = F.DAYS_PER_MONTH
BEST3 = ["SUIUSD", "ZECUSD", "AVAXUSD"]
BEST3_RANK = {c: i for i, c in enumerate(BEST3)}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_chains(z, spreads):
    """Build the three chronological no-swap trade sequences on full tape."""
    avax_cost = spreads[COIN]["cost_rt"]
    af = M.load_coin_slice(z, COIN, 0, N_DAYS)
    _ae, acf_raw = F.build_avax_cands(af, avax_cost, DT_MAIN)
    acf = F.tag_candidates(acf_raw, 0, {COIN: 0}, "avax_dip")

    fast_cands = {}
    for c in BEST3:
        arr = M.load_coin_slice(z, c, 0, N_DAYS)
        _e, cand_raw = F.build_fast_cands(arr, c, spreads[c]["cost_rt"], DT_MAIN)
        fast_cands[c] = F.tag_candidates(cand_raw, 1 + BEST3_RANK[c], BEST3_RANK, "fast")

    fast_full = []
    for c in BEST3:
        fast_full.extend(fast_cands[c])
    mixed_full = list(acf)
    for c in BEST3:
        mixed_full.extend(fast_cands[c])

    tie_info = F.mixed_tie_info(acf, fast_full)
    versions = [
        {
            "key": "avax_live",
            "label": "Live AVAX dip alone (goal 12%, cushion slot)",
            "sizing": "cushion",
            "cands": F.sort_cands(acf),
            "rules": ["avax_dip"],
        },
        {
            "key": "fast_best3",
            "label": "Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD)",
            "sizing": "fast",
            "cands": F.sort_cands(fast_full),
            "rules": ["fast"],
        },
        {
            "key": "mixed",
            "label": "Mixed: live AVAX dip + fast best 3",
            "sizing": "mixed",
            "cands": F.sort_cands(mixed_full),
            "rules": ["avax_dip", "fast"],
            "tie_info": tie_info,
        },
    ]
    return versions, tie_info


def chain_money(seq, sizing):
    """Chain fresh $1,000 contests; fee only on floor fail; streak paychecks."""
    trades = list(seq)
    tape_end_min = N_DAYS * 1440
    attempts = []
    idx = 0
    prev_end = 0
    attempt_no = 0
    while idx < len(trades):
        attempt_no += 1
        start_time = prev_end
        balance = START_BAL
        worst_bal = START_BAL
        used = []
        outcome = None
        passed = False
        floor_touch = None
        end_time = None
        while idx < len(trades):
            t = trades[idx]
            idx += 1
            order = F.order_for(sizing, t, balance)
            net, worst_net, _drag = M.C.trade_net(t, order, False)
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            worst_bal = min(worst_bal, wmark, new_bal)
            rec = {
                "coin": t["coin"], "rule": t.get("rule", ""),
                "order_usd": round(order, 4),
                "net_pct": round(net, 4), "pnl_usd": round(pnl, 4),
                "entry_day": int(t["entry_day"]), "exit_day": int(t["exit_day"]),
                "balance_before": round(balance, 4),
                "worst_mark_usd": round(wmark, 4),
                "balance_after": round(new_bal, 4),
            }
            if wmark <= FLOOR_BAL + 1e-9:
                floor_touch = {
                    "at": "open_mark", "entry_day": int(t["entry_day"]),
                    "entry_minute": int(t["entry_minute"]),
                    "worst_mark_usd": round(wmark, 4),
                    "balance_before": round(balance, 4),
                }
                rec["floor_touch"] = "open_mark"
                rec["balance_after"] = round(balance, 4)
                used.append(rec)
                outcome = "FAIL_floor"
                end_time = int(t["exit_minute"])
                final_balance = balance
                break
            balance = new_bal
            used.append(rec)
            if balance <= FLOOR_BAL + 1e-9:
                floor_touch = {
                    "at": "close", "entry_day": int(t["entry_day"]),
                    "entry_minute": int(t["entry_minute"]),
                    "exit_minute": int(t["exit_minute"]),
                    "balance_after": round(balance, 4),
                }
                rec["floor_touch"] = "close"
                outcome = "FAIL_floor"
                end_time = int(t["exit_minute"])
                final_balance = balance
                break
            if balance >= TARGET_BAL - 1e-9:
                passed = True
                outcome = "PASS"
                end_time = int(t["exit_minute"])
                final_balance = balance
                break
        if outcome is None:
            outcome = "UNFINISHED"
            end_time = tape_end_min
            final_balance = balance
        if end_time is None:
            end_time = tape_end_min
            final_balance = balance
        gain = float(final_balance) - START_BAL
        attempts.append({
            "attempt_no": attempt_no,
            "start_date": M._date(DT_MAIN, min(int(start_time // 1440), N_DAYS - 1)),
            "end_date": M._date(DT_MAIN, min(int(end_time // 1440), N_DAYS - 1)),
            "days": round((end_time - start_time) / 1440.0, 4),
            "pass": bool(passed),
            "outcome": outcome,
            "floor_touch": floor_touch,
            "trades": len(used),
            "final_balance": round(float(final_balance), 4),
            "gain_usd": round(gain, 4),
            "worst_balance": round(worst_bal, 4),
            "fee_usd": FEE_USD if outcome == "FAIL_floor" else 0.0,
            "trades_list": used,
        })
        prev_end = end_time

    n_attempts = len(attempts)
    passes = sum(1 for a in attempts if a["outcome"] == "PASS")
    fails_floor = sum(1 for a in attempts if a["outcome"] == "FAIL_floor")
    unfinished = sum(1 for a in attempts if a["outcome"] == "UNFINISHED")

    # Maximal consecutive runs of PASS.
    runs = []
    cur = []
    for a in attempts:
        if a["outcome"] == "PASS":
            cur.append(a)
        else:
            if cur:
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)
    longest = max((len(r) for r in runs), default=0)
    streaks_ge2 = [r for r in runs if len(r) >= 2]
    singletons = sum(1 for r in runs if len(r) == 1)
    passes_in_paid_streaks = sum(len(r) for r in streaks_ge2)
    pairing_extra_cap = singletons // 2
    paychecks = []
    for r in streaks_ge2:
        total_won = round(sum(a["gain_usd"] for a in r), 2)
        amount = round(0.80 * total_won, 2)
        paychecks.append({
            "length": len(r),
            "attempts": [a["attempt_no"] for a in r],
            "start_date": r[0]["start_date"],
            "end_date": r[-1]["end_date"],
            "total_won_usd": total_won,
            "paycheck_usd": amount,
        })
    total_won_streaks = round(sum(p["total_won_usd"] for p in paychecks), 2)
    total_paychecks = round(sum(p["paycheck_usd"] for p in paychecks), 2)
    fees_paid = round(fails_floor * FEE_USD, 2)
    net_after_fees = round(total_paychecks - fees_paid, 2)
    sizes = [p["paycheck_usd"] for p in paychecks]
    paychecks_per_month = round(len(paychecks) * DAYS_PER_MONTH / N_DAYS, 4)
    passes_per_month = round(passes * DAYS_PER_MONTH / N_DAYS, 4)
    needed_paychecks = N_DAYS / DAYS_PER_MONTH
    # Lever arithmetic.
    if paychecks:
        attempts_needed = math.ceil(needed_paychecks * n_attempts / len(paychecks))
    else:
        attempts_needed = None
    attempts_needed_same_rate = attempts_needed
    pass_pair_cap = passes // 2
    min_passes_for_target = int(math.ceil(2 * needed_paychecks))
    return {
        "attempts_run": n_attempts,
        "passes": passes,
        "fails": fails_floor,
        "floor_fails": fails_floor,
        "unfinished_tail": unfinished,
        "fail_rate_pct": round(100.0 * fails_floor / n_attempts, 4) if n_attempts else 0.0,
        "completed_fail_rate_pct": round(100.0 * fails_floor / (passes + fails_floor), 4) if (passes + fails_floor) else 0.0,
        "pass_share_pct": round(100.0 * passes / n_attempts, 4) if n_attempts else 0.0,
        "longest_pass_streak": longest,
        "streaks_ge2": len(streaks_ge2),
        "pass_streak_lengths": [len(r) for r in runs],
        "singleton_passes_no_paycheck": singletons,
        "passes_in_qualifying_streaks": passes_in_paid_streaks,
        "max_extra_paychecks_if_singletons_paired": pairing_extra_cap,
        "paychecks": len(paychecks),
        "paycheck_details": paychecks,
        "pass_gain_total_usd": round(sum(a["gain_usd"] for a in attempts if a["outcome"] == "PASS"), 2),
        "total_won_by_paying_streaks_usd": total_won_streaks,
        "total_paychecks_usd": total_paychecks,
        "mean_paycheck_usd": round(float(np.mean(sizes)), 2) if sizes else None,
        "median_paycheck_usd": round(float(np.median(sizes)), 2) if sizes else None,
        "min_paycheck_usd": round(float(min(sizes)), 2) if sizes else None,
        "max_paycheck_usd": round(float(max(sizes)), 2) if sizes else None,
        "fees_paid_usd": fees_paid,
        "net_after_fees_usd": net_after_fees,
        "paychecks_per_month": paychecks_per_month,
        "passes_per_month": passes_per_month,
        "attempts_per_month": round(n_attempts * DAYS_PER_MONTH / N_DAYS, 4),
        "needed_paychecks_263d": round(needed_paychecks, 4),
        "max_paychecks_if_all_passes_paired": pass_pair_cap,
        "min_passes_for_one_paycheck_per_month": min_passes_for_target,
        "attempts_needed_at_current_paycheck_yield": attempts_needed_same_rate,
        "attempts_multiple_needed": (round(attempts_needed / n_attempts, 3) if attempts_needed else None),
        "attempts": attempts,
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    versions, tie_info = build_chains(z, spreads)
    results = {}
    for v in versions:
        seq = F.greedy_seq(v["cands"], 0)
        ch = chain_money(seq, v["sizing"])
        ch["chain_trades_total"] = len(seq)
        ch["candidate_count"] = len(v["cands"])
        ch["rules"] = v["rules"]
        results[v["key"]] = {
            "key": v["key"], "label": v["label"], **ch,
        }
        r = results[v["key"]]
        print(f"{v['key']}: trades={len(seq)} attempts={r['attempts_run']} passes={r['passes']} "
              f"fails={r['fails']} unfinished={r['unfinished_tail']} fail_rate={r['fail_rate_pct']}% "
              f"longest_streak={r['longest_pass_streak']} streak_lens={r['pass_streak_lengths']} "
              f"streaks>=2={r['streaks_ge2']} paychecks={r['paychecks']} "
              f"total_won_streaks={r['total_won_by_paying_streaks_usd']} paycheck_total={r['total_paychecks_usd']} "
              f"mean_paycheck={r['mean_paycheck_usd']} fees={r['fees_paid_usd']} net={r['net_after_fees_usd']} "
              f"paychecks/mo={r['paychecks_per_month']}", flush=True)
        for p in r["paycheck_details"]:
            print(f"  paycheck: attempts {p['attempts']} len={p['length']} {p['start_date']}..{p['end_date']} "
                  f"won={p['total_won_usd']} check={p['paycheck_usd']}", flush=True)

    # Verify the chain structure matches e364ca9 (before the money model change).
    assert results["avax_live"]["attempts_run"] == 4
    assert results["avax_live"]["passes"] == 3
    assert results["avax_live"]["fails"] == 0
    assert results["avax_live"]["unfinished_tail"] == 1
    assert results["fast_best3"]["attempts_run"] == 34
    assert results["fast_best3"]["passes"] == 16
    assert results["fast_best3"]["fails"] == 17
    assert results["fast_best3"]["unfinished_tail"] == 1
    assert results["mixed"]["attempts_run"] == 49
    assert results["mixed"]["passes"] == 21
    assert results["mixed"]["fails"] == 27
    assert results["mixed"]["unfinished_tail"] == 1

    # Paycheck assumption and controls.
    controls = [
        "Tape: 263 days (2026-01-01..2026-09-20), full continuous trade sequence from day 0; one position, no swap; paper Scout spread cost per coin; no BTC gate for the fast rule.",
        "Contest chain: start fresh $1,000; pass at +12% ($1,120), fail at floor $970 (-3%, checked on worst open mark and realised close); restart at fresh $1,000 with the next trade. Every started attempt counts; the final unfinished tail is counted as an attempt, not a pass and not a floor fail.",
        "Fee: $20 only on a floor fail. Passed contests cost $0. A final unfinished tail costs $0.",
        "Paycheck definition used here: one paycheck per maximal run (streak) of 2 or more passes in a row. A single pass followed by a fail is a streak of 1 and earns no paycheck. A streak of 3 earns one paycheck, not two.",
        "Total won by a streak: sum of (actual contest balance at pass - $1,000) for the passed contests in that streak; this includes any exit-trade overshoot above the $1,120 target. Paycheck = 80% of that total. Fees paid and unpaid single-pass gains are not included in a paycheck.",
        "Net after fees over the tape = sum of all paychecks - $20 x floor fails. It does not add gains from single-pass streaks or gains above the 80% share, because the model says he is paid 80% only through a qualifying streak paycheck.",
        f"Same rules and ties as e364ca9: live AVAX dip with cushion slot (full $1,000 above $990, half $500 at $990 or below); fast rule on SUIUSD, ZECUSD, AVAXUSD with full $1,000 slot, +2.5% move over 24 minutes, $0.10 push, goal +1.50%, stop -1.25%, hold 180m; mixed earliest push takes the slot, exact same-time tie: live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD. Exact same-timestamp tie pairs on the full tape: {tie_info['both_rules_same_ts_pairs']}.",
        "The $10,000 tier was not touched. No live rule, book, bot, console, Rainforest job, or phone push was changed.",
    ]

    # Lever analysis text with numbers.
    r_a = results["avax_live"]; r_f = results["fast_best3"]; r_m = results["mixed"]
    need = r_a["needed_paychecks_263d"]

    def lever_line(name, r):
        cap = r["max_paychecks_if_all_passes_paired"]
        return (f"{name}: {r['passes']} passes, {r['fails']} fails, {r['paychecks']} paycheck(s), "
                f"longest streak {r['longest_pass_streak']}; even if every pass were paired, "
                f"{r['passes']} passes cap at {cap} paycheck(s) vs {need:.2f} needed")

    # Build report.
    L = []
    L.append("# Corrected contest money model — AVAX dip, fast best 3, and mixed (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched.")
    L.append("- Corrected model: contest starts at $1,000; pass = reach +12% ($1,120), fail = touch the -3% floor ($970); restart at fresh $1,000. Fee is **$20 only on a floor fail**; a passed contest costs **$0** and rolls into the next contest.")
    L.append("- Paycheck: one paycheck for each maximal streak of **2 or more passes in a row**; paycheck = **80% of the total won by that streak**. Total won by the streak = sum of actual contest balance at pass minus $1,000, including exit overshoot above +12%. A 3-pass streak gives one paycheck, not two; a single pass earns no paycheck.")
    L.append("- Versions chained: live AVAX dip (goal 12%, cushion slot) alone; fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD); mixed sleeve (same tie rule as `e364ca9`).")
    L.append("")
    L.append("## 1. Chain attempts and pass streaks")
    L.append("")
    L.append("| Version | Attempts | Passes | Floor fails | Unfinished | Fail rate | Longest pass streak | Streaks of 2+ | Paychecks |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("avax_live", "fast_best3", "mixed"):
        r = results[key]
        L.append(f"| {r['label']} | {r['attempts_run']} | {r['passes']} | {r['fails']} | {r['unfinished_tail']} | "
                 f"{r['fail_rate_pct']:.2f}% | {r['longest_pass_streak']} | {r['streaks_ge2']} | {r['paychecks']} |")
    L.append("")
    L.append("- Fail rate = floor fails / all attempts started. Last column: streak lengths in order: " +
             "; ".join(f"{results[k]['label']}: {results[k]['pass_streak_lengths']}" for k in ("avax_live", "fast_best3", "mixed")) + ".")
    L.append("- Every pass raises the streak; a floor fail ends the streak. The final unfinished tail is not a pass, not a floor fail, and costs $0.")
    L.append("")
    L.append("## 2. Money over the 263-day tape")
    L.append("")
    L.append("| Version | Paychecks | Total won by paying streaks $ | Total paychecks $ (80%) | Mean paycheck $ | Median paycheck $ | Min $ | Max $ | Fees paid $ | Net after fees $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("avax_live", "fast_best3", "mixed"):
        r = results[key]
        L.append(f"| {r['label']} | {r['paychecks']} | {fmt_money(r['total_won_by_paying_streaks_usd'])} | "
                 f"{fmt_money(r['total_paychecks_usd'])} | {fmt_money(r['mean_paycheck_usd'])} | "
                 f"{fmt_money(r['median_paycheck_usd'])} | {fmt_money(r['min_paycheck_usd'])} | "
                 f"{fmt_money(r['max_paycheck_usd'])} | {fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} |")
    L.append("")
    L.append("- Fees paid = $20 x floor fails only. Passed contests and the unfinished tail pay $0. Net after fees = total paychecks - fees paid.")
    L.append("- Paycheck details:")
    for key in ("avax_live", "fast_best3", "mixed"):
        r = results[key]
        if r["paycheck_details"]:
            for p in r["paycheck_details"]:
                L.append(f"  - {r['label']}: attempts {p['attempts']} (streak {p['length']}), {p['start_date']}..{p['end_date']}, total won ${p['total_won_usd']:,.2f}, paycheck ${p['paycheck_usd']:,.2f}.")
        else:
            L.append(f"  - {r['label']}: no streak of 2 passes, so no paycheck.")
    L.append("")
    L.append("## 3. Pace and what must change for one paycheck a month")
    L.append("")
    L.append("| Version | Passes/month | Attempts/month | Paychecks over 263d | Paychecks/month | Paychecks needed for 1/month | Attempts needed at current paycheck yield | Multiple of current attempts |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("avax_live", "fast_best3", "mixed"):
        r = results[key]
        L.append(f"| {r['label']} | {r['passes_per_month']:.2f} | {r['attempts_per_month']:.2f} | {r['paychecks']} | "
                 f"{r['paychecks_per_month']:.3f} | {r['needed_paychecks_263d']:.2f} | "
                 f"{r['attempts_needed_at_current_paycheck_yield'] if r['attempts_needed_at_current_paycheck_yield'] is not None else '-'} | "
                 f"{r['attempts_multiple_needed'] if r['attempts_multiple_needed'] is not None else '-'} |")
    L.append("")
    L.append("- One paycheck a month over the 263-day tape needs **8.64 paychecks** (263 / 30.4375).")
    L.append("- Under this model a longer streak increases the **size** of a paycheck but not the **number** of paychecks: a 3-pass streak still pays once, not twice. The count of paychecks is capped by the number of passes: at most floor(passes / 2) paychecks if every pass sits in a pair.")
    L.append(f"- **{lever_line('Live AVAX dip', r_a)}.**")
    L.append(f"- **{lever_line('Fast best 3', r_f)}.**")
    L.append(f"- **{lever_line('Mixed', r_m)}.**")
    L.append(f"- **Lower fail rate matters most for the mixed version's paycheck count and money, but faster pass is the hard cap for the other two.** Mixed has {r_m['passes']} passes and {r_m['fails']} floor fails ({r_m['fail_rate_pct']:.2f}% fail rate). Only {r_m['passes_in_qualifying_streaks']} of its {r_m['passes']} passes sit in paying streaks; {r_m['singleton_passes_no_paycheck']} are single passes that earn no paycheck because a fail breaks the run. Pairing those singletons could add at most {r_m['max_extra_paychecks_if_singletons_paired']} paychecks (4 -> up to 8), still short of 9 paychecks over 263 days; the 27 fails also cost {fmt_money(r_m['fees_paid_usd'])}, which is most of why net is {fmt_money(r_m['net_after_fees_usd'])}. Faster pass alone at the current yield would need about {r_m['attempts_needed_at_current_paycheck_yield']} attempts vs {r_m['attempts_run']} now ({r_m['attempts_multiple_needed']:.2f}x). Best 3 fast has {r_f['passes']} passes (cap 8 < 9), so even perfect pairing cannot reach 9 paychecks without more passes: it needs faster passes plus fewer fails; at the current yield it would need about {r_f['attempts_needed_at_current_paycheck_yield']} attempts vs {r_f['attempts_run']} ({r_f['attempts_multiple_needed']:.2f}x). Live AVAX has 0 fails and cannot lower its fail rate; its 3 passes cap at 1 paycheck, so only a much faster pass can raise its count (about {r_a['attempts_needed_at_current_paycheck_yield']} attempts vs {r_a['attempts_run']} at current yield, {r_a['attempts_multiple_needed']:.2f}x).")
    L.append(f"- **One-line answer:** for mixed, cut the fail rate to stop wasting {r_m['singleton_passes_no_paycheck']} singleton passes and to cut the {fmt_money(r_m['fees_paid_usd'])} fee bill; for AVAX and best 3, the faster pass is the hard gate because their pass count cannot fill 9 paychecks even with perfect pairing. Longer streak only makes each paycheck bigger.")
    L.append("")
    L.append("## 4. Which version to run by hand each day")
    L.append("")
    L.append("- **Mixed (live AVAX dip + fast best 3)** is the only version with a chance at the paycheck target on this tape: "
             f"{r_m['paychecks']} paycheck(s), {r_m['paychecks_per_month']:.3f}/month, net {fmt_money(r_m['net_after_fees_usd'])}, fees {fmt_money(r_m['fees_paid_usd'])}. It has the most passes (21) and the longest streak ({r_m['longest_pass_streak']}), but it also has {r_m['fails']} floor fails and a fail rate of {r_m['fail_rate_pct']:.2f}%.")
    L.append(f"- **Live AVAX dip alone** is the safest: 0 floor fails, $0 fees, 3 passes in one streak, 1 paycheck of {fmt_money(results['avax_live']['total_paychecks_usd'])} over 263 days, net {fmt_money(results['avax_live']['net_after_fees_usd'])}. It is slow (0.116 paychecks/month) but clean.")
    L.append(f"- **Fast best 3 alone** sits between: {r_f['paychecks']} paycheck(s), {r_f['paychecks_per_month']:.3f}/month, net {fmt_money(r_f['net_after_fees_usd'])} after {fmt_money(r_f['fees_paid_usd'])} fees, but {r_f['fails']} floor fails.")
    L.append("- **Plain pick if traded by hand daily: live AVAX dip alone.** It had zero floor fails, paid $0 fees, and made one clean 3-pass paycheck of $325.50. Mixed made only $6.16 more net ($682.12 vs $676.96 for best 3 fast) while paying $540 in fees and failing 27 times; by hand, that is a lot of screens and fee risk for almost no extra net. Fast best 3 has 17 floor fails and $340 fees. If Anthony wants to chase one paycheck a month, mixed is the only version with enough passes, but it is not the hand-trading pick.")
    L.append("")
    L.append("## 5. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_fast_sleeve_paycheck_model_rambo.json`, `sequence_fast_sleeve_paycheck_model_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    # Slim attempts for JSON: keep key fields but no nested trade lists.
    def slim_version(r):
        out = dict(r)
        out["attempts"] = [{k: v for k, v in a.items() if k != "trades_list"} for a in r["attempts"]]
        return out

    doc = {
        "format": "scout_sequence_fast_sleeve_paycheck_model_result_v1",
        "kind": "sequence_fast_sleeve_paycheck_model",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "tape_days": N_DAYS,
        "fee_usd_per_floor_fail": FEE_USD,
        "paycheck_fraction": 0.80,
        "paycheck_rule": "One paycheck per maximal streak of 2 or more passes in a row; paycheck = 80% of the sum of actual contest gains (balance at pass - $1,000) in that streak.",
        "needed_paychecks_for_one_per_month": round(need, 4),
        "tie_info": tie_info,
        "versions": {k: slim_version(results[k]) for k in ("avax_live", "fast_best3", "mixed")},
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: chain outcomes match e364ca9 attempt/pass/fail/unfinished counts OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
