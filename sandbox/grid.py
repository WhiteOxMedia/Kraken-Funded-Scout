"""Full grid on real prints. Four set-ups, every knob crossed with every other.

Judged only on prints, with owner's accounting: the contest starts at the
push, no push means no trade and no loss.

Set-ups (all need a spike bar first, then a pullback to that bar's midpoint
within two bars):

  s0  the rule we have: entry at the pullback bar's close, then the push fires
      when price is the push figure above that entry. The entry is ABOVE the
      move, which is the suspect.
  a   pullback-low push: the pullback low is the reference. The push fires on a
      small rise off that low, so the entry sits near the low, not above it.
  b   limit at the pullback low: a buy order sits at the low. The push fires
      only after a print fills it, then on a small rise off the fill.
  c   first green bar after the pullback: the push fires at that bar's close.
  d   the same as s0 but with a smaller spike (0.2% / 0.3%), also in the grid.

Grid: spike x family x push x stake x cap x goal x trail x clock x wide trail.
Flat stake (not compounding), so a trade list does not depend on the try and the
tries can be scored from one walk.

Usage:
    python sandbox/grid.py --tape sol-aug --quick
    python sandbox/grid.py --tape sol-aug
    python sandbox/grid.py --tape bcs-oct --top 200
"""
from __future__ import annotations

import argparse
import bisect
import itertools
import json
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

import chal
import printsim as ps
import pushsim

OUT = Path(__file__).resolve().parent
COST = pushsim.COST
SLIP = chal.SLIP

SPIKES = [0.002, 0.003, 0.005, 0.010]
FAMILIES = ["s0", "a", "b", "c"]
PUSHES = [0.10, 0.25, 0.50]
STAKES = [1000.0, 500.0]
CAPS = [1.50, 3.00, 5.00]
GOALS = [2.00, 4.50, 999.0]
TRAILS = [0.0015, 0.003, 0.005]
CLOCKS = [30, 120, 240]
WIDES = [0.005, None]


def contexts(series, bars, spike):
    """Signals from minute bars, with each family's reference price."""
    out = []
    n = len(bars)
    for i in range(n - 2):
        ts, o, h, l, c = bars[i]
        if o <= 0 or (c - o) / o < spike:
            continue
        mid = (h + l) / 2
        j = None
        for k in (i + 1, i + 2):
            if k >= n:
                break
            if bars[k][3] <= mid:
                j = k
                break
        if j is None:
            continue
        base = dict(spike_high=h, spike_ts=ts)
        out.append((j, base))
    res = []
    for j, base in out:
        gts = gclose = None
        k = j + 1
        while k < len(bars) and k <= j + 4:
            if bars[k][4] > bars[k][1]:
                gts, gclose = bars[k][0], bars[k][4]
                break
            k += 1
        res.append(dict(base, kind="ref", j=j, ts=bars[j][0],
                        close=bars[j][4], low=bars[j][3], high=bars[j][2],
                        gts=gts, gclose=gclose))
    return res


def entry_for(series, stamps, ctx, family, push_usd, stake, clock):
    """Where the push fires and at what price. Returns (px, index) or None."""
    i0 = bisect.bisect_left(stamps, ctx["ts"])
    push_frac = push_usd / stake + pushsim.PUSH_BUFFER
    limit_ts = ctx["ts"] + clock * 60
    if family == "s0":
        target = ctx["close"] * (1 + push_frac)
        j = i0
        while j < len(series) and series[j][0] <= limit_ts:
            if series[j][1] >= target:
                return series[j][1], j
            j += 1
        return None
    if family == "a":
        target = ctx["low"] * (1 + push_frac)
        j = i0
        while j < len(series) and series[j][0] <= limit_ts:
            if series[j][1] >= target:
                return series[j][1], j
            j += 1
        return None
    if family == "b":
        j = i0
        filled = None
        while j < len(series) and series[j][0] <= limit_ts:
            if series[j][1] <= ctx["low"]:
                filled = j
                break
            j += 1
        if filled is None:
            return None
        target = ctx["low"] * (1 + push_frac)
        k = filled + 1
        while k < len(series) and series[k][0] <= limit_ts:
            if series[k][1] >= target:
                return series[k][1], k
            k += 1
        return None
    if family == "c":
        if ctx.get("gts") is None:
            return None
        k = bisect.bisect_left(stamps, ctx["gts"])
        if k >= len(series):
            return None
        return ctx["gclose"], k
    return None


def walk(series, start_i, entry, cfg, stake):
    """Exit walk from the push print. Returns (net, armed, exit_ts, cause)."""
    cap_px = entry * (1 - (cfg["cap"] / stake + COST))
    goal_px = entry * (1 + (cfg["goal"] / stake + COST))
    stop, high, armed = cap_px, entry, False
    push_ts = series[start_i][0]
    end_ts = push_ts + cfg["clock"] * 60
    for k in range(start_i + 1, len(series)):
        pts, pxx = series[k]
        if pxx <= stop:
            return pxx, armed, pts, "stop"
        if pts >= end_ts:
            return pxx, armed, pts, "clock"
        if pxx > high:
            high = pxx
            if not armed and high >= goal_px:
                armed = True
            if armed:
                stop = max(stop, high * (1 - cfg["trail"]), entry)
            elif cfg["wide"]:
                stop = max(stop, high * (1 - cfg["wide"]))
    return None


def evaluate(tape, family, spike, push_usd, stake, cfg):
    """One combination: trades on the whole tape, scored per try."""
    series = tape["series"]
    stamps = tape["stamps"]
    ctxs = tape["ctx"][spike]
    trades = []
    no_push = 0
    for ctx in ctxs:
        got = entry_for(series, stamps, ctx, family, push_usd, stake,
                        cfg["clock"])
        if got is None:
            no_push += 1
            continue
        px, idx = got
        entry = px * (1 + SLIP)
        out = walk(series, idx, entry, cfg, stake)
        if out is None:
            continue
        px_out, armed, exit_ts, cause = out
        net = (px_out * (1 - SLIP) / entry - 1) * stake - stake * COST
        trades.append(dict(push_ts=series[idx][0], exit_ts=exit_ts,
                           net=round(net, 4), armed=armed,
                           dist=entry / ctx["spike_high"] - 1))
    # score per try
    passes = fails = unfin = 0
    days = []
    tot = 0.0
    wins = lose = 0
    worst = 0.0
    dd = 0.0
    run = longest = 0
    for try0 in tape["tries"]:
        s, e = try0["s"], try0["e"]
        bal = chal.BOOK
        peak = bal
        local = 0.0
        n_in = 0
        verdict = "UNFIN"
        exit_ts = None
        for t in trades:
            if t["push_ts"] < s or t["push_ts"] >= e:
                continue
            bal += t["net"]
            local += t["net"]
            n_in += 1
            peak = max(peak, bal)
            dd = max(dd, peak - bal)
            tot += t["net"]
            if t["net"] > 0:
                wins += 1
                run = 0
            else:
                lose += 1
                run += 1
                longest = max(longest, run)
            if t["net"] < worst:
                worst = t["net"]
            if bal >= chal.TARGET:
                verdict, exit_ts = "PASS", t["exit_ts"]
                break
            if bal <= chal.FLOOR:
                verdict, exit_ts = "FAIL", t["exit_ts"]
                break
        if verdict == "PASS":
            passes += 1
            days.append((exit_ts - s) / 86400)
        elif verdict == "FAIL":
            fails += 1
        else:
            unfin += 1
    n = wins + lose
    return dict(pass_n=passes, fail_n=fails, unfin_n=unfin, trades=n,
                wins=wins, net=round(tot, 2),
                per_trade=round(tot / n, 2) if n else 0.0,
                win_rate=round(100 * wins / n, 1) if n else 0.0,
                worst=round(worst, 2), dd=round(dd, 2), loss_run=longest,
                no_push=no_push, setups=len(ctxs),
                med_days=round(statistics.median(days), 2) if days else None,
                med_dist=(round(100 * statistics.median(
                    [t["dist"] for t in trades]), 3) if trades else None))


def load(tp):
    t0, t1 = ps.unix(tp["t0"]), ps.unix(tp["t1"])
    out = []
    for p in tp["pairs"]:
        series = pstore_load(p, t0, t1)
        if not series:
            continue
        bars = ps.bars_from(series)
        stamps = [x[0] for x in series]
        ctx = {sp: contexts(series, bars, sp) for sp in SPIKES}
        out.append(dict(pair=p, series=series, stamps=stamps, ctx=ctx))
    tries = chal.tries_1m(t0, t1)
    # one merged tape: prints are compared per pair, so run each pair alone and
    # add the counts. A merged walk would mix two coins' clocks.
    return dict(tp=tp, t0=t0, t1=t1, pairs=out, tries=tries)


def pstore_load(pair, t0, t1):
    import prints as ps_
    return ps_.load(pair, t0, t1)


def run_pair(tape, pair_tape, family, spike, push_usd, stake, cfg):
    sub = dict(series=pair_tape["series"], stamps=pair_tape["stamps"],
               ctx=pair_tape["ctx"], tries=tape["tries"])
    return evaluate(sub, family, spike, push_usd, stake, cfg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tape", default="sol-aug")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--top", type=int, default=200)
    ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    tp = [t for t in ps.TAPES if t["key"] == a.tape][0]
    tape = load(tp)
    if not tape["pairs"]:
        raise SystemExit("no prints for " + a.tape)
    grid = list(itertools.product(FAMILIES, SPIKES, PUSHES, STAKES, CAPS,
                                  GOALS, TRAILS, CLOCKS, WIDES))
    if a.quick:
        grid = grid[:200]
    print(f"grid: {len(grid):,} combinations on {tp['label']} "
          f"({len(tape['pairs'])} coin(s), {len(tape['tries'])} tries)")
    rows = []
    for n, (fam, sp, push, stake, cap, goal, trail, clock, wide) in enumerate(grid, 1):
        cfg = dict(cap=cap, goal=goal, trail=trail, clock=clock, wide=wide)
        tot = dict(pass_n=0, fail_n=0, unfin_n=0, trades=0, net=0.0, wins=0,
                   worst=0.0, dd=0.0, loss_run=0, no_push=0, setups=0,
                   days=[], dists=[])
        for pt in tape["pairs"]:
            r = run_pair(tape, pt, fam, sp, push, stake, cfg)
            for k in ("pass_n", "fail_n", "unfin_n", "trades", "no_push",
                      "setups", "wins"):
                tot[k] += r[k]
            tot["net"] += r["net"]
            tot["worst"] = min(tot["worst"], r["worst"])
            tot["dd"] = max(tot["dd"], r["dd"])
            tot["loss_run"] = max(tot["loss_run"], r["loss_run"])
            if r["med_days"] is not None:
                tot["days"].append(r["med_days"])
            if r["med_dist"] is not None:
                tot["dists"].append(r["med_dist"])
        n_tr = tot["trades"]
        row = dict(family=fam, spike=sp, push=push, stake=stake, cap=cap,
                   goal=goal, trail=trail, clock=clock,
                   wide=("off" if wide is None else wide),
                   pass_n=tot["pass_n"], fail_n=tot["fail_n"],
                   unfin_n=tot["unfin_n"], trades=n_tr,
                   net=round(tot["net"], 2),
                   per_trade=round(tot["net"] / n_tr, 2) if n_tr else 0.0,
                   win_rate=(round(100 * tot["wins"] / n_tr, 1) if n_tr else 0.0),
                   worst=round(tot["worst"], 2), dd=round(tot["dd"], 2),
                   loss_run=tot["loss_run"], no_push=tot["no_push"],
                   setups=tot["setups"],
                   dist=round(statistics.mean(tot["dists"]), 3) if tot["dists"] else None,
                   tries=len(tape["tries"]))
        if a.max and n > a.max:
            break
        rows.append(row)
        if n % 2000 == 0:
            print(f"  {n:,} done", flush=True)
    rows.sort(key=lambda r: (-r["pass_n"], -r["per_trade"]))
    print(f"\n=== top 20 by PASS COUNT on {tp['label']} ===")
    show(rows[:20])
    print(f"\n=== top 20 by NET PER TRADE on {tp['label']} ===")
    show(sorted(rows, key=lambda r: -r["per_trade"])[:20])
    (OUT / f"grid_{a.tape}.json").write_text(json.dumps(rows, indent=1))
    print(f"\nwrote sandbox/grid_{a.tape}.json  ({len(rows):,} combinations)")


def show(rows):
    head = (f"{'fam':<4}{'spike':>6}{'push':>6}{'stake':>6}{'cap':>6}"
            f"{'goal':>6}{'trail':>7}{'clk':>4}{'wide':>6}{'PASS':>5}"
            f"{'trd':>6}{'net':>9}{'net/trd':>8}{'win%':>6}{'worst':>7}"
            f"{'dist':>7}")
    print(head)
    for r in rows:
        print(f"{r['family']:<4}{100*r['spike']:>5.1f}%{r['push']:>6.2f}"
              f"{r['stake']:>6.0f}{r['cap']:>6.2f}{r['goal']:>6.0f}"
              f"{100*r['trail']:>6.2f}%{r['clock']:>4}"
              f"{(r['wide'] if r['wide'] == 'off' else f'{100 * float(r['wide']):.1f}%'):>6}"
              f"{r['pass_n']:>5}{r['trades']:>6}{r['net']:>9.2f}"
              f"{r['per_trade']:>8.2f}{r['win_rate']:>6.1f}{r['worst']:>7.2f}"
              f"{(r['dist'] if r['dist'] is not None else 0):>7.3f}")


if __name__ == "__main__":
    main()
