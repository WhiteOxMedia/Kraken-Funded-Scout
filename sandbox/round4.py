"""Round 4 - what actually predicts a winning move on the 13-coin print tape?

1  Predictability table: every 5-minute print on 13 coins, forward best up-move
   and worst fall over 1/4/12/24/48/168h, against features known at that print.
2  One rule from the top features, built on the first 60% of the tape and
   tested untouched on the last 40% in time order.

Funded cost 0.08% round trip plus 0.02% a side slip = 0.12% subtracted from the
up move. Prints only. No fitting on the whole tape for the rule.

Usage:
    python round4.py study
    python round4.py rule
"""
from __future__ import annotations

import bisect
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import fees
import printsim as ps
import prints as pstore
import pushsim

OUT = Path(__file__).resolve().parent
PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
HOLDS = (1, 4, 12, 24, 48, 168)
T0, T1 = "2026-09-21", "2026-11-30"
COST = fees.round_trip() + 2 * fees.SLIP      # 0.12%, Funded + slip
STAKE = 1000.0
PUSH = 0.25
FEATS = ("ret5", "ret15", "ret1h", "ret4h", "ret24h", "d24h", "d24l",
         "d7h", "d7l", "rng24", "hour", "dow", "coin")


def unix(s):
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


# ------------------------------------------------------------- block windows
class Win:
    """Range max or min over print index ranges, O(1) per query, vectorised."""

    def __init__(self, px, is_max=True, B=64):
        self.px = px
        self.is_max = is_max
        self.B = B
        n = len(px)
        self.n = n
        nb = (n + B - 1) // B
        self.nb = nb
        fill = -np.inf if is_max else np.inf
        pad = np.full(nb * B, fill)
        pad[:n] = px
        arr = pad.reshape(nb, B)
        if is_max:
            self.pre = np.maximum.accumulate(arr, axis=1).reshape(-1)
            self.suf = np.maximum.accumulate(arr[:, ::-1], axis=1)[:, ::-1].reshape(-1)
            self.b = arr.max(axis=1)
        else:
            self.pre = np.minimum.accumulate(arr, axis=1).reshape(-1)
            self.suf = np.minimum.accumulate(arr[:, ::-1], axis=1)[:, ::-1].reshape(-1)
            self.b = arr.min(axis=1)
        # sparse table over blocks
        self.levels = [self.b]
        j = 1
        while (1 << j) <= nb:
            half = 1 << (j - 1)
            prev = self.levels[-1]
            cur = (np.maximum if is_max else np.minimum)(
                prev[:len(prev) - half], prev[half:])
            self.levels.append(cur)
            j += 1

    def _bq(self, l, r):
        out = np.empty(len(l), dtype=float)
        length = r - l
        K = np.floor(np.log2(np.maximum(length, 1))).astype(int)
        f = np.maximum if self.is_max else np.minimum
        for j in range(len(self.levels)):
            m = K == j
            if m.any():
                seg = self.levels[j]
                out[m] = f(seg[l[m]], seg[r[m] - (1 << j)])
        return out

    def q(self, l, r):
        l = np.asarray(l, dtype=np.int64)
        r = np.asarray(r, dtype=np.int64)
        out = np.empty(len(l), dtype=float)
        bl = l // self.B
        br = (r - 1) // self.B
        same = bl == br
        m = ~same
        if m.any():
            f = np.maximum if self.is_max else np.minimum
            res = f(self.suf[l[m]], self.pre[r[m] - 1])
            midlo = bl[m] + 1
            midhi = br[m]
            has = midhi > midlo
            if has.any():
                res[has] = f(res[has], self._bq(midlo[has], midhi[has]))
            out[m] = res
        for k in np.nonzero(same)[0]:
            seg = self.px[l[k]:r[k]]
            out[k] = seg.max() if self.is_max else seg.min()
        return out


# ------------------------------------------------------------- features
def coin_study(ts, px, t0, t1):
    wmax = Win(px, True)
    wmin = Win(px, False)
    n = len(ts)
    g0 = np.ceil(t0 / 300.0) * 300.0
    grid = np.arange(g0, t1, 300.0)
    idx = np.searchsorted(ts, grid, side="left")
    ok = idx < n
    idx = idx[ok]
    g = grid[ok]
    ok2 = ts[idx] < g + 300.0
    idx = idx[ok2]
    keep = np.concatenate(([True], np.diff(idx) > 0))
    idx = idx[keep]
    ti = ts[idx]
    pi = px[idx]
    m = len(idx)
    F = {}
    for name, span in (("ret5", 300), ("ret15", 900), ("ret1h", 3600),
                       ("ret4h", 14400), ("ret24h", 86400)):
        pos = np.searchsorted(ts, ti - span, side="right") - 1
        v = np.full(m, np.nan)
        good = pos >= 0
        v[good] = pi[good] / px[pos[good]] - 1.0
        F[name] = v
    for name, span in (("24", 86400), ("7", 7 * 86400)):
        l = np.searchsorted(ts, ti - span, side="left")
        r = idx + 1
        hi = wmax.q(l, r)
        lo = wmin.q(l, r)
        F["d" + name + "h"] = pi / hi - 1.0
        F["d" + name + "l"] = pi / lo - 1.0
        if name == "24":
            F["rng24"] = (hi - lo) / pi
    F["hour"] = ((ti // 3600) % 24).astype(float)
    days = (ti // 86400).astype(int)
    F["dow"] = ((days + 3) % 7).astype(float)     # 1970-01-01 was a Thursday
    FW = {}
    for H in HOLDS:
        r = np.searchsorted(ts, ti + H * 3600, side="right")
        l = idx + 1
        valid = (r > l) & (ti + H * 3600 <= t1)
        mfe = np.full(m, np.nan)
        mae = np.full(m, np.nan)
        if valid.any():
            hi = wmax.q(l[valid], r[valid])
            lo = wmin.q(l[valid], r[valid])
            mfe[valid] = hi / pi[valid] - 1.0
            mae[valid] = lo / pi[valid] - 1.0
        FW[str(H)] = (mfe, mae)
    return dict(ts=ti, px=pi, idx=idx, F=F, FW=FW)


def load_coin_arrays(pair, t0, t1, db=None):
    path = str(db or pstore.DB)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    lo, hi = int(t0 * 1e6), int(t1 * 1e6)
    ts = np.fromiter((r[0] for r in con.execute(
        "SELECT ts_us FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
        "ORDER BY ts_us", (pair, lo, hi))), dtype=np.float64, count=-1)
    ts /= 1e6
    px = np.fromiter((r[0] for r in con.execute(
        "SELECT px FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
        "ORDER BY ts_us", (pair, lo, hi))), dtype=np.float64, count=-1)
    con.close()
    return ts, px


def study(db=None, t0s=T0, t1s=T1, name="round4_table.json"):
    t0, t1 = unix(t0s), unix(t1s)
    tsplit = t0 + 0.6 * (t1 - t0)
    store = {}
    for p in PAIRS:
        tt = time.time()
        ts, px = load_coin_arrays(p, t0, t1, db=db)
        st = coin_study(ts, px, t0, t1)
        store[p] = st
        print(f"  {p:<8} prints {len(ts):>9,} samples {len(st['ts']):>6,} "
              f"in {time.time()-tt:.0f}s", flush=True)
        del ts, px
    # concatenate
    allF = {f: [] for f in FEATS}
    allH = {str(H): ([], []) for H in HOLDS}
    allts = []
    for p in PAIRS:
        st = store[p]
        for f in FEATS:
            if f == "coin":
                allF[f].append(np.full(len(st["ts"]), PAIRS.index(p), float))
            else:
                allF[f].append(st["F"][f])
        for H in HOLDS:
            allH[str(H)][0].append(st["FW"][str(H)][0])
            allH[str(H)][1].append(st["FW"][str(H)][1])
        allts.append(st["ts"])
    F = {f: np.concatenate(v) for f, v in allF.items()}
    FW = {h: (np.concatenate(v[0]), np.concatenate(v[1]))
          for h, v in allH.items()}
    ts = np.concatenate(allts)
    first = ts < tsplit
    print(f"total samples {len(ts):,}, first 60% {first.sum():,}", flush=True)

    # bucket edges from the FIRST 60% only
    edges = {}
    for f in FEATS:
        if f in ("hour", "dow", "coin"):
            continue
        v = F[f][first]
        v = v[np.isfinite(v)]
        edges[f] = list(np.quantile(v, [0, 0.2, 0.4, 0.6, 0.8, 1.0]))
    rows = []
    for f in FEATS:
        if f == "coin":
            vals = F[f]
            bks = [(f"coin={PAIRS[i]}", vals == i) for i in range(len(PAIRS))]
        elif f == "hour":
            bks = [(f"hour {h:02d}", F[f] == h) for h in range(24)]
        elif f == "dow":
            names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
            bks = [(f"dow {names[d]}", F[f] == d) for d in range(7)]
        else:
            e = edges[f]
            vals = F[f]
            bks = [(f"{f} q{i+1} [{e[i]*100:+.2f},{e[i+1]*100:+.2f}]",
                    (vals >= e[i]) & (vals <= e[i + 1] if i == 4 else
                                      vals < e[i + 1]))
                   for i in range(5)]
        for label, mask in bks:
            mask = mask & np.isfinite(F[f])
            cnt = int(mask.sum())
            cnt1 = int((mask & first).sum())
            entry = dict(feat=f, bucket=label, n=cnt, n_first=cnt1, first={})
            for H in HOLDS:
                mfe, mae = FW[str(H)]
                ok = mask & np.isfinite(mfe) & np.isfinite(mae)
                if ok.any():
                    up = float(np.mean(mfe[ok]) - COST) * 100
                    fall = float(np.mean(-mae[ok])) * 100
                    entry[str(H)] = dict(up=up, fall=fall,
                                         ratio=up / fall if fall > 0 else None,
                                         n=int(ok.sum()))
                else:
                    entry[str(H)] = None
                ok1 = ok & first
                if ok1.any():
                    up = float(np.mean(mfe[ok1]) - COST) * 100
                    fall = float(np.mean(-mae[ok1])) * 100
                    entry["first"][str(H)] = dict(
                        up=up, fall=fall, ratio=up / fall if fall > 0 else None,
                        n=int(ok1.sum()))
                else:
                    entry["first"][str(H)] = None
            rows.append(entry)
    (OUT / name).write_text(json.dumps(
        dict(t0=t0s, t1=t1s,
             edges={k: [float(x) for x in v] for k, v in edges.items()},
             rows=rows), indent=1))
    print(f"\nrows {len(rows)}; feature buckets: {len(rows)}")
    # overall
    print("overall (every sample):")
    for H in HOLDS:
        mfe, mae = FW[str(H)]
        ok = np.isfinite(mfe) & np.isfinite(mae)
        up = float(np.mean(mfe[ok]) - COST) * 100
        fall = float(np.mean(-mae[ok])) * 100
        print(f"  H={H:>3}h n={ok.sum():>7,} mean up net {up:>+6.2f}% "
              f"mean fall {fall:>6.2f}% ratio {up/fall:.3f}")


def print_table():
    doc = json.loads((OUT / "round4_table.json").read_text())
    rows = doc["rows"]
    print(f"feature buckets: {len(rows)}")
    for H in ("1", "4", "12", "24", "48", "168"):
        cand = [r for r in rows if r.get(H) and r[H]["n"] >= 100]
        cand.sort(key=lambda r: -r[H]["ratio"])
        print(f"\n-- top 10 buckets at H={H}h (all samples) --")
        print(f"  {'bucket':<40}{'n':>8}{'up net%':>9}{'fall%':>8}{'ratio':>7}")
        for r in cand[:10]:
            x = r[H]
            print(f"  {r['feat']+' '+r['bucket'] if not r['bucket'].startswith(r['feat']) else r['bucket']:<40}"
                  f"{x['n']:>8,}{x['up']:>9.2f}{x['fall']:>8.2f}"
                  f"{x['ratio']:>7.3f}")
    print("\n-- top 25 buckets overall, any horizon (all samples, n>=100) --")
    allb = []
    for r in rows:
        for H in ("1", "4", "12", "24", "48", "168"):
            x = r.get(H)
            if x and x["n"] >= 100:
                allb.append((x["ratio"], H, r, x))
    allb.sort(key=lambda z: -z[0])
    print(f"  {'H':>4}{'bucket':<44}{'n':>8}{'up net%':>9}{'fall%':>8}{'ratio':>7}")
    for ratio, H, r, x in allb[:25]:
        lbl = r["bucket"] if r["bucket"].startswith(r["feat"]) \
            else r["feat"] + " " + r["bucket"]
        print(f"  {H:>4}{lbl[:44]:<44}{x['n']:>8,}{x['up']:>9.2f}"
              f"{x['fall']:>8.2f}{x['ratio']:>7.3f}")


def build_masks(F, edges):
    """feat -> list of (label, mask) built with the first-60% edges."""
    out = {}
    for f in FEATS:
        if f == "coin":
            out[f] = [(f"coin={PAIRS[i]}", F[f] == i) for i in range(len(PAIRS))]
        elif f == "hour":
            out[f] = [(f"hour {h:02d}", F[f] == h) for h in range(24)]
        elif f == "dow":
            names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
            out[f] = [(f"dow {names[d]}", F[f] == d) for d in range(7)]
        else:
            e = edges[f]
            v = F[f]
            out[f] = [(f"q{i+1} [{e[i]*100:+.2f},{e[i+1]*100:+.2f}]%",
                       (v >= e[i]) & (v <= e[i + 1] if i == 4
                                      else v < e[i + 1]))
                      for i in range(5)]
    return out


def rule():
    t0, t1 = unix(T0), unix(T1)
    tsplit = t0 + 0.6 * (t1 - t0)
    data = {}
    for p in PAIRS:
        ts, px = load_coin_arrays(p, t0, t1)
        st = coin_study(ts, px, t0, t1)
        st["ts_full"] = ts
        st["px_full"] = px
        data[p] = st
        print(f"  loaded {p:<8} samples {len(st['ts']):>6,}", flush=True)
    # concatenate for the bucket ranking (first 60% only)
    F = {}
    for f in FEATS:
        F[f] = np.concatenate([
            (np.full(len(data[p]["ts"]), PAIRS.index(p), float) if f == "coin"
             else data[p]["F"][f]) for p in PAIRS])
    ts_all = np.concatenate([data[p]["ts"] for p in PAIRS])
    first = ts_all < tsplit
    edges = {}
    for f in FEATS:
        if f in ("hour", "dow", "coin"):
            continue
        v = F[f][first]
        v = v[np.isfinite(v)]
        edges[f] = list(np.quantile(v, [0, 0.2, 0.4, 0.6, 0.8, 1.0]))
    masks = build_masks(F, edges)
    FW = {str(H): (np.concatenate([data[p]["FW"][str(H)][0] for p in PAIRS]),
                   np.concatenate([data[p]["FW"][str(H)][1] for p in PAIRS]))
          for H in HOLDS}
    # rank first-half buckets at each horizon (in-sample only)
    ranked = []
    for H in HOLDS:
        mfe, mae = FW[str(H)]
        for f in FEATS:
            for i, (label, mask) in enumerate(masks[f]):
                ok = mask & first & np.isfinite(F[f]) & np.isfinite(mfe) \
                    & np.isfinite(mae)
                n = int(ok.sum())
                if n < 100:
                    continue
                up = float(np.mean(mfe[ok]) - COST) * 100
                fall = float(np.mean(-mae[ok])) * 100
                ranked.append(dict(H=H, feat=f, idx=i, label=label, n=n,
                                   up=up, fall=fall,
                                   ratio=up / fall if fall > 0 else -1.0))
    ranked.sort(key=lambda r: -r["ratio"])
    print(f"\nfirst-60% buckets with 100+ prints: {len(ranked)}")
    print("top 12 by ratio (first 60% only):")
    for r in ranked[:12]:
        print(f"  H={r['H']:>3}h {r['feat']+' '+r['label']:<38} n={r['n']:>7,} "
              f"up {r['up']:>+6.2f}% fall {r['fall']:>6.2f}% ratio {r['ratio']:.3f}")
    top = ranked[0]
    H = top["H"]
    picked = []
    for r in ranked:
        if r["H"] != H or r["feat"] in [p["feat"] for p in picked]:
            continue
        picked.append(r)
        if len(picked) == 3:
            break
    print(f"\nrule horizon H={H}h; top three features:")
    for r in picked:
        print(f"  {r['feat']} {r['label']}  first-60% ratio {r['ratio']:.3f} "
              f"(up {r['up']:+.2f}% vs fall {r['fall']:.2f}%, n={r['n']:,})")

    def evaluate(k_of_3):
        tr = []
        for p in PAIRS:
            st = data[p]
            ts, px, idx = st["ts_full"], st["px_full"], st["idx"]
            conds = []
            for r in picked:
                feat = r["feat"]
                if feat == "coin":
                    want = r["label"].replace("coin=", "")
                    conds.append(np.full(len(st["ts"]), p == want))
                    continue
                vals = st["F"][feat]
                if feat == "hour":
                    conds.append(vals == float(r["label"].split()[-1]))
                elif feat == "dow":
                    names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
                    conds.append(vals == float(names.index(r["label"].split()[-1])))
                else:
                    e = edges[feat]
                    i = r["idx"]
                    conds.append((vals >= e[i]) &
                                 ((vals <= e[i + 1]) if i == 4
                                  else (vals < e[i + 1])))
            score = np.sum(np.stack(conds), axis=0)
            sig = np.nonzero(score >= k_of_3)[0]
            busy = 0.0
            for s in sig:
                i = int(idx[s])
                t_sig = float(ts[i])
                if t_sig < busy:
                    continue
                target = px[i] * (1 + PUSH / STAKE + pushsim.PUSH_BUFFER)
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
                stops = np.nonzero(path <= entry * (1.0 - 0.04))[0]
                if len(stops):
                    ex_i = e_i + 1 + int(stops[0])
                else:
                    ex_i = k_end - 1
                exit_px = float(px[ex_i])
                net = (exit_px / entry - 1.0) * STAKE - fees.round_trip() * STAKE
                tr.append(dict(pair=p, ts=t_sig, entry_ts=float(ts[e_i]),
                               exit_ts=float(ts[ex_i]), net=net,
                               run=float(path[:max(1, ex_i - e_i)].max() / entry - 1.0) if ex_i > e_i else 0.0))
                busy = float(ts[ex_i])
        tr.sort(key=lambda t: t["ts"])
        return tr

    for k in (3, 2):
        tr = evaluate(k)
        a = [t for t in tr if t["ts"] < tsplit]
        b = [t for t in tr if t["ts"] >= tsplit]
        print(f"\nrule: at least {k} of 3 conditions, push entry, 4% cap, "
              f"time exit {H}h")
        for nm, sub in (("first 60% (built here)", a),
                        ("last 40% (untouched)", b)):
            if not sub:
                print(f"  {nm:<24} no trades")
                continue
            nets = np.asarray([t["net"] for t in sub])
            wins = 100.0 * (nets > 0).mean()
            print(f"  {nm:<24}{len(nets):>5} trades  mean {nets.mean():+7.2f}  "
                  f"median {np.median(nets):+7.2f}  win {wins:5.1f}%  "
                  f"total {nets.sum():+8.2f}  worst {nets.min():+7.2f}")
        if k == 3 and len(b) < 30:
            print("  (too few last-40% trades at 3 of 3; trying 2 of 3)")
            continue
        (OUT / "round4_rule.json").write_text(json.dumps(
            dict(H=H, k=k, picked=picked,
                 n_first=len(a), n_last=len(b),
                 first_mean=float(np.mean([t['net'] for t in a])) if a else None,
                 last_mean=float(np.mean([t['net'] for t in b])) if b else None)))
        (OUT / "round4_rule_trades.json").write_text(json.dumps(tr))
        return
    (OUT / "round4_rule.json").write_text(json.dumps(
        dict(H=H, k=2, picked=picked,
             n_first=len(a), n_last=len(b))))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "study":
        study()
    elif cmd == "table":
        print_table()
    elif cmd == "rule":
        rule()
    else:
        print("usage: round4.py study|table|rule")
