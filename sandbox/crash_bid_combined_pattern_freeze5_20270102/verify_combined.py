"""Independent Python check of combined_signal.js on the global tape path.

Recomputes events for one coin (default global path -1, coin 0) from the tape
with plain Python/NumPy and compares the (entry_j, priority, entry_px, stop_px)
set with whale_events_combined.npz and whale_events_combined_resist.npz.
"""
import argparse
import os
import sys
import numpy as np

sys.path.insert(0, r'C:\scout_twin\tmp_pack\wt_twin_freeze_5')
HERE = os.path.dirname(os.path.abspath(__file__))
import paper_twin_2026_12_29 as tw

STOP_BUF = 0.003
TOL = 0.005


def swings(o, h, l, c):
    n = len(c)
    sl = []  # (confirm, pivot, low)
    sh = []
    for t in range(4, n):
        if c[t] <= 0:
            continue
        p = t - 2
        if not (c[p] > 0 and c[p - 2] > 0 and c[p - 1] > 0 and c[p + 1] > 0 and c[p + 2] > 0):
            continue
        lp, hp = l[p], h[p]
        if lp > 0 and lp < l[p - 2] and lp < l[p - 1] and lp < l[p + 1] and lp < l[p + 2]:
            sl.append((t, p, lp))
        if hp > 0 and hp > h[p - 2] and hp > h[p - 1] and hp > h[p + 1] and hp > h[p + 2]:
            sh.append((t, p, hp))
    return sl, sh


def near_slow(lv, t, sl):
    for conf, piv, low in sl:
        if conf > t:
            break
        if piv >= t - 240 and abs(lv - low) / low <= TOL:
            return True
    return False


def near_shigh(hv, t, sh):
    best = None
    bestd = 1e9
    for conf, piv, high in sh:
        if conf > t:
            break
        if piv >= t - 240 and high > 0:
            d = abs(hv - high) / high
            if d <= TOL and d < bestd:
                bestd = d
                best = high
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--coin', type=int, default=0)
    args = ap.parse_args()
    z, meta = tw._load_cache()
    O = z['O'][args.coin].astype(float); H = z['H'][args.coin].astype(float)
    L = z['L'][args.coin].astype(float); C = z['C'][args.coin].astype(float)
    V = z['V'][args.coin].astype(float)
    n = len(C)
    sl, sh = swings(O, H, L, C)
    ev = []
    # sweep
    rp, rl = [], []
    ptr = 0
    head = 0
    for S in range(4, n):
        while ptr < len(sl) and sl[ptr][0] <= S:
            if sl[ptr][1] >= S - 64:
                rp.append(sl[ptr][1]); rl.append(sl[ptr][2])
            ptr += 1
        while head < len(rp) and rp[head] < S - 64:
            head += 1
        if C[S] <= 0 or L[S] <= 0:
            continue
        lS = L[S]; cS = C[S]
        found = False
        for a in range(head, len(rp)):
            for b in range(a + 1, len(rp)):
                if abs(rp[b] - rp[a]) > 60:
                    continue
                l1, l2 = rl[a], rl[b]
                lo, hi = min(l1, l2), max(l1, l2)
                if abs(l1 - l2) / lo > 0.002:
                    continue
                if lS < lo and cS > hi:
                    found = True
                    break
            if found:
                break
        if not found:
            continue
        if not near_slow(lS, S, sl):
            continue
        stop = lS * (1 - STOP_BUF)
        if stop > 0 and stop < cS:
            ev.append((S, 2, cS, stop))
    # morning star
    for i in range(0, n - 2):
        if not (C[i] > 0 and C[i + 1] > 0 and C[i + 2] > 0):
            continue
        oR, cR = O[i], C[i]
        if not (cR < oR):
            continue
        red = oR - cR
        if not (cR > 0 and red >= 0.005 * cR):
            continue
        if not (abs(C[i + 1] - O[i + 1]) <= 0.25 * red):
            continue
        j = i + 2
        if not (C[j] > O[j] and C[j] > 0.5 * (oR + cR)):
            continue
        pl = min(L[i], L[i + 1], L[j])
        if pl <= 0 or not near_slow(pl, j, sl):
            continue
        stop = pl * (1 - STOP_BUF)
        if stop > 0 and stop < C[j]:
            ev.append((j, 4, C[j], stop))
    # engulfing
    for t in range(0, n - 1):
        if not (C[t] > 0 and C[t + 1] > 0):
            continue
        if not (C[t] < O[t]):
            continue
        lRed = L[t]
        if lRed <= 0:
            continue
        if not any(conf <= t and piv >= t - 240 and abs(lRed - low) / low <= TOL
                   for conf, piv, low in sl):
            continue
        g = t + 1
        if not (C[g] > O[g]):
            continue
        if not (O[g] <= C[t] + 1e-12 * max(1, C[t])):
            continue
        if not (C[g] > O[t] + 1e-12 * max(1, O[t])):
            continue
        if not ((C[g] - O[g]) > (O[t] - C[t])):
            continue
        pl = min(L[t], L[g])
        if pl <= 0:
            continue
        stop = pl * (1 - STOP_BUF)
        if stop > 0 and stop < C[g]:
            ev.append((g, 3, C[g], stop))
    # volume reversal
    m = n // 15
    vol = C * V
    bo = np.zeros(m); bh = np.zeros(m); bl = np.zeros(m); bc = np.zeros(m); bv = np.zeros(m)
    bvalid = np.zeros(m, dtype=bool)
    for k in range(m):
        i0 = k * 15
        if np.any(C[i0:i0 + 15] <= 0):
            continue
        bo[k] = O[i0]; bh[k] = H[i0:i0 + 15].max(); bl[k] = L[i0:i0 + 15].min()
        bc[k] = C[i0 + 14]; bv[k] = vol[i0:i0 + 15].sum(); bvalid[k] = True
    for k in range(7, m):
        if not bvalid[k]:
            continue
        if not bvalid[k - 4:k].all():
            continue
        vavg = bv[k - 4:k].mean()
        if not (vavg > 0 and bv[k] >= 2 * vavg):
            continue
        if not all(bl[k] <= bl[k - q] + 1e-12 * max(1, abs(bl[k])) for q in range(1, 8)):
            continue
        body = abs(bc[k] - bo[k])
        lower = min(bo[k], bc[k]) - bl[k]
        hammer = body > 0 and lower >= 2 * body
        mstar = False
        if k >= 2 and bvalid[k - 2] and bvalid[k - 1]:
            oR, cR = bo[k - 2], bc[k - 2]
            if cR < oR and cR > 0:
                red = oR - cR
                if red >= 0.005 * cR and abs(bc[k - 1] - bo[k - 1]) <= 0.25 * red \
                        and bc[k] > bo[k] and bc[k] > 0.5 * (oR + cR):
                    mstar = True
        if not (hammer or mstar):
            continue
        pl = bl[k]
        if pl <= 0:
            continue
        stop = pl * (1 - STOP_BUF)
        if not near_slow(pl, k * 15 + 14, sl):
            continue
        end = min(m - 1, k + 32)
        for j in range(k + 1, end + 1):
            if not bvalid[j] or j < 8:
                continue
            if not bvalid[j - 8:j + 1].all():
                continue
            ma9 = bc[j - 8:j + 1].mean()
            if bc[j] > ma9 + 1e-12 * max(1, abs(ma9)):
                ej = j * 15 + 14
                if stop < bc[j] and ej < n:
                    ev.append((ej, 1, bc[j], stop))
                break
    ev.sort(key=lambda x: (x[0], x[1]))
    ded = []
    for e in ev:
        if not ded or ded[-1][0] != e[0]:
            ded.append(e)
    # resistance blocks
    rej = []
    for t in range(4, n):
        if C[t] <= 0:
            continue
        body = abs(C[t] - O[t])
        if body <= 0:
            continue
        up = H[t] - max(O[t], C[t])
        if up < 2 * body:
            continue
        R = near_shigh(H[t], t, sh)
        if R is None or not (L[t] < R):
            continue
        rej.append((t, R))

    def blocked(j, px):
        closeJ = C[j]
        for t, R in rej:
            if t > j:
                break
            if t >= j - 30:
                if abs(px - R) / R <= TOL and closeJ <= R + 1e-12 * max(1, R):
                    return True
        return False
    keep = [e for e in ded if not blocked(e[0], e[2])]
    print('python events', len(ded), 'resist_ok', len(keep), 'rej', len(rej))

    npz = np.load(os.path.join(HERE, 'whale_events_combined.npz'))
    msk = (npz['path'] == -1) & (npz['coin_ci'] == args.coin)
    js = sorted(zip(npz['entry_j'][msk].tolist(), npz['entry_px'][msk].tolist(),
                    npz['stop_px'][msk].tolist()))
    py = [(e[0], e[2], e[3]) for e in ded]
    print('js events', len(js))
    ok1 = len(js) == len(py) and all(
        j[0] == p[0] and abs(j[1] - p[1]) < 1e-9 and abs(j[2] - p[2]) < 1e-9
        for j, p in zip(js, py))
    print('combined match', ok1)
    npz2 = np.load(os.path.join(HERE, 'whale_events_combined_resist.npz'))
    msk2 = (npz2['path'] == -1) & (npz2['coin_ci'] == args.coin)
    js2 = sorted(zip(npz2['entry_j'][msk2].tolist(), npz2['entry_px'][msk2].tolist(),
                     npz2['stop_px'][msk2].tolist()))
    py2 = [(e[0], e[2], e[3]) for e in keep]
    print('js resist', len(js2), 'py resist', len(py2))
    ok2 = len(js2) == len(py2) and all(
        j[0] == p[0] and abs(j[1] - p[1]) < 1e-9 and abs(j[2] - p[2]) < 1e-9
        for j, p in zip(js2, py2))
    print('resist match', ok2)
    if not ok1:
        print('first diff combined js', js[:5], 'py', py[:5])
    if not ok2:
        print('first diff resist js', js2[:5], 'py2', py2[:5])
    raise SystemExit(0 if (ok1 and ok2) else 1)


if __name__ == '__main__':
    main()
