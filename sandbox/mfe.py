"""How far the price runs above the contest entry. This is the number that pays.

The spike high is behind the entry and cannot be traded. What a trade can earn is
the run above the entry after the push. For every set-up we measure:

  run (MFE)   the highest price above the entry, as a percent of the entry,
              seen from the push until the trade is closed by the cap or the
              clock. Nothing after the close counts.
  plain exit  cap $5.00, clock 240 minutes, no trail, no goal - the hold the
              grid liked.
  stall exit  the same, plus: leave when price falls back 0.15% below the
              highest CLOSE of the move so far.

Each set-up is measured on its own. No queue, no cooldown, no shared balance:
the question here is what a set-up pays, not how a book sequences them. That is
stated in the report.

Prints only. owner's accounting: the contest starts at the push, no push means
no trade and no loss.

Usage:
    python sandbox/mfe.py
    python sandbox/mfe.py --tape bcs-oct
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
CAP = 5.00
CLOCK = 240
STAKE = 1000.0
STALL = 0.0015
COST_ALL = 2 * SLIP + COST          # round trip + slip, both legs = 0.11%
BAR = 3 * COST_ALL                  # the bar: 3x = 0.33%

SPIKES = [0.002, 0.003, 0.005, 0.010, 0.015, 0.020, 0.030]
FAMS = ["s0", "b", "c"]
PUSH = 0.25


def measure(series, stamps, closes, cts, ctx, family, push_usd, stake):
    got = grid.entry_for(series, stamps, ctx, family, push_usd, stake, CLOCK)
    if got is None:
        return None
    px, idx = got
    entry = px * (1 + SLIP)
    cap_px = entry * (1 - (CAP / stake + COST))
    end_ts = series[idx][0] + CLOCK * 60
    ci = bisect.bisect_left(cts, series[idx][0] + 60)
    hi_close = None
    mfe = 0.0
    plain = stall = None
    for k in range(idx + 1, len(series)):
        pts, pxx = series[k]
        while ci < len(closes) and closes[ci][0] + 60 <= pts:
            hi_close = closes[ci][1] if hi_close is None else max(hi_close, closes[ci][1])
            ci += 1
        up = pxx / entry - 1
        if up > mfe:
            mfe = up
        if plain is None:
            if pxx <= cap_px:
                plain = (pxx, "cap")
            elif pts >= end_ts:
                plain = (pxx, "clock")
        if stall is None:
            if pxx <= cap_px:
                stall = (pxx, "cap")
            elif hi_close is not None and pxx <= hi_close * (1 - STALL):
                stall = (pxx, "stall")
            elif pts >= end_ts:
                stall = (pxx, "clock")
        if plain is not None:
            break
    if plain is None:
        return None
    n_plain = (plain[0] * (1 - SLIP) / entry - 1) * stake - stake * COST
    n_stall = ((stall[0] if stall else plain[0]) * (1 - SLIP) / entry - 1) \
        * stake - stake * COST
    return dict(mfe=mfe, net_plain=n_plain, net_stall=n_stall,
                stall_kind=(stall[1] if stall else "none"))


def run_tape(tp):
    t0, t1 = ps.unix(tp["t0"]), ps.unix(tp["t1"])
    days = (t1 - t0) / 86400
    out = []
    for pair in tp["pairs"]:
        series = __import__("prints").load(pair, t0, t1)
        if not series:
            continue
        bars = ps.bars_from(series)
        stamps = [x[0] for x in series]
        closes = [(b[0], b[4]) for b in bars]
        cts = [c[0] for c in closes]
        ctxs = {sp: grid.contexts(series, bars, sp) for sp in SPIKES}
        for fam in FAMS:
            for sp in SPIKES:
                res = []
                for ctx in ctxs[sp]:
                    r = measure(series, stamps, closes, cts, ctx, fam, PUSH,
                                STAKE)
                    if r:
                        res.append(r)
                if not res:
                    continue
                mfes = sorted(r["mfe"] for r in res)
                n = len(mfes)
                clear = [r for r in res if r["mfe"] >= BAR]
                out.append(dict(
                    pair=pair, family=fam, spike=sp,
                    setups=len(ctxs[sp]), trades=n,
                    per_month=round(len(ctxs[sp]) / max(1e-9, days) * 30, 1),
                    med_mfe=round(100 * statistics.median(mfes), 3),
                    p75_mfe=round(100 * mfes[int(0.75 * (n - 1))], 3),
                    share_clear=round(100 * len(clear) / n, 1),
                    net_plain=round(sum(r["net_plain"] for r in res) / n, 2),
                    net_stall=round(sum(r["net_stall"] for r in res) / n, 2),
                    net_clear_stall=(round(sum(r["net_stall"] for r in clear)
                                           / len(clear), 2) if clear else None),
                    win_plain=round(100 * sum(1 for r in res
                                              if r["net_plain"] > 0) / n, 1),
                    win_stall=round(100 * sum(1 for r in res
                                              if r["net_stall"] > 0) / n, 1),
                    days=round(days, 1)))
    return out


def show(rows, label):
    print(f"\n=== {label} ===")
    print(f"bar to clear: {100 * BAR:.2f}% run above entry "
          f"(3 x {100 * COST_ALL:.2f}% cost)")
    print(f"{'fam':<4}{'spike':>7}{'setups':>7}{'/mth':>7}{'trd':>6}{'run med':>9}"
          f"{'p75':>7}{'clear%':>8}{'net plain':>10}{'net stall':>10}"
          f"{'win p':>7}{'win s':>7}")
    for r in rows:
        print(f"{r['family']:<4}{100 * r['spike']:>6.1f}%{r['setups']:>7}"
              f"{r['per_month']:>7.0f}{r['trades']:>6}"
              f"{r['med_mfe']:>8.3f}%{r['p75_mfe']:>6.3f}%"
              f"{r['share_clear']:>8.1f}{r['net_plain']:>10.2f}"
              f"{r['net_stall']:>10.2f}{r['win_plain']:>7.1f}"
              f"{r['win_stall']:>7.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="all")
    a = ap.parse_args()
    tapes = ps.TAPES if a.tape == "all" else [t for t in ps.TAPES
                                              if t["key"] == a.tape]
    allrows = {}
    for tp in tapes:
        rows = run_tape(tp)
        if not rows:
            print(f"{tp['label']}: no prints")
            continue
        show(rows, tp["label"])
        allrows[tp["key"]] = rows
    (OUT / "mfe_results.json").write_text(json.dumps(allrows, indent=1))
    print("\nwrote sandbox/mfe_results.json")


if __name__ == "__main__":
    main()
