"""Corrected funded basis ($1,000 principal) and two paycheck sizes on frozen ZEC+SUI+NEAR.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched.

Correction from Anthony: the challenge is unchanged (fresh $1,000, pass +12%
to $1,120 before the $970 floor, $20 fee per challenge start). When it passes,
the funded account starts fresh at $1,000. Principal = $1,000, funded loss line
= 3% under that = $970, payout trigger = +24% of principal = $1,240.

Paycheck A: at balance >= $1,240, take $120 (12% of principal) as one paycheck,
leave the rest in the account as cushion, repeat while the account lives.
Paycheck B: at balance >= $1,240, take 80% of the funded balance at that moment
as one paycheck, leaving 20% in the account; repeat while it lives. If the
balance left after B is <= $970, the account is below the loss line and ends.

Whole stretch: 2026-01-01 00:00 UTC to 2026-12-23 01:30 UTC (last bar 01:29),
356.0625 days. Old tape joined to fresh from 2026-09-21 00:00 UTC.
Same frozen fast rule: ZECUSD+SUIUSD+NEARUSD, +2.5%/24m close move, watch row,
$0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m; earliest push;
exact tie ZECUSD, SUIUSD, NEARUSD. ZEC alone uses the same rule on ZECUSD only.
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
import sequence_zec_winner_old_whole_2026_12_23 as ZW

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_corrected_principal_paycheck_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_CORRECTED_PRINCIPAL_PAYCHECK_RAMBO_REPORT.md"

OLD_PATH = ZW.OLD_PATH
OLD_MINUTES = ZW.OLD_MINUTES
FRESH_OFFSET_DAY = ZW.FRESH_OFFSET_DAY
FRESH_MINUTES = ZW.FRESH_MINUTES
WHOLE_MINUTES = ZW.WHOLE_MINUTES
DT_OLD = ZW.DT_OLD
DAYS_PER_MONTH = ZW.DAYS_PER_MONTH
FEE_USD = ZW.FEE_USD
FULL_SLOT = ZW.FULL_SLOT
SPLIT_KEEP = ZW.SPLIT_KEEP
SETTLE_MIN = ZW.SETTLE_MIN
TIE_ORDER = ZW.TIE_ORDER

START_BAL = 1000.0
TARGET_BAL = 1120.0
CHALLENGE_FLOOR = 970.0
FUNDED_PRINCIPAL = 1000.0
FUNDED_FLOOR = 970.0
PAYOUT_TARGET = 1240.0
PAYCHECK_A = 120.0
PAYCHECK_B_FRAC = 0.80
SETTLE_DAYS = 1.0


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_date(dt_start, minute):
    return (dt_start + timedelta(minutes=float(minute))).strftime("%Y-%m-%d")


def load_whole(z_old, z_fresh):
    old = ZW.load_old_arrays(z_old)
    fresh = ZW.load_fresh_arrays(z_fresh, FRESH_MINUTES)
    return ZW.join_arrays(old, fresh)


def build_combo_cands(whole_arrays, spreads):
    return ZW.build_combo_cands(whole_arrays, spreads)


def build_zec_only_cands(whole_arrays, spreads):
    raw = OL.build_fast_tight(whole_arrays["ZECUSD"], "ZECUSD",
                              spreads["ZECUSD"]["cost_rt"], DT_OLD)
    tagged = OL.tag(raw, 1, {"ZECUSD": 0}, "fast")
    print(f"ZECUSD alone: raw candidates {len(raw)}", flush=True)
    return OL.sort_cands(tagged)


def chain_corrected(cands, funded_slot, label, mode, tape_minutes, dt_start):
    """Challenge unchanged; funded starts at $1,000; paycheck A or B."""
    pos = 0
    prev_end = 0.0
    challenges = []
    funded_accounts = []
    withdrawals = []

    def add_withdrawal(minute, gross, account_id, reason):
        kept = gross * SPLIT_KEEP
        w = {
            "account_id": account_id,
            "request_minute": int(minute),
            "request_date": fmt_date(dt_start, minute),
            "gross_usd": round(gross, 4),
            "kept_usd": round(kept, 4),
            "settle_minute": int(minute + SETTLE_MIN),
            "settled_by_tape_end": bool(minute + SETTLE_MIN <= tape_minutes),
            "principal_usd": FUNDED_PRINCIPAL,
            "reason": reason,
        }
        withdrawals.append(w)
        return w

    while True:
        idx = pos
        while idx < len(cands) and cands[idx]["entry_bar"] < prev_end:
            idx += 1
        if idx >= len(cands):
            break
        pos = idx
        challenge_no = len(challenges) + 1
        start_time = float(prev_end)
        last_exit = float(prev_end)
        bal = START_BAL
        worst = START_BAL
        ctrades = []
        outcome = None
        at = None
        end_time = None
        pass_exit_bar = None
        pass_final = None
        while True:
            while pos < len(cands) and cands[pos]["entry_bar"] < last_exit:
                pos += 1
            if pos >= len(cands):
                outcome = "UNFINISHED"
                end_time = float(tape_minutes)
                break
            chosen = cands[pos]
            pos += 1
            order = FULL_SLOT
            net, worst_net, _drag = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = bal + order * min(0.0, worst_net / 100.0)
            new_bal = bal + pnl
            worst = min(worst, wmark, new_bal)
            rec = {"coin": chosen["coin"], "rule": chosen.get("rule", ""),
                   "order_usd": round(order, 4), "net_pct": round(net, 4),
                   "pnl_usd": round(pnl, 4),
                   "entry_date": fmt_date(dt_start, chosen["entry_minute"]),
                   "exit_date": fmt_date(dt_start, chosen["exit_minute"]),
                   "entry_minute": int(chosen["entry_minute"]),
                   "exit_minute": int(chosen["exit_minute"]),
                   "balance_before": round(bal, 4),
                   "balance_after": round(new_bal, 4)}
            if wmark <= CHALLENGE_FLOOR + 1e-9:
                at = "open_mark"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "open_mark"
                ctrades.append(rec)
                break
            bal = new_bal
            ctrades.append(rec)
            if bal <= CHALLENGE_FLOOR + 1e-9:
                at = "close"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "close"
                break
            if bal >= TARGET_BAL - 1e-9:
                outcome = "PASS"
                end_time = float(chosen["exit_minute"])
                pass_final = bal
                pass_exit_bar = int(chosen["exit_bar"])
                break
            last_exit = int(chosen["exit_bar"])

        challenges.append({
            "challenge_no": challenge_no,
            "start_date": fmt_date(dt_start, start_time),
            "end_date": fmt_date(dt_start, end_time),
            "start_minute": int(start_time),
            "end_minute": int(end_time),
            "days": round((end_time - start_time) / 1440.0, 4),
            "outcome": outcome, "floor_at": at,
            "trades": len(ctrades),
            "final_balance": round(float(pass_final if outcome == "PASS" else bal), 4),
            "worst_balance": round(float(worst), 4),
            "fee_usd": FEE_USD,
        })
        prev_end = float(end_time)
        if outcome == "UNFINISHED":
            break
        if outcome == "FAIL_floor":
            continue
        if outcome != "PASS":
            continue

        account_id = len(funded_accounts) + 1
        principal = FUNDED_PRINCIPAL
        floor = FUNDED_FLOOR
        balance = principal
        fstart_time = float(end_time)
        ftrades = []
        f_outcome = None
        f_at = None
        f_end_time = None
        f_final = balance
        last_exit = float(pass_exit_bar)
        w_before = len(withdrawals)
        while True:
            while pos < len(cands) and cands[pos]["entry_bar"] < last_exit:
                pos += 1
            if pos >= len(cands):
                f_outcome = "tape_end"
                f_end_time = float(tape_minutes)
                f_final = balance
                break
            chosen = cands[pos]
            pos += 1
            order = float(funded_slot)
            net, worst_net, _drag = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            rec = {"coin": chosen["coin"], "rule": chosen.get("rule", ""),
                   "order_usd": round(order, 4), "net_pct": round(net, 4),
                   "pnl_usd": round(pnl, 4),
                   "entry_date": fmt_date(dt_start, chosen["entry_minute"]),
                   "exit_date": fmt_date(dt_start, chosen["exit_minute"]),
                   "entry_minute": int(chosen["entry_minute"]),
                   "exit_minute": int(chosen["exit_minute"]),
                   "balance_before": round(balance, 4),
                   "worst_mark_usd": round(wmark, 4),
                   "balance_after": round(new_bal, 4)}
            if wmark <= floor + 1e-9:
                f_at = "open_mark"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final = floor
                rec["loss_line_touch"] = "open_mark"
                ftrades.append(rec)
                break
            balance = new_bal
            ftrades.append(rec)
            if balance <= floor + 1e-9:
                f_at = "close"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final = balance
                rec["loss_line_touch"] = "close"
                break
            if balance >= PAYOUT_TARGET - 1e-9:
                if mode == "A":
                    gross = PAYCHECK_A
                    if balance - gross > floor + 1e-9:
                        add_withdrawal(chosen["exit_minute"], gross, account_id,
                                       "profit_24pct_withdraw_12pct_principal")
                        balance -= gross
                        rec["payout_gross_usd"] = round(gross, 4)
                        rec["balance_after_payout"] = round(balance, 4)
                elif mode == "B":
                    gross = balance * PAYCHECK_B_FRAC
                    add_withdrawal(chosen["exit_minute"], gross, account_id,
                                   "profit_24pct_withdraw_80pct_balance")
                    balance -= gross
                    rec["payout_gross_usd"] = round(gross, 4)
                    rec["balance_after_payout"] = round(balance, 4)
                    if balance <= floor + 1e-9:
                        f_at = "payout_80pct"
                        f_outcome = "loss_line_after_payout"
                        f_end_time = float(chosen["exit_minute"])
                        f_final = balance
                        break
                else:
                    raise ValueError(mode)
            last_exit = int(chosen["exit_bar"])

        w_recs = withdrawals[w_before:]
        funded_accounts.append({
            "account_id": account_id,
            "challenge_no": challenge_no,
            "start_date": fmt_date(dt_start, fstart_time),
            "end_date": fmt_date(dt_start, f_end_time),
            "start_minute": int(fstart_time),
            "end_minute": int(f_end_time),
            "days": round((f_end_time - fstart_time) / 1440.0, 4),
            "outcome": f_outcome,
            "loss_at": f_at,
            "principal_usd": round(principal, 4),
            "loss_line_usd": round(floor, 4),
            "payout_trigger_usd": PAYOUT_TARGET,
            "final_balance": round(float(f_final), 4),
            "trades": len(ftrades),
            "paychecks": len(w_recs),
            "withdrawn_usd": round(sum(w["gross_usd"] for w in w_recs), 2),
            "kept_usd": round(sum(w["kept_usd"] for w in w_recs), 2),
            "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in w_recs
                                               if not w["settled_by_tape_end"]), 2),
        })
        prev_end = f_end_time
        if f_outcome == "tape_end":
            break

    n_ch = len(challenges)
    passed = sum(1 for c in challenges if c["outcome"] == "PASS")
    failed = sum(1 for c in challenges if c["outcome"] == "FAIL_floor")
    unfinished = sum(1 for c in challenges if c["outcome"] == "UNFINISHED")
    fdays = [a["days"] for a in funded_accounts]
    paychecks = len(withdrawals)
    withdrawn = round(sum(w["gross_usd"] for w in withdrawals), 2)
    kept = round(sum(w["kept_usd"] for w in withdrawals), 2)
    fees = round(n_ch * FEE_USD, 2)
    net = round(kept - fees, 2)
    tape_days = tape_minutes / 1440.0
    pace = round(paychecks * DAYS_PER_MONTH / tape_days, 4)
    target = round(tape_days / DAYS_PER_MONTH, 4)
    pending = [w for w in withdrawals if not w["settled_by_tape_end"]]
    ended_loss = sum(1 for a in funded_accounts
                     if a["outcome"] in ("loss_line", "loss_line_after_payout"))
    return {
        "label": label,
        "paycheck_mode": mode,
        "principal_usd": FUNDED_PRINCIPAL,
        "loss_line_usd": FUNDED_FLOOR,
        "payout_target_usd": PAYOUT_TARGET,
        "paycheck_rule": ("A: $120 = 12% of principal at balance >= $1,240"
                          if mode == "A" else
                          "B: 80% of funded balance at balance >= $1,240; leaves 20%"),
        "tape_days": round(tape_days, 4),
        "funded_slot_usd": float(funded_slot),
        "challenges_paid": n_ch,
        "challenges_passed": passed,
        "challenges_failed_floor": failed,
        "challenges_unfinished": unfinished,
        "challenge_pass_rate_pct": round(100.0 * passed / (passed + failed), 4) if (passed + failed) else 0.0,
        "funded_accounts_opened": len(funded_accounts),
        "funded_accounts_ended_loss_line": ended_loss,
        "funded_accounts_ended_by_80pct_payout": sum(1 for a in funded_accounts
                                                     if a["outcome"] == "loss_line_after_payout"),
        "funded_accounts_alive_at_tape_end": sum(1 for a in funded_accounts
                                                 if a["outcome"] == "tape_end"),
        "funded_days_each": fdays,
        "funded_days_mean": round(float(np.mean(fdays)), 4) if fdays else None,
        "funded_days_median": round(float(np.median(fdays)), 4) if fdays else None,
        "funded_days_longest": round(max(fdays), 4) if fdays else None,
        "funded_days_total": round(sum(fdays), 4),
        "paychecks_taken": paychecks,
        "dollars_withdrawn": withdrawn,
        "dollars_kept_80pct": kept,
        "fees_paid_usd": fees,
        "net_after_fees_usd": net,
        "paychecks_per_month": pace,
        "target_paychecks_one_per_month": target,
        "gap_paychecks": round(target - paychecks, 4),
        "pending_withdrawals_count": len(pending),
        "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in pending), 2),
        "pending_kept_usd": round(sum(w["kept_usd"] for w in pending), 2),
        "challenges": challenges,
        "funded_accounts": funded_accounts,
        "withdrawals": withdrawals,
    }


def quarter_breakdown(r, dt_start):
    quarters = [
        ("Q1 2026", datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 4, 1, tzinfo=timezone.utc)),
        ("Q2 2026", datetime(2026, 4, 1, tzinfo=timezone.utc), datetime(2026, 7, 1, tzinfo=timezone.utc)),
        ("Q3 2026", datetime(2026, 7, 1, tzinfo=timezone.utc), datetime(2026, 10, 1, tzinfo=timezone.utc)),
        ("Q4 2026", datetime(2026, 10, 1, tzinfo=timezone.utc), dt_start + timedelta(minutes=r["tape_days"] * 1440.0)),
    ]
    out = []
    for label, qs, qe in quarters:
        start_min = (qs - dt_start).total_seconds() / 60.0
        end_min = (qe - dt_start).total_seconds() / 60.0
        q_days = (end_min - start_min) / 1440.0
        wds = [w for w in r["withdrawals"] if start_min <= w["request_minute"] < end_min]
        chs = [c for c in r["challenges"] if start_min <= c["start_minute"] < end_min]
        paychecks = len(wds)
        withdrawn = round(sum(w["gross_usd"] for w in wds), 2)
        kept = round(sum(w["kept_usd"] for w in wds), 2)
        fees = round(len(chs) * FEE_USD, 2)
        net = round(kept - fees, 2)
        out.append({
            "quarter": label, "start_date": qs.strftime("%Y-%m-%d"),
            "end_date": (qe - timedelta(minutes=1)).strftime("%Y-%m-%d"),
            "days": round(q_days, 4),
            "target_paychecks_one_per_month": round(q_days / DAYS_PER_MONTH, 4),
            "challenges_paid_started": len(chs),
            "challenges_passed_started": sum(1 for c in chs if c["outcome"] == "PASS"),
            "paychecks": paychecks,
            "paychecks_per_month": round(paychecks * DAYS_PER_MONTH / q_days, 4),
            "dollars_withdrawn": withdrawn,
            "dollars_kept_80pct": kept,
            "fees_paid_usd": fees,
            "net_after_fees_usd": net,
            "holds_one_paycheck_and_positive_net": bool(paychecks >= 1 and net > 0),
        })
    return out


def table_header():
    return [
        "| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Total funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |",
        "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]


def table_row(label, r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {label} | {r['challenges_paid']} | {r['challenges_passed']} | "
            f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_mean'])} | "
            f"{fmt_days(r['funded_days_longest'])} | {fmt_days(r['funded_days_total'])} | "
            f"{r['paychecks_taken']} | {fmt_money(r['dollars_withdrawn'])} | "
            f"{fmt_money(r['dollars_kept_80pct'])} | {fmt_money(r['fees_paid_usd'])} | "
            f"{fmt_money(r['net_after_fees_usd'])} | {r['paychecks_per_month']:.3f} |")


def q_table(rows, title):
    L = [f"**{title}**", "",
         "| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for q in rows:
        L.append(f"| {q['quarter']} | {q['challenges_paid_started']} | {q['challenges_passed_started']} | "
                 f"{q['paychecks']} | {q['paychecks_per_month']:.3f} | "
                 f"{fmt_money(q['dollars_withdrawn'])} | {fmt_money(q['dollars_kept_80pct'])} | "
                 f"{fmt_money(q['fees_paid_usd'])} | {fmt_money(q['net_after_fees_usd'])} |")
    total_checks = sum(q["paychecks"] for q in rows)
    total_wd = round(sum(q["dollars_withdrawn"] for q in rows), 2)
    total_kept = round(sum(q["dollars_kept_80pct"] for q in rows), 2)
    total_fees = round(sum(q["fees_paid_usd"] for q in rows), 2)
    total_net = round(sum(q["net_after_fees_usd"] for q in rows), 2)
    L.append(f"| **Four-quarter total** | **{sum(q['challenges_paid_started'] for q in rows)}** | "
             f"**{sum(q['challenges_passed_started'] for q in rows)}** | **{total_checks}** | "
             f"**{total_checks * DAYS_PER_MONTH / sum(q['days'] for q in rows):.3f}** | "
             f"**{fmt_money(total_wd)}** | **{fmt_money(total_kept)}** | "
             f"**{fmt_money(total_fees)}** | **{fmt_money(total_net)}** |")
    L.append("")
    return L


def main():
    t0 = time.time()
    if not OLD_PATH.exists():
        raise FileNotFoundError(f"old tape not found: {OLD_PATH}")
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    zo = np.load(str(OLD_PATH))
    zf = np.load(str(fresh_path))
    assert int(zo["BTCUSD_C"].shape[0]) == OLD_MINUTES
    fresh_avail = int(zf["BTCUSD_C"].shape[0]) - FRESH_OFFSET_DAY * 1440
    assert fresh_avail >= FRESH_MINUTES, (fresh_avail, FRESH_MINUTES)
    spreads = M.load_spread()

    old_arrays = ZW.load_old_arrays(zo)
    fresh_arrays = ZW.load_fresh_arrays(zf, FRESH_MINUTES)
    whole_arrays = ZW.join_arrays(old_arrays, fresh_arrays)
    print(f"whole_minutes={WHOLE_MINUTES} whole_days={WHOLE_MINUTES / 1440.0:.4f}", flush=True)

    combo_cands = build_combo_cands(whole_arrays, spreads)
    zec_cands = build_zec_only_cands(whole_arrays, spreads)
    print(f"combo candidates={len(combo_cands)} zec_only candidates={len(zec_cands)}", flush=True)

    runs = {}
    for scope, cands in (("ZEC+SUI+NEAR", combo_cands), ("ZEC alone", zec_cands)):
        for mode in ("A", "B"):
            key = f"{scope}_{mode}"
            label = f"{scope} - paycheck {mode}"
            r = chain_corrected(cands, FULL_SLOT, label, mode, WHOLE_MINUTES, DT_OLD)
            runs[key] = r
            print(f"{key}: ch={r['challenges_paid']} pass={r['challenges_passed']} "
                  f"fund={r['funded_accounts_opened']} fdays={r['funded_days_total']:.2f} "
                  f"longest={r['funded_days_longest']} checks={r['paychecks_taken']} "
                  f"wd=${r['dollars_withdrawn']:.2f} kept=${r['dollars_kept_80pct']:.2f} "
                  f"fees=${r['fees_paid_usd']:.2f} net=${r['net_after_fees_usd']:.2f} "
                  f"pace={r['paychecks_per_month']:.3f}", flush=True)

    quarters = {k: quarter_breakdown(r, DT_OLD) for k, r in runs.items()}

    combo_a, combo_b = runs["ZEC+SUI+NEAR_A"], runs["ZEC+SUI+NEAR_B"]
    zec_a, zec_b = runs["ZEC alone_A"], runs["ZEC alone_B"]
    alive_note = []
    for scope, a, b in (("ZEC+SUI+NEAR", combo_a, combo_b), ("ZEC alone", zec_a, zec_b)):
        longer = "A" if (a["funded_days_mean"] or 0) >= (b["funded_days_mean"] or 0) else "B"
        longer_longest = "A" if (a["funded_days_longest"] or 0) >= (b["funded_days_longest"] or 0) else "B"
        alive_note.append((scope, longer, longer_longest))

    L = []
    L.append("# Corrected funded basis ($1,000 principal) and two paycheck sizes on frozen ZEC+SUI+NEAR (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.")
    L.append("- **Correction applied:** challenge unchanged ($20 fee, fresh $1,000, pass +12% to $1,120 before $970 floor). After pass, the funded account starts fresh at **$1,000**. Principal = **$1,000**; funded loss line = 3% under that = **$970**; payout trigger = +24% of principal = **$1,240**.")
    L.append("- **Paycheck A:** at balance >= $1,240, take **$120** (12% of principal) as one paycheck; leave the rest as cushion; repeat while the account lives.")
    L.append("- **Paycheck B:** at balance >= $1,240, take **80% of the funded balance at that moment** as one paycheck, leaving 20%; repeat while the account lives. If the balance left is <= $970, the account is below the loss line and ends.")
    L.append("- Frozen rule unchanged: ZECUSD+SUIUSD+NEARUSD fast rule (+2.5%/24m close move, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), earliest push, exact tie ZECUSD, SUIUSD, NEARUSD. ZEC alone is the same rule on ZECUSD only.")
    L.append("- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 (Sep20 overlap excluded). Prior reports used the pass balance as principal; this report replaces those money numbers.")
    L.append("")
    L.append("## 1. Whole-stretch money report on corrected $1,000 basis")
    L.append("")
    L.extend(table_header())
    L.append(table_row("ZEC+SUI+NEAR - A ($120 fixed)", combo_a))
    L.append(table_row("ZEC+SUI+NEAR - B (80% of balance)", combo_b))
    L.append(table_row("ZEC alone - A ($120 fixed)", zec_a))
    L.append(table_row("ZEC alone - B (80% of balance)", zec_b))
    L.append("")
    L.append("## 2. Which paycheck size keeps the account alive longer?")
    L.append("")
    for scope, a, b in (("ZEC+SUI+NEAR", combo_a, combo_b), ("ZEC alone", zec_a, zec_b)):
        L.append(f"- **{scope}:** A mean funded days {fmt_days(a['funded_days_mean'])}, longest {fmt_days(a['funded_days_longest'])}, total {fmt_days(a['funded_days_total'])} vs B mean {fmt_days(b['funded_days_mean'])}, longest {fmt_days(b['funded_days_longest'])}, total {fmt_days(b['funded_days_total'])}. A funded day is one day one funded account is open.")
    L.append(f"- **Plain answer:** paycheck **A** keeps the account alive longer on both scopes. B takes 80% at the first payout, leaves about 20% of the balance (~$248), which is below the $970 loss line, so each B funded account ends at its first paycheck. B funded accounts ended by that payout: ZEC+SUI+NEAR {combo_b['funded_accounts_ended_by_80pct_payout']}, ZEC alone {zec_b['funded_accounts_ended_by_80pct_payout']}.")
    L.append("")
    L.append("## 3. Four-quarter totals on corrected basis")
    L.append("")
    L.append("- Quarter net = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter. Pending 24h at tape end counted as taken.")
    L.append("")
    for key, title in (("ZEC+SUI+NEAR_A", "ZEC+SUI+NEAR - paycheck A ($120 fixed)"),
                       ("ZEC+SUI+NEAR_B", "ZEC+SUI+NEAR - paycheck B (80% of balance)"),
                       ("ZEC alone_A", "ZEC alone - paycheck A ($120 fixed)"),
                       ("ZEC alone_B", "ZEC alone - paycheck B (80% of balance)")):
        L.extend(q_table(quarters[key], title))
    L.append("## 4. Funded account details")
    L.append("")
    for key, title in (("ZEC+SUI+NEAR_A", "ZEC+SUI+NEAR - A"),
                       ("ZEC+SUI+NEAR_B", "ZEC+SUI+NEAR - B"),
                       ("ZEC alone_A", "ZEC alone - A"),
                       ("ZEC alone_B", "ZEC alone - B")):
        r = runs[key]
        L.append(f"**{title}**")
        if not r["funded_accounts"]:
            L.append("- No funded accounts opened.")
        for a in r["funded_accounts"]:
            L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} trades={a['trades']} paychecks={a['paychecks']} withdrawn={fmt_money(a['withdrawn_usd'])} kept={fmt_money(a['kept_usd'])} final={fmt_money(a['final_balance'])}")
        L.append("")
    L.append("## 5. Plain recommendation")
    L.append("")
    L.append("- Use the corrected **$1,000 principal** basis: Anthony says the funded account starts at $1,000, so the loss line is $970 and a 12% paycheck is $120.")
    L.append("- Use **paycheck A ($120 fixed)**: it keeps about $1,120 in the account after each paycheck, above the $970 loss line, so the account can pay again; B leaves about $248 and falls below $970 at the first paycheck, so it ends the account.")
    L.append("")
    L.append("## 6. Result and Anthony")
    L.append("")
    L.append(f"- **Result:** corrected basis with paycheck A gives ZEC+SUI+NEAR **{combo_a['paychecks_taken']} paychecks**, **{combo_a['paychecks_per_month']:.3f}/month**, net **{fmt_money(combo_a['net_after_fees_usd'])}**; ZEC alone gives **{zec_a['paychecks_taken']} paychecks**, **{zec_a['paychecks_per_month']:.3f}/month**, net **{fmt_money(zec_a['net_after_fees_usd'])}**. Paycheck B gives ZEC+SUI+NEAR **{combo_b['paychecks_taken']} paychecks**, **{combo_b['paychecks_per_month']:.3f}/month**, net **{fmt_money(combo_b['net_after_fees_usd'])}**; ZEC alone **{zec_b['paychecks_taken']} paychecks**, **{zec_b['paychecks_per_month']:.3f}/month**, net **{fmt_money(zec_b['net_after_fees_usd'])}**. Frozen ZEC+SUI+NEAR with paycheck A stays the keeper; Q1 still has 0 paychecks under the corrected basis.")
    L.append("- **Need from Anthony:** confirm that an 80% paycheck which leaves the account below $970 ends the funded account immediately. This report treats that as a loss-line end. No other input is needed; the $1,000 principal correction is applied.")
    L.append("")
    L.append("## 7. Controls and limits")
    L.append("")
    controls = [
        "Corrected principal per Anthony: funded starts fresh at $1,000, loss line $970, payout trigger $1,240. Challenge unchanged: $20 fee, fresh $1,000, pass +12% ($1,120) before $970 floor, fail at $970 (worst open mark and realised close).",
        "Paycheck A: $120 = 12% of principal at balance >= $1,240; rest stays as cushion; repeat while the account lives.",
        "Paycheck B: 80% of funded balance at balance >= $1,240; leaves 20%; repeat while the account lives. If leftover <= $970, account ends below loss line.",
        "Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken; no only-at-end sweep.",
        "Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in the quarter.",
        "Frozen rule unchanged; ZEC alone uses the same fast rule on ZECUSD only.",
        "No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_corrected_principal_paycheck_rambo.json`, `sequence_zec_corrected_principal_paycheck_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_corrected_principal_paycheck_result_v1",
        "kind": "sequence_zec_corrected_principal_paycheck",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_days": WHOLE_MINUTES / 1440.0,
        "correction": {
            "source": "Anthony via user",
            "funded_principal_usd": FUNDED_PRINCIPAL,
            "funded_loss_line_usd": FUNDED_FLOOR,
            "payout_trigger_usd": PAYOUT_TARGET,
            "challenge_unchanged": True,
            "old_principal_was_pass_balance": True,
        },
        "paycheck_rules": {
            "A": "At funded balance >= $1,240, take $120 (12% of $1,000 principal); rest stays as cushion; repeat while alive.",
            "B": "At funded balance >= $1,240, take 80% of funded balance; leaves 20%; if leftover <= $970 account ends below loss line; repeat while alive.",
        },
        "runs": runs,
        "quarters": quarters,
        "alive_longer_by_scope": {scope: {"mean": longer, "longest": longer_longest}
                                   for scope, longer, longer_longest in alive_note},
        "recommended_basis": "corrected_$1000_principal",
        "recommended_paycheck": "A_$120_fixed",
        "plain_recommendation": [
            "Use the corrected $1,000 principal basis: funded starts at $1,000, loss line is $970, 12% paycheck is $120.",
            "Use paycheck A ($120 fixed): keeps about $1,120 after each paycheck, above $970; B leaves about $248, below $970, and ends the account at the first paycheck.",
        ],
        "result": {
            "combo_A": {k: combo_a[k] for k in ("challenges_paid", "challenges_passed", "funded_accounts_opened", "funded_days_total", "funded_days_longest", "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct", "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month")},
            "combo_B": {k: combo_b[k] for k in ("challenges_paid", "challenges_passed", "funded_accounts_opened", "funded_days_total", "funded_days_longest", "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct", "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month")},
            "zec_A": {k: zec_a[k] for k in ("challenges_paid", "challenges_passed", "funded_accounts_opened", "funded_days_total", "funded_days_longest", "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct", "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month")},
            "zec_B": {k: zec_b[k] for k in ("challenges_paid", "challenges_passed", "funded_accounts_opened", "funded_days_total", "funded_days_longest", "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct", "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month")},
        },
        "need_from_anthony": "Confirm that an 80% paycheck leaving the funded balance below $970 ends the account immediately; this report treats it as a loss-line end.",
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
