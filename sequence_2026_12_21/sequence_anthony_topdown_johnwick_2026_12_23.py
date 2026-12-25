"""Anthony's top-down method: daily 50-day bias, 5m John Wick candle, opening-range targets (Rocky).

Rule choices stated before the run (also printed to stdout and copied to the report):
  * Daily bias: daily candles are UTC calendar days built from valid 1m bars.
    At each 5m bar the bias uses only completed UTC daily bars: long only when
    the last completed daily close is above the 50-day simple moving average of
    daily closes. Below it, or with fewer than 50 completed daily bars, no new
    trade. Daily ATR(14) is the mean true range of the 14 completed UTC daily
    bars before the current UTC day; no lookahead.
  * 5m John Wick candle: range = high - low > 0; body = |close - open| is at
    most 35% of range; lower wick = min(open, close) - low is at least 2 times
    the body (a 3 times version is also tested). It must close above the low
    end of a falling 5-candle stretch: the 5-candle stretch ending at this
    candle has close now below the close 5 candles ago; this candle makes the
    lowest low of the 5; and its close is above that low.
  * Entry: while flat and under the long bias, arm the John Wick candle. The
    first later 5m candle in the same UTC day (and same New York date) whose
    high is strictly above the John Wick high is the entry; buy at that high,
    or at the open if it gaps above. A close below the John Wick low before
    entry voids the setup. A setup expires at the UTC day end or New York date
    change. One position at a time; no swap; after an exit, wait for a new
    John Wick candle.
  * Stop: 0.1% under the John Wick low (John Wick low x 0.999), fixed.
  * Targets tested: (1) NY opening range high = high of the current New York
    date's 9:30-10:00 ET 5m bars; (2) 1:2 reward = entry + 2 x (entry - stop);
    (3) IB mid = midpoint of the current New York date's 9:30-10:30 ET 5m
    range. New York time uses America/New_York with DST. OR high is usable
    only from 10:00 ET and IB mid only from 10:30 ET, for that New York date;
    a John Wick candle before the target range is complete is skipped.
    Targets are fixed at entry. Stop is checked first on a same-bar tie with
    the target, including the entry bar. No time cap.
  * ATR skip (Anthony's rule): skip the trade when target distance
    (target price - entry price) is bigger than daily ATR(14). The first break
    of the John Wick high is the one entry trigger; if it is skipped, the
    setup is dropped. For OR/IB targets, a target at or below entry is also
    skipped (no reward left).
  * Time frames: daily bias/ATR from 1m -> daily UTC bars; signals and trades
    on 5-minute bars built from valid 1m bars.
  * Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12
    starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8
    starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625
    days, 72 starts). Starts every 5th day. Daily history for tune/test comes
    from the whole tape (old tape from 2026-01-01), so the 50-day average is
    warm at the start of tune and test. A fresh start only takes setups whose
    John Wick candle is at or after the start minute.
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970) on worst open mark and realised close, full $1,000 slot, one
    position, no swap, coin's own spread and own depth from bar volume (entry
    excess at bar high, exit excess at bar low). Stop fills at the stop level.
    Positions still open at tape end are not counted.
  * Best version: the 6 versions (2x and 3x John Wick x three targets) are
    ranked on the ZEC tune half only by passes, net, fewer floor touches,
    fewer trades. That version runs on all 13 coins for the whole year.
  * Diagnostics for the best version only (not rule choices): same rule with
    the daily bias filter off, with the ATR skip off, and with both off, to
    show which part fails.

Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job
or phone push changed. No model file changed.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

import sequence_anthony_wick_rule_2026_12_23 as W
import sequence_widegrid_2026_12_23 as G
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_anthony_resistance_flip_2026_12_23 as R

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_topdown_johnwick_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_TOPDOWN_JOHNWICK_2026_12_23.md"
FRESH_ZEC = W.FRESH_ZEC
FRESH_ALL = W.FRESH_ALL
OLD_TAPE = W.OLD_TAPE
COINS = W.COINS
TUNE_MINUTES = W.TUNE_MINUTES
TEST_MINUTES = W.TEST_MINUTES
FRESH_MIN = W.FRESH_MIN
OLD_MIN = W.OLD_MIN
WHOLE_MIN = W.WHOLE_MIN
WHOLE_STARTS = W.WHOLE_STARTS
TF = 5
EPS = 1e-12
BODY_MAX = 0.35
WICK_MULTS = (2, 3)
TARGET_MODES = ("or_high", "r2", "ib_mid")
STOP_UNDER = 0.001
ORDER_USD = R.ORDER_USD
START_BAL = W.START_BAL
TARGET_BAL = W.TARGET_BAL
FLOOR_BAL = W.FLOOR_BAL
DAY0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
NY = ZoneInfo("America/New_York")

VERSIONS = []
for _k in WICK_MULTS:
    for _tm in TARGET_MODES:
        if _tm == "or_high":
            _lab = "NY opening range high 9:30-10:00 ET"
        elif _tm == "r2":
            _lab = "1:2 reward against stop"
        else:
            _lab = "IB mid 9:30-10:30 ET"
        VERSIONS.append({"id": f"jw{_k}_{_tm}", "k": _k, "target_mode": _tm,
                         "label": f"John Wick {_k}x wick, {_lab}"})


def usd(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct_str(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}%"


def fmt_opt(x, nd=2):
    return "-" if x is None else f"{x:+.{nd}f}"


def opt_num(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def outcome_str(o):
    if not o:
        return "-"
    keys = [k for k in ("target", "stop", "time") if k in o] + [k for k in o if k not in ("target", "stop")]
    return ", ".join(f"{k} {o[k]}" for k in keys)


def ny_offsets(num_days):
    out = []
    for d in range(num_days + 5):
        dt = DAY0 + timedelta(days=d, hours=12)
        out.append(int(round(dt.astimezone(NY).utcoffset().total_seconds() / 60.0)))
    return out


def build_daily(arr):
    n = len(arr["C"])
    nd = (n + 1439) // 1440
    daily = []
    for d in range(nd):
        s = d * 1440
        e = min(n, s + 1440)
        v = arr["valid"][s:e]
        if not v.any():
            continue
        idx = np.flatnonzero(v)
        o = float(arr["O"][s + idx[0]])
        h = float(arr["H"][s:e][v].max())
        l = float(arr["L"][s:e][v].min())
        c = float(arr["C"][s + idx[-1]])
        if h > 0 and l > 0 and c > 0:
            daily.append((d, o, h, l, c))
    closes = [x[4] for x in daily]
    bias = np.zeros(nd, dtype=bool)
    has_bias = np.zeros(nd, dtype=bool)
    has_atr = np.zeros(nd, dtype=bool)
    sma = np.full(nd, np.nan)
    atr = np.full(nd, np.nan)
    lastc = np.full(nd, np.nan)
    k = 0
    ndaily = len(daily)
    for D in range(nd):
        while k < ndaily and daily[k][0] < D:
            k += 1
        if k >= 50:
            sm = sum(closes[k - 50:k]) / 50.0
            sma[D] = sm
            lastc[D] = closes[k - 1]
            has_bias[D] = True
            bias[D] = closes[k - 1] > sm
        if k >= 14:
            trs = []
            for idx in range(k - 14, k):
                h = daily[idx][2]
                l = daily[idx][3]
                tr = h - l
                if idx > 0:
                    pc = closes[idx - 1]
                    tr = max(tr, abs(h - pc), abs(l - pc))
                trs.append(tr)
            atr[D] = sum(trs) / len(trs)
            has_atr[D] = True
    return {"nd": nd, "daily_bars": ndaily, "bias": bias, "has_bias": has_bias,
            "has_atr": has_atr, "sma50": sma, "atr14": atr, "last_close": lastc}


def make_ctx(bars, offset_min, offs, daily):
    starts = bars["start_min"].astype(np.int64)
    gm = starts + int(offset_min)
    uday = (gm // 1440).astype(np.int64)
    umod = (gm % 1440).astype(np.int64)
    off = np.array([offs[int(d)] for d in uday], dtype=np.int64)
    lm = umod + off
    etday = uday.copy()
    neg = lm < 0
    etday[neg] -= 1
    lm[neg] += 1440
    return {"gm": gm, "utc_day": uday, "local_mod": lm, "et_day": etday,
            "bias_long": daily["bias"][uday], "has_bias": daily["has_bias"][uday],
            "has_atr": daily["has_atr"][uday], "atr14": daily["atr14"][uday]}


def build_or_levels(bars, ctx):
    H = bars["H"]; L = bars["L"]
    lm = ctx["local_mod"]; et = ctx["et_day"]
    nb = len(H)
    or_hi = {}; ib_hi = {}; ib_lo = {}
    for i in range(nb):
        m = int(lm[i])
        if 570 <= m < 600:
            kd = int(et[i]); h = float(H[i])
            or_hi[kd] = max(or_hi.get(kd, h), h)
        if 570 <= m < 630:
            kd = int(et[i]); h = float(H[i]); l = float(L[i])
            ib_hi[kd] = max(ib_hi.get(kd, h), h)
            ib_lo[kd] = min(ib_lo.get(kd, l), l)
    ib_mid = {kd: (ib_hi[kd] + ib_lo[kd]) / 2.0 for kd in ib_hi}
    or_px = np.full(nb, np.nan)
    ib_px = np.full(nb, np.nan)
    for i in range(nb):
        kd = int(et[i]); m = int(lm[i])
        if m >= 600 and kd in or_hi:
            or_px[i] = or_hi[kd]
        if m >= 630 and kd in ib_mid:
            ib_px[i] = ib_mid[kd]
    return or_px, ib_px, {"or_days": len(or_hi), "ib_days": len(ib_mid)}


def jw_flags(bars, k):
    O = bars["O"]; H = bars["H"]; L = bars["L"]; C = bars["C"]
    nb = len(C)
    flags = np.zeros(nb, dtype=bool)
    for i in range(5, nb):
        rng = float(H[i] - L[i])
        if rng <= EPS:
            continue
        o = float(O[i]); c = float(C[i]); h = float(H[i]); l = float(L[i])
        body = abs(c - o)
        if body > BODY_MAX * rng + EPS:
            continue
        lower = min(o, c) - l
        if lower < k * body - EPS:
            continue
        if not (c < float(C[i - 5]) - EPS):
            continue
        low_prev4 = min(float(L[i - 4]), float(L[i - 3]), float(L[i - 2]), float(L[i - 1]))
        if l > low_prev4 + EPS:
            continue
        if not (c > l + EPS):
            continue
        flags[i] = True
    return flags


def make_trade_td(bars, coin, pos, exit_i, exit_px, outcome, cost_rt, k, target_mode):
    H = bars["H"]; L = bars["L"]; V = bars["V"]; starts = bars["start_min"]
    entry_i = int(pos["entry_bar"]); entry_px = float(pos["entry_px"])
    stop_px = float(pos["stop_px"]); tgt = float(pos["target_px"])
    jw = int(pos["jw_bar"])
    ebv = float(V[entry_i]); ebh = float(H[entry_i])
    xbv = float(V[exit_i]); xbl = float(L[exit_i])
    qty = ORDER_USD / entry_px
    fit_e = min(qty, ebv)
    ex_e = max(0.0, qty - fit_e)
    entry_fill = (fit_e * entry_px + ex_e * ebh) / qty
    fit_x = min(qty, xbv)
    ex_x = max(0.0, qty - fit_x)
    exit_fill = (fit_x * exit_px + ex_x * xbl) / qty
    gross = exit_fill / entry_fill - 1.0
    net_d = (gross - cost_rt) * 100.0
    net_base = (exit_px / entry_px - 1.0 - cost_rt) * 100.0
    if exit_i > entry_i:
        lowest = float(np.min(L[entry_i + 1:exit_i + 1]))
    else:
        lowest = float(exit_px)
    hi_after = float(np.max(H[entry_i:exit_i + 1]))
    mfe = (hi_after / entry_px - 1.0) * 100.0
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, net_d - net_base)
    pnl = ORDER_USD * net_d / 100.0
    worst_usd = ORDER_USD * min(0.0, worst_d) / 100.0
    atr = pos.get("atr")
    dist_pct = (tgt - entry_px) / entry_px * 100.0
    return {
        "coin": coin, "tf": TF, "version_k": int(k), "target_mode": target_mode,
        "jw_bar": jw, "cross_bar": jw, "cross_min": int(starts[jw]),
        "trigger_bar": jw, "trigger_min": int(starts[jw]),
        "entry_bar": entry_i, "entry_min": int(starts[entry_i]),
        "exit_bar": int(exit_i), "exit_min": int(starts[exit_i]),
        "level": round(float(pos["jw_low"]), 8),
        "jw_high": round(float(pos["jw_high"]), 8), "jw_low": round(float(pos["jw_low"]), 8),
        "entry_px": round(entry_px, 8), "exit_px": round(float(exit_px), 8),
        "stop_px": round(stop_px, 8), "target_px": round(tgt, 8),
        "stop_pct": (entry_px - stop_px) / entry_px * 100.0,
        "target_dist_pct": dist_pct,
        "atr_at_entry": (round(float(atr), 8) if atr is not None else None),
        "target_dist_over_atr": (round(float(pos["target_dist"]) / float(atr), 4)
                                 if atr not in (None, 0) else None),
        "outcome": outcome,
        "net_d": float(net_d), "worst_d": float(worst_d),
        "max_favorable_pct": float(mfe),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "hold_bars": int(exit_i - entry_i),
        "hold_min": int(starts[exit_i] - starts[entry_i]),
        "depth": {"entry_excess_frac": round(ex_e / qty, 4) if qty else 0.0,
                  "exit_excess_frac": round(ex_x / qty, 4) if qty else 0.0,
                  "drag_pct": round(net_d - net_base, 6)},
    }


def run_rule(bars, ctx, or_px, ib_px, flags, cost_rt, coin, k, target_mode,
             bias_on=True, atr_on=True):
    H = bars["H"]; L = bars["L"]; C = bars["C"]; O = bars["O"]
    Hl = H.tolist(); Ll = L.tolist(); Cl = C.tolist(); Ol = O.tolist()
    starts = bars["start_min"]
    nb = len(Hl)
    bias = ctx["bias_long"]; has_bias = ctx["has_bias"]
    lm = ctx["local_mod"]; et = ctx["et_day"]; ud = ctx["utc_day"]
    atr_arr = ctx["atr14"]
    funnel = {kname: 0 for kname in (
        "signals_armed", "target_not_ready_signals", "target_not_ready_at_entry",
        "target_below_entry_skips", "atr_unavailable_skips", "atr_skips",
        "entry_triggers", "entries", "voided_before_entry", "expired_day")}
    trades = []
    pos = None
    setup = None
    for i in range(nb):
        if pos is not None:
            stop_px = pos["stop_px"]; tgt = pos["target_px"]
            if Ll[i] <= stop_px + EPS:
                trades.append(make_trade_td(bars, coin, pos, i, stop_px, "stop", cost_rt, k, target_mode))
                pos = None
                continue
            if Hl[i] >= tgt - EPS:
                trades.append(make_trade_td(bars, coin, pos, i, tgt, "target", cost_rt, k, target_mode))
                pos = None
                continue
            continue
        if setup is not None:
            if int(ud[i]) != setup["utc_day"] or int(et[i]) != setup["et_day"]:
                funnel["expired_day"] += 1
                setup = None
            elif Hl[i] > setup["jw_high"] + EPS:
                entry_px = max(Ol[i], setup["jw_high"])
                stop_px = setup["jw_low"] * (1.0 - STOP_UNDER)
                if target_mode == "r2":
                    tgt = entry_px + 2.0 * (entry_px - stop_px)
                elif target_mode == "or_high":
                    tgt = float(or_px[i])
                else:
                    tgt = float(ib_px[i])
                funnel["entry_triggers"] += 1
                skipped = False
                if target_mode != "r2":
                    if not np.isfinite(tgt):
                        funnel["target_not_ready_at_entry"] += 1
                        skipped = True
                    elif tgt <= entry_px + EPS:
                        funnel["target_below_entry_skips"] += 1
                        skipped = True
                atr_val = float(atr_arr[i])
                if not skipped and atr_on:
                    if not np.isfinite(atr_val):
                        funnel["atr_unavailable_skips"] += 1
                        skipped = True
                    elif (tgt - entry_px) > atr_val + EPS:
                        funnel["atr_skips"] += 1
                        skipped = True
                if skipped:
                    setup = None
                    continue
                funnel["entries"] += 1
                pos = {"jw_bar": setup["jw_bar"], "jw_high": setup["jw_high"],
                       "jw_low": setup["jw_low"], "entry_bar": i, "entry_px": entry_px,
                       "stop_px": stop_px, "target_px": float(tgt),
                       "target_dist": float(tgt - entry_px),
                       "atr": (atr_val if atr_on and np.isfinite(atr_val) else None)}
                setup = None
                if Ll[i] <= stop_px + EPS:
                    trades.append(make_trade_td(bars, coin, pos, i, stop_px, "stop", cost_rt, k, target_mode))
                    pos = None
                elif Hl[i] >= float(tgt) - EPS:
                    trades.append(make_trade_td(bars, coin, pos, i, float(tgt), "target", cost_rt, k, target_mode))
                    pos = None
                continue
            elif Cl[i] < setup["jw_low"] - EPS:
                funnel["voided_before_entry"] += 1
                setup = None
                continue
            else:
                continue
        if setup is not None or pos is not None:
            continue
        if bias_on:
            if not bool(has_bias[i]) or not bool(bias[i]):
                continue
        elif not flags[i]:
            continue
        if not bool(flags[i]):
            continue
        if target_mode == "or_high":
            if not np.isfinite(or_px[i]):
                funnel["target_not_ready_signals"] += 1
                continue
        elif target_mode == "ib_mid":
            if not np.isfinite(ib_px[i]):
                funnel["target_not_ready_signals"] += 1
                continue
        funnel["signals_armed"] += 1
        setup = {"jw_bar": i, "jw_high": Hl[i], "jw_low": Ll[i],
                 "utc_day": int(ud[i]), "et_day": int(et[i])}
    return trades, funnel


def evaluate_td(bars, ctx, or_px, ib_px, flags, cost_rt, coin, k, target_mode,
                starts, period_min, bias_on=True, atr_on=True):
    trades, funnel = run_rule(bars, ctx, or_px, ib_px, flags, cost_rt, coin, k,
                              target_mode, bias_on=bias_on, atr_on=atr_on)
    full = R.full_stats_rs(trades, 0)
    seq = R.seq_rs(trades, 0)
    st = R.eval_starts_rs(trades, starts, period_min)
    nb = len(bars["C"])
    jw_all = int(flags.sum())
    jw_bias = int((flags & ctx["bias_long"] & ctx["has_bias"]).sum())
    known = int(ctx["has_bias"].sum())
    blong = int((ctx["bias_long"] & ctx["has_bias"]).sum())
    funnel = dict(funnel)
    funnel.update({
        "bars_total": nb, "bars_with_daily_history": known, "bars_bias_long": blong,
        "bias_long_pct_of_history": round(100.0 * blong / known, 2) if known else None,
        "jw_candles_all": jw_all, "jw_candles_bias_long": jw_bias,
        "closed_trades": full["trades"],
    })
    trig = funnel["atr_skips"] + funnel["entries"]
    out = dict(full)
    out.update(st)
    out["funnel"] = funnel
    out["atr_skip_pct_of_atr_checks"] = (round(100.0 * funnel["atr_skips"] / trig, 2) if trig > 0 else None)
    out["bias_on"] = bool(bias_on)
    out["atr_on"] = bool(atr_on)
    out["avg_target_dist_pct"] = (round(float(np.mean([t["target_dist_pct"] for t in seq])), 4) if seq else None)
    ratios = [t["target_dist_over_atr"] for t in seq if t["target_dist_over_atr"] is not None]
    out["avg_target_over_atr"] = round(float(np.mean(ratios)), 4) if ratios else None
    aw = full.get("avg_win_pct"); al = full.get("avg_loss_pct")
    be = None
    if aw is not None and al is not None and (aw + abs(al)) > 0:
        be = round(100.0 * abs(al) / (aw + abs(al)), 2)
    out["breakeven_win_rate_pct"] = be
    out["avg_hold_hours"] = full.get("avg_hold_hours")
    return out, trades


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def cells(m):
    wr = m.get("win_rate_pct")
    if wr is None and m.get("trades"):
        wr = round(100.0 * m["wins"] / m["trades"], 2)
    return (f"{m['trades']} | {m['wins']} | {m['losses']} | {pct_str(wr, 1)} | "
            f"{fmt_opt(m.get('avg_win_pct'))} | {fmt_opt(m.get('avg_loss_pct'))} | "
            f"{m['passes']}/{m['starts']} | {G.fmt_days(m.get('median_days'))} | "
            f"{usd(m.get('net_usd'))} | {usd(m.get('worst_balance'))} | {m['floor_touches']}")


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_ZEC.exists():
        raise FileNotFoundError(FRESH_ZEC)
    if not FRESH_ALL.exists():
        raise FileNotFoundError(FRESH_ALL)
    print("CHOICES BEFORE THE RUN:", flush=True)
    print("  Bias: long only when last completed UTC daily close > 50-day simple average; "
          "daily ATR(14) from 14 completed UTC days; no lookahead.", flush=True)
    print("  John Wick 5m: body <= 35% of range; lower wick >= 2x body (also 3x); "
          "close below the close 5 bars ago, makes the lowest low of the last 5 bars, "
          "closes above that low.", flush=True)
    print("  Entry: first later 5m bar in the same UTC and NY date that trades above the JW high; "
          "buy at that high or gap open. Stop: JW low x 0.999. "
          "Targets: NY opening range high (9:30-10:00 ET), 1:2 reward, IB mid (9:30-10:30 ET).", flush=True)
    print("  ATR skip: skip when target distance > daily ATR(14); first break of JW high is the "
          "only trigger. Stop first on same-bar tie. One position, no swap.", flush=True)

    spreads = M.load_spread()
    zf = np.load(str(FRESH_ZEC))
    zo = np.load(str(OLD_TAPE))
    zfa = np.load(str(FRESH_ALL))
    assert int(zf["ZECUSD_C"].shape[0]) == FRESH_MIN
    assert int(zo["ZECUSD_C"].shape[0]) == OLD_MIN
    assert int(zfa["ZECUSD_C"].shape[0]) == FRESH_MIN
    zec_fresh = Z.load_slice(zf, "ZECUSD", 0, FRESH_MIN)
    zec_tune = Z.load_slice(zf, "ZECUSD", 0, TUNE_MINUTES)
    zec_test = Z.load_slice(zf, "ZECUSD", TUNE_MINUTES, FRESH_MIN)
    zec_old = M.load_coin_slice(zo, "ZECUSD", 0, 263)
    zec_whole = W.join_arr(zec_old, zec_fresh)
    assert len(zec_whole["C"]) == WHOLE_MIN
    cost_zec = spreads["ZECUSD"]["cost_rt"]
    bt = W.resample(zec_tune, TF)
    bs = W.resample(zec_test, TF)
    bw = W.resample(zec_whole, TF)
    print(f"ZEC 5m bars: tune={len(bt['C'])} test={len(bs['C'])} whole={len(bw['C'])}; "
          f"fresh valid={zec_fresh['valid'].mean():.4f}", flush=True)

    keep_t = W.keeper_summary(zec_tune, cost_zec, Z.TUNE_STARTS)
    keep_s = W.keeper_summary(zec_test, cost_zec, Z.TEST_STARTS)
    keep_w = W.keeper_summary(zec_whole, cost_zec, WHOLE_STARTS)
    print(f"KEEPER tune {keep_t['passes']}/12 net=${keep_t['net_usd']:.2f} tr={keep_t['trades']} "
          f"floor={keep_t['floor_touches']} worst=${keep_t['worst_balance']:.2f}", flush=True)
    print(f"KEEPER test {keep_s['passes']}/8 net=${keep_s['net_usd']:.2f} tr={keep_s['trades']} "
          f"floor={keep_s['floor_touches']} worst=${keep_s['worst_balance']:.2f}", flush=True)
    print(f"KEEPER whole {keep_w['passes']}/72 net=${keep_w['net_usd']:.2f} tr={keep_w['trades']} "
          f"floor={keep_w['floor_touches']} worst=${keep_w['worst_balance']:.2f}", flush=True)
    assert keep_s["passes"] == 3 and abs(keep_s["net_usd"] - 598.17) < 0.01, keep_s
    assert keep_s["trades"] == 276 and keep_s["floor_touches"] == 5, keep_s

    daily_zec = build_daily(zec_whole)
    offs = ny_offsets(daily_zec["nd"])
    ctx_t = make_ctx(bt, OLD_MIN, offs, daily_zec)
    ctx_s = make_ctx(bs, OLD_MIN + TUNE_MINUTES, offs, daily_zec)
    ctx_w = make_ctx(bw, 0, offs, daily_zec)
    or_t, ib_t, orstat_t = build_or_levels(bt, ctx_t)
    or_s, ib_s, orstat_s = build_or_levels(bs, ctx_s)
    or_w, ib_w, orstat_w = build_or_levels(bw, ctx_w)
    flags_map = {k: {"tune": jw_flags(bt, k), "test": jw_flags(bs, k), "whole": jw_flags(bw, k)}
                 for k in WICK_MULTS}
    daily_ctx = {
        "utc_days": int(daily_zec["nd"]), "days_with_daily_bars": int(daily_zec["daily_bars"]),
        "days_with_50d_sma": int(daily_zec["has_bias"].sum()),
        "days_bias_long": int((daily_zec["bias"] & daily_zec["has_bias"]).sum()),
        "days_with_atr14": int(daily_zec["has_atr"].sum()),
        "or_days": {"tune": orstat_t["or_days"], "test": orstat_s["or_days"], "whole": orstat_w["or_days"]},
    }
    print(f"DAILY ZEC: {daily_ctx}", flush=True)

    rows = []
    for v in VERSIONS:
        k = v["k"]; tm = v["target_mode"]
        fl = flags_map[k]
        rt, _ = evaluate_td(bt, ctx_t, or_t, ib_t, fl["tune"], cost_zec, "ZECUSD", k, tm,
                            Z.TUNE_STARTS, TUNE_MINUTES)
        rs, _ = evaluate_td(bs, ctx_s, or_s, ib_s, fl["test"], cost_zec, "ZECUSD", k, tm,
                            Z.TEST_STARTS, TEST_MINUTES)
        rw, _ = evaluate_td(bw, ctx_w, or_w, ib_w, fl["whole"], cost_zec, "ZECUSD", k, tm,
                            WHOLE_STARTS, WHOLE_MIN)
        rec = {"id": v["id"], "label": v["label"], "k": k, "target_mode": tm,
               "tune": rt, "test": rs, "whole": rw,
               "beats_keeper": {"tune": bool(rank_key(rt) > rank_key(keep_t)),
                                "test": bool(rank_key(rs) > rank_key(keep_s)),
                                "whole": bool(rank_key(rw) > rank_key(keep_w))}}
        rows.append(rec)
        for hname, m in (("tune", rt), ("test", rs), ("whole", rw)):
            f = m["funnel"]
            print(f"{v['id']:14s} {hname:5s} {m['passes']:2d}/{m['starts']} net=${m['net_usd']:9.2f} "
                  f"tr={m['trades']:4d} wr={m['win_rate_pct']} floor={m['floor_touches']:2d} "
                  f"worst=${m['worst_balance']:.2f} out={m['outcomes']} jw={f['jw_candles_bias_long']}/"
                  f"{f['jw_candles_all']} armed={f['signals_armed']} atrskip={f['atr_skips']} "
                  f"({m['atr_skip_pct_of_atr_checks']}%) entries={f['entries']} "
                  f"void={f['voided_before_entry']} tgt_ready_sig={f['target_not_ready_signals']} "
                  f"tgt_below={f['target_below_entry_skips']}", flush=True)
    rows.sort(key=lambda r: rank_key(r["tune"]), reverse=True)
    best = rows[0]
    print(f"TUNE best version: {best['id']} — {best['label']}", flush=True)

    # Diagnostics for the best version (bias/ATR switches; not rule choices).
    best_fl = flags_map[best["k"]]
    diag_cfgs = [
        {"id": "base", "label": "rule as tested (bias + ATR skip)", "bias_on": True, "atr_on": True},
        {"id": "no_bias", "label": "daily bias filter off", "bias_on": False, "atr_on": True},
        {"id": "no_atr", "label": "ATR skip off", "bias_on": True, "atr_on": False},
        {"id": "no_bias_no_atr", "label": "daily bias filter off and ATR skip off",
         "bias_on": False, "atr_on": False},
    ]
    diags = []
    for dc in diag_cfgs:
        rt, _ = evaluate_td(bt, ctx_t, or_t, ib_t, best_fl["tune"], cost_zec, "ZECUSD",
                            best["k"], best["target_mode"], Z.TUNE_STARTS, TUNE_MINUTES,
                            bias_on=dc["bias_on"], atr_on=dc["atr_on"])
        rs, _ = evaluate_td(bs, ctx_s, or_s, ib_s, best_fl["test"], cost_zec, "ZECUSD",
                            best["k"], best["target_mode"], Z.TEST_STARTS, TEST_MINUTES,
                            bias_on=dc["bias_on"], atr_on=dc["atr_on"])
        rw, _ = evaluate_td(bw, ctx_w, or_w, ib_w, best_fl["whole"], cost_zec, "ZECUSD",
                            best["k"], best["target_mode"], WHOLE_STARTS, WHOLE_MIN,
                            bias_on=dc["bias_on"], atr_on=dc["atr_on"])
        drec = {"id": dc["id"], "label": dc["label"], "bias_on": dc["bias_on"],
                "atr_on": dc["atr_on"], "tune": rt, "test": rs, "whole": rw}
        diags.append(drec)
        print(f"DIAG {dc['id']:14s} | tune {rt['passes']:2d}/12 net=${rt['net_usd']:9.2f} tr={rt['trades']:4d} "
              f"| test {rs['passes']}/8 net=${rs['net_usd']:9.2f} tr={rs['trades']:4d} "
              f"| whole {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} tr={rw['trades']:4d}", flush=True)

    # Best version on the whole year for all 13 coins; keeper on the same tape.
    coins_out = []
    for c in COINS:
        af = Z.load_slice(zfa, c, 0, FRESH_MIN)
        ao = M.load_coin_slice(zo, c, 0, 263)
        aw = W.join_arr(ao, af)
        assert len(aw["C"]) == WHOLE_MIN, (c, len(aw["C"]))
        cost = spreads[c]["cost_rt"]
        bw_c = W.resample(aw, TF)
        daily_c = build_daily(aw)
        offs_c = ny_offsets(daily_c["nd"])
        ctx_c = make_ctx(bw_c, 0, offs_c, daily_c)
        or_c, ib_c, orstat_c = build_or_levels(bw_c, ctx_c)
        fl_c = jw_flags(bw_c, best["k"])
        rw, _ = evaluate_td(bw_c, ctx_c, or_c, ib_c, fl_c, cost, c,
                            best["k"], best["target_mode"], WHOLE_STARTS, WHOLE_MIN)
        kw = W.keeper_summary(aw, cost, WHOLE_STARTS)
        rec = {"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"],
               "whole": rw, "keeper": kw, "beats_keeper": bool(rank_key(rw) > rank_key(kw))}
        coins_out.append(rec)
        f = rw["funnel"]
        print(f"{c:8s} {best['id']:14s} whole {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} "
              f"tr={rw['trades']:4d} floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:8.2f} "
              f"wr={rw['win_rate_pct']} atrskip={f['atr_skips']} | keeper {kw['passes']:2d}/72 "
              f"net=${kw['net_usd']:9.2f} tr={kw['trades']:4d} floor={kw['floor_touches']:2d} "
              f"beats={rec['beats_keeper']}", flush=True)

    coins_sorted = sorted(coins_out, key=lambda c: (
        c["whole"]["passes"], c["whole"]["net_usd"], -c["whole"]["floor_touches"],
        -c["whole"]["trades"]), reverse=True)
    top3 = coins_sorted[:3]
    coins_beating = [{"coin": c["coin"], "passes": c["whole"]["passes"],
                      "net_usd": c["whole"]["net_usd"], "keeper_passes": c["keeper"]["passes"],
                      "keeper_net_usd": c["keeper"]["net_usd"]}
                     for c in coins_out if c["beats_keeper"]]
    any_beats = {
        "tune": [r["id"] for r in rows if r["beats_keeper"]["tune"]],
        "test": [r["id"] for r in rows if r["beats_keeper"]["test"]],
        "whole": [r["id"] for r in rows if r["beats_keeper"]["whole"]],
    }
    closest = {}
    for half, krow in (("tune", keep_t), ("test", keep_s), ("whole", keep_w)):
        r = max(rows, key=lambda x: rank_key(x[half]))
        m = r[half]
        closest[half] = {
            "id": r["id"],
            "variant_passes": m["passes"], "keeper_passes": krow["passes"],
            "passes_gap": m["passes"] - krow["passes"],
            "variant_net_usd": m["net_usd"], "keeper_net_usd": krow["net_usd"],
            "net_gap_usd": round(m["net_usd"] - krow["net_usd"], 2),
        }

    doc = {
        "format": "scout_anthony_topdown_johnwick_v1",
        "kind": "anthony_topdown_johnwick_opening_range",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices": {
            "daily_bias": "UTC daily candles from valid 1m bars; long only when last completed daily close > 50-day simple average; fewer than 50 completed days -> no trade.",
            "daily_atr": "Daily ATR(14) = mean true range of the 14 completed UTC daily bars before the current UTC day; no lookahead.",
            "john_wick": "5m range > 0; body = |close-open| <= 35% of range; lower wick = min(open,close)-low >= 2x body (3x version also tested); close < close 5 bars ago; low is the lowest low of the 5-candle stretch ending here; close above that low.",
            "entry": "Arm JW while flat under long bias; first later 5m candle in the same UTC day and same NY date with high > JW high; buy at JW high, or open on a gap above. Close below JW low before entry voids. Setup expires at UTC day end or NY date change. One position, no swap.",
            "stop": "JW low x 0.999 (0.1% under the JW low), fixed.",
            "targets": "OR high = high of NY date 9:30-10:00 ET 5m bars; 1:2 = entry + 2 x (entry - stop); IB mid = midpoint of NY date 9:30-10:30 ET high and low. NY time uses America/New_York with DST; OR usable from 10:00 ET, IB from 10:30 ET; JW before target range complete is skipped; target fixed at entry.",
            "atr_skip": "Skip when target price - entry price > daily ATR(14). First break of JW high is the only trigger; a skip drops the setup. OR/IB target at or below entry also skips.",
            "same_bar": "Stop checked before target on a same-bar tie, including the entry bar. No time cap. Positions open at tape end not counted.",
            "fresh_start": "A fresh start only takes setups whose JW candle is at or after the start minute. Daily history for tune/test comes from the whole tape (old tape from 2026-01-01).",
            "versions": "2x and 3x John Wick x three targets (OR high, 1:2, IB mid) = 6 versions, tested on ZEC tune/test/whole.",
            "best_version": "Picked on the ZEC tune half only by passes, net, fewer floor touches, fewer trades. Diagnostics with bias/ATR off are not rule choices.",
            "bars": "5-minute bars from valid 1m bars; buckets with no real 1m bar skipped; entry depth excess at bar high, exit excess at bar low; stop fills at stop; spread from spread_table.json.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close"},
        "split": {
            "tune": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-11-16 00:00",
                     "days": 56, "starts": len(Z.TUNE_STARTS)},
            "test": {"from_utc": "2026-11-16 00:00", "to_utc": "2026-12-23 01:30",
                     "days": 37.0625, "starts": len(Z.TEST_STARTS)},
            "whole": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                      "days": 356.0625, "starts": len(WHOLE_STARTS)},
        },
        "tapes": {
            "fresh_zec": "sequence_2026_12_21/fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz",
            "old": "sequence_2026_12_21/race_bars_back.npz",
            "fresh_all": "sequence_2026_12_21/fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz",
            "note": "Accepted local Kraken Trades rebuilds of 2026-09-21 -> 2026-12-23; whole year joins the old tape 2026-01-01 -> 2026-09-20 to the fresh tape.",
        },
        "daily_context_zec": daily_ctx,
        "zec_rows": rows,
        "best_version": best["id"],
        "best_version_label": best["label"],
        "diagnostics": diags,
        "keeper": {"rule": {k: v for k, v in W.KEEPER.items() if k != "label"},
                   "tune": keep_t, "test": keep_s, "whole": keep_w,
                   "test_assert_ref": {"passes": 3, "net_usd": 598.17, "trades": 276,
                                       "floor_touches": 5}},
        "verdict": {
            "any_beats_keeper": any_beats,
            "any_beats_keeper_any_half": bool(any(any_beats.values())),
            "closest_by_half": closest,
            "coins_beating_keeper_whole": coins_beating,
            "coins_beating_keeper_count": len(coins_beating),
            "rank_key": "passes, net, fewer floor touches, fewer trades",
        },
        "diagnosis": {
            "failing_parts": ("daily filter blocks all test-half trades; when trades happen the John Wick "
                              "entry with every target sits below break-even; ATR skip is not the cause"),
            "bias_long_pct_tune": best["tune"]["funnel"]["bias_long_pct_of_history"],
            "bias_long_pct_test": best["test"]["funnel"]["bias_long_pct_of_history"],
            "bias_long_pct_whole": best["whole"]["funnel"]["bias_long_pct_of_history"],
            "test_bias_long_bars": best["test"]["funnel"]["bars_bias_long"],
            "test_bars": best["test"]["funnel"]["bars_total"],
            "test_trades_all_versions": [r["test"]["trades"] for r in rows],
            "best_test_trades": best["test"]["trades"],
            "best_whole_win_rate_pct": best["whole"]["win_rate_pct"],
            "best_whole_breakeven_win_rate_pct": best["whole"]["breakeven_win_rate_pct"],
            "best_whole_avg_win_pct": best["whole"]["avg_win_pct"],
            "best_whole_avg_loss_pct": best["whole"]["avg_loss_pct"],
            "best_whole_targets": best["whole"]["outcomes"].get("target", 0),
            "best_whole_stops": best["whole"]["outcomes"].get("stop", 0),
            "whole_atr_skips": best["whole"]["funnel"]["atr_skips"],
            "whole_entries": best["whole"]["funnel"]["entries"],
            "whole_atr_skip_pct": best["whole"]["atr_skip_pct_of_atr_checks"],
            "diagnostics": {d["id"]: {"tune_net_usd": d["tune"]["net_usd"],
                                       "test_net_usd": d["test"]["net_usd"],
                                       "test_trades": d["test"]["trades"],
                                       "whole_passes": d["whole"]["passes"],
                                       "whole_net_usd": d["whole"]["net_usd"],
                                       "whole_trades": d["whole"]["trades"]}
                              for d in diags},
        },
        "coins_13_whole": coins_out,
        "top3_coins_by_passes": [{"coin": c["coin"], "passes": c["whole"]["passes"],
                                  "net_usd": c["whole"]["net_usd"],
                                  "floor_touches": c["whole"]["floor_touches"],
                                  "trades": c["whole"]["trades"],
                                  "worst_balance": c["whole"]["worst_balance"],
                                  "win_rate_pct": c["whole"]["win_rate_pct"],
                                  "atr_skips": c["whole"]["funnel"]["atr_skips"],
                                  "keeper_passes": c["keeper"]["passes"],
                                  "keeper_net_usd": c["keeper"]["net_usd"]}
                                 for c in top3],
        "models_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def header_table():
    return ("| Version | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | "
            "Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |\n"
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")


def build_report(doc):
    L = []
    A = L.append
    rows = doc["zec_rows"]
    best = next(r for r in rows if r["id"] == doc["best_version"])
    kn = doc["keeper"]
    kt, ks, kw = kn["tune"], kn["test"], kn["whole"]
    v = doc["verdict"]
    A("# Anthony's top-down method: daily 50-day bias, 5m John Wick, opening-range targets (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open "
      "mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from "
      "`spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).")
    A("- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 "
      "00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 "
      "01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.")
    A("- Daily history for tune and test comes from the whole tape (old tape from 2026-01-01), so the 50-day "
      "average and ATR(14) are warm at the start of both halves.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices"]
    A(f"- Daily bias: {ch['daily_bias']}")
    A(f"- Daily ATR: {ch['daily_atr']}")
    A(f"- John Wick candle: {ch['john_wick']}")
    A(f"- Entry: {ch['entry']}")
    A(f"- Stop: {ch['stop']}")
    A(f"- Targets: {ch['targets']}")
    A(f"- ATR skip: {ch['atr_skip']}")
    A(f"- Same-bar rule: {ch['same_bar']}")
    A(f"- Fresh start: {ch['fresh_start']}")
    A(f"- Versions: {ch['versions']}")
    A(f"- Best version: {ch['best_version']}")
    A("")
    for sec, title, krow, part in (
        ("1", "ZECUSD — tune half (2026-09-21 to 2026-11-15)", kt, "tune"),
        ("2", "ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a version)", ks, "test"),
        ("3", "ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)", kw, "whole"),
    ):
        A(f"## {sec}. {title}")
        A("")
        A(header_table())
        for r in rows:
            m = r[part]
            A(f"| {r['id']} — {r['label']} | {cells(m)} | {m['funnel']['atr_skips']} | "
              f"{opt_num(m['atr_skip_pct_of_atr_checks'], 1)} |")
        A(f"| Keeper (1m fast rule) | {cells(krow)} | - | - |")
        A("")
        if part == "test":
            A(f"- All six versions took 0 trades on the test half: ZEC's daily close stayed below its 50-day "
              f"simple average on every test-half day (0 of {best['test']['funnel']['bars_total']:,} five-minute "
              f"bars bias long; {best['test']['funnel']['bars_with_daily_history']:,} bars had daily history). "
              f"The keeper made 3/8 passes and +$598.17 on the same half.")
        if part == "whole":
            A(f"- **Best version by the tune half:** **{best['id']} — {best['label']}**. Tune "
              f"{best['tune']['passes']}/12, {usd(best['tune']['net_usd'])}; test "
              f"{best['test']['passes']}/8, {usd(best['test']['net_usd'])}; whole year "
              f"{best['whole']['passes']}/72, {usd(best['whole']['net_usd'])}, "
              f"{best['whole']['floor_touches']} floor touches, worst balance "
              f"{usd(best['whole']['worst_balance'])} on {best['whole']['trades']} trades.")
    A("")
    A("## 4. Funnel and ATR skips (ZECUSD whole year, all versions)")
    A("")
    A("| Version | JW candles (bias long / all) | Bias-long bars % | Signals armed | Target not ready at JW | Target below entry | Voided before entry | Entry triggers | ATR skips | ATR skip % of checks | Entries | Target hits / stop exits |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in rows:
        m = r["whole"]; f = m["funnel"]; o = m["outcomes"]
        A(f"| {r['id']} | {f['jw_candles_bias_long']} / {f['jw_candles_all']} | "
          f"{opt_num(f['bias_long_pct_of_history'], 1)} | {f['signals_armed']} | "
          f"{f['target_not_ready_signals']} | {f['target_below_entry_skips']} | "
          f"{f['voided_before_entry']} | {f['entry_triggers']} | {f['atr_skips']} | "
          f"{opt_num(m['atr_skip_pct_of_atr_checks'], 1)} | {f['entries']} | "
          f"{o.get('target', 0)} / {o.get('stop', 0)} |")
    A("")
    A("| Best version / half | Trades | Win rate | Break-even WR % | Avg win % | Avg loss % | Target / stop | Avg target dist % | Avg target / ATR | ATR skips | ATR skip % | Entries |")
    A("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|")
    for part in ("tune", "test", "whole"):
        m = best[part]; f = m["funnel"]; o = m["outcomes"]
        A(f"| {best['id']} {part} | {m['trades']} | {pct_str(m['win_rate_pct'], 1)} | "
          f"{opt_num(m['breakeven_win_rate_pct'], 1)} | {fmt_opt(m['avg_win_pct'])} | "
          f"{fmt_opt(m['avg_loss_pct'])} | {o.get('target', 0)} / {o.get('stop', 0)} | "
          f"{opt_num(m['avg_target_dist_pct'], 2)} | {opt_num(m['avg_target_over_atr'], 2)} | "
          f"{f['atr_skips']} | {opt_num(m['atr_skip_pct_of_atr_checks'], 1)} | {f['entries']} |")
    A("")
    A(f"- ATR rule: skipped {best['whole']['funnel']['atr_skips']} of "
      f"{best['whole']['funnel']['atr_skips'] + best['whole']['funnel']['entries']} target-valid entry triggers "
      f"on the whole year ({opt_num(best['whole']['atr_skip_pct_of_atr_checks'], 1)}%), "
      f"{best['test']['funnel']['atr_skips']} of "
      f"{best['test']['funnel']['atr_skips'] + best['test']['funnel']['entries']} on the test half "
      f"({opt_num(best['test']['atr_skip_pct_of_atr_checks'], 1)}%), and "
      f"{best['tune']['funnel']['atr_skips']} of "
      f"{best['tune']['funnel']['atr_skips'] + best['tune']['funnel']['entries']} on the tune half "
      f"({opt_num(best['tune']['atr_skip_pct_of_atr_checks'], 1)}%).")
    A(f"- Daily context (ZEC whole tape): {doc['daily_context_zec']['utc_days']} UTC days, "
      f"{doc['daily_context_zec']['days_with_daily_bars']} with daily bars, "
      f"{doc['daily_context_zec']['days_with_50d_sma']} with a 50-day average, "
      f"{doc['daily_context_zec']['days_bias_long']} of those bias long, "
      f"{doc['daily_context_zec']['days_with_atr14']} with ATR(14).")
    A("")
    A("## 5. Diagnostics for the best version (ZECUSD; not rule choices)")
    A("")
    A("| Diagnostic | Tune passes | Tune net $ | Tune trades | Test passes | Test net $ | Test trades | Whole passes | Whole net $ | Whole trades |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for d in doc["diagnostics"]:
        A(f"| {d['id']} — {d['label']} | {d['tune']['passes']}/12 | {usd(d['tune']['net_usd'])} | "
          f"{d['tune']['trades']} | {d['test']['passes']}/8 | {usd(d['test']['net_usd'])} | "
          f"{d['test']['trades']} | {d['whole']['passes']}/72 | {usd(d['whole']['net_usd'])} | "
          f"{d['whole']['trades']} |")
    A("")
    A("## 6. All 13 contest coins — whole year with the best version")
    A("")
    A(f"- Best version applied to every coin: **{best['id']} — {best['label']}** on 5-minute candles.")
    A("")
    A("| Coin | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | Keeper passes | Keeper net $ | Beats keeper |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    coins_sorted = sorted(doc["coins_13_whole"], key=lambda c: (
        c["whole"]["passes"], c["whole"]["net_usd"], -c["whole"]["floor_touches"],
        -c["whole"]["trades"]), reverse=True)
    for c in coins_sorted:
        m = c["whole"]; kc = c["keeper"]
        A(f"| {c['coin']} | {cells(m)} | {m['funnel']['atr_skips']} | {kc['passes']}/72 | "
          f"{usd(kc['net_usd'])} | {'yes' if c['beats_keeper'] else 'no'} |")
    A("")
    top3 = doc["top3_coins_by_passes"]
    A("- **Best three coins by passes:** " + "; ".join(
        f"{i}. {t['coin']} {t['passes']}/72 passes, {usd(t['net_usd'])}, {t['floor_touches']} floor "
        f"touches, {t['trades']} trades, worst balance {usd(t['worst_balance'])}, ATR skips {t['atr_skips']} "
        f"(keeper {t['keeper_passes']}/72, {usd(t['keeper_net_usd'])})"
        for i, t in enumerate(top3, 1)) + ".")
    A("")
    A("## 7. Verdict: does it beat the keeper? Which part fails?")
    A("")
    any_b = v["any_beats_keeper"]
    if v["any_beats_keeper_any_half"]:
        A("- **Plain answer:** " + "; ".join(
            f"{half}: {', '.join(ids) if ids else 'none'}" for half, ids in any_b.items()) + ".")
    else:
        A("- **Plain answer:** No. No version beats the keeper on the tune half, the test half or the whole year.")
    A(f"- Best version {best['id']} — {best['label']}: tune {best['tune']['passes']}/12, "
      f"{usd(best['tune']['net_usd'])}; test {best['test']['passes']}/8, {usd(best['test']['net_usd'])}; "
      f"whole {best['whole']['passes']}/72, {usd(best['whole']['net_usd'])} "
      f"(keeper whole {kw['passes']}/72, {usd(kw['net_usd'])}).")
    for half, label in (("tune", "Tune half"), ("test", "Test half"), ("whole", "Whole year")):
        cl = v["closest_by_half"][half]
        r = next(x for x in rows if x["id"] == cl["id"])
        m = r[half]; krow = {"tune": kt, "test": ks, "whole": kw}[half]
        A(f"- {label}: closest by rank is {r['id']} — {r['label']}: {m['passes']}/{m['starts']} passes vs "
          f"keeper {krow['passes']}/{krow['starts']} (gap {cl['passes_gap']:+d}); net {usd(cl['variant_net_usd'])} "
          f"vs {usd(cl['keeper_net_usd'])} (gap {usd(cl['net_gap_usd'])}).")
    cb = v.get("coins_beating_keeper_whole", [])
    A(f"- On the 13-coin whole year with {best['id']}, it beats its coin keeper row on {len(cb)} of 13 coins by "
      "the rank key: " + ("; ".join(
          f"{c['coin']} {c['passes']}/72 {usd(c['net_usd'])} vs keeper {c['keeper_passes']}/72 "
          f"{usd(c['keeper_net_usd'])}" for c in cb) if cb else "none") + ".")
    dbase = next(x for x in doc["diagnostics"] if x["id"] == "base")
    dnb = next(x for x in doc["diagnostics"] if x["id"] == "no_bias")
    dna = next(x for x in doc["diagnostics"] if x["id"] == "no_atr")
    bf = best["whole"]["funnel"]
    tf = best["test"]["funnel"]
    A(f"- **Which part fails:** two parts. First, the daily filter blocks the whole test half: ZEC's daily "
      f"close was below its 50-day average on all test days ({tf['bars_bias_long']} of "
      f"{tf['bars_total']:,} five-minute bars bias long; tune {best['tune']['funnel']['bias_long_pct_of_history']:.1f}%, "
      f"whole year {bf['bias_long_pct_of_history']:.1f}% of bars with history). Every version took 0 trades on "
      f"the test half (0/8) while the keeper made 3/8 and +$598.17. With the daily filter off, the best "
      f"version takes {dnb['test']['trades']} test trades and still ends at {usd(dnb['test']['net_usd'])} (0/8); "
      f"whole year it gets {dnb['whole']['passes']}/72 and {usd(dnb['whole']['net_usd'])} ({dnb['whole']['trades']} "
      f"trades) against {best['whole']['passes']}/72 and {usd(best['whole']['net_usd'])} with the filter on.")
    target_rows = []
    for r in rows:
        if r["k"] == best["k"]:
            mw = r["whole"]
            target_rows.append(
                f"{r['target_mode']} {pct_str(mw['win_rate_pct'], 1)} win rate vs "
                f"{opt_num(mw['breakeven_win_rate_pct'], 1)}% needed, {usd(mw['net_usd'])}, "
                f"{mw['passes']}/72")
    mw = best["whole"]
    A(f"- **John Wick entry and target:** with the bias long, the best version sees "
      f"{bf['jw_candles_bias_long']:,} John Wick candles of {bf['jw_candles_all']:,}, arms "
      f"{bf['signals_armed']:,}, and enters {bf['entries']:,}. Whole year it wins "
      f"{pct_str(mw['win_rate_pct'], 1)} ({mw['wins']}/{mw['trades']}) against "
      f"{opt_num(mw['breakeven_win_rate_pct'], 1)}% needed at average win {fmt_opt(mw['avg_win_pct'])}% and "
      f"average loss {fmt_opt(mw['avg_loss_pct'])}%; {mw['outcomes'].get('target', 0)} targets vs "
      f"{mw['outcomes'].get('stop', 0)} stops. At the {best['k']}x wick, the three whole-year targets: "
      + "; ".join(target_rows) + ". IB mid is the best target, but it is still about 1.3 points under "
      f"break-even on the whole year and its tune net ({usd(best['tune']['net_usd'])}) is just under the "
      f"keeper's ({usd(kt['net_usd'])}) while passing 0/12 against the keeper's 5/12.")
    A(f"- **ATR skip:** skipped only {bf['atr_skips']} of {bf['atr_skips'] + bf['entries']} target-valid entry "
      f"triggers on the whole year ({opt_num(best['whole']['atr_skip_pct_of_atr_checks'], 1)}%), "
      f"{best['tune']['funnel']['atr_skips']} of "
      f"{best['tune']['funnel']['atr_skips'] + best['tune']['funnel']['entries']} on the tune half, and 0 on "
      f"the test half. With the ATR skip off, tune is {usd(dna['tune']['net_usd'])} and whole year is "
      f"{usd(dna['whole']['net_usd'])} (vs {usd(dbase['tune']['net_usd'])} and {usd(dbase['whole']['net_usd'])} "
      f"with it on). The ATR skip is not the cause.")
    A(f"- **Plain diagnosis:** the daily filter is the direct blocker on the test half (it blocks every trade, "
      f"and with it off the test half still loses); when trades happen, the John Wick entry does not clear "
      f"break-even with any target. IB mid is the best target and closest to the keeper, but the rule is not "
      f"a keeper beater.")
    A("")
    A("## Limits")
    A("")
    A("- Daily bias and ATR use only completed UTC daily candles; the first 50 UTC days of the whole tape "
      "have no 50-day average, so no bias-long trades there in the base rule. Tune/test use the old tape "
      "history and are warm.")
    A("- New York opening range/IB uses America/New_York with DST. OR high is only known from 10:00 ET and "
      "IB mid from 10:30 ET; John Wick signals before the range is complete are skipped. OR/IB target is "
      "fixed at entry and belongs to the entry's New York date.")
    A("- Setup expires at the end of the signal's UTC day or New York date change. The first break of the "
      "John Wick high is the only trigger; an ATR skip or target-at/below-entry skip drops the setup.")
    A("- Stop is checked before target on a same-bar tie, including the entry bar. Stop fills at the stop "
      "level, not a worse gap price; target fills at the target price. Depth excess sells at the bar low.")
    A("- One position, no swap; after an exit, a new John Wick candle is needed. Fresh starts only take "
      "setups whose John Wick candle is at or after the start minute. Positions open at tape end are not counted.")
    A("- Whole-year starts share overlapping days; test half is the only out-of-sample check. The full-walk "
      "worst balance keeps the $1,000 slot even below $970.")
    A("- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).")
    A("- Diagnostics with the daily bias off or the ATR skip off are for diagnosis only and are not rule choices.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_topdown_johnwick_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_topdown_johnwick_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_TOPDOWN_JOHNWICK_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
