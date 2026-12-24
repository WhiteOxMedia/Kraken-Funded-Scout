"""Neighborhood search around the contest random-search winner, 2026-12-24.

Paper only and read-only on all live state.  This script never writes the live
coin matrix; the only model file it updates is the sandbox copy
`sandbox/coin_prediction_models.json`.  It does not change the live rule,
config, cache, DB, book, scanner, racer or push.

Search: 6,000 settings in the winner's neighborhood.
  momentum threshold: 1.8% .. 4.5% over 24m or 60m
  price above 1-hour average: required
  5-minute trend: down or up
  hours UTC: 09-21 UTC (09:00-20:59), 12-21 UTC (12:00-20:59), or all hours
  spread cap: 2.50%
  same-coin cooldown: 5 .. 60 minutes
  goal: +3.00% .. +6.00%
  stop: -2.00% .. -3.10%
  hold: 720 .. 1800 minutes
  one position at a time; entry at signal minute close; 0.08% round-trip cost.

Keep conditions (all four required):
  1. mean net per trade positive in A H1, A H2, B H1 and B H2
  2. at least 40 trades in both unseen second halves (A H2, B H2)
  3. no single coin above 35% of the setting's total net dollars at $1,000
  4. at least one contest pass at every tier: $1,000, $10,000, $25,000, $100,000
     in the contest shape (pass +12% of start before -3% of start, no time limit,
     fixed position size = min(tier size, measured 5-minute depth), contest
     starts every 5 days inside each tape half).

Kept settings are ranked by pooled mean net per trade (the original search's
edge metric); weakest-half mean net breaks ties.  For each kept setting, its
per-coin result and full settings are written into the sandbox copy of the
coin matrix as edge_only_note (never active).

For the best kept setting, this script reruns the no-ZEC test and 200 shuffled
entry-time controls in the same contest shape.

Usage: python contest_winner_neighborhood_search_2026_12_24.py
"""
from __future__ import annotations

import bisect
import collections
import gc
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
TIER_PY = ROOT / "contest_tier_test_2026_12_24.py"
PRIOR_JSON = ROOT / "contest_winner_reality_test_2026_12_24.json"
SPREAD_JSON = ROOT.parent / "sequence_2026_12_21" / "spread_table.json"
MODELS_SANDBOX = ROOT / "coin_prediction_models.json"
OUT_JSON = ROOT / "contest_winner_neighborhood_search_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_WINNER_NEIGHBORHOOD_SEARCH_2026_12_24.md"

COST_RT = 0.0008
TICKET = 1000.0
N_SETTINGS = int(os.environ.get("SEARCH_N", "6000"))
SEED = 2026122402
WORKERS = int(os.environ.get("SEARCH_WORKERS", str(min(6, os.cpu_count() or 4))))
CONTROL_N = 200
CONTROL_SEED = 2026122403
START_STEP_DAYS = 5
MIN_UNSEEN_TRADES = 40
MAX_COIN_SHARE = 0.35
BASE_MV = 0.0179

COINS_A = ["BTCUSD", "ETHUSD", "AVAXUSD", "ADAUSD", "NEARUSD", "SOLUSD",
           "UNIUSD", "XRPUSD", "SUIUSD", "TAOUSD", "TRXUSD", "HYPEUSD", "ZECUSD"]
COINS_B = COINS_A + ["SUSD", "AIXBTUSD"]
TIERS = [
    ("t1k", "$1,000", 1000.0),
    ("t10k", "$10,000", 10000.0),
    ("t25k", "$25,000", 25000.0),
    ("t100k", "$100,000", 100000.0),
]
WINDOWS = [24, 60]
HOUR_BLOCKS = [
    {"key": "09-21", "start": 9, "len": 12, "label": "09-21 UTC (12h)"},
    {"key": "12-21", "start": 12, "len": 9, "label": "12-21 UTC (9h)"},
    {"key": "all", "start": 0, "len": 24, "label": "all hours UTC"},
]
TRENDS = ["down", "up"]


def load_tier_module():
    spec = importlib.util.spec_from_file_location("tt_neighborhood_search", str(TIER_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def iso(ts):
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


def iso_idx(t_start, idx):
    return iso(int(t_start) + int(idx) * 60)


def usd_signed(x):
    x = float(x)
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct_fmt(x, nd=2, plus=False):
    if x is None:
        return "-"
    return f"{x:+.{nd}f}%" if plus else f"{x:.{nd}f}%"


def load_spread_pct():
    d = json.loads(SPREAD_JSON.read_text(encoding="utf-8")).get("pairs", {})
    out = {}
    for base, ent in d.items():
        try:
            out[str(base).upper() + "USD"] = float(ent.get("avg_pct"))
        except (TypeError, ValueError):
            pass
    return out


def ffill_bfill(a):
    x = np.asarray(a, dtype=np.float64).copy()
    bad = ~np.isfinite(x)
    if bad.any():
        idx = np.where(~bad, np.arange(len(x)), 0)
        np.maximum.accumulate(idx, out=idx)
        x[bad] = x[idx[bad]]
        bad2 = ~np.isfinite(x)
        if bad2.any():
            idx2 = np.where(~bad2, np.arange(len(x)), len(x) - 1)
            idx2 = np.minimum.accumulate(idx2[::-1])[::-1]
            x[bad2] = x[idx2[bad2]]
    return x


def rolling_mean_cumsum(x, k):
    n = len(x)
    out = np.full(n, np.nan, dtype=np.float64)
    if n >= k:
        cs = np.concatenate(([0.0], np.cumsum(x, dtype=np.float64)))
        out[k - 1:] = (cs[k:] - cs[:-k]) / float(k)
    return out


def feature_blocks(O, H, L, C, valid):
    n = len(C)
    C = C.astype(np.float64)
    O = O.astype(np.float64)
    H = H.astype(np.float64)
    L = L.astype(np.float64)
    Cf = ffill_bfill(np.where(valid, C, np.nan))
    Hf = ffill_bfill(np.where(valid, H, np.nan))
    Lf = ffill_bfill(np.where(valid, L, np.nan))
    Of = ffill_bfill(np.where(valid, O, np.nan))
    sma60 = rolling_mean_cumsum(Cf, 60)
    sma240 = rolling_mean_cumsum(Cf, 240)
    f60 = np.full(n, np.nan)
    f240 = np.full(n, np.nan)
    ok = np.isfinite(sma60) & (sma60 > 0)
    f60[ok] = Cf[ok] / sma60[ok] - 1.0
    ok = np.isfinite(sma240) & (sma240 > 0)
    f240[ok] = Cf[ok] / sma240[ok] - 1.0
    f5 = np.full(n, np.nan)
    f15 = np.full(n, np.nan)
    if n > 5:
        f5[5:] = np.where(Cf[5:] > 0, Cf[5:] / np.where(Cf[:-5] > 0, Cf[:-5], 1.0) - 1.0, np.nan)
    if n > 15:
        f15[15:] = np.where(Cf[15:] > 0, Cf[15:] / np.where(Cf[:-15] > 0, Cf[:-15], 1.0) - 1.0, np.nan)
    return {"C": C, "Cf": Cf, "O": O, "Of": Of, "H": H, "Hf": Hf,
            "L": L, "Lf": Lf, "valid": valid, "f60": f60, "f240": f240,
            "f5": f5, "f15": f15}


def make_settings(n=N_SETTINGS, seed=SEED):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        window = int(rng.choice(WINDOWS))
        thr = round(float(rng.uniform(0.018, 0.045)), 5)
        hb = HOUR_BLOCKS[int(rng.integers(0, len(HOUR_BLOCKS)))]
        trend = str(rng.choice(TRENDS))
        cooldown = int(rng.integers(5, 61))
        goal = round(float(rng.uniform(0.030, 0.060)), 5)
        stop = round(float(rng.uniform(0.020, 0.031)), 5)
        hold = int(rng.integers(720, 1801))
        thr = max(0.018, min(0.045, thr))
        goal = max(0.030, min(0.060, goal))
        stop = max(0.020, min(0.031, stop))
        out.append({
            "id": i,
            "entry": {"type": "momentum", "window": window, "threshold": thr},
            "table": f"mom_w{window}",
            "filters": {
                "avg_1h": "above", "avg_4h": "any", "trend_5m": trend,
                "trend_15m": "any", "hour_start": int(hb["start"]),
                "hour_len": int(hb["len"]), "hour_key": hb["key"],
                "hour_label": hb["label"], "spread_cap_pct": 2.5,
                "cooldown_min": cooldown,
            },
            "exit": {"goal": goal, "stop": stop, "hold_min": hold},
        })
    return out


def describe_setting(s):
    e = s["entry"]
    f = s["filters"]
    x = s["exit"]
    return (
        f"momentum >= {e['threshold']*100:.3f}% over {e['window']}m; "
        f"price above 1h avg, 5m trend {f['trend_5m']}, {f['hour_label']}, "
        f"spread <= {f['spread_cap_pct']:.2f}%, cooldown {f['cooldown_min']}m; "
        f"goal +{x['goal']*100:.3f}%, stop -{x['stop']*100:.3f}%, "
        f"hold {x['hold_min']}m"
    )


def prepare_tape_files(tt, tape_key, coins, t_start, minutes, tape_obj,
                       live_bars, new_bars, tape_end_ts, tape_t0,
                       spread_pct_all, work):
    t0 = time.time()
    arrs = tt.build_arrays(coins, t_start, minutes, tape_obj, live_bars, new_bars,
                           tape_end_ts, tape_t0)
    n = minutes
    ncoins = len(coins)
    size = 1
    while size < n:
        size <<= 1
    O = np.zeros((ncoins, n), dtype=np.float32)
    L = np.full((ncoins, n), np.inf, dtype=np.float32)
    H = np.full((ncoins, n), -np.inf, dtype=np.float32)
    Cff = np.zeros((ncoins, n), dtype=np.float32)
    tmin = np.full((ncoins, 2 * size), np.inf, dtype=np.float32)
    tmax = np.full((ncoins, 2 * size), -np.inf, dtype=np.float32)
    valid_idx_parts = []
    valid_off = [0]
    parts = {W: [] for W in WINDOWS}
    for ci, c in enumerate(coins):
        a = arrs[c]
        valid = a["valid"].astype(bool)
        O[ci] = np.where(valid, a["O"], 0.0).astype(np.float32)
        L[ci] = np.where(valid, a["L"], np.inf).astype(np.float32)
        H[ci] = np.where(valid, a["H"], -np.inf).astype(np.float32)
        F = feature_blocks(a["O"], a["H"], a["L"], a["C"], valid)
        Cff[ci] = F["Cf"].astype(np.float32)
        tmin[ci, size:size + n] = L[ci]
        tmax[ci, size:size + n] = H[ci]
        vi = np.flatnonzero(valid).astype(np.int32)
        valid_idx_parts.append(vi)
        valid_off.append(valid_off[-1] + len(vi))
        C = F["C"]
        spread_pct = float(spread_pct_all.get(c, 1.0))
        for W in WINDOWS:
            if n <= W:
                continue
            prev = np.full(n, np.nan)
            prev[W:] = C[:-W]
            ok = valid & np.isfinite(prev) & (prev > 0) & np.isfinite(C) & (C > 0)
            mv = np.full(n, np.nan)
            mv[ok] = C[ok] / prev[ok] - 1.0
            idx = np.flatnonzero(valid & np.isfinite(mv) & (mv >= BASE_MV))
            if not len(idx):
                continue
            score = mv[idx].astype(np.float32)
            f60 = F["f60"][idx].astype(np.float32)
            f5 = F["f5"][idx].astype(np.float32)
            keep = (f60 > 0) & (spread_pct <= 2.5)
            idx = idx[keep]
            if not len(idx):
                continue
            hour = ((idx % 1440) // 60).astype(np.uint8)
            parts[W].append({
                "t": idx.astype(np.int32),
                "coin": np.full(len(idx), ci, dtype=np.uint8),
                "px": C[idx].astype(np.float32),
                "score": score[keep].astype(np.float32),
                "f5": f5[keep].astype(np.float32),
                "hour": hour,
            })
        del F
    level_start = size
    while level_start > 1:
        parent_start = level_start // 2
        parent_end = level_start
        child = tmin[:, 2 * parent_start:2 * parent_end].reshape(ncoins, -1, 2)
        tmin[:, parent_start:parent_end] = child.min(axis=2)
        child = tmax[:, 2 * parent_start:2 * parent_end].reshape(ncoins, -1, 2)
        tmax[:, parent_start:parent_end] = child.max(axis=2)
        level_start = parent_start
    tdir = work / f"tape_{tape_key}"
    tdir.mkdir(parents=True, exist_ok=True)
    np.save(tdir / "O.npy", O)
    np.save(tdir / "L.npy", L)
    np.save(tdir / "H.npy", H)
    np.save(tdir / "Cf.npy", Cff)
    np.save(tdir / "tmin.npy", tmin)
    np.save(tdir / "tmax.npy", tmax)
    valid_idx = np.concatenate(valid_idx_parts).astype(np.int32)
    np.save(tdir / "valid_idx.npy", valid_idx)
    np.save(tdir / "valid_off.npy", np.asarray(valid_off, dtype=np.int64))
    event_meta = {}
    for W in WINDOWS:
        if parts[W]:
            ev_t = np.concatenate([p["t"] for p in parts[W]]).astype(np.int32)
            ev_coin = np.concatenate([p["coin"] for p in parts[W]]).astype(np.uint8)
            ev_px = np.concatenate([p["px"] for p in parts[W]]).astype(np.float32)
            ev_score = np.concatenate([p["score"] for p in parts[W]]).astype(np.float32)
            ev_f5 = np.concatenate([p["f5"] for p in parts[W]]).astype(np.float32)
            ev_hour = np.concatenate([p["hour"] for p in parts[W]]).astype(np.uint8)
            order = np.lexsort((ev_coin, ev_t))
            ev_t = ev_t[order]
            ev_coin = ev_coin[order]
            ev_px = ev_px[order]
            ev_score = ev_score[order]
            ev_f5 = ev_f5[order]
            ev_hour = ev_hour[order]
        else:
            ev_t = np.empty(0, dtype=np.int32)
            ev_coin = np.empty(0, dtype=np.uint8)
            ev_px = np.empty(0, dtype=np.float32)
            ev_score = np.empty(0, dtype=np.float32)
            ev_f5 = np.empty(0, dtype=np.float32)
            ev_hour = np.empty(0, dtype=np.uint8)
        path = tdir / f"events_w{W}.npz"
        np.savez(path, t=ev_t, coin=ev_coin, px=ev_px, score=ev_score,
                 f5=ev_f5, hour=ev_hour)
        event_meta[str(W)] = {"path": str(path), "rows": int(len(ev_t))}
    meta = {
        "tape_key": tape_key, "dir": str(tdir), "n": n, "ncoins": ncoins,
        "coins": coins, "size": size, "t_start": int(t_start), "minutes": n,
        "mid": n // 2, "events": event_meta,
        "spread_pct": [round(float(spread_pct_all.get(c, 1.0)), 4) for c in coins],
    }
    del arrs, O, L, H, Cff, tmin, tmax
    gc.collect()
    print(f"  prepared Tape {tape_key}: {ncoins} coins, {n} min, events 24m={event_meta['24']['rows']}, 60m={event_meta['60']['rows']} ({time.time()-t0:.1f}s)", flush=True)
    return meta


def prepare_search_files(tt, work):
    t0 = time.time()
    spread_all = load_spread_pct()
    tape_obj = tt.load_tape()
    tape_t0 = tt.T0_A
    tape_end_ts = tape_t0 + 60 * (next(iter(tape_obj.values()))["n"] - 1) + 60
    live_rng = tt.db_ranges(tt.LIVE_DB)
    new_rng = tt.db_ranges(tt.NEW_DB)
    max_ts_all = max([v[2] for v in live_rng.values()] + [tape_end_ts - 60])
    t_end = ((max_ts_all // 60) - 2) * 60
    live_bars = tt.load_db_bars(tt.LIVE_DB, [c for c in COINS_B if c in live_rng])
    new_bars = tt.load_db_bars(tt.NEW_DB, [c for c in COINS_B if c in new_rng])
    depth = tt.load_coin_depth(COINS_B)
    missing = [c for c in COINS_B if c not in depth]
    assert not missing, missing
    print(f"newest minute {iso(t_end)} UTC; raw data loaded ({time.time()-t0:.1f}s)", flush=True)
    tapes = {}
    for tape_key, coins, t_start in (("A", COINS_A, tt.T0_A), ("B", COINS_B, tt.T0_B)):
        minutes = int((t_end - t_start) // 60) + 1
        tapes[tape_key] = prepare_tape_files(
            tt, tape_key, coins, t_start, minutes, tape_obj, live_bars,
            new_bars, tape_end_ts, tape_t0, spread_all, work)
    del tape_obj, live_bars, new_bars
    gc.collect()
    manifest = {
        "work_dir": str(work),
        "t_end": int(t_end), "t_end_utc": iso(t_end),
        "tapes": tapes,
        "depth": {c: {"hours": int(depth[c]["hours"]),
                      "median_hourly_usd": round(float(depth[c]["median_hourly_usd"]), 2),
                      "depth_usd": round(float(depth[c]["depth_usd"]), 2)}
                  for c in COINS_B},
    }
    return manifest


# ── exit / simulation engine (same as contest_winner_reality_test) ─────────
_W = {}


def _init_worker(manifest):
    _W["manifest"] = manifest
    _W["tapes"] = {}
    _W["events"] = {}
    _W["valid"] = {}


def get_tape(tk):
    if tk not in _W["tapes"]:
        meta = _W["manifest"]["tapes"][tk]
        d = Path(meta["dir"])
        _W["tapes"][tk] = {
            "O": np.load(d / "O.npy", mmap_mode="r"),
            "L": np.load(d / "L.npy", mmap_mode="r"),
            "H": np.load(d / "H.npy", mmap_mode="r"),
            "Cf": np.load(d / "Cf.npy", mmap_mode="r"),
            "tmin": np.load(d / "tmin.npy", mmap_mode="r"),
            "tmax": np.load(d / "tmax.npy", mmap_mode="r"),
        }
    return _W["tapes"][tk]


def get_events(tk, W):
    key = (tk, W)
    if key not in _W["events"]:
        meta = _W["manifest"]["tapes"][tk]
        path = meta["events"][str(W)]["path"]
        z = np.load(path)
        ev = {k: z[k] for k in z.files}
        z.close()
        _W["events"][key] = ev
    return _W["events"][key]


def get_valid_times(tk):
    if tk not in _W["valid"]:
        meta = _W["manifest"]["tapes"][tk]
        d = Path(meta["dir"])
        idx = np.load(d / "valid_idx.npy")
        off = np.load(d / "valid_off.npy")
        _W["valid"][tk] = [idx[int(off[i]):int(off[i + 1])] for i in range(meta["ncoins"])]
    return _W["valid"][tk]


def first_hit(tree_min, tree_max, size, l, r, stop_px, goal_px):
    l += size
    r += size
    left_nodes = []
    right_nodes = []
    while l < r:
        if l & 1:
            left_nodes.append(l)
            l += 1
        if r & 1:
            r -= 1
            right_nodes.append(r)
        l >>= 1
        r >>= 1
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


def eval_exit(tape_ctx, size, ci, t, entry_px, goal, stop, hold, hi_t):
    end = min(int(t) + int(hold), int(hi_t) - 1)
    if int(t) + 1 > end:
        return None
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    j = first_hit(tape_ctx["tmin"][ci], tape_ctx["tmax"][ci], size,
                  int(t) + 1, end + 1, stop_px, goal_px)
    if j >= 0:
        low = float(tape_ctx["L"][ci, j])
        high = float(tape_ctx["H"][ci, j])
        op = float(tape_ctx["O"][ci, j])
        if low <= stop_px:
            return int(j), min(op, stop_px), "stop"
        return int(j), max(op, goal_px), "goal"
    exit_px = float(tape_ctx["Cf"][ci, end])
    return int(end), exit_px, "time"


def make_trade(tape_ctx, coin_names, ci, t, entry_px, exit_t, exit_px, reason):
    gross = float(exit_px) / float(entry_px) - 1.0
    net = gross - COST_RT
    seg = tape_ctx["L"][ci, int(t) + 1:int(exit_t) + 1]
    lo_min = float(seg.min()) if len(seg) else float(exit_px)
    worst_g = min(gross, lo_min / float(entry_px) - 1.0)
    worst_frac = min(0.0, worst_g - COST_RT)
    return {
        "coin": coin_names[ci], "coin_idx": int(ci),
        "entry_minute": int(t), "exit_minute": int(exit_t),
        "entry_px": float(entry_px), "exit_px": float(exit_px),
        "reason": reason, "hold_min": int(exit_t - t),
        "gross_frac": gross, "net_frac": net, "net_pct": net * 100.0,
        "worst_frac": worst_frac,
    }


def simulate_arrays(tape_ctx, size, times, coins, px, scores, coin_names,
                    goal, stop, hold, cooldown, lo_t, hi_t, remove_coin_idx=-1):
    n_ev = len(times)
    if n_ev == 0:
        return []
    a = int(np.searchsorted(times, lo_t, side="left"))
    b = int(np.searchsorted(times, hi_t, side="left"))
    if a >= b:
        return []
    last_buy = {}
    trades = []
    idx = a
    while idx < b:
        t = int(times[idx])
        j = idx + 1
        while j < b and int(times[j]) == t:
            j += 1
        best_k = -1
        best_score = -1e18
        best_rank = 999
        for k in range(idx, j):
            c = int(coins[k])
            if c == remove_coin_idx:
                continue
            if cooldown > 0 and t - last_buy.get(c, -10**9) < cooldown:
                continue
            sc = float(scores[k])
            rk = c
            if sc > best_score or (sc == best_score and rk < best_rank):
                best_k = k
                best_score = sc
                best_rank = rk
        if best_k < 0:
            idx = j
            continue
        c = int(coins[best_k])
        entry_px = float(px[best_k])
        if not np.isfinite(entry_px) or entry_px <= 0:
            idx = j
            continue
        out = eval_exit(tape_ctx, size, c, t, entry_px, goal, stop, hold, hi_t)
        if out is None:
            idx = j
            continue
        exit_t, exit_px, reason = out
        trades.append(make_trade(tape_ctx, coin_names, c, t, entry_px, exit_t, exit_px, reason))
        last_buy[c] = t
        nf = exit_t + 1
        if nf > t:
            idx = bisect.bisect_left(times, nf, j, b)
    return trades


def trade_stats(trades):
    if not trades:
        return {
            "trades": 0, "mean_net_pct": 0.0, "median_net_pct": 0.0,
            "win_rate_pct": 0.0, "total_net_usd_1k": 0.0,
            "worst_single_net_pct": 0.0, "worst_single_loss_usd_1k": 0.0,
            "worst_run": 0, "outcomes": {}, "coins": {},
        }
    nets = [float(tr["net_frac"]) for tr in trades]
    pnls = [TICKET * x for x in nets]
    worst_run = 0
    cur = 0
    for x in nets:
        if x <= 0:
            cur += 1
            worst_run = max(worst_run, cur)
        else:
            cur = 0
    coins = {}
    for tr in trades:
        c = tr["coin"]
        d = coins.setdefault(c, {"trades": 0, "net_usd": 0.0, "net_sum_frac": 0.0, "wins": 0})
        d["trades"] += 1
        d["net_usd"] += TICKET * float(tr["net_frac"])
        d["net_sum_frac"] += float(tr["net_frac"])
        if tr["net_frac"] > 0:
            d["wins"] += 1
    return {
        "trades": len(trades),
        "mean_net_pct": round(float(np.mean(nets)) * 100.0, 5),
        "median_net_pct": round(float(np.median(nets)) * 100.0, 5),
        "win_rate_pct": round(100.0 * sum(1 for x in nets if x > 0) / len(nets), 2),
        "total_net_usd_1k": round(float(sum(pnls)), 2),
        "worst_single_net_pct": round(float(min(nets)) * 100.0, 5),
        "worst_single_loss_usd_1k": round(float(min(pnls)), 2),
        "worst_run": int(worst_run),
        "outcomes": dict(collections.Counter(tr["reason"] for tr in trades)),
        "coins": coins,
    }


def stats_from_trades_list(trades):
    s = trade_stats(trades)
    return s


def coin_summary(all_trades):
    coins = {}
    for tr in all_trades:
        c = tr["coin"]
        d = coins.setdefault(c, {
            "trades": 0, "net_usd": 0.0, "net_sum_frac": 0.0, "wins": 0,
        })
        d["trades"] += 1
        d["net_usd"] += TICKET * float(tr["net_frac"])
        d["net_sum_frac"] += float(tr["net_frac"])
        if tr["net_frac"] > 0:
            d["wins"] += 1
    total_net = sum(d["net_usd"] for d in coins.values())
    for c, d in coins.items():
        d["net_usd"] = round(d["net_usd"], 2)
        d["mean_net_pct"] = round(100.0 * d["net_sum_frac"] / d["trades"], 5) if d["trades"] else 0.0
        d["win_rate_pct"] = round(100.0 * d["wins"] / d["trades"], 2) if d["trades"] else 0.0
        d["share_of_total_net_pct"] = round(100.0 * d["net_usd"] / total_net, 2) if total_net > 0 else None
        del d["net_sum_frac"]
        del d["wins"]
    return coins, total_net


def contest_stats_fast(trades, lo_t, hi_t, tier_start, depth_by_coin):
    target = float(tier_start) * 1.12
    floor = float(tier_start) * 0.97
    entries = np.empty(len(trades), dtype=np.int64)
    exits = np.empty(len(trades), dtype=np.int64)
    pnl = np.empty(len(trades), dtype=np.float64)
    worst = np.empty(len(trades), dtype=np.float64)
    for i, tr in enumerate(trades):
        notional = min(float(tier_start), float(depth_by_coin[tr["coin"]]["depth_usd"]))
        entries[i] = int(tr["entry_minute"])
        exits[i] = int(tr["exit_minute"])
        pnl[i] = notional * float(tr["net_frac"])
        worst[i] = notional * float(tr["worst_frac"])
    days_total = int((int(hi_t) - int(lo_t)) // 1440)
    starts = range(0, days_total, START_STEP_DAYS)
    pass_days = []
    floor_n = 0
    no_target_n = 0
    for s in starts:
        sm = int(lo_t) + int(s) * 1440
        i0 = int(np.searchsorted(entries, sm, side="left")) if len(entries) else 0
        n = len(entries) - i0
        if n <= 0:
            no_target_n += 1
            continue
        p = pnl[i0:]
        w = worst[i0:]
        cum = np.cumsum(p)
        bal_after = float(tier_start) + cum
        mark = np.empty(n, dtype=np.float64)
        mark[0] = float(tier_start) + w[0]
        if n > 1:
            mark[1:] = bal_after[:-1] + w[1:]
        mask_open = mark <= floor + 1e-9
        mask_close = bal_after <= floor + 1e-9
        mask_pass = bal_after >= target - 1e-9
        hit = mask_open | mask_close | mask_pass
        if hit.any():
            k = int(np.argmax(hit))
            if mask_open[k] or mask_close[k]:
                floor_n += 1
            else:
                pass_days.append((int(exits[i0 + k]) - sm) / 1440.0)
        else:
            no_target_n += 1
    return {
        "contests_run": len(list(starts)),
        "contests_passed": len(pass_days),
        "pass_rate_pct": round(100.0 * len(pass_days) / len(list(starts)), 2) if days_total > 0 else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 4) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 4) if pass_days else None,
        "best_days_to_pass": round(float(min(pass_days)), 4) if pass_days else None,
        "runs_hitting_floor": int(floor_n),
        "runs_no_target": int(no_target_n),
        "_pass_days": pass_days,
    }


def clean_contest(c):
    return {k: v for k, v in c.items() if not k.startswith("_")}


def simulate_setting_all(settings, remove_zec=False):
    manifest = _W["manifest"]
    window = int(settings["entry"]["window"])
    thr = np.float32(settings["entry"]["threshold"])
    trend = settings["filters"]["trend_5m"]
    hs = int(settings["filters"]["hour_start"])
    hl = int(settings["filters"]["hour_len"])
    cooldown = int(settings["filters"]["cooldown_min"])
    goal = float(settings["exit"]["goal"])
    stop = float(settings["exit"]["stop"])
    hold = int(settings["exit"]["hold_min"])
    all_trades = []
    halves_trades = {}
    halves_stats = {}
    for tk in ("A", "B"):
        meta = manifest["tapes"][tk]
        ctx = get_tape(tk)
        ev = get_events(tk, window)
        mask = ev["score"] >= thr
        if trend == "down":
            mask &= ev["f5"] < 0
        else:
            mask &= ev["f5"] > 0
        if hl < 24:
            mask &= ((ev["hour"].astype(np.int16) - hs) % 24) < hl
        idx = np.flatnonzero(mask)
        times = ev["t"][idx]
        coins = ev["coin"][idx]
        px = ev["px"][idx]
        scores = ev["score"][idx]
        remove_idx = meta["coins"].index("ZECUSD") if (remove_zec and "ZECUSD" in meta["coins"]) else -1
        n = meta["n"]
        mid = meta["mid"]
        for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n)):
            trs = simulate_arrays(
                ctx, meta["size"], times, coins, px, scores, meta["coins"],
                goal, stop, hold, cooldown, lo, hi, remove_idx)
            halves_trades[f"{tk}_{hname}"] = trs
            halves_stats[f"{tk}_{hname}"] = trade_stats(trs)
            all_trades.extend(trs)
    coins, total_net = coin_summary(all_trades)
    overall = trade_stats(all_trades)
    half_means = {k: halves_stats[k]["mean_net_pct"] for k in ("A_H1", "A_H2", "B_H1", "B_H2")}
    positive_halves = {
        k: bool(halves_stats[k]["trades"] > 0 and halves_stats[k]["mean_net_pct"] > 0)
        for k in ("A_H1", "A_H2", "B_H1", "B_H2")
    }
    top_coin = None
    top_net = -1e18
    for c, d in coins.items():
        if d["net_usd"] > top_net:
            top_net = d["net_usd"]
            top_coin = c
    share = (top_net / total_net) if (top_coin is not None and total_net > 0) else 1.0
    pooled_mean = 0.0
    if overall["trades"]:
        pooled_mean = sum(halves_stats[k]["mean_net_pct"] * halves_stats[k]["trades"]
                          for k in halves_stats) / overall["trades"]
    return {
        "halves": {
            k: {kk: halves_stats[k][kk] for kk in (
                "trades", "mean_net_pct", "median_net_pct", "win_rate_pct",
                "total_net_usd_1k", "worst_single_net_pct", "worst_single_loss_usd_1k",
                "worst_run", "outcomes")}
            for k in ("A_H1", "A_H2", "B_H1", "B_H2")
        },
        "halves_trades": halves_trades,
        "all_trades": all_trades,
        "overall": {
            "trades_total": overall["trades"],
            "mean_net_pct": round(float(pooled_mean), 5),
            "win_rate_pct": overall["win_rate_pct"],
            "worst_run": overall["worst_run"],
            "worst_single_net_pct": overall["worst_single_net_pct"],
            "worst_single_loss_usd_1k": overall["worst_single_loss_usd_1k"],
            "total_net_usd_1k": overall["total_net_usd_1k"],
            "outcomes": overall["outcomes"],
        },
        "coins": coins,
        "total_net_usd_1k": total_net,
        "top_coin": top_coin,
        "max_coin_share": float(share),
        "max_coin_share_pct": round(float(share) * 100.0, 2),
        "coin_positive_count": sum(1 for d in coins.values() if d["net_usd"] > 0),
        "positive_halves": positive_halves,
        "half_means_pct": half_means,
        "min_half_mean_net_pct": round(float(min(half_means.values())), 5),
    }


def tier_contest_all(base, depth_by_coin, manifest):
    halves_trades = base["halves_trades"]
    tiers_out = {}
    overall_days = []
    overall_run = 0
    overall_passed = 0
    overall_floor = 0
    overall_no_target = 0
    for tier_key, label, tier_start in TIERS:
        ch = {}
        days = []
        run = passed = floor_n = no_target = 0
        for tk in ("A", "B"):
            meta = manifest["tapes"][tk]
            n = meta["n"]
            mid = meta["mid"]
            for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n)):
                c = contest_stats_fast(halves_trades[f"{tk}_{hname}"], lo, hi,
                                       tier_start, depth_by_coin)
                ch[f"{tk}_{hname}"] = clean_contest(c)
                days.extend(c["_pass_days"])
                run += c["contests_run"]
                passed += c["contests_passed"]
                floor_n += c["runs_hitting_floor"]
                no_target += c["runs_no_target"]
        tiers_out[tier_key] = {
            "label": label, "start_usd": tier_start,
            "contests_run": run, "contests_passed": passed,
            "pass_rate_pct": round(100.0 * passed / run, 2) if run else 0.0,
            "median_days_to_pass": round(float(np.median(days)), 4) if days else None,
            "worst_days_to_pass": round(float(max(days)), 4) if days else None,
            "best_days_to_pass": round(float(min(days)), 4) if days else None,
            "runs_hitting_floor": floor_n, "runs_no_target": no_target,
            "halves": ch,
        }
        overall_days.extend(days)
        overall_run += run
        overall_passed += passed
        overall_floor += floor_n
        overall_no_target += no_target
    overall = {
        "contests_run": overall_run, "contests_passed": overall_passed,
        "pass_rate_pct": round(100.0 * overall_passed / overall_run, 2) if overall_run else 0.0,
        "median_days_to_pass": round(float(np.median(overall_days)), 4) if overall_days else None,
        "worst_days_to_pass": round(float(max(overall_days)), 4) if overall_days else None,
        "best_days_to_pass": round(float(min(overall_days)), 4) if overall_days else None,
        "runs_hitting_floor": overall_floor,
        "runs_no_target": overall_no_target,
    }
    return tiers_out, overall


def evaluate_setting(settings):
    base = simulate_setting_all(settings, remove_zec=False)
    positive_all = all(base["positive_halves"].values())
    unseen_ok = bool(base["halves"]["A_H2"]["trades"] >= MIN_UNSEEN_TRADES
                     and base["halves"]["B_H2"]["trades"] >= MIN_UNSEEN_TRADES)
    coin_ok = bool(base["max_coin_share"] <= MAX_COIN_SHARE + 1e-12
                   and base["top_coin"] is not None)
    first3 = bool(positive_all and unseen_ok and coin_ok)
    result = {
        "id": int(settings["id"]),
        "settings": settings,
        "halves": base["halves"],
        "overall": base["overall"],
        "min_half_mean_net_pct": base["min_half_mean_net_pct"],
        "halves_positive": base["positive_halves"],
        "half_means_pct": base["half_means_pct"],
        "coin_count": len(base["coins"]),
        "coin_positive_count": base["coin_positive_count"],
        "top_coin": base["top_coin"],
        "max_coin_share_pct": base["max_coin_share_pct"],
        "conditions": {
            "positive_all_four_halves": bool(positive_all),
            "unseen_trades_ge_40": bool(unseen_ok),
            "no_coin_above_35pct": bool(coin_ok),
            "all_tiers_have_pass": None,
        },
        "tier_checked": False,
        "kept": False,
    }
    if first3:
        tiers, contest = tier_contest_all(base, _W["manifest"]["depth"], _W["manifest"])
        all_tiers_ok = all(tiers[k]["contests_passed"] >= 1 for k, _, _ in TIERS)
        result["tier_checked"] = True
        result["tiers"] = tiers
        result["contest"] = contest
        result["conditions"]["all_tiers_have_pass"] = bool(all_tiers_ok)
        result["kept"] = bool(all_tiers_ok)
        if all_tiers_ok:
            result["coins"] = base["coins"]
            result["total_net_usd_1k"] = base["total_net_usd_1k"]
            result["half_details"] = base["halves"]
    return result


def eval_chunk(chunk):
    out = []
    for s in chunk:
        out.append(evaluate_setting(s))
    return out


# ── control and final tests ────────────────────────────────────────────────
def control_segment(tape_ctx, size, real_trades, coin_names, goal, stop, hold,
                    cooldown, lo_t, hi_t, rng, valid_times, remove_idx=-1):
    if not real_trades:
        return []
    cand = []
    for tr in real_trades:
        c = int(tr["coin_idx"])
        if c == remove_idx:
            continue
        times = valid_times[c]
        j0 = int(np.searchsorted(times, lo_t, side="left"))
        j1 = int(np.searchsorted(times, hi_t, side="left"))
        if j1 <= j0:
            continue
        pick = int(times[int(rng.integers(j0, j1))])
        cand.append((pick, c))
    cand.sort()
    last_buy = {}
    next_free = -1
    trades = []
    for t, c in cand:
        if t < lo_t or t >= hi_t or t < next_free:
            continue
        if cooldown > 0 and t - last_buy.get(c, -10**9) < cooldown:
            continue
        entry_px = float(tape_ctx["Cf"][c, t])
        if not np.isfinite(entry_px) or entry_px <= 0:
            continue
        out = eval_exit(tape_ctx, size, c, t, entry_px, goal, stop, hold, hi_t)
        if out is None:
            continue
        exit_t, exit_px, reason = out
        trades.append(make_trade(tape_ctx, coin_names, c, t, entry_px, exit_t, exit_px, reason))
        last_buy[c] = t
        next_free = exit_t + 1
    return trades


def run_controls_best(settings, base, n=CONTROL_N):
    manifest = _W["manifest"]
    depth = manifest["depth"]
    window = int(settings["entry"]["window"])
    goal = float(settings["exit"]["goal"])
    stop = float(settings["exit"]["stop"])
    hold = int(settings["exit"]["hold_min"])
    cooldown = int(settings["filters"]["cooldown_min"])
    real = base
    seed = CONTROL_SEED
    mean_nets = [0.0] * n
    passes_all = [0] * n
    contests_all = [0] * n
    pass_days_by_iter = [[] for _ in range(n)]
    half_means = {f"{tk}_{h}": [0.0] * n for tk in ("A", "B") for h in ("H1", "H2")}
    trades_by_iter = [0] * n
    net_frac_sum = [0.0] * n
    worst_runs = [0] * n
    tier_passes = {k: [0] * n for k, _, _ in TIERS}
    tier_contests = {k: [0] * n for k, _, _ in TIERS}
    for i in range(n):
        rng = np.random.default_rng(seed + 2 * i + 1)
        all_net_sum = 0.0
        all_tr_n = 0
        wr = 0
        for tk in ("A", "B"):
            meta = manifest["tapes"][tk]
            ctx = get_tape(tk)
            valid_times = get_valid_times(tk)
            n_min = meta["n"]
            mid = meta["mid"]
            for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n_min)):
                real_trs = real["halves_trades"][f"{tk}_{hname}"]
                ctrl_trs = control_segment(
                    ctx, meta["size"], real_trs, meta["coins"], goal, stop, hold,
                    cooldown, lo, hi, rng, valid_times, remove_idx=-1)
                stats = trade_stats(ctrl_trs)
                half_means[f"{tk}_{hname}"][i] = stats["mean_net_pct"]
                net_s = sum(float(tr["net_frac"]) for tr in ctrl_trs)
                all_net_sum += net_s
                all_tr_n += len(ctrl_trs)
                wr = max(wr, int(stats["worst_run"]))
                for tier_key, _, tier_start in TIERS:
                    c = contest_stats_fast(ctrl_trs, lo, hi, tier_start, depth)
                    tier_passes[tier_key][i] += int(c["contests_passed"])
                    tier_contests[tier_key][i] += int(c["contests_run"])
                    passes_all[i] += int(c["contests_passed"])
                    contests_all[i] += int(c["contests_run"])
                    pass_days_by_iter[i].extend(c["_pass_days"])
        mean_nets[i] = round(100.0 * all_net_sum / all_tr_n, 5) if all_tr_n else 0.0
        trades_by_iter[i] = all_tr_n
        net_frac_sum[i] = all_net_sum
        worst_runs[i] = wr
    real_mean = real["overall"]["mean_net_pct"]
    real_pass_rows = {}
    for tier_key, _, _ in TIERS:
        t = tier_contest_all(real, depth, manifest)[0][tier_key]
        real_pass_rows[tier_key] = t["pass_rate_pct"]
    real_all_rate = tier_contest_all(real, depth, manifest)[1]["pass_rate_pct"]
    ctrl_all_rates = [round(100.0 * passes_all[i] / contests_all[i], 4) if contests_all[i] else 0.0 for i in range(n)]

    def compare(vals, real_val):
        beats = sum(1 for v in vals if v > real_val + 1e-9)
        ties = sum(1 for v in vals if abs(v - real_val) <= 1e-9)
        arr = np.asarray(vals, dtype=np.float64)
        return {
            "real": round(float(real_val), 5),
            "control_min": round(float(arr.min()), 5),
            "control_median": round(float(np.median(arr)), 5),
            "control_mean": round(float(arr.mean()), 5),
            "control_max": round(float(arr.max()), 5),
            "beats_real_count": int(beats),
            "ties_real_count": int(ties),
            "beats_real_pct": round(100.0 * beats / n, 1),
            "beats_or_ties_pct": round(100.0 * (beats + ties) / n, 1),
        }

    per_tier = {}
    for tier_key, label, _ in TIERS:
        vals = [round(100.0 * tier_passes[tier_key][i] / tier_contests[tier_key][i], 4)
                if tier_contests[tier_key][i] else 0.0 for i in range(n)]
        comp = compare(vals, real_pass_rows[tier_key])
        comp["label"] = label
        per_tier[tier_key] = comp
    all_comp = compare(ctrl_all_rates, real_all_rate)
    all_comp["label"] = "All four tiers, both tapes"
    net_comp = compare(mean_nets, real_mean)
    flat_days = [d for ds in pass_days_by_iter for d in ds]
    median_days_by_iter = [float(np.median(ds)) if ds else None for ds in pass_days_by_iter]
    worst_days_by_iter = [float(max(ds)) if ds else None for ds in pass_days_by_iter]
    med_vals = [x for x in median_days_by_iter if x is not None]
    worst_vals = [x for x in worst_days_by_iter if x is not None]
    all_four_positive = sum(1 for i in range(n)
                            if all(half_means[f"{tk}_{h}"][i] > 0
                                   for tk in ("A", "B") for h in ("H1", "H2")))
    return {
        "n": n, "seed": seed,
        "method": "For each tape half, keep one entry per real scheduled trade with the same coin; replace each real entry minute with a uniformly random valid bar minute in that tape half; sort and apply the same one-position, same-coin cooldown, exits and 0.08% round-trip cost. Repeat 200 times with independent seeds.",
        "mean_net_pct": net_comp,
        "pass_rate_all_tiers_pct": all_comp,
        "pass_rate_per_tier_pct": per_tier,
        "control_mean_trades": round(float(np.mean(trades_by_iter)), 2),
        "control_median_trades": round(float(np.median(trades_by_iter)), 2),
        "control_min_trades": int(min(trades_by_iter)),
        "control_max_trades": int(max(trades_by_iter)),
        "real_trades_total": int(real["overall"]["trades_total"]),
        "control_mean_worst_run": round(float(np.mean(worst_runs)), 2),
        "control_median_worst_run": round(float(np.median(worst_runs)), 2),
        "control_max_worst_run": int(max(worst_runs)),
        "real_worst_run": int(real["overall"]["worst_run"]),
        "control_all_four_halves_positive_count": int(all_four_positive),
        "real_all_four_halves_positive": bool(all(real["positive_halves"].values())),
        "control_pooled_pass_days": {
            "count": len(flat_days),
            "median_days": round(float(np.median(flat_days)), 2) if flat_days else None,
            "worst_days": round(float(max(flat_days)), 2) if flat_days else None,
        },
        "control_median_days_to_pass_dist": {
            "min": round(float(min(med_vals)), 2) if med_vals else None,
            "median": round(float(np.median(med_vals)), 2) if med_vals else None,
            "max": round(float(max(med_vals)), 2) if med_vals else None,
        },
        "control_worst_days_to_pass_dist": {
            "min": round(float(min(worst_vals)), 2) if worst_vals else None,
            "median": round(float(np.median(worst_vals)), 2) if worst_vals else None,
            "max": round(float(max(worst_vals)), 2) if worst_vals else None,
        },
    }


def evaluate_full(settings, remove_zec=False):
    base = simulate_setting_all(settings, remove_zec=remove_zec)
    tiers, contest = tier_contest_all(base, _W["manifest"]["depth"], _W["manifest"])
    positive_all = all(base["positive_halves"].values())
    coin_positive = base["coin_positive_count"]
    return {
        "settings": settings,
        "remove_zecusd": bool(remove_zec),
        "halves": base["halves"],
        "overall": base["overall"],
        "min_half_mean_net_pct": base["min_half_mean_net_pct"],
        "half_means_pct": base["half_means_pct"],
        "positive_halves": base["positive_halves"],
        "positive_halves_count": sum(1 for v in base["positive_halves"].values() if v),
        "all_four_halves_positive": bool(positive_all),
        "coins": base["coins"],
        "coin_count": len(base["coins"]),
        "coin_positive_count": coin_positive,
        "top_coin": base["top_coin"],
        "max_coin_share_pct": base["max_coin_share_pct"],
        "tiers": tiers,
        "contest": contest,
        "all_tiers_have_pass": bool(all(tiers[k]["contests_passed"] >= 1 for k, _, _ in TIERS)),
        "_base": base,
    }


# ── sandbox coin matrix seed ───────────────────────────────────────────────
def seed_sandbox_models(kept_sorted, now):
    doc = json.loads(MODELS_SANDBOX.read_text(encoding="utf-8"))
    models = doc.setdefault("models", {})
    for rank, r in enumerate(kept_sorted, 1):
        s = r["settings"]
        desc = describe_setting(s)
        for coin, cr in sorted(r["coins"].items()):
            if cr["trades"] <= 0:
                continue
            model_id = f"neighborhood_2026_12_24_r{rank:02d}_{coin[:-3].lower()}"
            ent = {
                "model_id": model_id,
                "coin": coin,
                "pair": coin[:-3] + "/USD",
                "status": "edge_only_note",
                "active_rule": False,
                "family": "neighborhood_contest_search_2026_12_24",
                "pattern": "momentum",
                "candle": "1m",
                "search_rank": rank,
                "search_setting_id": int(s["id"]),
                "source": OUT_JSON.name,
                "source_report": OUT_MD.name,
                "rule_label": desc,
                "params": {
                    "entry": s["entry"],
                    "filters": s["filters"],
                    "exit": s["exit"],
                    "cost_rt": COST_RT,
                    "ticket_usd": TICKET,
                },
                "per_coin_result": {
                    "trades": int(cr["trades"]),
                    "net_usd": float(cr["net_usd"]),
                    "mean_net_pct": float(cr["mean_net_pct"]),
                    "win_rate_pct": float(cr["win_rate_pct"]),
                    "share_of_total_net_pct": cr["share_of_total_net_pct"],
                },
                "setting_total": {
                    "trades": int(r["overall"]["trades_total"]),
                    "mean_net_pct": float(r["overall"]["mean_net_pct"]),
                    "net_usd": float(r["total_net_usd_1k"]),
                    "worst_run": int(r["overall"]["worst_run"]),
                    "coin_count": int(r["coin_count"]),
                    "coin_positive_count": int(r["coin_positive_count"]),
                    "max_coin_share_pct": float(r["max_coin_share_pct"]),
                },
                "search_qualification": {
                    "positive_halves": [k for k, v in r["halves_positive"].items() if v],
                    "unseen_half_trades": {
                        "A_H2": int(r["halves"]["A_H2"]["trades"]),
                        "B_H2": int(r["halves"]["B_H2"]["trades"]),
                    },
                    "no_coin_above_35pct": bool(r["conditions"]["no_coin_above_35pct"]),
                    "all_tiers_have_pass": bool(r["conditions"]["all_tiers_have_pass"]),
                    "tier_passes": {k: int(r["tiers"][k]["contests_passed"])
                                    for k, _, _ in TIERS},
                },
                "paper_only": True, "sent": False, "phone_push": False,
                "live_config_changed": False, "recorded_at": now,
            }
            existing = models.get(coin) or []
            if isinstance(existing, dict):
                existing = [existing]
            existing = [m for m in existing if m.get("model_id") != model_id]
            existing.append(ent)
            models[coin] = existing
    doc["neighborhood_search_2026_12_24"] = {
        "updated_at": now,
        "source": OUT_JSON.name,
        "source_report": OUT_MD.name,
        "kept_settings_saved": len(kept_sorted),
        "note": "per-coin rows for every kept neighborhood setting recorded as edge_only_note; no active rules",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
    }
    doc["updated_at"] = now
    tmp = MODELS_SANDBOX.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(MODELS_SANDBOX)


def top10_row(r, rank):
    s = r["settings"]
    hs = r["halves"]
    tier_counts = {k: r["tiers"][k]["contests_passed"] for k, _, _ in TIERS}
    tier_runs = {k: r["tiers"][k]["contests_run"] for k, _, _ in TIERS}
    tier_rates = {k: r["tiers"][k]["pass_rate_pct"] for k, _, _ in TIERS}
    return {
        "rank": rank,
        "id": r["id"],
        "rule_label": describe_setting(s),
        "settings": s,
        "trades_A_H1": hs["A_H1"]["trades"],
        "trades_A_H2": hs["A_H2"]["trades"],
        "trades_B_H1": hs["B_H1"]["trades"],
        "trades_B_H2": hs["B_H2"]["trades"],
        "trades_total": r["overall"]["trades_total"],
        "mean_net_pct": r["overall"]["mean_net_pct"],
        "min_half_mean_net_pct": r["min_half_mean_net_pct"],
        "half_means_pct": r["half_means_pct"],
        "win_rate_pct": r["overall"]["win_rate_pct"],
        "worst_run": r["overall"]["worst_run"],
        "worst_single_loss_usd_1k": r["overall"]["worst_single_loss_usd_1k"],
        "total_net_usd_1k": r["total_net_usd_1k"],
        "coins_traded": r["coin_count"],
        "coins_positive": r["coin_positive_count"],
        "top_coin": r["top_coin"],
        "max_coin_share_pct": r["max_coin_share_pct"],
        "tier_passes": tier_counts,
        "tier_contests": tier_runs,
        "tier_pass_rates_pct": tier_rates,
        "contest_passes": r["contest"]["contests_passed"],
        "contest_runs": r["contest"]["contests_run"],
        "pass_rate_pct": r["contest"]["pass_rate_pct"],
        "median_days_to_pass": r["contest"]["median_days_to_pass"],
        "worst_days_to_pass": r["contest"]["worst_days_to_pass"],
    }


def find_prior_winner_validation(manifest, prior_doc):
    """Validate this engine against the prior exact winner output."""
    if not prior_doc:
        return None
    ws = prior_doc.get("rule", {})
    s = {
        "id": -1,
        "entry": {"type": "momentum", "window": int(ws.get("entry_window_min", 24)),
                  "threshold": float(ws.get("entry_threshold_exact", 0.02422))},
        "table": "mom_w24",
        "filters": {
            "avg_1h": "above", "avg_4h": "any", "trend_5m": "down",
            "trend_15m": "any", "hour_start": 9, "hour_len": 12,
            "hour_key": "09-21", "hour_label": "09-21 UTC (12h)",
            "spread_cap_pct": 2.5, "cooldown_min": 15,
        },
        "exit": {"goal": float(ws.get("goal_exact", 0.0453)),
                 "stop": float(ws.get("stop_exact", 0.03098)),
                 "hold_min": int(ws.get("hold_min", 1440))},
    }
    try:
        base = simulate_setting_all(s, remove_zec=False)
        return {
            "trades_total": base["overall"]["trades_total"],
            "mean_net_pct": base["overall"]["mean_net_pct"],
            "worst_run": base["overall"]["worst_run"],
            "half_means_pct": base["half_means_pct"],
        }
    except Exception as exc:
        return {"error": str(exc)}


def report_top10(doc):
    kept = doc["top10"]
    out = []
    out.append("### Top 10 kept settings — exact rules and edge")
    out.append("")
    out.append("| Rank | Exact setting | Trades A H1/H2 | Trades B H1/H2 | Mean net/trade | Weakest half | Worst run | Worst single loss | Coins positive/traded | Top coin share |")
    out.append("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in kept:
        out.append(
            f"| {r['rank']} | {r['rule_label']} | {r['trades_A_H1']}/{r['trades_A_H2']} | "
            f"{r['trades_B_H1']}/{r['trades_B_H2']} | {r['mean_net_pct']:+.3f}% | "
            f"{r['min_half_mean_net_pct']:+.3f}% | {r['worst_run']} | "
            f"${r['worst_single_loss_usd_1k']:,.2f} | "
            f"{r['coins_positive']}/{r['coins_traded']} | "
            f"{r['max_coin_share_pct']:.1f}% ({r['top_coin']}) |"
        )
    out.append("")
    out.append("### Top 10 kept settings — contest passes and days")
    out.append("")
    out.append("| Rank | $1k passes/run | $10k passes/run | $25k passes/run | $100k passes/run | All tiers passes/run | Pass rate | Median days | Worst days |")
    out.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in kept:
        tier = r["tier_passes"]
        run = r["tier_contests"]
        med = "-" if r["median_days_to_pass"] is None else f"{r['median_days_to_pass']:.2f}"
        wor = "-" if r["worst_days_to_pass"] is None else f"{r['worst_days_to_pass']:.2f}"
        out.append(
            f"| {r['rank']} | {tier['t1k']}/{run['t1k']} | {tier['t10k']}/{run['t10k']} | "
            f"{tier['t25k']}/{run['t25k']} | {tier['t100k']}/{run['t100k']} | "
            f"{r['contest_passes']}/{r['contest_runs']} | {r['pass_rate_pct']:.1f}% | "
            f"{med} | {wor} |"
        )
    out.append("")
    return "\n".join(out)


def short_coins(coins, top_n=5):
    rows = sorted(coins.items(), key=lambda kv: kv[1]["net_usd"], reverse=True)
    return ", ".join(
        f"{c} ${d['net_usd']:,.2f} ({d['trades']} trades, {d['share_of_total_net_pct']:.1f}%)"
        for c, d in rows[:top_n])


def write_report(doc):
    L = []
    A = L.append
    A("# Neighborhood search around the contest winner — 2026-12-24")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. "
      "No live rule, config, fee, scanner, cache, DB, racer or push was changed. The live coin matrix was not touched; "
      "only the sandbox copy `sandbox/coin_prediction_models.json` was seeded with edge-only notes.")
    A("")
    A("## Search setup")
    A("")
    A(f"- **{doc['search']['n_settings']}** neighborhood settings (seed {doc['search']['seed']}), one position at a time, entry at signal minute close, long only, 0.08% round-trip cost.")
    A("- Momentum threshold 1.8%-4.5%, window 24m or 60m; price above 1-hour average required; spread <= 2.50%; 5-minute trend down or up; hours 09-21 UTC (09:00-20:59), 12-21 UTC (12:00-20:59), or all hours; cooldown 5-60m; goal +3.00% to +6.00%; stop -2.00% to -3.10%; hold 720-1800m.")
    A("- Contest shape: $1,000 start, pass +12% of start before -3% of start, no time limit. Contest starts every 5th day inside each tape half; days to pass is a speed score only. Position size = min(tier size, measured 5-minute depth), fixed per trade, no compounding. Floor checked on closed balance and worst open mark inside each trade.")
    A("- Both tapes and both halves: Tape A is the 13-coin whole-year tape; Tape B is the newest 15-coin tape from 2026-10-13; each split at midpoint into H1/H2 and each half starts fresh with cooldown reset.")
    A("- Keep conditions (all four required): (1) positive mean net per trade in all four halves; (2) at least 40 trades in both unseen second halves A H2 and B H2; (3) no single coin above 35% of the setting's total net dollars at $1,000; (4) at least one contest pass at every tier: $1,000, $10,000, $25,000, $100,000.")
    A("- Kept settings are ranked by pooled mean net per trade (the original search's edge metric); weakest-half mean net breaks ties. Tier checks were evaluated after the first three conditions.")
    A("")
    A("## Data and validation")
    A("")
    A(f"- Newest settled 1-minute minute: **{doc['data']['t_end_utc']} UTC**.")
    for tk in ("A", "B"):
        tp = doc["data"]["tapes"][tk]
        A(f"- Tape {tk}: {tp['t_start_utc']} -> {tp['t_end_utc']} UTC, {tp['days']:.2f} days, {len(tp['coins'])} coins: {', '.join(tp['coins'])}. Half split minute {tp['mid_minute']} (H1 {tp['halves']['H1']['contests_per_tier']} starts/tier, H2 {tp['halves']['H2']['contests_per_tier']} starts/tier).")
    A("- Read-only sources: `scout_sandbox/race_bars_combined_2026_01_01_now.npz`, `kraken_scout/ohlcv_cache.db` ohlcv1m, `sandbox/sandbox_new_coins_2026_12_22.db`, `scout_sandbox/sandbox.db` depth_hourly, `sequence_2026_12_21/spread_table.json`.")
    val = doc.get("validation_prior_winner")
    if val and "error" not in val:
        A(f"- Engine check on the prior exact winner: {val['trades_total']} trades, mean net {val['mean_net_pct']:+.5f}% per trade, worst run {val['worst_run']}; prior report had 336 trades, mean net +0.42385%, worst run 7.")
    A("")
    A("## Filter counts")
    A("")
    c = doc["criteria_counts"]
    A("| Stage | Settings |")
    A("|---|---:|")
    A(f"| Generated | {c['generated']} |")
    A(f"| Positive on all four halves | {c['positive_all_four_halves']} |")
    A(f"| + at least 40 trades in A H2 and B H2 | {c['positive_and_unseen_trades']} |")
    A(f"| + no single coin above 35% of net | {c['positive_unseen_and_coin_cap']} |")
    A(f"| + a pass at every tier ($1k-$100k) — **kept** | {c['kept']} |")
    A("")
    if c["kept"] == 0:
        A("No setting passed all four conditions. No best kept setting exists to test further.")
        OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
        return
    A("## Top 10 kept settings")
    A("")
    if doc["kept_count"] < 10:
        A(f"Only **{doc['kept_count']}** settings passed all four conditions in this 6,000-setting search; all are listed below.")
        A("")
    A(report_top10(doc))
    A("## Best kept setting — full test, no-ZEC test, controls")
    A("")
    best = doc["best_setting"]
    A(f"Best kept setting (rank 1): **{describe_setting(best['settings'])}**")
    A("")
    A("### Best kept with ZEC and without ZEC")
    A("")
    A("| Version | Trades | Mean net/trade | Win rate | Worst loss run | Worst single loss | Coins positive/traded | Top coin share | Contests passed/run | Pass rate | Median days | Worst days | All 4 halves positive | All tiers have a pass |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for label, blk in (("Best kept (with ZECUSD)", doc["best_with_zec"]),
                       ("Best kept (no ZECUSD)", doc["best_without_zec"])):
        ov = blk["overall"]
        cont = blk["contest"]
        med = "-" if cont["median_days_to_pass"] is None else f"{cont['median_days_to_pass']:.2f}"
        wor = "-" if cont["worst_days_to_pass"] is None else f"{cont['worst_days_to_pass']:.2f}"
        A(f"| {label} | {ov['trades_total']} | {ov['mean_net_pct']:+.3f}% | {ov['win_rate_pct']:.1f}% | "
          f"{ov['worst_run']} | ${ov['worst_single_loss_usd_1k']:,.2f} | "
          f"{blk['coin_positive_count']}/{blk['coin_count']} | {blk['max_coin_share_pct']:.1f}% ({blk['top_coin']}) | "
          f"{cont['contests_passed']}/{cont['contests_run']} | {cont['pass_rate_pct']:.1f}% | "
          f"{med} | {wor} | "
          f"{'yes' if blk['all_four_halves_positive'] else 'no'} | {'yes' if blk['all_tiers_have_pass'] else 'no'} |")
    A("")
    for label, blk in (("With ZECUSD", doc["best_with_zec"]), ("Without ZECUSD", doc["best_without_zec"])):
        A(f"- **{label}** coins (top 5 by net): {short_coins(blk['coins'], 5)}.")
    A("")
    A("### Best kept — per-tier contest results")
    A("")
    A("| Version | Tier | Passes/run | Pass rate | Median days to pass | Worst days to pass |")
    A("|---|---|---:|---:|---:|---:|")
    for label, blk in (("With ZECUSD", doc["best_with_zec"]), ("Without ZECUSD", doc["best_without_zec"])):
        for tier_key, tier_label, _ in TIERS:
            t = blk["tiers"][tier_key]
            med = "-" if t["median_days_to_pass"] is None else f"{t['median_days_to_pass']:.2f}"
            wor = "-" if t["worst_days_to_pass"] is None else f"{t['worst_days_to_pass']:.2f}"
            A(f"| {label} | {tier_label} | {t['contests_passed']}/{t['contests_run']} | "
              f"{t['pass_rate_pct']:.1f}% | {med} | {wor} |")
    A("")
    A("### Best kept — 200 shuffled-entry controls")
    A("")
    ctrl = doc["controls"]
    A(ctrl["method"])
    A("")
    A("| Metric | Real best | Control min | Control median | Control mean | Control max | Beats real | Ties |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    rows = [("Mean net per trade", ctrl["mean_net_pct"]),
            ("Pass rate, all tiers", ctrl["pass_rate_all_tiers_pct"])]
    for tier_key, label, _ in TIERS:
        rows.append((f"Pass rate, {label} tier", ctrl["pass_rate_per_tier_pct"][tier_key]))
    for label, d in rows:
        is_net = label == "Mean net per trade"
        fmt = (lambda x: "-" if x is None else (f"{x:+.5f}%" if is_net else f"{x:.1f}%"))
        A(f"| {label} | {fmt(d['real'])} | {fmt(d['control_min'])} | {fmt(d['control_median'])} | "
          f"{fmt(d['control_mean'])} | {fmt(d['control_max'])} | "
          f"{d['beats_real_count']}/{ctrl['n']} ({d['beats_real_pct']:.1f}%) | "
          f"{d['ties_real_count']}/{ctrl['n']} |")
    A("")
    A(f"- Control trades per shuffle: mean {ctrl['control_mean_trades']:.1f}, median {ctrl['control_median_trades']:.1f}, range {ctrl['control_min_trades']}-{ctrl['control_max_trades']} (real best {ctrl['real_trades_total']}).")
    A(f"- Control worst loss run: mean {ctrl['control_mean_worst_run']:.1f}, median {ctrl['control_median_worst_run']:.1f}, max {ctrl['control_max_worst_run']} (real best {ctrl['real_worst_run']}).")
    A(f"- Control positive on all four halves: {ctrl['control_all_four_halves_positive_count']}/{ctrl['n']} (real best: {'yes' if ctrl['real_all_four_halves_positive'] else 'no'}).")
    A(f"- Control pass days (all passed contests pooled): count {ctrl['control_pooled_pass_days']['count']}, median {ctrl['control_pooled_pass_days']['median_days']} days, worst {ctrl['control_pooled_pass_days']['worst_days']} days.")
    A("")
    A("## Coin matrix seed")
    A("")
    A(f"- Seeded **{doc['coin_matrix_seed']['kept_settings_saved']}** kept settings into `sandbox/coin_prediction_models.json` as `edge_only_note` per-coin records with full settings; the live coin matrix was not touched.")
    A("")
    A("## Plain verdict")
    A("")
    for line in doc["verdict_lines"]:
        A(f"- {line}")
    A("")
    A(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")


def make_verdict(doc):
    lines = []
    c = doc["criteria_counts"]
    lines.append(
        f"Kept settings: {c['kept']} of {c['generated']} passed all four conditions "
        f"({c['positive_all_four_halves']} positive on all four halves; "
        f"{c['positive_and_unseen_trades']} also had >=40 trades on both unseen halves; "
        f"{c['positive_unseen_and_coin_cap']} also had no coin above 35% of net; "
        f"{c['kept']} also passed at every tier)."
    )
    if c["kept"] == 0:
        lines.append("No setting in this neighborhood kept the edge without leaning on one coin.")
        return lines
    b = doc["best_setting"]
    bw = doc["best_with_zec"]
    bn = doc["best_without_zec"]
    ctrl = doc["controls"]
    lines.append(
        f"Best kept setting: {b['rule_label']}. With ZEC: mean net "
        f"{bw['overall']['mean_net_pct']:+.3f}%, pass rate {bw['contest']['pass_rate_pct']:.1f}% "
        f"({bw['contest']['contests_passed']}/{bw['contest']['contests_run']}), worst loss run "
        f"{bw['overall']['worst_run']}, {bw['coin_positive_count']} positive coins of "
        f"{bw['coin_count']} traded, largest coin {bw['top_coin']} at "
        f"{bw['max_coin_share_pct']:.1f}% of net."
    )
    lines.append(
        f"No-ZEC test on that setting: mean net {bn['overall']['mean_net_pct']:+.3f}%, "
        f"pass rate {bn['contest']['pass_rate_pct']:.1f}% "
        f"({bn['contest']['contests_passed']}/{bn['contest']['contests_run']}), median/worst "
        f"days to pass {bn['contest']['median_days_to_pass']}/"
        f"{bn['contest']['worst_days_to_pass']}, worst loss run {bn['overall']['worst_run']}, "
        f"positive halves {bn['positive_halves_count']}/4, all tiers pass "
        f"{'yes' if bn['all_tiers_have_pass'] else 'no'}, "
        f"{bn['coin_positive_count']} positive coins of {bn['coin_count']} traded."
    )
    lines.append(
        f"Control: random entry times beat the best kept setting in "
        f"{ctrl['mean_net_pct']['beats_real_count']}/{ctrl['n']} shuffles on mean net per trade "
        f"and {ctrl['pass_rate_all_tiers_pct']['beats_real_count']}/{ctrl['n']} on all-tier pass rate."
    )
    edge_ok = bool(bn["all_four_halves_positive"] and bn["overall"]["mean_net_pct"] > 0)
    tier_ok = bool(bn["all_tiers_have_pass"])
    if edge_ok and tier_ok and b["max_coin_share_pct"] <= MAX_COIN_SHARE * 100:
        lines.append(
            "Plain verdict: YES. There are kept settings that keep the edge without leaning on one coin, "
            "and the best kept setting stays positive and passes every tier with ZECUSD removed."
        )
    elif edge_ok and b["max_coin_share_pct"] <= MAX_COIN_SHARE * 100:
        lines.append(
            "Plain verdict: YES on the per-trade edge, NO on the full tier shape without ZEC. "
            f"The best kept setting stays positive in all four halves without ZECUSD "
            f"({bn['overall']['mean_net_pct']:+.3f}% per trade, {bn['contest']['pass_rate_pct']:.1f}% pass rate, "
            f"worst loss run {bn['overall']['worst_run']}), and the kept filter never let one coin exceed 35% of net. "
            f"But without ZECUSD the $100,000 tier falls to {bn['tiers']['t100k']['contests_passed']}/"
            f"{bn['tiers']['t100k']['contests_run']} passes and {bn['top_coin']} rises to "
            f"{bn['max_coin_share_pct']:.1f}% of net, so ZECUSD is still needed for the full $1k-$100k tier shape."
        )
    else:
        lines.append(
            "Plain verdict: NO. Some kept settings pass the concentration cap with ZEC present, "
            "but the best kept setting does not keep the edge cleanly after ZECUSD is removed."
        )
    return lines


def main():
    if "--from-json" in sys.argv:
        doc = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        doc["verdict_lines"] = make_verdict(doc)
        OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        write_report(doc)
        print(f"REWROTE {OUT_JSON.name} {OUT_MD.name} from JSON", flush=True)
        for line in doc["verdict_lines"]:
            print("VERDICT:", line, flush=True)
        return
    t0 = time.time()
    work = Path(tempfile.gettempdir()) / "scout_neighborhood_search_2026_12_24"
    work.mkdir(parents=True, exist_ok=True)
    for p in work.rglob("*"):
        if p.is_file():
            try:
                p.unlink()
            except Exception:
                pass
    tt = load_tier_module()
    manifest = prepare_search_files(tt, work)
    settings = make_settings(N_SETTINGS, SEED)
    print(f"generated {len(settings)} settings; workers {WORKERS} ({time.time()-t0:.0f}s)", flush=True)
    _init_worker(manifest)
    prior_doc = None
    if PRIOR_JSON.exists():
        try:
            prior_doc = json.loads(PRIOR_JSON.read_text(encoding="utf-8"))
        except Exception:
            prior_doc = None
    validation = find_prior_winner_validation(manifest, prior_doc)
    print("VALIDATION:", validation, flush=True)
    results = []
    chunk_size = max(1, len(settings) // (WORKERS * 10))
    chunks = [settings[i:i + chunk_size] for i in range(0, len(settings), chunk_size)]
    done = 0
    if WORKERS <= 1:
        _init_worker(manifest)
        for ch in chunks:
            rows = eval_chunk(ch)
            results.extend(rows)
            done += len(rows)
            print(f"  done {done}/{len(settings)} kept {sum(1 for r in results if r['kept'])} ({time.time()-t0:.0f}s)", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=WORKERS, initializer=_init_worker,
                                 initargs=(manifest,)) as ex:
            futs = [ex.submit(eval_chunk, ch) for ch in chunks]
            for fut in as_completed(futs):
                rows = fut.result()
                results.extend(rows)
                done += len(rows)
                if done % max(1, len(settings) // 10) < len(rows):
                    print(f"  done {done}/{len(settings)} kept {sum(1 for r in results if r['kept'])} ({time.time()-t0:.0f}s)", flush=True)
    results.sort(key=lambda r: r["id"])
    positive_all = sum(1 for r in results if r["conditions"]["positive_all_four_halves"])
    pos_unseen = sum(1 for r in results if r["conditions"]["positive_all_four_halves"]
                     and r["conditions"]["unseen_trades_ge_40"])
    pos_unseen_coin = sum(1 for r in results if r["conditions"]["positive_all_four_halves"]
                         and r["conditions"]["unseen_trades_ge_40"]
                         and r["conditions"]["no_coin_above_35pct"])
    kept_raw = [r for r in results if r["kept"]]
    kept_sorted = sorted(kept_raw, key=lambda r: (
        r["overall"]["mean_net_pct"], r["min_half_mean_net_pct"]), reverse=True)
    print(f"done: positive {positive_all}, +unseen {pos_unseen}, +coin {pos_unseen_coin}, kept {len(kept_sorted)} ({time.time()-t0:.0f}s)", flush=True)
    if not kept_sorted:
        print("NO KEPT SETTINGS", flush=True)
        return
    # classify ranks in kept list
    for rank, r in enumerate(kept_sorted, 1):
        r["rank"] = rank
    # best with/without ZEC + controls
    best_r = kept_sorted[0]
    best_full = evaluate_full(best_r["settings"], remove_zec=False)
    best_no_zec = evaluate_full(best_r["settings"], remove_zec=True)
    controls = run_controls_best(best_r["settings"], best_full["_base"], CONTROL_N)
    # prepare report blocks from full evaluated data
    def clean_full(full):
        blk = {k: v for k, v in full.items() if k != "_base"}
        return blk

    best_with_zec = clean_full(best_full)
    best_without_zec = clean_full(best_no_zec)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # seed all kept settings into sandbox coin matrix
    seed_sandbox_models(kept_sorted, now)
    top10 = [top10_row(r, rank) for rank, r in enumerate(kept_sorted[:10], 1)]
    kept_for_json = []
    for r in kept_sorted:
        rr = {k: v for k, v in r.items() if k != "halves_trades"}
        kept_for_json.append(rr)
    doc = {
        "created_at": now,
        "paper_only": True, "read_only_live": True, "live_rule_changed": False,
        "live_matrix_touched": False,
        "search": {
            "n_settings": len(settings), "seed": SEED,
            "ranges": {
                "momentum_pct": [1.8, 4.5], "windows_min": WINDOWS,
                "hours_utc": [hb["label"] for hb in HOUR_BLOCKS],
                "trend_5m": TRENDS, "cooldown_min": [5, 60],
                "goal_pct": [3.0, 6.0], "stop_pct": [-3.1, -2.0],
                "hold_min": [720, 1800], "spread_cap_pct": 2.5,
                "price_above_1h_avg": True,
            },
            "cost_round_trip_pct": COST_RT * 100.0,
            "one_position": True, "long_only": True,
            "rank_metric": "pooled mean net per trade; weakest half mean net tie-break",
            "keep_conditions": {
                "positive_all_four_halves": True,
                "min_trades_both_unseen_halves": MIN_UNSEEN_TRADES,
                "max_single_coin_share_of_total_net_pct": MAX_COIN_SHARE * 100.0,
                "pass_at_every_tier_usd": [1000.0, 10000.0, 25000.0, 100000.0],
                "tier_checked_after_first_three": True,
            },
        },
        "data": {
            "t_end": manifest["t_end"], "t_end_utc": manifest["t_end_utc"],
            "tapes": {
                tk: {
                    "t_start_utc": iso(manifest["tapes"][tk]["t_start"]),
                    "t_end_utc": iso_idx(manifest["tapes"][tk]["t_start"],
                                         manifest["tapes"][tk]["n"] - 1),
                    "minutes": manifest["tapes"][tk]["n"],
                    "days": round(manifest["tapes"][tk]["n"] / 1440.0, 4),
                    "mid_minute": manifest["tapes"][tk]["mid"],
                    "coins": manifest["tapes"][tk]["coins"],
                    "halves": {
                        "H1": {
                            "from_utc": iso(manifest["tapes"][tk]["t_start"]),
                            "to_utc": iso_idx(manifest["tapes"][tk]["t_start"],
                                              manifest["tapes"][tk]["mid"] - 1),
                            "minutes": manifest["tapes"][tk]["mid"],
                            "contests_per_tier": len(range(0, int((manifest["tapes"][tk]["mid"]) // 1440), START_STEP_DAYS)),
                        },
                        "H2": {
                            "from_utc": iso_idx(manifest["tapes"][tk]["t_start"],
                                                manifest["tapes"][tk]["mid"]),
                            "to_utc": iso_idx(manifest["tapes"][tk]["t_start"],
                                              manifest["tapes"][tk]["n"] - 1),
                            "minutes": manifest["tapes"][tk]["n"] - manifest["tapes"][tk]["mid"],
                            "contests_per_tier": len(range(0, int((manifest["tapes"][tk]["n"] - manifest["tapes"][tk]["mid"]) // 1440), START_STEP_DAYS)),
                        },
                    },
                } for tk in ("A", "B")
            },
            "depth_cap": manifest["depth"],
        },
        "validation_prior_winner": validation,
        "criteria_counts": {
            "generated": len(settings),
            "positive_all_four_halves": int(positive_all),
            "positive_and_unseen_trades": int(pos_unseen),
            "positive_unseen_and_coin_cap": int(pos_unseen_coin),
            "kept": int(len(kept_sorted)),
        },
        "kept_count": len(kept_sorted),
        "kept_settings": kept_for_json,
        "top10": top10,
        "best_setting": {
            "rank": 1, "id": best_r["id"],
            "settings": best_r["settings"],
            "rule_label": describe_setting(best_r["settings"]),
            "mean_net_pct": best_r["overall"]["mean_net_pct"],
            "coin_positive_count": best_r["coin_positive_count"],
            "coin_count": best_r["coin_count"],
            "max_coin_share_pct": best_r["max_coin_share_pct"],
        },
        "best_with_zec": best_with_zec,
        "best_without_zec": best_without_zec,
        "controls": controls,
        "coin_matrix_seed": {
            "file": str(MODELS_SANDBOX.relative_to(ROOT.parent)),
            "kept_settings_saved": len(kept_sorted),
            "live_matrix_touched": False,
        },
        "verdict_lines": [],
    }
    doc["verdict_lines"] = make_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    write_report(doc)
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time()-t0:.0f}s)", flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)
    try:
        for p in sorted(work.rglob("*"), reverse=True):
            if p.is_file():
                p.unlink()
            elif p.is_dir():
                p.rmdir()
        work.rmdir()
    except Exception:
        pass


if __name__ == "__main__":
    main()
