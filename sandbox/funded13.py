"""The 13-coin print tape at the real Funded cost.

  a  the best ladder (1 step, +$2 goal, stop to entry, 0.08% trail, 1% start)
     on the 120-minute continuation, with the hour filter that led before
     (all hours except the worst three)
  c  the four kinds, time-boxed, and the minute-wick ladder (0.5% thrust on
     one-minute print bars, push entry, same ladder, 120-minute hold)

Fee: Kraken Funded, 0.04% spread a side = 0.08% round trip ($0.80 per $1,000).
A second column adds a 0.02%/side slip (0.04% round trip = $0.40 a trade).

Prints only, push accounting. 13 coins: the plan list, no ARBUSD/OPUSD.
Usage:
    python sandbox/funded13.py --part a|c|check
"""
from __future__ import annotations

import argparse
import bisect
import statistics
import time
from datetime import datetime, timezone

import chal
import fees
import grid
import hours
import kinds
import printsim as ps
import prints as pstore
import pushsim
import ratio
import ratio as rt
import sim
import structstop
import tail
from exits import judge

STAKE = 1000.0
SLIP_USD = 2 * fees.SLIP * STAKE          # $0.40 a trade, the slip stress
PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
T0, T1 = "2026-09-21", "2026-11-30"
BE = fees.breakeven_usd("funded")
PUSH = 0.25


def set_fee():
    fee = fees.round_trip("funded")
    for m in (pushsim, kinds, tail, ratio, hours, structstop, ps, grid):
        if hasattr(m, "COST"):
            m.COST = fee
        if hasattr(m, "SLIP"):
            m.SLIP = 0.0
    chal.SLIP = 0.0
    ratio.RT = ratio.COST + 2 * ratio.SLIP


def load_pds(pairs=PAIRS):
    t0, t1 = ps.unix(T0), ps.unix(T1)
    pds = []
    for p in pairs:
        s = pstore.load(p, t0, t1)
        if s:
            pds.append(dict(pair=p, series=s, t0=t0, t1=t1))
    return pds, t0, t1


def hour(ts):
    return datetime.fromtimestamp(ts, timezone.utc).hour


def report(td, t0, t1, label):
    """td: list of dict(ts, net, run, pair). Prints funded and slip columns."""
    if not td:
        print(f"  {label:<34} no trades")
        return
    s = judge(td, t0, t1)
    slip = judge([dict(t, net=t["net"] - SLIP_USD) for t in td], t0, t1)
    print(f"  {label:<34}{s['n']:>6}{BE:>6.2f}{s['med']:>7.2f}"
          f"{s['mean']:>7.2f}{s['ratio']:>6.2f}{s['run']:>7.2f}%"
          f"{s['m1']:>7.2f}{s['m2']:>7.2f}{s['top']:>8}{s['share']:>5.0f}%"
          f"{'PASS' if s['ok'] else 'fail':>6}"
          f"{slip['med']:>8.2f}{'PASS' if slip['ok'] else 'fail':>6}"
          f"  {s['why']}")
    return s


HDR = (f"  {'row':<34}{'trd':>6}{'BE$':>6}{'med$':>7}{'mean$':>7}"
       f"{'ratio':>6}{'run':>8}{'h1':>7}{'h2':>7}{'top':>8}{'share':>6}"
       f"{'funded':>6}{'slip$':>8}{'slip':>6}")


def part_a(pds, t0, t1):
    set_fee()
    t = time.time()
    ents = tail.entries(pds)
    print(f"\n(a) 120-minute continuation ladder: {len(ents)} entries on "
          f"{len(pds)} coins in {time.time() - t:.0f}s", flush=True)
    lad = hours.ladder_trades(ents)
    rows = {}
    for h in range(24):
        v = [x["net"] for x in lad if hour(x["ts"]) == h]
        if v:
            rows[h] = (len(v), statistics.median(v), sum(v) / len(v))
    print(f"  {'hour':>5}{'trd':>6}{'median':>8}{'mean':>8}")
    for h in sorted(rows):
        n, med, mean = rows[h]
        print(f"  {h:>4}h{n:>6}{med:>8.2f}{mean:>8.2f}")
    worst = sorted(rows, key=lambda h: rows[h][2])[:3]
    best = sorted(rows, key=lambda h: -rows[h][2])[:3]
    keep = set(range(24)) - set(worst)
    print(f"  worst three hours by mean: {sorted(worst)}; "
          f"best three: {sorted(best)}", flush=True)
    print(HDR)
    out = {}
    for label, hrs in (("ladder, all hours", set(range(24))),
                       ("ladder, all but worst 3", keep),
                       ("ladder, worst 3 hours only", set(worst)),
                       ("ladder, best 3 hours", set(best))):
        td = [x for x in lad if hour(x["ts"]) in hrs]
        out[label] = report(td, t0, t1, label)
    return out


def mw_trades(pds):
    """0.5% thrust on one-minute print bars, push entry, ladder exit, 120m."""
    fee = fees.round_trip("funded")
    goal = 2.0 / STAKE + fee
    risk, trail, hold = 0.01, 0.0008, 120 * 60
    out = []
    for pd in pds:
        series = pd["series"]
        stamps = [x[0] for x in series]
        bars = ps.bars_from(series, step=60)
        setups = sim.entries_for({"p": bars}, thrust=0.005)["p"]
        busy = 0.0
        npush = 0
        for ts0, p0 in setups:
            if ts0 < busy:
                continue
            target = p0 * (1 + PUSH / STAKE + pushsim.PUSH_BUFFER)
            j = bisect.bisect_left(stamps, ts0)
            fired = None
            while j < len(series) and series[j][0] <= ts0 + 3600:
                if series[j][1] >= target:
                    fired = j
                    break
                j += 1
            if fired is None:
                npush += 1
                continue
            entry, pts = series[fired][1], series[fired][0]
            end = pts + hold
            stop = -risk
            high = 0.0
            hit = 0
            px = 0.0
            exit_ts = end
            for k in range(fired + 1, len(series)):
                p2, t2 = series[k][1], series[k][0]
                r = p2 / entry - 1.0
                if t2 > end:
                    break
                if r > high:
                    high = r
                if r <= stop:
                    px = stop
                    exit_ts = t2
                    break
                while hit < 1 and high >= goal:
                    hit += 1
                    stop = max(stop, 0.0)
                    stop = max(stop, high * (1 - trail))
                px = r
            net = px * STAKE - STAKE * fee
            out.append(dict(ts=pts, net=net, run=max(0.0, high),
                            pair=pd["pair"], exit_ts=exit_ts))
            busy = exit_ts
        print(f"    {pd['pair']:<8} thrust set-ups {len(setups):>6}, "
              f"never pushed {npush:>5}", flush=True)
    out.sort(key=lambda t: t["ts"])
    return out


def part_c(pds, t0, t1):
    set_fee()
    print(f"\n(c) four kinds, prints only, Funded cost", flush=True)
    print(HDR)
    for kind in kinds.KINDS:
        holds = (15, 30, 60, 120) if kind == "cont5" else (30, 120)
        for hold in holds:
            for cap in (None, 15.0):
                t = time.time()
                td = []
                for pd in pds:
                    b, _, _ = kinds.build(pd, kind, hold, cap)
                    for x in b:
                        x["pair"] = pd["pair"]
                    td += b
                lbl = (f"{kind}, {hold}m, "
                       f"{'no cap' if cap is None else f'-${cap:.0f} cap'}")
                report(td, t0, t1, lbl)
                print(f"      ({time.time() - t:.0f}s)", flush=True)
    print(f"\n(c2) minute-wick ladder: 0.5% thrust, 1m print bars, push "
          f"entry, ladder, 120m", flush=True)
    print(HDR)
    t = time.time()
    mw = mw_trades(pds)
    report(mw, t0, t1, "minute-wick ladder, 0.5% thrust")
    print(f"      ({time.time() - t:.0f}s)", flush=True)


def check():
    """exit_of must agree with a plain loop on real arrays."""
    import numpy as np
    from exits import exit_of
    pds, _, _ = load_pds(["BTCUSD"])
    ents = exit_of.__globals__["entries"](pds)[:6]

    def ref(e, target, start, width, tmin, partial):
        ts, r, high = e["ts"], e["r"], e["high"]
        end = e["ts0"] + tmin * 3600
        h = 0.0
        stop = None
        on = False
        half = None
        last = 0.0
        for i in range(len(ts)):
            if ts[i] > end:
                break
            last = r[i]
            if r[i] > h:
                h = r[i]
            if h >= start and not on:
                on = True
            if on:
                s = h - width
                stop = s if stop is None else max(stop, s)
            if r[i] <= -0.08:
                return (-0.08, "cap", False) if half is None else \
                    ((half - 0.08) / 2, "partial-cap", True)
            if half is None and r[i] >= target:
                if not partial:
                    return target, "target", True
                half = target
                continue
            if on and stop is not None and r[i] <= stop:
                return (stop, "trail", False) if half is None else \
                    ((half + stop) / 2, "partial-trail", True)
        if half is None:
            return last, "time", False
        return (half + last) / 2, "partial-time", True

    bad = 0
    n = 0
    for e in ents:
        for target in (0.03, 0.045):
            for start in (0.01, 0.03):
                for width in (0.005, 0.02):
                    for tmin in (48, 168):
                        for partial in (False, True):
                            a = exit_of(e, target, start, width, tmin, partial)
                            b = ref(e, target, start, width, tmin, partial)
                            n += 1
                            if a[1] != b[1] or abs(a[0] - b[0]) > 1e-12 \
                                    or a[2] != b[2]:
                                bad += 1
                                print("MISMATCH", e["pair"], target, start,
                                      width, tmin, partial, a, b)
    print(f"exit_of vs plain loop: {n - bad} of {n} agree")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="a")
    ap.add_argument("--coins", default=",".join(PAIRS))
    a = ap.parse_args()
    if a.part == "check":
        check()
    else:
        pds, t0, t1 = load_pds(a.coins.split(","))
        print(f"13-coin print tape: {len(pds)} coins loaded; "
              f"break-even Funded {fees.breakeven():.2f}% = ${BE:.2f} per "
              f"$1,000 (slip stress ${SLIP_USD:.2f})", flush=True)
        if a.part == "a":
            part_a(pds, t0, t1)
        elif a.part == "c":
            part_c(pds, t0, t1)
