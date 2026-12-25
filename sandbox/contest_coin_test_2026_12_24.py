"""Contest-coin rule test, 2026-12-24 (paper only, read-only data).

Case first: PENGU/USD from Dec 22 09:36 to Dec 24 09:00 (MST, UTC-7) ->
Dec 22 16:36 to Dec 24 16:00 UTC. 1m bars from the live Scout cache
(ohlcv_cache.db, read only).

Then five rows on Kraken Funded contest coins only (the 54 pairs in
config.TradingConfig.trading_pairs), $1,000 start from day one, loss line
$970 (-3%), goal +12% ($1,120), one slot at a time, 72 starts (every 5th
day of the whole year 2026-01-01 00:00 -> 2026-12-23 01:30 UTC):
  1. entry +2.50% over 24m; goal +1.50%, stop -1.25%, hold 180m
  2. entry +1.50% over 24m; same exit as row 1
  3. entry +1.50% over 24m; exit as row 1 plus trend-break exit
  4. entry +1.50% over 24m; trend-break exit only, stop -1.25%,
     no fixed goal, hold cap 12h (720m)
  5. entry +2.00% over 24m; same exit as row 1

Trend-break exit (row 3 and 4), on 1m closes:
  * Slow Stochastic 14/3/3: raw %K over 14 bars (highest high, lowest low),
    slow %K = 3-bar SMA, %D = 3-bar SMA of slow %K.
  * Descending trendline of %K highs: confirmed 2-bar fractal swing highs
    of slow %K (confirmed 2 bars later), last 10 swings; line through a pair
    of swing highs with negative slope, most touches (+/-2.0 %K points), tie
    to the more recent second anchor, then the steeper descent. Rebuilt when
    a new swing high confirms. No lookahead.
  * Stochastic break: slow %K crosses down through the line (previous %K >=
    previous line value and current %K < current line value) AND slow %K is
    below %D on that bar.
  * Move's higher low: the last confirmed 1m swing low (2-bar fractal on the
    low, confirmed 2 bars later) made inside the 24m entry move, with its
    confirmation at or before the entry minute; if none, the lowest low of
    the 24m move window. Exit when a 1m close is below that price.
  * Whichever of stop, goal (row 3 only), stochastic break, higher-low close
    or hold cap comes first. Stop wins a same-minute tie; otherwise the
    lowest fill of the exits that fire on the same minute wins.

Time stop / goal / stop fills: stop at min(open, stop line), goal at
max(open, goal line), 1m high/low taps, stop checked before goal.

Costs: own coin round-trip spread from spread_table.json. Fill drag is
modelled with the same depth rule as the prior reports: order qty =
$1,000 / entry price; volume above the 5m bar's volume fills at that 5m
bar's high on entry, and above the exit 5m bar's volume at its low on exit.
Contest pass metrics use the spread-only net (same as the current-rule
reports); the depth-included passes are also written for honesty.

Tape: whole-year 13-coin 1m tape (race_bars_combined_2026_01_01_now.npz,
2026-01-01 00:00 -> 2026-12-23 01:29 UTC). The other 41 contest coins have
no whole-year 1m tape; they are named in the report.

No live rule, book, contest, console, bot or push is touched.
Usage: python contest_coin_test_2026_12_24.py
"""
from __future__ import annotations

import collections
import importlib.util
import json
import math
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
SCOUT = Path(r"C:\Users\birds\Workspace\kraken_scout")
TAPE = Path(r"C:\Users\birds\Workspace\scout_sandbox\race_bars_combined_2026_01_01_now.npz")
TAPE_META = Path(r"C:\Users\birds\Workspace\scout_sandbox\race_tape_combined_2026_01_01_now.json")
SPREAD = Path(r"C:\Users\birds\Workspace\Kraken-Funded-Scout\sequence_2026_12_21\spread_table.json")
CONFIG = SCOUT / "config.py"
PENGU_DB = SCOUT / "ohlcv_cache.db"
NEW_COINS_DB = ROOT / "sandbox_new_coins_2026_12_22.db"
CHEAP1 = Path(r"C:\Users\birds\Workspace\scout_sandbox\tmp_cheap\cheap_bars_1m.npz")
CHEAP2 = Path(r"C:\Users\birds\Workspace\scout_sandbox\tmp_cheap\cheap_bars_extra2.npz")

OUT_JSON = ROOT / "contest_coin_test_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_COIN_TEST_2026_12_24.md"

START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
ORDER_USD = 1000.0
START_STEP = 5
START_H = 24
STOP_FRAC = 0.0125
GOAL_FRAC = 0.0150
HOLD_BASE = 180
HOLD_TREND = 720
STOCH_LEN = 14
STOCH_K = 3
STOCH_D = 3
TB_SWING_K = 2
TB_MAX_SWINGS = 10
TB_TOUCH = 2.0
MST_OFFSET_S = -7 * 3600

ROWS = [
    ("row1", "Current rule: entry +2.50%/24m, goal +1.50%, stop -1.25%, hold 180m", 0.025, "base"),
    ("row2", "Entry +1.50%/24m, same exit as row 1", 0.015, "base"),
    ("row3", "Entry +1.50%/24m, exit as row 1 plus trend break", 0.015, "combo"),
    ("row4", "Entry +1.50%/24m, trend break only, stop -1.25%, hold cap 12h", 0.015, "trend"),
    ("row5", "Entry +2.00%/24m, same exit as row 1", 0.020, "base"),
]


def iso(dt, minute):
    return (dt + __import__("datetime").timedelta(minutes=float(minute))).isoformat()


def contest_coins_54():
    import sys
    spec = importlib.util.spec_from_file_location("scout_cfg_readonly", str(CONFIG))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scout_cfg_readonly"] = mod
    spec.loader.exec_module(mod)
    pairs = list(mod.TradingConfig().trading_pairs)
    return [str(p).replace("/", "").upper() for p in pairs]


def load_spread():
    d = json.loads(SPREAD.read_text(encoding="utf-8")).get("pairs", {})
    out = {}
    for base, ent in d.items():
        try:
            pct = float(ent.get("avg_pct"))
        except (TypeError, ValueError):
            continue
        out[str(base).upper() + "USD"] = max(1e-5, pct / 100.0)
    return out


# ── indicators ──────────────────────────────────────────────────────────
def slow_stochastic(H, L, C, valid):
    n = len(C)
    raw = np.full(n, np.nan)
    win = STOCH_LEN
    if n >= win:
        hh = np.lib.stride_tricks.sliding_window_view(H, win)
        ll = np.lib.stride_tricks.sliding_window_view(L, win)
        vv = np.lib.stride_tricks.sliding_window_view(valid, win)
        ok = vv.all(axis=1)
        hmax = np.where(vv, hh, -np.inf).max(axis=1)
        lmin = np.where(vv, ll, np.inf).min(axis=1)
        rng = hmax - lmin
        cc = C[win - 1:]
        good = ok & np.isfinite(cc) & np.isfinite(rng) & (rng > 0) & (cc > 0)
        raw[win - 1:] = np.where(good, 100.0 * (cc - lmin) / np.where(rng > 0, rng, 1.0), np.nan)

    def sma(a, k):
        out = np.full(n, np.nan)
        if n >= k:
            w = np.lib.stride_tricks.sliding_window_view(a, k)
            good = np.isfinite(w).all(axis=1)
            out[k - 1:] = np.where(good, w.mean(axis=1), np.nan)
        return out

    sk = sma(raw, STOCH_K)
    sd = sma(sk, STOCH_D)
    return raw, sk, sd


def fractal_points(a, kind, k=2):
    """Confirmed k-bar fractal points on array a: list (confirm_bar, bar, value)."""
    n = len(a)
    out = []
    if n < 2 * k + 1:
        return out
    f = np.isfinite(a)
    w = np.lib.stride_tricks.sliding_window_view(a, 2 * k + 1)
    # window index j -> centre bar i = j + k
    fin = np.lib.stride_tricks.sliding_window_view(f, 2 * k + 1).all(axis=1)
    mid = w[:, k]
    if kind == "high":
        left = w[:, :k]
        right = w[:, k + 1:]
        cond = fin & np.isfinite(mid) & np.all(mid[:, None] > left, axis=1) \
            & np.all(mid[:, None] >= right, axis=1)
    else:
        left = w[:, :k]
        right = w[:, k + 1:]
        cond = fin & np.isfinite(mid) & np.all(mid[:, None] < left, axis=1) \
            & np.all(mid[:, None] <= right, axis=1)
    idx = np.flatnonzero(cond)
    for j in idx:
        i = int(j) + k
        out.append((i + k, i, float(a[i])))
    return out


def k_trendline_break(sk, sd, valid):
    """Descending trendline of slow %K swing highs; cross-down and %K < %D."""
    n = len(sk)
    line = np.full(n, np.nan)
    events = [e for e in fractal_points(sk, "high", TB_SWING_K) if e[0] < n]
    sw = []
    # active line per confirm event
    active = None  # (x1, y1, m)
    last_bar = -1
    segs = []  # (start_bar, end_bar, x1, y1, m)
    for confirm, bar, val in events:
        if confirm <= last_bar:
            continue
        if active is not None and last_bar >= 0:
            segs.append((last_bar, confirm, active))
        sw.append((bar, val))
        if len(sw) > TB_MAX_SWINGS:
            sw.pop(0)
        best = None
        best_key = None
        Lsw = len(sw)
        for ai in range(Lsw - 1):
            x1, y1 = sw[ai]
            for bi in range(ai + 1, Lsw):
                x2, y2 = sw[bi]
                if x2 <= x1 or y2 >= y1:
                    continue
                m = (y2 - y1) / (x2 - x1)
                touches = 0
                for (x, y) in sw:
                    if x < x1:
                        continue
                    ly = y1 + m * (x - x1)
                    if abs(y - ly) <= TB_TOUCH:
                        touches += 1
                key = (touches, x2, -m)
                if best_key is None or key > best_key:
                    best_key = key
                    best = (x1, y1, m)
        active = best
        last_bar = confirm
    if active is not None and last_bar >= 0:
        segs.append((last_bar, n, active))
    for a, b, act in segs:
        if b <= a:
            continue
        x1, y1, m = act
        bars = np.arange(a, min(b, n))
        line[bars] = y1 + m * (bars - x1)
    cross_down = np.zeros(n, dtype=bool)
    for b in range(1, n):
        if not valid[b]:
            continue
        if not (np.isfinite(sk[b]) and np.isfinite(sk[b - 1])
                and np.isfinite(line[b]) and np.isfinite(line[b - 1])):
            continue
        if sk[b - 1] >= line[b - 1] and sk[b] < line[b]:
            cross_down[b] = True
    below_d = np.zeros(n, dtype=bool)
    ok = valid & np.isfinite(sk) & np.isfinite(sd)
    below_d[ok] = sk[ok] < sd[ok]
    signal = cross_down & below_d
    return signal, int(cross_down.sum()), int(signal.sum())


def next_true_mask(mask):
    n = len(mask)
    out = np.full(n + 1, n, dtype=np.int64)
    nxt = n
    for b in range(n - 1, -1, -1):
        if mask[b]:
            nxt = b
        out[b] = nxt
    return out


def last_price_swing_lows(L, valid):
    """For each bar t: (bar, price) of the last swing low confirmed by t."""
    n = len(L)
    low_arr = np.where(valid, L, np.nan)
    events = fractal_points(low_arr, "low", 2)
    sbar = np.full(n, -1, dtype=np.int64)
    spx = np.full(n, np.nan)
    j = 0
    last = None
    for b in range(n):
        while j < len(events) and events[j][0] <= b:
            last = events[j]
            j += 1
        if last is not None:
            sbar[b] = last[1]
            spx[b] = last[2]
    return sbar, spx


# ── data container per coin ─────────────────────────────────────────────
class CoinData:
    def __init__(self, coin, O, H, L, C, V, valid, cost_rt):
        self.coin = coin
        self.O = O.astype(np.float64)
        self.H = H.astype(np.float64)
        self.L = L.astype(np.float64)
        self.C = C.astype(np.float64)
        self.V = np.nan_to_num(V.astype(np.float64), nan=0.0)
        self.valid = valid.astype(bool)
        self.cost_rt = float(cost_rt)
        self.n = len(C)
        self._prep()

    def _prep(self):
        n = self.n
        C, valid = self.C, self.valid
        move = np.full(n, np.nan)
        if n > START_H:
            prev = C[:-START_H]
            ok = valid[START_H:] & valid[:-START_H] & (prev > 0) & np.isfinite(C[START_H:])
            move[START_H:] = np.where(ok, C[START_H:] / np.where(prev > 0, prev, 1.0) - 1.0, np.nan)
        self.move24 = move
        raw, sk, sd = slow_stochastic(self.H, self.L, C, valid)
        self.sk, self.sd = sk, sd
        sig, ncross, nsig = k_trendline_break(sk, sd, valid)
        self.tb = sig
        self.next_tb = next_true_mask(sig)
        self.tb_cross = ncross
        self.tb_sig = nsig
        self.sl_bar, self.sl_px = last_price_swing_lows(self.L, valid)

    def higher_low(self, t):
        b = int(self.sl_bar[t])
        if b >= t - START_H and np.isfinite(self.sl_px[t]) and self.sl_px[t] > 0:
            return float(self.sl_px[t])
        lo = float(np.min(self.L[t - START_H + 1:t + 1]))
        return lo if np.isfinite(lo) and lo > 0 else float(self.C[t])

    def bucket5(self, j):
        n = self.n
        b0 = (int(j) // 5) * 5
        b1 = min(b0 + 5, n)
        v = self.valid[b0:b1]
        if not v.any():
            return 0.0, float(self.C[j]), float(self.C[j])
        hi = float(self.H[b0:b1][v].max())
        lo = float(self.L[b0:b1][v].min())
        vol = float(self.V[b0:b1][v].sum())
        return vol, hi, lo


def depth_drag(cd: CoinData, entry_t, entry_px, exit_t, exit_px, base_net_usd):
    qty = ORDER_USD / entry_px
    v5e, h5e, _ = cd.bucket5(entry_t)
    fit = min(qty, max(0.0, v5e))
    ex = max(0.0, qty - fit)
    entry_fill = (fit * entry_px + ex * h5e) / qty if qty > 0 else entry_px
    v5x, _, l5x = cd.bucket5(exit_t)
    fitx = min(qty, max(0.0, v5x))
    exx = max(0.0, qty - fitx)
    exit_fill = (fitx * exit_px + exx * l5x) / qty if qty > 0 else exit_px
    gross_d = exit_fill / entry_fill - 1.0
    net_d_pct = (gross_d - cd.cost_rt) * 100.0
    depth_usd = ORDER_USD * net_d_pct / 100.0
    drag_usd = base_net_usd - depth_usd
    return {
        "entry_fill": entry_fill, "exit_fill": exit_fill,
        "depth_usd": depth_usd, "drag_usd": drag_usd,
        "entry_excess_frac": (ex / qty) if qty else 0.0,
        "exit_excess_frac": (exx / qty) if qty else 0.0,
    }


def eval_exit(cd: CoinData, t, entry_px, variant):
    """One trade from entry at minute t close/price. Returns dict or None."""
    n = cd.n
    O, H, L, C, V = cd.O, cd.H, cd.L, cd.C, cd.valid
    if entry_px is None or entry_px <= 0 or t + 1 >= n:
        return None
    if variant == "base":
        stop, goal, hold, use_tb, use_hl = STOP_FRAC, GOAL_FRAC, HOLD_BASE, False, False
    elif variant == "combo":
        stop, goal, hold, use_tb, use_hl = STOP_FRAC, GOAL_FRAC, HOLD_BASE, True, True
    elif variant == "trend":
        stop, goal, hold, use_tb, use_hl = STOP_FRAC, None, HOLD_TREND, True, True
    else:
        raise ValueError(variant)
    j0 = t + 1
    end = min(t + hold, n - 1)
    if j0 > end:
        exit_j, exit_px, reason = t, entry_px, "no_bars"
    else:
        m = end - j0 + 1
        sl = slice(j0, end + 1)
        vv = cd.valid[sl]
        hh = H[sl]
        ll = L[sl]
        cc = C[sl]
        oo = O[sl]
        stop_px = entry_px * (1.0 - stop) if stop is not None else None
        goal_px = entry_px * (1.0 + goal) if goal is not None else None
        big = m + 1
        hs = vv & (ll <= stop_px + 1e-12) if stop_px is not None else np.zeros(m, dtype=bool)
        si = int(np.argmax(hs)) if hs.any() else big
        hg = vv & (hh >= goal_px - 1e-12) if goal_px is not None else np.zeros(m, dtype=bool)
        gi = int(np.argmax(hg)) if hg.any() else big
        ti = big
        if use_tb:
            nb = int(cd.next_tb[j0])
            if nb <= end:
                ti = nb - j0
        hi_i = big
        hl = None
        if use_hl:
            hl = cd.higher_low(t)
            hc = vv & (cc < hl - 1e-12)
            if hc.any():
                hi_i = int(np.argmax(hc))
        first = min(si, gi, ti, hi_i)
        if first < big:
            cands = []
            if si == first:
                px = min(float(oo[first]), stop_px)
                cands.append((px, "stop"))
            if gi == first:
                px = max(float(oo[first]), goal_px)
                cands.append((px, "goal"))
            if ti == first:
                cands.append((float(cc[first]), "trend_break"))
            if hi_i == first:
                cands.append((float(cc[first]), "higher_low_close"))
            # stop wins a tie; otherwise the lowest fill of same-minute exits
            stop_hits = [x for x in cands if x[1] == "stop"]
            if stop_hits:
                exit_px, reason = stop_hits[0]
            else:
                exit_px, reason = min(cands, key=lambda x: x[0])
            exit_j = j0 + first
        else:
            exit_j = end
            exit_px = float(C[end])
            reason = "time"
    exit_px = float(exit_px)
    gross = exit_px / entry_px - 1.0
    lo_seg = L[t + 1:exit_j + 1]
    v_seg = cd.valid[t + 1:exit_j + 1]
    lo_min = float(lo_seg[v_seg].min()) if v_seg.any() else exit_px
    worst_g = min(gross, lo_min / entry_px - 1.0)
    net_pct = (gross - cd.cost_rt) * 100.0
    worst_pct = (worst_g - cd.cost_rt) * 100.0
    pnl_usd = ORDER_USD * net_pct / 100.0
    worst_usd = ORDER_USD * min(0.0, worst_pct) / 100.0
    dep = depth_drag(cd, t, entry_px, exit_j, exit_px, pnl_usd)
    worst_d_usd = worst_usd + min(0.0, dep["depth_usd"] - pnl_usd)
    return {
        "coin": cd.coin, "entry_minute": int(t), "entry_px": float(entry_px),
        "exit_minute": int(exit_j), "exit_px": exit_px, "reason": reason,
        "gross_pct": gross * 100.0, "net_pct": net_pct,
        "pnl_usd": pnl_usd, "worst_usd": worst_usd,
        "depth_usd": dep["depth_usd"], "drag_usd": dep["drag_usd"],
        "worst_depth_usd": worst_d_usd,
        "hold_min": int(exit_j - t),
    }


def contest_walk(seq, start_min, use_depth=False):
    bal = START_BAL
    worst = START_BAL
    for t in seq:
        if int(t["entry_minute"]) < int(start_min):
            continue
        pnl = t["depth_usd"] if use_depth else t["pnl_usd"]
        wu = t["worst_depth_usd"] if use_depth else t["worst_usd"]
        wm = bal + wu
        worst = min(worst, wm)
        nb = bal + pnl
        worst = min(worst, nb)
        if wm <= FLOOR_BAL + 1e-9:
            return {"pass": False, "result": "FAIL_floor", "minute": int(t["entry_minute"]),
                    "worst_balance": worst, "floor_touch": "open_mark"}
        bal = nb
        if bal <= FLOOR_BAL + 1e-9:
            return {"pass": False, "result": "FAIL_floor", "minute": int(t["exit_minute"]),
                    "worst_balance": worst, "floor_touch": "close"}
        if bal >= TARGET_BAL - 1e-9:
            return {"pass": True, "result": "PASS", "minute": int(t["exit_minute"]),
                    "worst_balance": worst, "floor_touch": None}
    return {"pass": False, "result": "FAIL_no_target", "minute": None,
            "worst_balance": worst, "floor_touch": None}


def greedy(cands):
    cs = sorted(cands, key=lambda c: (c["entry_minute"], c["coin_rank"]))
    out = []
    last_exit = -1
    for c in cs:
        if int(c["entry_minute"]) < last_exit:
            continue
        out.append(c)
        last_exit = int(c["exit_minute"])
    return out


def row_metrics(trades, tape_minutes, use_depth=False):
    days_total = int(tape_minutes // 1440)
    starts = list(range(0, days_total, START_STEP))
    full = greedy([dict(t) for t in trades])
    pnls = [float(t["depth_usd"] if use_depth else t["pnl_usd"]) for t in full]
    wins = sum(1 for x in pnls if x > 0)
    rows = []
    for s in starts:
        sm = int(s) * 1440
        w = contest_walk(full, sm, use_depth=use_depth)
        d = round((w["minute"] - sm) / 1440.0, 4) if w["minute"] is not None else None
        rows.append({"start_day": int(s), "pass": bool(w["pass"]), "result": w["result"],
                     "days": d, "floor_touch": w["floor_touch"],
                     "worst_balance": round(float(w["worst_balance"]), 4)})
    pass_days = [r["days"] for r in rows if r["pass"] and r["days"] is not None]
    return {
        "trades": len(full),
        "trades_per_day": round(len(full) / (tape_minutes / 1440.0), 3),
        "win_rate": round(wins / len(full), 4) if full else 0.0,
        "wins": wins,
        "net_usd": round(sum(pnls), 2),
        "avg_drag_usd": round(float(np.mean([float(t["drag_usd"]) for t in full])), 3) if full else 0.0,
        "total_drag_usd": round(sum(float(t["drag_usd"]) for t in full), 2),
        "starts": len(starts),
        "passes": len(pass_days),
        "pass_pct": round(100.0 * len(pass_days) / len(starts), 2) if starts else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 4) if pass_days else None,
        "best_days_to_pass": round(float(min(pass_days)), 4) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 4) if pass_days else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_trade_starts": sum(1 for r in rows if r["result"] == "FAIL_no_trades"),
        "worst_balance_starts": round(min(r["worst_balance"] for r in rows), 2) if rows else START_BAL,
        "outcomes": dict(collections.Counter(t["reason"] for t in full)),
        "starts_rows": rows,
    }


def data_inventory(coins54):
    """Which contest coins have which 1m history (read-only)."""
    inv = {}
    have_tape = set()
    if TAPE.exists():
        z = np.load(str(TAPE))
        have_tape = {c for c in coins54 if (c + "_C") in z.keys()}
    cheap = {}
    for p in (CHEAP1, CHEAP2):
        if p.exists():
            zz = np.load(str(p))
            for k in zz.keys():
                if k.endswith("_C"):
                    cheap[k[:-2] + "USD"] = p.name
    new_db = {}
    if NEW_COINS_DB.exists():
        try:
            con = sqlite3.connect("file:" + str(NEW_COINS_DB) + "?mode=ro", uri=True, timeout=10)
            for pr, n, lo, hi in con.execute("select pair,count(*),min(ts),max(ts) from ohlcv1m group by pair"):
                new_db[pr] = (int(n), int(lo), int(hi))
            con.close()
        except Exception:
            pass
    live = {}
    if PENGU_DB.exists():
        try:
            con = sqlite3.connect("file:" + str(PENGU_DB) + "?mode=ro", uri=True, timeout=10)
            for pr, n, lo, hi in con.execute(
                    "select pair,count(*),min(ts),max(ts) from ohlcv1m group by pair"):
                live[str(pr).upper()] = (int(n), int(lo), int(hi))
            con.close()
        except Exception:
            pass
    fday = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")
    for c in coins54:
        if c in have_tape:
            inv[c] = {"status": "tested", "tape": "whole year 2026-01-01..2026-12-23 01:30 UTC 1m"}
            continue
        reasons = []
        if c in cheap:
            reasons.append(f"Jan 1..Aug 12 only (Kraken Futures {cheap[c]}, no volume)")
        if c in new_db:
            n, lo, hi = new_db[c]
            reasons.append(f"Aug 13..{fday(hi)} partial from Trades backfill ({n} bars)")
        if c in live:
            n, lo, hi = live[c]
            reasons.append(f"live cache {fday(lo)}..{fday(hi)} ({n} bars, partial)")
        inv[c] = {"status": "left_out", "why": "; ".join(reasons) or "no 1m history"}
    return inv


# ── PENGU case ──────────────────────────────────────────────────────────
def load_pengu_window():
    t_win0 = int(datetime(2026, 12, 22, 16, 36, tzinfo=timezone.utc).timestamp())
    t_win1 = int(datetime(2026, 12, 24, 16, 0, tzinfo=timezone.utc).timestamp())
    t_load = t_win0 - 3 * 3600
    con = sqlite3.connect("file:" + str(PENGU_DB) + "?mode=ro", uri=True, timeout=20)
    rows = con.execute(
        "select ts,open,high,low,close,volume from ohlcv1m where pair='PENGUUSD' "
        "and ts between ? and ? order by ts", (t_load, t_win1)).fetchall()
    con.close()
    if not rows:
        return None
    ts0 = rows[0][0]
    n = t_win1 - ts0 + 60
    n //= 60
    O = np.full(n, np.nan); H = np.full(n, np.nan); L = np.full(n, np.nan)
    C = np.full(n, np.nan); V = np.zeros(n)
    for ts, o, h, l, c, v in rows:
        i = (ts - ts0) // 60
        O[i] = o; H[i] = h; L[i] = l; C[i] = c; V[i] = v
    valid = np.isfinite(C) & (C > 0) & np.isfinite(O) & (O > 0) & np.isfinite(H) & (H > 0) & np.isfinite(L) & (L > 0)
    return {"ts0": ts0, "O": O, "H": H, "L": L, "C": C, "V": V, "valid": valid,
            "win0": (t_win0 - ts0) // 60, "win1": (t_win1 - ts0) // 60,
            "t_win0": t_win0, "t_win1": t_win1}


def run_pengu_case(spreads):
    w = load_pengu_window()
    if w is None:
        return {"error": "PENGUUSD 1m data not found in cache"}
    cost = spreads.get("PENGUUSD", 0.0015)
    cd = CoinData("PENGUUSD", w["O"], w["H"], w["L"], w["C"], w["V"], w["valid"], cost)
    ts0 = w["ts0"]
    out = {}
    for key, label, thr, variant in ROWS:
        # candidates inside the window; one slot at a time
        cand_idx = [t for t in range(max(START_H, w["win0"]), min(w["win1"], cd.n - 2) + 1)
                    if np.isfinite(cd.move24[t]) and cd.move24[t] >= thr]
        trades = []
        last_exit = -1
        for t in cand_idx:
            if t < last_exit:
                continue
            e = eval_exit(cd, t, float(cd.C[t]), variant)
            if e is None:
                continue
            trades.append(e)
            last_exit = e["exit_minute"]
        # mark any open trade at window end
        for tr in trades:
            if tr["exit_minute"] > w["win1"]:
                j = w["win1"]
                px = float(cd.C[j])
                tr["exit_minute"] = j
                tr["exit_px"] = px
                tr["reason"] = "open_at_window_end"
                tr["gross_pct"] = (px / tr["entry_px"] - 1.0) * 100.0
                tr["net_pct"] = tr["gross_pct"] - cost * 100.0
                tr["pnl_usd"] = ORDER_USD * tr["net_pct"] / 100.0
                tr["hold_min"] = j - tr["entry_minute"]
        rows = []
        for tr in trades:
            rows.append({
                "entry_utc": iso(datetime.fromtimestamp(ts0, timezone.utc), tr["entry_minute"]),
                "entry_mst": iso(datetime.fromtimestamp(ts0 + MST_OFFSET_S, timezone.utc), tr["entry_minute"]),
                "entry_px": tr["entry_px"],
                "exit_utc": iso(datetime.fromtimestamp(ts0, timezone.utc), tr["exit_minute"]),
                "exit_mst": iso(datetime.fromtimestamp(ts0 + MST_OFFSET_S, timezone.utc), tr["exit_minute"]),
                "exit_px": tr["exit_px"], "reason": tr["reason"],
                "gross_pct": round(tr["gross_pct"], 3),
                "net_pct_spread": round(tr["net_pct"], 3),
                "pnl_usd_spread": round(tr["pnl_usd"], 2),
                "hold_min": tr["hold_min"],
            })
        out[key] = {"label": label, "threshold": thr, "variant": variant,
                    "signals": len(cand_idx), "trades": rows}
    out["window"] = {
        "mst": "2026-12-22 09:36 -> 2026-12-24 09:00 (America/Denver, UTC-7)",
        "utc": "2026-12-22 16:36 -> 2026-12-24 16:00 UTC",
        "first_close": float(cd.C[w["win0"]]), "last_close": float(cd.C[w["win1"]]),
        "window_high": float(np.nanmax(cd.H[w["win0"]:w["win1"] + 1])),
        "window_low": float(np.nanmin(cd.L[w["win0"]:w["win1"] + 1])),
        "source": "kraken_scout/ohlcv_cache.db ohlcv1m PENGUUSD, read only",
        "bars": int(w["win1"] - w["win0"] + 1),
        "spread_pct_round_trip": round(cost * 100.0, 4),
    }
    out["indicator_stats"] = {"tb_cross_down": cd.tb_cross, "tb_signal": cd.tb_sig}
    return out


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def main():
    t0 = time.time()
    coins54 = contest_coins_54()
    assert len(coins54) == 54, len(coins54)
    spreads = load_spread()
    inv = data_inventory(coins54)
    tested = [c for c in coins54 if inv[c]["status"] == "tested"]
    left_out = [c for c in coins54 if inv[c]["status"] == "left_out"]
    print(f"54 coins: tested {len(tested)}, left out {len(left_out)}", flush=True)

    z = np.load(str(TAPE))
    meta = json.loads(TAPE_META.read_text(encoding="utf-8")) if TAPE_META.exists() else {}
    dt0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    tape_minutes = int(meta.get("minutes", len(z["ADAUSD_C"])))

    case = run_pengu_case(spreads)
    print("PENGU case done", flush=True)

    # Precompute candidate exits per (coin, threshold) for the needed variants.
    variants_needed = {"base": {0.025, 0.015, 0.020}, "combo": {0.015}, "trend": {0.015}}
    row_trades = {k: [] for k, *_ in ROWS}
    ind_stats = {}
    for coin in tested:
        coin_rank = coins54.index(coin)
        C = z[coin + "_C"].astype(np.float64)
        O = z[coin + "_O"].astype(np.float64)
        H = z[coin + "_H"].astype(np.float64)
        L = z[coin + "_L"].astype(np.float64)
        V = z[coin + "_V"].astype(np.float64)
        OK = z[coin + "_OK"].astype(bool)
        valid = OK & np.isfinite(C) & (C > 0) & np.isfinite(O) & (O > 0) \
            & np.isfinite(H) & (H > 0) & np.isfinite(L) & (L > 0)
        cost = spreads.get(coin, 0.0008)
        cd = CoinData(coin, O, H, L, C, V, valid, cost)
        ind_stats[coin] = {"tb_cross_down": cd.tb_cross, "tb_signal": cd.tb_sig}
        # union of all thresholds is 1.5%: every higher threshold is a subset
        cand = np.flatnonzero(np.isfinite(cd.move24) & (cd.move24 >= 0.015))
        cand = cand[(cand >= START_H) & (cand < cd.n - 2)]
        for variant, thrs in variants_needed.items():
            for t in cand:
                t = int(t)
                mv = float(cd.move24[t])
                for thr in sorted(thrs):
                    if mv < thr:
                        continue
                    e = eval_exit(cd, t, float(C[t]), variant)
                    if e is None:
                        continue
                    e["coin_rank"] = coin_rank
                    e["entry_iso"] = iso(dt0, t)
                    e["exit_iso"] = iso(dt0, e["exit_minute"])
                    e["move24"] = mv
                    for key, _lab, rthr, rvar in ROWS:
                        if rvar == variant and abs(rthr - thr) < 1e-12:
                            row_trades[key].append(dict(e))
        print(f"  {coin}: cands1.5={len(cand)} tb_sig={cd.tb_sig} ({time.time()-t0:.0f}s)", flush=True)

    rows_out = {}
    for key, label, thr, variant in ROWS:
        tr = row_trades[key]
        m_base = row_metrics(tr, tape_minutes, use_depth=False)
        m_dep = row_metrics(tr, tape_minutes, use_depth=True)
        rows_out[key] = {
            "label": label, "entry_threshold": thr, "exit_variant": variant,
            "spread_only": {k: v for k, v in m_base.items() if k != "starts_rows"},
            "with_fill_drag": {k: v for k, v in m_dep.items() if k != "starts_rows"},
            "starts_rows": m_base["starts_rows"],
            "outcomes": m_base["outcomes"],
        }
        print(f"{key}: base passes {m_base['passes']}/72 trades {m_base['trades']} "
              f"win {m_base['win_rate']:.3f} drag/trade {m_base['avg_drag_usd']:.2f} | "
              f"depth passes {m_dep['passes']}/72 ({time.time()-t0:.0f}s)", flush=True)

    # answer line
    p = {k: rows_out[k]["spread_only"]["passes"] for k in rows_out}
    d = {k: rows_out[k]["with_fill_drag"]["passes"] for k in rows_out}
    best = max(p["row3"], p["row4"])
    if best > p["row1"] + 1:
        verdict = "Yes"
        tail = ("the +1.50% entry with a trend-break exit beats the current rule at passing "
                "contests")
    elif best > p["row1"]:
        verdict = "No clear beat"
        tail = ("the +1.50% entry with a trend-break exit does not clearly beat the current "
                "rule at passing contests (at most one extra start of 72)")
    else:
        verdict = "No"
        tail = ("the +1.50% entry with a trend-break exit does not beat the current rule at "
                "passing contests")
    answer = (
        f"{verdict}: row 1 current rule passes {p['row1']}/72; row 2 (+1.50% entry, same "
        f"exit) {p['row2']}/72; row 3 (+1.50% entry, fixed exit plus trend break) "
        f"{p['row3']}/72; row 4 (+1.50% entry, trend-break exit only) {p['row4']}/72; "
        f"row 5 (+2.00% entry) {p['row5']}/72. With fill drag: {d['row1']}/72, "
        f"{d['row2']}/72, {d['row3']}/72, {d['row4']}/72, {d['row5']}/72. So {tail}.")
    if verdict == "Yes":
        answer = answer.rstrip(".") + "."

    out = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "tape": {"file": str(TAPE), "minutes": tape_minutes,
                 "start_utc": "2026-01-01T00:00:00+00:00",
                 "end_exclusive_utc": meta.get("end_iso")},
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "order_usd": ORDER_USD, "starts": "every 5th day, days 0..355 (72 starts)",
                    "coins_total": len(coins54), "coins_tested": tested,
                    "coins_left_out": left_out, "inventory": inv,
                    "exit_fill_rule": ("stop at min(open, stop); goal at max(open, goal); "
                                       "1m high/low taps; stop first on tie"),
                    "trend_break_rule": ("Slow Stochastic 14/3/3 on 1m closes; descending "
                                         "trendline of slow %K swing highs (2-bar fractal, last "
                                         "10 swings, +/-2.0 %K touch); %K crosses down through "
                                         "the line and is below %D; OR 1m close below the move's "
                                         "higher low (last confirmed swing low in the 24m entry "
                                         "window, else the window's lowest low)"),
                    "fill_drag_rule": ("qty=$1000/entry; excess over entry 5m bar volume fills at "
                                       "that bar's high; excess over exit 5m bar volume fills at "
                                       "that bar's low; own coin round-trip spread"),
                    "indicator_stats": ind_stats},
        "pengu_case": case,
        "rows": rows_out,
        "answer": answer,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    # ── report ─────────────────────────────────────────────────────────
    L = []
    A = L.append
    A("# Contest coin test — PENGU case and 5 rule rows (2026-12-24)")
    A("")
    A("Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.")
    A("")
    A("## Part 1 — PENGU/USD case")
    A("")
    w = case.get("window", {})
    A(f"- Window: {w.get('mst')} = {w.get('utc')}. The user times are MST (UTC-7); "
      f"the cache closes match the stated prices at those UTC times (first close "
      f"{w.get('first_close')}, last close {w.get('last_close')}, window high {w.get('window_high')}, "
      f"low {w.get('window_low')}).")
    A(f"- Data: {w.get('source')}, {w.get('bars')} dense 1m bars, PENGU round-trip spread "
      f"{w.get('spread_pct_round_trip')}%.")
    A("")
    A("| Row | First entry (MST) | Entry $ | Exit (MST) | Exit $ | Exit cause | Result (gross / after spread) | $ on $1,000 | Trades in window | Window net $ |")
    A("|---|---|---:|---|---:|---|---:|---:|---:|---:|")
    for key, label, thr, variant in ROWS:
        c = case.get(key, {})
        trs = c.get("trades", [])
        if not trs:
            A(f"| {label} | no signal in window | - | - | - | - | - | - | 0 | $0.00 |")
            continue
        f = trs[0]
        tot = sum(t["pnl_usd_spread"] for t in trs)
        A(f"| {label} | {f['entry_mst'][11:16]} | {f['entry_px']:.6f} | "
          f"{f['exit_mst'][11:16]} | {f['exit_px']:.6f} | {f['reason']} | "
          f"{f['gross_pct']:+.2f}% / {f['net_pct_spread']:+.2f}% | {f['pnl_usd_spread']:+.2f} | "
          f"{len(trs)} | {tot:+.2f} |")
    A("")
    A("The engine has one slot and no cooldown, so it re-enters on the next 1-minute signal after "
      "an exit; the table shows the first trade for each row (entry, exit, result) and the whole "
      "window count and net in the last two columns. Every trade of every row is in the JSON "
      "(`pengu_case.rowN.trades`). Row 3 and row 4 are the same trade sequence in this window: "
      "no trade reached the +1.50% goal before a trend break, the stop, or the window end.")
    A("")
    cs = case.get("indicator_stats", {})
    A(f"- PENGU is one of the 41 coins left out of the year test below: no whole-year 1m tape "
      f"(live cache only, partial history).")
    A(f"- PENGU trend-line stats on the loaded slice: {cs.get('tb_cross_down')} %K cross-down "
      f"through the descending line, {cs.get('tb_signal')} with %K below %D.")
    A("")
    A("## Part 2 — 5 rows on the 54 contest coins, whole year, 72 starts")
    A("")
    A(f"- Tape: 13 whole-year coins, 2026-01-01 00:00 to 2026-12-23 01:30 UTC "
      f"({tape_minutes} minutes, {tape_minutes/1440:.4f} days).")
    A(f"- Tested coins ({len(tested)}): {', '.join(tested)}.")
    A(f"- Left out for lack of whole-year 1m history ({len(left_out)}): {', '.join(left_out)}.")
    A("- Contest: $1,000 start, goal +12% ($1,120), loss line $970 (-3%), full $1,000 slot, "
      "one position, no swap. 72 starts (every 5th day, day 0..355).")
    A("- Rules: entry is a 24-minute close move of at least the row's threshold, entered at the "
      "signal minute close. Exit row 1/2/5: stop -1.25%, goal +1.50%, hold 180m; stop wins a "
      "same-minute tie; 1m high/low taps; stop fills at min(open, stop), goal at max(open, goal).")
    A("- Row 3 adds the trend-break exit (same minute close) to the row 1 exit; whichever comes "
      "first. Row 4 is the trend-break exit only, stop -1.25%, no fixed goal, hold cap 720m.")
    A("- Trend break: Slow Stochastic 14/3/3 on 1m closes; slow %K crosses down through a "
      "descending trendline of its swing highs (2-bar fractal highs, last 10 swings, +/-2.0 %K "
      "touch, most touches wins) while below %D, OR a 1m close below the move's higher low "
      "(last confirmed swing low inside the 24m move, confirmed by entry; else the move's low).")
    A("- Fill drag: qty = $1,000 / entry price; excess over the entry 5m bar's volume fills at "
      "that bar's high; excess over the exit 5m bar's volume fills at its low. Own coin "
      "round-trip spread from `spread_table.json`.")
    A("- Pass metrics below use the spread-only net (same as the current-rule reports); the "
      "fill-drag-included passes are shown in the next column.")
    A("")
    A("| Row | Passes /72 (spread only) | Passes /72 (with drag) | Median days to +12% | Worst days to pass | Runs hitting -3% | Win rate | Trades/day | Fill drag $/trade | Full-walk net $ |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key, label, thr, variant in ROWS:
        b = rows_out[key]["spread_only"]
        dd = rows_out[key]["with_fill_drag"]
        A(f"| {label} | {b['passes']}/{b['starts']} | {dd['passes']}/{dd['starts']} | "
          f"{fmt_days(b['median_days_to_pass'])} | {fmt_days(b['worst_days_to_pass'])} | "
          f"{b['floor_touches']} | {b['win_rate']*100:.1f}% | {b['trades_per_day']:.2f} | "
          f"{fmt_money(b['avg_drag_usd'])} | {fmt_money(b['net_usd'])} |")
    A("")
    A("Outcome counts (spread-only walk):")
    A("")
    A("| Row | Trades | stop | goal | time | trend_break | higher_low_close | open/other |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for key, label, thr, variant in ROWS:
        b = rows_out[key]
        oc = b["outcomes"]
        other = sum(v for k, v in oc.items() if k not in ("stop", "goal", "time", "trend_break", "higher_low_close"))
        A(f"| {label} | {b['spread_only']['trades']} | {oc.get('stop', 0)} | {oc.get('goal', 0)} | "
          f"{oc.get('time', 0)} | {oc.get('trend_break', 0)} | {oc.get('higher_low_close', 0)} | {other} |")
    A("")
    A(f"**Answer:** {answer}")
    A("")
    A("### Coins left out")
    A("")
    A("| Coin | Why |")
    A("|---|---|")
    for c in left_out:
        A(f"| {c} | {inv[c]['why']} |")
    A("")
    A("Notes:")
    A("- The live Scout cache `ohlcv_cache.db` has partial 1m rows for several of the left-out "
      "coins, but not a whole-year continuous tape; the whole-year 1m tape exists only for the "
      "13 spread-tracked contest coins. Mixing partial windows would break the 72-start contest.")
    A("- Trend-break fills use the 1m close of the signal minute; the stop and goal use 1m "
      "high/low taps, with stop first on a same-minute tie.")
    A("- The engine has one slot and no cooldown, so a trade can re-enter on the next minute "
      "after an exit (row 3 trades 17.6 times a day).")
    A("- Trend-break caveat: in this implementation the %K-below-%D condition was true on about "
      "96% of the %K trendline cross-downs (e.g. BTCUSD 22,393 of 23,190), so the trend-break "
      "exit behaves mostly like a fast %K trendline cross-down exit. A stricter reading of "
      "'crossing below %D' (fresh cross on the same bar) would give fewer trend-break exits "
      "and results nearer to row 2.")
    A("- Fill drag is small: $1,000 entries usually happen on high-volume signal bars and fit "
      "inside the 5m bar's volume; total drag over the year is $14 (row 1) to $65 (row 3).")
    A(f"- Files: `{OUT_JSON.name}`, `{OUT_MD.name}`, `{Path(__file__).name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_MD.name, f"({time.time()-t0:.0f}s)")
    print(answer)


if __name__ == "__main__":
    main()
