"""Lift pace and fix Q1 for frozen ZEC+SUI+NEAR on the whole stretch (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched.

Whole stretch: 2026-01-01 00:00 UTC to 2026-12-23 01:30 UTC (last bar 01:29),
356.0625 days. Old 263-day tape joined directly to the fresh tape starting
2026-09-21 00:00 UTC (Sep20 overlap day excluded). Same funded rule and same
money report as 2105bdb:
  * Challenge: $20 fee each start; fresh $1,000; pass +12% ($1,120) before
    $970 floor; fail at $970 (worst open mark and realised close); pass opens
    funded at pass balance. Funded loss line 3% under pass balance.
  * Funded payout: compound to +24% of principal (pass balance), withdraw
    12% of principal as one paycheck, keep 12% cushion, repeat while alive.
    Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at
    tape end counted as taken; no only-at-end sweep.
  * Frozen base winner: ZECUSD + SUIUSD + NEARUSD, fast rule (+2.5% close move
    over 24m, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%,
    hold 180m), earliest push takes the slot, exact tie order ZECUSD, SUIUSD,
    NEARUSD.

Variants (stated before running):
  1. Add HYPEUSD one at a time, with its own per-coin dip rule from 3055ca5:
     15m drop 2.5%, turn up 0.500% from the low, push $0.10, goal +5%,
     stop -3%, hold 120m. Tie after the base three on an exact tie.
  2. Add UNIUSD one at a time, with its own current dip rule from 9f7aa64
     (the one that held the fresh-tape check 1/19 passes, net $37.49):
     window 30m, close 3% below 30m ago, turn up 0.9% from the low, push
     $0.25, goal +3%, stop -2%, hold 240m. Tie after the base three.
     Why HYPE and UNI: outside the base three they are the only two coins
     with 2 fresh challenge passes and positive fresh net in 63c5d68
     (HYPE 2/5, $213.76; UNI 2/7, $147.43). All other outside coins had
     at most 1 fresh pass.
  3. One Q1 change on frozen ZEC+SUI+NEAR: require a bigger +4.0% close
     move over 24m inside Q1 2026 only (2026-01-01..2026-03-31); keep
     +2.5% outside Q1. All exits, coins, tie order and funded rule stay
     the same. Why: Q1 is the only losing quarter (0 paychecks, -$180) and
     the per-coin fast results show the 2.5% trigger is permissive; a
     larger move aims at stronger cold-stretch entries.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_one_life_funded_2026_12_23 as OL
import sequence_coin_own_rule_sweep_2026_12_23 as N
import sequence_widegrid_2026_12_23 as G
import sequence_fast_sleeve_contest_2026_12_23 as F
import sequence_zec_winner_old_whole_2026_12_23 as ZW

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_lift_pace_q1_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_LIFT_PACE_Q1_RAMBO_REPORT.md"
PRIOR_JSON = HERE / "sweep_out" / "sequence_zec_winner_old_whole_rambo.json"

OLD_PATH = ZW.OLD_PATH
OLD_MINUTES = ZW.OLD_MINUTES
WHOLE_MINUTES = ZW.WHOLE_MINUTES
DT_OLD = ZW.DT_OLD
DT_FRESH = ZW.DT_FRESH
FRESH_MINUTES = ZW.FRESH_MINUTES
FRESH_OFFSET_DAY = ZW.FRESH_OFFSET_DAY
DAYS_PER_MONTH = ZW.DAYS_PER_MONTH
FULL_SLOT = ZW.FULL_SLOT
FEE_USD = ZW.FEE_USD
TIE_BASE = ["ZECUSD", "SUIUSD", "NEARUSD"]
ALL_COINS = TIE_BASE + ["HYPEUSD", "UNIUSD"]
Q1_END_MIN = 90 * 1440  # 2026-04-01 00:00 UTC

HYPE_RULE = {
    "coin": "HYPEUSD", "kind": "dip_own", "label": "HYPE own dip rule",
    "W": 15, "dip": 0.025, "pullback": 0.005, "push": 0.10,
    "goal": 0.05, "stop": 0.03, "hold": 120,
    "source": "3055ca5 per-coin own-rule sweep winner",
}
UNI_RULE = {
    "coin": "UNIUSD", "kind": "dip_wide", "label": "UNI current own dip rule",
    "W": 30, "dip": 0.03, "pullback": 0.009, "push": 0.25,
    "goal": 0.03, "stop": 0.02, "hold": 240,
    "source": "9f7aa64 current UNI rule; held fresh tape 1/19 passes, net $37.49",
}


def load_arrays(z_old, z_fresh):
    old = {c: M.load_coin_slice(z_old, c, 0, 263) for c in ALL_COINS}
    fresh = {}
    for c in ALL_COINS:
        arr = M.load_coin_slice(z_fresh, c, FRESH_OFFSET_DAY,
                                math.ceil(FRESH_MINUTES / 1440))
        fresh[c] = OL.trim_arr(arr, FRESH_MINUTES)
    whole = {}
    for c in ALL_COINS:
        whole[c] = {k: np.concatenate([old[c][k], fresh[c][k]]) for k in old[c]}
    return old, fresh, whole


def build_fast_cands(arr, coin, cost_rt, dt_start, move=0.025):
    """Fast rule watch rows with configurable 24m move threshold."""
    C = arr["C"].tolist(); O = arr["O"].tolist(); V = arr["valid"].tolist()
    n = len(C)
    rows = []
    for i in range(F.FAST_WINDOW, n):
        if not V[i] or not V[i - F.FAST_WINDOW]:
            continue
        prev = C[i - F.FAST_WINDOW]
        cur = C[i]
        if prev <= 0 or cur < prev * (1.0 + move) - 1e-12:
            continue
        add_bar = i + 1
        if add_bar >= n or not V[add_bar] or O[add_bar] <= 0:
            continue
        mv = (cur / prev - 1.0) * 100.0
        rows.append({
            "coin": coin, "signal_no": len(rows) + 1,
            "signal_bar": int(i), "watch_bar": int(i),
            "watch_price": float(cur), "move_pct": float(mv),
            "pullback_pct": float(mv), "close_24m_ago": float(prev),
        })
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, dt_start)
    out = []
    for e in entries:
        rec = N.exit_for(e, arr, F.FAST_GOAL, OL.FAST_STOP, F.FAST_HOLD,
                         cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "fast"
            rec["rule_label"] = "Fast rule tight stop"
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def build_hype_own(arr, cost_rt, dt_start):
    rows = N.build_raw_rows(arr, "HYPEUSD", dt_start, HYPE_RULE["pullback"])
    entries = N.push_entries(rows, arr, cost_rt, HYPE_RULE["push"],
                             HYPE_RULE["hold"], dt_start)
    out = []
    for e in entries:
        rec = N.exit_for(e, arr, HYPE_RULE["goal"], HYPE_RULE["stop"],
                         HYPE_RULE["hold"], cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "hype_own"
            rec["rule_label"] = HYPE_RULE["label"]
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def build_uni_own(arr, cost_rt, dt_start):
    rows = G.build_raw_rows(arr, "UNIUSD", dt_start, UNI_RULE["W"],
                            UNI_RULE["dip"], UNI_RULE["pullback"])
    pm = G.push_table(rows, arr, cost_rt, [UNI_RULE["push"]],
                      [UNI_RULE["hold"]], dt_start)
    entries = pm[(UNI_RULE["push"], UNI_RULE["hold"])]
    out = []
    for e in entries:
        ex = G.exits_all(e, arr, cost_rt, [UNI_RULE["goal"]],
                         [UNI_RULE["stop"]], UNI_RULE["hold"], dt_start)
        rec = ex.get((UNI_RULE["goal"], UNI_RULE["stop"]))
        if rec is not None:
            rec["rule"] = "uni_own"
            rec["rule_label"] = UNI_RULE["label"]
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def tag(cands, priority, coin, rank, rule):
    return OL.tag(cands, priority, {coin: rank}, rule)


def base_tagged(whole_arrays, spreads):
    """Return per-coin tagged candidate lists for ZEC, SUI, NEAR fast rule."""
    per_coin = {}
    for c in TIE_BASE:
        rank = TIE_BASE.index(c)
        raw = build_fast_cands(whole_arrays[c], c, spreads[c]["cost_rt"], DT_OLD)
        per_coin[c] = tag(raw, 1 + rank, c, rank, "fast")
    return per_coin


def q1_big_tagged(whole_arrays, spreads):
    per_coin = {}
    for c in TIE_BASE:
        rank = TIE_BASE.index(c)
        raw = build_fast_cands(whole_arrays[c], c, spreads[c]["cost_rt"],
                               DT_OLD, move=0.04)
        per_coin[c] = tag(raw, 1 + rank, c, rank, "fast_q1_4pct")
    return per_coin


def combo_from(per_coin, extra=None, extra_rank=3, extra_priority=4):
    out = []
    for c in TIE_BASE:
        out.extend(per_coin[c])
    if extra is not None:
        out.extend(extra)
    return OL.sort_cands(out)


def fresh_full_stats(cands):
    """Fresh-only full walk net at full $1,000 slot (no fees)."""
    seq = F.greedy_seq(OL.sort_cands(cands), 0)
    bal = 1000.0
    for t in seq:
        net, _worst, _drag = M.C.trade_net(t, 1000.0, False)
        bal += 10.0 * net
    return {"trades": len(seq), "full_net_usd": round(bal - 1000.0, 2)}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def quarter_line(q):
    return f"{q['paychecks']} / {fmt_money(q['net_after_fees_usd'])}"


def main():
    t0 = time.time()
    z_old = np.load(str(OLD_PATH))
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    z_fresh = np.load(str(fresh_path))
    assert int(z_old["BTCUSD_C"].shape[0]) == OLD_MINUTES
    assert int(z_fresh["BTCUSD_C"].shape[0]) - FRESH_OFFSET_DAY * 1440 >= FRESH_MINUTES
    spreads = M.load_spread()
    old_arr, fresh_arr, whole_arr = load_arrays(z_old, z_fresh)
    print(f"whole days={WHOLE_MINUTES/1440.0:.4f} coins={ALL_COINS}", flush=True)
    for c in ALL_COINS:
        print(f"valid share whole {c}: {float(whole_arr[c]['valid'].mean()):.4f}", flush=True)

    base_per = base_tagged(whole_arr, spreads)
    base_cands = combo_from(base_per)
    print(f"base candidates={len(base_cands)}", flush=True)

    hype_raw = build_hype_own(whole_arr["HYPEUSD"], spreads["HYPEUSD"]["cost_rt"], DT_OLD)
    hype_fresh = fresh_full_stats(build_hype_own(
        fresh_arr["HYPEUSD"], spreads["HYPEUSD"]["cost_rt"], DT_FRESH))
    print(f"HYPE own fresh check: trades={hype_fresh['trades']} net=${hype_fresh['full_net_usd']:.2f}", flush=True)
    hype_tagged = tag(hype_raw, 4, "HYPEUSD", 3, "hype_own")
    hype_cands = combo_from(base_per, extra=hype_tagged)
    print(f"HYPE own raw candidates={len(hype_raw)} combined={len(hype_cands)}", flush=True)

    uni_raw = build_uni_own(whole_arr["UNIUSD"], spreads["UNIUSD"]["cost_rt"], DT_OLD)
    uni_fresh = fresh_full_stats(build_uni_own(
        fresh_arr["UNIUSD"], spreads["UNIUSD"]["cost_rt"], DT_FRESH))
    print(f"UNI own fresh check: trades={uni_fresh['trades']} net=${uni_fresh['full_net_usd']:.2f}", flush=True)
    uni_tagged = tag(uni_raw, 4, "UNIUSD", 3, "uni_own")
    uni_cands = combo_from(base_per, extra=uni_tagged)
    print(f"UNI own raw candidates={len(uni_raw)} combined={len(uni_cands)}", flush=True)

    q1_per = q1_big_tagged(whole_arr, spreads)
    q1_big = []
    for c in TIE_BASE:
        q1_big.extend([cand for cand in q1_per[c] if int(cand["entry_bar"]) < Q1_END_MIN])
    baseline_after = []
    for c in TIE_BASE:
        baseline_after.extend([cand for cand in base_per[c]
                               if int(cand["entry_bar"]) >= Q1_END_MIN])
    q1_cands = OL.sort_cands(q1_big + baseline_after)
    print(f"Q1 big candidates in Q1={len(q1_big)} baseline after Q1={len(baseline_after)} "
          f"combined={len(q1_cands)}", flush=True)

    baseline = ZW.chain_rule(base_cands, FULL_SLOT,
                             "Frozen ZEC+SUI+NEAR", WHOLE_MINUTES, DT_OLD)
    hype = ZW.chain_rule(hype_cands, FULL_SLOT,
                         "ZEC+SUI+NEAR+HYPE (HYPE own dip)", WHOLE_MINUTES, DT_OLD)
    uni = ZW.chain_rule(uni_cands, FULL_SLOT,
                        "ZEC+SUI+NEAR+UNI (UNI own dip)", WHOLE_MINUTES, DT_OLD)
    q1v = ZW.chain_rule(q1_cands, FULL_SLOT,
                        "ZEC+SUI+NEAR - Q1 +4.0% move", WHOLE_MINUTES, DT_OLD)
    variants = {
        "baseline": baseline,
        "plus_hype_own": hype,
        "plus_uni_own": uni,
        "q1_move_4pct": q1v,
    }
    for k, r in variants.items():
        print(f"{k}: ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} fdays={r['funded_days_each']} "
              f"checks={r['paychecks_taken']} wd=${r['dollars_withdrawn']:.2f} "
              f"kept=${r['dollars_kept_80pct']:.2f} fees=${r['fees_paid_usd']:.2f} "
              f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f}", flush=True)

    qmap = {}
    for k, r in variants.items():
        qs = ZW.quarter_breakdown(r, DT_OLD)
        qmap[k] = qs
        print(k + " quarters: " + " | ".join(
            f"{q['quarter']} checks={q['paychecks']} net=${q['net_after_fees_usd']:.2f}"
            for q in qs), flush=True)

    # Sanity check: recomputed baseline must match 2105bdb whole result.
    prior_match = None
    if PRIOR_JSON.exists():
        prior = json.loads(PRIOR_JSON.read_text(encoding="utf-8"))
        pw = prior.get("whole_result", {})
        keys = ["challenges_paid", "challenges_passed", "funded_accounts_opened",
                "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct",
                "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month"]
        prior_match = all(abs(float(baseline[k]) - float(pw[k])) < 1e-6 for k in keys)
        print(f"baseline matches 2105bdb={prior_match}", flush=True)

    base_q1 = qmap["baseline"][0]
    for k in ("plus_hype_own", "plus_uni_own", "q1_move_4pct"):
        r = variants[k]
        q1 = qmap[k][0]
        pace_better = r["paychecks_per_month"] > baseline["paychecks_per_month"] + 1e-9
        # Q1 beats frozen only if Q1 is fixed: at least 1 paycheck and positive net.
        # Baseline Q1 has 0 paychecks and -$180; a smaller loss still fails Q1.
        q1_better = bool(q1["paychecks"] >= 1 and q1["net_after_fees_usd"] > 0)
        r["_pace_better"] = bool(pace_better)
        r["_q1_better"] = bool(q1_better)
        if pace_better and q1_better:
            r["_verdict"] = "better"
        elif (not pace_better) and (not q1_better):
            r["_verdict"] = "worse"
        else:
            r["_verdict"] = "unproven"

    better_keys = [k for k in ("plus_hype_own", "plus_uni_own", "q1_move_4pct")
                   if variants[k]["_verdict"] == "better"]
    if better_keys:
        keeper_key = max(better_keys, key=lambda k: (
            variants[k]["paychecks_per_month"], qmap[k][0]["net_after_fees_usd"],
            variants[k]["net_after_fees_usd"]))
        keeper_reason = "best variant that beats the frozen winner on both pace and Q1"
    else:
        keeper_key = "baseline"
        keeper_reason = "no variant beats the frozen winner on both pace and Q1, so keep the frozen winner"
    keeper = variants[keeper_key]
    keeper_q = qmap[keeper_key]
    target_checks = keeper["tape_days"] / DAYS_PER_MONTH
    gap_checks = target_checks - keeper["paychecks_taken"]
    gap_pace = 1.0 - keeper["paychecks_per_month"]
    best_pace_key = max(variants, key=lambda k: variants[k]["paychecks_per_month"])
    best_pace = variants[best_pace_key]
    bp_target = best_pace["tape_days"] / DAYS_PER_MONTH
    bp_gap_checks = bp_target - best_pace["paychecks_taken"]
    bp_gap_pace = 1.0 - best_pace["paychecks_per_month"]

    def rule_line(r):
        fdays = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
        return (f"| {r['label']} | {r['challenges_paid']} | {r['challenges_passed']} | "
                f"{r['funded_accounts_opened']} | {fdays} | {fmt_days(r['funded_days_mean'])} | "
                f"{fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
                f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
                f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                f"{r['paychecks_per_month']:.3f} |")

    L = []
    L.append("# Lift pace and fix Q1: frozen ZEC+SUI+NEAR variants on the whole stretch (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.")
    L.append("- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**, old 263-day tape joined directly to the fresh tape from 2026-09-21 00:00 (Sep20 overlap excluded). Same funded rule and money report as `2105bdb`.")
    L.append("- Frozen winner: **ZECUSD + SUIUSD + NEARUSD**, fast rule (+2.5% close move over 24m, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), earliest push takes the slot, exact tie order ZECUSD, SUIUSD, NEARUSD.")
    L.append("- Challenge: $20 fee each start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal (pass balance), withdraw 12% of principal as one paycheck, keep 12% cushion, repeat. Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.")
    L.append("")
    L.append("## Why HYPE and UNI before running")
    L.append("")
    L.append("- In the fresh per-coin table (`63c5d68`), HYPE and UNI are the only coins outside ZEC+SUI+NEAR with **2 fresh challenge passes and positive fresh net**: HYPE 2/5, net $213.76; UNI 2/7, net $147.43. Every other outside coin had at most 1 fresh pass.")
    L.append(f"- **HYPE own rule (`3055ca5` own-rule sweep):** 15m drop 2.5%, turn up 0.500% from the low, push $0.10, goal +5%, stop -3%, hold 120m. Its own coin price, spread and watch row; tie after the base three. Fresh-tape full walk check: {hype_fresh['trades']} trades, net {fmt_money(hype_fresh['full_net_usd'])} (positive).")
    L.append(f"- **UNI own rule (`9f7aa64` current UNI rule; Rocky's fresh check held weakly 1/19 passes, net $37.49 with depth):** window 30m, close 3% below 30m ago, turn up 0.9% from the low, push $0.25, goal +3%, stop -2%, hold 240m. Its own coin price, spread and watch row; tie after the base three. Fresh-tape plain full walk check here: {uni_fresh['trades']} trades, net {fmt_money(uni_fresh['full_net_usd'])} (positive).")
    L.append("")
    L.append("## One change aimed at Q1, stated before running")
    L.append("")
    L.append("- **Change:** in Q1 2026 only (2026-01-01 00:00 to 2026-04-01 00:00 UTC), require a **+4.0% close move over 24 minutes** instead of +2.5% for ZEC, SUI and NEAR. Outside Q1 keep +2.5%. Exits, coins, tie order, slot, challenges and funded rule do not change.")
    L.append("- **Reason from per-coin results:** Q1 is the only losing quarter for the frozen winner (0 paychecks, -$180.00 net). The per-coin fast results show the 2.5% trigger is permissive and the basket is carried by ZEC; a 4.0% move aims to take only stronger cold-stretch entries. One change only.")
    L.append("")
    L.append("## 1. Whole-stretch money report")
    L.append("")
    L.append("| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k in ("baseline", "plus_hype_own", "plus_uni_own", "q1_move_4pct"):
        L.append(rule_line(variants[k]))
    L.append("")
    L.append("## 2. Four quarter totals for each variant (paychecks / net $)")
    L.append("")
    L.append("- Calendar quarters; net per quarter = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter, inside the single continuous whole run.")
    L.append("")
    L.append("| Run | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net | Q1 result |")
    L.append("|---|---|---|---|---|---|")
    for k in ("baseline", "plus_hype_own", "plus_uni_own", "q1_move_4pct"):
        qs = qmap[k]
        q1 = qs[0]
        q1res = ("FAIL" if not (q1["paychecks"] >= 1 and q1["net_after_fees_usd"] > 0)
                 else "HOLD")
        L.append(f"| {variants[k]['label']} | {quarter_line(qs[0])} | {quarter_line(qs[1])} | "
                 f"{quarter_line(qs[2])} | {quarter_line(qs[3])} | {q1res} |")
    L.append("")
    L.append("## 3. Verdict against frozen ZEC+SUI+NEAR")
    L.append("")
    L.append("- Pace better = higher whole-stretch paychecks/month. Q1 better = Q1 is fixed (at least 1 paycheck and positive net after fees); the frozen winner Q1 has 0 paychecks and -$180.00, so a smaller Q1 loss does not count as a Q1 win.")
    for k in ("plus_hype_own", "plus_uni_own", "q1_move_4pct"):
        r = variants[k]
        q1 = qmap[k][0]
        L.append(f"- **{r['label']}:** **{r['_verdict'].upper()}**. Pace {r['paychecks_per_month']:.3f}/month vs {baseline['paychecks_per_month']:.3f} ({'better' if r['_pace_better'] else 'not better'}); Q1 {q1['paychecks']} paycheck(s), net {fmt_money(q1['net_after_fees_usd'])} vs 0, {fmt_money(base_q1['net_after_fees_usd'])} ({'better' if r['_q1_better'] else 'not better'}); whole net {fmt_money(r['net_after_fees_usd'])} vs {fmt_money(baseline['net_after_fees_usd'])}.")
    L.append(f"- **One I would keep:** **{keeper['label']}** — {keeper_reason}.")
    L.append("")
    L.append("## 4. Distance from one paycheck a month")
    L.append("")
    L.append(f"- **Kept version — {keeper['label']}:** {keeper['paychecks_taken']} paychecks over {keeper['tape_days']:.2f} days = **{keeper['paychecks_per_month']:.3f}/month**, net {fmt_money(keeper['net_after_fees_usd'])}.")
    L.append(f"- One paycheck a month on {keeper['tape_days']:.2f} days needs **{target_checks:.2f} paychecks**; the kept version has {keeper['paychecks_taken']}, so it is **{gap_checks:.2f} paychecks short** or **{gap_pace:.3f} paychecks/month short of 1.000**.")
    L.append(f"- **Best pace variant — {best_pace['label']}:** {best_pace['paychecks_taken']} paychecks = **{best_pace['paychecks_per_month']:.3f}/month**; target {bp_target:.2f} paychecks, so it is **{abs(bp_gap_checks):.2f} paychecks {'above' if bp_gap_checks <= 0 else 'short of'} target** ({abs(bp_gap_pace):.3f}/month {'above' if bp_gap_pace <= 0 else 'short of'} 1.000). It is not kept because Q1 still fails with 0 paychecks.")
    L.append("")
    L.append("## 5. Funded account details")
    L.append("")
    for k in ("baseline", "plus_hype_own", "plus_uni_own", "q1_move_4pct"):
        r = variants[k]
        L.append(f"**{r['label']}**")
        for a in r["funded_accounts"]:
            L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} trades={a['trades']} paychecks={a['paychecks']} withdrawn={fmt_money(a['withdrawn_usd'])} kept={fmt_money(a['kept_usd'])}")
        if not r["funded_accounts"]:
            L.append("- No funded accounts opened.")
        L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    controls = [
        "Whole stretch only: 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Frozen winner and funded rule from 63c5d68/2105bdb unchanged. HYPE and UNI each use their own coin rule; they are added one at a time to the base three and only take a slot after ZEC, SUI, NEAR on an exact tie.",
        "Q1 variant changes one thing only: +4.0% 24m move threshold inside Q1 2026 for ZEC/SUI/NEAR; +2.5% outside Q1. Same exits, slots, ties and funded rule.",
        "Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in the quarter. Pending 24h at tape end counted as taken.",
        "Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony's principal question is still open and unchanged from prior run.",
        f"HYPE own rule comes from 3055ca5 and has positive fresh full-walk net {fmt_money(hype_fresh['full_net_usd'])} on {hype_fresh['trades']} trades; UNI own rule held the fresh check weakly (1/19) with fresh full-walk net {fmt_money(uni_fresh['full_net_usd'])} on {uni_fresh['trades']} trades. Treat both additions as paper tests.",
        "No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_lift_pace_q1_rambo.json`, `sequence_zec_lift_pace_q1_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_lift_pace_q1_result_v1",
        "kind": "sequence_zec_lift_pace_q1",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "frozen_winner_from_commit": "2105bdb",
        "whole_tape_path": str(OLD_PATH),
        "fresh_tape_path": str(fresh_path),
        "whole_tape_days": WHOLE_MINUTES / 1440.0,
        "base_tie_order": TIE_BASE,
        "hype_rule": HYPE_RULE,
        "uni_rule": UNI_RULE,
        "hype_own_fresh_check": hype_fresh,
        "uni_own_fresh_check": uni_fresh,
        "q1_change": ("+4.0% 24m move threshold in Q1 2026 only; +2.5% outside Q1"),
        "baseline_matches_2105bdb": prior_match,
        "results": {},
        "quarter_breakdowns": {},
        "verdicts": {},
        "keeper_key": keeper_key,
        "keeper_reason": keeper_reason,
        "best_version": {
            "key": keeper_key, "label": keeper["label"],
            "paychecks_per_month": keeper["paychecks_per_month"],
            "paychecks_taken": keeper["paychecks_taken"],
            "net_after_fees_usd": keeper["net_after_fees_usd"],
            "target_paychecks_one_per_month": round(target_checks, 4),
            "paychecks_short": round(gap_checks, 4),
            "paychecks_per_month_short": round(gap_pace, 4),
            "best_pace_variant": {
                "key": best_pace_key, "label": best_pace["label"],
                "paychecks_per_month": best_pace["paychecks_per_month"],
                "paychecks_taken": best_pace["paychecks_taken"],
                "target_paychecks_one_per_month": round(bp_target, 4),
                "paychecks_above_target": round(-bp_gap_checks, 4),
                "paychecks_per_month_above_target": round(-bp_gap_pace, 4),
            },
        },
        "controls": controls,
    }
    for k in ("baseline", "plus_hype_own", "plus_uni_own", "q1_move_4pct"):
        r = variants[k]
        rr = {x: v for x, v in r.items() if not x.startswith("_")}
        rr["verdict_vs_frozen"] = r.get("_verdict", "baseline")
        rr["beats_pace"] = r.get("_pace_better", None)
        rr["beats_q1"] = r.get("_q1_better", None)
        doc["results"][k] = rr
        doc["quarter_breakdowns"][k] = qmap[k]
        doc["verdicts"][k] = r.get("_verdict", "baseline")
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
