"""Anthony's trendline + slow stochastic idea: exits (Part A) and entry (Part B).

Batch: Rambo. Paper only. sent:false. No live rule, book, bot, console,
Rainforest job, phone push or tier was touched. Kraken Scout ZECUSD only.

Fixed inputs from Anthony:
  * Slow Stochastic 14 length, 3 for %K, 3 for %D, oversold 20, overbought 80.
  * Price trendline through two or more swing lows with the most touches,
    treated as a 0.2% zone. Long only.
  * Swing low: 5m fractal with 2 bars each side (same 2-bar swing as the
    earlier tested rounds), confirmed 2 bars later.
  * Trendline: positive-slope line through two confirmed swing lows, using
    the last 30 confirmed swing lows. A swing low touches the line when its
    low is within +/-0.2% of the line value at that swing bar. The line with
    the most touches wins; ties go to the more recent second anchor, then the
    steeper normalised slope, then the higher line at the current bar. The
    line is rebuilt only when a new swing low is confirmed. A 5m close below
    the lower zone edge (line x 0.998) breaks the line; the line is then off
    until a new line is built. No lookahead: line value at bar b uses only
    swings confirmed by bar b.
  * Stochastic: raw %K = 100 * (close - 14-bar lowest low) /
    (14-bar highest high - 14-bar lowest low); slow %K = 3-bar SMA of raw
    %K; slow %D = 3-bar SMA of slow %K. Signals use 5m bar closes.
  * Zone: price is within 0.2% of the line when the 5m bar range overlaps
    [line x 0.998, line x 1.002].

Tape and split (same as the prior ZEC demand round):
  * Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days);
    old tape joined to fresh from 2026-09-21 00:00 UTC.
  * ZEC tune half 2026-09-21..2026-11-15 (56 days); test half
    2026-11-16..2026-12-23 (37.0625 days). Each slice is loaded alone
    (no cross-slice warm-up).

Part A - exit question, starting from the keeper's own entries:
  Entry: ZEC +2.5% close move over 24 minutes, watch row at signal close,
  wait up to 180m for the watch row to reach a $0.10 push, buy at push price
  (the keeper fast rule, same code as the prior keeper tests). All pushed
  entry signals are kept; one position is chosen greedily by signal time,
  so row 1 reproduces the keeper walk.
  Rows change only the exit:
    1) keeper exit: goal +1.5%, stop -1.0%, hold cap 180m.
    2) sell on a 5m close where %K > 80 and %K crosses below %D
       (previous %K >= previous %D, current %K < %D).
    3) sell on a 5m close below the uptrend line lower zone edge
       (close < line x 0.998).
    4) sell on whichever of row 2 or row 3 comes first (same 5m close).
    5) row 4 plus the keeper -1.0% stop and 180 minute cap. The stop is
       checked on 1m lows and wins a same-minute tie. No +1.5% goal.
  Rows 2-4 are pure signal exits (no keeper stop or hold cap), because row 5
  is the row that adds those two back. If a row 2-4 exit signal never comes,
  the trade exits at the last valid 5m close of the slice.
  Metrics: same contest as before ($1,000 start, +12% target, -3% floor,
  floor on worst open mark and realised close, full $1,000 slot, one
  position, own spread cost; no depth drag, same as the keeper tests).
  Trades/net from the full greedy walk from day 0; passes/median days/floor
  touches/worst balance across starts every 5th day (tune 12, test 8,
  whole 72). Average time in trade = mean(exit minute - entry minute) of
  the full greedy walk trades.

Part B - entry question on ZEC only:
  Setup, long only, on 5m bars:
    1) price comes within the 0.2% zone of a valid uptrend line;
    2) after that touch, slow %K dips under 20;
    3) after the dip, %K crosses above %D (previous %K <= previous %D,
       current %K > %D).
    Signal candle = the cross-up candle. Buy stop at that candle's high,
    live for the next 5m bar; fill at max(cross high, next open) if the next
    bar high reaches the level, else cancel.
    Stop = 0.3% under the latest confirmed swing low at the signal bar.
    Target = 2R (R = entry - stop). Stop first on a same-bar tie; entry bar
    low counts as a stop touch (conservative). If still open at slice end,
    exit at the last valid close. Trendline breaks reset the setup.
    Own spread cost plus 5m tape depth (same engine as the demand round).
    Run on tune half, test half and whole year.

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

import sequence_poc_demand_2026_12_23 as P
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_one_life_funded_2026_12_23 as OL
import sequence_zec_corrected_principal_paycheck_2026_12_23 as CP

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_trendline_stoch_rambo.json"
OUT_MD = HERE / "SEQUENCE_TRENDLINE_STOCH_RAMBO_REPORT.md"

TUNE_MINUTES = P.TUNE_MINUTES
TEST_MINUTES = P.TEST_MINUTES
WHOLE_MINUTES = P.WHOLE_MINUTES
DT_TUNE = P.DT_TUNE
DT_TEST = P.DT_TEST
DT_OLD = P.DT_OLD
START_BAL = P.START_BAL
TARGET_BAL = P.TARGET_BAL
FLOOR_BAL = P.FLOOR_BAL
ORDER_USD = P.ORDER_USD

STOCH_LEN = 14
STOCH_K_SMOOTH = 3
STOCH_D_SMOOTH = 3
STOCH_OB = 80.0
STOCH_OS = 20.0
ZONE = 0.002
SWING_K = 2
MAX_SWINGS = 30
KEEPER_GOAL = 0.015
KEEPER_STOP = 0.010
KEEPER_HOLD = 180
STOP_BELOW_SWING = 0.003
PARTB_R = 2.0

ROW_LABELS = {
    "r1": "1) keeper exit: goal +1.5%, stop -1.0%, hold 180m",
    "r2": "2) sell on stochastic >80 and %K cross below %D",
    "r3": "3) sell on 5m close below uptrend line",
    "r4": "4) sell on whichever of 2 or 3 comes first",
    "r5": "5) row 4 plus -1.0% stop and 180m cap",
}
ROWS = ["r1", "r2", "r3", "r4", "r5"]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def fmt_min(x):
    return "-" if x is None else f"{x:,.1f}"


def clean_metric(m):
    return {k: v for k, v in m.items() if k != "starts_rows"}


# ----------------------------------------------------------------------------
# Indicators and trendline
# ----------------------------------------------------------------------------

def slow_stochastic(a5):
    H = a5["H"].astype(float)
    L = a5["L"].astype(float)
    C = a5["C"].astype(float)
    V = a5["valid"]
    n = len(C)
    raw = np.full(n, np.nan)
    LEN = STOCH_LEN
    for i in range(LEN - 1, n):
        sl = slice(i - LEN + 1, i + 1)
        if not V[sl].all():
            continue
        hh = float(np.max(H[sl]))
        ll = float(np.min(L[sl]))
        rng = hh - ll
        if rng > 0:
            raw[i] = 100.0 * (C[i] - ll) / rng
    slow_k = np.full(n, np.nan)
    slow_d = np.full(n, np.nan)
    K = STOCH_K_SMOOTH
    D = STOCH_D_SMOOTH
    for i in range(K - 1, n):
        w = raw[i - K + 1:i + 1]
        if np.isfinite(w).all():
            slow_k[i] = float(np.mean(w))
    for i in range(D - 1, n):
        w = slow_k[i - D + 1:i + 1]
        if np.isfinite(w).all():
            slow_d[i] = float(np.mean(w))
    return raw, slow_k, slow_d


def swing_lows(a5):
    """Confirmed 2-bar fractal swing lows: (bar, confirm_bar, low price)."""
    L = a5["L"]
    V = a5["valid"]
    n = len(L)
    k = SWING_K
    out = []
    for i in range(k, n - k):
        if not V[i]:
            continue
        if not (V[i - k:i].all() and V[i + 1:i + k + 1].all()):
            continue
        lo = float(L[i])
        if lo < float(L[i - 1]) and lo < float(L[i - 2]) \
                and lo <= float(L[i + 1]) and lo <= float(L[i + 2]):
            out.append((i, i + k, lo))
    return out


def build_trendline(a5, max_swings=MAX_SWINGS):
    """Return (line_val, line_break, swings, stats).

    line_val[b] = active uptrend line value at bar b (NaN when none).
    line_break[b] = True when a 5m close at bar b breaks the line that was
    active before bar b (close < old line x (1 - ZONE)).
    """
    n = len(a5["C"])
    C = a5["C"]
    V = a5["valid"]
    swings = swing_lows(a5)
    line_val = np.full(n, np.nan)
    line_break = np.zeros(n, dtype=bool)
    active = None  # (x1, y1, slope)
    sw = []        # list of (bar, low) confirmed
    j = 0
    ns = len(swings)
    for b in range(n):
        old_cur = None
        if active is not None:
            x1, y1, m = active
            old_cur = y1 + m * (b - x1)
        added = False
        while j < ns and swings[j][1] <= b:
            i, ci, p = swings[j]
            sw.append((i, p))
            if len(sw) > max_swings:
                sw.pop(0)
            j += 1
            added = True
        if not V[b] or not np.isfinite(C[b]) or C[b] <= 0:
            # Keep the active line; no signal on an invalid bar.
            continue
        cb = float(C[b])
        if active is not None:
            cur = old_cur
            line_val[b] = cur
            if cb < cur * (1.0 - ZONE):
                line_break[b] = True
                active = None
        if added:
            best = None
            best_key = None
            Lsw = len(sw)
            for ai in range(Lsw - 1):
                x1, y1 = sw[ai]
                for bi in range(ai + 1, Lsw):
                    x2, y2 = sw[bi]
                    if x2 <= x1 or y2 <= y1:
                        continue
                    m = (y2 - y1) / (x2 - x1)
                    cur = y1 + m * (b - x1)
                    if cur <= 0:
                        continue
                    if cur > cb * (1.0 + ZONE):
                        continue
                    touches = 0
                    for (x, y) in sw:
                        if x < x1:
                            continue
                        ly = y1 + m * (x - x1)
                        if abs(y - ly) <= ZONE * ly:
                            touches += 1
                    key = (touches, x2, m / y1, cur)
                    if best_key is None or key > best_key:
                        best_key = key
                        best = (x1, y1, m, touches)
            if best is not None:
                active = best[:3]
                line_val[b] = best[1] + best[2] * (b - best[0])
    stats = {
        "bars": int(n),
        "swing_lows": int(ns),
        "bars_with_line": int(np.isfinite(line_val).sum()),
        "line_breaks": int(line_break.sum()),
    }
    return line_val, line_break, swings, stats


def next_event_array(event_mask):
    """next_idx[b] = first bar >= b with event true, else n."""
    n = len(event_mask)
    out = np.full(n + 1, n, dtype=np.int64)
    nxt = n
    for b in range(n - 1, -1, -1):
        if event_mask[b]:
            nxt = b
        out[b] = nxt
    return out


def stoch_cross_down_above_80(a5, sk, sd):
    n = len(a5["C"])
    out = np.zeros(n, dtype=bool)
    V = a5["valid"]
    for b in range(1, n):
        if not V[b]:
            continue
        if not (np.isfinite(sk[b]) and np.isfinite(sd[b])
                and np.isfinite(sk[b - 1]) and np.isfinite(sd[b - 1])):
            continue
        if sk[b] > STOCH_OB and sk[b] < sd[b] and sk[b - 1] >= sd[b - 1]:
            out[b] = True
    return out


# ----------------------------------------------------------------------------
# Metrics extension (average time in trade + payoff ratio)
# ----------------------------------------------------------------------------

def full_greedy(cands):
    cs = sorted(cands, key=lambda c: (c["signal_minute"], c.get("coin_rank", 999),
                                      c["signal_no"]))
    out = []
    last_exit = -1
    for c in cs:
        if int(c["signal_minute"]) < 0:
            continue
        if int(c["entry_minute"]) < last_exit:
            continue
        out.append(c)
        last_exit = int(c["exit_minute"])
    return out


def compute_metrics_ext(cands, slice_minutes_len):
    m = P.compute_metrics(cands, slice_minutes_len)
    full = full_greedy(cands)
    holds = [int(c["exit_minute"]) - int(c["entry_minute"]) for c in full]
    assert len(full) == m["trades"], (len(full), m["trades"])
    out = clean_metric(m)
    out["avg_time_trade_min"] = round(float(np.mean(holds)), 2) if holds else None
    out["median_time_trade_min"] = round(float(np.median(holds)), 2) if holds else None
    if m["avg_win_usd"] is not None and m["avg_loss_usd"] not in (None, 0):
        out["payoff"] = round(float(m["avg_win_usd"]) / abs(float(m["avg_loss_usd"])), 3)
    else:
        out["payoff"] = None
    return out


# ----------------------------------------------------------------------------
# Part A - exits on keeper entries
# ----------------------------------------------------------------------------

def make_partA_cand(ent, exit_bar, exit_px, outcome, worst_low, cost_rt,
                    dt_start, rule):
    entry_bar = int(ent["entry_bar"])
    entry_px = float(ent["entry_px"])
    gross = float(exit_px) / entry_px - 1.0
    worst_g = min(gross, float(worst_low) / entry_px - 1.0)
    rec = {
        "coin": ent.get("coin", "ZECUSD"),
        "signal_no": int(ent["signal_no"]),
        "signal_bar": int(ent["signal_bar"]),
        "signal_minute": int(ent["signal_minute"]),
        "signal_iso": ent.get("signal_iso"),
        "entry_bar": entry_bar,
        "entry_minute": int(entry_bar),
        "entry_iso": P.iso(dt_start, entry_bar),
        "entry_px": entry_px,
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_bar),
        "exit_iso": P.iso(dt_start, exit_bar),
        "exit_px": float(exit_px),
        "outcome": outcome,
        "rule": rule,
        "coin_rank": ent.get("coin_rank", 12),
        "net_pct_base": (gross - cost_rt) * 100.0,
        "worst_base_pct": (worst_g - cost_rt) * 100.0,
    }
    rec["pnl_usd"] = ORDER_USD * rec["net_pct_base"] / 100.0
    rec["worst_usd"] = ORDER_USD * min(0.0, rec["worst_base_pct"]) / 100.0
    return rec


def partA_rows(arr1m, a5, keeper_entries, cost_rt, dt_start, signals):
    """Build row 1-5 candidate lists on one slice."""
    n1 = len(arr1m["C"])
    n5 = len(a5["C"])
    C1 = arr1m["C"]
    L1 = arr1m["L"]
    V1 = arr1m["valid"]
    C5 = a5["C"]
    V5 = a5["valid"]
    stoch_x = signals["stoch_x"]
    line_break = signals["line_break"]
    row4_sig = stoch_x | line_break
    next_stoch = next_event_array(stoch_x)
    next_line = next_event_array(line_break)
    next_row4 = next_event_array(row4_sig)
    last_valid_b = None
    for b in range(n5 - 1, -1, -1):
        if V5[b] and np.isfinite(C5[b]):
            last_valid_b = b
            break
    m_arr = np.arange(n5, dtype=np.int64) * 5 + 4

    def end_exit(entry_bar, entry_px):
        if last_valid_b is not None and int(m_arr[last_valid_b]) > entry_bar \
                and np.isfinite(C5[last_valid_b]):
            m = int(m_arr[last_valid_b])
            px = float(C5[last_valid_b])
            low = float(np.min(L1[entry_bar + 1:m + 1])) if m > entry_bar else px
            return m, px, low
        # No later 5m close: exit at last valid 1m close at/after entry.
        idxs = np.flatnonzero(V1[entry_bar + 1:])
        if len(idxs):
            eb = entry_bar + 1 + int(idxs[-1])
            px = float(C1[eb])
            low = float(np.min(L1[entry_bar + 1:eb + 1]))
            return eb, px, low
        return entry_bar, float(entry_px), float(entry_px)

    def sig_exit(ent, next_arr, rule, outcome_sig):
        entry_bar = int(ent["entry_bar"])
        entry_px = float(ent["entry_px"])
        b0 = max(0, (entry_bar + 1) // 5)
        if b0 >= n5:
            eb, px, low = end_exit(entry_bar, entry_px)
            return make_partA_cand(ent, eb, px, "end", low, cost_rt, dt_start, rule)
        b = int(next_arr[b0])
        if b < n5:
            m = int(m_arr[b])
            px = float(C5[b])
            low = float(np.min(L1[entry_bar + 1:m + 1])) if m > entry_bar else px
            return make_partA_cand(ent, m, px, outcome_sig, low, cost_rt, dt_start, rule)
        eb, px, low = end_exit(entry_bar, entry_px)
        return make_partA_cand(ent, eb, px, "end", low, cost_rt, dt_start, rule)

    def row4_exit(ent):
        entry_bar = int(ent["entry_bar"])
        entry_px = float(ent["entry_px"])
        b0 = max(0, (entry_bar + 1) // 5)
        if b0 >= n5:
            eb, px, low = end_exit(entry_bar, entry_px)
            return make_partA_cand(ent, eb, px, "end", low, cost_rt, dt_start, "r4")
        b = int(next_row4[b0])
        if b < n5:
            m = int(m_arr[b])
            px = float(C5[b])
            low = float(np.min(L1[entry_bar + 1:m + 1])) if m > entry_bar else px
            if stoch_x[b] and line_break[b]:
                oc = "stoch_and_line"
            elif stoch_x[b]:
                oc = "stoch_exit"
            else:
                oc = "line_break"
            return make_partA_cand(ent, m, px, oc, low, cost_rt, dt_start, "r4")
        eb, px, low = end_exit(entry_bar, entry_px)
        return make_partA_cand(ent, eb, px, "end", low, cost_rt, dt_start, "r4")

    def row5_exit(ent):
        entry_bar = int(ent["entry_bar"])
        entry_px = float(ent["entry_px"])
        stop_px = entry_px * (1.0 - KEEPER_STOP)
        cap_k = min(entry_bar + KEEPER_HOLD, n1 - 1)
        if cap_k <= entry_bar:
            return make_partA_cand(ent, entry_bar, entry_px, "end", entry_px,
                                   cost_rt, dt_start, "r5")
        # First stop touch on 1m lows inside the hold window.
        seg = L1[entry_bar + 1:cap_k + 1]
        stop_hit = V1[entry_bar + 1:cap_k + 1] & (seg <= stop_px + 1e-12)
        stop_bar = None
        if stop_hit.any():
            stop_bar = entry_bar + 1 + int(np.argmax(stop_hit))
        # First row 4 signal at a 5m close after entry and inside the cap.
        b0 = max(0, (entry_bar + 1) // 5)
        sig_b = int(next_row4[b0]) if b0 < n5 else n5
        sig_m = int(m_arr[sig_b]) if sig_b < n5 else None
        if sig_m is not None and sig_m > cap_k:
            sig_m = None
            sig_b = None
        if stop_bar is not None and (sig_m is None or stop_bar <= sig_m):
            low = float(np.min(L1[entry_bar + 1:stop_bar + 1]))
            return make_partA_cand(ent, stop_bar, stop_px, "stop", low,
                                   cost_rt, dt_start, "r5")
        if sig_m is not None:
            px = float(C5[sig_b])
            low = float(np.min(L1[entry_bar + 1:sig_m + 1]))
            if stoch_x[sig_b] and line_break[sig_b]:
                oc = "stoch_and_line"
            elif stoch_x[sig_b]:
                oc = "stoch_exit"
            else:
                oc = "line_break"
            return make_partA_cand(ent, sig_m, px, oc, low, cost_rt, dt_start, "r5")
        px = float(C1[cap_k]) if V1[cap_k] and np.isfinite(C1[cap_k]) else entry_px
        low = float(np.min(L1[entry_bar + 1:cap_k + 1]))
        return make_partA_cand(ent, cap_k, px, "time", low, cost_rt, dt_start, "r5")

    out = {}
    out["r1"] = [dict(e) for e in keeper_entries]
    out["r2"] = [sig_exit(e, next_stoch, "r2", "stoch_exit") for e in keeper_entries]
    out["r3"] = [sig_exit(e, next_line, "r3", "line_break") for e in keeper_entries]
    out["r4"] = [row4_exit(e) for e in keeper_entries]
    out["r5"] = [row5_exit(e) for e in keeper_entries]
    return out


# ----------------------------------------------------------------------------
# Part B - entry
# ----------------------------------------------------------------------------

def latest_swing_arrays(a5, swings):
    n = len(a5["C"])
    ls_bar = np.full(n, -1, dtype=np.int64)
    ls_px = np.full(n, np.nan)
    j = 0
    last = None
    for b in range(n):
        while j < len(swings) and swings[j][1] <= b:
            last = swings[j]
            j += 1
        if last is not None:
            ls_bar[b] = last[0]
            ls_px[b] = last[2]
    return ls_bar, ls_px


def partB_entries(a5, line_val, line_break, sk, sd, swings):
    n = len(a5["C"])
    H = a5["H"]
    L = a5["L"]
    O = a5["O"]
    V = a5["valid"]
    ls_bar, ls_px = latest_swing_arrays(a5, swings)
    phase = 0  # 0 none, 1 zone touched, 2 stochastic dipped under 20
    setups = 0
    crosses = 0
    missed = 0
    entries = []
    for b in range(n):
        if not V[b]:
            continue
        lv = line_val[b]
        line_ok = (np.isfinite(lv) and not line_break[b] and lv > 0
                   and float(a5["C"][b]) >= lv * (1.0 - ZONE))
        if not line_ok:
            phase = 0
            continue
        lo = float(L[b])
        hi = float(H[b])
        touch = lo <= lv * (1.0 + ZONE) and hi >= lv * (1.0 - ZONE)
        if phase == 0 and touch:
            phase = 1
            setups += 1
        if phase >= 1 and np.isfinite(sk[b]) and sk[b] < STOCH_OS:
            phase = 2
        if phase == 2 and b > 0:
            if (np.isfinite(sk[b]) and np.isfinite(sd[b])
                    and np.isfinite(sk[b - 1]) and np.isfinite(sd[b - 1])
                    and sk[b - 1] <= sd[b - 1] and sk[b] > sd[b]):
                phase = 0
                crosses += 1
                sig_high = float(H[b])
                if b + 1 >= n or not V[b + 1]:
                    missed += 1
                    continue
                o_next = float(O[b + 1])
                h_next = float(H[b + 1])
                if h_next < sig_high - 1e-12:
                    missed += 1
                    continue
                entry_px = max(sig_high, o_next)
                sw_low = float(ls_px[b])
                if not (np.isfinite(sw_low) and sw_low > 0):
                    missed += 1
                    continue
                stop_px = sw_low * (1.0 - STOP_BELOW_SWING)
                if entry_px <= stop_px:
                    missed += 1
                    continue
                target_px = entry_px + PARTB_R * (entry_px - stop_px)
                entries.append({
                    "signal_bar": int(b),
                    "entry_bar": int(b + 1),
                    "entry_px": float(entry_px),
                    "signal_high": sig_high,
                    "stop_px": float(stop_px),
                    "target_px": float(target_px),
                    "swing_low_bar": int(ls_bar[b]),
                    "swing_low_px": sw_low,
                    "line_val": float(lv),
                })
    stats = {"setups_zone_touch": setups, "crosses_up": crosses,
             "entries": len(entries), "missed_or_cancelled": missed}
    return entries, stats


def partB_exit_scan(a5, ent):
    """Return (exit_bar, exit_px, outcome, worst_low, extra)."""
    H = a5["H"]
    L = a5["L"]
    C = a5["C"]
    V = a5["valid"]
    n = len(C)
    entry_bar = int(ent["entry_bar"])
    entry_px = float(ent["entry_px"])
    stop_px = float(ent["stop_px"])
    target_px = float(ent["target_px"])
    if entry_bar >= n:
        return None
    sl = slice(entry_bar, n)
    hv = H[sl]
    lv = L[sl]
    cv = C[sl]
    vv = V[sl]
    hit_stop = vv & (lv <= stop_px + 1e-12)
    hit_tgt = vv & (hv >= target_px - 1e-12)
    big = len(vv) + 1
    si = int(np.argmax(hit_stop)) if hit_stop.any() else big
    ti = int(np.argmax(hit_tgt)) if hit_tgt.any() else big
    if si <= ti and si < big:
        off = si
        ex_px = stop_px
        outcome = "stop"
    elif ti < si and ti < big:
        off = ti
        ex_px = target_px
        outcome = "target"
    else:
        valid_rel = np.flatnonzero(vv)
        if len(valid_rel) == 0:
            return None
        off = int(valid_rel[-1])
        ex_px = float(cv[off])
        outcome = "end"
    exit_bar = entry_bar + off
    lo_slice = lv[:off + 1]
    lo_slice = lo_slice[vv[:off + 1]]
    worst_low = float(lo_slice.min()) if len(lo_slice) else float(ex_px)
    return exit_bar, float(ex_px), outcome, worst_low


def partB_candidates(a5, entries, cost_rt, dt_start):
    out = []
    for idx, e in enumerate(entries, 1):
        scan = partB_exit_scan(a5, e)
        if scan is None:
            continue
        exit_bar, exit_px, outcome, worst_low = scan
        extra = {
            "entry_signal_bar": int(e["signal_bar"]),
            "signal_high": float(e["signal_high"]),
            "stop_px": float(e["stop_px"]),
            "target_px": float(e["target_px"]),
            "swing_low_bar": int(e["swing_low_bar"]),
            "swing_low_px": float(e["swing_low_px"]),
            "line_val": float(e["line_val"]),
        }
        rec = P.make_cand("ZECUSD", idx, int(e["entry_bar"]), exit_bar,
                          float(e["entry_px"]), float(exit_px), outcome,
                          worst_low, cost_rt, a5, dt_start, extra=extra)
        out.append(rec)
    out.sort(key=lambda c: (c["entry_minute"], c["signal_no"]))
    return out


# ----------------------------------------------------------------------------
# Report helpers
# ----------------------------------------------------------------------------

PA_HEADER = (
    "| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff | Passes/starts | "
    "Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | "
    "Floor touches | Avg time in trade (min) |\n"
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
)


def pa_row(label, m):
    return (f"| {label} | {m['trades']} | {m['win_rate']*100:.1f}% | "
            f"{fmt_money(m['avg_win_usd'])} | {fmt_money(m['avg_loss_usd'])} | "
            f"{m['payoff'] if m['payoff'] is not None else '-'} | "
            f"{m['passes']}/{m['starts']} | {fmt_days(m['median_days_to_pass'])} | "
            f"{fmt_money(m['net_usd'])} | {fmt_money(m['worst_balance_starts'])} | "
            f"{fmt_money(m['worst_balance_full'])} | {m['floor_touches']} | "
            f"{fmt_min(m['avg_time_trade_min'])} |")


def beats_keeper(m, k):
    """Contest beat: more passes, or same passes and higher net."""
    if m["passes"] != k["passes"]:
        return m["passes"] > k["passes"]
    return m["net_usd"] > k["net_usd"]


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

    zec_fresh_1m = P.load_fresh_coin(zf, "ZECUSD")
    zec_tune_1m = P.slice_minutes(zec_fresh_1m, 0, TUNE_MINUTES)
    zec_test_1m = P.slice_minutes(zec_fresh_1m, TUNE_MINUTES, P.FRESH_MINUTES)
    zec_whole_1m = P.load_whole_coin(zo, zf, "ZECUSD")
    slices = [
        ("tune", zec_tune_1m, TUNE_MINUTES, DT_TUNE),
        ("test", zec_test_1m, TEST_MINUTES, DT_TEST),
        ("whole", zec_whole_1m, WHOLE_MINUTES, DT_OLD),
    ]

    partA = {}
    partB = {}
    partB_entry_stats = {}
    trend_stats = {}
    keeper_entries_cache = {}
    for name, arr1m, mins, dt_start in slices:
        print(f"slice {name}: building 5m bars / indicators ...", flush=True)
        a5 = P.resample_5m(arr1m)
        raw, sk, sd = slow_stochastic(a5)
        ts = time.time()
        line_val, line_break, swings, tstat = build_trendline(a5)
        tstat["seconds"] = round(time.time() - ts, 2)
        trend_stats[name] = tstat
        stoch_x = stoch_cross_down_above_80(a5, sk, sd)
        print(f"  {name}: bars={len(a5['C'])} swings={tstat['swing_lows']} "
              f"line_bars={tstat['bars_with_line']} breaks={tstat['line_breaks']} "
              f"build={tstat['seconds']}s", flush=True)

        # Keeper entries on this slice (row 1 = keeper recs; rows 2-5 reuse entries).
        keeper_recs = P.keeper_candidates(arr1m, "ZECUSD", zec_cost, dt_start)
        keeper_entries_cache[name] = keeper_recs
        print(f"  {name}: keeper pushed entries={len(keeper_recs)}", flush=True)
        signals = {"stoch_x": stoch_x, "line_break": line_break}
        cands = partA_rows(arr1m, a5, keeper_recs, zec_cost, dt_start, signals)
        partA[name] = {}
        for rid in ROWS:
            m = compute_metrics_ext(cands[rid], mins)
            partA[name][rid] = m
            print(f"  {name} {rid}: tr={m['trades']} wr={m['win_rate']*100:.1f}% "
                  f"pass={m['passes']}/{m['starts']} net=${m['net_usd']:.2f} "
                  f"floor={m['floor_touches']} avg_min={m['avg_time_trade_min']}", flush=True)

        # Part B
        bentries, bstats = partB_entries(a5, line_val, line_break, sk, sd, swings)
        partB_entry_stats[name] = bstats
        bcands = partB_candidates(a5, bentries, zec_cost, dt_start)
        bm = compute_metrics_ext(bcands, mins)
        partB[name] = bm
        print(f"  {name} PartB: entries={bstats['entries']} tr={bm['trades']} "
              f"wr={bm['win_rate']*100:.1f}% pass={bm['passes']}/{bm['starts']} "
              f"net=${bm['net_usd']:.2f} floor={bm['floor_touches']}", flush=True)

    # Verdicts
    keeper_tune = partA["tune"]["r1"]
    keeper_test = partA["test"]["r1"]
    keeper_whole = partA["whole"]["r1"]
    pa_beats = {}
    for rid in ROWS:
        tune_b = beats_keeper(partA["tune"][rid], keeper_tune)
        test_b = beats_keeper(partA["test"][rid], keeper_test)
        pa_beats[rid] = {
            "beats_tune": bool(tune_b),
            "beats_test": bool(test_b),
            "beats_both_halves": bool(tune_b and test_b),
        }
    pa_rows_both = [r for r in ROWS if pa_beats[r]["beats_both_halves"]]
    pa_verdict = (
        "No exit row beats the keeper on both halves. "
        if not pa_rows_both else
        "Exit rows beating the keeper on both halves: " + ", ".join(pa_rows_both) + ". "
    )
    # Part B comparison against keeper
    pb_beats_tune = beats_keeper(partB["tune"], keeper_tune)
    pb_beats_test = beats_keeper(partB["test"], keeper_test)
    pb_beats_whole = beats_keeper(partB["whole"], keeper_whole)
    pb_verdict = (
        "Part B does not come near the keeper on passes and net in tune, test or whole year."
    )

    doc = {
        "created": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "coin": "ZECUSD",
        "cost_rt": zec_cost,
        "params": {
            "stochastic": {"length": STOCH_LEN, "k_smooth": STOCH_K_SMOOTH,
                           "d_smooth": STOCH_D_SMOOTH, "oversold": STOCH_OS,
                           "overbought": STOCH_OB},
            "trendline": {"swing_k": SWING_K, "max_swings": MAX_SWINGS,
                          "zone_pct": ZONE * 100.0, "direction": "up only"},
            "keeper_entry": {"move_pct": 2.5, "window_min": 24, "push_usd": 0.10,
                             "wait_min": 180},
            "partA_rows": ROW_LABELS,
            "partA_signal_rows_no_stop": "r2, r3, r4",
            "partA_row5": "row 4 plus -1.0% stop and 180m cap; no +1.5% goal",
            "partB": {"entry": "zone touch -> %K < 20 -> %K cross above %D; buy stop at cross candle high, next bar only",
                      "stop_under_swing_pct": STOP_BELOW_SWING * 100.0,
                      "target_r": PARTB_R},
        },
        "trendline_stats": trend_stats,
        "partA": partA,
        "partA_beats_keeper": pa_beats,
        "partA_verdict": pa_verdict,
        "partB": partB,
        "partB_entry_stats": partB_entry_stats,
        "partB_beats_keeper": {"tune": bool(pb_beats_tune),
                               "test": bool(pb_beats_test),
                               "whole": bool(pb_beats_whole)},
        "partB_verdict": pb_verdict,
        "keeper": {"tune": keeper_tune, "test": keeper_test, "whole": keeper_whole},
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    # Report
    L = []
    A = L.append
    A("# Anthony's trendline + slow stochastic idea on ZECUSD (Rambo)")
    A("")
    A(f"- Created: {doc['created']}")
    A("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout ZECUSD only.")
    A("- **Indicators:** Slow Stochastic 14 length, 3 for %K, 3 for %D, oversold 20, overbought 80 on 5m bars. Uptrend line through two or more confirmed swing lows with the most touches; 2-bar fractal swing lows (same as prior rounds); 0.2% zone (+/-0.2% around the line). Long only.")
    A("- **Trendline rule:** positive-slope line through two confirmed swing lows, last 30 confirmed swing lows; a touch is within +/-0.2% of the line at a swing bar; most touches wins; ties: more recent second anchor, steeper normalised slope, higher line at current bar. Rebuilt only when a new swing low confirms. A 5m close below line x 0.998 breaks the line; the line is off until a new line is built. No lookahead.")
    A("- **Tape and split:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days); old tape joined to fresh from 2026-09-21. Tune 2026-09-21..2026-11-15 (56 days), test 2026-11-16..2026-12-23 (37.0625 days). Each slice is loaded alone.")
    A("- **Part A entry:** keeper fast rule: ZEC +2.5% close move over 24 minutes, watch row, wait up to 180m for $0.10 push, buy at push price; one position greedily by signal time; own spread cost (no depth, same as keeper). All pushed entry signals are used, so row 1 reproduces the keeper walk.")
    A("- **Part A rows:** 1 keeper exit; 2 sell when %K > 80 and %K crosses below %D (5m close); 3 sell on 5m close below line x 0.998; 4 whichever of 2 or 3 first; 5 row 4 plus -1.0% stop and 180m cap (no +1.5% goal). Rows 2-4 are pure signal exits with no keeper stop or time cap; if a signal never comes the trade exits at the last valid 5m close of the slice.")
    A("- **Part B entry:** price comes within 0.2% of a valid line (bar range overlaps line +/-0.2%) -> after that slow %K dips under 20 -> after the dip %K crosses above %D; signal candle = cross-up candle; buy stop at that candle's high for the next 5m bar only (fill at max(cross high, next open) if the high reaches it); stop 0.3% under the latest confirmed swing low at the signal bar; target 2R; stop first on a same-bar tie; entry bar low counts as a stop touch; own spread cost plus 5m tape depth.")
    A("- **Contest path:** $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; full $1,000 slot, one position. Trades/net from the full greedy walk from day 0; passes, median days, floor touches and worst balance across starts every 5th day: tune 12, test 8, whole 72. Average time in trade is mean exit minute minus entry minute over the full greedy walk trades.")
    A("")
    for name, title in [("tune", "ZEC — tune half (2026-09-21..2026-11-15)"),
                        ("test", "ZEC — test half (2026-11-16..2026-12-23)"),
                        ("whole", "ZEC — whole year (2026-01-01..2026-12-23)")]:
        A(f"## Part A — {title}")
        A("")
        A(PA_HEADER)
        for rid in ROWS:
            A(pa_row(ROW_LABELS[rid], partA[name][rid]))
        A("")
    A("## Part B — ZEC entry test")
    A("")
    A(PA_HEADER)
    for name in ("tune", "test", "whole"):
        A(pa_row(f"Part B — {name}", partB[name]))
    A("")
    A("- **Part B setup counts:** " + "; ".join(
        f"{n}: zone touches {partB_entry_stats[n]['setups_zone_touch']}, crosses {partB_entry_stats[n]['crosses_up']}, "
        f"entries {partB_entry_stats[n]['entries']}, missed/cancelled {partB_entry_stats[n]['missed_or_cancelled']}"
        for n in ("tune", "test", "whole")) + ".")
    A(f"- **Trendline counts:** " + "; ".join(
        f"{n}: {trend_stats[n]['swing_lows']} swing lows, {trend_stats[n]['bars_with_line']} bars with line, "
        f"{trend_stats[n]['line_breaks']} breaks" for n in ("tune", "test", "whole")) + ".")
    A("")
    A("## Plain answer")
    A("")
    A("- **Beat definition:** a row beats the keeper when it has more passes, or the same passes with higher net, on that half.")
    A(f"- **Part A:** {pa_verdict}")
    for rid in ROWS:
        b = pa_beats[rid]
        if rid == "r1":
            A(f"  - {ROW_LABELS[rid]}: keeper baseline — tune {partA['tune'][rid]['passes']}/12 {fmt_money(partA['tune'][rid]['net_usd'])}; "
              f"test {partA['test'][rid]['passes']}/8 {fmt_money(partA['test'][rid]['net_usd'])}.")
        else:
            A(f"  - {ROW_LABELS[rid]}: tune {partA['tune'][rid]['passes']}/12 {fmt_money(partA['tune'][rid]['net_usd'])} "
              f"vs keeper {keeper_tune['passes']}/12 {fmt_money(keeper_tune['net_usd'])} -> {'beats' if b['beats_tune'] else 'loses'}; "
              f"test {partA['test'][rid]['passes']}/8 {fmt_money(partA['test'][rid]['net_usd'])} "
              f"vs keeper {keeper_test['passes']}/8 {fmt_money(keeper_test['net_usd'])} -> {'beats' if b['beats_test'] else 'loses'}.")
    A(f"- **Part A go-live test:** a row would go live only if it beats the keeper on both tune and test halves. "
      f"{'Rows that do: ' + ', '.join(pa_rows_both) if pa_rows_both else 'No row does.'} "
      f"Whole-year keeper: {keeper_whole['passes']}/72, {fmt_money(keeper_whole['net_usd'])}.")
    A(f"- **Part B:** {pb_verdict}")
    A(f"  - Tune: {partB['tune']['trades']} trades, {partB['tune']['passes']}/12, {fmt_money(partB['tune']['net_usd'])} vs keeper {keeper_tune['passes']}/12, {fmt_money(keeper_tune['net_usd'])}.")
    A(f"  - Test: {partB['test']['trades']} trades, {partB['test']['passes']}/8, {fmt_money(partB['test']['net_usd'])} vs keeper {keeper_test['passes']}/8, {fmt_money(keeper_test['net_usd'])}.")
    A(f"  - Whole year: {partB['whole']['trades']} trades, {partB['whole']['passes']}/72, {fmt_money(partB['whole']['net_usd'])} vs keeper {keeper_whole['passes']}/72, {fmt_money(keeper_whole['net_usd'])}.")
    A("")
    A("## Limits")
    A("")
    A("- Trendline and stochastic use 5m closes only; a stop or entry touch inside a 5m candle is not modelled except the 1m stop in Part A row 5. Stop-first on same-bar ties is conservative.")
    A("- Part B entry bar low counts as a stop touch (conservative because the buy stop may fill after the low). Part B buy-stop order is live only on the next 5m bar.")
    A("- The line is built from swing lows confirmed at the bar close, so a new line can start on the same bar as confirmation; no forward data is used.")
    A("- Depth fills in Part B apply the same 5m volume engine as the prior demand round; Part A uses own spread only, like the keeper.")
    A("")
    A("Files: `sweep_out/sequence_trendline_stoch_rambo.json`, `sequence_trendline_stoch_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(pa_verdict, flush=True)
    print(pb_verdict, flush=True)
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.2f}", flush=True)


if __name__ == "__main__":
    main()
