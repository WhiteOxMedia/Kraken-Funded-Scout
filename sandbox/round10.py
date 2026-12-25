"""Round 10 - broad search over entry families x exit families x risk switch.

Entry families (all long-only, prints only, push entry rule as always:
signal -> first print >= signal * (1 + 0.25/1000 + 0.0007) within 60 min,
no push = no trade; one accepted entry per coin per 24h; entries only in
[t0 + 24h, t1 - 168h]):

  control   ladder pushes (5-min rolling high on prints), all times
  A lead-lag   BTC or ETH 1-min move >= 0.3/0.5% up or down; buy a coin whose
               same-minute move is within +-0.1% ("has not moved yet")
  B contrarian  fall over 1/3/15 min <= thresholds; buy the bounce
  C multi-bar thrust  rise over 3/5/15 min >= thresholds, no 1-min bar >= 2%
  D breakout with volume  1-min close clears prior 24h high and bar USD
               volume (or print count) above the prior 20-bar median
  E large-print flow  buy/sell print in the previous day's top 0.1% / 0.01%
               print size, or 3 consecutive buy prints each >= 50x the prior
               day's median size within 120 s
  F quiet before storm  prior 6/12/24h range <= 0.8/1.5/2.0%, first 1-min
               expansion bar (range >= 3x prior 24h mean bar range, up bar)
  G time windows  ladder pushes inside US open (13:30-15:00 UTC weekdays),
               weekdays, weekends, 00:00-02:00 UTC (2h after daily close)
  H spread jump  Roll implied spread from 1-min returns >= 2x trailing 24h
               median (first jump bar); next bar up (buy) or down (buy)
  I relative strength  coin 1h return minus BTC 1h return >= +1/+2%
               (continuation) or <= -1/-2% (reversal)

Exit families (cost 0.08% round trip = $0.80 per $1,000, 1x, prints fill):
  1 r7: 168h, goal 2.0 * r24, stop 1.0 * r24, trail 0.5% once in profit
  2 trail-only: stop 1.0*r24, trail 0.5% or 1.0%, 168h, no hard goal
  3 half out at 0.5*r24 or 1.0*r24, rest trails 0.5% (stop 1.0*r24, 168h)
  4 fixed goal 5% / stop 0.5%, and 4% / 0.5%, 168h
  5 fixed time exits: 15m, 1h, 4h, 24h, 168h (no stop, no goal)
  6 scale-in: 4 units of $250, adds at +0.5/1.0/1.5*r24, up to 3 adds, with
      r7 shape or trail-only 0.5%
  7 no stop, hold up to 7 days (same as family 5's 168h row; counted once)

Risk switch: off = every entry taken; on = one trade at a time across all
coins, after a loss wait 2h past its exit, after a win enter at once.

Usage:
  python round10.py front           full search on the front tape cache
  python round10.py luck [R]        shuffled-time null, R replicates (default 3)
  python round10.py selftest        compare bar exit engine with print loop
  python round10.py back 0|1|2      same search on the back tape (waiter 3)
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
from numpy.lib.stride_tricks import sliding_window_view

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PAIRS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
         "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
STAKE = 1000.0
FEE = 0.0008
FEE_USD = FEE * STAKE
PUSH_ADD = 0.25 / 1000.0 + 0.0007
SPACING = 86400.0
MAX_H = 7 * 86400.0
WARM = 86400.0
FRONT_T0, FRONT_T1 = "2026-09-21", "2026-11-30"


def unix(s):
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)


# ------------------------------------------------------------ definitions
def entry_variants():
    V = []

    def add(vid, family, desc, **kw):
        V.append(dict(id=vid, family=family, desc=desc, **kw))

    add("ctrl_ladder", "control", "control: ladder push events, all times",
        kind="ev")
    for leader, ln in (("BTCUSD", "BTC"), ("ETHUSD", "ETH")):
        for dirn, dd in (("up", "1-min up"), ("dn", "1-min down")):
            for thr in (0.003, 0.005):
                add(f"A_{ln.lower()}_{dirn}_{int(thr * 1000)}", "A lead-lag",
                    f"A lead-lag: {ln} {dd} >= {thr*100:.1f}%, buy coin not "
                    f"moved (|r1| <= 0.1%)",
                    kind="bar", rule="A", leader=leader, dirn=dirn, thr=thr)
    for w, thrs in ((1, (0.007, 0.010)), (3, (0.010, 0.015)),
                    (15, (0.020, 0.030))):
        for thr in thrs:
            add(f"B_{w}m_{int(round(thr * 1000))}", "B contrarian",
                f"B contrarian: {w}-min fall <= {-thr*100:.1f}%, buy bounce",
                kind="bar", rule="B", w=w, thr=thr)
    for w, thrs in ((3, (0.005, 0.010)), (5, (0.008, 0.015)),
                    (15, (0.015, 0.025))):
        for thr in thrs:
            add(f"C_{w}m_{int(round(thr * 1000))}", "C multi-bar thrust",
                f"C thrust: {w}-min rise >= {thr*100:.1f}%, no 1-min bar >= 2%",
                kind="bar", rule="C", w=w, thr=thr)
    add("D_size", "D breakout+volume",
        "D breakout: close > prior 24h high, bar USD volume > 20-bar median",
        kind="bar", rule="D", vol="size")
    add("D_count", "D breakout+volume",
        "D breakout: close > prior 24h high, bar print count > 20-bar median",
        kind="bar", rule="D", vol="count")
    add("E_buy_top01", "E large-print flow",
        "E large buy print in previous day's top 0.1% print size",
        kind="print", rule="E", etype="buy_top01")
    add("E_buy_top001", "E large-print flow",
        "E large buy print in previous day's top 0.01% print size",
        kind="print", rule="E", etype="buy_top001")
    add("E_run3_50x", "E large-print flow",
        "E 3 consecutive buy prints each >= 50x prior-day median within 120s",
        kind="print", rule="E", etype="run3_50x")
    add("E_sell_top01", "E large-print flow",
        "E large sell print in previous day's top 0.1% print size (buy bounce)",
        kind="print", rule="E", etype="sell_top01")
    for nm, w, thr in (("F_q6h", 6, 0.008), ("F_q12h", 12, 0.015),
                       ("F_q24h", 24, 0.020)):
        add(nm, "F quiet before storm",
            f"F quiet before storm: prior {w}h range <= {thr*100:.1f}%, first "
            f"1-min expansion bar (>=3x prior 24h mean range, up)",
            kind="bar", rule="F", w=w, thr=thr)
    for nm, win, wd in (("G_usopen", "usopen", "US open 13:30-15:00 UTC weekdays"),
                        ("G_weekday", "weekday", "weekdays only"),
                        ("G_weekend", "weekend", "weekends only"),
                        ("G_afterclose", "afterclose", "00:00-02:00 UTC (2h after daily close)")):
        add(nm, "G time windows", f"G time window: ladder pushes in {wd}",
            kind="ev", win=win)
    add("H_spread_up", "H spread jump",
        "H spread jump (Roll implied >= 2x trailing 24h median), next bar up -> buy",
        kind="bar", rule="H", dirn="up")
    add("H_spread_dn", "H spread jump",
        "H spread jump (Roll implied >= 2x trailing 24h median), next bar down -> buy",
        kind="bar", rule="H", dirn="dn")
    for thr in (0.01, 0.02):
        for dirn, dd in (("up", "continuation (coin up vs BTC)"),
                         ("dn", "reversal (coin down vs BTC)")):
            add(f"I_rs_{dirn}_{int(thr*100)}", "I relative strength",
                f"I relative strength: coin-BTC 1h >= {thr*100:.0f}% {dd}",
                kind="bar", rule="I", dirn=dirn, thr=thr)
    return V


def exit_variants():
    return [
        ("1_r7", "1 round-7 shape", "1 r7: 168h goal 2.0r stop 1.0r trail 0.5%"),
        ("2_trail0.5", "2 trail-only", "2 trail only: stop 1.0r trail 0.5% 168h"),
        ("2_trail1.0", "2 trail-only", "2 trail only: stop 1.0r trail 1.0% 168h"),
        ("3_half0.5", "3 half-out", "3 half out at 0.5r, rest trail 0.5% (stop 1.0r 168h)"),
        ("3_half1.0", "3 half-out", "3 half out at 1.0r, rest trail 0.5% (stop 1.0r 168h)"),
        ("4_g5_s0.5", "4 wide goal tight stop", "4 goal 5% stop 0.5% 168h"),
        ("4_g4_s0.5", "4 wide goal tight stop", "4 goal 4% stop 0.5% 168h"),
        ("5_t15m", "5 fixed time", "5 time exit 15m (no stop)"),
        ("5_t1h", "5 fixed time", "5 time exit 1h (no stop)"),
        ("5_t4h", "5 fixed time", "5 time exit 4h (no stop)"),
        ("5_t24h", "5 fixed time", "5 time exit 24h (no stop)"),
        ("5_t168h", "5 fixed time / 7 no stop", "5 time exit 168h = 7 no stop, hold 7 days"),
        ("6_scale_r7", "6 scale-in", "6 scale-in 4x$250 at +0.5/1.0/1.5r, r7 exit"),
        ("6_scale_trail", "6 scale-in", "6 scale-in 4x$250 at +0.5/1.0/1.5r, trail-only 0.5%"),
    ]


# ------------------------------------------------------------ data loading
def load_prints(pair, db, t0, t1):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    q = ("SELECT ts_us, px, vol, side FROM prints WHERE pair=? "
         "AND ts_us>=? AND ts_us<? ORDER BY ts_us")
    cur = con.execute(q, (pair, int(t0 * 1e6), int(t1 * 1e6)))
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
    if not tsl:
        return (np.empty(0), np.empty(0), np.empty(0), np.empty(0, dtype=bool))
    return (np.concatenate(tsl).astype(np.float64) / 1e6,
            np.concatenate(pxl), np.concatenate(voll), np.concatenate(sbl))


def build_bars(ts, px, vol, sb, M0, N):
    m = (ts // 60.0).astype(np.int64) - M0
    ok = (m >= 0) & (m < N)
    m, px, vol, sb = m[ok], px[ok], vol[ok], sb[ok]
    if len(m) == 0:
        z = np.zeros(N)
        return dict(O=np.full(N, np.nan), H=np.full(N, -np.inf),
                    L=np.full(N, np.inf), C=np.full(N, np.nan),
                    V=np.zeros(N, np.float32), CNT=np.zeros(N, np.float32))
    umi, starts, counts = np.unique(m, return_index=True, return_counts=True)
    usd = vol * px
    O = np.full(N, np.nan)
    H = np.full(N, -np.inf)
    L = np.full(N, np.inf)
    C = np.full(N, np.nan)
    V = np.zeros(N, dtype=np.float32)
    CNT = np.zeros(N, dtype=np.float32)
    O[umi] = px[starts]
    H[umi] = np.maximum.reduceat(px, starts)
    L[umi] = np.minimum.reduceat(px, starts)
    C[umi] = px[starts + counts - 1]
    V[umi] = np.add.reduceat(usd, starts)
    CNT[umi] = counts
    has = ~np.isnan(C)
    if has.any():
        first = int(np.argmax(has))
        if first > 0:
            C[:first] = C[first]
        idx = np.where(has, np.arange(N), 0)
        C = C[np.maximum.accumulate(idx)]
    return dict(O=O, H=H, L=L, C=C, V=V, CNT=CNT)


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
    t0 = float(t0)
    t1 = float(t1)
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


def build_cache(db, t0, t1, out_path, tag="cache"):
    """Cache bars + ladder push events for a whole window/tape (back mode)."""
    M0 = int(t0 // 60)
    N = int(t1 // 60) - M0
    store = {}
    for p in PAIRS:
        tt = time.time()
        ts, px, vol, sb = load_prints(p, db, t0, t1)
        if len(ts) < 100:
            log(f"  {tag} {p}: no prints")
            continue
        bars = build_bars(ts, px, vol, sb, M0, N)
        ev_t, ev_p = ladder_push_events(ts, px, t0, t1)
        for k, v in bars.items():
            store[f"{p}|bar|{k}"] = v
        store[f"{p}|ev|t"] = ev_t
        store[f"{p}|ev|p"] = ev_p
        log(f"  {tag} {p:<8} prints {len(ts):>9,} pushes {len(ev_t):>5,} "
            f"{time.time()-tt:5.0f}s")
        del ts, px, vol, sb, bars
    np.savez(out_path, **store)
    log(f"{tag} wrote {Path(out_path).name}")


# ------------------------------------------------------------ features
def rolling_before(a, w, ismax):
    n = len(a)
    out = np.full(n, np.nan)
    dq = deque()
    if ismax:
        for b in range(n):
            while dq and dq[0] <= b - w:
                dq.popleft()
            if dq:
                out[b] = a[dq[0]]
            v = a[b]
            if np.isfinite(v):
                while dq and (not np.isfinite(a[dq[-1]]) or a[dq[-1]] <= v):
                    dq.pop()
                dq.append(b)
    else:
        for b in range(n):
            while dq and dq[0] <= b - w:
                dq.popleft()
            if dq:
                out[b] = a[dq[0]]
            v = a[b]
            if np.isfinite(v):
                while dq and (not np.isfinite(a[dq[-1]]) or a[dq[-1]] >= v):
                    dq.pop()
                dq.append(b)
    return out


def next_max(a, w):
    n = len(a)
    out = np.full(n, -np.inf)
    for s in range(1, w + 1):
        out[:n - s] = np.maximum(out[:n - s], a[s:])
    return out


def prep_features(bars):
    O = bars["O"].astype(np.float64)
    H = bars["H"].astype(np.float64)
    L = bars["L"].astype(np.float64)
    C = bars["C"].astype(np.float64)
    V = bars["V"].astype(np.float64)
    CNT = bars["CNT"].astype(np.float64)
    N = len(C)
    has = CNT > 0
    ret1 = np.zeros(N)
    ret1[1:] = C[1:] / C[:-1] - 1.0
    retk = {}
    for k in (3, 5, 15, 60):
        x = np.zeros(N)
        x[k:] = C[k:] / C[:-k] - 1.0
        retk[k] = x
    prevC = np.empty(N)
    prevC[0] = C[0]
    prevC[1:] = C[:-1]
    Hn = np.where(has, H, np.nan)
    Ln = np.where(has, L, np.nan)
    hi24 = rolling_before(Hn, 1440, True)
    lo24 = rolling_before(Ln, 1440, False)
    hi6 = rolling_before(Hn, 360, True)
    lo6 = rolling_before(Ln, 360, False)
    hi12 = rolling_before(Hn, 720, True)
    lo12 = rolling_before(Ln, 720, False)
    rng1 = np.where(has, (H - L) / prevC, np.nan)
    q6 = np.where(has & np.isfinite(hi6), (hi6 - lo6) / prevC, np.nan)
    q12 = np.where(has & np.isfinite(hi12), (hi12 - lo12) / prevC, np.nan)
    q24 = np.where(has & np.isfinite(hi24), (hi24 - lo24) / prevC, np.nan)
    csum = np.concatenate(([0.0], np.cumsum(np.nan_to_num(rng1))))
    ccnt = np.concatenate(([0.0], np.cumsum(np.isfinite(rng1).astype(float))))
    b = np.arange(N)
    lo_i = np.maximum(0, b - 1440)
    ss = csum[b] - csum[lo_i]
    sc = ccnt[b] - ccnt[lo_i]
    mean24 = np.where(sc > 0, ss / np.maximum(sc, 1), np.nan)
    expan = has & np.isfinite(mean24) & (rng1 >= 3.0 * mean24) & (C > O)
    first_exp = expan & np.concatenate(([False], ~expan[:-1]))
    # 20-bar medians (prior 20 bars, excluding current)
    medV = np.full(N, np.nan)
    medC = np.full(N, np.nan)
    if N >= 21:
        Vs = np.where(has, V, np.nan)
        Cs = np.where(has, CNT, np.nan)
        with np.errstate(all="ignore"):
            mv = np.nanmedian(sliding_window_view(Vs, 20), axis=1)
            mc = np.nanmedian(sliding_window_view(Cs, 20), axis=1)
        medV[20:] = mv[:-1]
        medC[20:] = mc[:-1]
    # Roll implied spread from 1-min returns, 60-bar window
    W = 60
    prod = ret1 * np.roll(ret1, 1)
    prod[0] = 0.0
    xs = np.concatenate(([0.0], np.cumsum(ret1)))
    ps = np.concatenate(([0.0], np.cumsum(prod)))
    mean_r = np.zeros(N)
    mean_p = np.zeros(N)
    if N > W:
        t = np.arange(W, N)
        mean_r[t] = (xs[t + 1] - xs[t + 1 - W]) / W
        mean_p[t] = (ps[t + 1] - ps[t + 1 - W]) / W
    cov = mean_p - mean_r * mean_r
    rs = 2.0 * np.sqrt(np.maximum(0.0, -cov))
    rs[:W] = 0.0
    nblk = N // 60
    med_block = np.zeros(nblk + 1)
    for i in range(nblk + 1):
        a = max(0, i * 60 - 1440)
        bb = i * 60
        seg = rs[a:bb] if bb > a else rs[:60]
        med_block[i] = float(np.median(seg)) if len(seg) else 0.0
    med_bar = med_block[np.minimum(np.arange(N) // 60, nblk)]
    jump = (rs > 0) & (rs >= 2.0 * np.maximum(med_bar, 1e-15))
    firstj = jump & np.concatenate(([True], ~jump[:-1]))
    return dict(O=O, H=H, L=L, C=C, V=V, CNT=CNT, has=has, ret1=ret1,
                retk=retk, hi24=hi24, lo24=lo24, q6=q6, q12=q12, q24=q24,
                first_exp=first_exp, medV=medV, medC=medC,
                firstjump=firstj, nxt=np.concatenate(([False], firstj[:-1])))


def large_print_signals(ts, px, vol, sb, etypes):
    """Signals (t, p) for E variants from print sizes vs previous day."""
    day = (ts // 86400.0).astype(np.int64)
    ud, st, ct = np.unique(day, return_index=True, return_counts=True)
    info = {}
    for d, a, c in zip(ud, st, ct):
        seg = vol[a:a + c]
        info[int(d)] = (float(np.median(seg)),
                        float(np.percentile(seg, 99.9)),
                        float(np.percentile(seg, 99.99)))
    keys = np.asarray(sorted(info), dtype=np.int64)
    med = np.asarray([info[int(k)][0] for k in keys])
    p999 = np.asarray([info[int(k)][1] for k in keys])
    p9999 = np.asarray([info[int(k)][2] for k in keys])
    idx = np.searchsorted(keys, day - 1)
    valid = (idx < len(keys)) & (keys[np.clip(idx, 0, len(keys) - 1)] == day - 1)
    pmed = np.full(len(vol), np.nan)
    p999v = np.full(len(vol), np.nan)
    p9999v = np.full(len(vol), np.nan)
    pmed[valid] = med[idx[valid]]
    p999v[valid] = p999[idx[valid]]
    p9999v[valid] = p9999[idx[valid]]
    m50 = sb & (vol >= 50.0 * pmed)
    mrun = np.zeros(len(vol), dtype=bool)
    if len(vol) >= 3:
        mrun[2:] = m50[2:] & m50[1:-1] & m50[:-2] & ((ts[2:] - ts[:-2]) <= 120.0)
    masks = {
        "buy_top01": sb & (vol >= p999v),
        "buy_top001": sb & (vol >= p9999v),
        "run3_50x": mrun,
        "sell_top01": (~sb) & (vol >= p999v),
    }
    return {k: (ts[masks[k]].astype(np.float64), px[masks[k]].astype(np.float64))
            for k in etypes}


def signals_for_variant(v, pair, feats, M0, ts, px, ev_t, ev_p,
                        ret1_all, ret60_all, lpe):
    kind = v["kind"]
    if kind == "ev":
        t = ev_t
        if not v.get("win"):
            return "direct", t, ev_p, None
        d = np.floor(t / 86400.0)
        tod = t - d * 86400.0
        dow = ((d.astype(np.int64) + 3) % 7)
        win = v["win"]
        if win == "usopen":
            m = (dow < 5) & (tod >= 13.5 * 3600.0) & (tod < 15.0 * 3600.0)
        elif win == "weekday":
            m = dow < 5
        elif win == "weekend":
            m = dow >= 5
        else:
            m = (tod >= 0.0) & (tod < 2.0 * 3600.0)
        return "direct", t[m], ev_p[m], None
    if kind == "print":
        a, b = lpe.get(v["etype"], (np.empty(0), np.empty(0)))
        return "print", a, b, None
    C = feats["C"]
    has = feats["has"]
    N = len(C)
    mask = None
    rule = v["rule"]
    if rule == "A":
        if pair == v["leader"]:
            return "bar", np.empty(0), np.empty(0), np.empty(0, dtype=np.int64)
        lr = ret1_all[v["leader"]]
        if v["dirn"] == "up":
            mask = (lr >= v["thr"]) & (np.abs(feats["ret1"]) <= 0.001) & has
        else:
            mask = (lr <= -v["thr"]) & (np.abs(feats["ret1"]) <= 0.001) & has
    elif rule == "B":
        rw = feats["retk"][v["w"]] if v["w"] in feats["retk"] else feats["ret1"]
        mask = (rw <= -v["thr"]) & has
    elif rule == "C":
        w = v["w"]
        rw = feats["retk"][w]
        maxr = np.full(N, -np.inf)
        r1 = feats["ret1"]
        for s in range(w):
            sh = np.full(N, -np.inf)
            if s == 0:
                sh = r1
            else:
                sh[s:] = r1[:-s]
            maxr = np.maximum(maxr, sh)
        mask = (rw >= v["thr"]) & (maxr < 0.02) & has
    elif rule == "D":
        hi24 = feats["hi24"]
        m = np.isfinite(hi24) & (C > hi24) & has
        if v["vol"] == "size":
            mask = m & np.isfinite(feats["medV"]) & (feats["V"] > feats["medV"])
        else:
            mask = m & np.isfinite(feats["medC"]) & (feats["CNT"] > feats["medC"])
    elif rule == "F":
        q = {"q6h": feats["q6"], "q12h": feats["q12"], "q24h": feats["q24"]}[v["id"].split("_")[1]]
        mask = np.isfinite(q) & (q <= v["thr"]) & feats["first_exp"]
    elif rule == "H":
        nxt = feats["nxt"]
        if v["dirn"] == "up":
            mask = nxt & (feats["ret1"] > 0) & has
        else:
            mask = nxt & (feats["ret1"] < 0) & has
    elif rule == "I":
        rs = feats["retk"][60] - ret60_all["BTCUSD"]
        if v["dirn"] == "up":
            mask = (rs >= v["thr"]) & has
        else:
            mask = (rs <= -v["thr"]) & has
    if mask is None:
        return "bar", np.empty(0), np.empty(0), np.empty(0, dtype=np.int64)
    b = np.nonzero(mask)[0]
    if len(b) == 0:
        return "bar", np.empty(0), np.empty(0), np.empty(0, dtype=np.int64)
    t = (M0 + b + 1).astype(np.float64) * 60.0
    p = C[b]
    return "bar", t, p, b


# ------------------------------------------------------------ entry mapping
def map_bar_entries(ts, px, sig_t, sig_p, sig_b, H, nextmax, t0, t1, M0, N):
    out = []
    n = len(sig_t)
    if n == 0:
        return out
    min_e = t0 + WARM
    max_e = t1 - MAX_H
    last = -1e18
    i = int(np.searchsorted(sig_t, min_e - 3600.0, side="left"))
    while i < n:
        t_s = float(sig_t[i])
        if t_s < last + SPACING:
            i = int(np.searchsorted(sig_t, last + SPACING, side="left"))
            continue
        if t_s > max_e:
            break
        p_s = float(sig_p[i])
        b = int(sig_b[i])
        target = p_s * (1.0 + PUSH_ADD)
        if b >= N or nextmax[b] < target:
            i += 1
            continue
        segH = H[b + 1:min(b + 61, N)]
        hit = np.nonzero(segH >= target)[0]
        if len(hit) == 0:
            i += 1
            continue
        b2 = b + 1 + int(hit[0])
        k0 = int(np.searchsorted(ts, (M0 + b2) * 60.0, side="left"))
        k1 = int(np.searchsorted(ts, (M0 + b2 + 1) * 60.0, side="left"))
        if k1 <= k0:
            i += 1
            continue
        seg = px[k0:k1]
        hm = np.nonzero(seg >= target)[0]
        if len(hm) == 0:
            i += 1
            continue
        j = k0 + int(hm[0])
        t_e = float(ts[j])
        if t_e > t_s + 3600.0:
            i += 1
            continue
        if t_e < min_e:
            i += 1
            continue
        if t_e > max_e:
            break
        out.append((j, t_e, float(px[j])))
        last = t_e
        i += 1
    return out


def map_print_entries(ts, px, sig_t, sig_p, t0, t1):
    out = []
    n = len(sig_t)
    if n == 0:
        return out
    min_e = t0 + WARM
    max_e = t1 - MAX_H
    last = -1e18
    i = int(np.searchsorted(sig_t, min_e - 3600.0, side="left"))
    while i < n:
        t_s = float(sig_t[i])
        if t_s < last + SPACING:
            i = int(np.searchsorted(sig_t, last + SPACING, side="left"))
            continue
        if t_s > max_e:
            break
        p_s = float(sig_p[i])
        target = p_s * (1.0 + PUSH_ADD)
        j0 = int(np.searchsorted(ts, t_s, side="right"))
        j1 = int(np.searchsorted(ts, t_s + 3600.0, side="right"))
        if j1 <= j0:
            i += 1
            continue
        seg = px[j0:j1]
        hit = np.nonzero(seg >= target)[0]
        if len(hit) == 0:
            i += 1
            continue
        j = j0 + int(hit[0])
        t_e = float(ts[j])
        if t_e < min_e:
            i += 1
            continue
        if t_e > max_e:
            break
        out.append((j, t_e, float(px[j])))
        last = t_e
        i += 1
    return out


def map_direct_entries(ts, px, sig_t, sig_p, t0, t1):
    out = []
    if len(sig_t) == 0:
        return out
    min_e = t0 + WARM
    max_e = t1 - MAX_H
    last = -1e18
    order = np.argsort(sig_t, kind="stable")
    for ii in order:
        t = float(sig_t[ii])
        if t < min_e:
            continue
        if t > max_e:
            break
        if t < last + SPACING:
            continue
        j = int(np.searchsorted(ts, t, side="left"))
        if j >= len(ts):
            continue
        if abs(float(ts[j]) - t) > 1e-3:
            if j > 0 and abs(float(ts[j - 1]) - t) < abs(float(ts[j]) - t):
                j -= 1
            if abs(float(ts[j]) - t) > 1e-3:
                continue
        t_e = float(ts[j])
        out.append((j, t_e, float(px[j])))
        last = t_e
    return out


# ------------------------------------------------------------ exits
class ExitEngine:
    def __init__(self, ts, px, H, L, C, M0, N):
        self.ts = ts
        self.px = px
        self.H = H
        self.L = L
        self.C = C
        self.M0 = int(M0)
        self.N = int(N)

    def eval_entry(self, j, t_e, P, r24):
        ts, px, H, L, C = self.ts, self.px, self.H, self.L, self.C
        M0, N = self.M0, self.N
        b_e = int(t_e // 60.0) - M0
        cutoff = t_e + MAX_H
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
        time_idx = {}
        for Hh in (0.25, 1.0, 4.0, 24.0, 168.0):
            cut = t_e + Hh * 3600.0
            k = int(np.searchsorted(ts, cut, side="right")) - 1
            if k < j:
                k = j
            time_idx[Hh] = k
        k_168 = time_idx[168.0]
        ret_time168 = float(px[k_168]) / P - 1.0

        def trail_eval(sf_r, trail, gf_r):
            ph = 0.0
            for k in range(seg_start, seg_end):
                r = float(px[k]) / P - 1.0
                if trail is None or ph <= 0.0:
                    lvl = -sf_r
                else:
                    lvl = max(-sf_r, (1.0 + ph) * (1.0 - trail) - 1.0)
                if r <= lvl:
                    return (r, k, "stop")
                if gf_r is not None and r >= gf_r:
                    return (r, k, "goal")
                if r > ph:
                    ph = r
            m = len(Ph)
            if m == 0:
                return (ret_time168, k_168, "time")
            lim = int(np.searchsorted(ts, cutoff, side="right"))
            if trail is None:
                hit = (Pl <= -sf_r)
                if gf_r is not None:
                    hit = hit | (Ph >= gf_r)
                if hit.any():
                    for ii in np.nonzero(hit)[0]:
                        bb = b0 + int(ii)
                        a = int(np.searchsorted(ts, (M0 + bb) * 60.0, side="left"))
                        c = int(np.searchsorted(ts, (M0 + bb + 1) * 60.0, side="left"))
                        if c > lim:
                            c = lim
                        for k in range(a, c):
                            r = float(px[k]) / P - 1.0
                            if r <= -sf_r:
                                return (r, k, "stop")
                            if gf_r is not None and r >= gf_r:
                                return (r, k, "goal")
                return (ret_time168, k_168, "time")
            ph_prev = np.empty(m, dtype=np.float64)
            ph_prev[0] = ph
            if m > 1:
                ph_prev[1:] = np.maximum.accumulate(np.maximum(ph, Ph[:-1]))
            lvl_prev = np.where(ph_prev > 0.0,
                                np.maximum(-sf_r, (1.0 + ph_prev) * (1.0 - trail) - 1.0),
                                -sf_r)
            hitA = Pl <= lvl_prev
            newh = Ph > ph_prev
            lvl_new = np.where(Ph > 0.0,
                               np.maximum(-sf_r, (1.0 + Ph) * (1.0 - trail) - 1.0),
                               lvl_prev)
            hitB = newh & (Ph > 0.0) & (Pl <= lvl_new)
            hit = hitA | hitB
            if gf_r is not None:
                hit = hit | (Ph >= gf_r)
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
                            lvl = -sf_r
                        else:
                            lvl = max(-sf_r, (1.0 + ph2) * (1.0 - trail) - 1.0)
                        if r <= lvl:
                            return (r, k, "stop")
                        if gf_r is not None and r >= gf_r:
                            return (r, k, "goal")
                        if r > ph2:
                            ph2 = r
            return (ret_time168, k_168, "time")

        def first_hit_ge(level_r):
            for k in range(seg_start, seg_end):
                if float(px[k]) / P - 1.0 >= level_r:
                    return k
            if len(Ph) == 0:
                return None
            hits = np.nonzero(Ph >= level_r)[0]
            lim = int(np.searchsorted(ts, cutoff, side="right"))
            for ii in hits:
                bb = b0 + int(ii)
                a = int(np.searchsorted(ts, (M0 + bb) * 60.0, side="left"))
                c = int(np.searchsorted(ts, (M0 + bb + 1) * 60.0, side="left"))
                if c > lim:
                    c = lim
                for k in range(a, c):
                    if float(px[k]) / P - 1.0 >= level_r:
                        return k
            return None

        sf1 = 1.0 * r24
        o1 = trail_eval(sf1, 0.005, 2.0 * r24)
        o2a = trail_eval(sf1, 0.005, None)
        o2b = trail_eval(sf1, 0.010, None)
        o4a = trail_eval(0.005, None, 0.05)
        o4b = trail_eval(0.005, None, 0.04)

        def finish(o):
            r, k, kind = o
            return (r * STAKE - FEE_USD, float(ts[k]), kind)

        out = {}
        out["1_r7"] = finish(o1)
        out["2_trail0.5"] = finish(o2a)
        out["2_trail1.0"] = finish(o2b)
        out["4_g5_s0.5"] = finish(o4a)
        out["4_g4_s0.5"] = finish(o4b)
        # half out
        for key, mult in (("3_half0.5", 0.5), ("3_half1.0", 1.0)):
            kh = first_hit_ge(mult * r24)
            r_t, k_t, kind_t = o2a
            if kh is not None and kh < k_t:
                r_h = float(px[kh]) / P - 1.0
                r = 0.5 * r_h + 0.5 * r_t
            else:
                r = r_t
            out[key] = (r * STAKE - FEE_USD, float(ts[k_t]), kind_t)
        # fixed time exits
        for key, Hh in (("5_t15m", 0.25), ("5_t1h", 1.0), ("5_t4h", 4.0),
                        ("5_t24h", 24.0), ("5_t168h", 168.0)):
            k = time_idx[Hh]
            out[key] = ((float(px[k]) / P - 1.0) * STAKE - FEE_USD,
                        float(ts[k]), "time")
        # scale-in
        adds = {}
        for step in (0.5, 1.0, 1.5):
            adds[step] = first_hit_ge(step * r24)

        def scale_net(o):
            r_x, k_x, kind_x = o
            Px = float(px[k_x])
            total = 0.25 * (Px / P - 1.0)
            nf = 1
            for step in (0.5, 1.0, 1.5):
                ka = adds[step]
                if ka is not None and ka < k_x:
                    total += 0.25 * (Px / float(px[ka]) - 1.0)
                    nf += 1
            return (total * STAKE - FEE_USD * 0.25 * nf, float(ts[k_x]), kind_x)

        out["6_scale_r7"] = scale_net(o1)
        out["6_scale_trail"] = scale_net(o2a)
        return out


# ------------------------------------------------------------ stats
def summarize(trades, mid, months):
    """trades: list of (pair, t_entry, t_exit, net)."""
    if not trades:
        return dict(n=0, mean=None, med=None, total=0.0, win=None,
                    h1_n=0, h1_mean=None, h2_n=0, h2_mean=None,
                    months={m: dict(n=0, mean=None, total=0.0) for m in months},
                    worst=None, best=None, loo_min_mean=None,
                    loo_min_pair=None, loo_pos=0, passes=False,
                    all_months_pos=False, strong_pass=False)
    pairs = [t[0] for t in trades]
    te = np.asarray([t[1] for t in trades], dtype=float)
    tx = np.asarray([t[2] for t in trades], dtype=float)
    net = np.asarray([t[3] for t in trades], dtype=float)
    h1 = net[te < mid]
    h2 = net[te >= mid]
    h1m = round(float(h1.mean()), 3) if len(h1) else None
    h2m = round(float(h2.mean()), 3) if len(h2) else None
    mm = {}
    mon = np.asarray([datetime.fromtimestamp(x, timezone.utc).strftime("%Y-%m")
                      for x in te])
    for m in months:
        v = net[mon == m]
        if len(v):
            mm[m] = dict(n=int(len(v)), mean=round(float(v.mean()), 3),
                         total=round(float(v.sum()), 2))
        else:
            mm[m] = dict(n=0, mean=None, total=0.0)
    # leave-one-coin-out
    loo = []
    for p in PAIRS:
        m = np.asarray([x == p for x in pairs])
        n_e = int((~m).sum())
        if n_e == 0:
            continue
        v = net[~m]
        loo.append((float(v.mean()), p, n_e))
    loo_min = round(min(loo)[0], 3) if loo else None
    loo_min_pair = min(loo)[1] if loo else None
    loo_pos = int(sum(1 for x, _, _ in loo if x > 0))
    passes = bool(len(net) >= 100 and net.mean() > 0
                  and h1m is not None and h1m > 0
                  and h2m is not None and h2m > 0)
    all_m_pos = bool(all(mm[m]["mean"] is not None and mm[m]["mean"] > 0
                         for m in months))
    strong = bool(passes and all_m_pos and loo_min is not None and loo_min > 0)
    return dict(n=int(len(net)), mean=round(float(net.mean()), 3),
                med=round(float(np.median(net)), 2),
                total=round(float(net.sum()), 2),
                win=round(100.0 * float((net > 0).mean()), 1),
                h1_n=int(len(h1)), h1_mean=h1m,
                h2_n=int(len(h2)), h2_mean=h2m,
                months=mm, worst=round(float(net.min()), 2),
                best=round(float(net.max()), 2),
                loo_min_mean=loo_min, loo_min_pair=loo_min_pair,
                loo_pos=loo_pos, passes=passes,
                all_months_pos=all_m_pos, strong_pass=strong)


def apply_risk(records):
    """records: list of (pair, t_entry, t_exit, net) sorted by entry."""
    busy = -1e18
    cool = -1e18
    out = []
    for r in records:
        if r[1] < busy or r[1] < cool:
            continue
        out.append(r)
        busy = r[2]
        cool = r[2] + 7200.0 if r[3] <= 0 else r[2]
    return out


# ------------------------------------------------------------ main search
def run_search(cache_path, db, t0, t1, out_path, front_keys=None):
    tt_all = time.time()
    M0 = int(t0 // 60)
    N = int(t1 // 60) - M0
    mid = (t0 + t1) / 2.0
    months = []
    d = datetime.fromtimestamp(t0, timezone.utc)
    end_d = datetime.fromtimestamp(t1, timezone.utc)
    while d <= end_d:
        ms = d.strftime("%Y-%m")
        if ms not in months:
            months.append(ms)
        d = (d.replace(day=1) + __import__("datetime").timedelta(days=32))
    months = [m for m in months if m < end_d.strftime("%Y-%m") or True]
    # restrict months to those inside the window (drop next month)
    months = [m for m in months if m <= end_d.strftime("%Y-%m")
              and m >= datetime.fromtimestamp(t0, timezone.utc).strftime("%Y-%m")]
    EV = entry_variants()
    EX = exit_variants()
    ev_by_id = {v["id"]: v for v in EV}
    log(f"search: {len(EV)} entry variants x {len(EX)} exit variants x 2 risk "
        f"= {len(EV)*len(EX)*2} combinations")
    z = np.load(cache_path)
    # cross-coin returns
    ret1_all = {}
    ret60_all = {}
    for p in PAIRS:
        C = z[f"{p}|bar|C"].astype(np.float64)
        r1 = np.zeros(N)
        r1[1:] = C[1:] / C[:-1] - 1.0
        r60 = np.zeros(N)
        r60[60:] = C[60:] / C[:-60] - 1.0
        ret1_all[p] = r1
        ret60_all[p] = r60
        del C
    records = {}   # (vid, ekey) -> list of (pair, t_entry, t_exit, net)
    entry_store = {}
    coin_times = {}
    for p in PAIRS:
        ct = time.time()
        ts, px, vol, sb = load_prints(p, db, t0, t1)
        if len(ts) < 100:
            log(f"  {p}: no prints, skipped")
            continue
        bars_raw = {k: z[f"{p}|bar|{k}"] for k in
                    ("O", "H", "L", "C", "V", "CNT")}
        feats = prep_features(bars_raw)
        ev_t = z[f"{p}|ev|t"]
        ev_p = z[f"{p}|ev|p"]
        lpe = large_print_signals(ts, px, vol, sb,
                                  ("buy_top01", "buy_top001", "run3_50x",
                                   "sell_top01"))
        eng = ExitEngine(ts, px, feats["H"], feats["L"], feats["C"], M0, N)
        nxtH = next_max(feats["H"], 60)
        coin_times[p] = round(time.time() - tt_all, 0)
        n_entries_coin = 0
        for v in EV:
            mode, sig_t, sig_p, sig_b = signals_for_variant(
                v, p, feats, M0, ts, px, ev_t, ev_p, ret1_all, ret60_all, lpe)
            if len(sig_t) == 0:
                continue
            if mode == "bar":
                ent = map_bar_entries(ts, px, sig_t, sig_p, sig_b,
                                      feats["H"], nxtH, t0, t1, M0, N)
            elif mode == "print":
                ent = map_print_entries(ts, px, sig_t, sig_p, t0, t1)
            else:
                ent = map_direct_entries(ts, px, sig_t, sig_p, t0, t1)
            if not ent:
                continue
            n_entries_coin += len(ent)
            entry_store.setdefault(v["id"], {})[p] = np.asarray(ent, dtype=np.float64)
            for (j, t_e, P) in ent:
                b_e = int(t_e // 60.0) - M0
                hi = feats["hi24"][b_e]
                lo = feats["lo24"][b_e]
                if not np.isfinite(hi):
                    hi = P
                if not np.isfinite(lo):
                    lo = P
                hi = max(hi, P)
                lo = min(lo, P)
                r24 = max((hi - lo) / P, 1e-9)
                res = eng.eval_entry(int(j), t_e, P, r24)
                for ekey, (net, exit_ts, kind) in res.items():
                    records.setdefault((v["id"], ekey), []).append(
                        (p, t_e, exit_ts, net))
        log(f"  {p:<8} entries {n_entries_coin:>5} in {time.time()-ct:.0f}s "
            f"(signals: E {len(lpe['buy_top01'])}/{len(lpe['buy_top001'])}/"
            f"{len(lpe['run3_50x'])}/{len(lpe['sell_top01'])})")
        del ts, px, vol, sb, feats, bars_raw, lpe, eng, nxtH
    # save entries for luck test / back reference
    estore = {}
    for vid, d in entry_store.items():
        for p, arr in d.items():
            estore[f"{vid}|{p}"] = arr
    np.savez(out_path.replace(".json", "_entries.npz"), **estore)
    log(f"entries saved; total pairs (v,coin) {len(estore)}")

    # rows
    rows = []
    for (vid, ekey), recs in records.items():
        recs.sort(key=lambda x: (x[1], x[0]))
        base = summarize(recs, mid, months)
        risk_on = summarize(apply_risk(recs), mid, months)
        v = ev_by_id[vid]
        elabel = dict((k, l) for k, f, l in EX)
        efam = dict((k, f) for k, f, l in EX)
        for rname, st in (("off", base), ("on", risk_on)):
            row = dict(v=vid, v_desc=v["desc"], family=v["family"],
                       exit=ekey, exit_label=elabel[ekey],
                       exit_family=efam[ekey], risk=rname, **st)
            rows.append(row)
    # sort: top by mean among n>=100, then rest
    rows_n100 = [r for r in rows if r["n"] >= 100]
    rows_n100.sort(key=lambda r: -r["mean"])
    top20 = rows_n100[:20]
    pos_n100 = [r for r in rows_n100 if r["mean"] > 0]
    pos_any = [r for r in rows if r["mean"] is not None and r["mean"] > 0]
    passers = [r for r in rows if r["passes"]]
    strong = [r for r in rows if r["strong_pass"]]
    log(f"rows {len(rows)}; n>=100 rows {len(rows_n100)}; "
        f"positive mean n>=100 {len(pos_n100)}; positive any {len(pos_any)}; "
        f"pass bar {len(passers)}; strong {len(strong)}")
    doc = dict(
        round=10, t0=datetime.fromtimestamp(t0, timezone.utc).strftime("%Y-%m-%d"),
        t1=datetime.fromtimestamp(t1, timezone.utc).strftime("%Y-%m-%d"),
        mid_utc=mid, months=months,
        n_entry_variants=len(EV), n_exit_variants=len(EX),
        n_combinations=len(EV) * len(EX) * 2,
        entry_variants=[{k: val for k, val in v.items()} for v in EV],
        exit_variants=[dict(key=k, family=f, label=l) for k, f, l in EX],
        rule=dict(cost_rt=FEE, fee_usd=FEE_USD, stake=STAKE,
                  push_add=PUSH_ADD, push_window_s=3600, spacing_s=SPACING,
                  entry_window="[t0+24h, t1-168h]",
                  risk_on="one trade at a time; 2h wait after a loss past exit",
                  r24="prior 24h of 1-min bars before the entry minute plus entry price",
                  family7="no stop hold 7 days = exit 5_t168h (counted once)"),
        counts=dict(rows=len(rows), rows_n100=len(rows_n100),
                    positive_mean_n100=len(pos_n100),
                    positive_mean_any=len(pos_any),
                    pass_bar=len(passers), strong_pass=len(strong)),
        top20=top20, passers=passers, strong=strong,
        rows=rows,
        entry_counts={p: int(sum(len(entry_store.get(v["id"], {}).get(p, []))
                                for v in EV)) for p in PAIRS},
        seconds=round(time.time() - tt_all, 0),
    )
    Path(out_path).write_text(json.dumps(doc, indent=1))
    log(f"wrote {Path(out_path).name} ({doc['seconds']}s)")
    # print top 20
    print("\n=== TOP 20 ROWS (n >= 100, by mean net $) ===", flush=True)
    print(f"{'v':<16}{'exit':<14}{'risk':>4}{'n':>5}{'mean':>7}{'h1':>7}"
          f"{'h2':>7}{'win%':>6}{'loo':>7}  months / family", flush=True)
    for r in top20:
        mm = " ".join(f"{m[5:]}:{r['months'][m]['mean']:+.2f}"
                      if r['months'][m]['mean'] is not None else f"{m[5:]}: -"
                      for m in months)
        print(f"{r['v']:<16}{r['exit']:<14}{r['risk']:>4}{r['n']:>5}"
              f"{r['mean']:>+7.2f}{r['h1_mean']:>+7.2f}{r['h2_mean']:>+7.2f}"
              f"{r['win']:>6.1f}{r['loo_min_mean']:>+7.2f}  {mm} | "
              f"{r['family']}", flush=True)
    return doc


# ------------------------------------------------------------ luck test
def run_luck(cache_path, entries_path, db, t0, t1, R, results_path):
    z = np.load(cache_path)
    ez = np.load(entries_path)
    M0 = int(t0 // 60)
    N = int(t1 // 60) - M0
    mid = (t0 + t1) / 2.0
    d = datetime.fromtimestamp(t0, timezone.utc)
    end_d = datetime.fromtimestamp(t1, timezone.utc)
    months = []
    cur = d.replace(day=1)
    while cur <= end_d:
        ms = cur.strftime("%Y-%m")
        if ms not in months and ms <= end_d.strftime("%Y-%m") and ms >= d.strftime("%Y-%m"):
            months.append(ms)
        cur = (cur.replace(day=28) + __import__("datetime").timedelta(days=4)).replace(day=1)
    EV = entry_variants()
    EX = exit_variants()
    vids = [v["id"] for v in EV]
    ekeys = [k for k, f, l in EX]
    min_e = t0 + WARM
    max_e = t1 - MAX_H
    # shuffled records: dict key (rep, vid, ekey) -> list
    shuf = {}
    rng = np.random.default_rng(20261215)
    tt0 = time.time()
    for p in PAIRS:
        pkeys = [f"{vid}|{p}" for vid in vids if f"{vid}|{p}" in ez.files]
        if not pkeys:
            continue
        ct = time.time()
        ts, px, vol, sb = load_prints(p, db, t0, t1)
        if len(ts) < 100:
            continue
        bars_raw = {k: z[f"{p}|bar|{k}"] for k in ("O", "H", "L", "C", "V", "CNT")}
        feats = prep_features(bars_raw)
        eng = ExitEngine(ts, px, feats["H"], feats["L"], feats["C"], M0, N)
        # eligible print indices per UTC day, inside entry window
        day_of_print = (ts // 86400.0).astype(np.int64)
        ud, st, ct_arr = np.unique(day_of_print, return_index=True, return_counts=True)
        day_prints = {}
        for dd, a, c in zip(ud, st, ct_arr):
            lo = int(np.searchsorted(ts, max(min_e, dd * 86400.0), side="left"))
            hi = int(np.searchsorted(ts, min(max_e + 1.0, (dd + 1) * 86400.0), side="right"))
            if hi > lo:
                day_prints[int(dd)] = (lo, hi)
        for vid in vids:
            key = f"{vid}|{p}"
            if key not in ez.files:
                continue
            arr = ez[key]
            if len(arr) == 0:
                continue
            orig_t = arr[:, 1]
            orig_day = (orig_t // 86400.0).astype(np.int64)
            groups = {}
            for i, dd in enumerate(orig_day):
                groups.setdefault(int(dd), []).append(i)
            for rep in range(R):
                rs = np.random.default_rng(20261215 + 1000 * rep + 17 * PAIRS.index(p)
                                           + 31 * vids.index(vid))
                for dd, idxs in groups.items():
                    if int(dd) not in day_prints:
                        continue
                    lo, hi = day_prints[int(dd)]
                    m = len(idxs)
                    if hi - lo >= m:
                        sel = rs.choice(np.arange(lo, hi), size=m, replace=False)
                    else:
                        sel = rs.choice(np.arange(lo, hi), size=m, replace=True)
                    sel = np.sort(sel)
                    for j in sel:
                        j = int(j)
                        t_e = float(ts[j])
                        P = float(px[j])
                        b_e = int(t_e // 60.0) - M0
                        hi24 = feats["hi24"][b_e]
                        lo24 = feats["lo24"][b_e]
                        if not np.isfinite(hi24):
                            hi24 = P
                        if not np.isfinite(lo24):
                            lo24 = P
                        hi24 = max(hi24, P)
                        lo24 = min(lo24, P)
                        r24 = max((hi24 - lo24) / P, 1e-9)
                        res = eng.eval_entry(j, t_e, P, r24)
                        for ek in ekeys:
                            net, exit_ts, kind = res[ek]
                            shuf.setdefault((rep, vid, ek), []).append(
                                (p, t_e, exit_ts, net))
        log(f"  luck coin {p:<8} entries variants {len(pkeys)} in {time.time()-ct:.0f}s")
        del ts, px, vol, sb, feats, bars_raw, eng, day_prints
    # score each replicate
    out = dict(R=R, at=datetime.now(timezone.utc).isoformat(), reps=[])
    for rep in range(R):
        rows = []
        for vid in vids:
            for ek in ekeys:
                recs = shuf.get((rep, vid, ek), [])
                if not recs:
                    continue
                recs.sort(key=lambda x: (x[1], x[0]))
                for rname, sub in (("off", recs), ("on", apply_risk(recs))):
                    st = summarize(sub, mid, months)
                    rows.append(dict(v=vid, exit=ek, risk=rname, **st))
        n100 = [r for r in rows if r["n"] >= 100]
        passes = [r for r in rows if r["passes"]]
        pos100 = [r for r in n100 if r["mean"] > 0]
        best = max(rows, key=lambda r: r["mean"] if r["mean"] is not None else -1e9)
        rep_out = dict(rep=rep, rows=len(rows), rows_n100=len(n100),
                       pass_bar=len(passes),
                       positive_mean_n100=len(pos100),
                       best=dict(v=best["v"], exit=best["exit"],
                                 risk=best["risk"], n=best["n"],
                                 mean=best["mean"], h1=best["h1_mean"],
                                 h2=best["h2_mean"]))
        out["reps"].append(rep_out)
        log(f"  luck rep {rep}: rows {len(rows)} n>=100 {len(n100)} "
            f"positive n>=100 {len(pos100)} pass_bar {len(passes)} "
            f"best {best['v']} {best['exit']} {best['risk']} mean {best['mean']}")
    out["seconds"] = round(time.time() - tt0, 0)
    Path(results_path).write_text(json.dumps(out, indent=1))
    # merge into main results file
    if Path(HERE / "round10_results.json").exists():
        doc = json.loads((HERE / "round10_results.json").read_text())
        doc["luck"] = out
        (HERE / "round10_results.json").write_text(json.dumps(doc, indent=1))
    log(f"wrote {Path(results_path).name} ({out['seconds']}s)")


# ------------------------------------------------------------ selftest
def selftest():
    """Compare ExitEngine against a pure print loop on TRXUSD entries."""
    z = np.load(HERE / "round10_cache.npz")
    t0, t1 = unix(FRONT_T0), unix(FRONT_T1)
    M0 = int(t0 // 60)
    N = int(t1 // 60) - M0
    p = "TRXUSD"
    ts, px, vol, sb = load_prints(p, HERE / "prints.db", t0, t1)
    bars_raw = {k: z[f"{p}|bar|{k}"] for k in ("O", "H", "L", "C", "V", "CNT")}
    feats = prep_features(bars_raw)
    ev_t, ev_p = z[f"{p}|ev|t"], z[f"{p}|ev|p"]
    ent = map_direct_entries(ts, px, ev_t, ev_p, t0, t1)
    eng = ExitEngine(ts, px, feats["H"], feats["L"], feats["C"], M0, N)
    print(f"selftest: {len(ent)} TRX entries; checking first 12")
    bad = 0
    for (j, t_e, P) in ent[:12]:
        b_e = int(t_e // 60.0) - M0
        hi = feats["hi24"][b_e]
        lo = feats["lo24"][b_e]
        if not np.isfinite(hi):
            hi = P
        if not np.isfinite(lo):
            lo = P
        hi = max(hi, P)
        lo = min(lo, P)
        r24 = max((hi - lo) / P, 1e-9)
        got = eng.eval_entry(j, t_e, P, r24)
        cutoff = t_e + MAX_H
        k_end = int(np.searchsorted(ts, cutoff, side="right")) - 1
        # reference print loops
        def ref_trail(sf, trail, gf):
            ph = 0.0
            for k in range(j + 1, k_end + 1):
                r = float(px[k]) / P - 1.0
                lvl = -sf if (trail is None or ph <= 0) else max(-sf, (1 + ph) * (1 - trail) - 1)
                if r <= lvl:
                    return r, float(ts[k]), "stop", k
                if gf is not None and r >= gf:
                    return r, float(ts[k]), "goal", k
                if r > ph:
                    ph = r
            return float(px[k_end]) / P - 1.0, float(ts[k_end]), "time", k_end

        sf = r24
        o1 = ref_trail(sf, 0.005, 2 * r24)
        o2a = ref_trail(sf, 0.005, None)
        o2b = ref_trail(sf, 0.010, None)
        o4a = ref_trail(0.005, None, 0.05)
        o4b = ref_trail(0.005, None, 0.04)
        ref = {}
        ref["1_r7"] = (o1[0] * STAKE - FEE_USD, o1[1], o1[2])
        ref["2_trail0.5"] = (o2a[0] * STAKE - FEE_USD, o2a[1], o2a[2])
        ref["2_trail1.0"] = (o2b[0] * STAKE - FEE_USD, o2b[1], o2b[2])
        ref["4_g5_s0.5"] = (o4a[0] * STAKE - FEE_USD, o4a[1], o4a[2])
        ref["4_g4_s0.5"] = (o4b[0] * STAKE - FEE_USD, o4b[1], o4b[2])

        def ref_first(level):
            for k in range(j + 1, k_end + 1):
                if float(px[k]) / P - 1.0 >= level:
                    return k
            return None
        for key, mult in (("3_half0.5", 0.5), ("3_half1.0", 1.0)):
            kh = ref_first(mult * r24)
            if kh is not None and kh < o2a[3]:
                r = 0.5 * (float(px[kh]) / P - 1.0) + 0.5 * o2a[0]
            else:
                r = o2a[0]
            ref[key] = (r * STAKE - FEE_USD, o2a[1], o2a[2])
        for key, Hh in (("5_t15m", 0.25), ("5_t1h", 1.0), ("5_t4h", 4.0),
                        ("5_t24h", 24.0), ("5_t168h", 168.0)):
            k = int(np.searchsorted(ts, t_e + Hh * 3600.0, side="right")) - 1
            if k < j:
                k = j
            ref[key] = ((float(px[k]) / P - 1.0) * STAKE - FEE_USD,
                        float(ts[k]), "time")
        adds = {s: ref_first(s * r24) for s in (0.5, 1.0, 1.5)}

        def ref_scale(o):
            r_x, t_x, kind_x, k_x = o
            Px = float(px[k_x])
            tot = 0.25 * (Px / P - 1.0)
            nf = 1
            for s in (0.5, 1.0, 1.5):
                ka = adds[s]
                if ka is not None and ka < k_x:
                    tot += 0.25 * (Px / float(px[ka]) - 1.0)
                    nf += 1
            return tot * STAKE - FEE_USD * 0.25 * nf, float(ts[k_x]), kind_x
        ref["6_scale_r7"] = ref_scale(o1)
        ref["6_scale_trail"] = ref_scale(o2a)
        for k in ref:
            a, b = got[k], ref[k]
            if abs(a[0] - b[0]) > 1e-6 or abs(a[1] - b[1]) > 1e-3 or a[2] != b[2]:
                bad += 1
                print("MISMATCH", p, j, k, a, b)
    print(f"selftest done: {bad} mismatches")


# ------------------------------------------------------------ back mode
def back(shift):
    import harmony_back as hb
    ok, rep = hb.ready()
    if not ok:
        print(f"NOT READY: back tape is partial ({rep}); refusing to run")
        return 1
    t0 = unix("2026-01-01") + shift * 86400.0
    t1 = unix("2026-09-21")
    db = str(HERE / "prints_back.db")
    cache = str(HERE / f"round10_back_cache_s{shift}.npz")
    if not Path(cache).exists():
        log(f"back shift {shift}: building cache {Path(cache).name}")
        build_cache(db, t0, t1, cache, tag=f"back_s{shift}")
    out_path = str(HERE / f"round10_back_s{shift}.json")
    doc = run_search(cache, db, t0, t1, out_path)
    # also re-evaluate the front top rows (same v, exit, risk keys are rows in doc)
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "front"
    if cmd == "front":
        t0, t1 = unix(FRONT_T0), unix(FRONT_T1)
        run_search(str(HERE / "round10_cache.npz"), str(HERE / "prints.db"),
                   t0, t1, str(HERE / "round10_results.json"))
    elif cmd == "luck":
        R = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        t0, t1 = unix(FRONT_T0), unix(FRONT_T1)
        run_luck(str(HERE / "round10_cache.npz"),
                 str(HERE / "round10_results_entries.npz"),
                 str(HERE / "prints.db"), t0, t1, R,
                 str(HERE / "round10_luck.json"))
    elif cmd == "selftest":
        selftest()
    elif cmd == "back":
        shift = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        return back(shift)
    else:
        print("usage: round10.py front|luck [R]|selftest|back <shift>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
