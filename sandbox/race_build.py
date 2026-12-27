"""Build the four-month 1-minute bar cache for the Round 12 race.

Source: sandbox.db -> ohlcv1m (13 coins, built from prints, Aug 13 - Dec 14).
Dense minute grid starts 2026-08-13 00:00 UTC and has 123 full days.
Missing minutes are flat at the last close with volume 0 (no trade).
"""
import json
import sqlite3
import time
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
DB = OUT / "sandbox.db"
T0 = 1786579200  # 2026-08-13 00:00:00 UTC
DAYS = 123
T = DAYS * 1440
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]


def main():
    t_start = time.time()
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    out = {}
    depth = {}
    for p in COINS:
        rows = con.execute(
            "SELECT ts, open, high, low, close, volume, trade_count, "
            "buy_volume, sell_volume FROM ohlcv1m WHERE pair=? AND ts>=? "
            "AND ts<? ORDER BY ts", (p, T0, T0 + T * 60)).fetchall()
        a = np.array(rows, dtype=np.float64)
        idx = ((a[:, 0].astype(np.int64) - T0) // 60).astype(np.int64)
        ok = (idx >= 0) & (idx < T)
        a, idx = a[ok], idx[ok]
        o = np.full(T, np.nan); h = np.full(T, np.nan)
        l = np.full(T, np.nan); c = np.full(T, np.nan)
        v = np.zeros(T); n = np.zeros(T); bv = np.zeros(T); sv = np.zeros(T)
        o[idx] = a[:, 1]; h[idx] = a[:, 2]; l[idx] = a[:, 3]
        c[idx] = a[:, 4]; v[idx] = a[:, 5]; n[idx] = a[:, 6]
        bv[idx] = a[:, 7]; sv[idx] = a[:, 8]
        valid = ~np.isnan(c)
        # forward-fill close for missing minutes
        last = np.where(valid, np.arange(T), 0)
        np.maximum.accumulate(last, out=last)
        first_valid = int(np.argmax(valid))
        for arr in (o, h, l, c):
            filled = arr[last].copy()
            if first_valid > 0:
                filled[:first_valid] = arr[first_valid]
            arr[:] = filled
        # sanity: use raw close as final close
        c[valid] = a[:, 4]
        out[f"{p}_O"] = o.astype(np.float32)
        out[f"{p}_H"] = h.astype(np.float32)
        out[f"{p}_L"] = l.astype(np.float32)
        out[f"{p}_C"] = c.astype(np.float32)
        out[f"{p}_V"] = v.astype(np.float32)
        out[f"{p}_N"] = n.astype(np.float32)
        out[f"{p}_BV"] = bv.astype(np.float32)
        out[f"{p}_SV"] = sv.astype(np.float32)
        out[f"{p}_OK"] = valid
        usd = v * a[:, 4][np.searchsorted(idx, np.arange(T))] if False else None
        # depth on actual traded minutes: volume x close
        usd = v[valid] * c[valid]
        # trailing 15-min mean usd volume on the dense grid
        u = np.zeros(T); u[valid] = usd
        cs = np.concatenate([[0.0], np.cumsum(u)])
        avg15 = np.full(T, np.nan)
        avg15[14:] = (cs[15:] - cs[:-15]) / 15.0
        # spread proxy: median 1-minute high-low range in bp
        rng_bp = ((h[valid] - l[valid]) / c[valid]) * 1e4
        r = np.where(valid[1:], c[1:] / c[:-1] - 1.0, np.nan)
        # roll on consecutive minutes only
        consec = valid[1:] & valid[:-1]
        rr = r[consec]
        roll = 0.0
        if len(rr) > 10:
            cov = np.mean(rr[1:] * rr[:-1])
            roll = 2.0 * np.sqrt(max(0.0, -cov)) * 1e4
        depth[p] = dict(
            bars=int(valid.sum()), first=int(np.argmax(valid)),
            last=int(T - 1 - np.argmax(valid[::-1])),
            med_usd=float(np.median(usd)),
            p10_usd=float(np.percentile(usd, 10)),
            frac_min_usd_5k=float(np.mean(usd >= 5000)),
            frac_min_usd_25k=float(np.mean(usd >= 25000)),
            frac_min_usd_50k=float(np.mean(usd >= 50000)),
            frac_avg15_5k=float(np.nanmean(avg15 >= 5000)),
            frac_avg15_25k=float(np.nanmean(avg15 >= 25000)),
            med_range_bp=float(np.median(rng_bp)),
            roll_bp=float(roll),
        )
        print(f"{p} bars={int(valid.sum())} med=${np.median(usd):,.0f} "
              f"avg15>=25k={depth[p]['frac_avg15_25k']:.2f}", flush=True)
    con.close()
    np.savez(OUT / "race_bars.npz", **out)
    (OUT / "race_depth.json").write_text(json.dumps(
        dict(t0=T0, days=DAYS, minutes=T, coins=COINS, depth=depth), indent=1))
    print(f"wrote race_bars.npz in {time.time()-t_start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
