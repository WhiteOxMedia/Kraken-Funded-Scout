"""Round 12 restart: full four-tier contest grid sweep.

One clean racer system.  Inputs: the four-month 1-minute tape, real spread per
coin (spread_table.json avg_pct / 100), tier rules, the clock.
All tiers are evaluated together for each grid row.  The grid is huge, so the
runner takes shard slices of the exact Cartesian product; every executed row is
saved (including failures) to race_grid_results.jsonl.
"""
import importlib.util
import itertools
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

T = 130 * 1440
T0 = 1786579200
DATA_PATH = Path(__file__).resolve().parent / "race_bars.npz"
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
BASE = {"ADAUSD": "ADA", "AVAXUSD": "AVAX", "BTCUSD": "BTC", "ETHUSD": "ETH",
        "HYPEUSD": "HYPE", "NEARUSD": "NEAR", "SOLUSD": "SOL", "SUIUSD": "SUI",
        "TAOUSD": "TAO", "TRXUSD": "TRX", "UNIUSD": "UNI", "XRPUSD": "XRP",
        "ZECUSD": "ZEC"}
STOP_GRID = np.array([0.0010, 0.0018, 0.0028, 0.0040, 0.0055, 0.0075,
                      0.0100, 0.0140, 0.0190, 0.0260, 0.0360, 0.0500])
PUSH_BUFFER = 0.0007
LAUNCHER = "sandbox/race_grid.py"

TIERS = {
    "1k": dict(start=1000.0, target=1120.0, floor=970.0, n_slots=1,
               slot=1000.0, push_usd=0.10, depth=5000.0, unit=1.0),
    "10k": dict(start=10000.0, target=11200.0, floor=9700.0, n_slots=2,
                slot=5000.0, push_usd=0.50, depth=25000.0, unit=10.0),
    "25k": dict(start=25000.0, target=28000.0, floor=24250.0, n_slots=5,
                slot=5000.0, push_usd=1.25, depth=25000.0, unit=25.0),
    "100k": dict(start=100000.0, target=112000.0, floor=97000.0, n_slots=20,
                 slot=5000.0, push_usd=5.00, depth=25000.0, unit=100.0),
}

RATCHETS = {
    "none": [],
    "anthony": [(0.04, 0.00), (0.08, 0.06), (0.11, 0.10)],
    "tight": [(0.03, 0.00), (0.06, 0.03), (0.09, 0.06), (0.11, 0.10)],
    "loose": [(0.06, 0.00), (0.10, 0.06)],
    "step2": [(0.04, 0.00), (0.07, 0.04), (0.10, 0.07), (0.11, 0.10)],
    "step3": [(0.02, 0.00), (0.04, 0.02), (0.06, 0.04), (0.08, 0.06),
              (0.10, 0.08), (0.11, 0.10)],
}

# ── Grid axes ────────────────────────────────────────────────────────────
PUSH_VALUES = [0.10, 0.50, 1.25, 5.00]      # tier's own and the other three
GOALS = [None, 0.010, 0.015, 0.020, 0.030, 0.040, 0.050, 0.065, 0.080,
         0.100, 0.120, 0.150]
STOPS = [0.0010, 0.0018, 0.0028, 0.0040, 0.0055, 0.0075,
         0.0100, 0.0140, 0.0190, 0.0260, 0.0360, 0.0500]
TRAILS = [None, 0.0050, 0.010, 0.015, 0.020, 0.030, 0.040, 0.060]
HOLDS = [30, 60, 120, 240, 1440, 2880, 4320, 7200, 14400]  # minutes
PARTIALS = [
    ("none", None),
    ("half1", [(0.5, 0.010)]),
    ("half2", [(0.5, 0.020)]),
    ("half3", [(0.5, 0.030)]),
]
LADDERS = [
    ("none", []),
    ("2step", [(0.5, 0.020), (0.25, 0.050)]),
    ("3step", [(0.4, 0.010), (0.3, 0.030), (0.3, 0.060)]),
    ("trail2", [(0.5, 0.020)]),
]
RISKS = [
    ("cushion", 0.15), ("cushion", 0.25), ("cushion", 0.40),
    ("dollar", 5.0), ("dollar", 7.5), ("dollar", 10.0),
    ("dollar", 15.0), ("dollar", 20.0),
    ("percent", 0.005), ("percent", 0.010), ("percent", 0.015),
    ("percent", 0.020), ("last_shot", 0.50),
]
FILTERS = ["none", "depth", "loudest_hours", "min_payoff_10", "btc_trend",
           "vol_confirm", "spread_filter", "anti_chase", "session_open"]
# Active gate list used by Overwatch. min_payoff_10 blocked 0 entries and
# matched "none" exactly, so it is removed from the active list. It stays in
# FILTERS only so old saved grid row numbers still decode the same way.
ACTIVE_GATES = [g for g in FILTERS if g != "min_payoff_10"]
FLOOR_LOCKS = list(RATCHETS.keys())
DAYS = list(range(130))  # every day of the tape: 13 Aug - 20 Dec 2026 (130 starts)
TRIES = DAYS


LIVE_SCOUT = Path(r"C:\Users\birds\Workspace\kraken_scout")
_FEATURE_CACHE = {}


def _tape_tag(D=None):
    name = getattr(D, "tape_name", None) if D is not None else None
    if not name:
        name = Path(DATA_PATH).name
    return "back" if "back" in str(name).lower() else "front"


def pattern_events_for(D=None):
    tag = _tape_tag(D)
    key = ("pattern_events", tag)
    if key not in _FEATURE_CACHE:
        p = Path(__file__).resolve().parent / f"pattern_{tag}_events.json"
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
            ev = doc.get("events") or {}
        except Exception:
            ev = {}
        _FEATURE_CACHE[key] = ev
    return _FEATURE_CACHE[key]


def pattern_masks_for(D=None):
    tag = _tape_tag(D)
    key = ("pattern_masks", tag)
    if key not in _FEATURE_CACHE:
        p = Path(__file__).resolve().parent / f"pattern_{tag}.npz"
        try:
            z = np.load(p)
            _FEATURE_CACHE[key] = {k: z[k] for k in z.files}
        except Exception:
            _FEATURE_CACHE[key] = {}
    return _FEATURE_CACHE[key]


def history_features_for(D=None):
    tag = _tape_tag(D)
    key = ("history_features", tag)
    if key not in _FEATURE_CACHE:
        p = Path(__file__).resolve().parent / f"history_cache_{tag}.npz"
        try:
            z = np.load(p)
            _FEATURE_CACHE[key] = {k: z[k] for k in z.files}
        except Exception:
            _FEATURE_CACHE[key] = {}
    return _FEATURE_CACHE[key]


def history_thresholds():
    key = ("history_thresholds",)
    if key not in _FEATURE_CACHE:
        p = Path(__file__).resolve().parent / "history_thresholds.json"
        try:
            _FEATURE_CACHE[key] = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            _FEATURE_CACHE[key] = {}
    return _FEATURE_CACHE[key]


def live_coin_history():
    key = ("live_coin_history",)
    if key not in _FEATURE_CACHE:
        try:
            if str(LIVE_SCOUT) not in sys.path:
                sys.path.insert(0, str(LIVE_SCOUT))
            spec = importlib.util.spec_from_file_location(
                "live_kraken_coin_history_racer", LIVE_SCOUT / "coin_history.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _FEATURE_CACHE[key] = mod
        except Exception:
            _FEATURE_CACHE[key] = None
    return _FEATURE_CACHE[key]


def use_tape(path, t0, days):
    """Point the simulator at another tape (for the back tape).

    Call before creating Data / worker globals.  race_grid_core imported T by
    value, so a separate back-tape runner must also set core.T = rg.T.
    """
    global T, T0, DAYS, TRIES, DATA_PATH
    T = int(days) * 1440
    T0 = int(t0)
    DAYS = list(range(int(days)))
    TRIES = DAYS
    DATA_PATH = Path(path)


def _entry_variants():
    v = []
    # our previous five new ideas
    for look in (8, 12, 16, 24, 32, 48):
        for sq in (0.50, 0.65, 0.80, 0.95):
            for vx in (1.2, 1.5, 2.0):
                v.append(("squeeze_burst", dict(look=look, sq=sq, vx=vx)))
    for hold in (2, 3, 4, 6):
        for touch in (0.0, 0.001, 0.002, 0.005):
            v.append(("vwap_hold", dict(hold=hold, touch=touch)))
    for ema in (10, 20, 40):
        for pull in (0.002, 0.004, 0.006, 0.010, 0.015):
            for l15 in (8, 16, 32):
                v.append(("trend_pullback", dict(ema=ema, pull=pull, l15=l15)))
    for lr in (6, 12, 24, 48):
        for rise in (0.002, 0.004, 0.006, 0.010):
            for q in (0.05, 0.10, 0.20):
                v.append(("narrow_rise", dict(lr=lr, rise=rise, q=q)))
    for bm in (0.002, 0.004, 0.006, 0.010):
        for red in (0.002, 0.004, 0.006, 0.010):
            for lb in (8, 16, 32):
                v.append(("red_vs_btc", dict(bm=bm, red=red, lb=lb)))
    # Anthony's list
    for look in (8, 12, 16, 24, 32, 48):
        for sq in (0.50, 0.65, 0.80, 0.95):
            for b in (0.004, 0.008, 0.014):
                v.append(("squeeze_burst2", dict(look=look, sq=sq, b=b)))
    for mins in range(1, 61):
        for mv in (0.002, 0.003, 0.005, 0.008, 0.012, 0.018, 0.025, 0.035,
                   0.050):
            v.append(("thrust", dict(mins=mins, mv=mv)))
    for lb in range(1, 61):
        v.append(("breakout", dict(lb=lb)))
    for hh in range(24):
        v.append(("time_window", dict(hh=hh)))
    for lag in range(1, 61):
        for lead in ("BTCUSD", "ETHUSD"):
            v.append(("lead_lag", dict(lag=lag, lead=lead)))
    for look in (8, 16, 32, 64):
        for drop in (0.02, 0.04, 0.06, 0.10):
            for bo in (0.003, 0.006, 0.010):
                v.append(("washout_bounce", dict(look=look, drop=drop, bo=bo)))
    for br in (0.50, 0.60, 0.70, 0.80):
        for lb in (4, 16, 48):
            v.append(("market_wide_rise", dict(br=br, lb=lb)))
    for win in (16, 64, 96, 384):
        for g in (0.010, 0.020, 0.030, 0.050):
            for pb in (0.002, 0.005, 0.010):
                v.append(("reenter_winner", dict(win=win, g=g, pb=pb)))
    for sc in (0.4, 0.6, 0.8):
        v.append(("percoin_scaled", dict(sc=sc)))
    return v


ENTRY_VARIANTS = _entry_variants()
ENTRY_ID = {str(x): i for i, x in enumerate(ENTRY_VARIANTS)}

# exact Cartesian product count (each grid row is one combination; each row runs
# all four tiers and 123 start days)
N_STRATEGY = (len(ENTRY_VARIANTS) * len(PUSH_VALUES) * len(GOALS) *
              len(STOPS) * len(TRAILS) * len(HOLDS) * len(PARTIALS) *
              len(LADDERS) * len(RISKS) * len(FILTERS) * len(FLOOR_LOCKS))
N_TIER_ROWS = N_STRATEGY * len(TIERS)
N_ATTEMPTS = N_TIER_ROWS * len(DAYS)


def grid_size():
    return dict(entry_variants=len(ENTRY_VARIANTS), push=len(PUSH_VALUES),
                goals=len(GOALS), stops=len(STOPS), trails=len(TRAILS),
                holds=len(HOLDS), partials=len(PARTIALS),
                ladders=len(LADDERS), risks=len(RISKS),
                filters=len(FILTERS), floor_locks=len(FLOOR_LOCKS),
                tiers=len(TIERS), days=len(DAYS),
                strategy_rows=N_STRATEGY, tier_rows=N_TIER_ROWS,
                attempts=N_ATTEMPTS)


# ── Shared data ──────────────────────────────────────────────────────────
class Data:
    def __init__(self):
        z = np.load(DATA_PATH)
        self.tape_name = Path(DATA_PATH).name
        self.bars = {}
        for p in COINS:
            self.bars[p] = {k: z[f"{p}_{k}"].astype(np.float64) for k in "OHLCV"}
        self.b15 = {p: self._res(self.bars[p], 15) for p in COINS}
        self.b5 = {p: self._res(self.bars[p], 5) for p in COINS}
        self.b4 = {p: self._res(self.bars[p], 240) for p in COINS}
        self.avg15 = {}
        self.volmed20 = {}
        for p in COINS:
            b = self.bars[p]
            u = b["V"] * b["C"]
            cs = np.concatenate([[0.0], np.cumsum(u)])
            a = np.zeros(T)
            a[15:] = (cs[16:] - cs[1:T - 14]) / 15.0
            self.avg15[p] = a
            v = pd.Series(b["V"]).rolling(20, min_periods=5).median().to_numpy()
            self.volmed20[p] = np.where(np.isfinite(v), v, 0.0)
        # real spread per coin from spread_table.json (round-trip fraction)
        sp = {}
        for path in (Path(__file__).resolve().parent / "spread_table.json",
                     Path(r"C:\Users\birds\Workspace\kraken_scout\spread_table.json"),
                     Path("spread_table.json")):
            if path.exists():
                d = json.loads(path.read_text(encoding="utf-8"))
                sp = d.get("pairs", {})
                break
        self.cost = {}
        vals = []
        for p in COINS:
            k = BASE[p]
            ent = sp.get(k) or sp.get(k + "USD") or {}
            pct = float(ent.get("avg_pct", 0.08))  # percent
            f = max(1e-5, pct / 100.0)
            self.cost[p] = f
            vals.append(f)
        med = float(np.median(vals))
        self.spread_ok = {p: self.cost[p] <= med for p in COINS}
        # loudest UTC hours by total USD turnover
        hour_usd = np.zeros(24)
        for p in COINS:
            b = self.bars[p]
            u = (b["V"] * b["C"]).reshape(T // 1440, 1440)
            hu = u.reshape(T // 1440, 24, 60).sum(axis=(0, 2))
            hour_usd += hu
        self.loud_hours = set(np.argsort(hour_usd)[-4:].tolist())
        self.btc_uptrend = self._btc_trend()
        self.sig_cache = {}
        self.entry_cache = {}
        self.out_cache = {}

    @staticmethod
    def _res(bars, mins):
        n = T // mins
        O = bars["O"].reshape(n, mins); H = bars["H"].reshape(n, mins)
        L = bars["L"].reshape(n, mins); C = bars["C"].reshape(n, mins)
        V = bars["V"].reshape(n, mins)
        return dict(O=O[:, 0].copy(), H=H.max(1), L=L.min(1), C=C[:, -1].copy(),
                    V=V.sum(1), OK=V.sum(1) > 0, mins=mins)

    def _btc_trend(self):
        b = self.b15["BTCUSD"]
        c = pd.Series(b["C"])
        ema = c.ewm(span=20, adjust=False).mean().to_numpy()
        tr = (b["C"] > ema) & (ema > np.roll(ema, 1))
        n15 = len(b["C"])
        m = np.repeat(tr[:n15], 15)
        out = np.zeros(T, dtype=bool)
        m = m[:T]
        out[:len(m)] = m
        return out


def roll_mean_prev(x, w):
    cs = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(len(x), np.nan)
    if len(x) > w:
        out[w:] = (cs[w:len(x)] - cs[:len(x) - w]) / w
    return out


def session_vwap(b, mins):
    n = len(b["C"]); per_day = 1440 // mins
    tp = (b["H"] + b["L"] + b["C"]) / 3.0
    v = b["V"]; out = np.full(n, np.nan)
    for d in range(0, n, per_day):
        sl = slice(d, min(d + per_day, n))
        cv = np.cumsum(v[sl])
        with np.errstate(invalid="ignore", divide="ignore"):
            out[sl] = np.where(cv > 0, np.cumsum(tp[sl] * v[sl]) / cv, np.nan)
    return out


def _ret(x, n):
    r = np.full(len(x), np.nan)
    if len(x) > n:
        r[n:] = x[n:] / x[:-n] - 1.0
    return r


def signals_for(D, fam, p, timing=None):
    """Return dict coin -> sorted list (sig_minute, sig_price, strength)."""
    tkey = None
    if timing:
        tkey = tuple((c, int((timing.get(c) or {}).get("thrust_mins", 0)),
                      round(float((timing.get(c) or {}).get("thrust_move", 0.0)), 9))
                     for c in COINS)
    key = (fam, tuple(sorted(p.items())), tkey)
    if key in D.sig_cache:
        return D.sig_cache[key]
    out = {c: [] for c in COINS}
    if fam == "thrust":
        N = int(p["mins"]); mv = float(p["mv"])
        for c in COINS:
            tk = timing.get(c) if timing else None
            Nc = int(tk.get("thrust_mins", N)) if tk else N
            mvc = float(tk.get("thrust_move", mv)) if tk else mv
            b = D.bars[c]
            r = _ret(b["C"], Nc)
            cond = (r >= mvc) & (b["C"] > b["O"])
            idx = np.where(cond)[0]
            t = idx + 1
            ok = t < T - 60
            out[c] = [(int(ti), float(b["C"][i]), float(r[i]))
                      for ti, i in zip(t[ok], idx[ok])]
    elif fam == "hump":
        # Causal up/down hump: buy after close rises threshold from the swing
        # low; wait for a fall of threshold from the swing high before the next
        # hump.  Uses 5-minute bars, same as the hump measurement scan.
        th = float(p.get("threshold", 0.02))
        for c in COINS:
            b = D.b5[c]
            C = b["C"]
            OK = b["OK"]
            n = len(C)
            hunting = True
            low = float("inf")
            high = float("-inf")
            keep = []
            for i in range(n):
                if not OK[i] or not np.isfinite(C[i]) or C[i] <= 0:
                    continue
                cv = float(C[i])
                if hunting:
                    if cv < low:
                        low = cv
                    if low > 0 and cv >= low * (1.0 + th):
                        tt = (i + 1) * 5
                        if tt < T - 60:
                            keep.append((int(tt), cv, float(cv / low - 1.0)))
                        hunting = False
                        high = cv
                else:
                    if cv > high:
                        high = cv
                    if high > 0 and cv <= high * (1.0 - th):
                        hunting = True
                        low = cv
            out[c] = keep
    elif fam == "breakout":
        lb = int(p["lb"])
        for c in COINS:
            b = D.bars[c]
            H = pd.Series(b["H"]).rolling(lb).max().shift(1).to_numpy()
            cond = (b["C"] > H) & (b["C"] > b["O"]) & np.isfinite(H)
            idx = np.where(cond)[0]; t = idx + 1; ok = t < T - 60
            out[c] = [(int(ti), float(b["C"][i]), float(b["C"][i] / H[i] - 1))
                      for ti, i in zip(t[ok], idx[ok])]
    elif fam == "time_window":
        hh = int(p["hh"])
        for c in COINS:
            b = D.b15[c]
            n = len(b["C"])
            minutes = (np.arange(n) + 1) * 15
            cond = ((minutes % 1440) // 60 == hh) & b["OK"] & (b["C"] > b["O"])
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            out[c] = [(int(ti), float(b["C"][i]), 0.0)
                      for ti, i in zip(t[ok], idx[ok])]
    elif fam == "lead_lag":
        lag = int(p["lag"]); lead = p["lead"]
        lb = D.bars[lead]
        rb = _ret(lb["C"], lag)
        for c in COINS:
            if c == lead:
                continue
            b = D.bars[c]; rc = _ret(b["C"], lag)
            cond = (rb >= 0.004) & (rc < rb - 0.002) & (b["C"] > b["O"])
            idx = np.where(cond)[0]; t = idx + 1; ok = t < T - 60
            out[c] = [(int(ti), float(b["C"][i]), float(rb[i] - rc[i]))
                      for ti, i in zip(t[ok], idx[ok])]
    elif fam in ("squeeze_burst", "squeeze_burst2"):
        look = int(p["look"]); sq = float(p["sq"])
        for c in COINS:
            b = D.b15[c]
            rng = (b["H"] - b["L"]) / b["C"]
            short = pd.Series(rng).rolling(look).mean().shift(1).to_numpy()
            longm = pd.Series(rng).rolling(max(look * 4, 24)).mean().shift(1).to_numpy()
            ph = pd.Series(b["H"]).rolling(look).max().shift(1).to_numpy()
            if fam == "squeeze_burst":
                vx = float(p["vx"])
                vm = pd.Series(b["V"]).rolling(max(look * 4, 24)).mean().shift(1).to_numpy()
                cond = (short < sq * longm) & b["OK"] & (b["C"] > ph) & (b["V"] > vx * vm) & (b["C"] > b["O"])
            else:
                bmove = float(p["b"])
                cond = (short < sq * longm) & b["OK"] & (b["C"] > ph * (1 - 0.0)) & ((b["C"] / b["O"] - 1) >= bmove) & (b["C"] > b["O"])
            cond &= np.isfinite(short) & np.isfinite(longm) & np.isfinite(ph)
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            out[c] = [(int(ti), float(b["C"][i]), float(b["C"][i] / ph[i] - 1))
                      for ti, i in zip(t[ok], idx[ok])]
    elif fam == "vwap_hold":
        hold = int(p["hold"]); touch = float(p["touch"])
        for c in COINS:
            b = D.b15[c]; vw = session_vwap(b, 15)
            above = b["C"] > vw; n = len(b["C"]); cond = np.zeros(n, bool)
            for i in range(hold + 1, n):
                if b["OK"][i] and np.isfinite(vw[i]) and np.all(above[i - hold:i]) and b["L"][i] <= vw[i] * (1 + touch) and b["C"][i] > vw[i]:
                    cond[i] = True
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                d = int(ti // 1440)
                if d not in seen:
                    seen.add(d); keep.append((int(ti), float(b["C"][i]), float(b["C"][i] / vw[i] - 1)))
            out[c] = keep
    elif fam == "trend_pullback":
        ema_s = int(p["ema"]); pull = float(p["pull"]); look15 = int(p["l15"])
        for c in COINS:
            b = D.b15[c]; b4 = D.b4[c]
            c4 = pd.Series(b4["C"])
            ema = c4.ewm(span=ema_s, adjust=False).mean().to_numpy()
            tr4 = (b4["C"] > ema) & (ema > np.roll(ema, 1)); tr4[0] = False
            n15 = len(b["C"]); block = np.arange(n15) // 16; last4 = block - 1
            tr = np.zeros(n15, bool); okm = last4 >= 0
            tr[okm] = tr4[last4[okm]]
            hi = pd.Series(b["C"]).rolling(look15).max().shift(1).to_numpy()
            cond = (tr & b["OK"] & (b["C"] > b["O"]) &
                    (np.roll(b["C"], 1) < np.roll(b["O"], 1)) &
                    (np.roll(b["C"], 1) <= hi * (1 - pull)) &
                    (b["C"] > np.roll(b["C"], 1)))
            cond[:look15 + 2] = False
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 240)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(b["C"][i] / b["C"][i - 1] - 1)))
            out[c] = keep
    elif fam == "narrow_rise":
        lr = int(p["lr"]); rise = float(p["rise"]); q = float(p["q"])
        for c in COINS:
            b = D.b5[c]
            rng = (b["H"] - b["L"]) / b["C"]
            qv = pd.Series(rng).rolling(288, min_periods=72).quantile(q).to_numpy()
            ret = _ret(b["C"], lr)
            cond = b["OK"] & (rng <= qv * 1.05) & (ret >= rise) & (b["C"] > b["O"])
            idx = np.where(cond)[0]; t = (idx + 1) * 5; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 60)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(ret[i])))
            out[c] = keep
    elif fam == "red_vs_btc":
        bm = float(p["bm"]); red = float(p["red"]); lb = int(p["lb"])
        rbtc = _ret(D.b15["BTCUSD"]["C"], lb)
        for c in COINS:
            if c == "BTCUSD":
                continue
            b = D.b15[c]; r = _ret(b["C"], lb)
            cond = (rbtc >= bm) & (r <= -red) & b["OK"] & (b["C"] > b["O"])
            prev = np.roll(cond, 1); prev[0] = False
            idx = np.where(cond & ~prev)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 240)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(-r[i])))
            out[c] = keep
    elif fam == "washout_bounce":
        look = int(p["look"]); drop = float(p["drop"]); bo = float(p["bo"])
        for c in COINS:
            b = D.b15[c]; n = len(b["C"])
            prev_ret = np.full(n, np.nan)
            prev_ret[look:] = b["C"][look:] / b["C"][:-look] - 1.0
            turn = np.full(n, np.nan)
            turn[1:] = b["C"][1:] / b["C"][:-1] - 1.0
            cond = (prev_ret <= -drop) & (turn >= bo) & b["OK"] & (b["C"] > b["O"])
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 240)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(turn[i])))
            out[c] = keep
    elif fam == "market_wide_rise":
        br = float(p["br"]); lb = int(p["lb"])
        r = {c: _ret(D.b15[c]["C"], lb) for c in COINS}
        arr = np.vstack([r[c] for c in COINS])
        breadth = np.mean(arr > 0.0, axis=0)
        for c in COINS:
            b = D.b15[c]
            cond = (breadth >= br) & np.isfinite(r[c]) & (r[c] > 0.0) & b["OK"] & (b["C"] > b["O"])
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 480)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(r[c][i])))
            out[c] = keep
    elif fam == "reenter_winner":
        win = int(p["win"]); g = float(p["g"]); pb = float(p["pb"])
        for c in COINS:
            b = D.b15[c]; n = len(b["C"])
            hi = pd.Series(b["C"]).rolling(win).max().shift(1).to_numpy()
            gain = np.full(n, np.nan); gain[win:] = hi[win:] / b["C"][:-win] - 1.0
            pull = np.full(n, np.nan); pull[1:] = b["C"][1:] / b["C"][:-1] - 1.0
            cond = (gain >= g) & (pull <= -pb) & (b["C"] > b["O"]) & b["OK"]
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 240)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(gain[i])))
            out[c] = keep
    elif fam == "percoin_scaled":
        sc = float(p["sc"]); look15 = 16
        for c in COINS:
            b = D.b15[c]; b4 = D.b4[c]
            # early history 42 days: median 15m range; frozen before later data
            cut = 42 * 96
            med_rng = float(np.nanmedian((b["H"][:cut] - b["L"][:cut]) / b["C"][:cut]))
            pull = max(0.001, sc * med_rng * 3.0)
            c4 = pd.Series(b4["C"]); ema = c4.ewm(span=20, adjust=False).mean().to_numpy()
            tr4 = (b4["C"] > ema) & (ema > np.roll(ema, 1)); tr4[0] = False
            n15 = len(b["C"]); block = np.arange(n15) // 16; last4 = block - 1
            tr = np.zeros(n15, bool); okm = last4 >= 0; tr[okm] = tr4[last4[okm]]
            hi = pd.Series(b["C"]).rolling(look15).max().shift(1).to_numpy()
            cond = (tr & b["OK"] & (b["C"] > b["O"]) & (np.roll(b["C"], 1) < np.roll(b["O"], 1)) &
                    (np.roll(b["C"], 1) <= hi * (1 - pull)) & (b["C"] > np.roll(b["C"], 1)))
            cond[:look15 + 2] = False
            idx = np.where(cond)[0]; t = (idx + 1) * 15; ok = t < T - 60
            keep = []; seen = set()
            for ti, i in zip(t[ok], idx[ok]):
                k = int(ti // 240)
                if k in seen:
                    continue
                seen.add(k); keep.append((int(ti), float(b["C"][i]), float(pull)))
            out[c] = keep
    elif fam == "pair_follow":
        # Pair predictor: leader A makes the watched thrust move; follower B
        # is entered after the measured lag.  relation=+1 means A and B move
        # together (A up -> B up); relation=-1 means they move opposite
        # (A down -> B up, the long-only side of an opposite pair).
        lead = p["lead"]; follow = p["follow"]
        lag = max(0, int(p.get("lag", 0)))
        relation = 1 if int(p.get("relation", 1)) >= 0 else -1
        wm = int(p.get("watch_mins", 24))
        wv = float(p.get("watch_move", 0.025))
        lb = D.bars[lead]; fb = D.bars[follow]
        r = _ret(lb["C"], wm)
        if relation > 0:
            cond = np.isfinite(r) & (r >= wv) & (lb["C"] > lb["O"])
        else:
            cond = np.isfinite(r) & (r <= -wv) & (lb["C"] < lb["O"])
        idx = np.where(cond)[0]
        j = idx + lag
        t = idx + 1 + lag
        ok = (t < T - 60) & (j < T) & np.isfinite(fb["C"][np.minimum(j, T - 1)]) & \
             (fb["C"][np.minimum(j, T - 1)] > 0)
        out[follow] = [(int(ti), float(fb["C"][ji]), float(abs(r[ii])))
                       for ti, ji, ii in zip(t[ok], j[ok], idx[ok])]
    elif fam == "pattern_setup":
        # Standalone entry from live patterns.py episodes.  Long-only: use
        # bullish directions; the caller chooses the pattern variant.
        variant = str(p.get("variant", "all_bullish"))
        min_conf = float(p.get("min_conf", 0.0))
        max_dur = p.get("max_dur_min")
        sets = {
            "reversal": {"double_bottom", "inverse_head_and_shoulders"},
            "candles": {"hammer", "bullish_engulfing", "morning_star"},
            "trend": {"uptrend"},
            "support": {"at_support"},
            "overall_bias": {"overall_bias_bullish"},
            "all_bullish": {"double_bottom", "inverse_head_and_shoulders",
                            "hammer", "bullish_engulfing", "morning_star",
                            "uptrend", "at_support", "overall_bias_bullish"},
        }
        allow = sets.get(variant, sets["all_bullish"])
        evs = pattern_events_for(D)
        for c in COINS:
            keep = []
            for e in evs.get(c, []):
                if int(e.get("direction", 0)) <= 0:
                    continue
                if str(e.get("pattern")) not in allow:
                    continue
                if float(e.get("confidence", 50.0)) < min_conf:
                    continue
                if max_dur is not None and int(e.get("dur_min", 0)) > int(max_dur):
                    continue
                tt = int(e["t"])
                if tt >= T - 60:
                    continue
                px = float(e.get("last_close", 0.0))
                if not np.isfinite(px) or px <= 0:
                    continue
                keep.append((tt, px, float(e.get("confidence", 50.0))))
            out[c] = keep
    elif fam == "history_setup":
        # Standalone entry from per-coin history features (live coin_history
        # capacity plus own move / usual move size / spread / hour history).
        mode = str(p.get("mode", "combo"))
        mult = float(p.get("mult", 1.5))
        move_thresh = float(p.get("move_thresh", 0.025))
        orb = float(p.get("order_buffer", 1000.0))
        feats = history_features_for(D)
        th = history_thresholds()
        for c in COINS:
            C15 = D.b15[c]["C"]
            r1 = feats.get(f"{c}_ret1h")
            if r1 is None:
                out[c] = []
                continue
            n15 = min(len(C15), len(r1))
            r4 = feats[f"{c}_ret4h"][:n15]
            u1 = feats[f"{c}_usual1h"][:n15]
            u4 = feats[f"{c}_usual4h"][:n15]
            hb = feats[f"{c}_hour_bias"][:n15]
            hu = feats[f"{c}_hour_up"][:n15]
            sp = feats[f"{c}_spread"][:n15]
            cap = feats[f"{c}_capacity"][:n15]
            cd = feats[f"{c}_capacity_days"][:n15]
            spread_cut = float(th.get("spread_cut_frac", 0.0003))
            usual_cut = float(th.get("usual4h_cut", 0.007))
            if mode == "move":
                cond = np.isfinite(r4) & (r4 >= move_thresh)
            elif mode == "size":
                cond = (np.isfinite(r1) & np.isfinite(u1) & (r1 > 0) &
                        (np.abs(r1) >= mult * u1))
            elif mode == "hour":
                cond = (np.isfinite(r4) & np.isfinite(hb) &
                        (hb > 0) & (r4 > 0))
            elif mode == "spread":
                cond = (np.isfinite(r4) & (sp <= spread_cut) & (r4 > 0))
            elif mode == "capacity":
                cond = (np.isfinite(r4) & (cap >= orb) & (cd >= 2) & (r4 > 0))
            else:  # combo
                cond = (np.isfinite(r4) & np.isfinite(u4) & np.isfinite(hb) &
                        (r4 > 0) & (r4 >= mult * u4) & (hb > 0) &
                        (sp <= spread_cut) & (cap >= orb) & (cd >= 2))
            cond = cond & np.isfinite(C15[:n15])
            idx = np.where(cond)[0]
            idx = idx[idx >= 16]
            keep = []; seen_h = set()
            for i in idx:
                ti = int((i + 1) * 15)
                if ti >= T - 60:
                    continue
                kh = int(ti // 60)
                if kh in seen_h:
                    continue
                seen_h.add(kh)
                px = float(C15[i])
                if not np.isfinite(px) or px <= 0:
                    continue
                keep.append((ti, px, float(r4[i])))
            out[c] = keep
    D.sig_cache[key] = out
    return out
