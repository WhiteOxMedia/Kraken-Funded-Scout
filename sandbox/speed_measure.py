"""Measure coin speed on front tape days 0-61 and 62-91 only.

Days 92-122 are never read. Outputs:
  speed_table.json, speed_groups.json, SPEED_GROUPS_TABLE.md
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
FRONT = ROOT / "race_bars.npz"
META = ROOT / "race_tape_back.json"
DAYS = 92
M = DAYS * 1440
HALVES = {"learned": (0, 62 * 1440), "tune": (62 * 1440, 92 * 1440)}
SPIKE_X = 0.02
SPIKE_MAX_MIN = 60
FILL_MIN = 60
PAY_GOAL = 0.005
PAY_STOP = 0.0075
PAY_HOLD = 180
TRIGGER_MINS = 24
TRIGGER_MV = 0.025
PUSH_USD = 0.10
SLOT = 1000.0
PUSH_BUFFER = 0.0007


def _spreads():
    for path in (Path(r"<SCOUT_REPO>\spread_table.json"),
                 ROOT / "spread_table.json"):
        if path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            return d.get("pairs", {})
    return {}


def _passage(H, L, C, ok, low_mask, x):
    """Greedy successive close-to-close up-legs: time from leg low to +x% close."""
    durs = []
    retraces = []
    low = None
    low_t = 0
    for t in range(len(C)):
        if not ok[t]:
            continue
        cl = float(C[t])
        if low is None:
            low = cl; low_t = t
        if cl < low:
            low = cl; low_t = t
        if cl >= low * (1.0 + x):
            dur = max(1, t - low_t)
            durs.append(dur)
            if low_mask is not None:
                end = min(len(C), t + 61)
                if t + 1 < end and np.any(ok[t + 1:end]):
                    fut_low = float(np.min(C[t + 1:end][ok[t + 1:end]]))
                else:
                    fut_low = cl
                gain = cl - low
                retraces.append(max(0.0, min(1.0, (cl - fut_low) / gain)) if gain > 0 else 0.0)
            low = cl
            low_t = t
    return durs, retraces


def measure_coin(z, coin, spread_pct):
    O = np.asarray(z[f"{coin}_O"][:M], dtype=np.float64)
    H = np.asarray(z[f"{coin}_H"][:M], dtype=np.float64)
    L = np.asarray(z[f"{coin}_L"][:M], dtype=np.float64)
    C = np.asarray(z[f"{coin}_C"][:M], dtype=np.float64)
    OK = np.asarray(z[f"{coin}_OK"][:M], dtype=bool)
    if not OK.any():
        return None
    idx = np.where(OK)[0]
    c = C[idx]
    ret1 = np.abs(c[1:] / c[:-1] - 1.0) * 100.0 if len(c) > 1 else np.array([0.0])
    ret15 = np.abs(c[15:] / c[:-15] - 1.0) * 100.0 if len(c) > 15 else ret1
    typ1 = float(np.median(ret1))
    typ15 = float(np.median(ret15))
    d1, _ = _passage(H, L, C, OK, None, 0.01)
    d2, _ = _passage(H, L, C, OK, None, 0.02)
    d3, _ = _passage(H, L, C, OK, None, 0.03)
    d1L, _ = _passage(H, L, C[:HALVES["learned"][1]], OK[:HALVES["learned"][1]], None, 0.01)
    d1T, _ = _passage(H, L, C[:HALVES["tune"][1]], OK[:HALVES["tune"][1]], None, 0.01)
    # Recompute tune only on tune slice for clean half numbers.
    a, b = HALVES["tune"]
    d1T, _ = _passage(H[a:b], L[a:b], C[a:b], OK[a:b], None, 0.01)
    spike_durs, retr = _passage(H, L, C, OK, True, SPIKE_X)
    spikes = [(d, r) for d, r in zip(spike_durs, retr) if d <= SPIKE_MAX_MIN]
    spike_per_day = len(spikes) / float(DAYS)
    retrace_pct = (float(np.median([r for _, r in spikes])) * 100.0
                   if spikes else 0.0)

    # Active trigger signal fill and pay on the same 92-day slice.
    signals = 0
    fills = 0
    pays = 0
    cost = float(spread_pct) / 100.0  # round-trip fraction
    r24 = np.full(M, np.nan)
    r24[TRIGGER_MINS:] = C[TRIGGER_MINS:] / C[:-TRIGGER_MINS] - 1.0
    sig_idx = np.where(OK & (r24 >= TRIGGER_MV) & (C > O))[0] + 1
    lvl_frac = PUSH_USD / SLOT + PUSH_BUFFER
    for s in sig_idx:
        if s >= M - 2:
            continue
        signals += 1
        ref = float(C[s - 1])
        lvl = ref * (1.0 + lvl_frac)
        end = min(M, s + FILL_MIN)
        hi = H[s:end]
        hit = hi >= lvl
        if not hit.any():
            continue
        k = s + int(np.argmax(hit))
        if not OK[k]:
            continue
        entry = max(float(O[k]), lvl)
        fills += 1
        end2 = min(M, k + 1 + PAY_HOLD)
        if end2 <= k + 1:
            continue
        h = H[k + 1:end2]
        l = L[k + 1:end2]
        c2 = C[k + 1:end2]
        goal_px = entry * (1.0 + cost + PAY_GOAL)
        stop_px = entry * (1.0 - PAY_STOP)
        gi = int(np.argmax(h >= goal_px)) if (h >= goal_px).any() else len(h)
        si = int(np.argmax(l <= stop_px)) if (l <= stop_px).any() else len(l)
        if gi < len(h) and gi <= si:
            pays += 1
        elif si < len(l):
            pass
        else:
            if len(c2) and c2[-1] > entry * (1.0 + cost):
                pays += 1
    speed_index = (typ15 / float(np.median(d1))) if d1 else 0.0
    return {
        "coin": coin,
        "bars": int(OK.sum()),
        "typ_move_1m_pct": round(typ1, 4),
        "typ_move_15m_pct": round(typ15, 4),
        "t1_min": round(float(np.median(d1)), 2) if d1 else None,
        "t2_min": round(float(np.median(d2)), 2) if d2 else None,
        "t3_min": round(float(np.median(d3)), 2) if d3 else None,
        "t1_learned_min": round(float(np.median(d1L)), 2) if d1L else None,
        "t1_tune_min": round(float(np.median(d1T)), 2) if d1T else None,
        "spikes_per_day": round(spike_per_day, 3),
        "spike_retrace_pct": round(retrace_pct, 2),
        "spread_bps": round(cost * 10000.0, 2),
        "signals": int(signals),
        "fills": int(fills),
        "fill_rate": round(fills / signals, 4) if signals else 0.0,
        "pays": int(pays),
        "pay_rate": round(pays / fills, 4) if fills else 0.0,
        "speed_index": round(speed_index, 5),
    }


def split_groups(rows):
    """Contiguous 1-D k-means on log speed, each group >= 3 coins."""
    ordered = sorted(rows, key=lambda r: r["speed_index"], reverse=True)
    vals = np.log(np.array([max(1e-9, r["speed_index"]) for r in ordered]))
    n = len(vals)
    best = None
    for i in range(3, n - 3 + 1):
        for j in range(i + 3, n - 2):
            if n - j < 3:
                continue
            groups = [vals[:i], vals[i:j], vals[j:]]
            sse = sum(float(np.sum((g - g.mean()) ** 2)) for g in groups)
            if best is None or sse < best[0]:
                best = (sse, i, j)
    _, i, j = best
    cuts = [(ordered[i - 1]["speed_index"], ordered[i]["speed_index"]),
            (ordered[j - 1]["speed_index"], ordered[j]["speed_index"])]
    groups = {
        "fast": [r["coin"] for r in ordered[:i]],
        "middle": [r["coin"] for r in ordered[i:j]],
        "slow": [r["coin"] for r in ordered[j:]],
    }
    return ordered, groups, cuts


def main():
    meta = json.loads(META.read_text(encoding="utf-8"))
    coins = meta["coins"]
    spreads = _spreads()
    out = {"window": {"days": [0, 91], "learned_days": [0, 61],
                      "tune_days": [62, 91], "read_days_92_122": False},
           "definitions": {
               "typical_move": "median absolute return over valid 1m / 15m bars",
               "t1_t2_t3": "median minutes from leg close low to first +1/+2/+3% close",
               "spike": "+2% close up-leg completed within 60 minutes",
               "retrace": "share of spike gain given back on closes within 60 minutes after the close high",
               "spread": "round-trip spread from spread_table.json",
               "fill": "active 24m/2.5% signal reaches +$0.10 push level within 60m",
               "pay": "filled trade reaches +0.5% net before -0.75% stop within 180m",
           },
           "coins": {}}
    rows = []
    with np.load(FRONT, mmap_mode="r") as z:
        for c in coins:
            key = c.replace("USD", "")
            ent = spreads.get(key) or spreads.get(c) or {}
            sp_pct = float(ent.get("avg_pct", 0.08))
            r = measure_coin(z, c, sp_pct)
            if r:
                rows.append(r)
                out["coins"][c] = r
    ordered, groups, cuts = split_groups(rows)
    out["groups"] = groups
    out["cuts"] = {
        "fast_middle": {"above": cuts[0][0], "below": cuts[0][1],
                        "midpoint": round((cuts[0][0] + cuts[0][1]) / 2, 5)},
        "middle_slow": {"above": cuts[1][0], "below": cuts[1][1],
                        "midpoint": round((cuts[1][0] + cuts[1][1]) / 2, 5)},
    }
    out["ranked"] = [r["coin"] for r in ordered]
    (ROOT / "speed_table.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (ROOT / "speed_groups.json").write_text(json.dumps({
        "groups": groups, "cuts": out["cuts"], "ranked": out["ranked"],
        "speed_index": {r["coin"]: r["speed_index"] for r in ordered},
        "window": out["window"],
    }, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Coin speed table and groups (days 0-61 and 62-91 only; days 92-122 not read)",
        "",
        "| Rank | Coin | Group | Typ 1m % | Typ 15m % | T1 min | T2 min | T3 min | Spikes/day | Retrace % | Spread bps | Signals | Fill % | Pay % | Speed |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    gmap = {c: g for g, cs in groups.items() for c in cs}
    for k, r in enumerate(ordered, 1):
        lines.append(
            f"| {k} | {r['coin']} | {gmap[r['coin']]} | {r['typ_move_1m_pct']:.3f} | "
            f"{r['typ_move_15m_pct']:.3f} | {r['t1_min']:.1f} | {r['t2_min']:.1f} | "
            f"{r['t3_min']:.1f} | {r['spikes_per_day']:.3f} | {r['spike_retrace_pct']:.1f} | "
            f"{r['spread_bps']:.2f} | {r['signals']} | {r['fill_rate']*100:.1f} | "
            f"{r['pay_rate']*100:.1f} | {r['speed_index']:.4f} |")
    lines += [
        "",
        "Groups by contiguous 1-D k-means on log speed index (typ 15m move / T1 minutes), each group >= 3 coins:",
        f"- fast: {', '.join(groups['fast'])} (speed above {cuts[0][0]:.4f})",
        f"- middle: {', '.join(groups['middle'])} (cut band {cuts[0][1]:.4f} to {cuts[1][0]:.4f})",
        f"- slow: {', '.join(groups['slow'])} (speed below {cuts[1][1]:.4f})",
        f"- fast/middle midpoint cut: {out['cuts']['fast_middle']['midpoint']:.4f}; "
        f"middle/slow midpoint cut: {out['cuts']['middle_slow']['midpoint']:.4f}",
        "",
    ]
    (ROOT / "SPEED_GROUPS_TABLE.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print("wrote speed_table.json, speed_groups.json, SPEED_GROUPS_TABLE.md")


if __name__ == "__main__":
    main()
