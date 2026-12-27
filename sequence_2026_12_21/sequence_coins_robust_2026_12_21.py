"""Robustness check for the two passing coin/pattern setups (AVAXUSD dip,
ZECUSD hump) on the back tape.

Batch: rambo (Rambo worker).  Paper only.  Never reads live files.

Checks:
  1. Expanded grid around each winner:
       watch window W: 10, 15, 20, 30 minutes
       entry move X: 1.5% .. 3.5% in 0.25% steps
       pullback/bounce P: 0.2, 0.25, 0.35, 0.5 of X
       goal: 3, 4, 5, 6, 8 %
       hold cap: 60, 120, 180, 240 minutes
       stop = X; 2880 settings per coin and pattern.
     Pick the best setting on the tune half only (tune trades >= 10).
  2. Neighbourhood table: the winner and every one-step neighbour in one
     grid axis.  Each row shows tune net, test net, its own 20-shuffle max
     (fixed setting on the same 20 shuffled tapes), and pass or fail.
  3. Month-by-month net for each winner; biggest single trade's share of
     the test net.
  4. Halves swapped: the same winner setup with the first half as the test
     half and the second half as the tune half, plus a 20-shuffle check of
     that fixed setup with swapped halves.
  5. Shuffle rule: same as the first batch.  Permute whole UTC day blocks
     inside the tune half and inside the test half, stitch each day at the
     previous close; 20 runs with the same seed base.
     For the winner's main pass: each shuffled run re-runs the expanded
     grid, picks the best setting on the shuffled tune half, and records
     its shuffled test net; the winner must beat the maximum of those 20
     values and also the fixed-setting 20-shuffle max.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
PREV_JSON = HERE / "sweep_out" / "sequence_coins_rambo.json"
OUT_JSON = HERE / "sweep_out" / "sequence_coins_robust_rambo.json"
OUT_MD = HERE / "SEQUENCE_COINS_ROBUST_RAMBO_REPORT.md"

N_DAYS = 224
TUNE_DAYS = N_DAYS // 2
T_END = N_DAYS * 1440
TUNE_END = TUNE_DAYS * 1440
COST_RT = 0.0008
MIN_TRADES = 10
N_SHUFFLES = 20
SHUFFLE_BASE_SEED = 20261221

TARGETS = [("AVAXUSD", "dip"), ("ZECUSD", "hump")]
PATTERNS = ("hump", "dip")

GRID = {
    "windows_min": [10, 15, 20, 30],
    "entry_moves_pct": [1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.25, 3.5],
    "pullback_fracs": [0.2, 0.25, 0.35, 0.5],
    "goals_pct": [3.0, 4.0, 5.0, 6.0, 8.0],
    "holds_min": [60, 120, 180, 240],
}

MONTHS = [
    ("2026-01", 0, 31),
    ("2026-02", 31, 59),
    ("2026-03", 59, 90),
    ("2026-04", 90, 120),
    ("2026-05", 120, 151),
    ("2026-06", 151, 181),
    ("2026-07", 181, 212),
    ("2026-08", 212, 224),
]

_W = {}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _load_tape_data(tape_path, days, coins):
    z = np.load(str(tape_path))
    meta = json.loads(META.read_text(encoding="utf-8"))
    n = int(days) * 1440
    out = {}
    for c in coins:
        arr = {}
        for k in ("O", "H", "L", "C"):
            arr[k] = np.asarray(z[f"{c}_{k}"][:n], dtype=np.float32)
        ok_key = f"{c}_OK"
        if ok_key in z.files:
            ok = np.asarray(z[ok_key][:n]).astype(bool)
        else:
            ok = np.ones(n, dtype=bool)
        C = arr["C"]
        O = arr["O"]
        H = arr["H"]
        L = arr["L"]
        arr["valid"] = (ok & np.isfinite(C) & (C > 0)
                        & np.isfinite(O) & (O > 0)
                        & np.isfinite(H) & (H > 0)
                        & np.isfinite(L) & (L > 0))
        out[c] = arr
    return out, meta


def _init_worker(tape_path, days, coins, coin_order, pattern_order,
                 min_trades=MIN_TRADES, cost_rt=COST_RT, original=None):
    data, meta = _load_tape_data(tape_path, days, coins)
    _W.clear()
    _W.update({
        "data": data, "meta": meta, "coin_order": list(coin_order),
        "pattern_order": list(pattern_order), "min_trades": int(min_trades),
        "cost_rt": float(cost_rt), "original": dict(original or {}),
    })


def gen_signals(arr, pattern, W, X, pull_frac, T_end):
    """Causal state machine on 1-minute closes; entry at next bar open.

    Fast version: vectorised impulse candidates; the state machine then
    scans bars between candidates.  Same output as the first scan script.
    """
    C = arr["C"]
    O = arr["O"]
    V = arr["valid"]
    n = min(int(T_end), len(C))
    P = float(X) * float(pull_frac)
    c_now = C[W:n]
    c_old = C[:n - W]
    v_now = V[W:n]
    v_old = V[:n - W]
    if pattern == "hump":
        cond = v_now & v_old & (c_now >= c_old * (1.0 + float(X)))
    elif pattern == "dip":
        cond = v_now & v_old & (c_now <= c_old * (1.0 - float(X)))
    else:
        raise ValueError(pattern)
    cand = np.flatnonzero(cond) + W
    if len(cand) == 0:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64)
    C_l = C.tolist()
    O_l = O.tolist()
    V_l = V.tolist()
    ts = []
    pxs = []
    ci = 0
    ncand = len(cand)
    t = W
    while True:
        while ci < ncand and cand[ci] < t:
            ci += 1
        if ci >= ncand:
            break
        ts0 = int(cand[ci])
        ci += 1
        t = ts0 + 1
        if pattern == "hump":
            high = C_l[ts0]
            low = high
            state = 1
            while t < n:
                if not V_l[t]:
                    t += 1
                    continue
                ct = C_l[t]
                if state == 1:
                    if ct > high:
                        high = ct
                    elif ct <= high * (1.0 - P):
                        low = ct
                        state = 2
                else:
                    if ct < low:
                        low = ct
                    elif ct >= low * (1.0 + P):
                        te = t + 1
                        if te < n and V_l[te] and O_l[te] > 0:
                            ts.append(te)
                            pxs.append(O_l[te])
                        t = t + 1
                        break
                t += 1
        else:
            low = C_l[ts0]
            while t < n:
                if not V_l[t]:
                    t += 1
                    continue
                ct = C_l[t]
                if ct < low:
                    low = ct
                elif ct >= low * (1.0 + P):
                    te = t + 1
                    if te < n and V_l[te] and O_l[te] > 0:
                        ts.append(te)
                        pxs.append(O_l[te])
                    t = t + 1
                    break
                t += 1
    return (np.asarray(ts, dtype=np.int64),
            np.asarray(pxs, dtype=np.float64))


def evaluate_entries(arr, ent_t, ent_px, X, goals, holds, T_end, cost_rt):
    H_arr = arr["H"]
    L_arr = arr["L"]
    C_arr = arr["C"]
    n = len(C_arr)
    max_hold = max(holds)
    res = {(g, h): ([], []) for g in goals for h in holds}
    for idx in range(len(ent_t)):
        t = int(ent_t[idx])
        px = float(ent_px[idx])
        idx0 = t + 1
        idx1 = min(idx0 + int(max_hold), n, int(T_end))
        M = idx1 - idx0
        if M <= 0 or px <= 0:
            continue
        hh = H_arr[idx0:idx1]
        ll = L_arr[idx0:idx1]
        cc = C_arr[idx0:idx1]
        hit_s = ll <= px * (1.0 - float(X))
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        gis = {}
        for g in goals:
            hit_g = hh >= px * (1.0 + float(g))
            gis[g] = int(np.argmax(hit_g)) if hit_g.any() else M
        day = t // 1440
        for g in goals:
            gi = gis[g]
            for hcap in holds:
                cap = min(int(hcap), M) - 1
                if si <= cap and si <= gi:
                    gross = -float(X)
                elif gi <= cap and gi < si:
                    gross = float(g)
                else:
                    gross = float(cc[cap]) / px - 1.0
                net = (gross - float(cost_rt)) * 100.0
                pair = res[(g, hcap)]
                pair[0].append(net)
                pair[1].append(day)
    return res


def _split_stats(nets, days):
    tune = [x for x, d in zip(nets, days) if d < TUNE_DAYS]
    test = [x for x, d in zip(nets, days) if d >= TUNE_DAYS]
    tn = len(tune)
    sn = len(test)
    tnet = sum(tune) / tn if tn else 0.0
    snet = sum(test) / sn if sn else 0.0
    return tn, tnet, sn, snet


def _select_best(settings):
    min_trades = int(_W.get("min_trades", MIN_TRADES))
    valid = [s for s in settings if s["tune_trades"] >= min_trades]
    pool = valid if valid else [s for s in settings if s["tune_trades"] > 0]
    if not pool:
        pool = settings
    return max(pool, key=lambda s: (
        round(s["tune_net_pct"], 6), s["tune_trades"],
        -s["window_min"], -s["entry_move_pct"], -s["pullback_frac"],
        -s["goal_pct"], -s["hold_min"]))


def _skey(s):
    return (round(float(s["window_min"]), 6),
            round(float(s["entry_move_pct"]), 6),
            round(float(s["pullback_frac"]), 6),
            round(float(s["goal_pct"]), 6),
            round(float(s["hold_min"]), 6))


def scan_grid(arr, pattern, T_end, cost_rt):
    goals = [g / 100.0 for g in GRID["goals_pct"]]
    holds = list(GRID["holds_min"])
    settings = []
    for W in GRID["windows_min"]:
        for Xp in GRID["entry_moves_pct"]:
            X = Xp / 100.0
            for pf in GRID["pullback_fracs"]:
                ent_t, ent_px = gen_signals(arr, pattern, W, X, pf, T_end)
                if len(ent_t) == 0:
                    for Gp in GRID["goals_pct"]:
                        for H in holds:
                            settings.append({
                                "window_min": W,
                                "entry_move_pct": Xp,
                                "pullback_frac": pf,
                                "goal_pct": Gp,
                                "hold_min": H,
                                "tune_trades": 0, "tune_net_pct": 0.0,
                                "test_trades": 0, "test_net_pct": 0.0,
                            })
                    continue
                ev = evaluate_entries(arr, ent_t, ent_px, X, goals, holds,
                                      T_end, cost_rt)
                for Gp in GRID["goals_pct"]:
                    for H in holds:
                        nets, days = ev[(Gp / 100.0, H)]
                        tn, tnet, sn, snet = _split_stats(nets, days)
                        settings.append({
                            "window_min": W,
                            "entry_move_pct": Xp,
                            "pullback_frac": pf,
                            "goal_pct": Gp,
                            "hold_min": H,
                            "tune_trades": tn,
                            "tune_net_pct": float(tnet),
                            "test_trades": sn,
                            "test_net_pct": float(snet),
                        })
    return settings


def simulate_trades(arr, pattern, W, Xp, pf, Gp, H, cost_rt, T_end):
    X = Xp / 100.0
    G = Gp / 100.0
    H = int(H)
    H_arr = arr["H"]
    L_arr = arr["L"]
    C_arr = arr["C"]
    n = len(C_arr)
    ent_t, ent_px = gen_signals(arr, pattern, W, X, pf, T_end)
    nets = []
    days = []
    outcomes = []
    ent_ts = []
    for idx in range(len(ent_t)):
        t = int(ent_t[idx])
        px = float(ent_px[idx])
        idx0 = t + 1
        idx1 = min(idx0 + H, n, int(T_end))
        M = idx1 - idx0
        if M <= 0 or px <= 0:
            continue
        hh = H_arr[idx0:idx1]
        ll = L_arr[idx0:idx1]
        cc = C_arr[idx0:idx1]
        hit_s = ll <= px * (1.0 - X)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        hit_g = hh >= px * (1.0 + G)
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        cap = min(H, M) - 1
        if si <= cap and si <= gi:
            gross = -X
            oc = "stop"
        elif gi <= cap and gi < si:
            gross = G
            oc = "goal"
        else:
            gross = float(cc[cap]) / px - 1.0
            oc = "time"
        nets.append((gross - float(cost_rt)) * 100.0)
        days.append(t // 1440)
        outcomes.append(oc)
        ent_ts.append(t)
    return {
        "t": ent_ts, "day": days, "net_pct": nets, "outcome": outcomes,
        "px": [float(x) for x in ent_px[:len(nets)]],
    }


def _month_rows(days, nets, start_day=0, end_day=N_DAYS):
    rows = []
    for name, d0, d1 in MONTHS:
        lo = max(d0, start_day)
        hi = min(d1, end_day)
        if hi <= lo:
            rows.append({
                "month": name, "start_day": d0, "end_day": d1,
                "days_in_scope": 0, "trades": 0, "mean_net_pct": 0.0,
                "sum_net_pct": 0.0, "pays": False,
            })
            continue
        sel = [n for n, d in zip(nets, days) if lo <= d < hi]
        cnt = len(sel)
        mean = sum(sel) / cnt if cnt else 0.0
        rows.append({
            "month": name,
            "start_day": d0, "end_day": d1,
            "days_in_scope": hi - lo,
            "trades": cnt,
            "mean_net_pct": round(mean, 6) if cnt else 0.0,
            "sum_net_pct": round(sum(sel), 6) if cnt else 0.0,
            "pays": bool(cnt > 0 and mean > 0.0),
        })
    return rows


def _biggest_trade(days, nets, t_list):
    test_idx = [i for i, d in enumerate(days) if d >= TUNE_DAYS]
    test_nets = [nets[i] for i in test_idx]
    if not test_nets:
        return {
            "test_trades": 0, "test_total_net_pct": 0.0,
            "test_mean_net_pct": 0.0, "biggest_trade_pct": None,
            "biggest_trade_day": None, "biggest_trade_t": None,
            "biggest_trade_share_of_test_net": None,
            "one_trade_most_of_profit": False,
        }
    total = sum(test_nets)
    mx = max(test_nets)
    j = test_idx[test_nets.index(mx)]
    share = (mx / total) if total > 0 else None
    return {
        "test_trades": len(test_nets),
        "test_total_net_pct": round(total, 6),
        "test_mean_net_pct": round(total / len(test_nets), 6),
        "biggest_trade_pct": round(mx, 6),
        "biggest_trade_day": int(days[j]),
        "biggest_trade_t": int(t_list[j]),
        "biggest_trade_share_of_test_net": (round(share, 6)
                                            if share is not None else None),
        "one_trade_most_of_profit": bool(share is not None and share > 0.5),
    }


def _shuffle_coin(arr, rng, days=N_DAYS):
    T_use = days * 1440
    half = days // 2
    perm = np.r_[rng.permutation(half), half + rng.permutation(days - half)]
    O0 = np.asarray(arr["O"][:T_use], dtype=np.float64).reshape(days, 1440)
    C0 = np.asarray(arr["C"][:T_use], dtype=np.float64).reshape(days, 1440)
    prev = float(C0[0, -1])
    if not np.isfinite(prev) or prev <= 0:
        prev = 1.0
    scales = np.ones(days, dtype=np.float64)
    for di, src in enumerate(perm):
        src = int(src)
        op = float(O0[src, 0])
        if not np.isfinite(op) or op <= 0:
            op = prev
        scale = prev / op if op > 0 else 1.0
        scales[di] = scale
        cl = float(C0[src, -1]) * scale
        if np.isfinite(cl) and cl > 0:
            prev = cl
    out = {}
    for k in ("O", "H", "L", "C"):
        src = np.asarray(arr[k][:T_use], dtype=np.float64).reshape(days, 1440)
        a = src[perm].copy()
        a *= scales[:, None]
        out[k] = a.reshape(-1)
    out["valid"] = (np.isfinite(out["C"]) & (out["C"] > 0)
                    & np.isfinite(out["O"]) & (out["O"] > 0)
                    & np.isfinite(out["H"]) & (out["H"] > 0)
                    & np.isfinite(out["L"]) & (out["L"] > 0))
    return out


def _shuffle_rng(coin, pattern, rep):
    coin_order = _W.get("coin_order", [])
    pattern_order = _W.get("pattern_order", list(PATTERNS))
    coin_idx = coin_order.index(coin) if coin in coin_order else 0
    pat_idx = pattern_order.index(pattern) if pattern in pattern_order else 0
    return np.random.default_rng(
        SHUFFLE_BASE_SEED + 100003 * coin_idx + 1009 * pat_idx + 97 * int(rep))


def _submit_neighbors(center, stats_map):
    dims = [
        ("window_min", GRID["windows_min"], "min", "{:g}"),
        ("entry_move_pct", GRID["entry_moves_pct"], "%", "{:g}"),
        ("pullback_frac", GRID["pullback_fracs"], "xX", "{:g}"),
        ("goal_pct", GRID["goals_pct"], "%", "{:g}"),
        ("hold_min", GRID["holds_min"], "min", "{:g}"),
    ]
    out = []
    seen = set()
    base = dict(center)
    for key, vals, unit, fmt in dims:
        cur = float(base[key])
        try:
            idx = min(range(len(vals)), key=lambda i: abs(float(vals[i]) - cur))
        except ValueError:
            continue
        for delta in (-1, 1):
            j = idx + delta
            if j < 0 or j >= len(vals):
                continue
            nb = dict(base)
            nb[key] = vals[j]
            k = _skey(nb)
            if k in seen:
                continue
            seen.add(k)
            rel = f"{key} {vals[j] - vals[idx]:+g}{unit}"
            rec = stats_map.get(k)
            if rec is None:
                continue
            row = {
                "relation": rel,
                "setting": {
                    "window_min": rec["window_min"],
                    "entry_move_pct": rec["entry_move_pct"],
                    "stop_pct": rec["entry_move_pct"],
                    "pullback_frac": rec["pullback_frac"],
                    "goal_pct": rec["goal_pct"],
                    "hold_min": rec["hold_min"],
                },
                "tune_trades": rec["tune_trades"],
                "tune_net_pct": round(rec["tune_net_pct"], 6),
                "test_trades": rec["test_trades"],
                "test_net_pct": round(rec["test_net_pct"], 6),
            }
            out.append(row)
    return out


def _phase_a(task):
    coin, pattern = task
    arr = _W["data"][coin]
    t0 = time.time()
    settings = scan_grid(arr, pattern, T_END, float(_W.get("cost_rt", COST_RT)))
    stats_map = {_skey(s): s for s in settings}
    best = _select_best(settings)
    winner = {
        "window_min": best["window_min"],
        "entry_move_pct": best["entry_move_pct"],
        "stop_pct": best["entry_move_pct"],
        "pullback_frac": best["pullback_frac"],
        "pullback_pct": round(best["entry_move_pct"] * best["pullback_frac"], 6),
        "goal_pct": best["goal_pct"],
        "hold_min": best["hold_min"],
        "tune_trades": best["tune_trades"],
        "tune_net_pct": round(best["tune_net_pct"], 6),
        "test_trades": best["test_trades"],
        "test_net_pct": round(best["test_net_pct"], 6),
    }
    orig = _W["original"].get((coin, pattern))
    orig_rec = stats_map.get(_skey(orig)) if orig else None
    original_winner = None
    if orig_rec is not None:
        original_winner = {
            "window_min": orig_rec["window_min"],
            "entry_move_pct": orig_rec["entry_move_pct"],
            "stop_pct": orig_rec["entry_move_pct"],
            "pullback_frac": orig_rec["pullback_frac"],
            "goal_pct": orig_rec["goal_pct"],
            "hold_min": orig_rec["hold_min"],
            "tune_trades": orig_rec["tune_trades"],
            "tune_net_pct": round(orig_rec["tune_net_pct"], 6),
            "test_trades": orig_rec["test_trades"],
            "test_net_pct": round(orig_rec["test_net_pct"], 6),
        }
    trades = simulate_trades(arr, pattern, winner["window_min"],
                             winner["entry_move_pct"],
                             winner["pullback_frac"], winner["goal_pct"],
                             winner["hold_min"], float(_W.get("cost_rt", COST_RT)),
                             T_END)
    monthly = _month_rows(trades["day"], trades["net_pct"])
    test_monthly = _month_rows(trades["day"], trades["net_pct"],
                               start_day=TUNE_DAYS, end_day=N_DAYS)
    biggest = _biggest_trade(trades["day"], trades["net_pct"], trades["t"])
    neighbors = _submit_neighbors(winner, stats_map)
    original_neighbors = []
    if original_winner is not None:
        original_neighbors = _submit_neighbors(original_winner, stats_map)
    return {
        "coin": coin,
        "pattern": pattern,
        "grid_settings": len(settings),
        "winner": winner,
        "original_winner": original_winner,
        "neighbors": neighbors,
        "original_neighbors": original_neighbors,
        "monthly": monthly,
        "test_half_monthly": test_monthly,
        "biggest_trade": biggest,
        "winner_trades": trades,
        "phase_a_elapsed_s": round(time.time() - t0, 2),
    }


def _eval_fixed(arr, pattern, setting, cost_rt):
    W = setting["window_min"]
    Xp = setting["entry_move_pct"]
    pf = setting["pullback_frac"]
    Gp = setting["goal_pct"]
    H = setting["hold_min"]
    tr = simulate_trades(arr, pattern, W, Xp, pf, Gp, H, cost_rt, T_END)
    return tr


def _phase_b(task):
    coin, pattern, rep = task
    arr = _W["data"][coin]
    t0 = time.time()
    rng = _shuffle_rng(coin, pattern, rep)
    sh_arr = _shuffle_coin(arr, rng)
    settings = scan_grid(sh_arr, pattern, T_END, float(_W.get("cost_rt", COST_RT)))
    best = _select_best(settings)
    return {
        "coin": coin, "pattern": pattern, "rep": rep,
        "selected_setting": {
            "window_min": best["window_min"],
            "entry_move_pct": best["entry_move_pct"],
            "pullback_frac": best["pullback_frac"],
            "goal_pct": best["goal_pct"],
            "hold_min": best["hold_min"],
        },
        "tune_trades": best["tune_trades"],
        "tune_net_pct": round(best["tune_net_pct"], 6),
        "test_trades": best["test_trades"],
        "test_net_pct": round(best["test_net_pct"], 6),
        "elapsed_s": round(time.time() - t0, 2),
    }


def _case_real(arr, pattern, setting, cost_rt):
    trades = simulate_trades(arr, pattern, setting["window_min"],
                             setting["entry_move_pct"],
                             setting["pullback_frac"], setting["goal_pct"],
                             setting["hold_min"], cost_rt, T_END)
    days = trades["day"]
    nets = trades["net_pct"]
    tn, tnet, sn, snet = _split_stats(nets, days)
    sw_tune = [n for n, d in zip(nets, days) if d >= TUNE_DAYS]
    sw_test = [n for n, d in zip(nets, days) if d < TUNE_DAYS]
    sw_tune_n = len(sw_tune)
    sw_test_n = len(sw_test)
    sw_tune_net = sum(sw_tune) / sw_tune_n if sw_tune_n else 0.0
    sw_test_net = sum(sw_test) / sw_test_n if sw_test_n else 0.0
    trades_sum = {
        "trades": len(nets),
        "mean_net_pct": round(sum(nets) / len(nets), 6) if nets else 0.0,
        "goals": sum(1 for o in trades["outcome"] if o == "goal"),
        "stops": sum(1 for o in trades["outcome"] if o == "stop"),
        "times": sum(1 for o in trades["outcome"] if o == "time"),
    }
    return {
        "tune_trades": tn,
        "tune_net_pct": round(tnet, 6),
        "test_trades": sn,
        "test_net_pct": round(snet, 6),
        "monthly": _month_rows(days, nets),
        "test_half_monthly": _month_rows(days, nets,
                                         start_day=TUNE_DAYS, end_day=N_DAYS),
        "biggest_trade": _biggest_trade(days, nets, trades["t"]),
        "trade_summary": trades_sum,
        "swap_real": {
            "tune_trades": sw_tune_n,
            "tune_net_pct": round(sw_tune_net, 6),
            "test_trades": sw_test_n,
            "test_net_pct": round(sw_test_net, 6),
        },
    }


def _phase_c(base):
    coin = base["coin"]
    pattern = base["pattern"]
    arr = _W["data"][coin]
    cost_rt = float(_W.get("cost_rt", COST_RT))
    winner = base["winner"]
    orig = base.get("original_winner")
    t0 = time.time()
    cases = {"winner": {"setting": winner,
                        "neighbors": base["neighbors"]}}
    same = bool(orig is not None and _skey(orig) == _skey(winner))
    if orig is not None and not same:
        cases["original"] = {
            "setting": orig,
            "neighbors": base.get("original_neighbors", []),
        }
    diag = {}
    for name, c in cases.items():
        diag[name] = {
            "case": c,
            "real": _case_real(arr, pattern, c["setting"], cost_rt),
            "sh_norm": [],
            "sh_swap": [],
            "nb": {row["relation"]: [] for row in c["neighbors"]},
        }
    for rep in range(N_SHUFFLES):
        rng = _shuffle_rng(coin, pattern, rep)
        sh_arr = _shuffle_coin(arr, rng)
        for name, d in diag.items():
            setting = d["case"]["setting"]
            tr_w = _eval_fixed(sh_arr, pattern, setting, cost_rt)
            w_test = [n for n, dd in zip(tr_w["net_pct"], tr_w["day"])
                      if dd >= TUNE_DAYS]
            w_first = [n for n, dd in zip(tr_w["net_pct"], tr_w["day"])
                       if dd < TUNE_DAYS]
            d["sh_norm"].append(sum(w_test) / len(w_test) if w_test else 0.0)
            d["sh_swap"].append(sum(w_first) / len(w_first) if w_first else 0.0)
            for row in d["case"]["neighbors"]:
                tr_n = _eval_fixed(sh_arr, pattern, row["setting"], cost_rt)
                t_net = [n for n, dd in zip(tr_n["net_pct"], tr_n["day"])
                         if dd >= TUNE_DAYS]
                d["nb"][row["relation"]].append(
                    sum(t_net) / len(t_net) if t_net else 0.0)

    def finalize(d, setting_obj, rows):
        real = d["real"]
        fixed_max = max(d["sh_norm"]) if d["sh_norm"] else None
        swap_max = max(d["sh_swap"]) if d["sh_swap"] else None
        for row in rows:
            vals = d["nb"].get(row["relation"], [])
            mx = max(vals) if vals else None
            row["shuffle_max_fixed_pct"] = (round(mx, 6)
                                            if mx is not None else None)
            row["shuffle_test_nets_fixed_pct"] = [round(v, 6) for v in vals]
            row["beats_shuffle"] = bool(mx is not None
                                        and row["test_net_pct"] > mx)
            row["pays_test"] = bool(row["test_net_pct"] > 0.0)
            row["trades_ok"] = bool(row["test_trades"] >= MIN_TRADES)
            row["pass"] = bool(row["pays_test"] and row["trades_ok"]
                               and row["beats_shuffle"])
        sw_real = real["swap_real"]
        swap = {
            "rule": ("tune half = second half (days 112-223), test half = "
                     "first half (days 0-111), same setup fixed"),
            "tune_trades": sw_real["tune_trades"],
            "tune_net_pct": sw_real["tune_net_pct"],
            "test_trades": sw_real["test_trades"],
            "test_net_pct": sw_real["test_net_pct"],
            "shuffle_runs": N_SHUFFLES,
            "shuffle_max_pct": (round(swap_max, 6)
                                if swap_max is not None else None),
            "shuffle_nets_pct": [round(v, 6) for v in d["sh_swap"]],
            "beats_shuffle": bool(swap_max is not None
                                  and sw_real["test_net_pct"] > swap_max),
            "pass": bool(sw_real["tune_trades"] >= MIN_TRADES
                         and sw_real["tune_net_pct"] > 0.0
                         and sw_real["test_trades"] >= MIN_TRADES
                         and sw_real["test_net_pct"] > 0.0
                         and swap_max is not None
                         and sw_real["test_net_pct"] > swap_max),
        }
        setting_obj["tune_trades"] = real["tune_trades"]
        setting_obj["tune_net_pct"] = real["tune_net_pct"]
        setting_obj["test_trades"] = real["test_trades"]
        setting_obj["test_net_pct"] = real["test_net_pct"]
        setting_obj["shuffle_max_fixed_pct"] = (round(fixed_max, 6)
                                                if fixed_max is not None
                                                else None)
        setting_obj["shuffle_fixed_nets_pct"] = [round(v, 6)
                                                for v in d["sh_norm"]]
        setting_obj["swap"] = swap
        setting_obj["monthly"] = real["monthly"]
        setting_obj["test_half_monthly"] = real["test_half_monthly"]
        setting_obj["biggest_trade"] = real["biggest_trade"]
        setting_obj["trade_summary"] = real["trade_summary"]
        return setting_obj, swap

    win_final, win_swap = finalize(diag["winner"], base["winner"],
                                   base["neighbors"])
    base["winner"] = win_final
    base["swap"] = win_swap
    base["monthly"] = win_final["monthly"]
    base["test_half_monthly"] = win_final["test_half_monthly"]
    base["biggest_trade"] = win_final["biggest_trade"]
    base["winner_trade_summary"] = win_final["trade_summary"]
    if orig is not None:
        if same:
            base["original_winner"] = dict(base["winner"])
            base["original_neighbors"] = base["neighbors"]
        else:
            orig_final, orig_swap = finalize(
                diag["original"], base["original_winner"],
                base.get("original_neighbors", []))
            base["original_winner"] = orig_final
    base.pop("winner_trades", None)
    base["phase_c_elapsed_s"] = round(time.time() - t0, 2)
    return base


def _fmt_setting(s):
    return (f"W{s['window_min']} X{s['entry_move_pct']:g}% "
            f"P{s['pullback_frac']:g} G{s['goal_pct']:g}% "
            f"H{s['hold_min']}")


def _append_neighbor_table(L, winner_obj, neighbors, heading):
    if winner_obj is None:
        return
    n_pass = sum(1 for x in neighbors if x["pass"])
    L.append(f"### {heading}")
    L.append("")
    L.append(f"- Neighbours: {len(neighbors)}. Neighbours that pass: {n_pass}.")
    L.append("")
    L.append("| Relation | Setting | Tune net % (n) | Test net % (n) | "
             "Shuffle max fixed % | Pays test (net>0) | Trades >= 10 | "
             "Beats shuffle | Pass |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    w = winner_obj
    w_pays = w["test_net_pct"] > 0
    w_tr = w["test_trades"] >= 10
    w_beat = bool(w.get("shuffle_max_fixed_pct") is not None
                  and w["test_net_pct"] > w["shuffle_max_fixed_pct"])
    w_pass = bool(w_pays and w_tr and w_beat)
    L.append(
        f"| winner | {_fmt_setting(w)} | {w['tune_net_pct']:.4f} "
        f"({w['tune_trades']}) | {w['test_net_pct']:.4f} "
        f"({w['test_trades']}) | {w['shuffle_max_fixed_pct']:.4f} | "
        f"{'yes' if w_pays else 'no'} | {'yes' if w_tr else 'no'} | "
        f"{'yes' if w_beat else 'no'} | {'PASS' if w_pass else 'FAIL'} |")
    for x in neighbors:
        L.append(
            f"| {x['relation']} | {_fmt_setting(x['setting'])} | "
            f"{x['tune_net_pct']:.4f} ({x['tune_trades']}) | "
            f"{x['test_net_pct']:.4f} ({x['test_trades']}) | "
            f"{x['shuffle_max_fixed_pct']:.4f} | "
            f"{'yes' if x['pays_test'] else 'no'} | "
            f"{'yes' if x['trades_ok'] else 'no'} | "
            f"{'yes' if x['beats_shuffle'] else 'no'} | "
            f"{'PASS' if x['pass'] else 'FAIL'} |")
    L.append("")


def _append_monthly_block(L, label, obj):
    monthly = obj["monthly"]
    tm = [m for m in obj["test_half_monthly"] if m["trades"] > 0]
    mw = [m for m in monthly if m["trades"] > 0]
    mp = sum(1 for m in mw if m["pays"])
    L.append(f"### {label}")
    L.append("")
    L.append("| Month | Trades | Mean net % | Sum net % | Pays | Half |")
    L.append("|---|---|---|---|---|---|")
    for m in monthly:
        if m["month"] == "2026-04":
            half = "tune+test"
        elif m["month"] in ("2026-01", "2026-02", "2026-03"):
            half = "tune"
        else:
            half = "test"
        L.append(
            f"| {m['month']} | {m['trades']} | "
            f"{m['mean_net_pct']:.4f} | {m['sum_net_pct']:.4f} | "
            f"{'yes' if m['pays'] else 'no'} | {half} |")
    L.append("")
    L.append(f"- Months that pay (mean net > 0): {mp} of {len(mw)} "
             f"months with trades (of 8 calendar months).")
    L.append(f"- Test-half months that pay: "
             f"{sum(1 for m in tm if m['pays'])} of {len(tm)} months "
             f"with trades.")
    b = obj["biggest_trade"]
    if b["biggest_trade_share_of_test_net"] is not None:
        L.append(f"- Biggest single test trade: "
                 f"{b['biggest_trade_pct']:.4f}% on day "
                 f"{b['biggest_trade_day']}; test total net "
                 f"{b['test_total_net_pct']:.4f}% "
                 f"({b['test_trades']} trades); share = "
                 f"{b['biggest_trade_share_of_test_net'] * 100:.1f}%."
                 + (" One trade is most of the test profit."
                    if b["one_trade_most_of_profit"] else ""))
    else:
        L.append("- Biggest single test trade: not defined (test net total "
                 "is not positive).")
    L.append("")


def build_report(doc):
    L = []
    L.append("# Coin repeat robustness check — AVAXUSD dip and ZECUSD hump")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Batch: `rambo` (Rambo); paper only. No book started, no live "
             "file changed.")
    L.append(f"- Tape: `race_bars_back.npz`, strict unseen window "
             f"2026-01-01..2026-08-12 (224 days, 13 coins).")
    L.append("- Cost: 0.08% round trip, charged once on exit. Stop = entry "
             "move X. Stop wins a same-bar tie.")
    L.append("- Tune half: first 112 days; test half: second 112 days. Best "
             "setting picked on the tune half only (tune trades >= 10).")
    L.append("- Expanded grid: W 10/15/20/30 min; X 1.5..3.5% in 0.25% steps; "
             "pullback/bounce 0.2/0.25/0.35/0.5 of X; goal 3/4/5/6/8%; hold "
             "60/120/180/240 min = 2880 settings per coin and pattern.")
    L.append("- Shuffle: 20 runs, same seed base as the first batch. Permute "
             "whole UTC day blocks inside tune half and inside test half, "
             "stitch each day at previous close.")
    L.append("  - Winner main pass: each shuffled run re-runs the expanded "
             "grid, picks the best setting on the shuffled tune half, and "
             "records its shuffled test net. The winner must beat the max of "
             "those 20 values and the fixed-setting 20-shuffle max.")
    L.append("  - Neighbour rows and swap check: fixed setting on the same 20 "
             "shuffled tapes; compare test net to the max of those 20.")
    L.append("")
    L.append("## Winner and expanded-grid result")
    L.append("")
    L.append("| Coin | Pattern | Candidate | Setting | Tune net % (n) | "
             "Test net % (n) | Shuffle max grid % | Shuffle max fixed % | "
             "Result |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in doc["targets"]:
        w = r["winner"]
        ow = r.get("original_winner")
        if ow:
            o_fixed = ow.get("shuffle_max_fixed_pct")
            o_pass = bool(
                ow["tune_trades"] >= 10 and ow["tune_net_pct"] > 0
                and ow["test_trades"] >= 10 and ow["test_net_pct"] > 0
                and o_fixed is not None and ow["test_net_pct"] > o_fixed)
            L.append(
                f"| {r['coin']} | {r['pattern']} | original winner | "
                f"{_fmt_setting(ow)} | {ow['tune_net_pct']:.4f} "
                f"({ow['tune_trades']}) | {ow['test_net_pct']:.4f} "
                f"({ow['test_trades']}) | n/a | {o_fixed:.4f} | "
                f"{'PASS' if o_pass else 'FAIL'} |")
        L.append(
            f"| {r['coin']} | {r['pattern']} | expanded tune pick | "
            f"{_fmt_setting(w)} | {w['tune_net_pct']:.4f} "
            f"({w['tune_trades']}) | {w['test_net_pct']:.4f} "
            f"({w['test_trades']}) | {w['shuffle_max_grid_pct']:.4f} | "
            f"{w['shuffle_max_fixed_pct']:.4f} | "
            f"{'PASS' if r['expanded_pass'] else 'FAIL'} |")
    L.append("")
    L.append("## Neighbourhood tables")
    L.append("")
    L.append("A neighbour differs from the centre by one step in one axis of "
             "the expanded grid. A neighbour passes when its own test net is "
             "above 0, test trades >= 10, and test net beats its own fixed-"
             "setting 20-shuffle max.")
    L.append("")
    for r in doc["targets"]:
        w = r["winner"]
        _append_neighbor_table(
            L, w, r["neighbors"],
            f"{r['coin']} {r['pattern']} — around expanded-grid winner "
            f"{_fmt_setting(w)}")
        ow = r.get("original_winner")
        if ow and r.get("original_neighbors") is not None:
            same = (ow["window_min"] == w["window_min"]
                    and ow["entry_move_pct"] == w["entry_move_pct"]
                    and ow["pullback_frac"] == w["pullback_frac"]
                    and ow["goal_pct"] == w["goal_pct"]
                    and ow["hold_min"] == w["hold_min"])
            if not same:
                _append_neighbor_table(
                    L, ow, r["original_neighbors"],
                    f"{r['coin']} {r['pattern']} — around original winner "
                    f"{_fmt_setting(ow)}")
    L.append("## Month-by-month net (full 224-day tape)")
    L.append("")
    for r in doc["targets"]:
        w = r["winner"]
        _append_monthly_block(
            L, f"{r['coin']} {r['pattern']} — expanded-grid winner "
               f"{_fmt_setting(w)}", w)
        ow = r.get("original_winner")
        if ow:
            same = (ow["window_min"] == w["window_min"]
                    and ow["entry_move_pct"] == w["entry_move_pct"]
                    and ow["pullback_frac"] == w["pullback_frac"]
                    and ow["goal_pct"] == w["goal_pct"]
                    and ow["hold_min"] == w["hold_min"])
            if not same:
                _append_monthly_block(
                    L, f"{r['coin']} {r['pattern']} — original winner "
                       f"{_fmt_setting(ow)}", ow)
    L.append("## Halves swapped (first half test, second half tune)")
    L.append("")
    L.append("Setup fixed per row. Tune half = days 112-223 (second half); "
             "test half = days 0-111 (first half). Shuffle max = max of 20 "
             "fixed-setting shuffles with swapped halves.")
    L.append("")
    L.append("| Coin | Pattern | Setup | Swap tune net % (n) | "
             "Swap test net % (n) | Swap shuffle max % | Result |")
    L.append("|---|---|---|---|---|---|---|")
    for r in doc["targets"]:
        w = r["winner"]
        sw = r["swap"]
        L.append(
            f"| {r['coin']} | {r['pattern']} | expanded winner "
            f"{_fmt_setting(w)} | {sw['tune_net_pct']:.4f} "
            f"({sw['tune_trades']}) | {sw['test_net_pct']:.4f} "
            f"({sw['test_trades']}) | {sw['shuffle_max_pct']:.4f} | "
            f"{'PASS' if sw['pass'] else 'FAIL'} |")
        ow = r.get("original_winner")
        osw = (ow or {}).get("swap")
        if ow and osw:
            L.append(
                f"| {r['coin']} | {r['pattern']} | original winner "
                f"{_fmt_setting(ow)} | {osw['tune_net_pct']:.4f} "
                f"({osw['tune_trades']}) | {osw['test_net_pct']:.4f} "
                f"({osw['test_trades']}) | {osw['shuffle_max_pct']:.4f} | "
                f"{'PASS' if osw['pass'] else 'FAIL'} |")
    L.append("")
    L.append("## Final verdict")
    L.append("")
    L.append("Pass rule: expanded-grid tune pick passes (tune and test net "
             "> 0, both trades >= 10, test > shuffle max); swap check of that "
             "pick passes; hill has at least 3 passing neighbours; biggest "
             "test trade share is 50% or less; at least half of active "
             "months pay.")
    L.append("")
    L.append("| Coin | Pattern | Expanded | Swap | Hill | Biggest trade "
             "<=50% | Months pay | Verdict | Reasons |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in doc["targets"]:
        L.append(
            f"| {r['coin']} | {r['pattern']} | "
            f"{'PASS' if r['expanded_pass'] else 'FAIL'} | "
            f"{'PASS' if r['swap']['pass'] else 'FAIL'} | "
            f"{r['hill_pass']} ({r['neighbors_pass']}/{r['neighbors_total']}) | "
            f"{'yes' if r['concentration_ok'] else 'no'} | "
            f"{r['months_pay']}/{r['months_with_trades']} | "
            f"{'PASS' if r['pass'] else 'FAIL'} | "
            f"{', '.join(r['reasons']) if r['reasons'] else '-'} |")
    L.append("")
    L.append("### Original-setup diagnostic (first-batch pass setting)")
    L.append("")
    L.append("Pass rule for this diagnostic: fixed-shuffle pass, hill >= 3 "
             "passing neighbours around the original setting, swap pass, "
             "biggest share <= 50%, at least half of active months pay.")
    L.append("")
    L.append("| Coin | Pattern | Original setting | Tune net % (n) | "
             "Test net % (n) | Fixed shuffle max % | Neighbours pass | "
             "Swap | Biggest share | Months pay | Fixed-shuffle pass | "
             "Overall |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in doc["targets"]:
        oc = r.get("original_setup_checks")
        if not oc:
            continue
        sw = oc.get("swap") or {}
        share = oc.get("biggest_trade_share_of_test_net")
        shr = f"{share * 100:.1f}%" if share is not None else "n/a"
        L.append(
            f"| {r['coin']} | {r['pattern']} | {_fmt_setting(oc['setting'])} "
            f"| {oc['tune_net_pct']:.4f} ({oc['tune_trades']}) | "
            f"{oc['test_net_pct']:.4f} ({oc['test_trades']}) | "
            f"{oc['shuffle_max_fixed_pct']:.4f} | "
            f"{oc['neighbors_pass']}/{oc['neighbors_total']} | "
            f"{'PASS' if sw.get('pass') else 'FAIL'} | {shr} | "
            f"{oc['months_pay']}/{oc['months_with_trades']} | "
            f"{'PASS' if oc['fixed_pass'] else 'FAIL'} | "
            f"{'PASS' if oc['overall_pass'] else 'FAIL'} |")
    L.append("")
    L.append("Note: the original-setup diagnostic uses the fixed-setting "
             "20-shuffle max; its neighbour rows are one grid step from the "
             "original setting. The main verdict above is for the expanded-"
             "grid tune pick; the diagnostic verdict asks whether the "
             "first-batch pass setup itself has a hill and survives the "
             "other checks.")
    L.append("")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--report", default=str(OUT_MD))
    args = ap.parse_args()
    t0 = time.time()
    meta = json.loads(META.read_text(encoding="utf-8"))
    coin_order = list(meta.get("coins") or [])
    prev = json.loads(PREV_JSON.read_text(encoding="utf-8"))
    original = {}
    for row in prev["rows"]:
        if row.get("pass"):
            bs = row["best_setting"]
            original[(row["coin"], row["pattern"])] = {
                "window_min": bs["window_min"],
                "entry_move_pct": bs["entry_move_pct"],
                "pullback_frac": 0.25,
                "goal_pct": bs["goal_pct"],
                "hold_min": bs["hold_min"],
            }
    target_coins = [c for c, _ in TARGETS]
    init_args = (str(TAPE), N_DAYS, target_coins, coin_order,
                 list(PATTERNS), MIN_TRADES, COST_RT, original)
    print("phase A: real expanded grid for targets...", flush=True)
    base_by_key = {}
    with ProcessPoolExecutor(max_workers=2, initializer=_init_worker,
                             initargs=init_args) as ex:
        futs = {ex.submit(_phase_a, t): t for t in TARGETS}
        for fut in as_completed(futs):
            b = fut.result()
            key = (b["coin"], b["pattern"])
            base_by_key[key] = b
            w = b["winner"]
            print(f"  {b['coin']} {b['pattern']} winner W{w['window_min']} "
                  f"X{w['entry_move_pct']:g} P{w['pullback_frac']:g} "
                  f"G{w['goal_pct']:g} H{w['hold_min']} "
                  f"tune={w['tune_net_pct']:.4f}%({w['tune_trades']}) "
                  f"test={w['test_net_pct']:.4f}%({w['test_trades']}) "
                  f"grid={b['grid_settings']} "
                  f"elapsed={b['phase_a_elapsed_s']}s", flush=True)
    print("phase B: 20-shuffle grid checks...", flush=True)
    tasks_b = [(c, p, rep) for c, p in TARGETS for rep in range(N_SHUFFLES)]
    sh_grid = {}
    workers_b = max(1, min(int(args.workers), len(tasks_b)))
    if workers_b == 1:
        _init_worker(*init_args)
        for task in tasks_b:
            r = _phase_b(task)
            sh_grid.setdefault((r["coin"], r["pattern"]), []).append(r)
    else:
        with ProcessPoolExecutor(max_workers=workers_b,
                                 initializer=_init_worker,
                                 initargs=init_args) as ex:
            futs = {ex.submit(_phase_b, t): t for t in tasks_b}
            done = 0
            for fut in as_completed(futs):
                r = fut.result()
                sh_grid.setdefault((r["coin"], r["pattern"]), []).append(r)
                done += 1
                if done % 5 == 0 or done == len(tasks_b):
                    print(f"  shuffle grids done {done}/{len(tasks_b)}",
                          flush=True)
    print("phase C: neighbours fixed shuffle, swap halves, summaries...",
          flush=True)
    bodies = [base_by_key[t] for t in TARGETS]
    with ProcessPoolExecutor(max_workers=2, initializer=_init_worker,
                             initargs=init_args) as ex:
        futs = {ex.submit(_phase_c, b): b for b in bodies}
        final_by_key = {}
        for fut in as_completed(futs):
            b = fut.result()
            key = (b["coin"], b["pattern"])
            final_by_key[key] = b
            print(f"  {b['coin']} {b['pattern']} phase C done "
                  f"({b['phase_c_elapsed_s']}s)", flush=True)
    targets_out = []
    for key in TARGETS:
        b = final_by_key[key]
        w = b["winner"]
        reps = sorted(sh_grid[key], key=lambda r: r["rep"])
        grid_nets = [r["test_net_pct"] for r in reps]
        grid_max = max(grid_nets) if grid_nets else None
        fixed_max = w["shuffle_max_fixed_pct"]
        both = [v for v in (grid_max, fixed_max) if v is not None]
        sh_max = max(both) if both else None
        w["shuffle_max_grid_pct"] = round(grid_max, 6) if grid_max is not None else None
        w["shuffle_grid_nets_pct"] = [round(v, 6) for v in grid_nets]
        w["shuffle_grid_selected_settings"] = [
            {"rep": r["rep"], "setting": r["selected_setting"],
             "tune_trades": r["tune_trades"],
             "tune_net_pct": r["tune_net_pct"],
             "test_trades": r["test_trades"],
             "test_net_pct": r["test_net_pct"]} for r in reps]
        w["shuffle_max_pct"] = round(sh_max, 6) if sh_max is not None else None
        reasons = []
        expanded_pass = bool(
            w["tune_trades"] >= MIN_TRADES and w["tune_net_pct"] > 0.0
            and w["test_trades"] >= MIN_TRADES and w["test_net_pct"] > 0.0
            and sh_max is not None and w["test_net_pct"] > sh_max)
        if w["tune_trades"] < MIN_TRADES:
            reasons.append("tune_trades<10")
        if w["tune_net_pct"] <= 0.0:
            reasons.append("tune_net<=0")
        if w["test_trades"] < MIN_TRADES:
            reasons.append("test_trades<10")
        if w["test_net_pct"] <= 0.0:
            reasons.append("test_net<=0")
        if sh_max is None or w["test_net_pct"] <= sh_max:
            reasons.append("test_net<=shuffle_max")
        if not b["swap"]["pass"]:
            reasons.append("swap_fail")
        nbs = b["neighbors"]
        nbs_pass = sum(1 for x in nbs if x["pass"])
        hill_pass = bool(nbs_pass >= 3)
        if not hill_pass:
            reasons.append("hill<3_neighbours")
        share = b["biggest_trade"]["biggest_trade_share_of_test_net"]
        concentration_ok = bool(share is not None and share <= 0.5)
        if not concentration_ok:
            reasons.append("biggest_trade_share_na_(test_net<=0)"
                           if share is None
                           else "biggest_trade>50%_of_test_net")
        months = b["monthly"]
        months_with = [m for m in months if m["trades"] > 0]
        months_pay = sum(1 for m in months_with if m["pays"])
        months_ok = bool(len(months_with) > 0
                         and months_pay >= 0.5 * len(months_with))
        if not months_ok:
            reasons.append("months_pay<50%_active")
        pass_all = bool(expanded_pass and b["swap"]["pass"] and hill_pass
                        and concentration_ok and months_ok)
        b["neighbors_total"] = len(nbs)
        b["neighbors_pass"] = nbs_pass
        b["expanded_pass"] = expanded_pass
        b["hill_pass"] = hill_pass
        b["concentration_ok"] = concentration_ok
        b["months_with_trades"] = len(months_with)
        b["months_pay"] = months_pay
        tm = [m for m in b["test_half_monthly"] if m["trades"] > 0]
        b["test_months_with_trades"] = len(tm)
        b["test_months_pay"] = sum(1 for m in tm if m["pays"])
        b["pass"] = pass_all
        b["reasons"] = reasons
        ow = b.get("original_winner")
        if ow:
            o_fixed = ow.get("shuffle_max_fixed_pct")
            o_swap = ow.get("swap") or {}
            o_pass = bool(
                ow["tune_trades"] >= MIN_TRADES and ow["tune_net_pct"] > 0.0
                and ow["test_trades"] >= MIN_TRADES
                and ow["test_net_pct"] > 0.0
                and o_fixed is not None and ow["test_net_pct"] > o_fixed)
            onbs = b.get("original_neighbors", [])
            onbs_pass = sum(1 for x in onbs if x["pass"])
            oshare = ow["biggest_trade"]["biggest_trade_share_of_test_net"]
            om = [m for m in ow["monthly"] if m["trades"] > 0]
            omp = sum(1 for m in om if m["pays"])
            o_nb_ok = bool(onbs_pass >= 3)
            o_conc_ok = bool(oshare is not None and oshare <= 0.5)
            o_months_ok = bool(len(om) > 0 and omp >= 0.5 * len(om))
            o_overall = bool(o_pass and o_swap.get("pass") and o_nb_ok
                             and o_conc_ok and o_months_ok)
            b["original_setup_checks"] = {
                "setting": {k: ow[k] for k in (
                    "window_min", "entry_move_pct", "pullback_frac",
                    "goal_pct", "hold_min")},
                "tune_trades": ow["tune_trades"],
                "tune_net_pct": ow["tune_net_pct"],
                "test_trades": ow["test_trades"],
                "test_net_pct": ow["test_net_pct"],
                "shuffle_max_fixed_pct": o_fixed,
                "fixed_pass": o_pass,
                "neighbors_total": len(onbs),
                "neighbors_pass": onbs_pass,
                "neighbors_ok": o_nb_ok,
                "swap": o_swap,
                "biggest_trade_share_of_test_net": oshare,
                "concentration_ok": o_conc_ok,
                "months_with_trades": len(om),
                "months_pay": omp,
                "months_ok": o_months_ok,
                "overall_pass": o_overall,
            }
            b["original_setup_pass"] = o_overall
        b["expanded_pick_pass"] = b["pass"]
        targets_out.append(b)
    doc = {
        "format": "scout_sequence_coins_robust_result_v1",
        "kind": "sequence_coins_hump_dip_robustness",
        "created_at": _now(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "tape": {
            "file": TAPE.name,
            "start": "2026-01-01",
            "end": "2026-08-12",
            "unseen_days": N_DAYS,
            "tune_days": TUNE_DAYS,
            "test_days": N_DAYS - TUNE_DAYS,
            "read_days_92_122": False,
        },
        "cost": {
            "cost_rt": COST_RT,
            "charged": "once on exit",
            "stop": "same as entry move X",
        },
        "min_trades_per_half": MIN_TRADES,
        "expanded_grid": GRID,
        "grid_size": (len(GRID["windows_min"]) * len(GRID["entry_moves_pct"])
                      * len(GRID["pullback_fracs"]) * len(GRID["goals_pct"])
                      * len(GRID["holds_min"])),
        "shuffle": {
            "runs": N_SHUFFLES,
            "seed_base": SHUFFLE_BASE_SEED,
            "rule": ("permute whole UTC day blocks inside tune half and "
                     "test half, stitch each day at previous close; winner "
                     "main pass uses expanded-grid reselection on shuffled "
                     "tune half; neighbour and swap rows use fixed setting "
                     "on the same 20 shuffled tapes"),
        },
        "targets": targets_out,
        "elapsed_s": round(time.time() - t0, 2),
    }
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = HERE / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    print(f"wrote {out_path} elapsed={doc['elapsed_s']}s", flush=True)
    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = HERE / report_path
    report_path.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
