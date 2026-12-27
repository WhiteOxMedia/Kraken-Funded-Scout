"""Queued for the 13-coin print tape: 21 Sep - 30 Nov 2026.

Runs the four rows that survived on the August tape, plus the structural stop at
50% depth. Prints only, owner's accounting, the ratio on every row.

    python sandbox/tape13.py
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import chal
import grid
import printsim as ps
import pushsim
import ratio as rt
import structstop as ss

OUT = Path(__file__).resolve().parent
T0, T1 = "2026-09-21", "2026-11-30"


def pairs_with_prints():
    c = sqlite3.connect(str(OUT / "prints.db"))
    try:
        rows = c.execute("select distinct pair from prints").fetchall()
    finally:
        c.close()
    return sorted(r[0] for r in rows)


def main():
    pairs = pairs_with_prints()
    if not pairs:
        raise SystemExit("prints.db is empty; nothing to run yet")
    tp = dict(key="tape13", label=f"13 coins {T0} to {T1}", t0=T0, t1=T1,
              pairs=pairs)
    pds = rt.load(tp)
    if not pds:
        raise SystemExit("no prints in the window yet")
    t0, t1 = pds[0]["t0"], pds[0]["t1"]
    for pd in pds:
        pd["tick"] = ss.tick_of(pd["series"])
        pd["step"] = ss.step_of(pd["series"])
    days = (t1 - t0) / 86400
    print(f"{tp['label']}: {len(pds)} coins, {days:.1f} days")

    def agg(sp, stop, tgt, stall=False):
        out = []
        for pd in pds:
            frac = stop * pd["adv"] if stop else 0.0
            out += rt.trades(pd, "b", sp, frac, tgt, stall, ss.STAKE)
        out.sort(key=lambda t: t["ts"])
        return out

    rows = [
        ("low, 0.5%, 2x noise, 70%", agg(0.005, 2.0, 0.7 * rt.CAL[0.005])),
        ("low, 0.5%, 3x noise, 50%", agg(0.005, 3.0, 0.5 * rt.CAL[0.005])),
        ("low, 0.5%, 2x noise, stall", agg(0.005, 2.0, 0.0, True)),
    ]
    print(f"\n{'':<28}{'trd':>6}{'loss $':>8}{'RATIO':>7}{'win%':>7}"
          f"{'net':>8}{'PASS':>9}")
    for lbl, td in rows:
        r = rt.stats(td, ss.STAKE, t0, t1)
        if r:
            print(f"  {lbl:<26}{r['n']:>6}{r['loss']:>8.2f}{r['ratio']:>7.2f}"
                  f"{r['win']:>7.1f}{r['net']:>8.2f}"
                  f"{r['ok']:>5}/{r['tries']:<4}")

    td = []
    for pd in pds:
        for ctx in pd["ctxs"][0.005]:
            td += ss.one_setup(pd, ctx, 0.005, 0.5, "struct",
                               0.5 * rt.CAL[0.005], ss.STAKE, "none")
    td.sort(key=lambda t: t["ts"])
    r = rt.stats(td, ss.STAKE, t0, t1)
    if r:
        early = 100.0 * sum(1 for t in td if t["stopped"] and t["run"] < 0.003) \
            / max(1, sum(1 for t in td if t["stopped"]))
        print(f"  {'structural, 50% depth':<26}{r['n']:>6}{r['loss']:>8.2f}"
              f"{r['ratio']:>7.2f}{r['win']:>7.1f}{r['net']:>8.2f}"
              f"{r['ok']:>5}/{r['tries']:<4}   early stops {early:.0f}%")


if __name__ == "__main__":
    main()
