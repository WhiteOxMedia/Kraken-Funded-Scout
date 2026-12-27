"""Where the maths works: longer holds against the real fee.

The fee is charged once, whatever the move size, so a bigger move is cheaper to
trade. This tests holds of 4, 12, 24, 72 and 168 hours with a wide disaster cap
only (5%, 8%, 12% of the stake), on the four kinds of trade.

Every row prints the break-even move (fees plus slip, in percent and dollars on
$1,000) and the ratio of the median run to it. No set-up may be called good
unless that ratio is 3 or more.

Usage:
    python sandbox/horizon.py --tape bcs-oct
"""
from __future__ import annotations

import argparse
import statistics

import fees
import kinds
import printsim as ps
import ratio as rt

STAKE = 1000.0
HOLDS = (4, 12, 24, 72, 168)
CAPS = (0.05, 0.08, 0.12)
BE = fees.breakeven("spot1")          # percent, taker both legs
BE_USD = BE / 100.0 * STAKE

HDR = (f"  {'kind':<8}{'hold':>5}{'cap':>5}{'trd':>6}{'/mth':>7}{'run med':>9}"
       f"{'BE':>7}{'x BE':>6}{'net':>8}{'worst':>8}{'dd':>7}{'win%':>6}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="bcs-oct")
    a = ap.parse_args()
    tp = [t for t in ps.TAPES if t["key"] == a.tape][0]
    pds = rt.load(tp)
    t0, t1 = pds[0]["t0"], pds[0]["t1"]
    days = (t1 - t0) / 86400
    print(f"=== {tp['label']}  ({len(pds)} coins, {days:.1f} days)", flush=True)
    print(f"break-even move at {fees.LABEL['spot1']}: {BE:.2f}% = ${BE_USD:.2f} "
          f"per $1,000; a good set-up needs a median run of {3 * BE:.2f}%")
    print(HDR)
    rows = []
    for kind in kinds.KINDS:
        for h in HOLDS:
            for cap in CAPS:
                td = []
                for pd in pds:
                    b, _, _ = kinds.build(pd, kind, h * 60, cap * STAKE)
                    td += b
                s = kinds.stats(td)
                if not s:
                    continue
                xbe = s["run"] / BE
                rows.append(dict(kind=kind, hold=h, cap=cap, s=s, xbe=xbe))
                if s["n"] < 100:
                    continue
                print(f"  {kind:<8}{h:>5}{100 * cap:>4.0f}%{s['n']:>6}"
                      f"{s['n'] / days * 30:>7.0f}{s['run']:>8.2f}%{BE:>6.2f}%"
                      f"{xbe:>6.2f}{s['net']:>8.2f}{s['worst']:>8.1f}"
                      f"{s['dd']:>7.0f}{s['win']:>6.1f}", flush=True)
    thin = [r for r in rows if r["s"]["n"] < 100]
    print(f"  rows under 100 trades (not findings): {len(thin)} of {len(rows)}")
    if not rows:
        return
    best = max(rows, key=lambda r: r["s"]["net"])
    b = best["s"]
    print(f"\n  best net with 100+ trades: {best['kind']} hold {best['hold']}h "
          f"cap {100 * best['cap']:.0f}% -> {b['n']} trades, "
          f"run {b['run']:.2f}%, {best['xbe']:.2f}x break-even, "
          f"net {b['net']:+.2f}")

    print("\n  -- fee paths on that horizon --")
    print(f"  {'path':<38}{'BE move':>9}{'net':>9}{'x BE':>6}")
    for name in ("spot1", "spot3", "fut1", "app", "krakenplus"):
        be = fees.breakeven(name)
        net = fees.net_at(b["net"], name) / b["n"] * b["n"] / b["n"]
        net = fees.net_at(b["net"], name)
        print(f"  {fees.LABEL[name]:<38}{be:>8.2f}%{net:>9.2f}{b['run'] / be:>6.2f}")


if __name__ == "__main__":
    main()
