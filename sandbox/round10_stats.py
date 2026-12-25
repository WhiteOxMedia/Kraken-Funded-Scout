"""Quick descriptive stats for Round 10 thresholds (not P&L)."""
import sqlite3
import time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
z = np.load(HERE / "round10_cache.npz")


def get(p, k):
    return z[f"{p}|bar|{k}"]


print("coins stats (median across coins [min..max])")
rows = []
per = {}
for p in PAIRS:
    C = get(p, "C").astype(np.float64)
    H = get(p, "H").astype(np.float64)
    L = get(p, "L").astype(np.float64)
    V = get(p, "V").astype(np.float64)
    CNT = get(p, "CNT").astype(np.float64)
    r1 = np.zeros_like(C)
    r1[1:] = C[1:] / C[:-1] - 1.0
    def rk(k):
        x = np.zeros_like(C)
        x[k:] = C[k:] / C[:-k] - 1.0
        return x
    r3, r5, r15, r60 = rk(3), rk(5), rk(15), rk(60)
    has = CNT > 0
    rng1 = np.where(has, (H - L) / np.roll(C, 1), np.nan)
    rng1[0] = np.nan
    # 6h and 24h prior range via rolling max/min
    from collections import deque
    def roll(a, w, ismax):
        out = np.full(len(a), np.nan)
        dq = deque()
        for b in range(len(a)):
            while dq and dq[0] <= b - w:
                dq.popleft()
            if dq:
                out[b] = a[dq[0]]
            if not np.isnan(a[b]) and np.isfinite(a[b]):
                if ismax:
                    while dq and a[dq[-1]] <= a[b]:
                        dq.pop()
                else:
                    while dq and a[dq[-1]] >= a[b]:
                        dq.pop()
                dq.append(b)
        return out
    hi6 = roll(np.where(has, H, np.nan), 360, True)
    lo6 = roll(np.where(has, L, np.nan), 360, False)
    hi24 = roll(np.where(has, H, np.nan), 1440, True)
    lo24 = roll(np.where(has, L, np.nan), 1440, False)
    prevC = np.roll(C, 1)
    q6 = np.where(has & np.isfinite(hi6), (hi6 - lo6) / prevC, np.nan)
    q24 = np.where(has & np.isfinite(hi24), (hi24 - lo24) / prevC, np.nan)
    per[p] = dict(r1=r1, r3=r3, r5=r5, r15=r15, r60=r60, rng1=rng1,
                  q6=q6, q24=q24, V=V, CNT=CNT, has=has)
    rows.append(dict(
        p=p, n=int(has.sum()),
        r1_sd=np.nanstd(r1[has]) * 100,
        r1_p01=np.nanpercentile(r1[has], 1) * 100,
        r1_p99=np.nanpercentile(r1[has], 99) * 100,
        r3_lt_m1=np.nansum(r3 < -0.01), r3_gt_1=np.nansum(r3 > 0.01),
        r5_lt_m15=np.nansum(r5 < -0.015), r5_gt_15=np.nansum(r5 > 0.015),
        r15_lt_m3=np.nansum(r15 < -0.03), r15_gt_3=np.nansum(r15 > 0.03),
        rng1_med=np.nanmedian(rng1[has]) * 100,
        rng1_p90=np.nanpercentile(rng1[has], 90) * 100,
        q6_med=np.nanmedian(q6[has]) * 100,
        q6_p25=np.nanpercentile(q6[has], 25) * 100,
        q6_p10=np.nanpercentile(q6[has], 10) * 100,
        q24_med=np.nanmedian(q24[has]) * 100,
        q24_p25=np.nanpercentile(q24[has], 25) * 100,
        q24_p10=np.nanpercentile(q24[has], 10) * 100,
        V_med=np.nanmedian(V[has]),
        CNT_med=np.nanmedian(CNT[has]),
    ))
for r in rows:
    print(f"  {r['p']:<8} min {r['n']:>6} r1sd {r['r1_sd']:.3f}% "
          f"q6 med/p10 {r['q6_med']:.2f}/{r['q6_p10']:.2f}% "
          f"q24 med/p10 {r['q24_med']:.2f}/{r['q24_p10']:.2f}% "
          f"r1rng med {r['rng1_med']:.2f}% p90 {r['rng1_p90']:.2f}% "
          f"Vmed {r['V_med']:.0f} CNTmed {r['CNT_med']:.0f}")

print("\naggregate counts over all 13 coins:")
for nm in ("r1", "r3", "r5", "r15"):
    vals = np.concatenate([np.abs(per[p][nm][per[p]["has"]]) for p in PAIRS])
    print(f"  |{nm}| pct 90/95/99/99.9: " +
          " ".join(f"{np.percentile(vals,q)*100:.3f}%" for q in (90, 95, 99, 99.9)))
for nm, levs in (("r1", (-0.01, -0.02)), ("r3", (-0.015, -0.03)),
                 ("r5", (-0.015, -0.03)), ("r15", (-0.03, -0.05))):
    cnts = []
    for lv in levs:
        c = sum(int(np.nansum(per[p][nm][per[p]["has"]] <= lv)) for p in PAIRS)
        cnts.append(f"<= {lv*100:.1f}%: {c}")
    print(f"  {nm} falls " + ", ".join(cnts))
for nm, levs in (("r3", (0.005, 0.01)), ("r5", (0.008, 0.015)),
                 ("r15", (0.015, 0.025))):
    cnts = []
    for lv in levs:
        c = sum(int(np.nansum(per[p][nm][per[p]["has"]] >= lv)) for p in PAIRS)
        cnts.append(f">= {lv*100:.1f}%: {c}")
    print(f"  {nm} rises " + ", ".join(cnts))
for nm in ("q6", "q24"):
    vals = np.concatenate([per[p][nm][per[p]["has"]] for p in PAIRS])
    vals = vals[np.isfinite(vals)]
    print(f"  {nm} pct 5/10/25/50: " +
          " ".join(f"{np.percentile(vals,q)*100:.2f}%" for q in (5, 10, 25, 50)))

print("\nprint-size ratios vs previous-day median (sample coins):")
con = sqlite3.connect(f"file:{HERE/'prints.db'}?mode=ro", uri=True)
for p, lim in (("SOLUSD", 2153866), ("HYPEUSD", 950098), ("BTCUSD", 1000000)):
    q = ("SELECT ts_us, vol, side FROM prints WHERE pair=? ORDER BY ts_us LIMIT ?")
    cur = con.execute(q, (p, lim))
    tsl, vl, bl = [], [], []
    while True:
        rows_ = cur.fetchmany(200000)
        if not rows_:
            break
        t, v, s = zip(*rows_)
        tsl.append(np.asarray(t, dtype=np.float64) / 1e6)
        vl.append(np.asarray(v, dtype=np.float64))
        bl.append(np.fromiter((x == "b" for x in s), dtype=bool, count=len(s)))
    ts = np.concatenate(tsl); vol = np.concatenate(vl); b = np.concatenate(bl)
    day = (ts // 86400).astype(np.int64)
    ud, st, ct = np.unique(day, return_index=True, return_counts=True)
    meds = {int(d): float(np.median(vol[a:a+c])) for d, a, c in zip(ud, st, ct)}
    keys = np.asarray(sorted(meds)); mv = np.asarray([meds[int(k)] for k in keys])
    idx = np.searchsorted(keys, day - 1)
    val = (idx < len(keys)) & (keys[np.clip(idx, 0, len(keys)-1)] == day - 1)
    prev = np.full(len(vol), np.nan); prev[val] = mv[idx[val]]
    rat = vol / prev
    rat = rat[np.isfinite(rat)]
    qs = np.percentile(rat, [50, 75, 90, 95, 99, 99.9, 99.99])
    print(f"  {p:<8} n {len(rat):,} ratio pct 50/75/90/95/99/99.9/99.99: "
          + " ".join(f"{x:.1f}" for x in qs))
    for thr in (10, 20, 50, 100, 200, 500):
        print(f"      >= {thr}x: {int((rat>=thr).sum()):,}", end="")
    print()
con.close()
