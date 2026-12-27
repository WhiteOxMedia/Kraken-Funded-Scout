"""Round 2 on the finished 13-coin print tape at the true Funded cost.

Bar for every rule: MEAN net per trade > 0, at 100+ trades, both halves, not one coin.

  1  loss control search: ladder + exit sweep x disaster cap x time stop.
     Risk cap as a % of contest size is a linear stake multiplier, so it is
     derived from the full-stake rows (mean scales with it, sign never changes).
  2  per-coin walk-forward: fit on the first half of that coin's tape by mean,
     run untouched on the second half.
  3  portfolio: coins whose sign repeated with 100+ trades, one account.
  4  tier arithmetic: $1k / $10k / $25k / $100k.
  5  "usual shape" entry filter learned per coin on the first half.

Prints only, push accounting, fee = Kraken Funded 0.08% round trip ($0.80 per
$1,000). Push level uses PUSH_BUFFER, never the fee.

Usage:
    python round2.py check
    python round2.py part1 | part2 | part5
"""
from __future__ import annotations

import argparse
import bisect
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import fees
import kinds
import prints as pstore
import pushsim

OUT = Path(__file__).resolve().parent
STAKE = 1000.0
FEE = fees.round_trip("funded")          # 0.0008
FEE_USD = FEE * STAKE                    # $0.80
PUSH = 0.25
PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
T0, T1 = "2026-09-21", "2026-11-30"
TIMES = (12, 24, 36, 48, 72, 168)
CAPS = (0.03, 0.04, 0.05, 0.06, 0.08)
RISK_BUDGETS = (0.005, 0.01, 0.02)       # per-trade risk cap, share of book


def unix(s):
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


# ---------------------------------------------------------------- data
def load_coin(pair, t0, t1):
    s = pstore.load(pair, t0, t1)
    stamps = [x[0] for x in s]
    px = [x[1] for x in s]
    return dict(pair=pair, series=s, stamps=stamps, px=px,
                sigs=kinds._rolling_high(s, 300))


def entries(coin, T, t0, t1):
    """Non-overlapping slots of T hours: push entry, then the print path."""
    stamps, px, series = coin["stamps"], coin["px"], coin["series"]
    sarr = np.asarray(stamps, dtype=float)
    parr = np.asarray(px, dtype=float)
    out = []
    busy = 0.0
    T_s = T * 3600.0
    for i in coin["sigs"]:
        ts0, p0 = series[i]
        if ts0 < t0:
            continue
        if ts0 < busy:
            continue
        if ts0 > t1 - T_s:
            break
        target = p0 * (1 + PUSH / STAKE + pushsim.PUSH_BUFFER)
        j0 = bisect.bisect_left(stamps, ts0)
        j1 = bisect.bisect_right(stamps, ts0 + 3600.0)
        if j1 <= j0:
            continue
        seg = parr[j0:j1]
        hit = seg >= target
        if not hit.any():
            continue
        j = j0 + int(np.argmax(hit))
        push_ts = float(sarr[j])
        if push_ts + T_s > t1:
            break
        k = int(np.searchsorted(sarr, push_ts + T_s, side="right"))
        if k <= j + 1:
            busy = push_ts + T_s
            continue
        r = parr[j + 1:k] / parr[j] - 1.0
        high = np.maximum.accumulate(r)
        out.append(dict(ts0=push_ts, ts=sarr[j + 1:k], r=r, high=high,
                        runmax=max(0.0, float(high[-1])),
                        exit_ts=push_ts + T_s))
        busy = push_ts + T_s
    return out


# ---------------------------------------------------------------- exits
def exit_ladder(e, goal_usd, width, cap):
    """Ladder: arm at +goal $ net, move stop to entry, trail width; hard cap."""
    r, high = e["r"], e["high"]
    n = len(r)
    if n == 0:
        return 0.0, "time"
    g = goal_usd / STAKE + FEE
    cap_m = r <= -cap
    i_cap = int(np.argmax(cap_m)) if cap_m.any() else None
    i_arm = int(np.searchsorted(high, g, side="left"))
    if i_arm >= n:
        i_arm = None
    i_tr = None
    if i_arm is not None:
        stop = np.maximum(0.0, high * (1.0 - width))
        m = r <= stop
        m[:i_arm + 1] = False
        if m.any():
            i_tr = int(np.argmax(m))
    if i_cap is not None and (i_arm is None or i_cap <= i_arm):
        return float(r[i_cap]), "cap"
    if i_tr is not None:
        return float(r[i_tr]), "trail"
    return float(r[-1]), "time"


def exit_target(e, target, start, width, cap):
    """Exit sweep: limit target, trail armed at +start with width, hard cap."""
    r, high = e["r"], e["high"]
    n = len(r)
    if n == 0:
        return 0.0, "time", False
    cap_m = r <= -cap
    i_cap = int(np.argmax(cap_m)) if cap_m.any() else None
    t_m = r >= target
    i_tgt = int(np.argmax(t_m)) if t_m.any() else None
    i_on = int(np.searchsorted(high, start, side="left"))
    i_tr = None
    if i_on < n:
        tr = r <= high - width
        tr[:i_on] = False
        if tr.any():
            i_tr = int(np.argmax(tr))
    cands = [(k, nm) for k, nm in ((i_cap, "cap"), (i_tgt, "target"),
                                   (i_tr, "trail")) if k is not None]
    if not cands:
        return float(r[-1]), "time", False
    k, nm = min(cands)
    if nm == "cap":
        return float(r[k]), "cap", False
    if nm == "target":
        return float(target), "target", True
    return float(r[k]), "trail", False


def row_stats(nets, runs, ts_list, mid, pair_list, cap_pct=None):
    nets = np.asarray(nets, dtype=float)
    n = len(nets)
    if n == 0:
        return None
    losses = -nets[nets < 0]
    med_loss = float(np.median(losses)) if len(losses) else 0.0
    med_run = float(np.median(runs)) if runs is not None else 0.0
    ratio = (med_run * STAKE / med_loss) if med_loss else float("inf")
    h1 = nets[np.asarray(ts_list) < mid]
    h2 = nets[np.asarray(ts_list) >= mid]
    worst10 = np.sort(nets)[:10]
    by = {}
    for p, x in zip(pair_list, nets):
        by[p] = by.get(p, 0.0) + float(x)
    top = max(by, key=by.get)
    rest = nets[np.asarray(pair_list) != top]
    tot = float(nets.sum())
    share = 100.0 * by[top] / tot if tot > 0 else 0.0
    return dict(n=n, mean=float(nets.mean()), med=float(np.median(nets)),
                ratio=ratio, run=med_run * 100, win=100.0 * float((nets > 0).mean()),
                h1=float(h1.mean()) if len(h1) else 0.0,
                h2=float(h2.mean()) if len(h2) else 0.0,
                m1=float(np.median(h1)) if len(h1) else 0.0,
                m2=float(np.median(h2)) if len(h2) else 0.0,
                ex_top_mean=float(rest.mean()) if len(rest) else 0.0,
                top=top, share=share, worst=float(nets.min()),
                worst10=[round(float(x), 2) for x in worst10],
                worst10_sum=float(worst10.sum()), total=tot)


# ---------------------------------------------------------------- part 1
def family_rules():
    L = []
    for goal in (2.0, 4.0, 6.0):
        for w in (0.0008, 0.003, 0.005):
            for cap in CAPS:
                L.append(dict(fam="ladder", goal=goal, width=w, cap=cap))
    E = []
    for target in (0.030, 0.035, 0.040, 0.045):
        for start in (0.01, 0.02, 0.03):
            for w in (0.005, 0.010, 0.015, 0.020):
                for cap in CAPS:
                    E.append(dict(fam="exit", target=target, start=start,
                                  width=w, cap=cap))
    return L, E


def part1(coins, t0, t1):
    mid = (t0 + t1) / 2
    L, E = family_rules()
    rules = L + E
    results = []
    for T in TIMES:
        t = time.time()
        ents = []
        for c in coins:
            for e in entries(c, T, t0, t1):
                e["pair"] = c["pair"]
                ents.append(e)
        print(f"  T={T}h entries {len(ents)} built in {time.time()-t:.0f}s",
              flush=True)
        if not ents:
            continue
        ts_list = [e["ts0"] for e in ents]
        pair_list = [e["pair"] for e in ents]
        runs = [e["runmax"] for e in ents]
        for rl in rules:
            nets = []
            for e in ents:
                if rl["fam"] == "ladder":
                    rx, _ = exit_ladder(e, rl["goal"], rl["width"], rl["cap"])
                else:
                    rx, _, _ = exit_target(e, rl["target"], rl["start"],
                                           rl["width"], rl["cap"])
                nets.append(rx * STAKE - FEE_USD)
            st = row_stats(nets, runs, ts_list, mid, pair_list)
            if st is None:
                continue
            results.append(dict(rl, T=T, **st))
        print(f"  T={T}h done {len(rules)} rules in {time.time()-t:.0f}s",
              flush=True)
    results.sort(key=lambda r: -r["mean"])
    (OUT / "round2_part1.json").write_text(json.dumps(results, indent=1))
    print(f"\npart1 rows: {len(results)}")
    pos = [r for r in results if r["mean"] > 0 and r["n"] >= 100]
    print(f"rows with POSITIVE mean and 100+ trades: {len(pos)}")
    both = [r for r in pos if r["h1"] > 0 and r["h2"] > 0
            and r["ex_top_mean"] > 0]
    print(f"  of those, positive mean on both halves and without the top coin: "
          f"{len(both)}")
    print(f"\n  top 20 by mean:")
    print(f"  {'fam':<7}{'params':<34}{'T':>4}{'n':>6}{'mean':>7}{'med':>7}"
          f"{'win%':>6}{'ratio':>6}{'h1':>7}{'h2':>7}{'worst':>8}"
          f"{'worst10 sum':>12}")
    for r in results[:20]:
        if r["fam"] == "ladder":
            par = (f"goal {r['goal']:.0f}$ w {100*r['width']:.2f}% "
                   f"cap {100*r['cap']:.0f}%")
        else:
            par = (f"tgt {100*r['target']:.1f}% start {100*r['start']:.0f}% "
                   f"w {100*r['width']:.1f}% cap {100*r['cap']:.0f}%")
        print(f"  {r['fam']:<7}{par:<34}{r['T']:>4}{r['n']:>6}"
              f"{r['mean']:>+7.2f}{r['med']:>+7.2f}{r['win']:>6.1f}"
              f"{r['ratio']:>6.2f}{r['h1']:>+7.2f}{r['h2']:>+7.2f}"
              f"{r['worst']:>+8.2f}{r['worst10_sum']:>+12.2f}", flush=True)
    if pos:
        print("\n  best positive-mean rows, detail:")
        for r in pos[:10]:
            print("   ", {k: r[k] for k in ("fam", "goal", "target", "start",
                                            "width", "cap", "T") if r.get(k)
                          is not None},
                  f"n={r['n']} mean={r['mean']:+.2f} worst10={r['worst10']}")
    # best by family
    for fam in ("ladder", "exit"):
        sub = [r for r in results if r["fam"] == fam]
        print(f"\n  best {fam}: "
              f"{ {k: v for k, v in sub[0].items() if k not in ('worst10',)} }")
    return results


# ---------------------------------------------------------------- part 2/3
WF_GOALS = (1.0, 2.0, 4.0, 6.0)
WF_WIDTHS = (0.0008, 0.003, 0.005, 0.01, 0.02)


def wf_entries(coins_by_pair, pair, t0, t1):
    """Entries for one coin in [t0,t1] for every T, keyed by T."""
    c = coins_by_pair[pair]
    return {T: entries(c, T, t0, t1) for T in TIMES}


def wf_eval(ents_by_T, goal, width, cap):
    nets, ts, runs = [], [], []
    for T, ents in ents_by_T.items():
        for e in ents:
            rx, _ = exit_ladder(e, goal, width, cap)
            nets.append(rx * STAKE - FEE_USD)
            ts.append(e["ts0"])
            runs.append(e["runmax"])
    return np.asarray(nets), np.asarray(ts), runs


def part23(coins, t0, t1):
    mid = (t0 + t1) / 2
    by = {c["pair"]: c for c in coins}
    first = {p: wf_entries(by, p, t0, mid) for p in PAIRS}
    second = {p: wf_entries(by, p, mid, t1) for p in PAIRS}
    print(f"first-half entries per coin: "
          f"{sum(len(v) for v in first['BTCUSD'].values())}", flush=True)

    picks = []
    print(f"\n  {'coin':<8}{'goal$':>6}{'trail%':>8}{'cap%':>6}{'T':>5}"
          f"{'n1':>6}{'mean1':>8}{'n2':>6}{'mean2':>8}{'repeat':>7}"
          f"{'n_all':>6}{'keep':>6}")
    for p in PAIRS:
        best = None
        for goal in WF_GOALS:
            for width in WF_WIDTHS:
                for cap in CAPS:
                    for T in TIMES:
                        ents = {T: first[p][T]}
                        nets, ts, runs = wf_eval(ents, goal, width, cap)
                        if len(nets) < 30:
                            continue
                        m = float(nets.mean())
                        if best is None or m > best[0]:
                            best = (m, goal, width, cap, T, len(nets))
        if best is None:
            print(f"  {p:<8} no setting with 30+ first-half trades")
            continue
        m, goal, width, cap, T, n1 = best
        ents2 = {T: second[p][T]}
        nets2, ts2, runs2 = wf_eval(ents2, goal, width, cap)
        n2 = len(nets2)
        m2 = float(nets2.mean()) if n2 else 0.0
        rep = (m > 0 and m2 > 0)
        keep = rep and (n1 + n2) >= 100
        picks.append(dict(pair=p, goal=goal, width=width, cap=cap, T=T,
                          n1=n1, mean1=m, n2=n2, mean2=m2,
                          repeat=bool(rep), n_all=n1 + n2, keep=bool(keep)))
        print(f"  {p:<8}{goal:>6.0f}{100*width:>7.2f}%{100*cap:>6.0f}"
              f"{T:>5}{n1:>6}{m:>+8.2f}{n2:>6}{m2:>+8.2f}"
              f"{'yes' if rep else 'no':>7}{n1+n2:>6}"
              f"{'yes' if keep else 'no':>6}", flush=True)
    print(f"\n  coins whose sign repeated: "
          f"{sum(1 for x in picks if x['repeat'])} of {len(picks)}")
    kept = [x for x in picks if x["keep"]]
    print(f"  coins with own setting (repeat + 100+ trades): {len(kept)}")

    # ---- portfolio over the whole tape, one trade at a time
    trades = []
    for x in kept:
        p = x["pair"]
        # whole tape: rebuild entries on the full tape in one window
        ents_full = {x["T"]: entries(by[p], x["T"], t0, t1)}
        for e in ents_full[x["T"]]:
            rx, kind = exit_ladder(e, x["goal"], x["width"], x["cap"])
            trades.append(dict(pair=p, ts=e["ts0"], exit_ts=e["exit_ts"],
                               net=rx * STAKE - FEE_USD, kind=kind))
    # concurrent count (no one-at-a-time rule)
    ev = []
    for t in trades:
        ev.append((t["ts"], 1))
        ev.append((t["exit_ts"], -1))
    ev.sort()
    cur = mx = 0
    for _, d in ev:
        cur += d
        mx = max(mx, cur)
    # one account: one trade at a time, chronological
    trades.sort(key=lambda t: t["ts"])
    taken, busy = [], 0.0
    for t in trades:
        if t["ts"] < busy:
            continue
        taken.append(t)
        busy = t["exit_ts"]
    nets = np.asarray([t["net"] for t in taken]) if taken else np.asarray([])
    print(f"\n  portfolio ({len(kept)} coins): merged trades {len(trades)}, "
          f"max concurrent {mx}, taken one-at-a-time {len(taken)}")
    if len(taken):
        eq = STAKE + np.cumsum(nets)
        peak = np.maximum.accumulate(np.concatenate(([STAKE], eq)))[1:]
        dd = float(np.max(peak - eq))
        print(f"  total net {nets.sum():+.2f}, mean {nets.mean():+.2f}, "
              f"win% {100*(nets>0).mean():.1f}, worst trade {nets.min():+.2f}, "
              f"max drawdown ${dd:.2f} vs 3% floor ${0.03*STAKE:.0f}")
        bym = {}
        for t in taken:
            s = bym.setdefault(t["pair"], [0, 0.0])
            s[0] += 1
            s[1] += t["net"]
        print("  by coin: " + ", ".join(
            f"{p} {v[0]}t {v[1]:+.2f}" for p, v in sorted(bym.items())))
    pf = dict(coins=kept, merged=len(trades), max_concurrent=mx,
              taken=len(taken), total=float(nets.sum()) if len(taken) else 0.0,
              mean=float(nets.mean()) if len(taken) else 0.0,
              win=float(100 * (nets > 0).mean()) if len(taken) else 0.0)
    (OUT / "round2_part23.json").write_text(
        json.dumps(dict(picks=picks, portfolio=pf), indent=1))
    return picks, pf


# ---------------------------------------------------------------- part 5
def pre_features(coin, T, t0, t1):
    """Entries plus pre-entry shape: prior-60m fall from the high and range."""
    stamps, px = coin["stamps"], coin["px"]
    ents = entries(coin, T, t0, t1)
    sarr = np.asarray(stamps, dtype=float)
    parr = np.asarray(px, dtype=float)
    out = []
    for e in ents:
        ts0 = e["ts0"]
        j = int(np.searchsorted(sarr, ts0, side="left"))
        lo = int(np.searchsorted(sarr, ts0 - 3600.0, side="left"))
        if j <= lo + 5:
            continue
        w = parr[lo:j + 1]
        entry_px = float(parr[j]) if j < len(parr) else float(w[-1])
        hi = float(w.max())
        lo_p = float(w.min())
        fall = 1.0 - entry_px / hi
        rng = (hi - lo_p) / entry_px
        out.append((e, fall, rng))
    return out


def part5(coins, t0, t1):
    mid = (t0 + t1) / 2
    # the best-mean ladder exit from part 1 (goal $2, trail 0.3%, cap 4%),
    # tested at 12h and 24h where each coin has enough entries for its own
    # first-half medians
    res = json.loads((OUT / "round2_part1.json").read_text())
    best = res[0]
    print(f"  exit = best ladder from part 1: goal {best['goal']:.0f}$ "
          f"trail {100*best['width']:.2f}% cap {100*best['cap']:.0f}%")
    rows = []
    for T in (12, 24):
      print(f"\n  --- time stop {T}h ---")
      for c in coins:
        p = c["pair"]
        feats = pre_features(c, T, t0, t1)
        h1 = [(e, f, g) for e, f, g in feats if e["ts0"] < mid]
        if len(h1) < 20:
            print(f"  {p:<8} only {len(h1)} first-half entries, skipped")
            continue
        f_med = statistics.median([f for _, f, _ in h1])
        r_med = statistics.median([g for _, _, g in h1])
        f_q = np.percentile([f for _, f, _ in h1], [25, 75])
        r_q = np.percentile([g for _, _, g in h1], [25, 75])
        for label, sub in (("all", feats),
                           ("usual", [(e, f, g) for e, f, g in feats
                                      if f_q[0] <= f <= f_q[1]
                                      and r_q[0] <= g <= r_q[1]])):
            nets, tss = [], []
            for e, _, _ in sub:
                rx, _ = exit_ladder(e, best["goal"], best["width"],
                                    best["cap"])
                nets.append(rx * STAKE - FEE_USD)
                tss.append(e["ts0"])
            if not nets:
                continue
            nets = np.asarray(nets)
            tss = np.asarray(tss)
            rows.append(dict(T=T, pair=p, mode=label, n=len(nets),
                             mean=float(nets.mean()),
                             h1=float(nets[tss < mid].mean())
                             if (tss < mid).any() else 0.0,
                             h2=float(nets[tss >= mid].mean())
                             if (tss >= mid).any() else 0.0,
                             med_f=float(f_med), med_r=float(r_med)))
        print(f"  {p:<8} entries {len(feats):>5} usual "
              f"{sum(1 for e, f, g in feats if f_q[0] <= f <= f_q[1] and r_q[0] <= g <= r_q[1]):>5} "
              f"median fall {100*f_med:.2f}% median range {100*r_med:.2f}%",
              flush=True)
      allr = [r for r in rows if r["mode"] == "all" and r["T"] == T]
      usr = [r for r in rows if r["mode"] == "usual" and r["T"] == T]
      if allr and usr:
        for label, grp in (("all", allr), ("usual", usr)):
            n = sum(r["n"] for r in grp)
            m = sum(r["mean"] * r["n"] for r in grp) / max(1, n)
            m1 = sum(r["h1"] * r["n"] for r in grp) / max(1, n)
            m2 = sum(r["h2"] * r["n"] for r in grp) / max(1, n)
            print(f"  T={T}h {label:<6} {n:>6} trades, mean {m:+.2f} "
                  f"(h1 {m1:+.2f}, h2 {m2:+.2f})")
        win = sum(1 for a, b in zip(allr, usr) if b["mean"] > a["mean"])
        print(f"  coins where usual-shape mean beats all-entries mean: "
              f"{win} of {len(allr)}")
    (OUT / "round2_part5.json").write_text(json.dumps(rows, indent=1))
    return rows


# ---------------------------------------------------------------- check
def check():
    coin = load_coin("BTCUSD", unix(T0), unix(T0) + 5 * 86400)
    ents = []
    for T in (12, 24):
        ents += entries(coin, T, unix(T0), unix(T0) + 5 * 86400)[:8]
    print("entries", len(ents))

    def ref_lad(e, goal, width, cap):
        r = e["r"]
        h = 0.0
        stop = -cap
        armed = False
        g = goal / STAKE + FEE
        px = r[-1] if len(r) else 0.0
        for x in r:
            if x <= stop:
                return float(x), ("trail" if armed else "cap")
            if x > h:
                h = x
            if not armed and h >= g:
                armed = True
                stop = max(stop, 0.0)
            if armed:
                stop = max(stop, h * (1.0 - width))
            px = x
        return float(px), "time"

    def ref_tgt(e, target, start, width, cap):
        r = e["r"]
        h = 0.0
        stop = -cap
        on = False
        px = r[-1] if len(r) else 0.0
        for x in r:
            if x <= -cap:
                return float(x), "cap", False
            if x > h:
                h = x
            if not on and h >= start:
                on = True
            if on:
                stop = max(stop, h - width)
            if x >= target:
                return float(target), "target", True
            if on and x <= stop:
                return float(x), "trail", False
            px = x
        return float(px), "time", False

    bad = n = 0
    for e in ents:
        for goal in (1.0, 2.0, 4.0):
            for w in (0.0008, 0.003, 0.01):
                for cap in (0.03, 0.08):
                    a = exit_ladder(e, goal, w, cap)
                    b = ref_lad(e, goal, w, cap)
                    n += 1
                    if a[1] != b[1] or abs(a[0] - b[0]) > 1e-12:
                        bad += 1
                        print("LAD MISMATCH", goal, w, cap, a, b)
        for target in (0.03, 0.045):
            for start in (0.01, 0.03):
                for w in (0.005, 0.02):
                    for cap in (0.03, 0.08):
                        a = exit_target(e, target, start, w, cap)
                        b = ref_tgt(e, target, start, w, cap)
                        n += 1
                        if a[1] != b[1] or abs(a[0] - b[0]) > 1e-12 \
                                or a[2] != b[2]:
                            bad += 1
                            print("TGT MISMATCH", target, start, w, cap, a, b)
    print(f"exit check: {n - bad} of {n} agree")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("part")
    a = ap.parse_args()
    if a.part == "check":
        check()
    else:
        t0, t1 = unix(T0), unix(T1)
        tt = time.time()
        coins = [load_coin(p, t0, t1) for p in PAIRS]
        print(f"loaded {len(coins)} coins in {time.time()-tt:.0f}s", flush=True)
        if a.part == "part1":
            part1(coins, t0, t1)
        elif a.part == "part2":
            part23(coins, t0, t1)
        elif a.part == "part5":
            part5(coins, t0, t1)
