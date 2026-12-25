"""Build the 8.7-month back-tape 1-minute bar cache for the contest simulator.

Source: prints_back.db (Kraken public prints, 13 coins, 1 Jan - 21 Sep 2026).
Dense minute grid starts 2026-01-01 00:00 UTC and has 263 full days
(1 Jan 00:00 -> 21 Sep 00:00, end exclusive).
Missing minutes are flat at the last close with volume 0 (no trade).

Output: race_bars_back.npz, same keys as race_bars.npz:
  {pair}_O/H/L/C/V/N/BV/SV/OK
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DB = ROOT / "prints_back.db"
OUT = ROOT / "race_bars_back.npz"
META = ROOT / "race_tape_back.json"
T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 9, 21, tzinfo=timezone.utc).timestamp())
DAYS = (END - T0) // 86400
T = DAYS * 1440
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]


def ready(con):
    """Return (ok, rows). Requires all 13 cursors done and bars reaching end."""
    cur = dict((r[0], r[1:]) for r in con.execute(
        "SELECT pair, next_ns, calls, done FROM pcursor"))
    out = []
    ok = True
    for p in COINS:
        n, lo, hi = con.execute(
            "SELECT count(*), min(ts_us), max(ts_us) FROM prints WHERE pair=?",
            (p,)).fetchone()
        c = cur.get(p)
        done = bool(c and c[2])
        # HYPEUSD has no Kraken prints before 28 Jan 2026 (late listing).
        # Accept it when the cursor is done and prints reach the end; mark
        # late starts in coverage instead of refusing the whole tape.
        reaches_end = bool(n and hi is not None
                           and hi >= (END - 86400) * 1_000_000)
        starts_at_open = bool(n and lo is not None
                              and lo <= (T0 + 86400) * 1_000_000)
        covers = bool(done and reaches_end)
        if not covers:
            ok = False
        out.append(dict(pair=p, rows=int(n or 0), first_us=lo, last_us=hi,
                        done=done, covers=covers,
                        starts_at_open=starts_at_open))
    return ok, out
    return ok, out


def build_coin(con, pair):
    o = np.full(T, np.nan, dtype=np.float64)
    h = np.full(T, np.nan, dtype=np.float64)
    lo = np.full(T, np.nan, dtype=np.float64)
    c = np.full(T, np.nan, dtype=np.float64)
    v = np.zeros(T, dtype=np.float64)
    n = np.zeros(T, dtype=np.float64)
    bv = np.zeros(T, dtype=np.float64)
    sv = np.zeros(T, dtype=np.float64)
    q = ("SELECT ts_us, px, vol, side FROM prints WHERE pair=? "
         "AND ts_us>=? AND ts_us<? ORDER BY ts_us")
    rows = 0
    for ch in pd.read_sql_query(
            q, con, params=(pair, T0 * 1_000_000, END * 1_000_000),
            chunksize=500_000):
        if len(ch) == 0:
            continue
        rows += len(ch)
        ts = ch["ts_us"].to_numpy(dtype=np.int64)
        px = ch["px"].to_numpy(dtype=np.float64)
        vol = ch["vol"].to_numpy(dtype=np.float64)
        side = ch["side"].astype(str).str.lower().str.startswith("b").to_numpy()
        m = ts // 60_000_000 - T0 // 60
        keep = (m >= 0) & (m < T)
        if not keep.all():
            px = px[keep]; vol = vol[keep]; side = side[keep]; m = m[keep]
        if len(m) == 0:
            continue
        bounds = np.r_[0, np.flatnonzero(m[1:] != m[:-1]) + 1, len(m)]
        starts = bounds[:-1]; ends = bounds[1:]
        u = m[starts]
        op = px[starts]; cl = px[ends - 1]
        hi = np.maximum.reduceat(px, starts)
        ll = np.minimum.reduceat(px, starts)
        vv = np.add.reduceat(vol, starts)
        bvv = np.add.reduceat(vol * side, starts)
        svv = np.add.reduceat(vol * (~side), starts)
        cc = (ends - starts).astype(np.float64)
        existing = ~np.isnan(o[u])
        if existing.any():
            idx = u[existing]
            h[idx] = np.maximum(h[idx], hi[existing])
            lo[idx] = np.minimum(lo[idx], ll[existing])
            c[idx] = cl[existing]
            v[idx] += vv[existing]
            n[idx] += cc[existing]
            bv[idx] += bvv[existing]
            sv[idx] += svv[existing]
        fresh = ~existing
        if fresh.any():
            idx = u[fresh]
            o[idx] = op[fresh]; h[idx] = hi[fresh]; lo[idx] = ll[fresh]
            c[idx] = cl[fresh]; v[idx] = vv[fresh]; n[idx] = cc[fresh]
            bv[idx] = bvv[fresh]; sv[idx] = svv[fresh]
    valid = ~np.isnan(c)
    if not valid.any():
        raise RuntimeError(f"{pair}: no prints in back window")
    last = np.where(valid, np.arange(T), 0)
    np.maximum.accumulate(last, out=last)
    first_valid = int(np.argmax(valid))
    for arr in (o, h, lo, c):
        filled = arr[last].copy()
        if first_valid > 0:
            filled[:first_valid] = arr[first_valid]
        arr[:] = filled
    # Keep raw close on traded minutes (same as race_build.py).
    c[valid] = c[valid]
    out = {
        f"{pair}_O": o.astype(np.float32),
        f"{pair}_H": h.astype(np.float32),
        f"{pair}_L": lo.astype(np.float32),
        f"{pair}_C": c.astype(np.float32),
        f"{pair}_V": v.astype(np.float32),
        f"{pair}_N": n.astype(np.float32),
        f"{pair}_BV": bv.astype(np.float32),
        f"{pair}_SV": sv.astype(np.float32),
        f"{pair}_OK": valid,
    }
    info = dict(
        rows=rows,
        bars=int(valid.sum()),
        first=int(np.argmax(valid)),
        last=int(T - 1 - np.argmax(valid[::-1])),
        first_utc=datetime.fromtimestamp(
            T0 + int(np.argmax(valid)) * 60, timezone.utc).isoformat(),
        last_utc=datetime.fromtimestamp(
            T0 + int(T - 1 - np.argmax(valid[::-1])) * 60,
            timezone.utc).isoformat(),
    )
    return out, info


def _build_one(pair):
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True,
                          timeout=60)
    con.execute("PRAGMA query_only=ON")
    try:
        data, info = build_coin(con, pair)
    finally:
        con.close()
    return pair, data, info


def main():
    if not DB.exists():
        print(f"NOT READY: {DB} does not exist", flush=True)
        return 1
    t_start = time.time()
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True,
                          timeout=60)
    con.execute("PRAGMA query_only=ON")
    ok, rows = ready(con)
    print(f"back tape source rows={sum(r['rows'] for r in rows):,} "
          f"cursors_ok={ok}", flush=True)
    if not ok:
        print("NOT READY: back collector not complete on all 13 coins; "
              "refusing to write race_bars_back.npz", flush=True)
        for r in rows:
            print(f"  {r['pair']:<9} rows {r['rows']:>10,} "
                  f"done {int(r['done'])} covers {int(r['covers'])}", flush=True)
        con.close()
        return 1
    con.close()
    out = {}
    coverage = {}
    from concurrent.futures import ProcessPoolExecutor, as_completed
    workers = 3
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_build_one, p): p for p in COINS}
        for fut in as_completed(futs):
            t = time.time()
            p, data, info = fut.result()
            out.update(data)
            coverage[p] = info
            print(f"{p:<9} rows={info['rows']:>10,} bars={info['bars']:>7,} "
                  f"first={info['first_utc'][:16]} last={info['last_utc'][:16]} "
                  f"[{time.time()-t:.1f}s]", flush=True)
    np.savez(OUT, **out)
    overlap_start = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp())
    unseen_days = (overlap_start - T0) // 86400
    meta = dict(
        file=OUT.name,
        source=DB.name,
        t0=T0,
        t0_iso=datetime.fromtimestamp(T0, timezone.utc).isoformat(),
        end=END,
        end_iso=datetime.fromtimestamp(END, timezone.utc).isoformat(),
        days=DAYS,
        minutes=T,
        coins=COINS,
        coin_count=len(COINS),
        start_days=DAYS,
        overlap_with_front_start=T0 + unseen_days * 86400,
        overlap_with_front_iso=datetime.fromtimestamp(
            overlap_start, timezone.utc).isoformat(),
        overlap_days=DAYS - unseen_days,
        unseen_days=unseen_days,
        unseen_start_days=unseen_days,
        coverage=coverage,
    )
    META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name} in {time.time()-t_start:.1f}s: "
          f"{DAYS} days, {len(COINS)} coins, {DAYS} start days", flush=True)
    print(f"unseen slice 1 Jan - 12 Aug: {unseen_days} days / start days; "
          f"overlap with front tape 13 Aug - 21 Sep: {DAYS-unseen_days} days",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
