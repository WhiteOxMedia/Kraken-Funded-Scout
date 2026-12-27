"""New entry families for the Round 12 contest race.

All signals are computed on closed bars and are simple enough for a phone alert:
15-minute, 5-minute and 4-hour bars.  No old Round 1-11 filters are reused.
Each function returns a list of (sig_minute, sig_price, strength) where
sig_minute is the index of the first 1-minute bar AFTER the signal bar closes.
"""
import numpy as np
import pandas as pd

T = 123 * 1440
T0 = 1786579200
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]


def load_bars():
    z = np.load("race_bars.npz")
    out = {}
    for p in COINS:
        out[p] = dict(O=z[f"{p}_O"].astype(np.float64),
                      H=z[f"{p}_H"].astype(np.float64),
                      L=z[f"{p}_L"].astype(np.float64),
                      C=z[f"{p}_C"].astype(np.float64),
                      V=z[f"{p}_V"].astype(np.float64))
    return out


def resample(bars, mins):
    n = T // mins
    O = bars["O"].reshape(n, mins)
    H = bars["H"].reshape(n, mins)
    L = bars["L"].reshape(n, mins)
    C = bars["C"].reshape(n, mins)
    V = bars["V"].reshape(n, mins)
    out = dict(O=O[:, 0].copy(), H=H.max(1), L=L.min(1), C=C[:, -1].copy(),
               V=V.sum(1), OK=V.sum(1) > 0, mins=mins)
    return out


def roll_mean_prev(x, w):
    cs = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(len(x), np.nan)
    if len(x) > w:
        out[w:] = (cs[len(x) - w:len(x)] - cs[:len(x) - w]) / w
    # above is wrong orientation: compute out[i] = mean(x[i-w:i])
    out = np.full(len(x), np.nan)
    if len(x) > w:
        out[w:] = (cs[w:len(x)] - cs[:len(x) - w]) / w
    return out


def roll_mean_cur(x, w):
    cs = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(len(x), np.nan)
    out[w:] = (cs[w + 1:len(x) + 1] - cs[1:len(x) - w + 1]) / w
    return out


def session_vwap(b, mins):
    n = len(b["C"])
    per_day = 1440 // mins
    tp = (b["H"] + b["L"] + b["C"]) / 3.0
    v = b["V"]
    out = np.full(n, np.nan)
    for d in range(0, n, per_day):
        sl = slice(d, min(d + per_day, n))
        cv = np.cumsum(v[sl])
        if cv[-1] <= 0:
            continue
        num = np.cumsum(tp[sl] * v[sl])
        with np.errstate(invalid="ignore", divide="ignore"):
            out[sl] = np.where(cv > 0, num / cv, np.nan)
    return out


def sig_squeeze_burst(bars, sq=0.75, volx=1.5, look=8, long=96, ratio=1.0):
    """15m volatility squeeze, then close above the prior 2h high on volume."""
    sigs = {}
    for p in COINS:
        b = resample(bars[p], 15)
        rng = (b["H"] - b["L"]) / b["C"]
        short = pd.Series(rng).rolling(look).mean().shift(1).to_numpy()
        longm = pd.Series(rng).rolling(long).mean().shift(1).to_numpy()
        volm = pd.Series(b["V"]).rolling(long).mean().shift(1).to_numpy()
        phigh = pd.Series(b["H"]).rolling(look).max().shift(1).to_numpy()
        cond = ((short < sq * longm) & (b["OK"]) & (b["C"] > phigh)
                & (b["V"] > volx * volm) & (b["C"] > b["O"]))
        cond &= np.isfinite(short) & np.isfinite(longm) & np.isfinite(phigh)
        idx = np.where(cond)[0]
        t = (idx + 1) * 15
        # no signal on the last incomplete day boundary
        ok = t < T - 60
        sigs[p] = [(int(ti), float(b["C"][i]),
                    float((b["C"][i] / phigh[i] - 1.0))) for ti, i in
                   zip(t[ok], idx[ok])]
    return sigs


def sig_vwap_hold(bars, touch=0.001, hold=4):
    """15m: above session VWAP for 4 bars, pullback to VWAP, close above it."""
    sigs = {}
    for p in COINS:
        b = resample(bars[p], 15)
        vw = session_vwap(b, 15)
        above = b["C"] > vw
        n = len(b["C"])
        cond = np.zeros(n, dtype=bool)
        for i in range(hold + 1, n):
            if not b["OK"][i] or not np.isfinite(vw[i]):
                continue
            if np.all(above[i - hold:i]) and b["L"][i] <= vw[i] * (1 + touch) \
                    and b["C"][i] > vw[i]:
                cond[i] = True
        idx = np.where(cond)[0]
        t = (idx + 1) * 15
        ok = t < T - 60
        sigs[p] = [(int(ti), float(b["C"][i]),
                    float(b["C"][i] / vw[i] - 1.0)) for ti, i in
                   zip(t[ok], idx[ok])]
        # keep first signal per UTC day
        keep = []
        seen = set()
        for s in sigs[p]:
            day = s[0] // 1440
            if day not in seen:
                seen.add(day)
                keep.append(s)
        sigs[p] = keep
    return sigs


def sig_trend_pullback(bars, pull=0.004, look15=16, ema_span=20):
    """4h trend up (close > EMA20 and EMA20 rising), 15m down bar then up bar
    after a pullback from the 4h high."""
    sigs = {}
    for p in COINS:
        b15 = resample(bars[p], 15)
        b4 = resample(bars[p], 240)
        c4 = pd.Series(b4["C"])
        ema = c4.ewm(span=ema_span, adjust=False).mean().to_numpy()
        trend4 = (b4["C"] > ema) & (ema > np.roll(ema, 1))
        trend4[0] = False
        # map each 15m bar to last completed 4h bar
        n15 = len(b15["C"])
        block = np.arange(n15) // 16
        last4 = block - 1
        ok_map = last4 >= 0
        tr = np.zeros(n15, dtype=bool)
        tr[ok_map] = trend4[last4[ok_map]]
        hi = pd.Series(b15["C"]).rolling(look15).max().shift(1).to_numpy()
        cond = (tr & b15["OK"] & (b15["C"] > b15["O"])
                & (np.roll(b15["C"], 1) < np.roll(b15["O"], 1))
                & (np.roll(b15["C"], 1) <= hi * (1 - pull))
                & (b15["C"] > np.roll(b15["C"], 1)))
        cond[:look15 + 2] = False
        idx = np.where(cond)[0]
        t = (idx + 1) * 15
        ok = t < T - 60
        # one per 4h block
        keep = []
        seen = set()
        for ti, i in zip(t[ok], idx[ok]):
            key = int(ti // 240)
            if key in seen:
                continue
            seen.add(key)
            keep.append((int(ti), float(b15["C"][i]),
                         float(b15["C"][i] / b15["C"][i - 1] - 1.0)))
        sigs[p] = keep
    return sigs


def sig_narrow_rise(bars, rise=0.004, q=0.10, look_rise=12, look_rank=288):
    """5m: range in the daily bottom 10%, while price rose over the last hour."""
    sigs = {}
    for p in COINS:
        b = resample(bars[p], 5)
        rng = (b["H"] - b["L"]) / b["C"]
        # rolling 10th percentile of range over 24h
        qv = pd.Series(rng).rolling(look_rank, min_periods=72).quantile(q).to_numpy()
        ret = np.full(len(b["C"]), np.nan)
        ret[look_rise:] = b["C"][look_rise:] / b["C"][:-look_rise] - 1.0
        cond = (b["OK"] & (rng <= qv * 1.05) & (ret >= rise)
                & (b["C"] > b["O"]))
        idx = np.where(cond)[0]
        t = (idx + 1) * 5
        ok = t < T - 60
        # keep first in each 60m window
        keep = []
        seen = set()
        for ti, i in zip(t[ok], idx[ok]):
            key = int(ti // 60)
            if key in seen:
                continue
            seen.add(key)
            keep.append((int(ti), float(b["C"][i]), float(ret[i])))
        sigs[p] = keep
    return sigs


def sig_red_vs_btc(bars, btc_move=0.004, red=0.004):
    """15m: BTC up >=0.4% over 4h while the coin is down >=0.4% over 4h;
    enter on a green 15m bar (first bar of the episode)."""
    b15 = {p: resample(bars[p], 15) for p in COINS}
    n = len(b15["BTCUSD"]["C"])
    ret = {}
    for p in COINS:
        c = b15[p]["C"]
        r = np.full(n, np.nan)
        r[16:] = c[16:] / c[:-16] - 1.0
        ret[p] = r
    cond_btc = ret["BTCUSD"] >= btc_move
    sigs = {}
    for p in COINS:
        if p == "BTCUSD":
            sigs[p] = []
            continue
        cond = cond_btc & (ret[p] <= -red) & b15[p]["OK"] & (b15[p]["C"] > b15[p]["O"])
        prev = np.roll(cond, 1); prev[0] = False
        newcond = cond & ~prev
        idx = np.where(newcond)[0]
        t = (idx + 1) * 15
        ok = t < T - 60
        keep = []
        seen = set()
        for ti, i in zip(t[ok], idx[ok]):
            key = int(ti // 240)
            if key in seen:
                continue
            seen.add(key)
            keep.append((int(ti), float(b15[p]["C"][i]), float(-ret[p][i])))
        sigs[p] = keep
    return sigs


RULES = {
    "squeeze_burst": sig_squeeze_burst,
    "vwap_hold": sig_vwap_hold,
    "trend_pullback": sig_trend_pullback,
    "narrow_rise": sig_narrow_rise,
    "red_vs_btc": sig_red_vs_btc,
}


if __name__ == "__main__":
    bars = load_bars()
    for name, fn in RULES.items():
        s = fn(bars)
        tot = sum(len(v) for v in s.values())
        print(f"{name:<15} total={tot:>6}  " +
              " ".join(f"{p[:3]}:{len(s[p])}" for p in COINS))
