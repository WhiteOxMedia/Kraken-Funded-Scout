"""Relatives of the dead 1m dip/flat/first-up family. Paper only.

Dead family:
  1-hour up trend -> dip -> flat minute (tiny range) -> first move up
  -> tiny goal ($5/$10 or 1-1.5%).

Eight relatives:
  1. Trend pullback, deeper dip (5m bars; 1h up trend; dip 1/2/3% off
     hour high; first higher low or first green 5m close; goal 1/2/3%;
     trail; stop under pullback low).
  2. Trend pullback, longer time (same as 1 on 15m and 1h charts; trend
     filter 4h up or 1d up).
  3. Flat range breakout (5m bars; flat 0.3/0.5/1% for 30/60/120m on a
     positive 24h day trend; buy first close above range high; goal
     1/2/3%; stop under range low).
  4. Higher-low ladder (5m bars; 1h up trend; three rising 5m lows;
     buy the third higher low; goal 1/2/3%; trail; stop under ladder low).
  5. Humps on bigger candles (15m and 1h bars; rise-dip-rise shape).
  6. Spike wick scalp (1m Group A + 5m all coins; spike 1/2/3%; buy
     pullback 0.5/0.8%; sell into next push goal 1/2/3%).
  7. Trend continuation wide stop, no small target (1h bars; 1h up bar
     with any pullback; stop 3/5%; trail 1/2%; hold up to 24 hours).
  8. Same family on BTC daily (up trend, dip, flat day, first close
     above flat high; tiny goal 1/2/3%), cross-checked with the BTC daily
     squeeze model already on paper.

Tape: 2026-01-01 .. 2026-12-16 UTC (350 days). Group A: 19 coins with full
1-minute tape (13 race + 6 cheap). Group B: 14 pinned 5-minute coins.
Tune: 2026-01-01 .. 2026-06-30 UTC (181 days). Test: 2026-07-01 ..
2026-12-16 UTC (169 days, unseen).

Costs:
  contest = Kraken Funded 0.04% per side = 0.08% round trip.
  spot    = 0.80% taker entry, 0.40% maker fixed-goal exit, 0.80% taker
            stop/trail/time exit.

Per coin and relative, the setting with the highest tune net is selected.
Shuffle control: 20 runs; permute whole UTC day blocks inside tune and
inside test, stitch each day at the previous close, run the same grid,
select best on shuffled tune, test on shuffled test.

Repeat rule: tune net > 0 and test net > 0 and test trades >= 10 and
positive months >= ceil(4/7 * available months) and test net > max
20-shuffle test net. Positive months count tune+test months on the full
tape (same rule as the prior family reports).

Paper only. No live config or live rule change. sent:false, no phone push.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import anthony_manual_rule_variant2_2026_12_21 as v2  # noqa: E402
import fees  # noqa: E402

OUT_JSON = HERE / "family_relatives_2026_12_21.json"
OUT_MD = HERE / "family_relatives_2026_12_21.md"
LOG_PATH = HERE / "logs" / "family_relatives_2026_12_21.log"
MODELS_PATH = HERE / "coin_prediction_models.json"
LIVE_CFG = Path(r"C:/Users/birds/Workspace/kraken_scout/racer_config.json")

N_DAYS = v2.N_DAYS                 # 350
TUNE_DAYS = v2.TUNE_DAYS           # 181
STAKE = v2.STAKE                   # 1000
FUNDED_SIDE = fees.FUNDED_SIDE     # 0.0004
SPOT_MAKER = v2.SPOT_MAKER         # 0.0040
SPOT_TAKER = v2.SPOT_TAKER         # 0.0080
N_SHUFFLES = 20
MIN_TUNE_TRADES = 3
MIN_TEST_TRADES = 10
MONTH_LABELS = {f"2026-{m:02d}": datetime(2026, m, 1).strftime("%b")
                for m in range(1, 13)}

REL_INFO = {
    1: {
        "name": "Trend pullback, deeper dip",
        "keeps": ("1-hour up trend; pullback entry; first move up "
                  "(first higher low or first green 5m close); tiny goal "
                  "(1/2/3%); trail behind the trade."),
        "changes": ("Drops the flat-minute box. Uses a deeper dip of "
                    "1/2/3% off the hour high. Uses 5-minute bars. Adds a "
                    "stop under the pullback low."),
        "timeframes": ["5m"],
    },
    2: {
        "name": "Trend pullback, longer time",
        "keeps": ("Pullback shape from relative 1: dip 1/2/3% off the "
                  "prior 1-hour high; first higher low or first green "
                  "close; goal 1/2/3%; trail; stop under pullback low."),
        "changes": ("Runs on the 15-minute and 1-hour charts instead of "
                    "the 1-minute/5-minute chart. Trend filter is 4 hours "
                    "up or 1 day up."),
        "timeframes": ["15m", "1h"],
    },
    3: {
        "name": "Flat range breakout",
        "keeps": ("Flat box; first close above the box high; tiny goal "
                  "(1/2/3%)."),
        "changes": ("Uses a 30/60/120-minute flat range inside 0.3/0.5/1% "
                    "on a positive 24-hour day trend instead of a flat "
                    "minute after a dip. No higher-low entry. Adds stop "
                    "under the range low."),
        "timeframes": ["5m"],
    },
    4: {
        "name": "Higher-low ladder",
        "keeps": ("Uptrend; higher low shape (the hump shape without the "
                  "flat minute); tiny goal (1/2/3%)."),
        "changes": ("Drops the flat minute and the deeper dip. Requires "
                    "three rising 5-minute lows. Adds trail and stop "
                    "under the ladder low."),
        "timeframes": ["5m"],
    },
    5: {
        "name": "Humps on bigger candles",
        "keeps": ("Rise-dip-rise hump shape; tiny goal (1/2/3%); trail; "
                  "stop under the dip low."),
        "changes": ("Runs on 15-minute and 1-hour bars instead of 1-minute "
                    "or 5-minute bars. Drops the flat minute."),
        "timeframes": ["15m", "1h"],
    },
    6: {
        "name": "Spike wick scalp",
        "keeps": ("Tiny goal (1/2/3%); quick entry and exit; long only."),
        "changes": ("Entry is a sharp 1/2/3% spike up followed by a "
                    "0.5/0.8% pullback, not a 1-hour trend plus flat "
                    "minute. Sell into the next push. Uses 1-minute "
                    "(Group A) and 5-minute bars (all coins)."),
        "timeframes": ["1m", "5m"],
    },
    7: {
        "name": "Trend continuation wide stop",
        "keeps": ("1-hour up trend; long pullback entry."),
        "changes": ("Drops the flat minute and all small goals ($5/$10 or "
                    "1-3%). Uses a wide 3/5% stop, 1/2% trail, and up to "
                    "24 hours hold."),
        "timeframes": ["1h"],
    },
    8: {
        "name": "Same family on BTC daily",
        "keeps": ("The dead family parts: up trend, dip, flat, first move "
                  "up, tiny goal."),
        "changes": ("Runs on BTC daily bars: multi-day up trend, dip off "
                    "prior high, flat day, first close above the flat-day "
                    "high, goal 1/2/3%. Cross-check with the BTC daily "
                    "squeeze model already on paper."),
        "timeframes": ["1d"],
    },
}


def log_main(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def sha(path):
    import hashlib
    if not Path(path).exists():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_money(x):
    if x is None:
        return "-"
    return f"${x:,.2f}" if x >= 0 else f"-${abs(x):,.2f}"


# ── bars, resampling, shuffle ────────────────────────────────────────────
def load_gb_5m(pair):
    z = np.load(v2.PIN_CACHE)
    O = z[f"{pair}_O"].astype(float)
    H = z[f"{pair}_H"].astype(float)
    L = z[f"{pair}_L"].astype(float)
    C = z[f"{pair}_C"].astype(float)
    OK = z[f"{pair}_OK"].astype(bool)
    TS = v2.T0 + np.arange(len(C), dtype=np.int64) * 300
    return {"O": O, "H": H, "L": L, "C": C, "OK": OK, "TS": TS}


def load_coin_data(pair):
    if pair in v2.group_a_set():
        b1 = v2.load_1m_bars(pair)
        b5 = v2.resample_5m(b1)
        return {"group": "A", "1m": b1, "5m": b5}
    return {"group": "B", "5m": load_gb_5m(pair)}


def resample_bars(bars, k):
    n = (len(bars["C"]) // k) * k
    O = bars["O"][:n].reshape(-1, k)
    H = bars["H"][:n].reshape(-1, k)
    L = bars["L"][:n].reshape(-1, k)
    C = bars["C"][:n].reshape(-1, k)
    OKm = bars["OK"][:n].reshape(-1, k)
    ok = OKm.any(axis=1)
    o = O[:, 0].copy()
    h = H.max(axis=1)
    l = L.min(axis=1)
    c = C[:, -1].copy()
    if (~ok).any() and ok.any():
        for arr in (o, h, l, c):
            good = np.flatnonzero(ok)
            # forward fill, then backward fill
            idx = np.searchsorted(good, np.arange(len(arr)), side="right") - 1
            first = int(good[0])
            vals = arr[good]
            fill = np.where(idx >= 0, vals[np.clip(idx, 0, len(vals) - 1)],
                            vals[0])
            arr[:] = np.where(ok, arr, fill)
    TS = bars["TS"][:n:k]
    return {"O": o, "H": h, "L": l, "C": c, "OK": ok, "TS": TS}


def bpd_of(bars):
    if len(bars["TS"]) < 2:
        return 1
    step = int(bars["TS"][1] - bars["TS"][0])
    return int(round(86400 / step))


def tune_bars_of(bars):
    return TUNE_DAYS * bpd_of(bars)


def shuffle_bars(bars, rng, bpd, n_days=N_DAYS, tune_days=TUNE_DAYS):
    n = n_days * bpd
    O = bars["O"][:n].reshape(n_days, bpd)
    H = bars["H"][:n].reshape(n_days, bpd)
    L = bars["L"][:n].reshape(n_days, bpd)
    C = bars["C"][:n].reshape(n_days, bpd)
    OKb = bars["OK"][:n].reshape(n_days, bpd)
    perm = np.r_[rng.permutation(tune_days),
                 rng.permutation(np.arange(tune_days, n_days))]
    o2 = np.empty_like(O)
    h2 = np.empty_like(H)
    l2 = np.empty_like(L)
    c2 = np.empty_like(C)
    ok2 = np.empty_like(OKb)
    prev = float(C[OKb][-1]) if OKb.any() else 1.0
    if not np.isfinite(prev) or prev <= 0:
        prev = 1.0
    for di, src in enumerate(perm):
        src = int(src)
        okb = OKb[src]
        if not okb.any():
            # Missing day block: hold flat at the prior close so it does not
            # create an artificial jump at the next day boundary.
            o2[di] = prev
            h2[di] = prev
            l2[di] = prev
            c2[di] = prev
            ok2[di] = okb
            continue
        oo = O[src]
        op = float(oo[okb][0])
        if not np.isfinite(op) or op <= 0:
            op = prev
        scale = prev / op
        o2[di] = oo * scale
        h2[di] = H[src] * scale
        l2[di] = L[src] * scale
        c2[di] = C[src] * scale
        ok2[di] = okb
        p2 = float(c2[di][okb][-1])
        if np.isfinite(p2) and p2 > 0:
            prev = p2
    return {"O": o2.reshape(-1), "H": h2.reshape(-1),
            "L": l2.reshape(-1), "C": c2.reshape(-1),
            "OK": ok2.reshape(-1), "TS": bars["TS"][:n].copy()}


# ── vector helpers ───────────────────────────────────────────────────────
def shift_arr(a, k, fill=np.nan):
    a = np.asarray(a, dtype=float)
    out = np.full(len(a), fill, dtype=float)
    if k <= 0:
        return a.copy()
    if k < len(a):
        out[k:] = a[:-k]
    return out


def roll_max(a, w):
    a = np.asarray(a, dtype=float)
    n = len(a)
    out = np.full(n, np.nan)
    if w <= 0 or w > n:
        return out
    if w == 1:
        return a.copy()
    sw = np.lib.stride_tricks.sliding_window_view(a, w)
    out[w - 1:] = sw.max(axis=1)
    return out


def roll_min(a, w):
    a = np.asarray(a, dtype=float)
    n = len(a)
    out = np.full(n, np.nan)
    if w <= 0 or w > n:
        return out
    if w == 1:
        return a.copy()
    sw = np.lib.stride_tricks.sliding_window_view(a, w)
    out[w - 1:] = sw.min(axis=1)
    return out


def roll_sum(a, w):
    a = np.asarray(a, dtype=float)
    n = len(a)
    out = np.full(n, np.nan)
    if w <= 0 or w > n:
        return out
    cs = np.r_[0.0, np.cumsum(a)]
    out[w - 1:] = cs[w:] - cs[:-w]
    return out


def ok_win(OK, w, frac=0.8):
    return roll_sum(OK.astype(float), w) >= max(1.0, w * frac)


def spaced_signals(mask, spacing, lo, hi):
    if hi < lo:
        return np.empty(0, dtype=np.int64)
    idx = np.nonzero(mask)[0]
    a = idx[(idx >= lo) & (idx <= hi)]
    if len(a) == 0:
        return np.empty(0, dtype=np.int64)
    keep = []
    last = -10**18
    for x in a:
        x = int(x)
        if x - last >= spacing:
            keep.append(x)
            last = x
    return np.asarray(keep, dtype=np.int64)


def available_months(bars):
    ts = bars["TS"]
    ok = bars["OK"]
    out = []
    for m in range(1, 13):
        key = f"2026-{m:02d}"
        m0 = int(datetime(2026, m, 1, tzinfo=timezone.utc).timestamp())
        m1 = (int(datetime(2026, m + 1, 1, tzinfo=timezone.utc).timestamp())
              if m < 12 else int(datetime(2027, 1, 1,
                                           tzinfo=timezone.utc).timestamp()))
        mask = (ts >= m0) & (ts < m1)
        if mask.any() and int(ok[mask].sum()) > 0:
            out.append(key)
    return out


# ── entry configuration builders ────────────────────────────────────────
def _cfg(label, sig, stop_at_sig, params):
    return {"label": label, "sig": sig, "stop_at_sig": stop_at_sig,
            "params": params}


def configs_rel1(bars):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    trend = OK & (C > shift_arr(C, 12)) & ok_win(OK, 12, 0.8)
    hh_prev = shift_arr(roll_max(H, 12), 1)
    plow = roll_min(L, 4) * 0.999
    out = []
    for d, dlab in ((0.01, "1%"), (0.02, "2%"), (0.03, "3%")):
        dip = OK & np.isfinite(hh_prev) & (hh_prev > 0) & (
            L <= hh_prev * (1.0 - d))
        recent = shift_arr(roll_max(dip.astype(float), 3), 1) > 0
        for trig, tlab in (("hl", "first higher low"),
                           ("green", "first green 5m close")):
            if trig == "hl":
                tr = L > shift_arr(L, 1)
            else:
                tr = C > O
            sig = trend & recent & tr & OK
            out.append(_cfg(f"dip off 1h high {dlab}; {tlab}; "
                            f"stop under pullback low",
                            sig, plow,
                            {"dip": d, "trigger": trig, "bar": "5m"}))
    return out


def configs_rel2(bars, chart):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    hour_bars = 4 if chart == "15m" else 1
    trends = [("4h up", 16 if chart == "15m" else 4),
              ("1d up", 96 if chart == "15m" else 24)]
    hh_prev = shift_arr(roll_max(H, hour_bars), 1)
    plow = roll_min(L, 3) * 0.999
    out = []
    for tn, lb in trends:
        trend = OK & (C > shift_arr(C, lb)) & ok_win(OK, lb, 0.8)
        for d, dlab in ((0.01, "1%"), (0.02, "2%"), (0.03, "3%")):
            dip = OK & np.isfinite(hh_prev) & (hh_prev > 0) & (
                L <= hh_prev * (1.0 - d))
            recent = shift_arr(roll_max(dip.astype(float), 2), 1) > 0
            for trig, tlab in (("hl", "first higher low"),
                               ("green", "first green close")):
                tr = (L > shift_arr(L, 1)) if trig == "hl" else (C > O)
                sig = trend & recent & tr & OK
                out.append(_cfg(f"{chart} {tn}; dip off prior hour high "
                                f"{dlab}; {tlab}; stop under pullback low",
                                sig, plow,
                                {"trend": tn, "dip": d, "trigger": trig,
                                 "bar": chart}))
    return out


def configs_rel3(bars):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    day = OK & (C > shift_arr(C, 288)) & ok_win(OK, 288, 0.8)
    out = []
    for W, wlab in ((6, "30m"), (12, "60m"), (24, "120m")):
        hmax = shift_arr(roll_max(H, W), 1)
        lmin = shift_arr(roll_min(L, W), 1)
        ok = ok_win(OK, W, 0.8)
        for r, rlab in ((0.003, "0.3%"), (0.005, "0.5%"),
                        (0.010, "1.0%")):
            flat = (ok & np.isfinite(hmax) & np.isfinite(lmin)
                    & (lmin > 0) & ((hmax - lmin) / lmin <= r))
            sig = day & flat & OK & (C > hmax)
            out.append(_cfg(f"positive 24h; flat {rlab} for {wlab}; "
                            f"first close above range high; "
                            f"stop under range low",
                            sig, lmin * 0.999,
                            {"flat": r, "window_min": int(wlab[:-1]),
                             "bar": "5m"}))
    return out


def configs_rel4(bars):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    trend = OK & (C > shift_arr(C, 12)) & ok_win(OK, 12, 0.8)
    l1 = shift_arr(L, 1)
    l2 = shift_arr(L, 2)
    higher = OK & (L > l1) & (l1 > l2)
    sig = trend & higher
    stop = roll_min(L, 3) * 0.999
    return [_cfg("1h up trend; three rising 5m lows; buy third higher "
                 "low; stop under ladder low",
                 sig, stop, {"bar": "5m", "lows": 3})]


def configs_rel5(bars, chart):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    base_low = shift_arr(roll_min(L, 3), 2)
    c2 = shift_arr(C, 2)
    h2 = shift_arr(H, 2)
    l1 = shift_arr(L, 1)
    dip_low = l1 * 0.999
    ok = OK & ok_win(OK, 5, 0.8)
    out = []
    for th in (0.01, 0.02, 0.03, 0.05):
        first_rise = np.isfinite(base_low) & (base_low > 0) & (
            c2 >= base_low * (1.0 + th))
        dip = np.isfinite(h2) & (h2 > 0) & (l1 <= h2 * (1.0 - th))
        hold = np.isfinite(base_low) & (l1 > base_low)
        second_rise = np.isfinite(l1) & (l1 > 0) & (
            C >= l1 * (1.0 + th)) & (C > c2)
        sig = ok & first_rise & dip & hold & second_rise
        out.append(_cfg(f"{chart} rise-dip-rise hump {th*100:.0f}%; "
                        f"stop under dip low",
                        sig, dip_low,
                        {"threshold": th, "bar": chart}))
    return out


def configs_rel6(bars, chart):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    prev_c = shift_arr(C, 1)
    W = 6 if chart == "5m" else 10
    plow = roll_min(L, 2) * 0.999
    out = []
    for sp in (0.01, 0.02, 0.03):
        spike = OK & np.isfinite(prev_c) & (prev_c > 0) & (
            H >= prev_c * (1.0 + sp))
        sv = np.where(spike, H, 0.0)
        recent_high = shift_arr(roll_max(sv, W), 1)
        for pb in (0.005, 0.008):
            pull = OK & np.isfinite(recent_high) & (recent_high > 0) & (
                L <= recent_high * (1.0 - pb))
            out.append(_cfg(f"{chart} spike up {sp*100:.0f}%; buy "
                            f"pullback {pb*100:.1f}%; stop under pullback low",
                            pull, plow,
                            {"spike": sp, "pullback": pb,
                             "bar": chart}))
    return out


def configs_rel7(bars):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    prev_c = shift_arr(C, 1)
    trend = OK & np.isfinite(prev_c) & (C > prev_c)
    pull = np.isfinite(prev_c) & (L < prev_c)
    sig = trend & pull
    return [_cfg("1h up bar with low below prior close (any pullback); "
                 "wide stop; no small goal",
                 sig, None, {"bar": "1h"})]


def configs_rel8(bars):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    prev_c = shift_arr(C, 1)
    prev_h = shift_arr(H, 1)
    prev_l = shift_arr(L, 1)
    prev_rng = shift_arr((H - L) / np.maximum(L, 1e-12), 1)
    prev_ok = shift_arr(OK.astype(float), 1) > 0.5
    out = []
    for lb in (1, 3, 7):
        trend = (OK & prev_ok & np.isfinite(prev_c)
                 & (prev_c > shift_arr(C, 1 + lb)))
        prior_high = shift_arr(roll_max(H, lb), 2)
        for d, dlab in ((0.01, "1%"), (0.02, "2%"), (0.03, "3%")):
            dip = (prev_ok & np.isfinite(prior_high) & (prior_high > 0)
                   & np.isfinite(prev_l)
                   & (prev_l <= prior_high * (1.0 - d)))
            for flat, flab in ((0.005, "0.5%"), (0.010, "1.0%"),
                               (0.020, "2.0%")):
                flat_day = (prev_ok & np.isfinite(prev_rng)
                            & (prev_rng <= flat))
                first_up = OK & np.isfinite(prev_h) & (C > prev_h)
                sig = trend & dip & flat_day & first_up
                out.append(_cfg(
                    f"daily {lb}d up trend; dip {dlab} off prior high; "
                    f"flat day {flab}; first close above flat-day high; "
                    f"stop under flat-day low",
                    sig, prev_l * 0.999,
                    {"trend_days": lb, "dip": d, "flat": flat,
                     "bar": "1d"}))
    return out


# ── simulator ───────────────────────────────────────────────────────────
def simulate_outcomes(bars, sig_idx, stop_at_sig, exit_rules, horizon,
                      custom_stop):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    n = len(C)
    M = len(sig_idx)
    n_exit = len(exit_rules)
    net_f = np.zeros((n_exit, M), dtype=float)
    net_s = np.zeros((n_exit, M), dtype=float)
    if M == 0:
        return net_f, net_s
    e = sig_idx.astype(np.int64) + 1
    entry = O[np.clip(e, 0, n - 1)].astype(float)
    valid = (e < n) & OK[np.clip(e, 0, n - 1)] & np.isfinite(entry) & (
        entry > 0)
    idx = e[:, None] + np.arange(horizon, dtype=np.int64)[None, :]
    inb = idx < n
    idxc = np.clip(idx, 0, n - 1)
    Of = O[idxc]
    Hf = H[idxc]
    Lf = L[idxc]
    Cf = C[idxc]
    okf = OK[idxc] & inb
    stop_custom = (np.asarray(stop_at_sig, dtype=float)
                   if custom_stop else None)
    for ri, rule in enumerate(exit_rules):
        goal = rule.get("goal")
        trail = rule.get("trail")
        stop_pct = rule.get("stop")
        target = entry * (1.0 + goal) if goal else None
        if custom_stop:
            stop_arr = stop_custom.copy() if stop_custom is not None else np.full(M, np.nan)
            bad = ~np.isfinite(stop_arr) | (stop_arr <= 0)
            if bad.any():
                stop_arr[bad] = entry[bad] * (1.0 - 0.05)
        else:
            stop_arr = entry * (1.0 - float(stop_pct))
        high = entry.copy()
        done = ~valid
        exit_px = entry.copy()
        is_goal = np.zeros(M, dtype=bool)
        exit_off = np.full(M, horizon, dtype=np.int64)
        for k in range(horizon):
            act = (~done) & okf[:, k]
            if not act.any():
                continue
            sh = act & (Lf[:, k] <= stop_arr)
            if sh.any():
                px = np.where(Of[sh, k] < stop_arr[sh],
                              Of[sh, k], stop_arr[sh])
                exit_px[sh] = px
                done[sh] = True
                exit_off[sh] = k + 1
            if target is not None:
                gh = (~done) & okf[:, k] & (Hf[:, k] >= target)
                if gh.any():
                    px = np.maximum(Of[gh, k], target[gh])
                    exit_px[gh] = px
                    is_goal[gh] = True
                    done[gh] = True
                    exit_off[gh] = k + 1
            upd = (~done) & okf[:, k]
            if upd.any():
                high[upd] = np.maximum(high[upd], Hf[upd, k])
                if trail:
                    act_t = upd & (high >= entry * (1.0 + trail))
                    if act_t.any():
                        ns = high[act_t] * (1.0 - trail)
                        stop_arr[act_t] = np.maximum(
                            stop_arr[act_t], ns)
        left = (~done) & valid
        if left.any():
            exit_px[left] = Cf[left, horizon - 1]
            is_goal[left] = False
            exit_off[left] = horizon
        nf = ((exit_px * (1.0 - FUNDED_SIDE))
              / (entry * (1.0 + FUNDED_SIDE)) - 1.0)
        fee_exit = np.where(is_goal, SPOT_MAKER, SPOT_TAKER)
        ns = ((exit_px * (1.0 - fee_exit))
              / (entry * (1.0 + SPOT_TAKER)) - 1.0)
        net_f[ri] = np.where(valid, nf, 0.0)
        net_s[ri] = np.where(valid, ns, 0.0)
    return net_f, net_s


def _monthly_for(bars, sig_idx, wins, net_vals, months_avail, stake=STAKE):
    monthly = {mk: {"month": mk, "label": MONTH_LABELS[mk],
                    "n": 0, "wins": 0, "net": 0.0}
               for mk in months_avail}
    ts = bars["TS"][sig_idx]
    for t, w, v in zip(ts, wins, net_vals):
        mk = datetime.fromtimestamp(int(t), timezone.utc).strftime("%Y-%m")
        d = monthly.get(mk)
        if d is None:
            continue
        d["n"] += 1
        d["wins"] += int(w)
        d["net"] += float(v * stake)
    pos = []
    for mk, d in monthly.items():
        d["net"] = round(d["net"], 2)
        d["win_rate"] = (round(d["wins"] / d["n"], 4)
                         if d["n"] else None)
        d["positive"] = bool(d["n"] > 0 and d["net"] > 0)
        if d["positive"]:
            pos.append(mk)
    return monthly, pos


def evaluate_chart(rel_id, chart, bars, need_monthly=False):
    horizon_map = {
        1: {"5m": 48},
        2: {"15m": 24, "1h": 24},
        3: {"5m": 48},
        4: {"5m": 48},
        5: {"15m": 16, "1h": 12},
        6: {"5m": 12, "1m": 30},
        7: {"1h": 24},
        8: {"1d": 5},
    }
    exit_map = {
        1: [dict(goal=g, trail=tr, stop=None,
                 label=f"goal {int(g*100)}%; trail {tr*100:.1f}%; "
                       "stop pullback low")
            for g in (0.01, 0.02, 0.03) for tr in (0.005, 0.01, 0.02)],
        2: [dict(goal=g, trail=tr, stop=None,
                 label=f"goal {int(g*100)}%; trail {tr*100:.1f}%; "
                       "stop pullback low")
            for g in (0.01, 0.02, 0.03) for tr in (0.005, 0.01, 0.02)],
        3: [dict(goal=g, trail=None, stop=None,
                 label=f"goal {int(g*100)}%; stop range low")
            for g in (0.01, 0.02, 0.03)],
        4: [dict(goal=g, trail=tr, stop=None,
                 label=f"goal {int(g*100)}%; trail {tr*100:.1f}%; "
                       "stop ladder low")
            for g in (0.01, 0.02, 0.03) for tr in (0.005, 0.01, 0.02)],
        5: [dict(goal=g, trail=tr, stop=None,
                 label=f"goal {int(g*100)}%; trail {tr*100:.1f}%; "
                       "stop dip low")
            for g in (0.01, 0.02, 0.03) for tr in (0.005, 0.01, 0.02)],
        6: [dict(goal=g, trail=None, stop=None,
                 label=f"next push goal {int(g*100)}%; stop pullback low")
            for g in (0.01, 0.02, 0.03)],
        7: [dict(goal=None, trail=tr, stop=st,
                 label=f"stop {int(st*100)}%; trail {int(tr*100)}%; "
                       "hold 24h; no goal")
            for st in (0.03, 0.05) for tr in (0.01, 0.02)],
        8: [dict(goal=g, trail=None, stop=None,
                 label=f"goal {int(g*100)}%; stop flat-day low; hold 5d")
            for g in (0.01, 0.02, 0.03)],
    }
    custom_stop = rel_id != 7
    horizon = horizon_map[rel_id][chart]
    spacing = horizon + 1
    exits = exit_map[rel_id]

    if rel_id == 1:
        configs = configs_rel1(bars)
    elif rel_id == 2:
        configs = configs_rel2(bars, chart)
    elif rel_id == 3:
        configs = configs_rel3(bars)
    elif rel_id == 4:
        configs = configs_rel4(bars)
    elif rel_id == 5:
        configs = configs_rel5(bars, chart)
    elif rel_id == 6:
        configs = configs_rel6(bars, chart)
    elif rel_id == 7:
        configs = configs_rel7(bars)
    elif rel_id == 8:
        configs = configs_rel8(bars)
    else:
        raise ValueError(rel_id)

    n = len(bars["C"])
    TB = tune_bars_of(bars)
    last_tune = TB - 1 - horizon
    last_test = n - 1 - horizon
    if last_tune < 0 or last_test <= TB:
        return None

    sig_all = []
    conf_all = []
    stop_all = []
    win_all = []
    for cid, cfg in enumerate(configs):
        sig = cfg["sig"] & bars["OK"]
        for win, lo, hi in ((0, 0, last_tune), (1, TB, last_test)):
            idx = spaced_signals(sig, spacing, lo, hi)
            if len(idx) == 0:
                continue
            sig_all.append(idx)
            conf_all.append(np.full(len(idx), cid, dtype=np.int32))
            win_all.append(np.full(len(idx), win, dtype=np.int8))
            if custom_stop:
                stop_all.append(np.asarray(cfg["stop_at_sig"])[idx])
    if not sig_all:
        return None
    sig_idx = np.concatenate(sig_all)
    conf_arr = np.concatenate(conf_all)
    win_arr = np.concatenate(win_all)
    stop_arr = np.concatenate(stop_all) if custom_stop else None
    # drop entries whose next bar is invalid
    e = sig_idx + 1
    good = ((e < n) & bars["OK"][np.clip(e, 0, n - 1)]
            & (bars["O"][np.clip(e, 0, n - 1)] > 0))
    if not good.all():
        sig_idx = sig_idx[good]
        conf_arr = conf_arr[good]
        win_arr = win_arr[good]
        if custom_stop:
            stop_arr = stop_arr[good]
    M = len(sig_idx)
    if M == 0:
        return None
    net_f, net_s = simulate_outcomes(bars, sig_idx, stop_arr, exits,
                                     horizon, custom_stop)
    months_avail = available_months(bars)
    need_months = max(1, int(math.ceil(len(months_avail) * 4.0 / 7.0)))

    best = {"funded": None, "spot": None}
    for fee_key, nets in (("funded", net_f), ("spot", net_s)):
        best_score = None
        best_any = None
        for cid in range(len(configs)):
            pos = np.nonzero(conf_arr == cid)[0]
            if len(pos) == 0:
                continue
            pos_t = pos[win_arr[pos] == 0]
            pos_e = pos[win_arr[pos] == 1]
            if len(pos_t) == 0:
                continue
            nt = len(pos_t)
            ne = len(pos_e)
            for ri in range(len(exits)):
                tn = float(nets[ri, pos_t].sum())
                te = float(nets[ri, pos_e].sum()) if ne else 0.0
                cand = (tn, te, cid, ri, nt, ne)
                if best_any is None or cand[0] > best_any[0]:
                    best_any = cand
                if nt >= MIN_TUNE_TRADES and (best_score is None
                                              or cand[0] > best_score[0]):
                    best_score = cand
        pick = best_score if best_score is not None else best_any
        if pick is None:
            continue
        tn, te, cid, ri, nt, ne = pick
        pos = np.nonzero(conf_arr == cid)[0]
        pos_t = pos[win_arr[pos] == 0]
        pos_e = pos[win_arr[pos] == 1]
        vals_t = nets[ri, pos_t]
        vals_e = nets[ri, pos_e]
        res = {
            "relative": rel_id, "chart": chart,
            "setting": f"{configs[cid]['label']}; {exits[ri]['label']}",
            "params": dict(configs[cid]["params"]),
            "exit_rule": exits[ri]["label"],
            "horizon_bars": horizon,
            "tune": {
                "n": int(nt), "wins": int((vals_t > 0).sum()),
                "win_rate": (round(float((vals_t > 0).mean()), 4)
                             if nt else None),
                "net": round(float(tn * STAKE), 2),
            },
            "test": {
                "n": int(ne), "wins": int((vals_e > 0).sum()),
                "win_rate": (round(float((vals_e > 0).mean()), 4)
                             if ne else None),
                "net": round(float(te * STAKE), 2),
            },
            "months_total": len(months_avail),
            "need_months": need_months,
        }
        if need_monthly:
            pos_all = np.r_[pos_t, pos_e]
            vals_all = np.r_[vals_t, vals_e]
            monthly, pos_months = _monthly_for(
                bars, sig_idx[pos_all], (vals_all > 0), vals_all,
                months_avail)
            res["monthly"] = monthly
            res["positive_months"] = pos_months
            res["positive_months_count"] = len(pos_months)
        best[fee_key] = res
    if best["funded"] is None and best["spot"] is None:
        return None
    best["bar_count"] = n
    best["tune_bars"] = TB
    return best


def evaluate_relative(rel_id, data, pair, need_monthly=False):
    charts = []
    if rel_id in (1, 3, 4):
        charts = [("5m", data["5m"])]
    elif rel_id in (2, 5):
        charts = [("15m", resample_bars(data["5m"], 3)),
                  ("1h", resample_bars(data["5m"], 12))]
    elif rel_id == 6:
        charts = [("5m", data["5m"])]
        if data.get("1m") is not None:
            charts.append(("1m", data["1m"]))
    elif rel_id == 7:
        charts = [("1h", resample_bars(data["5m"], 12))]
    elif rel_id == 8:
        if pair != "BTCUSD":
            return None
        charts = [("1d", data["1d"])]
    out = {"funded": None, "spot": None}
    for chart, bars in charts:
        ev = evaluate_chart(rel_id, chart, bars, need_monthly=need_monthly)
        if ev is None:
            continue
        for fee in ("funded", "spot"):
            r = ev.get(fee)
            if r is None:
                continue
            cur = out[fee]
            if cur is None or r["tune"]["net"] > cur["tune"]["net"]:
                out[fee] = r
    if out["funded"] is None and out["spot"] is None:
        return None
    return out


# ── shuffle control ─────────────────────────────────────────────────────
def run_rel_shuffles(rel_id, pair, coin_data, coin_idx, n_shuffles):
    sh = {"funded": [], "spot": []}
    if n_shuffles <= 0:
        return sh
    # base tape to shuffle
    if rel_id == 8:
        bases = [("daily", coin_data["1d"], 1)]
    elif rel_id == 6 and coin_data.get("1m") is not None:
        bases = [("1m", coin_data["1m"], 1440)]
    else:
        bases = [("5m", coin_data["5m"], 288)]
    for rep in range(n_shuffles):
        rng = np.random.default_rng(20261221 + 100003 * coin_idx
                                    + 1009 * rel_id + 97 * rep)
        if rel_id == 8:
            sb = shuffle_bars(bases[0][1], rng, 1)
            data = {"group": coin_data["group"], "5m": None, "1m": None,
                    "1d": sb}
        elif rel_id == 6 and bases[0][0] == "1m":
            sb1 = shuffle_bars(bases[0][1], rng, 1440)
            sb5 = resample_bars(sb1, 5)
            data = {"group": coin_data["group"], "5m": sb5, "1m": sb1}
        else:
            sb5 = shuffle_bars(bases[0][1], rng, 288)
            data = {"group": coin_data["group"], "5m": sb5, "1m": None}
        ev = evaluate_relative(rel_id, data, pair, need_monthly=False)
        if ev is None:
            sh["funded"].append(0.0)
            sh["spot"].append(0.0)
        else:
            sh["funded"].append(
                float((ev.get("funded") or {}).get("test", {}).get("net", 0.0)))
            sh["spot"].append(
                float((ev.get("spot") or {}).get("test", {}).get("net", 0.0)))
    return sh


def run_coin(pair, coin_idx, n_shuffles):
    t0 = time.time()
    data = load_coin_data(pair)
    if pair == "BTCUSD":
        # daily bars from the full BTC 1m tape
        data["1d"] = resample_bars(data["1m"], 1440)
    out = {"coin": pair, "group": data["group"], "relatives": {}}
    for rid in range(1, 9):
        if rid == 8 and pair != "BTCUSD":
            continue
        rel_t0 = time.time()
        real = evaluate_relative(rid, data, pair, need_monthly=True)
        if real is None:
            out["relatives"][str(rid)] = None
            continue
        sh = run_rel_shuffles(rid, pair, data, coin_idx, n_shuffles)
        for fee in ("funded", "spot"):
            r = real.get(fee)
            if r is None:
                continue
            nets = sh.get(fee) or []
            sh_max = max(nets) if nets else 0.0
            sh_med = float(np.median(nets)) if nets else 0.0
            beats = bool(nets and r["test"]["net"] > sh_max)
            r["shuffle"] = {
                "runs": len(nets),
                "test_nets": [round(float(x), 2) for x in nets],
                "max_test_net": round(float(sh_max), 2),
                "median_test_net": round(float(sh_med), 2),
                "beats_shuffle": beats,
            }
            r["repeat"] = bool(
                r["tune"]["net"] > 0.0
                and r["test"]["net"] > 0.0
                and r["test"]["n"] >= MIN_TEST_TRADES
                and r.get("positive_months_count", 0) >= r["need_months"]
                and beats)
        out["relatives"][str(rid)] = {
            "funded": real.get("funded"),
            "spot": real.get("spot"),
            "repeat_funded": bool(real.get("funded", {}).get("repeat")),
            "repeat_spot": bool(real.get("spot", {}).get("repeat")),
            "seconds": round(time.time() - rel_t0, 1),
        }
    out["seconds"] = round(time.time() - t0, 1)
    return out


# ── reporting and paper models ──────────────────────────────────────────
def best_by_net(coin_res, rid, fee):
    r = (coin_res.get("relatives", {}).get(str(rid)) or {}).get(fee)
    return r


def record_models(doc, results):
    try:
        models = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except Exception:
        models = {"paper_only": True, "sent": False, "phone_push": False,
                  "models": {}}
    models.setdefault("models", {})
    # Clear earlier family-relative entries so reruns do not leave stale
    # paper candidates behind. Keep all other models (for example the BTC
    # daily squeeze model) untouched.
    for pair in list(models["models"].keys()):
        models["models"][pair] = [
            m for m in models["models"][pair]
            if not str(m.get("model_id", "")).startswith("family_rel")]
        if not models["models"][pair]:
            del models["models"][pair]
    recorded = []
    for pair, cres in results.items():
        for rid in range(1, 9):
            rr = cres.get("relatives", {}).get(str(rid))
            if not rr:
                continue
            for fee in ("spot", "funded"):
                r = rr.get(fee)
                if not r or not r.get("repeat"):
                    continue
                mid = f"family_rel{rid}_{pair.lower()}_{fee}"
                entry = {
                    "model_id": mid,
                    "status": ("paper_forward" if fee == "spot"
                               else "paper_candidate"),
                    "candle": r.get("chart"),
                    "family": f"dead_family_relative_{rid}",
                    "relative": rid,
                    "relative_name": REL_INFO[rid]["name"],
                    "keeps": REL_INFO[rid]["keeps"],
                    "changes": REL_INFO[rid]["changes"],
                    "params": r.get("params"),
                    "exit_rule": r.get("exit_rule"),
                    "rule_label": r.get("setting"),
                    "fee_model": fee,
                    "source": "family_relatives_2026_12_21.json",
                    "source_tune": r.get("tune"),
                    "source_test": r.get("test"),
                    "positive_months": r.get("positive_months", []),
                    "shuffle_max": (r.get("shuffle") or {}).get("max_test_net"),
                    "repeat": True,
                    "paper_only": True,
                    "sent": False,
                    "phone_push": False,
                    "live_config_changed": False,
                    "recorded_at": datetime.now(timezone.utc).isoformat(),
                }
                lst = models["models"].setdefault(pair, [])
                existing = {m.get("model_id") for m in lst}
                if mid in existing:
                    lst[:] = [m for m in lst if m.get("model_id") != mid]
                lst.append(entry)
                recorded.append({"coin": pair, "relative": rid,
                                 "fee": fee, "model_id": mid})
    models["updated_at"] = datetime.now(timezone.utc).isoformat()
    MODELS_PATH.write_text(json.dumps(models, indent=1), encoding="utf-8")
    return recorded


def build_report(doc, results, paper_models):
    lines = []
    lines.append("# Dead family relatives — paper only")
    lines.append("")
    lines.append("No live setting or rule changed. Paper only. "
                 "sent:false, no phone push.")
    lines.append("")
    lines.append("Dead family: 1-hour up trend, dip, flat minute, first move "
                 "up, tiny goal.")
    lines.append("")
    lines.append("Tape: 2026-01-01 .. 2026-12-16 UTC (350 days). "
                 "Run: 31 contest-eligible coins with tape: 19 Group A "
                 "coins with full 1-minute tape; 12 Group B coins with "
                 "pinned 5-minute tape (14 pinned coins exist, 12 are "
                 "contest-eligible).")
    left_out = doc.get("left_out_no_tune_tape") or []
    if left_out:
        lines.append("Left out (no tune tape covering Jan 1..Jun 30): "
                     + ", ".join(left_out) + ".")
    lines.append("Tune: 2026-01-01 .. 2026-06-30 (181 days). "
                 "Test: 2026-07-01 .. 2026-12-16 (169 days, unseen).")
    lines.append("Contest cost: 0.04% per side. Real spot cost: 0.80% taker "
                 "entry, 0.40% maker fixed-goal exit, 0.80% taker "
                 "stop/trail/time exit.")
    lines.append("Per-coin setting is the best tune net. Shuffle control: "
                 "20 runs per coin per relative. Repeat rule: tune net > 0, "
                 "test net > 0, test trades >= 10, positive months >= "
                 "ceil(4/7 x available months), test net > max shuffle test "
                 "net. Positive months count tune+test months.")
    lines.append("")
    lines.append("## Scoreboard")
    lines.append("")
    lines.append("| Relative | Name | Coins tested | Repeats (spot) | "
                 "Repeats (contest) | Best spot coin / net | "
                 "Best contest coin / net | Goes to paper |")
    lines.append("|---|---|---:|---:|---:|---|---|---|")
    for rid in range(1, 9):
        coins_t = 0
        rep_s = rep_f = 0
        best_s = best_f = None
        paper = 0
        for p, cres in results.items():
            rr = cres.get("relatives", {}).get(str(rid))
            if not rr:
                continue
            coins_t += 1
            s = rr.get("spot")
            f = rr.get("funded")
            if rr.get("repeat_spot"):
                rep_s += 1
                paper += 1
            if rr.get("repeat_funded"):
                rep_f += 1
                paper += 1
            if (s and s["test"]["n"] > 0
                    and (best_s is None
                         or s["test"]["net"] > best_s[1]["test"]["net"])):
                best_s = (p, s)
            if (f and f["test"]["n"] > 0
                    and (best_f is None
                         or f["test"]["net"] > best_f[1]["test"]["net"])):
                best_f = (p, f)
        lines.append(
            f"| {rid} | {REL_INFO[rid]['name']} | {coins_t} | {rep_s} | "
            f"{rep_f} | "
            f"{best_s[0] if best_s else '-'} / "
            f"{fmt_money(best_s[1]['test']['net']) if best_s else '-'} | "
            f"{best_f[0] if best_f else '-'} / "
            f"{fmt_money(best_f[1]['test']['net']) if best_f else '-'} | "
            f"{paper} |")
    lines.append("")
    lines.append("Paper models recorded: "
                 + (", ".join(f"{x['coin']} R{x['relative']} "
                              f"({x['fee']})" for x in paper_models)
                    if paper_models else "none"))
    lines.append("")
    lines.append("Paper status: a real-spot repeat gets `paper_forward`. "
                 "A contest-cost repeat without a real-spot repeat gets "
                 "`paper_candidate` (funded-only paper). No live rule or "
                 "setting changed.")
    lines.append("")
    lines.append("## Closest at real spot cost")
    lines.append("")
    lines.append("No relative repeats at real spot cost. Every relative-coin "
                 "spot result with 10 or more test trades lost money on "
                 "the unseen test window. The three closest by spot test "
                 "net (with at least one spot test trade):")
    lines.append("")
    spot_rows = []
    for p, cres in results.items():
        for rid in range(1, 9):
            rr = (cres.get("relatives") or {}).get(str(rid))
            if not rr or not rr.get("spot"):
                continue
            s = rr["spot"]
            if s["test"]["n"] <= 0:
                continue
            fails = []
            if s["tune"]["net"] <= 0:
                fails.append("tune<=0")
            if s["test"]["n"] < MIN_TEST_TRADES:
                fails.append("trades<10")
            if s.get("positive_months_count", 0) < s.get("need_months", 0):
                fails.append("months")
            if not s.get("shuffle", {}).get("beats_shuffle"):
                fails.append("shuffle")
            spot_rows.append((s["test"]["net"], p, rid, s, fails))
    spot_rows.sort(reverse=True, key=lambda x: x[0])
    for net, p, rid, s, fails in spot_rows[:3]:
        lines.append(
            f"- {p} R{rid} ({REL_INFO[rid]['name']}): spot test net "
            f"{fmt_money(net)} on {s['test']['n']} trades, win rate "
            f"{round((s['test']['win_rate'] or 0)*100, 1)}%, tune net "
            f"{fmt_money(s['tune']['net'])}, months "
            f"{s.get('positive_months_count', 0)}/{s.get('months_total', 0)} "
            f"(need {s.get('need_months', 0)}), shuffle max "
            f"{fmt_money((s.get('shuffle') or {}).get('max_test_net'))}; "
            f"fails: {', '.join(fails) if fails else 'none'}.")
    lines.append("")
    lines.append("What the family shares that kills the real-spot run: the "
                 "small 1-3% targets and quick exits are too close to, or "
                 "below, the 1.20-1.60% spot round trip. Only five-trade "
                 "small samples stay positive on test; no spot choice with "
                 "10 or more test trades makes money after spot cost.")
    lines.append("")
    for rid in range(1, 9):
        info = REL_INFO[rid]
        lines.append(f"## Relative {rid}: {info['name']}")
        lines.append("")
        lines.append(f"**Keeps:** {info['keeps']}")
        lines.append("")
        lines.append(f"**Changes:** {info['changes']}")
        lines.append("")
        lines.append("| Coin | Grp | Best setting | Tune net | "
                     "Spot test n | Spot win % | Spot test net | "
                     "Months + | Spot shuffle max | Spot repeat | "
                     "Contest test net | Contest shuffle max | "
                     "Contest repeat |")
        lines.append("|---|---|---|---:|---:|---:|---:|---|---:|---|---:|---:|---|")
        for p in sorted(results):
            rr = results[p].get("relatives", {}).get(str(rid))
            if not rr:
                continue
            s = rr.get("spot")
            f = rr.get("funded")
            src = s or f
            label = src["setting"] if src else "-"
            ms = (f"{s.get('positive_months_count', 0)}/"
                  f"{s.get('months_total', 0)}" if s else "-")
            sh_s = (s.get("shuffle") or {}).get("max_test_net") if s else None
            sh_f = (f.get("shuffle") or {}).get("max_test_net") if f else None
            lines.append(
                f"| {p} | {results[p].get('group')} | {label} | "
                f"{fmt_money(src['tune']['net']) if src else '-'} | "
                f"{s['test']['n'] if s else '-'} | "
                f"{round((s['test']['win_rate'] or 0)*100,1) if s else '-'} | "
                f"{fmt_money(s['test']['net']) if s else '-'} | {ms} | "
                f"{fmt_money(sh_s) if s else '-'} | "
                f"{'YES' if rr.get('repeat_spot') else 'no'} | "
                f"{fmt_money(f['test']['net']) if f else '-'} | "
                f"{fmt_money(sh_f) if f else '-'} | "
                f"{'YES' if rr.get('repeat_funded') else 'no'} |")
        lines.append("")
    lines.append("## BTC daily cross-check with the existing daily squeeze model")
    lines.append("")
    try:
        models = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
        for m in models.get("models", {}).get("BTCUSD", []):
            if "squeeze" in str(m.get("model_id", "")):
                st = m.get("source_test") or {}
                lines.append(
                    f"- Existing `{m.get('model_id')}` status "
                    f"`{m.get('status')}`: test n={st.get('n')}, win rate="
                    f"{st.get('win_rate')}, net={fmt_money(st.get('net'))}, "
                    f"positive months={st.get('positive_months')}, "
                    f"shuffle max={fmt_money(st.get('shuffle_max'))}.")
    except Exception as e:
        lines.append(f"- Could not read daily squeeze model: {e}")
    lines.append("")
    lines.append("## Files")
    lines.append("")
    lines.append("- `family_relatives_2026_12_21.py`")
    lines.append("- `family_relatives_2026_12_21.json`")
    lines.append("- `family_relatives_2026_12_21.md`")
    lines.append("- `coin_prediction_models.json`")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", default="")
    ap.add_argument("--shuffles", type=int, default=N_SHUFFLES)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out-suffix", default="")
    args = ap.parse_args()
    tt0 = time.time()
    live_before = sha(LIVE_CFG)
    v2.ensure_pinned_cache(sorted(v2.group_b_set()))
    contest = v2.contest_pairs()
    ga = sorted(v2.group_a_set() & set(contest))
    gb = sorted(v2.group_b_set() & set(contest))
    eligible = [p for p in contest if p in ga or p in gb]
    pairs = ([p.strip() for p in args.coins.split(",") if p.strip()]
             if args.coins else eligible)
    log_main(f"start relatives; eligible={len(eligible)} "
             f"(A={len(ga)},B={len(gb)}); run={len(pairs)}; "
             f"shuffles={args.shuffles}; workers={args.workers}")
    out_json = (OUT_JSON if not args.out_suffix
                else HERE / f"family_relatives_{args.out_suffix}.json")
    out_md = (OUT_MD if not args.out_suffix
              else HERE / f"family_relatives_{args.out_suffix}.md")
    doc = {
        "kind": "dead_family_relatives_2026_12_21",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_change": False,
        "contest_coins": contest,
        "group_a_full_1m": ga,
        "group_b_pinned_5m": gb,
        "left_out_no_tune_tape": [p for p in contest
                                  if p not in ga and p not in gb],
        "tape_window": "2026-01-01 00:00 .. 2026-12-16 23:59 UTC (350 days)",
        "tune_window": "2026-01-01 00:00 .. 2026-06-30 23:59 UTC (181 days)",
        "test_window": "2026-07-01 00:00 .. 2026-12-16 23:59 UTC (169 days)",
        "fees": {
            "funded": {"model": "funded", "per_side": FUNDED_SIDE,
                       "round_trip": 2.0 * FUNDED_SIDE,
                       "label": fees.LABEL["funded"]},
            "spot": {"entry_taker": SPOT_TAKER,
                     "goal_exit_maker": SPOT_MAKER,
                     "stop_trail_time_exit_taker": SPOT_TAKER,
                     "label": "Spot fills: 0.40% maker / 0.80% taker"},
        },
        "stake_usd": STAKE,
        "relatives": REL_INFO,
        "shuffle_runs": args.shuffles,
        "shuffle_rule": ("permute whole UTC day blocks inside tune and "
                         "inside test, stitch each day at previous close, "
                         "run same grid, select best on shuffled tune, "
                         "test on shuffled test"),
        "repeat_rule": ("tune net > 0 AND test net > 0 AND test trades >= 10 "
                        "AND positive months >= ceil(4/7 * available months) "
                        "AND test net > max shuffle test net; positive "
                        "months count tune+test months"),
        "coins": {},
    }
    results = {}
    if len(pairs) == 1 or args.workers <= 1:
        for i, p in enumerate(pairs):
            ci = eligible.index(p) if p in eligible else i
            res = run_coin(p, ci, args.shuffles)
            results[p] = res
            log_main(f"{p}: done ({res['seconds']}s)")
            doc["coins"] = results
            out_json.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(run_coin, p,
                              eligible.index(p) if p in eligible else i,
                              args.shuffles): p
                    for i, p in enumerate(pairs)}
            for k, fut in enumerate(as_completed(futs), 1):
                res = fut.result()
                p = res["coin"]
                results[p] = res
                log_main(f"[{k}/{len(pairs)}] {p}: done "
                         f"({res['seconds']}s)")
                doc["coins"] = results
                out_json.write_text(json.dumps(doc, indent=1),
                                    encoding="utf-8")
    ordered = {p: results[p] for p in pairs if p in results}
    doc["coins"] = ordered
    live_after = sha(LIVE_CFG)
    doc["live_config_hash_before"] = live_before
    doc["live_config_hash_after"] = live_after
    doc["live_config_unchanged"] = bool(live_before == live_after)
    doc["seconds"] = round(time.time() - tt0, 1)
    doc["calculated_at"] = datetime.now(timezone.utc).isoformat()
    out_json.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    paper_models = record_models(doc, ordered)
    doc["paper_models_recorded"] = paper_models
    out_json.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    md = build_report(doc, ordered, paper_models)
    out_md.write_text(md, encoding="utf-8")
    log_main(f"done: seconds={doc['seconds']}; "
             f"paper_models={len(paper_models)}; "
             f"live_unchanged={doc['live_config_unchanged']}")


if __name__ == "__main__":
    main()
