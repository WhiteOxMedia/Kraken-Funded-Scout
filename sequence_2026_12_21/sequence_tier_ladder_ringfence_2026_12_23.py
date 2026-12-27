"""Ring-fence climb tests on the combo row 1 tier ladder, whole year (Rambo).

Paper only. sent:false. No live rule, book, bot, console, Rainforest job,
phone push or tier was touched. Kraken Scout work only.

Same combo row 1 rule, three-coin portfolio (ZECUSD, BTCUSD, UNIUSD), whole
year 2026-01-01..2026-12-23, all 72 start days, real spread and 1m depth at
each order size, and same tier money model as the prior two ladder rounds.

Money model:
  * Tiers: 1k stake $1,000 fee $20 paycheck $120; 10k stake $10,000 fee $90
    paycheck $1,200; 25k stake $25,000 fee $250 paycheck $3,000; 100k stake
    $100,000 fee $1,000 paycheck $12,000.
  * Contest passes at +12% before 3% floor (0.97 x stake; worst open mark and
    realised close). Funded starts fresh at principal; loss line 3% under
    principal; +24% trigger; withdraw 12% of principal as paycheck; keep 12%
    cushion; repeat; a loss ends the account and restart pays fee.
  * Normal climb before the ring-fence rung: cash >= next fee (1x, original
    ladder rule) and next tier has a trade after the exit minute. Baseline
    row 5 is exactly the prior stay-at-$10,000 baseline (normal 1x climb from
    $1,000 to $10,000, then never climb).
  * Cash = gross paychecks minus fees paid. Full gross paycheck counted as
    cash (no 80/20 split stated in the request). Restarts are paid in cash
    and cash may go negative before a climb. Ring-fenced money is removed
    from cash and cannot be spent on restarts.

Choices fixed before this run for the ring-fence rows:
  * Row 1 - Ring-fence at $10,000: normal 1x climb from $1,000 to $10,000.
    At the first $10,000 paycheck ($1,200), move $1,000 from cash into a
    protected ring-fence. Then climb directly to the $100,000 challenge
    immediately (skipping $25,000), paying the $1,000 challenge fee from the
    ring-fence. The leftover $200 of that paycheck may pay at most one
    restart; at $100,000 a $1,000 restart is not paid unless row 3's retry
    reserve exists, so a loss at $100,000 ends the ring-fence attempt.
  * Row 2 - Ring-fence at $25,000: normal 1x climb from $1,000 to $10,000 and
    then to $25,000. At the first $25,000 paycheck ($3,000), set $1,000
    aside into the ring-fence, then climb immediately to the $100,000
    challenge and pay its $1,000 fee from the ring-fence. A loss at
    $100,000 ends the attempt (no retry reserve).
  * Row 3 - Row 2 but set $2,000 aside from the first $25,000 paycheck: the
    first $1,000 pays the first $100,000 challenge fee and the second
    $1,000 is kept as one retry at $100,000 (paid after the first contest
    fail or funded loss at $100,000). Only one retry; after it ends, a
    further loss ends the attempt.
  * Row 4 - Row 1 but the $100,000 challenge starts only when the $10,000
    rung's last 20 contests (rolling, up to 20 available) include at least
    4 passes. Ring-fence is still set at the first $10,000 paycheck; the
    gate is checked at that paycheck and after every $10,000 contest result.
    While waiting, the ladder stays at $10,000; after the ring-fence
    paycheck only one restart at $10,000 may be paid from that paycheck's
    leftover ($200), then a further loss stalls the ladder for that start.
  * Row 5 - Baseline: stay at $10,000 and never climb, exactly as row 1 of
    the last fixes run.

At $100,000 all rows trade one full $100,000 order, same as prior rounds.
"Floor touches" = contest floor fails + funded loss-line touches across all
rungs and all 72 starts; starts_with_floor_touch = starts with at least one.
Net cash at a rung = paychecks there minus fees charged there. Ring-fence
moves are not fees; the $100,000 challenge fee is charged at the $100,000
rung when paid from the fence.
"""
from __future__ import annotations

import collections
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_combo_2026_12_23 as C
import sequence_tier_ladder_fixes_2026_12_23 as F

W = C.W
Z = C.Z
M = C.M
T = C.T
IB = C.IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_tier_ladder_ringfence_rambo.json"
OUT_MD = HERE / "SEQUENCE_TIER_LADDER_RINGFENCE_RAMBO_REPORT.md"

WHOLE_MINUTES = C.WHOLE_MIN
WHOLE_STARTS = list(C.WHOLE_STARTS)
CANDIDATE_COINS = ["ZECUSD", "ADAUSD", "BTCUSD", "UNIUSD"]
TIERS = F.TIERS
TIER_KEYS = ["1k", "10k", "25k_25k", "100k"]
PRIOR_BASELINE_NET = 130380.00
PRIOR_BASELINE_CHECKS = 405
PRIOR_BASELINE_FEES = 137460.00

ROWS = [
    {"id": "r1", "label": "1) Ring-fence at $10,000, climb to $100,000",
     "path": [0, 1, 3], "ring_tier": 1, "ring_amount": 1000.0,
     "retry": False, "gate": False},
    {"id": "r2", "label": "2) Ring-fence at $25,000, climb to $100,000",
     "path": [0, 1, 2, 3], "ring_tier": 2, "ring_amount": 1000.0,
     "retry": False, "gate": False},
    {"id": "r3", "label": "3) Row 2 + $2,000 fence for one $100,000 retry",
     "path": [0, 1, 2, 3], "ring_tier": 2, "ring_amount": 2000.0,
     "retry": True, "gate": False},
    {"id": "r4", "label": "4) Row 1 + 4/20 $10,000 contest-pass gate",
     "path": [0, 1, 3], "ring_tier": 1, "ring_amount": 1000.0,
     "retry": False, "gate": True},
    {"id": "r5", "label": "5) Baseline: stay at $10,000, never climb",
     "path": [0, 1], "ring_tier": None, "ring_amount": 0.0,
     "retry": False, "gate": False},
]


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def count_metric(counter, n):
    return round(100.0 * counter / n, 2) if n else 0.0


def new_tier_rec(tier):
    rec = F.new_tier_rec(tier)
    rec["floor_touches"] = 0
    return rec


def finish_sim(start_day, start_min, tier_recs, total_fees):
    for tr in tier_recs:
        if tr["tier_end_min"] is None:
            tr["tier_end_min"] = int(WHOLE_MINUTES)
        if tr["ended_reason"] is None:
            tr["ended_reason"] = "not_reached"
    return {
        "start_day": int(start_day), "start_min": int(start_min),
        "tier_recs": tier_recs,
        "total_fees": float(total_fees),
        "total_paychecks": sum(tr["paychecks"] for tr in tier_recs),
        "total_paycheck_usd": sum(tr["paycheck_usd"] for tr in tier_recs),
        "net_cash_usd": sum(tr["paycheck_usd"] - tr["fees_usd"] for tr in tier_recs),
    }


def simulate_ring(cfg, start_day, start_min, tier_lists):
    start_min = int(start_min)
    tier_recs = [new_tier_rec(t) for t in TIERS]
    cash = 0.0
    fence = 0.0
    total_fees = 0.0
    path = list(cfg["path"])
    ring_tier = cfg["ring_tier"]
    ring_amount = float(cfg["ring_amount"])
    ring_set = False
    ring_waiting = False
    retry_left = 1 if cfg["retry"] else 0
    retry = bool(cfg["retry"])
    gate = bool(cfg["gate"])
    post_fence_restarts_left = 0
    hist10 = []
    skip_fee_next = False

    pi = 0
    tier_idx = path[pi]
    active_list = [t for t in tier_lists[TIER_KEYS[tier_idx]]
                   if int(t["signal_min"]) >= start_min]
    ptr = 0
    current_time = start_min

    def key_for_idx(idx):
        return TIER_KEYS[idx]

    def gate_ok():
        return sum(1 for x in hist10[-20:] if x) >= 4

    while pi < len(path):
        tier_idx = path[pi]
        tier = TIERS[tier_idx]
        tr = tier_recs[tier_idx]
        if not tr["reached"]:
            tr["reached"] = True
            tr["tier_start_min"] = int(current_time)
        climbed = False

        # One pass either restarts at this tier or climbs to the next path tier.
        while True:
            # ---------------- contest attempts ----------------
            while True:
                ptr = F.advance_pos(active_list, ptr, current_time)
                if ptr >= len(active_list) or current_time >= WHOLE_MINUTES:
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                if tier_idx == 3:
                    if skip_fee_next:
                        skip_fee_next = False
                    else:
                        # Every $100,000 attempt must be prepaid from the fence.
                        tr["ended_reason"] = "100k_fee_missing"
                        tr["tier_end_min"] = int(current_time)
                        return finish_sim(start_day, start_min, tier_recs, total_fees)
                else:
                    fee = float(tier["fee"])
                    cash -= fee
                    total_fees += fee
                    tr["fees_usd"] += fee
                tr["contest_attempts"] += 1
                bal = float(tier["stake"])
                target = tier["stake"] * 1.12
                floor = tier["stake"] * 0.97
                outcome = None
                while True:
                    ptr = F.advance_pos(active_list, ptr, current_time)
                    if ptr >= len(active_list) or current_time >= WHOLE_MINUTES:
                        outcome = "TAPE_END"
                        current_time = int(WHOLE_MINUTES)
                        break
                    t = active_list[ptr]
                    ptr += 1
                    tr["executed_trades"] += 1
                    tr["drag_sum"] += float(t["drag_pct"])
                    if bal + float(t["worst_usd"]) <= floor + 1e-9:
                        outcome = "FAIL_floor"
                        current_time = int(t["exit_min"])
                        break
                    bal += float(t["pnl_usd"])
                    current_time = int(t["exit_min"])
                    if bal <= floor + 1e-9:
                        outcome = "FAIL_floor"
                        break
                    if bal >= target - 1e-9:
                        outcome = "PASS"
                        break
                if outcome == "TAPE_END":
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                if tier_idx == 1:
                    hist10.append(outcome == "PASS")
                    if len(hist10) > 20:
                        hist10.pop(0)
                if outcome == "FAIL_floor":
                    tr["contest_fails"] += 1
                    tr["floor_touches"] += 1
                    # $100,000 failure: only row 3's reserved retry can continue.
                    if tier_idx == 3:
                        if (retry and fence >= 1000.0 - 1e-9 and retry_left > 0
                                and F.next_trade_exists(active_list, current_time)):
                            fence -= 1000.0
                            total_fees += 1000.0
                            tr["fees_usd"] += 1000.0
                            retry_left -= 1
                            skip_fee_next = True
                            continue
                        tr["ended_reason"] = "100k_contest_fail_no_retry"
                        tr["tier_end_min"] = int(current_time)
                        return finish_sim(start_day, start_min, tier_recs, total_fees)
                    # Row 4 gate after the history update.
                    if gate and ring_waiting and gate_ok() and fence >= 1000.0 - 1e-9:
                        nxt = path[pi + 1]
                        nxt_list = tier_lists[key_for_idx(nxt)]
                        if F.next_trade_exists(nxt_list, current_time):
                            fence -= 1000.0
                            total_fees += 1000.0
                            tier_recs[nxt]["fees_usd"] += 1000.0
                            tier_recs[nxt]["reached"] = True
                            tier_recs[nxt]["tier_start_min"] = int(current_time)
                            tr["ended_reason"] = "ring_climb"
                            tr["climbed_out"] = True
                            tr["tier_end_min"] = int(current_time)
                            pi += 1
                            active_list = nxt_list
                            ptr = 0
                            skip_fee_next = True
                            climbed = True
                            break
                    # Row 4: only one restart paid from the fence paycheck leftover.
                    if gate and ring_waiting and tier_idx == ring_tier:
                        if post_fence_restarts_left <= 0:
                            tr["ended_reason"] = "stalled_restart_limit"
                            tr["tier_end_min"] = int(current_time)
                            return finish_sim(start_day, start_min, tier_recs, total_fees)
                        post_fence_restarts_left -= 1
                    continue  # restart contest at same tier
                # outcome == PASS
                tr["contest_passes"] += 1
                if tr["first_pass_min"] is None:
                    tr["first_pass_min"] = int(current_time)
                # Row 4 gate after a contest pass, before funded account.
                if gate and ring_waiting and gate_ok() and fence >= 1000.0 - 1e-9:
                    nxt = path[pi + 1]
                    nxt_list = tier_lists[key_for_idx(nxt)]
                    if F.next_trade_exists(nxt_list, current_time):
                        fence -= 1000.0
                        total_fees += 1000.0
                        tier_recs[nxt]["fees_usd"] += 1000.0
                        tier_recs[nxt]["reached"] = True
                        tier_recs[nxt]["tier_start_min"] = int(current_time)
                        tr["ended_reason"] = "ring_climb"
                        tr["climbed_out"] = True
                        tr["tier_end_min"] = int(current_time)
                        pi += 1
                        active_list = nxt_list
                        ptr = 0
                        skip_fee_next = True
                        climbed = True
                        break
                break  # leave contest loop to start funded account

            if climbed:
                break  # leave restart loop -> outer next tier

            # ---------------- funded account(s) at this tier ----------------
            while True:
                tr["funded_accounts"] += 1
                fbal = float(tier["stake"])
                ftarget = tier["stake"] * 1.24
                ffloor = tier["stake"] * 0.97
                paycheck = tier["stake"] * 0.12
                funded_lost = False
                while True:
                    ptr = F.advance_pos(active_list, ptr, current_time)
                    if ptr >= len(active_list) or current_time >= WHOLE_MINUTES:
                        tr["ended_reason"] = "tape_end"
                        tr["tier_end_min"] = int(WHOLE_MINUTES)
                        return finish_sim(start_day, start_min, tier_recs, total_fees)
                    t = active_list[ptr]
                    ptr += 1
                    tr["executed_trades"] += 1
                    tr["drag_sum"] += float(t["drag_pct"])
                    if fbal + float(t["worst_usd"]) <= ffloor + 1e-9:
                        funded_lost = True
                        current_time = int(t["exit_min"])
                        break
                    fbal += float(t["pnl_usd"])
                    current_time = int(t["exit_min"])
                    if fbal <= ffloor + 1e-9:
                        funded_lost = True
                        break
                    if fbal >= ftarget - 1e-9:
                        fbal -= paycheck
                        tr["paychecks"] += 1
                        tr["paycheck_usd"] += paycheck
                        tr["paycheck_times"].append(current_time)
                        if tr["first_paycheck_min"] is None:
                            tr["first_paycheck_min"] = int(current_time)
                        cash += paycheck
                        # Ring-fence trigger: first paycheck at ring tier.
                        if ring_tier is not None and tier_idx == ring_tier and not ring_set:
                            ring_set = True
                            cash -= ring_amount
                            fence += ring_amount
                            post_fence_restarts_left = 1
                            nxt = path[pi + 1]
                            nxt_list = tier_lists[key_for_idx(nxt)]
                            if (not gate) or (gate and gate_ok()):
                                if fence >= 1000.0 - 1e-9 and F.next_trade_exists(nxt_list, current_time):
                                    fence -= 1000.0
                                    total_fees += 1000.0
                                    tier_recs[nxt]["fees_usd"] += 1000.0
                                    tier_recs[nxt]["reached"] = True
                                    tier_recs[nxt]["tier_start_min"] = int(current_time)
                                    tr["ended_reason"] = "ring_climb"
                                    tr["climbed_out"] = True
                                    tr["tier_end_min"] = int(current_time)
                                    pi += 1
                                    active_list = nxt_list
                                    ptr = 0
                                    skip_fee_next = True
                                    climbed = True
                                    break
                            if gate:
                                ring_waiting = True
                        # Row 4: while waiting, start $100k challenge once gate opens.
                        if (climbed is False and gate and ring_waiting and gate_ok()
                                and fence >= 1000.0 - 1e-9):
                            nxt = path[pi + 1]
                            nxt_list = tier_lists[key_for_idx(nxt)]
                            if F.next_trade_exists(nxt_list, current_time):
                                fence -= 1000.0
                                total_fees += 1000.0
                                tier_recs[nxt]["fees_usd"] += 1000.0
                                tier_recs[nxt]["reached"] = True
                                tier_recs[nxt]["tier_start_min"] = int(current_time)
                                tr["ended_reason"] = "ring_climb"
                                tr["climbed_out"] = True
                                tr["tier_end_min"] = int(current_time)
                                pi += 1
                                active_list = nxt_list
                                ptr = 0
                                skip_fee_next = True
                                climbed = True
                                break
                    # Normal cash climb before the ring-fence tier.
                    if (not climbed and pi + 1 < len(path)
                            and tier_idx != ring_tier):
                        nxt = path[pi + 1]
                        nxt_fee = float(TIERS[nxt]["fee"])
                        nxt_list = tier_lists[key_for_idx(nxt)]
                        if cash >= nxt_fee - 1e-9 and F.next_trade_exists(nxt_list, current_time):
                            tr["climbed_out"] = True
                            tr["ended_reason"] = "climb"
                            tr["tier_end_min"] = int(current_time)
                            pi += 1
                            active_list = nxt_list
                            ptr = 0
                            climbed = True
                            break
                if climbed:
                    break  # leave funded loop and restart loop -> outer next tier
                if funded_lost:
                    tr["funded_losses"] += 1
                    tr["floor_touches"] += 1
                    if tier_idx == 3:
                        if (retry and fence >= 1000.0 - 1e-9 and retry_left > 0
                                and F.next_trade_exists(active_list, current_time)):
                            fence -= 1000.0
                            total_fees += 1000.0
                            tr["fees_usd"] += 1000.0
                            retry_left -= 1
                            skip_fee_next = True
                            break  # leave funded loop -> contest loop (retry)
                        tr["ended_reason"] = "100k_loss_no_retry"
                        tr["tier_end_min"] = int(current_time)
                        return finish_sim(start_day, start_min, tier_recs, total_fees)
                    if gate and ring_waiting and tier_idx == ring_tier:
                        if post_fence_restarts_left <= 0:
                            tr["ended_reason"] = "stalled_restart_limit"
                            tr["tier_end_min"] = int(current_time)
                            return finish_sim(start_day, start_min, tier_recs, total_fees)
                        post_fence_restarts_left -= 1
                    break  # leave funded loop -> contest loop at same tier
            if climbed:
                break  # leave restart loop -> outer next tier
            # funded loss or $100k retry: repeat contest loop at same tier
            continue
        if climbed:
            continue
    return finish_sim(start_day, start_min, tier_recs, total_fees)


def summarize_row(cfg, sims):
    per_tier = {}
    for idx, tier in enumerate(TIERS):
        recs = [s["tier_recs"][idx] for s in sims]
        reached = [r for r in recs if r["reached"]]
        pass_recs = [r for r in reached if r["first_pass_min"] is not None]
        received = [r for r in reached if r["first_paycheck_min"] is not None]
        days_pay_tier = []
        days_pay_day1 = []
        for s in sims:
            r = s["tier_recs"][idx]
            if not r["reached"] or r["first_paycheck_min"] is None:
                continue
            days_pay_tier.append((int(r["first_paycheck_min"]) - int(r["tier_start_min"])) / 1440.0)
            days_pay_day1.append((int(r["first_paycheck_min"]) - int(s["start_min"])) / 1440.0)
        med_pf, worst_pf = med_worst(days_pay_tier)
        med_p1, worst_p1 = med_worst(days_pay_day1)
        exec_tr = sum(r["executed_trades"] for r in recs)
        drag_sum = sum(r["drag_sum"] for r in recs)
        per_tier[tier["key"]] = {
            "label": tier["label"], "stake_usd": tier["stake"],
            "fee_usd": tier["fee"], "paycheck_usd": tier["paycheck"],
            "in_path": idx in cfg["path"],
            "starts_reached": len(reached),
            "starts_with_contest_pass": len(pass_recs),
            "starts_with_paycheck": len(received),
            "contest_attempts": sum(r["contest_attempts"] for r in recs),
            "contest_passes": sum(r["contest_passes"] for r in recs),
            "contest_fails": sum(r["contest_fails"] for r in recs),
            "funded_accounts": sum(r["funded_accounts"] for r in recs),
            "funded_losses": sum(r["funded_losses"] for r in recs),
            "floor_touches": int(sum(r["floor_touches"] for r in recs)),
            "total_paychecks": int(sum(r["paychecks"] for r in recs)),
            "total_paycheck_usd": round(sum(r["paycheck_usd"] for r in recs), 2),
            "fees_paid_usd": round(sum(r["fees_usd"] for r in recs), 2),
            "net_cash_usd": round(sum(r["paycheck_usd"] - r["fees_usd"] for r in recs), 2),
            "executed_trades": int(exec_tr),
            "mean_drag_pct": round(drag_sum / exec_tr, 4) if exec_tr else None,
            "days_tier_start_to_first_paycheck": {"median": med_pf, "worst": worst_pf,
                                                   "n": len(days_pay_tier)},
            "days_day1_to_first_paycheck": {"median": med_p1, "worst": worst_p1,
                                             "n": len(days_pay_day1)},
        }
    total_paychecks = sum(s["total_paychecks"] for s in sims)
    total_paycheck_usd = sum(s["total_paycheck_usd"] for s in sims)
    total_fees = sum(s["total_fees"] for s in sims)
    net_cash = total_paycheck_usd - total_fees
    exec_total = sum(r["executed_trades"] for s in sims for r in s["tier_recs"])
    drag_total = sum(r["drag_sum"] for s in sims for r in s["tier_recs"])
    floor_touches = sum(r["floor_touches"] for s in sims for r in s["tier_recs"])
    starts_with_floor = sum(1 for s in sims if any(r["floor_touches"] > 0 for r in s["tier_recs"]))
    d100 = per_tier["100k"]["days_day1_to_first_paycheck"]
    d0 = sims[0]
    return {
        "rule": cfg["label"], "path": [TIERS[i]["key"] for i in cfg["path"]],
        "ring_tier": TIERS[cfg["ring_tier"]]["key"] if cfg["ring_tier"] is not None else None,
        "ring_amount": cfg["ring_amount"], "retry": cfg["retry"], "gate": cfg["gate"],
        "starts": len(sims),
        "per_tier": per_tier,
        "starts_reached_25k": per_tier["25k"]["starts_reached"],
        "starts_reached_100k": per_tier["100k"]["starts_reached"],
        "starts_first_paycheck_100k": per_tier["100k"]["starts_with_paycheck"],
        "days_day1_to_first_100k_paycheck_median": d100["median"],
        "days_day1_to_first_100k_paycheck_worst": d100["worst"],
        "total_paychecks": int(total_paychecks),
        "total_paycheck_usd": round(float(total_paycheck_usd), 2),
        "fees_paid_usd": round(float(total_fees), 2),
        "net_cash_usd": round(float(net_cash), 2),
        "net_cash_per_fee_dollar": round(float(net_cash) / total_fees, 4) if total_fees > 0 else None,
        "floor_touches": int(floor_touches),
        "starts_with_floor_touch": int(starts_with_floor),
        "executed_trades": int(exec_total),
        "depth_drag_mean_pct": round(float(drag_total) / exec_total, 4) if exec_total else None,
        "day0": {
            "total_paychecks": int(d0["total_paychecks"]),
            "total_paycheck_usd": round(float(d0["total_paycheck_usd"]), 2),
            "fees_paid_usd": round(float(d0["total_fees"]), 2),
            "net_cash_usd": round(float(d0["net_cash_usd"]), 2),
        },
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))

    arrs = {}
    segs = {}
    costs = {}
    row1_four = {}
    for c in CANDIDATE_COINS:
        fresh = Z.load_slice(zfa, c, 0, C.FRESH_MIN)
        old = M.load_coin_slice(zo, c, 0, 263)
        arr = W.join_arr(old, fresh)
        assert len(arr["C"]) == WHOLE_MINUTES, (c, len(arr["C"]))
        cost = spreads[c]["cost_rt"]
        daily = T.build_daily(arr)
        avg20, has20 = IB.daily_range20(arr)
        offs = T.ny_offsets(len(avg20))
        seg = C.build_segment(arr, 0, daily, avg20, has20, offs, cost, c)
        arrs[c] = arr
        segs[c] = seg
        costs[c] = cost
        m = C.metrics_shared(seg["shared"], WHOLE_STARTS, WHOLE_MINUTES, lambda t: True)
        row1_four[c] = {"passes": m["passes"], "net_usd": m["net_usd"],
                        "trades": m["trades"], "floor_touches": m["floor_touches"]}
    ranked = sorted(CANDIDATE_COINS, key=lambda c: (
        row1_four[c]["passes"], row1_four[c]["net_usd"],
        -row1_four[c]["floor_touches"], -row1_four[c]["trades"]), reverse=True)
    selected = ranked[:3]
    print("selected coins:", selected, flush=True)
    shared_by_coin = {c: segs[c]["shared"] for c in selected}
    tier_lists, depth_stats = F.build_order_lists(selected, shared_by_coin, arrs, costs)
    print("tier lists ready", flush=True)

    results = {}
    all_sims = {}
    for cfg in ROWS:
        sims = []
        for day in WHOLE_STARTS:
            sm = int(day) * 1440
            sims.append(simulate_ring(cfg, day, sm, tier_lists))
        results[cfg["id"]] = summarize_row(cfg, sims)
        all_sims[cfg["id"]] = sims
        r = results[cfg["id"]]
        print(f"{cfg['id']} {cfg['label']}: checks={r['total_paychecks']} "
              f"fees=${r['fees_paid_usd']:.2f} net=${r['net_cash_usd']:.2f} "
              f"ratio={r['net_cash_per_fee_dollar']} reach100={r['starts_reached_100k']} "
              f"pay100={r['starts_first_paycheck_100k']} floors={r['floor_touches']} "
              f"drag={r['depth_drag_mean_pct']}", flush=True)

    base = results["r5"]
    assert abs(base["net_cash_usd"] - PRIOR_BASELINE_NET) < 0.01, base["net_cash_usd"]
    assert base["total_paychecks"] == PRIOR_BASELINE_CHECKS, base["total_paychecks"]
    assert abs(base["fees_paid_usd"] - PRIOR_BASELINE_FEES) < 0.01, base["fees_paid_usd"]
    print("baseline matches prior run: OK", flush=True)

    ring_ids = ["r1", "r2", "r3", "r4"]
    best_id = max(ROWS, key=lambda c: results[c["id"]]["net_cash_usd"])["id"]
    any_pay100 = any(results[c["id"]]["starts_first_paycheck_100k"] > 0 for c in ROWS)
    ring_pay100 = {c: results[c]["starts_first_paycheck_100k"] for c in ring_ids}
    print(f"baseline net={base['net_cash_usd']}; best={best_id}; "
          f"any_100k_paycheck={any_pay100}; ring_pay100={ring_pay100}", flush=True)

    doc = {
        "created": created,
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
        "format": "scout_tier_ladder_ringfence_v1",
        "rule": "combo row 1 exactly as tested; shared exit +1.5%/-1.0%/180m; three-coin portfolio",
        "tape": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                 "days": round(WHOLE_MINUTES / 1440.0, 4), "starts": len(WHOLE_STARTS)},
        "coins_selected": selected,
        "coins_four": row1_four,
        "prior_baseline": {"net_usd": PRIOR_BASELINE_NET, "paychecks": PRIOR_BASELINE_CHECKS,
                           "fees_usd": PRIOR_BASELINE_FEES},
        "depth_stats": depth_stats,
        "rows": results,
        "baseline_check_ok": True,
        "best_row": best_id,
        "any_100k_paycheck": bool(any_pay100),
        "ring_100k_paycheck_counts": ring_pay100,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    L_ = []
    A = L_.append
    A("# Ring-fence climb tests on combo row 1 — ZEC/BTC/UNI whole year (Rambo)")
    A("")
    A(f"- Created: {created}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.")
    A("- **Rule and money model:** same combo row 1 (keeper fast, resistance flip 15m, John Wick 5m with daily 50-day filter, Initial Balance 1m; shared exit +1.5%/-1.0%/180m) and same tier money model as the prior ladder rounds. Three coins ZECUSD, BTCUSD, UNIUSD; whole year 2026-01-01..2026-12-23; all 72 start days; real spread and 1m depth at each order size. Full gross paycheck counted as cash; no 80/20 split stated in the request.")
    A("- **Rows:** 1 ring-fence $1,000 at $10,000 from the first $10,000 paycheck, then climb directly to the $100,000 challenge (skip $25,000); leftover $200 pays at most one restart, and a $100,000 loss ends the attempt. 2 ring-fence $1,000 at $25,000 from the first $25,000 paycheck, then climb to $100,000; a loss ends the attempt. 3 row 2 but ring-fence $2,000: first $1,000 pays the first $100,000 challenge, second $1,000 is one retry after the first $100,000 contest fail or funded loss. 4 row 1 but start the $100,000 challenge only when the rolling last 20 contests at $10,000 include at least 4 passes; ring-fence is still set at the first $10,000 paycheck; while waiting, only one $10,000 restart may be paid from that paycheck's leftover ($200), then a further loss stalls the start. 5 baseline: stay at $10,000 and never climb, exactly as row 1 of the last fixes run.")
    A("- **Ring-fence:** ring-fenced money is removed from cash and cannot be spent on restarts; the $100,000 challenge fee is paid from the fence and charged at the $100,000 rung. Normal 1x cash climb applies before the ring-fence rung and is blocked at the ring-fence rung until the fence triggers. At $100,000 all rows use one full $100,000 order.")
    A("- **Floor touches:** contest floor fails plus funded loss-line touches summed over all rungs and all 72 starts; starts with at least one floor touch is also shown.")
    A("")
    A("## Baseline check")
    A("")
    A(f"- Row 5 matches the prior stay-at-$10,000 baseline: net {usd(base['net_cash_usd'])}, paychecks {base['total_paychecks']}, fees {usd(base['fees_paid_usd'])}; prior: net {usd(PRIOR_BASELINE_NET)}, paychecks {PRIOR_BASELINE_CHECKS}, fees {usd(PRIOR_BASELINE_FEES)}. OK.")
    A("")
    A("## $100,000 reach and floor touches")
    A("")
    A("| Row | $25k reached | $100k reached | $100k paycheck starts | Days day one -> first $100k paycheck median | worst | Floor touches | Starts with floor touch |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        A(f"| {cfg['label']} | {r['starts_reached_25k']}/72 | {r['starts_reached_100k']}/72 | "
          f"{r['starts_first_paycheck_100k']}/72 | {fmt_days(r['days_day1_to_first_100k_paycheck_median'])} | "
          f"{fmt_days(r['days_day1_to_first_100k_paycheck_worst'])} | {r['floor_touches']} | "
          f"{r['starts_with_floor_touch']}/72 |")
    A("")
    A("## Paychecks and net cash at each rung, fees, net per fee dollar")
    A("")
    A("| Row | $1k paychecks / net $ | $10k paychecks / net $ | $25k paychecks / net $ | $100k paychecks / net $ | Total fees $ | Net cash $ | Net per fee $ |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        cells = []
        for k in ("1k", "10k", "25k", "100k"):
            p = r["per_tier"][k]
            cells.append(f"{p['total_paychecks']} / {usd(p['net_cash_usd'])}")
        A(f"| {cfg['label']} | " + " | ".join(cells) +
          f" | {usd(r['fees_paid_usd'])} | {usd(r['net_cash_usd'])} | "
          f"{r['net_cash_per_fee_dollar'] if r['net_cash_per_fee_dollar'] is not None else '-'} |")
    A("")
    A("## Per-tier detail for all rows")
    A("")
    A("| Row | Tier | Starts reached | First paycheck starts | Paychecks | Paycheck $ | Fees $ | Net cash $ | Floor touches | Mean drag % |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        for tier in TIERS:
            p = r["per_tier"][tier["key"]]
            if not p["in_path"] or p["starts_reached"] == 0:
                continue
            A(f"| {cfg['id']} | {tier['label']} | {p['starts_reached']}/72 | {p['starts_with_paycheck']} | "
              f"{p['total_paychecks']} | {usd(p['total_paycheck_usd'])} | {usd(p['fees_paid_usd'])} | "
              f"{usd(p['net_cash_usd'])} | {p['floor_touches']} | "
              f"{p['mean_drag_pct'] if p['mean_drag_pct'] is not None else '-'} |")
    A("")
    A("## Plain answer")
    A("")
    pay100_rows = [c["id"] for c in ROWS if results[c["id"]]["starts_first_paycheck_100k"] > 0]
    if pay100_rows:
        A(f"- **Does any ring-fence row get a $100,000 paycheck?** **Yes:** " + ", ".join(
            f"{rid} {results[rid]['starts_first_paycheck_100k']}/72 starts (median {fmt_days(results[rid]['days_day1_to_first_100k_paycheck_median'])} days, worst {fmt_days(results[rid]['days_day1_to_first_100k_paycheck_worst'])})"
            for rid in pay100_rows) + ".")
    else:
        A("- **Does any ring-fence row get a $100,000 paycheck?** **No.** 0/72 starts got one in rows 1-4.")
    A(f"- **Starts that reached the $100,000 challenge:** " + ", ".join(
        f"{c['id']} {results[c['id']]['starts_reached_100k']}/72" for c in ROWS) + ".")
    A(f"- **Best row for net cash:** **row {best_id}: {results[best_id]['rule']}** with **{usd(results[best_id]['net_cash_usd'])}** net cash, {results[best_id]['total_paychecks']} paychecks, {usd(results[best_id]['fees_paid_usd'])} fees, {results[best_id]['net_cash_per_fee_dollar']} net per fee dollar.")
    A(f"- **Against staying at $10,000:** baseline row 5 made **{usd(base['net_cash_usd'])}**. " +
      ("No ring-fence row beats the baseline." if all(results[c["id"]]["net_cash_usd"] <= base["net_cash_usd"] for c in ROWS)
       else "Rows beating the baseline: " + ", ".join(c["id"] for c in ROWS if results[c["id"]]["net_cash_usd"] > base["net_cash_usd"]) + "."))
    for cfg in ROWS:
        r = results[cfg["id"]]
        A(f"  - {cfg['label']}: net {usd(r['net_cash_usd'])}, fees {usd(r['fees_paid_usd'])}, "
          f"ratio {r['net_cash_per_fee_dollar']}, reach100 {r['starts_reached_100k']}/72, "
          f"pay100 {r['starts_first_paycheck_100k']}/72, floors {r['floor_touches']}.")
    A("")
    A("## Limits")
    A("")
    A("- The ring-fence rows jump directly from the ring-fence rung to the $100,000 challenge; rows 1 and 4 skip $25,000, rows 2 and 3 climb through $25,000 first. At $100,000 a loss ends the attempt unless row 3's $1,000 retry reserve is left.")
    A("- Row 4 gate uses the rolling last up-to-20 $10,000 contests (passes >= 4), checked at the ring-fence paycheck and after every $10,000 contest result; no separate calendar-week boundary is applied.")
    A("- Ring-fence money is protected from restart fees. Restart fees at lower tiers are paid from unprotected cash and cash may go negative. Full gross paycheck counted as cash.")
    A("- Depth fills are 1m bar volume at the tier order size; excess fills at entry bar high (buy) / exit bar low (sell); own spread.")
    A("")
    A("Files: `sweep_out/sequence_tier_ladder_ringfence_rambo.json`, `sequence_tier_ladder_ringfence_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L_) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
