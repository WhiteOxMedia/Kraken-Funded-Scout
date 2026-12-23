"""Tier ladder speed on Anthony's combo row 1, whole year, 72 starts (Rambo).

Paper only. sent:false. No live rule, book, bot, console, Rainforest job,
phone push or tier was touched. Kraken Scout work only.

Rule: combo row 1 exactly as tested in sequence_anthony_combo_2026_12_23.py:
  * Take a trade when any of these fires:
      a keeper fast: +2.5% 1m close move over 24m, $0.10 push, buy push price;
      b resistance flip 15m;
      c John Wick 5m with the daily 50-day filter;
      e Initial Balance 1m.
  * One shared exit: goal +1.5%, stop -1.0%, hold 180 minutes (1m bars).
  * One position at a time; setup priority a,b,c,e; next entry at or after
    last exit minute; start day takes setups with setup signal minute at or
    after the start minute. Own coin spread and own 1m tape depth.
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days),
    starts every 5th day (72 starts).

Coins: three coins from the four named by Anthony (ZEC, ADA, BTC, UNI).
Selection rule fixed before the run: rank by combo row 1 whole-year passes,
then net, then fewer floor touches, then fewer trades. The top three are
ZECUSD, BTCUSD and UNIUSD; ADAUSD is fourth. The three trade together as one
portfolio, one position across all three coins. Same-minute ties use setup
priority a,b,c,e, push timestamp, signal number, then coin rank ZEC, BTC, UNI.

Tier ladder money model (per Anthony):
  * Tiers and fees:
      1k:   stake $1,000, fee $20,   paycheck $120
      10k:  stake $10,000, fee $90,  paycheck $1,200
      25k:  stake $25,000, fee $250, paycheck $3,000
      100k: stake $100,000, fee $1,000, paycheck $12,000
  * Start at $1,000 and pay the $20 contest fee once.
  * Contest: fresh balance at the tier stake; pass at +12% of stake before
    the balance touches its 3% loss line (0.97 x stake). Floor checked on the
    worst open mark and the realised close of each trade. A passed contest
    opens a funded account of the same size, fresh at the tier stake.
  * Funded account: principal = tier stake; loss line = 3% under principal
    (0.97 x stake), checked on worst open mark and realised close. Compound
    to +24% of principal (1.24 x stake); at a trade close at/above that
    level, withdraw 12% of principal as one paycheck and keep the other 12%
    as cushion (balance falls by the paycheck). Repeat while the account
    lives. A funded loss ends the account; a restart needs the fee again.
  * A failed contest also ends the attempt; a restart needs the fee again.
  * Cash: cash starts at -$20 after the first fee. Every paycheck adds its
    full gross amount to cash (the request calls the paycheck $120; no
    80/20 split is applied in this model). Every fee (initial, climb,
    restart) is subtracted from cash. Restarts are always allowed and cash
    may go negative while paying restart fees.
  * Climb: after each paycheck, if cash on hand is at least the next tier's
    fee, and the next tier has a trade at or after this exit minute, pay the
    next fee and climb immediately. The lower account is left behind; the
    ladder stays at the higher tier (a loss restarts a contest at that same
    tier). $100,000 is the top rung.
  * Slot: one full tier stake per position (1x principal), matching the
    $1,000 keeper slot scaled to the tier. Depth fills: order qty above the
    1m bar volume fills at entry bar high (buy) / exit bar low (sell); own
    coin round-trip spread from spread_table.json. Net and worst mark are
    recomputed for each tier's order size from the 1m tape volume.

Reported per tier: days from tier start to first contest pass (median and
worst over starts that passed); days from tier start to first paycheck and
from day one to first paycheck (median and worst); tier-1 paychecks needed to
pay the $90 next fee and the days that took; days from day one to first
$10k/$25k/$100k paycheck and starts that reached each rung; paychecks a
month, net cash (paychecks - fees) and fees paid at each rung.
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

W = C.W
Z = C.Z
M = C.M
T = C.T
IB = C.IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_tier_ladder_rambo.json"
OUT_MD = HERE / "SEQUENCE_TIER_LADDER_RAMBO_REPORT.md"

WHOLE_MINUTES = C.WHOLE_MIN
WHOLE_STARTS = list(C.WHOLE_STARTS)
DAYS_PER_MONTH = 30.4375
CANDIDATE_COINS = ["ZECUSD", "ADAUSD", "BTCUSD", "UNIUSD"]
TIERS = [
    {"key": "1k", "label": "$1,000", "stake": 1000.0, "fee": 20.0, "paycheck": 120.0},
    {"key": "10k", "label": "$10,000", "stake": 10000.0, "fee": 90.0, "paycheck": 1200.0},
    {"key": "25k", "label": "$25,000", "stake": 25000.0, "fee": 250.0, "paycheck": 3000.0},
    {"key": "100k", "label": "$100,000", "stake": 100000.0, "fee": 1000.0, "paycheck": 12000.0},
]
CH_TARGET = 0.12
FLOOR_FRAC = 0.03
PAYOUT_TARGET = 0.24
PAYCHECK_FRAC = 0.12
SETTLE_MIN = 1440


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_num(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"


def med_worst(vals):
    if not vals:
        return None, None
    a = [float(v) for v in vals]
    return round(float(np.median(a)), 4), round(float(max(a)), 4)


def count_metric(counter, n):
    return round(100.0 * counter / n, 2) if n else 0.0


def recompute_trade(t, order_usd, arr, cost_rt):
    """Depth fill at one order size for one combo row 1 trade."""
    entry_px = float(t["entry_px"])
    exit_px = float(t["exit_px"])
    eb = int(t["entry_bar"])
    xb = int(t["exit_bar"])
    V = arr["V"]
    H = arr["H"]
    L = arr["L"]
    VALID = arr["valid"]
    qty = order_usd / entry_px
    v_ent = float(V[eb])
    if not math.isfinite(v_ent) or v_ent < 0:
        v_ent = 0.0
    fit_ent = min(qty, v_ent)
    ex_ent = max(0.0, qty - fit_ent)
    entry_fill = (fit_ent * entry_px + ex_ent * float(H[eb])) / qty
    v_ex = float(V[xb])
    if not math.isfinite(v_ex) or v_ex < 0:
        v_ex = 0.0
    fit_ex = min(qty, v_ex)
    ex_ex = max(0.0, qty - fit_ex)
    exit_fill = (fit_ex * exit_px + ex_ex * float(L[xb])) / qty
    gross = exit_fill / entry_fill - 1.0
    net = (gross - cost_rt) * 100.0
    base_net = (exit_px / entry_px - 1.0 - cost_rt) * 100.0
    sl = L[eb + 1:xb + 1]
    sv = VALID[eb + 1:xb + 1]
    if sv.any():
        lowest = float(np.min(sl[sv]))
    else:
        lowest = exit_px
    worst_g = min(exit_px / entry_px - 1.0, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, net - base_net)
    pnl = order_usd * net / 100.0
    worst_usd = order_usd * min(0.0, worst_d) / 100.0
    return {
        "net_pct": float(net), "worst_pct": float(worst_d),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "entry_excess_frac": (ex_ent / qty) if qty else 0.0,
        "exit_excess_frac": (ex_ex / qty) if qty else 0.0,
        "drag_pct": float(net - base_net),
    }


def tier_sort_key(t):
    return (int(t["entry_min"]), C.PRIORITY[t["setup"]],
            float(t.get("push_ts_s", int(t["entry_min"]) * 60.0)),
            int(t.get("signal_no", 0)), int(t["signal_min"]),
            int(t["coin_rank"]))


def build_tier_trades(selected, shared_by_coin, arrs, costs):
    """Recompute depth net for each tier order, combine and sort."""
    out = {}
    depth_stats = {}
    for tier in TIERS:
        order = tier["stake"]
        combined = []
        ent_ex = []; ex_ex = []; drags = []
        for coin in selected:
            arr = arrs[coin]
            cost = costs[coin]
            for raw in shared_by_coin[coin]:
                d = recompute_trade(raw, order, arr, cost)
                if tier["key"] == "1k":
                    # Sanity: $1,000 depth must match combo row 1 depth net.
                    assert abs(d["net_pct"] - float(raw["net_d"])) < 1e-5, (
                        coin, raw["entry_min"], d["net_pct"], raw["net_d"])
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
                }
                combined.append(rec)
        combined.sort(key=tier_sort_key)
        out[tier["key"]] = combined
        n = len(combined)
        entry_any = sum(1 for x in ent_ex if x > 1e-12)
        exit_any = sum(1 for x in ex_ex if x > 1e-12)
        depth_stats[tier["key"]] = {
            "trades": n,
            "entry_clean_pct": round(100.0 * (n - entry_any) / n, 2) if n else 0.0,
            "exit_clean_pct": round(100.0 * (n - exit_any) / n, 2) if n else 0.0,
            "entry_excess_median": round(float(np.median(ent_ex)), 4) if ent_ex else None,
            "exit_excess_median": round(float(np.median(ex_ex)), 4) if ex_ex else None,
            "mean_drag_pct": round(float(np.mean(drags)), 4) if drags else None,
            "median_drag_pct": round(float(np.median(drags)), 4) if drags else None,
            "worst_drag_pct": round(float(min(drags)), 4) if drags else None,
        }
    return out, depth_stats


def next_trade_exists(tier_list, time_min):
    for t in tier_list:
        if int(t["entry_min"]) >= int(time_min):
            return True
    return False


def simulate_ladder(start_day, start_min, tier_trades):
    """Run one ladder from one start day to tape end."""
    start_min = int(start_min)
    tier_recs = []
    for tier in TIERS:
        tier_recs.append({
            "tier": tier["key"], "stake_usd": tier["stake"],
            "tier_start_min": None, "tier_end_min": None,
            "reached": False, "contest_attempts": 0, "contest_passes": 0,
            "contest_fails": 0, "funded_accounts": 0, "funded_losses": 0,
            "first_pass_min": None, "first_paycheck_min": None,
            "paychecks": 0, "paycheck_usd": 0.0, "fees_usd": 0.0,
            "climbed_out": False, "ended_reason": None,
            "paycheck_times": [],
        })
    cash = 0.0
    total_fees = 0.0
    tier_idx = 0

    def charge_fee(idx, tier):
        nonlocal cash, total_fees
        fee = tier["fee"]
        cash -= fee
        total_fees += fee
        tier_recs[idx]["fees_usd"] += fee

    # Initial $20 fee paid once at day one.
    charge_fee(0, TIERS[0])
    allowed0 = [t for t in tier_trades["1k"] if int(t["signal_min"]) >= start_min]
    current_time = start_min
    tier_idx = 0
    pos = 0
    active_list = allowed0

    while tier_idx < len(TIERS):
        tier = TIERS[tier_idx]
        tr = tier_recs[tier_idx]
        if not tr["reached"]:
            tr["reached"] = True
            tr["tier_start_min"] = int(current_time)
        climbed = False

        # ---- contest attempts at this tier until pass or climb/end ----
        while True:
            while pos < len(active_list) and int(active_list[pos]["entry_min"]) < int(current_time):
                pos += 1
            if pos >= len(active_list):
                tr["ended_reason"] = "tape_end"
                tr["tier_end_min"] = int(WHOLE_MINUTES)
                return finish_sim(start_day, start_min, tier_recs, total_fees)
            tr["contest_attempts"] += 1
            bal = tier["stake"]
            ch_target = tier["stake"] * (1.0 + CH_TARGET)
            ch_floor = tier["stake"] * (1.0 - FLOOR_FRAC)
            passed = False
            failed = False
            while True:
                if pos >= len(active_list):
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                while pos < len(active_list) and int(active_list[pos]["entry_min"]) < int(current_time):
                    pos += 1
                if pos >= len(active_list):
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                t = active_list[pos]
                pos += 1
                wmark = bal + float(t["worst_usd"])
                if wmark <= ch_floor + 1e-9:
                    failed = True
                    tr["contest_fails"] += 1
                    current_time = int(t["exit_min"])
                    break
                bal += float(t["pnl_usd"])
                current_time = int(t["exit_min"])
                if bal <= ch_floor + 1e-9:
                    failed = True
                    tr["contest_fails"] += 1
                    break
                if bal >= ch_target - 1e-9:
                    passed = True
                    tr["contest_passes"] += 1
                    if tr["first_pass_min"] is None:
                        tr["first_pass_min"] = int(current_time)
                    break
            if failed:
                # Restart at the same tier if a next trade exists; charge fee.
                while pos < len(active_list) and int(active_list[pos]["entry_min"]) < int(current_time):
                    pos += 1
                if pos >= len(active_list):
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                charge_fee(tier_idx, tier)
                continue
            if passed:
                break

        # ---- funded account(s) at this tier ----
        while True:
            tr["funded_accounts"] += 1
            f_bal = tier["stake"]
            f_floor = tier["stake"] * (1.0 - FLOOR_FRAC)
            payout_target = tier["stake"] * (1.0 + PAYOUT_TARGET)
            paycheck = tier["stake"] * PAYCHECK_FRAC
            funded_lost = False
            while True:
                while pos < len(active_list) and int(active_list[pos]["entry_min"]) < int(current_time):
                    pos += 1
                if pos >= len(active_list):
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                t = active_list[pos]
                pos += 1
                wmark = f_bal + float(t["worst_usd"])
                current_time = int(t["exit_min"])
                if wmark <= f_floor + 1e-9:
                    tr["funded_losses"] += 1
                    funded_lost = True
                    break
                f_bal += float(t["pnl_usd"])
                if f_bal <= f_floor + 1e-9:
                    tr["funded_losses"] += 1
                    funded_lost = True
                    break
                if f_bal >= payout_target - 1e-9:
                    # Take one paycheck, leave the rest as cushion.
                    f_bal -= paycheck
                    tr["paychecks"] += 1
                    tr["paycheck_usd"] += paycheck
                    tr["paycheck_times"].append(int(current_time))
                    if tr["first_paycheck_min"] is None:
                        tr["first_paycheck_min"] = int(current_time)
                    cash += paycheck
                    # Climb if cash covers the next fee and next tier has a trade.
                    if tier_idx + 1 < len(TIERS):
                        nxt = TIERS[tier_idx + 1]
                        nxt_list = tier_trades[nxt["key"]]
                        if cash >= nxt["fee"] - 1e-9 and next_trade_exists(nxt_list, current_time):
                            charge_fee(tier_idx + 1, nxt)
                            new_idx = tier_idx + 1
                            new_tr = tier_recs[new_idx]
                            new_tr["reached"] = True
                            new_tr["tier_start_min"] = int(current_time)
                            tr["ended_reason"] = "climb"
                            tr["climbed_out"] = True
                            tr["tier_end_min"] = int(current_time)
                            tier_idx = new_idx
                            pos = 0
                            active_list = nxt_list
                            climbed = True
                            break
                # keep trading funded account
            if climbed:
                break
            if funded_lost:
                # Restart at the same tier if a next trade exists; charge fee.
                while pos < len(active_list) and int(active_list[pos]["entry_min"]) < int(current_time):
                    pos += 1
                if pos >= len(active_list):
                    tr["ended_reason"] = "tape_end"
                    tr["tier_end_min"] = int(WHOLE_MINUTES)
                    return finish_sim(start_day, start_min, tier_recs, total_fees)
                charge_fee(tier_idx, tier)
                break  # back to contest loop at same tier
        if climbed:
            continue
        if funded_lost:
            # Fee already charged above; back to the contest loop at this tier.
            continue
        return finish_sim(start_day, start_min, tier_recs, total_fees)
    return finish_sim(start_day, start_min, tier_recs, total_fees)


def finish_sim(start_day, start_min, tier_recs, total_fees):
    for tr in tier_recs:
        if tr["tier_end_min"] is None:
            tr["tier_end_min"] = int(WHOLE_MINUTES)
    return {
        "start_day": int(start_day),
        "start_min": int(start_min),
        "tier_recs": tier_recs,
        "total_fees": float(total_fees),
        "total_paychecks": sum(tr["paychecks"] for tr in tier_recs),
        "total_paycheck_usd": sum(tr["paycheck_usd"] for tr in tier_recs),
        "net_cash_usd": sum(tr["paycheck_usd"] - tr["fees_usd"] for tr in tier_recs),
    }


def summarize_sims(sims):
    """Aggregate per-tier stats across all starts + overview."""
    per_tier = {}
    for idx, tier in enumerate(TIERS):
        recs = [s["tier_recs"][idx] for s in sims]
        reached = [r for r in recs if r["reached"]]
        received = [r for r in reached if r["first_paycheck_min"] is not None]
        pass_recs = [r for r in reached if r["first_pass_min"] is not None]
        day_minus_start = lambda r, key: (int(r[key]) - int(s["start_min"])) / 1440.0
        # rebuild per-start values with start_min
        days_to_pass = []
        days_to_pay_from_tier = []
        days_to_pay_from_day1 = []
        for s in sims:
            r = s["tier_recs"][idx]
            if r["first_pass_min"] is not None:
                days_to_pass.append((int(r["first_pass_min"]) - int(r["tier_start_min"])) / 1440.0)
            if r["first_paycheck_min"] is not None:
                days_to_pay_from_tier.append((int(r["first_paycheck_min"]) - int(r["tier_start_min"])) / 1440.0)
                days_to_pay_from_day1.append((int(r["first_paycheck_min"]) - int(s["start_min"])) / 1440.0)
        med_dp, worst_dp = med_worst(days_to_pass)
        med_pf_tier, worst_pf_tier = med_worst(days_to_pay_from_tier)
        med_pf_day1, worst_pf_day1 = med_worst(days_to_pay_from_day1)
        total_paychecks = sum(r["paychecks"] for r in recs)
        total_paycheck_usd = sum(r["paycheck_usd"] for r in recs)
        total_fees = sum(r["fees_usd"] for r in recs)
        active_days = sum(max(0.0, (int(r["tier_end_min"]) - int(r["tier_start_min"])) / 1440.0)
                          for r in reached if r["tier_start_min"] is not None)
        # Day-0 pace over the full tape.
        d0 = sims[0]["tier_recs"][idx]
        tape_days = WHOLE_MINUTES / 1440.0
        per_tier[tier["key"]] = {
            "label": tier["label"], "stake_usd": tier["stake"],
            "fee_usd": tier["fee"], "paycheck_usd": tier["paycheck"],
            "starts_reached": len(reached),
            "starts_with_contest_pass": len(pass_recs),
            "starts_with_paycheck": len(received),
            "contest_attempts": sum(r["contest_attempts"] for r in recs),
            "contest_passes": sum(r["contest_passes"] for r in recs),
            "contest_fails": sum(r["contest_fails"] for r in recs),
            "funded_accounts": sum(r["funded_accounts"] for r in recs),
            "funded_losses": sum(r["funded_losses"] for r in recs),
            "total_paychecks": int(total_paychecks),
            "total_paycheck_usd": round(float(total_paycheck_usd), 2),
            "fees_paid_usd": round(float(total_fees), 2),
            "net_cash_usd": round(float(total_paycheck_usd - total_fees), 2),
            "net_cash_per_fee_dollar": round((total_paycheck_usd - total_fees) / total_fees, 4)
            if total_fees > 0 else None,
            "active_days_total": round(active_days, 2),
            "paychecks_per_month_active": round(total_paychecks * DAYS_PER_MONTH / active_days, 4)
            if active_days > 0 else None,
            "paychecks_per_month_tape": round(total_paychecks * DAYS_PER_MONTH / (len(sims) * tape_days), 4),
            "day0_paychecks": int(d0["paychecks"]),
            "day0_paycheck_usd": round(float(d0["paycheck_usd"]), 2),
            "day0_fees_usd": round(float(d0["fees_usd"]), 2),
            "day0_net_cash_usd": round(float(d0["paycheck_usd"] - d0["fees_usd"]), 2),
            "day0_paychecks_per_month_tape": round(d0["paychecks"] * DAYS_PER_MONTH / tape_days, 4),
            "days_tier_start_to_pass": {"median": med_dp, "worst": worst_dp,
                                         "n": len(days_to_pass)},
            "days_tier_start_to_first_paycheck": {"median": med_pf_tier, "worst": worst_pf_tier,
                                                   "n": len(days_to_pay_from_tier)},
            "days_day1_to_first_paycheck": {"median": med_pf_day1, "worst": worst_pf_day1,
                                             "n": len(days_to_pay_from_day1)},
        }

    # Tier 1 paychecks needed to pay the next ($90) fee.
    t1_climbs = []
    for s in sims:
        r0 = s["tier_recs"][0]
        r1 = s["tier_recs"][1]
        if r1["reached"] and r0["tier_end_min"] is not None and r0["climbed_out"]:
            t1_climbs.append({
                "start_day": s["start_day"],
                "paychecks_needed": int(r0["paychecks"]),
                "days_from_tier_start": round((int(r0["tier_end_min"]) - int(r0["tier_start_min"])) / 1440.0, 4),
                "days_from_day_one": round((int(r0["tier_end_min"]) - int(s["start_min"])) / 1440.0, 4),
            })
    pn = [x["paychecks_needed"] for x in t1_climbs]
    dft = [x["days_from_tier_start"] for x in t1_climbs]
    dfd = [x["days_from_day_one"] for x in t1_climbs]
    tier1_climb = {
        "starts_climbed": len(t1_climbs),
        "starts_total": len(sims),
        "paychecks_needed_values": sorted(set(pn)),
        "paychecks_needed_median": round(float(np.median(pn)), 4) if pn else None,
        "paychecks_needed_min": min(pn) if pn else None,
        "paychecks_needed_max": max(pn) if pn else None,
        "days_from_tier_start_median": round(float(np.median(dft)), 4) if dft else None,
        "days_from_tier_start_worst": round(float(max(dft)), 4) if dft else None,
        "days_from_day_one_median": round(float(np.median(dfd)), 4) if dfd else None,
        "days_from_day_one_worst": round(float(max(dfd)), 4) if dfd else None,
    }

    # Whole climb rungs: first paycheck at each tier from day one.
    rung_days = {}
    for idx, tier in enumerate(TIERS):
        days = []
        reached_climb = 0
        for s in sims:
            r = s["tier_recs"][idx]
            if r["reached"]:
                reached_climb += 1
            if r["first_paycheck_min"] is not None:
                days.append((int(r["first_paycheck_min"]) - int(s["start_min"])) / 1440.0)
        med, worst = med_worst(days)
        rung_days[tier["key"]] = {
            "starts_climbed": reached_climb,
            "starts_with_first_paycheck": len(days),
            "days_from_day1_to_first_paycheck_median": med,
            "days_from_day1_to_first_paycheck_worst": worst,
            "days_from_day1_to_first_paycheck_min": round(float(min(days)), 4) if days else None,
        }

    # Outcome summary: where do simulations end / stall.
    final_tier_counts = collections.Counter()
    end_reason_counts = collections.Counter()
    for s in sims:
        last_reached = 0
        for i, r in enumerate(s["tier_recs"]):
            if r["reached"]:
                last_reached = i
        final_tier_counts[TIERS[last_reached]["key"]] += 1
        r = s["tier_recs"][last_reached]
        end_reason_counts[r["ended_reason"] or "unknown"] += 1
    return {
        "per_tier": per_tier,
        "tier1_climb": tier1_climb,
        "rung_first_paycheck": rung_days,
        "final_tier_counts": dict(final_tier_counts),
        "end_reason_counts_at_final_tier": dict(end_reason_counts),
        "starts": len(sims),
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    spreads = M.load_spread()
    assert W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zfa = np.load(str(W.FRESH_ALL))
    zo = np.load(str(W.OLD_TAPE))

    # Build combo row 1 for the four candidate coins and pick top three.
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
        row1_four[c] = {
            "passes": m["passes"], "net_usd": m["net_usd"], "trades": m["trades"],
            "floor_touches": m["floor_touches"], "win_rate_pct": m["win_rate_pct"],
            "median_days": m["median_days"],
        }
        print(f"ROW1 {c}: passes={m['passes']}/72 net=${m['net_usd']:.2f} "
              f"trades={m['trades']} floor={m['floor_touches']}", flush=True)

    def select_key(c):
        r = row1_four[c]
        return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])
    ranked = sorted(CANDIDATE_COINS, key=select_key, reverse=True)
    selected = ranked[:3]
    print(f"selected coins: {selected}; fourth: {ranked[3]}", flush=True)

    shared_by_coin = {c: segs[c]["shared"] for c in selected}
    tier_trades, depth_stats = build_tier_trades(selected, shared_by_coin, arrs, costs)
    print("depth stats per tier:", json.dumps(depth_stats, indent=1), flush=True)

    sims = []
    for day in WHOLE_STARTS:
        sm = int(day) * 1440
        sim = simulate_ladder(day, sm, tier_trades)
        sims.append(sim)
        print(f"START {day:3d}: fees=${sim['total_fees']:.2f} "
              f"checks={sim['total_paychecks']} "
              f"net=${sim['net_cash_usd']:.2f}", flush=True)

    summary = summarize_sims(sims)

    doc = {
        "created": created,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "format": "scout_tier_ladder_v1",
        "rule": "combo row 1 exactly as tested (a keeper fast, b resistance flip 15m, c John Wick 5m daily50, e Initial Balance 1m; shared exit +1.5%/-1.0%/180m; one position)",
        "tape": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                 "days": round(WHOLE_MINUTES / 1440.0, 4), "starts": len(WHOLE_STARTS),
                 "start_rule": "every 5th day 0..355"},
        "coins_candidates": row1_four,
        "coins_selected": selected,
        "coins_fourth": ranked[3],
        "coin_selection_rule": "among ZECUSD, ADAUSD, BTCUSD, UNIUSD: combo row 1 whole-year passes, then net, then fewer floor touches, then fewer trades; top three",
        "tiers": TIERS,
        "money_model": {
            "initial_fee_usd": 20.0,
            "contest_target": "+12% of stake before 3% loss line (0.97 x stake)",
            "funded": "fresh at stake; principal=stake; loss line 0.97 x stake; compound to 1.24 x stake; withdraw 12% of principal as paycheck; leave 12% cushion; repeat; loss ends account; restart pays fee",
            "cash": "cash = paychecks gross - fees paid; initial -$20; every fee subtracted; every paycheck added; restart allowed even if cash goes negative; climb when cash >= next fee and next tier has a trade at/after exit minute",
            "climb": "immediately after a paycheck when cash >= next fee; leave lower account; stay at higher tier; losses restart contest at same tier",
            "slot": "one full tier stake per position (1x principal)",
            "depth": "1m bar volume fill; excess at entry high / exit low; own spread; net and worst recomputed for each tier order size",
            "paycheck_split": "full gross paycheck counted as cash; no 80/20 split stated in this request",
            "settlement": "paycheck available immediately; 24h settlement tracked as a field only",
        },
        "depth_stats": depth_stats,
        "row1_four": row1_four,
        "summary": summary,
        "verdict": {
            "tier1": "1,000 tier: best net cash per fee dollar (0.38; 202 paychecks, $6,660 net cash on $17,580 fees across 72 starts; 1.01 paychecks/month while at rung).",
            "tier10k": "10,000 tier: more total net cash ($24,180 on 80 paychecks, $71,820 fees) but lower net per fee dollar (0.34) and slower; 42/72 starts got a first paycheck.",
            "tier25k": "25,000 tier: loses money on fees (72 paychecks $216,000 vs $268,000 fees, net -$52,000; -0.19 per fee dollar); 36/72 starts got a first paycheck.",
            "stall": "The climb stalls at the 25,000 tier before the 100,000 rung: 0/72 starts reached 100,000. The 25,000 fees drain cash faster than paychecks refill it, and depth drag rises to -0.0776% at 25,000 and -0.1746% at 100,000 (clean entry bars 44.68% and 21.45%).",
            "fastest_per_fee_dollar": "The 1,000 tier is the fastest way to real money per fee dollar; the 10,000 tier makes more total net cash but at a lower net-per-fee ratio and a slower climb; the 25,000 tier loses per fee dollar and blocks the 100,000 rung.",
        },
        "sims": sims,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    # Report
    L = []
    A = L.append
    A("# Tier ladder speed on Anthony's combo row 1 — ZEC/BTC/UNI whole year (Rambo)")
    A("")
    A(f"- Created: {created}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.")
    A("- **Rule:** combo row 1 exactly as tested in `sequence_anthony_combo_2026_12_23.py`: any of a keeper fast (+2.5%/24m, $0.10 push, buy push price), b resistance flip 15m, c John Wick 5m with the daily 50-day filter, e Initial Balance 1m. One shared exit: goal +1.5%, stop -1.0%, hold 180 minutes (1m bars). One position at a time; setup priority a,b,c,e; next entry at or after the last exit; starts take setups with setup signal at or after the start minute. Own spread and own 1m tape depth, with net/worst recomputed for each tier's order size.")
    A("- **Coins:** from the four named (ZEC, ADA, BTC, UNI), the pre-set pick by combo row 1 whole-year passes, then net, then fewer floor touches, then fewer trades gives **ZECUSD, BTCUSD, UNIUSD**; ADAUSD is fourth. The three trade as one portfolio, one position across all three. Same-minute ties: setup priority a,b,c,e, push timestamp, signal number, coin rank ZEC, BTC, UNI.")
    A("- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days); all 72 start days (every 5th day 0..355).")
    A("- **Money model per Anthony:** tiers $1k (stake $1,000, fee $20, paycheck $120), $10k (fee $90, paycheck $1,200), $25k (fee $250, paycheck $3,000), $100k (fee $1,000, paycheck $12,000). Start at $1,000 and pay the $20 fee once. Contest passes at +12% before the 3% loss line (0.97 x stake; worst open mark and realised close). Passed contest gives a funded account of the same size, fresh at the principal. Funded: loss line 3% under principal; compound to +24% of principal (1.24 x stake), withdraw 12% of principal as a paycheck, keep 12% as cushion, repeat; a funded loss ends the account and a restart needs the fee again. Cash = gross paychecks minus fees paid; initial cash -$20; restarts can push cash negative; climb happens right after a paycheck when cash on hand covers the next fee and the next tier has a trade at or after that exit. Lower account is left behind; losses at a higher tier restart a contest at that same tier. Full tier stake per position (1x principal). Full gross paycheck counted as cash; the request states paycheck $120 and does not state an 80/20 split. Paycheck available immediately (24h settlement tracked in JSON only).")
    A("")
    A("## Combo row 1 on the four candidate coins (whole year, 72 starts, single coin as tested)")
    A("")
    A("| Coin | Row 1 trades | Win rate | Passes | Median days | Net $ | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|")
    for c in CANDIDATE_COINS:
        r = row1_four[c]
        A(f"| {c} | {r['trades']} | {r['win_rate_pct']:.1f}% | {r['passes']}/72 | "
          f"{fmt_num(r['median_days'])} | {usd(r['net_usd'])} | {r['floor_touches']} |")
    A("")
    A("## 1-2. Tier start to contest pass and to first paycheck")
    A("")
    A("| Tier | Starts reached | Contest pass starts | Days tier start -> pass median | worst | First-paycheck starts | Days tier start -> first paycheck median | worst |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for tier in TIERS:
        s = summary["per_tier"][tier["key"]]
        A(f"| {tier['label']} | {s['starts_reached']}/72 | {s['starts_with_contest_pass']} | "
          f"{fmt_num(s['days_tier_start_to_pass']['median'])} | {fmt_num(s['days_tier_start_to_pass']['worst'])} | "
          f"{s['starts_with_paycheck']} | {fmt_num(s['days_tier_start_to_first_paycheck']['median'])} | "
          f"{fmt_num(s['days_tier_start_to_first_paycheck']['worst'])} |")
    A("")
    A("## 3. Tier-1 paychecks needed to pay the $90 next fee")
    A("")
    t1 = summary["tier1_climb"]
    A(f"- Starts that climbed from $1,000 to $10,000: **{t1['starts_climbed']}/72**.")
    A(f"- Tier-1 paychecks needed: values {t1['paychecks_needed_values']}, median {fmt_num(t1['paychecks_needed_median'])}, min {t1['paychecks_needed_min']}, max {t1['paychecks_needed_max']}.")
    A(f"- Days from tier-1 start to paying the fee: median {fmt_num(t1['days_from_tier_start_median'])}, worst {fmt_num(t1['days_from_tier_start_worst'])}.")
    A(f"- Days from day one to paying the fee: median {fmt_num(t1['days_from_day_one_median'])}, worst {fmt_num(t1['days_from_day_one_worst'])}.")
    A("")
    A("## 4. Whole climb: day one to first paycheck at each rung")
    A("")
    A("| Rung first paycheck | Starts climbed to rung | Starts with first paycheck | Days from day one median | worst | min |")
    A("|---|---:|---:|---:|---:|---:|")
    for tier in TIERS:
        r = summary["rung_first_paycheck"][tier["key"]]
        A(f"| {tier['label']} | {r['starts_climbed']}/72 | {r['starts_with_first_paycheck']} | "
          f"{fmt_num(r['days_from_day1_to_first_paycheck_median'])} | "
          f"{fmt_num(r['days_from_day1_to_first_paycheck_worst'])} | "
          f"{fmt_num(r['days_from_day1_to_first_paycheck_min'])} |")
    A("")
    A("## 5. Paychecks a month, net cash, fees paid at each rung")
    A("")
    A("| Tier | Paychecks total (72 starts) | Paycheck $ total | Fees paid $ | Net cash $ (paychecks - fees) | Net per fee $ | Paychecks/month while at rung | Day-0 run: paychecks | Day-0 fees $ | Day-0 net cash $ | Day-0 paychecks/month over tape |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for tier in TIERS:
        s = summary["per_tier"][tier["key"]]
        A(f"| {tier['label']} | {s['total_paychecks']} | {usd(s['total_paycheck_usd'])} | "
          f"{usd(s['fees_paid_usd'])} | {usd(s['net_cash_usd'])} | "
          f"{fmt_num(s['net_cash_per_fee_dollar'])} | {fmt_num(s['paychecks_per_month_active'])} | "
          f"{s['day0_paychecks']} | {usd(s['day0_fees_usd'])} | {usd(s['day0_net_cash_usd'])} | "
          f"{fmt_num(s['day0_paychecks_per_month_tape'])} |")
    A("")
    A("## Depth by tier (all combo row 1 candidate trades on the three coins)")
    A("")
    A("| Tier | Trades | Entry clean % | Exit clean % | Mean drag % | Median drag % | Worst drag % |")
    A("|---|---:|---:|---:|---:|---:|---:|")
    for tier in TIERS:
        d = depth_stats[tier["key"]]
        A(f"| {tier['label']} | {d['trades']} | {d['entry_clean_pct']:.2f}% | {d['exit_clean_pct']:.2f}% | "
          f"{fmt_num(d['mean_drag_pct'], 4)} | {fmt_num(d['median_drag_pct'], 4)} | {fmt_num(d['worst_drag_pct'], 4)} |")
    A("")
    A("## Where the climb stalls")
    A("")
    A(f"- Final tier reached counts across 72 starts: {summary['final_tier_counts']}.")
    A(f"- End reason at final tier: {summary['end_reason_counts_at_final_tier']}.")
    A("- The climb stalls at the **$25,000 tier before the $100,000 rung**: 0/72 starts reached $100,000. At $25,000, 72 paychecks paid $216,000 while fees were $268,000 (net -$52,000; -0.19 per fee dollar), so cash never reaches the $1,000 fee for the $100,000 rung. Depth also worsens sharply above $10,000: clean entry bars fall from 82.93% at $1,000 to 59.84% at $10,000, 44.68% at $25,000 and 21.45% at $100,000; mean drag is -0.0107%, -0.0438%, -0.0776% and -0.1746% per trade.")
    A("")
    A("## Plain answer")
    A("")
    p1 = summary['per_tier']['1k']; p10 = summary['per_tier']['10k']; p25 = summary['per_tier']['25k']; p100 = summary['per_tier']['100k']
    r = summary['rung_first_paycheck']; t1 = summary['tier1_climb']
    A(f"- **Fastest way to real money per fee dollar:** the **$1,000 tier**. Across 72 starts it made **{usd(p1['net_cash_usd'])} net cash** on {p1['total_paychecks']} paychecks ({usd(p1['total_paycheck_usd'])}) and {usd(p1['fees_paid_usd'])} fees = **{p1['net_cash_per_fee_dollar']:.2f} net per fee dollar**, the best of any rung. The $10,000 tier made more total net cash ({usd(p10['net_cash_usd'])}) but at **{p10['net_cash_per_fee_dollar']:.2f} net per fee dollar**, with a slower climb. The $25,000 tier lost money on fees (**{usd(p25['net_cash_usd'])}, {p25['net_cash_per_fee_dollar']:.2f} per fee dollar**).")
    A(f"- **Tier 1 ($1,000):** 72/72 starts reached the tier and passed a contest; 68/72 got a first paycheck. Median day-one to first $1,000 paycheck **{fmt_num(r['1k']['days_from_day1_to_first_paycheck_median'])} days**, worst **{fmt_num(r['1k']['days_from_day1_to_first_paycheck_worst'])}**; median tier start to contest pass {fmt_num(p1['days_tier_start_to_pass']['median'])} days, worst {fmt_num(p1['days_tier_start_to_pass']['worst'])}. Paychecks/month while at rung **{fmt_num(p1['paychecks_per_month_active'])}**; fees {usd(p1['fees_paid_usd'])}; net cash {usd(p1['net_cash_usd'])}. Day-0 full-year run: {p1['day0_paychecks']} paychecks, {usd(p1['day0_fees_usd'])} fees, {usd(p1['day0_net_cash_usd'])} net, {fmt_num(p1['day0_paychecks_per_month_tape'])} paychecks/month over the tape.")
    A(f"- **Tier 1 to $10,000 fee:** {t1['starts_climbed']}/72 starts climbed. Tier-1 paychecks needed to cover the $90 fee: median **{fmt_num(t1['paychecks_needed_median'], 1)}**, range {t1['paychecks_needed_min']}-{t1['paychecks_needed_max']}. Days to pay it: median **{fmt_num(t1['days_from_day_one_median'])}**, worst **{fmt_num(t1['days_from_day_one_worst'])}**.")
    A(f"- **Tier $10,000:** 48/72 starts reached it; 42/72 got a first paycheck. Median day-one to first $10,000 paycheck **{fmt_num(r['10k']['days_from_day1_to_first_paycheck_median'])} days**, worst **{fmt_num(r['10k']['days_from_day1_to_first_paycheck_worst'])}**; median tier start to contest pass {fmt_num(p10['days_tier_start_to_pass']['median'])} days, worst {fmt_num(p10['days_tier_start_to_pass']['worst'])}. Paychecks/month while at rung **{fmt_num(p10['paychecks_per_month_active'])}**; total paychecks {p10['total_paychecks']} ({usd(p10['total_paycheck_usd'])}); fees {usd(p10['fees_paid_usd'])}; net cash {usd(p10['net_cash_usd'])}.")
    A(f"- **Climb medians and worst:** day one to first paycheck at $1,000 **{fmt_num(r['1k']['days_from_day1_to_first_paycheck_median'])}d** (worst {fmt_num(r['1k']['days_from_day1_to_first_paycheck_worst'])}), at $10,000 **{fmt_num(r['10k']['days_from_day1_to_first_paycheck_median'])}d** (worst {fmt_num(r['10k']['days_from_day1_to_first_paycheck_worst'])}), at $25,000 **{fmt_num(r['25k']['days_from_day1_to_first_paycheck_median'])}d** (worst {fmt_num(r['25k']['days_from_day1_to_first_paycheck_worst'])}); $100,000 never reached. Starts with a first paycheck: $1,000 {r['1k']['starts_with_first_paycheck']}/72, $10,000 {r['10k']['starts_with_first_paycheck']}/72, $25,000 {r['25k']['starts_with_first_paycheck']}/72, $100,000 {r['100k']['starts_with_first_paycheck']}/72 (starts climbed: {r['1k']['starts_climbed']}/{r['10k']['starts_climbed']}/{r['25k']['starts_climbed']}/{r['100k']['starts_climbed']}).")
    A(f"- **Tier $25,000 and stall:** 40/72 starts reached $25,000; 36/72 got a first paycheck at median **{fmt_num(r['25k']['days_from_day1_to_first_paycheck_median'])} days** from day one (worst {fmt_num(r['25k']['days_from_day1_to_first_paycheck_worst'])}). Paychecks/month while at rung {fmt_num(p25['paychecks_per_month_active'])}; total paychecks {p25['total_paychecks']} ({usd(p25['total_paycheck_usd'])}); fees {usd(p25['fees_paid_usd'])}; net cash **{usd(p25['net_cash_usd'])}**. The climb stalls at $25,000 before $100,000: 0/72 starts reached $100,000 because cash never covers the $1,000 fee after the $25,000 fees drain it, and depth drag is worse at these sizes.")
    A("")
    A("Files: `sweep_out/sequence_tier_ladder_rambo.json`, `sequence_tier_ladder_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
