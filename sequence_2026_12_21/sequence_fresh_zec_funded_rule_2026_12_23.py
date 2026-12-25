"""Fresh-tape ZEC funded rule test: ZEC alone and ZEC+SUI+NEAR.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched. Fresh tape only:
2026-09-21 00:00 to 2026-12-23 01:30 UTC (93.0625 days). Old tape not run.

Anthony's fixed funded rule (confirmed):
  * Challenge: $20 fee each start; fresh $1,000; pass at +12% ($1,120)
    before the $970 floor; fail at $970 (worst open mark and realised close).
    Pass opens funded account from pass balance.
  * Funded loss line: 3% under the funded starting balance. A loss-line hit
    ends the funded account; next trade starts a new $20 challenge.
  * Funded payout rule: let profit compound to +24% of principal (funded
    starting balance). At that point withdraw 12% of principal as one
    paycheck and keep the other 12% of principal as cushion. Repeat while
    the account lives. At $1,000 principal: target $1,240, withdraw $120,
    leave $120 cushion above principal. No only-at-end schedule.
  * Each withdrawal is one paycheck. Gross withdrawal leaves funded balance;
    he keeps 80%, firm keeps 20%; cash reaches spot 24h after request
    (pending requests at tape end are reported but still counted as taken).
  * Funded trades the same fast rule at the full $1,000 slot. Variant tests
    the single change of a smaller funded slot ($500) on the winner.

Fast rule: +2.5% close move over 24m, watch row at signal close, $0.10 push,
wait 180m, goal +1.50%, stop -1.00%, hold 180m. ZEC+SUI+NEAR one position,
earliest push takes the slot, ZEC first on an exact tie, then SUI, then NEAR.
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
OUT_JSON = HERE / "sweep_out" / "sequence_fresh_zec_funded_rule_rambo.json"
OUT_MD = HERE / "SEQUENCE_FRESH_ZEC_FUNDED_RULE_RAMBO_REPORT.md"

TAPE_MINUTES = 134010
DAYS_PER_MONTH = 30.4375
DT_FRESH = datetime(2026, 9, 21, tzinfo=timezone.utc)
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
FEE_USD = 20.0
FULL_SLOT = 1000.0
SMALL_SLOT = 500.0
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


def fmt_date(minute):
    return (DT_FRESH + timedelta(minutes=float(minute))).strftime("%Y-%m-%d")


def load_fresh(z):
    out = {}
    for c in ["ZECUSD", "SUIUSD", "NEARUSD"]:
        arr = M.load_coin_slice(z, c, 1, math.ceil(TAPE_MINUTES / 1440))
        out[c] = OL.trim_arr(arr, TAPE_MINUTES)
    return out


def chain_rule(cands, funded_slot, label, variant_note=""):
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
            "request_date": fmt_date(minute),
            "gross_usd": round(gross, 4),
            "kept_usd": round(kept, 4),
            "settle_minute": int(minute + SETTLE_MIN),
            "settled_by_tape_end": bool(minute + SETTLE_MIN <= TAPE_MINUTES),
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
                end_time = float(TAPE_MINUTES)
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
                   "entry_date": fmt_date(chosen["entry_minute"]),
                   "exit_date": fmt_date(chosen["exit_minute"]),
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
            "start_date": fmt_date(start_time),
            "end_date": fmt_date(end_time),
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

        # Funded account opens from challenge pass balance.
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
                f_end_time = float(TAPE_MINUTES)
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
                   "entry_date": fmt_date(chosen["entry_minute"]),
                   "exit_date": fmt_date(chosen["exit_minute"]),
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
            # Fixed Anthony funded payout rule:
            # compound to +24% of principal, withdraw 12% of principal, keep 12%.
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
            "start_date": fmt_date(fstart_time),
            "end_date": fmt_date(f_end_time),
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
    tape_days = TAPE_MINUTES / 1440.0
    pace = round(paychecks * DAYS_PER_MONTH / tape_days, 4)
    target = round(tape_days / DAYS_PER_MONTH, 4)
    gap_checks = round(target - paychecks, 4)
    funded_total_days = round(sum(fdays), 4)
    payout_per_funded_day = (paychecks / funded_total_days) if funded_total_days > 0 else None
    if paychecks > 0 and payout_per_funded_day:
        extra_checks = max(0.0, target - paychecks)
        extra_days = extra_checks / payout_per_funded_day
        needed_funded_days = funded_total_days + extra_days
    else:
        extra_checks = target - paychecks
        extra_days = None
        needed_funded_days = None
    pending = [w for w in withdrawals if not w["settled_by_tape_end"]]
    return {
        "label": label,
        "variant_note": variant_note,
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
        "funded_days_total": funded_total_days,
        "paychecks_taken": paychecks,
        "dollars_withdrawn": withdrawn,
        "dollars_kept_80pct": kept,
        "fees_paid_usd": fees,
        "net_after_fees_usd": net,
        "paychecks_per_month": pace,
        "target_paychecks_one_per_month": target,
        "gap_paychecks": gap_checks,
        "paychecks_per_funded_day": round(payout_per_funded_day, 6) if payout_per_funded_day else None,
        "extra_funded_days_needed": round(extra_days, 2) if extra_days is not None else None,
        "funded_days_needed_for_one_per_month": round(needed_funded_days, 2) if needed_funded_days is not None else None,
        "extra_checks_needed": round(extra_checks, 4),
        "pending_withdrawals_count": len(pending),
        "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in pending), 2),
        "pending_kept_usd": round(sum(w["kept_usd"] for w in pending), 2),
        "challenges": challenges,
        "funded_accounts": funded_accounts,
        "withdrawals": withdrawals,
    }


def main():
    t0 = time.time()
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    fz = np.load(str(fresh_path))
    total_minutes = int(fz["BTCUSD_C"].shape[0])
    assert TAPE_MINUTES <= total_minutes - 1440
    tape_days = TAPE_MINUTES / 1440.0
    spreads = M.load_spread()
    arrays = load_fresh(fz)

    # Candidate lists per coin (fast rule tight stop).
    coin_cands = {}
    for c in TIE_ORDER:
        raw = OL.build_fast_tight(arrays[c], c, spreads[c]["cost_rt"], DT_FRESH)
        rank = TIE_ORDER.index(c)
        coin_cands[c] = OL.sort_cands(OL.tag(raw, 1 + rank, {c: rank}, "fast"))
        print(f"{c}: raw candidates {len(raw)}", flush=True)

    zec_cands = OL.sort_cands(OL.tag(coin_cands["ZECUSD"], 1, {"ZECUSD": 0}, "fast"))
    zec = chain_rule(zec_cands, FULL_SLOT, "ZECUSD alone")
    print(f"ZEC: ch={zec['challenges_paid']} pass={zec['challenges_passed']} "
          f"fund={zec['funded_accounts_opened']} fdays={zec['funded_days_each']} "
          f"checks={zec['paychecks_taken']} wd=${zec['dollars_withdrawn']:.2f} "
          f"kept=${zec['dollars_kept_80pct']:.2f} fees=${zec['fees_paid_usd']:.2f} "
          f"net=${zec['net_after_fees_usd']:.2f} pace={zec['paychecks_per_month']:.3f}",
          flush=True)

    combo_cands = []
    for c in TIE_ORDER:
        rank = TIE_ORDER.index(c)
        combo_cands.extend(OL.tag(coin_cands[c], 1 + rank, {c: rank}, "fast"))
    combo_cands = OL.sort_cands(combo_cands)
    combo = chain_rule(combo_cands, FULL_SLOT, "ZECUSD + SUIUSD + NEARUSD")
    print(f"COMBO: ch={combo['challenges_paid']} pass={combo['challenges_passed']} "
          f"fund={combo['funded_accounts_opened']} fdays={combo['funded_days_each']} "
          f"checks={combo['paychecks_taken']} wd=${combo['dollars_withdrawn']:.2f} "
          f"kept=${combo['dollars_kept_80pct']:.2f} fees=${combo['fees_paid_usd']:.2f} "
          f"net=${combo['net_after_fees_usd']:.2f} pace={combo['paychecks_per_month']:.3f}",
          flush=True)

    # Winner by net after fees, then kept, then paychecks/month.
    results = {"zec_alone": zec, "zec_sui_near": combo}
    winner_key = max(results, key=lambda k: (results[k]["net_after_fees_usd"],
                                             results[k]["dollars_kept_80pct"],
                                             results[k]["paychecks_per_month"]))
    winner = results[winner_key]
    winner_cands = zec_cands if winner_key == "zec_alone" else combo_cands
    print(f"WINNER={winner_key}", flush=True)

    # Change chosen before running: smaller funded slot ($500) on the winner.
    expected_before = (
        "I choose a smaller funded slot ($500 instead of $1,000) on the winner. "
        "A smaller slot halves the dollar loss of each trade, so a losing run needs about twice as many bad trades to reach the 3% loss line. "
        "ZEC trades often on fresh bars, so this should add the most funded days. "
        "A wider trade stop risks a larger loss each time it is hit and is less clearly longer. "
        "A faster withdrawal changes only when cash reaches spot; a payout request already leaves the funded balance at request, so it adds no funded days in this model."
    )
    variant = chain_rule(winner_cands, SMALL_SLOT,
                         f"{winner['label']} - smaller funded slot $500",
                         expected_before)
    print(f"VARIANT($500 funded slot): ch={variant['challenges_paid']} pass={variant['challenges_passed']} "
          f"fund={variant['funded_accounts_opened']} fdays={variant['funded_days_each']} "
          f"checks={variant['paychecks_taken']} wd=${variant['dollars_withdrawn']:.2f} "
          f"kept=${variant['dollars_kept_80pct']:.2f} fees=${variant['fees_paid_usd']:.2f} "
          f"net=${variant['net_after_fees_usd']:.2f} pace={variant['paychecks_per_month']:.3f}",
          flush=True)

    # Verdict on ZEC alone for a paper forward book.
    z = zec
    zec_has_money = z["net_after_fees_usd"] > 0
    zec_paper_ok = bool(z["paychecks_taken"] > 0 and zec_has_money)
    if zec_paper_ok:
        verdict = ("ZEC alone is worth a small paper forward book, not live. It has positive fresh net after fees and at least one real payout, "
                   "but the sample is only 93 fresh days and the funded account can still hit its loss line; run it paper-only and forward only.")
    else:
        verdict = ("ZEC alone is still too thin for a paper forward book as scored here: fresh net after fees is not positive or no payout was taken. "
                   "Keep it as a watch candidate only and fix the funded payout/life issue first.")

    # Report.
    L = []
    L.append("# Fresh-tape ZEC funded rule: ZEC alone and ZEC+SUI+NEAR (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched. Old tape was not run.")
    L.append(f"- Fresh tape: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), **{tape_days:.4f} days**, 93 full start days plus a 1.5h Dec23 tail. Source: `{fresh_path}`.")
    L.append("- Fast rule: +2.5%/24m close move, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 challenge slot.")
    L.append("- Challenge: $20 fee each start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line is 3% under funded starting balance (Anthony confirmed). Funded payout rule: compound to +24% of principal, withdraw 12% of principal as one paycheck, keep 12% of principal as cushion, repeat while alive. Each withdrawal is one paycheck; gross leaves balance, he keeps 80%, firm keeps 20%; cash reaches spot 24h after request (pending requests counted as taken and shown). No only-at-end schedule.")
    L.append("")
    L.append("## 1. Results on fresh tape")
    L.append("")
    L.append("| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in (zec, combo):
        days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
        L.append(f"| {r['label']} | {r['challenges_paid']} | {r['challenges_passed']} | "
                 f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_mean'])} | "
                 f"{fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
                 f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
                 f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                 f"{r['paychecks_per_month']:.3f} |")
    L.append("")
    for r in (zec, combo):
        L.append(f"- **{r['label']}:** challenge pass rate {r['challenge_pass_rate_pct']:.2f}% "
                 f"({r['challenges_passed']}/{r['challenges_passed'] + r['challenges_failed_floor']} completed); "
                 f"funded accounts ended by loss line {r['funded_accounts_ended_loss_line']}, alive at tape end {r['funded_accounts_alive_at_tape_end']}; "
                 f"pending 24h withdrawals at tape end {r['pending_withdrawals_count']} (gross {fmt_money(r['pending_withdrawn_usd'])}, kept {fmt_money(r['pending_kept_usd'])}).")
    L.append(f"- **Winner by net after fees (tie kept, then pace): {winner['label']}**, net {fmt_money(winner['net_after_fees_usd'])}.")
    L.append("")
    L.append("## 2. Funded days needed for one paycheck a month")
    L.append("")
    L.append(f"- Target on 93.06 days: {winner['target_paychecks_one_per_month']:.2f} paychecks. Winner ({winner['label']}) has {winner['paychecks_taken']} paycheck(s) = {winner['paychecks_per_month']:.3f}/month, gap {winner['gap_paychecks']:.2f} paychecks.")
    L.append(f"- Winner funded days: total {winner['funded_days_total']:.2f}, mean {fmt_days(winner['funded_days_mean'])} days, longest {fmt_days(winner['funded_days_longest'])} days.")
    if winner["gap_paychecks"] <= 0:
        L.append(f"- **Winner needs 0.00 more funded days for one paycheck a month:** it already makes {winner['paychecks_taken']} paychecks ({winner['paychecks_per_month']:.3f}/month), {abs(winner['gap_paychecks']):.2f} paychecks above the {winner['target_paychecks_one_per_month']:.2f} target on 93 fresh days.")
    elif winner["extra_funded_days_needed"] is not None:
        L.append(f"- At the current payout rate ({winner['paychecks_per_funded_day']:.4f} paychecks per funded day), the winner needs **{winner['extra_funded_days_needed']:.2f} more funded days** in total (from {winner['funded_days_total']:.2f} to {winner['funded_days_needed_for_one_per_month']:.2f} funded days) to reach one paycheck a month.")
    else:
        L.append(f"- No payout rate yet; the winner needs {winner['gap_paychecks']:.2f} more paychecks and has no funded-day payout rate to scale.")
    if zec["paychecks_taken"] > 0 and zec["paychecks_per_funded_day"]:
        zec_extra_checks = max(0.0, zec["target_paychecks_one_per_month"] - zec["paychecks_taken"])
        zec_extra_days = zec_extra_checks / zec["paychecks_per_funded_day"]
        L.append(f"- For comparison, ZEC alone ({zec['paychecks_taken']} paychecks = {zec['paychecks_per_month']:.3f}/month) would need **{zec_extra_days:.2f} more funded days** (from {zec['funded_days_total']:.2f} to {zec['funded_days_total'] + zec_extra_days:.2f}) for one paycheck a month at its current payout rate.")
    L.append("- **Single change with the most expected funded life (said before running):** a **smaller funded slot**. It halves each trade's dollar loss, so the account needs about twice as many bad trades to reach the 3% loss line. A wider funded trade stop risks a bigger loss each time and is not clearly longer. A faster withdrawal only speeds cash arrival; the payout request already leaves the funded balance at request, so it adds no funded days in this model.")
    L.append("")
    L.append("## 3. Variant test: smaller funded slot ($500) on the winner")
    L.append("")
    L.append(f"- **Why before run:** {expected_before}")
    L.append("")
    L.append("| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in (winner, variant):
        days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
        L.append(f"| {r['label']} | {r['challenges_paid']} | {r['challenges_passed']} | "
                 f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_mean'])} | "
                 f"{fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
                 f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
                 f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                 f"{r['paychecks_per_month']:.3f} |")
    L.append("")
    life_delta = (variant["funded_days_mean"] or 0.0) - (winner["funded_days_mean"] or 0.0)
    L.append(f"- **Variant result:** mean funded life {fmt_days(variant['funded_days_mean'])} days vs {fmt_days(winner['funded_days_mean'])} winner ({life_delta:+.2f} days); paychecks {variant['paychecks_taken']} vs {winner['paychecks_taken']}; net {fmt_money(variant['net_after_fees_usd'])} vs {fmt_money(winner['net_after_fees_usd'])}.")
    L.append(f"- **Verdict on variant:** smaller funded slot {'adds' if life_delta > 0 else 'does not add'} funded life ({life_delta:+.2f} mean days) and {'improves' if variant['net_after_fees_usd'] > winner['net_after_fees_usd'] else 'does not improve'} net.")
    L.append("")
    L.append("## 4. Funded account details")
    L.append("")
    for r in (zec, combo, variant):
        L.append(f"**{r['label']}**")
        if not r["funded_accounts"]:
            L.append("- No funded accounts opened.")
        for a in r["funded_accounts"]:
            L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} principal={fmt_money(a['principal_usd'])} loss_line={fmt_money(a['loss_line_usd'])} trades={a['trades']} paychecks={a['paychecks']} withdrawn={fmt_money(a['withdrawn_usd'])} kept={fmt_money(a['kept_usd'])}")
        L.append("")
    L.append("## 5. Is ZEC alone worth a paper forward book?")
    L.append("")
    L.append(f"- ZEC alone: {z['challenges_paid']} challenges paid, {z['challenges_passed']} passed, {z['funded_accounts_opened']} funded accounts, {z['paychecks_taken']} paycheck(s), withdrawn {fmt_money(z['dollars_withdrawn'])}, kept {fmt_money(z['dollars_kept_80pct'])}, fees {fmt_money(z['fees_paid_usd'])}, net {fmt_money(z['net_after_fees_usd'])}, {z['paychecks_per_month']:.3f} paychecks/month.")
    L.append(f"- **Plain answer:** {verdict}")
    L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    controls = [
        "Fresh tape only: 2026-09-21 00:00 to 2026-12-23 01:30 UTC, 93.0625 days; old tape not run.",
        "Fast rule: +2.5%/24m close move, $0.10 push wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 challenge slot.",
        "ZEC+SUI+NEAR: one position, earliest push takes slot, exact tie order ZECUSD, SUIUSD, NEARUSD.",
        "Challenge fee $20 at each start; pass +12% ($1,120), fail $970; funded starts at pass balance; funded loss line 3% under funded start (Anthony confirmed); funded full $1,000 slot, variant $500 funded slot only.",
        "Funded payout rule: compound to +24% of principal, withdraw 12% of principal, keep 12% cushion, repeat; each withdrawal is one paycheck; gross leaves balance; 80% kept; 24h settlement tracked; no only-at-end schedule.",
        "No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_fresh_zec_funded_rule_rambo.json`, `sequence_fresh_zec_funded_rule_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    def slim(r):
        out = {k: v for k, v in r.items()
               if k not in ("challenges", "funded_accounts", "withdrawals")}
        out["challenges"] = r["challenges"]
        out["funded_accounts"] = r["funded_accounts"]
        out["withdrawals"] = r["withdrawals"]
        return out

    doc = {
        "format": "scout_sequence_fresh_zec_funded_rule_result_v1",
        "kind": "sequence_fresh_zec_funded_rule",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "fresh_tape_path": str(fresh_path),
        "fresh_tape_days": round(tape_days, 4),
        "fresh_tape_window": "2026-09-21T00:00:00+00:00..2026-12-23T01:30:00+00:00",
        "funded_rule": "compound to +24% of principal; withdraw 12% of principal as paycheck; keep 12% cushion; repeat",
        "funded_loss_line": "3% under funded starting balance (confirmed by Anthony)",
        "winner_key": winner_key,
        "zec_alone": slim(zec),
        "zec_sui_near": slim(combo),
        "expected_before_variant": expected_before,
        "variant_key": "winner_small_funded_slot_500",
        "variant": slim(variant),
        "zec_paper_forward_verdict": verdict,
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
