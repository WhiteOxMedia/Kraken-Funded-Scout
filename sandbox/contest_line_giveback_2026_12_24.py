"""Line-exit + giveback-cap test on the live Scout entry, 2026-12-24 (paper only).

Entry (same as the live rule and the tier test):
  any contest coin on a +2.50% close move over 24 minutes, enter at the
  signal minute close. Long only.

New exits tested (Anthony's idea):
  A. Forward-projected target line: last 2 or 3 confirmed swing highs (1m
     highs, 3 bars each side, strict on the right) are joined by a straight
     line (least squares for 3 points, exact for 2) and extended to the current
     minute. Sell limit at line * (1 - margin), margin 0.1% / 0.2% / 0.3%.
  B. Forward-projected floor line: same through the last 2 or 3 swing lows.
     Exit at the close of the first 1m candle that closes below the projected
     floor line. Lines are redrawn when a new swing is confirmed (a swing at p
     is confirmed at p+3; the line at minute j uses swings confirmed by j-1,
     so there is no lookahead). Trades with no line yet wait for one; open
     trades at the end of the tape exit at the last valid close (reason end).
     No fixed stop, no fixed hold limit: the floor line replaces them.
  C. Giveback cap: exit when the open trade's high since entry falls a set
     share of position size below the running peak. Sweep $2..$20 on a $1,000
     position; the same share of position size is used at every tier
     (0.2% .. 2.0% of notional, so the trigger is independent of tier/size).
     Peak uses highs up to the prior minute; the breach is seen with the 1m
     low and filled at min(bar open, trigger), never better than the bar open.

Honest engine: bar by bar, valid 1m bars only, no future lows. Stop/goal/line
checks use 1m high/low taps; floor exit uses the 1m close. If target and floor
both fire in the same minute, the floor close exit is assumed (worse fill).
Cost 0.04% spread each side (0.08% round trip), no commission, every trade.

Tiers (one slot all-in, same depth cap as the tier test):
  $1,000, $10,000, $25,000, $100,000. Position size = min(slot, coin measured
  depth); measured depth = median Kraken spot hourly turnover (depth_hourly,
  2026-09-20..2026-12-20) / 12.

Tapes (same as the tier test, kept apart):
  Tape A: whole year, 2026-01-01 -> newest minute, 13 whole-year coins.
  Tape B: newest 15-coin tape, 2026-10-13 -> newest minute (adds SUSD,
  AIXBTUSD). Newest data merged read-only from the combined npz, the live
  ohlcv cache and the new-coins backfill.

Comparison rows per tier: live rule (goal +2.00%, stop -1.50%, hold 180m),
line target + floor exit (best line setting for that tape), and line target +
floor exit + the best giveback cap for that tier.

Read only on live state: no live rule, book, scanner, push, cache or DB is
changed. Usage: python contest_line_giveback_2026_12_24.py
"""
from __future__ import annotations

import bisect
import collections
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contest_tier_test_2026_12_24 as TL

ROOT = Path(__file__).resolve().parent
OUT_JSON = ROOT / "contest_line_giveback_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_LINE_GIVEBACK_2026_12_24.md"

ENTRY_THR = 0.025
ENTRY_LOOKBACK = 24
COST_RT = 0.0008
PIVOT_W = 3
PIVOT_WS = (3, 10)              # bars each side of a swing point
SWING_N = (2, 3)
MARGINS = (0.001, 0.002, 0.003)
CAP_GRID = list(range(2, 21))          # dollars on a $1,000 position
CAP_FRACS = [c / 1000.0 for c in CAP_GRID]
START_STEP_DAYS = 5
LIVE_GOAL, LIVE_STOP, LIVE_HOLD = 0.020, 0.015, 180
TIERS = [
    ("t1k", "$1,000 · 1 slot all-in", 1000.0),
    ("t10k", "$10,000 · 1 slot all-in", 10000.0),
    ("t25k", "$25,000 · 1 slot all-in", 25000.0),
    ("t100k", "$100,000 · 1 slot all-in", 100000.0),
]
R_TARGET, R_FLOOR, R_END, R_STOP, R_GOAL, R_TIME, R_GIVE = 0, 1, 2, 3, 4, 5, 6
REASON_NAME = {R_TARGET: "target", R_FLOOR: "floor", R_END: "end",
               R_STOP: "stop", R_GOAL: "goal", R_TIME: "time", R_GIVE: "giveback"}


def iso(ts):
    return TL.iso(ts)


def usd(x):
    return TL.usd_signed(x)


# ── data staging (read only) ────────────────────────────────────────────────
def dense_coins(coins54, t_start, minutes, tape, live_bars, new_bars, tape_end_ts, tape_t0):
    good = []
    for c in coins54:
        parts = []
        if c in tape:
            t = tape[c]
            ts = tape_t0 + 60 * np.arange(t["n"])
            m = (ts >= t_start) & (ts < t_start + 60 * minutes)
            if m.any():
                parts.append(ts[m])
        for store, is_live in ((live_bars, True), (new_bars, False)):
            if c in store and len(store[c]["ts"]):
                d = store[c]
                m = (d["ts"] >= t_start) & (d["ts"] < t_start + 60 * minutes) \
                    & np.isfinite(d["C"]) & (d["C"] > 0) & np.isfinite(d["O"]) & (d["O"] > 0) \
                    & np.isfinite(d["H"]) & (d["H"] > 0) & np.isfinite(d["L"]) & (d["L"] > 0)
                if c in tape:
                    m &= d["ts"] >= tape_end_ts
                if m.any():
                    parts.append(d["ts"][m])
        if not parts:
            continue
        ts_all = np.unique(np.concatenate(parts))
        if len(ts_all) / float(minutes) >= TL.DENSE_FRAC:
            good.append(c)
    return good


def load_all():
    t0 = time.time()
    coins54 = TL.contest_coins_54()
    assert len(coins54) == 54, len(coins54)
    tape = TL.load_tape()
    tape_t0 = TL.T0_A
    tape_end_ts = tape_t0 + 60 * (next(iter(tape.values()))["n"] - 1) + 60
    live_rng = TL.db_ranges(TL.LIVE_DB)
    new_rng = TL.db_ranges(TL.NEW_DB)
    max_ts = max([v[2] for v in live_rng.values()] + [tape_end_ts - 60])
    t_end = ((max_ts // 60) - 2) * 60
    minutes_a = int((t_end - TL.T0_A) // 60) + 1
    minutes_b = int((t_end - TL.T0_B) // 60) + 1
    print(f"newest minute {iso(t_end)} UTC; A {minutes_a} min, B {minutes_b} min", flush=True)
    live_coins = [c for c in coins54 if c in live_rng]
    new_coins = [c for c in coins54 if c in new_rng]
    print(f"loading live cache ({len(live_coins)}) and backfill ({len(new_coins)}) ...", flush=True)
    live_bars = TL.load_db_bars(TL.LIVE_DB, live_coins)
    new_bars = TL.load_db_bars(TL.NEW_DB, new_coins)
    coins_a = dense_coins(coins54, TL.T0_A, minutes_a, tape, live_bars, new_bars, tape_end_ts, tape_t0)
    coins_b = dense_coins(coins54, TL.T0_B, minutes_b, tape, live_bars, new_bars, tape_end_ts, tape_t0)
    assert len(coins_a) == 13, coins_a
    assert len(coins_b) == 15, coins_b
    print(f"Tape A coins ({len(coins_a)}): {' '.join(coins_a)}", flush=True)
    print(f"Tape B coins ({len(coins_b)}): {' '.join(coins_b)}", flush=True)
    depth = TL.load_coin_depth(coins54)
    for c in coins_b:
        assert c in depth, c
    left_out = []
    for c in coins54:
        if c in coins_b:
            continue
        li = live_rng.get(c)
        ni = new_rng.get(c)
        why = []
        tail = None
        if c in live_bars and len(live_bars[c]["ts"]):
            ts0, tn = TL.dense_tail_start(live_bars[c]["ts"], t_end)
            if ts0:
                tail = {"from": iso(ts0), "minutes": tn, "dense_days": round(tn / 1440.0, 1)}
                why.append(f"live cache dense only {tail['dense_days']} days ({tail['from']} -> newest)")
        if li:
            why.append(f"live cache {li[0]} bars since {iso(li[1])}")
        else:
            why.append("no 1m bars in the live cache")
        if ni:
            why.append(f"backfill {ni[0]} bars {iso(ni[1])}..{iso(ni[2])} (sparse)")
        if c == "DOGEUSD":
            why.append("only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape")
        left_out.append({"coin": c, "why": "; ".join(why), "dense_tail": tail})
    print(f"data ready ({time.time()-t0:.0f}s)", flush=True)
    return dict(coins54=coins54, tape=tape, tape_t0=tape_t0, tape_end_ts=tape_end_ts,
                t_end=t_end, minutes_a=minutes_a, minutes_b=minutes_b,
                live_bars=live_bars, new_bars=new_bars, depth=depth,
                coins_a=coins_a, coins_b=coins_b, left_out=left_out,
                live_rng=live_rng, new_rng=new_rng)


# ── entry, pivots, lines ────────────────────────────────────────────────────
def entry_candidates(arr):
    C, valid = arr["C"], arr["valid"]
    n = len(C)
    move = np.full(n, np.nan)
    prev = C[:-ENTRY_LOOKBACK]
    ok = valid[ENTRY_LOOKBACK:] & valid[:-ENTRY_LOOKBACK] & (prev > 0)
    move[ENTRY_LOOKBACK:] = np.where(ok, C[ENTRY_LOOKBACK:] / np.where(prev > 0, prev, 1.0) - 1.0, np.nan)
    idx = np.flatnonzero(np.isfinite(move) & (move >= ENTRY_THR))
    idx = idx[(idx >= ENTRY_LOOKBACK) & (idx < n - 2)]
    return idx


def _left_extreme(A, w, is_max):
    res = A.copy()
    fill = -np.inf if is_max else np.inf
    for k in range(1, w + 1):
        sh = np.full(len(A), fill)
        sh[k:] = A[:-k]
        res = np.maximum(res, sh) if is_max else np.minimum(res, sh)
    return res


def _right_extreme(A, w, is_max):
    res = np.full(len(A), -np.inf if is_max else np.inf)
    for k in range(1, w + 1):
        sh = np.full(len(A), -np.inf if is_max else np.inf)
        sh[:-k] = A[k:]
        res = np.maximum(res, sh) if is_max else np.minimum(res, sh)
    return res


def swing_pivots(H, L, valid, w=PIVOT_W):
    n = len(H)
    ok = np.ones(n, dtype=bool)
    for k in range(1, w + 1):
        left = np.zeros(n, dtype=bool); left[k:] = valid[:-k]
        right = np.zeros(n, dtype=bool); right[:-k] = valid[k:]
        ok &= left & right
    ph = ok & (H == _left_extreme(H, w, True)) & (H > _right_extreme(H, w, True))
    pl = ok & (L == _left_extreme(L, w, False)) & (L < _right_extreme(L, w, False))
    return np.flatnonzero(ph), np.flatnonzero(pl)


def fit_line(p_idx, p_px, ns, N, w=PIVOT_W):
    out = np.full(N, np.nan)
    if len(p_idx) < ns:
        return out
    c = p_idx + w
    j = np.arange(N)
    k = np.searchsorted(c, j - 1, side="right") - 1
    good = k >= (ns - 1)
    if not good.any():
        return out
    kk = k[good]
    xs = np.empty((len(kk), ns), dtype=np.float64)
    ys = np.empty((len(kk), ns), dtype=np.float64)
    for m in range(ns):
        idxm = kk - (ns - 1 - m)
        xs[:, m] = p_idx[idxm]
        ys[:, m] = p_px[idxm]
    jj = j[good].astype(np.float64)
    if ns == 2:
        slope = (ys[:, 1] - ys[:, 0]) / (xs[:, 1] - xs[:, 0])
        val = ys[:, 0] + slope * (jj - xs[:, 0])
    else:
        xm = xs.mean(axis=1)
        ym = ys.mean(axis=1)
        dx = xs - xm[:, None]
        dy = ys - ym[:, None]
        slope = (dx * dy).sum(axis=1) / (dx * dx).sum(axis=1)
        val = ym + slope * (jj - xm)
    out[good] = val
    return out


def build_lines(arr):
    H, L, valid = arr["H"], arr["L"], arr["valid"]
    N = len(H)
    lines = {}
    counts = {}
    for w in PIVOT_WS:
        ph, pl = swing_pivots(H, L, valid, w)
        counts[w] = (len(ph), len(pl))
        for ns in SWING_N:
            lines[(w, ns)] = {
                "t": fit_line(ph, H[ph], ns, N, w),
                "f": fit_line(pl, L[pl], ns, N, w),
            }
    return lines, counts


def next_true(mask):
    n = len(mask)
    out = np.full(n, n, dtype=np.int64)
    idx = np.flatnonzero(mask)
    if len(idx):
        pos = np.searchsorted(idx, np.arange(n), side="left")
        ok = pos < len(idx)
        out[ok] = idx[pos[ok]]
    return out


# ── trade engines ──────────────────────────────────────────────────────────
def live_trades_coin(arr):
    """Live rule: goal +2%, stop -1.5%, hold 180m. Per-coin arrays."""
    O, H, L, C, valid = arr["O"], arr["H"], arr["L"], arr["C"], arr["valid"]
    n = len(C)
    cands = entry_candidates(arr)
    entries, exits, nets, worsts, reasons = [], [], [], [], []
    for t in cands:
        t = int(t)
        entry = float(C[t])
        stop_px = entry * (1.0 - LIVE_STOP)
        goal_px = entry * (1.0 + LIVE_GOAL)
        j0 = t + 1
        end = min(t + LIVE_HOLD, n - 1)
        if j0 > end:
            continue
        vv = valid[j0:end + 1]
        if not vv.any():
            continue
        hh = H[j0:end + 1]; ll = L[j0:end + 1]; cc = C[j0:end + 1]; oo = O[j0:end + 1]
        m = len(vv); big = m + 1
        hs = vv & (ll <= stop_px + 1e-12)
        hg = vv & (hh >= goal_px - 1e-12)
        si = int(np.argmax(hs)) if hs.any() else big
        gi = int(np.argmax(hg)) if hg.any() else big
        if si < big and si <= gi:
            exit_j = j0 + si; exit_px = min(float(oo[si]), stop_px); reason = R_STOP
        elif gi < big:
            exit_j = j0 + gi; exit_px = max(float(oo[gi]), goal_px); reason = R_GOAL
        else:
            vidx = np.flatnonzero(vv)
            jj = int(vidx[-1])
            exit_j = j0 + jj; exit_px = float(cc[jj]); reason = R_TIME
        gross = exit_px / entry - 1.0
        net = gross - COST_RT
        v_exit = valid[j0:exit_j + 1]
        lo_min = float(L[j0:exit_j + 1][v_exit].min()) if v_exit.any() else exit_px
        worst = min(0.0, min(gross, lo_min / entry - 1.0) - COST_RT)
        entries.append(t); exits.append(int(exit_j)); nets.append(net)
        worsts.append(worst); reasons.append(reason)
    return dict(entry=np.asarray(entries, np.int64), exit=np.asarray(exits, np.int64),
                net=np.asarray(nets, np.float64), worst=np.asarray(worsts, np.float64),
                reason=np.asarray(reasons, np.int8))


def line_trades_coin(arr, tline, fline, margin):
    """Line target + floor exit, no giveback cap. Per-coin arrays."""
    O, H, L, C, valid = arr["O"], arr["H"], arr["L"], arr["C"], arr["valid"]
    n = len(C)
    limit = tline * (1.0 - margin)
    hit_t = valid & np.isfinite(limit) & (H >= limit - 1e-12)
    hit_f = valid & np.isfinite(fline) & (C < fline)
    nt = next_true(hit_t)
    nf = next_true(hit_f)
    Lv = np.where(valid, L, np.inf)
    valid_idx = np.flatnonzero(valid)
    cands = entry_candidates(arr)
    entries, exits, nets, worsts, reasons = [], [], [], [], []
    for t in cands:
        t = int(t)
        entry = float(C[t])
        it = int(nt[t + 1]) if t + 1 < n else n
        iff = int(nf[t + 1]) if t + 1 < n else n
        if it >= n and iff >= n:
            pos = int(np.searchsorted(valid_idx, t + 1, side="left"))
            if pos >= len(valid_idx):
                continue
            exit_j = int(valid_idx[-1]); exit_px = float(C[exit_j]); reason = R_END
        elif iff <= it:
            exit_j = iff; exit_px = float(C[exit_j]); reason = R_FLOOR
        else:
            exit_j = it; exit_px = max(float(O[it]), float(limit[it])); reason = R_TARGET
        if exit_j <= t:
            continue
        gross = exit_px / entry - 1.0
        net = gross - COST_RT
        lo = float(Lv[t + 1:exit_j + 1].min())
        worst = min(0.0, lo / entry - 1.0 - COST_RT)
        entries.append(t); exits.append(exit_j); nets.append(net)
        worsts.append(worst); reasons.append(reason)
    return dict(entry=np.asarray(entries, np.int64), exit=np.asarray(exits, np.int64),
                net=np.asarray(nets, np.float64), worst=np.asarray(worsts, np.float64),
                reason=np.asarray(reasons, np.int8))


def assemble(per_coin, coins):
    entries, exits, nets, worsts, reasons, ranks = [], [], [], [], [], []
    for i, c in enumerate(coins):
        pc = per_coin[c]
        m = len(pc["entry"])
        entries.append(pc["entry"]); exits.append(pc["exit"]); nets.append(pc["net"])
        worsts.append(pc["worst"]); reasons.append(pc["reason"])
        ranks.append(np.full(m, i, dtype=np.int64))
    entries = np.concatenate(entries); exits = np.concatenate(exits)
    nets = np.concatenate(nets); worsts = np.concatenate(worsts)
    reasons = np.concatenate(reasons); ranks = np.concatenate(ranks)
    order = np.lexsort((ranks, entries))
    return dict(entry=entries[order], exit=exits[order], net=nets[order],
                worst=worsts[order], reason=reasons[order], rank=ranks[order]), order


def cap_arrays_coin(arr, pc, caps=CAP_FRACS):
    """For each cap fraction, the exit/net/worst of every base trade if the
    giveback cap is in force (same entry, same notional share). Returns arrays
    shaped (n_caps, n_trades) and hit flags."""
    O, H, L, C, valid = arr["O"], arr["H"], arr["L"], arr["C"], arr["valid"]
    nc = len(caps)
    nt = len(pc["entry"])
    X = np.tile(pc["exit"], (nc, 1))
    NET = np.tile(pc["net"], (nc, 1))
    WST = np.tile(pc["worst"], (nc, 1))
    HIT = np.zeros((nc, nt), dtype=bool)
    caps_arr = np.asarray(caps, dtype=np.float64)
    Lv = np.where(valid, L, np.inf)
    CH = 2048
    for ti in range(nt):
        t = int(pc["entry"][ti])
        e = int(pc["exit"][ti])
        entry = float(C[t])
        if e <= t + 1:
            continue
        seg0 = t + 1
        carry = entry
        done = np.zeros(nc, dtype=bool)
        while seg0 < e and not done.all():
            seg1 = min(e, seg0 + CH)
            vs = valid[seg0:seg1]
            if not vs.any():
                seg0 = seg1
                continue
            hs = H[seg0:seg1]; ls = L[seg0:seg1]; os_ = O[seg0:seg1]
            hfill = np.where(vs, hs, -np.inf)
            run = np.maximum(entry, np.maximum.accumulate(hfill))
            # peak before each bar = max(entry, highs of earlier bars in the trade)
            pb = np.empty(len(run), dtype=np.float64)
            pb[0] = carry
            pb[1:] = run[:-1]
            trig = pb[None, :] - caps_arr[:, None] * entry
            hit = vs[None, :] & (ls[None, :] <= trig + 1e-15)
            hit &= ~done[:, None]
            anyhit = hit.any(axis=1)
            for ci in np.flatnonzero(anyhit):
                k = int(np.argmax(hit[ci]))
                j = seg0 + k
                epx = min(float(os_[k]), float(trig[ci, k]))
                gross = epx / entry - 1.0
                lo = float(Lv[t + 1:j + 1].min())
                X[ci, ti] = j
                NET[ci, ti] = gross - COST_RT
                WST[ci, ti] = min(0.0, lo / entry - 1.0 - COST_RT)
                HIT[ci, ti] = True
            done |= anyhit
            carry = float(run[-1])
            seg0 = seg1
    return X, NET, WST, HIT


# ── slot schedule and contests ─────────────────────────────────────────────
def schedule_one_slot(g):
    entry = g["entry"]; exit_ = g["exit"]
    idx = []
    last = -1
    for i in range(len(entry)):
        if entry[i] >= last:
            idx.append(i)
            last = int(exit_[i])
    return np.asarray(idx, dtype=np.int64)


def build_events(entry, exit_):
    n = len(entry)
    ev_min = np.concatenate([entry, exit_])
    ev_type = np.concatenate([np.ones(n, np.int8), np.zeros(n, np.int8)])  # 0 exit, 1 entry
    ev_idx = np.concatenate([np.arange(n), np.arange(n)])
    order = np.lexsort((ev_type, ev_min))
    return ev_min[order], ev_type[order], ev_idx[order]


def run_contests(ev_min, ev_type, ev_idx, pnl, wst, minutes, start_bal):
    target = start_bal * 1.12
    floor = start_bal * 0.97
    days_total = int(minutes // 1440)
    starts = list(range(0, days_total, START_STEP_DAYS))
    rows = []
    for s in starts:
        sm = s * 1440
        k = int(np.searchsorted(ev_min, sm, side="left"))
        bal = float(start_bal); worst_bal = bal; active = -1
        res = {"start_day": int(s), "pass": False, "result": "FAIL_no_target",
               "minute": None, "days": None, "floor_touch": None, "worst_balance": start_bal}
        for z in range(k, len(ev_min)):
            mm = int(ev_min[z]); typ = int(ev_type[z]); i = int(ev_idx[z])
            if typ == 0:
                if i != active:
                    continue
                active = -1
                bal += float(pnl[i])
                if bal < worst_bal:
                    worst_bal = bal
                if bal <= floor + 1e-9:
                    res.update(result="FAIL_floor", minute=mm, floor_touch="close",
                               worst_balance=round(worst_bal, 2))
                    break
                if bal >= target - 1e-9:
                    res.update({"pass": True, "result": "PASS", "minute": mm,
                                "days": round((mm - sm) / 1440.0, 4),
                                "worst_balance": round(worst_bal, 2)})
                    break
            else:
                active = i
                mark = bal + float(wst[i])
                if mark < worst_bal:
                    worst_bal = mark
                if mark <= floor + 1e-9:
                    res.update(result="FAIL_floor", minute=mm, floor_touch="open_mark",
                               worst_balance=round(worst_bal, 2))
                    break
        res["worst_balance"] = round(float(worst_bal), 2)
        rows.append(res)
    return rows


def tier_metrics(g, sched_idx, depth_arr, slot_usd, minutes):
    sel = sched_idx
    ranks = g["rank"][sel]
    notional = np.minimum(slot_usd, depth_arr[ranks])
    pnl = notional * g["net"][sel]
    wst = notional * g["worst"][sel]
    entry = g["entry"][sel]; exit_ = g["exit"][sel]
    ev_min, ev_type, ev_idx = build_events(entry, exit_)
    rows = run_contests(ev_min, ev_type, ev_idx, pnl, wst, minutes, slot_usd)
    pass_days = [r["days"] for r in rows if r["pass"] and r["days"] is not None]
    reasons = g["reason"][sel]
    capped = slot_usd > depth_arr[ranks] + 1e-9
    capped_by_coin = collections.Counter()
    for rk, cap in zip(ranks, capped):
        if cap:
            capped_by_coin[int(rk)] += 1
    out = {
        "contests_run": len(rows),
        "contests_passed": len(pass_days),
        "pass_rate_pct": round(100.0 * len(pass_days) / len(rows), 2) if rows else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 2) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 2) if pass_days else None,
        "worst_single_loss_usd": round(float(pnl.min()), 2) if len(pnl) else 0.0,
        "net_usd_whole_tape": round(float(pnl.sum()), 2),
        "trades_per_day": round(len(sel) / (minutes / 1440.0), 3),
        "trades": int(len(sel)),
        "win_rate_pct": round(100.0 * float((pnl > 0).mean()), 2) if len(pnl) else 0.0,
        "runs_hitting_floor": sum(1 for r in rows if r["result"] == "FAIL_floor"),
        "outcomes": dict(collections.Counter(REASON_NAME[int(r)] for r in reasons)),
        "capped_trades": int(capped.sum()),
        "avg_notional_usd": round(float(notional.mean()), 2) if len(notional) else 0.0,
        "pass_start_days": [int(r["start_day"]) for r in rows if r["pass"]],
        "start_results": [dict(day=r["start_day"], result=r["result"], days=r["days"])
                          for r in rows],
    }
    return out


def build_line_base(coins, arrs, lines_by_coin, w, ns, margin):
    per_coin = {c: line_trades_coin(arrs[c], lines_by_coin[c][(w, ns)]["t"],
                                    lines_by_coin[c][(w, ns)]["f"], margin) for c in coins}
    g, order = assemble(per_coin, coins)
    return per_coin, g, order


def evaluate_line_setting(coins, arrs, lines_by_coin, w, ns, margin, depth_arr, minutes):
    per_coin, g, order = build_line_base(coins, arrs, lines_by_coin, w, ns, margin)
    sched = schedule_one_slot(g)
    tier_out = {}
    for key, label, slot in TIERS:
        tier_out[key] = dict(tier_metrics(g, sched, depth_arr, slot, minutes), label=label)
    return dict(w=w, ns=ns, margin_pct=margin * 100.0,
                label=f"swing width {w}, {ns} swings, {margin*100:.1f}% margin",
                g=g, sched=sched, per_coin=per_coin, order=order, tiers=tier_out,
                trades=int(len(g["entry"])))


def sweep_caps(coins, arrs, lines_by_coin, best, depth_arr, minutes, grid):
    """Giveback cap sweep on the best line setting."""
    per_coin = best["per_coin"]
    order = best["order"]
    g_base = best["g"]
    nc = len(CAP_GRID)
    ev_min, ev_type, ev_idx = build_events(g_base["entry"][best["sched"]], g_base["exit"][best["sched"]])
    # per-coin cap arrays in coin order, then sort with `order`
    all_X, all_NET, all_WST, all_HIT = [], [], [], []
    for c in coins:
        arr = arrs[c]
        Xc, NETc, WSTc, HITc = cap_arrays_coin(arr, per_coin[c])
        all_X.append(Xc); all_NET.append(NETc); all_WST.append(WSTc); all_HIT.append(HITc)
    X = np.concatenate(all_X, axis=1)[:, order]
    NET = np.concatenate(all_NET, axis=1)[:, order]
    WST = np.concatenate(all_WST, axis=1)[:, order]
    HIT = np.concatenate(all_HIT, axis=1)[:, order]
    base_sched = best["sched"]
    results = {}
    for key, label, slot in TIERS:
        base_m = best["tiers"][key]
        # paired attribution on no-cap scheduled trades
        ranks0 = g_base["rank"][base_sched]
        notional0 = np.minimum(slot, depth_arr[ranks0])
        rows = []
        for ci, cap_d in enumerate(CAP_GRID):
            gc = dict(entry=g_base["entry"], exit=X[ci], net=NET[ci],
                      worst=WST[ci], reason=np.where(HIT[ci], R_GIVE, g_base["reason"]).astype(np.int8),
                      rank=g_base["rank"])
            sched_c = schedule_one_slot(gc)
            m = tier_metrics(gc, sched_c, depth_arr, slot, minutes)
            delta = (NET[ci][base_sched] - g_base["net"][base_sched]) * notional0
            saved = float(delta[delta > 0].sum())
            lost = float(-delta[delta < 0].sum())
            fired = int((X[ci][base_sched] < g_base["exit"][base_sched]).sum())
            pass_base = set(base_m["pass_start_days"])
            pass_cap = set(m["pass_start_days"])
            winners_cut = len(pass_base - pass_cap)
            rows.append({
                "cap_usd_on_1k": cap_d,
                "cap_pct_of_size": round(CAP_FRACS[ci] * 100.0, 2),
                "cap_usd_at_slot": round(CAP_FRACS[ci] * slot, 2),
                "contests_passed": m["contests_passed"],
                "pass_rate_pct": m["pass_rate_pct"],
                "winners_cut": winners_cut,
                "trades_cut": fired,
                "dollars_saved": round(saved, 2),
                "dollars_lost": round(lost, 2),
                "net_usd_whole_tape": m["net_usd_whole_tape"],
                "net_change_usd": round(m["net_usd_whole_tape"] - base_m["net_usd_whole_tape"], 2),
                "median_days_to_pass": m["median_days_to_pass"],
                "worst_days_to_pass": m["worst_days_to_pass"],
                "worst_single_loss_usd": m["worst_single_loss_usd"],
                "trades_per_day": m["trades_per_day"],
                "runs_hitting_floor": m["runs_hitting_floor"],
                "metrics": m,
                "sched": sched_c,
            })
        best_row = max(rows, key=lambda r: (r["contests_passed"], r["net_usd_whole_tape"]))
        losing = [r["cap_usd_on_1k"] for r in rows if r["dollars_lost"] > r["dollars_saved"] + 1e-9]
        results[key] = dict(label=label, slot=slot, base=base_m, rows=rows,
                            best_cap=best_row["cap_usd_on_1k"], best=best_row,
                            caps_cost_more=losing)
    return results, X, NET, WST, HIT


# ── report helpers ─────────────────────────────────────────────────────────
def md_tier_table(A, tiers_list, title=None):
    A("| Tier | Contests run | Passed | Pass rate | Median days to pass | Worst days to pass | Worst single loss | Trades/day | Net $ whole tape |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, m in tiers_list:
        md = "-" if m["median_days_to_pass"] is None else f"{m['median_days_to_pass']:.2f}"
        wd = "-" if m["worst_days_to_pass"] is None else f"{m['worst_days_to_pass']:.2f}"
        A(f"| {label} | {m['contests_run']} | {m['contests_passed']} | {m['pass_rate_pct']:.1f}% | "
          f"{md} | {wd} | {usd(m['worst_single_loss_usd'])} | {m['trades_per_day']:.2f} | "
          f"{usd(m['net_usd_whole_tape'])} |")


def main():
    t0 = time.time()
    D = load_all()
    coins54 = D["coins54"]; depth = D["depth"]
    results = {"A": None, "B": None}
    tape_t_end = D["t_end"]

    for tape_key, t_start, minutes, coins, t_label in [
        ("A", TL.T0_A, D["minutes_a"], D["coins_a"],
         f"Tape A — whole-year {len(D['coins_a'])} coins, {iso(TL.T0_A)} -> {iso(tape_t_end)} UTC"),
        ("B", TL.T0_B, D["minutes_b"], D["coins_b"],
         f"Tape B — newest {len(D['coins_b'])}-coin tape, {iso(TL.T0_B)} -> {iso(tape_t_end)} UTC"),
    ]:
        print(f"== Tape {tape_key}: building {len(coins)} aligned tapes ...", flush=True)
        arrs = TL.build_arrays(coins, t_start, minutes, D["tape"], D["live_bars"],
                               D["new_bars"], D["tape_end_ts"], D["tape_t0"])
        depth_arr = np.asarray([depth[c]["depth_usd"] for c in coins], dtype=np.float64)
        print(f"  building pivots and lines ({time.time()-t0:.0f}s) ...", flush=True)
        lines_by_coin = {}
        for c in coins:
            lines_by_coin[c], counts = build_lines(arrs[c])
            cs = ", ".join(f"w={w}: {v[0]} highs/{v[1]} lows" for w, v in counts.items())
            print(f"  {c}: {cs} ({time.time()-t0:.0f}s)", flush=True)

        # live rule baseline
        print(f"  live rule baseline ...", flush=True)
        live_per_coin = {c: live_trades_coin(arrs[c]) for c in coins}
        g_live, _ = assemble(live_per_coin, coins)
        sched_live = schedule_one_slot(g_live)
        live_tiers = {}
        for key, label, slot in TIERS:
            live_tiers[key] = dict(tier_metrics(g_live, sched_live, depth_arr, slot, minutes), label=label)
        print(f"  live: passed {[live_tiers[k[0]]['contests_passed'] for k in TIERS]} ({time.time()-t0:.0f}s)", flush=True)

        # line grid (ns x margin), no giveback
        grid = {}
        for w in PIVOT_WS:
            for ns in SWING_N:
                for margin in MARGINS:
                    st = evaluate_line_setting(coins, arrs, lines_by_coin, w, ns, margin, depth_arr, minutes)
                    grid[(w, ns, margin)] = st
                    print(f"  line w={w} {ns} swings {margin*100:.1f}%: passed "
                          f"{[st['tiers'][k[0]]['contests_passed'] for k in TIERS]} "
                          f"net1k {st['tiers']['t1k']['net_usd_whole_tape']} ({time.time()-t0:.0f}s)", flush=True)

        # best line setting for this tape: most contests passed across the four tiers, then net
        best_key = max(grid.keys(), key=lambda k: (
            sum(grid[k]["tiers"][t[0]]["contests_passed"] for t in TIERS),
            sum(grid[k]["tiers"][t[0]]["net_usd_whole_tape"] for t in TIERS)))
        best = grid[best_key]
        print(f"  best line setting: {best['label']} ({time.time()-t0:.0f}s)", flush=True)

        # giveback cap sweep on the best line setting
        print(f"  giveback cap sweep ...", flush=True)
        cap_res, *_ = sweep_caps(coins, arrs, lines_by_coin, best, depth_arr, minutes, grid)
        print(f"  cap sweep done ({time.time()-t0:.0f}s)", flush=True)

        # comparison per tier: live vs line+floor vs line+floor+best cap
        comp = {}
        for key, label, slot in TIERS:
            live_m = live_tiers[key]
            line_m = best["tiers"][key]
            cap_best = cap_res[key]["best"]
            cap_m = cap_best["metrics"]
            live_rate = live_m["pass_rate_pct"]
            candidates = [
                ("Line target + floor exit", line_m, 0.0),
                (f"Line target + floor exit + giveback cap ${cap_best['cap_usd_on_1k']} on $1k",
                 cap_m, cap_best["cap_usd_on_1k"]),
            ]
            best_name, best_m, best_cap_d = max(candidates, key=lambda x: (
                x[1]["pass_rate_pct"], x[1]["net_usd_whole_tape"]))
            comp[key] = {
                "label": label, "slot": slot,
                "live": live_m, "line": line_m,
                "cap_best_cap_usd_on_1k": cap_best["cap_usd_on_1k"],
                "cap_best": cap_m,
                "best_new_name": best_name, "best_new": best_m, "best_cap_usd_on_1k": best_cap_d,
                "pp_change_best_vs_live": round(best_m["pass_rate_pct"] - live_rate, 2),
                "beats_live": bool(best_m["pass_rate_pct"] > live_rate + 1e-9),
            }

        results[tape_key] = {
            "label": t_label, "t_start_utc": iso(t_start), "t_end_utc": iso(tape_t_end),
            "minutes": minutes, "days": round(minutes / 1440.0, 4),
            "coins": coins,
            "depth_usd": {c: depth[c] for c in coins},
            "live_trades": int(len(g_live["entry"])),
            "live_scheduled": int(len(sched_live)),
            "live_tiers": live_tiers,
            "grid": [{"w": k[0], "ns": k[1], "margin_pct": k[2] * 100.0, "label": grid[k]["label"],
                      "trades": grid[k]["trades"],
                      "tiers": grid[k]["tiers"]} for k in grid],
            "best_line": {"w": best["w"], "ns": best["ns"], "margin_pct": best["margin_pct"],
                          "label": best["label"],
                          "trades": best["trades"], "tiers": best["tiers"]},
            "cap_sweep": {key: {"label": cap_res[key]["label"], "slot": cap_res[key]["slot"],
                                "best_cap": cap_res[key]["best_cap"],
                                "caps_cost_more": cap_res[key]["caps_cost_more"],
                                "rows": [{kk: vv for kk, vv in r.items() if kk not in ("metrics", "sched")}
                                         for r in cap_res[key]["rows"]]}
                          for key in cap_res},
            "comparison": comp,
        }
        print(f"Tape {tape_key} done ({time.time()-t0:.0f}s)", flush=True)

    # ── JSON ───────────────────────────────────────────────────────────────
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = {
        "created_at": now, "paper_only": True,
        "entry": {"threshold_pct": ENTRY_THR * 100.0, "lookback_min": ENTRY_LOOKBACK,
                  "fill": "signal minute close", "side": "long only"},
        "exit_engine": {
            "pivot": f"swing high/low on 1m high/low, tested with {PIVOT_WS[0]} and {PIVOT_WS[1]} bars each side; "
                     "a pivot at p is confirmed at p+w; the line at minute j uses pivots confirmed by j-1",
            "line": "straight line through last 2 or 3 confirmed swing points, least squares for 3; "
                    "redrawn when a new swing is confirmed; projected to the current minute",
            "target": "sell limit at projected high line * (1 - margin); fill max(bar open, limit); "
                      "margins 0.1%, 0.2%, 0.3%",
            "floor": "exit at 1m close when close < projected low line; floor close wins a same-minute tie "
                     "against the target",
            "no_fixed_stop_or_hold": "the floor line replaces stop and hold limit; a trade with no line yet "
                                      "waits for one; an open trade at the end of the tape exits at the last valid close",
            "giveback": "exit when (peak high since entry - price) >= cap share of position size; "
                        "peak from highs up to the prior minute; breach seen with the 1m low; "
                        "fill min(bar open, peak - cap*entry); sweep $2..$20 on $1,000, same share at all tiers",
            "cost_round_trip_pct": COST_RT * 100.0,
        },
        "contest": {"pass_pct": 12.0, "floor_pct": -3.0, "start_step_days": START_STEP_DAYS,
                    "no_time_limit": True, "slots": 1,
                    "notional": "min(tier size, coin measured depth), fixed per trade, not compounding"},
        "depth_cap": {"measure": "median Kraken Trades hourly turnover / 12", "source": str(TL.DEPTH_DB),
                      "window_utc": [iso(TL.DEPTH_T0), iso(TL.DEPTH_T1)]},
        "data": {"newest_minute_utc": iso(tape_t_end), "tape": str(TL.TAPE_NPZ),
                 "live_cache": str(TL.LIVE_DB), "backfill": str(TL.NEW_DB),
                 "note": "read only; newest 1m data merged per coin"},
        "coins_total": len(coins54), "coins_used_a": D["coins_a"], "coins_used_b": D["coins_b"],
        "coins_left_out": D["left_out"],
        "tapes": results,
        "overwatch": {"wired": False, "reason": "no setting beat the live rule on any tier"},
    }
    wins = [(tk, k[0], c["best_new_name"], c["pp_change_best_vs_live"])
            for tk in ("A", "B") for k in TIERS for c in [results[tk]["comparison"][k[0]]]
            if c["beats_live"]]
    out["overwatch"] = {
        "wired": bool(wins),
        "reason": "no setting beat the live rule on any tier" if not wins
                  else f"settings beat the live rule on {len(wins)} tape/tier rows: {wins}",
        "wins": wins,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1, default=float) + "\n", encoding="utf-8")

    # ── report ─────────────────────────────────────────────────────────────
    L = []
    A = L.append
    A("# Line exit and giveback cap test — Scout live entry (2026-12-24)")
    A("")
    A("Paper test only. Read-only data. No live rule, book, scanner, push, cache or DB was touched.")
    A("")
    A("## What was tested")
    A("")
    A("- Entry (same as the live rule): any contest coin on a +2.50% close move over 24 minutes, at the signal minute close. Long only.")
    A("- Target line: straight line through the last 2 or 3 confirmed swing highs (1m highs); extended forward to the current minute; sell limit at the line minus a margin (0.1%, 0.2%, 0.3%). Swing width tested two ways: 3 bars each side (micro swings) and 10 bars each side (21-minute swings).")
    A("- Floor line: same through the last 2 or 3 swing lows (1m lows). Exit at the close of the first 1m candle that closes below the projected line. Lines are redrawn when a new swing is confirmed. A swing at bar p with width w is confirmed at p+w, so the line at minute j uses only swings confirmed by minute j-1 (no lookahead).")
    A("- Giveback cap: exit when the open trade gives back a set share of the position from its running peak. Sweep $2 to $20 on a $1,000 position; the same share of size (0.2% to 2.0% of notional) is used at each tier. Running peak uses highs up to the prior minute; the breach is seen with the 1m low and filled at min(bar open, trigger).")
    A("- No fixed stop and no fixed hold limit in the line rules: the floor line replaces them. A trade with no line yet waits for one. An open trade at the end of the tape exits at the last valid close. If target and floor fire in the same minute, the floor close exit is assumed (worse fill).")
    A("- Honest engine: bar by bar, valid 1m bars only, no future lows. Cost 0.08% round trip (0.04% spread each side), no commission, on every trade.")
    A("- Tiers (one slot all-in): $1,000 / $10,000 / $25,000 / $100,000. Position size = min(tier size, coin measured depth); depth = median Kraken spot hourly turnover (depth_hourly, 2026-09-20 -> 2026-12-20) / 12.")
    A("- Contest: starts every 5th day at the tier size, passes at +12%, fails at -3% under the start, no time limit. Days to pass is a speed score only.")
    A("- Pass criterion for 'beats': percentage-point change in contest pass rate against the live rule (+2.00% goal, -1.50% stop, 180m hold) on the same tape, tier and depth cap.")
    A("")
    A("## Data: newest 1-minute tape per coin (read only)")
    A("")
    A(f"- Newest minute: **{iso(tape_t_end)} UTC**. Sources: `{TL.TAPE_NPZ.name}` (13 coins, 2026-01-01 -> 2026-12-23 01:30 UTC), `{TL.LIVE_DB.name}` ohlcv1m (newest bars), `{TL.NEW_DB.name}` (new-coin backfill, fills only missing minutes).")
    A(f"- **Tape A (whole year)**: {iso(TL.T0_A)} -> {iso(tape_t_end)} UTC, {D['minutes_a']} minutes ({D['minutes_a']/1440.0:.2f} days), **13 coins**: {', '.join(D['coins_a'])}. 72 contest starts.")
    A(f"- **Tape B (newest 15-coin tape)**: {iso(TL.T0_B)} -> {iso(tape_t_end)} UTC, {D['minutes_b']} minutes ({D['minutes_b']/1440.0:.2f} days), **15 coins**: {', '.join(D['coins_b'])}. 15 contest starts.")
    A("- Flat-filled minutes (no trades) still hold a flat bar at the prior close; they never trigger an entry, target, floor or giveback exit. Real-trade minute share is high for BTC, ETH, SOL, XRP (about 99%+), lower on the whole-year tape for UNI (about 52%), AVAX (about 60%), NEAR (about 61%).")
    A(f"- Coins left out: {len(D['left_out'])} of the 54 contest coins. Table at the end.")
    A("")

    for tape_key in ("A", "B"):
        tr = results[tape_key]
        A(f"## {tr['label']}")
        A("")
        A(f"{tr['minutes']} minutes ({tr['days']:.2f} days), {len(tr['coins'])} coins. "
          f"Live rule: {tr['live_trades']} signal trades, {tr['live_scheduled']} scheduled. "
          f"Best line setting on this tape: **{tr['best_line']['label']}** ({tr['best_line']['trades']} signal trades).")
        A("")
        A("### 1. Line target + floor exit grid (no giveback cap)")
        A("")
        A("Passed contests out of the starts; full line-setting rows per tier:")
        A("")
        A("| Line setting | Tier | Passed / run | Pass rate | Median / worst days | Worst loss | Trades/day | Net $ |")
        A("|---|---|---:|---:|---|---:|---:|---:|")
        for gl in tr["grid"]:
            for key, label, slot in TIERS:
                m = gl["tiers"][key]
                mdt = "-" if m["median_days_to_pass"] is None else f"{m['median_days_to_pass']:.2f}"
                wdt = "-" if m["worst_days_to_pass"] is None else f"{m['worst_days_to_pass']:.2f}"
                A(f"| {gl['label']} | {label} | {m['contests_passed']} / {m['contests_run']} | "
                  f"{m['pass_rate_pct']:.1f}% | {mdt} / {wdt} | {usd(m['worst_single_loss_usd'])} | "
                  f"{m['trades_per_day']:.2f} | {usd(m['net_usd_whole_tape'])} |")
        A("")
        A("### 2. Comparison against the live rule")
        A("")
        A(f"Live rule = goal +2.00%, stop -1.50%, hold 180m. Line row = best line setting on this tape, no giveback cap. "
          f"Cap row = same line setting plus that tier's best giveback cap share.")
        A("")
        A("| Tier | Setting | Contests run | Passed | Pass rate | Median days | Worst days | Worst loss | Trades/day | Net $ | pp vs live |")
        A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for key, label, slot in TIERS:
            c = tr["comparison"][key]
            for name, m, pp in [
                ("Live rule (goal +2.00%, stop -1.50%, hold 180m)", c["live"], 0.0),
                (f"Line target + floor ({tr['best_line']['label']}), no cap", c["line"],
                 round(c["line"]["pass_rate_pct"] - c["live"]["pass_rate_pct"], 2)),
                (f"Line + floor + giveback ${c['cap_best_cap_usd_on_1k']} on $1k", c["cap_best"],
                 round(c["cap_best"]["pass_rate_pct"] - c["live"]["pass_rate_pct"], 2)),
            ]:
                mdt = "-" if m["median_days_to_pass"] is None else f"{m['median_days_to_pass']:.2f}"
                wdt = "-" if m["worst_days_to_pass"] is None else f"{m['worst_days_to_pass']:.2f}"
                A(f"| {label} | {name} | {m['contests_run']} | {m['contests_passed']} | "
                  f"{m['pass_rate_pct']:.1f}% | {mdt} | {wdt} | {usd(m['worst_single_loss_usd'])} | "
                  f"{m['trades_per_day']:.2f} | {usd(m['net_usd_whole_tape'])} | {pp:+.1f} |")
        A("")
        A("Best of the new settings against the live rule:")
        A("")
        for key, label, slot in TIERS:
            c = tr["comparison"][key]
            verdict = "BEATS" if c["beats_live"] else "does not beat"
            A(f"- **{label}**: {verdict} the live rule — best new setting is {c['best_new_name']} at "
              f"{c['best_new']['pass_rate_pct']:.1f}% vs live {c['live']['pass_rate_pct']:.1f}% "
              f"({c['pp_change_best_vs_live']:+.1f} pp).")
        A("")
        A("### 3. Giveback cap sweep")
        A("")
        A("Caps are shown in dollars on a $1,000 position; the same share of position size is used at each tier. "
          "Saved/lost dollars compare each no-cap scheduled trade with the same entry under the cap. "
          "Winners cut = contests that passed without the cap but fail with it.")
        A("")
        for key, label, slot in TIERS:
            cr = tr["cap_sweep"][key]
            A(f"#### {label} — slots ${slot:,.0f}; cap $2..$20 on $1k = "
              f"${CAP_FRACS[0]*slot:,.0f}..${CAP_FRACS[-1]*slot:,.0f} at this tier")
            A("")
            A("| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |")
            A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
            for r in cr["rows"]:
                A(f"| ${r['cap_usd_on_1k']} | {r['cap_pct_of_size']:.1f}% | ${r['cap_usd_at_slot']:,.0f} | "
                  f"{r['contests_passed']} / {tr['comparison'][key]['live']['contests_run']} | "
                  f"{r['pass_rate_pct']:.1f}% | {r['winners_cut']} | {r['trades_cut']} | "
                  f"{usd(r['dollars_saved'])} | {usd(r['dollars_lost'])} | "
                  f"{usd(r['net_usd_whole_tape'])} | {usd(r['net_change_usd'])} |")
            A("")
            A(f"- Best cap at this tier (most contests passed, then net): **${cr['best_cap']} on $1k** "
              f"({cr['best_cap']/10.0:.1f}% of size, ${cr['best_cap']/1000.0*slot:,.0f} at this tier): "
              f"{cr['rows'][CAP_GRID.index(cr['best_cap'])]['contests_passed']} contests passed, "
              f"saved {usd(cr['rows'][CAP_GRID.index(cr['best_cap'])]['dollars_saved'])}, "
              f"lost {usd(cr['rows'][CAP_GRID.index(cr['best_cap'])]['dollars_lost'])}.")
            if cr["caps_cost_more"]:
                A(f"- Caps where the guard costs more than it saves (dollars lost > dollars saved): "
                  + ", ".join(f"${x} on $1k" for x in cr["caps_cost_more"]) + ".")
            else:
                A("- No cap costs more than it saves on this tier; every cap saved at least as much as it lost.")
            A("")

    A("## Coins left out")
    A("")
    A("| Coin | Why |")
    A("|---|---|")
    for lo in D["left_out"]:
        A(f"| {lo['coin']} | {lo['why']} |")
    A("")
    A("## Overwatch wiring")
    A("")
    if out["overwatch"]["wired"]:
        A("- A setting beat the live rule. See the wiring note below.")
    else:
        A("- No setting beat the live rule on any tier of either tape. Per the instruction, no Overwatch dial was wired.")
    A("")
    A("## Notes")
    A("")
    A("- A coin counts for a tape when at least 99% of that tape's minutes have a 1m bar. Flat-filled minutes are not tradeable bars.")
    A("- Pivot rule: swing high if the 1m high equals the max of its w-bar-left window and is strictly greater than the w bars to its right (mirror for lows); all bars in the window must be valid. Lines use the last 2 or 3 confirmed pivots; no slope filter. Width w = 3 and w = 10 are both in the grid.")
    A("- Fast exits make the line rules trade often (about 19 trades/day on Tape A and 31 on Tape B, because a new entry signal can fire every minute while the +2.5% move holds). Each trade still pays the 0.08% round trip.")
    A("- A target limit that is already below the bar open fills at the bar open (better price, never worse than the open).")
    A("- The live rule row uses the same entry signals, the same 5-day start grid, the same depth cap and the same 0.08% cost, so rows compare like with like.")
    A("- Trades/day is scheduled trades divided by tape days. Net $ is the sum of every scheduled trade at the tier's post-depth-cap size.")
    A(f"- Each tape is reported on its own; the best line setting is the one with the most contests passed across the four tiers (ties broken by net). Tape B is shorter ({D['minutes_b']/1440.0:.2f} days, 15 starts), so its pass rates are coarse.")
    A("")
    A("## One sentence per tier: does any new setting beat the live rule?")
    A("")
    for key, label, slot in TIERS:
        parts = []
        any_beat = False
        for tk in ("A", "B"):
            c = results[tk]["comparison"][key]
            any_beat = any_beat or c["beats_live"]
            parts.append(f"Tape {tk}: live {c['live']['pass_rate_pct']:.1f}%, best new {c['best_new']['pass_rate_pct']:.1f}% "
                         f"({c['pp_change_best_vs_live']:+.1f} pp)")
        verdict = "YES — a new setting beats the live rule on at least one tape" if any_beat \
            else "NO — no new setting beats the live rule on either tape"
        A(f"- **{label}**: {verdict} ({'; '.join(parts)}).")
    A("")
    A(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_MD.name, f"({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
