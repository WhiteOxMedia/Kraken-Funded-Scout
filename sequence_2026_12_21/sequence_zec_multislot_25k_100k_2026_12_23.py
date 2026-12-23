"""ZEC keeper at $25k and $100k tiers: one full slot vs several $5,000 slots.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or tier was touched.

Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days),
old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).

Rule: frozen ZEC keeper: +2.5% close move over 24m, watch row at signal close,
$0.10 push on a $1,000 row, wait 180m, goal +1.50%, stop -1.00%, hold 180m.
ZEC own round-trip spread. Paper only.

Tier versions:
  25k_full   : $25,000 account, one $25,000 position at a time.
  25k_5x5k   : $25,000 account, 5 slots of $5,000, up to 5 positions at once.
  100k_full  : $100,000 account, one $100,000 position at a time.
  100k_20x5k : $100,000 account, 20 slots of $5,000, up to 20 positions at once.

Multi-slot rules fixed before the run:
  - Each signal gets one slot of $5,000 and no more. If fewer trades are open
    than slots, unused slots stay in cash; a trade is never enlarged to fill
    idle slots.
  - Up to N slots can hold N different trades at the same time.
  - Signals are sorted by push timestamp. If more signals want a slot at the
    same bar than slots are free, earliest push gets the slot; an exact tie
    goes to the lower signal_no (the earlier signal).
  - A slot is freed on the trade's exit bar before entries on that bar.
  - One challenge/funded account per tier. Challenge starts with tier size T,
    fee $250 at $25k or $1,000 at $100k, pass at +12% (1.12T) before -3%
    floor (0.97T). Funded starts fresh at T, loss line 0.97T, payout trigger
    1.24T, paycheck fixed at 12% of T ($3,000 at $25k, $12,000 at $100k),
    leaves 12% cushion above T. He keeps 80%; 24h settlement; pending at tape
    end counted as taken.
  - Open-mark floor uses each open slot marked at that bar's low against its
    depth-adjusted entry fill less spread. If a phase ends at a bar, any other
    open slots are closed at that bar's close with depth fills.
  - Full-slot versions use the same single-position chain as the prior tier
    run, so their numbers match that report.

Trust rule fixed before the run:
  A version is TESTABLE only if on its executed trades at least 80% of entry
  bars and at least 80% of exit bars fill the whole order from bar volume with
  no excess, AND mean depth drag is no worse than -0.05% per trade.

Depth fills: tape's own ZEC 1m volume on entry and exit bars. qty = order /
entry price. Part up to bar volume fills at normal entry price (or exit
level/close); excess fills at entry bar high (buy) or exit bar low (sell).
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
import sequence_zec_tiers_10k_25k_100k_2026_12_23 as T

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_zec_multislot_25k_100k_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZEC_MULTISLOT_25K_100K_RAMBO_REPORT.md"

COIN = "ZECUSD"
TIER_25K = {"key": "25k", "label": "$25,000 tier", "stake": 25000.0, "fee_usd": 250.0}
TIER_100K = {"key": "100k", "label": "$100,000 tier", "stake": 100000.0, "fee_usd": 1000.0}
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
SLOT_SIZE = 5000.0

TIE_RULE = ("earliest push timestamp first; on an exact same-time tie, lower "
            "signal_no (the earlier signal) first; exits free slots before "
            "entries on the same bar")
PARTIAL_SLOTS_RULE = ("one $5,000 slot per trade and no more; unused slots "
                      "stay in cash and are never added to an open trade")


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


def depth_fill(t, order_usd, arr, cost_rt):
    """Depth fill for one trade: net, worst net, entry fill, qty, depth info."""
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
    dinfo = {
        "entry_excess_frac": round(ex_ent / qty, 6) if qty else 0.0,
        "exit_excess_frac": round(ex_ex / qty, 6) if qty else 0.0,
        "entry_bar_vol": round(v_ent, 4),
        "exit_bar_vol": round(v_ex, 4),
        "drag_pct": round(net - base_net, 6),
    }
    return net, worst, entry_fill, qty, dinfo


def force_close_fill(p, bar, arr, cost_rt):
    """Close an open position at bar close with depth; return net and depth."""
    qty = p["qty"]
    xb = int(bar)
    exit_base = float(arr["C"][xb])
    v_ex = float(arr["V"][xb])
    if not math.isfinite(v_ex) or v_ex < 0:
        v_ex = 0.0
    fit_ex = min(qty, v_ex)
    ex_ex = max(0.0, qty - fit_ex)
    exit_fill = (fit_ex * exit_base + ex_ex * float(arr["L"][xb])) / qty
    gross = exit_fill / p["entry_fill"] - 1.0
    net = (gross - cost_rt) * 100.0
    drag = net - p["base_net"]
    dinfo = {
        "entry_excess_frac": p["entry_dinfo"]["entry_excess_frac"],
        "exit_excess_frac": round(ex_ex / qty, 6) if qty else 0.0,
        "entry_bar_vol": p["entry_dinfo"]["entry_bar_vol"],
        "exit_bar_vol": round(v_ex, 4),
        "drag_pct": round(drag, 6),
    }
    worst = float(p["cand"]["worst_base_pct"]) + min(0.0, drag)
    return net, worst, dinfo


def make_trade_rec(p, net, worst, pnl, bal_before, bal_after, dinfo,
                   phase, challenge_no, account_id, exit_bar, dt_start,
                   forced=False):
    c = p["cand"]
    rec = {
        "phase": phase,
        "challenge_no": challenge_no,
        "account_id": account_id,
        "coin": c["coin"],
        "outcome": c.get("outcome", ""),
        "entry_date": fmt_date(dt_start, c["entry_minute"]),
        "exit_date": fmt_date(dt_start, exit_bar),
        "entry_minute": int(c["entry_minute"]),
        "exit_minute": int(exit_bar),
        "entry_bar": int(c["entry_bar"]),
        "exit_bar": int(exit_bar),
        "order_usd": round(p["order"], 4),
        "net_pct": round(net, 4),
        "worst_net_pct": round(worst, 4),
        "pnl_usd": round(pnl, 4),
        "balance_before": round(bal_before, 4),
        "balance_after": round(bal_after, 4),
        "signal_move_24m_pct": round(float(c.get("move_pct", float("nan"))), 4),
        "push_move_pct": round(float(c.get("push_move_pct", float("nan"))), 4),
        "depth": dinfo,
    }
    if forced:
        rec["forced_close"] = True
    return rec


def chain_multislot(cands, arr, cost_rt, tier, n_slots, tape_minutes, dt_start,
                    slot_usd=None):
    """Chain tier accounts with up to n_slots concurrent slot positions."""
    stake = float(tier["stake"])
    fee_usd = float(tier["fee_usd"])
    ch_target = stake * (1.0 + CHALLENGE_TARGET_FRAC)
    ch_floor = stake * (1.0 - CHALLENGE_FLOOR_FRAC)
    funded_principal = stake
    funded_floor = stake * (1.0 - FUNDED_LOSS_FRAC)
    payout_target = stake * (1.0 + PAYOUT_TARGET_FRAC)
    paycheck = stake * PAYCHECK_FRAC
    order = float(slot_usd) if slot_usd is not None else SLOT_SIZE

    pos = 0
    n_c = len(cands)
    prev_end = 0.0
    challenges = []
    funded_accounts = []
    withdrawals = []
    trades_log = []
    depth_trades = []
    skipped_full = 0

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

    def new_position(c):
        net, worst, entry_fill, qty, dinfo = depth_fill(c, order, arr, cost_rt)
        return {
            "cand": c,
            "entry_bar": int(c["entry_bar"]),
            "exit_bar": int(c["exit_bar"]),
            "order": order,
            "net": net,
            "worst": worst,
            "entry_fill": entry_fill,
            "qty": qty,
            "entry_dinfo": dinfo,
            "base_net": float(c["net_pct_base"]),
            "pnl": order * net / 100.0,
        }

    def phase_run(phase, start_time, start_bal, target, floor, challenge_no,
                  account_id):
        nonlocal pos, skipped_full
        bal = float(start_bal)
        worst = bal
        active = []
        trades = []
        outcome = None
        at = None
        end_bar = None
        hit_floor = False
        # Skip candidates that started before this phase.
        while pos < n_c and cands[pos]["entry_bar"] < start_time:
            pos += 1
        current_bar = int(math.floor(start_time))
        last_checked = current_bar
        while True:
            next_entry = int(cands[pos]["entry_bar"]) if pos < n_c else None
            next_exit = min((p["exit_bar"] for p in active), default=None)
            if next_entry is None and next_exit is None:
                outcome = "UNFINISHED" if phase == "challenge" else "tape_end"
                end_bar = float(tape_minutes)
                break
            next_bar = min(x for x in (next_entry, next_exit) if x is not None)

            # Mark open slots at every bar up to the next event, using bar low.
            if active and next_bar > last_checked:
                for b in range(last_checked + 1, next_bar + 1):
                    mark = bal
                    for p in active:
                        if p["entry_bar"] < b <= p["exit_bar"]:
                            pct = (float(arr["L"][b]) / p["entry_fill"] - 1.0
                                   - cost_rt) * 100.0
                            if pct < 0.0:
                                mark += p["order"] * pct / 100.0
                    worst = min(worst, mark)
                    if mark <= floor + 1e-9:
                        hit_floor = True
                        outcome = "FAIL_floor" if phase == "challenge" else "loss_line"
                        at = "open_mark"
                        end_bar = float(b)
                        break
                last_checked = max(last_checked, next_bar)
            elif not active:
                last_checked = max(last_checked, next_bar)
            if hit_floor:
                # Force close all open slots at the breach bar close.
                while active:
                    p = active.pop(0)
                    net_f, worst_f, dinfo = force_close_fill(p, int(end_bar), arr, cost_rt)
                    pnl = p["order"] * net_f / 100.0
                    before = bal
                    bal += pnl
                    worst = min(worst, bal)
                    rec = make_trade_rec(p, net_f, worst_f, pnl, before, bal, dinfo,
                                         phase, challenge_no, account_id,
                                         int(end_bar), dt_start, forced=True)
                    trades.append(rec)
                    trades_log.append(rec)
                    depth_trades.append(rec)
                break

            # Close positions whose exit is on this bar. Exit frees a slot first.
            closing = sorted([p for p in active if p["exit_bar"] <= next_bar],
                             key=lambda p: (p["exit_bar"], p["entry_bar"],
                                            p["cand"].get("signal_no", 0)))
            ended = False
            for p in closing:
                active.remove(p)
                pnl = p["pnl"]
                before = bal
                bal += pnl
                worst = min(worst, bal)
                rec = make_trade_rec(p, p["net"], p["worst"], pnl, before, bal,
                                     p["entry_dinfo"], phase, challenge_no,
                                     account_id, p["exit_bar"], dt_start)
                trades.append(rec)
                trades_log.append(rec)
                depth_trades.append(rec)
                if bal <= floor + 1e-9:
                    outcome = "FAIL_floor" if phase == "challenge" else "loss_line"
                    at = "close"
                    end_bar = float(next_bar)
                    ended = True
                    break
                if phase == "funded" and bal >= payout_target - 1e-9:
                    if bal - paycheck > floor + 1e-9:
                        add_withdrawal(next_bar, account_id)
                        bal -= paycheck
                        rec["payout_gross_usd"] = round(paycheck, 4)
                        rec["balance_after_payout"] = round(bal, 4)
                if phase == "challenge" and bal >= target - 1e-9:
                    outcome = "PASS"
                    end_bar = float(next_bar)
                    ended = True
                    break
            if ended:
                # Close any other open slots at this bar's close.
                while active:
                    p = active.pop(0)
                    net_f, worst_f, dinfo = force_close_fill(p, int(end_bar), arr, cost_rt)
                    pnl = p["order"] * net_f / 100.0
                    before = bal
                    bal += pnl
                    worst = min(worst, bal)
                    rec = make_trade_rec(p, net_f, worst_f, pnl, before, bal, dinfo,
                                         phase, challenge_no, account_id,
                                         int(end_bar), dt_start, forced=True)
                    trades.append(rec)
                    trades_log.append(rec)
                    depth_trades.append(rec)
                break

            # Open new slots for signals entering on this bar.
            while pos < n_c and cands[pos]["entry_bar"] < next_bar:
                pos += 1
            while pos < n_c and int(cands[pos]["entry_bar"]) == next_bar:
                if len(active) < n_slots:
                    active.append(new_position(cands[pos]))
                else:
                    skipped_full += 1
                pos += 1
            current_bar = next_bar

        return {
            "outcome": outcome, "at": at, "end_time": float(end_bar),
            "balance": bal, "worst_balance": worst,
            "trades": trades,
        }

    while True:
        idx = pos
        while idx < n_c and cands[idx]["entry_bar"] < prev_end:
            idx += 1
        if idx >= n_c:
            break
        pos = idx
        challenge_no = len(challenges) + 1
        start_time = float(prev_end)
        pr = phase_run("challenge", start_time, stake, ch_target, ch_floor,
                       challenge_no, None)
        outcome = pr["outcome"]
        end_time = pr["end_time"]
        challenges.append({
            "challenge_no": challenge_no,
            "start_date": fmt_date(dt_start, start_time),
            "end_date": fmt_date(dt_start, end_time),
            "start_minute": int(start_time),
            "end_minute": int(end_time),
            "days": round((end_time - start_time) / 1440.0, 4),
            "outcome": outcome,
            "floor_at": pr["at"],
            "trades": len(pr["trades"]),
            "final_balance": round(float(pr["balance"]), 4),
            "worst_balance": round(float(pr["worst_balance"]), 4),
            "fee_usd": fee_usd,
        })
        prev_end = end_time
        if outcome == "UNFINISHED":
            break
        if outcome == "FAIL_floor":
            continue
        if outcome != "PASS":
            continue

        account_id = len(funded_accounts) + 1
        fstart_time = float(end_time)
        w_before = len(withdrawals)
        fr = phase_run("funded", fstart_time, funded_principal, payout_target,
                       funded_floor, challenge_no, account_id)
        f_outcome = fr["outcome"]
        f_end_time = fr["end_time"]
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
            "loss_at": fr["at"],
            "principal_usd": round(funded_principal, 4),
            "loss_line_usd": round(funded_floor, 4),
            "payout_trigger_usd": round(payout_target, 4),
            "paycheck_usd": round(paycheck, 4),
            "final_balance": round(float(fr["balance"]), 4),
            "trades": len(fr["trades"]),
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
    pass_days = [c["days"] for c in challenges if c["outcome"] == "PASS"]
    pass_day_stats = {
        "passed_challenges": len(pass_days),
        "median_days_to_pass": round(float(np.median(pass_days)), 4) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 4) if pass_days else None,
        "fastest_days_to_pass": round(float(min(pass_days)), 4) if pass_days else None,
    }

    return {
        "tier": tier["key"], "label": tier["label"],
        "version_label": f"{tier['label']} — {n_slots} slots of $5,000",
        "slots": n_slots, "slot_usd": order,
        "slot_rule": (f"{n_slots} slots of ${order:,.0f}; {TIE_RULE}; {PARTIAL_SLOTS_RULE}"),
        "tie_rule": TIE_RULE, "partial_slots_rule": PARTIAL_SLOTS_RULE,
        "stake_usd": stake, "fee_usd": fee_usd,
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
        "challenge_pass_day_stats": pass_day_stats,
        "funded_accounts_opened": len(funded_accounts),
        "funded_accounts_ended_loss_line": sum(1 for a in funded_accounts if a["outcome"] == "loss_line"),
        "funded_accounts_alive_at_tape_end": sum(1 for a in funded_accounts if a["outcome"] == "tape_end"),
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
        "net_per_fee_dollar": round(net / fees, 4) if fees > 0 else None,
        "paychecks_per_month": pace,
        "target_paychecks_one_per_month": round(tape_days / CP.DAYS_PER_MONTH, 4),
        "gap_paychecks": round(tape_days / CP.DAYS_PER_MONTH - paychecks, 4),
        "pending_withdrawals_count": len(pending),
        "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in pending), 2),
        "pending_kept_usd": round(sum(w["kept_usd"] for w in pending), 2),
        "skipped_signals_slots_full": skipped_full,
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
        "trades": trades_log,
    }


def depth_control_stats(cands, order_usd, arr, cost_rt):
    """Same all-candidate depth control at one order size."""
    ent_ex, ex_ex, drags = [], [], []
    for t in cands:
        _net, _worst, _ef, _qty, dinfo = depth_fill(t, order_usd, arr, cost_rt)
        ent_ex.append(dinfo["entry_excess_frac"])
        ex_ex.append(dinfo["exit_excess_frac"])
        drags.append(dinfo["drag_pct"])
    n = len(cands)
    entry_any = sum(1 for x in ent_ex if x > 1e-12)
    exit_any = sum(1 for x in ex_ex if x > 1e-12)
    ds = {
        "order_usd": order_usd,
        "trades": n,
        "entry_clean_pct": round(100.0 * (n - entry_any) / n, 2) if n else 0.0,
        "exit_clean_pct": round(100.0 * (n - exit_any) / n, 2) if n else 0.0,
        "entry_excess_median": round(float(np.median(ent_ex)), 4) if n else 0.0,
        "exit_excess_median": round(float(np.median(ex_ex)), 4) if n else 0.0,
        "mean_drag_pct": round(float(np.mean(drags)), 4) if n else 0.0,
        "worst_drag_pct": round(float(min(drags)), 4) if n else 0.0,
    }
    ds["trusted"] = bool(ds["entry_clean_pct"] >= TRUST_MIN_CLEAN_ENTRY_PCT
                         and ds["exit_clean_pct"] >= TRUST_MIN_CLEAN_EXIT_PCT
                         and ds["mean_drag_pct"] >= TRUST_MAX_BAD_DRAG_PCT)
    return ds


def table_header_summary():
    return [
        "| Version | Status | Slots | Challenges | Passes | Funded accounts | Funded days each | Longest funded days | Fees $ | Net $ | Paychecks | Withdrawn $ | Kept 80% $ | Paychecks/month |",
        "|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]


def table_row_summary(r):
    days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
    return (f"| {r['version_label']} | {r['status']} | {r['slots']} | "
            f"{r['challenges_paid']} | {r['challenges_passed']} | "
            f"{r['funded_accounts_opened']} | {days_each} | "
            f"{fmt_days(r['funded_days_longest'])} | {fmt_money(r['fees_paid_usd'])} | "
            f"{fmt_money(r['net_after_fees_usd'])} | {r['paychecks_taken']} | "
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

    # Full-slot versions reuse the prior single-position tier chain.
    runs = {}
    quarters = {}
    for key, tier, n_slots, label in [
        ("25k_full", TIER_25K, 1, "$25,000 tier — one full $25,000 slot"),
        ("100k_full", TIER_100K, 1, "$100,000 tier — one full $100,000 slot"),
    ]:
        r = T.chain_tier(cands, arr, cost_rt, tier, CP.WHOLE_MINUTES, CP.DT_OLD)
        r["slots"] = 1
        r["slot_usd"] = tier["stake"]
        r["version_label"] = label
        r["slot_rule"] = "one full tier stake as one position"
        r["tie_rule"] = "one slot; no tie"
        r["partial_slots_rule"] = "one full tier stake per trade"
        pass_days = [c["days"] for c in r["challenges"] if c["outcome"] == "PASS"]
        r["challenge_pass_day_stats"] = {
            "passed_challenges": len(pass_days),
            "median_days_to_pass": round(float(np.median(pass_days)), 4) if pass_days else None,
            "worst_days_to_pass": round(float(max(pass_days)), 4) if pass_days else None,
            "fastest_days_to_pass": round(float(min(pass_days)), 4) if pass_days else None,
        }
        runs[key] = r
        quarters[key] = T.quarter_breakdown(r, tier["fee_usd"], CP.DT_OLD)
        ds = r["depth_stats"] or {}
        print(f"{key}: {r['status']} ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} checks={r['paychecks_taken']} "
              f"wd=${r['dollars_withdrawn']:.2f} kept=${r['dollars_kept_80pct']:.2f} "
              f"fees=${r['fees_paid_usd']:.2f} net=${r['net_after_fees_usd']:.2f} "
              f"pace={r['paychecks_per_month']:.3f} clean_in={ds.get('entry_clean_pct')} "
              f"clean_out={ds.get('exit_clean_pct')} drag={ds.get('mean_drag_pct')}", flush=True)

    for key, tier, n_slots, label in [
        ("25k_5x5k", TIER_25K, 5, "$25,000 tier — 5 slots of $5,000"),
        ("100k_20x5k", TIER_100K, 20, "$100,000 tier — 20 slots of $5,000"),
    ]:
        r = chain_multislot(cands, arr, cost_rt, tier, n_slots, CP.WHOLE_MINUTES, CP.DT_OLD)
        r["version_label"] = label
        runs[key] = r
        quarters[key] = T.quarter_breakdown(r, tier["fee_usd"], CP.DT_OLD)
        ds = r["depth_stats"] or {}
        print(f"{key}: {r['status']} ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} checks={r['paychecks_taken']} "
              f"wd=${r['dollars_withdrawn']:.2f} kept=${r['dollars_kept_80pct']:.2f} "
              f"fees=${r['fees_paid_usd']:.2f} net=${r['net_after_fees_usd']:.2f} "
              f"pace={r['paychecks_per_month']:.3f} trades={ds.get('trades')} "
              f"clean_in={ds.get('entry_clean_pct')} clean_out={ds.get('exit_clean_pct')} "
              f"drag={ds.get('mean_drag_pct')} pass_days={r['challenge_pass_day_stats']}", flush=True)

    depth_controls = {str(int(o)): depth_control_stats(cands, o, arr, cost_rt)
                      for o in (SLOT_SIZE, 25000.0, 100000.0)}

    # Fastest-passing version at $100k by median days to pass; tie by worst days.
    k100 = ["100k_full", "100k_20x5k"]
    valid = [k for k in k100
             if runs[k]["challenge_pass_day_stats"]["median_days_to_pass"] is not None]
    fastest_100k = None
    if valid:
        fastest_100k = min(valid, key=lambda k: (
            runs[k]["challenge_pass_day_stats"]["median_days_to_pass"],
            runs[k]["challenge_pass_day_stats"]["worst_days_to_pass"],
        ))

    def verdict_phrase(k):
        r = runs[k]
        ok = r["trusted"] and r["net_after_fees_usd"] > 0 and r["paychecks_taken"] > 0
        if r["trusted"] and ok:
            return "TESTABLE and profitable on this tape"
        if r["trusted"] and not ok:
            return "TESTABLE but not profitable on this tape"
        return "UNTESTED on this tape"

    # ---------------- Report ----------------
    L = []
    L.append("# ZEC keeper big tiers: one giant slot vs several $5,000 slots (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    L.append("- **Rule:** frozen ZEC keeper: +2.5% close move over 24 minutes, watch row at signal close, $0.10 push on a $1,000 row, wait 180 minutes, goal +1.50%, stop -1.00%, hold 180 minutes, ZEC own round-trip spread. Paper only.")
    L.append("- **Money model (corrected basis):** one challenge/funded account per tier. Challenge starts fresh at tier size T; fee $250 at $25k, $1,000 at $100k; pass at +12% (1.12T) before -3% floor (0.97T), checked on worst open mark and closed balance. Funded starts fresh at T; principal T; loss line 0.97T; payout trigger 1.24T; paycheck fixed at 12% of principal ($3,000 at $25k, $12,000 at $100k), leaves 12% cushion above T, repeat while alive. He keeps 80%; withdrawal settles 24h later; pending at tape end counted as taken.")
    L.append("- **Slot sizing:** one full tier stake as one position for the full-slot versions; $5,000 per trade for the multi-slot versions (5 slots at $25k, 20 slots at $100k). Up to N trades can be open at once.")
    L.append(f"- **Tie for the next slot:** {TIE_RULE}.")
    L.append(f"- **Fewer trades open than slots:** {PARTIAL_SLOTS_RULE}.")
    L.append("- **Open-mark floor:** each open slot is marked at that bar's low against its depth-adjusted entry fill less spread. If a phase ends at a bar, any other open slots are closed at that bar's close with depth fills.")
    L.append(f"- **Trust rule fixed before the run:** TESTABLE only if at least **{TRUST_MIN_CLEAN_ENTRY_PCT:.0f}%** of executed entry bars and **{TRUST_MIN_CLEAN_EXIT_PCT:.0f}%** of executed exit bars fill the whole order from bar volume with no excess, AND mean depth drag is no worse than **{TRUST_MAX_BAD_DRAG_PCT:.2f}% per trade**. Otherwise marked **UNTESTED**.")
    L.append("- Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).")
    L.append("")
    L.append("## 1. Whole-stretch results, four versions")
    L.append("")
    L.extend(table_header_summary())
    for k in ("25k_full", "25k_5x5k", "100k_full", "100k_20x5k"):
        L.append(table_row_summary(runs[k]))
    L.append("")
    L.append("- **Net per fee dollar** = net after all challenge fees divided by total fees paid. Negative means fees were bigger than kept paychecks.")
    L.append("")
    L.append("## 2. Depth and trust: $5,000 slots vs full-size slots")
    L.append("")
    L.append("| Version | Order per trade $ | Executed trades | Clean entry % | Clean exit % | Median entry excess | Median exit excess | Mean drag % | Worst drag % | Status |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for k in ("25k_full", "25k_5x5k", "100k_full", "100k_20x5k"):
        r = runs[k]; ds = r["depth_stats"] or {}
        L.append(f"| {r['version_label']} | {r['slot_usd']:,.0f} | {ds.get('trades', 0)} | "
                 f"{ds.get('entry_clean_pct', 0):.1f}% | {ds.get('exit_clean_pct', 0):.1f}% | "
                 f"{ds.get('entry_excess_median', 0)*100:.1f}% | {ds.get('exit_excess_median', 0)*100:.1f}% | "
                 f"{ds.get('mean_drag_pct', 0):.3f}% | {ds.get('worst_drag_pct', 0):.3f}% | **{r['status']}** |")
    L.append("")
    L.append("**Same-candidate depth control (all 4,446 keeper signals at one order size):**")
    L.append("")
    L.append("| Order size $ | Trades | Clean entry % | Clean exit % | Mean drag % | Worst drag % | Trust |")
    L.append("|---:|---:|---:|---:|---:|---:|---|")
    for okey in ("5000", "25000", "100000"):
        d = depth_controls[okey]
        L.append(f"| {d['order_usd']:,.0f} | {d['trades']} | {d['entry_clean_pct']:.1f}% | "
                 f"{d['exit_clean_pct']:.1f}% | {d['mean_drag_pct']:.3f}% | "
                 f"{d['worst_drag_pct']:.3f}% | **{'TESTABLE' if d['trusted'] else 'UNTESTED'}** |")
    L.append("")
    for k in ("25k_full", "25k_5x5k", "100k_full", "100k_20x5k"):
        r = runs[k]; ds = r["depth_stats"] or {}
        if r["trusted"]:
            L.append(f"- **{r['version_label']}: TESTABLE.** {ds.get('entry_clean_pct', 0):.1f}% clean entry, {ds.get('exit_clean_pct', 0):.1f}% clean exit, mean drag {ds.get('mean_drag_pct', 0):.3f}%/trade, worst {ds.get('worst_drag_pct', 0):.3f}%. It clears the trust rule.")
        else:
            L.append(f"- **{r['version_label']}: UNTESTED.** {ds.get('entry_clean_pct', 0):.1f}% clean entry, {ds.get('exit_clean_pct', 0):.1f}% clean exit, mean drag {ds.get('mean_drag_pct', 0):.3f}%/trade, worst {ds.get('worst_drag_pct', 0):.3f}%. Do not trust the money numbers at this slot on this tape.")
    L.append("")
    L.append("## 3. Four-quarter totals, four versions")
    L.append("")
    L.append("- Quarter net = kept 80% from paychecks requested in that quarter minus tier fee for challenges started in that quarter. Untested versions are shown for the record only.")
    L.append("")
    for k in ("25k_full", "25k_5x5k", "100k_full", "100k_20x5k"):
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
    L.append("## 4. Do more $5,000 slots make $25k and $100k testable and profitable?")
    L.append("")
    for k in ("25k_full", "25k_5x5k", "100k_full", "100k_20x5k"):
        r = runs[k]
        L.append(f"- **{r['version_label']}:** {verdict_phrase(k)}. Depth: {r['status']}. Result: {r['paychecks_taken']} paycheck(s), {r['paychecks_per_month']:.3f}/month, net {fmt_money(r['net_after_fees_usd'])} on {fmt_money(r['fees_paid_usd'])} fees.")
    L.append("")
    L.append(f"- **$25,000 tier plain answer:** 5 slots of $5,000 is **{verdict_phrase('25k_5x5k')}**, where one full $25,000 slot is **{verdict_phrase('25k_full')}**.")
    L.append(f"- **$100,000 tier plain answer:** 20 slots of $5,000 is **{verdict_phrase('100k_20x5k')}**, where one full $100,000 slot is **{verdict_phrase('100k_full')}**.")
    L.append("")
    L.append("## 5. Fastest-passing $100,000 version and the 6-week question")
    L.append("")
    if fastest_100k is not None:
        fr = runs[fastest_100k]
        ps = fr["challenge_pass_day_stats"]
        med = ps["median_days_to_pass"]
        worst = ps["worst_days_to_pass"]
        L.append(f"- **Fastest-passing $100k version:** {fr['version_label']} (by median days to pass a challenge among passed challenges).")
        L.append(f"- **Passed challenges:** {ps['passed_challenges']} of {fr['challenges_paid']} challenges; median **{med:.2f} days**, worst (longest) **{worst:.2f} days**, fastest {ps['fastest_days_to_pass']:.2f} days.")
        under6 = bool(med is not None and med <= 42.0)
        worst6 = bool(worst is not None and worst <= 42.0)
        if under6 and worst6:
            L.append("- **Under 6 weeks (42 days):** looks reachable. Both the median and the worst passing challenge are 42 days or less.")
        elif under6 and not worst6:
            L.append(f"- **Under 6 weeks (42 days):** reachable for the typical passing challenge (median {med:.2f} days), but not reliable for every pass (worst {worst:.2f} days is over 42).")
        else:
            L.append(f"- **Under 6 weeks (42 days):** not reachable on this tape; the median pass takes {med:.2f} days.")
    else:
        L.append("- **Fastest-passing $100k version:** neither $100k version passed a challenge on this tape, so median/worst days to pass cannot be given.")
    L.append("")
    L.append("## 6. Result and what is needed from Anthony")
    L.append("")
    L.append(f"- **Result:** $100k 20 x $5,000: {verdict_phrase('100k_20x5k')}; $25k 5 x $5,000: {verdict_phrase('25k_5x5k')}. Small slots fix the depth/fill problem if they clear the trust rule, but profitability depends on the net numbers above. No live change was made.")
    L.append("- **Need from Anthony:** confirm whether to keep $5,000 slots at $25k/$100k and how push size should scale per slot (this run kept the keeper entry / prior tier push convention; push scaling is still open). Confirm whether the 6-week pass pace target is hard or soft if the worst pass is over 42 days. No new tests unless he asks.")
    L.append("")
    L.append("## 7. Controls and limits")
    L.append("")
    controls = [
        "Tape: whole 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.",
        "Rule: ZEC keeper +2.5%/24m, $0.10 push on a $1,000 row, wait 180m, goal +1.50%, stop -1.00%, hold 180m; goal/stop/hold unchanged; ZEC own spread; paper only.",
        "Multi-slot: 5 x $5,000 at $25k, 20 x $5,000 at $100k; one position per slot; unused slots stay in cash; never enlarge a trade to fill idle slots.",
        "Tie for next slot: earliest push timestamp; exact tie by lower signal_no; exits free slots before entries on the same bar.",
        "Money: challenge +12% before -3% floor, fee $250 / $1,000; funded starts at tier stake, principal = tier stake, loss line 3% under, payout trigger +24% of principal, paycheck fixed 12% of tier principal, cushion 12%; he keeps 80%; pending at tape end counted as taken.",
        "Depth fills: order qty above 1m bar volume fills at entry bar high / exit bar low; trust rule fixed before run: >=80% clean entry bars, >=80% clean exit bars, mean drag >= -0.05%/trade, else UNTESTED.",
        "Full-slot rows reuse the prior single-position tier chain and match that report; multi-slot rows use the event scheduler described above.",
        "Untested versions show mechanical numbers only; they are not a forecast and not a reason to run them.",
        "No live rule, book, bot, console, Rainforest job, phone push or tier was touched.",
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_zec_multislot_25k_100k_rambo.json`, `sequence_zec_multislot_25k_100k_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_zec_multislot_25k_100k_result_v1",
        "kind": "sequence_zec_multislot_25k_100k",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "whole_tape_days": CP.WHOLE_MINUTES / 1440.0,
        "coin": COIN,
        "rule": "ZEC keeper +2.5% over 24m, $0.10 push on a $1,000 row, wait 180m, goal +1.5%, stop -1.0%, hold 180m",
        "slot_size_usd": SLOT_SIZE,
        "tie_rule": TIE_RULE,
        "partial_slots_rule": PARTIAL_SLOTS_RULE,
        "trust_rule": {
            "min_clean_entry_pct": TRUST_MIN_CLEAN_ENTRY_PCT,
            "min_clean_exit_pct": TRUST_MIN_CLEAN_EXIT_PCT,
            "max_bad_mean_drag_pct": TRUST_MAX_BAD_DRAG_PCT,
            "note": "Fixed before the run. Versions failing this are marked UNTESTED; mechanical numbers shown but not trusted as forecast.",
        },
        "runs": runs,
        "quarters": quarters,
        "depth_controls_all_candidates": depth_controls,
        "fastest_passing_100k_version": fastest_100k,
        "verdicts": {k: verdict_phrase(k) for k in runs},
        "result": (f"100k 20x5k: {verdict_phrase('100k_20x5k')}; 25k 5x5k: {verdict_phrase('25k_5x5k')}; "
                   f"100k full: {verdict_phrase('100k_full')}; 25k full: {verdict_phrase('25k_full')}."),
        "need_from_anthony": ("Confirm $5,000 slots at $25k/$100k and push scaling per slot; confirm whether the 6-week pass pace target is hard or soft if the worst pass is over 42 days. No live change made."),
        "controls": controls,
    }
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"fastest_100k={fastest_100k}")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
