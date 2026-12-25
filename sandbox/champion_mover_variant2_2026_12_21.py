"""Champion mover variant 2 — watch-list path, paper only.

Changes from variant 1:
  1. Cooldown: one entry per coin per 60m or per 240m (no new watch row
     for that coin until the cooldown after its push entry ends).
  2. 5-minute trigger: 0.5%, 1.0%, 1.5% (0.05% removed). 6-hour move stays
     1.0%, 2.0%, 3.0%, both up and dip.
  3. Selection: "all" takes every watched coin (independent per coin, as
     before). "strongest" lets only the single strongest watcher by absolute
     6-hour move get the watch row at each 5-minute scan, one coin at a time,
     and holds it alone until exit or expiry.
  4. Exit: goal 3/5/8%, stop 1.5/2.5%, hold 120/240m, sell half at the goal
     and trail the rest by the stop distance (1.5% or 2.5%).
  5. Every result row prints trade count next to net.
  6. Full-window data only for forward books: tune and test each need at
     least 90% real 5m bars and the last real bar must be in Dec 16.
  7. Tune/test windows, 0.08% round-trip cost, $1,000 size, $0.10 push,
     console rotation window, and 20 day-block shuffles are unchanged.

Survivor gates (same as before): tune net > 0, test net > 0, and test net >
the 20-shuffle test maximum. Selection is on the tune half only.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (str(HERE), r"C:/Users/birds/Workspace/kraken_scout"):
    if p not in sys.path:
        sys.path.insert(0, p)

import champion_mover_watchpath_2026_12_21 as cm  # noqa: E402
import family_relatives_2026_12_21 as fr  # noqa: E402

OUT_JSON = HERE / "champion_mover_variant2_2026_12_21.json"
OUT_MD = HERE / "champion_mover_variant2_2026_12_21.md"
PROOF_LOG = HERE / "champion_mover_variant2_proof_2026_12_21.log"
LOG_PATH = HERE / "logs" / "champion_mover_variant2_2026_12_21.log"

STAKE = 1000.0
RT_FRAC = 0.0008
N_SHUFFLES = 20
MIN_TUNE_TRADES = 10
T0 = cm.T0
TB = cm.TB
N_TOTAL = cm.N_TOTAL
T_END = cm.T_END
BPD = cm.BPD

T6_LEVELS = [0.01, 0.02, 0.03]
T5_LEVELS = [0.005, 0.010, 0.015]
COOLDOWNS = [60, 240]
GOALS = [0.03, 0.05, 0.08]
STOPS = [0.015, 0.025]
HOLDS = [120, 240]


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%SZ} {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def entry_defs():
    out = {}
    for direction in ("up", "dip"):
        for t6 in T6_LEVELS:
            for t5 in T5_LEVELS:
                key = f"{direction}_t6_{t6*100:g}_t5_{t5*100:g}"
                out[key] = {
                    "key": key, "direction": direction, "t6": t6, "t5": t5,
                    "label": (f"{'up' if direction == 'up' else 'down'} "
                              f"{t6*100:g}% over 6h, then "
                              f"{'up' if direction == 'up' else 'down'} "
                              f"{t5*100:g}% in 5m"),
                }
    return out


def exit_defs():
    out = {}
    for goal in GOALS:
        for stop in STOPS:
            for hold in HOLDS:
                key = f"g{goal*100:g}_s{stop*100:g}_h{hold}_half_trail"
                out[key] = {
                    "key": key, "goal": goal, "stop": stop, "hold_min": hold,
                    "hold_bars": int(round(hold / 5.0)),
                    "trail": stop,
                    "label": (f"goal {goal*100:g}%, stop {stop*100:g}%, "
                              f"hold {hold}m, sell half at goal, trail rest "
                              f"{stop*100:g}%"),
                }
    return out


ENTRY = entry_defs()
EXIT = exit_defs()
ENTRY_KEYS = list(ENTRY.keys())
EXIT_KEYS = list(EXIT.keys())


def signal_masks_v2(bars, entry_keys=None):
    if entry_keys is None:
        entry_keys = ENTRY_KEYS
    OK = bars["OK"]
    C = bars["C"]
    masks = {k: np.zeros(N_TOTAL, dtype=bool) for k in entry_keys}
    valid = np.zeros(N_TOTAL, dtype=bool)
    valid[72:] = (OK[72:] & OK[71:-1] & OK[:-72]
                  & np.isfinite(C[72:]) & np.isfinite(C[71:-1]) & np.isfinite(C[:-72])
                  & (C[:-72] > 0) & (C[71:-1] > 0) & (C[72:] > 0))
    r6 = np.full(N_TOTAL, np.nan)
    r5 = np.full(N_TOTAL, np.nan)
    r6[72:] = C[72:] / C[:-72] - 1.0
    r5[72:] = C[72:] / C[71:-1] - 1.0
    for k in entry_keys:
        d = ENTRY[k]
        if d["direction"] == "up":
            masks[k] = valid & (r6 >= d["t6"] - 1e-12) & (r5 >= d["t5"] - 1e-12)
        else:
            masks[k] = valid & (r6 <= -d["t6"] + 1e-12) & (r5 <= -d["t5"] + 1e-12)
    return masks, r6


def _exit_partial_trail(bars, k, entry, ex, hi):
    """Partial at goal + trail on rest. Returns (j, exit_ratio, why, partial, legs)."""
    start = k + 1
    hold_bars = ex["hold_bars"]
    end = min(start + hold_bars, hi)
    if start >= end:
        return None
    O = bars["O"]; H = bars["H"]; L = bars["L"]; C = bars["C"]
    stop_px = entry * (1.0 - ex["stop"])
    goal_px = entry * (1.0 + ex["goal"])
    trail = ex["trail"]
    remaining = 1.0
    proceeds = 0.0
    partial = False
    peak = entry
    trail_stop = stop_px
    legs = []
    exit_idx = end - 1
    why = "hold"
    for j in range(start, end):
        op = float(O[j]); hi_px = float(H[j]); lo = float(L[j]); cl = float(C[j])
        level = stop_px if not partial else max(stop_px, trail_stop)
        if lo <= level:
            px = min(op, level)
            proceeds += remaining * px
            legs.append(("stop" if not partial else "trail",
                         round(remaining, 6), round(px, 8)))
            remaining = 0.0
            exit_idx = j
            why = "stop" if not partial else "trail"
            break
        if (not partial) and hi_px >= goal_px:
            px = max(op, goal_px)
            proceeds += 0.5 * px
            legs.append(("half_goal", 0.5, round(px, 8)))
            remaining = 0.5
            partial = True
            peak = max(peak, hi_px)
            trail_stop = max(stop_px, peak * (1.0 - trail))
        elif partial and hi_px > peak:
            peak = hi_px
            trail_stop = max(stop_px, peak * (1.0 - trail))
        if (j - start + 1) >= hold_bars:
            if remaining > 0:
                proceeds += remaining * cl
                legs.append(("hold", round(remaining, 6), round(cl, 8)))
                remaining = 0.0
                exit_idx = j
                why = "hold"
            break
    if remaining > 0:
        j = end - 1
        px = float(C[j])
        proceeds += remaining * px
        legs.append(("hold", round(remaining, 6), round(px, 8)))
        exit_idx = j
        why = "hold"
    return exit_idx, proceeds / entry, why, partial, legs


def run_coin_setting(bars, prep, exit_key, cooldown_min, hi,
                     collect=False):
    """One coin, one entry/cooldown/exit setting on [lo, hi) implied by prep."""
    ex = EXIT[exit_key]
    TS = bars["TS"]
    sig = prep["sig"]; push_idx = prep["push_idx"]; push_px = prep["push_px"]
    wait_end = prep["wait_end"]; push_off = prep["push_off"]
    active = -1
    cooldown_until = 0
    cooldown_s = int(cooldown_min) * 60
    n = 0; wins = 0; net_sum = 0.0
    why_counts = {"stop": 0, "trail": 0, "hold": 0}
    partial_count = 0
    monthly = {}
    trades = [] if collect else None
    for m in range(len(sig)):
        s = int(sig[m])
        add_bar = s + 1
        if add_bar <= active:
            continue
        add_ts = int(TS[s]) + 300
        if add_ts < cooldown_until:
            continue
        k = int(push_idx[m])
        if k < 0:
            active = max(active, int(wait_end[m]) - 1)
            continue
        if k + 1 >= hi:
            active = max(active, k)
            continue
        entry = float(push_px[m])
        if not np.isfinite(entry) or entry <= 0:
            active = max(active, int(wait_end[m]) - 1)
            continue
        out = _exit_partial_trail(bars, k, entry, ex, hi)
        if out is None:
            active = max(active, k)
            continue
        j, ratio, why, partial, legs = out
        net = STAKE * (ratio - 1.0 - RT_FRAC)
        n += 1
        wins += int(net > 0)
        net_sum += net
        why_counts[why] = why_counts.get(why, 0) + 1
        partial_count += int(partial)
        push_ts = int(TS[k]) + int(round(float(push_off[m])))
        active = max(active, j)
        cooldown_until = push_ts + cooldown_s
        if collect:
            month = datetime.fromtimestamp(push_ts, timezone.utc).strftime("%Y-%m")
            md = monthly.setdefault(month, {"n": 0, "net": 0.0, "wins": 0})
            md["n"] += 1; md["net"] += float(net); md["wins"] += int(net > 0)
            trades.append({
                "signal_idx": s, "signal_ts": int(TS[s]),
                "signal_iso": datetime.fromtimestamp(int(TS[s]), timezone.utc).isoformat(timespec="seconds"),
                "push_idx": k, "push_ts": push_ts,
                "push_iso": datetime.fromtimestamp(push_ts, timezone.utc).isoformat(timespec="seconds"),
                "push_px": round(entry, 8), "watch_entry": round(float(bars["C"][s]), 8),
                "exit_idx": j, "exit_ts": int(TS[j]),
                "exit_iso": datetime.fromtimestamp(int(TS[j]), timezone.utc).isoformat(timespec="seconds"),
                "exit_ratio": round(float(ratio), 6), "why": why,
                "partial": bool(partial), "legs": legs,
                "net": round(float(net), 4), "month": month,
            })
    return {"n": int(n), "wins": int(wins), "net": round(float(net_sum), 2),
            "win_rate": round(wins / n, 4) if n else None,
            "why": why_counts, "partials": int(partial_count),
            "monthly": monthly, "trades": trades}


def choose_tune(grid, entry_keys, cooldown, exit_keys):
    """Pick best setting on tune net: tune n>=10, fallback n>=1, then all."""
    cands = [(e, c, x) for e in entry_keys for c in cooldown for x in exit_keys]

    def pick(min_n):
        viable = [z for z in cands if grid[z]["tune"]["n"] >= min_n]
        if not viable:
            return None
        pos = [z for z in viable if grid[z]["tune"]["net"] > 0]
        pool = pos if pos else viable
        return max(pool, key=lambda z: (grid[z]["tune"]["net"],
                                         grid[z]["tune"]["n"],
                                         -ENTRY_KEYS.index(z[0]),
                                         -COOLDOWNS.index(z[1]),
                                         -EXIT_KEYS.index(z[2])))
    return pick(MIN_TUNE_TRADES) or pick(1) or pick(0)


def shuffle_test_one(bars_base, entry_key, exit_key, cooldown_min,
                     seed_base):
    """20 day-block shuffles for one selected per-coin setting."""
    vals = []
    for rep in range(N_SHUFFLES):
        rng = np.random.default_rng(seed_base + 97 * rep)
        sb = fr.shuffle_bars(bars_base, rng, BPD)
        masks, _r6 = signal_masks_v2(sb, [entry_key])
        prep = cm.prep_entry(sb, entry_key, TB, N_TOTAL, PUSH_FRAC, masks=masks)
        r = run_coin_setting(sb, prep, exit_key, cooldown_min, N_TOTAL)
        vals.append(float(r["net"]))
    return vals


PUSH_FRAC = 0.0009


def run_coin(task):
    coin, coin_idx, full_window = task
    t0 = time.time()
    try:
        bars, src = cm.load_coin_bars(coin)
        masks, r6 = signal_masks_v2(bars)
        prep_t = {}; prep_e = {}
        for ek in ENTRY_KEYS:
            prep_t[ek] = cm.prep_entry(bars, ek, 0, TB, PUSH_FRAC, masks=masks)
            prep_e[ek] = cm.prep_entry(bars, ek, TB, N_TOTAL, PUSH_FRAC, masks=masks)
        grid = {}
        for ek in ENTRY_KEYS:
            for cd in COOLDOWNS:
                for xk in EXIT_KEYS:
                    rt = run_coin_setting(bars, prep_t[ek], xk, cd, TB)
                    re = run_coin_setting(bars, prep_e[ek], xk, cd, N_TOTAL)
                    grid[(ek, cd, xk)] = {
                        "entry": ek, "cooldown": cd, "exit": xk,
                        "tune": {"n": rt["n"], "wins": rt["wins"], "net": rt["net"],
                                 "win_rate": rt["win_rate"], "partials": rt["partials"],
                                 "why": rt["why"]},
                        "test": {"n": re["n"], "wins": re["wins"], "net": re["net"],
                                 "win_rate": re["win_rate"], "partials": re["partials"],
                                 "why": re["why"]},
                    }
        selected = {}
        for direction in ("up", "dip"):
            ens = [e for e in ENTRY_KEYS if ENTRY[e]["direction"] == direction]
            ek, cd, xk = choose_tune(grid, ens, COOLDOWNS, EXIT_KEYS)
            g = grid[(ek, cd, xk)]
            vals = shuffle_test_one(
                bars, ek, xk, cd,
                20261221 + 100003 * int(coin_idx) + (1009 if direction == "up" else 2017))
            smax = max(vals) if vals else 0.0
            s = {
                "coin": coin, "family": direction, "entry": ek, "exit": xk,
                "cooldown_min": int(cd),
                "entry_label": ENTRY[ek]["label"],
                "exit_label": EXIT[xk]["label"],
                "tune": dict(g["tune"]), "test": dict(g["test"]),
                "shuffle_nets": [round(float(v), 2) for v in vals],
                "shuffle_max": round(float(smax), 2),
                "gates": {
                    "tune_positive": bool(g["tune"]["net"] > 0),
                    "test_positive": bool(g["test"]["net"] > 0),
                    "beats_shuffle": bool(g["test"]["net"] > smax),
                },
                "survivor": bool(g["tune"]["net"] > 0 and g["test"]["net"] > 0
                                 and g["test"]["net"] > smax),
                "full_window": bool(full_window),
            }
            s["fail_reasons"] = []
            if not s["gates"]["tune_positive"]:
                s["fail_reasons"].append("tune_not_positive")
            if not s["gates"]["test_positive"]:
                s["fail_reasons"].append("test_not_positive")
            if not s["gates"]["beats_shuffle"]:
                s["fail_reasons"].append("does_not_beat_shuffle")
            # collect monthly + trades for selected setting
            rt = run_coin_setting(bars, prep_t[ek], xk, cd, TB, collect=False)
            re = run_coin_setting(bars, prep_e[ek], xk, cd, N_TOTAL, collect=True)
            s["monthly"] = {mk: {"n": v["n"], "net": round(v["net"], 2),
                                 "wins": v["wins"]}
                            for mk, v in sorted(re["monthly"].items())}
            s["test_trades_detail"] = re["trades"]
            s["tune_n"] = rt["n"]; s["tune_net"] = rt["net"]
            s["test_n"] = re["n"]; s["test_net"] = re["net"]
            selected[direction] = s
        # compact grid for pooled reporting
        grid_rows = []
        for (ek, cd, xk), v in grid.items():
            grid_rows.append({
                "entry": ek, "cooldown": cd, "exit": xk,
                "tune_n": v["tune"]["n"], "tune_net": v["tune"]["net"],
                "test_n": v["test"]["n"], "test_net": v["test"]["net"],
            })
        return {"coin": coin, "pair": coin[:-3] + "/USD", "source": src,
                "full_window": bool(full_window), "family_selected": selected,
                "grid": grid_rows, "seconds": round(time.time() - t0, 1)}
    except Exception as exc:
        return {"coin": coin, "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc()[-2000:],
                "seconds": round(time.time() - t0, 1)}


def build_events(coin_bars, coin_keys, entry_key, masks_by_coin, lo, hi, r6_by_coin):
    """Merge all signal candidates across coins, sorted by bar index."""
    out = {k: [] for k in ("s", "coin", "strength", "push_idx", "push_px",
                           "push_off", "wait_end")}
    coin_idx = {c: i for i, c in enumerate(coin_keys)}
    for c in coin_keys:
        bars = coin_bars[c]
        masks = masks_by_coin[c]
        prep = cm.prep_entry(bars, entry_key, lo, hi, PUSH_FRAC, masks=masks)
        s = prep["sig"]
        if len(s) == 0:
            continue
        out["s"].append(s.astype(np.int64))
        out["coin"].append(np.full(len(s), coin_idx[c], dtype=np.int32))
        out["strength"].append(np.abs(r6_by_coin[c][s]).astype(float))
        out["push_idx"].append(prep["push_idx"].astype(np.int64))
        out["push_px"].append(prep["push_px"].astype(float))
        out["push_off"].append(prep["push_off"].astype(float))
        out["wait_end"].append(prep["wait_end"].astype(np.int64))
    if not out["s"]:
        return {k: np.empty(0, dtype=float if k in ("strength", "push_px", "push_off") else np.int64)
                for k in out}
    res = {}
    for k in out:
        res[k] = np.concatenate(out[k])
    order = np.argsort(res["s"], kind="stable")
    for k in res:
        res[k] = res[k][order]
    return res


def run_strongest(events, coin_keys, coin_bars, exit_key, cooldown_min, hi,
                  collect=False):
    """Single strongest watched coin at each scan; one global position alone."""
    ex = EXIT[exit_key]
    n_ev = len(events["s"])
    n_coin = len(coin_keys)
    if n_ev == 0:
        return {"n": 0, "wins": 0, "net": 0.0, "win_rate": None,
                "monthly": {}, "trades": [] if collect else None,
                "why": {"stop": 0, "trail": 0, "hold": 0}, "partials": 0}
    s_arr = events["s"]
    coin_arr = events["coin"]
    strength_arr = events["strength"]
    push_idx_arr = events["push_idx"]
    push_px_arr = events["push_px"]
    push_off_arr = events["push_off"]
    wait_end_arr = events["wait_end"]
    TS = coin_bars[coin_keys[0]]["TS"]
    cooldown_s = int(cooldown_min) * 60
    cooldown_until = np.zeros(n_coin, dtype=np.int64)
    min_s = int(s_arr[0])
    idx = 0
    n = 0; wins = 0; net_sum = 0.0
    why_counts = {"stop": 0, "trail": 0, "hold": 0}
    partial_count = 0
    monthly = {}
    trades = [] if collect else None
    while idx < n_ev:
        idx = int(np.searchsorted(s_arr, min_s, side="left"))
        if idx >= n_ev:
            break
        s_cur = int(s_arr[idx])
        j = idx + 1
        while j < n_ev and int(s_arr[j]) == s_cur:
            j += 1
        add_ts = int(TS[s_cur]) + 300
        best = -1
        best_st = -1.0
        for p in range(idx, j):
            c = int(coin_arr[p])
            if add_ts < int(cooldown_until[c]):
                continue
            st = float(strength_arr[p])
            if st > best_st:
                best_st = st
                best = p
        if best < 0:
            min_s = s_cur + 1
            idx = j
            continue
        c = int(coin_arr[best])
        coin = coin_keys[c]
        bars = coin_bars[coin]
        k = int(push_idx_arr[best])
        if k >= 0 and k + 1 < hi:
            entry = float(push_px_arr[best])
            out = _exit_partial_trail(bars, k, entry, ex, hi)
            if out is not None:
                jexit, ratio, why, partial, legs = out
                net = STAKE * (ratio - 1.0 - RT_FRAC)
                push_ts = int(TS[k]) + int(round(float(push_off_arr[best])))
                cooldown_until[c] = push_ts + cooldown_s
                n += 1
                wins += int(net > 0)
                net_sum += net
                why_counts[why] = why_counts.get(why, 0) + 1
                partial_count += int(partial)
                if collect:
                    month = datetime.fromtimestamp(push_ts, timezone.utc).strftime("%Y-%m")
                    md = monthly.setdefault(month, {"n": 0, "net": 0.0, "wins": 0})
                    md["n"] += 1; md["net"] += float(net); md["wins"] += int(net > 0)
                    trades.append({
                        "coin": coin, "signal_idx": s_cur,
                        "signal_ts": int(TS[s_cur]),
                        "push_idx": k, "push_ts": push_ts,
                        "push_px": round(entry, 8),
                        "exit_idx": jexit, "exit_ts": int(TS[jexit]),
                        "exit_ratio": round(float(ratio), 6), "why": why,
                        "partial": bool(partial), "legs": legs,
                        "net": round(float(net), 4), "month": month,
                    })
                min_s = int(jexit)
                idx = j
                continue
            min_s = max(s_cur + 1, k)
            idx = j
            continue
        min_s = max(s_cur + 1, int(wait_end_arr[best]) - 1)
        idx = j
    return {"n": int(n), "wins": int(wins), "net": round(float(net_sum), 2),
            "win_rate": round(wins / n, 4) if n else None,
            "monthly": monthly, "trades": trades,
            "why": why_counts, "partials": int(partial_count)}


def full_window_eligible():
    """Use prior eligible set and select real full-window coins for variant 2."""
    prev = json.loads((HERE / "champion_mover_watchpath_2026_12_21.json").read_text(
        encoding="utf-8"))
    eligible = []
    dropped = []
    for e in prev["eligible_detail"]:
        coin = e["coin"]
        bars, src = cm.load_coin_bars(coin)
        ts = bars["TS"]; ok = bars["OK"]
        last_ok = int(ts[ok][-1]) if ok.any() else 0
        full = bool(e["tune_pct"] >= 90.0 and e["test_pct"] >= 90.0
                    and last_ok >= T_END - 86400)
        rec = {"coin": coin, "source": src, "tune_pct": e["tune_pct"],
               "test_pct": e["test_pct"], "last_ok_ts": last_ok,
               "last_ok": datetime.fromtimestamp(last_ok, timezone.utc).isoformat(timespec="seconds")
               if last_ok else None, "full_window": full}
        (eligible if full else dropped).append(rec)
    return eligible, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--shuffles", type=int, default=N_SHUFFLES)
    ap.add_argument("--coins", default="")
    ap.add_argument("--skip-strongest", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    contest = cm.contest_pairs()
    elig, dropped = full_window_eligible()
    elig_coins = [e["coin"] for e in elig]
    if args.coins:
        wanted = [c.strip() for c in args.coins.split(",") if c.strip()]
    else:
        wanted = elig_coins
    if args.limit:
        wanted = wanted[:args.limit]
    log(f"start variant2 eligible={len(elig_coins)} dropped={len(dropped)} "
        f"wanted={len(wanted)} workers={args.workers} shuffles={args.shuffles}")
    started = datetime.now(timezone.utc)
    results = {}
    tasks = [(c, contest.index(c) if c in contest else 999,
              c in set(elig_coins)) for c in wanted]
    if args.workers <= 1 or len(tasks) == 1:
        for t in tasks:
            r = run_coin(t); results[t[0]] = r
            if "error" in r:
                log(f"{t[0]} ERROR {r['error']}")
            else:
                s = r["family_selected"]
                log(f"{t[0]} done {r['seconds']}s " + " ".join(
                    f"{fam}=tune {s[fam]['tune']['net']}({s[fam]['tune']['n']}) "
                    f"test {s[fam]['test']['net']}({s[fam]['test']['n']}) "
                    f"shuf={s[fam]['shuffle_max']} surv={s[fam]['survivor']}"
                    for fam in ("up", "dip")))
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(run_coin, t): t for t in tasks}
            for fut in as_completed(futs):
                t = futs[fut]
                try:
                    r = fut.result()
                except Exception as exc:
                    r = {"coin": t[0], "error": f"{type(exc).__name__}: {exc}"}
                results[t[0]] = r
                if "error" in r:
                    log(f"{t[0]} ERROR {r['error']}")
                else:
                    s = r["family_selected"]
                    log(f"{t[0]} done {r['seconds']}s " + " ".join(
                        f"{fam}=tune {s[fam]['tune']['net']}({s[fam]['tune']['n']}) "
                        f"test {s[fam]['test']['net']}({s[fam]['test']['n']}) "
                        f"shuf={s[fam]['shuffle_max']} surv={s[fam]['survivor']}"
                        for fam in ("up", "dip")))
                try:
                    OUT_JSON.write_text(json.dumps({
                        "kind": "champion_mover_variant2_2026_12_21",
                        "partial": True, "coins": results,
                    }, indent=1), encoding="utf-8")
                except Exception:
                    pass
    # Strongest mode: global portfolio over the same full-window coins.
    strongest = {}
    if not args.skip_strongest and len(wanted) > 1:
        try:
            log("loading coins for strongest mode...")
            coin_bars = {}
            masks_by_coin = {}
            r6_by_coin = {}
            for c in wanted:
                bars, _src = cm.load_coin_bars(c)
                coin_bars[c] = bars
                masks, r6 = signal_masks_v2(bars)
                masks_by_coin[c] = masks
                r6_by_coin[c] = r6
            log("coins loaded for strongest mode")
            # evaluate all settings for strongest mode
            for direction in ("up", "dip"):
                ens = [e for e in ENTRY_KEYS if ENTRY[e]["direction"] == direction]
                grid = {}
                all_pool = {}
                for ei, ek in enumerate(ens):
                    ev_t = build_events(coin_bars, wanted, ek, masks_by_coin, 0, TB, r6_by_coin)
                    ev_e = build_events(coin_bars, wanted, ek, masks_by_coin, TB, N_TOTAL, r6_by_coin)
                    log(f"strongest {direction} {ek} events tune={len(ev_t['s'])} test={len(ev_e['s'])}")
                    for cd in COOLDOWNS:
                        for xk in EXIT_KEYS:
                            rt = run_strongest(ev_t, wanted, coin_bars, xk, cd, TB)
                            re = run_strongest(ev_e, wanted, coin_bars, xk, cd, N_TOTAL)
                            grid[(ek, cd, xk)] = {
                                "entry": ek, "cooldown": cd, "exit": xk,
                                "tune": {"n": rt["n"], "wins": rt["wins"], "net": rt["net"],
                                         "win_rate": rt["win_rate"], "partials": rt["partials"]},
                                "test": {"n": re["n"], "wins": re["wins"], "net": re["net"],
                                         "win_rate": re["win_rate"], "partials": re["partials"]},
                            }
                            # matching all-watched pooled row from per-coin grids
                            tn = en = 0; tnet = enet = 0.0
                            for c in wanted:
                                rr = results.get(c, {})
                                if "error" in rr:
                                    continue
                                for row in rr.get("grid", []):
                                    if (row["entry"] == ek and row["cooldown"] == cd
                                            and row["exit"] == xk):
                                        tn += row["tune_n"]; tnet += row["tune_net"]
                                        en += row["test_n"]; enet += row["test_net"]
                                        break
                            all_pool[(ek, cd, xk)] = {
                                "tune": {"n": tn, "net": round(tnet, 2)},
                                "test": {"n": en, "net": round(enet, 2)},
                            }
                            grid[(ek, cd, xk)]["all_watched"] = all_pool[(ek, cd, xk)]
                ek, cd, xk = choose_tune(grid, ens, COOLDOWNS, EXIT_KEYS)
                g = grid[(ek, cd, xk)]
                # 20 portfolio shuffles for the selected strongest setting
                vals = []
                for rep in range(args.shuffles):
                    seed = 20261221 + (1009 if direction == "up" else 2017) + 97 * rep
                    sb_map = {}; sm_map = {}; sr6 = {}
                    for c in wanted:
                        rng = np.random.default_rng(seed)
                        sb = fr.shuffle_bars(coin_bars[c], rng, BPD)
                        sb_map[c] = sb
                        m, r6 = signal_masks_v2(sb, [ek])
                        sm_map[c] = m; sr6[c] = r6
                    ev_e = build_events(sb_map, wanted, ek, sm_map, TB, N_TOTAL, sr6)
                    r = run_strongest(ev_e, wanted, sb_map, xk, cd, N_TOTAL)
                    vals.append(float(r["net"]))
                smax = max(vals) if vals else 0.0
                ev_t = build_events(coin_bars, wanted, ek, masks_by_coin, 0, TB, r6_by_coin)
                ev_e = build_events(coin_bars, wanted, ek, masks_by_coin, TB, N_TOTAL, r6_by_coin)
                rt = run_strongest(ev_t, wanted, coin_bars, xk, cd, TB, collect=True)
                re = run_strongest(ev_e, wanted, coin_bars, xk, cd, N_TOTAL, collect=True)
                s = {
                    "family": direction, "entry": ek, "exit": xk,
                    "cooldown_min": int(cd),
                    "entry_label": ENTRY[ek]["label"],
                    "exit_label": EXIT[xk]["label"],
                    "tune": {"n": rt["n"], "wins": rt["wins"], "net": rt["net"],
                             "win_rate": rt["win_rate"], "partials": rt["partials"]},
                    "test": {"n": re["n"], "wins": re["wins"], "net": re["net"],
                             "win_rate": re["win_rate"], "partials": re["partials"]},
                    "shuffle_nets": [round(float(v), 2) for v in vals],
                    "shuffle_max": round(float(smax), 2),
                    "all_watched": g["all_watched"],
                    "monthly": {mk: {"n": v["n"], "net": round(v["net"], 2),
                                     "wins": v["wins"]}
                                for mk, v in sorted(re["monthly"].items())},
                    "test_trades_detail": re["trades"],
                }
                s["gates"] = {
                    "tune_positive": bool(s["tune"]["net"] > 0),
                    "test_positive": bool(s["test"]["net"] > 0),
                    "beats_shuffle": bool(s["test"]["net"] > smax),
                }
                s["survivor"] = bool(s["tune"]["net"] > 0 and s["test"]["net"] > 0
                                     and s["test"]["net"] > smax)
                s["fail_reasons"] = []
                if not s["gates"]["tune_positive"]:
                    s["fail_reasons"].append("tune_not_positive")
                if not s["gates"]["test_positive"]:
                    s["fail_reasons"].append("test_not_positive")
                if not s["gates"]["beats_shuffle"]:
                    s["fail_reasons"].append("does_not_beat_shuffle")
                strongest[direction] = {
                    "selected": s,
                    "grid": [
                        {"entry": k[0], "cooldown": k[1], "exit": k[2],
                         "tune_n": v["tune"]["n"], "tune_net": v["tune"]["net"],
                         "test_n": v["test"]["n"], "test_net": v["test"]["net"]}
                        for k, v in grid.items()
                    ],
                }
                log(f"strongest {direction} selected {ek}/{cd}/{xk} "
                    f"tune={s['tune']['net']}({s['tune']['n']}) "
                    f"test={s['test']['net']}({s['test']['n']}) "
                    f"shuf={smax} surv={s['survivor']}")
        except Exception as exc:
            strongest["error"] = f"{type(exc).__name__}: {exc}"
            strongest["traceback"] = traceback.format_exc()[-3000:]
            log(f"strongest ERROR {strongest['error']}")
    finished = datetime.now(timezone.utc)
    prev_doc = json.loads((HERE / "champion_mover_watchpath_2026_12_21.json").read_text(
        encoding="utf-8"))
    doc = {
        "kind": "champion_mover_variant2_2026_12_21",
        "written_at": finished.isoformat(timespec="seconds"),
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "elapsed_s": round((finished - started).total_seconds(), 1),
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False,
        "contest_coins": contest,
        "eligible_coins": wanted,
        "eligible_detail": [e for e in elig if e["coin"] in wanted],
        "dropped_coins": dropped,
        "pinned_dropped_coins": prev_doc.get("dropped_coins", []),
        "push_usd": 0.10, "size": 1000.0, "cost_rt_pct": 0.08,
        "windows": {"tune": "2026-01-01..2026-06-30 UTC (181 days)",
                    "test": "2026-07-01..2026-12-16 UTC (169 days)"},
        "entries": ENTRY,
        "exits": EXIT,
        "cooldowns_min": COOLDOWNS,
        "shuffle_runs": args.shuffles,
        "coins": {c: results[c] for c in wanted},
        "strongest": strongest,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    log(f"done variant2 tested={len(wanted)} elapsed={doc['elapsed_s']}s")


def fmt(v):
    if v is None:
        return "-"
    return f"${float(v):,.2f}"


def build_report(doc):
    lines = []
    lines.append("# Champion mover variant 2 — watch-list path — paper only")
    lines.append("")
    lines.append(f"Run: {doc['written_at']}. Paper only. No live config change. "
                 "sent:false, phone_push:false, live_config_changed:false.")
    lines.append("")
    lines.append(f"Contest coins: {len(doc['contest_coins'])}. Tested full-window: "
                 f"**{len(doc['eligible_coins'])}** — " + ", ".join(doc["eligible_coins"]))
    lines.append("")
    lines.append(f"Dropped for lack of real full-window history: **{len(doc['dropped_coins'])}** — "
                 + ", ".join(d["coin"] for d in doc["dropped_coins"]))
    lines.append("")
    pinned = doc.get("pinned_dropped_coins", [])
    if pinned:
        lines.append(f"Also not tested: **{len(pinned)}** pinned-5m-only coins with no real "
                     "Jan-May history (26.2% tune bars) — " + ", ".join(d["coin"] for d in pinned))
        lines.append("")
    lines.append("Full-window rule: >=90% real 5m bars in tune, >=90% in test, and last real bar in Dec 16. "
                 "SUSD and AIXBT end Oct 12 and are dropped.")
    lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append("- Watch-list path: 5m signal close -> watch row -> push when net reaches $0.10 "
                 "inside console rotation window (60-180m) -> enter at push price/time. Cost 0.08% "
                 "round trip. Size $1,000 start stake (5% risk cap).")
    lines.append("- Cooldown: 60m or 240m between push entries for the same coin; no new watch row "
                 "for that coin until the cooldown ends.")
    lines.append("- 6h move: 1%, 2%, 3%. 5m trigger: 0.5%, 1.0%, 1.5% (0.05% removed). Up and dip tested.")
    lines.append("- All watched coins: every coin trades independently through its own watch row.")
    lines.append("- Strongest only: each 5m scan picks the single qualifying coin with the largest "
                 "absolute 6h move for the watch row; one coin is watched and traded at a time "
                 "across all 30 coins.")
    lines.append("- Exit: goal 3/5/8%, stop 1.5/2.5%, hold 120/240m. Sell half at the goal; trail "
                 "the rest by the selected stop distance. Stop checked first, then goal, then hold.")
    lines.append("- Selection: tune half only; tune-selected row per coin and family (all mode) and "
                 "per family (strongest mode). Tune floor 10 trades, fallback 1. 20 day-block shuffles "
                 "on the selected setting. Survivor: tune net >0, test net >0, test net >20-shuffle max.")
    lines.append("")
    # survivors
    survivors = []
    for coin, r in doc["coins"].items():
        if "error" in r:
            continue
        for fam in ("up", "dip"):
            s = r["family_selected"][fam]
            if s["survivor"]:
                survivors.append(("coin", coin, s))
    st = doc.get("strongest", {})
    for fam in ("up", "dip"):
        ss = (st.get(fam) or {}).get("selected")
        if ss and ss.get("survivor"):
            survivors.append(("strongest", fam, ss))
    lines.append(f"## Survivors ({len(survivors)})")
    lines.append("")
    lines.append("| Mode | Coin/Family | Entry | Cooldown | Exit | Tune net (trades) | Test net (trades) | Shuffle max |")
    lines.append("|---|---|---|---:|---|---:|---:|---:|")
    for mode, name, s in survivors:
        lines.append(f"| {mode} | {name} | {s['entry_label']} | {s['cooldown_min']}m | "
                     f"{s['exit_label']} | {fmt(s['tune']['net'])} ({s['tune']['n']}) | "
                     f"{fmt(s['test']['net'])} ({s['test']['n']}) | {fmt(s['shuffle_max'])} |")
    if not survivors:
        lines.append("| none | | | | | | | |")
    lines.append("")
    # all selected rows
    lines.append("## All-watched rows — tune-selected per coin and family")
    lines.append("")
    lines.append("| Coin | Family | Entry | Cooldown | Exit | Tune trades | Tune net | Test trades | Test net | Shuffle max | Result |")
    lines.append("|---|---|---|---:|---|---:|---:|---:|---:|---:|---|")
    for coin in doc["eligible_coins"]:
        r = doc["coins"].get(coin, {})
        if "error" in r:
            lines.append(f"| {coin} | ERROR | {r['error']} | | | | | | | | |")
            continue
        for fam in ("up", "dip"):
            s = r["family_selected"][fam]
            res = "**SURVIVES**" if s["survivor"] else "dies: " + ", ".join(s["fail_reasons"])
            lines.append(f"| {coin} | {fam} | {s['entry_label']} | {s['cooldown_min']}m | "
                         f"{s['exit_label']} | {s['tune']['n']} | {fmt(s['tune']['net'])} | "
                         f"{s['test']['n']} | {fmt(s['test']['net'])} | {fmt(s['shuffle_max'])} | {res} |")
    lines.append("")
    # strongest selected
    lines.append("## Strongest-mover-only rows (portfolio over full-window coins)")
    lines.append("")
    lines.append("| Family | Entry | Cooldown | Exit | Tune trades | Tune net | Test trades | Test net | Shuffle max | All-watched test trades / net | Result |")
    lines.append("|---|---|---:|---|---:|---:|---:|---:|---:|---|---|")
    for fam in ("up", "dip"):
        ss = (st.get(fam) or {}).get("selected")
        if not ss:
            lines.append(f"| {fam} | none | | | | | | | | | |")
            continue
        res = "**SURVIVES**" if ss["survivor"] else "dies: " + ", ".join(ss["fail_reasons"])
        aw = ss["all_watched"]
        lines.append(f"| {fam} | {ss['entry_label']} | {ss['cooldown_min']}m | {ss['exit_label']} | "
                     f"{ss['tune']['n']} | {fmt(ss['tune']['net'])} | "
                     f"{ss['test']['n']} | {fmt(ss['test']['net'])} | {fmt(ss['shuffle_max'])} | "
                     f"{aw['test']['n']} / {fmt(aw['test']['net'])} | {res} |")
    if st.get("error"):
        lines.append(f"| ERROR | {st['error']} | | | | | | | | | |")
    lines.append("")
    # threshold grid summary selected? include aggregate all grid by entry/cooldown/exit top? 
    lines.append("## Pooled all-watched grid — every 6h/5m threshold and cooldown (all 12 exits)")
    lines.append("")
    lines.append("| Family | 6h | 5m | Cooldown | Tune trades | Tune net | Test trades | Test net |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for direction in ("up", "dip"):
        for t6 in T6_LEVELS:
            for t5 in T5_LEVELS:
                ek = f"{direction}_t6_{t6*100:g}_t5_{t5*100:g}"
                if ek not in ENTRY:
                    continue
                for cd in COOLDOWNS:
                    tn = te = 0; tnet = enet = 0.0
                    for coin, r in doc["coins"].items():
                        if "error" in r:
                            continue
                        for g in r["grid"]:
                            if g["entry"] == ek and g["cooldown"] == cd:
                                tn += g["tune_n"]; tnet += g["tune_net"]
                                te += g["test_n"]; enet += g["test_net"]
                    lines.append(f"| {direction} | {t6*100:g}% | {t5*100:g}% | {cd}m | "
                                 f"{tn} | {fmt(tnet)} | {te} | {fmt(enet)} |")
    lines.append("")
    lines.append("## Limits")
    lines.append("")
    lines.append("- 5m bars; stop before goal; trail applies from the next bar after a new high. "
                 "Partial sells half at the goal.")
    lines.append("- Tune window Jan 1-Jun 30; test window Jul 1-Dec 16 UTC. "
                 "Entry uses $0.10 push, $1,000 size, 0.08% round-trip contest cost.")
    lines.append("- Strongest mode uses the same 30 full-window coins and one global position; "
                 "all-watched mode lets every coin trade independently.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
