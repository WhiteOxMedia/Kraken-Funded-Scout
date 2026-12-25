"""Sweep of trail width, push figure, thrust, clock and cost cap.

One judging frame for every row, so rows can be compared:

  book $1,000, stake the whole balance
  gate OFF  (H's depth line is a separate switch and only priceable on 2 tapes)
  slip 0.02% worse on entry and exit, doubled in an hour whose turnover is
  below that coin's median. Cost is 0.07% round trip and is NOT tripled in
  thin hours here (that is a different, harsher model).
  one try per day / rolling 3-day block / week / month, same starts as chal.py
  a try ends at the first closed trade at >= $1,120 (PASS) or <= $970 (FAIL),
  else UNFINISHED at the end of its horizon

Columns: PASS / FAIL / UNFIN tries, trades, net (sum over tries), net per
trade, worst single trade, worst try drawdown, median days inside a PASS, and
the pass count on each tape so nothing can look good on one tape alone.

Families
  f1  trail width        0.15 0.30 0.50 0.75 1.00 %
  f2  push figure        $0.05 $0.10 $0.25 $0.50 $1.00, plain and push-armed
  f3  thrust             0.5 1.0 1.5 %
  f4  clock              30 60 120 min on the best two widths
  f5  cost cap           $0.75 $1.00 $1.50

Usage:
    python sandbox/sweep.py --family f1
    python sandbox/sweep.py --family f2 --trail 0.003
    python sandbox/sweep.py --family f3 --trail 0.003 --thrusts 0.005,0.01,0.015
    python sandbox/sweep.py --family f4 --widths 0.003,0.005 --clocks 30,60,120
    python sandbox/sweep.py --family f5 --trail 0.003
"""
from __future__ import annotations

import argparse
import bisect
import json
import statistics
from pathlib import Path

import chal
import sim
import sim5

OUT = Path(__file__).resolve().parent
SLIP = chal.SLIP
BOOK = chal.BOOK
HARSH = [False]


def load_tape(tp):
    t0, t1 = chal.unix(tp["t0"]), chal.unix(tp["t1"])
    if tp["kind"] == "1m":
        names = chal.pairs_1m(t0, t1)
        bars = sim.load_bars(names, t0, t1)
        alias = None
    else:
        _, bars = sim5.load()
        names = sorted(bars)
        alias = {c: c + "USD" for c in names}
    names = [n for n in names if bars.get(n)]
    days = chal.days_in(t0, t1)
    gates, stress = chal.depth_maps(names, days, alias)
    tries = chal.tries_1m(t0, t1) if tp["kind"] == "1m" else chal.tries_5m(t0, t1)
    return dict(tp=tp, t0=t0, t1=t1, bars=bars, names=names, days=days,
                gates=gates, stress=stress, tries=tries, ent={}, ets={},
                ts={p: [b[0] for b in v] for p, v in bars.items()})


def ent_for(tape, thrust):
    key = round(thrust, 6)
    if key not in tape["ent"]:
        fn = sim.entries_for if tape["tp"]["kind"] == "1m" else sim5.entries_for
        e = fn(tape["bars"], thrust=thrust)
        tape["ent"][key] = e
        tape["ets"][key] = {p: [x[0] for x in v] for p, v in e.items()}
    return tape["ent"][key], tape["ets"][key]


def judge(tr, s):
    verdict, _idx, last = chal.cross(tr)
    if _idx is not None:
        tr = tr[:_idx + 1]          # the try ends at the crossing trade
    bal = BOOK
    peak = bal
    dd = 0.0
    for x in tr:
        bal += x["net"]
        peak = max(peak, bal)
        dd = max(dd, peak - bal)
    return dict(verdict=verdict, trades=len(tr),
                net=round(sum(x["net"] for x in tr), 4),
                worst=round(min((x["net"] for x in tr), default=0.0), 4),
                dd=round(dd, 4),
                days=((last["exit_ts"] - s) / 86400
                      if verdict == "PASS" and last else 0.0))


def agg(rows):
    p = sum(1 for r in rows if r["verdict"] == "PASS")
    f = sum(1 for r in rows if r["verdict"] == "FAIL")
    u = sum(1 for r in rows if r["verdict"] == "UNFIN")
    trades = sum(r["trades"] for r in rows)
    net = sum(r["net"] for r in rows)
    return dict(pass_n=p, fail_n=f, unfin_n=u, tries=len(rows), trades=trades,
                net=round(net, 2),
                per_trade=round(net / trades, 2) if trades else 0.0,
                worst=round(min((r["worst"] for r in rows), default=0.0), 2),
                worst_dd=round(max((r["dd"] for r in rows), default=0.0), 2),
                med_days=(round(statistics.median(
                    [r["days"] for r in rows if r["verdict"] == "PASS"]), 2)
                    if p else None))


def run_variant(tape, v):
    cfg = dict(stop_net=None, trail=v["trail"], quick=False,
               clock=v.get("clock", 120), push_usd=v.get("push", 0.10))
    if v.get("arm"):
        cfg["arm_trail"] = v["arm"]
    ent, ets = ent_for(tape, v.get("thrust", 0.005))
    slip = v.get("slip", SLIP)
    cap = v.get("cap", 0.0)
    g = tape["gates"] if v.get("gate") else None
    rows = []
    for tr in tape["tries"]:
        s, e = tr["s"], tr["e"]
        b2 = {p: w[bisect.bisect_left(tape["ts"][p], s):
                   bisect.bisect_left(tape["ts"][p], e)]
              for p, w in tape["bars"].items()}
        e2 = {p: w[bisect.bisect_left(ets[p], s):
                   bisect.bisect_left(ets[p], e)] for p, w in ent.items()}
        if tape["tp"]["kind"] == "1m":
            trades = sim.run_window(b2, e2, s, e, cfg, BOOK, g, tape["stress"],
                                    tape["gates"][1], slip=slip, stake=None,
                                    cost_cap=cap, stress_cost=False,
                                    harsh=HARSH[0])
        else:
            trades = sim5.run_window(b2, e2, s, e, cfg, BOOK, flat=BOOK,
                                     slip=slip, gates=g,
                                     gate_mult=tape["gates"][1],
                                     stress=tape["stress"], cost_cap=cap,
                                     stress_cost=False, harsh=HARSH[0])
        rows.append(judge(trades, s))
    return rows


def variants(family, a):
    w = a.trail
    if family == "f1":
        return [dict(label=f"trail {100 * x:.2f}%", trail=x)
                for x in a.widths]
    if family == "f2":
        out = [dict(label=f"push ${p:.2f} plain", trail=w, push=p)
               for p in a.pushes]
        out += [dict(label=f"push ${p:.2f} + arm 0.15%", trail=w, push=p,
                     arm=0.0015) for p in a.pushes]
        return out
    if family == "f3":
        return [dict(label=f"thrust {100 * t:.1f}%", trail=w, thrust=t)
                for t in a.thrusts]
    if family == "f4":
        return [dict(label=f"trail {100 * x:.2f}% clock {c}min", trail=x,
                     clock=c) for x in a.widths for c in a.clocks]
    if family == "f5":
        out = [dict(label=f"cap ${c:.2f}", trail=w, cap=c) for c in a.caps]
        out += [dict(label="cap $0.75, no slip", trail=w, cap=0.75, slip=0.0),
                dict(label="no cap (reference)", trail=w, cap=0.0)]
        return out
    raise SystemExit(f"unknown family {family}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="f1")
    ap.add_argument("--trail", type=float, default=0.003)
    ap.add_argument("--widths", default="0.0015,0.003,0.005,0.0075,0.01")
    ap.add_argument("--pushes", default="0.05,0.10,0.25,0.50,1.00")
    ap.add_argument("--thrusts", default="0.005,0.01,0.015")
    ap.add_argument("--clocks", default="30,60,120")
    ap.add_argument("--caps", default="0.75,1.00,1.50")
    ap.add_argument("--tape", default="all")
    ap.add_argument("--harsh", action="store_true",
                    help="price a stop touch at min(stop, close)")
    a = ap.parse_args()
    HARSH[0] = a.harsh
    a.widths = [float(x) for x in a.widths.split(",")]
    a.pushes = [float(x) for x in a.pushes.split(",")]
    a.thrusts = [float(x) for x in a.thrusts.split(",")]
    a.clocks = [int(x) for x in a.clocks.split(",")]
    a.caps = [float(x) for x in a.caps.split(",")]

    vs = variants(a.family, a)
    tapes = chal.TAPES if a.tape == "all" else [t for t in chal.TAPES
                                                if t["key"] == a.tape]
    print(f"\n=== {a.family} {'(harsh fills)' if a.harsh else ''} ===")
    print("frame: $1,000 stake, gate off, slip 0.02% each way (doubled in thin "
          "hours), 184 tries over 4 tapes"
          + (", stop priced at min(stop, close)" if a.harsh else ""))
    head = (f"{'variant':<26}{'PASS':>5}{'FAIL':>5}{'UNFIN':>6}{'rate':>10}"
            f"{'trades':>8}{'net':>10}{'net/trd':>8}{'worst':>8}{'worstDD':>9}"
            f"{'medDays':>8}   per tape aug-1m / sep-1m / dec-1m / 5m")
    print(head)
    out = {}
    loaded = {tp["key"]: load_tape(tp) for tp in tapes}
    for v in vs:
        per, allrows = {}, []
        for key, tape in loaded.items():
            rows = run_variant(tape, v)
            per[key] = agg(rows)
            allrows += rows
        t = agg(allrows)
        t["per_tape"] = {k: [x["pass_n"], x["tries"]] for k, x in per.items()}
        t["label"] = v["label"]
        md = "-" if t["med_days"] is None else f"{t['med_days']:.1f}"
        ptx = " ".join(f"{k.split('-')[0]}{'-1m' if 'm-' in k else ''}"
                       f" {per[k]['pass_n']}/{per[k]['tries']}"
                       for k in per)
        print(f"{v['label']:<26}{t['pass_n']:>5}{t['fail_n']:>5}"
              f"{t['unfin_n']:>6}{t['pass_n']}/{t['tries']:<9}"
              f"{t['trades']:>8,}{t['net']:>10,.2f}{t['per_trade']:>8.2f}"
              f"{t['worst']:>8.2f}{t['worst_dd']:>9.2f}{md:>8}   {ptx}")
        out[v["label"]] = t
    name = f"sweep_{a.family}{'_harsh' if a.harsh else ''}.json"
    (OUT / name).write_text(json.dumps(out, indent=1))
    print(f"\nwrote sandbox/{name}")


if __name__ == "__main__":
    main()
