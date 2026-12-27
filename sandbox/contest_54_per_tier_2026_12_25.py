"""54-coin contest data audit and first per-tier contest test (2026-12-25).

Paper test only. Read-only on live Scout cache, live config, live racer config
and live books. The only writes are this folder's report files and the new
contest backfill DB/tape created earlier today.

Part 1: load all 54 contest pairs from config TradingConfig.trading_pairs
(DOGE/USD -> XDGUSD). Sources: whole-year combined tape (13 coins), today's
contest backfill DB (41 coins), live ohlcv_cache.db newest bars (volume>0
counted as real bars). Quiet minutes are flat-filled. A coin is marked usable
for the bar-by-bar test when real-print coverage >= 30% of the test window,
zero-bar clock hours <= 1% of window hours, and longest real-bar gap <= 180m.

Part 2: test existing settings only (live rank 1 + 5 kept neighborhood
settings + 6 edge-search winners) at four tiers ($1k, $10k, $25k, $100k) on
the usable contest coins over 2026-08-13 00:00 -> newest settled minute.
Honest exits: 1m high/low taps on real bars, stop fills min(open, stop line),
goal fills max(open, goal line), stop wins a same-minute tie, hold exits at
the close; 0.08% round-trip cost; no commission. One position, fixed notional
= min(tier size, measured 5-minute depth). Contest pass +12% before -3% floor.
Back-to-back double pass = contest pass then funded account reaches its +24%
payout target ($1.24 * principal) before the -3% funded floor ($0.97 * P).
Contest starts every 2nd day from day 0. No live rule is changed.
"""
from __future__ import annotations

import bisect
import importlib.util
import json
import math
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
WS = Path(r"C:\Users\birds\Workspace")
SCOUT = WS / "kraken_scout"
LIVE_DB = SCOUT / "ohlcv_cache.db"
BACKFILL_DB = ROOT / "sandbox_contest_1m_backfill_2026_12_25.db"
TAPE_NPZ = WS / "scout_sandbox" / "race_bars_combined_2026_01_01_now.npz"
DEPTH_DB = WS / "scout_sandbox" / "sandbox.db"
SPREAD_JSON = ROOT.parent / "sequence_2026_12_21" / "spread_table.json"
NEIGHBOR_JSON = ROOT / "contest_winner_neighborhood_search_2026_12_24.json"
EDGE_JSON = ROOT / "contest_edge_random_search_2026_12_24.json"
OUT_JSON = ROOT / "contest_54_per_tier_2026_12_25.json"
OUT_MD = ROOT / "CONTEST_54_PER_TIER_2026_12_25.md"
AUDIT_CSV = ROOT / "CONTEST_54_COIN_AUDIT_2026_12_25.csv"

T0 = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp())
COST_RT = 0.0008
START_STEP_DAYS = 2
MIN_COVERAGE = 0.30
MAX_ZERO_HOUR_FRAC = 0.01
MAX_GAP_MIN = 180
WHOLE13 = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
           "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
MOM_WINDOWS = [12, 24, 60]
SPIKE_WINDOWS = [12, 24, 120]
TIERS = [
    # key, label, start, next fee
    ("t1k", "$1,000", 1000.0, 90.0),
    ("t10k", "$10,000", 10000.0, 250.0),
    ("t25k", "$25,000", 25000.0, 1000.0),
    ("t100k", "$100,000", 100000.0, None),
]
EPS = 1e-9


def iso(ts):
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


def load_contest_pairs():
    spec = importlib.util.spec_from_file_location("scout_cfg_ro", str(SCOUT / "config.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scout_cfg_ro"] = mod
    spec.loader.exec_module(mod)
    pairs = [str(p).replace("/", "").upper() for p in mod.TradingConfig().trading_pairs]
    return ["XDGUSD" if p == "DOGEUSD" else p for p in pairs]


def depth_map(coins):
    con = sqlite3.connect(f"file:{DEPTH_DB}?mode=ro", uri=True, timeout=30)
    out = {}
    for c in coins:
        key = "DOGEUSD" if c == "XDGUSD" else c
        rows = [float(r[0]) for r in con.execute(
            "select turnover_usd from depth_hourly where pair=? and turnover_usd>0", (key,))]
        if rows:
            out[c] = float(np.median(rows)) / 12.0
    con.close()
    return out


def spread_map(coins):
    d = json.loads(SPREAD_JSON.read_text(encoding="utf-8")).get("pairs", {})
    raw = {}
    for base, ent in d.items():
        try:
            raw[str(base).upper() + "USD"] = float(ent.get("avg_pct"))
        except (TypeError, ValueError):
            pass
    out = {}
    for c in coins:
        key = "DOGEUSD" if c == "XDGUSD" else c
        out[c] = raw.get(key)
    return out


def ffill_bfill(x):
    a = np.asarray(x, dtype=np.float64).copy()
    bad = ~np.isfinite(a)
    if bad.any():
        idx = np.where(~bad, np.arange(len(a)), 0)
        np.maximum.accumulate(idx, out=idx)
        a[bad] = a[idx[bad]]
        bad2 = ~np.isfinite(a)
        if bad2.any():
            idx2 = np.where(~bad2, np.arange(len(a)), len(a) - 1)
            idx2 = np.minimum.accumulate(idx2[::-1])[::-1]
            a[bad2] = a[idx2[bad2]]
    return a


def rolling_mean_cumsum(x, k):
    n = len(x)
    out = np.full(n, np.nan)
    if n >= k:
        cs = np.concatenate(([0.0], np.cumsum(x, dtype=np.float64)))
        out[k - 1:] = (cs[k:] - cs[:-k]) / float(k)
    return out


def feature_blocks(O, H, L, C, valid):
    n = len(C)
    C = C.astype(np.float64); O = O.astype(np.float64)
    H = H.astype(np.float64); L = L.astype(np.float64)
    Cf = ffill_bfill(np.where(valid, C, np.nan))
    Hf = ffill_bfill(np.where(valid, H, np.nan))
    Lf = ffill_bfill(np.where(valid, L, np.nan))
    Of = ffill_bfill(np.where(valid, O, np.nan))
    sma60 = rolling_mean_cumsum(Cf, 60); sma240 = rolling_mean_cumsum(Cf, 240)
    f60 = np.full(n, np.nan); f240 = np.full(n, np.nan)
    ok = np.isfinite(sma60) & (sma60 > 0); f60[ok] = Cf[ok] / sma60[ok] - 1.0
    ok = np.isfinite(sma240) & (sma240 > 0); f240[ok] = Cf[ok] / sma240[ok] - 1.0
    f5 = np.full(n, np.nan); f15 = np.full(n, np.nan)
    if n > 5:
        f5[5:] = np.where(Cf[5:] > 0, Cf[5:] / np.where(Cf[:-5] > 0, Cf[:-5], 1.0) - 1.0, np.nan)
    if n > 15:
        f15[15:] = np.where(Cf[15:] > 0, Cf[15:] / np.where(Cf[:-15] > 0, Cf[:-15], 1.0) - 1.0, np.nan)
    return {"C": C, "Cf": Cf, "O": O, "Of": Of, "H": H, "Hf": Hf,
            "L": L, "Lf": Lf, "valid": valid, "f60": f60, "f240": f240,
            "f5": f5, "f15": f15}


def load_data(coins):
    con_live = sqlite3.connect(f"file:{LIVE_DB}?mode=ro", uri=True, timeout=30)
    q = ",".join("?" for _ in coins)
    max_ts = con_live.execute(f"select max(ts) from ohlcv1m where pair in ({q})", coins).fetchone()[0]
    t_end = ((int(max_ts) // 60) - 2) * 60
    N = int((t_end - T0) // 60) + 1
    z = np.load(str(TAPE_NPZ))
    tape_t0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
    ntape = len(z["BTCUSD_C"])
    tape_end = tape_t0 + 60 * ntape

    con_db = sqlite3.connect(f"file:{BACKFILL_DB}?mode=ro", uri=True, timeout=60)
    data = {}
    stats = {}
    for ci, c in enumerate(coins):
        O = np.full(N, np.nan, dtype=np.float64)
        H = np.full(N, np.nan, dtype=np.float64)
        L = np.full(N, np.nan, dtype=np.float64)
        C = np.full(N, np.nan, dtype=np.float64)
        valid = np.zeros(N, dtype=bool)

        def put(ts_arr, o, h, l, cl, ok_mask):
            idx = (ts_arr - T0) // 60
            good = ((ts_arr - T0) % 60 == 0) & (idx >= 0) & (idx < N)
            if not good.any():
                return
            idx = idx[good].astype(np.int64)
            O[idx] = o[good]; H[idx] = h[good]; L[idx] = l[good]; C[idx] = cl[good]
            valid[idx] = ok_mask[good]

        if c in WHOLE13:
            i0 = max(0, (T0 - tape_t0) // 60)
            i1 = min(ntape, (t_end - tape_t0) // 60 + 1)
            if i1 > i0:
                ts = tape_t0 + 60 * np.arange(i0, i1, dtype=np.int64)
                put(ts, z[c + "_O"][i0:i1], z[c + "_H"][i0:i1],
                    z[c + "_L"][i0:i1], z[c + "_C"][i0:i1], z[c + "_OK"][i0:i1].astype(bool))
            live_start = max(T0, tape_end)
            rows = con_live.execute(
                "select ts,open,high,low,close,volume from ohlcv1m where pair=? "
                "and ts>=? and ts<=? order by ts", (c, live_start, t_end)).fetchall()
        else:
            rows_db = con_db.execute(
                "select ts,open,high,low,close,volume from ohlcv1m where pair=? "
                "and ts>=? and ts<=? order by ts", (c, T0, t_end)).fetchall()
            last_db = 0
            if rows_db:
                a = np.asarray(rows_db, dtype=np.float64)
                put(a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4], np.ones(len(a), dtype=bool))
                last_db = int(a[:, 0].max())
            # Live cache can hold real volume>0 bars inside the backfill window
            # too (for example the recent dense tail). Union all of them, never
            # overwrite a real bar with a zero-volume flat cache row.
            rows = con_live.execute(
                "select ts,open,high,low,close,volume from ohlcv1m where pair=? "
                "and ts>=? and ts<=? and volume>0 order by ts", (c, T0, t_end)).fetchall()
        if rows:
            a = np.asarray(rows, dtype=np.float64)
            put(a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5] > 0)

        # forward fill missing OHLC for the dense grid; flat filler is not a valid trigger bar
        last = np.where(np.isfinite(C), np.arange(N), -1)
        np.maximum.accumulate(last, out=last)
        first_valid = int(np.argmax(last >= 0))
        last[last < 0] = first_valid
        for arr in (O, H, L, C):
            arr[:] = arr[last]
        # re-assert originals on real bars (flat filler must not change them)
        data[c] = {"O": O.astype(np.float32), "H": H.astype(np.float32),
                   "L": L.astype(np.float32), "C": C.astype(np.float32),
                   "valid": valid}

        raw = int(valid.sum())
        idx = np.flatnonzero(valid)
        if raw:
            first_ts = T0 + 60 * int(idx[0]); last_ts = T0 + 60 * int(idx[-1])
            cov = raw / float(N)
            hours = np.unique(idx // 60)
            total_hours = int(math.ceil(N / 60.0))
            zero_hours = total_hours - int(len(hours))
            gaps = np.diff(idx)
            longest = int(gaps.max() - 1) if len(gaps) else 0
        else:
            first_ts = last_ts = None; cov = 0.0; zero_hours = int(math.ceil(N / 60.0)); longest = N
        usable = bool(raw > 0 and cov >= MIN_COVERAGE
                      and zero_hours <= MAX_ZERO_HOUR_FRAC * (N / 60.0)
                      and longest <= MAX_GAP_MIN)
        stats[c] = {
            "coin": c, "raw_bars": raw,
            "first_utc": iso(first_ts) if first_ts else "",
            "last_utc": iso(last_ts) if last_ts else "",
            "coverage_pct": round(100.0 * cov, 2),
            "zero_bar_hours": int(zero_hours),
            "longest_gap_min": int(longest),
            "usable": usable,
        }
    con_live.close(); con_db.close()
    return t_end, N, data, stats


def build_trees_and_tables(coins, data, N):
    ncoins = len(coins)
    size = 1
    while size < N:
        size <<= 1
    tmin = np.full((ncoins, 2 * size), np.inf, dtype=np.float32)
    tmax = np.full((ncoins, 2 * size), -np.inf, dtype=np.float32)
    Cf_all = np.empty((ncoins, N), dtype=np.float32)
    Lv_all = np.empty((ncoins, N), dtype=np.float32)
    O_all = np.empty((ncoins, N), dtype=np.float32)
    H_all = np.empty((ncoins, N), dtype=np.float32)
    parts = {f"mom_w{W}": [] for W in MOM_WINDOWS}
    parts.update({f"spike_w{W}": [] for W in SPIKE_WINDOWS})
    for ci, c in enumerate(coins):
        a = data[c]
        O, H, L, C, valid = a["O"], a["H"], a["L"], a["C"], a["valid"]
        F = feature_blocks(O, H, L, C, valid)
        O_all[ci] = O; H_all[ci] = H
        Lv_all[ci] = np.where(valid, L, np.inf).astype(np.float32)
        Cf_all[ci] = F["Cf"].astype(np.float32)
        C64 = F["C"]
        tmin[ci, size:size + N] = np.where(valid, L, np.inf).astype(np.float32)
        tmax[ci, size:size + N] = np.where(valid, H, -np.inf).astype(np.float32)
        prevC = np.full(N, np.nan); prevC[1:] = C64[:-1]
        turn_up = valid & np.isfinite(prevC) & (C64 > prevC)

        def add_part(name, idx, score, v2=None):
            if len(idx) == 0:
                return
            parts[name].append((
                idx.astype(np.int32), np.full(len(idx), ci, np.uint8),
                F["C"][idx].astype(np.float32), score.astype(np.float32),
                (np.zeros(len(idx), np.float32) if v2 is None else v2.astype(np.float32)),
                F["f60"][idx].astype(np.float32), F["f240"][idx].astype(np.float32),
                F["f5"][idx].astype(np.float32), F["f15"][idx].astype(np.float32)))

        for W in MOM_WINDOWS:
            if N <= W:
                continue
            prev = np.full(N, np.nan); prev[W:] = C64[:-W]
            ok = valid & np.isfinite(prev) & (prev > 0) & np.isfinite(C64) & (C64 > 0)
            mv = np.full(N, np.nan)
            mv[ok] = C64[ok] / prev[ok] - 1.0
            idx = np.flatnonzero(valid & np.isfinite(mv) & (mv >= 0.005))
            idx = idx[idx >= W]
            add_part(f"mom_w{W}", idx, mv[idx])
        for W in SPIKE_WINDOWS:
            peak = pd.Series(F["Hf"]).rolling(W, min_periods=max(1, W // 2)).max().to_numpy(dtype=np.float64)
            base = np.full(N, np.nan); base[W:] = C64[:-W]
            ok = valid & np.isfinite(base) & (base > 0) & np.isfinite(peak) & (peak > 0) & np.isfinite(C64) & (C64 > 0)
            spike = np.where(ok, peak / np.where(base > 0, base, 1.0) - 1.0, np.nan)
            pull = np.where(ok, 1.0 - C64 / np.where(peak > 0, peak, 1.0), np.nan)
            idx = np.flatnonzero(ok & turn_up & np.isfinite(spike) & np.isfinite(pull)
                                 & (spike >= 0.010) & (pull >= 0.002))
            idx = idx[idx >= W]
            add_part(f"spike_w{W}", idx, spike[idx], pull[idx])
    level = size
    while level > 1:
        ps = level // 2
        child = tmin[:, 2 * ps:2 * level].reshape(ncoins, -1, 2)
        tmin[:, ps:level] = child.min(axis=2)
        child = tmax[:, 2 * ps:2 * level].reshape(ncoins, -1, 2)
        tmax[:, ps:level] = child.max(axis=2)
        level = ps

    tables = {}
    for name, plist in parts.items():
        if not plist:
            tables[name] = None; continue
        t = np.concatenate([p[0] for p in plist])
        ci = np.concatenate([p[1] for p in plist])
        px = np.concatenate([p[2] for p in plist])
        score = np.concatenate([p[3] for p in plist])
        v2 = np.concatenate([p[4] for p in plist])
        f60 = np.concatenate([p[5] for p in plist])
        f240 = np.concatenate([p[6] for p in plist])
        f5 = np.concatenate([p[7] for p in plist])
        f15 = np.concatenate([p[8] for p in plist])
        hour = ((t // 60) % 24).astype(np.uint8)
        order = np.lexsort((ci, t))
        tables[name] = {"t": t[order], "coin": ci[order], "px": px[order],
                        "score": score[order], "v2": v2[order], "f60": f60[order],
                        "f240": f240[order], "f5": f5[order], "f15": f15[order],
                        "hour": hour[order]}
    return size, tables, {"O": O_all, "H": H_all, "Cf": Cf_all, "Lv": Lv_all,
                          "tmin": tmin, "tmax": tmax}


def first_hit(tree_min, tree_max, size, l, r, stop_px, goal_px):
    l += size; r += size
    left_nodes = []; right_nodes = []
    while l < r:
        if l & 1:
            left_nodes.append(l); l += 1
        if r & 1:
            r -= 1; right_nodes.append(r)
        l >>= 1; r >>= 1
    for node in left_nodes:
        if tree_min[node] <= stop_px or tree_max[node] >= goal_px:
            while node < size:
                lc = node << 1
                if tree_min[lc] <= stop_px or tree_max[lc] >= goal_px:
                    node = lc
                else:
                    node = lc + 1
            return node - size
    for node in reversed(right_nodes):
        if tree_min[node] <= stop_px or tree_max[node] >= goal_px:
            while node < size:
                lc = node << 1
                if tree_min[lc] <= stop_px or tree_max[lc] >= goal_px:
                    node = lc
                else:
                    node = lc + 1
            return node - size
    return -1


def eval_exit(ctx, size, ci, t, entry_px, goal, stop, hold, N):
    end = min(int(t) + int(hold), int(N) - 1)
    if int(t) + 1 > end:
        return None
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    j = first_hit(ctx["tmin"][ci], ctx["tmax"][ci], size, int(t) + 1, end + 1, stop_px, goal_px)
    if j >= 0:
        low = float(ctx["Lv"][ci, j]); op = float(ctx["O"][ci, j])
        if low <= stop_px:
            return int(j), min(op, stop_px), "stop"
        return int(j), max(op, goal_px), "goal"
    return int(end), float(ctx["Cf"][ci, end]), "time"


def simulate_setting(setting, tables, ctx, size, coins, spread_pct, N):
    table = tables[setting["table"]]
    if table is None or len(table["t"]) == 0:
        return []
    e = setting["entry"]; f = setting["filters"]; x = setting["exit"]
    score = table["score"]
    if e["type"] == "momentum":
        mask = score >= np.float32(e["threshold"])
    else:
        mask = (score >= np.float32(e["spike_pct"])) & (table["v2"] >= np.float32(e["pullback_pct"]))
    if f.get("avg_1h") == "above":
        mask &= table["f60"] > 0
    elif f.get("avg_1h") == "below":
        mask &= table["f60"] < 0
    if f.get("avg_4h") == "above":
        mask &= table["f240"] > 0
    elif f.get("avg_4h") == "below":
        mask &= table["f240"] < 0
    if f.get("trend_5m") == "up":
        mask &= table["f5"] > 0
    elif f.get("trend_5m") == "down":
        mask &= table["f5"] < 0
    if f.get("trend_15m") == "up":
        mask &= table["f15"] > 0
    elif f.get("trend_15m") == "down":
        mask &= table["f15"] < 0
    hl = int(f.get("hour_len", 24))
    if hl < 24:
        hs = int(f.get("hour_start", 0))
        mask &= ((table["hour"].astype(np.int16) - hs) % 24) < hl
    cap = float(f.get("spread_cap_pct", 100.0))
    sp = np.asarray(spread_pct, dtype=np.float64)
    mask &= np.where(np.isfinite(sp), sp, 1e9)[table["coin"]] <= cap
    idx_all = np.flatnonzero(mask)
    if len(idx_all) == 0:
        return []
    times = table["t"][idx_all]; coins_ev = table["coin"][idx_all]
    px_ev = table["px"][idx_all]; score_ev = score[idx_all]
    cd = int(f.get("cooldown_min", 0))
    goal = float(x["goal"]); stop = float(x["stop"]); hold = int(x["hold_min"])
    last_buy = {}
    trades = []
    idx = 0; n_ev = len(idx_all)
    while idx < n_ev:
        t = int(times[idx]); j = idx + 1
        while j < n_ev and int(times[j]) == t:
            j += 1
        best_k = -1; best_sc = -1e18; best_rank = 999
        for k in range(idx, j):
            c = int(coins_ev[k])
            if cd > 0 and t - last_buy.get(c, -10**9) < cd:
                continue
            sc = float(score_ev[k]); rk = c
            if sc > best_sc or (sc == best_sc and rk < best_rank):
                best_k = k; best_sc = sc; best_rank = rk
        if best_k < 0:
            idx = j; continue
        c = int(coins_ev[best_k]); entry_px = float(px_ev[best_k])
        if not np.isfinite(entry_px) or entry_px <= 0:
            idx = j; continue
        out = eval_exit(ctx, size, c, t, entry_px, goal, stop, hold, N)
        if out is None:
            idx = j; continue
        exit_t, exit_px, reason = out
        gross = exit_px / entry_px - 1.0
        net = gross - COST_RT
        seg = ctx["Lv"][c, t + 1:exit_t + 1]
        lo_min = float(seg.min()) if len(seg) else exit_px
        if not np.isfinite(lo_min):
            lo_min = exit_px
        # For a stop exit the honest fill is min(open, stop line); a lower wick
        # on that bar does not make the fill worse than that. For goal/time exits
        # use the low excursion, which is bounded by the stop/tie scan of first_hit.
        if reason == "stop":
            worst_g = gross
        else:
            worst_g = min(gross, lo_min / entry_px - 1.0)
        worst_frac = min(0.0, worst_g - COST_RT)
        trades.append({"entry_t": int(t), "exit_t": int(exit_t), "coin_idx": c,
                       "coin": coins[c], "entry_px": entry_px, "exit_px": float(exit_px),
                       "reason": reason, "gross_frac": float(gross),
                       "net_frac": float(net), "worst_frac": float(worst_frac),
                       "hold_min": int(exit_t - t)})
        last_buy[c] = t
        idx = bisect.bisect_left(times, exit_t + 1, j, n_ev)
    return trades


def eval_tier(trades, depth, P, N, label, next_fee):
    if not trades:
        return {"label": label, "start": P, "contests_started": 0, "contests_passed": 0,
                "pass_rate_pct": 0.0, "median_days_to_pass": None,
                "double_passes": 0, "double_pass_rate_of_passes_pct": 0.0,
                "median_days_to_double_pass": None, "paychecks_total": 0,
                "gross_paycheck_usd": round(0.12 * P, 2), "net_paycheck_usd": round(0.096 * P, 2),
                "covers_next_fee": False, "trades_scheduled": 0,
                "worst_single_loss_usd": 0.0, "mean_net_per_trade_pct": 0.0}
    notion = np.array([min(P, float(depth[tr["coin"]])) for tr in trades], dtype=np.float64)
    pnl = notion * np.array([tr["net_frac"] for tr in trades], dtype=np.float64)
    worst = notion * np.array([tr["worst_frac"] for tr in trades], dtype=np.float64)
    entries = np.array([tr["entry_t"] for tr in trades], dtype=np.int64)
    exits = np.array([tr["exit_t"] for tr in trades], dtype=np.int64)
    target = P * 1.12; floor_c = P * 0.97
    target_f = P * 1.24; floor_f = P * 0.97
    days_total = int(N // 1440)
    starts = list(range(0, days_total, START_STEP_DAYS))
    pass_rows = []
    floor_hits = 0; no_target = 0
    for day in starts:
        sm = day * 1440
        i0 = int(np.searchsorted(entries, sm, side="left"))
        bal = float(P); hit = None
        for k in range(i0, len(trades)):
            if bal + worst[k] <= floor_c + EPS:
                hit = ("floor", k); break
            bal += pnl[k]
            if bal <= floor_c + EPS:
                hit = ("floor", k); break
            if bal >= target - EPS:
                hit = ("pass", k); break
        if hit is None:
            no_target += 1; continue
        if hit[0] == "floor":
            floor_hits += 1; continue
        k = hit[1]
        pass_rows.append({"start_day": int(day), "start_t": int(sm),
                          "pass_t": int(exits[k]),
                          "days_to_pass": round((int(exits[k]) - sm) / 1440.0, 4)})

    # Funded second pass (first paycheck target 1.24*P before floor 0.97*P).
    double_rows = []
    paychecks_total = 0
    for pr in pass_rows:
        i0 = int(np.searchsorted(entries, pr["pass_t"], side="left"))
        bal = float(P); pcs = []; status = "END"
        for k in range(i0, len(trades)):
            if bal + worst[k] <= floor_f + EPS:
                status = "FLOOR"; break
            bal += pnl[k]
            if bal <= floor_f + EPS:
                status = "FLOOR"; break
            while bal >= target_f - EPS:
                pcs.append(int(exits[k]))
                bal -= 0.12 * P
        paychecks_total += len(pcs)
        if pcs:
            double_rows.append({
                "start_day": pr["start_day"], "pass_t": pr["pass_t"],
                "first_paycheck_t": int(pcs[0]),
                "days_to_first_paycheck": round((int(pcs[0]) - pr["start_t"]) / 1440.0, 4),
                "paychecks": len(pcs)})
    pass_days = [r["days_to_pass"] for r in pass_rows]
    double_days = [r["days_to_first_paycheck"] for r in double_rows]
    gross_pc = 0.12 * P; net_pc = 0.096 * P
    return {
        "label": label, "start": P,
        "contests_started": len(starts),
        "contests_passed": len(pass_rows),
        "pass_rate_pct": round(100.0 * len(pass_rows) / len(starts), 2) if starts else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 2) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 2) if pass_days else None,
        "runs_hitting_floor": floor_hits, "runs_no_target": no_target,
        "double_passes": len(double_rows),
        "double_pass_rate_of_passes_pct": (
            round(100.0 * len(double_rows) / len(pass_rows), 2) if pass_rows else 0.0),
        "double_pass_rate_of_starts_pct": (
            round(100.0 * len(double_rows) / len(starts), 2) if starts else 0.0),
        "median_days_to_double_pass": round(float(np.median(double_days)), 2) if double_days else None,
        "paychecks_total": int(paychecks_total),
        "gross_paycheck_usd": round(gross_pc, 2),
        "net_paycheck_usd": round(net_pc, 2),
        "next_fee_usd": next_fee,
        "covers_next_fee": bool(next_fee is not None and net_pc >= next_fee),
        "trades_scheduled": len(trades),
        "mean_net_per_trade_pct": round(100.0 * float(np.mean([t["net_frac"] for t in trades])), 4),
        "worst_single_loss_usd": round(float(worst.min()), 2),
        "first_pass_rows": pass_rows[:5],
        "first_double_rows": double_rows[:5],
    }


def concise_setting(s):
    e = s["entry"]; f = s["filters"]; x = s["exit"]
    if e["type"] == "momentum":
        ent = f"mom>={e['threshold']*100:.2f}%/{e['window']}m"
    else:
        ent = f"spike>={e['spike_pct']*100:.2f}%/{e['window']}m,pb>={e['pullback_pct']*100:.2f}%"
    fl = []
    if f.get("avg_1h") not in (None, "any"):
        fl.append("1h " + f["avg_1h"])
    if f.get("avg_4h") not in (None, "any"):
        fl.append("4h " + f["avg_4h"])
    if f.get("trend_5m") not in (None, "any"):
        fl.append("5m " + f["trend_5m"])
    if f.get("trend_15m") not in (None, "any"):
        fl.append("15m " + f["trend_15m"])
    if int(f.get("hour_len", 24)) < 24:
        fl.append(f"h{f.get('hour_start')}-{(int(f.get('hour_start'))+int(f.get('hour_len')))%24}")
    fl.append(f"sp<={f.get('spread_cap_pct')}%")
    if f.get("cooldown_min"):
        fl.append(f"cd{f['cooldown_min']}")
    return f"{ent}; {' '.join(fl)}; g+{x['goal']*100:.2f}% s-{x['stop']*100:.2f}% h{x['hold_min']}"


def main():
    t0 = time.time()
    coins = load_contest_pairs()
    assert len(coins) == 54 and len(set(coins)) == 54, len(coins)
    t_end, N, data, stats = load_data(coins)
    usable = [c for c in coins if stats[c]["usable"]]
    print(f"data loaded: t_end={iso(t_end)} N={N} usable={len(usable)}/54 ({time.time()-t0:.1f}s)", flush=True)

    depth = depth_map(coins)
    spread = spread_map(coins)
    missing_depth = [c for c in coins if c not in depth]
    missing_spread = [c for c in coins if spread.get(c) is None]
    assert not missing_depth, missing_depth
    assert not missing_spread, missing_spread

    # Part 1 CSV + table rows
    audit_rows = [stats[c] for c in coins]
    with AUDIT_CSV.open("w", encoding="utf-8") as fh:
        fh.write("coin,raw_bars,first_date,last_date,coverage_pct,zero_bar_hours,longest_gap_min,usable\n")
        for r in audit_rows:
            fh.write(f"{r['coin']},{r['raw_bars']},{r['first_utc'][:10]},{r['last_utc'][:10]},"
                     f"{r['coverage_pct']},{r['zero_bar_hours']},{r['longest_gap_min']},"
                     f"{'yes' if r['usable'] else 'no'}\n")

    # Settings: live + kept neighborhood + edge winners (existing settings only)
    settings = []
    neigh = json.loads(NEIGHBOR_JSON.read_text(encoding="utf-8"))
    for it in neigh["kept_settings"]:
        s = it["settings"]
        sid = int(s["id"])
        name = "live_rank1" if sid == 5703 else f"neigh_{sid}"
        settings.append({"name": name, "source": "neighborhood_kept_2026_12_24",
                         "entry": s["entry"], "table": s["table"], "filters": s["filters"],
                         "exit": s["exit"]})
    edge = json.loads(EDGE_JSON.read_text(encoding="utf-8"))
    for it in edge["top20"]:
        s = it["settings"]
        settings.append({"name": f"edge_{int(s['id'])}", "source": "edge_winners_2026_12_24",
                         "entry": s["entry"], "table": s["table"], "filters": s["filters"],
                         "exit": s["exit"]})
    # de-duplicate by rule signature
    seen = set(); uniq = []
    for s in settings:
        sig = json.dumps({k: s[k] for k in ("entry", "filters", "exit")}, sort_keys=True)
        if sig not in seen:
            seen.add(sig); uniq.append(s)
    settings = uniq

    # Part 2: build arrays/tables on usable coins only
    uidx = [coins.index(c) for c in usable]
    data_u = {c: data[c] for c in usable}
    t1 = time.time()
    # build_tables expects coins list and data dict
    size, tables, ctx = build_tables_and_trees(usable, data_u, N)
    print(f"features/trees built for {len(usable)} coins ({time.time()-t1:.1f}s)", flush=True)
    spread_u = [spread[c] for c in usable]
    depth_u = depth

    results = []
    for si, s in enumerate(settings):
        ts = time.time()
        trades = simulate_setting(s, tables, ctx, size, usable, spread_u, N)
        all_tiers = []
        for key, label, P, next_fee in TIERS:
            tr = eval_tier(trades, depth_u, P, N, label, next_fee)
            tr["tier"] = key
            all_tiers.append(tr)
        results.append({"name": s["name"], "source": s["source"],
                        "setting": {k: s[k] for k in ("entry", "table", "filters", "exit")},
                        "description": concise_setting(s),
                        "trades_total": len(trades),
                        "trades_per_day": round(len(trades) / float(N / 1440.0), 3),
                        "tiers": all_tiers})
        print(f"  {s['name']}: trades={len(trades)} "
              f"passes={[x['contests_passed'] for x in all_tiers]} "
              f"doubles={[x['double_passes'] for x in all_tiers]} ({time.time()-ts:.1f}s)", flush=True)

    # Ranking per tier: passes desc, median days asc, double passes desc
    ranking = {}
    for key, label, P, next_fee in TIERS:
        rows = []
        for r in results:
            tr = next(x for x in r["tiers"] if x["tier"] == key)
            rows.append({"name": r["name"], "description": r["description"], **tr})
        rows.sort(key=lambda x: (-x["contests_passed"],
                                 x["median_days_to_pass"] if x["median_days_to_pass"] is not None else 1e9,
                                 -x["double_passes"]))
        ranking[key] = rows

    # Build report JSON + MD
    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "live_rule_changed": False,
        "data": {"window_start_utc": iso(T0), "window_end_utc": iso(t_end),
                 "minutes": N, "coins_total": len(coins), "usable_coins": usable,
                 "unusable_coins": [c for c in coins if c not in usable],
                 "usable_rule": {"min_real_bar_coverage_pct": MIN_COVERAGE * 100,
                                 "max_zero_bar_hours_frac": MAX_ZERO_HOUR_FRAC * 100,
                                 "max_gap_min": MAX_GAP_MIN,
                                 "source": "combined whole-year tape + contest backfill DB + live cache (volume>0)"}},
        "audit": audit_rows,
        "settings_tested": len(settings),
        "cost": {"round_trip_pct": COST_RT * 100, "commission": 0.0,
                 "stop_fill": "min(bar open, stop line)", "goal_fill": "max(bar open, goal line)",
                 "tie": "stop wins same-minute tie"},
        "contest_shape": {"tiers": [t[0] for t in TIERS], "pass_target_pct": 12.0,
                          "floor_pct": -3.0, "start_step_days": START_STEP_DAYS,
                          "depth_cap": "fixed notional min(tier_size, median hourly turnover / 12)",
                          "double_pass": "contest pass then funded target +24% of principal before -3% floor"},
        "results": results,
        "ranking": ranking,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    L = []
    A = L.append
    A("# 54-coin contest data and first per-tier test — 2026-12-25")
    A("")
    A("Paper test only. Read-only on live Scout cache, config, racer config and books. No live rule changed.")
    A("")
    A("## Part 1 — 54 contest coins: 1-minute bars")
    A("")
    A(f"Test window: {iso(T0)} UTC -> {iso(t_end)} UTC ({N:,} minutes, {N/1440:.2f} days). "
      "Bars are real-print 1m bars rebuilt from Kraken Trades (whole-year tape for 13 coins, "
      "today's contest backfill DB for 41 coins, live cache newest tail volume>0). Quiet minutes "
      "are flat-filled at the prior close and cannot trigger an exit.")
    A("")
    A(f"Usable rule: >= {MIN_COVERAGE*100:.0f}% real-bar coverage, <= {MAX_ZERO_HOUR_FRAC*100:.0f}% "
      f"zero-bar clock hours, longest real-bar gap <= {MAX_GAP_MIN} minutes.")
    A("")
    A(f"**{len(usable)} of 54 usable; {54-len(usable)} thin/no.**")
    A("")
    A("| Coin | Bars | First date | Last date | Coverage % | Zero-bar hrs | Longest gap m | Usable |")
    A("|---|---:|---|---|---:|---:|---:|---|")
    for r in audit_rows:
        A(f"| {r['coin']} | {r['raw_bars']:,} | {r['first_utc'][:10]} | {r['last_utc'][:10]} | "
          f"{r['coverage_pct']:.1f} | {r['zero_bar_hours']} | {r['longest_gap_min']} | "
          f"{'yes' if r['usable'] else 'no'} |")
    A("")
    A("Unusable coins and why:")
    for r in audit_rows:
        if not r["usable"]:
            A(f"- {r['coin']}: {r['raw_bars']:,} real bars ({r['coverage_pct']:.1f}% coverage), "
              f"{r['zero_bar_hours']} zero-bar hours, longest gap {r['longest_gap_min']}m.")
    A("")
    A("## Merge check of the 2026-12-23 shards")
    A("")
    A("- `merge_new_coins_shards_2026_12_23.py --check` was run; exit 1 (not ready), so no merge was done.")
    A("- Rainforest shard: `pairs done 29/189` (not ready).")
    A("- Rocky DB missing: `sandbox_new_coins_2026_12_23_rocky.db`; 171 pairs missing.")
    A("- Rambo DB missing: `sandbox_new_coins_2026_12_23_rambo.db`; 178 pairs missing.")
    A("- Source DBs kept. The contest backfill DB is separate and did not touch live cache or source shards.")
    A("")
    A("## Part 2 — existing settings at four tiers (usable coins only)")
    A("")
    A(f"- Coins tested: {len(usable)} usable; left out: {', '.join([c for c in coins if c not in usable])}.")
    n_starts = len(range(0, int(N // 1440), START_STEP_DAYS))
    A(f"- Contest starts every {START_STEP_DAYS} days from day 0: {n_starts} starts per tier per setting.")
    A("- Cost 0.08% round trip (4 bps each side), no commission. Honest 1m fills; stop fills min(open, stop line), goal max(open, goal line), stop wins same-minute tie.")
    A("- Contest: pass +12% before -3% floor; no time limit. Days is speed score only.")
    A("- Position: one position at a time; fixed notional = min(tier size, measured 5-minute depth = median hourly turnover / 12).")
    A("- Back-to-back double pass: contest pass then funded account reaches its +24% payout target ($1.24P) before -3% floor ($0.97P); net paycheck = 12% x 80% = 9.6% of principal.")
    A("")
    for key, label, P, next_fee in TIERS:
        A(f"### {label} — ranked by passes, median days to pass, double passes")
        A("")
        A("| Rank | Setting | Passes / starts | Pass rate | Median days | Double passes | Median days to double | Net paycheck | Covers next fee | Mean net/trade |")
        A("|---:|---|---:|---:|---:|---:|---:|---:|---|---:|")
        for i, r in enumerate(ranking[key], 1):
            med = "-" if r["median_days_to_pass"] is None else f"{r['median_days_to_pass']:.2f}"
            dm = "-" if r["median_days_to_double_pass"] is None else f"{r['median_days_to_double_pass']:.2f}"
            cov = "-" if next_fee is None else ("yes" if r["covers_next_fee"] else "no")
            A(f"| {i} | {r['name']} — {r['description']} | {r['contests_passed']}/{r['contests_started']} | "
              f"{r['pass_rate_pct']:.1f}% | {med} | {r['double_passes']} | {dm} | "
              f"${r['net_paycheck_usd']:,.2f} | {cov} | {r['mean_net_per_trade_pct']:+.3f}% |")
        A("")
    A("## Live comparison")
    A("")
    for key, label, P, next_fee in TIERS:
        live_row = next(r for r in ranking[key] if r["name"] == "live_rank1")
        best = ranking[key][0]
        if best["name"] == "live_rank1":
            A(f"- {label}: live_rank1 is rank 1 ({live_row['contests_passed']}/{live_row['contests_started']} passes, median {live_row['median_days_to_pass']}d, {live_row['double_passes']} double passes).")
        else:
            A(f"- {label}: best on this test is {best['name']} ({best['contests_passed']}/{best['contests_started']} vs live {live_row['contests_passed']}/{live_row['contests_started']}; median "
              f"{best['median_days_to_pass']}d vs {live_row['median_days_to_pass']}d; doubles {best['double_passes']} vs {live_row['double_passes']}). "
              f"Live rule was NOT changed; any live switch would need a separate approval, especially if exits change.")
    A("")
    A("## Files")
    A(f"- `{AUDIT_CSV.name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"done in {time.time()-t0:.1f}s; usable={len(usable)} settings={len(settings)}", flush=True)


def build_tables_and_trees(coins, data, N):
    return build_trees_and_tables(coins, data, N)


if __name__ == "__main__":
    main()
