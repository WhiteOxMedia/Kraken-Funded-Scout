"""The hour of the day, as a filter.

1  every trade bucketed by the UTC hour of its push: trades, hit rate, median
   and mean net, and the share of the loss from the worst two hours, for the
   best ladder and for the hourly-window kind.
2  trade only the good hours: best three, worst three, all but the worst three,
   and the 13-15 + 20-00 cluster.
3  the same filter on August and September, to see if the hours repeat.
4  three ways to find the missing $2: hour-of-day liquidity, best two coins
   chosen from earlier data, and the hourly kind with a $2 goal.

Prints only, push accounting, ratio on every row.

Usage:
    python sandbox/hours.py --tape bcs-oct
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
import tail as tl

COST = pushsim.COST
STAKE = 1000.0
HOLD = 120
LAD = dict(steps=1, goal1=2.0, move="entry", trail=0.0008, risk=0.01)


def ladder_nets(ents):
    gs = [LAD["goal1"] * k / STAKE + COST for k in range(1, LAD["steps"] + 1)]
    risk, trail, at1 = LAD["risk"], LAD["trail"], 0.0
    out = []
    for e in ents:
        stop, high, hit = -risk, 0.0, 0
        px = e["path"][-1] if e["path"] else 0.0
        for r in e["path"]:
            if r > high:
                high = r
            if r <= stop:
                px = stop
                break
            while hit < LAD["steps"] and high >= gs[hit]:
                hit += 1
                if hit == 1:
                    stop = max(stop, at1)
                stop = max(stop, high * (1 - trail))
            px = r
        out.append(px * STAKE - STAKE * COST)
    return out


def ladder_trades(ents):
    nets = ladder_nets(ents)
    return [dict(ts=e["ts"], net=n, run=e["run"], pair=e["pair"])
            for e, n in zip(ents, nets)]


def hourly_trades(pds):
    td = []
    for pd in pds:
        b, _, _ = kinds.build(pd, "hourly", HOLD, None)
        for t in b:
            t["pair"] = pd["pair"]
        td += b
    return sorted(td, key=lambda t: t["ts"])


def hod(ts):
    return datetime.fromtimestamp(ts, timezone.utc).hour


def hour_table(td, label):
    buckets = {}
    for t in td:
        buckets.setdefault(hod(t["ts"]), []).append(t["net"])
    loss = sum(-x for x in buckets_total(td) if x < 0)
    print(f"\n  {label}: {len(td)} trades")
    print(f"  {'hour':>5}{'trd':>6}{'hit%':>7}{'median':>8}{'mean':>8}{'loss share':>11}")
    rows = []
    for h in sorted(buckets):
        v = buckets[h]
        neg = sum(-x for x in v if x < 0)
        rows.append((h, len(v), 100 * sum(1 for x in v if x > 0) / len(v),
                     statistics.median(v), sum(v) / len(v), neg))
    worst2 = sorted(rows, key=lambda r: r[4])[:2]
    wsum = sum(r[5] for r in worst2)
    for h, n, hit, med, mean, neg in rows:
        print(f"  {h:>4}h{n:>6}{hit:>7.1f}{med:>8.2f}{mean:>8.2f}"
              f"{100 * neg / max(1e-9, loss):>10.0f}%")
    print(f"  worst two hours: {sorted(r[0] for r in worst2)} "
          f"carry {100 * wsum / max(1e-9, loss):.0f}% of all losses "
          f"on {sum(r[1] for r in worst2)} trades")
    return rows


def buckets_total(td):
    return [t["net"] for t in td]


def apply_hours(td, hours):
    return [t for t in td if hod(t["ts"]) in hours]


def summarise(td, t0, t1, label):
    if len(td) < 100:
        print(f"  {label:<34}{len(td):>5} trades -- under 100, direction only")
        return
    runs = [t["run"] for t in td]
    losses = [-t["net"] for t in td if t["net"] < 0]
    if not losses:
        return
    ok, bad, tries = rt.passes(td, STAKE, t0, t1)
    mean = sum(t["net"] for t in td) / len(td)
    ratio = statistics.median(runs) * STAKE / statistics.median(losses)
    days = (t1 - t0) / 86400
    print(f"  {label:<34}{len(td):>5}{len(td) / days * 30:>8.0f}"
          f"{ratio:>7.2f}{mean:>8.2f}{100 * sum(1 for t in td if t['net'] > 0) / len(td):>7.1f}"
          f"{ok:>4}/{tries:<4}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="bcs-oct")
    a = ap.parse_args()
    tp = [t for t in ps.TAPES if t["key"] == a.tape][0]
    pds = rt.load(tp)
    t0, t1 = pds[0]["t0"], pds[0]["t1"]
    ents = tl.entries(pds)
    lad = ladder_trades(ents)
    hr = hourly_trades(pds)
    print(f"=== {tp['label']}", flush=True)
    r1 = hour_table(lad, "best ladder (1 step, +$2, stop to entry, 1% start)")
    r2 = hour_table(hr, "hourly-window kind, 120-minute hold, no cap")

    best = [r[0] for r in sorted(r1, key=lambda z: -z[4])[:3]]
    worst = [r[0] for r in sorted(r1, key=lambda z: z[4])[:3]]
    rest = [h for h in range(24) if h not in worst]
    clus = set(list(range(13, 15)) + list(range(20, 24)))
    hbest = [r[0] for r in sorted(r2, key=lambda z: -z[4])[:3]]

    print("\n-- 2. trade only these hours --")
    print(f"  {'filter':<34}{'trd':>5}{'/mth':>8}{'RATIO':>7}{'mean':>8}{'hit%':>7}{'PASS':>8}")
    for label, hrs, grp in (
            ("ladder, best 3 hours", set(best), lad),
            ("ladder, worst 3 hours", set(worst), lad),
            ("ladder, all but worst 3", set(rest), lad),
            ("ladder, 13-15 + 20-00", clus, lad),
            ("hourly, best 3 hours", set(hbest), hr),
            ("hourly, worst 3 hours",
             set([r[0] for r in sorted(r2, key=lambda z: z[4])[:3]]), hr),
            ("hourly, all but worst 3",
             set([h for h in range(24)
                  if h not in [r[0] for r in sorted(r2, key=lambda z: z[4])[:3]]]), hr),
            ("hourly, 13-15 + 20-00", clus, hr)):
        summarise(apply_hours(grp, hrs), t0, t1, label)

    keep = set(best)
    base = apply_hours(lad, keep)
    print(f"\n-- 4. the missing $2, on the best-3-hour ladder set "
          f"({len(base)} trades, mean {sum(t['net'] for t in base) / max(1, len(base)):+.2f}) --")
    print(f"  {'filter':<34}{'trd':>5}{'/mth':>8}{'RATIO':>7}{'mean':>8}{'hit%':>7}{'PASS':>8}")

    # (a) hour-of-day liquidity, calibrated on the first half of the tape
    mid = (t0 + t1) / 2
    counts = {}
    for pd in pds:
        c = {}
        for ts, px in pd["series"]:
            c[int(ts // 3600)] = c.get(int(ts // 3600), 0) + 1
        counts[pd["pair"]] = c
    med = {}
    for pair, c in counts.items():
        per = {}
        for hs, n in c.items():
            if hs * 3600 < mid:
                per.setdefault(hod(hs * 3600), []).append(n)
        for h, v in per.items():
            med[(pair, h)] = statistics.median(v)
    liq = []
    for t in base:
        pair = t["pair"]
        hs = int(t["ts"] // 3600)
        m = med.get((pair, hod(t["ts"])))
        have = counts[pair].get(hs, 0)
        if m is None or have > m:
            liq.append(t)
    summarise(liq, t0, t1, "(a) hour volume above median")

    # (b) best two coins from the first half only
    half = mid
    score = {}
    for t in base:
        if t["ts"] < half:
            s = score.setdefault(t["pair"], [0.0, 0])
            s[0] += t["net"]
            s[1] += 1
    rank = sorted(score, key=lambda p: -(score[p][0] / max(1, score[p][1])))
    top2 = set(rank[:2])
    pick = [t for t in base if t["ts"] >= half and t["pair"] in top2]
    summarise(pick, half, t1, f"(b) top 2 coins {sorted(top2)} 2nd half")

    # (c) the hourly kind, run through the same $2 ladder
    hents = tl.entries(pds, kind="hourly")
    hlad = ladder_trades(hents)
    summarise(apply_hours(hlad, keep), t0, t1,
              "(c) hourly kind, same $2 ladder")


if __name__ == "__main__":
    main()
