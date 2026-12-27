"""Count candidate signal bars for threshold calibration (descriptive)."""
from collections import deque
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
z = np.load(HERE / "round10_cache.npz")
M0 = 1785542400 // 60  # unused
N = 100800


def get(p, k):
    return z[f"{p}|bar|{k}"].astype(np.float64)


def rolling_before(a, w, ismax):
    out = np.full(len(a), np.nan)
    dq = deque()
    for b in range(len(a)):
        while dq and dq[0] <= b - w:
            dq.popleft()
        if dq:
            out[b] = a[dq[0]]
        v = a[b]
        if np.isfinite(v):
            if ismax:
                while dq and a[dq[-1]] <= v:
                    dq.pop()
            else:
                while dq and a[dq[-1]] >= v:
                    dq.pop()
            dq.append(b)
    return out


tot = {}
for p in PAIRS:
    C = get(p, "C"); H = get(p, "H"); L = get(p, "L"); O = get(p, "O")
    V = get(p, "V"); CNT = get(p, "CNT")
    has = CNT > 0
    print(f"{p}: bars_with_prints {int(has.sum())}")
    r1 = np.zeros_like(C); r1[1:] = C[1:] / C[:-1] - 1
    r = {}
    for k in (3, 5, 15, 60):
        x = np.zeros_like(C); x[k:] = C[k:] / C[:-k] - 1; r[k] = x
    for nm, arr in (("r1", r1), ("r3", r[3]), ("r5", r[5]), ("r15", r[15])):
        for lv in (0.005, 0.007, 0.01, 0.015, 0.02, 0.03, 0.05):
            c = int(((arr <= -lv) & has).sum())
            if c:
                tot[f"B_{nm}_{lv}"] = tot.get(f"B_{nm}_{lv}", 0) + c
    # C thrust variants: counts
    for k, lvs in ((3, (0.5, 1.0)), (5, (0.8, 1.5)), (15, (1.5, 2.5))):
        maxr = np.full(N, -np.inf)
        for s in range(k):
            sh = np.full(N, -np.inf)
            if s == 0:
                sh = r1
            else:
                sh[s:] = r1[:-s]
            maxr = np.maximum(maxr, sh)
        for lv in lvs:
            c = int(((r[k] >= lv / 100.0) & (maxr < 0.02) & has).sum())
            tot[f"C_{k}_{lv}"] = tot.get(f"C_{k}_{lv}", 0) + c
    # D breakout
    hi24 = rolling_before(np.where(has, H, np.nan), 1440, True)
    medV = np.full(N, np.nan); medC = np.full(N, np.nan)
    from numpy.lib.stride_tricks import sliding_window_view
    Vs = np.where(has, V, np.nan); Cs = np.where(has, CNT, np.nan)
    vw = sliding_window_view(Vs, 20)
    cw = sliding_window_view(Cs, 20)
    m1 = np.nanmedian(vw, axis=1); m2 = np.nanmedian(cw, axis=1)
    medV[20:] = m1[:-1]; medC[20:] = m2[:-1]
    brk = has & np.isfinite(hi24) & (C > hi24)
    tot["D_size"] = tot.get("D_size", 0) + int((brk & (V > medV)).sum())
    tot["D_count"] = tot.get("D_count", 0) + int((brk & (CNT > medC)).sum())
    tot["breakout_raw"] = tot.get("breakout_raw", 0) + int(brk.sum())
    # F quiet + expansion
    lo6 = rolling_before(np.where(has, L, np.nan), 360, False)
    hi6 = rolling_before(np.where(has, H, np.nan), 360, True)
    lo24 = rolling_before(np.where(has, L, np.nan), 1440, False)
    prevC = np.roll(C, 1)
    rng1 = np.where(has, (H - L) / prevC, np.nan)
    cs = np.nancumsum(np.nan_to_num(rng1))
    csn = np.nancumsum(np.isfinite(rng1).astype(float))
    mean24 = np.full(N, np.nan)
    s0 = cs[1439:N-1] - np.concatenate(([0.0], cs))[0:N-1440]  # careful below
    # simple loop per bar is too slow; use cumulative arrays
    csum = np.concatenate(([0.0], np.cumsum(np.nan_to_num(rng1))))
    ccnt = np.concatenate(([0.0], np.cumsum(np.isfinite(rng1).astype(float))))
    b = np.arange(N)
    lo_idx = np.maximum(0, b - 1440)
    ssum = csum[b] - csum[lo_idx]
    scnt = ccnt[b] - ccnt[lo_idx]
    mean24 = np.where(scnt > 0, ssum / scnt, np.nan)
    expan = has & (rng1 >= 3.0 * mean24) & (C > O)
    first_exp = expan & np.concatenate(([False], ~expan[:-1]))
    q6 = np.where(has & np.isfinite(hi6), (hi6 - lo6) / prevC, np.nan)
    q24 = np.where(has & np.isfinite(hi24), (hi24 - lo24) / prevC, np.nan)
    for nm, q, lvs in (("q6", q6, (0.005, 0.007, 0.01)),
                       ("q12", q6, (0.0,)),
                       ("q24", q24, (0.015, 0.02, 0.03))):
        if nm == "q12":
            hi12 = rolling_before(np.where(has, H, np.nan), 720, True)
            lo12 = rolling_before(np.where(has, L, np.nan), 720, False)
            q = np.where(has & np.isfinite(hi12), (hi12 - lo12) / prevC, np.nan)
            lvs = (0.01, 0.015, 0.02)
        for lv in lvs:
            c = int((first_exp & (q <= lv)).sum())
            tot[f"F_{nm}_{lv}"] = tot.get(f"F_{nm}_{lv}", 0) + c
            c2 = int((expan & (q <= lv)).sum())
            tot[f"Fany_{nm}_{lv}"] = tot.get(f"Fany_{nm}_{lv}", 0) + c2
    # Roll spread jump counts (first jump)
    prod = r1 * np.roll(r1, 1)
    xs = np.concatenate(([0.0], np.cumsum(r1)))
    ps = np.concatenate(([0.0], np.cumsum(prod)))
    W = 60
    mean_r = np.zeros(N); mean_p = np.zeros(N)
    for t in range(W, N):
        mean_r[t] = (xs[t+1] - xs[t+1-W]) / W
        mean_p[t] = (ps[t+1] - ps[t+1-W]) / W
    cov = mean_p - mean_r * mean_r
    rs = 2.0 * np.sqrt(np.maximum(0.0, -cov))
    med_block = np.empty(N // 60 + 1)
    for i in range(len(med_block)):
        a = max(0, i * 60 - 1440); bb = i * 60
        seg = rs[a:bb] if bb > a else rs[:60]
        med_block[i] = np.median(seg) if len(seg) else 0.0
    med_bar = med_block[(np.arange(N) // 60)]
    jump = (rs > 0) & (rs >= 2.0 * np.maximum(med_bar, 1e-12))
    firstj = jump & np.concatenate(([True], ~jump[:-1]))
    nxt = np.zeros(N, dtype=bool)
    nxt[1:] = firstj[:-1]
    tot["H_jump_up"] = tot.get("H_jump_up", 0) + int((nxt & (r1 > 0) & has).sum())
    tot["H_jump_dn"] = tot.get("H_jump_dn", 0) + int((nxt & (r1 < 0) & has).sum())
    tot["H_jumps"] = tot.get("H_jumps", 0) + int(firstj.sum())

for k in sorted(tot):
    print(f"  {k:<20} {tot[k]:>8,}")
