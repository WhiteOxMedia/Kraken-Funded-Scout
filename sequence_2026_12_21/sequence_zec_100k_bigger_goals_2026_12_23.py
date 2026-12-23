"""ZEC keeper at $100k tier: bigger trade goals, trailing exit, bigger slots.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or tier was touched.

Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days),
old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).

Entry: frozen ZEC keeper: +2.5% close move over 24m, watch row at signal
close, $0.10 push on a $1,000 row, wait 180m, ZEC own round-trip spread.
$5,000 slots are confirmed; one push per slot.

Step 1: $100,000 tier, 20 slots of $5,000, exits:
  goals 3%, 5%, 8%, 12% with stop 1.0% and hold 180m;
  trailing 2% from the high, no fixed goal, same stop 1.0% and hold 180m.
Step 2: $100,000 tier, best exit from Step 1, slots:
  10 slots of $10,000 and 4 slots of $25,000.

Money model (corrected basis): tier stake T = $100,000; challenge fee $1,000;
challenge starts fresh at T, pass at +12% ($112,000) before -3% floor
($97,000); funded starts fresh at T, principal T, loss line $97,000, payout
trigger $124,000, paycheck fixed at 12% of T ($12,000), leaves 12% cushion;
he keeps 80%; withdrawal settles 24h later; pending at tape end counted.
One challenge/funded account per tier; one fee per challenge start.

Multi-slot rules carried from the confirmed prior run: one slot per trade,
unused slots stay in cash and are never added to an open trade; earliest push
first, exact tie lower signal_no; exits free slots before entries on the same
bar. Open-mark floor uses each open slot at that bar's low against its
depth-adjusted entry fill less spread. If a phase ends at a bar, other open
slots close at that bar's close with depth fills.

Trust rule fixed before the run: TESTABLE only if >=80% clean entry bars,
>=80% clean exit bars, and mean depth drag >= -0.05% per trade.

Trailing exit detail: running high includes the current bar high; if stop and
trailing trigger in the same bar, the stop is used (same stop-first rule as
the fixed-goal versions). Hold 180m timeout sells at the last bar close.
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
import sequence_fast_sleeve_contest_2026_12_23 as F
import sequence_coin_own_rule_sweep_2026_12_23 as N
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP
import sequence_zec_tiers_10k_25k_100k_2026_12_23 as T
import sequence_zec_multislot_25k_100k_2026_12_23 as MS

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_100k_bigger_goals_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_100K_BIGGER_GOALS_RAMBO_REPORT.md"
PRIOR_JSON = HERE / "sweep_out" / "sequence_zec_multislot_25k_100k_rambo.json"

COIN = "ZECUSD"
TIER_100K = {"key": "100k", "label": "$100,000 tier", "stake": 100000.0, "fee_usd": 1000.0}
STOP = 0.010
HOLD = 180
GOALS = [0.03, 0.05, 0.08, 0.12]
TRAIL = 0.02
SIX_WEEKS_DAYS = 42.0


def tag_entries(entries, rule_label, rule="zec_keeper"):
    out = []
    for e in entries:
        r = dict(e)
        r["rule"] = rule
        r["rule_label"] = rule_label
        r["rule_priority"] = 1
        r["coin_rank"] = 0
        out.append(r)
    return out


def exit_trailing(entry, arr, trail, stop, hold, cost_rt, dt_start):
    """Trailing exit: sell when low falls trail from running high; stop first."""
    H = arr["H"]; L = arr["L"]; C_arr = arr["C"]
    n = len(C_arr)
    entry_bar = int(entry["entry_bar"])
    entry_px = float(entry["entry_px"])
    idx0 = entry_bar + 1
    idx1 = min(idx0 + int(hold), n)
    Mlen = idx1 - idx0
    if Mlen <= 0 or entry_px <= 0:
        return None
    stop_px = entry_px * (1.0 - stop)
    peak = entry_px
    off = None
    ex_px = None
    outcome = None
    for j in range(Mlen):
        b = idx0 + j
        hi = float(H[b])
        lo = float(L[b])
        if lo <= stop_px + 1e-12:
            off = j; ex_px = stop_px; outcome = "stop"
            break
        if hi > peak:
            peak = hi
        trail_px = peak * (1.0 - trail)
        if lo <= trail_px + 1e-12:
            off = j; ex_px = float(trail_px); outcome = "trail"
            break
    if off is None:
        off = Mlen - 1
        ex_px = float(C_arr[idx0 + off])
        outcome = "time"
    exit_bar = idx0 + off
    lowest = float(np.min(L[idx0:idx0 + off + 1]))
    gross = ex_px / entry_px - 1.0
    worst_g = min(gross, lowest / entry_px - 1.0)
    rec = dict(entry)
    rec.update({
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_bar),
        "exit_day": int(exit_bar // 1440),
        "exit_iso": M._iso(exit_bar, dt_start),
        "exit_px": float(ex_px),
        "exit_base_px": float(ex_px),
        "outcome": outcome,
        "net_pct_base": (gross - cost_rt) * 100.0,
        "worst_base_pct": (worst_g - cost_rt) * 100.0,
    })
    return rec


def build_exit_cands(entries, arr, cost_rt, label, goal=None, trail=None,
                     stop=STOP, hold=HOLD, dt_start=CP.DT_OLD):
    out = []
    for e in entries:
        if trail is not None:
            rec = exit_trailing(e, arr, trail, stop, hold, cost_rt, dt_start)
        else:
            rec = N.exit_for(e, arr, goal, stop, hold, cost_rt, dt_start)
        if rec is not None:
            rec = dict(rec)
            rec["rule_label"] = label
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def fmt_money(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_pct(x):
    return "-" if x is None else f"{x:.2f}%"


def table_row(r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {r['version_label']} | {r['status']} | {r['slots']} | {r['slot_usd']:,.0f} | "
            f"{r['challenges_paid']} | {r['challenges_passed']} | {r['funded_accounts_opened']} | "
            f"{days_each} | {fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
            f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
            f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
            f"{r['paychecks_per_month']:.3f} |")


def main():
    t0 = time.time()
    zo = np.load(str(CP.OLD_PATH))
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    zf = np.load(str(fresh_path))
    spreads = M.load_spread()
    whole = CP.load_whole(zo, zf)
    arr = whole[COIN]
    cost_rt = spreads[COIN]["cost_rt"]
    tape_minutes = CP.WHOLE_MINUTES
    tape_days = tape_minutes / 1440.0

    # Same ZEC entry signals as the keeper.
    rows = F.build_fast_rows(arr, COIN, CP.DT_OLD)
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, CP.DT_OLD)
    entries = tag_entries(entries, "ZEC keeper entry")
    print(f"ZEC keeper entries={len(entries)} spread={cost_rt*100:.4f}%", flush=True)

    runs = {}
    quarters = {}
    exit_cands = {}

    # Step 1: 20 x $5,000 at $100k, bigger fixed goals and trailing.
    step1_defs = []
    for g in GOALS:
        pct = int(round(g * 100))
        key = f"g{pct}"
        label = f"20x$5,000 — goal {pct}%, stop 1.0%, hold 180m"
        step1_defs.append((key, label, g, None))
    step1_defs.append(("trail2", "20x$5,000 — trailing 2% from high, stop 1.0%, hold 180m", None, TRAIL))

    for key, label, goal, trail in step1_defs:
        cands = build_exit_cands(entries, arr, cost_rt, label, goal=goal, trail=trail)
        exit_cands[key] = cands
        r = MS.chain_multislot(cands, arr, cost_rt, TIER_100K, 20, tape_minutes,
                               CP.DT_OLD, slot_usd=5000.0)
        r["version_label"] = label
        r["exit_kind"] = "trailing" if trail is not None else "fixed_goal"
        r["goal_pct"] = None if goal is None else round(goal * 100.0, 4)
        r["trailing_pct"] = None if trail is None else round(trail * 100.0, 4)
        r["stop_pct"] = STOP * 100.0
        r["hold_min"] = HOLD
        r["candidate_signals"] = len(cands)
        runs[key] = r
        quarters[key] = T.quarter_breakdown(r, TIER_100K["fee_usd"], CP.DT_OLD)
        ds = r["depth_stats"] or {}
        ps = r["challenge_pass_day_stats"]
        print(f"{key}: {r['status']} ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} checks={r['paychecks_taken']} "
              f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f} "
              f"pass_med={ps['median_days_to_pass']} pass_worst={ps['worst_days_to_pass']} "
              f"clean_in={ds.get('entry_clean_pct')} clean_out={ds.get('exit_clean_pct')} "
              f"drag={ds.get('mean_drag_pct')}", flush=True)

    def rank_key(k):
        r = runs[k]
        med = r["challenge_pass_day_stats"]["median_days_to_pass"]
        return (r["paychecks_taken"], r["net_after_fees_usd"],
                -(med if med is not None else 1e18))

    step1_best_key = max(runs.keys(), key=rank_key)
    step1_best = runs[step1_best_key]
    best_cands = exit_cands[step1_best_key]
    step1_best_label = step1_best["version_label"]
    print(f"step1_best={step1_best_key} ({step1_best_label})", flush=True)

    # Step 2: same best exit, fewer bigger slots at $100k.
    for key, n_slots, slot_usd in [
        ("s10x10k", 10, 10000.0),
        ("s4x25k", 4, 25000.0),
    ]:
        label = f"{n_slots}x${slot_usd:,.0f} — {step1_best_label.split(' — ', 1)[1]}"
        r = MS.chain_multislot(best_cands, arr, cost_rt, TIER_100K, n_slots,
                               tape_minutes, CP.DT_OLD, slot_usd=slot_usd)
        r["version_label"] = label
        r["exit_kind"] = step1_best.get("exit_kind")
        r["goal_pct"] = step1_best.get("goal_pct")
        r["trailing_pct"] = step1_best.get("trailing_pct")
        r["stop_pct"] = STOP * 100.0
        r["hold_min"] = HOLD
        r["candidate_signals"] = len(best_cands)
        r["best_step1_version"] = step1_best_key
        runs[key] = r
        quarters[key] = T.quarter_breakdown(r, TIER_100K["fee_usd"], CP.DT_OLD)
        ds = r["depth_stats"] or {}
        ps = r["challenge_pass_day_stats"]
        print(f"{key}: {r['status']} ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} checks={r['paychecks_taken']} "
              f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f} "
              f"pass_med={ps['median_days_to_pass']} pass_worst={ps['worst_days_to_pass']} "
              f"clean_in={ds.get('entry_clean_pct')} clean_out={ds.get('exit_clean_pct')} "
              f"drag={ds.get('mean_drag_pct')}", flush=True)

    overall_best_key = max(runs.keys(), key=rank_key)
    best_testable_key = None
    testable = [k for k in runs if runs[k]["trusted"]]
    if testable:
        best_testable_key = max(testable, key=rank_key)

    # Prior 1.5% baseline reference, if available.
    baseline = None
    try:
        prior = json.loads(PRIOR_JSON.read_text(encoding="utf-8"))
        baseline = prior["runs"].get("100k_20x5k")
    except Exception:
        baseline = None

    # Under-6-weeks arithmetic for the overall best combo.
    br = runs[overall_best_key]
    target_profit = TIER_100K["stake"] * CP.CHALLENGE_TARGET_FRAC if hasattr(CP, "CHALLENGE_TARGET_FRAC") else 12000.0
    target_profit = 12000.0
    per_day_needed = target_profit / SIX_WEEKS_DAYS
    trade_rate = len(br["trades"]) / tape_days if tape_days > 0 else 0.0
    req_net_per_trade = per_day_needed / trade_rate if trade_rate > 0 else None
    req_net_pct_slot = (req_net_per_trade / br["slot_usd"] * 100.0
                        if req_net_per_trade is not None and br["slot_usd"] else None)
    def arith_for(k):
        r = runs[k]
        rate = len(r["trades"]) / tape_days if tape_days > 0 else 0.0
        req = per_day_needed / rate if rate > 0 else None
        req_pct = (req / r["slot_usd"] * 100.0
                   if req is not None and r["slot_usd"] else None)
        g = r.get("goal_pct")
        d = {
            "key": k,
            "version_label": r["version_label"],
            "status": r["status"],
            "target_profit_usd": target_profit,
            "six_weeks_days": SIX_WEEKS_DAYS,
            "profit_per_day_needed": round(per_day_needed, 2),
            "observed_trades": len(r["trades"]),
            "observed_trade_rate_per_day": round(rate, 4),
            "required_net_profit_per_trade_usd": round(req, 2) if req is not None else None,
            "required_net_profit_per_trade_pct_of_slot": round(req_pct, 4) if req_pct is not None else None,
            "goal_pct": g,
            "slot_usd": r["slot_usd"],
            "slots": r["slots"],
        }
        if g is not None:
            goal_frac = g / 100.0
            gross_win = r["slot_usd"] * goal_frac
            net_win = r["slot_usd"] * (goal_frac - cost_rt)
            d.update({
                "gross_profit_per_winning_trade_usd": round(gross_win, 2),
                "net_profit_per_winning_trade_after_spread_usd": round(net_win, 2),
                "winning_trades_needed_gross": math.ceil(target_profit / gross_win) if gross_win > 0 else None,
                "winning_trades_needed_net": math.ceil(target_profit / net_win) if net_win > 0 else None,
            })
        else:
            d["trailing_pct"] = r.get("trailing_pct")
        return d

    arith = arith_for(overall_best_key)
    testable_arith = (arith_for(best_testable_key)
                      if best_testable_key and best_testable_key != overall_best_key
                      else None)
    goal_for_arith = br.get("goal_pct")

    # ---------------- Report ----------------
    L = []
    L.append("# ZEC keeper at $100,000: bigger goals, trailing exit, and bigger slots (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    L.append("- **Entry:** ZEC alone, +2.5% close move over 24 minutes, watch row at signal close, $0.10 push on a $1,000 row, wait 180 minutes, ZEC own round-trip spread. Paper only.")
    L.append("- **Exits tested at $100k (20 slots of $5,000):** goals 3%, 5%, 8% and 12%, each with stop 1.0% and hold 180 minutes; plus trailing 2% from the high (no fixed goal, same stop 1.0% and hold 180 minutes). In the trailing version the running high includes the current bar high; if stop and trailing trigger in the same bar, stop is used.")
    L.append("- **Money model (corrected basis):** one challenge/funded account per tier. Challenge starts fresh at $100,000; fee **$1,000**; pass at +12% (**$112,000**) before -3% floor (**$97,000**), checked on worst open mark and closed balance. Funded starts fresh at $100,000; principal $100,000; loss line $97,000; payout trigger $124,000; paycheck fixed at 12% of principal (**$12,000**), leaves 12% cushion; repeat while alive. He keeps 80%; 24h settlement; pending at tape end counted as taken.")
    L.append("- **Slots:** $5,000 slots confirmed, one push per slot. Multi-slot rules: one slot per trade; unused slots stay in cash and are never added to an open trade; earliest push first, exact tie lower signal_no; exits free slots before entries on the same bar. Open-mark floor marks each open slot at that bar's low against its depth-adjusted entry fill less spread; when a phase ends at a bar, other open slots close at that bar's close with depth fills.")
    L.append(f"- **Trust rule fixed before the run:** TESTABLE only if at least **80%** of executed entry bars and **80%** of executed exit bars fill the whole order from bar volume with no excess, AND mean depth drag is no worse than **-0.05% per trade**. Otherwise marked **UNTESTED**.")
    L.append("- Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).")
    L.append("")
    L.append("## 1. Step 1 results: $100,000 tier, 20 slots of $5,000")
    L.append("")
    L.append("| Version | Status | Slots | Slot $ | Challenges | Passes | Funded accounts | Funded days each | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    step1_keys = [x[0] for x in step1_defs]
    for k in step1_keys:
        L.append(table_row(runs[k]))
    L.append("")
    if baseline:
        L.append(f"- **Prior 1.5% baseline (same 20 x $5,000, from the previous run):** {baseline['status']}, {baseline['challenges_paid']} challenges, {baseline['challenges_passed']} passes, {baseline['paychecks_taken']} paychecks, net {fmt_money(baseline['net_after_fees_usd'])}.")
    L.append("")
    L.append(f"- **Best Step 1 exit by the fixed choice rule (most paychecks, then net, then faster median pass):** **{step1_best['version_label']}**.")
    L.append("")
    L.append("## 2. Step 2 results: $100,000 tier, fewer bigger slots, best Step 1 exit")
    L.append("")
    L.append("| Version | Status | Slots | Slot $ | Challenges | Passes | Funded accounts | Funded days each | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for k in ("s10x10k", "s4x25k"):
        L.append(table_row(runs[k]))
    L.append("")
    L.append("## 3. Pass speed: median and worst days to pass a challenge")
    L.append("")
    L.append("| Version | Status | Passed challenges | Median days to pass | Worst days to pass | Fastest days to pass |")
    L.append("|---|---|---:|---:|---:|---:|")
    for k in list(step1_keys) + ["s10x10k", "s4x25k"]:
        r = runs[k]; ps = r["challenge_pass_day_stats"]
        L.append(f"| {r['version_label']} | {r['status']} | {ps['passed_challenges']} | "
                 f"{fmt_days(ps['median_days_to_pass'])} | {fmt_days(ps['worst_days_to_pass'])} | "
                 f"{fmt_days(ps['fastest_days_to_pass'])} |")
    L.append("")
    L.append("## 4. Depth and trust at $5,000, $10,000 and $25,000 slots")
    L.append("")
    L.append("| Version | Slot $ | Executed trades | Clean entry % | Clean exit % | Median entry excess | Median exit excess | Mean drag % | Worst drag % | Status |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for k in list(step1_keys) + ["s10x10k", "s4x25k"]:
        r = runs[k]; ds = r["depth_stats"] or {}
        L.append(f"| {r['version_label']} | {r['slot_usd']:,.0f} | {ds.get('trades', 0)} | "
                 f"{ds.get('entry_clean_pct', 0):.1f}% | {ds.get('exit_clean_pct', 0):.1f}% | "
                 f"{ds.get('entry_excess_median', 0)*100:.1f}% | {ds.get('exit_excess_median', 0)*100:.1f}% | "
                 f"{ds.get('mean_drag_pct', 0):.3f}% | {ds.get('worst_drag_pct', 0):.3f}% | **{r['status']}** |")
    L.append("")
    L.append("- **$5,000 slots:** " + ("TESTABLE" if all(runs[k]["trusted"] for k in step1_keys) else "some are UNTESTED") + " — see the table above for each goal's executed-trade clean share and drag.")
    for k in ("s10x10k", "s4x25k"):
        r = runs[k]; ds = r["depth_stats"] or {}
        if r["trusted"]:
            L.append(f"- **{r['slot_usd']:,.0f} slots:** TESTABLE. {ds.get('entry_clean_pct', 0):.1f}% clean entry, {ds.get('exit_clean_pct', 0):.1f}% clean exit, mean drag {ds.get('mean_drag_pct', 0):.3f}%/trade.")
        else:
            L.append(f"- **{r['slot_usd']:,.0f} slots:** UNTESTED. {ds.get('entry_clean_pct', 0):.1f}% clean entry, {ds.get('exit_clean_pct', 0):.1f}% clean exit, mean drag {ds.get('mean_drag_pct', 0):.3f}%/trade. The tape does not fill this slot cleanly enough to trust.")
    L.append("")
    L.append("## 5. Four quarter totals")
    L.append("")
    L.append("- Quarter net = kept 80% from paychecks requested in that quarter minus tier fee for challenges started in that quarter. Untested versions are shown for the record only.")
    L.append("")
    for k in list(step1_keys) + ["s10x10k", "s4x25k"]:
        r = runs[k]
        L.append(f"**{r['version_label']} ({r['status']})**")
        L.append("")
        L.append("| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for q in quarters[k]:
            L.append(f"| {q['quarter']} | {q['challenges_paid_started']} | {q['challenges_passed_started']} | "
                     f"{q['paychecks']} | {q['paychecks_per_month']:.3f} | {fmt_money(q['dollars_withdrawn'])} | "
                     f"{fmt_money(q['dollars_kept_80pct'])} | {fmt_money(q['fees_paid_usd'])} | {fmt_money(q['net_after_fees_usd'])} |")
        L.append(f"| **Four-quarter total** | **{sum(q['challenges_paid_started'] for q in quarters[k])}** | "
                 f"**{sum(q['challenges_passed_started'] for q in quarters[k])}** | **{r['paychecks_taken']}** | "
                 f"**{r['paychecks_per_month']:.3f}** | **{fmt_money(r['dollars_withdrawn'])}** | "
                 f"**{fmt_money(r['dollars_kept_80pct'])}** | **{fmt_money(r['fees_paid_usd'])}** | "
                 f"**{fmt_money(r['net_after_fees_usd'])}** |")
        L.append("")
    L.append("## 6. Best combination at $100,000")
    L.append("")
    ob = runs[overall_best_key]
    L.append(f"- **Most paychecks:** **{ob['version_label']}** — {ob['paychecks_taken']} paycheck(s), {ob['paychecks_per_month']:.3f}/month, net {fmt_money(ob['net_after_fees_usd'])}, fees {fmt_money(ob['fees_paid_usd'])}.")
    L.append(f"- **Fill trust for that combination:** **{ob['status']}**. Clean entry {ob['depth_stats']['entry_clean_pct']:.1f}%, clean exit {ob['depth_stats']['exit_clean_pct']:.1f}%, mean drag {ob['depth_stats']['mean_drag_pct']:.3f}%/trade.")
    if best_testable_key is not None:
        bt = runs[best_testable_key]
        L.append(f"- **Best TESTABLE combination by paychecks:** **{bt['version_label']}** — {bt['paychecks_taken']} paycheck(s), net {fmt_money(bt['net_after_fees_usd'])}, median pass {fmt_days(bt['challenge_pass_day_stats']['median_days_to_pass'])} days.")
    else:
        L.append("- **Best TESTABLE combination:** none of the new versions clears the depth trust rule.")
    L.append("")
    L.append("## 7. What under 6 weeks would take (arithmetic)")
    L.append("")
    L.append(f"- Challenge target at $100,000: **+$12,000**. Six weeks = **42 days**. That needs **$12,000 / 42 = ${per_day_needed:,.2f}** net profit per day.")
    L.append(f"- Best combo observed trade pace: **{len(br['trades'])} trades / {tape_days:.4f} days = {trade_rate:.2f} trades/day** (all slots, all phases). At that pace, 42 days gives about **{trade_rate*SIX_WEEKS_DAYS:,.0f} trades**.")
    if req_net_per_trade is not None:
        L.append(f"- To make $12,000 in 42 days at that pace, each trade must net about **${req_net_per_trade:,.2f}** after spread, which is **{req_net_pct_slot:.2f}%** of the ${br['slot_usd']:,.0f} slot.")
    if goal_for_arith is not None:
        gross_win = arith["gross_profit_per_winning_trade_usd"]
        net_win = arith["net_profit_per_winning_trade_after_spread_usd"]
        L.append(f"- At the best goal of **{goal_for_arith:.2f}%**, one winning ${br['slot_usd']:,.0f} trade makes **${gross_win:,.2f}** gross (about **${net_win:,.2f}** after spread). With no losses, $12,000 needs **{arith['winning_trades_needed_gross']} winning trades** gross, or **{arith['winning_trades_needed_net']} net**.")
        L.append(f"- With **{br['slots']} slots**, that is **{arith['winning_trades_needed_gross'] / br['slots']:.1f} wins per slot** (gross) over 42 days, before counting losing trades and time out of the market.")
    else:
        L.append(f"- At the trailing **{br.get('trailing_pct')}%** rule, the win size is not fixed; the required average per trade above is the clean test of the 42-day pace.")
    if testable_arith:
        tr = testable_arith
        L.append(f"- **Best TESTABLE version arithmetic ({tr['version_label']}):** {tr['observed_trades']} trades / {tape_days:.4f} days = **{tr['observed_trade_rate_per_day']:.2f} trades/day**; at that pace, each trade must net **${tr['required_net_profit_per_trade_usd']:,.2f}** (**{tr['required_net_profit_per_trade_pct_of_slot']:.2f}%** of the ${tr['slot_usd']:,.0f} slot).")
        if tr.get("goal_pct") is not None:
            L.append(f"- At **{tr['goal_pct']:.2f}%** goal, one winning ${tr['slot_usd']:,.0f} trade makes **${tr['gross_profit_per_winning_trade_usd']:,.2f}** gross (about **${tr['net_profit_per_winning_trade_after_spread_usd']:,.2f}** after spread); $12,000 needs **{tr['winning_trades_needed_gross']} winning trades** gross, or **{tr['winning_trades_needed_net']} net**, about **{tr['winning_trades_needed_gross'] / tr['slots']:.1f} wins per slot** with {tr['slots']} slots.")
    L.append("")
    L.append("## 8. Result and what is needed from Anthony")
    L.append("")
    L.append(f"- **Result:** best by paychecks is **{ob['version_label']}** with **{ob['paychecks_taken']} paycheck(s)**, {ob['challenges_paid']} challenges, {ob['challenges_passed']} passes, median pass **{fmt_days(ob['challenge_pass_day_stats']['median_days_to_pass'])} days**, worst pass **{fmt_days(ob['challenge_pass_day_stats']['worst_days_to_pass'])} days**, net **{fmt_money(ob['net_after_fees_usd'])}**; fill status **{ob['status']}**.")
    if best_testable_key is not None:
        bt = runs[best_testable_key]
        L.append(f"- **Best trusted (TESTABLE) result:** **{bt['version_label']}**, {bt['paychecks_taken']} paycheck(s), net {fmt_money(bt['net_after_fees_usd'])}, median pass {fmt_days(bt['challenge_pass_day_stats']['median_days_to_pass'])} days, worst pass {fmt_days(bt['challenge_pass_day_stats']['worst_days_to_pass'])} days.")
    L.append("- **Need from Anthony:** confirm whether to accept the best-paycheck combination even when its slot size fails the clean-fill trust rule; confirm whether the trailing version should keep the -1.0% stop (this run kept it). No new tests beyond this run; no live change was made.")
    L.append("")
    L.append("## 9. Controls and limits")
    L.append("")
    controls = [
        "Tape: whole 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Entry: ZEC keeper +2.5%/24m, $0.10 push on a $1,000 row, wait 180m, goal/stop/hold as listed per version; ZEC own round-trip spread; paper only.",
        "Exit tests: fixed goals 3%, 5%, 8%, 12% with stop 1.0% and hold 180m; trailing 2% from high with no fixed goal, same stop 1.0% and hold 180m. Stop first on a same-bar tie; trailing running high includes current bar high.",
        "Slots: $100k account; 20 x $5,000 in Step 1; 10 x $10,000 and 4 x $25,000 in Step 2 with the best Step 1 exit. One slot per trade; unused slots stay in cash; never enlarge a trade to fill idle slots.",
        "Tie for next slot: earliest push timestamp; exact tie lower signal_no; exits free slots before entries on the same bar.",
        "Money: challenge +12% before -3% floor, fee $1,000; funded starts at $100,000, principal $100,000, loss line $97,000, payout trigger $124,000, paycheck fixed $12,000, cushion 12%; he keeps 80%; pending at tape end counted as taken.",
        "Depth fills: order qty above 1m bar volume fills at entry bar high / exit bar low; trust rule fixed before run: >=80% clean entry bars, >=80% clean exit bars, mean drag >= -0.05%/trade, else UNTESTED.",
        "Step 1 best is chosen by most paychecks, then net after fees, then faster median pass.",
        "Untested versions show mechanical numbers only; they are not a forecast and not a reason to run them.",
        "No live rule, book, bot, console, Rainforest job, phone push or tier was touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_100k_bigger_goals_rambo.json`, `sequence_zec_100k_bigger_goals_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_100k_bigger_goals_result_v1",
        "kind": "sequence_zec_100k_bigger_goals",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_days": round(tape_days, 4),
        "coin": COIN,
        "entry_rule": "ZEC keeper +2.5% over 24m, $0.10 push on a $1,000 row, wait 180m, ZEC own spread",
        "tier": TIER_100K,
        "stop_pct": STOP * 100.0,
        "hold_min": HOLD,
        "goals_tested_pct": [g * 100.0 for g in GOALS],
        "trailing_tested_pct": TRAIL * 100.0,
        "tie_rule": MS.TIE_RULE,
        "partial_slots_rule": MS.PARTIAL_SLOTS_RULE,
        "trust_rule": {
            "min_clean_entry_pct": MS.TRUST_MIN_CLEAN_ENTRY_PCT,
            "min_clean_exit_pct": MS.TRUST_MIN_CLEAN_EXIT_PCT,
            "max_bad_mean_drag_pct": MS.TRUST_MAX_BAD_DRAG_PCT,
            "note": "Fixed before the run. Versions failing this are marked UNTESTED; mechanical numbers shown but not trusted as forecast.",
        },
        "runs": runs,
        "quarters": quarters,
        "step1_best_key": step1_best_key,
        "overall_best_key": overall_best_key,
        "best_testable_key": best_testable_key,
        "prior_baseline_100k_20x5k_goal1p5": baseline,
        "under_6_weeks_arithmetic": arith,
        "under_6_weeks_arithmetic_best_testable": testable_arith,
        "result": f"Best by paychecks: {ob['version_label']} ({ob['paychecks_taken']} paycheck(s), median pass {fmt_days(ob['challenge_pass_day_stats']['median_days_to_pass'])} days, worst pass {fmt_days(ob['challenge_pass_day_stats']['worst_days_to_pass'])} days, net {fmt_money(ob['net_after_fees_usd'])}, {ob['status']}).",
        "need_from_anthony": "Confirm whether to accept best-paycheck combination if its slot fails clean-fill trust; confirm trailing version keeps -1.0% stop. No live change made.",
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"step1_best={step1_best_key} overall_best={overall_best_key} best_testable={best_testable_key}")
    print(f"arith={arith}")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
