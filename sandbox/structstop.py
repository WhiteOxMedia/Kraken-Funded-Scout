"""The structural stop: the set-up is dead if price breaks the low it was built on.

Entry: the limit at the pullback low, then the push (the reference rise) confirms.
Stop: one tick and one print step under that low - not a multiple of the noise.

Also tested here: how many set-ups are stopped before the price ever moves 0.3%
in our favour, how many pushes make a new low within one minute, the limit at
25%, 50% and 75% of the way down the spike, and one re-entry after a stop.

Prints only. owner's accounting: the contest starts at the push. The ratio is
printed on every row: median run / median loss.

Usage:
    python sandbox/structstop.py --tape sol-aug
    python sandbox/structstop.py
"""
from __future__ import annotations

import argparse
import bisect
import json
from collections import Counter
from pathlib import Path

import chal
import grid
import printsim as ps
import pushsim
import ratio as rt

OUT = Path(__file__).resolve().parent
COST = pushsim.COST
SLIP = chal.SLIP
STAKE = 1000.0
PUSH = 0.25
CLOCK = 240
SPIKES = (0.002, 0.005)
COOL = 7200


def tick_of(series, need=20):
    """The coin's real tick: the smallest price step that appears often."""
    c = Counter()
    for i in range(1, len(series)):
        d = round(abs(series[i][1] - series[i - 1][1]), 10)
        if d > 0:
            c[d] += 1
    ok = [d for d, n in c.items() if n >= need]
    return min(ok) if ok else (min(c) if c else 0.0)


def step_of(series):
    """Median step between prints less than one second apart, in price units."""
    s = [abs(series[i][1] - series[i - 1][1]) for i in range(1, len(series))
         if series[i][0] - series[i - 1][0] <= 1.0]
    s.sort()
    return s[len(s) // 2] if s else 0.0


def fill(series, stamps, lim, t_from, t_to):
    i = bisect.bisect_left(stamps, t_from)
    while i < len(series) and series[i][0] <= t_to:
        if series[i][1] <= lim:
            return i
        i += 1
    return None


def push_after(series, stamps, i0, lim, t_to):
    tgt = lim * (1 + PUSH / STAKE + pushsim.PUSH_BUFFER)
    i = i0 + 1
    while i < len(series) and series[i][0] <= t_to:
        if series[i][1] >= tgt:
            return i
        i += 1
    return None


def run_of(series, idx, entry, stop_px, end_ts):
    mfe = 0.0
    for k in range(idx + 1, len(series)):
        pts, pxx = series[k]
        up = pxx / entry - 1
        if up > mfe:
            mfe = up
        if pxx <= stop_px or pts >= end_ts:
            break
    return mfe


def walk(series, idx, entry, stop_px, tgt_px, end_ts):
    for k in range(idx + 1, len(series)):
        pts, pxx = series[k]
        if pxx <= stop_px:
            return stop_px, "stop", pts
        if tgt_px and pxx >= tgt_px:
            return tgt_px, "target", pts
        if pts >= end_ts:
            return pxx, "clock", pts
    return series[-1][1], "end", series[-1][0]


def one_setup(pd, ctx, spike, depth, mode, tgt_frac, stake, re_mode):
    """mode: 'struct' or a noise multiple. re_mode: 'none', 'raw' (no
    cooldown) or 'owner' (re-arm at once after a win, wait two hours after a
    loss). Returns a list of trades."""
    series, stamps = pd["series"], pd["stamps"]
    top, bot = ctx["spike_high"], ctx["low"]
    lim = top - depth * (top - bot)
    if mode == "struct":
        stop_px = lim - (pd["tick"] + pd["step"])
    else:
        stop_px = lim * (1 - mode * pd["adv"])
    t_end = ctx["ts"] + CLOCK * 60
    out = []
    t_from = ctx["ts"]
    tries = 2 if re_mode != "none" else 1
    for _ in range(tries):
        i = fill(series, stamps, lim, t_from, t_end)
        if i is None:
            break
        j = push_after(series, stamps, i, lim, t_end)
        if j is None:
            break
        entry = series[j][1] * (1 + SLIP)
        end_ts = series[j][0] + CLOCK * 60
        tgt = entry * (1 + tgt_frac) if tgt_frac else None
        ex, kind, pts = walk(series, j, entry, stop_px, tgt, end_ts)
        net = (ex * (1 - SLIP) / entry - 1) * stake - stake * COST
        mfe = run_of(series, j, entry, stop_px, end_ts)
        out.append(dict(ts=series[j][0], net=net, run=mfe, kind=kind,
                        stopped=kind == "stop", re=len(out) > 0,
                        new_low_1m=new_low(series, j, lim),
                        exit_ts=pts, fill_i=i))
        if re_mode == "none":
            break
        if re_mode == "raw":
            t_from = pts                 # no cooldown at all
        elif kind == "stop":
            t_from = pts + COOL          # owner: wait two hours after a loss
        else:
            t_from = pts                 # owner: re-arm at once after a win
    return out


def new_low(series, j, lim):
    t0 = series[j][0]
    for k in range(j + 1, len(series)):
        if series[k][0] > t0 + 60:
            return False
        if series[k][1] < lim:
            return True
    return False


def book(td, t0, t1, stake):
    return rt.passes(td, stake, t0, t1)


def row(td, t0, t1, stake=STAKE):
    r = rt.stats(td, stake, t0, t1)
    if not r:
        return None
    r["early"] = (100.0 * sum(1 for t in td if t["stopped"] and t["run"] < 0.003)
                  / max(1, sum(1 for t in td if t["stopped"])))
    r["newlow"] = 100.0 * sum(1 for t in td if t["new_low_1m"]) / len(td)
    r["re_n"] = sum(1 for t in td if t["re"])
    r["re_net"] = (sum(t["net"] for t in td if t["re"]) / r["re_n"]
                   if r["re_n"] else 0.0)
    return r


def show(td, t0, t1, label):
    r = row(td, t0, t1)
    if not r:
        print(f"  {label:<22} no trades")
        return
    print(f"  {label:<22}{r['n']:>5}{r['run']:>8.3f}%{r['loss']:>8.2f}"
          f"{r['ratio']:>7.2f}{r['win']:>7.1f}{r['stop_share']:>7.0f}"
          f"{r['net']:>8.2f}{r['ok']:>4}/{r['tries']:<3}"
          f"{r['early']:>7.0f}{r['newlow']:>8.0f}")


HDR = (f"{'':<22}{'trd':>5}{'run':>9}{'loss $':>8}{'RATIO':>7}{'win%':>7}"
       f"{'stop%':>7}{'net':>8}{'PASS':>8}{'early%':>7}{'low1m%':>8}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="all")
    a = ap.parse_args()
    tapes = ps.TAPES if a.tape == "all" else [t for t in ps.TAPES
                                              if t["key"] == a.tape]
    store = {}
    for tp in tapes:
        pds = rt.load(tp)
        if not pds:
            continue
        t0, t1 = pds[0]["t0"], pds[0]["t1"]
        for pd in pds:
            pd["tick"] = tick_of(pd["series"])
            pd["step"] = step_of(pd["series"])
        print(f"\n{'=' * 92}\n{tp['label']}  ({len(pds)} coins, "
              f"{(t1 - t0) / 86400:.1f} days)")
        print(f"{'coin':<8}{'tick':>12}{'print step':>13}"
              f"{'struct stop %':>15}{'2x noise':>11}")
        for pd in pds:
            print(f"{pd['pair']:<8}{pd['tick']:>12.4f}{pd['step']:>13.4f}"
                  f"{100 * (pd['tick'] + pd['step']) / pd['series'][0][1]:>14.4f}%"
                  f"{100 * 2 * pd['adv']:>10.3f}%")

        for sp in SPIKES:
            tg = 0.5 * rt.CAL[sp]
            print(f"\n-- spike {100 * sp:.1f}%, depth 100% (the pullback low), "
                  f"target 50% of the run --")
            print(HDR)
            agg = {}
            for mode, lbl in (("struct", "structural (tick+step)"),
                              (1.5, "stop 1.5x noise"), (2.0, "stop 2x noise"),
                              (3.0, "stop 3x noise")):
                td = []
                for pd in pds:
                    for ctx in pd["ctxs"][sp]:
                        td += one_setup(pd, ctx, sp, 1.0, mode, tg, STAKE, "none")
                td.sort(key=lambda t: t["ts"])
                agg[str(mode)] = td
                show(td, t0, t1, lbl)
            store.setdefault(tp["key"], {})[f"{sp}_struct"] = [
                dict(kind=k, **{kk: vv for kk, vv in row(v, t0, t1).items()
                                if kk != "early" and kk != "newlow"})
                for k, v in agg.items() if row(v, t0, t1)]

            print(f"\n-- depth of the limit, spike {100 * sp:.1f}%, "
                  f"structural stop under the limit --")
            print(f"{'':<22}{'filled':>8}{'/setups':>10}{'trd':>6}{'loss $':>8}"
                  f"{'RATIO':>7}{'win%':>7}{'stop%':>7}{'net':>8}")
            ns = sum(len(pd["ctxs"][sp]) for pd in pds)
            for depth in (0.25, 0.5, 0.75, 1.0):
                td = []
                for pd in pds:
                    for ctx in pd["ctxs"][sp]:
                        td += one_setup(pd, ctx, sp, depth, "struct", tg,
                                        STAKE, "none")
                td.sort(key=lambda t: t["ts"])
                r = row(td, t0, t1)
                if not r:
                    print(f"  {100 * depth:>5.0f}% down{'':<11} no trades")
                    continue
                print(f"  {100 * depth:>5.0f}% down{'':<11}{r['n']:>8}"
                      f"{100 * r['n'] / max(1, ns):>9.0f}%{r['n']:>6}"
                      f"{r['loss']:>8.2f}{r['ratio']:>7.2f}{r['win']:>7.1f}"
                      f"{r['stop_share']:>7.0f}{r['net']:>8.2f}")

            print(f"\n-- one re-entry after a stop, spike {100 * sp:.1f}% --")
            print(HDR)
            for depth in (0.5, 1.0):
                for lbl, re in (("first trade only", "none"),
                                ("re-entry, no cooldown", "raw"),
                                ("re-entry, owner's rule", "owner")):
                    td = []
                    for pd in pds:
                        for ctx in pd["ctxs"][sp]:
                            got = one_setup(pd, ctx, sp, depth, "struct", tg,
                                            STAKE, re)
                            if re != "none":
                                td += got
                            else:
                                td += got[:1]
                    td.sort(key=lambda t: t["ts"])
                    r = row(td, t0, t1)
                    if not r:
                        continue
                    tag = f"{100 * depth:.0f}% {lbl}"
                    print(f"  {tag:<22}{r['n']:>5}{r['run']:>8.3f}%"
                          f"{r['loss']:>8.2f}{r['ratio']:>7.2f}{r['win']:>7.1f}"
                          f"{r['stop_share']:>7.0f}{r['net']:>8.2f}"
                          f"{r['ok']:>4}/{r['tries']:<3}"
                          f"{r['early']:>7.0f}{r['newlow']:>8.0f}"
                          f"   re {r['re_n']} @ {r['re_net']:+.2f}")
    (OUT / "struct_results.json").write_text(json.dumps(store, indent=1))
    print("\nwrote sandbox/struct_results.json")


if __name__ == "__main__":
    main()
