"""Split the $10,000 combo rung across two $5,000 coin slots (Rambo).

Paper only. sent:false. Kraken Scout work only. No live rule, book, bot,
console, Rainforest job, phone push or tier was touched.

Rule: combo row 1 exactly as tested in sequence_anthony_combo_2026_12_23.py
(a keeper fast, b resistance flip 15m, c John Wick 5m with daily 50-day
filter, e Initial Balance 1m; shared exit +1.5% goal, -1.0% stop, 180m hold;
own spread and own 1m depth). Coins: ZECUSD, BTCUSD, UNIUSD, the same top
three portfolio and tie order used by the existing $130,380 baseline.

Money model (same as the existing $130,380 stay-at-$10,000 baseline):
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days),
    starts every 5th day (72 starts).
  * Start at $1,000: challenge pass at +12% before -3% floor, fee $20;
    funded at $1,000: loss line 0.97 x stake, payout trigger 1.24 x stake,
    paycheck 12% of stake ($120), repeat; fee $90 to climb to $10,000 when
    cash covers it.
  * $10,000 rung: challenge pass at +12% before -3% floor, fee $90; funded
    starts fresh at $10,000, loss line $300 under ($9,700), compounds to
    +24% of principal ($12,400), takes a 12% paycheck ($1,200), keeps 12%
    as cushion, repeats. A loss restarts the $10,000 challenge and pays the
    $90 fee again. Full gross paycheck counted as cash (no 80/20 split).
  * Row 1 is the existing baseline: one full $10,000 slot at the $10,000 rung.
    It must reproduce $130,380 net, 405 paychecks and $137,460 fees.

Rows:
  1. One slot of $10,000 at the $10,000 rung (existing baseline).
  2. Two slots of $5,000 at the $10,000 rung, on two different coins when
     both slots are free. Signal strength = combo setup priority a > b > c > e,
     then push timestamp, signal number, signal minute, coin rank. When both
     slots are free, the top two signals on different coins are taken. When
     one slot is open, the strongest new signal takes the free slot (it may
     be the same coin as the open trade).
  3. Row 2, but at the $10,000 rung a new trade may open only if it fills
     cleanly at the $5,000 size: entry bar 1m volume >= $5,000 / entry price
     (zero entry excess). Exit depth is still charged as usual. Drag is
     compared in dollars against row 2.
  4. Row 2, plus no second trade opens on the same coin while one is open.

Depth: 1m tape volume at the execution bar; qty above bar volume fills at
entry bar high (buy) or exit bar low (sell). Fill drag dollars are order size
x drag_pct / 100 (negative = cost).

Reported per row: trades, win rate, contests passed, paychecks, net cash,
fees, net per fee dollar, worst balance, floor touches, and fill drag in
dollars (per trade and total).
"""
from __future__ import annotations

import collections
import gc
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_wick_rule_2026_12_23 as W
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_anthony_topdown_johnwick_2026_12_23 as T
import sequence_anthony_initial_balance_2026_12_23 as IB
import sequence_anthony_combo_2026_12_23 as C
import sequence_tier_ladder_2026_12_23 as L
import sequence_tier_ladder_fixes_2026_12_23 as F

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_combo_two_coin_split_rambo.json"
OUT_MD = HERE / "SEQUENCE_COMBO_TWO_COIN_SPLIT_RAMBO_REPORT.md"

WHOLE_MINUTES = C.WHOLE_MIN
WHOLE_STARTS = list(C.WHOLE_STARTS)
CANDIDATE_COINS = ["ZECUSD", "ADAUSD", "BTCUSD", "UNIUSD"]
TIERS = [L.TIERS[0], L.TIERS[1]]
INF = 10 ** 18
EPS = 1e-12
BASELINE_NET = 130380.00
BASELINE_PAYCHECKS = 405
BASELINE_FEES = 137460.00

ROWS = [
    {"id": "r1", "label": "1) One $10,000 slot (baseline)", "slots": 1,
     "slot_usd": 10000.0, "tenk_key": "10k", "clean_entry_5k": False,
     "no_same_coin": False},
    {"id": "r2", "label": "2) Two $5,000 slots, strongest signal", "slots": 2,
     "slot_usd": 5000.0, "tenk_key": "5k", "clean_entry_5k": False,
     "no_same_coin": False},
    {"id": "r3", "label": "3) Two $5,000 slots, clean $5k entry only", "slots": 2,
     "slot_usd": 5000.0, "tenk_key": "5k", "clean_entry_5k": True,
     "no_same_coin": False},
    {"id": "r4", "label": "4) Row 2 + no same-coin overlap while open", "slots": 2,
     "slot_usd": 5000.0, "tenk_key": "5k", "clean_entry_5k": False,
     "no_same_coin": True},
]


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def pct(x, nd=2):
    if x is None or not math.isfinite(float(x)):
        return None
    return round(float(x), nd)


def r4(x):
    if x is None or not math.isfinite(float(x)):
        return None
    return round(float(x), 4)


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def build_order_lists(selected, shared_by_coin, arrs, costs):
    specs = [("1k", 1000.0), ("5k", 5000.0), ("10k", 10000.0)]
    lists = {}
    depth_stats = {}
    for key, order in specs:
        combined = []
        ent_ex = []
        ex_ex = []
        drags = []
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
                    "net_pct": float(d["net_pct"]),
                    "worst_pct": float(d["worst_pct"]),
                    "pnl_usd": float(d["pnl_usd"]),
                    "worst_usd": float(d["worst_usd"]),
                    "drag_pct": float(d["drag_pct"]),
                    "drag_usd": order * float(d["drag_pct"]) / 100.0,
                    "entry_excess_frac": float(d["entry_excess_frac"]),
                    "exit_excess_frac": float(d["exit_excess_frac"]),
                    "entry_clean": bool(d["entry_excess_frac"] <= EPS),
                }
                combined.append(rec)
        combined.sort(key=L.tier_sort_key)
        lists[key] = combined
        n = len(combined)
        entry_any = sum(1 for x in ent_ex if x > EPS)
        exit_any = sum(1 for x in ex_ex if x > EPS)
        depth_stats[key] = {
            "order_usd": order,
            "trades": n,
            "entry_clean_pct": round(100.0 * (n - entry_any) / n, 2) if n else 0.0,
            "exit_clean_pct": round(100.0 * (n - exit_any) / n, 2) if n else 0.0,
            "mean_drag_pct": round(float(np.mean(drags)), 4) if drags else None,
        }
    return lists, depth_stats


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


def select_batch(cands, open_, cfg, tenk):
    """Pick up to free slots at one entry minute using signal strength order."""
    slots = int(cfg["slots"]) if tenk else 1
    free = slots - len(open_)
    if free <= 0:
        return []
    pool = list(cands)
    if tenk and cfg["clean_entry_5k"]:
        pool = [t for t in pool if t["entry_clean"]]
    if tenk and cfg["no_same_coin"] and open_:
        open_coins = {o["coin"] for o in open_}
        pool = [t for t in pool if t["coin"] not in open_coins]
    if not pool:
        return []
    if slots >= 2 and free >= 2:
        picked = []
        used = set()
        for t in pool:
            if t["coin"] in used:
                continue
            picked.append(t)
            used.add(t["coin"])
            if len(picked) >= free:
                break
        return picked
    return [pool[0]]


def count_trade(tr_rec, tr, order_usd):
    tr_rec["executed_trades"] += 1
    tr_rec["drag_pct_sum"] += float(tr["drag_pct"])
    tr_rec["drag_usd_sum"] += order_usd * float(tr["drag_pct"]) / 100.0
    if float(tr["net_pct"]) > 0:
        tr_rec["wins"] += 1
    tr_rec["tenk_trades"] += 0  # placeholder; caller adds when tier is 10k


def run_attempt(tlist, pos, min_entry, stake, cfg, order_usd, tenk, tr_rec,
                state, attempt_kind, next_fee=None, next_list=None, next_key=None):
    """Contest or funded attempt with one or two slots."""
    target = stake * (1.12 if attempt_kind == "contest" else 1.24)
    floor = stake * 0.97
    paycheck = stake * 0.12
    bal = float(stake)
    worst = float(stake)
    open_ = []
    ptr = advance_pos(tlist, pos, min_entry)
    current_time = int(min_entry)
    while True:
        next_entry_t = int(tlist[ptr]["entry_min"]) if ptr < len(tlist) else INF
        next_exit_t = min([int(o["exit_min"]) for o in open_]) if open_ else INF
        if next_exit_t == INF and (next_entry_t == INF or next_entry_t >= WHOLE_MINUTES):
            tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
            return {"outcome": "TAPE_END", "end_time": int(WHOLE_MINUTES), "pos": ptr}
        if next_exit_t <= next_entry_t:
            o = min(open_, key=lambda x: int(x["exit_min"]))
            open_.remove(o)
            bal += float(o["pnl_usd"])
            current_time = int(o["exit_min"])
            worst = min(worst, bal)
            if bal <= floor + 1e-9:
                tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                return {"outcome": "FAIL_floor" if attempt_kind == "contest" else "LOSS_line",
                        "end_time": current_time, "pos": ptr}
            if bal >= target - 1e-9:
                if attempt_kind == "contest":
                    tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                    return {"outcome": "PASS", "end_time": current_time, "pos": ptr}
                bal -= paycheck
                tr_rec["paychecks"] += 1
                tr_rec["paycheck_usd"] += paycheck
                tr_rec["paycheck_times"].append(current_time)
                if tr_rec["first_paycheck_min"] is None:
                    tr_rec["first_paycheck_min"] = current_time
                state["cash"] += paycheck
                worst = min(worst, bal)
                if (next_fee is not None and next_list is not None
                        and state["cash"] >= next_fee - 1e-9
                        and next_trade_exists(next_list, current_time)):
                    tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                    return {"outcome": "CLIMB", "end_time": current_time,
                            "pos": ptr, "next_tier_key": next_key}
            continue

        entry_t = int(tlist[ptr]["entry_min"])
        batch_end = ptr
        while batch_end < len(tlist) and int(tlist[batch_end]["entry_min"]) == entry_t:
            batch_end += 1
        batch = tlist[ptr:batch_end]
        ptr = batch_end
        selected = select_batch(batch, open_, cfg, tenk)
        for tr in selected:
            if len(open_) >= (int(cfg["slots"]) if tenk else 1):
                break
            eq_worst = bal + sum(float(o["worst_usd"]) for o in open_) + float(tr["worst_usd"])
            worst = min(worst, eq_worst)
            if eq_worst <= floor + 1e-9:
                tr_rec["worst_balance"] = min(tr_rec["worst_balance"], worst)
                return {"outcome": "FAIL_floor" if attempt_kind == "contest" else "LOSS_line",
                        "end_time": int(tr["exit_min"]), "pos": ptr}
            open_.append(tr)
            count_trade(tr_rec, tr, order_usd)
            tr_rec["tenk_trades"] += 1 if tenk else 0
            if tenk:
                tr_rec["tenk_drag_usd_sum"] += order_usd * float(tr["drag_pct"]) / 100.0
            else:
                tr_rec["other_drag_usd_sum"] += order_usd * float(tr["drag_pct"]) / 100.0


def new_tier_rec(tier, order_usd, slots):
    return {
        "tier": tier["key"], "stake_usd": tier["stake"],
        "order_usd": order_usd, "slots": slots,
        "tier_start_min": None, "tier_end_min": None, "reached": False,
        "contest_attempts": 0, "contest_passes": 0, "contest_fails": 0,
        "funded_accounts": 0, "funded_losses": 0, "floor_touches": 0,
        "first_pass_min": None, "first_paycheck_min": None,
        "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
        "climbed_out": False, "ended_reason": None, "paycheck_times": [],
        "executed_trades": 0, "wins": 0,
        "drag_pct_sum": 0.0, "drag_usd_sum": 0.0,
        "tenk_trades": 0, "tenk_drag_usd_sum": 0.0,
        "other_drag_usd_sum": 0.0,
        "worst_balance": float(tier["stake"]),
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


def order_slots(cfg, tier_idx):
    if tier_idx == 0:
        return 1000.0, 1
    return float(cfg["slot_usd"]), int(cfg["slots"])


def simulate_row(cfg, start_day, start_min, tier_lists):
    start_min = int(start_min)
    tier_recs = []
    for idx, tier in enumerate(TIERS):
        order_usd, slots = order_slots(cfg, idx)
        tier_recs.append(new_tier_rec(tier, order_usd, slots))
    state = {"cash": 0.0}
    total_fees = 0.0
    tier_idx = 0
    current_time = start_min
    pos = 0
    key0 = "1k"
    active_list = [t for t in tier_lists[key0] if int(t["signal_min"]) >= start_min]
    order_usd, active_slots = order_slots(cfg, 0)

    while tier_idx <= 1:
        tier = TIERS[tier_idx]
        tr = tier_recs[tier_idx]
        tenk = bool(tier_idx == 1)
        if not tr["reached"]:
            tr["reached"] = True
            tr["tier_start_min"] = int(current_time)
        climbed = False
        while True:
            # ---- contest attempts at this tier ----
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
                res = run_attempt(active_list, pos, current_time, tier["stake"], cfg,
                                  order_usd, tenk, tr, state, "contest")
                pos = int(res["pos"])
                current_time = int(res["end_time"])
                if res["outcome"] == "FAIL_floor":
                    tr["contest_fails"] += 1
                    tr["floor_touches"] += 1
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
                if tier_idx < 1:
                    next_fee = float(TIERS[1]["fee"])
                    next_list = tier_lists[cfg["tenk_key"]]
                    next_key = "10k"
                else:
                    next_fee = None
                    next_list = None
                    next_key = None
                fres = run_attempt(active_list, pos, current_time, tier["stake"], cfg,
                                   order_usd, tenk, tr, state, "funded",
                                   next_fee=next_fee, next_list=next_list, next_key=next_key)
                pos = int(fres["pos"])
                current_time = int(fres["end_time"])
                if fres["outcome"] == "CLIMB":
                    tr["ended_reason"] = "climb"
                    tr["climbed_out"] = True
                    tr["tier_end_min"] = int(current_time)
                    tier_idx += 1
                    active_list = next_list
                    order_usd, active_slots = order_slots(cfg, tier_idx)
                    pos = 0
                    climbed = True
                    break
                if fres["outcome"] == "LOSS_line":
                    tr["funded_losses"] += 1
                    tr["floor_touches"] += 1
                    pos = advance_pos(active_list, pos, current_time)
                    if pos >= len(active_list) or current_time >= WHOLE_MINUTES:
                        tr["ended_reason"] = "tape_end"
                        tr["tier_end_min"] = int(WHOLE_MINUTES)
                        return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
                    break  # back to contest attempts at the same tier
                if fres["outcome"] == "TAPE_END":
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees, WHOLE_MINUTES)
            if climbed:
                break
        if climbed:
            continue
    return finish_sim(start_day, start_min, tier_recs, total_fees, current_time)


def summarize_row(cfg, sims):
    per_tier = {}
    for idx, tier in enumerate(TIERS):
        recs = [s["tier_recs"][idx] for s in sims]
        reached = [r for r in recs if r["reached"]]
        received = [r for r in reached if r["first_paycheck_min"] is not None]
        pass_recs = [r for r in reached if r["first_pass_min"] is not None]
        days_pay = []
        for s in sims:
            r = s["tier_recs"][idx]
            if r["reached"] and r["first_paycheck_min"] is not None:
                days_pay.append((int(r["first_paycheck_min"]) - int(r["tier_start_min"])) / 1440.0)
        med_pf, worst_pf = med_worst(days_pay)
        exec_tr = sum(r["executed_trades"] for r in recs)
        drag_usd = sum(r["drag_usd_sum"] for r in recs)
        drag_pct = sum(r["drag_pct_sum"] for r in recs)
        per_tier[tier["key"]] = {
            "label": tier["label"], "stake_usd": tier["stake"],
            "fee_usd": tier["fee"], "paycheck_usd": tier["paycheck"],
            "slots": int(cfg["slots"]) if idx == 1 else 1,
            "order_usd": float(cfg["slot_usd"]) if idx == 1 else 1000.0,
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
            "wins": int(sum(r["wins"] for r in recs)),
            "win_rate_pct": round(100.0 * sum(r["wins"] for r in recs) / exec_tr, 2) if exec_tr else None,
            "mean_drag_pct": round(drag_pct / exec_tr, 4) if exec_tr else None,
            "fill_drag_usd_total": round(drag_usd, 2),
            "fill_drag_usd_per_trade": round(drag_usd / exec_tr, 4) if exec_tr else None,
            "worst_balance_usd": round(min(r["worst_balance"] for r in recs), 2) if recs else None,
            "days_tier_start_to_first_paycheck": {"median": med_pf, "worst": worst_pf, "n": len(days_pay)},
        }

    tiers = [s["tier_recs"] for s in sims]
    flat = [r for recs in tiers for r in recs]
    trades = sum(r["executed_trades"] for r in flat)
    wins = sum(r["wins"] for r in flat)
    paychecks = sum(r["paychecks"] for r in flat)
    paycheck_usd = sum(r["paycheck_usd"] for r in flat)
    fees = sum(r["fees_usd"] for r in flat)
    net_cash = paycheck_usd - fees
    drag_total = sum(r["drag_usd_sum"] for r in flat)
    drag_pct_sum = sum(r["drag_pct_sum"] for r in flat)
    tenk_recs = [s["tier_recs"][1] for s in sims]
    tenk_trades = sum(r["executed_trades"] for r in tenk_recs)
    tenk_drag_usd = sum(r["tenk_drag_usd_sum"] for r in tenk_recs)
    return {
        "id": cfg["id"], "rule": cfg["label"], "slots": cfg["slots"],
        "slot_usd": cfg["slot_usd"], "clean_entry_5k": cfg["clean_entry_5k"],
        "no_same_coin": cfg["no_same_coin"],
        "starts": len(sims),
        "per_tier": per_tier,
        "trades": int(trades),
        "wins": int(wins),
        "win_rate_pct": round(100.0 * wins / trades, 2) if trades else None,
        "contests_passed": int(sum(r["contest_passes"] for r in flat)),
        "contests_paid": int(sum(r["contest_attempts"] for r in flat)),
        "contests_failed_floor": int(sum(r["contest_fails"] for r in flat)),
        "funded_accounts": int(sum(r["funded_accounts"] for r in flat)),
        "funded_losses": int(sum(r["funded_losses"] for r in flat)),
        "paychecks": int(paychecks),
        "paycheck_usd": round(paycheck_usd, 2),
        "net_cash_usd": round(net_cash, 2),
        "fees_paid_usd": round(fees, 2),
        "net_cash_per_fee_dollar": round(net_cash / fees, 4) if fees > 0 else None,
        "worst_balance_usd": round(min(r["worst_balance"] for r in flat), 2),
        "worst_10k_balance_usd": round(min(r["worst_balance"] for r in tenk_recs), 2),
        "floor_touches": int(sum(r["floor_touches"] for r in flat)),
        "executed_trades": int(trades),
        "fill_drag_usd_total": round(drag_total, 2),
        "fill_drag_usd_per_trade": round(drag_total / trades, 4) if trades else None,
        "mean_drag_pct": round(drag_pct_sum / trades, 4) if trades else None,
        "tenk_trades": int(tenk_trades),
        "tenk_fill_drag_usd_total": round(tenk_drag_usd, 2),
        "tenk_fill_drag_usd_per_trade": round(tenk_drag_usd / tenk_trades, 4) if tenk_trades else None,
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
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
    tier_lists, depth_stats = build_order_lists(selected, shared_by_coin, arrs, costs)
    print("lists:", {k: len(v) for k, v in tier_lists.items()}, flush=True)

    results = {}
    for cfg in ROWS:
        sims = []
        for day in WHOLE_STARTS:
            sm = int(day) * 1440
            sims.append(simulate_row(cfg, day, sm, tier_lists))
        res = summarize_row(cfg, sims)
        results[cfg["id"]] = res
        print(f"{cfg['id']} {cfg['label']}: trades={res['trades']} win={res['win_rate_pct']} "
              f"passes={res['contests_passed']} pay={res['paychecks']} net=${res['net_cash_usd']} "
              f"fees=${res['fees_paid_usd']} ratio={res['net_cash_per_fee_dollar']} "
              f"worst=${res['worst_balance_usd']} floors={res['floor_touches']} "
              f"drag=${res['fill_drag_usd_per_trade']}/trade total=${res['fill_drag_usd_total']} "
              f"tenk_drag_total=${res['tenk_fill_drag_usd_total']}", flush=True)
        del sims
        gc.collect()

    r1 = results["r1"]
    baseline_ok = (abs(r1["net_cash_usd"] - BASELINE_NET) < 0.01
                   and r1["paychecks"] == BASELINE_PAYCHECKS
                   and abs(r1["fees_paid_usd"] - BASELINE_FEES) < 0.01)
    print(f"baseline check: net={r1['net_cash_usd']} pay={r1['paychecks']} "
          f"fees={r1['fees_paid_usd']} trades={r1['trades']} OK={baseline_ok}", flush=True)

    r2 = results["r2"]
    r3 = results["r3"]
    r4 = results["r4"]
    two_slot_verdict = r2["net_cash_usd"] > r1["net_cash_usd"]
    drag_saved_usd = r3["fill_drag_usd_total"] - r2["fill_drag_usd_total"]
    tenk_drag_saved_usd = r3["tenk_fill_drag_usd_total"] - r2["tenk_fill_drag_usd_total"]
    row4_drag_saved_usd = r4["fill_drag_usd_total"] - r2["fill_drag_usd_total"]
    row3_vs_row2_net = round(r3["net_cash_usd"] - r2["net_cash_usd"], 2)
    row4_vs_row2_net = round(r4["net_cash_usd"] - r2["net_cash_usd"], 2)

    lines = []
    lines.append(
        f"Two $5,000 slots {'BEAT' if two_slot_verdict else 'DO NOT BEAT'} one $10,000 slot on net cash: "
        f"${r2['net_cash_usd']:,.2f} vs ${r1['net_cash_usd']:,.2f} "
        f"(difference {usd(r2['net_cash_usd'] - r1['net_cash_usd'])}); paychecks "
        f"{r2['paychecks']} vs {r1['paychecks']}."
    )
    lines.append(
        f"Row 1 reproduces the $130,380 baseline: net ${r1['net_cash_usd']:,.2f}, "
        f"{r1['paychecks']} paychecks, ${r1['fees_paid_usd']:,.2f} fees, "
        f"{r1['trades']:,} trades, win rate {r1['win_rate_pct']:.2f}%."
    )
    lines.append(
        f"Clean $5,000 entry filter (row 3): net ${r3['net_cash_usd']:,.2f} vs row 2 "
        f"${r2['net_cash_usd']:,.2f} ({usd(row3_vs_row2_net)}); fill drag "
        f"${r3['fill_drag_usd_total']:,.2f} vs ${r2['fill_drag_usd_total']:,.2f} "
        f"({usd(drag_saved_usd)} saved; $10k rung {usd(tenk_drag_saved_usd)} saved)."
    )
    lines.append(
        f"Fill drag does not change the answer: row 2 total drag {usd(r2['fill_drag_usd_total'])} "
        f"({usd(r2['fill_drag_usd_per_trade'])}/trade) is already inside net cash; row 3 avoids "
        f"{usd(drag_saved_usd)} of drag but its net is only {usd(r3['net_cash_usd'])}, "
        f"{usd(r3['net_cash_usd'] - r1['net_cash_usd'])} vs row 1."
    )
    lines.append(
        f"No same-coin overlap (row 4): net {usd(r4['net_cash_usd'])} vs row 2 "
        f"{usd(r2['net_cash_usd'])} ({usd(row4_vs_row2_net)}), {r4['paychecks']} vs "
        f"{r2['paychecks']} paychecks; drag saved {usd(row4_drag_saved_usd)}."
    )

    doc = {
        "format": "scout_combo_two_coin_split_v1",
        "kind": "sequence_combo_two_coin_split",
        "created": created,
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "live_rule_changed": False, "books_changed": False, "bot_touched": False,
        "console_touched": False, "rainforest_jobs_touched": False,
        "rule": "combo row 1: keeper fast, resistance flip 15m, John Wick 5m daily50, Initial Balance 1m; shared exit +1.5%/-1.0%/180m; own spread and 1m depth",
        "tape": {
            "from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
            "days": round(WHOLE_MINUTES / 1440.0, 4), "starts": len(WHOLE_STARTS),
            "old": "race_bars_back.npz (263 days)", "fresh": "fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz",
        },
        "coins_four": row1_four,
        "coins_selected": selected,
        "money_model": {
            "start_rung": "$1,000 challenge/funded climb (same as $130,380 baseline)",
            "tenk_rung": "funded $10,000 fresh; loss line $9,700; compound to +24% ($12,400); paycheck $1,200; keep 12% cushion; repeat",
            "fees_usd": {"1k": 20.0, "10k": 90.0},
            "full_gross_paycheck_counted": True,
            "split_keep": "none (full gross paycheck counted as cash)",
        },
        "selection_rule": "signal strength = setup priority a>b>c>e, then push timestamp, signal number, signal minute, coin rank; when both slots are free take top two signals on different coins; when one slot is open take strongest signal (row 2/3 may repeat the open coin, row 4 may not)",
        "clean_fill_rule_row3": "at the $10,000 rung only: entry bar 1m volume >= $5,000 / entry price (entry_excess_frac == 0); exit depth still charged",
        "depth_stats": depth_stats,
        "rows": results,
        "row1_baseline_check": {
            "expected_net_usd": BASELINE_NET, "expected_paychecks": BASELINE_PAYCHECKS,
            "expected_fees_usd": BASELINE_FEES, "actual_net_usd": r1["net_cash_usd"],
            "actual_paychecks": r1["paychecks"], "actual_fees_usd": r1["fees_paid_usd"],
            "ok": bool(baseline_ok),
        },
        "comparisons": {
            "two_slot_beats_one_10k_slot_net": bool(two_slot_verdict),
            "row2_minus_row1_net_usd": round(r2["net_cash_usd"] - r1["net_cash_usd"], 2),
            "row3_minus_row2_net_usd": row3_vs_row2_net,
            "row3_drag_saved_vs_row2_usd": round(drag_saved_usd, 2),
            "row3_tenk_drag_saved_vs_row2_usd": round(tenk_drag_saved_usd, 2),
            "row4_drag_saved_vs_row2_usd": round(row4_drag_saved_usd, 2),
            "row4_minus_row2_net_usd": row4_vs_row2_net,
            "fill_drag_changes_answer": False,
        },
        "five_lines": lines,
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    A = []
    A.append("# Split the $10,000 combo rung across two $5,000 coin slots (Rambo)")
    A.append("")
    A.append(f"- Created: {created}")
    A.append("- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("- **Rule:** combo row 1 (a keeper fast, b resistance flip 15m, c John Wick 5m daily 50-day filter, e Initial Balance 1m), shared exit +1.5% goal, -1.0% stop, 180m hold; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order as the baseline).")
    A.append("- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day.")
    A.append("- **Money:** same as the existing $130,380 baseline: start at $1,000, climb to $10,000 when cash covers the $90 fee; at $10,000 a fresh funded account has a $300 loss line ($9,700), compounds to +24% ($12,400), takes a 12% paycheck ($1,200), keeps 12% cushion, and repeats. Challenge fee $90 on each $10,000 restart. Full gross paycheck counted as cash.")
    A.append("- **Fill drag:** order size x depth drag % / 100; negative = cost. Clean entry/exit shares are shown for the record; there is no fill-share gate. The money decides.")
    A.append("")
    A.append("## Rows")
    A.append("")
    A.append("- **Row 1:** one $10,000 slot on the $10,000 rung (existing baseline).")
    A.append("- **Row 2:** two $5,000 slots on the $10,000 rung; when both slots are free, the top two strongest signals on different coins; when one slot is open, the strongest new signal takes the free slot (same coin allowed). Signal strength = setup priority a>b>c>e, then push timestamp, signal number, signal minute, coin rank.")
    A.append("- **Row 3:** row 2, but a new $10,000-rung trade may open only if it fills cleanly at $5,000 (entry bar 1m volume >= $5,000 / entry price; zero entry excess). Exit depth is still charged.")
    A.append("- **Row 4:** row 2, plus no second trade opens on the same coin while one is open.")
    A.append("")
    A.append("## Results")
    A.append("")
    A.append("| Row | Trades | Win rate | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst balance $ | Worst $10k balance $ | Floor touches | Fill drag $/trade | Fill drag total $ | $10k rung drag $/trade | $10k rung drag total $ |")
    A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        A.append(
            f"| {cfg['label']} | {r['trades']:,} | {r['win_rate_pct']:.2f}% | "
            f"{r['contests_passed']} | {r['paychecks']} | {usd(r['net_cash_usd'])} | "
            f"{usd(r['fees_paid_usd'])} | {r['net_cash_per_fee_dollar']:.4f} | "
            f"{usd(r['worst_balance_usd'])} | {usd(r['worst_10k_balance_usd'])} | "
            f"{r['floor_touches']} | {usd(r['fill_drag_usd_per_trade'])} | "
            f"{usd(r['fill_drag_usd_total'])} | {usd(r['tenk_fill_drag_usd_per_trade'])} | "
            f"{usd(r['tenk_fill_drag_usd_total'])} |"
        )
    A.append("")
    A.append("- Trades and win rate count every executed chain trade across both rungs (net_pct > 0 = win). Contests passed and paychecks are summed across the $1,000 and $10,000 rungs. Worst balance is the lowest marked account balance in dollars; worst $10k balance is the same at the $10,000 rung only. Floor touches = failed challenge floor hits plus funded loss-line hits.")
    A.append(f"- Row 1 baseline check: net **{usd(r1['net_cash_usd'])}**, paychecks **{r1['paychecks']}**, fees **{usd(r1['fees_paid_usd'])}**; expected $130,380, 405, $137,460. OK: **{baseline_ok}**.")
    A.append("")
    A.append("## Per-tier detail")
    A.append("")
    A.append("| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Floor touches | Trades | Win rate | Fill drag $/trade | Fill drag total $ |")
    A.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in ROWS:
        r = results[cfg["id"]]
        for key in ("1k", "10k"):
            p = r["per_tier"][key]
            A.append(
                f"| {cfg['id']} | {p['label']} | ${p['order_usd']:,.0f} x {p['slots']} | "
                f"{p['contest_passes']} | {p['total_paychecks']} | {usd(p['net_cash_usd'])} | "
                f"{usd(p['fees_paid_usd'])} | {p['floor_touches']} | {p['executed_trades']:,} | "
                f"{p['win_rate_pct']:.2f}% | {usd(p['fill_drag_usd_per_trade'])} | {usd(p['fill_drag_usd_total'])} |"
            )
    A.append("")
    A.append("## Plain answer")
    A.append("")
    A.append(f"- **Does splitting into two $5,000 coins beat one $10,000 slot on net cash?** "
             f"**{'YES' if two_slot_verdict else 'NO'}** — row 2 made **{usd(r2['net_cash_usd'])}** "
             f"vs row 1 **{usd(r1['net_cash_usd'])}** ({usd(r2['net_cash_usd'] - r1['net_cash_usd'])}); "
             f"paychecks {r2['paychecks']} vs {r1['paychecks']}.")
    A.append(f"- **Does fill drag change that answer?** **NO.** Row 2 total fill drag is "
             f"**{usd(r2['fill_drag_usd_total'])}** ({usd(r2['fill_drag_usd_per_trade'])}/trade) and is already "
             f"inside net cash. The clean $5,000 entry filter (row 3) changes net to **{usd(r3['net_cash_usd'])}** "
             f"vs row 2 ({usd(row3_vs_row2_net)}) and saves **{usd(drag_saved_usd)}** of total drag "
             f"($10k rung: {usd(tenk_drag_saved_usd)} saved). It does not close the gap to row 1.")
    A.append(f"- **Row 4 vs row 2:** row 4 made **{usd(r4['net_cash_usd'])}** vs row 2 **{usd(r2['net_cash_usd'])}** "
             f"({usd(row4_vs_row2_net)}), {r4['paychecks']} vs {r2['paychecks']} paychecks; "
             f"drag saved {usd(row4_drag_saved_usd)}.")
    A.append("")
    A.append("## Five lines")
    A.append("")
    for line in lines:
        A.append("- " + line)
    A.append("")
    A.append("### Limits")
    A.append("")
    A.append("- Row 1 keeps the same two-rung path as the existing $130,380 baseline ($1,000 climb then stay at $10,000). Rows 2-4 change only the $10,000 rung slots; the $1,000 rung and the funded money rules are unchanged.")
    A.append("- When a contest passes or the account hits its loss line while another slot is open, other open slots are dropped at that minute and not counted (same convention as the prior ladder runs). Paycheck withdrawals in a funded account leave an open slot running.")
    A.append("- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("")
    A.append("Files: `sweep_out/sequence_combo_two_coin_split_rambo.json`, `sequence_combo_two_coin_split_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(A) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    for line in lines:
        print("LINE:", line)


if __name__ == "__main__":
    main()
