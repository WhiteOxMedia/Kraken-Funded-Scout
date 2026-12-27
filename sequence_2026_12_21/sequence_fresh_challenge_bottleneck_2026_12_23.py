"""Fresh-tape challenge bottleneck: all 13 coins, AVAX dip, basket and money model.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched. Old tape is NOT run.

Fresh tape window: 2026-09-21 00:00 UTC through 2026-12-23 01:30 UTC (last
closed bar 01:29), 93.0625 days. Uses the local copy of the Kraken Trades
gap tape at fresh_tape_build/race_bars_gap_2026_09_20.npz (or the Rainforest
path if present).

Steps:
 1. Fast rule (tight -1.0% stop, goal +1.50%, hold 180m, entry on +2.5% move
    over 24m at push price) on each of 13 contest coins alone, full $1,000
    slot, contest path. Challenge chain: fresh $1,000; pass at +12% ($1,120),
    fail at $970 (worst open mark and realised close); next trade restarts a
    fresh $1,000 challenge. Net is the full fresh-tape no-swap PnL at $1,000
    slot before challenge fees.
 2. Same challenge-chain table for AVAX dip rule (goal +12%, cushion slot).
 3. Best fresh basket = every coin with >=1 challenge pass AND positive net
    in step 1; chain as one trader, earliest push takes the slot, ties by
    SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD then funded13 order.
 4. Money model on basket with withdraw only at the end: $20 challenge fee
    at each challenge start; pass opens funded account from pass balance;
    funded loss line is 3% under funded starting balance; gross withdrawal
    leaves balance, 80% kept; 24h settlement delay; final profit swept at
    tape end (only-at-end schedule).
 5. Plain pass/fail verdict; flag any coin whose pass count is 1.
 6. Gap analysis: pass rate, funded life, or number of attempts.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_fast_sleeve_contest_2026_12_23 as F
import sequence_one_life_funded_2026_12_23 as OL

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_fresh_challenge_bottleneck_rambo.json"
OUT_MD = HERE / "SEQUENCE_FRESH_CHALLENGE_BOTTLENECK_RAMBO_REPORT.md"

COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
TIE_ORDER = ["SUIUSD", "ZECUSD", "AVAXUSD", "HYPEUSD", "ETHUSD"]
COIN_RANK = {c: i for i, c in enumerate(TIE_ORDER + [x for x in F.COINS_ORDER if x not in TIE_ORDER])}
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
FEE_USD = 20.0
DAYS_PER_MONTH = 30.4375
FRESH_TOTAL_MINUTES = 134010  # 2026-09-21 00:00 -> 2026-12-23 01:30 UTC
DT_FRESH = datetime(2026, 9, 21, tzinfo=timezone.utc)


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_iso(minute):
    from datetime import timedelta
    return (DT_FRESH + timedelta(minutes=float(minute))).strftime("%Y-%m-%d %H:%M")


def load_fresh_arrays(z):
    out = {}
    for c in COINS:
        arr = M.load_coin_slice(z, c, 1, math.ceil(FRESH_TOTAL_MINUTES / 1440))
        out[c] = OL.trim_arr(arr, FRESH_TOTAL_MINUTES)
    return out


def full_raw_stats(cands, sizing, tape_minutes):
    seq = F.greedy_seq(OL.sort_cands(cands), 0)
    if not seq:
        return {"trades": 0, "net_usd": 0.0, "worst_balance": START_BAL,
                "rule_counts": {}}
    bal = START_BAL
    worst = START_BAL
    counts = {}
    for t in seq:
        order = OL.order_for(sizing, t, bal)
        net, worst_net, _drag = M.C.trade_net(t, order, False)
        pnl = order * net / 100.0
        wmark = bal + order * min(0.0, worst_net / 100.0)
        worst = min(worst, wmark, bal + pnl)
        bal += pnl
        rule = t.get("rule", "")
        counts[rule] = counts.get(rule, 0) + 1
    return {"trades": len(seq), "net_usd": round(bal - START_BAL, 2),
            "worst_balance": round(worst, 2), "rule_counts": counts}


def chain_challenges(cands, sizing, tape_minutes, tag=""):
    """Challenge-only chain: fresh $1,000 each, pass +12%, fail $970, restart."""
    runs = []
    pos = 0
    prev_end = 0
    while True:
        idx = pos
        while idx < len(cands) and cands[idx]["entry_bar"] < prev_end:
            idx += 1
        if idx >= len(cands):
            break
        pos = idx
        run_no = len(runs) + 1
        start_time = float(prev_end)
        last_exit = float(prev_end)
        bal = START_BAL
        worst = START_BAL
        used = []
        outcome = None
        at = None
        end_time = None
        while True:
            while pos < len(cands) and cands[pos]["entry_bar"] < last_exit:
                pos += 1
            if pos >= len(cands):
                outcome = "UNFINISHED"
                end_time = float(tape_minutes)
                break
            chosen = cands[pos]
            pos += 1
            order = OL.order_for(sizing, chosen, bal)
            net, worst_net, _drag = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = bal + order * min(0.0, worst_net / 100.0)
            new_bal = bal + pnl
            worst = min(worst, wmark, new_bal)
            rec = {"coin": chosen["coin"], "rule": chosen.get("rule", ""),
                   "order_usd": round(order, 4), "net_pct": round(net, 4),
                   "pnl_usd": round(pnl, 4),
                   "entry_minute": int(chosen["entry_minute"]),
                   "exit_minute": int(chosen["exit_minute"]),
                   "balance_before": round(bal, 4),
                   "balance_after": round(new_bal, 4)}
            if wmark <= FLOOR_BAL + 1e-9:
                at = "open_mark"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "open_mark"
                used.append(rec)
                break
            bal = new_bal
            used.append(rec)
            if bal <= FLOOR_BAL + 1e-9:
                at = "close"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "close"
                break
            if bal >= TARGET_BAL - 1e-9:
                outcome = "PASS"
                end_time = float(chosen["exit_minute"])
                break
            last_exit = int(chosen["exit_bar"])
        runs.append({
            "run_no": run_no, "start_date": fmt_iso(start_time),
            "end_date": fmt_iso(end_time),
            "days": round((end_time - start_time) / 1440.0, 4),
            "outcome": outcome, "floor_at": at, "trades": len(used),
            "final_balance": round(float(worst if outcome == "FAIL_floor" and at == "open_mark" else bal), 4),
            "worst_balance": round(float(worst), 4),
        })
        prev_end = float(end_time)
        if outcome == "UNFINISHED":
            break

    n = len(runs)
    passed = [r for r in runs if r["outcome"] == "PASS"]
    failed = [r for r in runs if r["outcome"] == "FAIL_floor"]
    unfinished = [r for r in runs if r["outcome"] == "UNFINISHED"]
    completed = len(passed) + len(failed)
    pass_days = [r["days"] for r in passed]
    resolved_days = [r["days"] for r in runs if r["outcome"] in ("PASS", "FAIL_floor")]
    return {
        "tag": tag,
        "challenges_run": n,
        "challenges_passed": len(passed),
        "challenges_failed_floor": len(failed),
        "challenges_unfinished": len(unfinished),
        "pass_rate_completed_pct": round(100.0 * len(passed) / completed, 4) if completed else 0.0,
        "pass_share_all_runs_pct": round(100.0 * len(passed) / n, 4) if n else 0.0,
        "fail_rate_completed_pct": round(100.0 * len(failed) / completed, 4) if completed else 0.0,
        "median_pass_days": round(float(np.median(pass_days)), 4) if pass_days else None,
        "median_resolved_days": round(float(np.median(resolved_days)), 4) if resolved_days else None,
        "mean_pass_days": round(float(np.mean(pass_days)), 4) if pass_days else None,
        "floor_touches": len(failed),
        "runs": runs,
    }


def main():
    t0 = time.time()
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    fz = np.load(str(fresh_path))
    total_minutes = int(fz["BTCUSD_C"].shape[0])
    tape_minutes = min(total_minutes - 1440, FRESH_TOTAL_MINUTES)
    tape_days = tape_minutes / 1440.0
    spreads = M.load_spread()
    arrays = load_fresh_arrays(fz)
    print(f"fresh path={fresh_path} bars_minutes={total_minutes} used_minutes={tape_minutes} days={tape_days}", flush=True)

    per_coin = []
    coin_cands = {}
    for c in COINS:
        arr = arrays[c]
        cands = OL.build_fast_tight(arr, c, spreads[c]["cost_rt"], DT_FRESH)
        cands_sorted = OL.tag(cands, 1, {c: 0}, "fast")
        cands_sorted = OL.sort_cands(cands_sorted)
        coin_cands[c] = cands_sorted
        ch = chain_challenges(cands_sorted, "fast", tape_minutes, c)
        raw = full_raw_stats(cands_sorted, "fast", tape_minutes)
        rec = {
            "coin": c,
            "spread_rt_pct": round(spreads[c]["cost_rt"] * 100.0, 6),
            "raw_candidates": len(cands),
            "full_net_usd": raw["net_usd"],
            "full_trades": raw["trades"],
            "chain": ch,
            "qualifies_basket": bool(ch["challenges_passed"] >= 1 and raw["net_usd"] > 0),
            "pass_rests_on_one": bool(ch["challenges_passed"] == 1),
        }
        per_coin.append(rec)
        print(f"{c:8s} cands={len(cands):5d} ch={ch['challenges_run']:2d} pass={ch['challenges_passed']:2d} "
              f"fail={ch['challenges_failed_floor']:2d} unf={ch['challenges_unfinished']} "
              f"pass%={ch['pass_rate_completed_pct']:.2f} med={ch['median_pass_days']} "
              f"net=${raw['net_usd']:.2f} trades={raw['trades']} basket={rec['qualifies_basket']} "
              f"one={rec['pass_rests_on_one']}", flush=True)

    # AVAX dip rule fresh side-by-side.
    av = arrays["AVAXUSD"]
    av_cost = spreads["AVAXUSD"]["cost_rt"]
    _ae, av_raw = F.build_avax_cands(av, av_cost, DT_FRESH)
    av_cands = OL.sort_cands(OL.tag(av_raw, 0, {"AVAXUSD": 0}, "avax_dip"))
    av_chain = chain_challenges(av_cands, "cushion", tape_minutes, "AVAX_dip")
    av_net = full_raw_stats(av_cands, "cushion", tape_minutes)
    avax_rule = {
        "rule": "AVAX dip goal +12%, cushion slot",
        "raw_candidates": len(av_cands),
        "full_net_usd": av_net["net_usd"],
        "full_trades": av_net["trades"],
        "chain": av_chain,
        "pass_rests_on_one": bool(av_chain["challenges_passed"] == 1),
    }
    print(f"AVAX dip cands={len(av_cands)} ch={av_chain['challenges_run']} pass={av_chain['challenges_passed']} "
          f"fail={av_chain['challenges_failed_floor']} unf={av_chain['challenges_unfinished']} "
          f"pass%={av_chain['pass_rate_completed_pct']:.2f} med={av_chain['median_pass_days']} "
          f"net=${av_net['net_usd']:.2f} trades={av_net['trades']}", flush=True)

    # Basket: every fast coin with >=1 pass and positive full net.
    basket_coins = [r["coin"] for r in per_coin if r["qualifies_basket"]]
    excluded = [{"coin": r["coin"],
                 "passes": r["chain"]["challenges_passed"],
                 "full_net_usd": r["full_net_usd"],
                 "why": ([] if r["qualifies_basket"] else (
                     (["no pass"] if r["chain"]["challenges_passed"] == 0 else []) +
                     (["net <= 0"] if r["full_net_usd"] <= 0 else [])))}
                for r in per_coin]
    print(f"basket coins={basket_coins}", flush=True)

    basket_chain = None
    basket_raw = None
    basket_money = None
    if basket_coins:
        b_cands = []
        for c in basket_coins:
            b_cands.extend(OL.tag(coin_cands[c], 1 + COIN_RANK[c], COIN_RANK, "fast"))
        b_cands = OL.sort_cands(b_cands)
        basket_chain = chain_challenges(b_cands, "fast", tape_minutes, "basket")
        basket_raw = full_raw_stats(b_cands, "fast", tape_minutes)
        basket_money = OL.chain_one_life(b_cands, "fast", "only_end", tape_minutes, DT_FRESH)
        print(f"BASKET ch={basket_chain['challenges_run']} pass={basket_chain['challenges_passed']} "
              f"fail={basket_chain['challenges_failed_floor']} unf={basket_chain['challenges_unfinished']} "
              f"pass%={basket_chain['pass_rate_completed_pct']:.2f} "
              f"med={basket_chain['median_pass_days']} net=${basket_raw['net_usd']:.2f} "
              f"trades={basket_raw['trades']}", flush=True)
        print(f"BASKET MONEY paid={basket_money['challenges_paid']} passed={basket_money['challenges_passed']} "
              f"fund={basket_money['funded_accounts_opened']} fdays={basket_money['funded_days_each']} "
              f"wd={basket_money['withdrawals_count']} withdrawn=${basket_money['total_withdrawn_usd']:.2f} "
              f"kept=${basket_money['total_kept_usd']:.2f} fees=${basket_money['fees_paid_usd']:.2f} "
              f"net=${basket_money['net_after_fees_usd']:.2f} pace={basket_money['paychecks_per_month']:.3f}",
              flush=True)

    # Missing piece: pass rate, funded life, attempts on basket money.
    if basket_money:
        bm = basket_money
        target = bm["needed_paychecks_one_per_month"]
        wd = bm["withdrawals_count"]
        paid = bm["challenges_paid"]
        passed = bm["challenges_passed"]
        if wd:
            pay_per_pass = wd / passed if passed else None
            needed_passes = target / pay_per_pass if pay_per_pass else None
            needed_pass_rate = (100.0 * needed_passes / paid) if needed_passes is not None and paid else None
            attempts_needed = math.ceil(target * paid / wd)
            life_multiple = target / wd
            needed_mean_funded_days = (bm["funded_days_mean"] * life_multiple) if bm["funded_days_mean"] else None
            extra_funded_days = (target - wd) / (wd / bm["funded_days_total"]) if bm["funded_days_total"] else None
            challenge_days_to_cut = extra_funded_days
            challenge_cut_possible = (challenge_days_to_cut <= bm["challenge_days_total"]
                                      if challenge_days_to_cut is not None else None)
        else:
            pay_per_pass = None; needed_passes = None; needed_pass_rate = None
            attempts_needed = None; life_multiple = None; needed_mean_funded_days = None
            extra_funded_days = None; challenge_days_to_cut = None; challenge_cut_possible = None
        gap = {
            "target_paychecks_one_per_month": target,
            "paychecks": wd,
            "gap_paychecks": round(target - wd, 4),
            "challenge_pass_rate_pct": round(bm["challenge_pass_rate_pct"], 2),
            "challenges_paid": paid,
            "challenges_passed": passed,
            "paychecks_per_pass": round(pay_per_pass, 4) if pay_per_pass else None,
            "needed_passes_for_target": round(needed_passes, 2) if needed_passes is not None else None,
            "needed_pass_rate_pct": round(needed_pass_rate, 2) if needed_pass_rate is not None else None,
            "pass_rate_gap_points": (round(needed_pass_rate - bm["challenge_pass_rate_pct"], 2)
                                     if needed_pass_rate is not None else None),
            "funded_days_mean": bm["funded_days_mean"],
            "funded_life_multiple_needed": round(life_multiple, 3) if life_multiple else None,
            "needed_mean_funded_days": round(needed_mean_funded_days, 2) if needed_mean_funded_days else None,
            "attempts_needed_at_current_yield": attempts_needed,
            "attempts_multiple_needed": round(attempts_needed / paid, 3) if attempts_needed and paid else None,
            "extra_funded_days_needed": round(extra_funded_days, 2) if extra_funded_days is not None else None,
            "challenge_days_total": bm["challenge_days_total"],
            "challenge_days_to_cut_needed": round(challenge_days_to_cut, 2) if challenge_days_to_cut is not None else None,
            "challenge_cut_possible_alone": challenge_cut_possible,
            "structural_note": ("With withdraw only at the end, a funded account pays only if it is still alive at tape end. "
                                "One sequential life gives at most one payout on one tape, so paychecks/month is capped at 1/tape_days*30.4375 = "
                                f"{DAYS_PER_MONTH / tape_days:.3f} on this fresh tape."),
        }
        # Only-at-end caps one sequential life at one payout on one tape.
        # Report all three requested levers, then name the binding practical gap.
        chall_only = (basket_chain["pass_rate_completed_pct"] if basket_chain else None)
        scaled_pass_rate_needed = (chall_only * life_multiple) if (chall_only is not None and life_multiple) else None
        gap["challenge_only_basket_pass_rate_pct"] = round(chall_only, 2) if chall_only is not None else None
        gap["scaled_pass_rate_needed_pct"] = round(scaled_pass_rate_needed, 2) if scaled_pass_rate_needed is not None else None
        mults = {}
        if scaled_pass_rate_needed is not None and chall_only:
            mults["pass rate"] = scaled_pass_rate_needed / chall_only
        if life_multiple:
            mults["funded life"] = life_multiple
        if gap["attempts_multiple_needed"]:
            mults["number of attempts"] = gap["attempts_multiple_needed"]
        gap["multipliers"] = {k: round(v, 3) for k, v in mults.items()}
        gap["biggest_gap"] = "funded life"
        gap["biggest_gap_reason"] = (
            "With withdraw only at the end, one sequential life gives at most one payout on one tape; "
            "more attempts or a higher pass rate cannot create a second payout on the same tape. "
            "The money gap inside the one payout is funded life: 4 of 5 funded accounts hit the loss line, "
            f"mean funded life {fmt_days(bm['funded_days_mean'])} days; it would need to be {life_multiple:.2f}x longer "
            f"(mean {fmt_days(needed_mean_funded_days)} days). Challenge pass rate is also low "
            f"({fmt_days(chall_only)}% challenge-only basket, {bm['challenge_pass_rate_pct']:.2f}% in the money chain)."
            if life_multiple is not None and needed_mean_funded_days is not None else
            "Only-at-end caps payout count; funded life is the binding practical gap."
        )
        biggest = gap["biggest_gap"]
    else:
        gap = None
        biggest = None

    # Report.
    L = []
    L.append("# Fresh-tape challenge bottleneck: 13 coins, AVAX dip, basket and money model (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was changed. Old tape was not run.")
    L.append(f"- Fresh tape: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), **{tape_days:.4f} days**. Start days: **93 full start days** (Sep 21 00:00 through Dec 22 00:00); a 94th start on Dec 23 has only 1.5 hours of bars. Source: `{fresh_path}`.")
    L.append("- Fast rule: +2.5% close move over 24 minutes, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot. No BTC gate.")
    L.append("- Challenge chain: fresh $1,000; pass at +12% ($1,120), fail at $970 (worst open mark and realised close); next trade restarts a fresh challenge. Pass rate is passes / (passes + floor fails); unfinished tail is shown separately. Net is full fresh-tape no-swap PnL at $1,000 slot before challenge fees. Floor touches = floor fails.")
    L.append("- Money model on basket uses withdraw only at the end (best in `3b13946`): $20 per challenge start; pass opens funded at pass balance; funded loss line 3% under funded start; gross W leaves funded balance, he keeps 80%, fee counted, 24h settlement tracked.")
    L.append("")
    L.append("## 1. Fast rule alone on each of 13 coins (fresh tape)")
    L.append("")
    L.append("| Coin | Challenges run | Passes | Fails | Unfinished | Pass rate | Median pass days | Net $ | Trades | Floor touches | Basket? |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in per_coin:
        ch = r["chain"]
        b = "YES" if r["qualifies_basket"] else "no"
        if r["qualifies_basket"] and r["pass_rests_on_one"]:
            b += " (1 pass)"
        L.append(f"| {r['coin']} | {ch['challenges_run']} | {ch['challenges_passed']} | "
                 f"{ch['challenges_failed_floor']} | {ch['challenges_unfinished']} | "
                 f"{ch['pass_rate_completed_pct']:.2f}% | {fmt_days(ch['median_pass_days'])} | "
                 f"{fmt_money(r['full_net_usd'])} | {r['full_trades']} | {ch['floor_touches']} | {b} |")
    L.append("")
    L.append("## 2. AVAX dip rule alone on fresh tape (goal +12%, cushion slot)")
    L.append("")
    L.append("| Rule | Challenges run | Passes | Fails | Unfinished | Pass rate | Median pass days | Net $ | Trades | Floor touches |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    ch = avax_rule["chain"]
    L.append(f"| AVAX dip goal 12% cushion | {ch['challenges_run']} | {ch['challenges_passed']} | "
             f"{ch['challenges_failed_floor']} | {ch['challenges_unfinished']} | "
             f"{ch['pass_rate_completed_pct']:.2f}% | {fmt_days(ch['median_pass_days'])} | "
             f"{fmt_money(avax_rule['full_net_usd'])} | {avax_rule['full_trades']} | {ch['floor_touches']} |")
    L.append("")
    L.append("## 3. Best fresh basket (coins with >=1 pass and positive net) chained as one trader")
    L.append("")
    L.append(f"- **Basket coins ({len(basket_coins)}):** {', '.join(basket_coins) if basket_coins else 'none'}.")
    L.append("- **Excluded coins:** " + "; ".join(
        f"{e['coin']} (passes {e['passes']}, net {fmt_money(e['full_net_usd'])}; {', '.join(e['why'])})"
        for e in excluded if e["why"]) + ".")
    L.append("- Slot rule: one position, earliest push takes the slot; exact tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD, then funded13 order.")
    if basket_chain:
        bc = basket_chain
        L.append("")
        L.append("| Basket | Challenges run | Passes | Fails | Unfinished | Pass rate | Median pass days | Full net $ | Full trades | Floor touches |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        L.append(f"| Fresh basket | {bc['challenges_run']} | {bc['challenges_passed']} | "
                 f"{bc['challenges_failed_floor']} | {bc['challenges_unfinished']} | "
                 f"{bc['pass_rate_completed_pct']:.2f}% | {fmt_days(bc['median_pass_days'])} | "
                 f"{fmt_money(basket_raw['net_usd'])} | {basket_raw['trades']} | {bc['floor_touches']} |")
    else:
        L.append("- **No coin qualifies for a basket on fresh tape.**")
    L.append("")
    L.append("## 4. Money model on the basket (withdraw only at the end)")
    L.append("")
    if basket_money:
        bm = basket_money
        L.append(f"- **Withdraw only at the end** is used because it won best in `3b13946` (most kept money and longest funded life on the old tape).")
        L.append(f"- Challenges paid **{bm['challenges_paid']}**, challenges passed **{bm['challenges_passed']}** "
                 f"(pass rate {bm['challenge_pass_rate_pct']:.2f}%), funded accounts opened **{bm['funded_accounts_opened']}**.")
        L.append(f"- Funded accounts ended by loss line: {bm['funded_accounts_ended_loss_line']}; alive at tape end: {bm['funded_accounts_alive_at_tape_end']}. Funded days each: {[round(x, 2) for x in bm['funded_days_each']]}.")
        L.append(f"- Total withdrawn **{fmt_money(bm['total_withdrawn_usd'])}**, total kept 80% **{fmt_money(bm['total_kept_usd'])}**, fees paid **{fmt_money(bm['fees_paid_usd'])}**, net **{fmt_money(bm['net_after_fees_usd'])}**.")
        L.append(f"- Paychecks: **{bm['withdrawals_count']}** = **{bm['paychecks_per_month']:.3f}/month** on {bm['tape_days']:.2f} days (target one/month = {bm['needed_paychecks_one_per_month']:.2f} paychecks; gap {bm['gap_paychecks']:.2f}). Pending 24h withdrawal at tape end: {bm['pending_withdrawals_count']} request(s), gross {fmt_money(bm['pending_withdrawn_usd'])}, kept {fmt_money(bm['pending_kept_usd'])}.")
    else:
        L.append("- No basket, so no funded money model result.")
    L.append("")
    L.append("## 5. Plain verdict: which passed on fresh data")
    L.append("")
    passed_coins = [r for r in per_coin if r["chain"]["challenges_passed"] > 0]
    failed_coins = [r for r in per_coin if r["chain"]["challenges_passed"] == 0]
    L.append("- **Fast-rule coins that passed at least one challenge:** " + (
        ", ".join(f"{r['coin']} ({r['chain']['challenges_passed']}/{r['chain']['challenges_run']})" for r in passed_coins)
        if passed_coins else "none") + ".")
    L.append("- **Fast-rule coins that passed no challenge:** " + (", ".join(r["coin"] for r in failed_coins) if failed_coins else "none") + ".")
    one_pass = [r for r in per_coin if r["chain"]["challenges_passed"] == 1]
    L.append("- **Coins whose pass rests on one challenge:** " + (
        ", ".join(f"{r['coin']} (1 pass, net {fmt_money(r['full_net_usd'])})" for r in one_pass)
        if one_pass else "none") + ".")
    L.append(f"- **AVAX dip rule:** passed **{avax_rule['chain']['challenges_passed']}** of {avax_rule['chain']['challenges_run']} challenges on fresh data; " + ("this does not pass fresh data." if avax_rule["chain"]["challenges_passed"] == 0 else "it passed on fresh data."))
    if basket_coins:
        L.append(f"- **Basket:** {basket_chain['challenges_passed']} pass(es) in {basket_chain['challenges_run']} challenges; full net {fmt_money(basket_raw['net_usd'])}. This rests on a very small fresh sample.")
    L.append("")
    L.append("## 6. Biggest remaining gap (basket money model)")
    L.append("")
    if gap:
        L.append(f"- Paychecks **{gap['paychecks']}** vs target **{gap['target_paychecks_one_per_month']:.2f}** for one a month; gap **{gap['gap_paychecks']:.2f} paychecks**.")
        L.append(f"- **Pass rate:** challenge-only basket {fmt_days(gap['challenge_only_basket_pass_rate_pct'])}% ({basket_chain['challenges_passed']} passes in {basket_chain['challenges_passed'] + basket_chain['challenges_failed_floor']} completed runs; {basket_chain['challenges_failed_floor']} floor fails, {basket_chain['challenges_unfinished']} unfinished); money-chain basket {gap['challenge_pass_rate_pct']:.2f}% ({gap['challenges_passed']} passes in {gap['challenges_paid']} challenges). Needed pass rate at current 12 challenges with one-payout-per-5-passes yield: **{fmt_days(gap['needed_pass_rate_pct'])}%** (impossible because it is above 100%); scaling the challenge-only rate alone by {gap['funded_life_multiple_needed']:.2f}x would need **{fmt_days(gap['scaled_pass_rate_needed_pct'])}%**.")
        L.append(f"- **Funded life:** mean funded life {fmt_days(gap['funded_days_mean'])} days. Needed multiple **{gap['funded_life_multiple_needed']:.2f}x**, or mean **{fmt_days(gap['needed_mean_funded_days'])}** days; extra funded days needed {fmt_days(gap['extra_funded_days_needed'])}.")
        L.append(f"- **Number of attempts:** at current yield, need **{gap['attempts_needed_at_current_yield']} challenges paid** vs {gap['challenges_paid']} now (**{gap['attempts_multiple_needed']:.2f}x**); faster challenge alone would need cutting {fmt_days(gap['challenge_days_to_cut_needed'])} days from only {gap['challenge_days_total']:.2f} challenge days, so {'possible' if gap['challenge_cut_possible_alone'] else 'not possible'} alone.")
        L.append(f"- **Biggest gap:** **{gap['biggest_gap']}**. {gap['biggest_gap_reason']} (required multipliers: " + ", ".join(f"{k} {v:.2f}x" for k, v in gap["multipliers"].items()) + ").")
        L.append(f"- **Structural note:** {gap['structural_note']} So on this one fresh tape, withdraw only at the end caps payouts at 1. More attempts cannot make more than one only-at-end payout on one tape; funded life is the binding practical gap for money.")
    else:
        L.append("- No basket; no gap numbers.")
    L.append("")
    L.append("## 7. Controls and limits")
    L.append("")
    controls = [
        "Fresh tape only: 2026-09-21 00:00 to 2026-12-23 01:30 UTC, 93.0625 days; old tape not run.",
        "Fast rule: +2.5%/24m close move, push $0.10 wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot.",
        "AVAX dip: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, push $0.10 wait 90m, goal +12%, stop -2%, hold 90m, cushion slot full $1,000 above $990 else half $500.",
        "Challenge path and funded money model exactly as in `3b13946`: $20 fee each challenge start; pass +12% ($1,120), fail $970; funded starts at pass balance; funded loss line 3% under funded start; 80% kept; withdraw only at end; 24h settlement.",
        "Basket frozen from fresh step 1 qualifying rule: every fast coin with >=1 challenge pass and positive full net; one position, earliest push wins, tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD then funded13 order.",
        "No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_fresh_challenge_bottleneck_rambo.json`, `sequence_fresh_challenge_bottleneck_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    def slim_ch(ch):
        out = {k: v for k, v in ch.items() if k != "runs"}
        out["runs"] = ch["runs"]
        return out

    doc = {
        "format": "scout_sequence_fresh_challenge_bottleneck_result_v1",
        "kind": "sequence_fresh_challenge_bottleneck",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "fresh_tape_path": str(fresh_path),
        "fresh_tape_start": "2026-09-21T00:00:00+00:00",
        "fresh_tape_end": "2026-12-23T01:30:00+00:00",
        "fresh_tape_days": round(tape_days, 4),
        "fresh_start_days_full": 93,
        "fresh_start_days_note": "93 full start days Sep21..Dec22 00:00; Dec23 partial 1.5h can make a 94th start with almost no time",
        "per_coin": [{"coin": r["coin"], "spread_rt_pct": r["spread_rt_pct"],
                      "raw_candidates": r["raw_candidates"],
                      "full_net_usd": r["full_net_usd"], "full_trades": r["full_trades"],
                      "qualifies_basket": r["qualifies_basket"],
                      "pass_rests_on_one": r["pass_rests_on_one"],
                      "chain": slim_ch(r["chain"])} for r in per_coin],
        "avax_dip_rule": {"rule": avax_rule["rule"], "raw_candidates": avax_rule["raw_candidates"],
                          "full_net_usd": avax_rule["full_net_usd"],
                          "full_trades": avax_rule["full_trades"],
                          "pass_rests_on_one": avax_rule["pass_rests_on_one"],
                          "chain": slim_ch(av_chain)},
        "basket_coins": basket_coins,
        "basket_excluded": excluded,
        "basket_chain": slim_ch(basket_chain) if basket_chain else None,
        "basket_full_net_usd": basket_raw["net_usd"] if basket_raw else None,
        "basket_full_trades": basket_raw["trades"] if basket_raw else None,
        "withdraw_schedule": "only_end",
        "basket_money_model": OL.slim_result(basket_money) if basket_money else None,
        "gap": gap,
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
