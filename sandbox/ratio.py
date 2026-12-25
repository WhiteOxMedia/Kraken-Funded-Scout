"""The ratio: median run above the entry divided by median loss per losing trade.

Every row this file prints carries the ratio next to win rate, net per trade and
challenge passes. A row without it is not a result.

Definitions, prints only, owner's push accounting:

  entry      the push price, plus slip. No push, no trade, no loss.
  run        highest price above the entry before the trade closes, percent.
  loss       median realised loss per losing trade, in dollars on the stake.
  ratio      median run in dollars / median loss in dollars.
  target     entry * (1 + share * typical_run), where typical_run is the median
             run measured on the CALIBRATION tape (SOL Aug) and then applied to
             every other tape. So the target is not fitted to the tape it is
             tested on.
  stop       entry * (1 - k * noise), where noise is that coin's own median
             adverse excursion in the hour after a push.
  stall      control exit: leave when price falls 0.15% below the highest close.
  passes     a try is one 24-hour window, flat stake, one trade at a time, book
             $1,000, pass at $1,120, fail at $970.

Usage:
    python sandbox/ratio.py --tape sol-aug
    python sandbox/ratio.py
"""
from __future__ import annotations

import argparse
import bisect
import json
import statistics
from pathlib import Path

import chal
import grid
import printsim as ps
import pushsim

OUT = Path(__file__).resolve().parent
COST = pushsim.COST
SLIP = chal.SLIP
RT = COST + 2 * SLIP              # the Funded round trip is 0.08%; this adds slip
CLOCK = 240
STAKE0 = 1000.0
STALL = 0.0015
BOOK, TARGET, FLOOR = chal.BOOK, chal.TARGET, chal.FLOOR
PUSH = 0.25

# median run above the entry, measured on SOL prints 13-31 Aug (mfe.py)
CAL = {0.002: 0.00665, 0.003: 0.00728, 0.005: 0.01097}


def noise_of(series, stamps, idxs):
    """This coin's own noise, in percent of price.

    spread  median absolute step between prints less than one second apart.
            The print tape has no quotes, so this stands in for the spread.
    adverse median fall below the entry in the hour after a push.
    """
    steps = []
    for i in range(1, len(series)):
        if series[i][0] - series[i - 1][0] <= 1.0:
            steps.append(abs(series[i][1] / series[i - 1][1] - 1))
    adv = []
    for i in idxs:
        entry = series[i][1]
        hi = bisect.bisect_left(stamps, series[i][0] + 3600)
        lo = i + 1
        if hi > lo:
            adv.append(1 - min(x[1] for x in series[lo:hi]) / entry)
    return (statistics.median(steps) if steps else 0.0,
            statistics.median(adv) if adv else 0.0)


def simulate(series, closes, cts, idx, entry, stop_px, tgt_px, end_ts, stall):
    ci = bisect.bisect_left(cts, series[idx][0] + 60)
    hi_close = None
    for k in range(idx + 1, len(series)):
        pts, pxx = series[k]
        while ci < len(closes) and closes[ci][0] + 60 <= pts:
            hi_close = closes[ci][1] if hi_close is None else max(hi_close, closes[ci][1])
            ci += 1
        if pxx <= stop_px:                       # pessimistic: stop first
            return stop_px, "stop"
        if tgt_px and pxx >= tgt_px:
            return tgt_px, "target"
        if stall and hi_close is not None and pxx <= hi_close * (1 - STALL):
            return pxx, "stall"
        if pts >= end_ts:
            return pxx, "clock"
    return series[-1][1], "end"


def run_of(series, idx, entry, stop_px, end_ts):
    """The run the market offers: highest price above the entry before the
    stop or the clock. The target is NOT applied, so a target cannot cap it."""
    mfe = 0.0
    for k in range(idx + 1, len(series)):
        pts, pxx = series[k]
        up = pxx / entry - 1
        if up > mfe:
            mfe = up
        if pxx <= stop_px or pts >= end_ts:
            break
    return mfe


def trades(pd, family, spike, stop_frac, tgt_frac, stall, stake):
    """The entry is always chosen at the $1,000 baseline, so the stake test
    changes order size only and never changes which set-ups exist."""
    out = []
    for ctx in pd["ctxs"][spike]:
        got = grid.entry_for(pd["series"], pd["stamps"], ctx, family, PUSH,
                             STAKE0, CLOCK)
        if got is None:
            continue
        px, idx = got
        entry = px * (1 + SLIP)
        stop_px = entry * (1 - stop_frac)
        end_ts = pd["series"][idx][0] + CLOCK * 60
        mfe = run_of(pd["series"], idx, entry, stop_px, end_ts)
        tgt = entry * (1 + tgt_frac) if tgt_frac else None
        ex, kind = simulate(pd["series"], pd["closes"], pd["cts"], idx,
                            entry, stop_px, tgt, end_ts, stall)
        net = (ex * (1 - SLIP) / entry - 1) * stake - stake * COST
        out.append(dict(ts=pd["series"][idx][0], net=net, run=mfe, kind=kind,
                        stopped=kind == "stop"))
    out.sort(key=lambda t: t["ts"])
    return out


def passes(td, stake, t0, t1):
    """A try is one 24-hour window, one trade at a time, flat stake."""
    ok = fail = 0
    s = t0
    while s + 86400 <= t1:
        e = s + 86400
        bal, busy, done = BOOK, 0.0, False
        for t in td:
            if t["ts"] < s or t["ts"] >= e or t["ts"] < busy:
                continue
            bal += t["net"] * (stake / STAKE0)
            if bal >= TARGET:
                ok += 1
                done = True
                break
            if bal <= FLOOR:
                fail += 1
                done = True
                break
        s = e
    return ok, fail, int((t1 - t0) // 86400)


def stats(td, stake, t0, t1):
    if not td:
        return None
    runs = [t["run"] for t in td]
    losses = [-t["net"] for t in td if t["net"] < 0]
    med_run = statistics.median(runs)
    med_loss = statistics.median(losses) if losses else 0.0
    ok, bad, tries = passes(td, stake, t0, t1)
    net = sum(t["net"] for t in td) / len(td)
    return dict(n=len(td), run=100 * med_run, loss=med_loss,
                ratio=(med_run * stake / med_loss) if med_loss else float("inf"),
                win=100 * sum(1 for t in td if t["net"] > 0) / len(td),
                net=net, ok=ok, tries=tries,
                stop_share=100 * sum(1 for t in td if t["stopped"]) / len(td))


def hdr(t):
    print(f"{'fam':<4}{'spike':>6}{'stop':>10}{'target':>9}{'trd':>5}{'run':>8}"
          f"{'loss $':>8}{'RATIO':>7}{'win%':>6}{'net':>8}{'stop%':>7}{'PASS':>8}")
    print(f"  -- {t}")


def line(r, label=""):
    if not r:
        return
    print(f"{label:<4}{r['spike'] * 100:>5.1f}%{r['stop']:>10}{r['tgt']:>9}"
          f"{r['n']:>5}{r['run']:>7.3f}%{r['loss']:>8.1f}{r['ratio']:>7.2f}"
          f"{r['win']:>6.1f}{r['net']:>8.2f}{r['stop_share']:>7.0f}"
          f"{r['ok']:>4}/{r['tries']:<4}")


def load(tp):
    t0, t1 = ps.unix(tp["t0"]), ps.unix(tp["t1"])
    out = []
    for pair in tp["pairs"]:
        s = __import__("prints").load(pair, t0, t1)
        if not s:
            continue
        bars = ps.bars_from(s)
        closes = [(b[0], b[4]) for b in bars]
        ctxs = {sp: grid.contexts(s, bars, sp) for sp in (0.002, 0.003, 0.005)}
        idxs = []
        for c in ctxs[0.002]:
            got = grid.entry_for(s, [x[0] for x in s], c, "b", PUSH, STAKE0, CLOCK)
            if got:
                idxs.append(got[1])
        spread, adv = noise_of(s, [x[0] for x in s], idxs)
        out.append(dict(pair=pair, series=s, stamps=[x[0] for x in s],
                        closes=closes, cts=[c[0] for c in closes], ctxs=ctxs,
                        spread=spread, adv=adv, t0=t0, t1=t1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="all")
    a = ap.parse_args()
    tapes = ps.TAPES if a.tape == "all" else [t for t in ps.TAPES
                                              if t["key"] == a.tape]
    store = {}
    for tp in tapes:
        pds = load(tp)
        if not pds:
            continue
        t0, t1 = pds[0]["t0"], pds[0]["t1"]
        print(f"\n{'=' * 78}\n{tp['label']}  ({len(pds)} coins, "
              f"{(t1 - t0) / 86400:.1f} days)")

        # 2. each coin's own noise
        print("\n-- coin noise (prints only; no quotes in this tape) --")
        print(f"{'coin':<8}{'spread proxy':>14}{'fall below entry/1h':>22}"
              f"{'1.5x':>8}{'2x':>8}{'3x':>8}")
        for pd in pds:
            print(f"{pd['pair']:<8}{100 * pd['spread']:>13.4f}%"
                  f"{100 * pd['adv']:>21.4f}%"
                  f"{100 * 1.5 * pd['adv']:>7.3f}%{100 * 2 * pd['adv']:>7.3f}%"
                  f"{100 * 3 * pd['adv']:>7.3f}%")

        rows = {}
        # 3 + 2. target share sweep at stop 2x noise, family b
        for sp in (0.002, 0.003, 0.005):
            for share in (0.3, 0.5, 0.7):
                agg = []
                for pd in pds:
                    td = trades(pd, "b", sp, 2 * pd["adv"], share * CAL[sp],
                                False, STAKE0)
                    agg += td
                r = stats(agg, STAKE0, t0, t1)
                if not r:
                    continue
                r.update(spike=sp, stop="2x noise",
                         tgt=f"{share * CAL[sp] * 100:.3f}%")
                rows[(sp, share)] = r
                (store.setdefault(tp["key"], [])).append(
                    dict(family="b", spike=sp, stop="2x noise", target=share,
                         **{k: v for k, v in r.items()
                            if k not in ("spike", "stop", "tgt")}))
        hdr("target = share of the calibration run, stop = 2x coin noise, $1000")
        for (sp, share), r in rows.items():
            line(r)
        # stall control at 0.5 spike
        agg = []
        for pd in pds:
            agg += trades(pd, "b", 0.005, 2 * pd["adv"], 0.0, True, STAKE0)
        r = stats(agg, STAKE0, t0, t1)
        print("  control:")
        if r:
            r.update(spike=0.005, stop="2x noise", tgt="stall")
            line(r)
        else:
            print("    no 0.5% set-ups on this tape")

        # 2. stop multiple sweep at the 50% target, 0.5% spike
        print("\n-- stop at 1.5x / 2x / 3x the coin's own noise (0.5% spike, "
              "target 50% of run) --")
        hdr("stop multiple")
        for k in (1.5, 2.0, 3.0):
            agg = []
            for pd in pds:
                agg += trades(pd, "b", 0.005, k * pd["adv"], 0.5 * CAL[0.005],
                              False, STAKE0)
            r = stats(agg, STAKE0, t0, t1)
            if r:
                r.update(spike=0.005, stop=f"{k}x", tgt="50%")
                line(r)

        # 4. stake sweep on the best config
        print("\n-- stake (0.5% spike, stop 2x noise, target 50%) --")
        hdr("stake")
        for stake in (250.0, 500.0, 1000.0):
            agg = []
            for pd in pds:
                agg += trades(pd, "b", 0.005, 2 * pd["adv"], 0.5 * CAL[0.005],
                              False, stake)
            r = stats(agg, stake, t0, t1)
            if r:
                r.update(spike=0.005, stop=f"${stake:.0f}", tgt="50%")
                line(r)

        # 5. owner's multiple
        print("\n-- minimum run, as a multiple of round trip plus slip "
              "(family b, 0.2% spike, stop 2x noise) --")
        hdr("mult")
        base = []
        for pd in pds:
            base += trades(pd, "b", 0.002, 2 * pd["adv"], 0.5 * CAL[0.002],
                           False, STAKE0)
        for m in (1, 2, 3, 4, 5, 6, 8):
            keep = [t for t in base if t["run"] >= m * RT]
            r = stats(keep, STAKE0, t0, t1)
            if r:
                r.update(spike=0.002, stop="2x", tgt=f"{m}x")
                line(r)
            else:
                print(f"   b  0.2%{m:>9}x  no set-up reaches this run")
    (OUT / "ratio_results.json").write_text(json.dumps(store, indent=1))
    print("\nwrote sandbox/ratio_results.json")


if __name__ == "__main__":
    main()
