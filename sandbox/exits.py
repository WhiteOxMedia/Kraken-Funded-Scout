"""The exit sweep on the 168-hour horizon, priced at Kraken Funded.

Entry: five-minute continuation, entry on the push, 8% disaster cap, one trade
at a time, prints only. Then every exit combination:

  target   3.0 / 3.5 / 4.0 / 4.5% as a resting limit sell
  trail    starts once up 1 / 2 / 3%, width 0.5 / 1.0 / 1.5 / 2.0%
  partial  sell half at the target, trail the rest
  time     48 / 72 / 168 hours for whatever is still open

Fee: Kraken Funded only. 0.04% spread a side, 0.08% round trip, no maker/taker
split, no rebate. Two columns:
  funded       round trip 0.08% ($0.80 per $1,000)  <- the Scout's path
  funded_slip  the same plus a 0.02%/side slip (0.12%, $1.20), a stress

A target fills only when a print trades at or above it. A target that is never
reached is not a win: the trade exits by the trail or the clock. The fill rate
per target is reported.

Pass rule per row: median net >= the break-even in dollars, 100+ trades,
median net above break-even on BOTH halves of the tape, and not carried by one
coin (median still above break-even with the best coin removed).

Usage:
    python sandbox/exits.py --tape tape13
"""
from __future__ import annotations

import argparse
import statistics

import numpy as np

import fees
import kinds
import printsim as ps
import prints as pstore

STAKE = 1000.0
HOLD = 168
CAP = 0.08
TARGETS = (0.030, 0.035, 0.040, 0.045)
STARTS = (0.01, 0.02, 0.03)
WIDTHS = (0.005, 0.010, 0.015, 0.020)
TIMES = (48, 72, 168)
PATHS = ("funded", "funded_slip")
RT = {"funded": fees.round_trip("funded"),
      "funded_slip": fees.round_trip("funded", slip=True)}
BE = fees.breakeven_usd("funded")            # $0.80


def entries(pds):
    """One trade at a time per coin: push entry, then the 168h print path."""
    import bisect
    out = []
    for pd in pds:
        series = pd["series"]
        stamps = [x[0] for x in series]
        sigs = kinds.signals(pd, "cont5")
        sig_ts = [series[i][0] for i in sigs]
        busy = 0.0
        t_stop = series[-1][0] - HOLD * 3600 - 60
        idx = 0
        while idx < len(sigs):
            i = sigs[idx]
            if series[i][0] > t_stop:
                break
            if series[i][0] < busy:
                idx = bisect.bisect_left(sig_ts, busy)
                continue
            idx += 1
            t = kinds.trade_at(pd, i, HOLD * 60, CAP * STAKE)
            if t is None or t["ts"] < busy:
                continue
            j = bisect.bisect_left(stamps, t["ts"])
            if j >= len(series):
                continue
            end = series[j][0] + HOLD * 3600
            k = bisect.bisect_right(stamps, end)
            seg = series[j + 1:k]
            if not seg:
                continue
            ts = np.fromiter((x[0] for x in seg), float, len(seg))
            px = np.fromiter((x[1] for x in seg), float, len(seg))
            r = px / series[j][1] - 1.0
            high = np.maximum.accumulate(r)
            out.append(dict(pair=pd["pair"], ts0=series[j][0], ts=ts, r=r,
                            high=high, runmax=max(0.0, float(high[-1])),
                            exit_ts=end))
            busy = t["exit_ts"]
    out.sort(key=lambda e: e["ts0"])
    return out


def exit_of(e, target, start, width, tmin, partial):
    """Returns (exit fraction vs entry, exit kind, target filled)."""
    ts, r, high = e["ts"], e["r"], e["high"]
    n = int(np.searchsorted(ts, e["ts0"] + tmin * 3600, side="right"))
    if n <= 0:
        return 0.0, "time", False
    rr, hh = r[:n], high[:n]
    cap_mask = rr <= -CAP
    i_cap = int(np.argmax(cap_mask)) if cap_mask.any() else None
    t_mask = rr >= target
    i_tgt = int(np.argmax(t_mask)) if t_mask.any() else None
    i_on = int(np.searchsorted(hh, start, side="left"))
    if i_on < n:
        tr_mask = rr <= hh - width
        tr_mask[:i_on] = False
        i_tr = int(np.argmax(tr_mask)) if tr_mask.any() else None
    else:
        i_on = None
        i_tr = None

    if not partial:
        idxs = [(i_cap, "cap"), (i_tgt, "target"), (i_tr, "trail")]
        idxs = [(k, nm) for k, nm in idxs if k is not None]
        if not idxs:
            return float(rr[-1]), "time", False
        k, nm = min(idxs)
        if nm == "cap":
            return -CAP, "cap", False
        if nm == "target":
            return target, "target", True
        return float(hh[k] - width), "trail", False

    # partial: half at the target if the target prints before any exit
    # (cap is checked before the target at the same print; the target is
    # checked before the trail, so a trail print at the target level still
    # fills the target first)
    if (i_tgt is not None
            and (i_cap is None or i_cap > i_tgt)
            and (i_tr is None or i_tr >= i_tgt)):
        a = i_tgt + 1
        cap_mask = rr[a:] <= -CAP
        j_cap = a + int(np.argmax(cap_mask)) if cap_mask.any() else None
        if i_on is not None and i_on < n:
            tr_mask = rr[a:] <= hh[a:] - width
            if i_on > a:
                tr_mask[:i_on - a] = False
            j_tr = a + int(np.argmax(tr_mask)) if tr_mask.any() else None
        else:
            j_tr = None
        idxs = [(j_cap, "cap"), (j_tr, "trail")]
        idxs = [(k, nm) for k, nm in idxs if k is not None]
        if not idxs:
            return (target + float(rr[-1])) / 2.0, "partial-time", True
        k, nm = min(idxs)
        if nm == "cap":
            return (target - CAP) / 2.0, "partial-cap", True
        return (target + float(hh[k] - width)) / 2.0, "partial-trail", True
    idxs = [(i_cap, "cap"), (i_tr, "trail")]
    idxs = [(k, nm) for k, nm in idxs if k is not None]
    if not idxs:
        return float(rr[-1]), "time", False
    k, nm = min(idxs)
    if nm == "cap":
        return -CAP, "cap", False
    return float(hh[k] - width), "trail", False


def judge(trades, t0, t1, be=BE, stake=STAKE):
    """Pass test on a list of dict(ts, net, run, pair)."""
    nets = [t["net"] for t in trades]
    n = len(nets)
    if not n:
        return None
    runs = [t["run"] for t in trades]
    losses = [-x for x in nets if x < 0]
    med = statistics.median(nets)
    ratio = (statistics.median(runs) * stake / statistics.median(losses)
             if losses else float("inf"))
    mid = (t0 + t1) / 2
    h1 = [t["net"] for t in trades if t["ts"] < mid]
    h2 = [t["net"] for t in trades if t["ts"] >= mid]
    m1 = statistics.median(h1) if h1 else 0.0
    m2 = statistics.median(h2) if h2 else 0.0
    by = {}
    for t in trades:
        by[t["pair"]] = by.get(t["pair"], 0.0) + t["net"]
    top = max(by, key=by.get) if by else None
    rest = [t["net"] for t in trades if t["pair"] != top]
    med_rest = statistics.median(rest) if rest else 0.0
    share = (100.0 * by[top] / sum(nets)) if top and sum(nets) > 0 else 0.0
    ok = (n >= 100 and med >= be and m1 >= be and m2 >= be and med_rest >= be)
    why = []
    if n < 100:
        why.append(f"{n}<100")
    if med < be:
        why.append(f"med {med:.2f}<{be:.2f}")
    if m1 < be:
        why.append(f"h1 {m1:.2f}")
    if m2 < be:
        why.append(f"h2 {m2:.2f}")
    if med_rest < be:
        why.append(f"ex-{top} {med_rest:.2f}")
    return dict(n=n, med=med, mean=sum(nets) / n, ratio=ratio,
                run=100 * statistics.median(runs), m1=m1, m2=m2,
                med_rest=med_rest, top=top, share=share, ok=ok,
                why="; ".join(why) if why else "pass")


def run(tape):
    t0, t1 = ps.unix("2026-09-21"), ps.unix("2026-11-30")
    pairs = tape["pairs"]
    pds = []
    for p in pairs:
        s = pstore.load(p, t0, t1)
        if s:
            pds.append(dict(pair=p, series=s))
    print(f"=== 13-coin print tape, {len(pds)} coins, "
          f"{len(pairs)} asked", flush=True)
    ents = entries(pds)
    days = (ents[-1]["ts0"] - ents[0]["ts0"]) / 86400 if ents else 0
    print(f"entries for a {HOLD}h hold: {len(ents)} over {days:.1f} days",
          flush=True)
    print(f"break-even at Funded: {fees.breakeven():.2f}% = ${BE:.2f} per "
          f"$1,000; bar = median net >= ${BE:.2f}", flush=True)
    if not ents:
        return
    # fill rate per target inside the 168h window
    for target in TARGETS:
        hits = 0
        for e in ents:
            n = int(np.searchsorted(e["ts"], e["ts0"] + 168 * 3600,
                                    side="right"))
            if n > 0 and float(np.max(e["r"][:n])) >= target:
                hits += 1
        print(f"  target {100 * target:.1f}%: reached by a print in "
              f"{hits} of {len(ents)} trades ({100 * hits / len(ents):.1f}%)",
              flush=True)

    rows = []
    for target in TARGETS:
        for start in STARTS:
            for width in WIDTHS:
                for tmin in TIMES:
                    for partial in (False, True):
                        if start >= target and partial:
                            continue
                        tr = []
                        hits = 0
                        for e in ents:
                            rx, kind, filled = exit_of(e, target, start,
                                                       width, tmin, partial)
                            if filled:
                                hits += 1
                            tr.append((e, rx, filled))
                        row = dict(target=target, start=start, width=width,
                                   tmin=tmin, partial=partial,
                                   hit=100 * hits / len(ents))
                        for path in PATHS:
                            fee = RT[path] * STAKE
                            td = [dict(ts=e["ts0"], pair=e["pair"],
                                       net=(1.0 + rx) * STAKE - STAKE - fee,
                                       run=e["runmax"]) for e, rx, _ in tr]
                            row[path] = judge(td, t0, t1)
                        rows.append(row)
    print(f"\nrows: {len(rows)}", flush=True)
    print(f"  {'tgt':>5}{'tr@':>5}{'w':>6}{'time':>5}{'pt':>4}{'hit%':>6}"
          f"{'trd':>5}{'BE$':>6}{'med$':>7}{'mean$':>7}{'ratio':>6}"
          f"{'h1':>7}{'h2':>7}{'ex-top':>8}{'top':>5}{'PASS':>6}", flush=True)
    for r in rows:
        j = r["funded"]
        print(f"  {100 * r['target']:>5.1f}{100 * r['start']:>4.0f}%"
              f"{100 * r['width']:>5.1f}%{r['tmin']:>5}"
              f"{'y' if r['partial'] else '-':>4}{r['hit']:>6.0f}"
              f"{j['n']:>5}{BE:>6.2f}{j['med']:>7.2f}{j['mean']:>7.2f}"
              f"{j['ratio']:>6.2f}{j['m1']:>7.2f}{j['m2']:>7.2f}"
              f"{j['med_rest']:>8.2f}{j['share']:>5.0f}"
              f"{'PASS' if j['ok'] else 'fail':>6}", flush=True)
    for path in PATHS:
        npass = sum(1 for r in rows if r[path]["ok"])
        best = max(rows, key=lambda r: r[path]["med"])
        b = best[path]
        print(f"\n{path}: rows passed {npass} of {len(rows)}; best median "
              f"${b['med']:+.2f} on {b['n']} trades (target "
              f"{100 * best['target']:.1f}%, trail@{100 * best['start']:.0f}% "
              f"w {100 * best['width']:.1f}%, {best['tmin']}h, "
              f"{'partial' if best['partial'] else 'full'}), hit "
              f"{best['hit']:.0f}%, ratio {b['ratio']:.2f}, "
              f"h1 {b['m1']:+.2f}, h2 {b['m2']:+.2f}, ex-top {b['med_rest']:+.2f}",
              flush=True)
    pos = sum(1 for r in rows if r["funded"]["med"] > 0)
    over = sum(1 for r in rows if r["funded"]["med"] >= BE)
    big = sum(1 for r in rows if r["funded"]["n"] >= 100)
    print(f"\nrows with median above 0: {pos}; median above ${BE:.2f}: {over}; "
          f"100+ trades: {big}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="tape13")
    ap.add_argument("--coins", default="XRPUSD,SOLUSD,HYPEUSD,SUIUSD,AVAXUSD,"
                    "UNIUSD,ADAUSD,NEARUSD,TAOUSD,TRXUSD,BTCUSD,ETHUSD,ZECUSD")
    a = ap.parse_args()
    run(dict(pairs=a.coins.split(",")))
