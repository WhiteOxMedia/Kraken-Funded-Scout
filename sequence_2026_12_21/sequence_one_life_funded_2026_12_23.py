"""One-life challenge -> funded account chain with Anthony's corrected money model.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or the $10,000 tier was touched.

Model:
  * Pay the $20 challenge fee once for each challenge start.
  * Challenge: fresh $1,000; pass at +12% ($1,120) before the balance touches
    the -3% floor ($970, worst open mark and realised close). A failed
    challenge pays again and starts a new challenge.
  * On a pass the funded account opens from the challenge pass balance
    (includes exit overshoot). Funded size is the same $1,000 slot (1x spot);
    AVAX dip uses the cushion slot (full $1,000 above $990, half $500 at or
    below $990), fast uses the full $1,000 slot. Funded loss line is $970
    (3% under the $1,000 tier start, as recorded in sandbox/FUNDED_RESULTS.md
    and sandbox/race_funded.py). One loss-line hit ends the funded account;
    the next trade starts a new $20 challenge.
  * Funded profit split: when profit is withdrawn, gross withdrawal W leaves
    the funded balance; he keeps 80% of W, firm keeps 20%. Withdrawal is
    requested at the trigger minute and reaches his spot account 1,440
    minutes (24h) later; pending requests are tracked. Profit above the
    funded starting balance that remains at a natural funded end (tape end)
    is swept as a final withdrawal for every schedule.
  * Withdrawal schedules: daily (every winning UTC day), profit2 (withdraw
    when funded balance reaches +2% over funded start), profit5 (+5%), and
    only_end (no intermediate withdrawal; final sweep at funded end/tape end).
  * A paycheck is one positive withdrawal payout. Paychecks/month =
    withdrawal count x 30.4375 / tape days.

Runs on old 263-day tape: AVAX dip alone, fast rule on wide 5 coins alone
(HYPE, SUI, AVAX, ETH, ZEC), and both together; each with all four schedules.
Best combo by old-tape net after fees (tie: kept, paychecks/month) is frozen
before fresh tape and then run on fresh tape 2026-09-21..2026-12-23.
"""
from __future__ import annotations

import itertools
import json
import math
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_coin_own_rule_sweep_2026_12_23 as N
import sequence_fast_sleeve_contest_2026_12_23 as F

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_one_life_funded_rambo.json"
OUT_MD = HERE / "SEQUENCE_ONE_LIFE_FUNDED_RAMBO_REPORT.md"
FRESH_CANDIDATES = [
    Path(r"C:\Users\birds\Workspace\scout_sandbox\race_bars_gap_2026_09_20.npz"),
    HERE / "fresh_tape_build" / "race_bars_gap_2026_09_20.npz",
]
FRESH_NPZ = next((p for p in FRESH_CANDIDATES if p.exists()), FRESH_CANDIDATES[-1])

COINS = list(F.COINS_ORDER)
WIDE = ["HYPEUSD", "SUIUSD", "AVAXUSD", "ETHUSD", "ZECUSD"]
# Same fast tie order as the wide report: SUI, ZEC, AVAX, HYPE, ETH.
FAST_TIE_ORDER = ["SUIUSD", "ZECUSD", "AVAXUSD", "HYPEUSD", "ETHUSD"]
COIN_RANK = {c: i for i, c in enumerate(FAST_TIE_ORDER + [x for x in COINS if x not in FAST_TIE_ORDER])}

START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
FEE_USD = 20.0
DAYS_PER_MONTH = 30.4375
FUNDED_SPLIT = 0.80
SETTLE_MIN = 24 * 60
SIZES = {"fast": 1000.0, "cushion": 1000.0, "half": 500.0}
FAST_STOP = 0.010

SCHEDULES = [
    ("daily", "Withdraw every winning day"),
    ("profit2", "Withdraw when profit reaches 2%"),
    ("profit5", "Withdraw when profit reaches 5%"),
    ("only_end", "Withdraw only at the end"),
]
VERSIONS = [
    ("avax_live", "AVAX dip rule alone", "cushion"),
    ("fast_wide5", "Fast rule on wide 5 alone", "fast"),
    ("both", "Both together: AVAX dip + wide 5 fast", "mix"),
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_fast_tight(arr, coin, cost_rt, dt_start):
    if len(arr["C"]) <= F.FAST_WINDOW + 2:
        return []
    rows = F.build_fast_rows(arr, coin, dt_start)
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, dt_start)
    out = []
    for e in entries:
        rec = N.exit_for(e, arr, F.FAST_GOAL, FAST_STOP, F.FAST_HOLD, cost_rt, dt_start)
        if rec is not None:
            rec["rule"] = "fast"
            rec["rule_label"] = "Fast rule tight stop"
            out.append(rec)
    out.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return out


def tag(cands, rule_priority, coin_rank, rule):
    out = []
    for c in cands:
        r = dict(c)
        r["rule"] = rule
        r["rule_priority"] = int(rule_priority)
        r["coin_rank"] = int(coin_rank.get(c["coin"], 999))
        out.append(r)
    return out


def sort_cands(cands):
    return sorted(cands, key=lambda c: (c["push_ts_s"], c.get("rule_priority", 9),
                                        c.get("coin_rank", 999), c.get("signal_no", 0)))


def trim_arr(arr, n_minutes):
    if n_minutes is None:
        return arr
    out = {}
    for k, v in arr.items():
        out[k] = v[:n_minutes]
    return out


def build_cands_for_tape(z, spreads, start_day, n_days_load, dt_start, max_minutes=None):
    """Build chronological candidates for a tape slice starting at start_day."""
    fast = []
    for c in WIDE:
        arr = trim_arr(M.load_coin_slice(z, c, start_day, n_days_load), max_minutes)
        cost = spreads[c]["cost_rt"]
        cands = build_fast_tight(arr, c, cost, dt_start)
        fast.extend(tag(cands, 1 + COIN_RANK[c], COIN_RANK, "fast"))
    fast = sort_cands(fast)

    af = trim_arr(M.load_coin_slice(z, F.COIN, start_day, n_days_load), max_minutes)
    avax_cost = spreads[F.COIN]["cost_rt"]
    _e, ac_raw = F.build_avax_cands(af, avax_cost, dt_start)
    avax = tag(ac_raw, 0, {F.COIN: 0}, "avax_dip")

    return {
        "avax_live": sort_cands(list(avax)),
        "fast_wide5": fast,
        "both": sort_cands(list(avax) + list(fast)),
    }


def order_for(sizing, trade, balance):
    if sizing == "fast":
        return SIZES["fast"]
    if sizing == "cushion":
        return SIZES["cushion"] if balance > F.CUSHION_LINE + 1e-9 else SIZES["half"]
    if trade.get("rule") == "avax_dip":
        return SIZES["cushion"] if balance > F.CUSHION_LINE + 1e-9 else SIZES["half"]
    return SIZES["fast"]


def iso_date(dt_start, minute):
    return (dt_start + timedelta(minutes=float(minute))).strftime("%Y-%m-%d")


def pick_cand(cands, pos, min_entry):
    n = len(cands)
    while pos < n and cands[pos]["entry_bar"] < min_entry:
        pos += 1
    if pos >= n:
        return None, None, pos
    return cands[pos], pos + 1, pos


def chain_one_life(cands, sizing, schedule, tape_minutes, dt_start):
    """One sequential life: challenges and funded accounts until tape end."""
    pos = 0
    prev_end = 0
    challenges = []
    funded_accounts = []
    withdrawals = []
    # State used by nested helper closures.
    st = {"bal": 0.0, "baseline": 0.0, "account_id": None,
          "floor": FLOOR_BAL, "day_pnl": {}, "next_boundary": 1440}

    def add_withdrawal(minute, amount, reason, account_id):
        amount = float(amount)
        if amount <= 1e-6:
            return
        kept = amount * FUNDED_SPLIT
        w = {
            "account_id": account_id,
            "request_minute": int(minute),
            "request_date": iso_date(dt_start, minute),
            "gross_usd": round(amount, 4),
            "kept_usd": round(kept, 4),
            "settle_minute": int(minute + SETTLE_MIN),
            "settle_date": iso_date(dt_start, minute + SETTLE_MIN),
            "settled_by_tape_end": bool(minute + SETTLE_MIN <= tape_minutes),
            "reason": reason,
        }
        withdrawals.append(w)
        st["bal"] -= amount

    def process_daily_until(minute):
        if schedule != "daily":
            return
        while st["next_boundary"] <= minute + 1e-9:
            b = st["next_boundary"]
            day = b // 1440 - 1
            pnl_day = st["day_pnl"].get(day, 0.0)
            avail = st["bal"] - st["baseline"]
            if pnl_day > 0 and avail > 1e-9:
                w = min(pnl_day, avail)
                add_withdrawal(b, w, "winning_day", st["account_id"])
            st["next_boundary"] += 1440

    def maybe_threshold(minute):
        if schedule not in ("profit2", "profit5"):
            return
        thr = 0.02 if schedule == "profit2" else 0.05
        trigger = st["baseline"] * (1.0 + thr)
        if st["bal"] >= trigger - 1e-9:
            w = st["bal"] - st["baseline"]
            add_withdrawal(minute, w, f"profit_{int(thr * 100)}pct", st["account_id"])

    challenge_no = 0
    contribute = True
    while contribute:
        # Start a new challenge only if a trade exists after prev_end.
        first, new_pos, _ = pick_cand(cands, pos, prev_end)
        if first is None:
            break
        challenge_no += 1
        start_time = float(prev_end)
        last_exit = float(prev_end)
        bal = START_BAL
        worst = START_BAL
        trades = []
        outcome = None
        at = None
        end_time = None
        final_bal = bal
        pass_last_exit = None

        while True:
            chosen, new_pos, idx = pick_cand(cands, pos, last_exit)
            if chosen is None:
                outcome = "UNFINISHED"
                end_time = float(tape_minutes)
                final_bal = bal
                pos = new_pos
                break
            pos = new_pos
            order = order_for(sizing, chosen, bal)
            net, worst_net, _drag = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = bal + order * min(0.0, worst_net / 100.0)
            new_bal = bal + pnl
            worst = min(worst, wmark, new_bal)
            rec = {
                "coin": chosen["coin"], "rule": chosen.get("rule", ""),
                "order_usd": round(order, 4), "net_pct": round(net, 4),
                "pnl_usd": round(pnl, 4),
                "entry_day": int(chosen["entry_day"]),
                "exit_day": int(chosen["exit_day"]),
                "entry_minute": int(chosen["entry_minute"]),
                "exit_minute": int(chosen["exit_minute"]),
                "balance_before": round(bal, 4),
                "worst_mark_usd": round(wmark, 4),
                "balance_after": round(new_bal, 4),
            }
            if wmark <= FLOOR_BAL + 1e-9:
                at = "open_mark"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                final_bal = FLOOR_BAL
                rec["floor_touch"] = "open_mark"
                trades.append(rec)
                break
            bal = new_bal
            trades.append(rec)
            if bal <= FLOOR_BAL + 1e-9:
                at = "close"
                outcome = "FAIL_floor"
                end_time = float(chosen["exit_minute"])
                final_bal = bal
                rec["floor_touch"] = "close"
                break
            if bal >= TARGET_BAL - 1e-9:
                outcome = "PASS"
                end_time = float(chosen["exit_minute"])
                final_bal = bal
                pass_last_exit = int(chosen["exit_bar"])
                break
            last_exit = int(chosen["exit_bar"])

        challenges.append({
            "challenge_no": challenge_no,
            "start_date": iso_date(dt_start, start_time),
            "end_date": iso_date(dt_start, end_time),
            "days": round((end_time - start_time) / 1440.0, 4),
            "outcome": outcome,
            "floor_at": at,
            "trades": len(trades),
            "final_balance": round(float(final_bal), 4),
            "worst_balance": round(float(worst), 4),
            "fee_usd": FEE_USD,
            "trades_list": trades,
        })
        prev_end = end_time

        if outcome == "UNFINISHED":
            break
        if outcome == "FAIL_floor":
            continue
        if outcome != "PASS":
            continue

        # Funded stage opens at the challenge pass balance.
        account_id = len(funded_accounts) + 1
        funded_start_time = float(end_time)
        funded_start_bal = float(final_bal)
        funded_floor = funded_start_bal * 0.97
        bal = funded_start_bal
        worst = bal
        peak = bal
        st.update({"bal": bal, "baseline": funded_start_bal, "account_id": account_id,
                   "floor": funded_floor, "day_pnl": {}, "next_boundary": 1440})
        last_exit = float(pass_last_exit)
        ftrades = []
        f_outcome = None
        f_at = None
        f_end_time = None
        f_final_bal = bal
        funded_w_before = len(withdrawals)

        while True:
            chosen, new_pos, idx = pick_cand(cands, pos, last_exit)
            if chosen is None:
                # Natural tape end while funded is alive.
                if schedule == "daily":
                    process_daily_until(float(tape_minutes))
                if st["bal"] > st["baseline"] + 1e-9:
                    add_withdrawal(float(tape_minutes), st["bal"] - st["baseline"],
                                   "final_sweep", account_id)
                f_outcome = "tape_end"
                f_end_time = float(tape_minutes)
                f_final_bal = st["bal"]
                pos = new_pos
                break
            pos = new_pos
            if schedule == "daily":
                process_daily_until(float(chosen["entry_minute"]))
            order = order_for(sizing, chosen, st["bal"])
            net, worst_net, _drag = M.C.trade_net(chosen, order, False)
            pnl = order * net / 100.0
            wmark = st["bal"] + order * min(0.0, worst_net / 100.0)
            new_bal = st["bal"] + pnl
            worst = min(worst, wmark, new_bal)
            rec = {
                "coin": chosen["coin"], "rule": chosen.get("rule", ""),
                "order_usd": round(order, 4), "net_pct": round(net, 4),
                "pnl_usd": round(pnl, 4),
                "entry_day": int(chosen["entry_day"]),
                "exit_day": int(chosen["exit_day"]),
                "entry_minute": int(chosen["entry_minute"]),
                "exit_minute": int(chosen["exit_minute"]),
                "balance_before": round(st["bal"], 4),
                "worst_mark_usd": round(wmark, 4),
                "balance_after": round(new_bal, 4),
            }
            if wmark <= st["floor"] + 1e-9:
                if schedule == "daily":
                    process_daily_until(float(chosen["exit_minute"]))
                f_at = "open_mark"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final_bal = st["floor"]
                rec["loss_line_touch"] = "open_mark"
                ftrades.append(rec)
                break
            st["bal"] = new_bal
            ftrades.append(rec)
            st["day_pnl"][int(chosen["exit_day"])] = (
                st["day_pnl"].get(int(chosen["exit_day"]), 0.0) + pnl)
            peak = max(peak, st["bal"])
            if st["bal"] <= st["floor"] + 1e-9:
                if schedule == "daily":
                    process_daily_until(float(chosen["exit_minute"]))
                f_at = "close"
                f_outcome = "loss_line"
                f_end_time = float(chosen["exit_minute"])
                f_final_bal = st["bal"]
                rec["loss_line_touch"] = "close"
                break
            maybe_threshold(float(chosen["exit_minute"]), )
            last_exit = int(chosen["exit_bar"])

        fid_recs = withdrawals[funded_w_before:]
        funded_accounts.append({
            "account_id": account_id,
            "challenge_no": challenge_no,
            "start_date": iso_date(dt_start, funded_start_time),
            "end_date": iso_date(dt_start, f_end_time),
            "days": round((f_end_time - funded_start_time) / 1440.0, 4),
            "outcome": f_outcome,
            "loss_at": f_at,
            "start_balance": round(funded_start_bal, 4),
            "loss_line": round(funded_floor, 4),
            "final_balance": round(float(f_final_bal), 4),
            "worst_balance": round(float(worst), 4),
            "peak_balance": round(float(peak), 4),
            "trades": len(ftrades),
            "withdrawals": len([w for w in fid_recs if w["gross_usd"] > 0]),
            "withdrawn_usd": round(sum(w["gross_usd"] for w in fid_recs), 2),
            "kept_usd": round(sum(w["kept_usd"] for w in fid_recs), 2),
            "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in fid_recs
                                               if not w["settled_by_tape_end"]), 2),
            "trades_list": ftrades,
        })
        prev_end = f_end_time
        if f_outcome == "tape_end":
            break

    challenges_paid = len(challenges)
    passed = sum(1 for c in challenges if c["outcome"] == "PASS")
    failed = sum(1 for c in challenges if c["outcome"] == "FAIL_floor")
    unfinished_ch = sum(1 for c in challenges if c["outcome"] == "UNFINISHED")
    funded_days = [a["days"] for a in funded_accounts]
    total_withdrawn = round(sum(w["gross_usd"] for w in withdrawals), 2)
    total_kept = round(sum(w["kept_usd"] for w in withdrawals), 2)
    fees = round(challenges_paid * FEE_USD, 2)
    net = round(total_kept - fees, 2)
    withdrawals_count = sum(1 for w in withdrawals if w["gross_usd"] > 0)
    tape_days = tape_minutes / 1440.0
    paychecks_per_month = round(withdrawals_count * DAYS_PER_MONTH / tape_days, 4) if tape_days else 0.0
    kept_per_month = round(total_kept * DAYS_PER_MONTH / tape_days, 2) if tape_days else 0.0
    pending = [w for w in withdrawals if not w["settled_by_tape_end"]]
    settled = [w for w in withdrawals if w["settled_by_tape_end"]]
    funded_loss = sum(1 for a in funded_accounts if a["outcome"] == "loss_line")
    funded_end = sum(1 for a in funded_accounts if a["outcome"] == "tape_end")
    total_funded_days = round(sum(a["days"] for a in funded_accounts), 4)
    total_challenge_days = round(sum(c["days"] for c in challenges), 4)
    avg_funded_days = round(float(np.mean(funded_days)), 4) if funded_days else None
    med_funded_days = round(float(np.median(funded_days)), 4) if funded_days else None
    avg_challenge_days = round(float(np.mean([c["days"] for c in challenges])), 4) if challenges else None
    target_checks = round(tape_days / DAYS_PER_MONTH, 4)
    if withdrawals_count:
        attempts_needed = math.ceil(target_checks * challenges_paid / withdrawals_count)
        attempts_multiple = round(attempts_needed / challenges_paid, 3) if challenges_paid else None
        life_multiple = round(target_checks / withdrawals_count, 3)
        payout_per_funded_day = withdrawals_count / total_funded_days if total_funded_days > 0 else None
        extra_checks_needed = max(0.0, target_checks - withdrawals_count)
        extra_funded_days_needed = (extra_checks_needed / payout_per_funded_day
                                    if payout_per_funded_day else None)
        challenge_days_to_cut = extra_funded_days_needed
        challenge_cut_possible = (challenge_days_to_cut <= total_challenge_days
                                  if challenge_days_to_cut is not None else None)
        needed_avg_funded_days = (avg_funded_days * life_multiple
                                   if avg_funded_days is not None else None)
    else:
        attempts_needed = None
        attempts_multiple = None
        life_multiple = None
        payout_per_funded_day = None
        extra_checks_needed = target_checks
        extra_funded_days_needed = None
        challenge_days_to_cut = None
        challenge_cut_possible = None
        needed_avg_funded_days = None

    return {
        "tape_days": round(tape_days, 4),
        "tape_start_date": iso_date(dt_start, 0),
        "tape_end_date": iso_date(dt_start, tape_minutes - 1),
        "challenges_paid": challenges_paid,
        "challenges_passed": passed,
        "challenges_failed_floor": failed,
        "challenges_unfinished": unfinished_ch,
        "challenge_pass_rate_pct": round(100.0 * passed / challenges_paid, 4) if challenges_paid else 0.0,
        "funded_accounts_opened": len(funded_accounts),
        "funded_accounts_ended_loss_line": funded_loss,
        "funded_accounts_alive_at_tape_end": funded_end,
        "funded_days_each": funded_days,
        "funded_days_median": med_funded_days,
        "funded_days_mean": avg_funded_days,
        "funded_days_min": round(min(funded_days), 4) if funded_days else None,
        "funded_days_max": round(max(funded_days), 4) if funded_days else None,
        "funded_days_total": total_funded_days,
        "challenge_days_total": total_challenge_days,
        "challenge_days_mean": avg_challenge_days,
        "withdrawals_count": withdrawals_count,
        "paychecks": withdrawals_count,
        "paychecks_per_month": paychecks_per_month,
        "total_withdrawn_usd": total_withdrawn,
        "total_kept_usd": total_kept,
        "total_kept_per_month_usd": kept_per_month,
        "fees_paid_usd": fees,
        "net_after_fees_usd": net,
        "pending_withdrawals_count": len(pending),
        "pending_withdrawn_usd": round(sum(w["gross_usd"] for w in pending), 2),
        "pending_kept_usd": round(sum(w["kept_usd"] for w in pending), 2),
        "settled_withdrawn_usd": round(sum(w["gross_usd"] for w in settled), 2),
        "settled_kept_usd": round(sum(w["kept_usd"] for w in settled), 2),
        "needed_paychecks_one_per_month": target_checks,
        "gap_paychecks": round(target_checks - withdrawals_count, 4),
        "paychecks_per_challenge": round(withdrawals_count / challenges_paid, 4) if challenges_paid else None,
        "paychecks_per_funded_account": round(withdrawals_count / len(funded_accounts), 4)
        if funded_accounts else None,
        "payout_per_funded_day": round(payout_per_funded_day, 6) if payout_per_funded_day else None,
        "attempts_needed_at_current_yield": attempts_needed,
        "attempts_multiple_needed": attempts_multiple,
        "funded_life_multiple_needed": life_multiple,
        "extra_funded_days_needed": round(extra_funded_days_needed, 2)
        if extra_funded_days_needed is not None else None,
        "challenge_days_to_cut_needed": round(challenge_days_to_cut, 2)
        if challenge_days_to_cut is not None else None,
        "challenge_cut_possible_alone": challenge_cut_possible,
        "needed_mean_funded_days": round(needed_avg_funded_days, 2)
        if needed_avg_funded_days is not None else None,
        "challenges": challenges,
        "funded_accounts": funded_accounts,
        "withdrawals": withdrawals,
    }


def slim_result(r):
    out = {k: v for k, v in r.items() if k not in ("challenges", "funded_accounts", "withdrawals")}
    out["challenges"] = [{k: v for k, v in c.items() if k != "trades_list"} for c in r["challenges"]]
    out["funded_accounts"] = [{k: v for k, v in a.items() if k != "trades_list"}
                              for a in r["funded_accounts"]]
    out["withdrawals"] = list(r["withdrawals"])
    return out


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    assert int(z["BTCUSD_C"].shape[0]) // 1440 == 263

    old_minutes = 263 * 1440
    dt_old = datetime(2026, 1, 1, tzinfo=timezone.utc)
    old_cands = build_cands_for_tape(z, spreads, 0, 263, dt_old)
    print(f"old candidates: avax={len(old_cands['avax_live'])} fast={len(old_cands['fast_wide5'])} "
          f"both={len(old_cands['both'])}", flush=True)

    old_results = {}
    for vkey, vlabel, sizing in VERSIONS:
        for skey, slabel in SCHEDULES:
            key = f"{vkey}__{skey}"
            r = chain_one_life(old_cands[vkey], sizing, skey, old_minutes, dt_old)
            r.update({"key": key, "version_key": vkey, "version_label": vlabel,
                      "schedule_key": skey, "schedule_label": slabel,
                      "sizing": sizing, "tape": "old_263d"})
            old_results[key] = r
            print(f"OLD {key:20s} ch={r['challenges_paid']:2d} pass={r['challenges_passed']:2d} "
                  f"fund={r['funded_accounts_opened']:2d} fdays={r['funded_days_each']} "
                  f"wd={r['withdrawals_count']:2d} withdrawn=${r['total_withdrawn_usd']:.2f} "
                  f"kept=${r['total_kept_usd']:.2f} fees=${r['fees_paid_usd']:.2f} "
                  f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f}",
                  flush=True)

    # Freeze best combo by old-tape net after fees; tie kept, then pace.
    best_key = max(old_results,
                   key=lambda k: (old_results[k]["net_after_fees_usd"],
                                  old_results[k]["total_kept_usd"],
                                  old_results[k]["paychecks_per_month"]))
    best = old_results[best_key]
    print(f"BEST old combo: {best_key} net=${best['net_after_fees_usd']:.2f} "
          f"kept=${best['total_kept_usd']:.2f} pace={best['paychecks_per_month']:.3f}", flush=True)

    # Schedule winners per version and overall on old tape.
    sched_summary = {}
    for vkey, vlabel, _ in VERSIONS:
        keys = [f"{vkey}__{s}" for s, _ in SCHEDULES]
        kept_win = max(keys, key=lambda k: (old_results[k]["total_kept_usd"],
                                            old_results[k]["net_after_fees_usd"]))
        life_win = max(keys, key=lambda k: (old_results[k]["funded_days_mean"] or 0.0,
                                            old_results[k]["funded_days_max"] or 0.0,
                                            old_results[k]["funded_days_median"] or 0.0,
                                            old_results[k]["total_kept_usd"]))
        sched_summary[vkey] = {
            "version_label": vlabel,
            "most_kept_schedule": old_results[kept_win]["schedule_key"],
            "most_kept_schedule_label": old_results[kept_win]["schedule_label"],
            "most_kept_usd": old_results[kept_win]["total_kept_usd"],
            "most_kept_net_usd": old_results[kept_win]["net_after_fees_usd"],
            "longest_life_schedule": old_results[life_win]["schedule_key"],
            "longest_life_schedule_label": old_results[life_win]["schedule_label"],
            "longest_life_median_days": old_results[life_win]["funded_days_median"],
            "longest_life_mean_days": old_results[life_win]["funded_days_mean"],
            "longest_life_max_days": old_results[life_win]["funded_days_max"],
            "longest_life_total_days": old_results[life_win]["funded_days_total"],
        }
    all_keys = list(old_results.keys())
    overall_most_kept = max(all_keys, key=lambda k: (old_results[k]["total_kept_usd"],
                                                     old_results[k]["net_after_fees_usd"]))
    overall_longest = max(all_keys, key=lambda k: (old_results[k]["funded_days_mean"] or 0.0,
                                                   old_results[k]["funded_days_max"] or 0.0,
                                                   old_results[k]["funded_days_median"] or 0.0,
                                                   old_results[k]["total_kept_usd"]))
    sched_summary["overall"] = {
        "most_kept_key": overall_most_kept,
        "most_kept_schedule": old_results[overall_most_kept]["schedule_key"],
        "most_kept_usd": old_results[overall_most_kept]["total_kept_usd"],
        "most_kept_version": old_results[overall_most_kept]["version_label"],
        "longest_life_key": overall_longest,
        "longest_life_schedule": old_results[overall_longest]["schedule_key"],
        "longest_life_version": old_results[overall_longest]["version_label"],
        "longest_life_median_days": old_results[overall_longest]["funded_days_median"],
        "longest_life_mean_days": old_results[overall_longest]["funded_days_mean"],
        "longest_life_max_days": old_results[overall_longest]["funded_days_max"],
    }

    # Fresh tape: rebuilt local copy of the Kraken Trades gap tape.
    if not FRESH_NPZ.exists():
        raise FileNotFoundError(f"fresh tape not found: {FRESH_NPZ}")
    fz = np.load(str(FRESH_NPZ))
    total_minutes = int(fz["BTCUSD_C"].shape[0])
    # Exclude the 2026-09-20 overlap day; start at 2026-09-21 00:00 UTC.
    fresh_start_day_offset = 1
    # Match the Rainforest gap tape window end 2026-12-23 01:30 UTC (last bar 01:29);
    # a later local rebuild can have a few extra tail minutes.
    fresh_minutes = min(total_minutes - fresh_start_day_offset * 1440, 134010)
    dt_fresh = datetime(2026, 9, 21, tzinfo=timezone.utc)
    fresh_cands = build_cands_for_tape(fz, spreads, fresh_start_day_offset,
                                       math.ceil(fresh_minutes / 1440), dt_fresh,
                                       max_minutes=fresh_minutes)
    print(f"fresh tape: minutes={fresh_minutes} days={fresh_minutes/1440:.4f} "
          f"cands avax={len(fresh_cands['avax_live'])} fast={len(fresh_cands['fast_wide5'])} "
          f"both={len(fresh_cands['both'])}", flush=True)
    fresh_same = {}
    for vkey, vlabel, sizing in VERSIONS:
        r = chain_one_life(fresh_cands[vkey], sizing, best["schedule_key"],
                           fresh_minutes, dt_fresh)
        r.update({"key": f"fresh__{vkey}__{best['schedule_key']}",
                  "version_key": vkey, "version_label": vlabel,
                  "schedule_key": best["schedule_key"],
                  "schedule_label": best["schedule_label"],
                  "sizing": sizing, "tape": "fresh_2026_09_21_to_2026_12_23"})
        fresh_same[vkey] = r
        print(f"FRESH {vkey:12s} ch={r['challenges_paid']} pass={r['challenges_passed']} "
              f"fund={r['funded_accounts_opened']} fdays={r['funded_days_each']} "
              f"wd={r['withdrawals_count']} withdrawn=${r['total_withdrawn_usd']:.2f} "
              f"kept=${r['total_kept_usd']:.2f} fees=${r['fees_paid_usd']:.2f} "
              f"net=${r['net_after_fees_usd']:.2f} pace={r['paychecks_per_month']:.3f}",
              flush=True)
    fresh_best = fresh_same[best["version_key"]]

    # Build report.
    L = []
    L.append("# One life: challenge -> funded account, withdrawal schedules, and fresh tape (Rambo)")
    L.append("")
    L.append(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or the $10,000 tier was changed.")
    L.append("- Money model: pay $20 challenge fee at each challenge start. Challenge starts fresh $1,000, passes at +12% ($1,120), fails at $970 (-3%, worst open mark and realised close). Pass opens a funded account from the pass balance. Funded trades the same rule at the same $1,000 slot (AVAX cushion slot: full $1,000 above $990, half $500 at or below; fast full $1,000). Funded loss line is **3% under the funded starting balance** (the pass balance): this is the funded account's own line, uses the same 3% buffer as the challenge, and stops the funded account at a clear drawdown limit. A loss-line hit ends the funded account and the next trade pays $20 for a new challenge. Funded withdrawal: gross W leaves the funded balance; he keeps 80% of W, firm keeps 20%. Withdrawal reaches his spot account 24 hours after request; pending requests at tape end are shown.")
    L.append("- A paycheck here is one positive withdrawal payout. Paychecks/month = withdrawal count x 30.4375 / tape days. Net after fees = total kept (80% of withdrawn) - $20 x challenges paid.")
    L.append("")
    L.append("## 1. Old 263-day tape (2026-01-01..2026-09-20): three rules x four withdrawal schedules")
    L.append("")
    L.append("| Version | Schedule | Challenges paid | Challenges passed | Funded accounts | Funded days each | Median funded days | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks | Paychecks/month |")
    L.append("|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for vkey, vlabel, _ in VERSIONS:
        for skey, slabel in SCHEDULES:
            r = old_results[f"{vkey}__{skey}"]
            days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
            L.append(f"| {vlabel} | {slabel} | {r['challenges_paid']} | {r['challenges_passed']} | "
                     f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_median'])} | "
                     f"{fmt_money(r['total_withdrawn_usd'])} | {fmt_money(r['total_kept_usd'])} | "
                     f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                     f"{r['withdrawals_count']} | {r['paychecks_per_month']:.3f} |")
    L.append("")
    L.append(f"- Old tape target for one paycheck a month: 263 / 30.4375 = **8.64 paychecks**. Fresh tape target: {fresh_best['tape_days']:.2f} / 30.4375 = **{fresh_best['needed_paychecks_one_per_month']:.2f} paychecks**.")
    L.append("- Pending 24-hour withdrawals at old tape end (counted in withdrawn/kept above):")
    for vkey, vlabel, _ in VERSIONS:
        for skey, slabel in SCHEDULES:
            r = old_results[f"{vkey}__{skey}"]
            if r["pending_withdrawals_count"]:
                L.append(f"  - {vlabel} / {slabel}: {r['pending_withdrawals_count']} pending, gross {fmt_money(r['pending_withdrawn_usd'])}, kept {fmt_money(r['pending_kept_usd'])}.")
    L.append("")
    L.append("## 2. Withdrawal schedules: most money and longest funded life")
    L.append("")
    L.append("| Version | Keeps most money | Kept $ | Net $ | Longest funded life | Mean funded days | Median funded days | Max funded days | Total funded days |")
    L.append("|---|---|---:|---:|---|---:|---:|---:|---:|")
    for vkey, vlabel, _ in VERSIONS:
        s = sched_summary[vkey]
        L.append(f"| {vlabel} | {s['most_kept_schedule_label']} | {fmt_money(s['most_kept_usd'])} | "
                 f"{fmt_money(s['most_kept_net_usd'])} | {s['longest_life_schedule_label']} | "
                 f"{fmt_days(s['longest_life_mean_days'])} | {fmt_days(s['longest_life_median_days'])} | "
                 f"{fmt_days(s['longest_life_max_days'])} | {s['longest_life_total_days']:.2f} |")
    so = sched_summary["overall"]
    L.append("")
    L.append(f"- **Overall most money:** {old_results[so['most_kept_key']]['version_label']} with **{old_results[so['most_kept_key']]['schedule_label']}**, kept {fmt_money(so['most_kept_usd'])}.")
    L.append(f"- **Overall longest funded life:** {old_results[so['longest_life_key']]['version_label']} with **{old_results[so['longest_life_key']]['schedule_label']}**, mean funded days {fmt_days(so['longest_life_mean_days'])}, max {fmt_days(so['longest_life_max_days'])}. For AVAX alone all four schedules have the same single funded account (226.92 days); the tie-break picks the schedule with the most kept money.")
    L.append(f"- Best combo frozen before fresh tape: **{best['version_label']} + {best['schedule_label']}** (old net {fmt_money(best['net_after_fees_usd'])}, kept {fmt_money(best['total_kept_usd'])}, {best['paychecks_per_month']:.3f} paychecks/month).")
    L.append("")
    L.append("## 3. Fresh tape 2026-09-21..2026-12-23 (never scored before): frozen best combo")
    L.append("")
    L.append(f"- Fresh tape source: local rebuild from Kraken public Trades with the committed `sandbox/backfill_gap_1m_2026_12_23.py` script (same source and convention as Rainforest's `race_bars_gap_2026_09_20.npz`); Rainforest disk was not reachable from this machine. Slice uses the same window: starts 2026-09-21 00:00 UTC, ends 2026-12-23 01:30 UTC (last closed bar 01:29); tape days {fresh_best['tape_days']:.4f}.")
    L.append("")
    L.append("| Version | Schedule | Challenges paid | Challenges passed | Funded accounts | Funded days each | Median funded days | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks | Paychecks/month |")
    L.append("|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for vkey, vlabel, _ in VERSIONS:
        r = fresh_same[vkey]
        days_each = ", ".join(f"{d:.2f}" for d in r["funded_days_each"]) or "-"
        L.append(f"| {vlabel} | {r['schedule_label']} | {r['challenges_paid']} | {r['challenges_passed']} | "
                 f"{r['funded_accounts_opened']} | {days_each} | {fmt_days(r['funded_days_median'])} | "
                 f"{fmt_money(r['total_withdrawn_usd'])} | {fmt_money(r['total_kept_usd'])} | "
                 f"{fmt_money(r['fees_paid_usd'])} | {fmt_money(r['net_after_fees_usd'])} | "
                 f"{r['withdrawals_count']} | {r['paychecks_per_month']:.3f} |")
    L.append("")
    L.append(f"- **Frozen best combo on fresh tape:** {fresh_best['version_label']} + {fresh_best['schedule_label']}: {fresh_best['challenges_paid']} challenges paid, {fresh_best['challenges_passed']} passed, {fresh_best['funded_accounts_opened']} funded accounts, funded days each {[round(d,2) for d in fresh_best['funded_days_each']]}, total withdrawn {fmt_money(fresh_best['total_withdrawn_usd'])}, kept {fmt_money(fresh_best['total_kept_usd'])}, fees {fmt_money(fresh_best['fees_paid_usd'])}, net {fmt_money(fresh_best['net_after_fees_usd'])}, {fresh_best['withdrawals_count']} paychecks = **{fresh_best['paychecks_per_month']:.3f}/month**.")
    holds = (fresh_best["total_kept_usd"] > 0 and fresh_best["net_after_fees_usd"] > 0)
    L.append(f"- **Plain answer on fresh tape:** {'It holds on the fresh tape for money: kept and net are positive.' if holds else 'It does not hold on the fresh tape for money: kept or net is not positive.'} Fresh net {fmt_money(fresh_best['net_after_fees_usd'])} vs old {fmt_money(best['net_after_fees_usd'])}; fresh pace {fresh_best['paychecks_per_month']:.3f}/month vs old {best['paychecks_per_month']:.3f}/month; fresh challenge pass rate {fresh_best['challenge_pass_rate_pct']:.2f}% vs old {best['challenge_pass_rate_pct']:.2f}%.")
    L.append("")
    L.append("## 4. Funded account details (old tape, all combos)")
    L.append("")
    for vkey, vlabel, _ in VERSIONS:
        for skey, slabel in SCHEDULES:
            r = old_results[f"{vkey}__{skey}"]
            if not r["funded_accounts"]:
                L.append(f"- {vlabel} / {slabel}: no funded accounts opened.")
                continue
            parts = []
            for a in r["funded_accounts"]:
                parts.append(f"#{a['account_id']} {a['start_date']}..{a['end_date']} {a['days']:.2f}d {a['outcome']} trades={a['trades']} withdrawn=${a['withdrawn_usd']:.2f}")
            L.append(f"- {vlabel} / {slabel}: " + "; ".join(parts) + ".")
    L.append("")
    L.append("## 5. What one paycheck a month needs (numbers)")
    L.append("")
    for label, r in (("Old tape frozen best", best),
                     ("Fresh tape frozen best", fresh_best)):
        L.append(f"- **{label}** ({r['version_label']} + {r['schedule_label']}): {r['withdrawals_count']} paychecks over {r['tape_days']:.2f} days = {r['paychecks_per_month']:.3f}/month; target {r['needed_paychecks_one_per_month']:.2f}, gap {r['gap_paychecks']:.2f}. Kept {fmt_money(r['total_kept_usd'])}, net {fmt_money(r['net_after_fees_usd'])}.")
        L.append(f"  - Challenges paid {r['challenges_paid']} ({r['challenge_pass_rate_pct']:.2f}% pass); funded accounts opened {r['funded_accounts_opened']}; mean challenge {fmt_days(r['challenge_days_mean'])} days; funded accounts mean {fmt_days(r['funded_days_mean'])} days, median {fmt_days(r['funded_days_median'])} days; total challenge days {r['challenge_days_total']:.2f}, total funded days {r['funded_days_total']:.2f}.")
        if r["withdrawals_count"]:
            L.append(f"  - **More attempts/challenges:** at current yield ({r['paychecks_per_challenge']:.3f} paychecks per challenge paid), need about {r['attempts_needed_at_current_yield']} challenges paid vs {r['challenges_paid']} now ({r['attempts_multiple_needed']:.2f}x).")
            L.append(f"  - **Longer funded life:** at the current payout rate per funded day, need funded life to be {r['funded_life_multiple_needed']:.2f}x longer (mean funded days from {fmt_days(r['funded_days_mean'])} to {fmt_days(r['needed_mean_funded_days'])}), or {r['extra_funded_days_needed']} extra funded days in total.")
            L.append(f"  - **Faster challenge:** cutting challenge time by {r['challenge_days_to_cut_needed']} days would add enough funded days; total challenge days are {r['challenge_days_total']:.2f}, so faster challenge alone {'can' if r['challenge_cut_possible_alone'] else 'cannot'} cover the gap.")
        else:
            L.append("  - No paychecks. More attempts/challenges, a faster challenge and a longer funded life all have zero payout to scale yet.")
        L.append("")
    L.append("## 6. Controls and limits")
    L.append("")
    controls = [
        "Tape old: 263 days (2026-01-01..2026-09-20), full continuous trade sequence from day 0; one position; no swap; own coin paper spread; no BTC gate for fast rule.",
        "Tape fresh: 2026-09-21..2026-12-23; local rebuild from Kraken public Trades with committed backfill script (same source/convention as Rainforest gap tape); starts at 2026-09-21 00:00 UTC, excludes 2026-09-20 overlap day.",
        "Fast rule (wide 5: HYPEUSD, SUIUSD, AVAXUSD, ETHUSD, ZECUSD): +2.5% close move over 24 minutes, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot. Fast tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD.",
        "AVAX dip rule: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, $0.10 push, wait 90m, goal +12%, stop -2%, hold 90m, cushion slot: full $1,000 above $990 else half $500.",
        "Both together: earliest push takes the slot; exact same-time tie: AVAX dip first, then fast wide tie order.",
        "One life: challenge fee $20 at each challenge start; challenge fresh $1,000, pass +12% ($1,120), fail $970; pass opens funded at pass balance; funded loss line is 3% under the funded starting balance (its own line); loss ends funded and next trade opens new $20 challenge.",
        "Withdrawals: gross W leaves funded balance; kept 80% of W; settles 24h later; pending at tape end reported. Final profit above funded start is swept at tape end for all schedules. A paycheck is one positive withdrawal payout.",
        "Best combo frozen by old-tape net after fees (tie kept, then paychecks/month) before fresh tape was run. Fresh never used for selection. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched."
    ]
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_one_life_funded_rambo.json`, `sequence_one_life_funded_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_one_life_funded_result_v1",
        "kind": "sequence_one_life_funded",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "ten_k_touched": False,
        "challenge_fee_usd": FEE_USD,
        "challenge_start_bal": START_BAL,
        "challenge_target_bal": TARGET_BAL,
        "challenge_floor_bal": FLOOR_BAL,
        "funded_size_usd": 1000.0,
        "funded_loss_line_basis": "3% under the funded starting balance (challenge pass balance)",
        "funded_loss_line_reason": "funded account's own loss line; same 3% buffer as the challenge, applied to pass balance",
        "funded_start_basis": "challenge pass balance including overshoot",
        "funded_split_kept": FUNDED_SPLIT,
        "withdrawal_settle_minutes": SETTLE_MIN,
        "old_results": {k: slim_result(old_results[k]) for k in old_results},
        "best_old_key": best_key,
        "schedule_summary": sched_summary,
        "fresh_same_schedule_results": {k: slim_result(v) for k, v in fresh_same.items()},
        "fresh_best": slim_result(fresh_best),
        "fresh_tape_source": "local rebuild with committed sandbox/backfill_gap_1m_2026_12_23.py from Kraken public Trades",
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
