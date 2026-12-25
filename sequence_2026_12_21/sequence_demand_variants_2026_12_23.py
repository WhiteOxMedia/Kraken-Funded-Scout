"""Demand zone variant round: exit rows 1-5 plus daily 50-day filter on the best exit.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or tier was touched.

Entry is exactly the demand-zone entry tested in the prior run
(sequence_poc_demand_2026_12_23.py): 5m UTC bars, 2-bar swing fractal,
move up >= 3 candles and >= 1% breaking the previous swing high, zone = last
bearish candle at or before the swing low (20-bar search), first return must
take at least as many candles as the move, confirmation = zone touch + close
above zone high with lower wick >= half body (green) or green engulfing candle,
entry on confirmation close, stop 0.3% under zone low. No entry change except
row 5 stop-distance skip and row 6 daily filter.

Rows (one exit per row):
  r1: target 1.5x risk instead of the previous high.
  r2: target 2.0x risk.
  r3: buy half at 1x risk, move stop to entry, trail the rest 1% from the high.
  r4: no target; stop moves to entry once the trade is +1%; exit on a close
      below the demand zone (zone low).
  r5: row 3 plus skip the trade if stop distance (entry - stop) / entry > 0.6%.
  r6: best exit among r1-r5 (chosen on the ZEC tune half) plus only take the
      zone when the daily 50-day filter agrees: last completed UTC daily close
      above the 50-day simple average of completed daily closes; fewer than 50
      completed days => no trade. Daily history comes from the whole tape
      (old 263-day tape from 2026-01-01), so tune and test are warm.

Tie rules: stop first on a same-bar tie. In r3 the new stop at entry is checked
on the half-out bar before the trail; running high includes the current bar
high; on the half-out bar trail uses that bar high. In r4 the move-to-entry
stop is active from the bar after the +1% bar (and if the same activation bar
falls back to entry, it exits at entry). r1/r2/r4 stop/target intrabar, else
slice-end close. No fixed time cap for any row.

Tape: whole year 2026-01-01..2026-12-23 01:30 UTC (356.0625 days), old tape
joined to fresh from 2026-09-21. ZEC tune half 2026-09-21..2026-11-15
(56 days), test half 2026-11-16..2026-12-23 (37.0625 days).

Contest path and metrics identical to the prior demand-zone run: $1,000 start,
+12% target ($1,120), -3% floor ($970) on worst open mark and realised close,
full $1,000 slot, one position, no swap. Trades/net/win rate/avg win/avg loss
come from the full greedy walk from slice day 0. Passes, median days, floor
touches and worst balance across starts use every 5th start day: tune 12,
test 8, whole year 72. Payoff ratio = average win $ / abs(average loss $).
Depth: 5m entry/exit bar volume, excess at entry high / exit low; partial row
depth is applied to each half leg at its own exit bar. Own coin round-trip
spread from spread_table.json. Keeper row is the frozen ZEC rule on the same
tape slices for reference; it is not one of the six rows.

Best exit for row 6 and best row for the 13-coin run are chosen on the ZEC
tune half only by passes, then net, then fewer floor touches, then fewer
trades, then faster median pass. The test half never picks a setting.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_one_life_funded_2026_12_23 as OL
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP
import sequence_poc_demand_2026_12_23 as P

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_demand_variants_rambo.json"
OUT_MD = HERE / "SEQUENCE_DEMAND_VARIANTS_RAMBO_REPORT.md"

COINS = P.COINS
FRESH_MINUTES = P.FRESH_MINUTES
TUNE_MINUTES = P.TUNE_MINUTES
TEST_MINUTES = P.TEST_MINUTES
WHOLE_MINUTES = P.WHOLE_MINUTES
OLD_MINUTES = 263 * 1440
DT_OLD = P.DT_OLD
DT_TUNE = P.DT_TUNE
DT_TEST = P.DT_TEST
START_STEP = P.START_STEP
ORDER_USD = P.ORDER_USD
STOP_BELOW_ZONE = P.STOP_BELOW_ZONE
ROW_IDS = ["r1", "r2", "r3", "r4", "r5"]
ROW_LABELS = {
    "r1": "1) target 1.5R (1.5 times risk)",
    "r2": "2) target 2R (2 times risk)",
    "r3": "3) half at 1R, stop to entry, trail rest 1% from high",
    "r4": "4) no target, stop to entry at +1%, exit on close below zone",
    "r5": "5) row 3 + skip if stop distance > 0.6%",
    "r6": "6) best exit r1-r5 + daily 50-day filter",
}


def fmt_money(x):
    return "-" if x is None else ("-$" + f"{abs(x):,.2f}" if x < 0 else f"${x:,.2f}")


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_daily_bias(arr1m):
    """Same causal daily 50-day bias as the top-down rule."""
    n = len(arr1m["C"])
    nd = (n + 1439) // 1440
    daily = []
    for d in range(nd):
        s = d * 1440
        e = min(n, s + 1440)
        v = arr1m["valid"][s:e]
        if not v.any():
            continue
        idx = np.flatnonzero(v)
        c = float(arr1m["C"][s + idx[-1]])
        if c > 0:
            daily.append((d, c))
    closes = [x[1] for x in daily]
    bias = np.zeros(nd, dtype=bool)
    has_bias = np.zeros(nd, dtype=bool)
    k = 0
    ndaily = len(daily)
    for D in range(nd):
        while k < ndaily and daily[k][0] < D:
            k += 1
        if k >= 50:
            sm = sum(closes[k - 50:k]) / 50.0
            has_bias[D] = True
            bias[D] = closes[k - 1] > sm
    return {"nd": nd, "bias": bias, "has_bias": has_bias,
            "days_with_50d_sma": int(has_bias.sum()),
            "days_bias_long": int((bias & has_bias).sum())}


def filter_by_daily(entries, daily, slice_offset):
    kept = []
    blocked = 0
    no_history = 0
    for e in entries:
        abs_close_min = int(slice_offset) + int((e["entry_bar"] + 1) * P.BAR_MIN)
        day = abs_close_min // 1440
        if day >= len(daily["bias"]) or not daily["has_bias"][day]:
            no_history += 1
            blocked += 1
            continue
        if daily["bias"][day]:
            kept.append(e)
        else:
            blocked += 1
    return kept, {"entries_in": len(entries), "entries_kept": len(kept),
                  "blocked": blocked, "blocked_no_history": no_history}


def filter_stop_distance(entries, max_stop_dist=0.006):
    kept = []
    skipped = 0
    for e in entries:
        risk_pct = (float(e["entry_px"]) - float(e["stop_px"])) / float(e["entry_px"])
        if risk_pct > max_stop_dist + 1e-12:
            skipped += 1
        else:
            kept.append(e)
    return kept, {"entries_in": len(entries), "entries_kept": len(kept),
                  "skipped_stop_gt_0p6pct": skipped}


def _extra(ent, row, stop_px, target_px, outcome_note=None):
    d = {"row": row,
         "stop_px": round(float(stop_px), 8),
         "target_px": None if target_px is None else round(float(target_px), 8),
         "zone_high": round(float(ent["zone_high"]), 8),
         "zone_low": round(float(ent["zone_low"]), 8),
         "move_candles": ent["move_candles"],
         "return_candles": ent["return_candles"],
         "stop_dist_pct": round(100.0 * (float(ent["entry_px"]) - float(ent["stop_px"]))
                                / float(ent["entry_px"]), 4)}
    if outcome_note:
        d.update(outcome_note)
    return d


def target_cand(a5, ent, idx, coin, cost_rt, dt_start, row, mult):
    eb = int(ent["entry_bar"]); entry = float(ent["entry_px"]); stop = float(ent["stop_px"])
    risk = entry - stop
    if risk <= 0:
        return None
    tgt = entry + mult * risk
    res = P.exit_scan(a5, eb, entry, stop, tgt, close_exit_px=None)
    if res is None:
        return None
    xb, ex_px, outcome, worst_low = res
    return P.make_cand(coin, idx, eb, xb, entry, ex_px, outcome, worst_low,
                       cost_rt, a5, dt_start,
                       extra=_extra(ent, row, stop, tgt, {"target_mult": mult}))


def partial_cand(a5, ent, idx, coin, cost_rt, dt_start, row):
    """Half at 1R, stop to entry, trail rest 1% from high; with depth per leg."""
    H = a5["H"]; L = a5["L"]; C = a5["C"]; V = a5["V"]; VALID = a5["valid"]
    n = len(C)
    eb = int(ent["entry_bar"]); entry = float(ent["entry_px"]); stop0 = float(ent["stop_px"])
    risk = entry - stop0
    if risk <= 0:
        return None
    t1 = entry + risk
    trail = 0.01
    a = eb + 1
    if a >= n:
        return None
    sl = slice(a, n)
    hv = H[sl]; lv = L[sl]; cv = C[sl]; vv = VALID[sl]
    big = len(vv) + 1
    hit_stop = vv & (lv <= stop0 + 1e-12)
    hit_t1 = vv & (hv >= t1 - 1e-12)
    si = int(np.argmax(hit_stop)) if hit_stop.any() else big
    ti = int(np.argmax(hit_t1)) if hit_t1.any() else big
    # full stop before (or same bar as) the first 1R touch: stop first tie
    if si <= ti and si <= len(vv):
        xb = a + si
        lows = lv[:si + 1][vv[:si + 1]]
        worst_low = float(lows.min()) if len(lows) else stop0
        return P.make_cand(coin, idx, eb, xb, entry, stop0, "stop", worst_low,
                           cost_rt, a5, dt_start,
                           extra=_extra(ent, row, stop0, t1, {"half_taken": False}))
    if ti > len(vv):
        vr = np.flatnonzero(vv)
        if len(vr) == 0:
            return None
        off = int(vr[-1]); xb = a + off; ex_px = float(cv[off])
        lows = lv[vv]
        worst_low = float(lows.min()) if len(lows) else ex_px
        return P.make_cand(coin, idx, eb, xb, entry, ex_px, "end", worst_low,
                           cost_rt, a5, dt_start,
                           extra=_extra(ent, row, stop0, t1, {"half_taken": False}))
    # half exits at 1R on bar q
    q = a + ti
    half_px = t1
    hiq = float(H[q]); loq = float(L[q])
    peak = max(entry, hiq)
    rest_bar = None; rest_px = None; rest_outcome = None
    if loq <= entry + 1e-12:
        rest_bar = q; rest_px = entry; rest_outcome = "be_after_half"
    else:
        trail_px = max(entry, peak * (1.0 - trail))
        if loq <= trail_px + 1e-12:
            rest_bar = q; rest_px = trail_px; rest_outcome = "trail_same_bar"
    if rest_bar is None:
        if q + 1 >= n:
            rest_bar = q; rest_px = float(C[q]); rest_outcome = "end"
        else:
            sl2 = slice(q + 1, n)
            h2 = H[sl2]; l2 = L[sl2]; c2 = C[sl2]; v2 = VALID[sl2]
            h_for_peak = np.where(v2, h2, -np.inf)
            peaks = np.maximum.accumulate(np.maximum(peak, h_for_peak))
            trail_levels = np.maximum(entry, peaks * (1.0 - trail))
            hit = v2 & (l2 <= trail_levels + 1e-12)
            if hit.any():
                j = int(np.argmax(hit))
                rest_bar = q + 1 + j
                rest_px = float(trail_levels[j])
                rest_outcome = "trail"
            else:
                vr = np.flatnonzero(v2)
                if len(vr):
                    j = int(vr[-1])
                    rest_bar = q + 1 + j
                    rest_px = float(c2[j])
                else:
                    rest_bar = q; rest_px = float(C[q])
                rest_outcome = "end"
    outcome = "half_1r_" + rest_outcome
    # worst mark of the blended position
    lows_q = lv[:ti + 1][vv[:ti + 1]]
    full_min = float(lows_q.min()) if len(lows_q) else entry
    g_half = half_px / entry - 1.0
    g_rest = rest_px / entry - 1.0
    base_gross = 0.5 * g_half + 0.5 * g_rest
    worst_gross = min(base_gross, full_min / entry - 1.0)
    if rest_bar > q:
        sl3 = slice(q + 1, rest_bar + 1)
        l3 = L[sl3]; v3 = VALID[sl3]
        if v3.any():
            min_after = float(l3[v3].min())
            worst_gross = min(worst_gross,
                              0.5 * g_half + 0.5 * (min_after / entry - 1.0))
    worst_base_pct = (min(worst_gross, base_gross) - cost_rt) * 100.0
    base_net_pct = (base_gross - cost_rt) * 100.0
    # depth per leg
    qty_total = ORDER_USD / entry
    v_ent = float(V[eb])
    fit_ent = min(qty_total, max(0.0, v_ent))
    ex_ent = max(0.0, qty_total - fit_ent)
    entry_fill = (fit_ent * entry + ex_ent * float(H[eb])) / qty_total
    leg_qty = qty_total * 0.5

    def leg_exit_fill(px, bar):
        v = float(V[bar])
        fit = min(leg_qty, max(0.0, v))
        ex = max(0.0, leg_qty - fit)
        return (fit * px + ex * float(L[bar])) / leg_qty

    f_h = leg_exit_fill(half_px, q)
    f_r = leg_exit_fill(rest_px, rest_bar)
    net_h = (f_h / entry_fill - 1.0 - cost_rt) * 100.0
    net_r = (f_r / entry_fill - 1.0 - cost_rt) * 100.0
    pnl = ORDER_USD * 0.5 * net_h / 100.0 + ORDER_USD * 0.5 * net_r / 100.0
    net_total = pnl / ORDER_USD * 100.0
    worst_d = worst_base_pct + min(0.0, net_total - base_net_pct)
    extra = _extra(ent, row, stop0, t1, {
        "half_taken": True, "half_exit_bar": int(q), "half_exit_px": round(half_px, 8),
        "trail_pct": trail * 100.0, "rest_outcome": rest_outcome})
    rec = P.make_cand(coin, idx, eb, rest_bar, entry, rest_px, outcome, full_min,
                      cost_rt, a5, dt_start, extra=extra)
    rec["net_pct_base"] = base_net_pct
    rec["worst_base_pct"] = worst_base_pct
    rec["net_d"] = net_total
    rec["worst_d"] = worst_d
    rec["pnl_usd"] = pnl
    rec["worst_usd"] = ORDER_USD * min(0.0, worst_d) / 100.0
    ex_half = max(0.0, 1.0 - float(V[q]) / leg_qty) if leg_qty > 0 else 0.0
    ex_half2 = max(0.0, 1.0 - float(V[rest_bar]) / leg_qty) if leg_qty > 0 else 0.0
    rec["depth"] = {
        "entry_excess_frac": round(ex_ent / qty_total, 6) if qty_total else 0.0,
        "exit_excess_frac": round(0.5 * ex_half + 0.5 * ex_half2, 6),
        "drag_pct": round(net_total - base_net_pct, 6),
    }
    return rec


def row4_cand(a5, ent, idx, coin, cost_rt, dt_start, row):
    """No target; stop to entry at +1%; exit on close below demand zone."""
    H = a5["H"]; L = a5["L"]; C = a5["C"]; VALID = a5["valid"]
    n = len(C)
    eb = int(ent["entry_bar"]); entry = float(ent["entry_px"]); stop0 = float(ent["stop_px"])
    zone_low = float(ent["zone_low"])
    a = eb + 1
    if a >= n:
        return None
    sl = slice(a, n)
    lv = L[sl]; cv = C[sl]; vv = VALID[sl]; hv = H[sl]
    big = len(vv) + 1
    hit_stop = vv & (lv <= stop0 + 1e-12)
    hit_act = vv & (hv >= entry * 1.01 - 1e-12)
    si = int(np.argmax(hit_stop)) if hit_stop.any() else big
    ai = int(np.argmax(hit_act)) if hit_act.any() else big

    def single(xb, ex_px, outcome, zero_idx_slice=None):
        # worst low over entry+1..xb valid
        slw = slice(a, xb + 1)
        lw = L[slw]; vw = VALID[slw]
        worst_low = float(lw[vw].min()) if vw.any() else ex_px
        return P.make_cand(coin, idx, eb, xb, entry, ex_px, outcome, worst_low,
                           cost_rt, a5, dt_start,
                           extra=_extra(ent, row, stop0, None,
                                        {"moved_stop_to_entry": False}))

    if si <= ai and si <= len(vv):
        xb = a + si
        return single(xb, stop0, "stop")
    if ai > len(vv):
        vr = np.flatnonzero(vv)
        if len(vr) == 0:
            return None
        xb = a + int(vr[-1])
        return single(xb, float(C[xb]), "end")
    # activation bar q
    q = a + ai
    loq = float(L[q]); hq = float(H[q]); cq = float(C[q])
    if loq <= entry + 1e-12:
        return single(q, entry, "stop_at_entry")
    if cq < zone_low - 1e-12:
        return single(q, cq, "close_below_zone")
    if q + 1 >= n:
        return single(q, cq, "end")
    sl2 = slice(q + 1, n)
    l2 = L[sl2]; c2 = C[sl2]; v2 = VALID[sl2]
    hs = v2 & (l2 <= entry + 1e-12)
    hc = v2 & (c2 < zone_low - 1e-12)
    si2 = int(np.argmax(hs)) if hs.any() else big
    ci2 = int(np.argmax(hc)) if hc.any() else big
    if si2 <= ci2 and si2 <= len(v2):
        xb = q + 1 + si2
        rec = single(xb, entry, "stop_at_entry")
        rec["moved_stop_to_entry"] = True
        return rec
    if ci2 < si2 and ci2 <= len(v2):
        xb = q + 1 + ci2
        rec = single(xb, float(C[xb]), "close_below_zone")
        rec["moved_stop_to_entry"] = True
        return rec
    vr = np.flatnonzero(v2)
    if len(vr) == 0:
        return single(q, cq, "end")
    xb = q + 1 + int(vr[-1])
    rec = single(xb, float(C[xb]), "end")
    rec["moved_stop_to_entry"] = True
    return rec


def build_row_candidates(a5, entries, row, coin, cost_rt, dt_start,
                         daily_filter=None, slice_offset=0):
    """Build row candidates from the fixed entry events."""
    stats = {"row": row, "entries_in": len(entries)}
    exit_row = daily_filter["exit_row"] if (row == "r6" and daily_filter is not None) else row
    use = list(entries)
    if exit_row == "r5":
        use, st = filter_stop_distance(use)
        stats.update(st)
    if row == "r6" and daily_filter is not None:
        use, st = filter_by_daily(use, daily_filter["daily"], slice_offset)
        stats.update(st)
    out = []
    for idx, ent in enumerate(use, 1):
        if exit_row == "r1":
            rec = target_cand(a5, ent, idx, coin, cost_rt, dt_start, row, 1.5)
        elif exit_row == "r2":
            rec = target_cand(a5, ent, idx, coin, cost_rt, dt_start, row, 2.0)
        elif exit_row in ("r3", "r5"):
            rec = partial_cand(a5, ent, idx, coin, cost_rt, dt_start, row)
        elif exit_row == "r4":
            rec = row4_cand(a5, ent, idx, coin, cost_rt, dt_start, row)
        else:
            raise ValueError(exit_row)
        if rec is not None:
            out.append(rec)
    out.sort(key=lambda c: (c["signal_minute"], c["signal_no"]))
    stats["candidates"] = len(out)
    return out, stats


def payoff(m):
    aw = m.get("avg_win_usd"); al = m.get("avg_loss_usd")
    if aw is None or al is None or abs(al) < 1e-12:
        return None
    return round(aw / abs(al), 4)


def metric_row(label, m):
    return (f"| {label} | {m['trades']} | {m['win_rate']*100:.1f}% | "
            f"{fmt_money(m['avg_win_usd'])} | {fmt_money(m['avg_loss_usd'])} | "
            f"{'-' if payoff(m) is None else f'{payoff(m):.2f}'} | "
            f"{m['passes']}/{m['starts']} | {fmt_days(m['median_days_to_pass'])} | "
            f"{fmt_money(m['net_usd'])} | {fmt_money(m['worst_balance_starts'])} | "
            f"{fmt_money(m['worst_balance_full'])} | {m['floor_touches']} |")


METRIC_HEADER = (
    "| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff ratio | Passes/starts | "
    "Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches |\n"
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
)


def clean(m):
    out = {k: v for k, v in m.items() if k != "starts_rows"}
    out["payoff_ratio"] = payoff(m)
    return out


def rank_key(m):
    med = m.get("median_days_to_pass")
    return (m["passes"], m["net_usd"], -m["floor_touches"], -m["trades"],
            -(med if med is not None else 1e18))


def main():
    t0 = time.time()
    zo = np.load(str(CP.OLD_PATH))
    fresh_path = next((p for p in OL.FRESH_CANDIDATES if p.exists()), None)
    if fresh_path is None:
        raise FileNotFoundError("fresh tape not found")
    zf = np.load(str(fresh_path))
    spreads = M.load_spread()
    zec_cost = spreads["ZECUSD"]["cost_rt"]
    print(f"whole_minutes={WHOLE_MINUTES} days={WHOLE_MINUTES/1440:.4f}", flush=True)

    # ZEC slices: 1m for keeper and daily bias; 5m for entry/exits.
    zec_fresh_1m = P.load_fresh_coin(zf, "ZECUSD")
    zec_whole_1m = P.load_whole_coin(zo, zf, "ZECUSD")
    zec_tune_1m = P.slice_minutes(zec_fresh_1m, 0, TUNE_MINUTES)
    zec_test_1m = P.slice_minutes(zec_fresh_1m, TUNE_MINUTES, FRESH_MINUTES)
    zec_tune_5m = P.resample_5m(zec_tune_1m)
    zec_test_5m = P.resample_5m(zec_test_1m)
    zec_whole_5m = P.resample_5m(zec_whole_1m)
    zec_daily = build_daily_bias(zec_whole_1m)
    print(f"ZEC daily: days={zec_daily['nd']} with50={zec_daily['days_with_50d_sma']} "
          f"bias_long={zec_daily['days_bias_long']}", flush=True)

    keep_tune = P.compute_metrics(P.keeper_candidates(zec_tune_1m, "ZECUSD", zec_cost, DT_TUNE),
                                  TUNE_MINUTES)
    keep_test = P.compute_metrics(P.keeper_candidates(zec_test_1m, "ZECUSD", zec_cost, DT_TEST),
                                  TEST_MINUTES)
    keep_whole = P.compute_metrics(P.keeper_candidates(zec_whole_1m, "ZECUSD", zec_cost, DT_OLD),
                                   WHOLE_MINUTES)
    print(f"KEEPER tune {keep_tune['passes']}/{keep_tune['starts']} net={keep_tune['net_usd']:.2f} "
          f"tr={keep_tune['trades']}", flush=True)

    # Entry events exactly as prior run.
    zec_entries = {
        "tune": P._idea2_entries(zec_tune_5m, zec_cost, DT_TUNE),
        "test": P._idea2_entries(zec_test_5m, zec_cost, DT_TEST),
        "whole": P._idea2_entries(zec_whole_5m, zec_cost, DT_OLD),
    }
    print("ZEC entry events: " + ", ".join(f"{k}={len(v)}" for k, v in zec_entries.items()),
          flush=True)

    slices = {
        "tune": (zec_tune_5m, zec_entries["tune"], DT_TUNE, TUNE_MINUTES, OLD_MINUTES),
        "test": (zec_test_5m, zec_entries["test"], DT_TEST, TEST_MINUTES,
                 OLD_MINUTES + TUNE_MINUTES),
        "whole": (zec_whole_5m, zec_entries["whole"], DT_OLD, WHOLE_MINUTES, 0),
    }

    # Rows 1-5 on ZEC.
    zec_cands = {}
    zec_stats = {}
    zec_metrics = {}
    for rid in ROW_IDS:
        zec_cands[rid] = {}; zec_stats[rid] = {}; zec_metrics[rid] = {}
        for sname, (a5, ents, dt, nmin, off) in slices.items():
            c, st = build_row_candidates(a5, ents, rid, "ZECUSD", zec_cost, dt)
            m = P.compute_metrics(c, nmin)
            zec_cands[rid][sname] = c
            zec_stats[rid][sname] = st
            zec_metrics[rid][sname] = m
            print(f"ZEC {rid} {sname:5s}: tr={m['trades']} wr={m['win_rate']*100:.1f}% "
                  f"pass={m['passes']}/{m['starts']} net={m['net_usd']:.2f} "
                  f"floor={m['floor_touches']}", flush=True)

    # Best exit among rows 1-5 on tune half.
    best_exit_tune = max(ROW_IDS, key=lambda r: rank_key(zec_metrics[r]["tune"]))
    print(f"Best exit r1-r5 on tune: {best_exit_tune}", flush=True)

    # Row 6: best exit + daily 50-day filter.
    zec_cands["r6"] = {}; zec_stats["r6"] = {}; zec_metrics["r6"] = {}
    daily_filter = {"exit_row": best_exit_tune, "daily": zec_daily}
    for sname, (a5, ents, dt, nmin, off) in slices.items():
        c, st = build_row_candidates(a5, ents, "r6", "ZECUSD", zec_cost, dt,
                                     daily_filter=daily_filter, slice_offset=off)
        m = P.compute_metrics(c, nmin)
        zec_cands["r6"][sname] = c
        zec_stats["r6"][sname] = st
        zec_metrics["r6"][sname] = m
        print(f"ZEC r6 {sname:5s}: tr={m['trades']} wr={m['win_rate']*100:.1f}% "
              f"pass={m['passes']}/{m['starts']} net={m['net_usd']:.2f} "
              f"floor={m['floor_touches']} filt={st}", flush=True)

    all_rows = ROW_IDS + ["r6"]
    best_row = max(all_rows, key=lambda r: rank_key(zec_metrics[r]["tune"]))
    print(f"Best row overall on tune: {best_row}", flush=True)

    # All 13 coins, whole year, with the best row.
    coin_best = {}
    all_cands = []
    for coin in COINS:
        cost = spreads[coin]["cost_rt"]
        if coin == "ZECUSD":
            a5 = zec_whole_5m
            daily = zec_daily
            ents = zec_entries["whole"]
            c = zec_cands[best_row]["whole"]
            m = zec_metrics[best_row]["whole"]
            st = zec_stats[best_row]["whole"]
        else:
            a1m = P.load_whole_coin(zo, zf, coin)
            a5 = P.resample_5m(a1m)
            daily = build_daily_bias(a1m)
            del a1m
            ents = P._idea2_entries(a5, cost, DT_OLD)
            df = {"exit_row": best_exit_tune, "daily": daily} if best_row == "r6" else None
            c, st = build_row_candidates(a5, ents, best_row, coin, cost, DT_OLD,
                                         daily_filter=df, slice_offset=0)
            m = P.compute_metrics(c, WHOLE_MINUTES)
        for i, x in enumerate(c, 1):
            x["coin"] = coin
            x["coin_rank"] = P.COIN_RANK[coin]
            x["signal_no"] = i
        c = sorted(c, key=lambda x: (x["signal_minute"], x["coin_rank"], x["signal_no"]))
        coin_best[coin] = {"metrics": clean(m), "entry_events": len(ents),
                           "row_stats": st, "candidates": len(c)}
        all_cands.extend(c)
        print(f"13 {coin:8s} {best_row} tr={m['trades']} wr={m['win_rate']*100:.1f}% "
              f"pass={m['passes']}/{m['starts']} net={m['net_usd']:.2f}", flush=True)

    all_combined = P.compute_metrics(all_cands, WHOLE_MINUTES)
    ranked_coins = sorted(COINS, key=lambda c: (
        coin_best[c]["metrics"]["passes"], coin_best[c]["metrics"]["net_usd"],
        -coin_best[c]["metrics"]["floor_touches"], -coin_best[c]["metrics"]["trades"]),
        reverse=True)
    top3 = ranked_coins[:3]
    print(f"All13 {best_row} combined: pass={all_combined['passes']}/{all_combined['starts']} "
          f"net={all_combined['net_usd']:.2f}; top3={top3}", flush=True)

    # ---------------- Report ----------------
    L = []
    A = L.append
    A("# Demand zone variant round: exit rows and daily 50-day filter (Rambo)")
    A("")
    A(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A("- **POC idea:** dropped and recorded as a failure in `sandbox/FAILED_IDEAS.md`. No new POC work in this round.")
    A("- **Entry:** exactly as tested in `sequence_poc_demand_2026_12_23.py`: 5m UTC bars, 2-bar swing fractal, move up >= 3 candles and >= 1% breaking the previous swing high, zone = last bearish candle at or before the swing low (20-bar search), first return must take at least as many candles as the move, confirmation = zone touch + close above zone high with lower wick >= half body (green) or green engulfing candle, entry on confirmation close, stop 0.3% under zone low. Only row 5 adds the stop-distance skip; only row 6 adds the daily 50-day filter.")
    A("- **Tape and split:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days); old tape joined to fresh from 2026-09-21. ZEC tune half 2026-09-21..2026-11-15 (56 days), test half 2026-11-16..2026-12-23 (37.0625 days).")
    A("- **Metrics:** full greedy slice from day 0 for trades, win rate, average win/loss, payoff ratio and net; every 5th start day for passes, median days, floor touches and worst balance across starts: tune 12, test 8, whole year 72. Payoff ratio = average win $ / abs(average loss $). Depth uses 5m bar volume (partial row applies depth to each half leg at its own exit bar). Own coin spread from `spread_table.json`.")
    A(f"- **Row 6 filter:** daily 50-day: last completed UTC daily close > 50-day simple average of completed daily closes; fewer than 50 completed days => no trade. Daily history from the whole tape from 2026-01-01, so tune and test are warm. Row 6 uses exit **{ROW_LABELS[best_exit_tune]}** (best row 1-5 on the tune half).")
    A(f"- **Best row for the 13-coin run (chosen on ZEC tune half by passes, net, fewer floor touches, fewer trades): {ROW_LABELS[best_row]}.**")
    A("")
    A("## Rows on ZEC — tune half (2026-09-21..2026-11-15)")
    A("")
    A(METRIC_HEADER)
    for rid in all_rows:
        A(metric_row(ROW_LABELS[rid], zec_metrics[rid]["tune"]))
    A(metric_row("Keeper — ZEC tune", keep_tune))
    A("")
    A("## Rows on ZEC — test half (2026-11-16..2026-12-23)")
    A("")
    A(METRIC_HEADER)
    for rid in all_rows:
        A(metric_row(ROW_LABELS[rid], zec_metrics[rid]["test"]))
    A(metric_row("Keeper — ZEC test", keep_test))
    A("")
    A("## Rows on ZEC — whole year (2026-01-01..2026-12-23)")
    A("")
    A(METRIC_HEADER)
    for rid in all_rows:
        A(metric_row(ROW_LABELS[rid], zec_metrics[rid]["whole"]))
    A(metric_row("Keeper — ZEC whole year", keep_whole))
    A("")
    A(f"- **Row 6 filter counts on ZEC:** tune kept {zec_stats['r6']['tune'].get('entries_kept')}/{zec_stats['r6']['tune'].get('entries_in')} entries, "
      f"test kept {zec_stats['r6']['test'].get('entries_kept')}/{zec_stats['r6']['test'].get('entries_in')} entries, "
      f"whole kept {zec_stats['r6']['whole'].get('entries_kept')}/{zec_stats['r6']['whole'].get('entries_in')} entries.")
    if zec_metrics["r6"]["test"]["trades"] == 0:
        A("- **Row 6 test half:** the daily 50-day filter blocked every ZEC entry in the test half (daily close stayed below its 50-day average), so row 6 took 0 trades on the test half.")
    A("")
    A(f"## Best row ({ROW_LABELS[best_row]}) on all 13 coins, whole year")
    A("")
    A(METRIC_HEADER)
    for coin in COINS:
        A(metric_row(f"{best_row} — {coin}", coin_best[coin]["metrics"]))
    A(metric_row(f"{best_row} — all 13 combined (one position)", all_combined))
    A(metric_row("Keeper — ZEC whole year (same tape)", keep_whole))
    A("")
    A(f"- **Top three coins by passes then net:** {', '.join(top3)}.")
    for i, c in enumerate(top3, 1):
        m = coin_best[c]["metrics"]
        A(f"  {i}. {c}: {m['passes']}/{m['starts']} passes, median {fmt_days(m['median_days_to_pass'])} days, "
          f"net {fmt_money(m['net_usd'])}, win rate {m['win_rate']*100:.1f}%, payoff {payoff(m) if payoff(m) is not None else '-'}, "
          f"floor touches {m['floor_touches']}.")
    A("")
    # Plain answers
    profitable = [rid for rid in all_rows if zec_metrics[rid]["whole"]["net_usd"] > 0]
    test_prof = [rid for rid in all_rows if zec_metrics[rid]["test"]["net_usd"] > 0]
    tune_prof = [rid for rid in all_rows if zec_metrics[rid]["tune"]["net_usd"] > 0]
    aw_best = max(all_rows, key=lambda r: (zec_metrics[r]["whole"]["avg_win_usd"] or -1e18))
    pay_best = max(all_rows, key=lambda r: (payoff(zec_metrics[r]["whole"]) or -1e18))
    r4 = zec_metrics["r4"]
    A("## Plain answer")
    A("")
    if profitable == ["r4"]:
        A(f"- **Profit:** No row turns the 57.9% win rate into a dependable profit. On the whole year only row 4 is net positive "
          f"({fmt_money(r4['whole']['net_usd'])}), and that comes from **{r4['whole']['wins']} win in {r4['whole']['trades']} trades** "
          f"(average win {fmt_money(r4['whole']['avg_win_usd'])}). Row 4 made {r4['tune']['win_rate']*100:.1f}% wins on tune and "
          f"{r4['test']['win_rate']*100:.1f}% wins on test and lost there ({fmt_money(r4['tune']['net_usd'])} tune, "
          f"{fmt_money(r4['test']['net_usd'])} test). Rows 1-3, 5 and 6 all have negative whole-year net. "
          f"Tune-half positive net rows: {', '.join(tune_prof) if tune_prof else 'none'}; test-half positive net rows: "
          f"{', '.join(test_prof) if test_prof else 'none'} (r5 test is {fmt_money(zec_metrics['r5']['test']['net_usd'])} on {zec_metrics['r5']['test']['trades']} trades).")
    elif profitable:
        A("- **Profit:** whole-year net is positive for: " + ", ".join(
            f"{ROW_LABELS[r]} ({fmt_money(zec_metrics[r]['whole']['net_usd'])})" for r in profitable)
          + f". Tune-half positive net rows: {', '.join(tune_prof) if tune_prof else 'none'}; test-half positive net rows: "
          f"{', '.join(test_prof) if test_prof else 'none'}.")
    else:
        A("- **Profit:** No row turns the 57.9% win rate into a whole-year profit on ZEC; every row still has negative whole-year net.")
    A(f"- **Keeps the most of each win:** row 4 (no target) has the biggest average win and payoff on the whole year "
      f"({fmt_money(zec_metrics[aw_best]['whole']['avg_win_usd'])}, {payoff(zec_metrics[pay_best]['whole']):.2f}x), but that is "
      f"one outlier runner in {r4['whole']['trades']} trades (win rate {r4['whole']['win_rate']*100:.1f}%). Among rows with a normal win sample, "
      f"**row 2 (target 2R)** keeps the most per win: average win {fmt_money(zec_metrics['r2']['whole']['avg_win_usd'])}, "
      f"payoff {payoff(zec_metrics['r2']['whole']):.2f}x; row 1 is {fmt_money(zec_metrics['r1']['whole']['avg_win_usd'])} at "
      f"{payoff(zec_metrics['r1']['whole']):.2f}x; row 3 trail gives back wins: average win {fmt_money(zec_metrics['r3']['whole']['avg_win_usd'])}, "
      f"payoff {payoff(zec_metrics['r3']['whole']):.2f}x.")
    A(f"- **Best-row note:** every row had 0 tune-half passes, so the tune rule picked row 5 by net ({fmt_money(zec_metrics['r5']['tune']['net_usd'])} on {zec_metrics['r5']['tune']['trades']} trades) and row 6 then edged it by net ({fmt_money(zec_metrics['r6']['tune']['net_usd'])} on {zec_metrics['r6']['tune']['trades']} trades). The row-6 sample is thin: 8 tune trades, 0 test trades, 47 whole-year trades.")
    A(f"- **Against the keeper on the whole year:** keeper {keep_whole['passes']}/{keep_whole['starts']} passes, median "
      f"{fmt_days(keep_whole['median_days_to_pass'])} days, net {fmt_money(keep_whole['net_usd'])}, payoff "
      f"{payoff(keep_whole) if payoff(keep_whole) is not None else '-'}; best row {best_row} "
      f"{zec_metrics[best_row]['whole']['passes']}/{zec_metrics[best_row]['whole']['starts']} passes, "
      f"net {fmt_money(zec_metrics[best_row]['whole']['net_usd'])}.")
    A("")
    A("## Result and what is needed from Anthony")
    A("")
    A("- Result: the POC pullback is recorded as a failure. The demand-zone exit rows are above; no live change was made.")
    A("- Need from Anthony: decide whether any row deserves a further round or whether the demand-zone entry is dropped too. No new work started beyond this round.")
    A("")
    A("## Limits")
    A("")
    for x in [
        "5m bars hide the order inside a candle; stop-first on same-bar ties is conservative. For r3 the trail uses the current bar high after the old stop check, and the entry stop is checked before the trail on the half-out bar.",
        "r4 moves the stop to entry for the bar after the +1% bar (and exits at entry if the same +1% bar falls back to entry).",
        "Depth on r3/r5 applies each half leg against its own exit bar's volume; on the same-bar half+rest exit the two half legs are checked separately against that bar's volume.",
        "Selection of row 6 exit and final best row uses the ZEC tune half only; the test half is an out-of-sample check. Whole-year wins include all quarters.",
    ]:
        A("- " + x)
    A("")
    A("Files: `sweep_out/sequence_demand_variants_rambo.json`, `sequence_demand_variants_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_demand_variants_result_v1",
        "kind": "demand_zone_exit_variants",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "poc_idea_recorded_as_failure": True,
        "whole_tape_days": round(WHOLE_MINUTES / 1440.0, 4),
        "split": {"tune": "2026-09-21 00:00 to 2026-11-16 00:00 (56d)",
                  "test": "2026-11-16 00:00 to 2026-12-23 01:30 (37.0625d)",
                  "start_step_days": START_STEP},
        "entry": "Fixed demand-zone entry from sequence_poc_demand_2026_12_23.py",
        "rows": {rid: ROW_LABELS[rid] for rid in all_rows},
        "row6_exit_row": best_exit_tune,
        "best_row": best_row,
        "zec_daily_bias": {"nd": int(zec_daily["nd"]),
                          "days_with_50d_sma": int(zec_daily["days_with_50d_sma"]),
                          "days_bias_long": int(zec_daily["days_bias_long"])},
        "zec": {rid: {"tune": clean(zec_metrics[rid]["tune"]),
                      "test": clean(zec_metrics[rid]["test"]),
                      "whole": clean(zec_metrics[rid]["whole"]),
                      "stats": zec_stats[rid],
                      "outcomes_whole": zec_metrics[rid]["whole"]["outcomes"]}
                for rid in all_rows},
        "keeper": {"tune": clean(keep_tune), "test": clean(keep_test),
                   "whole": clean(keep_whole)},
        "all13": {"row": best_row, "coins": coin_best,
                  "top3": top3,
                  "combined": clean(all_combined)},
        "plain": {"profitable_rows_whole": profitable,
                  "profitable_rows_tune": tune_prof,
                  "profitable_rows_test": test_prof,
                  "biggest_avg_win_row_whole": aw_best,
                  "highest_payoff_row_whole": pay_best},
        "result": ("No row turns the 57.9% win rate into a whole-year profit."
                   if not profitable else
                   "Positive whole-year rows: " + ", ".join(profitable)),
        "need_from_anthony": "Decide whether any row gets more work or the demand-zone entry is dropped too. No live change made.",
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
