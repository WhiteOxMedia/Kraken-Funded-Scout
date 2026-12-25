"""Round 9 - the three registered rows on the back tape (1 Jan - 21 Sep 2026).

Run ONLY by the second waiter after logs/chain_back.done appears (the back
tape whole). This script refuses to run on a partial tape: it checks
harmony_back.ready() first and exits 1 if the tape is not whole.

Shape for every row (Round-7 winner): T=168h time stop, goal 2.0 * the
coin's 24h range, stop 1.0 * the 24h range, trail 0.5% below the running high
once in profit. Prints only, push accounting, Funded cost 0.08% round trip.

Three rows:
  control        all pushes taken (168h slot per coin)
  wick1_pull0.3  push after a spike of >=1% within 60 min and push price at
                 least 0.3% below that spike high (the Round-8 direction row)
  loss_wait_2h   one trade open at a time across all coins, wait 2h after a
                 loss before the next entry, enter at once after a win

Usage:  python entry_back.py 0|1|2      (start shift in days)
Writes: entry_back_s{shift}.json
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import harmony as hy        # noqa: E402
import harmony_back as hb   # noqa: E402
import round4 as r4         # noqa: E402

T = 168
GM, SM, TR = 2.0, 1.0, 0.005
STAKE = hy.STAKE
FEE_USD = hy.FEE * STAKE
PAIRS = hy.PAIRS


def shape_trade(e):
    r = e["r"]
    if len(r) == 0:
        return None
    rng = e["rng"]
    gf = GM * rng
    sf = SM * rng
    ph = np.maximum.accumulate(np.concatenate(([0.0], r[:-1])))
    tlvl = (1.0 + ph) * (1.0 - TR) - 1.0
    lvl = np.where(ph > 0.0, np.maximum(-sf, tlvl), -sf)
    hit_s = r <= lvl
    hit_g = r >= gf
    hit = hit_s | hit_g
    if hit.any():
        i = int(np.argmax(hit))
        rx = float(r[i])
        kind = "goal" if (hit_g[i] and not hit_s[i]) else "stop"
    else:
        i = len(r) - 1
        rx = float(r[i])
        kind = "time"
    return dict(net=rx * STAKE - FEE_USD, exit_ts=float(e["ts"][i]), kind=kind)


def summarize(trades, mid, months):
    if not trades:
        return dict(n=0, mean=None, med=None, total=0.0, win=None,
                    h1_n=0, h1_mean=None, h2_n=0, h2_mean=None,
                    months={}, worst=None)
    nets = np.asarray([t["net"] for t in trades], dtype=float)
    ts = np.asarray([t["ts0"] for t in trades], dtype=float)
    h1 = nets[ts < mid]
    h2 = nets[ts >= mid]
    mm = {}
    for m in months:
        v = nets[np.asarray([t["month"] == m for t in trades])]
        if len(v):
            mm[m] = dict(n=int(len(v)), mean=round(float(v.mean()), 2),
                         total=round(float(v.sum()), 2))
    return dict(n=int(len(nets)), mean=round(float(nets.mean()), 3),
                med=round(float(np.median(nets)), 2),
                total=round(float(nets.sum()), 2),
                win=round(100.0 * float((nets > 0).mean()), 1),
                h1_n=int(len(h1)),
                h1_mean=round(float(h1.mean()), 2) if len(h1) else None,
                h2_n=int(len(h2)),
                h2_mean=round(float(h2.mean()), 2) if len(h2) else None,
                months=mm,
                worst=round(float(nets.min()), 2))


def sequential(rows, wait_s):
    busy = -1e18
    cooldown = -1e18
    out = []
    for r in rows:
        if r["ts0"] < busy or r["ts0"] < cooldown:
            continue
        out.append(r)
        busy = r["exit_ts"]
        cooldown = (r["exit_ts"] + wait_s) if r["net"] <= 0 else r["exit_ts"]
    return out


def build(db, t0, t1):
    rows = []
    for p in PAIRS:
        ts, px = r4.load_coin_arrays(p, t0, t1, db=db)
        if len(ts) < 10:
            continue
        sigs = hy.rolling_high_idx(ts, px, 300)
        for e in hy.ladder_entries(ts, px, sigs, T, t0, t1):
            ts0 = e["ts0"]
            j = int(np.searchsorted(ts, ts0, side="left"))
            push_px = float(px[j])
            l24 = int(np.searchsorted(ts, ts0 - 86400.0, side="left"))
            rng = float((px[l24:j + 1].max() - px[l24:j + 1].min()) / push_px)
            e["rng"] = rng
            tr = shape_trade(e)
            if tr is None:
                continue
            l60 = int(np.searchsorted(ts, ts0 - 3600.0, side="left"))
            w = px[l60:j + 1]
            hi_i = l60 + int(np.argmax(w))
            hi = float(px[hi_i])
            lpre = int(np.searchsorted(ts, ts[hi_i] - 3600.0, side="left"))
            lo_spike = float(px[lpre:hi_i + 1].min())
            spike = hi / lo_spike - 1.0 if lo_spike > 0 else 0.0
            pull = 1.0 - push_px / hi if hi > 0 else 0.0
            rows.append(dict(
                pair=p, ts0=ts0, net=tr["net"], exit_ts=tr["exit_ts"],
                kind=tr["kind"],
                month=datetime.fromtimestamp(ts0, timezone.utc).strftime("%Y-%m"),
                wick=bool(spike >= 0.01 and pull >= 0.003)))
        del ts, px, sigs
    rows.sort(key=lambda x: x["ts0"])
    return rows


def main():
    shift = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    ok, rep = hb.ready()
    if not ok:
        print(f"NOT READY: back tape is partial ({rep}); refusing to run")
        return 1
    t0 = hy.unix("2026-01-01") + shift * 86400.0
    t1 = hy.unix("2026-09-21")
    t0s = datetime.fromtimestamp(t0, timezone.utc).strftime("%Y-%m-%d")
    db = str(HERE / "prints_back.db")
    mid = (t0 + t1) / 2.0
    tt = time.time()
    rows = build(db, t0, t1)
    months = sorted(set(r["month"] for r in rows))
    rows_by = {r["ts0"]: r for r in rows}
    out = {}
    sets = {
        "control": rows,
        "wick1_pull0.3": [r for r in rows if r["wick"]],
        "loss_wait_2h": sequential(rows, 7200.0),
    }
    for name, tr in sets.items():
        st = summarize(tr, mid, months)
        out[name] = st
        print(f"  {name:<14} n {st['n']:>4} mean "
              f"{st['mean'] if st['mean'] is None else format(st['mean'], '+.2f')} "
              f"med {st['med']} h1 {st['h1_mean']} h2 {st['h2_mean']}",
              flush=True)
    out_doc = dict(shift=shift, t0=t0s, t1="2026-09-21", mid_utc=mid,
                   seconds=round(time.time() - tt, 1),
                   entries=len(rows), rows=out)
    (HERE / f"entry_back_s{shift}.json").write_text(json.dumps(out_doc, indent=1))
    print(f"wrote entry_back_s{shift}.json ({out_doc['seconds']}s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
