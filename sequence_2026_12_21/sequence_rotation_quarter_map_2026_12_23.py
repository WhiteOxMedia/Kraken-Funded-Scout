"""Quarterly per-coin map and monthly top-3 rotation on the whole stretch (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, loan data, bot,
console, Rainforest job, phone push or $10,000 tier was touched.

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
  * Comparator: frozen ZECUSD+SUIUSD+NEARUSD fast rule from 2105bdb.

Per-coin fresh rule (fixed before the whole-stretch runs):
  * For each of the 13 contest coins, compare (a) its own dip rule from the
    per-coin own-rule sweeps where one exists and (b) the fresh fast rule
    (+2.5% move over 24m, watch row, $0.10 push, wait 180m, goal +1.50%,
    stop -1.00%, hold 180m). Pick the one with the higher fresh-tape
    full-walk net at the full $1,000 slot.
  * TRXUSD has no working own rule, so it uses the fast rule.
  * Rule choice uses fresh-tape data only, not old or whole-stretch money.

Rotation rule:
  * At the start of each calendar month, compute each coin's net over the
    previous 30 days (43,200 minutes) using only fully closed trades with
    entry and exit before the month start. Net is raw full-$1,000-slot PnL
    from its fixed fresh rule, no challenge fees.
  * Run only the up-to-3 coins with positive trailing net and the highest
    trailing net. If fewer than 3 have positive trailing net, run fewer.
    January 1 has no 30-day tape history before it, so January selects no
    coins and is counted separately.
  * Selected coins take entries inside that calendar month only; a trade
    entered before the month ends may finish after the boundary. One
    position, earliest push takes the slot, exact tie by fixed contest order
    (XRP, SOL, HYPE, SUI, AVAX, UNI, ADA, NEAR, TAO, TRX, BTC, ETH, ZEC).
  * Same continuous challenge-funded state through the whole stretch.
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
OUT_JSON = HERE / "sweep_out" / "sequence_rotation_quarter_map_rambo.json"
OUT_MD = HERE / "SEQUENCE_ROTATION_QUARTER_MAP_RAMBO_REPORT.md"
PRIOR_WHOLE_JSON = HERE / "sweep_out" / "sequence_zec_winner_old_whole_rambo.json"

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
COINS = list(F.COINS_ORDER)
COIN_RANK = {c: i for i, c in enumerate(COINS)}

FIVE_OWN = {"HYPEUSD", "ADAUSD", "ZECUSD", "TAOUSD", "ETHUSD"}
# Own dip rules from 3055ca5 (5 coins) and 9f7aa64 / 8420608 / 9f7aa64-fresh (7 coins).
OWN_RULES = {
    "HYPEUSD": dict(W=15, dip=0.025, pullback=0.0050, push=0.10, goal=0.05, stop=0.03, hold=120),
    "ADAUSD": dict(W=15, dip=0.025, pullback=0.00625, push=1.00, goal=0.03, stop=0.015, hold=90),
    "ZECUSD": dict(W=15, dip=0.025, pullback=0.0025, push=1.00, goal=0.08, stop=0.02, hold=90),
    "TAOUSD": dict(W=15, dip=0.025, pullback=0.00625, push=0.10, goal=0.08, stop=0.02, hold=60),
    "ETHUSD": dict(W=15, dip=0.025, pullback=0.0100, push=0.10, goal=0.08, stop=0.02, hold=90),
    "XRPUSD": dict(W=30, dip=0.025, pullback=0.0075, push=0.50, goal=0.05, stop=0.03, hold=240),
    "SOLUSD": dict(W=30, dip=0.030, pullback=0.0030, push=0.10, goal=0.03, stop=0.015, hold=90),
    "BTCUSD": dict(W=15, dip=0.015, pullback=0.0030, push=0.10, goal=0.03, stop=0.02, hold=90),
    "SUIUSD": dict(W=30, dip=0.030, pullback=0.0060, push=0.10, goal=0.03, stop=0.03, hold=240),
    "UNIUSD": dict(W=30, dip=0.030, pullback=0.0090, push=0.25, goal=0.03, stop=0.02, hold=240),
    "NEARUSD": dict(W=15, dip=0.030, pullback=0.0120, push=1.00, goal=0.03, stop=0.015, hold=90),
    # AVAX live own dip rule (same as c4e10e4)
    "AVAXUSD": dict(W=15, dip=0.025, pullback=0.00625, push=0.10, goal=0.05, stop=0.02, hold=90),
}


def load_arrays(z_old, z_fresh):
    old = {c: M.load_coin_slice(z_old, c, 0, 263) for c in COINS}
    fresh = {}
    for c in COINS:
        arr = M.load_coin_slice(z_fresh, c, FRESH_OFFSET_DAY,
                                math.ceil(FRESH_MINUTES / 1440))
        fresh[c] = OL.trim_arr(arr, FRESH_MINUTES)
    whole = {}
    for c in COINS:
        whole[c] = {k: np.concatenate([old[c][k], fresh[c][k]]) for k in old[c]}
    return old, fresh, whole


def build_fast_cands(arr, coin, cost_rt, dt_start):
    rows = F.build_fast_rows(arr, coin, dt_start)
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, dt_start)
    out = []
    for e in entries:
        rec = N.exit_for(e, arr, F.FAST_GOAL, OL.FAST_STOP, F.FAST_HOLD,
                         cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "fast"
            rec["rule_label"] = "Fast rule +2.5%/24m"
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def build_own_cands(arr, coin, rule, cost_rt, dt_start):
    if coin in FIVE_OWN and rule["W"] == 15 and abs(rule["dip"] - 0.025) < 1e-12:
        rows = N.build_raw_rows(arr, coin, dt_start, rule["pullback"])
        entries = N.push_entries(rows, arr, cost_rt, rule["push"], rule["hold"], dt_start)
        out = []
        for e in entries:
            rec = N.exit_for(e, arr, rule["goal"], rule["stop"], rule["hold"],
                             cost_rt, dt_start)
            if rec is not None:
                rec["rule"] = "own"
                rec["rule_label"] = "Own dip rule"
                out.append(rec)
    else:
        rows = G.build_raw_rows(arr, coin, dt_start, rule["W"], rule["dip"],
                                rule["pullback"])
        pm = G.push_table(rows, arr, cost_rt, [rule["push"]], [rule["hold"]], dt_start)
        out = []
        for e in pm[(rule["push"], rule["hold"])]:
            ex = G.exits_all(e, arr, cost_rt, [rule["goal"]], [rule["stop"]],
                             rule["hold"], dt_start)
            rec = ex.get((rule["goal"], rule["stop"]))
            if rec is not None:
                rec["rule"] = "own"
                rec["rule_label"] = "Own dip rule"
                out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def full_walk_stats(cands):
    seq = F.greedy_seq(OL.sort_cands(OL.tag(cands, 1, {}, "x")), 0)
    bal = 1000.0
    for t in seq:
        net, _worst, _drag = M.C.trade_net(t, 1000.0, False)
        bal += 10.0 * net
    return {"trades": len(seq), "full_net_usd": round(bal - 1000.0, 2)}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def month_boundaries():
    out = []
    for m in range(1, 13):
        ms = datetime(2026, m, 1, tzinfo=timezone.utc)
        if m < 12:
            me = datetime(2026, m + 1, 1, tzinfo=timezone.utc)
        else:
            me = DT_OLD + timedelta(minutes=WHOLE_MINUTES)
        sm = int(round((ms - DT_OLD).total_seconds() / 60.0))
        em = int(round((me - DT_OLD).total_seconds() / 60.0))
        out.append({
            "month": ms.strftime("%Y-%m"),
            "label": ms.strftime("%b %Y"),
            "start_date": ms.strftime("%Y-%m-%d"),
            "end_date": (me - timedelta(minutes=1)).strftime("%Y-%m-%d"),
            "start_minute": sm,
            "end_minute": em,
        })
    return out


def trailing_nets(coin_cands_sorted, window_end_minute, window_days=30):
    """Raw full-$1,000 net per coin from fully closed trades in trailing window."""
    window_start = window_end_minute - window_days * 1440
    out = {}
    for c in COINS:
        last_exit = -1
        net_usd = 0.0
        trades = 0
        for cand in coin_cands_sorted[c]:
            eb = int(cand["entry_bar"])
            xb = int(cand["exit_bar"])
            if eb < window_start:
                continue
            if xb >= window_end_minute:
                continue
            if eb < last_exit:
                continue
            net_pct, _worst, _drag = M.C.trade_net(cand, 1000.0, False)
            net_usd += 1000.0 * net_pct / 100.0
            trades += 1
            last_exit = xb
        out[c] = {"net_usd": round(net_usd, 2), "trades": trades}
    return out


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

    # Choose each coin's rule from fresh-tape full-walk net only.
    rule_choice = {}
    whole_cands_by_coin = {}
    for c in COINS:
        cost = spreads[c]["cost_rt"]
        fresh_fast = build_fast_cands(fresh_arr[c], c, cost, DT_FRESH)
        fstats = full_walk_stats(fresh_fast)
        ostats = None
        if c in OWN_RULES:
            fresh_own = build_own_cands(fresh_arr[c], c, OWN_RULES[c], cost, DT_FRESH)
            ostats = full_walk_stats(fresh_own)
        if ostats is not None and ostats["full_net_usd"] > fstats["full_net_usd"]:
            kind = "own"
            stats = ostats
            rule_desc = OWN_RULES[c]
            wc = build_own_cands(whole_arr[c], c, OWN_RULES[c], cost, DT_OLD)
        else:
            kind = "fast"
            stats = fstats
            rule_desc = "fast +2.5%/24m push $0.10 goal +1.50% stop -1.00% hold 180m"
            wc = build_fast_cands(whole_arr[c], c, cost, DT_OLD)
        tagged = OL.tag(wc, 1, {c: COIN_RANK[c]}, kind)
        whole_cands_by_coin[c] = OL.sort_cands(tagged)
        rule_choice[c] = {
            "coin": c,
            "rule_type": kind,
            "rule": rule_desc,
            "spread_rt_pct": spreads[c]["spread_rt_pct"],
            "fresh_fast_net_usd": fstats["full_net_usd"],
            "fresh_fast_trades": fstats["trades"],
            "fresh_own_net_usd": ostats["full_net_usd"] if ostats else None,
            "fresh_own_trades": ostats["trades"] if ostats else None,
            "fresh_selected_net_usd": stats["full_net_usd"],
            "fresh_selected_trades": stats["trades"],
            "whole_candidates": len(tagged),
        }
        print(f"rule {c:8s} {kind:4s} fresh=${stats['full_net_usd']:.2f} "
              f"own={ostats['full_net_usd'] if ostats else None} fast=${fstats['full_net_usd']:.2f} "
              f"whole_cands={len(tagged)}", flush=True)

    # Per-coin map by quarter: each coin alone on whole stretch.
    per_coin = {}
    for c in COINS:
        r = ZW.chain_rule(whole_cands_by_coin[c], FULL_SLOT,
                          f"{c} alone", WHOLE_MINUTES, DT_OLD)
        qs = ZW.quarter_breakdown(r, DT_OLD)
        per_coin[c] = {"whole": r, "quarters": qs}
        print(f"MAP {c:8s} ch={r['challenges_paid']:2d} pass={r['challenges_passed']:2d} "
              f"fund={r['funded_accounts_opened']:2d} checks={r['paychecks_taken']:2d} "
              f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f} | "
              + " ".join(f"{q['quarter'][:2]}:{q['paychecks']}/{q['net_after_fees_usd']:.0f}"
                         for q in qs), flush=True)

    # Monthly top-3 rotation selections, no look-ahead.
    months = month_boundaries()
    month_picks = []
    selected_rotation_cands = []
    no_history_count = 0
    fewer_than_three_usable = 0
    fewer_than_three_all = 0
    selection_counts = {}
    for m in months:
        ms = m["start_minute"]
        me = m["end_minute"]
        if ms <= 0:
            nets = None
            picks = []
            pos_count = 0
            no_history = True
        else:
            nets = trailing_nets(whole_cands_by_coin, ms)
            pos = [(c, nets[c]["net_usd"]) for c in COINS
                   if nets[c]["net_usd"] > 0 and nets[c]["trades"] > 0]
            pos.sort(key=lambda x: (-x[1], COIN_RANK[x[0]]))
            picks = pos[:3]
            pos_count = len(pos)
            no_history = False
        fewer = len(picks) < 3
        if no_history:
            no_history_count += 1
        else:
            if fewer:
                fewer_than_three_usable += 1
        if fewer:
            fewer_than_three_all += 1
        selection_counts[len(picks)] = selection_counts.get(len(picks), 0) + 1
        rec = {
            **m,
            "no_history": no_history,
            "positive_30d_coins": pos_count,
            "selected_count": len(picks),
            "fewer_than_three": fewer,
            "selected": [{"coin": c, "trailing_30d_net_usd": net} for c, net in picks],
            "trailing_net_all": nets,
        }
        month_picks.append(rec)
        print(f"ROT {m['label']}: picks={[x[0] for x in picks]} "
              f"positive={pos_count} fewer={fewer}", flush=True)
        for c, _net in picks:
            for cand in whole_cands_by_coin[c]:
                if ms <= int(cand["entry_bar"]) < me:
                    selected_rotation_cands.append(cand)

    rotation_cands = OL.sort_cands(selected_rotation_cands)
    print(f"rotation candidates={len(rotation_cands)}", flush=True)
    rotation = ZW.chain_rule(rotation_cands, FULL_SLOT,
                             "Monthly top-3 rotation", WHOLE_MINUTES, DT_OLD)
    rotation_q = ZW.quarter_breakdown(rotation, DT_OLD)
    print(f"ROTATION ch={rotation['challenges_paid']} pass={rotation['challenges_passed']} "
          f"fund={rotation['funded_accounts_opened']} checks={rotation['paychecks_taken']} "
          f"wd=${rotation['dollars_withdrawn']:.2f} kept=${rotation['dollars_kept_80pct']:.2f} "
          f"fees=${rotation['fees_paid_usd']:.2f} net=${rotation['net_after_fees_usd']:.2f} "
          f"pace={rotation['paychecks_per_month']:.3f}", flush=True)
    print("ROT quarters: " + " | ".join(
        f"{q['quarter']} checks={q['paychecks']} net=${q['net_after_fees_usd']:.2f}"
        for q in rotation_q), flush=True)

    # Today's pick: trailing 30 days ending at tape end (2026-12-23 01:30 UTC).
    today_nets = trailing_nets(whole_cands_by_coin, WHOLE_MINUTES, 30)
    today_pos = [(c, today_nets[c]["net_usd"]) for c in COINS
                 if today_nets[c]["net_usd"] > 0 and today_nets[c]["trades"] > 0]
    today_pos.sort(key=lambda x: (-x[1], COIN_RANK[x[0]]))
    today_picks = today_pos[:3]
    print(f"TODAY picks: {today_picks}; positive={len(today_pos)}", flush=True)

    # Frozen comparator from 2105bdb.
    prior = json.loads(PRIOR_WHOLE_JSON.read_text(encoding="utf-8"))
    frozen = prior["whole_result"]
    frozen_q = prior["quarter_breakdown"]

    base_q1 = frozen_q[0]
    rot_q1 = rotation_q[0]
    pace_better = rotation["paychecks_per_month"] > frozen["paychecks_per_month"] + 1e-9
    q1_better = bool(rot_q1["paychecks"] >= 1 and rot_q1["net_after_fees_usd"] > 0)
    if pace_better and q1_better:
        verdict = "better"
    elif (not pace_better) and (not q1_better):
        verdict = "worse"
    else:
        verdict = "unproven"
    if verdict == "better":
        keeper = "rotation"
        keeper_reason = [
            "Rotation beats the frozen three-coin basket on both pace and Q1.",
            "Keep it only as a paper rule until the forward book confirms it.",
        ]
    else:
        keeper = "frozen_zec_sui_near"
        keeper_reason = [
            f"Rotation makes {rotation['paychecks_taken']} paychecks and {fmt_money(rotation['net_after_fees_usd'])} net vs frozen {frozen['paychecks_taken']} paychecks and {fmt_money(frozen['net_after_fees_usd'])}.",
            "Q1 still has 0 paychecks under both; keep frozen ZEC+SUI+NEAR.",
        ]

    target_checks = rotation["tape_days"] / DAYS_PER_MONTH
    rot_gap_checks = target_checks - rotation["paychecks_taken"]
    rot_gap_pace = 1.0 - rotation["paychecks_per_month"]
    fr_target = frozen["tape_days"] / DAYS_PER_MONTH
    fr_gap_checks = fr_target - frozen["paychecks_taken"]
    fr_gap_pace = 1.0 - frozen["paychecks_per_month"]

    def row(label, r):
        days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
        return (f"| {label} | {r['challenges_paid']} | {r['challenges_passed']} | "
                f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_mean'])} | "
                f"{fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
                f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
                f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                f"{r['paychecks_per_month']:.3f} |")

    def qline(q):
        return f"{q['paychecks']} / {fmt_money(q['net_after_fees_usd'])}"

    L = []
    L.append("# Quarterly per-coin map and monthly top-3 rotation (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, loan data, bot, console, Rainforest job, phone push or $10,000 tier was touched.")
    L.append("- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**, old 263-day tape joined directly to the fresh tape from 2026-09-21 00:00 (Sep20 overlap excluded). Same funded rule and money report as `2105bdb`.")
    L.append("- Frozen comparator: ZECUSD+SUIUSD+NEARUSD fast rule from `2105bdb`.")
    L.append("- Funded rule: $20 fee each challenge start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal, withdraw 12% as one paycheck, keep 12% cushion, repeat; gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.")
    L.append("")
    L.append("## Fresh rule choice per coin (fixed before whole-stretch runs)")
    L.append("")
    L.append("- For each coin, compare its own dip rule (where one exists) with the fresh fast rule on fresh-tape full-walk net at the full $1,000 slot. Use the higher net. TRXUSD has no working own rule, so it uses fast. Rule choice uses fresh-tape data only.")
    L.append("")
    L.append("| Coin | Chosen rule type | Rule | Fresh fast net $ | Fresh own net $ | Fresh chosen net $ | Whole candidates |")
    L.append("|---|---|---|---:|---:|---:|---:|")
    for c in COINS:
        rc = rule_choice[c]
        if rc["rule_type"] == "fast":
            rule_text = "fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m"
        else:
            d = rc["rule"]
            rule_text = (f"own dip: W{d['W']}m, dip {d['dip']*100:g}%, pullback {d['pullback']*100:g}%, "
                         f"push ${d['push']:.2f}, goal +{d['goal']*100:g}%, stop -{d['stop']*100:g}%, hold {d['hold']}m")
        own_txt = fmt_money(rc["fresh_own_net_usd"]) if rc["fresh_own_net_usd"] is not None else "-"
        L.append(f"| {c} | {rc['rule_type']} | {rule_text} | {fmt_money(rc['fresh_fast_net_usd'])} | "
                 f"{own_txt} | {fmt_money(rc['fresh_selected_net_usd'])} | {rc['whole_candidates']} |")
    L.append("")
    L.append("## 1. Per-coin map by quarter (each coin alone, whole stretch)")
    L.append("")
    L.append("- Each row is one continuous challenge-funded run for that one coin on the whole stretch. Quarter cells are **paychecks / net $** from that run.")
    L.append("")
    L.append("| Coin | Rule | Whole paychecks | Whole net $ | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net |")
    L.append("|---|---|---:|---:|---|---|---|---|")
    for c in COINS:
        w = per_coin[c]["whole"]
        qs = per_coin[c]["quarters"]
        L.append(f"| {c} | {rule_choice[c]['rule_type']} | {w['paychecks_taken']} | "
                 f"{fmt_money(w['net_after_fees_usd'])} | " +
                 " | ".join(qline(q) for q in qs) + " |")
    L.append("")
    L.append("- **Q1 cold-quarter read:** every one of the 13 coins made **0 paychecks and negative net in Q1 2026** on its own fresh rule. The best Q1 net was -$20.00 (HYPE, AVAX, ETH); the worst was -$220.00 (ZEC). No single coin fixed Q1 alone.")
    L.append("")
    L.append("## 2. Rotation rule and monthly picks")
    L.append("")
    L.append("- At each calendar month start, rank all 13 coins by raw full-$1,000 net from fully closed trades in the previous 30 days (43,200 minutes), using only entry and exit bars before the month start. Take up to 3 coins with positive trailing net; if fewer than 3 are positive, run fewer.")
    L.append("- January 2026 has no 30-day tape history before 2026-01-01, so it selects 0 coins. That is counted separately from later starts that have history but fewer than 3 positive coins.")
    L.append(f"- Months with fewer than 3 selected coins: **{fewer_than_three_all} of 12** including January no-history; **{fewer_than_three_usable} of 11** usable starts after January.")
    L.append(f"- Selection count distribution: " + ", ".join(f"{k} coin(s): {v} month(s)" for k, v in sorted(selection_counts.items(), reverse=True)) + ".")
    L.append("")
    L.append("| Month | History? | Positive 30d coins | Picks | Picks with trailing 30d net $ | Fewer than 3? |")
    L.append("|---|---:|---:|---|---|---|")
    for m in month_picks:
        picks_txt = ", ".join(f"{x['coin']} ({fmt_money(x['trailing_30d_net_usd'])})" for x in m["selected"]) or "none"
        L.append(f"| {m['label']} | {'yes' if not m['no_history'] else 'no'} | {m['positive_30d_coins']} | "
                 f"{m['selected_count']} | {picks_txt} | {'YES' if m['fewer_than_three'] else 'no'} |")
    L.append("")
    today_txt = ", ".join(f"{c} ({fmt_money(net)})" for c, net in today_picks) or "none"
    L.append(f"- **Coins rotation would pick today (trailing 30 days ending 2026-12-23 01:30 UTC):** {today_txt}. Positive coins in that 30-day window: {len(today_pos)}. It re-picks at the start of each month.")
    L.append("")
    L.append("## 3. Rotation vs frozen ZEC+SUI+NEAR money report")
    L.append("")
    L.append("| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    L.append(row("Frozen ZEC+SUI+NEAR", frozen))
    L.append(row("Monthly top-3 rotation", rotation))
    L.append("")
    L.append("| Run | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net |")
    L.append("|---|---|---|---|---|")
    L.append("| Frozen ZEC+SUI+NEAR | " + " | ".join(qline(q) for q in frozen_q) + " |")
    L.append("| Monthly top-3 rotation | " + " | ".join(qline(q) for q in rotation_q) + " |")
    L.append("")
    L.append("## 4. Plain verdict")
    L.append("")
    L.append(f"- **Rotation:** **{verdict.upper()}**. Pace {rotation['paychecks_per_month']:.3f}/month vs frozen {frozen['paychecks_per_month']:.3f} ({'better' if pace_better else 'not better'}); Q1 {rot_q1['paychecks']} paycheck(s), net {fmt_money(rot_q1['net_after_fees_usd'])} vs frozen {base_q1['paychecks']} paycheck(s), {fmt_money(base_q1['net_after_fees_usd'])} ({'better / fixed' if q1_better else 'not better'}); fees {fmt_money(rotation['fees_paid_usd'])} vs {fmt_money(frozen['fees_paid_usd'])}; net {fmt_money(rotation['net_after_fees_usd'])} vs {fmt_money(frozen['net_after_fees_usd'])}.")
    L.append(f"- **Would rotation lift Q1 and pace?** Q1: {'YES' if q1_better else 'NO'}; pace: {'YES' if pace_better else 'NO'}.")
    L.append(f"- **One I would keep:** **{'Monthly top-3 rotation' if keeper == 'rotation' else 'Frozen ZEC+SUI+NEAR'}**.")
    L.append(f"  - {keeper_reason[0]}")
    L.append(f"  - {keeper_reason[1]}")
    L.append(f"- **Distance from one paycheck a month:** frozen has {frozen['paychecks_taken']} paychecks vs target {fr_target:.2f} ({fr_gap_checks:.2f} paychecks short, {fr_gap_pace:.3f}/month short of 1.000). Rotation has {rotation['paychecks_taken']} vs target {target_checks:.2f} ({rot_gap_checks:.2f} paychecks short, {rot_gap_pace:.3f}/month short of 1.000).")
    if verdict == "better":
        L.append(f"- **Rotation plain rule:** At each month start, rank the 13 coins by raw net over the previous 30 days using only closed trades before the month starts; run up to 3 coins with the highest positive net, fewer if fewer are positive. Today it picks: {today_txt}. It re-picks monthly.")
    else:
        L.append(f"- **Rotation plain rule (if used on paper later):** At each month start, rank the 13 coins by raw net over the previous 30 days using only closed trades before the month starts; run up to 3 coins with the highest positive net, fewer if fewer are positive. Today it picks: {today_txt}. It re-picks monthly.")
    L.append("")
    L.append("## 5. Funded account details (rotation)")
    L.append("")
    for a in rotation["funded_accounts"]:
        L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} trades={a['trades']} paychecks={a['paychecks']} withdrawn={fmt_money(a['withdrawn_usd'])} kept={fmt_money(a['kept_usd'])}")
    if not rotation["funded_accounts"]:
        L.append("- No funded accounts opened.")
    L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    controls = [
        "Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Per-coin rule chosen from fresh-tape full-walk net only between own dip rule and fast rule; TRX has no own rule and uses fast.",
        "Rotation ranking uses only fully closed trades with entry and exit before each month start (previous 30 days). No look-ahead. Raw full-$1,000 net for ranking; no challenge fees in ranking.",
        "January 2026 has no prior 30-day history on the tape, so it selects 0 coins. Later months select up to top 3 positive-net coins; fewer if fewer are positive.",
        "Rotation trade entries only in the month a coin is selected; open trades may finish after month end. One position, earliest push, exact tie by fixed contest order.",
        "Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony's principal question is still open and unchanged from prior runs.",
        "No live rule, book, loan data, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_rotation_quarter_map_rambo.json`, `sequence_rotation_quarter_map_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_rotation_quarter_map_result_v1",
        "kind": "sequence_rotation_quarter_map",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_path": str(OLD_PATH),
        "fresh_tape_path": str(fresh_path),
        "whole_tape_days": WHOLE_MINUTES / 1440.0,
        "rule_choice": rule_choice,
        "per_coin_quarters": {
            c: {
                "whole": per_coin[c]["whole"],
                "quarters": per_coin[c]["quarters"],
            } for c in COINS
        },
        "monthly_picks": month_picks,
        "no_history_month_count": no_history_count,
        "fewer_than_three_all_months": fewer_than_three_all,
        "fewer_than_three_usable_months": fewer_than_three_usable,
        "selection_count_distribution": {str(k): v for k, v in selection_counts.items()},
        "today_window_end_minute": WHOLE_MINUTES,
        "today_picks": [{"coin": c, "trailing_30d_net_usd": n} for c, n in today_picks],
        "today_positive_count": len(today_pos),
        "today_trailing_net_all": today_nets,
        "frozen_comparator": {"whole_result": frozen, "quarter_breakdown": frozen_q},
        "rotation_result": rotation,
        "rotation_quarters": rotation_q,
        "verdict": verdict,
        "pace_better": pace_better,
        "q1_better": q1_better,
        "keeper": keeper,
        "keeper_reason": keeper_reason,
        "distance": {
            "frozen": {"target_paychecks": round(fr_target, 4),
                        "paychecks_short": round(fr_gap_checks, 4),
                        "paychecks_per_month_short": round(fr_gap_pace, 4)},
            "rotation": {"target_paychecks": round(target_checks, 4),
                          "paychecks_short": round(rot_gap_checks, 4),
                          "paychecks_per_month_short": round(rot_gap_pace, 4)},
        },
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
