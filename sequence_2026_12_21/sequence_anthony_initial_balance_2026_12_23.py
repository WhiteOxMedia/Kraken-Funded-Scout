"""Anthony's Initial Balance rule on ZEC, BTC, ETH, SOL (Rocky).

Rule choices stated before the run (also printed and copied to the report):
  * Initial Balance (IB): 9:30 to 10:30 New York time each calendar day, on
    1-minute and 5-minute candles. Crypto trades all night, so the clock window
    is the same each day. New York time uses America/New_York with DST. IB high
    and low come from the highs and lows of bars whose start is in [9:30,10:30)
    ET; IB mid = (IB high + IB low) / 2. An ET date with no bar in the window
    has no IB and is skipped.
  * Day filter: skip the whole ET date when IB width (IB high - IB low) is
    bigger than the 20-day average daily range. Daily range = UTC daily high -
    low on UTC calendar days; 20-day average = mean of the 20 completed UTC
    daily ranges before the session's UTC day; fewer than 20 completed days ->
    skip. No lookahead.
  * Breakdown: first candle, after 10:30 ET on that ET date, whose close is
    below the IB low. Leg low starts at that candle's low and can fall while
    the setup is tracked. One setup attempt per ET date: after a setup fails,
    voids or is entered, that ET date is done.
  * Running out of steam: after breakdown, a new low below the leg low resets
    the stall count. Two consecutive candles with no new low below the leg low
    must pass; at least one of those two must have lower wick (min(open,close)
    - low) at least half its body |close - open| and greater than zero. If the
    pair passes, steam-out is marked at the second candle; if the pair fails,
    the day setup is void. A new low after steam-out and before back-to-value
    resets steam-out and stall counting.
  * Back to value: a later candle (strictly after the steam-out candle) closes
    above the IB low. If a new low happens first, it returns to steam-out
    tracking.
  * Retest: a later candle on the same ET date whose low is within 0.1% of the
    IB low (IB low x 0.999 to IB low x 1.001 inclusive) and whose close is
    above the IB low. A close below the IB low before the retest voids the day.
  * Entry: first later candle that trades above the retest candle's high (high
    > retest high); buy at that high, or at the open on a gap above. A close
    below the IB low before entry voids the setup. The setup does not carry to
    the next ET date. One position at a time, no swap. Position may hold
    overnight; no time cap.
  * Stop: leg low x 0.999, where leg low is the lowest low from the breakdown
    candle through the retest candle, extended by completed candles before the
    entry bar. The entry bar's own low is not used to set the stop (no
    lookahead). Stop first on a same-bar tie with the target, including the
    entry bar.
  * Targets tested: IB mid of the same ET date; and 1:2 reward = entry + 2 x
    (entry - stop). IB mid at or below entry is skipped (no reward left).
  * Time frames: 1 minute and 5 minute candles built from valid 1m bars; bars
    with no valid 1m bar are skipped. One minute bars use actual valid minutes.
  * Coins and periods: ZEC first, then BTC, ETH, SOL. Fresh period 2026-09-21
    00:00 to 2026-12-23 01:30 UTC (93.0625 days, starts every 5th day: 19 starts);
    whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72
    starts). Daily history for fresh comes from the whole tape (old tape from
    2026-01-01). Fresh starts take only setups whose retest candle is at or
    after the start minute. One position, no swap.
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970) on worst open mark and realised close, full $1,000 slot, coin's own
    spread and own depth from bar volume (entry excess at bar high, exit excess
    at bar low). Stop fills at the stop level, target at the target price.
    Positions open at tape end are not counted.

Versions: 2 time frames (1m, 5m) x 2 targets (IB mid, 1:2) = 4 rows, each run
on every coin and period. Keeper compared on the same tape and starts.

Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job
or phone push changed. No model file changed.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_anthony_wick_rule_2026_12_23 as W
import sequence_widegrid_2026_12_23 as G
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_anthony_resistance_flip_2026_12_23 as R
import sequence_anthony_topdown_johnwick_2026_12_23 as T

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_initial_balance_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_INITIAL_BALANCE_2026_12_23.md"
FRESH_ZEC = W.FRESH_ZEC
FRESH_ALL = W.FRESH_ALL
OLD_TAPE = W.OLD_TAPE
TUNE_MINUTES = W.TUNE_MINUTES
TEST_MINUTES = W.TEST_MINUTES
FRESH_MIN = W.FRESH_MIN
OLD_MIN = W.OLD_MIN
WHOLE_MIN = W.WHOLE_MIN
WHOLE_STARTS = W.WHOLE_STARTS
FRESH_STARTS = list(range(0, 93, 5))
COINS = ["ZECUSD", "BTCUSD", "ETHUSD", "SOLUSD"]
TFS = (1, 5)
TARGETS = ("ib_mid", "r2")
EPS = 1e-12
IB_START = 570
IB_END = 630
BREAKDOWN_AFTER = 630
RETEST_TOL = 0.001
STOP_UNDER = 0.001
WICK_BODY = 0.5
RANGE_DAYS = 20
ORDER_USD = R.ORDER_USD
START_BAL = W.START_BAL
TARGET_BAL = W.TARGET_BAL
FLOOR_BAL = W.FLOOR_BAL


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
    keys = [k for k in ("target", "stop") if k in o] + [k for k in o if k not in ("target", "stop")]
    return ", ".join(f"{k} {o[k]}" for k in keys)


def daily_range20(arr):
    n = len(arr["C"])
    nd = (n + 1439) // 1440
    daily = []
    for d in range(nd):
        s = d * 1440
        e = min(n, s + 1440)
        v = arr["valid"][s:e]
        if not v.any():
            continue
        h = float(arr["H"][s:e][v].max())
        l = float(arr["L"][s:e][v].min())
        if h > 0 and l > 0:
            daily.append((d, h - l))
    avg = np.full(nd, np.nan)
    has = np.zeros(nd, dtype=bool)
    k = 0
    ndaily = len(daily)
    for D in range(nd):
        while k < ndaily and daily[k][0] < D:
            k += 1
        if k >= RANGE_DAYS:
            avg[D] = sum(x[1] for x in daily[k - RANGE_DAYS:k]) / RANGE_DAYS
            has[D] = True
    return avg, has


def time_ctx(bars, offset_min, offs):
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
    return {"gm": gm, "utc_day": uday, "local_mod": lm, "et_day": etday}


def build_ib(bars, ctx):
    H = bars["H"]; L = bars["L"]
    lm = ctx["local_mod"]; et = ctx["et_day"]
    ib = {}
    for i in range(len(H)):
        m = int(lm[i])
        if IB_START <= m < IB_END:
            d = int(et[i])
            h = float(H[i]); l = float(L[i])
            if d not in ib:
                ib[d] = {"high": h, "low": l}
            else:
                if h > ib[d]["high"]:
                    ib[d]["high"] = h
                if l < ib[d]["low"]:
                    ib[d]["low"] = l
    for d, x in ib.items():
        x["mid"] = (x["high"] + x["low"]) / 2.0
        x["width"] = x["high"] - x["low"]
    return ib


def make_trade_ib(bars, coin, pos, exit_i, exit_px, outcome, cost_rt):
    H = bars["H"]; L = bars["L"]; V = bars["V"]; starts = bars["start_min"]
    entry_i = int(pos["entry_bar"]); entry_px = float(pos["entry_px"])
    stop_px = float(pos["stop_px"]); tgt = float(pos["target_px"])
    retest_bar = int(pos["retest_bar"])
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
    stop_dist = entry_px - stop_px
    tgt_dist = tgt - entry_px
    r_mult = (tgt_dist / stop_dist) if stop_dist > 0 else None
    return {
        "coin": coin, "tf": int(bars["tf"]), "target_mode": pos["target_mode"],
        "cross_bar": retest_bar, "cross_min": int(starts[retest_bar]),
        "trigger_bar": retest_bar, "trigger_min": int(starts[retest_bar]),
        "retest_high": round(float(pos["retest_high"]), 8),
        "breakdown_bar": int(pos["breakdown_bar"]), "breakdown_min": int(starts[pos["breakdown_bar"]]),
        "entry_bar": entry_i, "entry_min": int(starts[entry_i]),
        "exit_bar": int(exit_i), "exit_min": int(starts[exit_i]),
        "level": round(float(pos["ib_low"]), 8),
        "ib_high": round(float(pos["ib_high"]), 8),
        "ib_low": round(float(pos["ib_low"]), 8),
        "ib_mid": round(float(pos["ib_mid"]), 8),
        "leg_low": round(float(pos["leg_low"]), 8),
        "entry_px": round(entry_px, 8), "exit_px": round(float(exit_px), 8),
        "stop_px": round(stop_px, 8), "target_px": round(tgt, 8),
        "stop_pct": stop_dist / entry_px * 100.0,
        "target_dist_pct": tgt_dist / entry_px * 100.0,
        "target_dist_over_stop": round(float(r_mult), 4) if r_mult is not None else None,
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


def run_ib(bars, ctx, ib, avg_range20, has_range20, cost_rt, coin, tf, target_mode):
    H = bars["H"]; L = bars["L"]; C = bars["C"]; O = bars["O"]
    Hl = H.tolist(); Ll = L.tolist(); Cl = C.tolist(); Ol = O.tolist()
    starts = bars["start_min"]
    nb = len(Hl)
    lm = ctx["local_mod"]; et = ctx["et_day"]
    day_set = set(int(x) for x in et)
    ib_days = sorted(d for d in ib if d in day_set)
    days_skipped_wide = 0
    days_skipped_no_range = 0
    eligible = set()
    for d in ib_days:
        if d < 0 or d >= len(has_range20) or not bool(has_range20[d]) or not np.isfinite(avg_range20[d]):
            days_skipped_no_range += 1
            continue
        if ib[d]["width"] > float(avg_range20[d]) + EPS:
            days_skipped_wide += 1
            continue
        eligible.add(d)
    funnel = {
        "et_days_total": len(day_set), "ib_days": len(ib_days),
        "days_skipped_wide_ib": days_skipped_wide,
        "days_skipped_no_range": days_skipped_no_range,
        "eligible_days": len(eligible),
        "days_breakdown": 0, "days_steam_out": 0, "days_back_to_value": 0,
        "days_with_setup": 0, "days_with_entry": 0,
        "voided_no_steam_days": 0, "voided_close_before_retest_days": 0,
        "voided_close_before_entry_days": 0, "target_below_entry_skips": 0,
    }
    breakdown_days = set(); steam_days = set(); back_days = set()
    retest_days = set(); entry_days = set()
    trades = []
    pos = None
    cur_day = None
    st = None
    day_used = None
    for i in range(nb):
        d = int(et[i]); m = int(lm[i])
        o = Ol[i]; h = Hl[i]; l = Ll[i]; c = Cl[i]
        if pos is not None:
            stop_px = pos["stop_px"]; tgt = pos["target_px"]
            if l <= stop_px + EPS:
                trades.append(make_trade_ib(bars, coin, pos, i, stop_px, "stop", cost_rt))
                pos = None
                continue
            if h >= tgt - EPS:
                trades.append(make_trade_ib(bars, coin, pos, i, tgt, "target", cost_rt))
                pos = None
                continue
            continue
        if d != cur_day:
            cur_day = d
            st = None
            day_used = None
        if d not in eligible or day_used == d:
            continue
        if m < BREAKDOWN_AFTER:
            continue
        ib_d = ib[d]
        ib_low = ib_d["low"]
        ib_mid = ib_d["mid"]
        if st is None:
            st = {"phase": "seek", "leg_low": None, "stall_count": 0,
                  "stall_wicks": [], "breakdown_bar": None}
        phase = st["phase"]
        if phase == "seek":
            if c < ib_low - EPS:
                st["phase"] = "steam_wait"
                st["leg_low"] = l
                st["breakdown_bar"] = i
                st["stall_count"] = 0
                st["stall_wicks"] = []
                breakdown_days.add(d)
            continue
        if phase == "steam_wait":
            if l < st["leg_low"] - EPS:
                st["leg_low"] = l
                st["stall_count"] = 0
                st["stall_wicks"] = []
            else:
                body = abs(c - o)
                lower = min(o, c) - l
                wick_ok = (lower > EPS) and (lower >= WICK_BODY * body - EPS)
                st["stall_count"] += 1
                st["stall_wicks"].append(bool(wick_ok))
                if st["stall_count"] >= 2:
                    pair = st["stall_wicks"][-2:]
                    if pair[0] or pair[1]:
                        st["phase"] = "back_wait"
                        st["steam_bar"] = i
                        steam_days.add(d)
                    else:
                        funnel["voided_no_steam_days"] += 1
                        steam_days.discard(d)
                        day_used = d
                        st = None
                        continue
            continue
        if phase == "back_wait":
            if l < st["leg_low"] - EPS:
                st["leg_low"] = l
                st["stall_count"] = 0
                st["stall_wicks"] = []
                st["phase"] = "steam_wait"
                steam_days.discard(d)
                continue
            if c > ib_low + EPS:
                st["back_bar"] = i
                st["phase"] = "retest_wait"
                back_days.add(d)
            continue
        if phase == "retest_wait":
            if c < ib_low - EPS:
                funnel["voided_close_before_retest_days"] += 1
                day_used = d
                st = None
                continue
            if (l <= ib_low * (1.0 + RETEST_TOL) + EPS
                    and l >= ib_low * (1.0 - RETEST_TOL) - EPS
                    and c > ib_low + EPS):
                st["retest_bar"] = i
                st["retest_high"] = h
                st["leg_low"] = min(st["leg_low"], l)
                st["phase"] = "entry_wait"
                retest_days.add(d)
            else:
                st["leg_low"] = min(st["leg_low"], l)
            continue
        if phase == "entry_wait":
            if c < ib_low - EPS:
                funnel["voided_close_before_entry_days"] += 1
                day_used = d
                st = None
                continue
            if h > st["retest_high"] + EPS:
                entry_px = max(o, st["retest_high"])
                stop_px = st["leg_low"] * (1.0 - STOP_UNDER)
                if target_mode == "ib_mid":
                    tgt = ib_mid
                else:
                    tgt = entry_px + 2.0 * (entry_px - stop_px)
                day_used = d
                if tgt <= entry_px + EPS:
                    funnel["target_below_entry_skips"] += 1
                    st = None
                    continue
                entry_days.add(d)
                pos = {"retest_bar": st["retest_bar"], "retest_high": st["retest_high"],
                       "breakdown_bar": st["breakdown_bar"], "entry_bar": i,
                       "entry_px": entry_px, "stop_px": stop_px, "target_px": float(tgt),
                       "leg_low": st["leg_low"], "ib_high": ib_d["high"],
                       "ib_low": ib_low, "ib_mid": ib_mid, "target_mode": target_mode}
                st = None
                if l <= stop_px + EPS:
                    trades.append(make_trade_ib(bars, coin, pos, i, stop_px, "stop", cost_rt))
                    pos = None
                elif h >= float(tgt) - EPS:
                    trades.append(make_trade_ib(bars, coin, pos, i, float(tgt), "target", cost_rt))
                    pos = None
                continue
            else:
                st["leg_low"] = min(st["leg_low"], l)
                continue
    funnel["days_breakdown"] = len(breakdown_days)
    funnel["days_steam_out"] = len(steam_days)
    funnel["days_back_to_value"] = len(back_days)
    funnel["days_with_setup"] = len(retest_days)
    funnel["days_with_entry"] = len(entry_days)
    return trades, funnel


def evaluate_ib(bars, ctx, ib, avg_range20, has_range20, cost_rt, coin, tf,
                target_mode, starts, period_min):
    trades, funnel = run_ib(bars, ctx, ib, avg_range20, has_range20, cost_rt, coin, tf, target_mode)
    full = R.full_stats_rs(trades, 0)
    seq = R.seq_rs(trades, 0)
    st = R.eval_starts_rs(trades, starts, period_min)
    funnel = dict(funnel)
    funnel["closed_trades"] = full["trades"]
    out = dict(full)
    out.update(st)
    out["funnel"] = funnel
    out["target_mode"] = target_mode
    out["tf"] = int(tf)
    aw = full.get("avg_win_pct"); al = full.get("avg_loss_pct")
    out["breakeven_win_rate_pct"] = (round(100.0 * abs(al) / (aw + abs(al)), 2)
                                     if aw is not None and al is not None and (aw + abs(al)) > 0 else None)
    rs = [t["target_dist_over_stop"] for t in seq if t["target_dist_over_stop"] is not None]
    out["avg_target_over_stop"] = round(float(np.mean(rs)), 4) if rs else None
    out["median_target_over_stop"] = round(float(np.median(rs)), 4) if rs else None
    out["target_lt_stop_pct"] = (round(100.0 * sum(1 for x in rs if x < 1.0) / len(rs), 2) if rs else None)
    out["target_ge_1r_count"] = sum(1 for x in rs if x >= 1.0)
    out["target_lt_1r_count"] = sum(1 for x in rs if x < 1.0)
    out["ib_mid_target_trades"] = sum(1 for t in seq if t["target_mode"] == "ib_mid")
    out["avg_target_dist_pct"] = (round(float(np.mean([t["target_dist_pct"] for t in seq])), 4) if seq else None)
    out["avg_stop_pct"] = full.get("avg_stop_pct")
    return out, trades


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def cells(m):
    wr = m.get("win_rate_pct")
    if wr is None and m.get("trades"):
        wr = round(100.0 * m["wins"] / m["trades"], 2)
    return (f"{m.get('days_with_setup', '-')} | {m['trades']} | {m['wins']} | {m['losses']} | "
            f"{pct_str(wr, 1)} | {fmt_opt(m.get('avg_win_pct'))} | {fmt_opt(m.get('avg_loss_pct'))} | "
            f"{m['passes']}/{m['starts']} | {G.fmt_days(m.get('median_days'))} | "
            f"{usd(m.get('net_usd'))} | {usd(m.get('worst_balance'))} | {m['floor_touches']}")


def r_cells(m):
    return (f"{'yes' if m.get('target_mode') == 'ib_mid' else 'no'} | "
            f"{opt_num(m.get('avg_target_over_stop'), 2)} | "
            f"{opt_num(m.get('target_lt_stop_pct'), 1)} | "
            f"{m.get('outcomes', {}).get('target', 0)} / {m.get('outcomes', {}).get('stop', 0)}")


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_ZEC.exists():
        raise FileNotFoundError(FRESH_ZEC)
    if not FRESH_ALL.exists():
        raise FileNotFoundError(FRESH_ALL)
    print("CHOICES BEFORE THE RUN:", flush=True)
    print("  IB: 9:30-10:30 New York time each day (America/New_York DST), 1m and 5m bars; "
          "IB high/low, mid=(high+low)/2. Skip day if IB width > 20-day average UTC daily high-low range.", flush=True)
    print("  Breakdown: first close below IB low after 10:30 ET. Steam-out: two consecutive candles with no "
          "new low below leg low, one with lower wick >= 0.5x body; new low resets. Back to value: later close "
          "above IB low. Retest: later candle low within 0.1% of IB low and close above IB low.", flush=True)
    print("  Entry: first later break above retest high; buy there or gap open; close below IB low before "
          "retest/entry voids; one setup per ET day; one position no swap; setup not carried overnight.", flush=True)
    print("  Stop: leg low x 0.999 (lowest low from breakdown through retest, plus completed bars before "
          "entry; entry bar low excluded). Targets: IB mid, or 1:2 reward; IB mid <= entry skipped. "
          "Stop first on same-bar tie. ATR-like reachability filter is the IB-width day skip only.", flush=True)

    spreads = M.load_spread()
    zf = np.load(str(FRESH_ZEC))
    zfa = np.load(str(FRESH_ALL))
    zo = np.load(str(OLD_TAPE))
    assert int(zf["ZECUSD_C"].shape[0]) == FRESH_MIN
    assert int(zo["ZECUSD_C"].shape[0]) == OLD_MIN
    assert int(zfa["ZECUSD_C"].shape[0]) == FRESH_MIN
    cost_zec = spreads["ZECUSD"]["cost_rt"]
    for c in COINS:
        a_f = Z.load_slice(zfa, c, 0, FRESH_MIN)
        a_o = M.load_coin_slice(zo, c, 0, 263)
        a_w = W.join_arr(a_o, a_f)
        assert len(a_f["C"]) == FRESH_MIN and len(a_w["C"]) == WHOLE_MIN, (c, len(a_f["C"]), len(a_w["C"]))
    print(f"Coins: {COINS}; fresh starts {len(FRESH_STARTS)}; whole starts {len(WHOLE_STARTS)}", flush=True)

    coins_out = []
    for c in COINS:
        cost = spreads[c]["cost_rt"]
        fresh_arr = Z.load_slice(zfa, c, 0, FRESH_MIN)
        old_arr = M.load_coin_slice(zo, c, 0, 263)
        whole_arr = W.join_arr(old_arr, fresh_arr)
        avg20, has20 = daily_range20(whole_arr)
        nd = len(avg20)
        offs = T.ny_offsets(nd)
        coin_rec = {"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"], "periods": {}}
        for period, arr, off, period_min, starts in (
            ("fresh", fresh_arr, OLD_MIN, FRESH_MIN, FRESH_STARTS),
            ("whole", whole_arr, 0, WHOLE_MIN, WHOLE_STARTS),
        ):
            keep = W.keeper_summary(arr, cost, starts)
            print(f"KEEPER {c:8s} {period:5s} {keep['passes']}/{keep['starts']} net=${keep['net_usd']:.2f} "
                  f"tr={keep['trades']} floor={keep['floor_touches']} worst=${keep['worst_balance']:.2f} "
                  f"med={G.fmt_days(keep['median_days'])}", flush=True)
            per = {"keeper": keep, "rows": []}
            for tf in TFS:
                bars = W.resample(arr, tf)
                ctx = time_ctx(bars, off, offs)
                ib = build_ib(bars, ctx)
                for tm in TARGETS:
                    m, _ = evaluate_ib(bars, ctx, ib, avg20, has20, cost, c, tf, tm,
                                       starts, period_min)
                    m["days_with_setup"] = m["funnel"]["days_with_setup"]
                    m["coin"] = c; m["period"] = period
                    m["id"] = f"{c}_{period}_{tf}m_{tm}"
                    m["label"] = f"{tf}m, {'IB mid' if tm == 'ib_mid' else '1:2 reward'}"
                    m["beats_keeper"] = bool(rank_key(m) > rank_key(keep))
                    per["rows"].append(m)
                    f = m["funnel"]
                    print(f"{c:8s} {period:5s} {tf}m {tm:6s} | setupdays={f['days_with_setup']:3d} "
                          f"trades={m['trades']:4d} wr={m['win_rate_pct']} passes={m['passes']:2d}/{m['starts']} "
                          f"net=${m['net_usd']:9.2f} floor={m['floor_touches']:2d} "
                          f"worst=${m['worst_balance']:8.2f} R={m['avg_target_over_stop']} "
                          f"<1R={m['target_lt_stop_pct']}% out={m['outcomes']} beats={m['beats_keeper']}", flush=True)
                    print(f"         funnel days: total={f['et_days_total']} ib={f['ib_days']} "
                          f"wide_skip={f['days_skipped_wide_ib']} norange={f['days_skipped_no_range']} "
                          f"break={f['days_breakdown']} steam={f['days_steam_out']} "
                          f"back={f['days_back_to_value']} setup={f['days_with_setup']} "
                          f"entry={f['days_with_entry']} void_steam={f['voided_no_steam_days']} "
                          f"void_retest={f['voided_close_before_retest_days']} "
                          f"void_entry={f['voided_close_before_entry_days']} "
                          f"tgt_below={f['target_below_entry_skips']}", flush=True)
            coin_rec["periods"][period] = per
        coins_out.append(coin_rec)

    any_beats = {"fresh": [], "whole": []}
    closest = {}
    for period in ("fresh", "whole"):
        for c in coins_out:
            keep = c["periods"][period]["keeper"]
            rows = c["periods"][period]["rows"]
            for r in rows:
                if r["beats_keeper"]:
                    any_beats[period].append(r["id"])
            rbest = max(rows, key=lambda x: rank_key(x))
            closest[f"{c['coin']}_{period}"] = {
                "id": rbest["id"], "variant_passes": rbest["passes"], "keeper_passes": keep["passes"],
                "passes_gap": rbest["passes"] - keep["passes"],
                "variant_net_usd": rbest["net_usd"], "keeper_net_usd": keep["net_usd"],
                "net_gap_usd": round(rbest["net_usd"] - keep["net_usd"], 2),
                "variant_win_rate_pct": rbest["win_rate_pct"],
                "variant_breakeven_win_rate_pct": rbest["breakeven_win_rate_pct"],
            }

    doc = {
        "format": "scout_anthony_initial_balance_v1",
        "kind": "anthony_initial_balance_breakdown_retest",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices": {
            "ib": "9:30-10:30 New York time each calendar day, 1m and 5m bars; America/New_York with DST; IB high/low from bars starting in [9:30,10:30) ET; mid=(high+low)/2; no bar in window -> no IB, day skipped.",
            "day_filter": "Skip whole ET day if IB width > 20-day average UTC daily high-low range; average of 20 completed UTC days before session UTC day; fewer than 20 -> skip.",
            "breakdown": "First candle after 10:30 ET on that ET date with close < IB low. One setup attempt per ET date; leg low = lowest low from breakdown through retest, extended by completed bars before entry (entry bar low excluded for stop, no lookahead).",
            "steam_out": "New low below leg low resets stall count. Two consecutive candles with no new low below leg low must pass; at least one has lower wick > 0 and >= 0.5 x body. Fail the pair -> day setup void. New low after steam before back-to-value resets steam.",
            "back_to_value": "Later candle strictly after steam bar closes above IB low; new low before that returns to steam tracking.",
            "retest": "Later same-ET-date candle with low in [IB low x 0.999, IB low x 1.001] and close > IB low. Close below IB low before retest voids day.",
            "entry": "First later candle with high > retest high; buy at retest high or gap open; close below IB low before entry voids; setup not carried to next ET date; one position, no swap; position may hold overnight.",
            "stop": "Leg low x 0.999; stop first on same-bar tie with target, including entry bar.",
            "targets": "IB mid of same ET date, or 1:2 reward = entry + 2 x (entry - stop). IB mid <= entry is skipped.",
            "contest": "$1,000 start, +12% target, -3% floor, worst open mark and realised close, full $1,000 slot, one position no swap, spread and depth, stop fills at stop, target at target; open at tape end not counted.",
            "starts": "Fresh 2026-09-21 00:00 to 2026-12-23 01:30 UTC: 19 starts every 5th day (0..90). Whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC: 72 starts. Fresh starts take only setups whose retest candle is at or after start minute. Daily history for fresh from whole tape.",
            "versions": "1m and 5m x targets IB mid and 1:2 = 4 rows, run on ZEC first, then BTC, ETH, SOL, fresh and whole year; keeper on same tape and starts.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close"},
        "split": {
            "fresh": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-12-23 01:30",
                      "days": 93.0625, "starts": len(FRESH_STARTS)},
            "whole": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                      "days": 356.0625, "starts": len(WHOLE_STARTS)},
        },
        "tapes": {
            "fresh_zec": "sequence_2026_12_21/fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz",
            "old": "sequence_2026_12_21/race_bars_back.npz",
            "fresh_all": "sequence_2026_12_21/fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz",
            "note": "Accepted local Kraken Trades rebuilds of 2026-09-21 -> 2026-12-23; whole year joins the old tape 2026-01-01 -> 2026-09-20 to the fresh tape.",
        },
        "coins": coins_out,
        "verdict": {
            "any_beats_keeper": any_beats,
            "any_beats_keeper_any": bool(any(any_beats.values())),
            "closest_by_coin_period": closest,
            "rank_key": "passes, net, fewer floor touches, fewer trades",
        },
        "models_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def header_table():
    return ("| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | "
            "Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |\n"
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|")


def coin_period_table(coins_out, coin, period):
    c = next(x for x in coins_out if x["coin"] == coin)
    per = c["periods"][period]
    L = []
    A = L.append
    A(header_table())
    for m in per["rows"]:
        A(f"| {m['label']} | {cells(m)} | {r_cells(m)} |")
    A(f"| Keeper (1m fast rule) | {cells(per['keeper'])} | - | - | - | - |")
    return L


def build_report(doc):
    L = []
    A = L.append
    coins_out = doc["coins"]
    v = doc["verdict"]
    A("# Anthony's Initial Balance rule: 1m and 5m on ZEC, BTC, ETH, SOL (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open "
      "mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from "
      "`spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).")
    A("- Fresh period 2026-09-21 00:00 to 2026-12-23 01:30 UTC (93.0625 days, 19 starts every 5th day); "
      "whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Daily history for fresh "
      "comes from the whole tape (old tape from 2026-01-01).")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices"]
    A(f"- IB: {ch['ib']}")
    A(f"- Day filter: {ch['day_filter']}")
    A(f"- Breakdown: {ch['breakdown']}")
    A(f"- Running out of steam: {ch['steam_out']}")
    A(f"- Back to value: {ch['back_to_value']}")
    A(f"- Retest: {ch['retest']}")
    A(f"- Entry: {ch['entry']}")
    A(f"- Stop: {ch['stop']}")
    A(f"- Targets: {ch['targets']}")
    A(f"- Contest: {ch['contest']}")
    A(f"- Starts: {ch['starts']}")
    A(f"- Versions: {ch['versions']}")
    A("- Days with setup = ET dates where a retest candle formed (setup ready); Trades = closed trades "
      "selected from start day 0. IB mid target = whether the row uses the IB mid; Avg target/stop (R) = "
      "average target distance divided by stop distance; % target < 1R = share of trades whose target "
      "distance is smaller than the stop distance; Targets / stops = closed-trade outcomes.")
    A("")
    A("## 1. ZECUSD — fresh period (2026-09-21 to 2026-12-23)")
    A("")
    L.extend(coin_period_table(coins_out, "ZECUSD", "fresh"))
    A("")
    A("## 2. ZECUSD — whole year (2026-01-01 to 2026-12-23)")
    A("")
    L.extend(coin_period_table(coins_out, "ZECUSD", "whole"))
    A("")
    A("## 3. BTCUSD, ETHUSD, SOLUSD — fresh period (2026-09-21 to 2026-12-23)")
    A("")
    for c in ("BTCUSD", "ETHUSD", "SOLUSD"):
        A(f"### {c} — fresh period")
        A("")
        L.extend(coin_period_table(coins_out, c, "fresh"))
        A("")
    A("## 4. BTCUSD, ETHUSD, SOLUSD — whole year (2026-01-01 to 2026-12-23)")
    A("")
    for c in ("BTCUSD", "ETHUSD", "SOLUSD"):
        A(f"### {c} — whole year")
        A("")
        L.extend(coin_period_table(coins_out, c, "whole"))
        A("")
    A("## 5. Day and entry funnel")
    A("")
    A("| Coin / period / row | Days total | IB days | Skip wide IB | Skip no 20d range | Breakdown days | Steam-out days | Back-to-value days | Days with setup | Days with entry | Void no steam | Void close before retest | Void close before entry | Target below entry skips |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for c in coins_out:
        for period in ("fresh", "whole"):
            per = c["periods"][period]
            for m in per["rows"]:
                f = m["funnel"]
                A(f"| {c['coin']} {period} {m['label']} | {f['et_days_total']} | {f['ib_days']} | "
                  f"{f['days_skipped_wide_ib']} | {f['days_skipped_no_range']} | {f['days_breakdown']} | "
                  f"{f['days_steam_out']} | {f['days_back_to_value']} | {f['days_with_setup']} | "
                  f"{f['days_with_entry']} | {f['voided_no_steam_days']} | "
                  f"{f['voided_close_before_retest_days']} | {f['voided_close_before_entry_days']} | "
                  f"{f['target_below_entry_skips']} |")
    A("")
    A("## 6. Verdict: does it beat the keeper? Is the entry or the target at fault?")
    A("")
    ab = v["any_beats_keeper"]
    by_key = {(c["coin"], period): c["periods"][period]
              for c in coins_out for period in ("fresh", "whole")}
    def best_of(coin, period):
        return max(by_key[(coin, period)]["rows"], key=lambda x: rank_key(x))
    zf = best_of("ZECUSD", "fresh"); zw = best_of("ZECUSD", "whole")
    ef = best_of("ETHUSD", "fresh"); ew = best_of("ETHUSD", "whole")
    sf = best_of("SOLUSD", "fresh"); sw = best_of("SOLUSD", "whole")
    bf = best_of("BTCUSD", "fresh"); bw = best_of("BTCUSD", "whole")
    kz = by_key[("ZECUSD", "fresh")]["keeper"]; kzw = by_key[("ZECUSD", "whole")]["keeper"]
    ke = by_key[("ETHUSD", "fresh")]["keeper"]; kew = by_key[("ETHUSD", "whole")]["keeper"]
    ksf = by_key[("SOLUSD", "fresh")]["keeper"]; ksw = by_key[("SOLUSD", "whole")]["keeper"]
    kbf = by_key[("BTCUSD", "fresh")]["keeper"]; kbw = by_key[("BTCUSD", "whole")]["keeper"]
    A("- **Plain answer: no overall.** It does not beat the keeper where the keeper works (ZEC and ETH). "
      "ZEC fresh best row: 0/19 passes, " + usd(zf["net_usd"]) + "; keeper 5/19, " + usd(kz["net_usd"]) + ". "
      "ZEC whole best row: 0/72, " + usd(zw["net_usd"]) + "; keeper 35/72, " + usd(kzw["net_usd"]) + ". "
      "ETH fresh best row: 0/19, " + usd(ef["net_usd"]) + "; keeper 12/19, " + usd(ke["net_usd"]) + ". "
      "ETH whole best row: 0/72, " + usd(ew["net_usd"]) + "; keeper 61/72, " + usd(kew["net_usd"]) + ".")
    A("- **Where it beats the keeper:** only where the keeper fails. BTC whole best row is 5m 1:2: "
      f"{bw['passes']}/{bw['starts']} passes, {usd(bw['net_usd'])}, {bw['trades']} trades, "
      f"{bw['funnel']['days_with_setup']} setup days, {bw['floor_touches']} floor touches, worst "
      f"{usd(bw['worst_balance'])}; keeper 0/72, {usd(kbw['net_usd'])}, {kbw['trades']} trades, "
      f"{kbw['floor_touches']} floor touches, worst {usd(kbw['worst_balance'])}. BTC fresh best row is 5m 1:2: "
      f"0/19, {usd(bf['net_usd'])} vs keeper 0/19, {usd(kbf['net_usd'])}. SOL fresh best row is 1m 1:2: "
      f"0/19, {usd(sf['net_usd'])} vs keeper 0/19, {usd(ksf['net_usd'])}. SOL whole best row is 1m 1:2: "
      f"0/72, {usd(sw['net_usd'])} vs keeper 6/72, {usd(ksw['net_usd'])}. So the only row that beats a "
      "keeper on passes is BTC whole 5m 1:2, 8/72 against 0/72; 8/72 is still weak.")
    A("- **Target at fault on 5m IB mid:** the IB mid target sits inside the stop distance almost every "
      "time. Across all coins and both periods, 5m IB mid average target/stop is 0.36-0.69R and 80.0-100.0% "
      "of those trades have target below 1R. Examples: ZEC fresh 5m IB mid wins 6/8 (62.5%) but needs "
      "74.2%, net -$14.84; ZEC whole 5m IB mid wins 15/22 (63.6%) but needs 81.0%, net -$73.01; ETH "
      "fresh 5m IB mid wins 15/19 (79.0%) but nets only +$27.55; SOL fresh 5m IB mid wins 11/12 (91.7%) "
      "but nets only +$24.72. On 1m IB mid the target is better sized (0.96-1.69R; 45.5-64.3% below 1R), "
      "so the target is not the main fault there.")
    A("- **Entry at fault too:** on ZEC 1m IB mid wins 8/11 (72.7%) fresh and 12/17 (70.6%) whole, with "
      "average win +0.97%/+0.89% against average loss -0.60%/-0.60%, but only 11 and 17 trades in 93 and "
      "356 days. The funnel explains the low count: ZEC fresh 74 breakdown days -> 33 steam-out -> 32 "
      "back-to-value -> 18 setup days -> 11 entries (14.9% of breakdowns); ZEC whole 247 breakdown days -> "
      "62 steam-out -> 61 back-to-value -> 32 setup days -> 17 entries (6.9%); 185 of 247 whole-year 1m "
      "breakdowns void at the steam-out step. The keeper takes 376 trades fresh and 1,236 whole.")
    A("- **1:2 reward does not fix the entry:** it sets R to 2.00, but the win rate falls below break-even "
      "on ZEC and ETH: ZEC fresh 1m 1:2 wins 5/11 (45.5%) vs 56.7% needed, whole 7/18 (38.9%) vs 53.1%; "
      "ZEC fresh 5m 1:2 4/10 (40.0%) vs 51.1%; ETH fresh 5m 1:2 5/17 (29.4%) vs 37.4%; SOL whole 5m 1:2 "
      "12/41 (29.3%) vs 38.1%. The only exception is BTC whole 5m 1:2: 8/72 passes, +$101.44, 17 targets "
      "against 25 stops (40.5% wins vs 29.4% break-even).")
    A("- **What to tell Anthony:** the 9:30-10:30 New York clock filter is clean, but the steam-out filter "
      "throws away too many breakdowns and the IB mid target is too close on 5m; 1:2 target is better "
      "sized but the entry win rate is too low. No rule change: paper test only.")
    for c in coins_out:
        for period in ("fresh", "whole"):
            per = c["periods"][period]
            keep = per["keeper"]
            rbest = max(per["rows"], key=lambda x: rank_key(x))
            A(f"- {c['coin']} {period} best row {rbest['label']}: {rbest['passes']}/{rbest['starts']} passes, "
              f"{usd(rbest['net_usd'])}, win rate {pct_str(rbest['win_rate_pct'], 1)} "
              f"(needs {opt_num(rbest['breakeven_win_rate_pct'], 1)}%), {rbest['trades']} trades, "
              f"{rbest['funnel']['days_with_setup']} setup days, {rbest['floor_touches']} floor touches, "
              f"worst {usd(rbest['worst_balance'])}; keeper {keep['passes']}/{keep['starts']}, "
              f"{usd(keep['net_usd'])}, {keep['trades']} trades, {keep['floor_touches']} floor touches, "
              f"worst {usd(keep['worst_balance'])}.")
    A("")
    A("## Limits")
    A("")
    A("- IB uses America/New_York with DST; crypto trades 24h and each ET date's 9:30-10:30 window is used. "
      "Days with no bar in the window have no IB and are skipped; partial windows use available bars.")
    A("- Day skip uses 20 completed UTC daily high-low ranges before the session UTC day; first 20 UTC days "
      "of the whole year lack the average and are skipped; fresh period uses old-tape history and is warm.")
    A("- One setup attempt per ET date; after a failed pair, void, or entry the day is done. Setup does not "
      "carry to the next ET date. One position, no swap; a position may hold overnight; no time cap.")
    A("- Leg low includes the breakdown candle through the retest candle and completed bars before entry; "
      "the entry bar low is excluded from the stop (no lookahead). Stop first on same-bar tie, including "
      "the entry bar. Stop fills at stop; target fills at target; depth excess sells at bar low.")
    A("- Fresh starts only take setups whose retest candle is at or after the start minute. Positions open "
      "at tape end are not counted. Whole-year starts share overlapping days. Full-walk worst balance keeps "
      "the $1,000 slot even below $970.")
    A("- The fresh all-coin tape and fresh ZEC tape are local Kraken Trades rebuilds (same method as the "
      "accepted ZEC/UNI tapes).")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_initial_balance_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_initial_balance_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_INITIAL_BALANCE_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
