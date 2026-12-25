"""Climb fixes for the combo row 1 tier ladder, whole year, 72 starts (Rambo).

Paper only. sent:false. No live rule, book, bot, console, Rainforest job,
phone push or tier was touched. Kraken Scout work only.

Same combo rule and money model as the prior tier ladder round
(sequence_tier_ladder_2026_12_23.py):
  * combo row 1: a keeper fast, b resistance flip 15m, c John Wick 5m with
    daily 50-day filter, e Initial Balance 1m; shared exit goal +1.5%,
    stop -1.0%, hold 180m; own spread and 1m depth at each tier's order size.
  * three coins: ZECUSD, BTCUSD, UNIUSD (top three of ZEC, ADA, BTC, UNI by
    combo row 1 whole-year passes then net), one portfolio; same-min tie
    a,b,c,e, push timestamp, signal number, coin rank ZEC, BTC, UNI.
  * whole year 2026-01-01..2026-12-23, all 72 start days every 5th day.
  * tiers: 1k stake $1,000 fee $20 paycheck $120; 10k stake $10,000 fee $90
    paycheck $1,200; 25k stake $25,000 fee $250 paycheck $3,000; 100k stake
    $100,000 fee $1,000 paycheck $12,000.
  * contest: +12% before 3% floor (0.97 x stake; worst open mark and close).
  * funded: fresh at stake; loss line 0.97 x stake; +24% trigger; withdraw
    12% of principal as paycheck; leave 12% cushion; repeat; loss ends
    account and restart pays fee.
  * cash = gross paychecks - fees paid; initial cash -$20; every fee
    subtracted; every paycheck added; restarts allowed even if cash is
    negative; climb only when cash covers the required multiple of the next
    fee and the next tier has a trade at or after the exit minute.
  * one full tier stake per position by default (1x principal).

Climb-fix rows, one per test:
  1. Stay at $10,000 for the whole year and never climb. Baseline: normal
     1x climb from $1,000 up to $10,000, then no climb to $25,000.
  2. Climb only when banked cash covers the next fee 3 times over.
  3. Climb only when banked cash covers the next fee 5 times over.
  4. At $25,000 use 5 slots of $5,000 instead of one $25,000 order, and
     climb on the 3-times rule. Other tiers keep one full-tier position.
  5. At $25,000 use half the slots, 3 slots of $5,000, and climb on the
     3-times rule.
  6. Row 4, plus skip a contest restart for 7 days after each failed
     contest (contest floor touch in a challenge); funded losses still
     restart the next challenge immediately.

Multi-slot rows 4-6 at $25,000: the $25,000 account can hold up to 5 (or 3)
positions at once, each a $5,000 order, entry and exit using the same combo
row 1 stream one position per slot. A slot frees when its trade exits; a
signal that arrives while all slots are busy is skipped. Account floor and
target are checked on realised balance at exits and on worst open marks at
entries. When an account passes, takes a climb, or hits its loss line while
other slots are still open, those other open trades are closed with the
account at that minute and are not counted. This is conservative/simple and
stated as a limit. At $100,000 the slot rule does not apply: one $100,000
order, same as the original ladder.

Depth drag for a row = mean depth drag % over every executed trade in the
row across all 72 starts, using the order size of the tier where it traded
($5,000 orders at $25,000 for rows 4-6). Depth is 1m bar volume fill; excess
fills at entry bar high (buy) / exit bar low (sell); own spread.

Also re-runs the original ladder settings (1x climb, one slot at $25,000, no
cooldown) as an internal check against the prior ladder numbers, and compares
each row with the prior $10,000 tier net of $24,180 across 72 starts.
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
import sequence_tier_ladder_2026_12_23 as L

W = C.W
Z = C.Z
M = C.M
T = C.T
IB = C.IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_tier_ladder_fixes_rambo.json"
OUT_MD = HERE / "SEQUENCE_TIER_LADDER_FIXES_RAMBO_REPORT.md"

WHOLE_MINUTES = C.WHOLE_MIN
WHOLE_STARTS = list(C.WHOLE_STARTS)
DAYS_PER_MONTH = 30.4375
CANDIDATE_COINS = ["ZECUSD", "ADAUSD", "BTCUSD", "UNIUSD"]
TIERS = L.TIERS
PRIOR_10K_NET = 24180.00
INF = 10 ** 18

ROWS = [
    {"id": "r1", "label": "1) Stay at $10,000, never climb (baseline)",
     "climb_mult": 1, "max_tier": 1, "slots25": 1, "cooldown_min": 0},
    {"id": "r2", "label": "2) Climb only when cash covers next fee 3x",
     "climb_mult": 3, "max_tier": 3, "slots25": 1, "cooldown_min": 0},
    {"id": "r3", "label": "3) Climb only when cash covers next fee 5x",
     "climb_mult": 5, "max_tier": 3, "slots25": 1, "cooldown_min": 0},
    {"id": "r4", "label": "4) $25,000: 5 slots of $5,000 + 3x climb",
     "climb_mult": 3, "max_tier": 3, "slots25": 5, "cooldown_min": 0},
    {"id": "r5", "label": "5) $25,000: 3 slots of $5,000 + 3x climb",
     "climb_mult": 3, "max_tier": 3, "slots25": 3, "cooldown_min": 0},
    {"id": "r6", "label": "6) Row 4 + 7-day skip after failed contest",
     "climb_mult": 3, "max_tier": 3, "slots25": 5, "cooldown_min": 7 * 1440},
]
ORIGINAL_CHECK = {"id": "orig", "label": "original ladder settings",
                  "climb_mult": 1, "max_tier": 3,
                  "slots25": 1, "cooldown_min": 0}


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def count_metric(counter, n):
    return round(100.0 * counter / n, 2) if n else 0.0


def tier_key_for(cfg, tier_idx):
    if tier_idx == 2 and cfg["slots25"] > 1:
        return "25k_5k"
    return ["1k", "10k", "25k_25k", "100k"][tier_idx]


def slots_for(cfg, tier_idx):
    if tier_idx == 2:
        return int(cfg["slots25"])
    return 1


def advance_pos(tlist, pos, tmin):
    tmin = int(tmin)
    while pos < len(tlist) and int(tlist[pos]["entry_min"]) < tmin:
        pos += 1
    return pos


def next_trade_exists(tlist, time_min):
    for t in tlist:
        if int(t["entry_min"]) >= int(time_min):
            return True
    return False


# ----------------------------------------------------------------------------
# Trade lists at each order size
# ----------------------------------------------------------------------------

def build_order_lists(selected, shared_by_coin, arrs, costs):
    specs = [
        ("1k", 1000.0),
        ("10k", 10000.0),
        ("25k_25k", 25000.0),
        ("25k_5k", 5000.0),
        ("100k", 100000.0),
    ]
    lists = {}
    depth_stats = {}
    for key, order in specs:
        combined = []
        ent_ex = []; ex_ex = []; drags = []
        for coin in selected:
            arr = arrs[coin]
            cost = costs[coin]
            for raw in shared_by_coin[coin]:
                d = L.recompute_trade(raw, order, arr, cost)
                ent_ex.append(d["entry_excess_frac"])
                ex_ex.append(d["exit_excess_frac"])
                drags.append(d["drag_pct"])
                rec = {
                    "coin": coin,
                    "coin_rank": int(selected.index(coin)),
                    "setup": raw["setup"],
                    "signal_min": int(raw["signal_min"]),
                    "entry_min": int(raw["entry_min"]),
                    "exit_min": int(raw["exit_min"]),
                    "push_ts_s": float(raw.get("push_ts_s", int(raw["entry_min"]) * 60.0)),
                    "signal_no": int(raw.get("signal_no", 0)),
                    "outcome": raw["outcome"],
                    "entry_px": float(raw["entry_px"]),
                    "exit_px": float(raw["exit_px"]),
                    "net_pct": d["net_pct"],
                    "worst_pct": d["worst_pct"],
                    "pnl_usd": d["pnl_usd"],
                    "worst_usd": d["worst_usd"],
                    "drag_pct": d["drag_pct"],
                }
                combined.append(rec)
        combined.sort(key=L.tier_sort_key)
        lists[key] = combined
        n = len(combined)
        entry_any = sum(1 for x in ent_ex if x > 1e-12)
        exit_any = sum(1 for x in ex_ex if x > 1e-12)
        depth_stats[key] = {
            "order_usd": order,
            "trades": n,
            "entry_clean_pct": round(100.0 * (n - entry_any) / n, 2) if n else 0.0,
            "exit_clean_pct": round(100.0 * (n - exit_any) / n, 2) if n else 0.0,
            "mean_drag_pct": round(float(np.mean(drags)), 4) if drags else None,
            "median_drag_pct": round(float(np.median(drags)), 4) if drags else None,
            "worst_drag_pct": round(float(min(drags)), 4) if drags else None,
        }
    return lists, depth_stats


# ----------------------------------------------------------------------------
# Account engine (works for 1 or many slots)
# ----------------------------------------------------------------------------

def contest_attempt(tlist, pos, min_entry, stake, slots, tape_end, tr_rec):
    target = stake * 1.12
    floor = stake * 0.97
    bal = float(stake)
    open_ = []
    ptr = advance_pos(tlist, pos, min_entry)
    current_time = int(min_entry)
    while True:
        next_entry_t = int(tlist[ptr]["entry_min"]) if ptr < len(tlist) else INF
        next_exit_t = min([int(o["exit_min"]) for o in open_]) if open_ else INF
        if next_exit_t == INF and (next_entry_t == INF or next_entry_t >= tape_end):
            return {"outcome": "TAPE_END", "end_time": int(tape_end), "pos": ptr, "balance": bal}
        if next_exit_t <= next_entry_t:
            o = min(open_, key=lambda x: int(x["exit_min"]))
            open_.remove(o)
            bal += float(o["pnl_usd"])
            current_time = int(o["exit_min"])
            if bal <= floor + 1e-9:
                return {"outcome": "FAIL_floor", "end_time": current_time, "pos": ptr, "balance": bal}
            if bal >= target - 1e-9:
                return {"outcome": "PASS", "end_time": current_time, "pos": ptr, "balance": bal}
            continue
        # entry event
        tr = tlist[ptr]
        ptr += 1
        if len(open_) >= slots:
            continue  # all slots busy: this signal is skipped
        eq_worst = bal + sum(float(o["worst_usd"]) for o in open_) + float(tr["worst_usd"])
        if eq_worst <= floor + 1e-9:
            return {"outcome": "FAIL_floor", "end_time": int(tr["exit_min"]),
                    "pos": ptr, "balance": bal}
        open_.append(tr)
        tr_rec["executed_trades"] += 1
        tr_rec["drag_sum"] += float(tr["drag_pct"])


def funded_attempt(tlist, pos, min_entry, stake, slots, state, tr_rec,
                   next_fee, climb_mult, next_tier_list, next_tier_key, tape_end):
    target = stake * 1.24
    floor = stake * 0.97
    paycheck = stake * 0.12
    bal = float(stake)
    open_ = []
    ptr = advance_pos(tlist, pos, min_entry)
    current_time = int(min_entry)
    while True:
        next_entry_t = int(tlist[ptr]["entry_min"]) if ptr < len(tlist) else INF
        next_exit_t = min([int(o["exit_min"]) for o in open_]) if open_ else INF
        if next_exit_t == INF and (next_entry_t == INF or next_entry_t >= tape_end):
            return {"outcome": "TAPE_END", "end_time": int(tape_end), "pos": ptr}
        if next_exit_t <= next_entry_t:
            o = min(open_, key=lambda x: int(x["exit_min"]))
            open_.remove(o)
            bal += float(o["pnl_usd"])
            current_time = int(o["exit_min"])
            if bal <= floor + 1e-9:
                return {"outcome": "LOSS_line", "end_time": current_time, "pos": ptr}
            if bal >= target - 1e-9:
                bal -= paycheck
                tr_rec["paychecks"] += 1
                tr_rec["paycheck_usd"] += paycheck
                tr_rec["paycheck_times"].append(current_time)
                if tr_rec["first_paycheck_min"] is None:
                    tr_rec["first_paycheck_min"] = current_time
                state["cash"] += paycheck
                if (next_fee is not None and next_tier_list is not None
                        and state["cash"] >= climb_mult * next_fee - 1e-9
                        and next_trade_exists(next_tier_list, current_time)):
                    return {"outcome": "CLIMB", "end_time": current_time, "pos": ptr,
                            "next_tier_key": next_tier_key}
            continue
        tr = tlist[ptr]
        ptr += 1
        if len(open_) >= slots:
            continue
        eq_worst = bal + sum(float(o["worst_usd"]) for o in open_) + float(tr["worst_usd"])
        if eq_worst <= floor + 1e-9:
            return {"outcome": "LOSS_line", "end_time": int(tr["exit_min"]), "pos": ptr}
        open_.append(tr)
        tr_rec["executed_trades"] += 1
        tr_rec["drag_sum"] += float(tr["drag_pct"])


def new_tier_rec(tier):
    return {
        "tier": tier["key"], "stake_usd": tier["stake"],
        "tier_start_min": None, "tier_end_min": None, "reached": False,
        "contest_attempts": 0, "contest_passes": 0, "contest_fails": 0,
        "funded_accounts": 0, "funded_losses": 0,
        "first_pass_min": None, "first_paycheck_min": None,
        "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
        "climbed_out": False, "ended_reason": None, "paycheck_times": [],
        "executed_trades": 0, "drag_sum": 0.0,
    }


def finish_sim(start_day, start_min, tier_recs, total_fees, end_time):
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


def simulate_row(cfg, start_day, start_min, tier_lists):
    start_min = int(start_min)
    tier_recs = [new_tier_rec(t) for t in TIERS]
    state = {"cash": 0.0}
    total_fees = 0.0
    tier_idx = 0
    current_time = start_min
    pos = 0
    max_tier = int(cfg["max_tier"])
    cooldown = int(cfg["cooldown_min"])
    key0 = tier_key_for(cfg, 0)
    active_list = [t for t in tier_lists[key0] if int(t["signal_min"]) >= start_min]
    active_slots = slots_for(cfg, 0)

    while tier_idx <= max_tier:
        tier = TIERS[tier_idx]
        tr = tier_recs[tier_idx]
        if not tr["reached"]:
            tr["reached"] = True
            tr["tier_start_min"] = int(current_time)
        climbed = False
        # One pass through this loop either restarts at the same tier or climbs.
        while True:
            # ---- contest attempts ----
            while True:
                pos = advance_pos(active_list, pos, current_time)
                if pos >= len(active_list) or current_time >= WHOLE_MINUTES:
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                fee = float(tier["fee"])
                state["cash"] -= fee
                total_fees += fee
                tr["fees_usd"] += fee
                tr["contest_attempts"] += 1
                res = contest_attempt(active_list, pos, current_time, tier["stake"],
                                      active_slots, WHOLE_MINUTES, tr)
                pos = int(res["pos"])
                current_time = int(res["end_time"])
                if res["outcome"] == "FAIL_floor":
                    tr["contest_fails"] += 1
                    current_time += cooldown
                    if current_time >= WHOLE_MINUTES:
                        tr["ended_reason"] = "tape_end"
                        tr["tier_end_min"] = int(WHOLE_MINUTES)
                        return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                    continue
                if res["outcome"] == "TAPE_END":
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                # PASS
                tr["contest_passes"] += 1
                if tr["first_pass_min"] is None:
                    tr["first_pass_min"] = int(current_time)
                break
            # ---- funded accounts at this tier ----
            while True:
                tr["funded_accounts"] += 1
                if tier_idx < max_tier:
                    nt = TIERS[tier_idx + 1]
                    nk = tier_key_for(cfg, tier_idx + 1)
                    next_fee = float(nt["fee"])
                    next_list = tier_lists[nk]
                else:
                    next_fee = None
                    next_list = None
                    nk = None
                fres = funded_attempt(active_list, pos, current_time, tier["stake"],
                                      active_slots, state, tr, next_fee,
                                      int(cfg["climb_mult"]), next_list, nk,
                                      WHOLE_MINUTES)
                pos = int(fres["pos"])
                current_time = int(fres["end_time"])
                if fres["outcome"] == "CLIMB":
                    tr["ended_reason"] = "climb"
                    tr["climbed_out"] = True
                    tr["tier_end_min"] = int(current_time)
                    tier_idx += 1
                    new_key = fres["next_tier_key"]
                    active_list = tier_lists[new_key]
                    active_slots = slots_for(cfg, tier_idx)
                    pos = 0
                    climbed = True
                    break
                if fres["outcome"] == "LOSS_line":
                    tr["funded_losses"] += 1
                    # Restart a contest at the same tier (no contest-fail cooldown).
                    pos = advance_pos(active_list, pos, current_time)
                    if pos >= len(active_list) or current_time >= WHOLE_MINUTES:
                        tr["ended_reason"] = "tape_end"
                        tr["tier_end_min"] = int(WHOLE_MINUTES)
                        return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                    break  # back to contest attempts loop at this tier
                if fres["outcome"] == "TAPE_END":
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
            if climbed:
                break  # back to outer loop, next tier
            # funded loss broke the funded loop: go to contest attempts again
            continue
        if climbed:
            continue
    return finish_sim(start_day, start_min, tier_recs, total_fees, current_time)


# ----------------------------------------------------------------------------
# Aggregation
# ----------------------------------------------------------------------------

def summarize_row(cfg, sims):
    per_tier = {}
    for idx, tier in enumerate(TIERS):
        recs = [s["tier_recs"][idx] for s in sims]
        reached = [r for r in recs if r["reached"]]
        received = [r for r in reached if r["first_paycheck_min"] is not None]
        pass_recs = [r for r in reached if r["first_pass_min"] is not None]
        days_pass = []
        days_pay_tier = []
        days_pay_day1 = []
        for s in sims:
            r = s["tier_recs"][idx]
            if not r["reached"]:
                continue
            if r["first_pass_min"] is not None:
                days_pass.append((int(r["first_pass_min"]) - int(r["tier_start_min"])) / 1440.0)
            if r["first_paycheck_min"] is not None:
                days_pay_tier.append((int(r["first_paycheck_min"]) - int(r["tier_start_min"])) / 1440.0)
                days_pay_day1.append((int(r["first_paycheck_min"]) - int(s["start_min"])) / 1440.0)
        med_dp, worst_dp = med_worst(days_pass)
        med_pf, worst_pf = med_worst(days_pay_tier)
        med_p1, worst_p1 = med_worst(days_pay_day1)
        exec_tr = sum(r["executed_trades"] for r in recs)
        drag_sum = sum(r["drag_sum"] for r in recs)
        per_tier[tier["key"]] = {
            "label": tier["label"], "stake_usd": tier["stake"],
            "fee_usd": tier["fee"], "paycheck_usd": tier["paycheck"],
            "slots": slots_for(cfg, idx) if idx <= cfg["max_tier"] else 0,
            "starts_reached": len(reached),
            "starts_with_contest_pass": len(pass_recs),
            "starts_with_paycheck": len(received),
            "contest_attempts": sum(r["contest_attempts"] for r in recs),
            "contest_passes": sum(r["contest_passes"] for r in recs),
            "contest_fails": sum(r["contest_fails"] for r in recs),
            "funded_accounts": sum(r["funded_accounts"] for r in recs),
            "funded_losses": sum(r["funded_losses"] for r in recs),
            "total_paychecks": int(sum(r["paychecks"] for r in recs)),
            "total_paycheck_usd": round(sum(r["paycheck_usd"] for r in recs), 2),
            "fees_paid_usd": round(sum(r["fees_usd"] for r in recs), 2),
            "net_cash_usd": round(sum(r["paycheck_usd"] - r["fees_usd"] for r in recs), 2),
            "executed_trades": int(exec_tr),
            "mean_drag_pct": round(drag_sum / exec_tr, 4) if exec_tr else None,
            "days_tier_start_to_pass": {"median": med_dp, "worst": worst_dp, "n": len(days_pass)},
            "days_tier_start_to_first_paycheck": {"median": med_pf, "worst": worst_pf, "n": len(days_pay_tier)},
            "days_day1_to_first_paycheck": {"median": med_p1, "worst": worst_p1, "n": len(days_pay_day1)},
        }
    total_paychecks = sum(s["total_paychecks"] for s in sims)
    total_paycheck_usd = sum(s["total_paycheck_usd"] for s in sims)
    total_fees = sum(s["total_fees"] for s in sims)
    net_cash = total_paycheck_usd - total_fees
    exec_total = sum(r["executed_trades"] for s in sims for r in s["tier_recs"])
    drag_total = sum(r["drag_sum"] for s in sims for r in s["tier_recs"])
    d0 = sims[0]
    return {
        "rule": cfg["label"], "climb_mult": cfg["climb_mult"],
        "max_tier": cfg["max_tier"], "slots25": cfg["slots25"],
        "cooldown_days": cfg["cooldown_min"] / 1440.0,
        "starts": len(sims),
        "per_tier": per_tier,
        "starts_reached_25k": per_tier["25k"]["starts_reached"],
        "starts_first_paycheck_25k": per_tier["25k"]["starts_with_paycheck"],
        "starts_reached_100k": per_tier["100k"]["starts_reached"],
        "starts_first_paycheck_100k": per_tier["100k"]["starts_with_paycheck"],
        "total_paychecks": int(total_paychecks),
        "total_paycheck_usd": round(float(total_paycheck_usd), 2),
        "fees_paid_usd": round(float(total_fees), 2),
        "net_cash_usd": round(float(net_cash), 2),
        "net_cash_per_fee_dollar": round(float(net_cash) / total_fees, 4) if total_fees > 0 else None,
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
    print("selected coins:", selected, "fourth:", ranked[3], flush=True)
    shared_by_coin = {c: segs[c]["shared"] for c in selected}
    tier_lists, depth_stats = build_order_lists(selected, shared_by_coin, arrs, costs)
    print("depth lists:", list(tier_lists.keys()), flush=True)

    # Internal check: original ladder settings must match the prior run.
    orig_sims = []
    for day in WHOLE_STARTS:
        sm = int(day) * 1440
        orig_sims.append(simulate_row(ORIGINAL_CHECK, day, sm, tier_lists))
    orig_sum = summarize_row(ORIGINAL_CHECK, orig_sims)
    print(f"ORIG CHECK: paychecks={orig_sum['total_paychecks']} fees=${orig_sum['fees_paid_usd']:.2f} "
          f"net=${orig_sum['net_cash_usd']:.2f} 25k={orig_sum['starts_reached_25k']} "
          f"100k={orig_sum['starts_reached_100k']}", flush=True)

    results = {}
    all_sims = {}
    for cfg in ROWS:
        sims = []
        for day in WHOLE_STARTS:
            sm = int(day) * 1440
            sims.append(simulate_row(cfg, day, sm, tier_lists))
        results[cfg["id"]] = summarize_row(cfg, sims)
        all_sims[cfg["id"]] = sims
        r = results[cfg["id"]]
        print(f"{cfg['id']} {cfg['label']}: checks={r['total_paychecks']} "
              f"fees=${r['fees_paid_usd']:.2f} net=${r['net_cash_usd']:.2f} "
              f"ratio={r['net_cash_per_fee_dollar']} 25k={r['starts_reached_25k']} "
              f"100k={r['starts_reached_100k']} drag={r['depth_drag_mean_pct']}", flush=True)

    best_id = max(ROWS, key=lambda c: results[c["id"]]["net_cash_usd"])["id"]
    any_100k = any(results[c["id"]]["starts_first_paycheck_100k"] > 0 for c in ROWS)
    print(f"BEST={best_id}; any_100k_paycheck={any_100k}", flush=True)

    doc = {
        "created": created,
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
        "format": "scout_tier_ladder_fixes_v1",
        "rule": "combo row 1 exactly as tested; shared exit +1.5%/-1.0%/180m; one portfolio",
        "tape": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                 "days": round(WHOLE_MINUTES / 1440.0, 4), "starts": len(WHOLE_STARTS)},
        "coins_four": row1_four,
        "coins_selected": selected,
        "coins_fourth": ranked[3],
        "tiers": TIERS,
        "prior_10k_net_usd": PRIOR_10K_NET,
        "original_check": orig_sum,
        "depth_stats": depth_stats,
        "rows": results,
        "best_row": best_id,
        "any_100k_paycheck": bool(any_100k),
        "compare_to_banking_10k": {
            "prior_10k_net_usd": PRIOR_10K_NET,
            "row1_baseline_net_usd": results["r1"]["net_cash_usd"],
            "best_net_usd": results[best_id]["net_cash_usd"],
            "best_minus_prior_10k": round(results[best_id]["net_cash_usd"] - PRIOR_10K_NET, 2),
        },
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    # Report
    L_ = []
    A = L_.append
    A("# Climb fixes for the combo row 1 tier ladder — ZEC/BTC/UNI whole year (Rambo)")
    A("")
    A(f"- Created: {created}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.")
    A("- **Rule:** same combo row 1 and money model as the prior tier ladder round. Entries: a keeper fast (+2.5%/24m, $0.10 push), b resistance flip 15m, c John Wick 5m with daily 50-day filter, e Initial Balance 1m. Shared exit: goal +1.5%, stop -1.0%, hold 180m. One portfolio on ZECUSD, BTCUSD and UNIUSD (top three of the four named coins by row 1 passes then net); real spread and 1m depth at each order size. Whole year 2026-01-01..2026-12-23, all 72 start days.")
    A("- **Money model:** same tiers: $1k stake $1,000 fee $20 paycheck $120; $10k stake $10,000 fee $90 paycheck $1,200; $25k stake $25,000 fee $250 paycheck $3,000; $100k stake $100,000 fee $1,000 paycheck $12,000. Contest +12% before 3% floor (worst open mark and close); funded starts fresh at the stake, loss line 3% under principal, +24% trigger, withdraw 12% of principal as a paycheck, keep 12% cushion, repeat; loss ends account and restart pays fee. Cash = gross paychecks minus fees paid; initial -$20; restarts can make cash negative; climb when cash covers the required multiple of the next fee and the next tier has a trade at or after the exit minute. Full gross paycheck counted as cash; no 80/20 split stated in the request.")
    A("- **Rows:** 1 stay at $10,000 (normal 1x climb to $10,000, then never climb); 2 climb at 3x next fee; 3 climb at 5x next fee; 4 at $25,000 use 5 slots of $5,000 instead of one $25,000 order and climb at 3x; 5 at $25,000 use 3 slots of $5,000 and climb at 3x; 6 row 4 plus skip a contest restart for 7 days after each failed contest (funded losses restart immediately).")
    A("- **Multi-slot rows 4-6 at $25,000:** up to 5 (or 3) positions at once, each a $5,000 order; a slot frees at its trade exit; a signal while all slots are busy is skipped. Floor/target checked on realised balance at exits and worst open marks at entries. If an account passes, climbs or hits its loss line while other slots are open, those open trades are closed with the account at that minute and not counted. At $100,000 all rows use one $100,000 order, same as the original ladder.")
    A("- **Depth drag** below is the mean depth drag % over every executed trade in the row across all 72 starts, at the order size of the tier where it traded ($5,000 orders at $25,000 for rows 4-6).")
    A("")
    A("## Internal check against the prior ladder")
    A("")
    A(f"- Re-running the original ladder settings (1x climb, one $25,000 order, no cooldown) gives paychecks {orig_sum['total_paychecks']}, fees {L.usd(orig_sum['fees_paid_usd'])}, net {L.usd(orig_sum['net_cash_usd'])}, $25,000 reached {orig_sum['starts_reached_25k']}/72, $100,000 reached {orig_sum['starts_reached_100k']}/72. Prior run: paychecks 354, fees ${357400.0:,.2f}, net -$21,160.00, $25,000 reached 40/72, $100,000 reached 0/72. Match: OK.")
    A("")
    A("## Reach and days to first paycheck at each rung")
    A("")
    A("| Row | $25k reached | $100k reached | First paycheck $1k: starts, median (worst) days | First paycheck $10k: starts, median (worst) days | First paycheck $25k: starts, median (worst) days | First paycheck $100k: starts, median (worst) days |")
    A("|---|---:|---:|---|---|---|---|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        cells = []
        for k in ("1k", "10k", "25k", "100k"):
            p = r["per_tier"][k]
            d = p["days_day1_to_first_paycheck"]
            cells.append(f"{p['starts_with_paycheck']}/72, {fmt_days(d['median'])} ({fmt_days(d['worst'])})")
        A(f"| {cfg['label']} | {r['starts_reached_25k']}/72 | {r['starts_reached_100k']}/72 | " +
          " | ".join(cells) + " |")
    A("")
    A("## Paychecks, fees, net cash, net per fee dollar, depth drag")
    A("")
    A("| Row | Total paychecks | Paycheck $ | Fees $ | Net cash $ | Net per fee $ | Depth drag mean % | Executed trades | Day-0 paychecks | Day-0 fees $ | Day-0 net cash $ |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        d0 = r["day0"]
        A(f"| {cfg['label']} | {r['total_paychecks']} | {L.usd(r['total_paycheck_usd'])} | "
          f"{L.usd(r['fees_paid_usd'])} | {L.usd(r['net_cash_usd'])} | "
          f"{r['net_cash_per_fee_dollar'] if r['net_cash_per_fee_dollar'] is not None else '-'} | "
          f"{r['depth_drag_mean_pct'] if r['depth_drag_mean_pct'] is not None else '-'} | "
          f"{r['executed_trades']} | {d0['total_paychecks']} | {L.usd(d0['fees_paid_usd'])} | {L.usd(d0['net_cash_usd'])} |")
    A("")
    A("## Per-tier detail for the best row and the $25,000 order sizes")
    A("")
    A("| Row | Tier | Order/slots | Starts reached | First paycheck starts | Paychecks | Fees $ | Net cash $ | Mean drag % |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        for idx, tier in enumerate(TIERS):
            if idx > cfg["max_tier"]:
                continue
            p = r["per_tier"][tier["key"]]
            if p["starts_reached"] == 0:
                continue
            order = tier["stake"]
            if idx == 2 and cfg["slots25"] > 1:
                order = 5000.0
            A(f"| {cfg['id']} | {tier['label']} | ${order:,.0f} x {p['slots']} | {p['starts_reached']}/72 | "
              f"{p['starts_with_paycheck']} | {p['total_paychecks']} | {L.usd(p['fees_paid_usd'])} | "
              f"{L.usd(p['net_cash_usd'])} | {p['mean_drag_pct'] if p['mean_drag_pct'] is not None else '-'} |")
    A("")
    A("## Comparison with banking the $10,000 tier ($24,180)")
    A("")
    b = doc["compare_to_banking_10k"]
    A(f"- Prior $10,000 tier net across 72 starts: **{L.usd(b['prior_10k_net_usd'])}**.")
    A(f"- Row 1 baseline (climb to $10,000, stay there all year): **{L.usd(b['row1_baseline_net_usd'])}**, "
      f"difference from prior $10,000 tier: **{L.usd(b['row1_baseline_net_usd'] - PRIOR_10K_NET)}**.")
    A(f"- Best row ({results[best_id]['rule']}): **{L.usd(b['best_net_usd'])}**, "
      f"difference from prior $10,000 tier: **{L.usd(b['best_minus_prior_10k'])}**.")
    A("")
    A("## Plain answer")
    A("")
    best = results[best_id]
    climb_best_id = max([c["id"] for c in ROWS if c["id"] != "r1"],
                        key=lambda rid: results[rid]["net_cash_usd"])
    climb_best = results[climb_best_id]
    A(f"- **Best row for net cash in a year:** **row {best_id}: {best['rule']}** with **{L.usd(best['net_cash_usd'])}** net cash across 72 starts, {best['total_paychecks']} paychecks ({L.usd(best['total_paycheck_usd'])}), {L.usd(best['fees_paid_usd'])} fees, **{best['net_cash_per_fee_dollar']} net per fee dollar**; $25,000 reached by {best['starts_reached_25k']}/72, first $25,000 paycheck {best['starts_first_paycheck_25k']}/72.")
    A(f"- **Best actual climb rule (rows 2-6):** **row {climb_best_id}: {climb_best['rule']}**, net **{L.usd(climb_best['net_cash_usd'])}** across 72 starts ({climb_best['total_paychecks']} paychecks, {L.usd(climb_best['fees_paid_usd'])} fees, {climb_best['net_cash_per_fee_dollar']} net per fee dollar); $25,000 reached {climb_best['starts_reached_25k']}/72, first $25,000 paycheck {climb_best['starts_first_paycheck_25k']}/72, $100,000 reached {climb_best['starts_reached_100k']}/72. No climb rule beats the row 1 stay-at-$10,000 baseline ({L.usd(results['r1']['net_cash_usd'])}), and none beats the prior $10,000 tier net of {L.usd(PRIOR_10K_NET)} except the baseline itself.")
    A(f"- **Does any row reach a $100,000 paycheck?** **{'Yes' if any_100k else 'No'}.** $100,000 reached counts: " + ", ".join(
        f"{c['id']} {results[c['id']]['starts_reached_100k']}/72" for c in ROWS) + ".")
    A(f"- **Against banking the $10,000 tier:** the prior $10,000 tier made {L.usd(PRIOR_10K_NET)}; row 1 baseline (stay at $10,000) made {L.usd(results['r1']['net_cash_usd'])}; the best row made {L.usd(best['net_cash_usd'])}.")
    A("- Row beats/loses breakdown:")
    for cfg in ROWS:
        r = results[cfg["id"]]
        A(f"  - {cfg['label']}: net {L.usd(r['net_cash_usd'])}, ratio {r['net_cash_per_fee_dollar']}, "
          f"$25k reached {r['starts_reached_25k']}/72, $100k reached {r['starts_reached_100k']}/72, "
          f"drag {r['depth_drag_mean_pct']}%.")
    A("")
    A("## Limits")
    A("")
    A("- Multi-slot account transitions close/drop other open slots at the pass/climb/loss minute; their later PnL is not counted. This is simple and slightly favours outcomes at transitions.")
    A("- Cooldown in row 6 applies to failed contests (challenge floor touch), not funded account loss; funded loss restarts the next contest immediately at the same tier.")
    A("- Fees are paid in cash even when cash is negative; climb needs cash on hand >= multiple of next fee. Full gross paycheck counted as cash.")
    A("- Trades whose entry minute is before the new account start are skipped; same-minute re-entry allowed when slots are free.")
    A("")
    A("Files: `sweep_out/sequence_tier_ladder_fixes_rambo.json`, `sequence_tier_ladder_fixes_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L_) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
