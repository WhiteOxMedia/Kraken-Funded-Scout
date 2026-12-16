"""The left tail: show it, then attack it with a ladder or one hard cap.

Part 1  the tail as numbers, and what a cap would do to the net.
Part 2  owner's ladder, full cross product:
          steps 1-4 x goal1 $2/$4/$6/$10 x move at goal1 (entry, half, quarter,
          unchanged) x trail 0.50/0.30/0.15/0.08% x start stop 1%/2%/3%/-$15.
Part 3  one hard cap at 0.5%, 1.0%, 2.0% on all four kinds, 120-minute hold.

All on the 120-minute continuation entries unless stated. The entry list is the
same for every ladder, so only the exit rule changes and the comparison is clean.
The run is measured once per entry over the whole hold, so the ratio stays
comparable across ladders.

Prints only, push accounting. Ratio = median run / median loss on every row.

Usage:
    python sandbox/tail.py --tape bcs-oct
"""
from __future__ import annotations

import argparse
import statistics
from datetime import datetime, timezone

import chal
import kinds
import printsim as ps
import pushsim
import ratio as rt
import structstop as ss

COST = pushsim.COST
SLIP = chal.SLIP
STAKE = 1000.0
HOLD = 120
GOALS1 = (2.0, 4.0, 6.0, 10.0)
MOVES = ("entry", "half", "quarter", "unchanged")
TRAILS = (0.005, 0.003, 0.0015, 0.0008)
STARTS = (("pct", 0.01), ("pct", 0.02), ("pct", 0.03), ("usd", 15.0))
STEPS = (1, 2, 3, 4)


def entries(pds, kind="cont5", hold=HOLD):
    """Non-overlapping entries: pair, entry index, entry price, times, run."""
    out = []
    for pd in pds:
        series = pd["series"]
        sigs = kinds.signals(pd, kind)
        busy = 0.0
        for i in sigs:
            if series[i][0] < busy:
                continue
            t = kinds.trade_at(pd, i, hold, None)
            if t is None or t["ts"] < busy:
                continue
            j = None
            for k in range(i + 1, len(series)):
                if series[k][0] >= t["ts"]:
                    j = k
                    break
            if j is None:
                continue
            end = series[j][0] + hold * 60
            path = []
            for k in range(j + 1, len(series)):
                if series[k][0] > end:
                    break
                path.append(series[k][1] / series[j][1] - 1)
            out.append(dict(pair=pd["pair"], ts=series[j][0], idx=j,
                            entry=series[j][1], path=path,
                            run=max(path) if path else 0.0,
                            exit_ts=series[j][0] + hold * 60))
            busy = out[-1]["exit_ts"]
    return out


def net_of(frac):
    return frac * STAKE - STAKE * COST


def hr(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d %b %H:%M")


def part1(tp, ents):
    nets = sorted(t["net"] for t in ents)
    print(f"\n-- 1. the tail, {len(ents)} trades, October/November continuation --")
    for th in (5, 10, 20, 40):
        n = sum(1 for x in nets if x < -th)
        print(f"  worse than -${th:<3}: {n:>4} trades  {100 * n / len(nets):>5.1f}%")
    total = sum(nets)
    k = max(1, len(nets) // 100)
    worst = nets[:k]
    print(f"  the worst 1% ({k} trades) lose {abs(sum(worst)):.0f} "
          f"of a total loss of {abs(sum(x for x in nets if x < 0)):.0f} "
          f"({100 * abs(sum(worst)) / max(1e-9, abs(sum(x for x in nets if x < 0))):.0f}%"
          f" of all losses)")
    print(f"  net of all trades: {total:+.0f}")
    print("  what a hard cap on the NET would do (estimate, not a real stop):")
    for th in (5, 10, 20, 40):
        capped = sum(max(x, -th) for x in nets)
        print(f"    cap -${th:<3}: net {capped:+8.0f}  per trade {capped / len(nets):+6.2f}")
    print("  the five worst trades:")
    for t in sorted(ents, key=lambda z: z["net"])[:5]:
        print(f"    {t['pair']:<7}{hr(t['ts'])}  {t['net']:>8.2f}")


def ladder(ents, steps, goal1, move, trail, start):
    gs = [goal1 * k / STAKE + COST for k in range(1, steps + 1)]
    nets, losses = [], []
    for e in ents:
        risk = start[1] if start[0] == "pct" else start[1] / STAKE + COST
        stop = -risk
        if move == "entry":
            at1 = 0.0
        elif move == "half":
            at1 = -risk / 2
        elif move == "quarter":
            at1 = -risk / 4
        else:
            at1 = -risk
        high = 0.0
        hit = 0
        px = e["path"][-1] if e["path"] else 0.0
        for r in e["path"]:
            if r > high:
                high = r
            if r <= stop:
                px = stop
                break
            while hit < steps and high >= gs[hit]:
                hit += 1
                if hit == 1:
                    stop = max(stop, at1)
                stop = max(stop, high * (1 - trail))
            px = r
        n = net_of(px)
        nets.append(n)
        if n < 0:
            losses.append(-n)
    if not losses:
        return None
    med = statistics.median(nets)
    mean = sum(nets) / len(nets)
    ball = peak = dd = 0.0
    for n in nets:
        ball += n
        peak = max(peak, ball)
        dd = max(dd, peak - ball)
    run = statistics.median([e["run"] for e in ents])
    return dict(n=len(nets), ratio=run * STAKE / statistics.median(losses),
                mean=mean, med=med, worst=min(nets), dd=dd,
                win=100 * sum(1 for x in nets if x > 0) / len(nets))


def part2(tp, ents):
    print(f"\n-- 2. the ladder search, {len(ents)} entries, "
          f"{len(STEPS) * len(GOALS1) * len(MOVES) * len(TRAILS) * len(STARTS):,}"
          f" ladders --", flush=True)
    rows = []
    for st in STEPS:
        for g1 in GOALS1:
            for mv in MOVES:
                for tr in TRAILS:
                    for start in STARTS:
                        s = ladder(ents, st, g1, mv, tr, start)
                        if s and s["n"] >= 100:
                            s.update(steps=st, goal1=g1, move=mv, trail=tr,
                                     start=start)
                            rows.append(s)
    print(f"  ladders with 100+ trades: {len(rows)}")
    rows.sort(key=lambda r: -r["mean"])
    print(f"  {'steps':>5}{'goal1':>6}{'move':>10}{'trail':>7}{'start':>6}"
          f"{'trd':>5}{'RATIO':>7}{'mean':>7}{'med':>7}{'win%':>6}"
          f"{'worst':>8}{'dd':>7}")
    for r in rows[:20]:
        print(f"  {r['steps']:>5}{r['goal1']:>6.0f}{r['move']:>10}"
              f"{100 * r['trail']:>6.2f}%"
              f"{(r['start'][1] if r['start'][0] == 'usd' else 100 * r['start'][1]):>6.2f}"
              f"{r['n']:>5}{r['ratio']:>7.2f}{r['mean']:>7.2f}{r['med']:>7.2f}"
              f"{r['win']:>6.1f}{r['worst']:>8.2f}{r['dd']:>7.0f}")
    return rows


def part3(pds):
    print("\n-- 3. one hard cap, all four kinds, 120-minute hold --", flush=True)
    print(f"  {'kind':<9}{'cap':>6}{'trd':>6}{'RATIO':>7}{'mean':>7}{'med':>7}"
          f"{'win%':>6}{'worst':>8}")
    for kind in kinds.KINDS:
        for cap in (0.005, 0.010, 0.020):
            td = []
            for pd in pds:
                b, _, _ = kinds.build(pd, kind, HOLD, cap * STAKE)
                td += b
            s = kinds.stats(td)
            if s and s["n"] >= 100:
                med = statistics.median([t["net"] for t in td])
                print(f"  {kind:<9}{100 * cap:>5.1f}%{s['n']:>6}{s['ratio']:>7.2f}"
                      f"{s['net']:>7.2f}{med:>7.2f}{s['win']:>6.1f}"
                      f"{s['worst']:>8.2f}")
            else:
                print(f"  {kind:<9}{100 * cap:>5.1f}%    under 100 trades")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="bcs-oct")
    a = ap.parse_args()
    tp = [t for t in ps.TAPES if t["key"] == a.tape][0]
    print(f"=== {tp['label']}", flush=True)
    pds = rt.load(tp)
    ents = entries(pds)
    for e in ents:
        e["net"] = net_of(e["path"][-1] if e["path"] else 0.0)
    part1(tp, ents)
    part2(tp, ents)
    part3(pds)


if __name__ == "__main__":
    main()
