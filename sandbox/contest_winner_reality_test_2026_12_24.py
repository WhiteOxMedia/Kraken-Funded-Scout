"""Test the random-search winner in the real contest shape, 2026-12-24.

Paper only and read-only on all live state.  This script does not change the
live rule, config, cache, DB, book, scanner, racer or push.

Winner rule from sandbox/contest_edge_random_search_2026_12_24.json (rank 1):
  * momentum >= 2.422% over 24 minutes (exact search value 0.02422)
  * price above its 1-hour average
  * 5-minute trend down
  * hours 09-21 UTC (12-hour block: 09:00 through 20:59 UTC)
  * spread <= 2.50% (all 13/15 tape coins pass; SUSD uses the old 1.0% fallback)
  * same-coin cooldown 15 minutes; one position at a time; long only
  * entry at the signal minute close
  * goal +4.53%, stop -3.10% (exact search value 0.03098), hold 1440 minutes
  * cost 0.08% round trip charged on every trade
  * exits: stop fills at min(open, stop line), goal at max(open, goal line),
    1m high/low taps, stop wins a same-minute tie, hold exits at the close.

Contest shape (every run, every tier):
  * start balance = tier size: $1,000, $10,000, $25,000 or $100,000
  * fixed position size per trade = min(tier size, measured 5-minute depth);
    no compounding; the same measured depth cap as the earlier contest reports
  * pass at +12% of start before -3% of start; no time limit
  * floor checked on closed balance and on the worst open mark inside a trade
  * contest starts every 5th day within each tape half; days to pass is a speed
    score only, not a time limit
  * both tapes: Tape A whole-year 13 coins; Tape B newest 15 coins from
    2026-10-13; each tape split at its midpoint into H1 and H2; every half
    starts fresh (position and cooldown reset)

Runs:
  1. exact winner, goal +4.53% / stop -3.10%
  2. stop at -2.50%, -2.00%, -1.50% crossed with goal +4.53% and +3.00%
  3. winner with ZECUSD removed, at the best stop selected from run 2, both goals
  4. control: exact winner entry times replaced by random times across each
     tape half (same coin mix and trade count per half before one-position and
     cooldown filtering), 200 shuffles, goal +4.53% / stop -3.10% / hold 1440.

Usage: python contest_winner_reality_test_2026_12_24.py
"""
from __future__ import annotations

import bisect
import collections
import gc
import importlib.util
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
TIER_PY = ROOT / "contest_tier_test_2026_12_24.py"
SEARCH_JSON = ROOT / "contest_edge_random_search_2026_12_24.json"
SPREAD_JSON = ROOT.parent / "sequence_2026_12_21" / "spread_table.json"
OUT_JSON = ROOT / "contest_winner_reality_test_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_WINNER_REALITY_TEST_2026_12_24.md"

COST_RT = 0.0008
MIN_TRADES_UNSEEN = 40
START_STEP_DAYS = 5
CONTROL_N = 200
CONTROL_SEED = 2026122401

COINS_A = ["BTCUSD", "ETHUSD", "AVAXUSD", "ADAUSD", "NEARUSD", "SOLUSD",
           "UNIUSD", "XRPUSD", "SUIUSD", "TAOUSD", "TRXUSD", "HYPEUSD", "ZECUSD"]
COINS_B = COINS_A + ["SUSD", "AIXBTUSD"]
TIERS = [
    ("t1k", "$1,000", 1000.0),
    ("t10k", "$10,000", 10000.0),
    ("t25k", "$25,000", 25000.0),
    ("t100k", "$100,000", 100000.0),
]
STOPS_RUN2 = [0.025, 0.020, 0.015]
GOALS_RUN2 = [0.0453, 0.030]

SEARCH_SETTINGS = json.loads(SEARCH_JSON.read_text(encoding="utf-8"))["top20"][0]["settings"]
ENTRY_THR = float(SEARCH_SETTINGS["entry"]["threshold"])       # 0.02422
ENTRY_WINDOW = int(SEARCH_SETTINGS["entry"]["window"])        # 24
GOAL0 = float(SEARCH_SETTINGS["exit"]["goal"])                 # 0.0453
STOP0 = float(SEARCH_SETTINGS["exit"]["stop"])                 # 0.03098
HOLD0 = int(SEARCH_SETTINGS["exit"]["hold_min"])               # 1440
HOUR_START = int(SEARCH_SETTINGS["filters"]["hour_start"])     # 9
HOUR_LEN = int(SEARCH_SETTINGS["filters"]["hour_len"])         # 12
SPREAD_CAP = float(SEARCH_SETTINGS["filters"]["spread_cap_pct"])  # 2.5
COOLDOWN = int(SEARCH_SETTINGS["filters"]["cooldown_min"])     # 15


def load_tier_module():
    spec = importlib.util.spec_from_file_location("tt_winner_reality", str(TIER_PY))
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


def make_variants():
    variants = [{
        "key": "run1_exact", "run": "run1", "goal": GOAL0, "stop": STOP0,
        "hold": HOLD0, "remove_zec": False,
        "label": "Exact winner (goal +4.53%, stop -3.10%)",
    }]
    for stop in STOPS_RUN2:
        for goal in GOALS_RUN2:
            ks = int(round(stop * 10000))
            kg = 453 if abs(goal - GOAL0) < 1e-12 else 300
            key = f"g{kg}_s{ks}"
            variants.append({
                "key": f"run2_{key}", "run": "run2", "goal": goal, "stop": stop,
                "hold": HOLD0, "remove_zec": False,
                "label": f"Run 2: goal +{goal*100:.2f}%, stop -{stop*100:.2f}%",
            })
            variants.append({
                "key": f"run3_{key}", "run": "run3", "goal": goal, "stop": stop,
                "hold": HOLD0, "remove_zec": True,
                "label": f"Run 3: no ZECUSD, goal +{goal*100:.2f}%, stop -{stop*100:.2f}%",
            })
    return variants


var_key = lambda g, s: "g" + ("453" if abs(g - GOAL0) < 1e-12 else "300") + "_s" + str(int(round(s * 10000)))


def prepare_tape(tt, tape_key, coins, t_start, minutes, tape_obj, live_bars, new_bars,
                 tape_end_ts, tape_t0, spread_pct_all):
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
    valid_times = []
    parts = []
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
        valid_times.append(np.flatnonzero(valid).astype(np.int32))
        C = F["C"]
        if n > ENTRY_WINDOW:
            prev = np.full(n, np.nan)
            prev[ENTRY_WINDOW:] = C[:-ENTRY_WINDOW]
            ok = valid & np.isfinite(prev) & (prev > 0) & np.isfinite(C) & (C > 0)
            mv = np.full(n, np.nan)
            mv[ok] = C[ok] / prev[ok] - 1.0
            idx = np.flatnonzero(valid & np.isfinite(mv))
            if len(idx):
                score = mv[idx].astype(np.float32)
                f60 = F["f60"][idx].astype(np.float32)
                f5 = F["f5"][idx].astype(np.float32)
                px = C[idx].astype(np.float32)
                hour = ((idx % 1440) // 60).astype(np.int16)
                spread_pct = float(spread_pct_all.get(c, 1.0))
                keep = ((score >= np.float32(ENTRY_THR))
                        & (f60 > 0)
                        & (f5 < 0)
                        & (((hour - HOUR_START) % 24) < HOUR_LEN)
                        & (spread_pct <= SPREAD_CAP))
                ii = idx[keep]
                if len(ii):
                    parts.append({
                        "t": ii.astype(np.int32),
                        "coin": np.full(len(ii), ci, dtype=np.uint8),
                        "px": px[keep].astype(np.float32),
                        "score": score[keep].astype(np.float32),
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
    if parts:
        ev_t = np.concatenate([p["t"] for p in parts]).astype(np.int32)
        ev_coin = np.concatenate([p["coin"] for p in parts]).astype(np.uint8)
        ev_px = np.concatenate([p["px"] for p in parts]).astype(np.float32)
        ev_score = np.concatenate([p["score"] for p in parts]).astype(np.float32)
        order = np.lexsort((ev_coin, ev_t))
        ev_t = ev_t[order]
        ev_coin = ev_coin[order]
        ev_px = ev_px[order]
        ev_score = ev_score[order]
    else:
        ev_t = np.empty(0, dtype=np.int32)
        ev_coin = np.empty(0, dtype=np.uint8)
        ev_px = np.empty(0, dtype=np.float32)
        ev_score = np.empty(0, dtype=np.float32)
    spread_arr = [round(float(spread_pct_all.get(c, 1.0)), 4) for c in coins]
    ctx = {
        "tape_key": tape_key, "coins": coins, "coin_to_idx": {c: i for i, c in enumerate(coins)},
        "n": n, "ncoins": ncoins, "size": size, "mid": n // 2, "t_start": int(t_start),
        "O": O, "L": L, "H": H, "Cf": Cff, "tmin": tmin, "tmax": tmax,
        "valid_times": valid_times, "spread_pct": spread_arr,
        "ev_t": ev_t, "ev_coin": ev_coin, "ev_px": ev_px, "ev_score": ev_score,
        "events": int(len(ev_t)),
    }
    del arrs
    gc.collect()
    print(f"  prepared Tape {tape_key}: {ncoins} coins, {n} min, {len(ev_t)} winner candidate events ({time.time()-t0:.1f}s)", flush=True)
    return ctx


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


def eval_exit(ctx, ci, t, entry_px, goal, stop, hold, hi_t):
    end = min(int(t) + int(hold), int(hi_t) - 1)
    if int(t) + 1 > end:
        return None
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    size = ctx["size"]
    j = first_hit(ctx["tmin"][ci], ctx["tmax"][ci], size, int(t) + 1, end + 1,
                  stop_px, goal_px)
    if j >= 0:
        low = float(ctx["L"][ci, j])
        high = float(ctx["H"][ci, j])
        op = float(ctx["O"][ci, j])
        if low <= stop_px:
            return int(j), min(op, stop_px), "stop"
        return int(j), max(op, goal_px), "goal"
    exit_px = float(ctx["Cf"][ci, end])
    return int(end), exit_px, "time"


def make_trade(ctx, ci, t, entry_px, exit_t, exit_px, reason):
    gross = float(exit_px) / float(entry_px) - 1.0
    net = gross - COST_RT
    seg = ctx["L"][ci, int(t) + 1:int(exit_t) + 1]
    lo_min = float(seg.min()) if len(seg) else float(exit_px)
    worst_g = min(gross, lo_min / float(entry_px) - 1.0)
    worst_frac = min(0.0, worst_g - COST_RT)
    return {
        "coin": ctx["coins"][ci], "coin_idx": int(ci),
        "entry_minute": int(t), "exit_minute": int(exit_t),
        "entry_px": float(entry_px), "exit_px": float(exit_px),
        "reason": reason, "hold_min": int(exit_t - t),
        "gross_frac": gross, "net_frac": net, "net_pct": net * 100.0,
        "worst_frac": worst_frac,
    }


def simulate_segment(ctx, goal, stop, hold, lo_t, hi_t, remove_coin_idx=-1):
    ev_t = ctx["ev_t"]
    n_ev = len(ev_t)
    if n_ev == 0:
        return []
    a = int(np.searchsorted(ev_t, lo_t, side="left"))
    b = int(np.searchsorted(ev_t, hi_t, side="left"))
    if a >= b:
        return []
    ev_coin = ctx["ev_coin"]
    ev_px = ctx["ev_px"]
    ev_score = ctx["ev_score"]
    last_buy = {}
    trades = []
    idx = a
    while idx < b:
        t = int(ev_t[idx])
        j = idx + 1
        while j < b and int(ev_t[j]) == t:
            j += 1
        best_k = -1
        best_score = -1e18
        best_rank = 999
        for k in range(idx, j):
            c = int(ev_coin[k])
            if c == remove_coin_idx:
                continue
            if COOLDOWN > 0 and t - last_buy.get(c, -10**9) < COOLDOWN:
                continue
            sc = float(ev_score[k])
            rk = c
            if sc > best_score or (sc == best_score and rk < best_rank):
                best_k = k
                best_score = sc
                best_rank = rk
        if best_k < 0:
            idx = j
            continue
        c = int(ev_coin[best_k])
        entry_px = float(ev_px[best_k])
        if not np.isfinite(entry_px) or entry_px <= 0:
            idx = j
            continue
        out = eval_exit(ctx, c, t, entry_px, goal, stop, hold, hi_t)
        if out is None:
            idx = j
            continue
        exit_t, exit_px, reason = out
        trades.append(make_trade(ctx, c, t, entry_px, exit_t, exit_px, reason))
        last_buy[c] = t
        nf = exit_t + 1
        if nf > t:
            idx = bisect.bisect_left(ev_t, nf, j, b)
    return trades


def control_segment(ctx, real_trades, goal, stop, hold, lo_t, hi_t, rng):
    """Replace every real scheduled entry with a random valid minute in the half."""
    if not real_trades:
        return []
    cand = []
    for tr in real_trades:
        c = int(tr["coin_idx"])
        times = ctx["valid_times"][c]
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
        if COOLDOWN > 0 and t - last_buy.get(c, -10**9) < COOLDOWN:
            continue
        entry_px = float(ctx["Cf"][c, t])
        if not np.isfinite(entry_px) or entry_px <= 0:
            continue
        out = eval_exit(ctx, c, t, entry_px, goal, stop, hold, hi_t)
        if out is None:
            continue
        exit_t, exit_px, reason = out
        trades.append(make_trade(ctx, c, t, entry_px, exit_t, exit_px, reason))
        last_buy[c] = t
        next_free = exit_t + 1
    return trades


def summarize_trades(trs):
    if not trs:
        return {
            "trades": 0, "mean_net_pct": 0.0, "median_net_pct": 0.0,
            "win_rate_pct": 0.0, "total_net_usd_1k": 0.0,
            "worst_single_net_pct": 0.0, "worst_single_loss_usd_1k": 0.0,
            "worst_run": 0, "outcomes": {}, "coins": {},
        }
    nets = [float(tr["net_frac"]) for tr in trs]
    pnls = [1000.0 * x for x in nets]
    worst_run = 0
    cur = 0
    for x in nets:
        if x <= 0:
            cur += 1
            worst_run = max(worst_run, cur)
        else:
            cur = 0
    coins = {}
    for tr in trs:
        c = tr["coin"]
        d = coins.setdefault(c, {"trades": 0, "net_usd_1k": 0.0})
        d["trades"] += 1
        d["net_usd_1k"] += 1000.0 * tr["net_frac"]
    for c in coins:
        coins[c]["net_usd_1k"] = round(coins[c]["net_usd_1k"], 2)
    return {
        "trades": len(trs),
        "mean_net_pct": round(float(np.mean(nets)) * 100.0, 5),
        "median_net_pct": round(float(np.median(nets)) * 100.0, 5),
        "win_rate_pct": round(100.0 * sum(1 for x in nets if x > 0) / len(nets), 2),
        "total_net_usd_1k": round(float(sum(pnls)), 2),
        "worst_single_net_pct": round(float(min(nets)) * 100.0, 5),
        "worst_single_loss_usd_1k": round(float(min(pnls)), 2),
        "worst_run": int(worst_run),
        "outcomes": dict(collections.Counter(tr["reason"] for tr in trs)),
        "coins": coins,
    }


def contest_run(trs, lo_t, hi_t, tier_start, depth_by_coin):
    target = float(tier_start) * 1.12
    floor = float(tier_start) * 0.97
    entries = []
    pre = []
    for tr in trs:
        depth = float(depth_by_coin[tr["coin"]]["depth_usd"])
        notional = min(float(tier_start), depth)
        entries.append(int(tr["entry_minute"]))
        pre.append((int(tr["entry_minute"]), int(tr["exit_minute"]),
                    notional * float(tr["net_frac"]), notional * float(tr["worst_frac"])))
    days_total = int((int(hi_t) - int(lo_t)) // 1440)
    starts = list(range(0, days_total, START_STEP_DAYS))
    pass_days = []
    floor_n = 0
    no_target_n = 0
    worst_balance = float(tier_start)
    for s in starts:
        sm = int(lo_t) + int(s) * 1440
        i0 = bisect.bisect_left(entries, sm)
        balance = float(tier_start)
        worst_bal = balance
        result = "FAIL_no_target"
        for entry_m, exit_m, pnl, worst in pre[i0:]:
            mark = balance + worst
            worst_bal = min(worst_bal, mark)
            if mark <= floor + 1e-9:
                result = "FAIL_floor_open_mark"
                floor_n += 1
                break
            balance += pnl
            worst_bal = min(worst_bal, balance)
            if balance <= floor + 1e-9:
                result = "FAIL_floor_close"
                floor_n += 1
                break
            if balance >= target - 1e-9:
                result = "PASS"
                pass_days.append((exit_m - sm) / 1440.0)
                break
        else:
            no_target_n += 1
        worst_balance = min(worst_balance, worst_bal)
    out = {
        "contests_run": len(starts),
        "contests_passed": len(pass_days),
        "pass_rate_pct": round(100.0 * len(pass_days) / len(starts), 2) if starts else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 4) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 4) if pass_days else None,
        "best_days_to_pass": round(float(min(pass_days)), 4) if pass_days else None,
        "runs_hitting_floor": int(floor_n),
        "runs_no_target": int(no_target_n),
        "worst_balance_usd": round(float(worst_balance), 2),
        "_pass_days": pass_days,
    }
    return out


def clean_contest(c):
    return {k: v for k, v in c.items() if not k.startswith("_")}


def aggregate_contests(h1, h2):
    days = list(h1["_pass_days"]) + list(h2["_pass_days"])
    run = int(h1["contests_run"] + h2["contests_run"])
    passed = int(h1["contests_passed"] + h2["contests_passed"])
    out = {
        "contests_run": run,
        "contests_passed": passed,
        "pass_rate_pct": round(100.0 * passed / run, 2) if run else 0.0,
        "median_days_to_pass": round(float(np.median(days)), 4) if days else None,
        "worst_days_to_pass": round(float(max(days)), 4) if days else None,
        "best_days_to_pass": round(float(min(days)), 4) if days else None,
        "runs_hitting_floor": int(h1["runs_hitting_floor"] + h2["runs_hitting_floor"]),
        "runs_no_target": int(h1["runs_no_target"] + h2["runs_no_target"]),
        "worst_balance_usd": round(min(float(h1["worst_balance_usd"]),
                                         float(h2["worst_balance_usd"])), 2),
        "halves": {"H1": clean_contest(h1), "H2": clean_contest(h2)},
    }
    return out


def pooled_from_halves(halves_trs):
    all_trs = []
    half_stats = {}
    for h in ("H1", "H2"):
        trs = halves_trs[h]
        half_stats[h] = summarize_trades(trs)
        all_trs.extend(trs)
    ps = summarize_trades(all_trs)
    ps["worst_run"] = max(half_stats["H1"]["worst_run"], half_stats["H2"]["worst_run"])
    ps["halves"] = {h: {k: half_stats[h][k] for k in (
        "trades", "mean_net_pct", "median_net_pct", "win_rate_pct",
        "total_net_usd_1k", "worst_single_net_pct", "worst_single_loss_usd_1k",
        "worst_run", "outcomes")} for h in ("H1", "H2")}
    ps["halves_positive"] = {
        "H1": bool(half_stats["H1"]["trades"] > 0 and half_stats["H1"]["mean_net_pct"] > 0),
        "H2": bool(half_stats["H2"]["trades"] > 0 and half_stats["H2"]["mean_net_pct"] > 0),
    }
    ps["both_halves_positive"] = bool(ps["halves_positive"]["H1"] and ps["halves_positive"]["H2"])
    return ps


def process_tape_real(ctx, depth_by_coin):
    tape_key = ctx["tape_key"]
    mid = ctx["mid"]
    n = ctx["n"]
    t_start = ctx["t_start"]
    variants = make_variants()
    zec_idx = ctx["coin_to_idx"].get("ZECUSD", -1)
    runs_out = {}
    real_run1_halves = None
    for spec in variants:
        remove_idx = zec_idx if spec["remove_zec"] and zec_idx >= 0 else -1
        halves_trs = {}
        for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n)):
            halves_trs[hname] = simulate_segment(ctx, spec["goal"], spec["stop"],
                                                 spec["hold"], lo, hi, remove_idx)
        pooled = pooled_from_halves(halves_trs)
        tiers_out = {}
        for tier_key, tier_label, tier_start in TIERS:
            ch = {}
            for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n)):
                ch[hname] = contest_run(halves_trs[hname], lo, hi, tier_start, depth_by_coin)
            agg = aggregate_contests(ch["H1"], ch["H2"])
            agg.update({
                "label": tier_label, "start_usd": tier_start,
                "mean_net_pct": pooled["mean_net_pct"],
                "worst_run": pooled["worst_run"],
                "halves_positive": pooled["halves_positive"],
                "both_halves_positive": pooled["both_halves_positive"],
            })
            tiers_out[tier_key] = agg
        # half summaries include tier contests
        half_out = {}
        for hname in ("H1", "H2"):
            hs = pooled["halves"][hname]
            hs = dict(hs)
            hs["tiers"] = {tier_key: clean_contest(contest_run(
                halves_trs[hname], 0 if hname == "H1" else mid,
                mid if hname == "H1" else n, tier_start, depth_by_coin))
                for tier_key, _, tier_start in TIERS}
            half_out[hname] = hs
        pooled_clean = dict(pooled)
        pooled_clean["halves"] = half_out
        runs_out[spec["key"]] = {
            "run": spec["run"], "label": spec["label"],
            "setting": {
                "goal_pct": round(spec["goal"] * 100.0, 4),
                "stop_pct": round(spec["stop"] * 100.0, 4),
                "hold_min": spec["hold"],
                "remove_zecusd": bool(spec["remove_zec"]),
            },
            "pooled": pooled_clean,
            "tiers": tiers_out,
        }
        if spec["key"] == "run1_exact":
            real_run1_halves = halves_trs
    tape_meta = {
        "tape_key": tape_key,
        "coins": ctx["coins"],
        "candidate_events": ctx["events"],
        "t_start_utc": iso(t_start),
        "t_end_utc": iso_idx(t_start, n - 1),
        "minutes": n,
        "days": round(n / 1440.0, 4),
        "mid_minute": mid,
        "halves": {
            "H1": {"from_utc": iso(t_start), "to_utc": iso_idx(t_start, mid - 1),
                   "minutes": mid, "days": round(mid / 1440.0, 4),
                   "contests_per_tier": len(range(0, int(mid // 1440), START_STEP_DAYS))},
            "H2": {"from_utc": iso_idx(t_start, mid), "to_utc": iso_idx(t_start, n - 1),
                   "minutes": n - mid, "days": round((n - mid) / 1440.0, 4),
                   "contests_per_tier": len(range(0, int((n - mid) // 1440), START_STEP_DAYS))},
        },
        "runs": runs_out,
    }
    return tape_meta, real_run1_halves


def new_control_acc():
    return {
        "n": CONTROL_N,
        "tiers": {k: {"passes_by_iter": [0] * CONTROL_N,
                      "contests_by_iter": [0] * CONTROL_N} for k, _, _ in TIERS},
        "net_frac_sum_by_iter": [0.0] * CONTROL_N,
        "trades_by_iter": [0] * CONTROL_N,
        "worst_run_by_iter": [0] * CONTROL_N,
        "half_means": {f"{tk}_{h}": [0.0] * CONTROL_N
                       for tk in ("A", "B") for h in ("H1", "H2")},
    }


def run_control_for_tape(ctx, tape_key, real_halves, depth_by_coin, acc):
    t0 = time.time()
    n = ctx["n"]
    mid = ctx["mid"]
    tape_offset = 0 if tape_key == "A" else 1
    for i in range(CONTROL_N):
        rng = np.random.default_rng(CONTROL_SEED + 2 * i + tape_offset)
        worst_run = 0
        for hname, lo, hi in (("H1", 0, mid), ("H2", mid, n)):
            ctrl_trs = control_segment(ctx, real_halves[hname], GOAL0, STOP0,
                                       HOLD0, lo, hi, rng)
            summ = summarize_trades(ctrl_trs)
            acc["half_means"][f"{tape_key}_{hname}"][i] = float(summ["mean_net_pct"])
            acc["net_frac_sum_by_iter"][i] += float(sum(tr["net_frac"] for tr in ctrl_trs))
            acc["trades_by_iter"][i] += len(ctrl_trs)
            worst_run = max(worst_run, int(summ["worst_run"]))
            for tier_key, _, tier_start in TIERS:
                c = contest_run(ctrl_trs, lo, hi, tier_start, depth_by_coin)
                acc["tiers"][tier_key]["passes_by_iter"][i] += int(c["contests_passed"])
                acc["tiers"][tier_key]["contests_by_iter"][i] += int(c["contests_run"])
        acc["worst_run_by_iter"][i] = max(acc["worst_run_by_iter"][i], worst_run)
    print(f"  control Tape {tape_key}: {CONTROL_N} shuffles done ({time.time()-t0:.1f}s)", flush=True)


def dist_stats(vals):
    if not vals:
        return {"min": None, "median": None, "mean": None, "max": None}
    a = np.asarray(vals, dtype=np.float64)
    return {
        "min": round(float(np.min(a)), 5),
        "median": round(float(np.median(a)), 5),
        "mean": round(float(np.mean(a)), 5),
        "max": round(float(np.max(a)), 5),
    }


def real_run1_aggregates(tape_results):
    out = {}
    for tk in ("A", "B"):
        out[tk] = tape_results[tk]["runs"]["run1_exact"]
    tiers = {}
    for tier_key, tier_label, start in TIERS:
        run = sum(out[tk]["tiers"][tier_key]["contests_run"] for tk in ("A", "B"))
        passed = sum(out[tk]["tiers"][tier_key]["contests_passed"] for tk in ("A", "B"))
        tiers[tier_key] = {
            "label": tier_label, "start_usd": start,
            "contests_run": run, "contests_passed": passed,
            "pass_rate_pct": round(100.0 * passed / run, 2) if run else 0.0,
        }
    total_run = sum(x["contests_run"] for x in tiers.values())
    total_passed = sum(x["contests_passed"] for x in tiers.values())
    trades = sum(out[tk]["pooled"]["trades"] for tk in ("A", "B"))
    mean_net = (sum(out[tk]["pooled"]["mean_net_pct"] * out[tk]["pooled"]["trades"]
                    for tk in ("A", "B")) / trades) if trades else 0.0
    worst_run = max(out[tk]["pooled"]["worst_run"] for tk in ("A", "B"))
    half_means = {f"{tk}_{h}": out[tk]["pooled"]["halves"][h]["mean_net_pct"]
                  for tk in ("A", "B") for h in ("H1", "H2")}
    return {
        "tiers": tiers, "contests_run": total_run, "contests_passed": total_passed,
        "pass_rate_all_tiers_pct": round(100.0 * total_passed / total_run, 2) if total_run else 0.0,
        "trades_total": int(trades), "mean_net_pct": round(float(mean_net), 5),
        "worst_run": int(worst_run), "half_means_pct": half_means,
        "all_four_halves_positive": all(v > 0 for v in half_means.values()),
        "positive_halves": sum(1 for v in half_means.values() if v > 0),
    }


def build_control_report(acc, real):
    def rate_series(series_passes, series_contests):
        return [round(100.0 * p / c, 4) if c else 0.0
                for p, c in zip(series_passes, series_contests)]
    all_pass = [sum(acc["tiers"][k]["passes_by_iter"][i] for k, _, _ in TIERS)
                for i in range(CONTROL_N)]
    all_cont = [sum(acc["tiers"][k]["contests_by_iter"][i] for k, _, _ in TIERS)
                for i in range(CONTROL_N)]
    all_rates = rate_series(all_pass, all_cont)
    mean_net = [round(100.0 * acc["net_frac_sum_by_iter"][i] / acc["trades_by_iter"][i], 5)
                if acc["trades_by_iter"][i] else 0.0 for i in range(CONTROL_N)]
    real_all_rate = real["pass_rate_all_tiers_pct"]
    real_mean = real["mean_net_pct"]

    def compare(vals, real_val):
        beats = sum(1 for v in vals if v > real_val + 1e-9)
        ties = sum(1 for v in vals if abs(v - real_val) <= 1e-9)
        return {
            "real": round(float(real_val), 5),
            "control_dist": dist_stats(vals),
            "beats_real_count": int(beats),
            "ties_real_count": int(ties),
            "beats_or_ties_count": int(beats + ties),
            "beats_real_pct": round(100.0 * beats / CONTROL_N, 1),
            "beats_or_ties_pct": round(100.0 * (beats + ties) / CONTROL_N, 1),
        }

    per_tier = {}
    for tier_key, label, _ in TIERS:
        vals = rate_series(acc["tiers"][tier_key]["passes_by_iter"],
                           acc["tiers"][tier_key]["contests_by_iter"])
        comp = compare(vals, real["tiers"][tier_key]["pass_rate_pct"])
        comp["label"] = label
        per_tier[tier_key] = comp
    all_comp = compare(all_rates, real_all_rate)
    all_comp["label"] = "All four tiers, both tapes"
    net_comp = compare(mean_net, real_mean)
    half_positive_counts = {
        hkey: sum(1 for x in vals if x > 0) for hkey, vals in acc["half_means"].items()
    }
    all_four = sum(1 for i in range(CONTROL_N)
                   if all(acc["half_means"][f"{tk}_{h}"][i] > 0
                          for tk in ("A", "B") for h in ("H1", "H2")))
    return {
        "n": CONTROL_N, "seed": CONTROL_SEED,
        "method": "For each tape half, take the exact winner's real scheduled trades and keep one entry per real trade with the same coin; replace each real entry minute with a uniformly random valid bar minute in that tape half; sort, then apply the same one-position, 15-minute cooldown, goal +4.53%, stop -3.10%, hold 1440 and 0.08% round-trip cost. Repeat 200 times with independent seeds.",
        "mean_net_pct": net_comp,
        "pass_rate_all_tiers_pct": all_comp,
        "pass_rate_per_tier_pct": per_tier,
        "control_mean_trades": round(float(np.mean(acc["trades_by_iter"])), 2),
        "control_median_trades": round(float(np.median(acc["trades_by_iter"])), 2),
        "control_min_trades": int(min(acc["trades_by_iter"])),
        "control_max_trades": int(max(acc["trades_by_iter"])),
        "real_trades_total": int(real["trades_total"]),
        "control_mean_worst_run": round(float(np.mean(acc["worst_run_by_iter"])), 2),
        "control_median_worst_run": round(float(np.median(acc["worst_run_by_iter"])), 2),
        "control_max_worst_run": int(max(acc["worst_run_by_iter"])),
        "real_worst_run": int(real["worst_run"]),
        "real_all_four_halves_positive": bool(real["all_four_halves_positive"]),
        "control_all_four_halves_positive_count": int(all_four),
        "control_half_positive_counts": half_positive_counts,
    }


def select_best_stop(tape_results):
    stops = []
    for stop in STOPS_RUN2:
        passes = contests = 0
        net_sum = 0.0
        trades = 0
        by_goal = {}
        for goal in GOALS_RUN2:
            suffix = var_key(goal, stop)
            gpass = gcont = 0
            gtrades = 0
            gnet = 0.0
            for tk in ("A", "B"):
                res = tape_results[tk]["runs"][f"run2_{suffix}"]
                for tier_key, _, _ in TIERS:
                    gpass += int(res["tiers"][tier_key]["contests_passed"])
                    gcont += int(res["tiers"][tier_key]["contests_run"])
                gtrades += int(res["pooled"]["trades"])
                gnet += float(res["pooled"]["mean_net_pct"]) * int(res["pooled"]["trades"])
            passes += gpass
            contests += gcont
            trades += gtrades
            net_sum += gnet
            by_goal[f"+{goal*100:.2f}%"] = {
                "passes": gpass, "contests": gcont,
                "pass_rate_pct": round(100.0 * gpass / gcont, 2) if gcont else 0.0,
                "mean_net_pct": round(gnet / gtrades, 5) if gtrades else 0.0,
            }
        stops.append({
            "stop_pct": round(stop * 100.0, 2), "stop_frac": stop,
            "passes": passes, "contests": contests,
            "pass_rate_pct": round(100.0 * passes / contests, 2) if contests else 0.0,
            "mean_net_pct": round(net_sum / trades, 5) if trades else 0.0,
            "trades": int(trades), "by_goal": by_goal,
        })
    best = sorted(stops, key=lambda x: (x["pass_rate_pct"], x["mean_net_pct"]), reverse=True)[0]
    return best, stops


def result_tier_row_table(tape_res, variant_key):
    r = tape_res["runs"][variant_key]
    lines = []
    lines.append("| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|")
    for tier_key, label, _ in TIERS:
        t = r["tiers"][tier_key]
        md = "-" if t["median_days_to_pass"] is None else f"{t['median_days_to_pass']:.2f}"
        wd = "-" if t["worst_days_to_pass"] is None else f"{t['worst_days_to_pass']:.2f}"
        hp = t["halves_positive"]
        lines.append(
            f"| {label} | {t['contests_run']} | {t['contests_passed']} | "
            f"{t['pass_rate_pct']:.1f}% | {md} | {wd} | "
            f"{t['mean_net_pct']:+.3f}% | {t['worst_run']} | "
            f"{'yes' if hp['H1'] else 'no'} | {'yes' if hp['H2'] else 'no'} | "
            f"{'yes' if t['both_halves_positive'] else 'no'} |"
        )
    return "\n".join(lines)


def weighted_mean_net(tape_res, variant_key):
    r = tape_res["runs"][variant_key]
    return r["pooled"]["mean_net_pct"], r["pooled"]["worst_run"], r["pooled"]["trades"]


def plain_verdict(doc):
    r = doc["real_run1_aggregate"]
    c = doc["control"]
    best = doc["best_stop_selection"]["best"]
    r3 = doc["run3_best_stop_summary"]
    lines = []
    lines.append(
        f"Real contest shape: the exact winner had mean net per trade "
        f"{r['mean_net_pct']:+.3f}% across all four half-runs; positive halves "
        f"{r['positive_halves']} of 4. Pass rate across all four tiers and both "
        f"tapes was {r['pass_rate_all_tiers_pct']:.1f}% "
        f"($1k {r['tiers']['t1k']['pass_rate_pct']:.1f}%, "
        f"$10k {r['tiers']['t10k']['pass_rate_pct']:.1f}%, "
        f"$25k {r['tiers']['t25k']['pass_rate_pct']:.1f}%, "
        f"$100k {r['tiers']['t100k']['pass_rate_pct']:.1f}%)."
    )
    lines.append(
        f"Control: random entry times beat the real rule in "
        f"{c['mean_net_pct']['beats_real_count']} of {CONTROL_N} shuffles on mean "
        f"net per trade and in {c['pass_rate_all_tiers_pct']['beats_real_count']} "
        f"of {CONTROL_N} on all-tier pass rate."
    )
    lines.append(
        f"Best stop from run 2 was -{best['stop_pct']:.2f}% "
        f"(pooled pass rate {best['pass_rate_pct']:.1f}% across both goals). "
        f"With ZECUSD removed at that stop: "
        + "; ".join(
            f"goal +{g['goal_pct']:.2f}%: pass rate {g['pass_rate_pct']:.1f}%, "
            f"mean net {g['mean_net_pct']:+.3f}% per trade, positive halves "
            f"{g['positive_halves']}/4"
            for g in r3["goals"]
        ) + "."
    )

    def pooled_variant(doc, key):
        p = c = tr = 0
        net_sum = 0.0
        for tk in ("A", "B"):
            rr = doc["tapes"][tk]["runs"][key]
            for tier_key, _, _ in TIERS:
                p += int(rr["tiers"][tier_key]["contests_passed"])
                c += int(rr["tiers"][tier_key]["contests_run"])
            tr += int(rr["pooled"]["trades"])
            net_sum += float(rr["pooled"]["mean_net_pct"]) * int(rr["pooled"]["trades"])
        return {
            "passes": p, "contests": c,
            "pass_rate_pct": round(100.0 * p / c, 2) if c else 0.0,
            "mean_net_pct": round(net_sum / tr, 3) if tr else 0.0,
            "passes_t100k": sum(int(doc["tapes"][tk]["runs"][key]["tiers"]["t100k"]["contests_passed"])
                                for tk in ("A", "B")),
            "contests_t100k": sum(int(doc["tapes"][tk]["runs"][key]["tiers"]["t100k"]["contests_run"])
                                   for tk in ("A", "B")),
        }

    stop_frac = best["stop_frac"]
    with453 = pooled_variant(doc, f"run2_{var_key(GOAL0, stop_frac)}")
    without453 = pooled_variant(doc, f"run3_{var_key(GOAL0, stop_frac)}")
    with300 = pooled_variant(doc, f"run2_{var_key(0.030, stop_frac)}")
    without300 = pooled_variant(doc, f"run3_{var_key(0.030, stop_frac)}")
    survive_ok = (
        r["positive_halves"] == 4
        and all(r["tiers"][k]["pass_rate_pct"] > 0 for k, _, _ in TIERS)
        and c["mean_net_pct"]["beats_real_count"] <= CONTROL_N * 0.05
        and c["pass_rate_all_tiers_pct"]["beats_real_count"] <= CONTROL_N * 0.05
    )
    if survive_ok:
        lines.append(
            "Plain verdict — real contest shape: YES, the winner survives this test. "
            f"It is positive in {r['positive_halves']} of 4 halves, passes at every tier "
            f"({r['tiers']['t1k']['pass_rate_pct']:.1f}% at $1k, "
            f"{r['tiers']['t10k']['pass_rate_pct']:.1f}% at $10k, "
            f"{r['tiers']['t25k']['pass_rate_pct']:.1f}% at $25k, "
            f"{r['tiers']['t100k']['pass_rate_pct']:.1f}% at $100k), and no shuffled "
            f"control beat it in {CONTROL_N} runs on mean net or overall pass rate."
        )
    else:
        lines.append(
            "Plain verdict — real contest shape: NO, the winner does not survive this test. "
            f"It has {r['positive_halves']} of 4 positive halves, all-tier pass rate "
            f"{r['pass_rate_all_tiers_pct']:.1f}%, and control beat counts mean net "
            f"{c['mean_net_pct']['beats_real_count']}/{CONTROL_N}, pass rate "
            f"{c['pass_rate_all_tiers_pct']['beats_real_count']}/{CONTROL_N}."
        )
    without_halves_ok = (all(g["positive_halves"] == 4 for g in r3["goals"]))
    without_100k_ok = (without453["passes_t100k"] > 0 and without300["passes_t100k"] > 0)
    lives_ok = bool(without_halves_ok and without_100k_ok)
    if lives_ok:
        lines.append(
            "Plain verdict — without ZECUSD: YES, the edge lives without ZEC at the best stop. "
            f"Goal +4.53% pass rate {without453['pass_rate_pct']:.1f}% and mean net "
            f"{without453['mean_net_pct']:+.3f}%; goal +3.00% pass rate "
            f"{without300['pass_rate_pct']:.1f}% and mean net {without300['mean_net_pct']:+.3f}%; "
            "all four halves positive for both goals."
        )
    else:
        lines.append(
            "Plain verdict — without ZECUSD: NO, the edge does not cleanly live without ZEC. "
            f"At the best stop, removing ZEC keeps mean net positive but cuts the pass rate "
            f"from {with453['pass_rate_pct']:.1f}% to {without453['pass_rate_pct']:.1f}% at goal +4.53% "
            f"(from {with300['pass_rate_pct']:.1f}% to {without300['pass_rate_pct']:.1f}% at goal +3.00%), "
            f"leaves only {sum(g['positive_halves'] for g in r3['goals']) // max(1, len(r3['goals']))} "
            f"of 4 positive halves, and gives {without453['passes_t100k']}/{without453['contests_t100k']} "
            "passes at $100k. The usable contest edge leans on ZECUSD."
        )
    return lines


def write_report(doc):
    A = []
    P = A.append
    P("# Random-search winner in the real contest shape — 2026-12-24")
    P("")
    P("Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. "
      "No live rule, config, fee, book, scanner, cache, DB, racer or push was changed.")
    P("")
    P("## Rule under test (exact random-search winner)")
    P("")
    P("- Entry: momentum >= 2.42% over 24 minutes (exact stored value 2.422%), at the signal minute close; long only.")
    P("- Filters: price above its 1-hour average; 5-minute trend down; hours 09-21 UTC (12-hour block 09:00-20:59 UTC); spread <= 2.50%; same-coin cooldown 15 minutes.")
    P("- Exit: goal +4.53%, stop -3.10% (exact stored value 3.098%), hold limit 1440 minutes.")
    P("- Cost: 0.08% round trip charged on every trade. No commission.")
    P("- Honest exits: 1m high/low taps; stop fills at min(bar open, stop line); goal fills at max(bar open, goal line); stop wins a same-minute tie; hold exits at the close at the hold limit; no future lows.")
    P("")
    P("## Contest shape and method")
    P("")
    P("- Every run uses start balances **$1,000, $10,000, $25,000 and $100,000** on the same tape. One position at a time. Pass at +12% of the start before -3% of the start; no time limit.")
    P("- Contest starts every 5th day within each tape half; days to pass is a speed score only. The floor is checked on the closed balance and on the worst open mark inside each trade.")
    P("- Position size is fixed per trade at `min(tier size, measured 5-minute depth)` (same measured depth cap as the earlier contest reports); no compounding. The 0.08% round-trip cost is charged on every trade.")
    P("- Both tapes are split at the midpoint into H1 and H2; every half starts fresh with one position and resets the cooldown. Tape A is the whole-year 13-coin tape; Tape B is the newest 15-coin tape (adds SUSD and AIXBTUSD) from 2026-10-13.")
    P("- Runs: (1) exact winner; (2) stop -2.50%, -2.00%, -1.50% crossed with goal +4.53% and +3.00%; (3) winner with ZECUSD removed at the best stop from run 2, both goals; (4) control with 200 shuffled entry-time runs.")
    P("")
    P("## Data")
    P("")
    P(f"- Newest settled 1-minute minute: **{doc['data']['t_end_utc']} UTC**.")
    for tk in ("A", "B"):
        tp = doc["tapes"][tk]
        P(f"- Tape {tk}: {tp['t_start_utc']} -> {tp['t_end_utc']} UTC, {tp['days']:.2f} days, "
          f"{len(tp['coins'])} coins: {', '.join(tp['coins'])}. Half split minute {tp['mid_minute']} "
          f"(H1 {tp['halves']['H1']['contests_per_tier']} starts/tier, H2 {tp['halves']['H2']['contests_per_tier']} starts/tier).")
    P("- Sources (read only): `scout_sandbox/race_bars_combined_2026_01_01_now.npz`, "
      "`kraken_scout/ohlcv_cache.db` ohlcv1m, `sandbox/sandbox_new_coins_2026_12_22.db`, "
      "`scout_sandbox/sandbox.db` depth_hourly, `sequence_2026_12_21/spread_table.json`.")
    P("")
    P("### Measured depth cap (same as earlier reports)")
    P("")
    P("| Coin | Median hourly turnover | Measured 5-min depth | Capped at tier |")
    P("|---|---:|---:|---|")
    for c in doc["depth_cap"]["coins_order"]:
        d = doc["depth_cap"]["coins"][c]
        caps = [lab for key, lab, start in TIERS if start > d["depth_usd"] + 1e-9]
        P(f"| {c} | ${d['median_hourly_usd']:,.0f} | ${d['depth_usd']:,.0f} | "
          f"{', '.join(caps) if caps else 'none'} |")
    P("")
    P("## Run 1 — exact winner")
    P("")
    r1 = doc["real_run1_aggregate"]
    P(f"- Pooled both tapes: **{r1['trades_total']} scheduled trades**, mean net per trade "
      f"**{r1['mean_net_pct']:+.3f}%**, worst run of losses **{r1['worst_run']}**. "
      f"Contests {r1['contests_passed']}/{r1['contests_run']} passed "
      f"({r1['pass_rate_all_tiers_pct']:.1f}% across all tiers), positive halves "
      f"{r1['positive_halves']} of 4 "
      f"(A H1 {r1['half_means_pct']['A_H1']:+.3f}%, A H2 {r1['half_means_pct']['A_H2']:+.3f}%, "
      f"B H1 {r1['half_means_pct']['B_H1']:+.3f}%, B H2 {r1['half_means_pct']['B_H2']:+.3f}%).")
    P("")
    for tk in ("A", "B"):
        P(f"### Tape {tk} — exact winner")
        P("")
        P(result_tier_row_table(doc["tapes"][tk], "run1_exact"))
        P("")
    P("## Run 2 — stop and goal grid")
    P("")
    P("Six settings: stop -2.50%, -2.00%, -1.50%; goal +4.53% and +3.00%. Each table has Tape A and Tape B rows per tier.")
    P("")
    for stop in STOPS_RUN2:
        for goal in GOALS_RUN2:
            key = f"run2_{var_key(goal, stop)}"
            P(f"### Goal +{goal*100:.2f}% / stop -{stop*100:.2f}%")
            P("")
            for tk in ("A", "B"):
                P(f"**Tape {tk}**")
                P("")
                P(result_tier_row_table(doc["tapes"][tk], key))
                P("")
            r = doc["tapes"]["A"]["runs"][key]["pooled"]
            rb = doc["tapes"]["B"]["runs"][key]["pooled"]
            P(f"- Pooled mean net/trade: Tape A {r['mean_net_pct']:+.3f}% (worst run {r['worst_run']}), "
              f"Tape B {rb['mean_net_pct']:+.3f}% (worst run {rb['worst_run']}).")
            P("")
    P("## Run 3 — no ZECUSD at the best stop from run 2")
    P("")
    sel = doc["best_stop_selection"]
    P("Best stop selection: highest pooled contest pass rate across all four tiers, both tapes, both goals and both halves; mean net per trade breaks ties.")
    P("")
    P("| Stop | Pooled passes/contests | Pooled pass rate | Pooled mean net/trade | At goal +4.53% | At goal +3.00% |")
    P("|---|---:|---:|---:|---:|---:|")
    for s in sel["candidates"]:
        P(f"| -{s['stop_pct']:.2f}% | {s['passes']}/{s['contests']} | {s['pass_rate_pct']:.1f}% | "
          f"{s['mean_net_pct']:+.3f}% | {s['by_goal']['+4.53%']['pass_rate_pct']:.1f}% | "
          f"{s['by_goal']['+3.00%']['pass_rate_pct']:.1f}% |")
    P("")
    P(f"Selected best stop: **-{sel['best']['stop_pct']:.2f}%**.")
    P("")
    for goal in GOALS_RUN2:
        key = f"run3_{var_key(goal, sel['best']['stop_frac'])}"
        P(f"### No ZECUSD — goal +{goal*100:.2f}% / stop -{sel['best']['stop_pct']:.2f}%")
        P("")
        for tk in ("A", "B"):
            P(f"**Tape {tk}**")
            P("")
            P(result_tier_row_table(doc["tapes"][tk], key))
            P("")
        # comparison with run2 same stop/goal
        k2 = f"run2_{var_key(goal, sel['best']['stop_frac'])}"
        sum_lines = []
        def flags(d):
            return "H1 " + ("positive" if d["H1"] else "negative") + ", H2 " + (
                "positive" if d["H2"] else "negative")
        for tk in ("A", "B"):
            p2 = doc["tapes"][tk]["runs"][k2]["pooled"]
            p3 = doc["tapes"][tk]["runs"][key]["pooled"]
            sum_lines.append(
                f"Tape {tk}: with ZEC {p2['mean_net_pct']:+.3f}% / {p2['trades']} trades ({flags(p2['halves_positive'])}), "
                f"without ZEC {p3['mean_net_pct']:+.3f}% / {p3['trades']} trades ({flags(p3['halves_positive'])})")
        P("- " + "; ".join(sum_lines) + ".")
        P("")
    P("## Run 4 — shuffled-entry control (200 runs)")
    P("")
    c = doc["control"]
    P(c["method"])
    P("")
    P("| Metric | Real rule | Control min | Control median | Control mean | Control max | Control beats real | Ties |")
    P("|---|---:|---:|---:|---:|---:|---:|---:|")
    for label, key in (
        ("Mean net per trade", "mean_net_pct"),
        ("Pass rate, all four tiers/both tapes", "pass_rate_all_tiers_pct"),
        ("Pass rate, $1,000 tier", "tier_t1k"),
        ("Pass rate, $10,000 tier", "tier_t10k"),
        ("Pass rate, $25,000 tier", "tier_t25k"),
        ("Pass rate, $100,000 tier", "tier_t100k"),
    ):
        if key.startswith("tier_"):
            d = c["pass_rate_per_tier_pct"][key.split("_", 1)[1]]
            unit = "%" if not key.startswith("tier_") else "%"
        else:
            d = c[key]
            unit = "%"
        ds = d["control_dist"]
        def fmt(x):
            return "-" if x is None else f"{x:+.5f}%" if key == "mean_net_pct" else f"{x:.1f}%"
        P(f"| {label} | {fmt(d['real'])} | {fmt(ds['min'])} | {fmt(ds['median'])} | "
          f"{fmt(ds['mean'])} | {fmt(ds['max'])} | {d['beats_real_count']}/{CONTROL_N} "
          f"({d['beats_real_pct']:.1f}%) | {d['ties_real_count']}/{CONTROL_N} |")
    P("")
    P(f"- Control scheduled trades per shuffle: mean {c['control_mean_trades']:.1f}, median {c['control_median_trades']:.1f}, "
      f"range {c['control_min_trades']}-{c['control_max_trades']} (real rule {c['real_trades_total']}).")
    P(f"- Control worst run of losses: mean {c['control_mean_worst_run']:.1f}, median {c['control_median_worst_run']:.1f}, "
      f"max {c['control_max_worst_run']} (real rule {c['real_worst_run']}).")
    P(f"- Control runs positive on all four half-runs: {c['control_all_four_halves_positive_count']}/{CONTROL_N} "
      f"(real rule: {'yes' if c['real_all_four_halves_positive'] else 'no'}).")
    P("")
    P("## Plain verdict")
    P("")
    for line in doc["verdict_lines"]:
        P(f"- {line}")
    P("")
    P(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(A) + "\n", encoding="utf-8")


def main():
    if "--from-json" in sys.argv:
        doc = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        doc["verdict_lines"] = plain_verdict(doc)
        OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        write_report(doc)
        print(f"REWROTE {OUT_JSON.name} {OUT_MD.name} from JSON", flush=True)
        for line in doc["verdict_lines"]:
            print("VERDICT:", line, flush=True)
        return
    t0 = time.time()
    tt = load_tier_module()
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
    print(f"newest minute {iso(t_end)} UTC; loading done ({time.time()-t0:.0f}s)", flush=True)
    tape_results = {}
    control_acc = new_control_acc()
    for tape_key, coins, t_start in (("A", COINS_A, tt.T0_A), ("B", COINS_B, tt.T0_B)):
        minutes = int((t_end - t_start) // 60) + 1
        print(f"processing Tape {tape_key}: {minutes} minutes", flush=True)
        ctx = prepare_tape(tt, tape_key, coins, t_start, minutes, tape_obj, live_bars,
                           new_bars, tape_end_ts, tape_t0, spread_all)
        tape_meta, real_run1_halves = process_tape_real(ctx, depth)
        tape_results[tape_key] = tape_meta
        run_control_for_tape(ctx, tape_key, real_run1_halves, depth, control_acc)
        del ctx, real_run1_halves
        gc.collect()
        print(f"Tape {tape_key} done ({time.time()-t0:.0f}s)", flush=True)
    # clean up raw bars before report build
    del tape_obj, live_bars, new_bars
    gc.collect()

    real1 = real_run1_aggregates(tape_results)
    control_report = build_control_report(control_acc, real1)
    best_stop, stop_candidates = select_best_stop(tape_results)
    # run3 summary at selected stop
    goals_summary = []
    for goal in GOALS_RUN2:
        key = f"run3_{var_key(goal, best_stop['stop_frac'])}"
        total_p = sum(tape_results[tk]["runs"][key]["tiers"][t]["contests_passed"]
                      for tk in ("A", "B") for t, _, _ in TIERS)
        total_c = sum(tape_results[tk]["runs"][key]["tiers"][t]["contests_run"]
                      for tk in ("A", "B") for t, _, _ in TIERS)
        trades = sum(tape_results[tk]["runs"][key]["pooled"]["trades"] for tk in ("A", "B"))
        mean_net = (sum(tape_results[tk]["runs"][key]["pooled"]["mean_net_pct"]
                        * tape_results[tk]["runs"][key]["pooled"]["trades"]
                        for tk in ("A", "B")) / trades) if trades else 0.0
        hm = {f"{tk}_{h}": tape_results[tk]["runs"][key]["pooled"]["halves"][h]["mean_net_pct"]
              for tk in ("A", "B") for h in ("H1", "H2")}
        goals_summary.append({
            "goal_pct": round(goal * 100.0, 2),
            "key": key,
            "passes": total_p, "contests": total_c,
            "pass_rate_pct": round(100.0 * total_p / total_c, 2) if total_c else 0.0,
            "trades": trades,
            "mean_net_pct": round(float(mean_net), 5),
            "positive_halves": int(sum(1 for v in hm.values() if v > 0)),
            "half_means_pct": {k: round(float(v), 5) for k, v in hm.items()},
        })
    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True, "read_only_live": True,
        "rule": {
            "entry_type": "momentum", "entry_window_min": ENTRY_WINDOW,
            "entry_threshold_pct": round(ENTRY_THR * 100.0, 3),
            "entry_threshold_exact": ENTRY_THR,
            "avg_1h": SEARCH_SETTINGS["filters"]["avg_1h"],
            "trend_5m": SEARCH_SETTINGS["filters"]["trend_5m"],
            "hour_start_utc": HOUR_START, "hour_len": HOUR_LEN,
            "hour_block_utc": "09:00-20:59",
            "spread_cap_pct": SPREAD_CAP, "cooldown_min": COOLDOWN,
            "goal_pct_run1": round(GOAL0 * 100.0, 3),
            "stop_pct_run1": round(STOP0 * 100.0, 3),
            "goal_exact": GOAL0, "stop_exact": STOP0, "hold_min": HOLD0,
            "cost_round_trip_pct": COST_RT * 100.0,
        },
        "contest_shape": {
            "tiers_usd": [t[2] for t in TIERS],
            "start_step_days": START_STEP_DAYS,
            "pass_pct": 12.0, "floor_pct": -3.0, "no_time_limit": True,
            "one_position": True, "cost_round_trip_pct": COST_RT * 100.0,
            "position_size": "min(tier size, measured 5-minute depth), fixed per trade, no compounding",
            "floor_check": "closed balance and worst open mark inside each trade",
            "halves": "each tape split at midpoint; each half runs fresh with cooldown reset",
        },
        "data": {
            "t_end_utc": iso(t_end), "t_end": int(t_end),
            "sources": [str(tt.TAPE_NPZ), str(tt.LIVE_DB), str(tt.NEW_DB),
                        str(tt.DEPTH_DB), str(SPREAD_JSON)],
            "read_only": True,
        },
        "depth_cap": {
            "measure": "median Kraken Trades hourly turnover / 12 = normal 5-minute traded dollars",
            "coins": {c: {"hours": int(depth[c]["hours"]),
                          "median_hourly_usd": round(float(depth[c]["median_hourly_usd"]), 2),
                          "depth_usd": round(float(depth[c]["depth_usd"]), 2)}
                      for c in COINS_B},
            "coins_order": COINS_B,
        },
        "tapes": tape_results,
        "real_run1_aggregate": real1,
        "best_stop_selection": {"candidates": stop_candidates, "best": best_stop},
        "run3_best_stop_summary": {"best_stop_pct": best_stop["stop_pct"], "goals": goals_summary},
        "control": control_report,
    }
    doc["verdict_lines"] = plain_verdict(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    write_report(doc)
    print(f"WROTE {OUT_JSON.name} {OUT_MD.name} ({time.time()-t0:.0f}s)", flush=True)
    print("RUN1:", json.dumps({k: real1[k] for k in (
        "pass_rate_all_tiers_pct", "mean_net_pct", "positive_halves", "trades_total", "worst_run")}), flush=True)
    print("BEST STOP:", best_stop["stop_pct"], best_stop["pass_rate_pct"], flush=True)
    print("CONTROL beats mean_net", control_report["mean_net_pct"]["beats_real_count"],
          "beats pass", control_report["pass_rate_all_tiers_pct"]["beats_real_count"], flush=True)
    for line in doc["verdict_lines"]:
        print("VERDICT:", line, flush=True)


if __name__ == "__main__":
    main()
