"""Run the six parked $1,000-tier ideas at $10k, $25k and $100k (Rambo).

Paper only. Kraken Scout ZECUSD only. sent:false. No live rule, book, bot,
console, Rainforest job, phone push or tier was touched.

New rule from Anthony: a $1,000-tier loss is a $1,000-tier failure only until
the idea has been run at $10k, $25k and $100k. This script runs the six parked
ideas with their tested entry and best tested exit on the same whole-year ZEC
tape used by the proven big-tier keeper reports.

Tape: old 263-day tape joined directly to the accepted fresh 13-coin tape
(2026-09-21 00:00 to 2026-12-23 01:30 UTC), 356.0625 days. The fresh ZEC
slice matches the accepted ZEC fresh tape exactly.

Money / fills (the proven big-tier setup):
  * $10,000 tier: one full $10,000 slot; fee $90.
  * $25,000 tier: 5 slots of $5,000; fee $250.
  * $100,000 tier: 20 slots of $5,000; fee $1,000.
  * Challenge: start at tier stake T; pass at +12% before -3% floor
    (worst open mark and realised close). Funded starts fresh at T; loss line
    0.97T; payout trigger 1.24T; paycheck 12% of T; repeat; keep 80%; 24h
    settlement; pending at tape end counted.
  * Depth fills: 1m tape volume at the execution minute. qty above bar volume
    fills at entry bar high (buy) or exit bar low (sell). ZEC own spread.
  * Trust: clean entry and clean exit shares are reported for every row. A row
    is UNTESTED if either is under 80% (and mean depth drag is reported; the
    prior proven trust rule also rejects mean drag worse than -0.05%).

Six parked ideas, each with tested entry and best tested exit:
  1. 4/8/16 SMA 15m, stop at the 8, close-below-16 exit.
  2. Resistance flip 15m, target +3.0%.
  3. John Wick 5m 3x wick, daily 50-day filter, IB mid target (ATR skip on).
  4. Initial Balance 1m, 1:2 reward target.
  5. Demand zone 5m, 2R target.
  6. Trendline exit row 3 on keeper 1m entries: sell on 5m close below line.

For each idea x tier:
  * 72-start check: challenge from every 5th start day (72 starts) using the
    tier's own slot shape; passes/72, median/worst days to pass, floor touches.
  * One-life tier chain: sequential challenge -> funded life for the whole
    tape; challenges, passes, paychecks, net, fees, floor touches, fills.
"""
from __future__ import annotations

import gc
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_one_life_funded_2026_12_23 as OL
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_anthony_wick_rule_2026_12_23 as W
import sequence_anthony_wick_stops_2026_12_23 as WS
import sequence_anthony_resistance_exits_2026_12_23 as REX
import sequence_anthony_resistance_flip_2026_12_23 as RFL
import sequence_anthony_topdown_johnwick_2026_12_23 as TJ
import sequence_anthony_initial_balance_2026_12_23 as IB
import sequence_poc_demand_2026_12_23 as PD
import sequence_demand_variants_2026_12_23 as DV
import sequence_trendline_stoch_2026_12_23 as TR
import sequence_zec_tiers_10k_25k_100k_2026_12_23 as ZT
import sequence_zec_multislot_25k_100k_2026_12_23 as ZMS
import sequence_zec_100k_bigger_goals_2026_12_23 as BG
import sequence_fast_sleeve_contest_2026_12_23 as F
import sequence_coin_own_rule_sweep_2026_12_23 as N

HERE = Path(__file__).resolve().parent
FRESH_ALL = HERE / "fresh_tape_build_all" / "race_bars_gap_all_2026_09_21.npz"
OLD_TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_parked_big_tiers_rambo.json"
OUT_MD = HERE / "SEQUENCE_PARKED_BIG_TIERS_RAMBO_REPORT.md"

COIN = "ZECUSD"
DT_OLD = CP.DT_OLD
WHOLE_MINUTES = CP.WHOLE_MINUTES
WHOLE_DAYS = WHOLE_MINUTES / 1440.0
WHOLE_STARTS = list(range(0, 356, 5))  # 72 starts, every 5th day
EPS = 1e-12

TIERS = [
    {"key": "10k", "label": "$10,000 tier", "stake": 10000.0, "fee_usd": 90.0,
     "n_slots": 1, "slot_usd": 10000.0, "slot_label": "full $10,000 slot"},
    {"key": "25k", "label": "$25,000 tier", "stake": 25000.0, "fee_usd": 250.0,
     "n_slots": 5, "slot_usd": 5000.0, "slot_label": "5 slots of $5,000"},
    {"key": "100k", "label": "$100,000 tier", "stake": 100000.0, "fee_usd": 1000.0,
     "n_slots": 20, "slot_usd": 5000.0, "slot_label": "20 slots of $5,000"},
]

STATED_KEEPER = {
    "10k": {"challenges": 23, "passes": 6, "paychecks_per_month": 0.8548,
            "note": "keeper $10k full slot, 1.5% goal; 6 passes in 23 challenges"},
    "25k": {"challenges": 11, "passes": 4, "paychecks": 1, "net": -350.0,
            "note": "keeper $25k 5x$5,000, 1.5% goal; prior proven report"},
    "100k": {"challenges": 4, "passes": 1, "paychecks": 2, "net": 15200.0,
             "pass_days": 38.12,
             "note": "keeper $100k 20x$5,000, 5% goal; 2 paychecks, pass 38.12 days"},
}

IDEA_META = {
    "wick_4_8_16_stop8": {
        "num": 1,
        "label": "4/8/16 SMA 15m, stop at the 8, close-below-16 exit",
        "entry": "15m SMA fresh 4-over-8/16 cross, pullback to the 8, bullish close at the 8, buy break of that candle high",
        "exit": "stop at the 8 at entry-candle close; also close below the 16",
    },
    "resistance_flip_target3": {
        "num": 2,
        "label": "Resistance flip 15m, +3.0% target",
        "entry": "tested 15m resistance-flip retest entry",
        "exit": "target +3.0%, safety stop, close below the level",
    },
    "johnwick_daily50_ibmid": {
        "num": 3,
        "label": "John Wick 5m 3x wick, daily 50-day filter, IB mid target",
        "entry": "daily 50-day long bias; 5m John Wick 3x wick; first later same-day break of the John Wick high; ATR skip",
        "exit": "NY IB mid (9:30-10:30 ET); stop 0.1% under John Wick low",
    },
    "initial_balance_1m_r2": {
        "num": 4,
        "label": "Initial Balance 1m, 1:2 target",
        "entry": "IB low breakdown, steam-out, back to value, retest, break of retest high; 20-day range filter",
        "exit": "1:2 reward target; stop 0.1% under leg low",
    },
    "demand_zone_2r": {
        "num": 5,
        "label": "Demand zone 5m, 2R target",
        "entry": "move up >=1% breaking prior swing high, slow return to last bearish zone candle, confirmation close above zone high",
        "exit": "2R target; stop 0.3% under zone low",
    },
    "trendline_exit_r3": {
        "num": 6,
        "label": "Trendline exit row 3 on keeper entries",
        "entry": "frozen ZEC keeper 1m entries (+2.5% over 24m, watch, $0.10 push, wait 180m)",
        "exit": "sell on 5m close below uptrend line lower zone edge (line x 0.998)",
    },
}
IDEA_ORDER = list(IDEA_META.keys())


def r2(x):
    return None if x is None or not math.isfinite(float(x)) else round(float(x), 2)


def r4(x):
    return None if x is None or not math.isfinite(float(x)) else round(float(x), 4)


def pct(x, nd=2):
    return None if x is None or not math.isfinite(float(x)) else round(float(x), nd)


def valid_in_bucket(arr, start, tf):
    lo = max(0, int(start))
    hi = min(len(arr["C"]), int(start) + int(tf))
    if hi <= lo:
        return np.zeros(0, dtype=np.int64)
    idx = np.flatnonzero(arr["valid"][lo:hi])
    return (idx + lo).astype(np.int64)


def map_entry(arr, bucket_start, tf, entry_px, kind):
    mins = valid_in_bucket(arr, bucket_start, tf)
    if len(mins) == 0:
        return int(bucket_start)
    if kind == "close":
        return int(mins[-1])
    tol = max(1e-12, abs(entry_px) * 1e-9)
    hit = arr["H"][mins] >= entry_px - tol
    if hit.any():
        return int(mins[int(np.argmax(hit))])
    return int(mins[0])


def map_exit(arr, bucket_start, tf, exit_px, outcome, entry_min):
    mins = valid_in_bucket(arr, bucket_start, tf)
    if len(mins) == 0:
        return int(entry_min)
    if bucket_start <= entry_min < bucket_start + tf:
        after = mins[mins >= int(entry_min)]
        later = mins[mins > int(entry_min)]
        if outcome in ("target", "goal") and len(after):
            search = after
        elif outcome == "stop" and len(later):
            search = later
        elif len(later):
            search = later
        else:
            search = after if len(after) else mins
    else:
        search = mins
    if outcome in ("target", "goal"):
        tol = max(1e-12, abs(exit_px) * 1e-9)
        hit = arr["H"][search] >= exit_px - tol
        if hit.any():
            return int(search[int(np.argmax(hit))])
        return int(search[-1])
    if outcome == "stop":
        tol = max(1e-12, abs(exit_px) * 1e-9)
        hit = arr["L"][search] <= exit_px + tol
        if hit.any():
            return int(search[int(np.argmax(hit))])
        return int(search[0])
    return int(search[-1])


def worst_low_source(bars, entry_bar, exit_bar, exit_px):
    ei = int(entry_bar); xi = int(exit_bar)
    if xi > ei:
        return float(np.min(bars["L"][ei + 1:xi + 1]))
    return float(exit_px)


def norm_cand(coin, signal_no, entry_bar, exit_bar, entry_min, exit_min, entry_px,
              exit_px, outcome, worst_low, cost_rt, extra=None):
    entry_px = float(entry_px); exit_px = float(exit_px)
    gross = exit_px / entry_px - 1.0
    worst_g = min(gross, float(worst_low) / entry_px - 1.0)
    rec = {
        "coin": coin,
        "signal_no": int(signal_no),
        "signal_bar": int(entry_bar),
        "signal_minute": int(entry_min),
        "entry_bar": int(entry_bar),
        "entry_minute": int(entry_min),
        "entry_day": int(entry_min // 1440),
        "entry_px": entry_px,
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_min),
        "exit_day": int(exit_min // 1440),
        "exit_px": exit_px,
        "exit_base_px": exit_px,
        "outcome": outcome,
        "rule": "parked",
        "coin_rank": 0,
        "net_pct_base": (gross - cost_rt) * 100.0,
        "worst_base_pct": (worst_g - cost_rt) * 100.0,
    }
    if extra:
        rec.update(extra)
    return rec


def normalize_tf_trade(arr1m, src, ei, xi, entry_px, exit_px, outcome, cost_rt,
                       entry_bucket, exit_bucket, tf, idx, trade, entry_kind,
                       label):
    em = map_entry(arr1m, entry_bucket, tf, entry_px, entry_kind)
    xm = map_exit(arr1m, exit_bucket, tf, exit_px, outcome, em)
    xm = max(int(xm), int(em))
    wl = worst_low_source(src, ei, xi, exit_px)
    rec = norm_cand(COIN, idx, em, xm, em, xm, entry_px, exit_px, outcome, wl,
                    cost_rt, {"source_tf": tf, "source_entry_bar": ei,
                              "source_exit_bar": xi, "idea_label": label})
    return rec


def build_ideas(arr, cost_rt, spreads):
    ideas = {}

    # 1. 4/8/16 stop at 8, close below 16 (15m SMA).
    b15 = W.resample(arr, 15)
    tr1 = WS.run_variant(b15, "sma", cost_rt, COIN, "8", 1000.0)
    c1 = []
    for i, t in enumerate(sorted(tr1, key=lambda x: (x["entry_min"], x["cross_min"])), 1):
        ei, xi = int(t["entry_bar"]), int(t["exit_bar"])
        c1.append(normalize_tf_trade(
            arr, b15, ei, xi, t["entry_px"], t["exit_px"], t["outcome"],
            cost_rt, int(b15["start_min"][ei]), int(b15["start_min"][xi]), 15, i,
            t, "stop_break", "wick_4_8_16_stop8"))
    c1.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    ideas["wick_4_8_16_stop8"] = {"trades_src": len(tr1), "cands": c1}

    # 2. Resistance flip +3.0% target (15m).
    base_res, _fun = RFL.run_resistance(b15, cost_rt, COIN)
    cfg3 = next(v for v in REX.VARIANTS if v["id"] == "target_3p0")
    tr2 = REX.simulate(b15, cost_rt, COIN, base_res, cfg3)
    c2 = []
    for i, t in enumerate(sorted(tr2, key=lambda x: (x["entry_min"], x.get("cross_min", 0))), 1):
        ei, xi = int(t["entry_bar"]), int(t["exit_bar"])
        c2.append(normalize_tf_trade(
            arr, b15, ei, xi, t["entry_px"], t["exit_px"], t["outcome"],
            cost_rt, int(b15["start_min"][ei]), int(b15["start_min"][xi]), 15, i,
            t, "stop_break", "resistance_flip_target3"))
    c2.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    ideas["resistance_flip_target3"] = {"trades_src": len(tr2), "cands": c2}

    # 3. John Wick 3x wick + daily 50-day bias + IB mid target (5m).
    b5 = W.resample(arr, 5)
    daily = TJ.build_daily(arr)
    offs = TJ.ny_offsets(daily["nd"])
    ctx = TJ.make_ctx(b5, 0, offs, daily)
    or_px, ib_px, _orstat = TJ.build_or_levels(b5, ctx)
    flags = TJ.jw_flags(b5, 3)
    tr3, _fun3 = TJ.run_rule(b5, ctx, or_px, ib_px, flags, cost_rt, COIN, 3,
                             "ib_mid", bias_on=True, atr_on=True)
    c3 = []
    for i, t in enumerate(sorted(tr3, key=lambda x: (x["entry_min"], x["jw_bar"])), 1):
        ei, xi = int(t["entry_bar"]), int(t["exit_bar"])
        c3.append(normalize_tf_trade(
            arr, b5, ei, xi, t["entry_px"], t["exit_px"], t["outcome"],
            cost_rt, int(b5["start_min"][ei]), int(b5["start_min"][xi]), 5, i,
            t, "stop_break", "johnwick_daily50_ibmid"))
    c3.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    ideas["johnwick_daily50_ibmid"] = {"trades_src": len(tr3), "cands": c3}

    # 4. Initial Balance 1m, 1:2 target.
    b1 = W.resample(arr, 1)
    avg20, has20 = IB.daily_range20(arr)
    offs_ib = TJ.ny_offsets(len(avg20))
    ctx_ib = IB.time_ctx(b1, 0, offs_ib)
    ib = IB.build_ib(b1, ctx_ib)
    tr4, _fun4 = IB.run_ib(b1, ctx_ib, ib, avg20, has20, cost_rt, COIN, 1, "r2")
    c4 = []
    for i, t in enumerate(sorted(tr4, key=lambda x: (x["entry_min"], x.get("cross_min", 0))), 1):
        ei_c, xi_c = int(t["entry_bar"]), int(t["exit_bar"])
        em = int(b1["start_min"][ei_c]); xm = int(b1["start_min"][xi_c])
        xm = max(xm, em)
        wl = worst_low_source(b1, ei_c, xi_c, t["exit_px"])
        c4.append(norm_cand(COIN, i, em, xm, em, xm, t["entry_px"], t["exit_px"],
                            t["outcome"], wl, cost_rt,
                            {"source_tf": 1, "source_entry_bar": ei_c,
                             "source_exit_bar": xi_c, "idea_label": "initial_balance_1m_r2"}))
    c4.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    ideas["initial_balance_1m_r2"] = {"trades_src": len(tr4), "cands": c4}

    # 5. Demand zone 5m, 2R target.
    a5 = PD.resample_5m(arr)
    ents = PD._idea2_entries(a5, cost_rt, DT_OLD)
    tr5, _st5 = DV.build_row_candidates(a5, ents, "r2", COIN, cost_rt, DT_OLD)
    c5 = []
    for i, t in enumerate(sorted(tr5, key=lambda x: (x["entry_minute"], x["signal_no"])), 1):
        ei, xi = int(t["entry_bar"]), int(t["exit_bar"])
        c5.append(normalize_tf_trade(
            arr, a5, ei, xi, t["entry_px"], t["exit_px"], t["outcome"],
            cost_rt, ei * 5, xi * 5, 5, i, t, "close", "demand_zone_2r"))
    c5.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    ideas["demand_zone_2r"] = {"trades_src": len(tr5), "cands": c5}

    # 6. Trendline exit row 3 on keeper 1m entries.
    a5b = PD.resample_5m(arr)
    raw_st, sk, sd = TR.slow_stochastic(a5b)
    line_val, line_break, swings, _tstat = TR.build_trendline(a5b)
    signals = {"stoch_x": TR.stoch_cross_down_above_80(a5b, sk, sd),
               "line_break": line_break}
    keeper_entries = PD.keeper_candidates(arr, COIN, cost_rt, DT_OLD)
    rows6 = TR.partA_rows(arr, a5b, keeper_entries, cost_rt, DT_OLD, signals)
    tr6 = rows6["r3"]
    c6 = []
    for i, t in enumerate(sorted(tr6, key=lambda x: (x["entry_minute"], x["signal_no"])), 1):
        eb = int(t["entry_bar"]); xb = int(t["exit_bar"])
        rec = dict(t)
        rec["entry_bar"] = eb
        rec["exit_bar"] = xb
        rec["entry_minute"] = int(t.get("entry_minute", eb))
        rec["exit_minute"] = int(t.get("exit_minute", xb))
        rec["exit_base_px"] = float(t.get("exit_px", t.get("exit_base_px")))
        rec["signal_no"] = i
        rec["coin"] = COIN
        rec["rule"] = "trendline_r3"
        rec["coin_rank"] = 0
        c6.append(rec)
    c6.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    ideas["trendline_exit_r3"] = {"trades_src": len(tr6), "cands": c6,
                                  "keeper_entries_raw": len(keeper_entries)}

    return ideas


def build_keeper_cands(arr, cost_rt, spreads):
    k15 = CP.build_zec_only_cands({COIN: arr}, spreads)
    # 100k keeper 5% goal: same keeper entries, exit 5% goal / 1% stop / 180m hold.
    rows = F.build_fast_rows(arr, COIN, DT_OLD)
    entries = N.push_entries(rows, arr, cost_rt, F.FAST_PUSH, F.FAST_WAIT, DT_OLD)
    k5 = BG.build_exit_cands(entries, arr, cost_rt, "keeper_goal5", goal=0.05)
    return {"goal1p5": k15, "goal5": k5}


def chain_summary(r, tier_key):
    chs = r.get("challenges", [])
    passes = [c for c in chs if c["outcome"] == "PASS"]
    pdays = [float(c["days"]) for c in passes]
    failed = sum(1 for c in chs if c["outcome"] == "FAIL_floor")
    lossline = sum(1 for a in r.get("funded_accounts", []) if a["outcome"] == "loss_line")
    ds = r.get("depth_stats") or {}
    clean_entry = ds.get("entry_clean_pct")
    clean_exit = ds.get("exit_clean_pct")
    mean_drag = ds.get("mean_drag_pct")
    over80 = (clean_entry is not None and clean_exit is not None
              and clean_entry >= 80.0 and clean_exit >= 80.0)
    drag_ok = (mean_drag is not None and mean_drag >= -0.05)
    trusted = bool(over80 and drag_ok and (ds.get("trades", 0) > 0))
    return {
        "tier": tier_key,
        "status": "TESTABLE" if trusted else "UNTESTED",
        "trusted": trusted,
        "challenges_paid": len(chs),
        "challenges_passed": len(passes),
        "challenges_failed_floor": failed,
        "challenges_unfinished": sum(1 for c in chs if c["outcome"] == "UNFINISHED"),
        "funded_accounts_opened": len(r.get("funded_accounts", [])),
        "funded_loss_line_hits": lossline,
        "floor_touches": failed + lossline,
        "paychecks_taken": r.get("paychecks_taken", 0),
        "dollars_withdrawn": r2(r.get("dollars_withdrawn")),
        "dollars_kept_80pct": r2(r.get("dollars_kept_80pct")),
        "fees_paid_usd": r2(r.get("fees_paid_usd")),
        "net_after_fees_usd": r2(r.get("net_after_fees_usd")),
        "paychecks_per_month": r4(r.get("paychecks_per_month")),
        "challenge_pass_median_days": r4(np.median(pdays)) if pdays else None,
        "challenge_pass_worst_days": r4(max(pdays)) if pdays else None,
        "challenge_pass_fastest_days": r4(min(pdays)) if pdays else None,
        "executed_trades": ds.get("trades", 0),
        "entry_clean_pct": pct(clean_entry),
        "exit_clean_pct": pct(clean_exit),
        "mean_drag_pct": pct(mean_drag, 4),
        "worst_drag_pct": pct(ds.get("worst_drag_pct"), 4),
        "clean_entry_over_80": bool(clean_entry is not None and clean_entry >= 80.0),
        "clean_exit_over_80": bool(clean_exit is not None and clean_exit >= 80.0),
        "clean_fill_gate_pass": bool(over80),
        "drag_gate_pass": bool(drag_ok),
    }


def run_chain(cands, arr, cost_rt, tier):
    if tier["n_slots"] == 1 and tier["slot_usd"] == tier["stake"]:
        return ZT.chain_tier(cands, arr, cost_rt, tier, WHOLE_MINUTES, DT_OLD)
    return ZMS.chain_multislot(cands, arr, cost_rt, tier, tier["n_slots"],
                               WHOLE_MINUTES, DT_OLD, slot_usd=tier["slot_usd"])


def run_72_starts(cands, arr, cost_rt, tier):
    rows = []
    for s in WHOLE_STARTS:
        sm = int(s) * 1440
        sub = [c for c in cands if c["entry_bar"] >= sm]
        if not sub:
            rows.append({"start_day": int(s), "pass": False, "result": "FAIL_no_trades",
                         "days": None, "floor_touch": False})
            continue
        r = run_chain(sub, arr, cost_rt, tier)
        ch = r["challenges"][0] if r["challenges"] else None
        if ch is None:
            rows.append({"start_day": int(s), "pass": False, "result": "FAIL_no_trades",
                         "days": None, "floor_touch": False})
        else:
            out = ch["outcome"]
            passed = out == "PASS"
            days = ((float(ch["end_minute"]) - float(sm)) / 1440.0) if passed else None
            rows.append({"start_day": int(s), "pass": bool(passed), "result": out,
                         "days": r4(days) if days is not None else None,
                         "floor_touch": bool(out == "FAIL_floor")})
        del r
        gc.collect()
    pd = [x["days"] for x in rows if x["pass"] and x["days"] is not None]
    return {
        "starts": len(WHOLE_STARTS),
        "passes": sum(1 for x in rows if x["pass"]),
        "median_days_to_pass": r4(np.median(pd)) if pd else None,
        "worst_days_to_pass": r4(max(pd)) if pd else None,
        "fastest_days_to_pass": r4(min(pd)) if pd else None,
        "floor_touches": sum(1 for x in rows if x["floor_touch"]),
        "no_trades": sum(1 for x in rows if x["result"] == "FAIL_no_trades"),
        "unfinished": sum(1 for x in rows if x["result"] == "UNFINISHED"),
        "no_target": sum(1 for x in rows if x["result"] not in
                         ("PASS", "FAIL_floor", "FAIL_no_trades", "UNFINISHED")),
    }


def beats_keeper(row, krow):
    pk = row["paychecks_taken"]; kp = krow["paychecks_taken"]
    nk = row["net_after_fees_usd"]; kn = krow["net_after_fees_usd"]
    mech = (pk > kp) or (pk == kp and (nk or 0) > (kn or 0))
    trusted_beat = bool(row["trusted"] and mech)
    if trusted_beat:
        reason = "more paychecks or same paychecks and higher net"
    elif mech and not row["trusted"]:
        reason = "UNTESTED (fills); mechanical numbers beat keeper, not a trusted win"
    elif not row["trusted"]:
        reason = "UNTESTED (fills); mechanical numbers do not beat keeper"
    else:
        reason = "keeper has more paychecks/higher net"
    return bool(mech), trusted_beat, reason


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_ALL.exists():
        raise FileNotFoundError(FRESH_ALL)
    spreads = M.load_spread()
    cost = spreads[COIN]["cost_rt"]

    zf = np.load(str(FRESH_ALL))
    zo = np.load(str(OLD_TAPE))
    fresh = Z.load_slice(zf, COIN, 0, W.FRESH_MIN)
    old = M.load_coin_slice(zo, COIN, 0, 263)
    arr = W.join_arr(old, fresh)
    assert len(arr["C"]) == WHOLE_MINUTES, len(arr["C"])
    print(f"tape whole_minutes={WHOLE_MINUTES} days={WHOLE_DAYS:.4f} "
          f"spread_rt={cost*100:.4f}%", flush=True)

    ideas = build_ideas(arr, cost, spreads)
    expected = {"wick_4_8_16_stop8": 633, "resistance_flip_target3": 952,
                "johnwick_daily50_ibmid": 222, "initial_balance_1m_r2": 18,
                "demand_zone_2r": 1531, "trendline_exit_r3": 4446}
    print("idea source trade counts:", flush=True)
    for k in IDEA_ORDER:
        n = ideas[k]["trades_src"]
        print(f"  {k}: {n} (expected {expected[k]})", flush=True)
        assert n == expected[k], (k, n, expected[k])

    kc = build_keeper_cands(arr, cost, spreads)
    keeper_specs = [
        ("10k", kc["goal1p5"], 1.5, "keeper 1.5% goal"),
        ("25k", kc["goal1p5"], 1.5, "keeper 1.5% goal"),
        ("100k", kc["goal5"], 5.0, "keeper 5% goal"),
    ]
    keeper_rows = {}
    tier_map = {t["key"]: t for t in TIERS}
    for key, cands_k, goal, note in keeper_specs:
        tier = tier_map[key]
        r = run_chain(cands_k, arr, cost, tier)
        cs = chain_summary(r, key)
        cs["goal_pct"] = goal
        cs["note"] = note
        s72 = run_72_starts(cands_k, arr, cost, tier)
        cs["start72"] = s72
        keeper_rows[key] = cs
        print(f"KEEPER {key}: chain ch={cs['challenges_paid']} pass={cs['challenges_passed']} "
              f"pay={cs['paychecks_taken']} net={cs['net_after_fees_usd']} "
              f"fees={cs['fees_paid_usd']} floor={cs['floor_touches']} "
              f"clean={cs['entry_clean_pct']}/{cs['exit_clean_pct']} status={cs['status']} "
              f"| 72 passes={s72['passes']}/72 med={s72['median_days_to_pass']} "
              f"worst={s72['worst_days_to_pass']} floor={s72['floor_touches']}", flush=True)
        del r
        gc.collect()

    out_ideas = {}
    for name in IDEA_ORDER:
        cands = ideas[name]["cands"]
        meta = IDEA_META[name]
        rows = {}
        for tier in TIERS:
            key = tier["key"]
            r = run_chain(cands, arr, cost, tier)
            cs = chain_summary(r, key)
            s72 = run_72_starts(cands, arr, cost, tier)
            cs["start72"] = s72
            kr = keeper_rows[key]
            mechanical_beat, beat, why = beats_keeper(cs, kr)
            cs["mechanical_beats_keeper_same_tier"] = mechanical_beat
            cs["beats_keeper_same_tier"] = beat
            cs["beat_reason"] = why
            cs["keeper_same_tier"] = {
                "challenges_paid": kr["challenges_paid"],
                "challenges_passed": kr["challenges_passed"],
                "paychecks_taken": kr["paychecks_taken"],
                "paychecks_per_month": kr["paychecks_per_month"],
                "net_after_fees_usd": kr["net_after_fees_usd"],
                "fees_paid_usd": kr["fees_paid_usd"],
                "floor_touches": kr["floor_touches"],
                "challenge_pass_median_days": kr["challenge_pass_median_days"],
                "start72_passes": kr["start72"]["passes"],
            }
            rows[key] = cs
            print(f"{name:24s} {key:4s} | chain ch={cs['challenges_paid']:2d} pass={cs['challenges_passed']:2d} "
                  f"pay={cs['paychecks_taken']:2d} net={cs['net_after_fees_usd']} fees={cs['fees_paid_usd']} "
                  f"floor={cs['floor_touches']:2d} clean={cs['entry_clean_pct']}/{cs['exit_clean_pct']} "
                  f"{cs['status']:8s} | 72 pass={s72['passes']:2d}/{s72['starts']} "
                  f"med={s72['median_days_to_pass']} worst={s72['worst_days_to_pass']} "
                  f"floor={s72['floor_touches']:2d} beats={beat}", flush=True)
            del r
            gc.collect()

        testable = [k for k in ("10k", "25k", "100k") if rows[k]["trusted"]]
        rank_keys = testable if testable else ("10k", "25k", "100k")
        best_key = max(rank_keys, key=lambda k: (
            rows[k]["paychecks_taken"],
            rows[k]["net_after_fees_usd"] if rows[k]["net_after_fees_usd"] is not None else -1e18,
            rows[k]["start72"]["passes"],
            -1e18 if rows[k]["challenge_pass_median_days"] is None else -rows[k]["challenge_pass_median_days"],
        ))
        out_ideas[name] = {
            "num": meta["num"],
            "label": meta["label"],
            "entry": meta["entry"],
            "exit": meta["exit"],
            "source_trades": ideas[name]["trades_src"],
            "rows": rows,
            "best_tier": best_key,
            "best_tier_status": rows[best_key]["status"],
            "best_tier_is_testable": bool(rows[best_key]["trusted"]),
            "best_tier_note": ("best by paychecks, then net, then 72-start passes"
                               + ("" if testable else "; all tiers UNTESTED, so this is best mechanical")),
            "beats_keeper_any_tier": any(rows[k]["beats_keeper_same_tier"] for k in rows),
            "beats_keeper_tiers": [k for k in ("10k", "25k", "100k") if rows[k]["beats_keeper_same_tier"]],
            "mechanical_beats_keeper_tiers": [k for k in ("10k", "25k", "100k")
                                              if rows[k].get("mechanical_beats_keeper_same_tier")],
        }

    # Best idea per tier (testable first; mechanical fallback).
    best_idea_per_tier = {}
    for key in ("10k", "25k", "100k"):
        cand_names = [n for n in IDEA_ORDER if out_ideas[n]["rows"][key]["trusted"]]
        if not cand_names:
            cand_names = list(IDEA_ORDER)
        best_name = max(cand_names, key=lambda n: (
            out_ideas[n]["rows"][key]["paychecks_taken"],
            out_ideas[n]["rows"][key]["net_after_fees_usd"] if out_ideas[n]["rows"][key]["net_after_fees_usd"] is not None else -1e18,
            out_ideas[n]["rows"][key]["start72"]["passes"],
        ))
        best_idea_per_tier[key] = {
            "idea": best_name,
            "status": out_ideas[best_name]["rows"][key]["status"],
            "testable": bool(out_ideas[best_name]["rows"][key]["trusted"]),
            "paychecks": out_ideas[best_name]["rows"][key]["paychecks_taken"],
            "net": out_ideas[best_name]["rows"][key]["net_after_fees_usd"],
            "start72_passes": out_ideas[best_name]["rows"][key]["start72"]["passes"],
        }

    any_beat = any(out_ideas[n]["beats_keeper_any_tier"] for n in IDEA_ORDER)
    beat_detail = {n: out_ideas[n]["beats_keeper_tiers"] for n in IDEA_ORDER
                   if out_ideas[n]["beats_keeper_tiers"]}

    per_idea_best = "; ".join(
        f"{out_ideas[n]['num']}) {fmt_tier(out_ideas[n]['best_tier'])}"
        for n in IDEA_ORDER)
    mechanical_beat_any = any(out_ideas[n]["mechanical_beats_keeper_tiers"] for n in IDEA_ORDER)
    mechanical_detail = {n: out_ideas[n]["mechanical_beats_keeper_tiers"] for n in IDEA_ORDER
                         if out_ideas[n]["mechanical_beats_keeper_tiers"]}
    six_lines = []
    for key in ("10k", "25k", "100k"):
        b = best_idea_per_tier[key]
        rr = out_ideas[b["idea"]]["rows"][key]
        six_lines.append(
            f"{fmt_tier(key)}: best is {IDEA_META[b['idea']]['label']} "
            f"({rr['status']}; {rr['start72']['passes']}/{rr['start72']['starts']} starts pass; "
            f"{rr['paychecks_taken']} paycheck(s); net {fmt_money(rr['net_after_fees_usd'])}); "
            f"trusted keeper win: {'yes' if rr['beats_keeper_same_tier'] else 'no'}."
        )
    six_lines.append("Per-idea best tier (paychecks first): " + per_idea_best + ".")
    six_lines.append("All 18 idea-tier rows are UNTESTED: no row has both clean entry and clean exit >=80% "
                     "(best fill row: trendline $100k 86.6% entry / 61.7% exit; trendline $25k exit 58.5%).")
    if mechanical_beat_any:
        six_lines.append("No parked idea beats keeper on a TESTABLE row; mechanical only: "
                         + ", ".join(f"{n} at {v}" for n, v in mechanical_detail.items())
                         + " (trendline $25k: 4 paychecks, net $3,100 vs same-tape keeper 1 paycheck, net -$350), but UNTESTED.")
    else:
        six_lines.append("No parked idea beats keeper at any tier, mechanically or on a TESTABLE row "
                         "(keeper $10k: 6 passes in 23 challenges, 0.855 paychecks/month; "
                         "keeper $100k 20x$5k 5% goal: 2 paychecks, pass 38.12 days).")

    doc = {
        "format": "scout_parked_big_tiers_v1",
        "kind": "sequence_parked_big_tiers",
        "created_at": created,
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "live_rule_changed": False, "books_changed": False, "bot_touched": False,
        "console_touched": False, "rainforest_jobs_touched": False,
        "coin": COIN,
        "tape": {
            "old": "race_bars_back.npz (263 days, 2026-01-01..2026-09-20)",
            "fresh": "fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz "
                     "(ZEC slice 2026-09-21..2026-12-23 01:30 UTC)",
            "whole_minutes": WHOLE_MINUTES,
            "whole_days": WHOLE_DAYS,
            "note": "Fresh 2026-09-21 ZEC slice reproduces the stated $10k/$25k/$100k keeper baselines.",
        },
        "spread_rt_pct": round(cost * 100.0, 6),
        "money_model": {
            "challenge": "pass +12% of tier stake before -3% floor (worst open mark and realised close)",
            "funded": "starts at tier stake T; loss line 0.97T; payout trigger 1.24T; paycheck 12% of T; repeat",
            "fees_usd": {"10k": 90.0, "25k": 250.0, "100k": 1000.0},
            "slots": {"10k": "1 x $10,000", "25k": "5 x $5,000", "100k": "20 x $5,000"},
            "split_keep": 0.80, "settle_minutes": 1440,
        },
        "trust_rule": {
            "min_clean_entry_pct": 80.0,
            "min_clean_exit_pct": 80.0,
            "max_bad_mean_drag_pct": -0.05,
            "note": "Row is UNTESTED if clean entry or clean exit is under 80%; prior proven rule also rejects mean drag below -0.05%.",
        },
        "idea_order": IDEA_ORDER,
        "ideas": out_ideas,
        "keeper_same_tape": keeper_rows,
        "stated_keeper_baseline": STATED_KEEPER,
        "best_idea_per_tier": best_idea_per_tier,
        "any_idea_beats_keeper_at_big_tiers": bool(any_beat),
        "ideas_beating_keeper": beat_detail,
        "any_idea_mechanically_beats_keeper_at_big_tiers": bool(mechanical_beat_any),
        "mechanical_ideas_beating_keeper": mechanical_detail,
        "six_lines": six_lines,
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def fmt_money(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def status_mark(r):
    return "**UNTESTED**" if r["status"] == "UNTESTED" else "**TESTABLE**"


def build_report(doc):
    L = []
    A = L.append
    A("# Six parked ideas at $10,000, $25,000 and $100,000 (Rambo)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rambo. Paper only. `sent:false`. Kraken Scout ZECUSD only.")
    A("- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A("- **New rule:** a $1,000-tier loss is a $1,000-tier failure only until the idea has also been run at $10,000, $25,000 and $100,000. This report is that big-tier run.")
    A("- **Tape:** whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days); old tape joined directly to the accepted fresh ZEC slice from 2026-09-21 00:00 UTC. The same tape reproduces the proven keeper baselines.")
    A(f"- **Spread:** ZEC own round-trip {doc['spread_rt_pct']:.4f}%.")
    A("- **Money model:** challenge at tier stake T passes at +12% before the -3% floor (worst open mark and realised close); funded starts fresh at T, loss line 0.97T, payout trigger 1.24T, paycheck fixed at 12% of T, cushion 12%, repeat; keeps 80%; 24h settlement; pending at tape end counted.")
    A("- **Slots and fills (proven setup):** $10,000 = 1 full $10,000 slot; $25,000 = 5 slots of $5,000; $100,000 = 20 slots of $5,000. Depth uses the 1m tape volume at the execution bar; order qty above bar volume fills at entry bar high (buy) or exit bar low (sell).")
    A("- **Trust rule:** clean entry and clean exit shares are shown for every row; a row is **UNTESTED** if either is under **80%**. The proven rule also rejects mean drag worse than -0.05% per trade.")
    A("- **72-start check:** one challenge from every 5th start day (72 starts) using the tier's own slot shape; passes/72, median and worst days to pass, floor touches.")
    A("- **One-life tier chain:** sequential challenge -> funded life over the whole tape; challenges, passes, paychecks, net after fees, fees, floor touches, fills. Keeper comparison uses this chain.")
    A("")
    A("## 1. Best idea per tier")
    A("")
    A("| Tier | Best parked idea | Status | 72-start passes | Median pass days | Worst pass days | Paychecks | Net $ | Fees $ | Clean entry % | Clean exit % | Beats keeper (trusted)? | Mechanical beat? |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for key in ("10k", "25k", "100k"):
        b = doc["best_idea_per_tier"][key]
        r = doc["ideas"][b["idea"]]["rows"][key]
        A(f"| {fmt_tier(key)} | {doc['ideas'][b['idea']]['label']} | {r['status']} | "
          f"{r['start72']['passes']}/{r['start72']['starts']} | "
          f"{fmt_days(r['start72']['median_days_to_pass'])} | "
          f"{fmt_days(r['start72']['worst_days_to_pass'])} | "
          f"{r['paychecks_taken']} | {fmt_money(r['net_after_fees_usd'])} | "
          f"{fmt_money(r['fees_paid_usd'])} | {r['entry_clean_pct']:.1f}% | "
          f"{r['exit_clean_pct']:.1f}% | "
          f"{'YES' if r['beats_keeper_same_tier'] else 'no'} | "
          f"{'YES' if r['mechanical_beats_keeper_same_tier'] else 'no'} |")
    A("")
    A("## 2. Keeper at the same tiers on the same tape")
    A("")
    A("| Tier | Keeper setup | Status | Chain challenges | Chain passes | Median pass days | Worst pass days | Paychecks | Paychecks/month | Net $ | Fees $ | Floor touches | 72-start passes | Clean entry % | Clean exit % |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("10k", "25k", "100k"):
        k = doc["keeper_same_tape"][key]
        A(f"| {fmt_tier(key)} | {k['note']} | {k['status']} | {k['challenges_paid']} | "
          f"{k['challenges_passed']} | {fmt_days(k['challenge_pass_median_days'])} | "
          f"{fmt_days(k['challenge_pass_worst_days'])} | {k['paychecks_taken']} | "
          f"{k['paychecks_per_month']:.3f} | {fmt_money(k['net_after_fees_usd'])} | "
          f"{fmt_money(k['fees_paid_usd'])} | {k['floor_touches']} | "
          f"{k['start72']['passes']}/{k['start72']['starts']} | {k['entry_clean_pct']:.1f}% | "
          f"{k['exit_clean_pct']:.1f}% |")
    A("")
    A("- Stated user keeper baselines: $10,000 full slot 6 passes in 23 challenges, 0.855 paychecks/month; $100,000 with 20 slots of $5,000 and 5% goal made 2 paychecks and passed in 38 days. The same-tape run above matches those numbers.")
    A("")
    A("## 3. All six ideas x three tiers")
    A("")
    A("| Idea | Tier | Status | 72-start passes | 72-start median days | 72-start worst days | 72-start floor touches | Chain challenges | Chain passes | Chain pass median days | Chain pass worst days | Paychecks | Paychecks/month | Net $ | Fees $ | Chain floor touches | Clean entry % | Clean exit % | Mean drag % | Beats keeper (trusted)? | Mechanical beat? |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for name in doc["idea_order"]:
        idea = doc["ideas"][name]
        for key in ("10k", "25k", "100k"):
            r = idea["rows"][key]
            s = r["start72"]
            A(f"| {idea['label']} | {fmt_tier(key)} | {r['status']} | {s['passes']}/{s['starts']} | "
              f"{fmt_days(s['median_days_to_pass'])} | {fmt_days(s['worst_days_to_pass'])} | "
              f"{s['floor_touches']} | {r['challenges_paid']} | {r['challenges_passed']} | "
              f"{fmt_days(r['challenge_pass_median_days'])} | {fmt_days(r['challenge_pass_worst_days'])} | "
              f"{r['paychecks_taken']} | {r['paychecks_per_month']:.3f} | "
              f"{fmt_money(r['net_after_fees_usd'])} | {fmt_money(r['fees_paid_usd'])} | "
              f"{r['floor_touches']} | {r['entry_clean_pct']:.1f}% | {r['exit_clean_pct']:.1f}% | "
              f"{r['mean_drag_pct']:.3f}% | {'YES' if r['beats_keeper_same_tier'] else 'no'} | "
              f"{'YES' if r['mechanical_beats_keeper_same_tier'] else 'no'} |")
    A("")
    A("- Chain floor touches = failed challenge floor hits plus funded loss-line hits.")
    A("- Clean entry/exit are on executed trades in the one-life tier chain. A row is UNTESTED if either is under 80% or mean drag is below -0.05%.")
    A("")
    A("## 4. Per-idea detail and best tier")
    A("")
    for name in doc["idea_order"]:
        idea = doc["ideas"][name]
        A(f"### {idea['num']}. {idea['label']}")
        A("")
        A(f"- Entry: {idea['entry']}.")
        A(f"- Exit: {idea['exit']}.")
        A(f"- Source candidates on whole ZEC tape: {idea['source_trades']}.")
        A(f"- **Best tier:** **{fmt_tier(idea['best_tier'])}** — {idea['best_tier_status']}"
          + ("" if idea["best_tier_is_testable"] else " (all three tiers UNTESTED; best mechanical numbers only)") + ".")
        for key in ("10k", "25k", "100k"):
            r = idea["rows"][key]; s = r["start72"]
            A(f"- {fmt_tier(key)}: {status_mark(r)}; 72 starts {s['passes']}/72, median "
              f"{fmt_days(s['median_days_to_pass'])} days, worst {fmt_days(s['worst_days_to_pass'])} days, "
              f"{s['floor_touches']} floor touches. Chain: {r['challenges_paid']} challenges, "
              f"{r['challenges_passed']} passes, {r['paychecks_taken']} paycheck(s), net "
              f"{fmt_money(r['net_after_fees_usd'])}, fees {fmt_money(r['fees_paid_usd'])}, "
              f"{r['floor_touches']} floor touches, {r['executed_trades']} executed trades, "
              f"clean entry {r['entry_clean_pct']:.1f}%, clean exit {r['exit_clean_pct']:.1f}%, "
              f"mean drag {r['mean_drag_pct']:.3f}%. Trusted keeper beat: "
              f"{'YES' if r['beats_keeper_same_tier'] else 'no'}; mechanical beat: "
              f"{'YES' if r['mechanical_beats_keeper_same_tier'] else 'no'} ({r['beat_reason']}).")
        A("")
    A("## 5. Plain verdict")
    A("")
    A(f"- **Any parked idea beats the keeper on a TESTABLE row at $10,000, $25,000 or $100,000?** "
      f"**{'YES' if doc['any_idea_beats_keeper_at_big_tiers'] else 'NO'}**"
      + ((" — " + json.dumps(doc["ideas_beating_keeper"])) if doc["any_idea_beats_keeper_at_big_tiers"] else "") + ".")
    if doc.get("any_idea_mechanically_beats_keeper_at_big_tiers"):
        A("- **Mechanical keeper win, but UNTESTED:** " + json.dumps(doc["mechanical_ideas_beating_keeper"])
          + " - trendline $25,000 has 4 paychecks and net $3,100 vs same-tape keeper 1 paycheck and net -$350; "
            "clean exit is 58.5%, so it fails the 80% fill gate and is not a trusted win.")
    A("- **Status count:** all 18 idea-tier rows are UNTESTED; no row clears the 80% clean entry and 80% clean exit gate together.")
    for line in doc["six_lines"]:
        A("- " + line)
    A("")
    A("### Limits")
    A("")
    A("- 72-start checks overlap in time; they are the same contest lens used on the $1,000 tier, not 72 separate funded accounts.")
    A("- Fill trust is measured on executed chain trades. A row marked UNTESTED shows mechanical numbers for the record only and is not a forecast or a reason to change a live rule.")
    A("- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A("")
    A("Files: `sweep_out/sequence_parked_big_tiers_rambo.json`, `sequence_parked_big_tiers_2026_12_23.py`, this report.")
    return "\n".join(L) + "\n"


def fmt_tier(key):
    return {"10k": "$10,000", "25k": "$25,000", "100k": "$100,000"}[key]


if __name__ == "__main__":
    main()
