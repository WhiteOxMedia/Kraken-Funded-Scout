"""Round 11 stage 1 - coin matrix and coin-level shuffled control.

For every coin (13 rows) and every Round-10 entry family A..I (plus pooled),
using the Round-7 shape exit (168h, goal 2.0*r24, stop 1.0*r24, trail 0.5%
once in profit), all entries taken (risk switch off), cost 0.08% round trip:

  cell = number of family entries for that coin (variants pooled, duplicate
         entry prints removed), mean net, first-half and second-half mean
  signal mark = mean > 0 and first half > 0 and second half > 0 and n >= 30

Coin-level shuffled control: entry times shuffled inside the same coin and
same UTC day (same number of entries per coin-day), same exit, same split;
count how many cells pass the signal bar in each of RSHUF shuffled runs.

Usage: python round11_matrix.py
Writes: coin_matrix.json, logs/round11_matrix.log
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round10 as r10

PAIRS = r10.PAIRS
STAKE = r10.STAKE
FEE_USD = r10.FEE_USD
T0 = "2026-09-21"
T1 = "2026-11-30"
START = r10.unix(T0)
END = r10.unix(T1)
MID = (START + END) / 2.0
M0 = int(START // 60)
N = int(END // 60) - M0
MIN_E = START + r10.WARM
MAX_E = END - r10.MAX_H
RSHUF = 5
MONTHS = ["2026-09", "2026-10", "2026-11"]
FAM_ORDER = ["A lead-lag", "B contrarian", "C multi-bar thrust",
             "D breakout+volume", "E large-print flow",
             "F quiet before storm", "G time windows", "H spread jump",
             "I relative strength"]
FAM_CODE = {f: f[0] for f in FAM_ORDER}


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(HERE / "logs" / "round11_matrix.log", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_ts_px(pair):
    con = sqlite3.connect(f"file:{HERE / 'prints.db'}?mode=ro", uri=True)
    q = ("SELECT ts_us, px FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
         "ORDER BY ts_us")
    cur = con.execute(q, (pair, int(START * 1e6), int(END * 1e6)))
    tsl, pxl = [], []
    while True:
        rows = cur.fetchmany(250000)
        if not rows:
            break
        t, p = zip(*rows)
        tsl.append(np.asarray(t, dtype=np.int64))
        pxl.append(np.asarray(p, dtype=np.float64))
    con.close()
    return (np.concatenate(tsl).astype(np.float64) / 1e6,
            np.concatenate(pxl))


def eval_r7_fast(ts, px, H, L, M0, N, j, t_e, P, r24):
    """Round-7 shape on one entry, bar acceleration with print refinement."""
    sf = r24
    gf = 2.0 * r24
    trail = 0.005
    b_e = int(t_e // 60.0) - M0
    cutoff = t_e + r10.MAX_H
    bnd = int(np.searchsorted(ts, (M0 + b_e + 1) * 60.0, side="left"))
    seg_start = j + 1
    seg_end = min(bnd, len(ts))
    b_floor = int(cutoff // 60.0) - M0
    if cutoff % 60.0 == 0.0:
        b_last = b_floor - 1
    else:
        b_last = b_floor
    b_last = min(b_last, N - 1)
    b0 = b_e + 1
    b1 = b_last + 1
    if b1 > b0:
        Ph = H[b0:b1] / P - 1.0
        Pl = L[b0:b1] / P - 1.0
    else:
        Ph = np.empty(0)
        Pl = np.empty(0)
    k_end = int(np.searchsorted(ts, cutoff, side="right")) - 1
    if k_end < j:
        k_end = j
    r_time = float(px[k_end]) / P - 1.0
    # prints in the entry minute after entry
    ph = 0.0
    for k in range(seg_start, seg_end):
        r = float(px[k]) / P - 1.0
        if ph <= 0.0:
            lvl = -sf
        else:
            lvl = max(-sf, (1.0 + ph) * (1.0 - trail) - 1.0)
        if r <= lvl:
            return r * STAKE - FEE_USD, float(ts[k])
        if r >= gf:
            return r * STAKE - FEE_USD, float(ts[k])
        if r > ph:
            ph = r
    m = len(Ph)
    if m == 0:
        return r_time * STAKE - FEE_USD, float(ts[k_end])
    lim = int(np.searchsorted(ts, cutoff, side="right"))
    ph_prev = np.empty(m, dtype=np.float64)
    ph_prev[0] = ph
    if m > 1:
        ph_prev[1:] = np.maximum.accumulate(np.maximum(ph, Ph[:-1]))
    lvl_prev = np.where(ph_prev > 0.0,
                        np.maximum(-sf, (1.0 + ph_prev) * (1.0 - trail) - 1.0),
                        -sf)
    hitA = Pl <= lvl_prev
    newh = Ph > ph_prev
    lvl_new = np.where(Ph > 0.0,
                       np.maximum(-sf, (1.0 + Ph) * (1.0 - trail) - 1.0),
                       lvl_prev)
    hitB = newh & (Ph > 0.0) & (Pl <= lvl_new)
    hit = hitA | hitB | (Ph >= gf)
    if hit.any():
        for ii in np.nonzero(hit)[0]:
            bb = b0 + int(ii)
            a = int(np.searchsorted(ts, (M0 + bb) * 60.0, side="left"))
            c = int(np.searchsorted(ts, (M0 + bb + 1) * 60.0, side="left"))
            if c > lim:
                c = lim
            ph2 = float(ph_prev[ii])
            for k in range(a, c):
                r = float(px[k]) / P - 1.0
                if ph2 <= 0.0:
                    lvl = -sf
                else:
                    lvl = max(-sf, (1.0 + ph2) * (1.0 - trail) - 1.0)
                if r <= lvl:
                    return r * STAKE - FEE_USD, float(ts[k])
                if r >= gf:
                    return r * STAKE - FEE_USD, float(ts[k])
                if r > ph2:
                    ph2 = r
    return r_time * STAKE - FEE_USD, float(ts[k_end])


def cell_stats(trades, months=MONTHS):
    if not trades:
        return dict(n=0, mean=None, med=None, total=0.0, win=None,
                    h1_n=0, h1_mean=None, h2_n=0, h2_mean=None,
                    months={m: dict(n=0, mean=None) for m in months},
                    worst=None, best=None, signal=False,
                    all_months_pos=False)
    te = np.asarray([t[1] for t in trades], dtype=float)
    net = np.asarray([t[3] for t in trades], dtype=float)
    h1 = net[te < MID]
    h2 = net[te >= MID]
    h1m = round(float(h1.mean()), 3) if len(h1) else None
    h2m = round(float(h2.mean()), 3) if len(h2) else None
    mon = np.asarray([datetime.fromtimestamp(x, timezone.utc).strftime("%Y-%m")
                      for x in te])
    mm = {}
    for m in months:
        v = net[mon == m]
        mm[m] = dict(n=int(len(v)),
                     mean=round(float(v.mean()), 3) if len(v) else None)
    mean = round(float(net.mean()), 3)
    sig = bool(len(net) >= 30 and mean > 0 and h1m is not None and h1m > 0
               and h2m is not None and h2m > 0)
    allm = bool(all(mm[m]["mean"] is not None and mm[m]["mean"] > 0
                    for m in months))
    return dict(n=int(len(net)), mean=mean,
                med=round(float(np.median(net)), 2),
                total=round(float(net.sum()), 2),
                win=round(100.0 * float((net > 0).mean()), 1),
                h1_n=int(len(h1)), h1_mean=h1m,
                h2_n=int(len(h2)), h2_mean=h2m,
                months=mm, worst=round(float(net.min()), 2),
                best=round(float(net.max()), 2), signal=sig,
                all_months_pos=allm)


def pooled_stats(trades):
    st = cell_stats(trades)
    if not trades:
        st.update(loo_min_mean=None, loo_min_pair=None, loo_pos=0)
        return st
    pairs = [t[0] for t in trades]
    net = np.asarray([t[3] for t in trades], dtype=float)
    loo = []
    for p in PAIRS:
        m = np.asarray([x == p for x in pairs])
        if (~m).sum() > 0:
            loo.append((float(net[~m].mean()), p))
    if loo:
        st["loo_min_mean"] = round(min(loo)[0], 3)
        st["loo_min_pair"] = min(loo)[1]
        st["loo_pos"] = int(sum(1 for x, _ in loo if x > 0))
    else:
        st.update(loo_min_mean=None, loo_min_pair=None, loo_pos=0)
    return st


def main():
    tt0 = time.time()
    (HERE / "logs").mkdir(exist_ok=True)
    log("stage 1 start: coin matrix (round-7 shape) + coin-level shuffle")
    EV = r10.entry_variants()
    fam_variants = {f: [v["id"] for v in EV if v["family"] == f]
                    for f in FAM_ORDER}
    ez = np.load(HERE / "round10_results_entries.npz")
    z = np.load(HERE / "round10_cache.npz")
    # unique entries per coin per family (dedupe by entry print index)
    fam_entries = {p: {f: [] for f in FAM_ORDER} for p in PAIRS}
    for p in PAIRS:
        for f in FAM_ORDER:
            seen = {}
            for vid in fam_variants[f]:
                key = f"{vid}|{p}"
                if key not in ez.files:
                    continue
                arr = ez[key]
                for row in arr:
                    j = int(round(row[0]))
                    if j not in seen:
                        seen[j] = (j, float(row[1]), float(row[2]))
            fam_entries[p][f] = sorted(seen.values(), key=lambda x: x[1])
    real_trades = {p: {f: [] for f in FAM_ORDER} for p in PAIRS}
    shuf_counts = {p: [] for p in PAIRS}      # per rep, count of passing cells
    coin_shuf_trades = {}                     # p -> [rep][f] -> trades
    for p in PAIRS:
        ct = time.time()
        ts, px = load_ts_px(p)
        bars_raw = {k: z[f"{p}|bar|{k}"] for k in ("H", "L", "C")}
        H = bars_raw["H"].astype(np.float64)
        L = bars_raw["L"].astype(np.float64)
        feats = r10.prep_features({**bars_raw, "O": z[f"{p}|bar|O"],
                                   "V": z[f"{p}|bar|V"],
                                   "CNT": z[f"{p}|bar|CNT"]})
        # eligible print indices per UTC day inside entry window
        day_of_print = (ts // 86400.0).astype(np.int64)
        ud, st, ct_arr = np.unique(day_of_print, return_index=True,
                                   return_counts=True)
        day_prints = {}
        for dd, a, c in zip(ud, st, ct_arr):
            lo = int(np.searchsorted(ts, max(MIN_E, dd * 86400.0), side="left"))
            hi = int(np.searchsorted(ts, min(MAX_E + 1.0, (dd + 1) * 86400.0),
                                     side="right"))
            if hi > lo:
                day_prints[int(dd)] = (lo, hi)

        def r24_of(t_e, P):
            b_e = int(t_e // 60.0) - M0
            hi = feats["hi24"][b_e]
            lo = feats["lo24"][b_e]
            if not np.isfinite(hi):
                hi = P
            if not np.isfinite(lo):
                lo = P
            hi = max(hi, P)
            lo = min(lo, P)
            return max((hi - lo) / P, 1e-9)

        # real entries
        for f in FAM_ORDER:
            tr = real_trades[p][f]
            for (j, t_e, P) in fam_entries[p][f]:
                r24 = r24_of(t_e, P)
                net, ex_ts = eval_r7_fast(ts, px, H, L, M0, N, j, t_e, P, r24)
                tr.append((p, t_e, ex_ts, net))
        # per-coin shuffle
        coin_reps = []
        reps_data = []
        for rep in range(RSHUF):
            rep_trades = {f: [] for f in FAM_ORDER}
            for f in FAM_ORDER:
                ent = fam_entries[p][f]
                if not ent:
                    continue
                orig_t = np.asarray([x[1] for x in ent])
                odays = (orig_t // 86400.0).astype(np.int64)
                groups = {}
                for i, dd in enumerate(odays):
                    groups.setdefault(int(dd), []).append(i)
                rs = np.random.default_rng(20261115 + 1000 * rep
                                           + 17 * PAIRS.index(p)
                                           + 31 * FAM_ORDER.index(f))
                for dd, idxs in groups.items():
                    if int(dd) not in day_prints:
                        continue
                    lo, hi = day_prints[int(dd)]
                    m = len(idxs)
                    if hi - lo >= m:
                        sel = rs.choice(np.arange(lo, hi), size=m,
                                        replace=False)
                    else:
                        sel = rs.choice(np.arange(lo, hi), size=m, replace=True)
                    for jj in np.sort(sel):
                        j = int(jj)
                        t_e = float(ts[j])
                        P = float(px[j])
                        r24 = r24_of(t_e, P)
                        net, ex_ts = eval_r7_fast(ts, px, H, L, M0, N, j,
                                                  t_e, P, r24)
                        rep_trades[f].append((p, t_e, ex_ts, net))
            npass = 0
            for f in FAM_ORDER:
                st = cell_stats(rep_trades[f])
                if st["signal"]:
                    npass += 1
            coin_reps.append(npass)
            reps_data.append(rep_trades)
        shuf_counts[p] = coin_reps
        coin_shuf_trades[p] = reps_data
        log(f"  {p:<8} entries "
            + " ".join(f"{FAM_CODE[f]}:{len(fam_entries[p][f])}"
                       for f in FAM_ORDER)
            + f"  shuffle cells {coin_reps}  {time.time()-ct:.0f}s")
        del ts, px, feats, bars_raw, day_prints
    # matrix results
    cells = {p: {} for p in PAIRS}
    real_counts = {}
    for p in PAIRS:
        cnt = 0
        for f in FAM_ORDER:
            st = cell_stats(real_trades[p][f])
            cells[p][FAM_CODE[f]] = st
            if st["signal"]:
                cnt += 1
        real_counts[p] = cnt
    pooled = {}
    pooled_shuffle = {}
    for f in FAM_ORDER:
        tr = []
        for p in PAIRS:
            tr.extend(real_trades[p][f])
        st = pooled_stats(tr)
        reps = []
        for rep in range(RSHUF):
            rtr = []
            for p in PAIRS:
                rtr.extend(coin_shuf_trades[p][rep][f])
            rst = pooled_stats(rtr)
            reps.append(dict(n=rst["n"], mean=rst["mean"],
                             h1_mean=rst["h1_mean"],
                             h2_mean=rst["h2_mean"],
                             passes_bar=rst["signal"]))
        st["shuffle_passes_bar"] = int(sum(1 for r in reps
                                           if r["passes_bar"]))
        st["shuffle_reps"] = reps
        pooled[FAM_CODE[f]] = st
        pooled_shuffle[FAM_CODE[f]] = reps
    candidates = [p for p in PAIRS
                  if real_counts[p] >= 1
                  and real_counts[p] > max(shuf_counts[p])]
    out = dict(
        round=11, part="coin_matrix",
        t0=T0, t1=T1, mid_utc=MID,
        rule=dict(exit="1_r7 (168h, goal 2.0*r24, stop 1.0*r24, trail 0.5%)",
                  cost_rt=r10.FEE, fee_usd=FEE_USD,
                  entry="Round-10 accepted entries (push +$0.25 + 0.7% buffer, "
                        "60 min, one per coin per 24h, entry window 22 Sep - "
                        "23 Nov)",
                  pooling="family variants pooled, duplicate entry prints "
                          "removed",
                  signal_bar="mean > 0 and h1 > 0 and h2 > 0 and n >= 30",
                  shuffle="entry times shuffled inside same coin and UTC day, "
                          "same count per coin-day, 5 runs"),
        families=[FAM_CODE[f] for f in FAM_ORDER],
        family_names=FAM_ORDER,
        family_variants={FAM_CODE[f]: fam_variants[f] for f in FAM_ORDER},
        cells=cells, pooled=pooled,
        real_signal_cells={p: real_counts[p] for p in PAIRS},
        coin_shuffle_counts=shuf_counts,
        coin_shuffle_mean={p: round(float(np.mean(shuf_counts[p])), 2)
                           for p in PAIRS},
        pooled_shuffle=pooled_shuffle,
        candidates=candidates,
        totals=dict(coins=len(PAIRS), families=len(FAM_ORDER),
                    cells=len(PAIRS) * len(FAM_ORDER),
                    signal_cells=sum(real_counts.values()),
                    candidates=len(candidates)),
        seconds=round(time.time() - tt0, 0),
    )
    (HERE / "coin_matrix.json").write_text(json.dumps(out, indent=1))
    log(f"wrote coin_matrix.json ({out['seconds']}s): signal cells "
        f"{out['totals']['signal_cells']}, candidates {candidates}")
    # compact print
    print("\nCOIN MATRIX (round-7 shape; cell = n / mean / h1 / h2)")
    hdr = "coin     " + "".join(f"{FAM_CODE[f]:>18}" for f in FAM_ORDER) + "  real  shuf"
    print(hdr)
    for p in PAIRS:
        row = p[:-3].ljust(8)
        for f in FAM_ORDER:
            c = cells[p][FAM_CODE[f]]
            mark = "*" if c["signal"] else " "
            if c["n"]:
                row += f"{c['n']:>3}/{c['mean']:>+5.1f}/{c['h1_mean']:>+5.1f}/{c['h2_mean']:>+5.1f}{mark}"
            else:
                row += f"{'-':>18}"
        row += f"  {real_counts[p]:>2}  {shuf_counts[p]}"
        print(row)


if __name__ == "__main__":
    main()
