"""Round 10 - pass 1: cache 1-minute bars, ladder pushes and large-print signals.

Reads the front print tape (prints.db, 21 Sep - 30 Nov 2026) one coin at a
time and writes sandbox/round10_cache.npz with, per coin:

  bars:  open, high, low, close, usd_vol, count, buy_usd, sell_usd
         dense UTC minute grid from 2026-09-21 00:00 to 2026-11-30 00:00
         (empty bars: high = -inf, low = +inf, close = last price carried)
  ev:    ladder push events (5-min rolling high on prints, push at
         signal * (1 + 0.25/1000 + 0.0007) within 60 min, deduped 300 s)
  LPE:   large-print signals from the print tape (size vs the previous UTC
         day's median print size): E1 big buy print 10x, E2 big buy print
         20x, E3 run of 3 consecutive 5x buy prints within 120 s,
         E4 big sell print 10x.

Usage:  python round10_bars.py
Writes: round10_cache.npz, logs/round10_bars.log
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DB = str(HERE / "prints.db")
CACHE = HERE / "round10_cache.npz"
LOG = HERE / "logs" / "round10_bars.log"
PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
T0 = "2026-09-21"
T1 = "2026-11-30"


def unix(s):
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


START = unix(T0)
END = unix(T1)
M0 = int(START // 60)
N = int(END // 60) - M0
PUSH_ADD = 0.25 / 1000.0 + 0.0007


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_prints(pair):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = ("SELECT ts_us, px, vol, side FROM prints WHERE pair=? "
         "AND ts_us>=? AND ts_us<? ORDER BY ts_us")
    cur = con.execute(q, (pair, int(START * 1e6), int(END * 1e6)))
    tsl, pxl, voll, sbl = [], [], [], []
    while True:
        rows = cur.fetchmany(200000)
        if not rows:
            break
        t, p, v, s = zip(*rows)
        tsl.append(np.asarray(t, dtype=np.int64))
        pxl.append(np.asarray(p, dtype=np.float64))
        voll.append(np.asarray(v, dtype=np.float64))
        sbl.append(np.fromiter((x == "b" for x in s), dtype=bool, count=len(s)))
    con.close()
    ts = np.concatenate(tsl).astype(np.float64) / 1e6
    px = np.concatenate(pxl)
    vol = np.concatenate(voll)
    sb = np.concatenate(sbl)
    return ts, px, vol, sb


def build_bars(ts, px, vol, sb):
    m = (ts // 60.0).astype(np.int64) - M0
    ok = (m >= 0) & (m < N)
    m, px, vol, sb = m[ok], px[ok], vol[ok], sb[ok]
    umi, starts, counts = np.unique(m, return_index=True, return_counts=True)
    usd = vol * px
    o = px[starts]
    c = px[starts + counts - 1]
    hi = np.maximum.reduceat(px, starts)
    lo = np.minimum.reduceat(px, starts)
    s_usd = np.add.reduceat(usd, starts)
    b_usd = np.add.reduceat(np.where(sb, usd, 0.0), starts)
    s_sell = s_usd - b_usd
    O = np.full(N, np.nan)
    H = np.full(N, -np.inf)
    L = np.full(N, np.inf)
    C = np.full(N, np.nan)
    V = np.zeros(N, dtype=np.float32)
    CNT = np.zeros(N, dtype=np.float32)
    BUY = np.zeros(N, dtype=np.float32)
    SELL = np.zeros(N, dtype=np.float32)
    O[umi] = o
    H[umi] = hi
    L[umi] = lo
    C[umi] = c
    V[umi] = s_usd
    CNT[umi] = counts
    BUY[umi] = b_usd
    SELL[umi] = s_sell
    has = ~np.isnan(C)
    if has.any():
        first = int(np.argmax(has))
        if first > 0:
            C[:first] = C[first]
        idx = np.where(has, np.arange(N), 0)
        C = C[np.maximum.accumulate(idx)]
    return dict(O=O, H=H, L=L, C=C, V=V, CNT=CNT, BUY=BUY, SELL=SELL)


def rolling_high_idx(ts, px, win):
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


def ladder_push_events(ts, px, t0, t1):
    sigs = rolling_high_idx(ts, px, 300)
    ev_t, ev_p = [], []
    for i in sigs:
        t_i = ts[i]
        if t_i < t0:
            continue
        p_i = px[i]
        j0 = i + 1
        j1 = int(np.searchsorted(ts, t_i + 3600.0, side="right"))
        if j1 <= j0:
            continue
        target = p_i * (1.0 + PUSH_ADD)
        seg = px[j0:j1]
        hit = seg >= target
        if not hit.any():
            continue
        j = j0 + int(np.argmax(hit))
        t_hit = float(ts[j])
        if t_hit >= t1:
            break
        if not ev_t or t_hit - ev_t[-1] >= 300.0:
            ev_t.append(t_hit)
            ev_p.append(float(px[j]))
    return np.asarray(ev_t, dtype=np.float64), np.asarray(ev_p, dtype=np.float64)


def large_print_signals(ts, px, vol, sb):
    day = (ts // 86400.0).astype(np.int64)
    udays, starts, counts = np.unique(day, return_index=True, return_counts=True)
    meds = {}
    for d, a, c in zip(udays, starts, counts):
        meds[int(d)] = float(np.median(vol[a:a + c])) if c else np.nan
    keys = np.asarray(sorted(meds), dtype=np.int64)
    mvals = np.asarray([meds[int(k)] for k in keys], dtype=np.float64)
    idx = np.searchsorted(keys, day - 1)
    valid = (idx < len(keys)) & (keys[np.clip(idx, 0, len(keys) - 1)] == day - 1)
    prev = np.full(len(vol), np.nan)
    prev[valid] = mvals[idx[valid]]
    m10 = sb & (vol >= 10.0 * prev)
    m20 = sb & (vol >= 20.0 * prev)
    m5 = sb & (vol >= 5.0 * prev)
    msell = (~sb) & (vol >= 10.0 * prev)
    mrun = np.zeros(len(vol), dtype=bool)
    if len(vol) >= 3:
        a = m5[2:] & m5[1:-1] & m5[:-2]
        tt = (ts[2:] - ts[:-2]) <= 120.0
        mrun[2:] = a & tt
    out = {}
    for name, m in (("E1", m10), ("E2", m20), ("E3", mrun), ("E4", msell)):
        out[name] = (ts[m].astype(np.float64), px[m].astype(np.float64))
    return out


def main():
    LOG.parent.mkdir(exist_ok=True)
    log(f"pass 1 start: {len(PAIRS)} coins, {int((END-START)/86400)} days, {N} minutes")
    store = {}
    meta = {}
    for p in PAIRS:
        tt = time.time()
        ts, px, vol, sb = load_prints(p)
        if len(ts) < 100:
            log(f"  {p}: no prints")
            continue
        t_load = time.time() - tt
        bars = build_bars(ts, px, vol, sb)
        t_bars = time.time() - tt
        ev_t, ev_p = ladder_push_events(ts, px, START, END)
        t_ev = time.time() - tt
        lpe = large_print_signals(ts, px, vol, sb)
        t_lpe = time.time() - tt
        for k, v in bars.items():
            store[f"{p}|bar|{k}"] = v
        store[f"{p}|ev|t"] = ev_t
        store[f"{p}|ev|p"] = ev_p
        for nm, (a, b) in lpe.items():
            store[f"{p}|lpe|{nm}|t"] = a
            store[f"{p}|lpe|{nm}|p"] = b
        meta[p] = dict(prints=int(len(ts)), load_s=round(t_load, 1),
                       bars_s=round(t_bars, 1), ev_s=round(t_ev, 1),
                       lpe_s=round(t_lpe, 1), pushes=int(len(ev_t)),
                       lpe={nm: int(len(v[0])) for nm, v in lpe.items()})
        log(f"  {p:<8} prints {len(ts):>9,} load {t_load:5.0f}s bars {t_bars:5.0f}s "
            f"pushes {len(ev_t):>5,} E {meta[p]['lpe']} total {t_lpe:5.0f}s")
        del ts, px, vol, sb, bars, lpe
    np.savez(CACHE, **store)
    (HERE / "round10_cache_meta.json").write_text(json.dumps(meta, indent=1))
    log(f"pass 1 done: wrote {CACHE.name} ({CACHE.stat().st_size/1e6:.0f} MB)")


if __name__ == "__main__":
    main()
