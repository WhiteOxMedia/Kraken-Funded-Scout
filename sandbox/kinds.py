"""Four kinds of trade, time-boxed, no price stop.

  1 cont5    first break of a five-minute print high
  2 range30  first print above the highest print of the previous 30 minutes
  3 hourly   the same five-minute break, but only in the first ten minutes of
             a new hour, where volume arrives
  4 trend    price above its own 60-minute print average, a 0.2% dip, entry on
             the first print back above that average

The push still applies. owner buys at the push, so a signal only becomes a
trade if price rises the push amount above the signal print within 60 minutes.
Signals that never push are counted and dropped.

Exit: a fixed hold from the push print, no price stop. Optionally one disaster
cap, -$15 or -$25 on a $1,000 stake, which a normal minute cannot reach.

Prints only. The ratio (median run / median loss) is on every row.

Usage:
    python sandbox/kinds.py --tape sol-aug
    python sandbox/kinds.py
"""
from __future__ import annotations

import argparse
import collections
import statistics
from pathlib import Path

import chal
import printsim as ps
import pushsim
import ratio as rt

OUT = Path(__file__).resolve().parent
COST = pushsim.COST
SLIP = chal.SLIP
STAKE = 1000.0
PUSH = 0.25
PUSH_WAIT = 3600
HOLDS = (15, 30, 60, 120)
CAPS = (None, 15.0, 25.0)
KINDS = ("cont5", "range30", "hourly", "trend")


def _rolling_high(series, win):
    """Index of every print that beats the highest print of the last `win` s."""
    dq = collections.deque()
    out = []
    for i, (ts, px) in enumerate(series):
        while dq and series[dq[0]][0] <= ts - win:
            dq.popleft()
        if dq and px > series[dq[0]][1]:
            out.append(i)
        while dq and series[dq[-1]][1] <= px:
            dq.pop()
        dq.append(i)
    return out


def signals(pd, kind):
    series = pd["series"]
    if kind == "cont5":
        return _rolling_high(series, 300)
    if kind == "range30":
        return _rolling_high(series, 1800)
    if kind == "hourly":
        return [i for i in _rolling_high(series, 300)
                if (series[i][0] % 3600) // 60 < 10]
    # trend
    dq = collections.deque()
    s = 0.0
    out = []
    below = False
    peak = 0.0
    low = None
    for i, (ts, px) in enumerate(series):
        while dq and series[dq[0]][0] <= ts - 3600:
            s -= series[dq.popleft()][1]
        avg = s / len(dq) if dq else None
        if avg:
            if px >= avg:
                if below and low is not None and peak > 0 and 1 - low / peak >= 0.002:
                    out.append(i)
                below = False
                low = None
                peak = max(peak, px)
            else:
                if not below:
                    below = True
                    low = px
                else:
                    low = min(low, px)
        dq.append(i)
        s += px
    return out


def trade_at(pd, i, hold, cap):
    """Push check, then the timed exit. None if the push never fires."""
    series = pd["series"]
    t0, px0 = series[i]
    push_px = px0 * (1 + PUSH / STAKE + pushsim.PUSH_BUFFER)
    j = i + 1
    while j < len(series) and series[j][0] <= t0 + PUSH_WAIT:
        if series[j][1] >= push_px:
            break
        j += 1
    if j >= len(series) or series[j][0] > t0 + PUSH_WAIT:
        return None
    entry_ts, entry = series[j][0], series[j][1] * (1 + SLIP)
    end = entry_ts + hold * 60
    cap_px = entry * (1 - (cap / STAKE + COST)) if cap else None
    mfe = 0.0
    k = j + 1
    closed = False
    exit_px, exit_ts = series[j][1], entry_ts
    while k < len(series):
        pts, pxx = series[k]
        if pxx / entry - 1 > mfe:
            mfe = pxx / entry - 1
        if cap_px is not None and pxx <= cap_px:
            exit_px, exit_ts, closed = cap_px, pts, True
            break
        if pts >= end:
            exit_px, exit_ts, closed = pxx, pts, True
            break
        k += 1
    if not closed:
        # the tape ended before the hold did: the trade never closed, so it is
        # not a trade. Booking it flat would fake a loss worth the whole fee.
        return None
    net = (exit_px * (1 - SLIP) / entry - 1) * STAKE - STAKE * COST
    return dict(ts=entry_ts, exit_ts=exit_ts, net=net, run=mfe,
                stopped=cap_px is not None and exit_px <= cap_px)


SIGCACHE = {}


def build(pd, kind, hold, cap):
    key = (pd["pair"], pd["series"][0][0], kind)
    if key not in SIGCACHE:
        SIGCACHE[key] = signals(pd, kind)
    sigs = SIGCACHE[key]
    series = pd["series"]
    out = []
    never = 0
    busy = 0.0
    for i in sigs:
        if series[i][0] < busy:      # cheap skip: a trade is already open
            continue
        t = trade_at(pd, i, hold, cap)
        if t is None:
            never += 1
            continue
        if t["ts"] < busy:
            continue
        out.append(t)
        busy = t["exit_ts"]
    return out, len(sigs), never


def stats(td):
    if not td:
        return None
    runs = [t["run"] for t in td]
    losses = [-t["net"] for t in td if t["net"] < 0]
    if not losses:
        return None
    med_run = statistics.median(runs)
    med_loss = statistics.median(losses)
    net = sum(t["net"] for t in td) / len(td)
    peak = bal = dd = 0.0
    for t in td:
        bal += t["net"]
        peak = max(peak, bal)
        dd = max(dd, peak - bal)
    return dict(n=len(td), run=100 * med_run, loss=med_loss,
                ratio=med_run * STAKE / med_loss, win=100 * sum(
                    1 for t in td if t["net"] > 0) / len(td),
                net=net, worst=min(t["net"] for t in td), dd=dd,
                worst_loss=max(losses), med_loss=med_loss,
                stop=100 * sum(1 for t in td if t["stopped"]) / len(td))


HDR = (f"{'kind':<9}{'hold':>5}{'cap':>5}{'sig':>8}{'pushed':>8}{'nopush':>8}"
       f"{'trd':>6}{'run':>8}{'med loss':>9}{'RATIO':>7}{'win%':>6}{'net':>8}"
       f"{'worst':>8}{'dd':>7}")


def show(kind, hold, cap, s, sigs, never):
    if not s:
        print(f"{kind:<9}{hold:>5}{('-' if not cap else f'{cap:.0f}'):>5}{sigs:>8}"
              f"{sigs - never:>8}{never:>8}      no pushed trade closes")
        return
    print(f"{kind:<9}{hold:>5}{('-' if not cap else f'{cap:.0f}'):>5}{sigs:>8}"
          f"{sigs - never:>8}{never:>8}{s['n']:>6}{s['run']:>7.3f}%"
          f"{s['med_loss']:>9.2f}{s['ratio']:>7.2f}{s['win']:>6.1f}"
          f"{s['net']:>8.2f}{s['worst']:>8.2f}{s['dd']:>7.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="all")
    a = ap.parse_args()
    tapes = ps.TAPES if a.tape == "all" else [t for t in ps.TAPES
                                              if t["key"] == a.tape]
    for tp in tapes:
        pds = rt.load(tp)
        if not pds:
            continue
        t0, t1 = pds[0]["t0"], pds[0]["t1"]
        months = (t1 - t0) / 86400 / 30
        print(f"\n{'=' * 96}\n{tp['label']}  ({len(pds)} coins, "
              f"{(t1 - t0) / 86400:.1f} days)")
        print(HDR)
        best = None
        for kind in KINDS:
            holds = HOLDS if kind == "cont5" else (30, 120)
            for hold in holds:
                for cap in CAPS:
                    agg, sigs, never = [], 0, 0
                    for pd in pds:
                        b, ns, nn = build(pd, kind, hold, cap)
                        agg += b
                        sigs += ns
                        never += nn
                    s = stats(agg)
                    show(kind, hold, cap, s, sigs, never)
                    if s and s["n"] >= 100 and (best is None
                                                or s["ratio"] > best[0]["ratio"]):
                        best = (s, kind, hold, cap)
        if best:
            s, kind, hold, cap = best
            print(f"\n  best row with 100+ trades: {kind} hold {hold} "
                  f"cap {cap} -> ratio {s['ratio']:.2f}, net {s['net']:+.2f}, "
                  f"{s['n']} trades")
            print(f"  {'coin':<8}{'trd':>6}{'sig/mth':>9}{'RATIO':>7}{'win%':>7}"
                  f"{'net':>8}")
            for pd in pds:
                b, ns, nn = build(pd, kind, hold, cap)
                ss = stats(b)
                if not ss:
                    continue
                print(f"  {pd['pair']:<8}{ss['n']:>6}"
                      f"{ns / max(1e-9, months):>9.0f}{ss['ratio']:>7.2f}"
                      f"{ss['win']:>7.1f}{ss['net']:>8.2f}")
        print(f"\n  set-ups per month by kind, all coins:")
        for kind in KINDS:
            tot = sum(len(signals(pd, kind)) for pd in pds)
            print(f"    {kind:<9}{tot / max(1e-9, months):>8.0f}")


if __name__ == "__main__":
    main()
