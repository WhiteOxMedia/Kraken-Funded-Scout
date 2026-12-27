"""How often does a fresh $1,000 book reach +12% before it reaches -3%?

One try, written down once:

  book      a fresh $1,000.00. No earlier trades. No trade borrowed from
            another run, another coin or the live book.
  start     one stated minute (1m tapes) or bar (5m tape) on one stated tape.
            Nothing before the start counts.
  rules     one exit rule and one gate, fixed for the whole try.
  end       at once, at the first CLOSED trade whose balance is
              >= $1,120.00  -> PASS
              <=  $970.00  -> FAIL
            or at the end of the try's horizon if neither has happened ->
              UNFINISHED, reported with the balance at that moment.
  equity    the balance is read at every closed trade. A position that is
            open and under water is not read. So a try can be below 970
            inside a trade and still be counted. The worst closed trade is
            printed per rule so you can see how large that blind spot is.

Tapes and tries:
  1m Aug 13-31    one try per day (2 starts: 00:00, 12:00 UTC) and one per
                  rolling 3-day block (2 starts: block start, +24 h)
  1m Sep 21-Oct 5 same
  1m Dec 11-14    same; only one 3-day block exists, so this tape is thin
  5m Jun 1-Nov 13 one try per week (2 starts: Mon 00:00, Thu 00:00) and one
                  per month (2 starts: 1st 00:00, 16th 00:00)

The gate is H's depth line: 5% of the thin hour, half usable. Depth history
exists only from 21 Sep, so the gate cannot bite on the August minute tape or
on Jun-Aug of the 5m tape. Those rows are printed as n/a, not as a pass.

Same rules and same cost model as sim.py / sim5.py. Never mixes bar lengths.

Usage:
    python sandbox/chal.py                 every tape, every rule
    python sandbox/chal.py --tape 1m-dec
"""
from __future__ import annotations

import argparse
import bisect
import json
import sqlite3
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sim
import sim5

OUT = Path(__file__).resolve().parent
SB = OUT / "sandbox.db"
LIVE = Path.home() / "Workspace" / "kraken_scout" / "ohlcv_cache.db"

BOOK = 1000.0
TARGET = 1120.0
FLOOR = 970.0
SLIP = 0.0002

TAPES = [
    dict(key="1m-aug", label="1m Aug 13-31", kind="1m",
         t0="2026-08-13 00:00", t1="2026-09-01 00:00"),
    dict(key="1m-sep", label="1m Sep 21-Oct 5", kind="1m",
         t0="2026-09-21 00:00", t1="2026-10-05 00:00"),
    dict(key="1m-dec", label="1m Dec 11-14", kind="1m",
         t0="2026-12-11 00:00", t1="2026-12-14 00:00"),
    dict(key="5m-junnov", label="5m Jun 1-Nov 13", kind="5m",
         t0="2026-06-01 00:00", t1="2026-11-13 00:00"),
]


def unix(s):
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M")
               .replace(tzinfo=timezone.utc).timestamp())


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")


def configs():
    """Six rules, then the same six with slip. H is always full stake."""
    out = []
    for slip, tag in ((0.0, ""), (SLIP, " +slip")):
        for name, var, stake in (("H", "a", None),
                                ("trail", "b0", None),
                                ("trail $500", "b0", 500.0)):
            for gate in (True, False):
                out.append(dict(
                    key=f"{name}|{'on' if gate else 'off'}|{slip}",
                    name=name, var=var, stake=stake, gate=gate,
                    slip=slip,
                    label=f"{name:<10}{'gate on ' if gate else 'gate off'}"
                          f"{tag}"))
    return out


def pairs_1m(t0, t1):
    names = set()
    for path in (SB, LIVE):
        if not path.exists():
            continue
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True,
                              timeout=15)
        try:
            names |= {r[0] for r in con.execute(
                "SELECT DISTINCT pair FROM ohlcv1m WHERE ts>=? AND ts<? "
                "AND volume>0", (t0, t1))}
        except sqlite3.Error:
            pass
        con.close()
    return sorted(names)


def days_in(t0, t1):
    out, d = [], datetime.fromtimestamp(t0, timezone.utc)
    stop = datetime.fromtimestamp(t1, timezone.utc)
    while d < stop:
        out.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)
    return out


def depth_maps(names, days, alias=None):
    """H's depth line per coin per day, and turnover per coin hour.

    alias maps a tape coin name to its depth name (5m 'XRP' -> 'XRPUSD').
    Same arithmetic as sim.depth_gate: 10th percentile of the previous 24
    hours, needs 24 values, then 5% of it and half usable.
    """
    rev = {v: k for k, v in (alias or {}).items()}
    con = sqlite3.connect(f"file:{SB.as_posix()}?mode=ro", uri=True)
    rows = con.execute("SELECT pair, hour_ts, turnover_usd FROM depth_hourly"
                       ).fetchall()
    con.close()
    turn = {}
    keep = set(names)
    for pair, hour, usd in rows:
        name = rev.get(pair, pair)
        if name not in keep:
            continue
        turn.setdefault(name, {})[hour] = float(usd)
    gate, med = {}, {}
    for name, hours in turn.items():
        srt = sorted(hours.items())
        vals = sorted(hours.values())
        med[name] = vals[len(vals) // 2] if vals else 0.0
        per_day = {}
        for day in days:
            d0 = unix(day + " 00:00")
            w = sorted(v for h, v in srt if d0 - 86400 <= h < d0)
            per_day[day] = (w[int(round(0.10 * (len(w) - 1)))]
                            if len(w) >= 24 else None)
        gate[name] = per_day
    return (gate, 0.025), (turn, med)


def tries_1m(t0, t1):
    out = []
    d = t0
    while d + 86400 <= t1:
        for off in (0, 12 * 3600):
            s = d + off
            e = min(s + 86400, t1)
            if e - s >= 20 * 3600:
                out.append(dict(kind="day", s=s, e=e,
                                label="day " + iso(d)[:10]))
        d += 86400
    d = t0
    while d + 3 * 86400 <= t1:
        for off in (0, 86400):
            s, e = d + off, d + off + 3 * 86400
            if e <= t1:
                out.append(dict(kind="3-day", s=s, e=e,
                                label="3d " + iso(d)[:10]))
        d += 86400
    return out


def tries_5m(t0, t1):
    out = []
    d = datetime.fromtimestamp(t0, timezone.utc)
    d = (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0)
    while int(d.timestamp()) < t1:
        ws = int(d.timestamp())
        for off in (0, 3 * 86400):
            s = max(ws + off, t0)
            e = min(ws + 7 * 86400, t1)
            if e - s >= 3 * 86400:
                out.append(dict(kind="week", s=s, e=e,
                                label="week " + iso(max(s, ws))[:10]))
        d += timedelta(days=7)
    for m in (6, 7, 8, 9, 10, 11):
        d0 = datetime(2026, m, 1, tzinfo=timezone.utc)
        d1 = (datetime(2026, m + 1, 1, tzinfo=timezone.utc) if m < 12
              else datetime(2027, 1, 1, tzinfo=timezone.utc))
        a, b = max(int(d0.timestamp()), t0), min(int(d1.timestamp()), t1)
        for off in (0, 15 * 86400):
            s = max(a + off, t0)
            if b - s >= 3 * 86400:
                out.append(dict(kind="month", s=s, e=b,
                                label="month " + d1.strftime("%b")))
    return out


def cross(trades):
    """First closed trade at or past a line, or none."""
    for i, t in enumerate(trades):
        if t["balance"] >= TARGET:
            return "PASS", i, t
        if t["balance"] <= FLOOR:
            return "FAIL", i, t
    return "UNFIN", None, (trades[-1] if trades else None)


def run_tape(tp, cfgs, verbose=True):
    t0, t1 = unix(tp["t0"]), unix(tp["t1"])
    if tp["kind"] == "1m":
        names = pairs_1m(t0, t1)
        bars = sim.load_bars(names, t0, t1)
        entries = sim.entries_for(bars)
        alias = None
    else:
        d5, bars = sim5.load()
        names = sorted(bars)
        entries = sim5.entries_for(bars)
        alias = {c: c + "USD" for c in names}
    names = [n for n in names if bars.get(n)]
    if verbose:
        print(f"\nloading {tp['label']}: {len(names)} coins, "
              f"{sum(len(v) for v in bars.values()):,} bars", flush=True)

    days = days_in(t0, t1)
    gates, stress = depth_maps(names, days, alias)
    covered = sum(1 for d in days
                  if any((gates[0].get(n) or {}).get(d) is not None
                         for n in names))
    tries = tries_1m(t0, t1) if tp["kind"] == "1m" else tries_5m(t0, t1)
    if verbose:
        print(f"  depth history covers {covered}/{len(days)} tape days",
              flush=True)

    tsmap = {p: [b[0] for b in v] for p, v in bars.items()}
    emap = {p: [x[0] for x in v] for p, v in entries.items()}

    res = {c["key"]: [] for c in cfgs}
    for n, tr in enumerate(tries, 1):
        s, e = tr["s"], tr["e"]
        b2 = {p: v[bisect.bisect_left(tsmap[p], s):
                   bisect.bisect_left(tsmap[p], e)] for p, v in bars.items()}
        e2 = {p: v[bisect.bisect_left(emap[p], s):
                   bisect.bisect_left(emap[p], e)] for p, v in entries.items()}
        for c in cfgs:
            cfg = (sim.VARIANTS if tp["kind"] == "1m" else sim5.VARIANTS)[c["var"]]
            g = gates if c["gate"] else None
            if tp["kind"] == "1m":
                trades = sim.run_window(b2, e2, s, e, cfg, BOOK, g, stress,
                                        gates[1], slip=c["slip"],
                                        stake=c["stake"], stress_cost=False)
            else:
                trades = sim5.run_window(b2, e2, s, e, cfg, BOOK,
                                         flat=c["stake"] or BOOK,
                                         slip=c["slip"], gates=g,
                                         gate_mult=gates[1], stress=stress,
                                         stress_cost=False)
            verdict, idx, last = cross(trades)
            row = dict(try_label=tr["label"], kind=tr["kind"], start=iso(s),
                       horizon_h=round((e - s) / 3600, 1), verdict=verdict,
                       trades=(idx + 1) if idx is not None else len(trades),
                       balance=round(last["balance"], 2) if last else BOOK,
                       days=round((last["exit_ts"] - s) / 86400, 2)
                       if last else 0.0,
                       worst=round(min((x["net"] for x in trades), default=0.0), 2))
            res[c["key"]].append(row)
        if verbose and n % 10 == 0:
            print(f"  {n}/{len(tries)} tries", flush=True)

    table = {}
    for c in cfgs:
        rows = res[c["key"]]
        ok = [r for r in rows if r["verdict"] == "PASS"]
        bad = [r for r in rows if r["verdict"] == "FAIL"]
        unf = [r for r in rows if r["verdict"] == "UNFIN"]
        table[c["key"]] = dict(
            label=c["label"], tries=len(rows), pass_n=len(ok), fail_n=len(bad),
            unfin_n=len(unf),
            rate=f"{len(ok)} of {len(rows)}",
            med_days_pass=(round(statistics.median([r["days"] for r in ok]), 2)
                           if ok else None),
            med_trades_pass=(statistics.median([r["trades"] for r in ok])
                             if ok else None),
            worst_trade=min((r["worst"] for r in rows), default=0.0),
            med_end_unfin=(round(statistics.median([r["balance"] for r in unf]), 2)
                           if unf else None),
            best_balance=round(max((r["balance"] for r in rows), default=BOOK), 2),
            rows=rows)
    return dict(tape=tp["label"], kind=tp["kind"], days=len(days),
                coins=len(names), tries=len(tries),
                depth_days=covered, table=table)


def show(tp, cov):
    print(f"\n=== {tp['tape']} ===")
    print(f"{tp['days']} tape days, {tp['coins']} coins, {tp['tries']} tries, "
          f"depth covers {tp['depth_days']}/{tp['days']} days")
    head = (f"{'rule':<22}{'tries':>6}{'PASS':>6}{'FAIL':>6}{'UNFIN':>6}"
            f"{'pass rate':>12}{'med days':>9}{'med trd':>8}{'worst':>8}"
            f"{'best bal':>9}")
    print(head)
    for k, v in cov.items():
        if v["pass_n"] == v["fail_n"] == v["unfin_n"] == 0:
            continue
        if tp["depth_days"] == 0 and "gate on" in v["label"]:
            print(f"{v['label']:<22}{'n/a - no depth history on this tape':>50}")
            continue
        md = "-" if v["med_days_pass"] is None else f"{v['med_days_pass']:.1f}"
        mt = "-" if v["med_trades_pass"] is None else f"{v['med_trades_pass']:.0f}"
        print(f"{v['label']:<22}{v['tries']:>6}{v['pass_n']:>6}{v['fail_n']:>6}"
              f"{v['unfin_n']:>6}{v['rate']:>12}{md:>9}{mt:>8}"
              f"{v['worst_trade']:>8.2f}{v['best_balance']:>9.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="all")
    a = ap.parse_args()
    cfgs = configs()
    want = TAPES if a.tape == "all" else [t for t in TAPES if t["key"] == a.tape]
    out = {}
    for tp in want:
        r = run_tape(tp, cfgs)
        show(r, r["table"])
        out[tp["key"]] = {kk: vv for kk, vv in r.items() if kk != "table"}
        out[tp["key"]]["table"] = {
            k: {kk: vv for kk, vv in v.items() if kk != "rows"}
            for k, v in r["table"].items()}
    (OUT / "chal_results.json").write_text(json.dumps(out, indent=1))
    print("\nwrote sandbox/chal_results.json")


if __name__ == "__main__":
    main()
