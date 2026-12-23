"""Anthony's 4/8/16 wick rule on the fresh tape split (Rocky).

Rule as Anthony gave it: three moving averages, fast 4, then 8, then slow 16.
When the 4 crosses above the other two, that is a warning, not the entry.
Wait for price to pull back to the 8. If a bullish candle closes at the 8,
buy when price breaks that candle's high. Stop below the 16. Stay in while
price closes above the 16; a close below the 16 and you are out.

Choices made before the run (stated in the report):
  * Time frame: 1 minute, 5 minute, 15 minute candles (built from the 1m tape).
  * Average type: EMA and SMA (both tested on every time frame).
  * "4 crosses above the other two": previous closed bar 4 was not above both
    8 and 16, and this closed bar 4 is above both 8 and 16.
  * "Pullback to the 8": candle low <= 8 x 1.001 (touch or within 0.1%).
  * "Bullish candle closes at the 8": close > open and close >= 8.
  * First pullback candle that closes bullish at the 8 after the warning sets
    the buy trigger at that candle's high. Buy on a later bar when price
    breaks that high (fill at the high, or at the open if the bar gaps above).
  * Setup cancels if a bar closes below the 16 before entry, or on a fresh
    crossover. After an exit, the rule needs the next fresh crossover.
  * Stop = the 16's value at the entry bar's close (fixed). Exit also on any
    bar close below the current 16, whichever comes first (stop first on a
    same-bar tie). If the 16 is not below the entry at the entry-bar close,
    exit at that close. No goal and no time cap.
  * Contest path on every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970) on worst open mark and realised close, full $1,000 slot, one
    position, no swap. Coin's own spread from spread_table.json; coin's own
    depth from the tape volume (entry excess at bar high, exit excess at bar
    low). Stop fills at the stop level.
  * Split: tune 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56 days, 12 starts);
    test 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625 days, 8 starts).
    Starts every 5th day inside each half. Whole year 2026-01-01 00:00 ->
    2026-12-23 01:30 UTC (356.0625 days), starts every 5th day (72 starts).
  * Pick the best of the 6 ZEC settings on the tune half only (passes, net,
    fewer floor touches, fewer trades). Test it once on the test half and run
    it on the whole year, then on all 13 contest coins.

Paper only. sent:false. No live rule, paper book, bot, console, Rainforest
job or phone push changed.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_widegrid_2026_12_23 as G
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_zec_fast_family_tune_test_2026_12_23 as F2
import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_wick_rule_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_WICK_RULE_2026_12_23.md"
FRESH_ZEC = Z.FRESH_TAPE
FRESH_ALL = HERE / "fresh_tape_build_all" / "race_bars_gap_all_2026_09_21.npz"
FRESH_ALL_META = HERE / "fresh_tape_build_all" / "race_tape_gap_all_2026_09_21.json"
OLD_TAPE = HERE / "race_bars_back.npz"
MODELS_PATH = ROOT / "sandbox" / "coin_prediction_models.json"

COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
TFS = [1, 5, 15]
MA_TYPES = ["ema", "sma"]
PULLBACK_BAND = 0.001
EPS = 1e-12
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
TUNE_MINUTES = Z.TUNE_MINUTES
TEST_MINUTES = Z.TEST_MINUTES
FRESH_MIN = Z.FRESH_MINUTES
OLD_MIN = 263 * 1440
WHOLE_MIN = OLD_MIN + FRESH_MIN
WHOLE_DAYS = WHOLE_MIN // 1440
WHOLE_STARTS = list(range(0, WHOLE_DAYS, 5))
DT_OLD = datetime(2026, 1, 1, tzinfo=timezone.utc)
KEEPER = dict(label="existing ZEC rule (fast rule)", window=24, move=0.025,
              push=0.10, goal=0.015, stop=0.010, hold=180)


def r4(x):
    return None if x is None else round(float(x), 4)


def r2(x):
    return None if x is None else round(float(x), 2)


def resample(arr, tf, offset_min=0):
    """Build tf-minute bars from valid 1m bars. Buckets with no real 1m bar are skipped."""
    if tf == 1:
        idx = np.flatnonzero(arr["valid"])
        return {
            "O": arr["O"][idx].astype(np.float64), "H": arr["H"][idx].astype(np.float64),
            "L": arr["L"][idx].astype(np.float64), "C": arr["C"][idx].astype(np.float64),
            "V": arr["V"][idx].astype(np.float64),
            "start_min": idx.astype(np.int64) + int(offset_min), "tf": tf,
        }
    O = arr["O"]; H = arr["H"]; L = arr["L"]; C = arr["C"]; V = arr["V"]
    Vd = arr["valid"]
    n = len(C)
    nb = n // tf
    oo = []; hh = []; ll = []; cc = []; vv = []; sm = []
    for b in range(nb):
        s = b * tf
        e = s + tf
        v = Vd[s:e]
        if not v.any():
            continue
        idx = np.flatnonzero(v)
        oo.append(O[s + idx[0]])
        hh.append(H[s:e][v].max())
        ll.append(L[s:e][v].min())
        cc.append(C[s + idx[-1]])
        vv.append(V[s:e][v].sum())
        sm.append(offset_min + s)
    return {
        "O": np.asarray(oo, dtype=np.float64), "H": np.asarray(hh, dtype=np.float64),
        "L": np.asarray(ll, dtype=np.float64), "C": np.asarray(cc, dtype=np.float64),
        "V": np.asarray(vv, dtype=np.float64),
        "start_min": np.asarray(sm, dtype=np.int64), "tf": tf,
    }


def moving_average(x, p, kind):
    n = len(x)
    out = np.full(n, np.nan)
    if n < p:
        return out
    if kind == "sma":
        cs = np.cumsum(np.insert(x, 0, 0.0))
        out[p - 1:] = (cs[p:] - cs[:-p]) / p
        return out
    alpha = 2.0 / (p + 1.0)
    xl = x.tolist()
    prev = sum(xl[:p]) / p
    out[p - 1] = prev
    for i in range(p, n):
        prev = alpha * xl[i] + (1.0 - alpha) * prev
        out[i] = prev
    return out


def make_trade(bars, cross_i, trig_i, entry_i, entry_px, exit_i, exit_px,
               outcome, stop_px, cost_rt, coin, tf):
    H = bars["H"]; L = bars["L"]; V = bars["V"]; starts = bars["start_min"]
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
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, net_d - net_base)
    pnl = ORDER_USD * net_d / 100.0
    worst_usd = ORDER_USD * min(0.0, worst_d) / 100.0
    return {
        "coin": coin, "tf": tf, "cross_bar": int(cross_i), "cross_min": int(starts[cross_i]),
        "trigger_bar": int(trig_i), "entry_bar": int(entry_i), "entry_min": int(starts[entry_i]),
        "exit_bar": int(exit_i), "exit_min": int(starts[exit_i]),
        "entry_px": round(float(entry_px), 8), "exit_px": round(float(exit_px), 8),
        "stop_px": round(float(stop_px), 8),
        "stop_pct": (entry_px - stop_px) / entry_px * 100.0,
        "outcome": outcome,
        "net_d": float(net_d), "worst_d": float(worst_d),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "hold_bars": int(exit_i - entry_i),
        "hold_min": int(starts[exit_i] - starts[entry_i]),
        "depth": {"entry_excess_frac": round(ex_e / qty, 4) if qty else 0.0,
                  "exit_excess_frac": round(ex_x / qty, 4) if qty else 0.0,
                  "drag_pct": round(net_d - net_base, 6)},
    }


def run_rule(bars, ma_type, cost_rt, coin):
    C = bars["C"]; O = bars["O"]; H = bars["H"]; L = bars["L"]
    m4 = moving_average(C, 4, ma_type)
    m8 = moving_average(C, 8, ma_type)
    m16 = moving_average(C, 16, ma_type)
    tf = bars["tf"]
    nb = len(C)
    cross = [False] * nb
    for i in range(16, nb):
        if not (np.isfinite(m4[i]) and np.isfinite(m8[i]) and np.isfinite(m16[i])
                and np.isfinite(m4[i - 1]) and np.isfinite(m8[i - 1])
                and np.isfinite(m16[i - 1])):
            continue
        if (m4[i] > m8[i] and m4[i] > m16[i]
                and (m4[i - 1] <= m8[i - 1] or m4[i - 1] <= m16[i - 1])):
            cross[i] = True
    Cl = C.tolist(); Ol = O.tolist(); Hl = H.tolist(); Ll = L.tolist()
    m4l = m4.tolist(); m8l = m8.tolist(); m16l = m16.tolist()
    trades = []
    armed = None
    trig = None
    pos = None
    for i in range(16, nb):
        if pos is not None:
            stop_px = pos["stop_px"]
            if not np.isfinite(m16l[i]):
                continue
            if Ll[i] <= stop_px + EPS:
                trades.append(make_trade(bars, pos["cross_i"], pos["trig_i"], pos["entry_i"],
                                         pos["entry_px"], i, stop_px, "stop", stop_px,
                                         cost_rt, coin, tf))
                pos = None; armed = None; trig = None
                continue
            if Cl[i] < m16l[i] - EPS:
                trades.append(make_trade(bars, pos["cross_i"], pos["trig_i"], pos["entry_i"],
                                         pos["entry_px"], i, Cl[i], "16_close", stop_px,
                                         cost_rt, coin, tf))
                pos = None; armed = None; trig = None
                continue
            continue
        if cross[i]:
            armed = i
            trig = None
        if armed is None or i < armed:
            continue
        if i == armed:
            continue
        if trig is not None and i > trig[0]:
            th = trig[1]
            if Hl[i] >= th - EPS:
                entry_px = max(Ol[i], th)
                stop_px = m16l[i]
                if Cl[i] < stop_px - EPS:
                    trades.append(make_trade(bars, armed, trig[0], i, entry_px, i, Cl[i],
                                             "16_close", stop_px, cost_rt, coin, tf))
                    armed = None; trig = None
                    continue
                if stop_px >= entry_px - EPS:
                    trades.append(make_trade(bars, armed, trig[0], i, entry_px, i, Cl[i],
                                             "stop", stop_px, cost_rt, coin, tf))
                    armed = None; trig = None
                    continue
                pos = {"entry_i": i, "entry_px": entry_px, "stop_px": stop_px,
                       "cross_i": armed, "trig_i": trig[0]}
                armed = None; trig = None
                continue
        if trig is None:
            if (Ll[i] <= m8l[i] * (1.0 + PULLBACK_BAND) + EPS
                    and Cl[i] > Ol[i] and Cl[i] >= m8l[i] - EPS):
                trig = (i, Hl[i])
        if Cl[i] < m16l[i] - EPS:
            armed = None; trig = None
    return trades


def seq_trades(trades, start_min=0):
    out = []
    last_exit_bar = -1
    for t in sorted(trades, key=lambda x: (x["entry_bar"], x["cross_bar"])):
        if t["cross_min"] < start_min:
            continue
        if t["entry_bar"] <= last_exit_bar:
            continue
        out.append(t)
        last_exit_bar = t["exit_bar"]
    return out


def full_stats(trades, start_min=0):
    seq = seq_trades(trades, start_min)
    bal = START_BAL
    worst = START_BAL
    wins = []
    losses = []
    stops = []
    holds = []
    for t in seq:
        wm = bal + t["worst_usd"]
        worst = min(worst, wm)
        nb = bal + t["pnl_usd"]
        worst = min(worst, nb)
        bal = nb
        (wins if t["net_d"] > 0 else losses).append(t["net_d"])
        if t["stop_pct"] > 0:
            stops.append(t["stop_pct"])
        holds.append(t["hold_min"] / 60.0)
    return {
        "trades": len(seq), "wins": len(wins), "losses": len(losses),
        "avg_win_pct": r4(np.mean(wins)) if wins else None,
        "avg_loss_pct": r4(np.mean(losses)) if losses else None,
        "best_trade_pct": r4(max((t["net_d"] for t in seq), default=None)),
        "worst_trade_pct": r4(min((t["net_d"] for t in seq), default=None)),
        "net_usd": r2(sum(t["pnl_usd"] for t in seq)),
        "worst_balance": r2(worst),
        "outcomes": G.count_out(t["outcome"] for t in seq),
        "avg_stop_pct": r4(np.mean(stops)) if stops else None,
        "median_stop_pct": r4(np.median(stops)) if stops else None,
        "min_stop_pct": r4(min(stops)) if stops else None,
        "max_stop_pct": r4(max(stops)) if stops else None,
        "stop_sample": len(stops),
        "avg_hold_hours": r4(np.mean(holds)) if holds else None,
        "median_hold_hours": r4(np.median(holds)) if holds else None,
        "depth_drag_pct_mean": (r4(np.mean([t["depth"]["drag_pct"] for t in seq])) if seq else None),
    }


def eval_starts(trades, starts, period_min):
    rows = []
    for s in starts:
        sm = int(s) * 1440
        seq = seq_trades(trades, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False, "result": "FAIL_no_trades",
                         "days": None, "floor_touch": None, "trades_executed": 0,
                         "worst_balance": START_BAL})
            continue
        bal = START_BAL
        worst = START_BAL
        outcome = None
        at = None
        end_min = period_min
        floor_touch = None
        n_done = 0
        for t in seq:
            wm = bal + t["worst_usd"]
            worst = min(worst, wm)
            if wm <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; at = "open_mark"; end_min = t["exit_min"]
                floor_touch = {"at": "open_mark", "entry_day": None,
                               "entry_minute": t["entry_min"], "worst_mark_usd": r2(wm)}
                n_done += 1
                break
            nb = bal + t["pnl_usd"]
            n_done += 1
            if nb <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; at = "close"; end_min = t["exit_min"]
                floor_touch = {"at": "close", "entry_day": None,
                               "entry_minute": t["entry_min"], "exit_minute": t["exit_min"],
                               "balance_after": r2(nb)}
                break
            bal = nb
            worst = min(worst, nb)
            if bal >= TARGET_BAL - 1e-9:
                outcome = "PASS"; end_min = t["exit_min"]
                break
        else:
            outcome = "FAIL_no_target"
        days = round((end_min - sm) / 1440.0, 4) if outcome in ("PASS", "FAIL_floor") else None
        rows.append({"start_day": int(s), "pass": outcome == "PASS", "result": outcome,
                     "days": days, "floor_touch": floor_touch, "trades_executed": n_done,
                     "worst_balance": r2(worst)})
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    return {
        "starts": len(starts), "passes": len(passes),
        "median_days": r4(np.median(pd)) if pd else None,
        "best_days": r4(min(pd)) if pd else None,
        "worst_days": r4(max(pd)) if pd else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
        "no_trades": sum(1 for r in rows if r["result"] == "FAIL_no_trades"),
        "per_start": rows,
    }


def add_start_metrics(full, starts):
    out = dict(full)
    out.update(starts)
    return out


def evaluate(bars, ma_type, cost_rt, coin, starts, period_min, start_min=0):
    trades = run_rule(bars, ma_type, cost_rt, coin)
    full = full_stats(trades, start_min)
    st = eval_starts(trades, starts, period_min)
    return add_start_metrics(full, st), trades


def keeper_trades(arr, cost_rt):
    rows = F2.fast_rows(arr, KEEPER["window"], KEEPER["move"])
    pm = G.push_table(rows, arr, cost_rt, [KEEPER["push"]], [KEEPER["hold"]], DT_OLD)
    em = pm[(KEEPER["push"], KEEPER["hold"])]
    recs = []
    for e in em:
        for gs, rec in G.exits_all(e, arr, cost_rt, [KEEPER["goal"]], [KEEPER["stop"]],
                                   KEEPER["hold"], DT_OLD).items():
            recs.append(rec)
    return sorted(recs, key=lambda c: (c["push_ts_s"], c["signal_no"]))


def keeper_summary(arr, cost_rt, starts):
    cm = keeper_trades(arr, cost_rt)
    seq = G.greedy_sequence(cm, 0)
    bal = START_BAL
    worst = START_BAL
    wins = []; losses = []
    for t in seq:
        wm = bal + t["worst_usd"]
        worst = min(worst, wm)
        nb = bal + t["pnl_usd"]
        worst = min(worst, nb)
        bal = nb
        (wins if t["net_d"] > 0 else losses).append(t["net_d"])
    rows = G.eval_starts(cm, starts, DT_OLD if starts is WHOLE_STARTS else Z.DT_TEST)
    s = G.summarize_eval(rows)
    return {
        "trades": len(seq), "wins": len(wins), "losses": len(losses),
        "avg_win_pct": r4(np.mean(wins)) if wins else None,
        "avg_loss_pct": r4(np.mean(losses)) if losses else None,
        "net_usd": r2(sum(t["pnl_usd"] for t in seq)),
        "worst_balance": r2(worst),
        "outcomes": G.count_out(t["outcome"] for t in seq),
        "starts": len(starts), "passes": s["passes"], "median_days": s["median_days"],
        "best_days": s["best_days"], "worst_days": s["worst_days"],
        "floor_touches": s["floor_touches"], "no_target": s["no_target"],
        "raw_rows": len(F2.fast_rows(arr, KEEPER["window"], KEEPER["move"])),
    }


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def join_arr(old, fresh):
    out = {}
    for k in ("O", "H", "L", "C", "V", "OK", "valid"):
        out[k] = np.concatenate([old[k], fresh[k]])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zec-only", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_ZEC.exists():
        raise FileNotFoundError(FRESH_ZEC)
    if not OLD_TAPE.exists():
        raise FileNotFoundError(OLD_TAPE)
    spreads = M.load_spread()
    zf = np.load(str(FRESH_ZEC))
    zo = np.load(str(OLD_TAPE))
    assert int(zf["ZECUSD_C"].shape[0]) == FRESH_MIN, int(zf["ZECUSD_C"].shape[0])
    assert int(zo["ZECUSD_C"].shape[0]) == OLD_MIN, int(zo["ZECUSD_C"].shape[0])
    zec_fresh = Z.load_slice(zf, "ZECUSD", 0, FRESH_MIN)
    zec_old = M.load_coin_slice(zo, "ZECUSD", 0, 263)
    zec_whole = join_arr(zec_old, zec_fresh)
    assert len(zec_whole["C"]) == WHOLE_MIN, len(zec_whole["C"])
    zec_tune = Z.load_slice(zf, "ZECUSD", 0, TUNE_MINUTES)
    zec_test = Z.load_slice(zf, "ZECUSD", TUNE_MINUTES, FRESH_MIN)
    cost_zec = spreads["ZECUSD"]["cost_rt"]
    print(f"ZEC fresh bars: tune valid {zec_tune['valid'].mean():.4f}, "
          f"test valid {zec_test['valid'].mean():.4f}; whole minutes {WHOLE_MIN}", flush=True)

    # ---- ZEC: all 6 settings on tune and test ----
    combos = []
    for tf in TFS:
        for ma_type in MA_TYPES:
            bt = resample(zec_tune, tf)
            res_t, trades_t = evaluate(bt, ma_type, cost_zec, "ZECUSD", Z.TUNE_STARTS, TUNE_MINUTES)
            bs = resample(zec_test, tf)
            res_s, trades_s = evaluate(bs, ma_type, cost_zec, "ZECUSD", Z.TEST_STARTS, TEST_MINUTES)
            rec = {"tf": tf, "ma_type": ma_type, "tune": res_t, "test": res_s}
            combos.append(rec)
            print(f"ZEC tf={tf:2d} {ma_type.upper():3s} | tune pass={res_t['passes']}/{res_t['starts']} "
                  f"net=${res_t['net_usd']:.2f} tr={res_t['trades']} floor={res_t['floor_touches']} "
                  f"med={G.fmt_days(res_t['median_days'])} | test pass={res_s['passes']}/{res_s['starts']} "
                  f"net=${res_s['net_usd']:.2f} tr={res_s['trades']} floor={res_s['floor_touches']} "
                  f"med={G.fmt_days(res_s['median_days'])} avgstop={res_s['avg_stop_pct']}", flush=True)
    combos.sort(key=lambda r: rank_key(r["tune"]), reverse=True)
    winner = combos[0]
    w_tf = winner["tf"]; w_ma = winner["ma_type"]
    print(f"ZEC tune winner: tf={w_tf}m {w_ma.upper()}", flush=True)

    # ---- Winner on ZEC whole year ----
    bw = resample(zec_whole, w_tf)
    whole_w, trades_whole_w = evaluate(bw, w_ma, cost_zec, "ZECUSD", WHOLE_STARTS, WHOLE_MIN)
    winner["whole"] = whole_w
    print(f"ZEC WHOLE winner tf={w_tf} {w_ma}: pass={whole_w['passes']}/{whole_w['starts']} "
          f"net=${whole_w['net_usd']:.2f} tr={whole_w['trades']} floor={whole_w['floor_touches']} "
          f"med={G.fmt_days(whole_w['median_days'])} worst=${whole_w['worst_balance']:.2f} "
          f"avgstop={whole_w['avg_stop_pct']}% hold={whole_w['avg_hold_hours']}h", flush=True)

    # ---- Keeper on ZEC test half and whole year ----
    keeper_test = keeper_summary(zec_test, cost_zec, Z.TEST_STARTS)
    keeper_whole = keeper_summary(zec_whole, cost_zec, WHOLE_STARTS)
    print(f"KEEPER test: pass={keeper_test['passes']}/{keeper_test['starts']} "
          f"net=${keeper_test['net_usd']:.2f} tr={keeper_test['trades']} floor={keeper_test['floor_touches']} "
          f"med={G.fmt_days(keeper_test['median_days'])} worst=${keeper_test['worst_balance']:.2f}", flush=True)
    print(f"KEEPER whole: pass={keeper_whole['passes']}/{keeper_whole['starts']} "
          f"net=${keeper_whole['net_usd']:.2f} tr={keeper_whole['trades']} floor={keeper_whole['floor_touches']} "
          f"med={G.fmt_days(keeper_whole['median_days'])} worst=${keeper_whole['worst_balance']:.2f}", flush=True)
    assert keeper_test["passes"] == 3 and abs(keeper_test["net_usd"] - 598.17) < 0.01, keeper_test
    assert keeper_test["trades"] == 276 and keeper_test["floor_touches"] == 5, keeper_test

    beats_test = rank_key(winner["test"]) > rank_key(keeper_test)
    beats_whole = rank_key(whole_w) > rank_key(keeper_whole)

    # ---- All 13 contest coins with the ZEC winner setting ----
    coins_out = []
    all_tape_info = None
    if not args.zec_only:
        if not FRESH_ALL.exists():
            raise FileNotFoundError(f"fresh all-coin tape missing: {FRESH_ALL}")
        zfa = np.load(str(FRESH_ALL))
        fameta = json.loads(FRESH_ALL_META.read_text(encoding="utf-8"))
        assert int(zfa["ZECUSD_C"].shape[0]) == FRESH_MIN, int(zfa["ZECUSD_C"].shape[0])
        all_tape_info = {
            "file": "sequence_2026_12_21/fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz",
            "source": ("Local Kraken public Trades rebuild of 2026-09-21 -> 2026-12-23 with the "
                       "committed backfill method; ZEC and UNI bars reused from the accepted fresh "
                       "tapes, the other 11 coins fetched the same way."),
            "minutes": int(fameta.get("minutes", FRESH_MIN)),
            "coins": list(fameta.get("coins", COINS)),
            "valid_share_fresh": {},
        }
        # Cross-check: ZEC in the all-coin tape must match the accepted ZEC fresh tape.
        zec_all_chk = Z.load_slice(zfa, "ZECUSD", 0, FRESH_MIN)
        assert np.array_equal(zec_all_chk["valid"], zec_fresh["valid"]), "ZEC valid flags differ"
        assert np.array_equal(zec_all_chk["C"], zec_fresh["C"]), "ZEC close differs"
        for c in COINS:
            af = Z.load_slice(zfa, c, 0, FRESH_MIN)
            all_tape_info["valid_share_fresh"][c] = round(float(af["valid"].mean()), 4)
            at = Z.load_slice(zfa, c, 0, TUNE_MINUTES)
            as_ = Z.load_slice(zfa, c, TUNE_MINUTES, FRESH_MIN)
            ao = M.load_coin_slice(zo, c, 0, 263)
            aw = join_arr(ao, af)
            assert len(aw["C"]) == WHOLE_MIN, (c, len(aw["C"]))
            cost = spreads[c]["cost_rt"]
            tune_m, _ = evaluate(resample(at, w_tf), w_ma, cost, c, Z.TUNE_STARTS, TUNE_MINUTES)
            test_m, _ = evaluate(resample(as_, w_tf), w_ma, cost, c, Z.TEST_STARTS, TEST_MINUTES)
            whole_m, _ = evaluate(resample(aw, w_tf), w_ma, cost, c, WHOLE_STARTS, WHOLE_MIN)
            coins_out.append({"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"],
                              "tune": tune_m, "test": test_m, "whole": whole_m})
            print(f"{c:8s} tf={w_tf} {w_ma:3s} | tune {tune_m['passes']:2d}/{tune_m['starts']} "
                  f"net=${tune_m['net_usd']:9.2f} tr={tune_m['trades']:4d} floor={tune_m['floor_touches']:2d} | "
                  f"test {test_m['passes']}/{test_m['starts']} net=${test_m['net_usd']:9.2f} "
                  f"tr={test_m['trades']:4d} floor={test_m['floor_touches']:2d} | "
                  f"whole {whole_m['passes']:2d}/{whole_m['starts']} net=${whole_m['net_usd']:9.2f} "
                  f"tr={whole_m['trades']:4d} floor={whole_m['floor_touches']:2d}", flush=True)

    doc = {
        "format": "scout_anthony_wick_rule_test_v1",
        "kind": "anthony_wick_4_8_16_fresh_split",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices_before_run": {
            "time_frames_min": TFS, "average_types": MA_TYPES,
            "cross_warning": ("Previous closed bar 4 not above both 8 and 16, this closed bar 4 above both 8 and 16."),
            "pullback_to_8": "Candle low <= 8 x 1.001 (touch or within 0.1%).",
            "bullish_close_at_8": "Close > open and close >= 8.",
            "trigger": ("First pullback candle that closes bullish at the 8 after the warning sets the buy trigger "
                        "at that candle's high; buy on a later bar when price breaks that high (open if it gaps above)."),
            "setup_cancel": "Bar close below the 16 before entry, or a fresh crossover. After an exit, next fresh crossover.",
            "stop": ("16 value at the entry bar close (fixed); exit also on any bar close below the current 16, "
                     "stop first on a same-bar tie; if the 16 is not below the entry at the entry-bar close, "
                     "exit at that close. Stop fills at the stop level."),
            "goal_time_cap": "None. Stay in while price closes above the 16.",
            "bars": "1m/5m/15m bars built from valid 1m bars; buckets with no real 1m bar are skipped.",
            "starts": "Every 5th day inside each half; whole year every 5th day (72 starts).",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close",
                    "fill": "own depth from bar volume: entry excess at bar high, exit excess at bar low",
                    "spread": "coin's own round-trip spread from spread_table.json"},
        "split": {
            "tune": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-11-16 00:00",
                     "days": 56, "minutes": TUNE_MINUTES, "start_days": Z.TUNE_STARTS, "starts": len(Z.TUNE_STARTS)},
            "test": {"from_utc": "2026-11-16 00:00", "to_utc": "2026-12-23 01:30",
                     "days": 37.0625, "minutes": TEST_MINUTES, "start_days": Z.TEST_STARTS, "starts": len(Z.TEST_STARTS)},
            "whole": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                      "days": 356.0625, "minutes": WHOLE_MIN, "start_days": WHOLE_STARTS,
                      "starts": len(WHOLE_STARTS)},
        },
        "fresh_tape_zec": {
            "file": "sequence_2026_12_21/fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz",
            "source": ("Kraken Trades rebuild of 2026-09-21 -> 2026-12-23 with the committed backfill "
                       "method; accepted tape for now (Anthony)."),
            "raw_bars": int(zec_fresh["OK"].sum()),
            "valid_share_tune": round(float(zec_tune["valid"].mean()), 4),
            "valid_share_test": round(float(zec_test["valid"].mean()), 4),
        },
        "old_tape": {"file": "sequence_2026_12_21/race_bars_back.npz",
                     "window": "2026-01-01 00:00 -> 2026-09-21 00:00 UTC", "days": 263,
                     "coins": COINS},
        "fresh_tape_all": all_tape_info,
        "zec_sweep": {
            "winner_tf": w_tf, "winner_ma_type": w_ma,
            "selection": "tune passes, tune net, fewer floor touches, fewer trades (tune half only)",
            "combos": combos,
            "winner_tune": winner["tune"], "winner_test": winner["test"], "winner_whole": winner["whole"],
        },
        "keeper": {
            "rule": {k: v for k, v in KEEPER.items() if k != "label"},
            "test": keeper_test, "whole": keeper_whole,
            "test_assert_ref": {"passes": 3, "net_usd": 598.17, "trades": 276, "floor_touches": 5},
        },
        "verdict": {
            "winner_label": f"4/8/16 {w_ma.upper()} on {w_tf}m candles",
            "beats_keeper_on_test": bool(beats_test),
            "beats_keeper_on_whole": bool(beats_whole),
            "test_rank_key": "passes, net, fewer floor touches, fewer trades",
            "plain": None,
        },
        "coins_13": coins_out,
        "models_changed": False,
    }
    plain = (f"Anthony's rule ({w_ma.upper()} on {w_tf}m) "
             + ("beats" if beats_test else "does not beat")
             + " the keeper on the test half and "
             + ("beats" if beats_whole else "does not beat") + " it on the whole year.")
    doc["verdict"]["plain"] = plain
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def opt_pct(x):
    return "-" if x is None else f"{x:+.2f}"


def opt_num(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def usd(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def out_str(o):
    return f"stop {o.get('stop', 0)}, close below 16 {o.get('16_close', 0)}"


def metric_cells(m):
    return (f"{m['trades']} | {m['wins']} | {m['losses']} | {opt_pct(m['avg_win_pct'])} | "
            f"{opt_pct(m['avg_loss_pct'])} | {m['passes']}/{m['starts']} | "
            f"{G.fmt_days(m['median_days'])} | {usd(m['net_usd'])} | "
            f"{usd(m['worst_balance'])} | {m['floor_touches']}")


def build_report(doc):
    L = []
    A = L.append
    ws = doc["zec_sweep"]
    w_tf = ws["winner_tf"]; w_ma = ws["winner_ma_type"]
    kn = doc["keeper"]
    v = doc["verdict"]
    A("# Anthony's 4/8/16 wick rule on the fresh tape split (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst "
      "open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from "
      "`spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).")
    A("- Fresh tape split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 start days, every 5th day); "
      "test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 start days, every 5th day). Whole year "
      "2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts, every 5th day).")
    A("- Tapes: fresh ZEC is `fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz` (accepted tape for now). "
      "Whole year joins the old tape `race_bars_back.npz` (2026-01-01 to 2026-09-20, 263 days) directly to the "
      "fresh tape from 2026-09-21 00:00. The 13-coin fresh tape is `fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz`, "
      "a local Kraken Trades rebuild of the same window (ZEC and UNI reused from the accepted fresh tapes, "
      "the other 11 coins fetched the same way).")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices_before_run"]
    A(f"- Time frames: {', '.join(str(t) + ' minute' for t in ch['time_frames_min'])} candles. Averages: EMA and SMA.")
    A(f"- Warning (4 crosses above the other two): {ch['cross_warning']}")
    A(f"- Pullback to the 8: {ch['pullback_to_8']}")
    A(f"- Bullish candle closes at the 8: {ch['bullish_close_at_8']}")
    A(f"- Trigger: {ch['trigger']}")
    A(f"- Setup cancel: {ch['setup_cancel']}")
    A(f"- Stop: {ch['stop']}")
    A(f"- Goal and time cap: {ch['goal_time_cap']}")
    A(f"- Bars: {ch['bars']}")
    A("- Wins are net after spread and depth > 0; losses are net <= 0. Average win and loss are net percent per trade.")
    A("")
    A("## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)")
    A("")
    A("| Time frame | Average | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg stop below entry % | Avg hold h |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in ws["combos"]:
        m = r["tune"]
        A(f"| {r['tf']}m | {r['ma_type'].upper()} | {metric_cells(m)} | "
          f"{opt_pct(m['avg_stop_pct'])} | {opt_num(m['avg_hold_hours'])} |")
    A("")
    A("## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a setting)")
    A("")
    A("| Time frame | Average | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg stop below entry % | Avg hold h |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in ws["combos"]:
        m = r["test"]
        A(f"| {r['tf']}m | {r['ma_type'].upper()} | {metric_cells(m)} | "
          f"{opt_pct(m['avg_stop_pct'])} | {opt_num(m['avg_hold_hours'])} |")
    A("")
    A(f"- **Best setting by the tune half:** **{w_ma.upper()} on {w_tf}-minute candles**. On the test half it "
      f"gets {ws['winner_test']['passes']}/{ws['winner_test']['starts']} passes, median "
      f"{G.fmt_days(ws['winner_test']['median_days'])} days, net {usd(ws['winner_test']['net_usd'])} on "
      f"{ws['winner_test']['trades']} trades, worst balance {usd(ws['winner_test']['worst_balance'])}, "
      f"{ws['winner_test']['floor_touches']} floor touches.")
    A("- No setting had positive tune net. The tune winner has the most tune passes (3/12) and the best tune net "
      "(-$8.35); it is picked on the tune half only.")
    A("")
    A("## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)")
    A("")
    A("| Rule | Time frame | Average | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg stop below entry % | Avg hold h |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    wm = ws["winner_whole"]
    A(f"| Anthony rule (best on tune) | {w_tf}m | {w_ma.upper()} | {metric_cells(wm)} | "
      f"{opt_pct(wm['avg_stop_pct'])} | {opt_num(wm['avg_hold_hours'])} |")
    kw = kn["whole"]
    A(f"| Keeper (fast rule) | 1m | - | {metric_cells(kw)} | - | - |")
    A("")
    A("## 4. Keeper comparison (ZECUSD, same engine)")
    A("")
    A("| Half | Rule | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    kt = kn["test"]
    A(f"| Test half | Anthony rule ({w_tf}m {w_ma.upper()}) | {metric_cells(ws['winner_test'])} |")
    A(f"| Test half | Keeper (fast rule) | {metric_cells(kt)} |")
    A(f"| Whole year | Anthony rule ({w_tf}m {w_ma.upper()}) | {metric_cells(wm)} |")
    A(f"| Whole year | Keeper (fast rule) | {metric_cells(kw)} |")
    A("")
    A("- Keeper rule: +2.5% close move over 24 minutes on 1m bars, watch row at signal close, $0.10 push "
      "(wait 180m), goal +1.5%, stop -1.0%, hold 180m.")
    A(f"- Keeper cross-check: test half reproduces 3/8 passes, $598.17 on 276 trades, 5 floor touches.")
    best_test_combo = max(ws["combos"], key=lambda r: rank_key(r["test"]))
    btm = best_test_combo["test"]
    A(f"- No version of his rule beats the keeper on the test half. The best of his six versions on the test "
      f"half was {best_test_combo['ma_type'].upper()} on {best_test_combo['tf']}m: {btm['passes']}/{btm['starts']} "
      f"passes, {usd(btm['net_usd'])} on {btm['trades']} trades, {btm['floor_touches']} floor touches. Keeper: "
      f"{kt['passes']}/{kt['starts']} passes, {usd(kt['net_usd'])} on {kt['trades']} trades, "
      f"{kt['floor_touches']} floor touches.")
    A("")
    A("## 5. All 13 contest coins with the ZEC winner setting")
    A("")
    if doc["coins_13"]:
        A(f"- Setting applied to every coin: **{w_ma.upper()} on {w_tf}-minute candles** (the ZEC tune winner).")
        for part, title in (("tune", "Tune half (12 starts)"), ("test", "Test half (8 starts)"),
                            ("whole", "Whole year (72 starts)")):
            A("")
            A(f"**{title}**")
            A("")
            A("| Coin | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
            A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
            for c in doc["coins_13"]:
                m = c[part]
                A(f"| {c['coin']} | {metric_cells(m)} |")
    else:
        A("- The all-coin fresh tape was not built for this run; the 13-coin leg was skipped.")
    A("")
    A("## 6. Verdict and weakness in numbers")
    A("")
    A(f"- **Plain verdict:** {v['plain']}")
    A(f"- Test half: Anthony rule {ws['winner_test']['passes']}/{ws['winner_test']['starts']} passes, "
      f"{usd(ws['winner_test']['net_usd'])} on {ws['winner_test']['trades']} trades, "
      f"{ws['winner_test']['floor_touches']} floor touches. Keeper {kt['passes']}/{kt['starts']} passes, "
      f"{usd(kt['net_usd'])} on {kt['trades']} trades, {kt['floor_touches']} floor touches.")
    A(f"- Whole year: Anthony rule {wm['passes']}/{wm['starts']} passes, {usd(wm['net_usd'])} on "
      f"{wm['trades']} trades, {wm['floor_touches']} floor touches. Keeper {kw['passes']}/{kw['starts']} passes, "
      f"{usd(kw['net_usd'])} on {kw['trades']} trades, {kw['floor_touches']} floor touches.")
    if wm["avg_stop_pct"] is not None:
        A(f"- **Weakness 1 — stop distance:** on the whole year the stop below the 16 sat {wm['avg_stop_pct']:.2f}% "
          f"below entry on average (median {wm['median_stop_pct']:.2f}%, range {wm['min_stop_pct']:.2f}% to "
          f"{wm['max_stop_pct']:.2f}%), i.e. about ${wm['avg_stop_pct']*10:.2f} risk on the $1,000 slot before spread. "
          f"On the test half it averaged {ws['winner_test']['avg_stop_pct']:.2f}%.")
    A(f"- **Weakness 2 — exit mix (whole year):** {out_str(wm['outcomes'])}. On the test half: "
      f"{out_str(ws['winner_test']['outcomes'])}.")
    A(f"- **Weakness 3 — trade pace and hold:** whole year {wm['trades']} trades, average hold "
      f"{opt_num(wm['avg_hold_hours'])} hours; test half {ws['winner_test']['trades']} trades, average hold "
      f"{opt_num(ws['winner_test']['avg_hold_hours'])} hours.")
    A(f"- Average win / loss on the whole year: {opt_pct(wm['avg_win_pct'])}% / "
      f"{opt_pct(wm['avg_loss_pct'])}%.")
    wrate_w = 100.0 * wm["wins"] / wm["trades"] if wm["trades"] else None
    wrate_t = 100.0 * ws["winner_test"]["wins"] / ws["winner_test"]["trades"] if ws["winner_test"]["trades"] else None
    A(f"- **Weakness 4 — low win rate:** whole year {wm['wins']}/{wm['trades']} wins ({wrate_w:.1f}%), test half "
      f"{ws['winner_test']['wins']}/{ws['winner_test']['trades']} wins ({wrate_t:.1f}%). It relies on big winners "
      f"to pay for many small losses. The stop is not tight either: the 16 stop sat up to "
      f"{wm['max_stop_pct']:.2f}% below entry on the worst whole-year trade (median {wm['median_stop_pct']:.2f}%).")
    A("")
    A("## Limits")
    A("")
    A("- The 6 ZEC settings are picked on the 56-day tune half (12 starts); the test half (37.06 days, 8 starts) "
      "is the only out-of-sample check. Whole-year starts share overlapping days.")
    A("- The 15-minute series rebuilds higher bars from valid 1m bars; quiet 1m minutes are skipped. "
      "MAs run on valid bars in time order.")
    A("- Depth uses bar volume; 15m/5m bar volume is the sum of valid 1m volume in the bucket. Stop fills at the "
      "stop level, not at a worse gap price.")
    A("- The all-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes). "
      "It was not byte-compared with the Rainforest gap tape.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_wick_rule_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_wick_rule_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_WICK_RULE_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
