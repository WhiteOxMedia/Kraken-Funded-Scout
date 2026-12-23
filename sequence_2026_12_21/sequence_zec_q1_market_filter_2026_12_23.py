"""Q1 2026 market-condition read and one skip filter on frozen ZEC+SUI+NEAR.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000 tier was touched.

Whole stretch: 2026-01-01 00:00 UTC to 2026-12-23 01:30 UTC (last bar 01:29),
356.0625 days. Old tape joined to fresh from 2026-09-21 00:00 UTC. Same
funded rule and money report as 2105bdb / 8d4e459.

Step 1: tape-only Q1-Q4 numbers from the frozen run: trades, stops, timeouts,
goals, average 24m trigger move and push move.

Step 2-3: ONE exact pre-entry skip test, stated before the filtered run:
  At an entry (push) bar, count 1m bars with zero volume (V <= 0) in the
  1,440 completed bars immediately before the entry bar. If zero-volume
  share > 25%, skip the trade. If fewer than 1,440 prior bars exist, skip.
  Entry, goal, stop, hold and all else stay unchanged.
Why this test before running: Q1 entry trades had median prior-24h
zero-volume share 22.78% vs 11.42% Q2, 2.60% Q3, 3.75% Q4; Q1 had the
lowest average 24m trigger move (3.1228%) and the highest stop share.
The one observable condition is a quiet tape.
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
OUT_JSON = HERE / "sweep_out" / "sequence_zec_q1_market_filter_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_Q1_MARKET_FILTER_RAMBO_REPORT.md"
PRIOR_WHOLE_JSON = HERE / "sweep_out" / "sequence_zec_winner_old_whole_rambo.json"

OLD_PATH = ZW.OLD_PATH
WHOLE_MINUTES = ZW.WHOLE_MINUTES
DT_OLD = ZW.DT_OLD
FRESH_MINUTES = ZW.FRESH_MINUTES
DAYS_PER_MONTH = ZW.DAYS_PER_MONTH
FULL_SLOT = ZW.FULL_SLOT
FEE_USD = ZW.FEE_USD
FUNDED_LOSS_FRAC = ZW.FUNDED_LOSS_FRAC
PAYOUT_TARGET_FRAC = ZW.PAYOUT_TARGET_FRAC
PAYOUT_WITHDRAW_FRAC = ZW.PAYOUT_WITHDRAW_FRAC
SPLIT_KEEP = ZW.SPLIT_KEEP
SETTLE_MIN = ZW.SETTLE_MIN
TIE_ORDER = ZW.TIE_ORDER
Q1_END_MIN = 90 * 1440
Q2_END_MIN = (90 + 91) * 1440
Q3_END_MIN = (90 + 91 + 92) * 1440

Q1_FILTER = {
    "name": "skip_if_quiet_share_24h_gt_25pct",
    "lookback_bars": 1440,
    "quiet_definition": "1m bar volume V <= 0",
    "threshold_pct": 25.0,
    "skip_if": "quiet_share_24h_pct > 25.0 or fewer than 1440 prior bars",
}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def quarter_of(minute):
    m = int(minute)
    if m < Q1_END_MIN:
        return "Q1"
    if m < Q2_END_MIN:
        return "Q2"
    if m < Q3_END_MIN:
        return "Q3"
    return "Q4"


def load_whole(z_old, z_fresh):
    old = ZW.load_old_arrays(z_old)
    fresh = ZW.load_fresh_arrays(z_fresh, FRESH_MINUTES)
    return ZW.join_arrays(old, fresh)


def tr_rec(chosen, order, net, pnl, bal_before, bal_after, phase, challenge_no, account_id):
    return {
        "quarter": quarter_of(chosen["entry_minute"]),
        "phase": phase,
        "challenge_no": challenge_no,
        "account_id": account_id,
        "coin": chosen["coin"],
        "outcome": chosen.get("outcome", ""),
        "entry_date": ZW.fmt_date(DT_OLD, chosen["entry_minute"]),
        "exit_date": ZW.fmt_date(DT_OLD, chosen["exit_minute"]),
        "entry_minute": int(chosen["entry_minute"]),
        "exit_minute": int(chosen["exit_minute"]),
        "entry_bar": int(chosen["entry_bar"]),
        "exit_bar": int(chosen["exit_bar"]),
        "order_usd": round(order, 4),
        "net_pct": round(net, 4),
        "pnl_usd": round(pnl, 4),
        "balance_before": round(bal_before, 4),
        "balance_after": round(bal_after, 4),
        "signal_move_24m_pct": round(float(chosen.get("move_pct", float("nan"))), 4),
        "push_move_pct": round(float(chosen.get("push_move_pct", float("nan"))), 4),
        "quiet_share_24h_pct": chosen.get("quiet_share_24h_pct"),
    }


def chain_rule_log(cands, funded_slot, label, tape_minutes, dt_start):
    """Exact ZW.chain_rule logic, plus a full trade log."""
    pos = 0
    prev_end = 0.0
    challenges = []
    funded_accounts = []
    withdrawals = []
    trades_log = []

    def add_withdrawal(minute, gross, account_id, principal):
        kept = gross * SPLIT_KEEP
        w = {
            "account_id": account_id, "request_minute": int(minute),
            "request_date": ZW.fmt_date(dt_start, minute),
            "gross_usd": round(gross, 4), "kept_usd": round(kept, 4),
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
        bal = 1000.0
        worst = 1000.0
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
            rec = tr_rec(chosen, order, net, pnl, bal, new_bal, "challenge", challenge_no, None)
            ctrades.append(rec)
            trades_log.append(rec)
            if wmark <= 970.0 + 1e-9:
                at = "open_mark"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "open_mark"
                break
            bal = new_bal
            if bal <= 970.0 + 1e-9:
                at = "close"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "close"
                break
            if bal >= 1120.0 - 1e-9:
                outcome = "PASS"
                end_time = float(chosen["exit_minute"])
                pass_final = bal
                pass_exit_bar = int(chosen["exit_bar"])
                break
            last_exit = int(chosen["exit_bar"])
        challenges.append({
            "challenge_no": challenge_no,
            "start_date": ZW.fmt_date(dt_start, start_time),
            "end_date": ZW.fmt_date(dt_start, end_time),
            "start_minute": int(start_time), "end_minute": int(end_time),
            "days": round((end_time - start_time) / 1440.0, 4),
            "outcome": outcome, "floor_at": at, "trades": len(ctrades),
            "final_balance": round(float(pass_final if outcome == "PASS" else bal), 4),
            "worst_balance": round(float(worst), 4), "fee_usd": FEE_USD,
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
            rec = tr_rec(chosen, order, net, pnl, balance, new_bal, "funded", challenge_no, account_id)
            ftrades.append(rec)
            trades_log.append(rec)
            if wmark <= floor + 1e-9:
                f_at = "open_mark"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final = floor
                rec["loss_line_touch"] = "open_mark"
                break
            balance = new_bal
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
            "account_id": account_id, "challenge_no": challenge_no,
            "start_date": ZW.fmt_date(dt_start, fstart_time),
            "end_date": ZW.fmt_date(dt_start, f_end_time),
            "start_minute": int(fstart_time), "end_minute": int(f_end_time),
            "days": round((f_end_time - fstart_time) / 1440.0, 4),
            "outcome": f_outcome, "loss_at": f_at,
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
        "label": label, "tape_days": round(tape_days, 4),
        "funded_slot_usd": float(funded_slot),
        "challenges_paid": n_ch, "challenges_passed": passed,
        "challenges_failed_floor": failed, "challenges_unfinished": unfinished,
        "challenge_pass_rate_pct": round(100.0 * passed / (passed + failed), 4) if (passed + failed) else 0.0,
        "funded_accounts_opened": len(funded_accounts),
        "funded_accounts_ended_loss_line": sum(1 for a in funded_accounts if a["outcome"] == "loss_line"),
        "funded_accounts_alive_at_tape_end": sum(1 for a in funded_accounts if a["outcome"] == "tape_end"),
        "funded_days_each": fdays,
        "funded_days_mean": round(float(np.mean(fdays)), 4) if fdays else None,
        "funded_days_longest": round(max(fdays), 4) if fdays else None,
        "funded_days_total": round(sum(fdays), 4),
        "paychecks_taken": paychecks, "dollars_withdrawn": withdrawn,
        "dollars_kept_80pct": kept, "fees_paid_usd": fees,
        "net_after_fees_usd": net, "paychecks_per_month": pace,
        "target_paychecks_one_per_month": target,
        "gap_paychecks": round(target - paychecks, 4),
        "pending_withdrawals_count": len(pending),
        "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in pending), 2),
        "pending_kept_usd": round(sum(w["kept_usd"] for w in pending), 2),
        "challenges": challenges, "funded_accounts": funded_accounts,
        "withdrawals": withdrawals, "trades_log": trades_log,
    }


def trade_quarter_stats(trades):
    out = {}
    for q in ("Q1", "Q2", "Q3", "Q4"):
        ts = [t for t in trades if t["quarter"] == q]
        outcomes = {}
        for t in ts:
            outcomes[t["outcome"]] = outcomes.get(t["outcome"], 0) + 1
        moves = [t["signal_move_24m_pct"] for t in ts if math.isfinite(t["signal_move_24m_pct"])]
        pushes = [t["push_move_pct"] for t in ts if math.isfinite(t["push_move_pct"])]
        qshares = [t["quiet_share_24h_pct"] for t in ts if t.get("quiet_share_24h_pct") is not None]
        stop_share = round(100.0 * outcomes.get("stop", 0) / len(ts), 2) if ts else None
        out[q] = {
            "trades": len(ts), "stops": outcomes.get("stop", 0),
            "timeouts": outcomes.get("time", 0), "goals": outcomes.get("goal", 0),
            "outcomes": outcomes, "stop_share_pct": stop_share,
            "avg_signal_move_24m_pct": round(float(np.mean(moves)), 4) if moves else None,
            "median_signal_move_24m_pct": round(float(np.median(moves)), 4) if moves else None,
            "avg_push_move_pct": round(float(np.mean(pushes)), 4) if pushes else None,
            "avg_quiet_share_24h_pct": round(float(np.mean(qshares)), 2) if qshares else None,
            "median_quiet_share_24h_pct": round(float(np.median(qshares)), 2) if qshares else None,
        }
    return out


def add_quiet_feature(cands, arrays):
    out = []
    prefixes = {}
    for c in TIE_ORDER:
        V = np.asarray(arrays[c]["V"], dtype=np.float64)
        quiet = (V <= 0.0).astype(np.int64)
        prefixes[c] = np.concatenate([[0], np.cumsum(quiet)])
    for cand in cands:
        r = dict(cand)
        i = int(r["entry_bar"])
        c = r["coin"]
        if i < 1440:
            r["quiet_share_24h_pct"] = None
            r["quiet_bars_24h"] = None
            r["has_full_24h"] = False
        else:
            qsum = int(prefixes[c][i] - prefixes[c][i - 1440])
            r["quiet_bars_24h"] = qsum
            r["quiet_share_24h_pct"] = round(100.0 * qsum / 1440.0, 4)
            r["has_full_24h"] = True
        r["skipped_by_q1_filter"] = bool(
            (not r["has_full_24h"])
            or (r["quiet_share_24h_pct"] > Q1_FILTER["threshold_pct"] + 1e-12)
        )
        out.append(r)
    return out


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
            "dollars_withdrawn": withdrawn, "dollars_kept_80pct": kept,
            "fees_paid_usd": fees, "net_after_fees_usd": net,
            "holds_one_paycheck_and_positive_net": bool(paychecks >= 1 and net > 0),
        })
    return out


def qline(q):
    return f"{q['paychecks']} / {fmt_money(q['net_after_fees_usd'])}"


def money_row(label, r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {label} | {r['challenges_paid']} | {r['challenges_passed']} | "
            f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_mean'])} | "
            f"{fmt_days(r['funded_days_longest'])} | {r['paychecks_taken']} | "
            f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
            f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
            f"{r['paychecks_per_month']:.3f} |")


def main():
    t0 = time.time()
    z_old = np.load(str(OLD_PATH))
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    z_fresh = np.load(str(fresh_path))
    spreads = M.load_spread()
    whole_arr = load_whole(z_old, z_fresh)
    base_cands = ZW.build_combo_cands(whole_arr, spreads)
    base_cands = add_quiet_feature(base_cands, whole_arr)

    baseline = chain_rule_log(base_cands, FULL_SLOT, "Frozen ZEC+SUI+NEAR",
                              WHOLE_MINUTES, DT_OLD)
    base_stats = trade_quarter_stats(baseline["trades_log"])
    base_q = quarter_breakdown(baseline, DT_OLD)

    filtered_cands = [c for c in base_cands if not c["skipped_by_q1_filter"]]
    filtered = chain_rule_log(filtered_cands, FULL_SLOT, "Frozen ZEC+SUI+NEAR + Q1 quiet filter",
                              WHOLE_MINUTES, DT_OLD)
    filt_stats = trade_quarter_stats(filtered["trades_log"])
    filt_q = quarter_breakdown(filtered, DT_OLD)

    # Candidate skip counts by quarter (all rule push candidates, not just filled trades).
    skip_by_q = {}
    for q in ("Q1", "Q2", "Q3", "Q4"):
        cs = [c for c in base_cands if quarter_of(c["entry_minute"]) == q]
        sk = [c for c in cs if c["skipped_by_q1_filter"]]
        skip_by_q[q] = {
            "candidates": len(cs), "skipped": len(sk),
            "skipped_pct": round(100.0 * len(sk) / len(cs), 2) if cs else 0.0,
        }

    prior = json.loads(PRIOR_WHOLE_JSON.read_text(encoding="utf-8"))
    frozen = prior["whole_result"]
    keys = ["challenges_paid", "challenges_passed", "funded_accounts_opened",
            "paychecks_taken", "dollars_withdrawn", "dollars_kept_80pct",
            "fees_paid_usd", "net_after_fees_usd", "paychecks_per_month"]
    match = all(abs(float(baseline[k]) - float(frozen[k])) < 1e-6 for k in keys)

    frozen_q = prior["quarter_breakdown"]
    # Compare filter vs frozen per quarter.
    fq1 = filt_q[0]
    fixes_q1 = bool(fq1["paychecks"] >= 1 and fq1["net_after_fees_usd"] > 0)
    cuts = []
    for i, q in enumerate(("Q2", "Q3", "Q4"), 1):
        if (filt_q[i]["paychecks"] < frozen_q[i]["paychecks"]
                or filt_q[i]["net_after_fees_usd"] < frozen_q[i]["net_after_fees_usd"] - 1e-9):
            cuts.append(q)
    pace_better = filtered["paychecks_per_month"] > frozen["paychecks_per_month"] + 1e-9
    net_better = filtered["net_after_fees_usd"] > frozen["net_after_fees_usd"] + 1e-9
    if fixes_q1 and not cuts:
        verdict = "better"
    elif (not fixes_q1) and (cuts or (not pace_better and not net_better)):
        verdict = "worse"
    else:
        verdict = "unproven"

    print(f"baseline matches 2105bdb={match}", flush=True)
    print(f"FILTER: ch={filtered['challenges_paid']} pass={filtered['challenges_passed']} "
          f"fund={filtered['funded_accounts_opened']} checks={filtered['paychecks_taken']} "
          f"wd=${filtered['dollars_withdrawn']:.2f} kept=${filtered['dollars_kept_80pct']:.2f} "
          f"fees=${filtered['fees_paid_usd']:.2f} net=${filtered['net_after_fees_usd']:.2f} "
          f"pace={filtered['paychecks_per_month']:.3f}", flush=True)
    print("FILTER quarters: " + " | ".join(
        f"{q['quarter']} checks={q['paychecks']} net=${q['net_after_fees_usd']:.2f}"
        for q in filt_q), flush=True)
    print(f"fixes_q1={fixes_q1} cuts={cuts} verdict={verdict}", flush=True)

    L = []
    L.append("# Q1 2026 tape read and one quiet-tape skip filter on frozen ZEC+SUI+NEAR (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.")
    L.append("- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**, old 263-day tape joined directly to the fresh tape from 2026-09-21 00:00 (Sep20 overlap excluded). Same funded rule and money report as `2105bdb` / `8d4e459`.")
    L.append("- Frozen rule: ZECUSD + SUIUSD + NEARUSD fast rule (+2.5% close move over 24m, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), earliest push takes the slot, exact tie ZECUSD, SUIUSD, NEARUSD.")
    L.append("- Funded rule: $20 fee each challenge start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal, withdraw 12% as one paycheck, keep 12% cushion, repeat; gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.")
    L.append("")
    L.append("## 1. Q1 2026 tape numbers vs Q2-Q4 (frozen run, no opinions)")
    L.append("")
    L.append("- These are actual trades taken by the frozen challenge/funded run; quarter is the trade entry quarter. Stop/timeout/goal is the trade exit. Average move is the average 24-minute close move at the signal bar that triggered the trade (the +2.5% rule buys a move above 2.5%).")
    L.append("")
    L.append("| Quarter | Trades | Stops | Timeouts | Goals | Stop share | Avg 24m trigger move | Median 24m trigger move | Avg push move |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for q in ("Q1", "Q2", "Q3", "Q4"):
        s = base_stats[q]
        L.append(f"| {q} 2026 | {s['trades']} | {s['stops']} | {s['timeouts']} | {s['goals']} | "
                 f"{s['stop_share_pct']:.2f}% | {s['avg_signal_move_24m_pct']:.2f}% | "
                 f"{s['median_signal_move_24m_pct']:.2f}% | {s['avg_push_move_pct']:.3f}% |")
    L.append("")
    q1s = base_stats["Q1"]
    L.append(f"- **Q1 vs the other quarters:** Q1 had **{q1s['trades']} trades**, **{q1s['stops']} stops**, **{q1s['timeouts']} timeouts**, **{q1s['goals']} goals**; Q2 had {base_stats['Q2']['trades']} trades, Q3 {base_stats['Q3']['trades']}, Q4 {base_stats['Q4']['trades']}. Q1 average trigger move was {q1s['avg_signal_move_24m_pct']:.2f}% vs Q2 {base_stats['Q2']['avg_signal_move_24m_pct']:.2f}%, Q3 {base_stats['Q3']['avg_signal_move_24m_pct']:.2f}%, Q4 {base_stats['Q4']['avg_signal_move_24m_pct']:.2f}%.")
    L.append(f"- **Q1 quiet-tape reading:** among Q1 entry trades, prior-24h zero-volume share median {q1s['median_quiet_share_24h_pct']:.2f}% (mean {q1s['avg_quiet_share_24h_pct']:.2f}%) vs Q2 {base_stats['Q2']['median_quiet_share_24h_pct']:.2f}%, Q3 {base_stats['Q3']['median_quiet_share_24h_pct']:.2f}%, Q4 {base_stats['Q4']['median_quiet_share_24h_pct']:.2f}%.")
    L.append("")
    L.append("## 2-3. One exact pre-entry filter, stated before the run")
    L.append("")
    L.append("- **Exact test:** at the entry (push) bar, look at the **1,440 completed 1m bars immediately before it**. Count bars with **zero volume (V <= 0)**. If the zero-volume share is **above 25%**, skip the trade. If fewer than 1,440 prior bars exist, skip the trade. Nothing else changes: same entry, goal +1.50%, stop -1.00%, hold 180m, same coins, tie order, slot, challenges and funded rule.")
    L.append("- **Why this test before running:** Q1 entries had the highest prior-24h zero-volume share, the lowest average 24m trigger move, and the highest stop share. A quiet tape is the one condition a person can read before entering from bars already closed.")
    L.append(f"- **Why 25%:** Q1 entry median quiet share was {q1s['median_quiet_share_24h_pct']:.2f}%, while Q2/Q3/Q4 medians were {base_stats['Q2']['median_quiet_share_24h_pct']:.2f}% / {base_stats['Q3']['median_quiet_share_24h_pct']:.2f}% / {base_stats['Q4']['median_quiet_share_24h_pct']:.2f}%. The 25% line sits above the Q2-Q4 middle and near the Q1 middle.")
    L.append("")
    L.append("| Quarter | Rule push candidates | Skipped by filter | Skipped % |")
    L.append("|---|---:|---:|---:|")
    for q in ("Q1", "Q2", "Q3", "Q4"):
        s = skip_by_q[q]
        L.append(f"| {q} 2026 | {s['candidates']} | {s['skipped']} | {s['skipped_pct']:.2f}% |")
    L.append("")
    L.append("## 4. Whole-stretch money report: frozen vs filter")
    L.append("")
    L.append("| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |")
    L.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    L.append(money_row("Frozen ZEC+SUI+NEAR", baseline))
    L.append(money_row("Frozen + quiet filter", filtered))
    L.append("")
    L.append("| Run | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net |")
    L.append("|---|---|---|---|---|")
    L.append("| Frozen ZEC+SUI+NEAR | " + " | ".join(qline(q) for q in base_q) + " |")
    L.append("| Frozen + quiet filter | " + " | ".join(qline(q) for q in filt_q) + " |")
    L.append("")
    L.append("## 5. Verdict")
    L.append("")
    L.append(f"- **Filter verdict: {verdict.upper()}.** Q1 {'is fixed' if fixes_q1 else 'is NOT fixed'}: filtered Q1 has {fq1['paychecks']} paycheck(s) and net {fmt_money(fq1['net_after_fees_usd'])} vs frozen Q1 {frozen_q[0]['paychecks']} paycheck(s), {fmt_money(frozen_q[0]['net_after_fees_usd'])}.")
    L.append(f"- Other quarters cut by filter: {', '.join(cuts) if cuts else 'none'} (a quarter counts as cut if paychecks or net after fees is lower than frozen).")
    L.append(f"- Whole stretch: paychecks {filtered['paychecks_taken']} vs {baseline['paychecks_taken']}; fees {fmt_money(filtered['fees_paid_usd'])} vs {fmt_money(baseline['fees_paid_usd'])}; net {fmt_money(filtered['net_after_fees_usd'])} vs {fmt_money(baseline['net_after_fees_usd'])}; pace {filtered['paychecks_per_month']:.3f}/month vs {baseline['paychecks_per_month']:.3f}.")
    if verdict != "better":
        L.append("- **Plain answer:** the quiet-tape filter does **not** fix Q1. The Q1 problem stays open.")
    else:
        L.append("- **Plain answer:** the quiet-tape filter fixes Q1 without cutting Q2-Q4. It is better on this tape.")
    L.append(f"- **One I would keep:** {'Frozen + quiet filter' if verdict == 'better' else 'Frozen ZEC+SUI+NEAR (no filter)'}.")
    L.append("")
    L.append("## 6. Filtered trade quarter counts")
    L.append("")
    L.append("| Quarter | Filtered trades | Stops | Timeouts | Goals | Avg 24m trigger move |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for q in ("Q1", "Q2", "Q3", "Q4"):
        s = filt_stats[q]
        L.append(f"| {q} 2026 | {s['trades']} | {s['stops']} | {s['timeouts']} | {s['goals']} | {s['avg_signal_move_24m_pct']:.2f}% |")
    L.append("")
    L.append("## 7. Funded account details")
    L.append("")
    for label, r in (("Frozen ZEC+SUI+NEAR", baseline), ("Frozen + quiet filter", filtered)):
        L.append(f"**{label}**")
        for a in r["funded_accounts"]:
            L.append(f"- #{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} trades={a['trades']} paychecks={a['paychecks']} withdrawn={fmt_money(a['withdrawn_usd'])} kept={fmt_money(a['kept_usd'])}")
        if not r["funded_accounts"]:
            L.append("- No funded accounts opened.")
        L.append("")
    L.append("## 8. Controls and limits")
    L.append("")
    controls = [
        "Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Q1 trade numbers are actual frozen-run trades; quarter by entry minute; exit outcome is goal/stop/time.",
        "One filter only: skip at entry if zero-volume share over the 1,440 completed prior bars is >25%, or if fewer than 1,440 prior bars exist. Entry, goal, stop, hold, coins, ties, slots and funded rule unchanged.",
        "Quiet minute = 1m bar with V <= 0 from the tape. Filter is fixed before the filtered run.",
        "Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in the quarter. Pending 24h at tape end counted as taken.",
        "Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony's principal question is still open and unchanged from prior runs.",
        "No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_q1_market_filter_rambo.json`, `sequence_zec_q1_market_filter_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    def slim(r):
        return {k: v for k, v in r.items() if k != "trades_log"}

    doc = {
        "format": "scout_sequence_zec_q1_market_filter_result_v1",
        "kind": "sequence_zec_q1_market_filter",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_days": WHOLE_MINUTES / 1440.0,
        "baseline_matches_2105bdb": match,
        "q1_filter": Q1_FILTER,
        "baseline_trade_quarter_stats": base_stats,
        "filtered_trade_quarter_stats": filt_stats,
        "filter_skip_by_quarter_candidates": skip_by_q,
        "baseline_quarters": base_q,
        "filtered_quarters": filt_q,
        "baseline": slim(baseline),
        "filtered": slim(filtered),
        "fixes_q1": fixes_q1,
        "cuts_other_quarters": cuts,
        "verdict": verdict,
        "keeper": "filtered" if verdict == "better" else "frozen_no_filter",
        "plain_answer": ("Filter does not fix Q1; Q1 problem stays open."
                         if verdict != "better" else "Filter fixes Q1 without cutting Q2-Q4."),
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
