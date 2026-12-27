"""Fail-rate cuts on the mixed AVAX+fast sleeve, one at a time (Rambo).

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job, live data, cache, push or phone push changed.  The $10,000 tier is
not touched.  Tape: 263 days (2026-01-01..2026-09-20).

Control (from 9977395):
  Mixed sleeve = live AVAX dip (goal +12%, stop -2%, hold 90m, cushion slot:
  full $1,000 above $990, half $500 at $990 or below) + fast rule on SUIUSD,
  ZECUSD, AVAXUSD (+2.5% move over 24m, watch row at signal close, own coin
  spread, $0.10 push, wait 180m, goal +1.50%, stop -1.25%, hold 180m, full
  $1,000 slot).  One position; earliest push takes the slot; exact same-time
  tie: live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD.

Three one-at-a-time changes on the mixed sleeve:
  A. half slot on fast sleeve only ($500), AVAX dip keeps cushion slot.
     Why expect fewer fails before running: a fast stop loses about half as
     much money on the $500 slot, so the account needs more bad fast trades
     to reach the $970 floor.
  B. fast-sleeve cool-down: after a floor fail, no new fast trade for 60
     minutes; the AVAX sleeve keeps running.  The cooldown starts on any
     floor fail in the mixed chain and blocks only fast entries.
     Why expect fewer fails before running: after a floor fail, the fast
     sleeve sits out for an hour while AVAX keeps looking, which avoids a
     quick second fast loss on the same move.
  C. shorter stop on the fast sleeve: -1.0% instead of -1.25% (goal +1.50%,
     hold 180m and entry path unchanged).  AVAX dip unchanged.
     Why expect fewer fails before running: each bad fast trade loses about
     1.0% + spread instead of 1.25% + spread, so it takes less from the
     account toward the $970 floor; risk: tighter stop can also cut passes.

Money model (from Anthony, same as 9977395):
  Contest starts at $1,000; pass = reach +12% ($1,120), fail = touch the
  -3% floor ($970); restart fresh $1,000 with next trade.  Fee = $20 only
  on a floor fail; passed contests cost $0.  One paycheck per maximal streak
  of 2 or more passes in a row = 80% of the total won by the streak, where
  total won = sum over passed contests in the streak of (balance at pass -
  $1,000), including exit overshoot.  Net after fees = total paychecks -
  $20 x floor fails.  Final unfinished tail counts as an attempt, pays $0,
  and ends a streak.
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
OUT_JSON = HERE / "sweep_out" / "sequence_fast_sleeve_fail_cut_rambo.json"
OUT_MD = HERE / "SEQUENCE_FAST_SLEEVE_FAIL_CUT_RAMBO_REPORT.md"

M = F.M
N = F.N
DT_MAIN = F.DT_MAIN
N_DAYS = F.N_DAYS
START_BAL = F.START_BAL
TARGET_BAL = F.TARGET_BAL
FLOOR_BAL = F.FLOOR_BAL
FEE_USD = F.FEE_USD
DAYS_PER_MONTH = F.DAYS_PER_MONTH
BEST3 = ["SUIUSD", "ZECUSD", "AVAXUSD"]
BEST3_RANK = {c: i for i, c in enumerate(BEST3)}
HALF_FAST_SLOT = 500.0
COOLDOWN_MIN = 60


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def build_fast_cands_stop(arr, coin, cost_rt, dt_start, stop_frac):
    """Fast rule candidates with a chosen stop (same entry path, goal, hold)."""
    if len(arr["C"]) <= F.FAST_WINDOW + 2:
        return []
    rows = F.build_fast_rows(arr, coin, dt_start)
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, dt_start)
    out = []
    for e in entries:
        rec = N.exit_for(e, arr, F.FAST_GOAL, stop_frac, F.FAST_HOLD, cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "fast"
            rec["rule_label"] = "Fast rule"
            out.append(rec)
    return out


def build_candidates(z, spreads):
    avax_cost = spreads[F.COIN]["cost_rt"]
    af = M.load_coin_slice(z, F.COIN, 0, N_DAYS)
    _ae, acf_raw = F.build_avax_cands(af, avax_cost, DT_MAIN)
    avax_cf = F.tag_candidates(acf_raw, 0, {F.COIN: 0}, "avax_dip")

    fast_125 = {}
    fast_100 = {}
    for c in BEST3:
        arr = M.load_coin_slice(z, c, 0, N_DAYS)
        cost = spreads[c]["cost_rt"]
        c125 = F.F.build_fast_cands(arr, c, cost, DT_MAIN)[1] if hasattr(F, "F") else F.build_fast_cands(arr, c, cost, DT_MAIN)[1]
        fast_125[c] = F.tag_candidates(c125, 1 + BEST3_RANK[c], BEST3_RANK, "fast")
        c100 = build_fast_cands_stop(arr, c, cost, DT_MAIN, 0.010)
        fast_100[c] = F.tag_candidates(c100, 1 + BEST3_RANK[c], BEST3_RANK, "fast")

    def combine(fast_map):
        cands = list(avax_cf)
        for c in BEST3:
            cands.extend(fast_map[c])
        return F.sort_cands(cands)

    return combine(fast_125), combine(fast_100)


def determine_order(variant, trade, balance):
    """Slot sizing for a mixed-sleeve variant."""
    if trade.get("rule") == "avax_dip":
        return F.FULL_SLOT if balance > F.CUSHION_LINE + 1e-9 else F.HALF_SLOT
    if variant == "half_fast":
        return HALF_FAST_SLOT
    return F.FULL_SLOT


def chain_variant(cands_sorted, variant):
    """Dynamic chain over candidates; supports fast cooldown after floor fail."""
    use_cooldown = variant == "cooldown_fast"
    tape_end_s = N_DAYS * 1440 * 60.0
    pos = 0
    prev_end = 0.0  # minute
    cooldown_until_s = -1.0
    attempts = []
    attempt_no = 0
    n_c = len(cands_sorted)

    while True:
        # Check if any eligible candidate remains for a new attempt.
        first_c = None
        scan = pos
        while scan < n_c:
            c = cands_sorted[scan]
            if c["entry_bar"] < prev_end:
                scan += 1
                continue
            if use_cooldown and c.get("rule") == "fast" and c["push_ts_s"] < cooldown_until_s - 1e-9:
                scan += 1
                continue
            first_c = c
            break
        if first_c is None:
            break
        pos = scan
        attempt_no += 1
        start_time = prev_end
        last_exit = prev_end
        balance = START_BAL
        worst_bal = START_BAL
        used = []
        outcome = None
        passed = False
        floor_touch = None
        end_time = None
        final_balance = balance

        while True:
            # Pick the next eligible candidate for this open attempt.
            chosen = None
            while pos < n_c:
                c = cands_sorted[pos]
                if c["entry_bar"] < last_exit:
                    pos += 1
                    continue
                if use_cooldown and c.get("rule") == "fast" and c["push_ts_s"] < cooldown_until_s - 1e-9:
                    pos += 1
                    continue
                chosen = c
                pos += 1
                break
            if chosen is None:
                outcome = "UNFINISHED"
                end_time = N_DAYS * 1440
                final_balance = balance
                break

            order = determine_order(variant, chosen, balance)
            net, worst_net, _drag = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            worst_bal = min(worst_bal, wmark, new_bal)
            rec = {
                "coin": chosen["coin"], "rule": chosen.get("rule", ""),
                "order_usd": round(order, 4), "net_pct": round(net, 4),
                "pnl_usd": round(pnl, 4), "entry_day": int(chosen["entry_day"]),
                "exit_day": int(chosen["exit_day"]),
                "balance_before": round(balance, 4),
                "worst_mark_usd": round(wmark, 4),
                "balance_after": round(new_bal, 4),
            }
            if wmark <= FLOOR_BAL + 1e-9:
                floor_touch = {
                    "at": "open_mark", "entry_day": int(chosen["entry_day"]),
                    "entry_minute": int(chosen["entry_minute"]),
                    "worst_mark_usd": round(wmark, 4),
                    "balance_before": round(balance, 4),
                }
                rec["floor_touch"] = "open_mark"
                rec["balance_after"] = round(balance, 4)
                used.append(rec)
                outcome = "FAIL_floor"
                end_time = int(chosen["exit_minute"])
                final_balance = balance
                break
            balance = new_bal
            used.append(rec)
            if balance <= FLOOR_BAL + 1e-9:
                floor_touch = {
                    "at": "close", "entry_day": int(chosen["entry_day"]),
                    "entry_minute": int(chosen["entry_minute"]),
                    "exit_minute": int(chosen["exit_minute"]),
                    "balance_after": round(balance, 4),
                }
                rec["floor_touch"] = "close"
                outcome = "FAIL_floor"
                end_time = int(chosen["exit_minute"])
                final_balance = balance
                break
            if balance >= TARGET_BAL - 1e-9:
                passed = True
                outcome = "PASS"
                end_time = int(chosen["exit_minute"])
                final_balance = balance
                break
            last_exit = int(chosen["exit_bar"])

        if outcome == "FAIL_floor":
            cooldown_until_s = end_time * 60.0 + COOLDOWN_MIN * 60.0
        gain = float(final_balance) - START_BAL
        attempts.append({
            "attempt_no": attempt_no,
            "start_date": M._date(DT_MAIN, min(int(start_time // 1440), N_DAYS - 1)),
            "end_date": M._date(DT_MAIN, min(int(end_time // 1440), N_DAYS - 1)),
            "days": round((end_time - start_time) / 1440.0, 4),
            "pass": bool(passed), "outcome": outcome,
            "floor_touch": floor_touch, "trades": len(used),
            "final_balance": round(float(final_balance), 4),
            "gain_usd": round(gain, 4),
            "worst_balance": round(worst_bal, 4),
            "fee_usd": FEE_USD if outcome == "FAIL_floor" else 0.0,
            "trades_list": used,
        })
        prev_end = float(end_time)
        if outcome == "UNFINISHED":
            break

    n_attempts = len(attempts)
    passes = sum(1 for a in attempts if a["outcome"] == "PASS")
    fails = sum(1 for a in attempts if a["outcome"] == "FAIL_floor")
    unfinished = sum(1 for a in attempts if a["outcome"] == "UNFINISHED")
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
    paychecks = []
    for r in streaks_ge2:
        total_won = round(sum(a["gain_usd"] for a in r), 2)
        amount = round(0.80 * total_won, 2)
        paychecks.append({
            "length": len(r), "attempts": [a["attempt_no"] for a in r],
            "start_date": r[0]["start_date"], "end_date": r[-1]["end_date"],
            "total_won_usd": total_won, "paycheck_usd": amount,
        })
    total_won_streaks = round(sum(p["total_won_usd"] for p in paychecks), 2)
    total_paychecks = round(sum(p["paycheck_usd"] for p in paychecks), 2)
    fees_paid = round(fails * FEE_USD, 2)
    net = round(total_paychecks - fees_paid, 2)
    sizes = [p["paycheck_usd"] for p in paychecks]
    paychecks_per_month = round(len(paychecks) * DAYS_PER_MONTH / N_DAYS, 4)
    needed_paychecks = N_DAYS / DAYS_PER_MONTH
    attempts_needed = (math.ceil(needed_paychecks * n_attempts / len(paychecks))
                       if paychecks else None)
    return {
        "attempts_run": n_attempts,
        "passes": passes,
        "fails": fails,
        "unfinished_tail": unfinished,
        "fail_rate_pct": round(100.0 * fails / n_attempts, 4) if n_attempts else 0.0,
        "completed_fail_rate_pct": (round(100.0 * fails / (passes + fails), 4)
                                    if (passes + fails) else 0.0),
        "pass_share_pct": round(100.0 * passes / n_attempts, 4) if n_attempts else 0.0,
        "longest_pass_streak": longest,
        "streaks_ge2": len(streaks_ge2),
        "pass_streak_lengths": [len(r) for r in runs],
        "singleton_passes_no_paycheck": sum(1 for r in runs if len(r) == 1),
        "paychecks": len(paychecks),
        "paycheck_details": paychecks,
        "total_won_by_paying_streaks_usd": total_won_streaks,
        "total_paychecks_usd": total_paychecks,
        "mean_paycheck_usd": round(float(np.mean(sizes)), 2) if sizes else None,
        "median_paycheck_usd": round(float(np.median(sizes)), 2) if sizes else None,
        "fees_paid_usd": fees_paid,
        "net_after_fees_usd": net,
        "paychecks_per_month": paychecks_per_month,
        "attempts_per_month": round(n_attempts * DAYS_PER_MONTH / N_DAYS, 4),
        "needed_paychecks_263d": round(needed_paychecks, 4),
        "attempts_needed_at_current_yield": attempts_needed,
        "attempts_multiple_needed": (round(attempts_needed / n_attempts, 3)
                                     if attempts_needed else None),
        "attempts": attempts,
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    cand_125, cand_100 = build_candidates(z, spreads)
    variants = [
        ("control_mixed", "Mixed control (live AVAX dip + fast best 3)", cand_125,
         "Control: same as 9977395."),
        ("half_fast", "A. Half slot on fast sleeve only ($500)", cand_125,
         "Why expect fewer fails before running: a fast stop loses about half as much money on the $500 slot, so the account needs more bad fast trades to reach the $970 floor."),
        ("cooldown_fast", "B. Fast sleeve 60-minute cool-down after a floor fail", cand_125,
         "Why expect fewer fails before running: after a floor fail, the fast sleeve sits out 60 minutes while the AVAX sleeve keeps running, which avoids a quick second fast loss on the same move."),
        ("tight_stop", "C. Fast sleeve stop -1.0% instead of -1.25%", cand_100,
         "Why expect fewer fails before running: each bad fast trade loses about 1.0% plus spread instead of 1.25% plus spread, so it takes less from the account toward the $970 floor. Risk: a tighter stop can also cut passes."),
    ]
    results = {}
    for key, label, cands, why in variants:
        r = chain_variant(cands, key)
        r.update({"key": key, "label": label, "why": why})
        results[key] = r
        print(f"{key}: attempts={r['attempts_run']} passes={r['passes']} fails={r['fails']} "
              f"unfinished={r['unfinished_tail']} fail_rate={r['fail_rate_pct']}% "
              f"longest={r['longest_pass_streak']} streaks2+={r['streaks_ge2']} "
              f"streak_lens={r['pass_streak_lengths']} paychecks={r['paychecks']} "
              f"won={r['total_won_by_paying_streaks_usd']} checks={r['total_paychecks_usd']} "
              f"fees={r['fees_paid_usd']} net={r['net_after_fees_usd']} "
              f"checks/mo={r['paychecks_per_month']}", flush=True)
        for p in r["paycheck_details"]:
            print(f"  check: attempts {p['attempts']} len={p['length']} {p['start_date']}..{p['end_date']} "
                  f"won={p['total_won_usd']} check={p['paycheck_usd']}", flush=True)

    ctrl = results["control_mixed"]
    # Verify the control matches the prior report 9977395.
    assert ctrl["attempts_run"] == 49, ctrl["attempts_run"]
    assert ctrl["passes"] == 21, ctrl["passes"]
    assert ctrl["fails"] == 27, ctrl["fails"]
    assert ctrl["unfinished_tail"] == 1
    assert ctrl["longest_pass_streak"] == 4
    assert ctrl["streaks_ge2"] == 4
    assert ctrl["paychecks"] == 4
    assert abs(ctrl["fees_paid_usd"] - 540.0) < 0.01
    assert abs(ctrl["net_after_fees_usd"] - 682.12) < 0.01

    # Judge each variant against the mixed control.
    # Better = fail rate lower AND paychecks not lower AND net not lower.
    # Worse = fail rate not lower OR paychecks lower; unproven = fail rate lower
    #         and paychecks same but net lower, or mixed small sample.
    def judge(r):
        d_fail = round(r["fail_rate_pct"] - ctrl["fail_rate_pct"], 4)
        d_pass = r["passes"] - ctrl["passes"]
        d_floor = r["fails"] - ctrl["fails"]
        d_pay = r["paychecks"] - ctrl["paychecks"]
        d_fee = round(r["fees_paid_usd"] - ctrl["fees_paid_usd"], 2)
        d_net = round(r["net_after_fees_usd"] - ctrl["net_after_fees_usd"], 2)
        d_pace = round(r["paychecks_per_month"] - ctrl["paychecks_per_month"], 4)
        cut_fail = r["fail_rate_pct"] < ctrl["fail_rate_pct"] - 1e-9
        if not cut_fail:
            verdict = "worse"
        elif r["paychecks"] < ctrl["paychecks"]:
            verdict = "worse"
        elif r["net_after_fees_usd"] < ctrl["net_after_fees_usd"] - 0.01:
            verdict = "unproven"
        else:
            verdict = "better"
        return {
            "fail_rate_delta_pp": d_fail,
            "passes_delta": d_pass,
            "fails_delta": d_floor,
            "paychecks_delta": d_pay,
            "fees_delta_usd": d_fee,
            "net_delta_usd": d_net,
            "paychecks_per_month_delta": d_pace,
            "cut_fail_rate": bool(cut_fail),
            "kept_paychecks": bool(r["paychecks"] >= ctrl["paychecks"]),
            "verdict": verdict,
        }

    for key in ("half_fast", "cooldown_fast", "tight_stop"):
        results[key]["vs_control"] = judge(results[key])
        print(f"{key} verdict={results[key]['vs_control']}", flush=True)

    # Best variant: lowest fail rate among those that keep paychecks; else by net.
    variants_only = [results[k] for k in ("half_fast", "cooldown_fast", "tight_stop")]
    keepers = [r for r in variants_only if r["paychecks"] >= ctrl["paychecks"]]
    if keepers:
        best = min(keepers, key=lambda r: (r["fail_rate_pct"], -r["net_after_fees_usd"]))
    else:
        best = max(variants_only, key=lambda r: (r["paychecks"], r["net_after_fees_usd"]))
    need = ctrl["needed_paychecks_263d"]

    # Expectations / controls.
    expectations = {k: results[k]["why"] for k in ("half_fast", "cooldown_fast", "tight_stop")}
    controls = [
        "Tape: 263 days (2026-01-01..2026-09-20), full continuous tape from day 0; one position; no swap; own coin paper spread; no BTC gate for fast rule.",
        "Mixed rules and tie order unchanged: live AVAX dip (15m drop 2.5%, 0.625% turn up, $0.10 push, wait 90m, goal +12%, stop -2%, hold 90m, cushion slot); fast rule on SUIUSD, ZECUSD, AVAXUSD (+2.5%/24m, $0.10 push, wait 180m, goal +1.50%, stop -1.25%, hold 180m, full $1,000 slot); earliest push takes the slot; exact same-time tie: live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD.",
        "Variant A (half fast slot): fast orders are $500 always; AVAX dip still uses the cushion slot (full $1,000 above $990, half $500 at $990 or below).",
        "Variant B (fast cool-down): after any floor fail in the mixed chain, a new fast trade is blocked for 60 minutes from the fail exit time; AVAX dip candidates are never blocked. Fast candidates in the blocked window are skipped.",
        "Variant C (fast stop -1.0%): fast entries, push, goal +1.50%, hold 180m are unchanged; only fast stop changes from -1.25% to -1.0%. AVAX dip unchanged.",
        "Money model: contest starts fresh $1,000; pass at +12% ($1,120), floor fail at $970 (-3%, worst open mark and realised close); restart with next trade. Fee $20 only on floor fail. One paycheck per maximal streak of 2+ passes = 80% of total won by that streak, where total won = sum of actual contest balance at pass minus $1,000. Net after fees = total paychecks - $20 x floor fails. Final unfinished tail is an attempt, $0 fee, and ends a streak.",
        "Verdict rule fixed before results: better = fail rate lower than control AND paychecks not lower than control AND net after fees not lower; worse = fail rate not lower OR paychecks lower; unproven = fail rate lower and paychecks not lower but net lower.",
        "Control matches 9977395: 49 attempts, 21 passes, 27 floor fails, 1 unfinished, 4 paychecks, $540 fees, net $682.12. The $10,000 tier and all live/books/bot/console/Rainforest/phone systems were not touched.",
    ]

    # Build report.
    L = []
    L.append("# Cutting the mixed-sleeve fail rate — three one-at-a-time tests (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched.")
    L.append("- Tape: 263 days (2026-01-01..2026-09-20). Same slot and tie rules as `9977395`.")
    L.append("- Money model: $20 fee only on a floor fail; one paycheck per maximal streak of 2+ passes = 80% of total won by that streak (sum of actual contest balance at pass minus $1,000, including overshoot). Net after fees = total paychecks - fees paid.")
    L.append("")
    L.append("## 1. Why each change should cut fails (said before running)")
    L.append("")
    for k in ("half_fast", "cooldown_fast", "tight_stop"):
        L.append(f"- **{results[k]['label']}:** {results[k]['why']}")
    L.append("")
    L.append("## 2. Results and comparison against mixed control")
    L.append("")
    L.append("| Version | Attempts | Passes | Fails | Unfinished | Fail rate | Longest streak | Streaks 2+ | Paychecks | Fees $ | Net after fees $ | Paychecks/month |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("control_mixed", "half_fast", "cooldown_fast", "tight_stop"):
        r = results[key]
        L.append(f"| {r['label']} | {r['attempts_run']} | {r['passes']} | {r['fails']} | {r['unfinished_tail']} | "
                 f"{r['fail_rate_pct']:.2f}% | {r['longest_pass_streak']} | {r['streaks_ge2']} | "
                 f"{r['paychecks']} | {fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                 f"{r['paychecks_per_month']:.3f} |")
    L.append("")
    L.append("| Version | Fail rate vs control | Passes vs control | Fails vs control | Paychecks vs control | Fees vs control | Net vs control | Pace vs control | Verdict |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for key in ("control_mixed", "half_fast", "cooldown_fast", "tight_stop"):
        r = results[key]
        if key == "control_mixed":
            L.append(f"| {r['label']} | - | - | - | - | - | - | - | Control |")
        else:
            v = r["vs_control"]
            L.append(f"| {r['label']} | {v['fail_rate_delta_pp']:+.2f} pp | {v['passes_delta']:+d} | {v['fails_delta']:+d} | "
                     f"{v['paychecks_delta']:+d} | {fmt_money(v['fees_delta_usd'])} | {fmt_money(v['net_delta_usd'])} | "
                     f"{v['paychecks_per_month_delta']:+.3f} | **{v['verdict']}** |")
    L.append("")
    L.append("- Streak lengths in order: " + "; ".join(
        f"{results[k]['label']}: {results[k]['pass_streak_lengths']}" for k in ("control_mixed", "half_fast", "cooldown_fast", "tight_stop")) + ".")
    L.append("- Paycheck details:")
    for key in ("half_fast", "cooldown_fast", "tight_stop"):
        r = results[key]
        if r["paycheck_details"]:
            for p in r["paycheck_details"]:
                L.append(f"  - {r['label']}: attempts {p['attempts']} (streak {p['length']}), {p['start_date']}..{p['end_date']}, total won ${p['total_won_usd']:,.2f}, paycheck ${p['paycheck_usd']:,.2f}.")
        else:
            L.append(f"  - {r['label']}: no qualifying streak.")
    L.append("")
    L.append("## 3. Judgment against the mixed control")
    L.append("")
    for key in ("half_fast", "cooldown_fast", "tight_stop"):
        r = results[key]; v = r["vs_control"]
        L.append(f"- **{r['label']} — {v['verdict'].upper()}.** Fail rate {r['fail_rate_pct']:.2f}% vs {ctrl['fail_rate_pct']:.2f}% control ({v['fail_rate_delta_pp']:+.2f} pp), paychecks {r['paychecks']} vs {ctrl['paychecks']} control ({v['paychecks_delta']:+d}), net {fmt_money(r['net_after_fees_usd'])} vs {fmt_money(ctrl['net_after_fees_usd'])} ({fmt_money(v['net_delta_usd'])}). {v['cut_fail_rate'] and 'It cuts the fail rate.' or 'It does not cut the fail rate.'} {v['kept_paychecks'] and 'It keeps the paycheck count.' or 'It cuts the paycheck count.'}")
    L.append("")
    L.append(f"- **Single change that matters most: {best['label']}.** It is the best of the three one-at-a-time changes: fail rate {best['fail_rate_pct']:.2f}%, paychecks {best['paychecks']} ({best['paychecks_per_month']:.3f}/month), net {fmt_money(best['net_after_fees_usd'])}.")
    L.append("")
    L.append("## 4. Best mix vs one paycheck a month")
    L.append("")
    L.append(f"- One paycheck a month over the 263-day tape needs **{need:.2f} paychecks** (263 / 30.4375). Best mix is **{best['label']}**: {best['paychecks']} paycheck(s) over 263 days = **{best['paychecks_per_month']:.3f}/month**.")
    gap = need - best["paychecks"]
    L.append(f"- It stays **{gap:.2f} paychecks short** over the 263 days, or {100.0 * (1.0 - best['paychecks'] / need):.1f}% below the one-a-month pace. To reach {need:.2f} paychecks at its current paycheck yield it would need about {best['attempts_needed_at_current_yield']} attempts vs {best['attempts_run']} now ({best['attempts_multiple_needed']:.2f}x faster attempts), or more passes per streak with the same attempt count.")
    L.append(f"- Under Anthony's model the best mix still pays {best['paychecks']} paycheck(s): total paychecks {fmt_money(best['total_paychecks_usd'])}, fees {fmt_money(best['fees_paid_usd'])}, net {fmt_money(best['net_after_fees_usd'])}. One paycheck a month is still not reached on this tape.")
    L.append("")
    L.append("## 5. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_fast_sleeve_fail_cut_rambo.json`, `sequence_fast_sleeve_fail_cut_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    def slim(r):
        out = dict(r)
        out["attempts"] = [{k: v for k, v in a.items() if k != "trades_list"} for a in r["attempts"]]
        return out

    doc = {
        "format": "scout_sequence_fast_sleeve_fail_cut_result_v1",
        "kind": "sequence_fast_sleeve_fail_cut",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "tape_days": N_DAYS,
        "fee_usd_per_floor_fail": FEE_USD,
        "paycheck_fraction": 0.80,
        "paycheck_rule": "One paycheck per maximal streak of 2+ passes = 80% of actual contest gains (balance at pass - $1,000) in the streak.",
        "expectations_before_run": expectations,
        "control_key": "control_mixed",
        "best_variant_key": best["key"],
        "needed_paychecks_for_one_per_month": round(need, 4),
        "variants": {k: slim(results[k]) for k in ("control_mixed", "half_fast", "cooldown_fast", "tight_stop")},
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: mixed control matches 9977395 OK", flush=True)
    print(f"best_variant={best['key']} paychecks={best['paychecks']} pace={best['paychecks_per_month']}")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
