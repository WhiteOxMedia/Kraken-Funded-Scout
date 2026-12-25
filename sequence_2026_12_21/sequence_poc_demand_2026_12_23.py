"""Two of Anthony's own ideas on 5-minute bars: volume POC pullback and demand zone.

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or tier was touched.

Tape: whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days),
old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).
ZEC tune half: 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days).
ZEC test half: 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days).

Bars: UTC-aligned 5-minute bars built from the 1m tape. Open = first valid
1m open, high = max high, low = min low, close = last valid close, volume =
sum of valid 1m volume. Invalid 5m buckets are skipped.
Swing high/low: fractal with 2 bars each side (5m bars). Confirmed 2 bars later.

Idea 1 - volume POC pullback (exactly as Anthony coded it):
  * Bullish trend: last swing point is a higher low, then a higher high that
    is at least 0.5% above the previous swing high. The previous swing high
    must come before the higher low.
  * Volume profile over the higher-low bar to the higher-high bar: price range
    from higher-low low to higher-high high, 40 equal bins; each 5m bar's full
    volume is added to the bin that holds its close. POC = bin with most volume.
  * Pullback: price comes back into the POC bin (bar range overlaps the bin).
    Buy when a 5m candle closes above the POC bin after the touch. Cancel if a
    candle closes below the higher low before entry.
  * Stop = 0.3% under POC bin low. Target = recent high (higher-high high).
    No fixed time target. Exit when a candle closes under POC bin low
    (close < POC bin low). Stop first on a same-bar tie; target before the
    close-based exit on a same-bar tie. If still open at slice end, exit at
    the last valid bar close.

Idea 2 - demand zone (exactly as Anthony coded it):
  * Move up: from a confirmed swing low, at least 3 candles, total move from
    the swing low to the breaking bar high >= 1%, and the high breaks the
    previous swing high. A lower low before the break cancels the move.
  * Zone: high to low of the last bearish candle at or before the swing low
    (search back up to 20 bars). If none, skip.
  * Slow return: first return into the zone (bar range overlaps the zone) must
    take at least as many candles as the move up (return bar - break bar >=
    move candles). A faster return is discarded. Close below zone low before
    the return cancels it.
  * Confirmation: a candle that touches the zone and closes above zone high,
    with a lower wick at least half its body (green candle), OR a green
    engulfing candle (previous candle red, open <= prev close, close >= prev
    open) that touches the zone. Entry at that candle's close. Cancel if a
    candle closes below zone low before confirmation.
  * Stop = 0.3% under zone low. Three targets: previous swing high, 1:3
    reward, 1:5 reward. No fixed time target. Stop first on same-bar tie.
    If still open at slice end, exit at last valid bar close.

Contest path used for every metric: $1,000 start, target +12% ($1,120),
floor -3% ($970); floor checked on worst open mark and realised close;
full $1,000 slot, one position, no swap. Trades and net are the full greedy
walk of the slice from its day 0. Passes, median days, floor touches and
worst balance come from one contest from every 5th start day in the slice:
tune 12 starts, test 8 starts, whole year 72 starts.

Depth fills: order qty = $1,000 / entry price; excess over the 5m entry bar
volume fills at that bar's high; excess over the 5m exit bar volume fills at
that bar's low. Own coin round-trip spread from spread_table.json. Keeper
uses the same engine on the 1m tape with its own spread (no depth, same as
the keeper reports).

Selection for Idea 2: best target on the tune half by passes, then net, then
fewer floor touches, then fewer trades. The test half never picks a setting.
Both ideas are then run whole year on ZEC and on all 13 contest coins.

Deliverables: JSON + report, committed and pushed to sandbox-results.
"""
from __future__ import annotations

import collections
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_one_life_funded_2026_12_23 as OL
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP
import sequence_zec_winner_old_whole_2026_12_23 as ZW

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_poc_demand_rambo.json"
OUT_MD = HERE / "SEQUENCE_POC_DEMAND_RAMBO_REPORT.md"

COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
COIN_RANK = {c: i for i, c in enumerate(COINS)}

FRESH_OFFSET_DAY = 1
FRESH_MINUTES = 134010
TUNE_MINUTES = 56 * 1440
TEST_MINUTES = FRESH_MINUTES - TUNE_MINUTES
WHOLE_MINUTES = 263 * 1440 + FRESH_MINUTES
DT_OLD = datetime(2026, 1, 1, tzinfo=timezone.utc)
DT_TUNE = datetime(2026, 9, 21, tzinfo=timezone.utc)
DT_TEST = datetime(2026, 11, 16, tzinfo=timezone.utc)
START_STEP = 5
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
ORDER_USD = 1000.0
BAR_MIN = 5
SWING_K = 2
STOP_BELOW_ZONE = 0.003
IDEA2_TARGETS = ["prev_high", "r3", "r5"]
TARGET_LABEL = {"prev_high": "previous swing high", "r3": "1:3 reward", "r5": "1:5 reward"}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_pct(x):
    return "-" if x is None else f"{x:.2f}%"


def iso(dt_start, minute):
    return (dt_start + __import__("datetime").timedelta(minutes=float(minute))).isoformat()


def slice_minutes(arr, a, b):
    out = {}
    for k in arr:
        out[k] = arr[k][int(a):int(b)]
    return out


def resample_5m(arr):
    """UTC-aligned 5-minute bars from 1m arrays."""
    n = len(arr["C"])
    assert n % BAR_MIN == 0, n
    nb = n // BAR_MIN
    ok = arr["valid"].reshape(nb, BAR_MIN)
    o = arr["O"].reshape(nb, BAR_MIN)
    h = arr["H"].reshape(nb, BAR_MIN)
    l = arr["L"].reshape(nb, BAR_MIN)
    c = arr["C"].reshape(nb, BAR_MIN)
    v = np.where(np.isfinite(arr["V"]), arr["V"], 0.0).reshape(nb, BAR_MIN)
    has = ok.any(axis=1)
    first = np.argmax(ok, axis=1)
    last = BAR_MIN - 1 - np.argmax(ok[:, ::-1], axis=1)
    rows = np.arange(nb)
    o5 = o[rows, first]
    c5 = c[rows, last]
    h5 = np.where(ok, h, -np.inf).max(axis=1)
    l5 = np.where(ok, l, np.inf).min(axis=1)
    v5 = np.where(ok, v, 0.0).sum(axis=1)
    valid5 = (has & np.isfinite(o5) & (o5 > 0) & np.isfinite(h5) & (h5 > 0)
              & np.isfinite(l5) & (l5 > 0) & np.isfinite(c5) & (c5 > 0))
    return {"O": o5, "H": h5, "L": l5, "C": c5, "V": v5, "valid": valid5}


def swing_events(a5):
    """Confirmed fractal swing points: (confirm_bar, kind, bar, price)."""
    H = a5["H"]; L = a5["L"]; V = a5["valid"]
    n = len(H)
    k = SWING_K
    out = []
    for i in range(k, n - k):
        if not V[i]:
            continue
        if not V[i - k:i + k + 1].all():
            continue
        if H[i] > H[i - k:i].max() and H[i] >= H[i + 1:i + k + 1].max():
            out.append((i + k, "high", i, float(H[i])))
            continue
        if L[i] < L[i - k:i].min() and L[i] <= L[i + 1:i + k + 1].min():
            out.append((i + k, "low", i, float(L[i])))
    return out


def depth_fill(t, cost_rt, order=ORDER_USD):
    entry_base = float(t["entry_px"])
    qty = order / entry_base
    v_ent = float(t["entry_bar_vol"])
    fit_ent = min(qty, max(0.0, v_ent))
    ex_ent = max(0.0, qty - fit_ent)
    entry_fill = (fit_ent * entry_base + ex_ent * float(t["entry_bar_high"])) / qty
    v_ex = float(t["exit_bar_vol"])
    fit_ex = min(qty, max(0.0, v_ex))
    ex_ex = max(0.0, qty - fit_ex)
    exit_fill = (fit_ex * float(t["exit_base_px"]) + ex_ex * float(t["exit_bar_low"])) / qty
    gross = exit_fill / entry_fill - 1.0
    net = (gross - cost_rt) * 100.0
    base = float(t["net_pct_base"])
    worst = float(t["worst_base_pct"]) + min(0.0, net - base)
    dinfo = {
        "entry_excess_frac": round(ex_ent / qty, 6) if qty else 0.0,
        "exit_excess_frac": round(ex_ex / qty, 6) if qty else 0.0,
        "drag_pct": round(net - base, 6),
    }
    return net, worst, dinfo


def make_cand(coin, signal_no, entry_bar, exit_bar, entry_px, exit_px, outcome,
              worst_low, cost_rt, a5, dt_start, extra=None):
    entry_minute = int((entry_bar + 1) * BAR_MIN)
    exit_minute = int((exit_bar + 1) * BAR_MIN)
    gross = exit_px / entry_px - 1.0
    worst_g = min(gross, worst_low / entry_px - 1.0)
    rec = {
        "coin": coin,
        "signal_no": int(signal_no),
        "coin_rank": COIN_RANK.get(coin, 999),
        "signal_bar": int(entry_bar),
        "signal_minute": entry_minute,
        "entry_bar": int(entry_bar),
        "entry_minute": entry_minute,
        "entry_day": int(entry_minute // 1440),
        "entry_iso": iso(dt_start, entry_minute),
        "entry_px": float(entry_px),
        "exit_bar": int(exit_bar),
        "exit_minute": exit_minute,
        "exit_day": int(exit_minute // 1440),
        "exit_iso": iso(dt_start, exit_minute),
        "exit_px": float(exit_px),
        "exit_base_px": float(exit_px),
        "outcome": outcome,
        "net_pct_base": (gross - cost_rt) * 100.0,
        "worst_base_pct": (worst_g - cost_rt) * 100.0,
        "entry_bar_high": float(a5["H"][entry_bar]),
        "entry_bar_low": float(a5["L"][entry_bar]),
        "entry_bar_vol": float(a5["V"][entry_bar]),
        "exit_bar_high": float(a5["H"][exit_bar]),
        "exit_bar_low": float(a5["L"][exit_bar]),
        "exit_bar_vol": float(a5["V"][exit_bar]),
        "bar_minutes": BAR_MIN,
    }
    if extra:
        rec.update(extra)
    net_d, worst_d, dinfo = depth_fill(rec, cost_rt)
    rec["net_d"] = net_d
    rec["worst_d"] = worst_d
    rec["depth"] = dinfo
    rec["pnl_usd"] = ORDER_USD * net_d / 100.0
    rec["worst_usd"] = ORDER_USD * min(0.0, worst_d) / 100.0
    return rec


def exit_scan(a5, entry_bar, entry_px, stop_px, target_px, close_exit_px=None):
    """Vectorised exit scan from the bar after entry to slice end."""
    H = a5["H"]; L = a5["L"]; C = a5["C"]; V = a5["valid"]
    n = len(C)
    a = entry_bar + 1
    if a >= n:
        return None
    sl = slice(a, n)
    hv = H[sl]; lv = L[sl]; cv = C[sl]; vv = V[sl]
    hit_stop = vv & (lv <= stop_px + 1e-12)
    hit_tgt = vv & (hv >= target_px - 1e-12)
    if close_exit_px is not None:
        hit_close = vv & (cv < close_exit_px - 1e-12)
    else:
        hit_close = np.zeros(len(vv), dtype=bool)
    big = len(vv) + 1
    si = int(np.argmax(hit_stop)) if hit_stop.any() else big
    ti = int(np.argmax(hit_tgt)) if hit_tgt.any() else big
    ci = int(np.argmax(hit_close)) if hit_close.any() else big
    if si <= ti and si <= ci and si <= len(vv):
        off = si; ex_px = float(stop_px); outcome = "stop"
    elif ti < si and ti <= ci and ti <= len(vv):
        off = ti; ex_px = float(target_px); outcome = "target"
    elif ci < si and ci < ti and ci <= len(vv):
        off = ci; ex_px = float(cv[ci]); outcome = "close_below"
    else:
        valid_rel = np.flatnonzero(vv)
        if len(valid_rel) == 0:
            return None
        off = int(valid_rel[-1]); ex_px = float(cv[off]); outcome = "end"
    xb = a + off
    lo_slice = lv[:off + 1]
    lo_slice = lo_slice[vv[:off + 1]]
    worst_low = float(lo_slice.min()) if len(lo_slice) else float(ex_px)
    return xb, ex_px, outcome, worst_low


def idea1_events(a5, cost_rt, dt_start):
    """All entries for Idea 1 on one coin slice."""
    H = a5["H"]; L = a5["L"]; C = a5["C"]; V = a5["V"]; VALID = a5["valid"]
    n = len(C)
    events = swing_events(a5)
    swings = []
    cands = []
    counter = 0
    for confirm, kind, bar, price in events:
        if kind == "high":
            if swings and swings[-1][0] == "low":
                lows = [p for p in swings if p[0] == "low"]
                highs = [p for p in swings if p[0] == "high"]
                if len(lows) >= 2 and len(highs) >= 1:
                    l2 = lows[-1]; l1 = lows[-2]; h1 = highs[-1]
                    # higher low then higher high >= 0.5% above previous high
                    if (l2[2] > l1[2] and l2[1] < bar and h1[1] < l2[1]
                            and price >= h1[2] * 1.005 - 1e-12):
                        lb = l2[1]; hb = bar
                        lo = float(L[lb]); hi = float(H[hb])
                        if hi > lo and V[lb:hb + 1].sum() > 0:
                            rng = hi - lo
                            step = rng / 40.0
                            idx = np.floor((C[lb:hb + 1] - lo) / step).astype(int)
                            idx = np.clip(idx, 0, 39)
                            prof = np.zeros(40, dtype=np.float64)
                            vv = V[lb:hb + 1]
                            good = VALID[lb:hb + 1] & np.isfinite(vv)
                            np.add.at(prof, idx[good], vv[good])
                            poc = int(np.argmax(prof))
                            bin_low = lo + poc * step
                            bin_high = lo + (poc + 1) * step
                            c0 = max(confirm, hb + 1)
                            if c0 < n:
                                sl = slice(c0, n)
                                vv2 = VALID[sl]; ll = L[sl]; hh = H[sl]; cc = C[sl]
                                touch = vv2 & (ll <= bin_high) & (hh >= bin_low)
                                close_ok = vv2 & (cc > bin_high)
                                broken = vv2 & (cc < lo)
                                cum_touch = np.cumsum(touch)
                                mask = close_ok & (cum_touch > 0)
                                if mask.any():
                                    q_rel = int(np.argmax(mask))
                                    if not (q_rel > 0 and broken[:q_rel].any()):
                                        q = c0 + q_rel
                                        entry_px = float(C[q])
                                        stop_px = bin_low * (1.0 - STOP_BELOW_ZONE)
                                        res = exit_scan(a5, q, entry_px, stop_px,
                                                        hi, close_exit_px=bin_low)
                                        if res is not None:
                                            xb, ex_px, outcome, worst_low = res
                                            counter += 1
                                            cands.append(make_cand(
                                                None, counter, q, xb, entry_px, ex_px,
                                                outcome, worst_low, cost_rt, a5, dt_start,
                                                extra={"poc_bin_low": round(bin_low, 8),
                                                       "poc_bin_high": round(bin_high, 8),
                                                       "stop_px": round(stop_px, 8),
                                                       "target_px": round(hi, 8),
                                                       "higher_low_px": round(lo, 8),
                                                       "poc_bins": 40}))
        swings.append((kind, bar, price))
    return cands


def _idea2_entries(a5, cost_rt, dt_start):
    """Entry events for Idea 2 (independent of target)."""
    H = a5["H"]; L = a5["L"]; O = a5["O"]; C = a5["C"]; VALID = a5["valid"]
    n = len(C)
    events = swing_events(a5)
    highs = []
    entries = []
    for confirm, kind, s, price in events:
        if kind == "high":
            highs.append((s, price))
            continue
        # swing low at bar s
        prev_highs = [x for x in highs if x[0] < s]
        if not prev_highs:
            continue
        prev_high_bar, prev_high_px = max(prev_highs, key=lambda x: x[0])
        low_s = float(L[s])
        if prev_high_px <= low_s:
            continue
        e0 = s + 3
        if e0 >= n:
            continue
        sl = slice(e0, n)
        vv = VALID[sl]; hh = H[sl]; ll = L[sl]; cc = C[sl]
        brk = vv & (hh > prev_high_px) & (hh / low_s - 1.0 >= 0.01 - 1e-12)
        if not brk.any():
            continue
        e_rel = int(np.argmax(brk))
        lower = vv & (ll < low_s - 1e-12)
        if lower.any() and int(np.argmax(lower)) < e_rel:
            continue
        e = e0 + e_rel
        N = e - s
        if N < 3:
            continue
        # zone: last bearish candle at or before the swing low
        j = None
        for q in range(s, max(-1, s - 21), -1):
            if VALID[q] and C[q] < O[q] - 1e-12:
                j = q
                break
        if j is None:
            continue
        z_hi = float(H[j]); z_lo = float(L[j])
        if z_hi <= z_lo or z_lo <= 0:
            continue
        # first return into the zone after the break bar
        if e + 1 >= n:
            continue
        sl2 = slice(e + 1, n)
        vv2 = VALID[sl2]; hh2 = H[sl2]; ll2 = L[sl2]; cc2 = C[sl2]
        touch2 = vv2 & (ll2 <= z_hi) & (hh2 >= z_lo)
        if not touch2.any():
            continue
        r_rel = int(np.argmax(touch2))
        r = e + 1 + r_rel
        if r - e < N:
            continue
        broken_before = vv2[:r_rel] & (cc2[:r_rel] < z_lo - 1e-12)
        if broken_before.any():
            continue
        # confirmation from r onward
        sl3 = slice(r, n)
        vv3 = VALID[sl3]; hh3 = H[sl3]; ll3 = L[sl3]; oo3 = O[sl3]; cc3 = C[sl3]
        touch3 = vv3 & (ll3 <= z_hi) & (hh3 >= z_lo)
        above = vv3 & (cc3 > z_hi + 1e-12)
        green = cc3 > oo3 + 1e-12
        body = cc3 - oo3
        lower_wick = oo3 - ll3
        wick_ok = green & (lower_wick >= 0.5 * body - 1e-12)
        # bullish engulfing: previous bar valid and red, open <= prev close, close >= prev open
        prev_idx = np.arange(r, n) - 1
        prev_ok = np.zeros(len(vv3), dtype=bool)
        prev_red = np.zeros(len(vv3), dtype=bool)
        prev_o = np.zeros(len(vv3)); prev_c = np.zeros(len(vv3))
        m = prev_idx >= 0
        if m.any():
            pi = prev_idx[m]
            prev_o[m] = O[pi]; prev_c[m] = C[pi]
            prev_ok[m] = VALID[pi]
            prev_red[m] = C[pi] < O[pi] - 1e-12
        engulf = (green & prev_ok & prev_red
                  & (oo3 <= prev_c + 1e-12) & (cc3 >= prev_o - 1e-12))
        confirm_mask = touch3 & above & (wick_ok | engulf)
        if not confirm_mask.any():
            continue
        c_rel = int(np.argmax(confirm_mask))
        broken_mid = np.zeros(len(vv3), dtype=bool)
        if c_rel > 0:
            broken_mid = vv3[:c_rel] & (cc3[:c_rel] < z_lo - 1e-12)
        if broken_mid.any():
            continue
        cbar = r + c_rel
        entry_px = float(C[cbar])
        stop_px = z_lo * (1.0 - STOP_BELOW_ZONE)
        if stop_px <= 0 or entry_px <= stop_px:
            continue
        entries.append({
            "entry_bar": cbar,
            "entry_px": entry_px,
            "stop_px": stop_px,
            "prev_high_px": float(prev_high_px),
            "zone_high": z_hi,
            "zone_low": z_lo,
            "move_candles": int(N),
            "return_candles": int(r - e),
            "zone_bar": int(j),
        })
    return entries


def idea2_candidates(a5, entries, target_kind, coin, cost_rt, dt_start):
    out = []
    for i, ent in enumerate(entries, 1):
        eb = ent["entry_bar"]; entry_px = ent["entry_px"]; stop_px = ent["stop_px"]
        risk = entry_px - stop_px
        if risk <= 0:
            continue
        if target_kind == "prev_high":
            tgt = ent["prev_high_px"]
        elif target_kind == "r3":
            tgt = entry_px + 3.0 * risk
        else:
            tgt = entry_px + 5.0 * risk
        if tgt <= entry_px:
            continue
        res = exit_scan(a5, eb, entry_px, stop_px, tgt, close_exit_px=None)
        if res is None:
            continue
        xb, ex_px, outcome, worst_low = res
        c = make_cand(coin, i, eb, xb, entry_px, ex_px, outcome, worst_low,
                      cost_rt, a5, dt_start,
                      extra={"stop_px": round(stop_px, 8),
                             "target_px": round(tgt, 8),
                             "target_kind": target_kind,
                             "zone_high": round(ent["zone_high"], 8),
                             "zone_low": round(ent["zone_low"], 8),
                             "move_candles": ent["move_candles"],
                             "return_candles": ent["return_candles"]})
        out.append(c)
    return out


def keeper_candidates(arr1m, coin, cost_rt, dt_start):
    recs = OL.build_fast_tight(arr1m, coin, cost_rt, dt_start)
    out = []
    for r in recs:
        c = dict(r)
        c["coin_rank"] = COIN_RANK.get(coin, 999)
        c["signal_minute"] = int(c["signal_bar"])
        c["pnl_usd"] = ORDER_USD * float(c["net_pct_base"]) / 100.0
        c["worst_usd"] = ORDER_USD * min(0.0, float(c["worst_base_pct"])) / 100.0
        out.append(c)
    out.sort(key=lambda c: (c["signal_minute"], c["signal_no"]))
    return out


def contest_walk(seq):
    bal = START_BAL
    worst = START_BAL
    for t in seq:
        wm = bal + t["worst_usd"]
        worst = min(worst, wm)
        nb = bal + t["pnl_usd"]
        worst = min(worst, nb)
        if wm <= FLOOR_BAL + 1e-9:
            return {"pass": False, "result": "FAIL_floor", "minute": int(t["entry_minute"]),
                    "worst_balance": worst, "floor_touch": {"at": "open_mark"}}
        bal = nb
        if bal <= FLOOR_BAL + 1e-9:
            return {"pass": False, "result": "FAIL_floor", "minute": int(t["exit_minute"]),
                    "worst_balance": worst, "floor_touch": {"at": "close"}}
        if bal >= TARGET_BAL - 1e-9:
            return {"pass": True, "result": "PASS", "minute": int(t["exit_minute"]),
                    "worst_balance": worst, "floor_touch": None}
    return {"pass": False, "result": "FAIL_no_target", "minute": None,
            "worst_balance": worst, "floor_touch": None}


def compute_metrics(cands, slice_minutes_len):
    days_total = int(slice_minutes_len // 1440)
    starts = list(range(0, days_total, START_STEP))
    cs = sorted(cands, key=lambda c: (c["signal_minute"], c.get("coin_rank", 999),
                                      c["signal_no"]))

    def greedy(start_min):
        out = []
        last_exit = -1
        for c in cs:
            if int(c["signal_minute"]) < int(start_min):
                continue
            if int(c["entry_minute"]) < last_exit:
                continue
            out.append(c)
            last_exit = int(c["exit_minute"])
        return out

    full = greedy(0)
    pnls = [float(t["pnl_usd"]) for t in full]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    bal = START_BAL
    worst_full = START_BAL
    for t in full:
        worst_full = min(worst_full, bal + float(t["worst_usd"]))
        bal += float(t["pnl_usd"])
        worst_full = min(worst_full, bal)
    rows = []
    for s in starts:
        sm = int(s) * 1440
        seq = greedy(sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False, "result": "FAIL_no_trades",
                         "days": None, "floor_touch": None,
                         "worst_balance": START_BAL, "trades_executed": 0})
            continue
        w = contest_walk(seq)
        d = round((w["minute"] - sm) / 1440.0, 4) if w["minute"] is not None else None
        rows.append({"start_day": int(s), "pass": bool(w["pass"]),
                     "result": w["result"], "days": d,
                     "floor_touch": w["floor_touch"],
                     "worst_balance": round(float(w["worst_balance"]), 4),
                     "trades_executed": len(seq)})
    pass_days = [r["days"] for r in rows if r["pass"] and r["days"] is not None]
    outcomes = dict(collections.Counter(t["outcome"] for t in full))
    return {
        "trades": len(full),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(full), 4) if full else 0.0,
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else None,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else None,
        "net_usd": round(sum(pnls), 2),
        "worst_balance_full": round(float(worst_full), 2),
        "outcomes": outcomes,
        "starts": len(starts),
        "passes": len(pass_days),
        "pass_pct": round(100.0 * len(pass_days) / len(starts), 2) if starts else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 4) if pass_days else None,
        "best_days_to_pass": round(float(min(pass_days)), 4) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 4) if pass_days else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_trade_starts": sum(1 for r in rows if r["result"] == "FAIL_no_trades"),
        "worst_balance_starts": round(min(r["worst_balance"] for r in rows), 2) if rows else START_BAL,
        "starts_rows": rows,
    }


def metric_row(label, m):
    return (f"| {label} | {m['trades']} | {m['win_rate']*100:.1f}% | "
            f"{fmt_money(m['avg_win_usd'])} | {fmt_money(m['avg_loss_usd'])} | "
            f"{m['passes']}/{m['starts']} | {fmt_days(m['median_days_to_pass'])} | "
            f"{fmt_money(m['net_usd'])} | {fmt_money(m['worst_balance_starts'])} | "
            f"{fmt_money(m['worst_balance_full'])} | {m['floor_touches']} |")


METRIC_HEADER = (
    "| Run | Trades | Win rate | Avg win $ | Avg loss $ | Passes/starts | Median days to pass | "
    "Net $ | Worst balance across starts $ | Worst balance full walk $ | Floor touches |\n"
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
)


def clean_metric(m):
    out = {k: v for k, v in m.items() if k != "starts_rows"}
    return out


def load_fresh_coin(zf, coin):
    arr = M.load_coin_slice(zf, coin, FRESH_OFFSET_DAY, math.ceil(FRESH_MINUTES / 1440))
    return OL.trim_arr(arr, FRESH_MINUTES)


def load_whole_coin(zo, zf, coin):
    old = M.load_coin_slice(zo, coin, 0, 263)
    fresh = load_fresh_coin(zf, coin)
    out = {}
    for k in old:
        out[k] = np.concatenate([old[k], fresh[k]])
    return out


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

    # ZEC 1m slices for keeper and 5m slices for the two ideas.
    zec_fresh_1m = load_fresh_coin(zf, "ZECUSD")
    zec_tune_1m = slice_minutes(zec_fresh_1m, 0, TUNE_MINUTES)
    zec_test_1m = slice_minutes(zec_fresh_1m, TUNE_MINUTES, FRESH_MINUTES)
    zec_whole_1m = load_whole_coin(zo, zf, "ZECUSD")
    zec_tune_5m = resample_5m(zec_tune_1m)
    zec_test_5m = resample_5m(zec_test_1m)
    zec_whole_5m = resample_5m(zec_whole_1m)
    print(f"ZEC 5m bars tune={len(zec_tune_5m['C'])} test={len(zec_test_5m['C'])} "
          f"whole={len(zec_whole_5m['C'])}", flush=True)

    # Keeper on ZEC for the same tape slices.
    keep_tune = compute_metrics(keeper_candidates(zec_tune_1m, "ZECUSD", zec_cost, DT_TUNE),
                                TUNE_MINUTES)
    keep_test = compute_metrics(keeper_candidates(zec_test_1m, "ZECUSD", zec_cost, DT_TEST),
                                TEST_MINUTES)
    keep_whole = compute_metrics(keeper_candidates(zec_whole_1m, "ZECUSD", zec_cost, DT_OLD),
                                 WHOLE_MINUTES)
    print(f"keeper tune pass={keep_tune['passes']}/{keep_tune['starts']} net=${keep_tune['net_usd']:.2f} tr={keep_tune['trades']}", flush=True)
    print(f"keeper test pass={keep_test['passes']}/{keep_test['starts']} net=${keep_test['net_usd']:.2f} tr={keep_test['trades']}", flush=True)
    print(f"keeper whole pass={keep_whole['passes']}/{keep_whole['starts']} net=${keep_whole['net_usd']:.2f} tr={keep_whole['trades']}", flush=True)

    # ---------------- Idea 1 on ZEC ----------------
    def zec_idea1(a5, dt_start):
        c = idea1_events(a5, zec_cost, dt_start)
        for x in c:
            x["coin"] = "ZECUSD"
        return sorted(c, key=lambda x: (x["signal_minute"], x["signal_no"]))

    i1_tune_c = zec_idea1(zec_tune_5m, DT_TUNE)
    i1_test_c = zec_idea1(zec_test_5m, DT_TEST)
    i1_whole_c = zec_idea1(zec_whole_5m, DT_OLD)
    i1_tune = compute_metrics(i1_tune_c, TUNE_MINUTES)
    i1_test = compute_metrics(i1_test_c, TEST_MINUTES)
    i1_whole = compute_metrics(i1_whole_c, WHOLE_MINUTES)
    print(f"I1 tune pass={i1_tune['passes']}/{i1_tune['starts']} net=${i1_tune['net_usd']:.2f} tr={i1_tune['trades']} wr={i1_tune['win_rate']}", flush=True)
    print(f"I1 test pass={i1_test['passes']}/{i1_test['starts']} net=${i1_test['net_usd']:.2f} tr={i1_test['trades']} wr={i1_test['win_rate']}", flush=True)
    print(f"I1 whole pass={i1_whole['passes']}/{i1_whole['starts']} net=${i1_whole['net_usd']:.2f} tr={i1_whole['trades']} wr={i1_whole['win_rate']}", flush=True)

    # ---------------- Idea 2 on ZEC: three targets on tune ----------------
    zec_i2_entries_tune = _idea2_entries(zec_tune_5m, zec_cost, DT_TUNE)
    zec_i2_entries_test = _idea2_entries(zec_test_5m, zec_cost, DT_TEST)
    zec_i2_entries_whole = _idea2_entries(zec_whole_5m, zec_cost, DT_OLD)
    print(f"I2 ZEC entry events tune={len(zec_i2_entries_tune)} test={len(zec_i2_entries_test)} "
          f"whole={len(zec_i2_entries_whole)}", flush=True)

    i2_tune_targets = {}
    for tk in IDEA2_TARGETS:
        c = idea2_candidates(zec_tune_5m, zec_i2_entries_tune, tk, "ZECUSD", zec_cost, DT_TUNE)
        i2_tune_targets[tk] = {"cands": c, "metrics": compute_metrics(c, TUNE_MINUTES)}
        mt = i2_tune_targets[tk]["metrics"]
        print(f"I2 tune {tk}: pass={mt['passes']}/{mt['starts']} net=${mt['net_usd']:.2f} "
              f"tr={mt['trades']} wr={mt['win_rate']} floor={mt['floor_touches']}", flush=True)

    def i2_rank(tk):
        m = i2_tune_targets[tk]["metrics"]
        med = m["median_days_to_pass"]
        return (m["passes"], m["net_usd"], -m["floor_touches"], -m["trades"],
                -(med if med is not None else 1e18))
    i2_best_tk = max(IDEA2_TARGETS, key=i2_rank)
    print(f"I2 best target on tune = {i2_best_tk} ({TARGET_LABEL[i2_best_tk]})", flush=True)

    i2_test_c = idea2_candidates(zec_test_5m, zec_i2_entries_test, i2_best_tk,
                                 "ZECUSD", zec_cost, DT_TEST)
    i2_whole_c = idea2_candidates(zec_whole_5m, zec_i2_entries_whole, i2_best_tk,
                                  "ZECUSD", zec_cost, DT_OLD)
    i2_test = compute_metrics(i2_test_c, TEST_MINUTES)
    i2_whole = compute_metrics(i2_whole_c, WHOLE_MINUTES)
    print(f"I2 test best pass={i2_test['passes']}/{i2_test['starts']} net=${i2_test['net_usd']:.2f} tr={i2_test['trades']}", flush=True)
    print(f"I2 whole best pass={i2_whole['passes']}/{i2_whole['starts']} net=${i2_whole['net_usd']:.2f} tr={i2_whole['trades']}", flush=True)

    # ---------------- All 13 coins, whole year ----------------
    coin_results = {}
    all_i1_cands = []
    all_i2_cands = []
    for coin in COINS:
        cost = spreads[coin]["cost_rt"]
        if coin == "ZECUSD":
            a5 = zec_whole_5m
        else:
            a1m = load_whole_coin(zo, zf, coin)
            a5 = resample_5m(a1m)
            del a1m
        c1 = idea1_events(a5, cost, DT_OLD)
        for idx, x in enumerate(c1, 1):
            x["coin"] = coin
            x["signal_no"] = idx
            x["coin_rank"] = COIN_RANK[coin]
        m1 = compute_metrics(c1, WHOLE_MINUTES)
        ents = _idea2_entries(a5, cost, DT_OLD)
        c2 = idea2_candidates(a5, ents, i2_best_tk, coin, cost, DT_OLD)
        m2 = compute_metrics(c2, WHOLE_MINUTES)
        coin_results[coin] = {
            "spread_rt_pct": spreads[coin]["spread_rt_pct"],
            "idea1": clean_metric(m1),
            "idea2": clean_metric(m2),
            "idea2_entry_events": len(ents),
        }
        all_i1_cands.extend(c1)
        all_i2_cands.extend(c2)
        print(f"13 {coin:8s} I1 tr={m1['trades']} pass={m1['passes']}/{m1['starts']} "
              f"net=${m1['net_usd']:.2f} | I2 tr={m2['trades']} pass={m2['passes']}/{m2['starts']} "
              f"net=${m2['net_usd']:.2f}", flush=True)

    i1_all = compute_metrics(all_i1_cands, WHOLE_MINUTES)
    i2_all = compute_metrics(all_i2_cands, WHOLE_MINUTES)
    print(f"ALL13 I1 pass={i1_all['passes']}/{i1_all['starts']} net=${i1_all['net_usd']:.2f} tr={i1_all['trades']}", flush=True)
    print(f"ALL13 I2 pass={i2_all['passes']}/{i2_all['starts']} net=${i2_all['net_usd']:.2f} tr={i2_all['trades']}", flush=True)

    # ---------------- Plain comparisons ----------------
    def beats(idea, keeper):
        return bool(idea["passes"] > keeper["passes"]
                    and idea["net_usd"] > keeper["net_usd"])

    i1_beats_whole = beats(i1_whole, keep_whole)
    i1_beats_test = beats(i1_test, keep_test)
    i2_beats_whole = beats(i2_whole, keep_whole)
    i2_beats_test = beats(i2_test, keep_test)

    i1_fail_parts = []
    for tag, idea, keeper in (("test", i1_test, keep_test), ("whole year", i1_whole, keep_whole)):
        if idea["passes"] < keeper["passes"]:
            i1_fail_parts.append(f"{tag}: fewer passes ({idea['passes']}/{idea['starts']} vs keeper {keeper['passes']}/{keeper['starts']})")
        if idea["net_usd"] < keeper["net_usd"]:
            i1_fail_parts.append(f"{tag}: lower net ({fmt_money(idea['net_usd'])} vs keeper {fmt_money(keeper['net_usd'])})")
        if idea["floor_touches"] > keeper["floor_touches"]:
            i1_fail_parts.append(f"{tag}: more floor touches ({idea['floor_touches']} vs keeper {keeper['floor_touches']})")
        if idea["trades"] < keeper["trades"]:
            i1_fail_parts.append(f"{tag}: fewer trades ({idea['trades']} vs keeper {keeper['trades']})")
    i2_fail_parts = []
    for tag, idea, keeper in (("test", i2_test, keep_test), ("whole year", i2_whole, keep_whole)):
        if idea["passes"] < keeper["passes"]:
            i2_fail_parts.append(f"{tag}: fewer passes ({idea['passes']}/{idea['starts']} vs keeper {keeper['passes']}/{keeper['starts']})")
        if idea["net_usd"] < keeper["net_usd"]:
            i2_fail_parts.append(f"{tag}: lower net ({fmt_money(idea['net_usd'])} vs keeper {fmt_money(keeper['net_usd'])})")
        if idea["floor_touches"] > keeper["floor_touches"]:
            i2_fail_parts.append(f"{tag}: more floor touches ({idea['floor_touches']} vs keeper {keeper['floor_touches']})")
        if idea["trades"] < keeper["trades"]:
            i2_fail_parts.append(f"{tag}: fewer trades ({idea['trades']} vs keeper {keeper['trades']})")

    # ---------------- Report ----------------
    L = []
    A = L.append
    A("# Two of Anthony's rules: volume POC pullback and demand zone (Rambo)")
    A("")
    A(f"- Created: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A("- Tape: whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days), old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).")
    A("- Bars: UTC-aligned 5-minute bars built from the 1m tape; volume summed per 5m bucket; invalid buckets skipped. Swings: 2-bar fractal each side, confirmed 2 bars later.")
    A("- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot, one position, no swap. Trades/net/worst full walk use the full greedy slice from day 0. Passes, median days, floor touches and worst across starts use every 5th start day: tune 12, test 8, whole year 72.")
    A("- Depth: 5m entry/exit bar volume; excess fills at entry bar high / exit bar low; own coin round-trip spread from `spread_table.json`. Keeper is the frozen ZEC rule (+2.5%/24m, $0.10 push, wait 180m, goal 1.5%, stop 1.0%, hold 180m) on the same tape slices with its own spread.")
    A("")
    A("## Idea 1 — volume POC pullback (ZEC first)")
    A("")
    A("- Rule coded: higher low, then higher high at least 0.5% above the previous swing high; 40-bin volume profile over the higher-low to higher-high move using 5m closes; POC = heaviest bin; buy on the first 5m close above the POC bin after a bar touches that bin; stop 0.3% under POC bin low; target recent high; exit on a 5m close under POC bin low; no fixed time target. Cancel if a close falls below the higher low before entry. Stop first on same-bar tie; target before close-exit on same-bar tie.")
    A("")
    A(METRIC_HEADER)
    A(metric_row("Idea 1 — ZEC tune (2026-09-21..2026-11-15)", i1_tune))
    A(metric_row("Keeper — ZEC tune", keep_tune))
    A(metric_row("Idea 1 — ZEC test (2026-11-16..2026-12-23)", i1_test))
    A(metric_row("Keeper — ZEC test", keep_test))
    A(metric_row("Idea 1 — ZEC whole year", i1_whole))
    A(metric_row("Keeper — ZEC whole year", keep_whole))
    A("")
    A(f"- **ZEC verdict:** Idea 1 {'beats' if i1_beats_whole else 'does not beat'} the keeper on the whole year. "
      f"Idea 1: {i1_whole['passes']}/{i1_whole['starts']} passes, median {fmt_days(i1_whole['median_days_to_pass'])} days, "
      f"net {fmt_money(i1_whole['net_usd'])} on {i1_whole['trades']} trades, win rate {i1_whole['win_rate']*100:.1f}%, "
      f"{i1_whole['floor_touches']} floor touches. Keeper: {keep_whole['passes']}/{keep_whole['starts']} passes, "
      f"median {fmt_days(keep_whole['median_days_to_pass'])} days, net {fmt_money(keep_whole['net_usd'])} on "
      f"{keep_whole['trades']} trades, win rate {keep_whole['win_rate']*100:.1f}%, {keep_whole['floor_touches']} floor touches. "
      + ("No failing part on the whole-year pass and net test." if i1_beats_whole
         else "Failing parts: " + ("; ".join(i1_fail_parts) if i1_fail_parts else "lower net/passes") + "."))
    A("")
    A("### Idea 1 — best setting on all 13 coins, whole year")
    A("")
    A(METRIC_HEADER)
    for coin in COINS:
        A(metric_row(f"Idea 1 — {coin}", coin_results[coin]["idea1"]))
    A(metric_row("Idea 1 — all 13 combined (one position)", i1_all))
    A(metric_row("Keeper — ZEC whole year (same tape)", keep_whole))
    A("")
    i1_best_coin = max(COINS, key=lambda c: (coin_results[c]["idea1"]["passes"],
                                             coin_results[c]["idea1"]["net_usd"]))
    A(f"- **13-coin verdict:** Idea 1 {'beats' if beats(i1_all, keep_whole) else 'does not beat'} the keeper as a 13-coin one-position basket "
      f"({i1_all['passes']}/{i1_all['starts']} passes, net {fmt_money(i1_all['net_usd'])} vs keeper "
      f"{keep_whole['passes']}/{keep_whole['starts']} passes, net {fmt_money(keep_whole['net_usd'])}). "
      f"Best single coin: {i1_best_coin} with {coin_results[i1_best_coin]['idea1']['passes']}/{coin_results[i1_best_coin]['idea1']['starts']} passes and net {fmt_money(coin_results[i1_best_coin]['idea1']['net_usd'])}.")
    A("")
    A("## Idea 2 — demand zone (ZEC first)")
    A("")
    A("- Rule coded: move up from a confirmed swing low uses at least 3 candles, total move at least 1%, and breaks the previous swing high; zone = high to low of the last bearish candle at or before the swing low (search back up to 20 bars); first return into the zone must take at least as many candles as the move up; confirmation = candle touching the zone and closing above zone high with lower wick at least half its body (green), or a green engulfing candle touching the zone; enter on confirmation close; stop 0.3% under zone low; no fixed time target; stop first on same-bar tie; exit at target, stop, or slice-end close.")
    A("")
    A("### Tune half (2026-09-21..2026-11-15): three targets")
    A("")
    A(METRIC_HEADER)
    for tk in IDEA2_TARGETS:
        mt = i2_tune_targets[tk]["metrics"]
        A(metric_row(f"Idea 2 — ZEC tune — target {TARGET_LABEL[tk]}", mt))
    A(metric_row("Keeper — ZEC tune", keep_tune))
    A("")
    A(f"- **Best target chosen on the tune half (passes, net, fewer floor touches, fewer trades): {TARGET_LABEL[i2_best_tk]}.**")
    A("")
    A("### Test half and whole year with the chosen target")
    A("")
    A(METRIC_HEADER)
    A(metric_row(f"Idea 2 — ZEC test — target {TARGET_LABEL[i2_best_tk]}", i2_test))
    A(metric_row("Keeper — ZEC test", keep_test))
    A(metric_row(f"Idea 2 — ZEC whole year — target {TARGET_LABEL[i2_best_tk]}", i2_whole))
    A(metric_row("Keeper — ZEC whole year", keep_whole))
    A("")
    A(f"- **ZEC verdict:** Idea 2 {'beats' if i2_beats_whole else 'does not beat'} the keeper on the whole year. "
      f"Idea 2: {i2_whole['passes']}/{i2_whole['starts']} passes, median {fmt_days(i2_whole['median_days_to_pass'])} days, "
      f"net {fmt_money(i2_whole['net_usd'])} on {i2_whole['trades']} trades, win rate {i2_whole['win_rate']*100:.1f}%, "
      f"{i2_whole['floor_touches']} floor touches. Keeper: {keep_whole['passes']}/{keep_whole['starts']} passes, "
      f"median {fmt_days(keep_whole['median_days_to_pass'])} days, net {fmt_money(keep_whole['net_usd'])} on "
      f"{keep_whole['trades']} trades, win rate {keep_whole['win_rate']*100:.1f}%, {keep_whole['floor_touches']} floor touches. "
      + ("No failing part on the whole-year pass and net test." if i2_beats_whole
         else "Failing parts: " + ("; ".join(i2_fail_parts) if i2_fail_parts else "lower net/passes") + "."))
    A("")
    A(f"### Idea 2 — chosen target ({TARGET_LABEL[i2_best_tk]}) on all 13 coins, whole year")
    A("")
    A(METRIC_HEADER)
    for coin in COINS:
        A(metric_row(f"Idea 2 — {coin}", coin_results[coin]["idea2"]))
    A(metric_row("Idea 2 — all 13 combined (one position)", i2_all))
    A(metric_row("Keeper — ZEC whole year (same tape)", keep_whole))
    A("")
    i2_best_coin = max(COINS, key=lambda c: (coin_results[c]["idea2"]["passes"],
                                             coin_results[c]["idea2"]["net_usd"]))
    A(f"- **13-coin verdict:** Idea 2 {'beats' if beats(i2_all, keep_whole) else 'does not beat'} the keeper as a 13-coin one-position basket "
      f"({i2_all['passes']}/{i2_all['starts']} passes, net {fmt_money(i2_all['net_usd'])} vs keeper "
      f"{keep_whole['passes']}/{keep_whole['starts']} passes, net {fmt_money(keep_whole['net_usd'])}). "
      f"Best single coin: {i2_best_coin} with {coin_results[i2_best_coin]['idea2']['passes']}/{coin_results[i2_best_coin]['idea2']['starts']} passes and net {fmt_money(coin_results[i2_best_coin]['idea2']['net_usd'])}.")
    A("")
    A("## Plain answer")
    A("")
    A(f"- **Idea 1 (volume POC pullback):** {'beats' if i1_beats_whole else 'does not beat'} the keeper on ZEC whole year "
      f"({i1_whole['passes']} vs {keep_whole['passes']} passes, {fmt_money(i1_whole['net_usd'])} vs {fmt_money(keep_whole['net_usd'])} net). "
      + ("It fails on: " + "; ".join(i1_fail_parts) + "." if i1_fail_parts else "It clears the pass and net comparison."))
    A(f"- **Idea 2 (demand zone, {TARGET_LABEL[i2_best_tk]}):** {'beats' if i2_beats_whole else 'does not beat'} the keeper on ZEC whole year "
      f"({i2_whole['passes']} vs {keep_whole['passes']} passes, {fmt_money(i2_whole['net_usd'])} vs {fmt_money(keep_whole['net_usd'])} net). "
      + ("It fails on: " + "; ".join(i2_fail_parts) + "." if i2_fail_parts else "It clears the pass and net comparison."))
    A("")
    A("## Result and what is needed from Anthony")
    A("")
    A("- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A("- Need from Anthony: decide whether either idea gets more work. The fixed interpretations above (5m bars, 2-bar swing fractal, volume at bar close, zone search back 20 bars, no time cap except slice end) were set before the run and can be changed if his intent differs.")
    A("")
    A("## Limits")
    A("")
    for x in [
        "5m bars hide the order of moves inside each 5m candle; stop-first on same-bar ties is conservative.",
        "Net $, trades, win rate and average win/loss are the full greedy no-swap walk from the slice start; contest passes use every 5th start day.",
        "Depth uses 5m bar volume and bar high/low, so a $1,000 order can exceed one 5m bar's volume on thin coins; drag is included in every pnl.",
        "No extra grid was swept: Idea 1 is the rule exactly as coded; Idea 2 tests only its three stated targets and picks the best on the tune half.",
    ]:
        A("- " + x)
    A("")
    A("Files: `sweep_out/sequence_poc_demand_rambo.json`, `sequence_poc_demand_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"

    doc = {
        "format": "scout_sequence_poc_demand_result_v1",
        "kind": "poc_pullback_and_demand_zone",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "whole_tape_days": round(WHOLE_MINUTES / 1440.0, 4),
        "bars": "UTC-aligned 5-minute bars from 1m tape; volume summed; invalid buckets skipped",
        "swing_rule": "2-bar fractal each side, confirmed 2 bars later",
        "split": {"tune": "2026-09-21 00:00 to 2026-11-16 00:00 (56d)",
                  "test": "2026-11-16 00:00 to 2026-12-23 01:30 (37.0625d)",
                  "start_step_days": START_STEP},
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL,
                    "floor_bal": FLOOR_BAL, "order_usd": ORDER_USD,
                    "depth": "5m bar volume, excess at entry high / exit low",
                    "spread": "own coin round-trip from spread_table.json"},
        "idea1_rule": {
            "higher_high_min_above_prev_pct": 0.5,
            "profile_bins": 40, "profile_volume_at": "5m close",
            "stop_below_poc_bin_low_pct": STOP_BELOW_ZONE * 100,
            "target": "recent high (higher-high high)",
            "exit": "5m close under POC bin low; no fixed time target",
        },
        "idea2_rule": {
            "min_move_candles": 3, "min_move_pct": 1.0,
            "zone": "last bearish candle at or before swing low (20-bar search)",
            "slow_return": "return candles >= move candles",
            "confirm": "touch zone + close above zone high + (lower wick >= 0.5 body green OR green engulfing)",
            "stop_below_zone_pct": STOP_BELOW_ZONE * 100,
            "targets": IDEA2_TARGETS,
            "chosen_target_on_tune": i2_best_tk,
        },
        "keeper_rule": "ZEC fast rule +2.5%/24m, $0.10 push, wait 180m, goal 1.5%, stop 1.0%, hold 180m",
        "idea1": {
            "zec_tune": clean_metric(i1_tune),
            "zec_test": clean_metric(i1_test),
            "zec_whole": clean_metric(i1_whole),
            "keeper_tune": clean_metric(keep_tune),
            "keeper_test": clean_metric(keep_test),
            "keeper_whole": clean_metric(keep_whole),
            "all13_coins": {c: coin_results[c]["idea1"] for c in COINS},
            "all13_combined": clean_metric(i1_all),
            "beats_keeper_zec_whole": i1_beats_whole,
            "beats_keeper_test": i1_beats_test,
            "beats_keeper_all13": beats(i1_all, keep_whole),
            "fail_parts": i1_fail_parts,
        },
        "idea2": {
            "zec_tune_targets": {tk: clean_metric(i2_tune_targets[tk]["metrics"])
                                 for tk in IDEA2_TARGETS},
            "chosen_target": i2_best_tk,
            "chosen_target_label": TARGET_LABEL[i2_best_tk],
            "zec_test": clean_metric(i2_test),
            "zec_whole": clean_metric(i2_whole),
            "keeper_tune": clean_metric(keep_tune),
            "keeper_test": clean_metric(keep_test),
            "keeper_whole": clean_metric(keep_whole),
            "all13_coins": {c: coin_results[c]["idea2"] for c in COINS},
            "all13_combined": clean_metric(i2_all),
            "beats_keeper_zec_whole": i2_beats_whole,
            "beats_keeper_test": i2_beats_test,
            "beats_keeper_all13": beats(i2_all, keep_whole),
            "fail_parts": i2_fail_parts,
        },
        "result": {
            "idea1": f"ZEC whole year: {i1_whole['passes']}/{i1_whole['starts']} passes, net ${i1_whole['net_usd']:.2f}, trades {i1_whole['trades']}; beats keeper: {i1_beats_whole}",
            "idea2": f"ZEC whole year ({i2_best_tk}): {i2_whole['passes']}/{i2_whole['starts']} passes, net ${i2_whole['net_usd']:.2f}, trades {i2_whole['trades']}; beats keeper: {i2_beats_whole}",
        },
        "need_from_anthony": "Decide whether either idea gets more work; fixed interpretations (5m bars, 2-bar swings, volume at bar close, 20-bar zone search, no time cap except slice end) can be changed if his intent differs. No live change made.",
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
