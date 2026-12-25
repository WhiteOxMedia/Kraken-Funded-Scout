"""Round 7 - volatility-scaled shape: goal and stop as multiples of the coin's
own 24h high-low range (as a percent of price) at the push.

Entries: the ladder's push rule on the 13-coin print tape (5-minute rolling
high break; push entry at signal * (1 + 0.25/1000 + 0.0007) within 60 min;
one slot per coin of length T hours). Prints only, push accounting, Funded
cost 0.08% round trip, no slip. Exits fill at the print through the level.

Shape (one rule for all 13 coins, no per-coin fit):
  range r24 = (max - min over the 24h of prints before and including the
              push) / push price
  goal  = goal_mult * r24      (profit target, print-through exit)
  stop  = stop_mult * r24      (initial stop, print-through exit)
  trail = trail_pct below the running high, armed once the trade has been in
          profit (high > entry), ratchet up only; never tighter than the
          initial stop (so the initial stop holds until the trade is in profit)
  time stop T hours from the push; otherwise exit at the last print in the slot

Grid: goal_mult 0.5/1.0/1.5/2.0 x stop_mult 0.5/1.0/1.5 x trail 0.5%/1.0%
x T 24/72/168h = 72 rows. A second copy scales the trail by the range too
(trail_mult 0.5/1.0, reported separately).

Usage:
    python volscale.py front      grid + gate of the best row + gap
    python volscale.py back 0      best row on the back tape, shift 0/1/2 days
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import harmony as hy

OUT = Path(__file__).resolve().parent
STAKE = hy.STAKE
FEE_USD = hy.FEE * STAKE
TS = (24, 72, 168)
GOALS = (0.5, 1.0, 1.5, 2.0)
STOPS = (0.5, 1.0, 1.5)
TRAILS = (0.005, 0.010)
TRAIL_MULTS = (0.5, 1.0)
MID = hy.MID


def build_entries(db=None, t0=hy.START, t1=hy.END, Ts=TS):
    out = {T: [] for T in Ts}
    for p in hy.PAIRS:
        ts, px = hy.load_arrays(p, t0, t1, db=db)
        if len(ts) < 10:
            continue
        sigs = hy.rolling_high_idx(ts, px, 300)
        for T in Ts:
            for e in hy.ladder_entries(ts, px, sigs, T, t0, t1):
                j = int(np.searchsorted(ts, e["ts0"], side="left"))
                l = int(np.searchsorted(ts, e["ts0"] - 86400.0, side="left"))
                seg = px[l:j + 1]
                rng = float((seg.max() - seg.min()) / px[j])
                out[T].append(dict(pair=p, ts0=e["ts0"], r=e["r"], rng=rng))
        del ts, px, sigs
    for T in Ts:
        out[T].sort(key=lambda e: e["ts0"])
    return out


def eval_row(entries, gm, sm, tr, trail_mode="pct"):
    trades = []
    for e in entries:
        r = e["r"]
        if len(r) == 0:
            continue
        rng = e["rng"]
        gf = gm * rng
        sf = sm * rng
        tf = tr * rng if trail_mode == "range" else tr
        ph = np.maximum.accumulate(np.concatenate(([0.0], r[:-1])))
        tlvl = (1.0 + ph) * (1.0 - tf) - 1.0
        lvl = np.where(ph > 0.0, np.maximum(-sf, tlvl), -sf)
        hit_s = r <= lvl
        hit_g = r >= gf
        hit = hit_s | hit_g
        if hit.any():
            i = int(np.argmax(hit))
            rx = float(r[i])
            kind = "goal" if (hit_g[i] and not hit_s[i]) else "stop"
        else:
            rx = float(r[-1])
            kind = "time"
        trades.append(dict(pair=e["pair"], ts0=e["ts0"], net=rx * STAKE - FEE_USD,
                           kind=kind))
    return trades


def stats(trades):
    if not trades:
        return None
    nets = np.asarray([t["net"] for t in trades], dtype=float)
    ts = np.asarray([t["ts0"] for t in trades], dtype=float)
    h1 = nets[ts < MID]
    h2 = nets[ts >= MID]
    by = {}
    for t in trades:
        by[t["pair"]] = by.get(t["pair"], 0) + 1
    counts = [by.get(p, 0) for p in hy.PAIRS]
    return dict(n=len(nets), mean=round(float(nets.mean()), 3),
                med=round(float(np.median(nets)), 2),
                total=round(float(nets.sum()), 2),
                win=round(100.0 * float((nets > 0).mean()), 1),
                h1_n=int(len(h1)),
                h1_mean=round(float(h1.mean()), 2) if len(h1) else None,
                h2_n=int(len(h2)),
                h2_mean=round(float(h2.mean()), 2) if len(h2) else None,
                worst=round(float(nets.min()), 2),
                best=round(float(nets.max()), 2),
                coin_min=int(min(counts)), coin_max=int(max(counts)),
                coin_counts={p: int(c) for p, c in zip(hy.PAIRS, counts)})


def grid(ent, trail_mode):
    rows = []
    trails = TRAILS if trail_mode == "pct" else TRAIL_MULTS
    for T in TS:
        for gm in GOALS:
            for sm in STOPS:
                for tr in trails:
                    trades = eval_row(ent[T], gm, sm, tr, trail_mode)
                    st = stats(trades)
                    st.update(T=T, goal_mult=gm, stop_mult=sm, trail=tr,
                              trail_mode=trail_mode, trades=trades)
                    rows.append(st)
    rows.sort(key=lambda x: -x["mean"])
    return rows


def gate_row(rows_best, label=""):
    """Per coin, per month and both halves for one row's trades."""
    tr = rows_best["trades"]
    nets = np.asarray([t["net"] for t in tr], dtype=float)
    ts = np.asarray([t["ts0"] for t in tr], dtype=float)
    cells = {}
    # 13 coins
    for p in hy.PAIRS:
        v = nets[np.asarray([t["pair"] == p for t in tr])]
        cells[f"coin:{p}"] = dict(
            n=int(len(v)),
            mean=round(float(v.mean()), 2) if len(v) else None,
            med=round(float(np.median(v)), 2) if len(v) else None,
            note="" if len(v) >= 100 else "under 100: direction only")
    # months (UTC calendar month of the push)
    months = []
    for t in tr:
        m = datetime.fromtimestamp(t["ts0"], timezone.utc).strftime("%Y-%m")
        months.append(m)
    months = np.asarray(months)
    for m in sorted(set(months)):
        v = nets[months == m]
        cells[f"month:{m}"] = dict(
            n=int(len(v)), mean=round(float(v.mean()), 2),
            med=round(float(np.median(v)), 2),
            note="" if len(v) >= 100 else "under 100: direction only")
    v = nets[ts < MID]
    cells["half:first"] = dict(n=int(len(v)), mean=round(float(v.mean()), 2),
                               med=round(float(np.median(v)), 2),
                               note="" if len(v) >= 100 else "under 100: direction only")
    v = nets[ts >= MID]
    cells["half:second"] = dict(n=int(len(v)), mean=round(float(v.mean()), 2),
                                med=round(float(np.median(v)), 2),
                                note="" if len(v) >= 100 else "under 100: direction only")
    return cells


def gap_row(row):
    nets = np.asarray([t["net"] for t in row["trades"]], dtype=float)
    wins = nets[nets > 0]
    losses = nets[nets <= 0]
    m = float(nets.mean())
    p = len(wins) / len(nets)
    W = float(wins.mean()) if len(wins) else 0.0
    L = float(losses.mean()) if len(losses) else 0.0
    lift = (-m / (W - L)) if (W - L) > 0 else None
    return dict(mean=m, win_rate=round(100 * p, 1),
                avg_win=round(W, 2), avg_loss=round(L, 2),
                need_usd=round(-m, 2),
                need_pct_points=round(-m / STAKE * 100.0, 4),
                need_win_lift_points=round(100.0 * lift, 1) if lift else None,
                new_win_rate=round(100.0 * (p + lift), 1) if lift else None)


def front():
    t0 = time.time()
    ent = build_entries()
    print("entries built in %.0fs: " % (time.time() - t0)
          + "  ".join(f"T={T}h {len(ent[T])}" for T in TS), flush=True)
    rows = grid(ent, "pct")
    rows_r = grid(ent, "range")
    out = {}
    print("\n=== top 10 rows, trail fixed percent ===")
    print(f"  {'T':>4} {'goal':>5} {'stop':>5} {'trail':>6} {'n':>5} "
          f"{'mean':>7} {'med':>7} {'h1':>7} {'h2':>7} {'worst':>8} "
          f"{'coins':>7} {'win%':>6}")
    for r in rows[:10]:
        print(f"  {r['T']:>4}h {r['goal_mult']:>5.1f} {r['stop_mult']:>5.1f} "
              f"{100*r['trail']:>5.1f}% {r['n']:>5} {r['mean']:>+7.2f} "
              f"{r['med']:>+7.2f} {r['h1_mean']:>+7.2f} {r['h2_mean']:>+7.2f} "
              f"{r['worst']:>+8.2f} {r['coin_min']:>3}-{r['coin_max']:<3} "
              f"{r['win']:>6.1f}")
    print("\n=== top 5 rows, trail as a multiple of the range ===")
    for r in rows_r[:5]:
        print(f"  {r['T']:>4}h goal {r['goal_mult']:.1f} stop {r['stop_mult']:.1f} "
              f"trail {r['trail']:.1f}x n {r['n']} mean {r['mean']:+.2f} "
              f"med {r['med']:+.2f} h1 {r['h1_mean']:+.2f} h2 {r['h2_mean']:+.2f} "
              f"worst {r['worst']:+.2f} coins {r['coin_min']}-{r['coin_max']}")
    pos = [r for r in rows if r["mean"] > 0 and r["n"] >= 100]
    pos_r = [r for r in rows_r if r["mean"] > 0 and r["n"] >= 100]
    print(f"\npositive-mean rows with 100+ trades: fixed trail {len(pos)}, "
          f"range trail {len(pos_r)}")
    best = rows[0]
    print(f"\nbest row: T={best['T']}h goal {best['goal_mult']}x stop "
          f"{best['stop_mult']}x trail {100*best['trail']:.1f}% : "
          f"n {best['n']} mean {best['mean']:+.2f} med {best['med']:+.2f} "
          f"h1 {best['h1_mean']:+.2f} ({best['h1_n']}) "
          f"h2 {best['h2_mean']:+.2f} ({best['h2_n']}) worst {best['worst']:+.2f}")
    cells = gate_row(best)
    print("\n=== gate of the best row: per coin, per month, both halves ===")
    for k, v in cells.items():
        print(f"  {k:<18} n {v['n']:>5} mean {str(v['mean']):>7} "
              f"med {str(v['med']):>7} {v['note']}")
    gp = gap_row(best)
    print("\ngap for the best row:", gp)
    # strip trades from rows before saving full json (keep summary + top rows)
    def slim(r):
        x = {k: v for k, v in r.items() if k != "trades"}
        return x
    out = dict(entries={str(T): len(ent[T]) for T in TS},
               best=slim(best), best_row=best, gap=gp, gate=cells,
               top10=[slim(r) for r in rows[:10]],
               top10_range=[slim(r) for r in rows_r[:10]],
               n_positive_fixed=len(pos), n_positive_range=len(pos_r),
               all_rows=[slim(r) for r in rows],
               all_rows_range=[slim(r) for r in rows_r])
    # the best row's trade list (for later inspection)
    (OUT / "volscale_best_trades.json").write_text(json.dumps(best["trades"]))
    json.dump(out, open(OUT / "volscale_results.json", "w"), indent=1)
    print("wrote volscale_results.json")


def back(shift):
    doc = json.loads((OUT / "volscale_results.json").read_text())
    b = doc["best"]
    T = b["T"]
    gm, sm, tr = b["goal_mult"], b["stop_mult"], b["trail"]
    mode = b["trail_mode"]
    t0 = hy.unix("2026-01-01") + shift * 86400.0
    t1 = hy.unix("2026-09-21")
    t0s = datetime.fromtimestamp(t0, timezone.utc).strftime("%Y-%m-%d")
    db = str(OUT / "prints_back.db")
    tt = time.time()
    ent = build_entries(db=db, t0=t0, t1=t1, Ts=(T,))
    trades = eval_row(ent[T], gm, sm, tr, mode)
    st = stats(trades)
    # split by that window's own midpoint (not the front midpoint)
    mid = (t0 + t1) / 2.0
    nets = np.asarray([t["net"] for t in trades], dtype=float)
    ts = np.asarray([t["ts0"] for t in trades], dtype=float)
    h1 = nets[ts < mid]
    h2 = nets[ts >= mid]
    st["h1_mean"] = round(float(h1.mean()), 2) if len(h1) else None
    st["h2_mean"] = round(float(h2.mean()), 2) if len(h2) else None
    st["h1_n"] = int(len(h1))
    st["h2_n"] = int(len(h2))
    st["t0"] = t0s
    st["t1"] = "2026-09-21"
    st["shift"] = shift
    st["params"] = dict(T=T, goal_mult=gm, stop_mult=sm, trail=tr,
                        trail_mode=mode)
    st["entries"] = len(ent[T])
    st["seconds"] = round(time.time() - tt, 1)
    (OUT / f"volscale_back_s{shift}.json").write_text(json.dumps(st, indent=1))
    print(f"back shift {shift} ({t0s} -> 2026-09-21): n {st['n']} "
          f"mean {st['mean']:+.2f} med {st['med']:+.2f} "
          f"h1 {st['h1_mean']} h2 {st['h2_mean']} worst {st['worst']:+.2f} "
          f"({st['seconds']}s) -> volscale_back_s{shift}.json")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "front"
    if cmd == "front":
        front()
    elif cmd == "back":
        back(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    else:
        print("usage: volscale.py front | back <shift>")
