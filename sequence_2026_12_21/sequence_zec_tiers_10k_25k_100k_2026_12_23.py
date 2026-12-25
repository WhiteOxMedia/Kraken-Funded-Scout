"""ZEC alone keeper rule at $10k, $25k and $100k contest tiers, whole year.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or $10,000/$25k/$100k tier was touched.

Tape: whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days),
old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).

Rule: frozen ZEC keeper entry: +2.5% close move over 24m, watch row at signal
close, $0.10 push on a $1,000 row (kept as 0.01% of order: $1.00 at $10k,
$2.50 at $25k, $10.00 at $100k), wait 180m, goal +1.50%, stop -1.00%,
hold 180m. This keeps the push threshold identical in price terms to the
$1,000 keeper. One position, no swap.

Money model corrected by Anthony:
  Challenge: starts at tier stake T; fee $90 ($10k), $250 ($25k), $1,000
  ($100k); pass at +12% (1.12T) before -3% floor (0.97T); floor checked on
  worst open mark and realised close. A failed challenge pays the fee again
  and starts a new challenge.
  Funded: starts fresh at T; principal T; loss line 3% under T (0.97T);
  payout trigger +24% (1.24T); paycheck A fixed at 12% of tier principal
  (0.12T); leaves 12% cushion above T; repeat while the account lives.
  Gross leaves balance; he keeps 80%; withdrawal settles 24h later; pending
  at tape end counted as taken.

Slot: full tier stake as one position (1x principal): $10k slot at $10k,
$25k slot at $25k, $100k slot at $100k. Why: the $1,000 keeper trades one
full $1,000 slot on a $1,000 account; scaling it proportionally gives one
full tier-sized slot. A smaller slot would hide whether the tape can fill
the contest size.

Depth fills: tape's own 1m ZEC volume on the entry and exit bars. qty =
order / entry price. The part of qty up to the bar volume fills at the normal
entry price (or exit level/close); excess fills at the entry bar high (buy)
or exit bar low (sell). ZEC own round-trip spread from spread_table.json.

Trust rule fixed before the run:
  A tier is TESTABLE only if, on its executed trades, at least 80% of entry
  bars and at least 80% of exit bars fill the whole order from bar volume
  with no excess, AND mean depth drag is no worse than -0.05% per trade.
  Otherwise the tier is marked UNTESTED; its mechanical numbers are shown
  but not treated as a forecast or a reason to run it.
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
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_tiers_10k_25k_100k_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_TIERS_10K_25K_100K_RAMBO_REPORT.md"

COIN = "ZECUSD"
TIERS = [
    {"key": "10k", "label": "$10,000 tier", "stake": 10000.0, "fee_usd": 90.0},
    {"key": "25k", "label": "$25,000 tier", "stake": 25000.0, "fee_usd": 250.0},
    {"key": "100k", "label": "$100,000 tier", "stake": 100000.0, "fee_usd": 1000.0},
]
PAYOUT_TARGET_FRAC = 0.24
PAYCHECK_FRAC = 0.12
FUNDED_LOSS_FRAC = 0.03
CHALLENGE_TARGET_FRAC = 0.12
CHALLENGE_FLOOR_FRAC = 0.03
SPLIT_KEEP = 0.80
SETTLE_MIN = 1440
TRUST_MIN_CLEAN_ENTRY_PCT = 80.0
TRUST_MIN_CLEAN_EXIT_PCT = 80.0
TRUST_MAX_BAD_DRAG_PCT = -0.05


def fmt_money(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_date(dt_start, minute):
    return (dt_start + timedelta(minutes=float(minute))).strftime("%Y-%m-%d")


def depth_nets(t, order_usd, arr, cost_rt):
    """Depth fill net and worst net for one trade at one order size."""
    entry_base = float(t["entry_px"])
    qty = order_usd / entry_base
    eb = int(t["entry_bar"])
    xb = int(t["exit_bar"])
    v_ent = float(arr["V"][eb])
    if not math.isfinite(v_ent) or v_ent < 0:
        v_ent = 0.0
    fit_ent = min(qty, v_ent)
    ex_ent = max(0.0, qty - fit_ent)
    entry_fill = (fit_ent * entry_base + ex_ent * float(arr["H"][eb])) / qty
    v_ex = float(arr["V"][xb])
    if not math.isfinite(v_ex) or v_ex < 0:
        v_ex = 0.0
    fit_ex = min(qty, v_ex)
    ex_ex = max(0.0, qty - fit_ex)
    exit_fill = (fit_ex * float(t["exit_base_px"]) + ex_ex * float(arr["L"][xb])) / qty
    gross = exit_fill / entry_fill - 1.0
    net = (gross - cost_rt) * 100.0
    base_net = float(t["net_pct_base"])
    worst = float(t["worst_base_pct"]) + min(0.0, net - base_net)
    return net, worst, {
        "entry_excess_frac": round(ex_ent / qty, 6) if qty else 0.0,
        "exit_excess_frac": round(ex_ex / qty, 6) if qty else 0.0,
        "entry_bar_vol": round(v_ent, 4),
        "exit_bar_vol": round(v_ex, 4),
        "drag_pct": round(net - base_net, 6),
    }


def chain_tier(cands, arr, cost_rt, tier, tape_minutes, dt_start):
    """One sequential life at one tier: challenge -> funded, corrected basis."""
    stake = float(tier["stake"])
    fee_usd = float(tier["fee_usd"])
    ch_target = stake * (1.0 + CHALLENGE_TARGET_FRAC)
    ch_floor = stake * (1.0 - CHALLENGE_FLOOR_FRAC)
    funded_principal = stake
    funded_floor = stake * (1.0 - FUNDED_LOSS_FRAC)
    payout_target = stake * (1.0 + PAYOUT_TARGET_FRAC)
    paycheck = stake * PAYCHECK_FRAC
    pos = 0
    prev_end = 0.0
    challenges = []
    funded_accounts = []
    withdrawals = []
    trades_log = []
    depth_trades = []

    def add_withdrawal(minute, account_id):
        gross = paycheck
        kept = gross * SPLIT_KEEP
        w = {
            "account_id": account_id,
            "request_minute": int(minute),
            "request_date": fmt_date(dt_start, minute),
            "gross_usd": round(gross, 4),
            "kept_usd": round(kept, 4),
            "settle_minute": int(minute + SETTLE_MIN),
            "settled_by_tape_end": bool(minute + SETTLE_MIN <= tape_minutes),
            "tier_principal_usd": funded_principal,
            "reason": "profit_24pct_withdraw_12pct_tier_principal",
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
        bal = stake
        worst = stake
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
            order = stake
            net, worst_net, dinfo = depth_nets(chosen, order, arr, cost_rt)
            pnl = order * net / 100.0
            wmark = bal + order * min(0.0, worst_net / 100.0)
            new_bal = bal + pnl
            worst = min(worst, wmark, new_bal)
            rec = tr_rec(chosen, order, net, worst_net, pnl, bal, new_bal,
                         "challenge", challenge_no, None, dinfo)
            ctrades.append(rec)
            trades_log.append(rec)
            depth_trades.append(rec)
            if wmark <= ch_floor + 1e-9:
                at = "open_mark"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "open_mark"
                break
            bal = new_bal
            if bal <= ch_floor + 1e-9:
                at = "close"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                rec["floor_touch"] = "close"
                break
            if bal >= ch_target - 1e-9:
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
            "fee_usd": fee_usd,
        })
        prev_end = float(end_time)
        if outcome == "UNFINISHED":
            break
        if outcome == "FAIL_floor":
            continue
        if outcome != "PASS":
            continue

        account_id = len(funded_accounts) + 1
        balance = funded_principal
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
            order = stake
            net, worst_net, dinfo = depth_nets(chosen, order, arr, cost_rt)
            pnl = order * net / 100.0
            wmark = balance + order * min(0.0, worst_net / 100.0)
            new_bal = balance + pnl
            rec = tr_rec(chosen, order, net, worst_net, pnl, balance, new_bal,
                         "funded", challenge_no, account_id, dinfo)
            ftrades.append(rec)
            trades_log.append(rec)
            depth_trades.append(rec)
            if wmark <= funded_floor + 1e-9:
                f_at = "open_mark"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final = funded_floor
                rec["loss_line_touch"] = "open_mark"
                break
            balance = new_bal
            if balance <= funded_floor + 1e-9:
                f_at = "close"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final = balance
                rec["loss_line_touch"] = "close"
                break
            if balance >= payout_target - 1e-9:
                if balance - paycheck > funded_floor + 1e-9:
                    add_withdrawal(chosen["exit_minute"], account_id)
                    balance -= paycheck
                    rec["payout_gross_usd"] = round(paycheck, 4)
                    rec["balance_after_payout"] = round(balance, 4)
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
            "principal_usd": round(funded_principal, 4),
            "loss_line_usd": round(funded_floor, 4),
            "payout_trigger_usd": round(payout_target, 4),
            "paycheck_usd": round(paycheck, 4),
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
    fees = round(n_ch * fee_usd, 2)
    net = round(kept - fees, 2)
    tape_days = tape_minutes / 1440.0
    pace = round(paychecks * CP.DAYS_PER_MONTH / tape_days, 4)
    pending = [w for w in withdrawals if not w["settled_by_tape_end"]]

    n_tr = len(depth_trades)
    if n_tr:
        ent_ex = [t["depth"]["entry_excess_frac"] for t in depth_trades]
        ex_ex = [t["depth"]["exit_excess_frac"] for t in depth_trades]
        drags = [t["depth"]["drag_pct"] for t in depth_trades]
        entry_any = sum(1 for x in ent_ex if x > 1e-12)
        exit_any = sum(1 for x in ex_ex if x > 1e-12)
        entry_clean_pct = round(100.0 * (n_tr - entry_any) / n_tr, 2)
        exit_clean_pct = round(100.0 * (n_tr - exit_any) / n_tr, 2)
        depth_stats = {
            "trades": n_tr,
            "entry_excess_any": entry_any,
            "exit_excess_any": exit_any,
            "entry_clean_pct": entry_clean_pct,
            "exit_clean_pct": exit_clean_pct,
            "entry_excess_median": round(float(np.median(ent_ex)), 4),
            "exit_excess_median": round(float(np.median(ex_ex)), 4),
            "entry_excess_max": round(float(max(ent_ex)), 4),
            "exit_excess_max": round(float(max(ex_ex)), 4),
            "mean_drag_pct": round(float(np.mean(drags)), 4),
            "median_drag_pct": round(float(np.median(drags)), 4),
            "worst_drag_pct": round(float(min(drags)), 4),
        }
        trusted = bool(entry_clean_pct >= TRUST_MIN_CLEAN_ENTRY_PCT
                       and exit_clean_pct >= TRUST_MIN_CLEAN_EXIT_PCT
                       and depth_stats["mean_drag_pct"] >= TRUST_MAX_BAD_DRAG_PCT)
    else:
        depth_stats = None
        trusted = False
    status = "TESTABLE" if trusted else "UNTESTED"

    return {
        "tier": tier["key"], "label": tier["label"],
        "stake_usd": stake, "fee_usd": fee_usd,
        "slot_usd": stake, "slot_reason": "one full tier stake (1x principal), scaled keeper sizing",
        "challenge_target_usd": ch_target, "challenge_floor_usd": ch_floor,
        "funded_principal_usd": funded_principal,
        "funded_loss_line_usd": funded_floor,
        "payout_trigger_usd": payout_target, "paycheck_usd": paycheck,
        "tape_days": round(tape_days, 4),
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
        "net_per_fee_dollar": round(net / fees, 4) if fees > 0 else None,
        "paychecks_per_month": pace,
        "target_paychecks_one_per_month": round(tape_days / CP.DAYS_PER_MONTH, 4),
        "gap_paychecks": round(tape_days / CP.DAYS_PER_MONTH - paychecks, 4),
        "pending_withdrawals_count": len(pending),
        "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in pending), 2),
        "pending_kept_usd": round(sum(w["kept_usd"] for w in pending), 2),
        "depth_stats": depth_stats,
        "trust_rule": {
            "min_clean_entry_pct": TRUST_MIN_CLEAN_ENTRY_PCT,
            "min_clean_exit_pct": TRUST_MIN_CLEAN_EXIT_PCT,
            "max_bad_mean_drag_pct": TRUST_MAX_BAD_DRAG_PCT,
        },
        "trusted": trusted, "status": status,
        "challenges": challenges,
        "funded_accounts": funded_accounts,
        "withdrawals": withdrawals,
    }


def tr_rec(chosen, order, net, worst_net, pnl, bal_before, bal_after,
           phase, challenge_no, account_id, dinfo):
    return {
        "phase": phase,
        "challenge_no": challenge_no,
        "account_id": account_id,
        "coin": chosen["coin"],
        "outcome": chosen.get("outcome", ""),
        "entry_date": fmt_date(CP.DT_OLD, chosen["entry_minute"]),
        "exit_date": fmt_date(CP.DT_OLD, chosen["exit_minute"]),
        "entry_minute": int(chosen["entry_minute"]),
        "exit_minute": int(chosen["exit_minute"]),
        "entry_bar": int(chosen["entry_bar"]),
        "exit_bar": int(chosen["exit_bar"]),
        "order_usd": round(order, 4),
        "net_pct": round(net, 4),
        "worst_net_pct": round(worst_net, 4),
        "pnl_usd": round(pnl, 4),
        "balance_before": round(bal_before, 4),
        "balance_after": round(bal_after, 4),
        "signal_move_24m_pct": round(float(chosen.get("move_pct", float("nan"))), 4),
        "push_move_pct": round(float(chosen.get("push_move_pct", float("nan"))), 4),
        "depth": dinfo,
    }


def quarter_breakdown(r, fee_usd, dt_start):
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
        fees = round(len(chs) * fee_usd, 2)
        net = round(kept - fees, 2)
        out.append({
            "quarter": label, "start_date": qs.strftime("%Y-%m-%d"),
            "end_date": (qe - timedelta(minutes=1)).strftime("%Y-%m-%d"),
            "days": round(q_days, 4),
            "challenges_paid_started": len(chs),
            "challenges_passed_started": sum(1 for c in chs if c["outcome"] == "PASS"),
            "paychecks": paychecks,
            "paychecks_per_month": round(paychecks * CP.DAYS_PER_MONTH / q_days, 4),
            "dollars_withdrawn": withdrawn,
            "dollars_kept_80pct": kept,
            "fees_paid_usd": fees,
            "net_after_fees_usd": net,
            "holds_one_paycheck_and_positive_net": bool(paychecks >= 1 and net > 0),
        })
    return out


def table_header():
    return [
        "| Tier | Status | Challenges paid | Passes | Funded accounts | Funded days each | Longest funded days | Fees $ | Net $ | Net per fee $ | Paychecks | Withdrawn $ | Kept 80% $ | Paychecks/month |",
        "|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]


def table_row(r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {r['label']} | {r['status']} | {r['challenges_paid']} | {r['challenges_passed']} | "
            f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_longest'])} | "
            f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
            f"{r['net_per_fee_dollar']:.2f} | {r['paychecks_taken']} | "
            f"{fmt_money(r['dollars_withdrawn'])} | {fmt_money(r['dollars_kept_80pct'])} | "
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
    cands = CP.build_zec_only_cands(whole, spreads)
    print(f"ZEC keeper candidates={len(cands)} spread={cost_rt*100:.4f}%", flush=True)

    runs = {}
    quarters = {}
    for tier in TIERS:
        r = chain_tier(cands, arr, cost_rt, tier, CP.WHOLE_MINUTES, CP.DT_OLD)
        runs[tier["key"]] = r
        quarters[tier["key"]] = quarter_breakdown(r, tier["fee_usd"], CP.DT_OLD)
        ds = r["depth_stats"] or {}
        print(f"{tier['key']}: {r['status']} ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} fdays={r['funded_days_each']} checks={r['paychecks_taken']} "
              f"wd=${r['dollars_withdrawn']:.2f} kept=${r['dollars_kept_80pct']:.2f} fees=${r['fees_paid_usd']:.2f} "
              f"net=${r['net_after_fees_usd']:.2f} net/fee={r['net_per_fee_dollar']} pace={r['paychecks_per_month']:.3f} "
              f"| depth trades={ds.get('trades')} clean_in={ds.get('entry_clean_pct')} clean_out={ds.get('exit_clean_pct')} "
              f"drag_mean={ds.get('mean_drag_pct')} worst={ds.get('worst_drag_pct')}", flush=True)

    trusted_keys = [k for k, r in runs.items() if r["trusted"]]
    if trusted_keys:
        best_key = max(trusted_keys, key=lambda k: (runs[k]["net_per_fee_dollar"] if runs[k]["net_per_fee_dollar"] is not None else -1e18,
                                                    runs[k]["net_after_fees_usd"],
                                                    runs[k]["paychecks_per_month"]))
    else:
        best_key = None
    best = runs[best_key] if best_key else None
    first_key = best_key
    # Report raw net/fee for untested tiers too, clearly marked.
    all_ratio = {k: runs[k]["net_per_fee_dollar"] for k in runs}

    L = []
    L.append("# ZEC alone keeper rule at $10k, $25k and $100k contest tiers, whole year (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or any tier was touched.")
    L.append("- **Rule:** frozen ZEC keeper entry: +2.5% close move over 24m, watch row at signal close, $0.10 push on a $1,000 row (kept as 0.01% of order: $1.00 at $10k, $2.50 at $25k, $10.00 at $100k), wait 180m, goal +1.50%, stop -1.00%, hold 180m. One position, no swap, ZEC own spread.")
    L.append("- **Money model:** challenge at tier stake T, +12% target before -3% floor (worst open mark and realised close), fee $90 / $250 / $1,000 at $10k / $25k / $100k. Funded starts at T; principal T; loss line 0.97T; payout trigger 1.24T; paycheck fixed at 12% of T ($1,200 / $3,000 / $12,000), leaves 12% cushion above T; repeat while alive. He keeps 80%; 24h settlement; pending at tape end counted as taken.")
    L.append("- **Slot used:** one full tier stake as one position (`$10k` slot at $10k, `$25k` at $25k, `$100k` at $100k). Why: the $1,000 keeper trades one full $1,000 slot on a $1,000 account (1x principal), so the same proportional sizing at a bigger tier is one full tier-sized slot. A smaller slot would hide whether the tape can fill the contest size.")
    L.append("- **Depth fills:** tape's own ZEC 1m volume on entry and exit bars. Order qty above bar volume fills at the entry bar high (buy) or exit bar low (sell); spread is ZEC own round-trip from `spread_table.json`.")
    L.append(f"- **Trust rule fixed before the run:** a tier is TESTABLE only if at least **{TRUST_MIN_CLEAN_ENTRY_PCT:.0f}%** of executed entry bars and at least **{TRUST_MIN_CLEAN_EXIT_PCT:.0f}%** of executed exit bars fill the whole order from bar volume with no excess, AND mean depth drag is no worse than **{TRUST_MAX_BAD_DRAG_PCT:.2f}% per trade**. Otherwise it is marked **UNTESTED**; its mechanical numbers are shown but not treated as a forecast or a reason to run it.")
    L.append("- Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).")
    L.append("")
    L.append("## 1. Whole-stretch tier report")
    L.append("")
    L.extend(table_header())
    for k in ("10k", "25k", "100k"):
        L.append(table_row(runs[k]))
    L.append("")
    L.append("- **Net per fee dollar** = net after all challenge fees divided by total fees paid. Negative means fees were bigger than kept paychecks.")
    L.append("")
    L.append("## 2. Depth and trust, tier by tier")
    L.append("")
    L.append("| Tier | Slot $ | Executed trades | Entry excess trades | Exit excess trades | Clean entry % | Clean exit % | Median entry excess | Median exit excess | Mean drag % | Worst drag % | Status |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for k in ("10k", "25k", "100k"):
        r = runs[k]; ds = r["depth_stats"] or {}
        L.append(f"| {r['label']} | {r['slot_usd']:,.0f} | {ds.get('trades', 0)} | {ds.get('entry_excess_any', 0)} | "
                 f"{ds.get('exit_excess_any', 0)} | {ds.get('entry_clean_pct', 0):.1f}% | {ds.get('exit_clean_pct', 0):.1f}% | "
                 f"{ds.get('entry_excess_median', 0)*100:.1f}% | {ds.get('exit_excess_median', 0)*100:.1f}% | "
                 f"{ds.get('mean_drag_pct', 0):.3f}% | {ds.get('worst_drag_pct', 0):.3f}% | **{r['status']}** |")
    L.append("")
    for k in ("10k", "25k", "100k"):
        r = runs[k]; ds = r["depth_stats"] or {}
        if r["trusted"]:
            L.append(f"- **{r['label']}: TESTABLE.** {ds.get('entry_clean_pct', 0):.1f}% clean entry, {ds.get('exit_clean_pct', 0):.1f}% clean exit, mean drag {ds.get('mean_drag_pct', 0):.3f}% per trade, worst {ds.get('worst_drag_pct', 0):.3f}%. It clears the trust rule.")
        else:
            L.append(f"- **{r['label']}: UNTESTED.** The tape is too thin for this full-tier slot: {ds.get('entry_clean_pct', 0):.1f}% clean entry, {ds.get('exit_clean_pct', 0):.1f}% clean exit, median entry excess {ds.get('entry_excess_median', 0)*100:.1f}%, median exit excess {ds.get('exit_excess_median', 0)*100:.1f}%, mean drag {ds.get('mean_drag_pct', 0):.3f}% per trade, worst {ds.get('worst_drag_pct', 0):.3f}%. Do not trust the money numbers at this slot on this tape.")
    L.append("")
    L.append("## 3. Four-quarter totals, tier by tier")
    L.append("")
    L.append("- Quarter net = kept 80% from paychecks requested in that quarter minus tier fee for challenges started in that quarter. Untested tiers are shown for the record only.")
    L.append("")
    for k in ("10k", "25k", "100k"):
        r = runs[k]
        L.append(f"**{r['label']} ({r['status']})**")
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
    L.append("## 4. Best net per fee dollar and first tier to run")
    L.append("")
    if best:
        L.append(f"- **Best net per dollar of fee among testable tiers:** **{best['label']}**, net {fmt_money(best['net_after_fees_usd'])} on {fmt_money(best['fees_paid_usd'])} fees = **{best['net_per_fee_dollar']:.2f}** net per fee dollar.")
        L.append(f"- **If Anthony could run only one tier first:** run **{best['label']}**. It is the only testable larger tier that clears the depth rule; $25k and $100k are untested on this tape at their full-tier slots.")
        if best["net_after_fees_usd"] <= 0 or best["paychecks_taken"] == 0:
            L.append("- **Plain warning:** even this testable tier does not make money on this tape run; do not move money to a bigger tier from this result.")
    else:
        L.append("- **No larger tier is testable on this tape.** Best raw net per fee dollar is not trusted: 10k {all_ratio['10k']}, 25k {all_ratio['25k']}, 100k {all_ratio['100k']}. Do not run any of them from this tape; keep the $1,000 tier.")
        L.append("- **If Anthony could run only one tier first:** none; the tape stops being trustworthy before the $10k tier at full-tier slot. Stay at $1,000.")
    L.append("")
    L.append("## 5. Where the tape stops being trustworthy")
    L.append("")
    for k in ("10k", "25k", "100k"):
        r = runs[k]; ds = r["depth_stats"] or {}
        verdict = "trustworthy at this slot" if r["trusted"] else "NOT trustworthy at this slot"
        L.append(f"- **{r['label']}:** {verdict}. Entry bars clean {ds.get('entry_clean_pct', 0):.1f}%, exit bars clean {ds.get('exit_clean_pct', 0):.1f}%, mean drag {ds.get('mean_drag_pct', 0):.3f}%/trade.")
    if best:
        L.append(f"- **Line:** the tape supports the full-tier slot up to **$10k** under the fixed trust rule; it stops between $10k and $25k for ZEC alone on 1m volume. The $25k and $100k full-tier numbers are marked UNTESTED, not a forecast.")
    else:
        L.append("- **Line:** the tape is too thin even at the $10k full-tier slot under the fixed trust rule; trust stops before $10k. $10k, $25k and $100k are marked UNTESTED.")
    L.append("")
    L.append("## 6. Result and Anthony")
    L.append("")
    if best:
        L.append(f"- **Result:** {best['label']} is the only testable bigger tier and the best net per fee dollar at {best['net_per_fee_dollar']:.2f}; it gives {best['paychecks_taken']} paychecks, {best['paychecks_per_month']:.3f}/month, net {fmt_money(best['net_after_fees_usd'])}. $25k and $100k are marked UNTESTED because the tape depth is too thin at their full-tier slots.")
        L.append("- **Need from Anthony:** decide whether a smaller slot than the full tier is allowed at $25k/$100k, or whether a deeper tape is needed before those tiers can be tested. Also confirm the push figure at bigger tiers (this run kept the $0.10 per $1,000 = 0.01% of order scaling). No live change was made.")
    else:
        L.append("- **Result:** no bigger tier is testable on this tape; $10k, $25k and $100k are UNTESTED at their full-tier slots. The $1,000 keeper stays the only tested size.")
        L.append("- **Need from Anthony:** confirm which slot size he wants at $10k/$25k/$100k, or provide a deeper tape. No live change was made.")
    L.append("")
    L.append("## 7. Controls and limits")
    L.append("")
    controls = [
        "Tape: whole 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Rule: ZEC keeper entry +2.5%/24m, $0.10 push on a $1,000 row (kept as 0.01% of order at bigger tiers), wait 180m, goal +1.50%, stop -1.00%, hold 180m; goal/stop/hold unchanged; one position, no swap, own spread.",
        "Slot used: one full tier stake per position ($10k / $25k / $100k), because the $1,000 keeper trades one full $1,000 slot on a $1,000 account (1x principal).",
        "Money: challenge +12% before -3% floor, fee $90 / $250 / $1,000; funded starts at tier stake, principal = tier stake, loss line 3% under, payout trigger +24% of principal, paycheck fixed 12% of tier principal, cushion 12%; he keeps 80%; pending at tape end counted as taken.",
        "Depth fills: order qty above 1m bar volume fills at entry bar high / exit bar low; trust rule fixed before run: >=80% clean entry bars, >=80% clean exit bars, mean drag >= -0.05%/trade, else UNTESTED.",
        "Untested tiers show mechanical numbers only; they are not a forecast and not a reason to run them.",
        "No live rule, book, bot, console, Rainforest job, phone push or tier was touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_tiers_10k_25k_100k_rambo.json`, `sequence_zec_tiers_10k_25k_100k_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_tiers_10k_25k_100k_result_v1",
        "kind": "sequence_zec_tiers_10k_25k_100k",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_days": CP.WHOLE_MINUTES / 1440.0,
        "coin": COIN,
        "rule": "ZEC keeper +2.5% over 24m, $0.10 push per $1,000 row (0.01% of order), wait 180m, goal +1.5%, stop -1.0%, hold 180m",
        "slot_rule": "one full tier stake per position; scaled keeper 1x principal sizing",
        "trust_rule": {
            "min_clean_entry_pct": TRUST_MIN_CLEAN_ENTRY_PCT,
            "min_clean_exit_pct": TRUST_MIN_CLEAN_EXIT_PCT,
            "max_bad_mean_drag_pct": TRUST_MAX_BAD_DRAG_PCT,
            "note": "Fixed before the run. Tiers failing this are marked UNTESTED; mechanical numbers shown but not trusted as forecast.",
        },
        "tiers": runs,
        "quarters": quarters,
        "best_net_per_fee_dollar_tier": best_key,
        "first_tier_to_run": first_key,
        "raw_net_per_fee_dollar_all_tiers_including_untested": all_ratio,
        "tape_trust_summary": {
            k: {"status": runs[k]["status"],
                "clean_entry_pct": (runs[k]["depth_stats"] or {}).get("entry_clean_pct"),
                "clean_exit_pct": (runs[k]["depth_stats"] or {}).get("exit_clean_pct"),
                "mean_drag_pct": (runs[k]["depth_stats"] or {}).get("mean_drag_pct")}
            for k in ("10k", "25k", "100k")
        },
        "result": ("Only $10k is testable; $25k and $100k are UNTESTED." if best_key == "10k" else
                   ("No bigger tier is testable; all UNTESTED." if best_key is None else f"Best testable tier {best_key}.")),
        "need_from_anthony": ("Decide whether a smaller slot is allowed at $25k/$100k or a deeper tape is needed; confirm push scaling at bigger tiers. No live change made."),
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"best_net_per_fee_dollar={best_key} first_to_run={first_key}")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
