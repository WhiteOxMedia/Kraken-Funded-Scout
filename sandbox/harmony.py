"""Round 5 (Harmony): recover Book B, price the slip cushion, shape of the push.

Book B recovered from kraken_scout/paper_books.py BOOKS["B"] and the
screen_september.py record (docs/SCOUT_2026-12-11.md section 9):
  one-minute bar thrust >= 2%, pullback to the bar midpoint in the next 2
  bars, enter at the next bar's open, target +4%, stop -0.5%, 120-minute
  clock, 120-minute wait after a loss, one position, all-in, $1,000 start,
  buy push at +$0.10 net (the $1,000 tier figure).

Everything here is prints only, from a given print DB. The front tape is
sandbox/prints.db (21 Sep - 30 Nov 2026). The back tape is
sandbox/prints_back.db (1 Jan - 21 Sep 2026, still collecting).

Usage:
    python harmony.py front        Book B + ladder + round-4 rule + shape on the front tape
    python harmony.py shape        break-even and delivered tables only
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import fees
import kinds
import prints as pstore
import round2 as r2
import round4 as r4

OUT = Path(__file__).resolve().parent
PAIRS = r4.PAIRS
T0, T1 = "2026-09-21", "2026-11-30"
END = 1780272000.0            # 2026-11-30 00:00 UTC (set by unix below)


def unix(s):
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


START = unix(T0)
END = unix(T1)
MID = (START + END) / 2.0
STAKE = 1000.0
FEE = fees.round_trip("funded")          # 0.0008, no slip cushion
FEE_SLIP = fees.round_trip("funded", slip=True)   # 0.0012, 0.02%/side cushion
PUSH_USD = 0.10                          # the $1,000 tier push figure
PUSH_LADDER = 0.25                       # round2/round4 push: $0.25 at $1,000
BOOK_B = dict(thrust=0.02, target=0.04, stop=0.005, clock=120,
              cooldown=120, push_usd=0.10)
D7H_EDGE = -0.11440761701762134          # round4 first-60% q1 edge for d7h


# --------------------------------------------------------------- print load
def load_arrays(pair, t0, t1, db=None):
    return r4.load_coin_arrays(pair, t0, t1, db=db)


def bars_from_prints(ts, px):
    """One-minute bars from prints: open/high/low/close per UTC minute."""
    if len(ts) == 0:
        z = np.empty(0)
        return z, z, z, z, z
    m = np.floor(ts / 60.0).astype(np.int64)
    starts = np.concatenate(([0], np.nonzero(np.diff(m))[0] + 1))
    ends = np.concatenate((starts[1:], [len(px)]))
    o = px[starts]
    h = np.maximum.reduceat(px, starts)
    l = np.minimum.reduceat(px, starts)
    c = px[ends - 1]
    return m[starts] * 60.0, o, h, l, c


# --------------------------------------------------------------- Book B
def book_b_candidates(bars, pair, cfg=BOOK_B):
    ts, o, h, l, c = bars
    n = len(ts)
    out = []
    i = 0
    while i < n - 2:
        if o[i] > 0 and (c[i] - o[i]) / o[i] >= cfg["thrust"]:
            mid = (h[i] + l[i]) / 2.0
            for j in (i + 1, i + 2):
                if j + 1 >= n:
                    break
                if l[j] <= mid:
                    out.append(dict(pair=pair, thrust_ts=float(ts[i]),
                                    pull_ts=float(ts[j]),
                                    fill_ts=float(ts[j + 1]), fill_idx=j + 1,
                                    entry=float(o[j + 1])))
                    i = j
                    break
        i += 1
    return out


def book_b_trades(db, t0, t1, cost_rt, cfg=BOOK_B,
                  push_accounting=True, keep_prices=False):
    """Book B on print bars, one position, all-in, push accounting."""
    all_bars = {}
    cands = []
    for p in PAIRS:
        ts, px = load_arrays(p, t0, t1, db=db)
        bars = bars_from_prints(ts, px)
        all_bars[p] = bars
        cands.extend(book_b_candidates(bars, p, cfg))
        del ts, px
    order = {p: k for k, p in enumerate(PAIRS)}
    cands.sort(key=lambda q: (q["fill_ts"], order[q["pair"]]))
    bal = STAKE
    busy = 0.0
    cooldown_until = 0.0
    trades = []
    skipped = 0
    open_end = 0
    skip_busy = 0
    skip_cool = 0
    for cd in cands:
        if cd["fill_ts"] <= busy:
            skip_busy += 1
            continue
        if cd["fill_ts"] < cooldown_until:
            skip_cool += 1
            continue
        ts, o, h, l, c = all_bars[cd["pair"]]
        k0 = cd["fill_idx"]
        entry = cd["entry"]
        stop_px = entry * (1 - cfg["stop"])
        target_px = entry * (1 + cfg["target"])
        pushed = False
        exit_px = None
        cause = None
        exit_ts = None
        for k in range(k0, len(ts)):
            t = float(ts[k])
            cl = float(c[k])
            hi = float(h[k])
            lo = float(l[k])
            pnl_now = (cl / entry - 1.0) * bal - bal * cost_rt
            if not pushed and pnl_now >= cfg["push_usd"]:
                pushed = True
            if lo <= stop_px:
                exit_px, cause, exit_ts = stop_px, "stop", t
                break
            if hi >= target_px:
                exit_px, cause, exit_ts = target_px, "target", t
                break
            if t - cd["pull_ts"] >= cfg["clock"] * 60.0:
                exit_px, cause, exit_ts = cl, "clock", t
                break
        if exit_px is None:
            open_end += 1
            continue
        if push_accounting and not pushed:
            skipped += 1
            busy = exit_ts
            continue
        net = (exit_px / entry - 1.0) * bal - bal * cost_rt
        bal += net
        row = dict(pair=cd["pair"], entry_ts=cd["fill_ts"],
                   pull_ts=cd["pull_ts"], exit_ts=exit_ts, entry=entry,
                   exit=exit_px, cause=cause, net=net, pushed=pushed,
                   balance=bal)
        trades.append(row)
        busy = exit_ts
        cooldown_until = exit_ts + cfg["cooldown"] * 60.0 if net < 0 else 0.0
    trades.sort(key=lambda t: t["entry_ts"])
    info = dict(candidates=len(cands), skipped_nopush=skipped,
                open_end=open_end, skip_busy=skip_busy, skip_cooldown=skip_cool,
                end_balance=bal, trades=trades)
    return trades, info


# --------------------------------------------------------------- ladder
def rolling_high_idx(ts, px, win):
    """Index of every print that beats the highest print of the last `win` s."""
    from collections import deque
    dq = deque()
    out = []
    ts_l = ts.tolist()
    px_l = px.tolist()
    for i in range(len(ts_l)):
        t = ts_l[i]
        while dq and ts_l[dq[0]] <= t - win:
            dq.popleft()
        if dq and px_l[i] > px_l[dq[0]]:
            out.append(i)
        while dq and px_l[dq[-1]] <= px_l[i]:
            dq.pop()
        dq.append(i)
    return out


def ladder_entries(ts, px, sigs, T, t0, t1):
    """Same entries as round2.entries: T-hour non-overlapping slots, push."""
    out = []
    busy = 0.0
    T_s = T * 3600.0
    for i in sigs:
        ts0 = float(ts[i])
        p0 = float(px[i])
        if ts0 < t0:
            continue
        if ts0 < busy:
            continue
        if ts0 > t1 - T_s:
            break
        target = p0 * (1 + PUSH_LADDER / STAKE + r2.pushsim.PUSH_BUFFER)
        j0 = int(np.searchsorted(ts, ts0, side="left"))
        j1 = int(np.searchsorted(ts, ts0 + 3600.0, side="right"))
        if j1 <= j0:
            continue
        seg = px[j0:j1]
        hit = seg >= target
        if not hit.any():
            continue
        j = j0 + int(np.argmax(hit))
        push_ts = float(ts[j])
        if push_ts + T_s > t1:
            break
        k = int(np.searchsorted(ts, push_ts + T_s, side="right"))
        if k <= j + 1:
            busy = push_ts + T_s
            continue
        r = px[j + 1:k] / px[j] - 1.0
        high = np.maximum.accumulate(r)
        out.append(dict(ts0=push_ts, ts=ts[j + 1:k], r=r, high=high,
                        runmax=max(0.0, float(high[-1])),
                        exit_ts=push_ts + T_s))
        busy = push_ts + T_s
    return out


def ladder_trades(db, t0, t1, cost_rt, T=168, goal=2.0, width=0.003,
                  cap=0.04, with_signals=True, progress=None):
    trades = []
    for p in PAIRS:
        ts, px = load_arrays(p, t0, t1, db=db)
        if len(ts) < 10:
            continue
        if with_signals:
            sigs = rolling_high_idx(ts, px, 300)
            ents = ladder_entries(ts, px, sigs, T, t0, t1)
        else:
            ents = []
            s = max(t0, float(ts[0]))
            T_s = T * 3600.0
            while s + T_s <= t1:
                j = int(np.searchsorted(ts, s, side="left"))
                if j >= len(ts) - 2:
                    break
                k = int(np.searchsorted(ts, ts[j] + T_s, side="right"))
                if k > j + 2:
                    p0 = float(px[j])
                    r = px[j + 1:k] / p0 - 1.0
                    ents.append(dict(ts0=float(ts[j]), ts=ts[j + 1:k], r=r,
                                     high=np.maximum.accumulate(r),
                                     exit_ts=float(ts[j]) + T_s))
                s += T_s
        for e in ents:
            rx, kind = r2.exit_ladder(e, goal, width, cap)
            trades.append(dict(pair=p, entry_ts=e["ts0"],
                               exit_ts=e["exit_ts"],
                               net=rx * STAKE - cost_rt * STAKE, kind=kind))
        del ts, px
    trades.sort(key=lambda t: t["entry_ts"])
    return trades


# --------------------------------------------------------------- round-4 rule
def rule4_trades(db, t0, t1, cost_rt, k=2, H=12, thr=D7H_EDGE):
    """The round-4 rule: >=k of {dow Tue, 7d-high distance <= thr, hour 03}."""
    trades = []
    for p in PAIRS:
        ts, px = load_arrays(p, t0, t1, db=db)
        if len(ts) < 500:
            continue
        st = r4.coin_study(ts, px, t0, t1)
        F = st["F"]
        idx = st["idx"]
        score = ((F["dow"] == 1).astype(int)
                 + (F["d7h"] <= thr).astype(int)
                 + (F["hour"] == 3).astype(int))
        sig = np.nonzero(score >= k)[0]
        busy = 0.0
        for s in sig:
            i = int(idx[s])
            t_sig = float(ts[i])
            if t_sig < busy:
                continue
            target = float(px[i]) * (1 + PUSH_LADDER / STAKE + r2.pushsim.PUSH_BUFFER)
            j0 = i + 1
            j1 = int(np.searchsorted(ts, t_sig + 3600.0, side="right"))
            if j1 <= j0:
                continue
            seg = px[j0:j1]
            hit = seg >= target
            if not hit.any():
                continue
            e_i = j0 + int(np.argmax(hit))
            entry = float(px[e_i])
            end = float(ts[e_i]) + H * 3600.0
            if end > t1:
                continue
            k_end = int(np.searchsorted(ts, end, side="right"))
            if k_end <= e_i + 1:
                continue
            path = px[e_i + 1:k_end]
            stops = np.nonzero(path <= entry * 0.96)[0]
            ex_i = e_i + 1 + int(stops[0]) if len(stops) else k_end - 1
            exit_px = float(px[ex_i])
            net = (exit_px / entry - 1.0) * STAKE - cost_rt * STAKE
            trades.append(dict(pair=p, entry_ts=float(ts[e_i]), exit_ts=float(ts[ex_i]),
                               net=net))
            busy = float(ts[ex_i])
        del ts, px, st
    trades.sort(key=lambda t: t["entry_ts"])
    return trades


# --------------------------------------------------------------- stats
def stats(trades, cost_extra=0.0, label="", comp=False):
    if not trades:
        return None
    nets = np.asarray([t["net"] for t in trades], dtype=float) - cost_extra
    ts = np.asarray([t["entry_ts"] for t in trades], dtype=float)
    h1 = nets[ts < MID]
    h2 = nets[ts >= MID]
    return dict(label=label, n=len(nets), mean=float(nets.mean()),
                med=float(np.median(nets)), total=float(nets.sum()),
                win=round(100.0 * float((nets > 0).mean()), 1),
                h1_n=int(len(h1)), h1_mean=float(h1.mean()) if len(h1) else None,
                h2_n=int(len(h2)), h2_mean=float(h2.mean()) if len(h2) else None,
                worst=float(nets.min()), best=float(nets.max()))


def row_line(label, s_fee, s_slip):
    def one(s):
        if s is None:
            return "no trades"
        return (f"{s['n']:>4}  mean {s['mean']:+7.2f}  med {s['med']:+7.2f}  "
                f"h1 {s['h1_mean']:+7.2f} ({s['h1_n']})  h2 {s['h2_mean']:+7.2f} "
                f"({s['h2_n']})  worst {s['worst']:+7.2f}")
    print(f"\n{label}\n  no slip (0.08%): {one(s_fee)}\n"
          f"  with slip (0.12%): {one(s_slip)}")


# --------------------------------------------------------------- shape
def breakeven_table(cost=FEE, goals=(1, 2, 3, 4, 5), stops=(2, 3, 4, 5)):
    out = {}
    for g in goals:
        for s in stops:
            win = g / 100.0 - cost
            loss = s / 100.0 + cost
            out[(g, s)] = 100.0 * loss / (win + loss)
    return out


def shape(db=None, t0=None, t1=None, step_h=4, horizon_h=24, cost=FEE):
    """Break-even win rate per goal/stop pair and the win rate the push delivers.

    Entry: every 4 hours per coin a signal at the first print at/after the
    grid time, a push entry (first print >= signal * (1 + 0.025% + 0.07%)
    within 60 min). Then a first-touch race on 1-minute bars from the next
    bar: stop (low <= stop) or goal (high >= goal) whichever comes first,
    stop wins a tie in the same bar; unresolved exits at the close of the
    24h bar. Cost = 0.08% round trip, no slip.
    """
    t0 = START if t0 is None else t0
    t1 = END if t1 is None else t1
    be = breakeven_table(cost)
    be = {f"{g}/{s}": v for (g, s), v in be.items()}
    goals = (1, 2, 3, 4, 5)
    stops = (2, 3, 4, 5)
    entries = []      # (pair, entry_ts, entry_px)
    bars_all = {}
    pushes = 0
    grids = 0
    for p in PAIRS:
        ts, px = load_arrays(p, t0, t1, db=db)
        bars_all[p] = bars_from_prints(ts, px)
        g = t0 + 7200.0
        while g + horizon_h * 3600.0 <= t1:
            grids += 1
            j = int(np.searchsorted(ts, g, side="left"))
            if j < len(ts):
                t_sig = float(ts[j])
                p0 = float(px[j])
                target = p0 * (1 + PUSH_LADDER / STAKE + r2.pushsim.PUSH_BUFFER)
                j1 = int(np.searchsorted(ts, t_sig + 3600.0, side="right"))
                seg = px[j + 1:j1]
                hit = seg >= target
                if hit.any():
                    k = j + 1 + int(np.argmax(hit))
                    entries.append((p, float(ts[k]), float(px[k])))
                    pushes += 1
            g += step_h * 3600.0
        del ts, px
    res = {f"{g}/{s}": dict(goal=g, stop=s, be=be[f"{g}/{s}"], n=0,
                            win=0, loss=0, time=0, net_sum=0.0, nets=[])
           for g in goals for s in stops}
    for p, ets, epx in entries:
        bts, bo, bh, bl, bc = bars_all[p]
        i0 = int(np.searchsorted(bts, ets, side="right"))
        i1 = int(np.searchsorted(bts, ets + horizon_h * 3600.0, side="right"))
        if i1 <= i0:
            continue
        seg_lo = bl[i0:i1]
        seg_hi = bh[i0:i1]
        seg_cl = bc[i0:i1]
        last_close = float(seg_cl[-1])
        for g in goals:
            tgt = epx * (1 + g / 100.0)
            for s in stops:
                stp = epx * (1 - s / 100.0)
                hit_s = seg_lo <= stp
                hit_g = seg_hi >= tgt
                any_hit = hit_s | hit_g
                d = res[f"{g}/{s}"]
                d["n"] += 1
                if any_hit.any():
                    k = int(np.argmax(any_hit))
                    if hit_s[k]:
                        # stop checked first when both hit in the same bar
                        exit_px = stp
                        d["loss"] += 1
                    else:
                        exit_px = tgt
                        d["win"] += 1
                else:
                    exit_px = last_close
                    d["time"] += 1
                net = (exit_px / epx - 1.0) * STAKE - cost * STAKE
                d["net_sum"] += net
                d["nets"].append(net)
    for key, d in res.items():
        nets = np.asarray(d.pop("nets"))
        d["win_pct"] = 100.0 * d["win"] / d["n"] if d["n"] else 0.0
        d["mean"] = float(nets.mean()) if len(nets) else 0.0
        d["med"] = float(np.median(nets)) if len(nets) else 0.0
    # find the best pair by delivered mean and any pair that clears break-even
    best = max(res.items(), key=lambda kv: kv[1]["mean"])
    return dict(grids=grids, pushes=pushes, entries=len(entries),
                be={k: float(v) for k, v in be.items()}, res=res,
                best=best[0])


def print_shape():
    t = time.time()
    sh = shape()
    be = sh["be"]
    goals = (1, 2, 3, 4, 5)
    stops = (2, 3, 4, 5)
    print(f"push entries {sh['pushes']} of {sh['grids']} grids "
          f"({sh['entries']} used), built in {time.time()-t:.0f}s")
    print("\nbreak-even win rate %, Funded cost 0.08% (goal -0.08 vs stop +0.08)")
    print("  goal\\stop" + "".join(f"{s:>8}%" for s in stops))
    for g in goals:
        print(f"  {g:>6}%  " + "".join(f"{be[f'{g}/{s}']:>9.1f}" for s in stops))
    print("\ndelivered win rate % (push entry, first touch within 24h)")
    print("  goal\\stop" + "".join(f"{s:>8}%" for s in stops))
    for g in goals:
        print(f"  {g:>6}%  " + "".join(
            f"{sh['res'][f'{g}/{s}']['win_pct']:>9.1f}" for s in stops))
    print("\nmean net $ per push at 0.08% (no slip)")
    print("  goal\\stop" + "".join(f"{s:>8}%" for s in stops))
    for g in goals:
        print(f"  {g:>6}%  " + "".join(
            f"{sh['res'][f'{g}/{s}']['mean']:>+9.2f}" for s in stops))
    print("\nall pairs: delivered win% vs break-even%, mean net")
    for g in goals:
        for s in stops:
            d = sh["res"][f"{g}/{s}"]
            print(f"  goal {g}% stop {s}%: n {d['n']} win {d['win_pct']:.1f}% "
                  f"BE {d['be']:.1f}%  mean {d['mean']:+.2f}  "
                  f"win/loss/time {d['win']}/{d['loss']}/{d['time']}")
    print(f"\nbest pair by mean: {sh['best']} mean {sh['res'][sh['best']]['mean']:+.2f}")
    return sh


# --------------------------------------------------------------- front run
def front():
    out = {}
    # Book B: both costs, push accounting and (for reference) without it
    for label, cost in (("fee", FEE), ("slip", FEE_SLIP)):
        t0 = time.time()
        tr, info = book_b_trades(None, START, END, cost, push_accounting=True)
        st = stats(tr, label=f"Book B {label}")
        out[f"bookb_{label}"] = dict(stats=st, info=info,
                                     causes={c: sum(1 for x in tr if x["cause"] == c)
                                             for c in ("target", "stop", "clock")})
        print(f"Book B {label}: {info['candidates']} setups, "
              f"{info['skipped_nopush']} dropped without push, "
              f"{len(tr)} trades in {time.time()-t0:.0f}s", flush=True)
        if label == "fee":
            tr_ref, info_ref = book_b_trades(None, START, END, cost,
                                             push_accounting=False)
            info_ref = {k: v for k, v in info_ref.items() if k != "trades"}
            out["bookb_nopushfilter"] = dict(stats=stats(tr_ref),
                                             info=info_ref)
            tr_fee = tr
            out["bookb_trades_fee"] = tr_fee
        else:
            tr_slip = tr
    row_line("Book B (2% thrust, 4% target, 0.5% stop, 120m, push accounting)",
             out["bookb_fee"]["stats"], out["bookb_slip"]["stats"])

    # ladder + benchmark
    t0 = time.time()
    lad = ladder_trades(None, START, END, FEE)
    out["ladder_fee"] = stats(lad, label="ladder fee")
    out["ladder_slip"] = stats([dict(t, net=t["net"]) for t in lad],
                               cost_extra=(FEE_SLIP - FEE) * STAKE,
                               label="ladder slip")
    bench = ladder_trades(None, START, END, FEE, with_signals=False)
    out["bench_fee"] = stats(bench, label="bench fee")
    out["bench_slip"] = stats(bench, cost_extra=(FEE_SLIP - FEE) * STAKE,
                               label="bench slip")
    print(f"\nladder built in {time.time()-t0:.0f}s: {len(lad)} trades; "
          f"benchmark {len(bench)} trades", flush=True)
    row_line("Ladder (goal $2, trail 0.3%, cap 4%, 168h, push entry)",
             out["ladder_fee"], out["ladder_slip"])
    row_line("Benchmark A (same ladder, slot entry, no signal/push)",
             out["bench_fee"], out["bench_slip"])

    # round-4 rule: read the saved front-tape trades (cost 0.08% built in)
    rt = OUT / "round4_rule_trades.json"
    if rt.exists():
        tr4 = json.loads(rt.read_text())
        tr4 = [t for t in tr4 if t.get("entry_ts")]
        out["rule4_fee"] = stats(tr4, label="round4 rule fee")
        out["rule4_slip"] = stats(tr4, cost_extra=(FEE_SLIP - FEE) * STAKE,
                                   label="round4 rule slip")
        row_line("Round-4 rule (2 of 3, 12h exit, push entry)",
                 out["rule4_fee"], out["rule4_slip"])
    else:
        print("round4_rule_trades.json missing; run round4.py rule first")

    out["shape"] = print_shape()
    (OUT / "harmony_front.json").write_text(json.dumps(out, indent=1))
    print("\nwrote harmony_front.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="front")
    a = ap.parse_args()
    if a.cmd == "front":
        front()
    elif a.cmd == "shape":
        print_shape()
    elif a.cmd == "bookb":
        for label, cost in (("fee", FEE), ("slip", FEE_SLIP)):
            tr, info = book_b_trades(None, START, END, cost)
            print(label, stats(tr, label=label), info)
    else:
        print("usage: harmony.py front|shape|bookb")
