"""Frozen ZEC+SUI+NEAR winner: old tape, whole stretch, and quarters.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched.

Frozen winner from 63c5d68:
  * ZECUSD + SUIUSD + NEARUSD, fast rule, earliest push takes the slot,
    exact tie order ZECUSD, SUIUSD, NEARUSD.
  * Challenge: $20 fee each start; fresh $1,000; pass +12% ($1,120) before
    $970 floor; fail at $970 (worst open mark and realised close); pass opens
    funded at pass balance. Funded loss line is 3% under funded starting
    balance. Funded payout rule: compound to +24% of principal, withdraw
    12% of principal as one paycheck, keep 12% cushion, repeat while alive.
    Each withdrawal is one paycheck; gross leaves balance; he keeps 80%;
    24h settlement tracked; no only-at-end sweep.
  * Whole stretch: 2026-01-01 00:00 UTC to 2026-12-23 01:30 UTC (last bar
    01:29), old 263-day tape joined directly to the fresh tape starting
    2026-09-21 00:00 UTC (the Sep 20 overlap day is excluded).
  * Quarter view: bucket the single continuous whole-stretch run by calendar
    quarter. Net per quarter = kept 80% from paychecks requested in that
    quarter minus $20 fees for challenges started in that quarter. A quarter
    holds here if it has at least one paycheck and positive net after fees.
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

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_winner_old_whole_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_WINNER_OLD_WHOLE_RAMBO_REPORT.md"
FRESH_JSON = HERE / "sweep_out" / "sequence_fresh_zec_funded_rule_rambo.json"

OLD_PATH = HERE / "race_bars_back.npz"
OLD_MINUTES = 263 * 1440
DT_OLD = datetime(2026, 1, 1, tzinfo=timezone.utc)
FRESH_OFFSET_DAY = 1
FRESH_MINUTES = 134010
DT_FRESH = datetime(2026, 9, 21, tzinfo=timezone.utc)
WHOLE_MINUTES = OLD_MINUTES + FRESH_MINUTES
DAYS_PER_MONTH = 30.4375

START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
FEE_USD = 20.0
FULL_SLOT = 1000.0
FUNDED_LOSS_FRAC = 0.03
PAYOUT_TARGET_FRAC = 0.24
PAYOUT_WITHDRAW_FRAC = 0.12
SPLIT_KEEP = 0.80
SETTLE_MIN = 1440
TIE_ORDER = ["ZECUSD", "SUIUSD", "NEARUSD"]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_date(dt_start, minute):
    return (dt_start + timedelta(minutes=float(minute))).strftime("%Y-%m-%d")


def load_fresh_arrays(z, fresh_minutes):
    out = {}
    for c in TIE_ORDER:
        arr = M.load_coin_slice(z, c, FRESH_OFFSET_DAY,
                                math.ceil(fresh_minutes / 1440))
        out[c] = OL.trim_arr(arr, fresh_minutes)
    return out


def load_old_arrays(z):
    out = {}
    for c in TIE_ORDER:
        out[c] = M.load_coin_slice(z, c, 0, 263)
    return out


def join_arrays(old_arr, fresh_arr):
    out = {}
    for c in TIE_ORDER:
        joined = {}
        for k in old_arr[c]:
            joined[k] = np.concatenate([old_arr[c][k], fresh_arr[c][k]])
        out[c] = joined
    return out


def build_combo_cands(arrays, spreads):
    combo = []
    for c in TIE_ORDER:
        rank = TIE_ORDER.index(c)
        raw = OL.build_fast_tight(arrays[c], c, spreads[c]["cost_rt"], DT_OLD)
        tagged = OL.tag(raw, 1 + rank, {c: rank}, "fast")
        print(f"{c}: raw candidates {len(raw)}", flush=True)
        combo.extend(tagged)
    return OL.sort_cands(combo)


def chain_rule(cands, funded_slot, label, tape_minutes, dt_start):
    """One sequential life: challenge -> funded -> loss line -> new challenge."""
    pos = 0
    prev_end = 0.0
    challenges = []
    funded_accounts = []
    withdrawals = []

    def add_withdrawal(minute, gross, account_id, principal):
        kept = gross * SPLIT_KEEP
        w = {
            "account_id": account_id,
            "request_minute": int(minute),
            "request_date": fmt_date(dt_start, minute),
            "gross_usd": round(gross, 4),
            "kept_usd": round(kept, 4),
            "settle_minute": int(minute + SETTLE_MIN),
            "settled_by_tape_end": bool(minute + SETTLE_MIN <= tape_minutes),
            "principal_usd": round(principal, 4),
            "reason": "profit_24pct_withdraw_12pct",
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
            if wmark <= FLOOR_BAL + 1e-9:
                at = "open_mark"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "open_mark"
                ctrades.append(rec)
                break
            bal = new_bal
            ctrades.append(rec)
            if bal <= FLOOR_BAL + 1e-9:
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
        principal = float(pass_final)
        floor = principal * (1.0 - FUNDED_LOSS_FRAC)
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
            if balance >= principal * (1.0 + PAYOUT_TARGET_FRAC) - 1e-9:
                gross = principal * PAYOUT_WITHDRAW_FRAC
                if balance - gross > floor:
                    add_withdrawal(chosen["exit_minute"], gross, account_id, principal)
                    balance -= gross
                    rec["payout_gross_usd"] = round(gross, 4)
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
    return {
        "label": label,
        "tape_days": round(tape_days, 4),
        "funded_slot_usd": float(funded_slot),
        "challenges_paid": n_ch,
        "challenges_passed": passed,
        "challenges_failed_floor": failed,
        "challenges_unfinished": unfinished,
        "challenge_pass_rate_pct": round(100.0 * passed / (passed + failed), 4) if (passed + failed) else 0.0,
        "funded_accounts_opened": len(funded_accounts),
        "funded_accounts_ended_loss_line": sum(1 for a in funded_accounts if a["outcome"] == "loss_line"),
        "funded_accounts_alive_at_tape_end": sum(1 for a in funded_accounts if a["outcome"] == "tape_end"),
        "funded_days_each": fdays,
        "funded_days_mean": round(float(np.mean(fdays)), 4) if fdays else None,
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


def quarter_breakdown(whole, dt_start):
    quarters = [
        ("Q1 2026", datetime(2026, 1, 1, tzinfo=timezone.utc),
         datetime(2026, 4, 1, tzinfo=timezone.utc)),
        ("Q2 2026", datetime(2026, 4, 1, tzinfo=timezone.utc),
         datetime(2026, 7, 1, tzinfo=timezone.utc)),
        ("Q3 2026", datetime(2026, 7, 1, tzinfo=timezone.utc),
         datetime(2026, 10, 1, tzinfo=timezone.utc)),
        ("Q4 2026", datetime(2026, 10, 1, tzinfo=timezone.utc),
         dt_start + timedelta(minutes=whole["tape_days"] * 1440.0)),
    ]
    out = []
    for label, qs, qe in quarters:
        start_min = (qs - dt_start).total_seconds() / 60.0
        end_min = (qe - dt_start).total_seconds() / 60.0
        q_days = (end_min - start_min) / 1440.0
        wds = [w for w in whole["withdrawals"]
               if start_min <= w["request_minute"] < end_min]
        chs = [c for c in whole["challenges"]
               if start_min <= c["start_minute"] < end_min]
        paychecks = len(wds)
        withdrawn = round(sum(w["gross_usd"] for w in wds), 2)
        kept = round(sum(w["kept_usd"] for w in wds), 2)
        fees = round(len(chs) * FEE_USD, 2)
        net = round(kept - fees, 2)
        out.append({
            "quarter": label,
            "start_date": qs.strftime("%Y-%m-%d"),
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
        "| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |",
        "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]


def table_row(label, r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {label} | {r['challenges_paid']} | {r['challenges_passed']} | "
            f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_mean'])} | "
            f"{fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
            f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
            f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
            f"{r['paychecks_per_month']:.3f} |")


def slim(r):
    return {k: v for k, v in r.items()}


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

    old_arrays = load_old_arrays(zo)
    fresh_arrays = load_fresh_arrays(zf, FRESH_MINUTES)
    whole_arrays = join_arrays(old_arrays, fresh_arrays)
    print(f"old_minutes={OLD_MINUTES} fresh_minutes={FRESH_MINUTES} whole_minutes={WHOLE_MINUTES} "
          f"whole_days={WHOLE_MINUTES / 1440.0:.4f}", flush=True)
    for c in TIE_ORDER:
        print(f"valid share old {c}: {float(old_arrays[c]['valid'].mean()):.4f}; "
              f"fresh: {float(fresh_arrays[c]['valid'].mean()):.4f}; "
              f"whole: {float(whole_arrays[c]['valid'].mean()):.4f}", flush=True)

    old_cands = build_combo_cands(old_arrays, spreads)
    whole_cands = build_combo_cands(whole_arrays, spreads)
    print(f"old combo candidates={len(old_cands)} whole combo candidates={len(whole_cands)}", flush=True)

    old = chain_rule(old_cands, FULL_SLOT,
                     "ZECUSD + SUIUSD + NEARUSD (old 263d)", OLD_MINUTES, DT_OLD)
    whole = chain_rule(whole_cands, FULL_SLOT,
                       "ZECUSD + SUIUSD + NEARUSD (whole 356d)", WHOLE_MINUTES, DT_OLD)
    for name, r in (("OLD", old), ("WHOLE", whole)):
        print(f"{name}: ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} fdays={r['funded_days_each']} "
              f"checks={r['paychecks_taken']} wd=${r['dollars_withdrawn']:.2f} "
              f"kept=${r['dollars_kept_80pct']:.2f} fees=${r['fees_paid_usd']:.2f} "
              f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f}", flush=True)

    quarters = quarter_breakdown(whole, DT_OLD)
    for q in quarters:
        print(f"{q['quarter']}: days={q['days']:.2f} checks={q['paychecks']} "
              f"pace={q['paychecks_per_month']:.3f} wd=${q['dollars_withdrawn']:.2f} "
              f"kept=${q['dollars_kept_80pct']:.2f} fees=${q['fees_paid_usd']:.2f} "
              f"net=${q['net_after_fees_usd']:.2f} holds={q['holds_one_paycheck_and_positive_net']}",
              flush=True)

    fresh_ref = None
    if FRESH_JSON.exists():
        prior = json.loads(FRESH_JSON.read_text(encoding="utf-8"))
        fresh_ref = prior.get("zec_sui_near")
    quarter_holds = sum(1 for q in quarters if q["holds_one_paycheck_and_positive_net"])
    failed_quarters = [q["quarter"] for q in quarters if not q["holds_one_paycheck_and_positive_net"]]
    total_checks = whole["paychecks_taken"]
    top_acct = max(whole["funded_accounts"],
                   key=lambda a: a["paychecks"], default=None)
    top_share = (100.0 * top_acct["paychecks"] / total_checks) if (top_acct and total_checks) else None
    fresh_top_share = None
    if fresh_ref and fresh_ref.get("paychecks_taken"):
        fa = max(fresh_ref["funded_accounts"], key=lambda a: a["paychecks"])
        fresh_top_share = 100.0 * fa["paychecks"] / fresh_ref["paychecks_taken"]

    old_holds = bool(old["paychecks_taken"] > 0 and old["net_after_fees_usd"] > 0)
    whole_holds = bool(whole["paychecks_taken"] > 0 and whole["net_after_fees_usd"] > 0)
    holds_both = old_holds and whole_holds

    L = []
    L.append("# Frozen ZEC+SUI+NEAR winner: old tape, whole stretch, and quarters (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.")
    L.append(f"- Frozen winner from `63c5d68`: **ZECUSD + SUIUSD + NEARUSD**, fast rule (+2.5%/24m close move, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), one position, earliest push takes the slot, exact tie order ZECUSD, SUIUSD, NEARUSD.")
    L.append("- Funded rule: $20 fee each challenge start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal (pass balance), withdraw 12% of principal as one paycheck, keep 12% cushion, repeat. Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.")
    L.append(f"- Tapes: old `race_bars_back.npz` 2026-01-01 00:00 to 2026-09-21 00:00 UTC (**263 days**). Fresh `{fresh_path.name}` slice 2026-09-21 00:00 to 2026-12-23 01:30 UTC (**93.0625 days**; Sep 20 overlap day excluded; last bar 01:29). Whole = old joined directly to fresh, 2026-01-01 00:00 to 2026-12-23 01:30 UTC (**{whole['tape_days']:.4f} days**).")
    L.append("")
    L.append("## 1. Old tape (2026-01-01..2026-09-20, 263 days)")
    L.append("")
    L.extend(table_header())
    L.append(table_row("ZECUSD + SUIUSD + NEARUSD (old)", old))
    L.append("")
    L.append(f"- Challenge pass rate {old['challenge_pass_rate_pct']:.2f}% ({old['challenges_passed']}/{old['challenges_passed'] + old['challenges_failed_floor']} completed); funded accounts ended by loss line {old['funded_accounts_ended_loss_line']}, alive at tape end {old['funded_accounts_alive_at_tape_end']}; pending 24h withdrawals {old['pending_withdrawals_count']} (gross {fmt_money(old['pending_withdrawn_usd'])}, kept {fmt_money(old['pending_kept_usd'])}).")
    L.append("")
    L.append("## 2. Whole stretch as one continuous run (2026-01-01..2026-12-23, 356.06 days)")
    L.append("")
    L.extend(table_header())
    L.append(table_row("ZECUSD + SUIUSD + NEARUSD (whole)", whole))
    if fresh_ref:
        L.append(table_row("Fresh-only reference (63c5d68)", fresh_ref))
    L.append("")
    L.append(f"- Challenge pass rate {whole['challenge_pass_rate_pct']:.2f}% ({whole['challenges_passed']}/{whole['challenges_passed'] + whole['challenges_failed_floor']} completed); funded accounts ended by loss line {whole['funded_accounts_ended_loss_line']}, alive at tape end {whole['funded_accounts_alive_at_tape_end']}; pending 24h withdrawals {whole['pending_withdrawals_count']} (gross {fmt_money(whole['pending_withdrawn_usd'])}, kept {fmt_money(whole['pending_kept_usd'])}).")
    L.append("")
    L.append("## 3. Quarter-by-quarter from the continuous whole run")
    L.append("")
    L.append("- Calendar quarters. Net per quarter = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter. A quarter holds here if it has at least one paycheck and positive net after fees.")
    L.append("")
    L.append("| Quarter | Dates | Days | Challenges started | Passes | Paychecks | Target paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Holds? |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for q in quarters:
        L.append(f"| {q['quarter']} | {q['start_date']}..{q['end_date']} | {q['days']:.2f} | "
                 f"{q['challenges_paid_started']} | {q['challenges_passed_started']} | {q['paychecks']} | "
                 f"{q['target_paychecks_one_per_month']:.2f} | {q['paychecks_per_month']:.3f} | "
                 f"{fmt_money(q['dollars_withdrawn'])} | {fmt_money(q['dollars_kept_80pct'])} | "
                 f"{fmt_money(q['fees_paid_usd'])} | {fmt_money(q['net_after_fees_usd'])} | "
                 f"{'YES' if q['holds_one_paycheck_and_positive_net'] else 'NO'} |")
    L.append("")
    L.append(f"- **Quarter holds:** {quarter_holds}/4. Failed quarters: {', '.join(failed_quarters) if failed_quarters else 'none'}.")
    L.append("")
    L.append("## 4. Does the winner hold, or is fresh one lucky funded account?")
    L.append("")
    L.append(f"- Old tape: **{'HOLDS' if old_holds else 'DOES NOT HOLD'}** — {old['challenges_passed']} passes in {old['challenges_paid']} challenges, {old['paychecks_taken']} paychecks = {old['paychecks_per_month']:.3f}/month, net {fmt_money(old['net_after_fees_usd'])}.")
    L.append(f"- Whole stretch: **{'HOLDS' if whole_holds else 'DOES NOT HOLD'}** — {whole['challenges_passed']} passes in {whole['challenges_paid']} challenges, {whole['paychecks_taken']} paychecks = {whole['paychecks_per_month']:.3f}/month, net {fmt_money(whole['net_after_fees_usd'])}.")
    if fresh_ref:
        L.append(f"- Fresh-only: {fresh_ref['paychecks_taken']} paychecks = {fresh_ref['paychecks_per_month']:.3f}/month, net {fmt_money(fresh_ref['net_after_fees_usd'])}; one funded account made {max(a['paychecks'] for a in fresh_ref['funded_accounts'])} of {fresh_ref['paychecks_taken']} paychecks ({fresh_top_share:.1f}%).")
    if top_acct and top_share is not None:
        L.append(f"- Whole-stretch payout concentration: largest funded account (#{top_acct['account_id']}) made {top_acct['paychecks']} of {total_checks} paychecks ({top_share:.1f}%).")
    if holds_both:
        plain = "The winner holds on the old tape and on the whole stretch; fresh is not only one lucky funded account."
    elif old_holds and not whole_holds:
        plain = "The winner holds on the old tape but not on the whole stretch."
    elif whole_holds and not old_holds:
        plain = "The winner holds on the whole stretch but not on the old tape."
    else:
        plain = "The winner does not hold on the old tape or on the whole stretch; fresh looks like one lucky funded account."
    L.append(f"- **Plain answer:** {plain}")
    L.append("")
    L.append("## 5. Funded account details")
    L.append("")
    for name, r in (("Old tape", old), ("Whole stretch", whole)):
        L.append(f"**{name}**")
        if not r["funded_accounts"]:
            L.append("- No funded accounts opened.")
        for a in r["funded_accounts"]:
            L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} principal={fmt_money(a['principal_usd'])} loss_line={fmt_money(a['loss_line_usd'])} trades={a['trades']} paychecks={a['paychecks']} withdrawn={fmt_money(a['withdrawn_usd'])} kept={fmt_money(a['kept_usd'])}")
        L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    controls = [
        "Frozen winner from 63c5d68; no rule change. ZECUSD+SUIUSD+NEARUSD, earliest push, exact tie ZECUSD, SUIUSD, NEARUSD.",
        "Old tape: race_bars_back.npz, 263 days 2026-01-01..2026-09-20. Whole: old joined to fresh from 2026-09-21 00:00 (Sep20 overlap excluded), ends 2026-12-23 01:30, 356.0625 days, one continuous run.",
        "Quarter net uses cash-flow dates in the continuous run: withdrawn kept in quarter minus challenge fees started in quarter. Paychecks counted at request minute; pending 24h at tape end counted as taken.",
        "Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony principal question still open, kept as prior run.",
        "No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_winner_old_whole_rambo.json`, `sequence_zec_winner_old_whole_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_winner_old_whole_result_v1",
        "kind": "sequence_zec_winner_old_whole",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "frozen_winner_from_commit": "63c5d68",
        "tie_order": TIE_ORDER,
        "old_tape_path": str(OLD_PATH),
        "fresh_tape_path": str(fresh_path),
        "old_tape_days": 263.0,
        "fresh_tape_days": FRESH_MINUTES / 1440.0,
        "whole_tape_days": WHOLE_MINUTES / 1440.0,
        "old_result": slim(old),
        "whole_result": slim(whole),
        "fresh_reference_63c5d68": fresh_ref,
        "quarter_breakdown": quarters,
        "quarter_holds_count": quarter_holds,
        "quarter_failed": failed_quarters,
        "old_holds": old_holds,
        "whole_holds": whole_holds,
        "plain_answer": plain,
        "whole_top_account_paycheck_share_pct": round(top_share, 2) if top_share is not None else None,
        "fresh_top_account_paycheck_share_pct": round(fresh_top_share, 2) if fresh_top_share is not None else None,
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
