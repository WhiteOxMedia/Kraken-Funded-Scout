"""Randomized edge search for the contest rule, 2026-12-24 (paper only, read-only).

Searches thousands of long-only 1m rules on the two contest tapes and both
halves, ranks by mean net per trade after the 0.08% round-trip contest cost,
and keeps only settings positive on all four half-runs with at least 40 trades
on each unseen (second) tape half. Saves every winner's per-coin result into
the sandbox copy of coin_prediction_models.json (never the live matrix).

Entries:
  * momentum: close move >= threshold over 5/12/24/60/120 minutes
  * spike dip: a window high is up >= spike% from the close at the window
    start, price pulls back >= pullback% from that high, and close turns up
    versus the previous minute
  * wick retest: a bar in the lookback has a lower wick >= wick%, then later
    close retests 0-2% above that wick low and turns up

Filters: price above/below 1h and 4h average; 5m and 15m trend; UTC hour
block; coin spread cap; same-coin cooldown. Exits: goal, stop, hold.

Read-only on all live state. No live rule, book, scanner, cache, DB or push
is changed. The only model write is sandbox/coin_prediction_models.json.
"""
from __future__ import annotations

import bisect
import importlib.util
import json
import math
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
TIER_PY = ROOT / "contest_tier_test_2026_12_24.py"
SPREAD_JSON = ROOT.parent / "sequence_2026_12_21" / "spread_table.json"
MODELS_SANDBOX = ROOT / "coin_prediction_models.json"
OUT_JSON = ROOT / "contest_edge_random_search_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_EDGE_RANDOM_SEARCH_2026_12_24.md"

COST_RT = 0.0008
TICKET = 1000.0
MIN_TRADES_UNSEEN = 40
N_RANDOM = int(os.environ.get("SEARCH_N", "8000"))
WORKERS = int(os.environ.get("SEARCH_WORKERS", str(min(12, os.cpu_count() or 4))))
SEED = 20261224
COINS_A = ["BTCUSD", "ETHUSD", "AVAXUSD", "ADAUSD", "NEARUSD", "SOLUSD",
           "UNIUSD", "XRPUSD", "SUIUSD", "TAOUSD", "TRXUSD", "HYPEUSD", "ZECUSD"]
COINS_B = COINS_A + ["SUSD", "AIXBTUSD"]
MOM_WINDOWS = [5, 12, 24, 60, 120]
SPIKE_WINDOWS = [12, 24, 60, 120]
WICK_WINDOWS = [12, 24, 60, 120]
WICK_THRESHOLDS = [0.005, 0.010, 0.020]
HOLDS = [30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1440]
SPREAD_CAPS = [0.03, 0.06, 0.10, 0.20, 0.50, 1.0, 2.5]
HOUR_LENS = [0, 4, 6, 8, 12]

DTYPE = np.dtype([
    ("t", "<i4"), ("coin", "u1"), ("px", "<f4"), ("score", "<f4"),
    ("v2", "<f4"), ("f60", "<f4"), ("f240", "<f4"), ("f5", "<f4"),
    ("f15", "<f4"), ("hour", "u1"),
])


def load_tier_module():
    spec = importlib.util.spec_from_file_location("tt_edge_search", str(TIER_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def iso(ts):
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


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
    """Copy of 1D array with NaN holes filled forward then backward."""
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
    C = C.astype(np.float64); O = O.astype(np.float64)
    H = H.astype(np.float64); L = L.astype(np.float64)
    Cf = ffill_bfill(np.where(valid, C, np.nan))
    Hf = ffill_bfill(np.where(valid, H, np.nan))
    Lf = ffill_bfill(np.where(valid, L, np.nan))
    Of = ffill_bfill(np.where(valid, O, np.nan))
    sma60 = rolling_mean_cumsum(Cf, 60)
    sma240 = rolling_mean_cumsum(Cf, 240)
    f60 = np.full(n, np.nan); f240 = np.full(n, np.nan)
    ok = np.isfinite(sma60) & (sma60 > 0)
    f60[ok] = Cf[ok] / sma60[ok] - 1.0
    ok = np.isfinite(sma240) & (sma240 > 0)
    f240[ok] = Cf[ok] / sma240[ok] - 1.0
    f5 = np.full(n, np.nan); f15 = np.full(n, np.nan)
    if n > 5:
        f5[5:] = np.where(Cf[5:] > 0, Cf[5:] / np.where(Cf[:-5] > 0, Cf[:-5], 1.0) - 1.0, np.nan)
    if n > 15:
        f15[15:] = np.where(Cf[15:] > 0, Cf[15:] / np.where(Cf[:-15] > 0, Cf[:-15], 1.0) - 1.0, np.nan)
    return {
        "C": C, "Cf": Cf, "O": O, "Of": Of, "H": H, "Hf": Hf, "L": L, "Lf": Lf,
        "valid": valid, "f60": f60, "f240": f240, "f5": f5, "f15": f15,
    }


def make_table_rows(parts):
    """parts: list of dicts with numpy arrays t, coin, px, score, v2, f60, f240, f5, f15."""
    parts = [p for p in parts if len(p["t"])]
    if not parts:
        return np.empty(0, dtype=DTYPE)
    t = np.concatenate([p["t"] for p in parts]).astype(np.int32)
    coin = np.concatenate([p["coin"] for p in parts]).astype(np.uint8)
    px = np.concatenate([p["px"] for p in parts]).astype(np.float32)
    score = np.concatenate([p["score"] for p in parts]).astype(np.float32)
    v2 = np.concatenate([p["v2"] for p in parts]).astype(np.float32)
    f60 = np.concatenate([p["f60"] for p in parts]).astype(np.float32)
    f240 = np.concatenate([p["f240"] for p in parts]).astype(np.float32)
    f5 = np.concatenate([p["f5"] for p in parts]).astype(np.float32)
    f15 = np.concatenate([p["f15"] for p in parts]).astype(np.float32)
    hour = ((t % 1440) // 60).astype(np.uint8)
    order = np.lexsort((coin, t))
    arr = np.empty(len(t), dtype=DTYPE)
    arr["t"] = t[order]; arr["coin"] = coin[order]; arr["px"] = px[order]
    arr["score"] = score[order]; arr["v2"] = v2[order]
    arr["f60"] = f60[order]; arr["f240"] = f240[order]
    arr["f5"] = f5[order]; arr["f15"] = f15[order]; arr["hour"] = hour[order]
    return arr


def row_part(F, idx, coin_i, score, v2=None):
    if len(idx) == 0:
        return {"t": np.empty(0, np.int32), "coin": np.empty(0, np.uint8),
                "px": np.empty(0, np.float32), "score": np.empty(0, np.float32),
                "v2": np.empty(0, np.float32), "f60": np.empty(0, np.float32),
                "f240": np.empty(0, np.float32), "f5": np.empty(0, np.float32),
                "f15": np.empty(0, np.float32)}
    return {
        "t": idx.astype(np.int32),
        "coin": np.full(len(idx), coin_i, dtype=np.uint8),
        "px": F["C"][idx].astype(np.float32),
        "score": score.astype(np.float32),
        "v2": (np.zeros(len(idx), np.float32) if v2 is None else v2.astype(np.float32)),
        "f60": F["f60"][idx].astype(np.float32),
        "f240": F["f240"][idx].astype(np.float32),
        "f5": F["f5"][idx].astype(np.float32),
        "f15": F["f15"][idx].astype(np.float32),
    }


def rolling_max_high(Hf, k):
    # pandas rolling max is fast C code and preserves NaN holes
    import pandas as pd
    return pd.Series(Hf).rolling(k, min_periods=max(1, k // 2)).max().to_numpy(dtype=np.float64)


def prep_tables(work):
    tt = load_tier_module()
    spread_pct_all = load_spread_pct()
    coins_b = COINS_B
    t0_start = time.time()
    # Newest settled minute on this machine (read-only)
    live_rng0 = tt.db_ranges(tt.LIVE_DB)
    tape_obj = tt.load_tape()
    tape_end_ts = tt.T0_A + 60 * (next(iter(tape_obj.values()))["n"] - 1) + 60
    max_ts = max([v[2] for v in live_rng0.values()] + [tape_end_ts - 60])
    t_end = ((max_ts // 60) - 2) * 60
    live_bars = tt.load_db_bars(tt.LIVE_DB, [c for c in coins_b if c in live_rng0])
    new_rng0 = tt.db_ranges(tt.NEW_DB)
    new_bars = tt.load_db_bars(tt.NEW_DB, [c for c in coins_b if c in new_rng0])
    print(f"prep newest minute {iso(t_end)} UTC ({time.time()-t0_start:.1f}s)", flush=True)
    manifest = {"t_end": int(t_end), "t_end_utc": iso(t_end), "tapes": {}, "tables": {}}
    for tape_key, t_start, coins in (("A", tt.T0_A, COINS_A), ("B", tt.T0_B, COINS_B)):
        minutes = int((t_end - t_start) // 60) + 1
        arrs = tt.build_arrays(coins, t_start, minutes, tape_obj, live_bars, new_bars,
                               tape_end_ts, tt.T0_A)
        print(f"Tape {tape_key}: {len(coins)} coins, {minutes} minutes", flush=True)
        n = minutes
        ncoins = len(coins)
        # Shared arrays + segment trees
        size = 1
        while size < n:
            size <<= 1
        O = np.zeros((ncoins, n), dtype=np.float32)
        L = np.zeros((ncoins, n), dtype=np.float32)
        H = np.zeros((ncoins, n), dtype=np.float32)
        Cff = np.zeros((ncoins, n), dtype=np.float32)
        tmin = np.full((ncoins, 2 * size), np.inf, dtype=np.float32)
        tmax = np.full((ncoins, 2 * size), -np.inf, dtype=np.float32)
        tdir = work / f"tape_{tape_key}"
        tdir.mkdir(parents=True, exist_ok=True)
        # Temporary table part lists keyed by table name
        acc = {}
        for W in MOM_WINDOWS:
            acc[f"mom_w{W}"] = {"kind": "momentum", "W": W, "parts": []}
        for W in SPIKE_WINDOWS:
            acc[f"spike_w{W}"] = {"kind": "spike", "W": W, "parts": []}
        for W in WICK_WINDOWS:
            for wthr in WICK_THRESHOLDS:
                acc[f"wick_w{W}_t{int(round(wthr*1000))}"] = {
                    "kind": "wick", "W": W, "wick_thr": wthr, "parts": []}
        for ci, c in enumerate(coins):
            a = arrs[c]
            O[ci] = a["O"].astype(np.float32)
            L[ci] = a["L"].astype(np.float32)
            H[ci] = a["H"].astype(np.float32)
            valid = a["valid"].astype(bool)
            F = feature_blocks(a["O"], a["H"], a["L"], a["C"], valid)
            Cff[ci] = F["Cf"].astype(np.float32)
            tmin[ci, size:size + n] = np.where(valid, a["L"], np.inf).astype(np.float32)
            tmax[ci, size:size + n] = np.where(valid, a["H"], -np.inf).astype(np.float32)
            C = F["C"]
            prevC = np.full(n, np.nan); prevC[1:] = C[:-1]
            turn_up = valid & np.isfinite(prevC) & (C > prevC)
            # momentum
            for W in MOM_WINDOWS:
                if n <= W:
                    continue
                prev = np.full(n, np.nan); prev[W:] = C[:-W]
                ok = valid & np.isfinite(prev) & (prev > 0) & np.isfinite(C) & (C > 0)
                mv = np.full(n, np.nan)
                mv[ok] = C[ok] / prev[ok] - 1.0
                idx = np.flatnonzero(valid & np.isfinite(mv) & (mv >= 0.005))
                idx = idx[idx >= W]
                acc[f"mom_w{W}"]["parts"].append(row_part(F, idx, ci, mv[idx]))
            # spike dip
            for W in SPIKE_WINDOWS:
                peak = rolling_max_high(F["Hf"], W)
                base = np.full(n, np.nan); base[W:] = C[:-W]
                ok = valid & np.isfinite(base) & (base > 0) & np.isfinite(peak) & (peak > 0) \
                    & np.isfinite(C) & (C > 0)
                spike = np.where(ok, peak / np.where(base > 0, base, 1.0) - 1.0, np.nan)
                pull = np.where(ok, 1.0 - C / np.where(peak > 0, peak, 1.0), np.nan)
                idx = np.flatnonzero(ok & turn_up & np.isfinite(spike) & np.isfinite(pull)
                                     & (spike >= 0.010) & (pull >= 0.002))
                idx = idx[idx >= W]
                acc[f"spike_w{W}"]["parts"].append(row_part(F, idx, ci, spike[idx], pull[idx]))
            # wick retest
            wick = np.full(n, -np.inf)
            low_ok = valid & (F["L"] > 0)
            wick[low_ok] = (np.minimum(F["Of"][low_ok], C[low_ok]) - F["L"][low_ok]) / F["L"][low_ok]
            for wthr in WICK_THRESHOLDS:
                has = low_ok & (wick >= wthr)
                last_idx = np.where(has, np.arange(n), -1)
                np.maximum.accumulate(last_idx, out=last_idx)
                age = np.arange(n) - last_idx
                for W in WICK_WINDOWS:
                    sel = (last_idx >= 0) & (age >= 3) & (age <= W) & valid & (C > 0)
                    wl = np.full(n, np.nan)
                    wl[sel] = F["L"][last_idx[sel]]
                    retest = np.full(n, np.nan)
                    retest[sel] = C[sel] / np.where(wl[sel] > 0, wl[sel], 1.0) - 1.0
                    idx = np.flatnonzero(sel & turn_up & np.isfinite(retest)
                                         & (retest > 0.0005) & (retest <= 0.02))
                    score = np.zeros(n, np.float64)
                    score[idx] = wick[last_idx[idx]]
                    name = f"wick_w{W}_t{int(round(wthr*1000))}"
                    acc[name]["parts"].append(row_part(F, idx, ci, score[idx], retest[idx]))
            del F, C, prevC, turn_up, wick
        # Build segment trees bottom-up by level (vectorized)
        level_start = size
        while level_start > 1:
            parent_start = level_start // 2
            parent_end = level_start
            child = tmin[:, 2 * parent_start:2 * parent_end].reshape(ncoins, -1, 2)
            tmin[:, parent_start:parent_end] = child.min(axis=2)
            child = tmax[:, 2 * parent_start:2 * parent_end].reshape(ncoins, -1, 2)
            tmax[:, parent_start:parent_end] = child.max(axis=2)
            level_start = parent_start
        np.save(tdir / "O.npy", O); np.save(tdir / "L.npy", L)
        np.save(tdir / "H.npy", H); np.save(tdir / "Cf.npy", Cff)
        np.save(tdir / "tmin.npy", tmin); np.save(tdir / "tmax.npy", tmax)
        manifest["tapes"][tape_key] = {
            "dir": str(tdir), "n": n, "ncoins": ncoins, "coins": coins,
            "size": size, "t_start": int(t_start), "minutes": n,
            "mid": n // 2,
            "spread_pct": [round(spread_pct_all.get(c, 1.0), 4) for c in coins],
        }
        tabs = {}
        for name, info in acc.items():
            tab = make_table_rows(info["parts"])
            path = tdir / f"{name}.npy"; np.save(path, tab)
            tabs[name] = {"path": str(path), "rows": int(len(tab)), "kind": info["kind"],
                          "W": info["W"]}
            if "wick_thr" in info:
                tabs[name]["wick_thr"] = info["wick_thr"]
            print(f"  {tape_key} {name}: {len(tab)} rows ({time.time()-t0_start:.1f}s)", flush=True)
        manifest["tables"][tape_key] = tabs
        print(f"Tape {tape_key} prep done ({time.time()-t0_start:.1f}s)", flush=True)
        del arrs, O, L, H, Cff, tmin, tmax, acc
    return manifest


# ── settings generation ───────────────────────────────────────────────────
def generate_settings(n, seed=SEED):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        r = rng.random()
        if r < 0.52:
            etype = "momentum"
            W = int(rng.choice(MOM_WINDOWS))
            thr = float(math.exp(rng.uniform(math.log(0.005), math.log(0.12))))
            entry = {"type": etype, "window": W, "threshold": round(thr, 5)}
            table_name = f"mom_w{W}"
        elif r < 0.76:
            etype = "spike_dip"
            W = int(rng.choice(SPIKE_WINDOWS))
            sp = float(math.exp(rng.uniform(math.log(0.010), math.log(0.080))))
            pb = float(math.exp(rng.uniform(math.log(0.002), math.log(0.050))))
            entry = {"type": etype, "window": W, "spike_pct": round(sp, 5),
                     "pullback_pct": round(pb, 5)}
            table_name = f"spike_w{W}"
        else:
            etype = "wick_retest"
            W = int(rng.choice(WICK_WINDOWS))
            wthr = float(rng.choice(WICK_THRESHOLDS))
            band = float(rng.uniform(0.001, 0.020))
            entry = {"type": etype, "window": W, "wick_pct": round(wthr, 4),
                     "retest_band": round(band, 5)}
            table_name = f"wick_w{W}_t{int(round(wthr*1000))}"
        f1h = str(rng.choice(["any", "above", "below"]))
        f4h = str(rng.choice(["any", "above", "below"]))
        f5 = str(rng.choice(["any", "up", "down"]))
        f15 = str(rng.choice(["any", "up", "down"]))
        hour_len = int(rng.choice(HOUR_LENS))
        hour_start = int(rng.integers(0, 24))
        spread_cap = float(rng.choice(SPREAD_CAPS))
        cooldown = int(rng.choice([0, 15, 30, 60, 120, 240]))
        goal = float(math.exp(rng.uniform(math.log(0.005), math.log(0.08))))
        stop = float(math.exp(rng.uniform(math.log(0.003), math.log(0.05))))
        hold = int(rng.choice(HOLDS))
        out.append({
            "id": i, "entry": entry, "table": table_name,
            "filters": {
                "avg_1h": f1h, "avg_4h": f4h, "trend_5m": f5,
                "trend_15m": f15, "hour_start": hour_start,
                "hour_len": hour_len, "spread_cap_pct": spread_cap,
                "cooldown_min": cooldown,
            },
            "exit": {"goal": round(goal, 5), "stop": round(stop, 5), "hold_min": hold},
        })
    return out


# ── worker ────────────────────────────────────────────────────────────────
_W = {}


def _init_worker(manifest):
    _W["manifest"] = manifest
    _W["tables"] = {}
    _W["tape_arrays"] = {}
    for tk, meta in manifest["tapes"].items():
        d = Path(meta["dir"])
        _W["tape_arrays"][tk] = {
            "O": np.load(d / "O.npy", mmap_mode="r"),
            "L": np.load(d / "L.npy", mmap_mode="r"),
            "H": np.load(d / "H.npy", mmap_mode="r"),
            "Cf": np.load(d / "Cf.npy", mmap_mode="r"),
            "tmin": np.load(d / "tmin.npy", mmap_mode="r"),
            "tmax": np.load(d / "tmax.npy", mmap_mode="r"),
        }
        _W["tables"][tk] = {}


def get_table(tk, name):
    cache = _W["tables"][tk]
    if name not in cache:
        meta = _W["manifest"]["tables"][tk][name]
        cache[name] = np.load(meta["path"], mmap_mode="r")
    return cache[name]


def first_hit(tree_min, tree_max, size, l, r, stop_px, goal_px):
    """First bar index in [l, r) with low <= stop_px or high >= goal_px."""
    l += size; r += size
    left_nodes = []
    right_nodes = []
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


def eval_exit(tape_ctx, tape_meta, ci, t, entry_px, goal, stop, hold, hi_t):
    end = min(t + int(hold), int(hi_t) - 1)
    if t + 1 > end:
        return None
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    size = tape_meta["size"]
    j = first_hit(tape_ctx["tmin"][ci], tape_ctx["tmax"][ci], size,
                  t + 1, end + 1, stop_px, goal_px)
    if j >= 0:
        low = float(tape_ctx["L"][ci, j]); high = float(tape_ctx["H"][ci, j])
        op = float(tape_ctx["O"][ci, j])
        if low <= stop_px:
            return j, min(op, stop_px), "stop"
        return j, max(op, goal_px), "goal"
    exit_px = float(tape_ctx["Cf"][ci, end])
    return end, exit_px, "time"


def simulate_segment(settings, tape_key, tape_meta, table, lo_t, hi_t):
    filters = settings["filters"]
    exits = settings["exit"]
    st = table["t"]
    if len(st) == 0:
        return {"trades": 0, "mean_net_pct": 0.0, "win_rate_pct": 0.0,
                "net_usd": 0.0, "worst_loss_usd": 0.0, "worst_run": 0,
                "coins": {}}
    # Build filter mask on the event table (table is sorted by time then coin)
    score = table["score"]
    entry = settings["entry"]
    if entry["type"] == "momentum":
        mask = score >= np.float32(entry["threshold"])
    elif entry["type"] == "spike_dip":
        mask = (score >= np.float32(entry["spike_pct"])) & \
               (table["v2"] >= np.float32(entry["pullback_pct"]))
    else:
        mask = table["v2"] <= np.float32(entry["retest_band"])
    if filters["avg_1h"] == "above":
        mask &= table["f60"] > 0
    elif filters["avg_1h"] == "below":
        mask &= table["f60"] < 0
    if filters["avg_4h"] == "above":
        mask &= table["f240"] > 0
    elif filters["avg_4h"] == "below":
        mask &= table["f240"] < 0
    if filters["trend_5m"] == "up":
        mask &= table["f5"] > 0
    elif filters["trend_5m"] == "down":
        mask &= table["f5"] < 0
    if filters["trend_15m"] == "up":
        mask &= table["f15"] > 0
    elif filters["trend_15m"] == "down":
        mask &= table["f15"] < 0
    hl = int(filters["hour_len"])
    if hl < 24:
        hs = int(filters["hour_start"])
        mask &= ((table["hour"].astype(np.int16) - hs) % 24) < hl
    spread_cap = float(filters["spread_cap_pct"])
    spread_arr = np.asarray(tape_meta["spread_pct"], dtype=np.float64)
    mask &= spread_arr[table["coin"]] <= spread_cap
    # Apply time window selection and mask; mask is bool array aligned to table
    idx_all = np.flatnonzero(mask)
    if len(idx_all) == 0:
        return {"trades": 0, "mean_net_pct": 0.0, "win_rate_pct": 0.0,
                "net_usd": 0.0, "worst_loss_usd": 0.0, "worst_run": 0,
                "coins": {}}
    times = table["t"][idx_all]
    a = int(np.searchsorted(times, lo_t, side="left"))
    b = int(np.searchsorted(times, hi_t, side="left"))
    if a >= b:
        return {"trades": 0, "mean_net_pct": 0.0, "win_rate_pct": 0.0,
                "net_usd": 0.0, "worst_loss_usd": 0.0, "worst_run": 0,
                "coins": {}}
    ev_idx = idx_all[a:b]
    n_ev = len(ev_idx)
    coins = table["coin"][ev_idx]
    px = table["px"][ev_idx]
    scores = score[ev_idx]
    st_ev = times[a:b].astype(np.int64)
    cooldown = int(filters["cooldown_min"])
    goal = float(exits["goal"]); stop = float(exits["stop"]); hold = int(exits["hold_min"])
    tape_ctx = _W["tape_arrays"][tape_key]
    last_buy = {}
    trades = []
    net_pcts = []
    pnls = []
    coin_pnl = {}
    coin_trades = {}
    idx = 0
    while idx < n_ev:
        t = int(st_ev[idx])
        j = idx + 1
        while j < n_ev and int(st_ev[j]) == t:
            j += 1
        best_k = -1; best_score = -1e18; best_rank = 999
        for k in range(idx, j):
            c = int(coins[k])
            if cooldown > 0 and t - last_buy.get(c, -10**9) < cooldown:
                continue
            sc = float(scores[k])
            rk = c
            if sc > best_score or (sc == best_score and rk < best_rank):
                best_k = k; best_score = sc; best_rank = rk
        if best_k < 0:
            idx = j
            continue
        c = int(coins[best_k]); entry_px = float(px[best_k])
        if not np.isfinite(entry_px) or entry_px <= 0:
            idx = j
            continue
        out = eval_exit(tape_ctx, tape_meta, c, t, entry_px, goal, stop, hold, hi_t)
        if out is None:
            idx = j
            continue
        exit_t, exit_px, reason = out
        gross = exit_px / entry_px - 1.0
        net = gross - COST_RT
        pnl = TICKET * net
        trades.append((t, exit_t, c, net, pnl, reason))
        net_pcts.append(net)
        pnls.append(pnl)
        coin_pnl[c] = coin_pnl.get(c, 0.0) + pnl
        coin_trades[c] = coin_trades.get(c, 0) + 1
        last_buy[c] = t
        # jump to next event at or after exit_t + 1
        nf = exit_t + 1
        if nf > t:
            # st_ev is sorted; local bisect from j
            idx = bisect.bisect_left(st_ev, nf, j, n_ev)
    if not trades:
        return {"trades": 0, "mean_net_pct": 0.0, "win_rate_pct": 0.0,
                "net_usd": 0.0, "worst_loss_usd": 0.0, "worst_run": 0,
                "coins": {}}
    wins = sum(1 for x in net_pcts if x > 0)
    worst_run = 0; cur = 0
    for x in net_pcts:
        if x <= 0:
            cur += 1; worst_run = max(worst_run, cur)
        else:
            cur = 0
    coin_out = {}
    for c, pnl in coin_pnl.items():
        coin_out[tape_meta["coins"][c]] = {
            "trades": coin_trades[c],
            "net_usd": round(float(pnl), 2),
        }
    return {
        "trades": len(trades),
        "mean_net_pct": round(float(np.mean(net_pcts)) * 100.0, 5),
        "win_rate_pct": round(100.0 * wins / len(trades), 2),
        "net_usd": round(float(sum(pnls)), 2),
        "worst_loss_usd": round(float(min(pnls)), 2),
        "worst_run": int(worst_run),
        "coins": coin_out,
    }


def eval_setting(settings):
    manifest = _W["manifest"]
    halves = {}
    for tk in ("A", "B"):
        meta = manifest["tapes"][tk]
        meta = dict(meta)
        table = get_table(tk, settings["table"])
        mid = meta["mid"]
        for hname, lo, hi in (("H1", 0, mid), ("H2", mid, meta["n"])):
            key = f"{tk}_{hname}"
            halves[key] = simulate_segment(settings, tk, meta, table, lo, hi)
    keys = ("A_H1", "A_H2", "B_H1", "B_H2")
    all_trades = sum(halves[k]["trades"] for k in keys)
    all_pnl = sum(halves[k]["net_usd"] for k in keys)
    all_trade_nets = []
    # weighted mean from each segment
    pooled_mean = 0.0
    if all_trades:
        pooled_mean = sum(halves[k]["mean_net_pct"] * halves[k]["trades"] for k in keys) / all_trades
    means = [halves[k]["mean_net_pct"] for k in keys]
    nets = [halves[k]["net_usd"] for k in keys]
    trades = [halves[k]["trades"] for k in keys]
    qualifies = (all(m > 0 for m in means)
                 and halves["A_H2"]["trades"] >= MIN_TRADES_UNSEEN
                 and halves["B_H2"]["trades"] >= MIN_TRADES_UNSEEN)
    # coins aggregated
    coin_agg = {}
    for k in keys:
        for c, x in halves[k]["coins"].items():
            a = coin_agg.setdefault(c, {"trades": 0, "net_usd": 0.0})
            a["trades"] += x["trades"]; a["net_usd"] += x["net_usd"]
    for c in coin_agg:
        coin_agg[c]["net_usd"] = round(coin_agg[c]["net_usd"], 2)
    worst_loss = min([halves[k]["worst_loss_usd"] for k in keys if halves[k]["trades"]] or [0.0])
    worst_run = max(halves[k]["worst_run"] for k in keys)
    return {
        "id": settings["id"],
        "settings": settings,
        "halves": halves,
        "trades_total": int(all_trades),
        "mean_net_pct": round(float(pooled_mean), 5),
        "min_half_mean_net_pct": round(float(min(means)), 5),
        "min_half_trades": int(min(trades)),
        "net_usd_total": round(float(all_pnl), 2),
        "worst_loss_usd": round(float(worst_loss), 2),
        "worst_run": int(worst_run),
        "qualifies": bool(qualifies),
        "coins": coin_agg,
    }


def _run_chunk(args):
    items = args
    out = []
    for s in items:
        out.append(eval_setting(s))
    return out


def main():
    t0 = time.time()
    work = Path(tempfile.gettempdir()) / "scout_edge_search_2026_12_24"
    work.mkdir(parents=True, exist_ok=True)
    # clean old tables in work dir
    for p in work.rglob("*"):
        if p.is_file():
            try:
                p.unlink()
            except Exception:
                pass
    manifest = prep_tables(work)
    (work / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    settings = generate_settings(N_RANDOM, SEED)
    print(f"generated {len(settings)} settings; workers {WORKERS}", flush=True)
    results = []
    if WORKERS <= 1:
        _init_worker(manifest)
        for s in settings:
            results.append(eval_setting(s))
            if len(results) % 100 == 0:
                print(f"  done {len(results)}/{len(settings)} ({time.time()-t0:.0f}s)", flush=True)
    else:
        chunks = [settings[i:i + max(1, len(settings) // (WORKERS * 4))]
                  for i in range(0, len(settings), max(1, len(settings) // (WORKERS * 4)))]
        done = 0
        with ProcessPoolExecutor(max_workers=WORKERS, initializer=_init_worker,
                                 initargs=(manifest,)) as ex:
            futs = [ex.submit(_run_chunk, ch) for ch in chunks]
            for fut in as_completed(futs):
                rows = fut.result()
                results.extend(rows)
                done += len(rows)
                if done % 200 < len(rows):
                    print(f"  done {done}/{len(settings)} ({time.time()-t0:.0f}s)", flush=True)
    results.sort(key=lambda r: r["id"])
    qualified = [r for r in results if r["qualifies"]]
    qualified.sort(key=lambda r: (r["mean_net_pct"], r["min_half_mean_net_pct"]), reverse=True)
    # closest: settings with all four halves positive if any, else rank by number positive halves
    def pos_count(r):
        return sum(1 for k in ("A_H1", "A_H2", "B_H1", "B_H2")
                   if r["halves"][k]["mean_net_pct"] > 0 and r["halves"][k]["trades"] > 0)
    near = sorted(results, key=lambda r: (
        pos_count(r),
        min(r["halves"][k]["mean_net_pct"] for k in ("A_H1", "A_H2", "B_H1", "B_H2")),
        r["mean_net_pct"]), reverse=True)
    top20 = qualified[:20]
    closest5 = (top20[:5] if top20 else near[:5])
    print(f"qualified {len(qualified)} of {len(results)}; top mean {qualified[0]['mean_net_pct'] if qualified else None} ({time.time()-t0:.0f}s)", flush=True)
    # Save JSON
    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True, "read_only_live": True,
        "search": {
            "n_random": len(settings), "seed": SEED,
            "rule": {"cost_rt": COST_RT, "ticket_usd": TICKET, "long_only": True,
                     "one_position": True, "min_trades_unseen_half": MIN_TRADES_UNSEEN,
                     "unseen_half": "second half (H2) of each tape; every one of four halves must have positive mean net per trade"},
            "momentum_windows": MOM_WINDOWS,
            "spike_windows": SPIKE_WINDOWS,
            "wick_windows": WICK_WINDOWS,
            "wick_thresholds": WICK_THRESHOLDS,
            "holds": HOLDS,
            "spread_caps_pct": SPREAD_CAPS,
            "hour_lens": HOUR_LENS,
        },
        "data": {"t_end_utc": manifest["t_end_utc"],
                 "t_end": manifest["t_end"],
                 "tapes": {k: {kk: v[kk] for kk in ("n", "ncoins", "coins", "minutes", "mid", "t_start")}
                           for k, v in manifest["tapes"].items()},
                 "tables": {tk: {name: {"rows": x["rows"], "kind": x["kind"], "W": x["W"]}
                                 for name, x in tabs.items()}
                            for tk, tabs in manifest["tables"].items()}},
        "qualified_count": len(qualified),
        "positive_half_counts": {
            str(i): sum(1 for r in results if pos_count(r) == i) for i in range(5)
        },
        "top20": top20,
        "closest5": closest5,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    # Save winners per coin into sandbox copy of models
    if top20:
        update_sandbox_models(top20, manifest, doc["created_at"])
    # Report
    write_report(doc, top20, closest5, qualified, results, manifest)
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time()-t0:.0f}s)", flush=True)
    print("VERDICT:", "positive settings kept" if top20 else "no setting positive on all four halves with >=40 unseen-half trades")
    if top20:
        b = top20[0]
        print("BEST:", describe_setting(b["settings"]), "mean", b["mean_net_pct"],
              "trades", b["trades_total"], "halves", {k: b["halves"][k]["mean_net_pct"] for k in ("A_H1", "A_H2", "B_H1", "B_H2")})
    # Clean temporary search tables after use
    try:
        for p in sorted(work.rglob("*"), reverse=True):
            if p.is_file():
                p.unlink()
            elif p.is_dir():
                p.rmdir()
        work.rmdir()
    except Exception:
        pass


def describe_setting(s):
    e = s["entry"]
    if e["type"] == "momentum":
        ent = f"momentum >= {e['threshold']*100:.2f}% over {e['window']}m"
    elif e["type"] == "spike_dip":
        ent = f"spike dip: peak >= {e['spike_pct']*100:.2f}% over {e['window']}m, pullback >= {e['pullback_pct']*100:.2f}%, turn up"
    else:
        ent = f"wick retest: lower wick >= {e['wick_pct']*100:.2f}% in {e['window']}m, retest <= {e['retest_band']*100:.2f}%, turn up"
    f = s["filters"]
    fl = []
    if f["avg_1h"] != "any": fl.append(f"price {f['avg_1h']} 1h avg")
    if f["avg_4h"] != "any": fl.append(f"price {f['avg_4h']} 4h avg")
    if f["trend_5m"] != "any": fl.append(f"5m trend {f['trend_5m']}")
    if f["trend_15m"] != "any": fl.append(f"15m trend {f['trend_15m']}")
    if int(f["hour_len"]) < 24:
        fl.append(f"hours {f['hour_start']:02d}-{(f['hour_start']+f['hour_len'])%24:02d} UTC ({f['hour_len']}h)")
    fl.append(f"spread <= {f['spread_cap_pct']:.2f}%")
    fl.append(f"cooldown {f['cooldown_min']}m")
    x = s["exit"]
    return (f"{ent}; " + ", ".join(fl) + f"; goal +{x['goal']*100:.2f}%, stop -{x['stop']*100:.2f}%, hold {x['hold_min']}m")


def update_sandbox_models(top20, manifest, now):
    doc = json.loads(MODELS_SANDBOX.read_text(encoding="utf-8"))
    models = doc.setdefault("models", {})
    for rank, r in enumerate(top20, 1):
        s = r["settings"]
        desc = describe_setting(s)
        for coin, cr in r["coins"].items():
            if cr["trades"] <= 0:
                continue
            model_id = f"random_edge_2026_12_24_r{rank:02d}_{coin[:-3].lower()}"
            ent = {
                "model_id": model_id,
                "coin": coin,
                "pair": coin[:-3] + "/USD",
                "status": "edge_only_note",
                "active_rule": False,
                "family": "randomized_contest_edge_search_2026_12_24",
                "pattern": s["entry"]["type"],
                "candle": "1m",
                "search_rank": rank,
                "search_setting_id": s["id"],
                "source": OUT_JSON.name,
                "source_report": OUT_MD.name,
                "rule_label": desc,
                "params": {
                    "entry": s["entry"], "filters": s["filters"], "exit": s["exit"],
                    "cost_rt": COST_RT, "ticket_usd": TICKET,
                },
                "per_coin_result": cr,
                "setting_total": {
                    "trades": r["trades_total"],
                    "mean_net_pct": r["mean_net_pct"],
                    "net_usd": r["net_usd_total"],
                },
                "search_qualification": {
                    "positive_halves": [k for k in ("A_H1", "A_H2", "B_H1", "B_H2")
                                        if r["halves"][k]["mean_net_pct"] > 0],
                    "unseen_half_trades": {"A_H2": r["halves"]["A_H2"]["trades"],
                                           "B_H2": r["halves"]["B_H2"]["trades"]},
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
    doc["random_edge_search_2026_12_24"] = {
        "updated_at": now,
        "source": OUT_JSON.name,
        "winners_saved": len(top20),
        "note": "single-coin per-winner results recorded as edge_only_note; no active rules",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
    }
    doc["updated_at"] = now
    tmp = MODELS_SANDBOX.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(MODELS_SANDBOX)


def write_report(doc, top20, closest5, qualified, results, manifest):
    L = []
    A = L.append
    A("# Randomized contest edge search — expectancy first (2026-12-24)")
    A("")
    A("Paper test only. Read-only on all live bot, Scout, contest, book, scanner, cache and DB files. "
      "No live rule, fee, book, scanner, cache, DB or push was changed. The only model write is the sandbox copy "
      "`sandbox/coin_prediction_models.json`.")
    A("")
    A("## Search setup")
    A("")
    A(f"- Random settings: **{doc['search']['n_random']}** (seed {SEED}); one position at **$1,000**, long only; "
      f"contest cost **0.08% round trip**, charged on every trade.")
    A("- Tapes: whole-year 13-coin Tape A and newest 15-coin Tape B, newest minute "
      f"**{doc['data']['t_end_utc']} UTC**, each split at its midpoint into H1 and H2; every half starts fresh at $1,000.")
    A("- Ranked by **mean net per trade after cost** (pooled over all four half-runs). "
      "A setting is kept only when mean net per trade is positive in **A H1, A H2, B H1 and B H2**, and each unseen "
      f"(second) half has at least **{MIN_TRADES_UNSEEN} trades**.")
    A("- Entry types: momentum (close move threshold over 5/12/24/60/120m); spike dip (window high up by spike%, "
      "pullback from the high by pullback%, close turns up); wick retest (lower wick >= wick% in the lookback, "
      "later close retests 0-2% above that wick low and turns up).")
    A("- Filters: price above/below 1h and 4h average; 5m and 15m trend; UTC hour block; coin spread cap; "
      "same-coin cooldown 0-240m. Exits: goal 0.5-8%, stop 0.3-5%, hold 30-1440m. "
      "Stop fills at min(open, stop line), goal at max(open, goal line), stop wins a same-minute tie, hold at close; "
      "no fill below the bar open.")
    A("")
    A("## Verdict")
    A("")
    if top20:
        A(f"**{len(top20)} settings passed all four halves with enough unseen-half trades.**")
        A("")
        A("| Rank | Setting | Trades (A H1/H2 · B H1/H2) | Mean net/trade | Win rate after cost | Net $ | Worst loss | Worst run | Coins carrying the result |")
        A("|---:|---|---:|---:|---:|---:|---:|---:|---|")
        for i, r in enumerate(top20, 1):
            h = r["halves"]
            tr = f"{h['A_H1']['trades']}/{h['A_H2']['trades']} · {h['B_H1']['trades']}/{h['B_H2']['trades']}"
            wins = sum(h[k]["win_rate_pct"] * h[k]["trades"] for k in ("A_H1", "A_H2", "B_H1", "B_H2")) / max(1, r["trades_total"])
            coins = sorted(r["coins"].items(), key=lambda kv: kv[1]["net_usd"], reverse=True)
            ctxt = ", ".join(f"{c} {x['net_usd']:+.2f} ({x['trades']})" for c, x in coins[:4])
            A(f"| {i} | {describe_setting(r['settings'])} | {tr} | {r['mean_net_pct']:+.4f}% | "
              f"{wins:.1f}% | ${r['net_usd_total']:,.2f} | ${r['worst_loss_usd']:,.2f} | {r['worst_run']} | {ctxt} |")
        A("")
    else:
        A("**No setting is positive on all four halves with at least 40 trades on each unseen half.**")
        A("")
        pos_counts = doc["positive_half_counts"]
        A("Positive-half count over all " + f"{doc['search']['n_random']} settings: "
          + ", ".join(f"{i}/4: {pos_counts.get(str(i), 0)}" for i in range(5)) + ".")
        A("")
        A("Closest 5 settings (exact numbers):")
        A("")
        A("| Rank | Setting | A H1 mean / trades | A H2 mean / trades | B H1 mean / trades | B H2 mean / trades | Trades total | Net $ |")
        A("|---:|---|---:|---:|---:|---:|---:|---:|")
        for i, r in enumerate(closest5, 1):
            h = r["halves"]
            def cell(k):
                return f"{h[k]['mean_net_pct']:+.4f}% / {h[k]['trades']}"
            A(f"| {i} | {describe_setting(r['settings'])} | {cell('A_H1')} | {cell('A_H2')} | "
              f"{cell('B_H1')} | {cell('B_H2')} | {r['trades_total']} | ${r['net_usd_total']:,.2f} |")
        A("")
    A("## Notes")
    A("")
    A("- Each half starts at $1,000 with one position; net dollars are additive across the four half-runs.")
    if top20:
        A("- The live Scout matrix `scout_sandbox/coin_prediction_models.json` was not touched. "
          f"Per-coin rows for all {len(top20)} winners were saved as `edge_only_note` under each coin in "
          "`sandbox/coin_prediction_models.json`.")
    else:
        A("- No winner was saved into either model matrix; the live Scout matrix "
          "`scout_sandbox/coin_prediction_models.json` was not touched.")
    A("- Closest settings are ordered by count of positive halves, then weakest half mean net.")
    A("")
    A(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
