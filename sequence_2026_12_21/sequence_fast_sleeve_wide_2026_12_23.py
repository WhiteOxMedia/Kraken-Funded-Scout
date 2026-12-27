"""Widen the tight-stop fast sleeve and chain it with live AVAX dip (Rambo).

Batch: Rambo.  Paper only.  sent:false.  No live rule, book, console field,
live job, live data, cache, push or phone push changed.  The $10,000 tier is
not touched.  Tape: 263 days (2026-01-01..2026-09-20).

Fast rule (tight stop adopted from 8499302):
  +2.5% close move over 24 minutes; watch row at signal close; own coin
  spread; $0.10 push; wait up to 180m; enter at push price; goal +1.50%,
  stop -1.00%, hold 180m; full $1,000 slot; one position.  No BTC gate.

Live AVAX dip sleeve (unchanged):
  15m drop 2.5%, 0.625% turn up, spread 0.0348%, $0.10 push, wait 90m;
  goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990,
  half $500 at $990 or below.

Steps:
  1. Fast tight-stop rule on each of the 13 contest coins alone, full tape:
     chain attempts/passes/fail rate/median pass days/net after fees/floors;
     plus full no-swap main (224d) and unseen (39d) net and trades.
  2. Wide fast sleeve = every coin with main net > 0, unseen net > 0, and
     main trades >= 10 (and unseen trades >= 10 as a sample check; both are
     shown in the table).
  3. Chain live AVAX dip + wide fast sleeve, tight stop, earliest push takes
     the slot, AVAX first on an exact time tie.  Compare with the 3-coin
     tight-stop mixed control from 8499302.
  4. Money model: contest starts fresh $1,000; pass at +12% ($1,120), fail
     at floor $970 (-3%, worst open mark and realised close); restart with
     next trade.  Fee $20 only on floor fail.  One paycheck per maximal
     streak of 2+ passes = 80% of total won by that streak, where total won
     = sum of actual balance at pass minus $1,000 (includes overshoot).
     Net after fees = total paychecks - $20 x floor fails.  Final unfinished
     tail is an attempt, $0 fee, and ends a streak.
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
OUT_JSON = HERE / "sweep_out" / "sequence_fast_sleeve_wide_rambo.json"
OUT_MD = HERE / "SEQUENCE_FAST_SLEEVE_WIDE_RAMBO_REPORT.md"

M = F.M
N = F.N
COINS = list(F.COINS_ORDER)
BEST3_TIGHT = ["SUIUSD", "ZECUSD", "AVAXUSD"]
# Keep the prior best-3 tie order first, then add the other coins in funded13 order.
TIE_ORDER = BEST3_TIGHT + [c for c in COINS if c not in BEST3_TIGHT]
COIN_RANK = {c: i for i, c in enumerate(TIE_ORDER)}
DT_MAIN = F.DT_MAIN
DT_UNSEEN = F.DT_UNSEEN
N_DAYS = F.N_DAYS
N_MAIN = F.N_MAIN
N_UNSEEN = F.N_UNSEEN
UNSEEN_START = F.UNSEEN_START
START_BAL = F.START_BAL
TARGET_BAL = F.TARGET_BAL
FLOOR_BAL = F.FLOOR_BAL
FEE_USD = F.FEE_USD
DAYS_PER_MONTH = F.DAYS_PER_MONTH
FAST_STOP = 0.010


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_fast_tight_cands(arr, coin, cost_rt, dt_start):
    if len(arr["C"]) <= F.FAST_WINDOW + 2:
        return []
    rows = F.build_fast_rows(arr, coin, dt_start)
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, dt_start)
    out = []
    for e in entries:
        rec = N.exit_for(e, arr, F.FAST_GOAL, FAST_STOP, F.FAST_HOLD, cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "fast"
            rec["rule_label"] = "Fast rule tight stop"
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def tag(cands, rule_priority, coin_rank, rule):
    out = []
    for c in cands:
        r = dict(c)
        r["rule"] = rule
        r["rule_priority"] = int(rule_priority)
        r["coin_rank"] = int(coin_rank.get(c["coin"], 999))
        out.append(r)
    return out


def sort_cands(cands):
    return sorted(cands, key=lambda c: (c["push_ts_s"], c.get("rule_priority", 9),
                                        c.get("coin_rank", 999), c.get("signal_no", 0)))


def full_stats(seq):
    """Full no-swap tape net/trades at full $1,000 fast slot."""
    if not seq:
        return {"trades": 0, "net_usd": 0.0, "worst_balance": START_BAL,
                "outcomes": {}}
    balance = START_BAL
    worst = START_BAL
    outcomes = collections.Counter()
    for t in seq:
        net, worst_net, _ = M.C.trade_net(t, F.FULL_SLOT, False)
        pnl = F.FULL_SLOT * net / 100.0
        wm = balance + F.FULL_SLOT * min(0.0, worst_net / 100.0)
        balance += pnl
        worst = min(worst, wm, balance)
        outcomes[t["outcome"]] += 1
    return {
        "trades": len(seq),
        "net_usd": round(balance - START_BAL, 2),
        "worst_balance": round(worst, 2),
        "outcomes": dict(outcomes),
    }


def chain_run(cands_sorted, sizing):
    """Chain fresh $1,000 contests; no fee on pass; $20 only on floor fail."""
    n_c = len(cands_sorted)
    pos = 0
    prev_end = 0.0
    attempts = []
    attempt_no = 0
    worst_overall = START_BAL
    while True:
        # Find any eligible candidate for a new attempt.
        first_c = None
        scan = pos
        while scan < n_c:
            c = cands_sorted[scan]
            if c["entry_bar"] < prev_end:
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
            chosen = None
            while pos < n_c:
                c = cands_sorted[pos]
                if c["entry_bar"] < last_exit:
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
            if sizing == "mix" and chosen.get("rule") == "avax_dip":
                order = F.FULL_SLOT if balance > F.CUSHION_LINE + 1e-9 else F.HALF_SLOT
            else:
                order = F.FULL_SLOT
            net, worst_net, _ = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            worst_bal = min(worst_bal, wmark, new_bal)
            rec = {"coin": chosen["coin"], "rule": chosen.get("rule", ""),
                   "order_usd": round(order, 4), "net_pct": round(net, 4),
                   "pnl_usd": round(pnl, 4),
                   "entry_day": int(chosen["entry_day"]),
                   "exit_day": int(chosen["exit_day"]),
                   "worst_mark_usd": round(wmark, 4),
                   "balance_after": round(new_bal, 4)}
            if wmark <= FLOOR_BAL + 1e-9:
                floor_touch = {"at": "open_mark", "entry_day": int(chosen["entry_day"]),
                               "entry_minute": int(chosen["entry_minute"]),
                               "worst_mark_usd": round(wmark, 4),
                               "balance_before": round(balance, 4)}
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
                floor_touch = {"at": "close", "entry_day": int(chosen["entry_day"]),
                               "entry_minute": int(chosen["entry_minute"]),
                               "exit_minute": int(chosen["exit_minute"]),
                               "balance_after": round(balance, 4)}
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
        worst_overall = min(worst_overall, worst_bal)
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
        won = round(sum(a["gain_usd"] for a in r), 2)
        paychecks.append({"length": len(r), "attempts": [a["attempt_no"] for a in r],
                          "start_date": r[0]["start_date"], "end_date": r[-1]["end_date"],
                          "total_won_usd": won,
                          "paycheck_usd": round(0.80 * won, 2)})
    total_won = round(sum(p["total_won_usd"] for p in paychecks), 2)
    total_checks = round(sum(p["paycheck_usd"] for p in paychecks), 2)
    fees = round(fails * FEE_USD, 2)
    net = round(total_checks - fees, 2)
    pass_days = [a["days"] for a in attempts if a["pass"]]
    needed = N_DAYS / DAYS_PER_MONTH
    attempts_needed = (math.ceil(needed * n_attempts / len(paychecks))
                       if paychecks else None)
    # Lowest balance and floor count: worst mark across all attempts.
    return {
        "attempts_run": n_attempts,
        "passes": passes,
        "fails": fails,
        "unfinished_tail": unfinished,
        "fail_rate_pct": round(100.0 * fails / n_attempts, 4) if n_attempts else 0.0,
        "median_days": round(float(np.median(pass_days)), 4) if pass_days else None,
        "longest_pass_streak": longest,
        "streaks_ge2": len(streaks_ge2),
        "pass_streak_lengths": [len(r) for r in runs],
        "singleton_passes_no_paycheck": sum(1 for r in runs if len(r) == 1),
        "paychecks": len(paychecks),
        "paycheck_details": paychecks,
        "total_won_by_paying_streaks_usd": total_won,
        "total_paychecks_usd": total_checks,
        "fees_paid_usd": fees,
        "net_after_fees_usd": net,
        "paychecks_per_month": round(len(paychecks) * DAYS_PER_MONTH / N_DAYS, 4),
        "attempts_per_month": round(n_attempts * DAYS_PER_MONTH / N_DAYS, 4),
        "floor_touches": fails,
        "worst_balance_over_tape": round(worst_overall, 2),
        "needed_paychecks_263d": round(needed, 4),
        "attempts_needed_at_current_yield": attempts_needed,
        "attempts_multiple_needed": (round(attempts_needed / n_attempts, 3)
                                     if attempts_needed else None),
        "attempts": attempts,
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    funded_span = int(z["BTCUSD_C"].shape[0]) // 1440
    assert funded_span == N_DAYS

    per_coin = []
    full_cands = {}
    for c in COINS:
        cost = spreads[c]["cost_rt"]
        am = M.load_coin_slice(z, c, 0, N_MAIN)
        au = M.load_coin_slice(z, c, UNSEEN_START, N_UNSEEN)
        af = M.load_coin_slice(z, c, 0, N_DAYS)
        cm = build_fast_tight_cands(am, c, cost, DT_MAIN)
        cu = build_fast_tight_cands(au, c, cost, DT_UNSEEN)
        cf = build_fast_tight_cands(af, c, cost, DT_MAIN)
        full_cands[c] = cf
        seq_m = F.greedy_seq(sort_cands(cm), 0)
        seq_u = F.greedy_seq(sort_cands(cu), 0)
        ms = full_stats(seq_m)
        us = full_stats(seq_u)
        seq_f = F.greedy_seq(sort_cands(cf), 0)
        ch = chain_run(sort_cands(cf), "fast")
        rec = {
            "coin": c,
            "spread_rt_pct": round(cost * 100.0, 6),
            "main_net_usd": ms["net_usd"], "main_trades": ms["trades"],
            "main_worst_balance": ms["worst_balance"],
            "unseen_net_usd": us["net_usd"], "unseen_trades": us["trades"],
            "unseen_worst_balance": us["worst_balance"],
            "positive_both_halves": bool(ms["net_usd"] > 0 and us["net_usd"] > 0),
            "ten_plus_main_trades": bool(ms["trades"] >= 10),
            "ten_plus_unseen_trades": bool(us["trades"] >= 10),
            "makes_cut": bool(ms["net_usd"] > 0 and us["net_usd"] > 0
                              and ms["trades"] >= 10),
            "makes_cut_both_halves_10": bool(ms["net_usd"] > 0 and us["net_usd"] > 0
                                             and ms["trades"] >= 10 and us["trades"] >= 10),
            "chain": ch,
        }
        per_coin.append(rec)
        print(f"{c:8s} main net=${ms['net_usd']:.2f} trades={ms['trades']} | "
              f"unseen net=${us['net_usd']:.2f} trades={us['trades']} | "
              f"chain att={ch['attempts_run']} pass={ch['passes']} fail={ch['fails']} "
              f"fail%={ch['fail_rate_pct']:.2f} med={ch['median_days']} "
              f"net=${ch['net_after_fees_usd']:.2f} floors={ch['floor_touches']} "
              f"worst=${ch['worst_balance_over_tape']:.2f} checks={ch['paychecks']} "
              f"cut={rec['makes_cut']}", flush=True)

    wide = [r["coin"] for r in per_coin if r["makes_cut"]]
    wide_both10 = [r["coin"] for r in per_coin if r["makes_cut_both_halves_10"]]
    excluded = [r["coin"] for r in per_coin if not r["makes_cut"]]
    print(f"wide={wide} both10={wide_both10} excluded={excluded}", flush=True)

    # Wide fast sleeve candidates (tight stop, full slot).
    wide_cands = []
    for c in wide:
        wide_cands.extend(tag(full_cands[c], 1 + COIN_RANK[c], COIN_RANK, "fast"))
    wide_cands = sort_cands(wide_cands)
    wide_fast = chain_run(wide_cands, "fast")
    wide_fast["coins"] = wide
    print(f"WIDE FAST att={wide_fast['attempts_run']} pass={wide_fast['passes']} "
          f"fail={wide_fast['fails']} fail%={wide_fast['fail_rate_pct']:.2f} "
          f"checks={wide_fast['paychecks']} pace={wide_fast['paychecks_per_month']:.3f} "
          f"fees=${wide_fast['fees_paid_usd']:.2f} net=${wide_fast['net_after_fees_usd']:.2f} "
          f"worst=${wide_fast['worst_balance_over_tape']:.2f}", flush=True)

    # Live AVAX dip candidates on full continuous tape.
    avax_cost = spreads[F.COIN]["cost_rt"]
    af = M.load_coin_slice(z, F.COIN, 0, N_DAYS)
    _ae, acf_raw = F.build_avax_cands(af, avax_cost, DT_MAIN)
    avax_cf = tag(acf_raw, 0, {F.COIN: 0}, "avax_dip")

    def mixed_cands(fast_coins):
        out = list(avax_cf)
        for c in fast_coins:
            out.extend(tag(full_cands[c], 1 + COIN_RANK[c], COIN_RANK, "fast"))
        return sort_cands(out)

    # Tight-stop 3-coin mixed control from 8499302.
    tight3_cands = mixed_cands(BEST3_TIGHT)
    tight3 = chain_run(tight3_cands, "mix")
    tight3["coins"] = BEST3_TIGHT
    print(f"TIGHT3 MIX att={tight3['attempts_run']} pass={tight3['passes']} "
          f"fail={tight3['fails']} fail%={tight3['fail_rate_pct']:.2f} "
          f"checks={tight3['paychecks']} pace={tight3['paychecks_per_month']:.3f} "
          f"fees=${tight3['fees_paid_usd']:.2f} net=${tight3['net_after_fees_usd']:.2f} "
          f"worst=${tight3['worst_balance_over_tape']:.2f}", flush=True)

    # Wide mixed sleeve: live AVAX dip + wide fast sleeve.
    wide_mix_cands = mixed_cands(wide)
    wide_mix = chain_run(wide_mix_cands, "mix")
    wide_mix["coins"] = wide
    print(f"WIDE MIX att={wide_mix['attempts_run']} pass={wide_mix['passes']} "
          f"fail={wide_mix['fails']} fail%={wide_mix['fail_rate_pct']:.2f} "
          f"checks={wide_mix['paychecks']} pace={wide_mix['paychecks_per_month']:.3f} "
          f"fees=${wide_mix['fees_paid_usd']:.2f} net=${wide_mix['net_after_fees_usd']:.2f} "
          f"worst=${wide_mix['worst_balance_over_tape']:.2f} "
          f"streak_lens={wide_mix['pass_streak_lengths']}", flush=True)

    # Verify the tight-stop 3-coin control matches 8499302.
    assert tight3["attempts_run"] == 42, tight3["attempts_run"]
    assert tight3["passes"] == 18, tight3["passes"]
    assert tight3["fails"] == 23, tight3["fails"]
    assert tight3["paychecks"] == 4, tight3["paychecks"]
    assert abs(tight3["fees_paid_usd"] - 460.0) < 0.01
    assert abs(tight3["net_after_fees_usd"] - 866.73) < 0.01
    assert tight3["longest_pass_streak"] == 5
    assert tight3["streaks_ge2"] == 4

    need = wide_mix["needed_paychecks_263d"]
    # Safety comparison and paycheck delta vs tight3 control.
    safety = {
        "tight3_floor_touches": tight3["floor_touches"],
        "tight3_worst_balance_usd": tight3["worst_balance_over_tape"],
        "wide_floor_touches": wide_mix["floor_touches"],
        "wide_worst_balance_usd": wide_mix["worst_balance_over_tape"],
        "wide_fast_floor_touches": wide_fast["floor_touches"],
        "wide_fast_worst_balance_usd": wide_fast["worst_balance_over_tape"],
        "paychecks_delta": wide_mix["paychecks"] - tight3["paychecks"],
        "paycheck_pace_delta": round(wide_mix["paychecks_per_month"] - tight3["paychecks_per_month"], 4),
        "fail_rate_delta_pp": round(wide_mix["fail_rate_pct"] - tight3["fail_rate_pct"], 4),
        "floor_delta": wide_mix["floor_touches"] - tight3["floor_touches"],
        "worst_balance_delta_usd": round(wide_mix["worst_balance_over_tape"] - tight3["worst_balance_over_tape"], 2),
        "fees_delta_usd": round(wide_mix["fees_paid_usd"] - tight3["fees_paid_usd"], 2),
        "net_delta_usd": round(wide_mix["net_after_fees_usd"] - tight3["net_after_fees_usd"], 2),
    }

    # Gap and lever numbers for the wide mix.
    gap_checks = round(need - wide_mix["paychecks"], 4)
    gap_pct = round(100.0 * (1.0 - wide_mix["paychecks"] / need), 2)
    lever = {
        "needed_paychecks_263d": round(need, 4),
        "paychecks": wide_mix["paychecks"],
        "gap_paychecks": gap_checks,
        "gap_pct_below": gap_pct,
        "attempts_now": wide_mix["attempts_run"],
        "attempts_needed_at_current_yield": wide_mix["attempts_needed_at_current_yield"],
        "attempts_multiple_needed": wide_mix["attempts_multiple_needed"],
        "passes_now": wide_mix["passes"],
        "fails_now": wide_mix["fails"],
        "fail_rate_pct": wide_mix["fail_rate_pct"],
        "singleton_passes_no_paycheck": wide_mix["singleton_passes_no_paycheck"],
        "passes_in_paying_attempts_need": round(2 * need, 2),
        "passes_cap_paychecks": wide_mix["passes"] // 2,
        "longest_streak": wide_mix["longest_pass_streak"],
        "passes_in_streaks": sum(p["length"] for p in wide_mix["paycheck_details"]),
        "max_extra_streaks_if_singletons_paired": wide_mix["singleton_passes_no_paycheck"] // 2,
    }

    controls = [
        "Tape: 263 days (2026-01-01..2026-09-20), full continuous trade sequence from day 0; one position; no swap; own coin paper spread; no BTC gate for fast rule.",
        "Fast rule tight stop: +2.5% close move over 24 minutes, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot. Fast-only tie order: SUIUSD, ZECUSD, AVAXUSD (prior best-3 order), then HYPEUSD, ETHUSD and the other coins in funded13 order.",
        "Live AVAX dip sleeve: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, $0.10 push, wait 90m, goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990, half $500 at $990 or below.",
        "Mixed wide tie rule: earliest push takes the slot; exact same-time tie: live AVAX dip first, then fast wide coins in the tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD, then other funded13 coins.",
        "Wide cut: main half (224 days) net > $0, unseen half (39 days) net > $0, and main trades >= 10; the table also shows whether unseen has >=10 trades. Both-half 10+ list is shown in the report for comparison.",
        "Contest chain money: fresh $1,000; pass at +12% ($1,120), fail at floor $970 (-3%, worst open mark and realised close); restart with next trade. Fee $20 only on floor fail. One paycheck per maximal streak of 2+ passes = 80% of actual streak gains (sum of balance at pass minus $1,000). Net after fees = total paychecks - $20 x floor fails. Final unfinished tail is an attempt, $0 fee, and ends a streak.",
        "Worst balance over the tape is the lowest contest balance reached in any single attempt (fresh $1,000 each attempt), including the worst open mark. Floor touches = floor fails.",
        "Tight-stop 3-coin mixed control matches 8499302: 42 attempts, 18 passes, 23 floor fails, 4 paychecks, $460 fees, net $866.73. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.",
    ]

    # Build report.
    L = []
    L.append("# Widen the tight-stop fast sleeve and chain it with live AVAX dip (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched.")
    L.append("- Tape: 263 days (2026-01-01..2026-09-20). Fast rule tight stop **-1.00%**, goal +1.50%, hold 180m, full $1,000 slot; live AVAX dip sleeve with goal +12% and cushion slot; earliest push takes the slot, AVAX first on an exact tie.")
    L.append("- Money model: $20 fee only on a floor fail; one paycheck per maximal streak of 2+ passes = 80% of actual total won by the streak (balance at pass minus $1,000). Net after fees = total paychecks - fees paid.")
    L.append("")
    L.append("## 1. Tight-stop fast rule on each of the 13 contest coins (263-day tape)")
    L.append("")
    L.append("| Coin | Attempts | Passes | Fail rate | Median pass days | Net after fees $ | Floors | Main net $ | Main trades | Unseen net $ | Unseen trades | Cut? |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in per_coin:
        ch = r["chain"]
        cut = "YES" if r["makes_cut"] else "no"
        if r["makes_cut"] and not r["ten_plus_unseen_trades"]:
            cut += " (unseen <10 trades)"
        L.append(f"| {r['coin']} | {ch['attempts_run']} | {ch['passes']} | {ch['fail_rate_pct']:.2f}% | "
                 f"{fmt_days(ch['median_days'])} | {fmt_money(ch['net_after_fees_usd'])} | {ch['floor_touches']} | "
                 f"{fmt_money(r['main_net_usd'])} | {r['main_trades']} | {fmt_money(r['unseen_net_usd'])} | "
                 f"{r['unseen_trades']} | {cut} |")
    L.append("")
    L.append("- Attempts/passes/fail rate/median pass days/net after fees/floors are from the single-coin 263-day chain with the tight-stop fast rule and full $1,000 slot. Main net/trades are the full no-swap main half (224 days); unseen net/trades are the full no-swap unseen half (39 days).")
    L.append("- Cut = main net > $0, unseen net > $0, main trades >= 10. Both-half 10+ list (also requires unseen trades >=10): " + (", ".join(wide_both10) if wide_both10 else "none") + ".")
    L.append("")
    L.append("## 2. Wide fast sleeve")
    L.append("")
    L.append(f"- **Coins that make the cut ({len(wide)}):** {', '.join(wide)}.")
    L.append(f"- **Coins that do not make the cut ({len(excluded)}):** {', '.join(excluded)}.")
    for r in per_coin:
        if not r["makes_cut"]:
            why = []
            if r["main_net_usd"] <= 0:
                why.append(f"main net {fmt_money(r['main_net_usd'])} <= 0")
            if r["unseen_net_usd"] <= 0:
                why.append(f"unseen net {fmt_money(r['unseen_net_usd'])} <= 0")
            if r["main_trades"] < 10:
                why.append(f"main trades {r['main_trades']} < 10")
            L.append(f"  - {r['coin']}: " + "; ".join(why) + ".")
    L.append("")
    L.append("## 3. Chained results: tight-stop 3-coin control vs wide fast vs wide mix")
    L.append("")
    L.append("| Version | Attempts | Passes | Fails | Unfinished | Fail rate | Longest streak | Streaks 2+ | Paychecks | Fees $ | Net after fees $ | Paychecks/month | Floors | Worst balance $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, r in (("Tight 3 mixed control (8499302)", tight3),
                     ("Wide fast sleeve alone", wide_fast),
                     ("Live AVAX dip + wide fast sleeve", wide_mix)):
        L.append(f"| {label} | {r['attempts_run']} | {r['passes']} | {r['fails']} | {r['unfinished_tail']} | "
                 f"{r['fail_rate_pct']:.2f}% | {r['longest_pass_streak']} | {r['streaks_ge2']} | "
                 f"{r['paychecks']} | {fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                 f"{r['paychecks_per_month']:.3f} | {r['floor_touches']} | {fmt_money(r['worst_balance_over_tape'])} |")
    L.append("")
    L.append("- Wide mix streak lengths in order: " + str(wide_mix["pass_streak_lengths"]) + ".")
    L.append("- Wide mix paycheck details:")
    for p in wide_mix["paycheck_details"]:
        L.append(f"  - attempts {p['attempts']} (streak {p['length']}), {p['start_date']}..{p['end_date']}, total won ${p['total_won_usd']:,.2f}, paycheck ${p['paycheck_usd']:,.2f}.")
    L.append("- Worst balance is the lowest balance reached in any single fresh-$1,000 attempt, including the worst open mark. Floors = floor fails.")
    L.append("")
    L.append("## 4. Gap to one paycheck a month and what is still short")
    L.append("")
    L.append(f"- One paycheck a month over 263 days needs **{need:.2f} paychecks**. Wide mix makes **{wide_mix['paychecks']} paychecks = {wide_mix['paychecks_per_month']:.3f}/month**.")
    L.append(f"- It is **{gap_checks:.2f} paychecks short** ({gap_pct:.1f}% below the one-a-month pace). At its current paycheck yield it would need about {wide_mix['attempts_needed_at_current_yield']} attempts vs {wide_mix['attempts_run']} now ({wide_mix['attempts_multiple_needed']:.2f}x).")
    L.append(f"- Attempts are the main gap: wide mix has {wide_mix['attempts_run']} attempts and {wide_mix['passes']} passes; only {lever['passes_in_streaks']} passes sit in paying streaks and {wide_mix['singleton_passes_no_paycheck']} are singletons. Pairing all singleton passes could add at most {lever['max_extra_streaks_if_singletons_paired']} paychecks; the pass count caps paychecks at {lever['passes_cap_paychecks']} vs {need:.2f} needed. Fail rate is still {wide_mix['fail_rate_pct']:.2f}% ({wide_mix['fails']} floor fails, {fmt_money(wide_mix['fees_paid_usd'])} fees). So more attempts (faster passes) is the main shortfall, with lower fail rate next because it turns singleton passes into paying streaks and cuts fees.")
    L.append("")
    L.append("## 5. Did adding coins raise paychecks without wrecking safety?")
    L.append("")
    L.append(f"- **Paychecks:** wide mix {wide_mix['paychecks']} vs tight-3 control {tight3['paychecks']} ({safety['paychecks_delta']:+d}); pace {wide_mix['paychecks_per_month']:.3f} vs {tight3['paychecks_per_month']:.3f}/month ({safety['paycheck_pace_delta']:+.3f}); net {fmt_money(wide_mix['net_after_fees_usd'])} vs {fmt_money(tight3['net_after_fees_usd'])} ({fmt_money(safety['net_delta_usd'])}).")
    L.append(f"- **Safety:** floor touches {wide_mix['floor_touches']} vs {tight3['floor_touches']} control ({safety['floor_delta']:+d}); fail rate {wide_mix['fail_rate_pct']:.2f}% vs {tight3['fail_rate_pct']:.2f}% ({safety['fail_rate_delta_pp']:+.2f} pp); worst balance {fmt_money(wide_mix['worst_balance_over_tape'])} vs {fmt_money(tight3['worst_balance_over_tape'])} control ({fmt_money(safety['worst_balance_delta_usd'])}); fees {fmt_money(wide_mix['fees_paid_usd'])} vs {fmt_money(tight3['fees_paid_usd'])} ({fmt_money(safety['fees_delta_usd'])}).")
    if safety["paychecks_delta"] > 0:
        raise_sentence = f"Adding coins raised paychecks by {safety['paychecks_delta']:+d}."
    elif safety["paychecks_delta"] == 0:
        raise_sentence = "Adding coins did not raise the paycheck count."
    else:
        raise_sentence = f"Adding coins cut paychecks by {safety['paychecks_delta']:+d}."
    if safety["floor_delta"] <= 0 and safety["worst_balance_delta_usd"] >= -0.01:
        safety_txt = "Safety is similar or better; the wider sleeve did not wreck it."
    elif safety["floor_delta"] > 0 and safety["worst_balance_delta_usd"] > 0:
        safety_txt = f"Safety is mixed: floor touches rose by {safety['floor_delta']:d}, but the worst balance improved by {fmt_money(safety['worst_balance_delta_usd'])}. It did not wreck the worst balance, but the wider sleeve touched the floor more often and net fell by {fmt_money(-safety['net_delta_usd'])} after {fmt_money(safety['fees_delta_usd'])} more fees."
    elif safety["floor_delta"] > 0 or safety["worst_balance_delta_usd"] < -0.01:
        safety_txt = "The wider sleeve raises risk: more floor touches and/or a lower worst balance. Judge that against the extra paychecks."
    else:
        safety_txt = "Safety is similar; judge the extra fees and net."
    L.append(f"- **Plain answer:** {raise_sentence} Floor touches changed by {safety['floor_delta']:+d} and worst balance changed by {fmt_money(safety['worst_balance_delta_usd'])}. {safety_txt}")
    L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_fast_sleeve_wide_rambo.json`, `sequence_fast_sleeve_wide_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    def slim(r):
        out = {k: v for k, v in r.items() if k not in ("attempts",)}
        out["attempts"] = [{k: v for k, v in a.items() if k != "trades_list"} for a in r.get("attempts", [])]
        return out

    doc = {
        "format": "scout_sequence_fast_sleeve_wide_result_v1",
        "kind": "sequence_fast_sleeve_wide",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "tape_days": N_DAYS,
        "fast_stop_pct": FAST_STOP * 100,
        "cut_rule": "main net > 0 AND unseen net > 0 AND main trades >= 10",
        "wide_coins": wide,
        "wide_both_halves_10": wide_both10,
        "excluded_coins": excluded,
        "per_coin": [{**{k: v for k, v in r.items() if k != "chain"}, "chain": slim(r["chain"])} for r in per_coin],
        "tight3_mix": slim(tight3),
        "wide_fast": slim(wide_fast),
        "wide_mix": slim(wide_mix),
        "safety": safety,
        "gap": lever,
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: tight3 control matches 8499302 OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
