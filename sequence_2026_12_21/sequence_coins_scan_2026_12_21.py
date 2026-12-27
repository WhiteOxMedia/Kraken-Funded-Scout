"""Coin repeat scan: hump family and dip family on the back tape (paper only).

Batch: rambo (Rambo worker).  Tape: race_bars_back.npz, first 224 days
(2026-01-01..2026-08-12), 13 tape coins.  Never reads live files.

Patterns (1-minute closes, move window W = 5 or 15 minutes):
  hump: fast rise (close >= close[W] * (1+X)), then a pullback of
        P = 0.25*X from the high, then entry on the resumption
        (close >= pullback low * (1+P)).
  dip:  fast fall (close <= close[W] * (1-X)), then a bounce of
        P = 0.25*X from the low, then entry on the turn up
        (close >= low * (1+P)).
  Entry is at the open of the next minute bar.

Grid per coin and pattern:
  X entry move: 0.5, 1.0, 1.5, 2.0, 2.5, 3.0 %
  stop: same size as the entry move X
  goal: 2, 3, 5 %
  hold cap: 60, 120, 240 minutes
  W: 5 or 15 minutes
  = 108 settings per coin and pattern.

Cost: contest 0.08% round trip, charged once on exit.
Tune half = first 112 days; test half = second 112 days.
Pick the best setting on the tune half only (tune trades >= 10).
Pass rule: tune trades >= 10 and tune net > 0 and test trades >= 10 and
test net > 0 and test net > max of 20 shuffle runs.
Shuffle: permute whole UTC day blocks inside tune half and inside test
half, stitch each day at the previous close, run the same grid, pick the
best setting on the shuffled tune half, measure the shuffled test half.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
SPEC = HERE / "sweep_specs" / "sequence_coins_rambo.json"
OUT_JSON = HERE / "sweep_out" / "sequence_coins_rambo.json"
OUT_MD = HERE / "SEQUENCE_COINS_RAMBO_REPORT.md"

N_DAYS = 224
TUNE_DAYS = N_DAYS // 2          # 112
T_END = N_DAYS * 1440
TUNE_END = TUNE_DAYS * 1440
COST_RT = 0.0008
STRESS_RT = 0.0012
MIN_TRADES = 10
N_SHUFFLES = 20
SHUFFLE_BASE_SEED = 20261221

PATTERNS = ("hump", "dip")
WINDOWS = (5, 15)
MOVES_PCT = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
GOALS_PCT = (2.0, 3.0, 5.0)
HOLDS = (60, 120, 240)
PULLBACK_FRAC = 0.25

# Funded contest list (13 coins), from sandbox/funded13.py PAIRS ("the plan
# list").  Read from the branch file when it exists, else use this copy.
FUNDED_CONTEST_FALLBACK = [
    "XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
    "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD",
]


def _now():
    return datetime.now(timezone.utc).isoformat()


def _load_funded_contest_list():
    p = HERE.parent / "sandbox" / "funded13.py"
    try:
        txt = p.read_text(encoding="utf-8")
        start = txt.index("PAIRS = [")
        end = txt.index("]", start)
        body = txt[start + len("PAIRS = ["):end]
        vals = [v.strip().strip('"').strip("'") for v in body.split(",")]
        vals = [v for v in vals if v]
        if vals:
            return vals
    except Exception:
        pass
    return list(FUNDED_CONTEST_FALLBACK)


# Worker globals
_W = {}


def _load_tape_data(tape_path, days):
    z = np.load(str(tape_path))
    meta = json.loads(META.read_text(encoding="utf-8"))
    coins = list(meta.get("coins") or [])
    n = int(days) * 1440
    out = {}
    for c in coins:
        arr = {}
        for k in ("O", "H", "L", "C"):
            key = f"{c}_{k}"
            if key not in z.files:
                arr = None
                break
            arr[k] = np.asarray(z[key][:n], dtype=np.float32)
        if arr is None:
            continue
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
    return out, meta, coins


def _init_worker(tape_path, days):
    data, meta, coins = _load_tape_data(tape_path, days)
    _W.clear()
    _W.update({"data": data, "coins": coins, "meta": meta})


def gen_signals(arr, pattern, W, X, T_end):
    """Causal state machine on 1-minute closes; entry at next bar open.

    Returns (entry_t, entry_px) numpy arrays.
    """
    C = arr["C"].tolist()
    O = arr["O"].tolist()
    V = arr["valid"].tolist()
    n = min(int(T_end), len(C))
    P = float(X) * PULLBACK_FRAC
    ts = []
    pxs = []
    if pattern == "hump":
        state = 0
        high = 0.0
        low = 0.0
        for t in range(W, n):
            if not V[t]:
                continue
            ct = C[t]
            if state == 0:
                if V[t - W] and ct >= C[t - W] * (1.0 + X):
                    high = ct
                    state = 1
                continue
            if state == 1:
                if ct > high:
                    high = ct
                elif ct <= high * (1.0 - P):
                    low = ct
                    state = 2
                continue
            if ct < low:
                low = ct
            elif ct >= low * (1.0 + P):
                te = t + 1
                if te < n and V[te] and O[te] > 0:
                    ts.append(te)
                    pxs.append(O[te])
                state = 0
    elif pattern == "dip":
        state = 0
        low = 0.0
        for t in range(W, n):
            if not V[t]:
                continue
            ct = C[t]
            if state == 0:
                if V[t - W] and ct <= C[t - W] * (1.0 - X):
                    low = ct
                    state = 1
                continue
            if ct < low:
                low = ct
            elif ct >= low * (1.0 + P):
                te = t + 1
                if te < n and V[te] and O[te] > 0:
                    ts.append(te)
                    pxs.append(O[te])
                state = 0
    else:
        raise ValueError(f"unknown pattern: {pattern}")
    return (np.asarray(ts, dtype=np.int64),
            np.asarray(pxs, dtype=np.float64))


def evaluate_entries(arr, ent_t, ent_px, X, goals, holds, T_end, cost_rt):
    """Fixed goal/stop/time exits. stop wins a same-bar tie (stop_first).

    Returns dict (goal, hold) -> (nets list, days list).
    """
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
    """Pick best setting on the tune half only (tune trades >= 10)."""
    valid = [s for s in settings if s["tune_trades"] >= MIN_TRADES]
    pool = valid if valid else [s for s in settings if s["tune_trades"] > 0]
    if not pool:
        pool = settings
    return max(pool, key=lambda s: (
        round(s["tune_net_pct"], 6), s["tune_trades"],
        -s["window_min"], -s["entry_move_pct"], -s["goal_pct"],
        -s["hold_min"]))


def _scan_grid(arr, pattern, T_end, cost_rt):
    """Evaluate all 108 settings; return list of setting summary dicts."""
    goals = [g / 100.0 for g in GOALS_PCT]
    settings = []
    for W in WINDOWS:
        for Xp in MOVES_PCT:
            X = Xp / 100.0
            ent_t, ent_px = gen_signals(arr, pattern, W, X, T_end)
            if len(ent_t) == 0:
                for Gp in GOALS_PCT:
                    for H in HOLDS:
                        settings.append({
                            "window_min": W, "entry_move_pct": Xp,
                            "goal_pct": Gp, "hold_min": H,
                            "tune_trades": 0, "tune_net_pct": 0.0,
                            "test_trades": 0, "test_net_pct": 0.0,
                        })
                continue
            ev = evaluate_entries(arr, ent_t, ent_px, X, goals, HOLDS,
                                  T_end, cost_rt)
            for Gp in GOALS_PCT:
                for H in HOLDS:
                    nets, days = ev[(Gp / 100.0, H)]
                    tn, tnet, sn, snet = _split_stats(nets, days)
                    settings.append({
                        "window_min": W, "entry_move_pct": Xp,
                        "goal_pct": Gp, "hold_min": H,
                        "tune_trades": tn, "tune_net_pct": tnet,
                        "test_trades": sn, "test_net_pct": snet,
                    })
    return settings


def _shuffle_coin(arr, rng, days=N_DAYS):
    """Permute whole UTC day blocks inside tune and test halves; stitch."""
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


def _task(task):
    coin, pattern, n_shuffles, cost_rt, min_trades = task
    arr = _W["data"].get(coin)
    if arr is None:
        return None
    global MIN_TRADES
    MIN_TRADES = int(min_trades)
    t0 = time.time()
    real_settings = _scan_grid(arr, pattern, T_END, cost_rt)
    best = _select_best(real_settings)
    reasons = []
    if best["tune_trades"] < MIN_TRADES:
        reasons.append("tune_trades<10")
    if best["test_trades"] < MIN_TRADES:
        reasons.append("test_trades<10")
    if best["tune_net_pct"] <= 0.0:
        reasons.append("tune_net<=0")
    if best["test_net_pct"] <= 0.0:
        reasons.append("test_net<=0")

    sh_nets = []
    sh_best_rows = []
    coin_idx = _W["coins"].index(coin) if coin in _W["coins"] else 0
    pat_idx = PATTERNS.index(pattern)
    for rep in range(int(n_shuffles)):
        rng = np.random.default_rng(
            SHUFFLE_BASE_SEED + 100003 * coin_idx + 1009 * pat_idx + 97 * rep)
        sh_arr = _shuffle_coin(arr, rng)
        sh_settings = _scan_grid(sh_arr, pattern, T_END, cost_rt)
        sh_best = _select_best(sh_settings)
        sh_nets.append(float(sh_best["test_net_pct"]))
        sh_best_rows.append({
            "rep": rep,
            "window_min": sh_best["window_min"],
            "entry_move_pct": sh_best["entry_move_pct"],
            "goal_pct": sh_best["goal_pct"],
            "hold_min": sh_best["hold_min"],
            "tune_trades": sh_best["tune_trades"],
            "tune_net_pct": round(sh_best["tune_net_pct"], 6),
            "test_trades": sh_best["test_trades"],
            "test_net_pct": round(sh_best["test_net_pct"], 6),
        })
    if sh_nets:
        sh_max = max(sh_nets)
        sh_med = float(np.median(sh_nets))
    else:
        sh_max = None
        sh_med = None
    beats = bool(sh_max is not None and best["test_net_pct"] > sh_max)
    if not beats:
        reasons.append("test_net<=shuffle_max")
    passed = len(reasons) == 0
    row = {
        "coin": coin,
        "pattern": pattern,
        "best_setting": {
            "window_min": best["window_min"],
            "entry_move_pct": best["entry_move_pct"],
            "stop_pct": best["entry_move_pct"],
            "goal_pct": best["goal_pct"],
            "hold_min": best["hold_min"],
            "pullback_or_bounce_pct": round(
                PULLBACK_FRAC * best["entry_move_pct"], 4),
        },
        "tune_trades": best["tune_trades"],
        "tune_net_pct": round(best["tune_net_pct"], 6),
        "test_trades": best["test_trades"],
        "test_net_pct": round(best["test_net_pct"], 6),
        "shuffle_runs": int(n_shuffles),
        "shuffle_max_pct": round(sh_max, 6) if sh_max is not None else None,
        "shuffle_median_pct": round(sh_med, 6) if sh_med is not None else None,
        "shuffle_test_nets_pct": [round(v, 6) for v in sh_nets],
        "shuffle_selected_settings": sh_best_rows,
        "beats_shuffle": beats,
        "pass": passed,
        "reasons": reasons,
        "elapsed_s": round(time.time() - t0, 2),
    }
    return row


def _fmt_setting(s):
    return (f"W{s['window_min']} X{s['entry_move_pct']:g}% "
            f"G{s['goal_pct']:g}% H{s['hold_min']}")


def build_report(doc):
    lines = []
    lines.append("# Sequence coin repeat scan — hump and dip (back tape)")
    lines.append("")
    lines.append(f"- Created: {doc['created_at']}")
    lines.append(f"- Batch: `{doc['batch']}`; worker: Rambo; paper only.")
    lines.append(f"- Tape: `{doc['tape']['file']}` strict unseen window "
                 f"{doc['tape']['start']}..{doc['tape']['end']} "
                 f"({doc['tape']['unseen_days']} days); only these days are "
                 "read; the 39 overlap days (2026-08-13..2026-09-21) are "
                 "not read.")
    lines.append(f"- Cost: contest {doc['cost']['cost_rt'] * 100:.2f}% round "
                 "trip, charged once on exit "
                 f"(stress {doc['cost']['stress_rt'] * 100:.2f}%).")
    lines.append("- Tune half: first 112 days. Test half: second 112 days. "
                 "Best setting is picked on the tune half only "
                 f"(tune trades >= {doc['min_trades_per_half']}).")
    lines.append("- Pass rule: tune net > 0, test net > 0, test trades >= "
                 f"{doc['min_trades_per_half']}, and test net > the max of "
                 f"{doc['shuffle']['runs']} shuffle runs. "
                 + doc["shuffle"]["rule"])
    lines.append("")
    lines.append("## Coins")
    lines.append("")
    lines.append("- Tape coins (" + str(len(doc["coins_in_tape"])) + "): "
                 + ", ".join(doc["coins_in_tape"]) + ".")
    lines.append("- Funded contest list (" + str(len(doc["funded_contest_list"]))
                 + "): " + ", ".join(doc["funded_contest_list"]) + ".")
    lines.append("- Tape coins in the Funded contest list: "
                 + ", ".join(doc["coins_in_contest"]) + ".")
    lines.append("- Tape coins not in the Funded contest list: "
                 + (", ".join(doc["coins_not_in_contest"])
                    if doc["coins_not_in_contest"] else "none") + ".")
    lines.append("")
    lines.append("## Patterns and grid")
    lines.append("")
    lines.append("- Hump: fast rise of X% over 5 or 15 minutes; pullback of "
                 "P = 0.25 x X% from the high; entry on the resumption "
                 "(close rises P% from the pullback low).")
    lines.append("- Dip: fast fall of X% over 5 or 15 minutes; bounce of "
                 "P = 0.25 x X% from the low; entry on the turn up "
                 "(close rises P% from the low).")
    lines.append("- Entry: open of the next 1-minute bar after the trigger "
                 "close. Exit: goal, stop = entry move X, hold cap; stop wins "
                 "a same-bar tie. Grid: W 5/15 x X 0.5/1.0/1.5/2.0/2.5/3.0% "
                 "x goal 2/3/5% x hold 60/120/240 min = 108 settings per "
                 "coin and pattern.")
    lines.append("")
    s = doc["summary"]
    lines.append("## Pass table (all coins and patterns)")
    lines.append("")
    lines.append("| Coin | Pattern | Best setting | Tune net % (n) | "
                 "Test net % (n) | Shuffle max % | Result | Fail reason |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in doc["rows"]:
        res = "PASS" if r["pass"] else "FAIL"
        reason = ", ".join(r["reasons"]) if r["reasons"] else "-"
        sh = ("None" if r["shuffle_max_pct"] is None
              else f"{r['shuffle_max_pct']:.4f}")
        lines.append(
            f"| {r['coin']} | {r['pattern']} | "
            f"{_fmt_setting(r['best_setting'])} | "
            f"{r['tune_net_pct']:.4f} ({r['tune_trades']}) | "
            f"{r['test_net_pct']:.4f} ({r['test_trades']}) | {sh} | "
            f"{res} | {reason} |")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Rows tested: {s['rows_tested']} "
                 f"({s['coins_tested']} coins x 2 patterns).")
    lines.append(f"- Pass: {s['pass_count']}. Fail: {s['fail_count']}.")
    lines.append("- Fail reasons (rows can have more than one): "
                 + ", ".join(f"{k}={v}" for k, v in s["fail_reasons"].items())
                 + ".")
    top = s.get("top_three_by_test_net_that_beat_shuffle") or []
    lines.append("")
    lines.append("## Top three setups by test net that beat their shuffle")
    lines.append("")
    if not top:
        lines.append("- None. No coin and pattern beat its shuffle.")
    else:
        for i, r in enumerate(top, 1):
            lines.append(
                f"{i}. {r['coin']} {r['pattern']} "
                f"({_fmt_setting(r['best_setting'])}): test net "
                f"{r['test_net_pct']:.4f}%, tune net "
                f"{r['tune_net_pct']:.4f}%, shuffle max "
                f"{r['shuffle_max_pct']:.4f}%.")
    lines.append("")
    lines.append("## Limits")
    lines.append("")
    lines.append("- Simulation only. No live config, rule 71, live bot or "
                 "paper book setting was changed.")
    lines.append("- 1-minute OHLC bars cannot show the order inside a bar. "
                 "Stop wins a same-bar tie (stop_first).")
    lines.append("- Pullback/bounce size P = 0.25 x X is a fixed choice for "
                 "this scan; it is not tuned.")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", default="")
    ap.add_argument("--shuffles", type=int, default=None)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--spec", default=str(SPEC))
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--report", default=str(OUT_MD))
    args = ap.parse_args()
    t0 = time.time()
    spec = {}
    sp = Path(args.spec)
    if sp.exists():
        try:
            spec = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            spec = {}
    tape_path = HERE / spec.get("tape", TAPE.name)
    if not tape_path.exists():
        tape_path = TAPE
    meta = json.loads((HERE / spec.get("tape_meta", META.name)).read_text(
        encoding="utf-8"))
    days = int(spec.get("days", N_DAYS))
    cost_rt = float(spec.get("cost_rt", COST_RT))
    stress_rt = float(spec.get("stress_rt", STRESS_RT))
    min_trades = int(spec.get("min_trades_per_half", MIN_TRADES))
    n_shuffles = int(args.shuffles if args.shuffles is not None
                     else spec.get("shuffles", N_SHUFFLES))
    coins = list(meta.get("coins") or [])
    if args.coins:
        wanted = [c.strip() for c in args.coins.split(",") if c.strip()]
        coins = [c for c in coins if c in wanted]
    funded = _load_funded_contest_list()
    in_contest = [c for c in coins if c in set(funded)]
    not_in_contest = [c for c in coins if c not in set(funded)]

    tasks = [(c, p, n_shuffles, cost_rt, min_trades)
             for c in coins for p in PATTERNS]
    rows = []
    workers = max(1, min(int(args.workers), len(tasks)))
    if workers == 1:
        _init_worker(str(tape_path), days)
        for task in tasks:
            r = _task(task)
            if r:
                rows.append(r)
                print(f"{r['coin']} {r['pattern']} tune={r['tune_net_pct']}% "
                      f"test={r['test_net_pct']}% shmax="
                      f"{r['shuffle_max_pct']}% pass={r['pass']}", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                                 initargs=(str(tape_path), days)) as ex:
            futs = {ex.submit(_task, task): task for task in tasks}
            for fut in as_completed(futs):
                r = fut.result()
                if r:
                    rows.append(r)
                    print(f"{r['coin']} {r['pattern']} "
                          f"tune={r['tune_net_pct']}% "
                          f"test={r['test_net_pct']}% shmax="
                          f"{r['shuffle_max_pct']}% pass={r['pass']}",
                          flush=True)
    order = {c: i for i, c in enumerate(coins)}
    porder = {p: i for i, p in enumerate(PATTERNS)}
    rows.sort(key=lambda r: (order.get(r["coin"], 999),
                             porder.get(r["pattern"], 999)))
    passes = [r for r in rows if r["pass"]]
    fails = [r for r in rows if not r["pass"]]
    fail_reasons = {}
    for r in fails:
        for rs in r["reasons"]:
            fail_reasons[rs] = fail_reasons.get(rs, 0) + 1
    top = sorted(passes, key=lambda r: -r["test_net_pct"])[:3]
    doc = {
        "format": "scout_sequence_coins_result_v1",
        "kind": "sequence_coins_hump_dip_repeat",
        "created_at": _now(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "sent": False,
        "phone_push": False,
        "tape": {
            "file": tape_path.name,
            "start": "2026-01-01",
            "end": "2026-08-12",
            "unseen_days": days,
            "tune_days": TUNE_DAYS,
            "test_days": days - TUNE_DAYS,
            "read_days_92_122": False,
        },
        "coins_in_tape": coins,
        "funded_contest_list": funded,
        "coins_in_contest": in_contest,
        "coins_not_in_contest": not_in_contest,
        "patterns": {
            "hump": ("fast rise X% over 5 or 15 minutes, pullback P=0.25*X "
                     "from high, entry on resumption close >= low*(1+P)"),
            "dip": ("fast fall X% over 5 or 15 minutes, bounce P=0.25*X "
                    "from low, entry on turn up close >= low*(1+P)"),
            "entry": "open of next 1-minute bar after trigger close",
            "pullback_frac_of_move": PULLBACK_FRAC,
        },
        "grid": {
            "windows_min": list(WINDOWS),
            "entry_moves_pct": list(MOVES_PCT),
            "stop_pct": "same as entry move",
            "goals_pct": list(GOALS_PCT),
            "holds_min": list(HOLDS),
            "settings_per_coin_pattern": (len(WINDOWS) * len(MOVES_PCT)
                                          * len(GOALS_PCT) * len(HOLDS)),
        },
        "cost": {
            "cost_rt": cost_rt,
            "stress_rt": stress_rt,
            "path": "Kraken Funded (Scout) 0.08% round trip",
            "charged": "once on exit",
        },
        "min_trades_per_half": min_trades,
        "shuffle": {
            "runs": n_shuffles,
            "seed_base": SHUFFLE_BASE_SEED,
            "rule": ("permute whole UTC day blocks inside tune half and "
                     "inside test half, stitch each day at previous close, "
                     "run the same grid, pick the best setting on the "
                     "shuffled tune half, compare real test net to max "
                     "shuffled test net"),
        },
        "repeat_rule": ("tune trades >= min, tune net > 0, test trades >= "
                        "min, test net > 0, test net > max 20-shuffle test "
                        "net"),
        "rows": rows,
        "summary": {
            "coins_tested": len(coins),
            "rows_tested": len(rows),
            "pass_count": len(passes),
            "fail_count": len(fails),
            "fail_reasons": fail_reasons,
            "passes": [
                {"coin": r["coin"], "pattern": r["pattern"],
                 "best_setting": r["best_setting"],
                 "tune_net_pct": r["tune_net_pct"],
                 "test_net_pct": r["test_net_pct"],
                 "shuffle_max_pct": r["shuffle_max_pct"]}
                for r in passes],
            "top_three_by_test_net_that_beat_shuffle": [
                {"coin": r["coin"], "pattern": r["pattern"],
                 "best_setting": r["best_setting"],
                 "tune_net_pct": r["tune_net_pct"],
                 "test_net_pct": r["test_net_pct"],
                 "shuffle_max_pct": r["shuffle_max_pct"]}
                for r in top],
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = HERE / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    print(f"wrote {out_path} elapsed={doc['elapsed_s']}s")
    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = HERE / report_path
    report_path.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
