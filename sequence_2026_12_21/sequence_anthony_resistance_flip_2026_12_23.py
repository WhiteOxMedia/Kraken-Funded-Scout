"""Anthony's resistance-flip rule on the fresh tape split (Rocky).

Rule as Anthony gave it: never buy into resistance. Wait for a candle to close
above the level, then wait for price to come back and retest it. If buyers
defend the flip, that is the entry. A close back below the level voids the
idea. Long only.

Choices made before the run (stated in the report):
  * Swing high: a candle high strictly higher than the two candles before and
    the two candles after. It counts as a touch two candles later (no peeking).
  * Resistance level: two or more swing highs in the last 200 candles whose
    prices are all within 0.2% of each other (new touch must stay within 0.2%
    of the cluster's current mean and the cluster's full range). Level price =
    mean of the touching swing highs. Touches older than 200 candles drop out.
  * Flip: a candle whose previous close was at or below the level and whose
    close is more than 0.1% above the level.
  * Retest: a later candle whose low touches or comes within 0.1% of the level
    from above (low <= level x 1.001) and which closes above the level.
  * Entry: buy on a later candle that breaks the retest candle's high (fill at
    that high, or at the open if the candle gaps above).
  * Stop: level x 0.997 (0.3% under the level), fixed. Exit also when a candle
    closes back below the level; stop first on a same-bar tie. A close below
    the level before entry voids the setup. Stop fills at the stop level. An
    entry bar that closes below the level exits at that close.
  * No fixed target, no time cap. After an exit, the level needs a new flip.
  * Time frames: 1 minute, 5 minute, 15 minute candles (from valid 1m bars).
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970) on worst open mark and realised close, full $1,000 slot, one
    position, no swap. Coin's own spread and own depth from bar volume (entry
    excess at bar high, exit excess at bar low).
  * Split: tune 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56 days, 12 starts);
    test 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625 days, 8 starts);
    whole year 2026-01-01 00:00 -> 2026-12-23 01:30 UTC (356.0625 days, 72
    starts). Starts every 5th day. A fresh start only takes setups whose flip
    candle is at or after the start minute. One position, no swap; when two
    levels trigger together the lower level goes first.
  * Pick the best of the 3 ZEC time frames on the tune half only (passes, net,
    fewer floor touches, fewer trades). Test it once on the test half and the
    whole year, then run it on the whole year for all 13 contest coins.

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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_resistance_flip_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_RESISTANCE_FLIP_2026_12_23.md"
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
TFS = [1, 5, 15]
EPS = 1e-12
SWING_K = 2
LEVEL_WINDOW = 200
TOUCH_TOL = 0.002
FLIP_TOL = 0.001
RETEST_TOL = 0.001
STOP_UNDER = 0.003
ORDER_USD = 1000.0
START_BAL = W.START_BAL
TARGET_BAL = W.TARGET_BAL
FLOOR_BAL = W.FLOOR_BAL


def usd(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct_str(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}%"


def fmt_opt(x):
    return "-" if x is None else f"{x:+.2f}"


def make_trade_rs(bars, coin, flip_i, retest_i, entry_i, entry_px, exit_i, exit_px,
                  outcome, stop_px, level, cost_rt):
    H = bars["H"]; L = bars["L"]; V = bars["V"]; starts = bars["start_min"]; tf = bars["tf"]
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
    mfe_pct = (hi_after / entry_px - 1.0) * 100.0
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, net_d - net_base)
    pnl = ORDER_USD * net_d / 100.0
    worst_usd = ORDER_USD * min(0.0, worst_d) / 100.0
    return {
        "coin": coin, "tf": tf,
        "cross_bar": int(flip_i), "cross_min": int(starts[flip_i]),
        "trigger_bar": int(retest_i), "trigger_min": int(starts[retest_i]),
        "entry_bar": int(entry_i), "entry_min": int(starts[entry_i]),
        "exit_bar": int(exit_i), "exit_min": int(starts[exit_i]),
        "level": round(float(level), 8),
        "entry_px": round(float(entry_px), 8), "exit_px": round(float(exit_px), 8),
        "stop_px": round(float(stop_px), 8),
        "stop_pct": (entry_px - stop_px) / entry_px * 100.0,
        "outcome": outcome,
        "net_d": float(net_d), "worst_d": float(worst_d),
        "max_favorable_pct": float(mfe_pct),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "hold_bars": int(exit_i - entry_i),
        "hold_min": int(starts[exit_i] - starts[entry_i]),
        "depth": {"entry_excess_frac": round(ex_e / qty, 4) if qty else 0.0,
                  "exit_excess_frac": round(ex_x / qty, 4) if qty else 0.0,
                  "drag_pct": round(net_d - net_base, 6)},
    }


def _refresh(c, cutoff):
    ts = c["touches"]
    if ts and ts[0][0] < cutoff:
        ts = [t for t in ts if t[0] >= cutoff]
        c["touches"] = ts
    if ts:
        ps = [t[1] for t in ts]
        c["mean"] = sum(ps) / len(ps)
        c["min"] = min(ps)
        c["max"] = max(ps)
        c["last_bar"] = ts[-1][0]
    return ts


def run_resistance(bars, cost_rt, coin):
    O = bars["O"]; H = bars["H"]; L = bars["L"]; C = bars["C"]
    nb = len(C)
    n = nb
    Ol = O.tolist(); Hl = H.tolist(); Ll = L.tolist(); Cl = C.tolist()
    swing = [False] * n
    for j in range(SWING_K, n - SWING_K):
        hj = Hl[j]
        if (hj > Hl[j - 1] and hj > Hl[j - 2]
                and hj > Hl[j + 1] and hj > Hl[j + 2]):
            swing[j] = True
    funnel = {
        "swing_highs": sum(1 for x in swing if x),
        "levels_formed": 0,
        "flips": 0,
        "flips_voided_before_retest": 0,
        "setups_voided_level_expired": 0,
        "retests": 0,
        "retests_voided_before_entry": 0,
        "entries_candidates": 0,
        "candidate_trades": 0,
        "selected_trades": 0,
    }
    clusters = []
    state_clusters = []
    trades = []
    for i in range(SWING_K * 2, n):
        # 1) confirm the swing high two candles back
        j = i - SWING_K
        if swing[j]:
            p = Hl[j]
            best = None
            bestd = None
            for c in clusters:
                if j - c["last_bar"] > LEVEL_WINDOW - 1:
                    continue
                ts = _refresh(c, j - (LEVEL_WINDOW - 1))
                if not ts:
                    continue
                mean = c["mean"]
                if mean <= 0:
                    continue
                if abs(p - mean) / mean <= TOUCH_TOL + EPS:
                    lo = min(c["min"], p)
                    hi = max(c["max"], p)
                    if (hi - lo) / mean <= TOUCH_TOL + EPS:
                        d = abs(p - mean)
                        if bestd is None or d < bestd:
                            best = c
                            bestd = d
            if best is None:
                best = {"touches": [], "mean": p, "min": p, "max": p, "last_bar": j,
                        "state": "idle", "formed": False, "setup_level": None,
                        "flip_bar": None, "retest_bar": None, "retest_high": None,
                        "entry_bar": None, "entry_px": None, "stop_px": None}
                clusters.append(best)
            best["touches"].append((j, p))
            _refresh(best, j - (LEVEL_WINDOW - 1))
            if not best["formed"] and len(best["touches"]) >= 2:
                best["formed"] = True
                funnel["levels_formed"] += 1
        # 2) clusters with an open setup or position
        new_state = []
        skipped = set()
        for c in state_clusters:
            st = c["state"]
            level = c["setup_level"]
            if st in ("armed", "retest"):
                live_t = [t for t in c["touches"] if t[0] >= i - (LEVEL_WINDOW - 1)]
                if len(live_t) < 2:
                    c["state"] = "idle"
                    funnel["setups_voided_level_expired"] += 1
                    skipped.add(id(c))
                    continue
            if st == "pos":
                stop_px = c["stop_px"]
                if Ll[i] <= stop_px + EPS:
                    trades.append(make_trade_rs(bars, coin, c["flip_bar"], c["retest_bar"],
                                                c["entry_bar"], c["entry_px"], i, stop_px,
                                                "stop", stop_px, level, cost_rt))
                    c["state"] = "idle"; skipped.add(id(c))
                elif Cl[i] < level - EPS:
                    trades.append(make_trade_rs(bars, coin, c["flip_bar"], c["retest_bar"],
                                                c["entry_bar"], c["entry_px"], i, Cl[i],
                                                "level_close", stop_px, level, cost_rt))
                    c["state"] = "idle"; skipped.add(id(c))
                else:
                    new_state.append(c)
            elif st == "armed":
                if Cl[i] < level - EPS:
                    c["state"] = "idle"
                    funnel["flips_voided_before_retest"] += 1
                    skipped.add(id(c))
                else:
                    if Ll[i] <= level * (1.0 + RETEST_TOL) + EPS and Cl[i] > level + EPS:
                        c["state"] = "retest"
                        c["retest_bar"] = i
                        c["retest_high"] = Hl[i]
                        funnel["retests"] += 1
                    new_state.append(c)
            elif st == "retest":
                if Cl[i] < level - EPS:
                    c["state"] = "idle"
                    funnel["retests_voided_before_entry"] += 1
                    skipped.add(id(c))
                elif Hl[i] >= c["retest_high"] - EPS:
                    entry_px = max(Ol[i], c["retest_high"])
                    funnel["entries_candidates"] += 1
                    if Cl[i] < level - EPS:
                        trades.append(make_trade_rs(bars, coin, c["flip_bar"], c["retest_bar"],
                                                    i, entry_px, i, Cl[i], "level_close",
                                                    level * (1.0 - STOP_UNDER), level, cost_rt))
                        c["state"] = "idle"; skipped.add(id(c))
                    else:
                        c["state"] = "pos"
                        c["entry_bar"] = i
                        c["entry_px"] = entry_px
                        c["stop_px"] = level * (1.0 - STOP_UNDER)
                        new_state.append(c)
                else:
                    new_state.append(c)
        state_clusters = new_state
        # 3) idle clusters: look for a flip
        prev_close = Cl[i - 1]
        if prev_close > 0 and Cl[i] > prev_close * (1.0 + FLIP_TOL) + EPS:
            for c in clusters:
                if c["state"] != "idle" or id(c) in skipped:
                    continue
                if i - c["last_bar"] > LEVEL_WINDOW - 1:
                    continue
                ts = _refresh(c, i - (LEVEL_WINDOW - 1))
                if len(ts) < 2:
                    continue
                lvl = c["mean"]
                if prev_close <= lvl + EPS and Cl[i] > lvl * (1.0 + FLIP_TOL) + EPS:
                    c["state"] = "armed"
                    c["setup_level"] = lvl
                    c["flip_bar"] = i
                    c["retest_bar"] = None
                    c["retest_high"] = None
                    state_clusters.append(c)
                    funnel["flips"] += 1
        if i % 100 == 0:
            clusters = [c for c in clusters if c["state"] != "idle"
                        or i - c["last_bar"] <= LEVEL_WINDOW - 1]
    funnel["candidate_trades"] = len(trades)
    return trades, funnel


def seq_rs(trades, start_min=0):
    out = []
    last_exit_bar = -1
    for t in sorted(trades, key=lambda x: (x["entry_bar"], x["level"], x["cross_bar"])):
        if t["cross_min"] < start_min:
            continue
        if t["entry_bar"] <= last_exit_bar:
            continue
        out.append(t)
        last_exit_bar = t["exit_bar"]
    return out


def full_stats_rs(trades, start_min=0):
    seq = seq_rs(trades, start_min)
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
        "win_rate_pct": round(100.0 * len(wins) / len(seq), 2) if seq else None,
        "avg_win_pct": round(float(np.mean(wins)), 4) if wins else None,
        "avg_loss_pct": round(float(np.mean(losses)), 4) if losses else None,
        "best_trade_pct": round(max((t["net_d"] for t in seq), default=None), 4) if seq else None,
        "worst_trade_pct": round(min((t["net_d"] for t in seq), default=None), 4) if seq else None,
        "net_usd": round(sum(t["pnl_usd"] for t in seq), 2),
        "worst_balance": round(worst, 2),
        "outcomes": G.count_out(t["outcome"] for t in seq),
        "max_favorable_pct_mean": (round(float(np.mean([t["max_favorable_pct"] for t in seq])), 4)
                                   if seq else None),
        "trades_mfe_ge_05pct": sum(1 for t in seq if t["max_favorable_pct"] >= 0.5),
        "trades_mfe_ge_10pct": sum(1 for t in seq if t["max_favorable_pct"] >= 1.0),
        "exit_above_entry_raw": sum(1 for t in seq if t["exit_px"] > t["entry_px"]),
        "avg_stop_pct": round(float(np.mean(stops)), 4) if stops else None,
        "median_stop_pct": round(float(np.median(stops)), 4) if stops else None,
        "min_stop_pct": round(min(stops), 4) if stops else None,
        "max_stop_pct": round(max(stops), 4) if stops else None,
        "avg_hold_hours": round(float(np.mean(holds)), 4) if holds else None,
        "median_hold_hours": round(float(np.median(holds)), 4) if holds else None,
        "depth_drag_pct_mean": (round(float(np.mean([t["depth"]["drag_pct"] for t in seq])), 4)
                                if seq else None),
    }


def eval_starts_rs(trades, starts, period_min):
    rows = []
    for s in starts:
        sm = int(s) * 1440
        seq = seq_rs(trades, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False, "result": "FAIL_no_trades",
                         "days": None, "floor_touch": None, "trades_executed": 0,
                         "worst_balance": START_BAL})
            continue
        bal = START_BAL
        worst = START_BAL
        outcome = None
        end_min = period_min
        floor_touch = None
        n_done = 0
        for t in seq:
            wm = bal + t["worst_usd"]
            worst = min(worst, wm)
            if wm <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; end_min = t["exit_min"]
                floor_touch = {"at": "open_mark", "entry_minute": t["entry_min"],
                               "worst_mark_usd": round(wm, 2)}
                n_done += 1
                break
            nb = bal + t["pnl_usd"]
            n_done += 1
            if nb <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; end_min = t["exit_min"]
                floor_touch = {"at": "close", "entry_minute": t["entry_min"],
                               "exit_minute": t["exit_min"], "balance_after": round(nb, 2)}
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
                     "worst_balance": round(worst, 2)})
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    return {
        "starts": len(starts), "passes": len(passes),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
        "no_trades": sum(1 for r in rows if r["result"] == "FAIL_no_trades"),
        "per_start": rows,
    }


def evaluate(bars, cost_rt, coin, starts, period_min):
    trades, funnel = run_resistance(bars, cost_rt, coin)
    full = full_stats_rs(trades, 0)
    st = eval_starts_rs(trades, starts, period_min)
    funnel = dict(funnel)
    funnel["selected_trades"] = full["trades"]
    out = dict(full)
    out.update(st)
    out["funnel"] = funnel
    return out, trades


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def cells(m):
    wr = m.get("win_rate_pct")
    if wr is None and m.get("trades"):
        wr = round(100.0 * m["wins"] / m["trades"], 2)
    return (f"{m['trades']} | {m['wins']} | {m['losses']} | "
            f"{pct_str(wr, 1)} | {fmt_opt(m['avg_win_pct'])} | "
            f"{fmt_opt(m['avg_loss_pct'])} | {m['passes']}/{m['starts']} | "
            f"{G.fmt_days(m['median_days'])} | {usd(m['net_usd'])} | "
            f"{usd(m['worst_balance'])} | {m['floor_touches']}")


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_ZEC.exists():
        raise FileNotFoundError(FRESH_ZEC)
    if not FRESH_ALL.exists():
        raise FileNotFoundError(FRESH_ALL)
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

    rows = []
    for tf in TFS:
        bt = W.resample(zec_tune, tf)
        bs = W.resample(zec_test, tf)
        bw = W.resample(zec_whole, tf)
        rt, _ = evaluate(bt, cost_zec, "ZECUSD", Z.TUNE_STARTS, TUNE_MINUTES)
        rs, _ = evaluate(bs, cost_zec, "ZECUSD", Z.TEST_STARTS, TEST_MINUTES)
        rw, _ = evaluate(bw, cost_zec, "ZECUSD", WHOLE_STARTS, WHOLE_MIN)
        rec = {"tf": tf, "tune": rt, "test": rs, "whole": rw}
        rows.append(rec)
        print(f"ZEC {tf:2d}m | tune {rt['passes']:2d}/12 net=${rt['net_usd']:9.2f} tr={rt['trades']:4d} "
              f"floor={rt['floor_touches']:2d} wr={rt['win_rate_pct']} | test {rs['passes']}/{rs['starts']} "
              f"net=${rs['net_usd']:9.2f} tr={rs['trades']:4d} floor={rs['floor_touches']:2d} | "
              f"whole {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} tr={rw['trades']:4d} "
              f"floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:.2f} "
              f"funnel={rw['funnel']}", flush=True)
    rows.sort(key=lambda r: rank_key(r["tune"]), reverse=True)
    best = rows[0]
    best_tf = best["tf"]
    print(f"TUNE best: {best_tf}m", flush=True)

    # Best time frame on the whole year for all 13 coins.
    coins_out = []
    for c in COINS:
        af = Z.load_slice(zfa, c, 0, FRESH_MIN)
        ao = M.load_coin_slice(zo, c, 0, 263)
        aw = W.join_arr(ao, af)
        assert len(aw["C"]) == WHOLE_MIN, (c, len(aw["C"]))
        cost = spreads[c]["cost_rt"]
        bw_c = W.resample(aw, best_tf)
        rw, _ = evaluate(bw_c, cost, c, WHOLE_STARTS, WHOLE_MIN)
        coins_out.append({"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"], "whole": rw})
        print(f"{c:8s} {best_tf}m | whole {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} "
              f"tr={rw['trades']:4d} floor={rw['floor_touches']:2d} "
              f"worst=${rw['worst_balance']:8.2f} wr={rw['win_rate_pct']} "
              f"levels={rw['funnel']['levels_formed']} flips={rw['funnel']['flips']} "
              f"retests={rw['funnel']['retests']} entries={rw['funnel']['entries_candidates']}",
              flush=True)
    coins_sorted = sorted(coins_out, key=lambda c: (
        c["whole"]["passes"], c["whole"]["net_usd"], -c["whole"]["floor_touches"],
        -c["whole"]["trades"]), reverse=True)
    top3 = coins_sorted[:3]

    beats_test = rank_key(best["test"]) > rank_key(keep_s)
    beats_whole = rank_key(best["whole"]) > rank_key(keep_w)
    beats_tune = rank_key(best["tune"]) > rank_key(keep_t)

    doc = {
        "format": "scout_anthony_resistance_flip_v1",
        "kind": "anthony_resistance_flip_fresh_split",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices": {
            "swing_high": "High strictly higher than the two candles before and the two candles after; counts two candles later.",
            "level": "Two or more swing highs in the last 200 candles with all touches within 0.2% of each other; level = mean of touching swing highs. Touches drop out after 200 candles.",
            "flip": "Previous close at or below the level and this close more than 0.1% above the level.",
            "retest": "Later candle low <= level x 1.001 and close above the level.",
            "entry": "Later candle breaks the retest candle's high: fill at that high, or at the open if it gaps above.",
            "stop": "Level x 0.997 (0.3% under the level); exit also on a close below the level; stop first on a same-bar tie. Close below the level before entry voids the setup. Entry bar closing below the level exits at that close.",
            "target_time_cap": "None. Stay in until stop or a close below the level.",
            "reentry": "After an exit, the level needs a new flip. One position, no swap; lower level first on a tie.",
            "fresh_start": "A fresh start only takes setups whose flip candle is at or after the start minute.",
            "time_frames_min": TFS,
            "bars": "1m/5m/15m bars from valid 1m bars; buckets with no real 1m bar are skipped.",
            "starts": "Every 5th day: tune 12, test 8, whole year 72.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close",
                    "fill": "own depth from bar volume: entry excess at bar high, exit excess at bar low",
                    "spread": "coin's own round-trip spread from spread_table.json"},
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
            "note": "Accepted local Kraken Trades rebuilds of 2026-09-21 -> 2026-12-23; whole year joins the old tape 2026-01-01 -> 2026-09-20 to the fresh tape from 2026-09-21 00:00.",
        },
        "zec_rows": rows,
        "best_tf": best_tf,
        "keeper": {"rule": {k: v for k, v in W.KEEPER.items() if k != "label"},
                   "tune": keep_t, "test": keep_s, "whole": keep_w,
                   "test_assert_ref": {"passes": 3, "net_usd": 598.17, "trades": 276,
                                       "floor_touches": 5}},
        "verdict": {"beats_keeper_tune": bool(beats_tune),
                    "beats_keeper_test": bool(beats_test),
                    "beats_keeper_whole": bool(beats_whole),
                    "rank_key": "passes, net, fewer floor touches, fewer trades"},
        "coins_13_whole": coins_out,
        "top3_coins_by_passes": [{"coin": c["coin"], "passes": c["whole"]["passes"],
                                  "net_usd": c["whole"]["net_usd"],
                                  "floor_touches": c["whole"]["floor_touches"],
                                  "trades": c["whole"]["trades"],
                                  "worst_balance": c["whole"]["worst_balance"]}
                                 for c in top3],
        "diagnosis": {
            "reason": ("exit rule: entry is above the level (break of retest high) and every exit "
                       "is below the level (close below level or stop 0.3% under level), so no closed "
                       "trade can finish above entry"),
            "whole_trades": best["whole"]["trades"],
            "whole_wins": best["whole"]["wins"],
            "whole_win_rate_pct": best["whole"]["win_rate_pct"],
            "whole_net_usd": best["whole"]["net_usd"],
            "whole_exit_above_entry_raw": best["whole"]["exit_above_entry_raw"],
            "whole_mfe_mean_pct": best["whole"]["max_favorable_pct_mean"],
            "whole_mfe_ge_05pct": best["whole"]["trades_mfe_ge_05pct"],
            "whole_mfe_ge_10pct": best["whole"]["trades_mfe_ge_10pct"],
            "funnel": best["whole"]["funnel"],
            "test_trades": best["test"]["trades"],
            "test_wins": best["test"]["wins"],
            "test_net_usd": best["test"]["net_usd"],
        },
        "models_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def build_report(doc):
    L = []
    A = L.append
    rows = doc["zec_rows"]
    best = next(r for r in rows if r["tf"] == doc["best_tf"])
    kn = doc["keeper"]
    kt, ks, kw = kn["tune"], kn["test"], kn["whole"]
    v = doc["verdict"]
    A("# Anthony's resistance-flip rule on the fresh tape split (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst "
      "open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from "
      "`spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).")
    A("- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 "
      "00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 "
      "01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.")
    A("- Tapes: fresh ZEC and the 13-coin fresh tape are the accepted local Kraken Trades rebuilds "
      "(2026-09-21 00:00 to 2026-12-23 01:30 UTC). Whole year joins the old tape (2026-01-01 to 2026-09-20) "
      "directly to the fresh tape.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices"]
    A(f"- Swing high: {ch['swing_high']}")
    A(f"- Resistance level: {ch['level']}")
    A(f"- Flip: {ch['flip']}")
    A(f"- Retest: {ch['retest']}")
    A(f"- Entry: {ch['entry']}")
    A(f"- Stop: {ch['stop']}")
    A(f"- Target and time cap: {ch['target_time_cap']}")
    A(f"- Re-entry: {ch['reentry']}")
    A(f"- Fresh start: {ch['fresh_start']}")
    A("- Time frames: 1 minute, 5 minute, 15 minute candles. Wins = net after spread and depth > 0; "
      "average win and loss are net percent per trade.")
    A("")
    A("## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)")
    A("")
    A("| Time frame | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        A(f"| {r['tf']}m | {cells(r['tune'])} |")
    A(f"| Keeper (1m fast rule) | {cells(kt)} |")
    A("")
    A("## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a setting)")
    A("")
    A("| Time frame | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        A(f"| {r['tf']}m | {cells(r['test'])} |")
    A(f"| Keeper (1m fast rule) | {cells(ks)} |")
    A("")
    A("## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)")
    A("")
    A("| Time frame | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        A(f"| {r['tf']}m | {cells(r['whole'])} |")
    A(f"| Keeper (1m fast rule) | {cells(kw)} |")
    A("")
    bt = best["test"]; bw = best["whole"]; bu = best["tune"]
    A(f"- **Best time frame by the ZEC tune half:** **{doc['best_tf']}-minute**. Tune "
      f"{bu['passes']}/12 passes, {usd(bu['net_usd'])} on {bu['trades']} trades, "
      f"{bu['floor_touches']} floor touches. Test {bt['passes']}/{bt['starts']} passes, "
      f"{usd(bt['net_usd'])} on {bt['trades']} trades, worst balance {usd(bt['worst_balance'])}, "
      f"{bt['floor_touches']} floor touches. Whole year {bw['passes']}/72 passes, "
      f"{usd(bw['net_usd'])} on {bw['trades']} trades, worst balance {usd(bw['worst_balance'])}, "
      f"{bw['floor_touches']} floor touches.")
    A("")
    A("## 4. Level detection and entry funnel (ZECUSD)")
    A("")
    A("| Time frame / half | Swing highs | Levels formed | Flips | Flips voided before retest | Retests | Retests voided before entry | Entry candidates | Selected trades |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        for part in ("tune", "test", "whole"):
            f = r[part]["funnel"]
            A(f"| {r['tf']}m {part} | {f['swing_highs']} | {f['levels_formed']} | {f['flips']} | "
              f"{f['flips_voided_before_retest']} | {f['retests']} | "
              f"{f['retests_voided_before_entry']} | {f['entries_candidates']} | "
              f"{f['selected_trades']} |")
    A("")
    A("| Time frame / half | Avg win % | Avg loss % | Win rate | Outcomes | Avg hold h | Avg stop under entry % |")
    A("|---|---:|---:|---:|---|---:|---:|")
    for r in rows:
        for part in ("test", "whole"):
            m = r[part]
            o = m["outcomes"]
            hold_s = "-" if m["avg_hold_hours"] is None else f"{m['avg_hold_hours']:.1f}"
            stop_s = "-" if m["avg_stop_pct"] is None else f"{m['avg_stop_pct']:.2f}"
            A(f"| {r['tf']}m {part} | {fmt_opt(m['avg_win_pct'])} | {fmt_opt(m['avg_loss_pct'])} | "
              f"{pct_str(m['win_rate_pct'], 1)} | stop {o.get('stop', 0)}, close below level "
              f"{o.get('level_close', 0)} | {hold_s} | {stop_s} |")
    A("")
    A("## 5. All 13 contest coins — whole year with the best time frame")
    A("")
    A(f"- Best time frame applied to every coin: **{doc['best_tf']}-minute**.")
    A("")
    A("| Coin | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    coins_sorted = sorted(doc["coins_13_whole"], key=lambda c: (
        c["whole"]["passes"], c["whole"]["net_usd"], -c["whole"]["floor_touches"],
        -c["whole"]["trades"]), reverse=True)
    for c in coins_sorted:
        A(f"| {c['coin']} | {cells(c['whole'])} |")
    A("")
    top3 = doc["top3_coins_by_passes"]
    A("- **Best three coins by passes:** " + "; ".join(
        f"{i}. {t['coin']} {t['passes']}/72 passes, {usd(t['net_usd'])}, {t['floor_touches']} floor "
        f"touches, {t['trades']} trades, worst balance {usd(t['worst_balance'])}"
        for i, t in enumerate(top3, 1)) + ".")
    A("")
    A("## 6. Verdict: does it beat the keeper? Is the level detection or the entry at fault?")
    A("")
    A(f"- **Plain answer:** "
      + ("Yes, the best setting beats the keeper on the tune half. " if v["beats_keeper_tune"]
         else "No, the best setting does not beat the keeper on the tune half. ")
      + ("It beats the keeper on the test half. " if v["beats_keeper_test"]
         else "It does not beat the keeper on the test half. ")
      + ("It beats the keeper on the whole year." if v["beats_keeper_whole"]
         else "It does not beat the keeper on the whole year."))
    A(f"- Test half: resistance flip {doc['best_tf']}m {bt['passes']}/{bt['starts']} passes, "
      f"{usd(bt['net_usd'])}, {bt['floor_touches']} floor touches, worst balance "
      f"{usd(bt['worst_balance'])}, {bt['trades']} trades. Keeper {ks['passes']}/{ks['starts']} "
      f"passes, {usd(ks['net_usd'])}, {ks['floor_touches']} floor touches, worst balance "
      f"{usd(ks['worst_balance'])}, {ks['trades']} trades.")
    A(f"- Whole year: resistance flip {doc['best_tf']}m {bw['passes']}/72 passes, "
      f"{usd(bw['net_usd'])}, {bw['floor_touches']} floor touches, worst balance "
      f"{usd(bw['worst_balance'])}, {bw['trades']} trades. Keeper {kw['passes']}/72 passes, "
      f"{usd(kw['net_usd'])}, {kw['floor_touches']} floor touches, worst balance "
      f"{usd(kw['worst_balance'])}, {kw['trades']} trades.")
    f = bw["funnel"]
    A(f"- Level detection numbers (whole year, {doc['best_tf']}m): {f['swing_highs']:,} swing highs, "
      f"{f['levels_formed']:,} levels formed, {f['flips']:,} flips, {f['retests']:,} retests "
      f"({100.0 * f['retests'] / f['flips']:.1f}% of flips), {f['flips_voided_before_retest']:,} flips "
      f"voided before a retest, {f['entries_candidates']:,} entry candidates "
      f"({100.0 * f['entries_candidates'] / f['flips']:.1f}% of flips), {f['selected_trades']:,} "
      f"selected trades after the no-swap slot rule.")
    hold_w = "-" if bw["avg_hold_hours"] is None else f"{bw['avg_hold_hours']:.1f}"
    A(f"- Entry numbers (whole year, {doc['best_tf']}m): win rate {pct_str(bw['win_rate_pct'], 1)} "
      f"({bw['wins']}/{bw['trades']}), average win {fmt_opt(bw['avg_win_pct'])}%, average loss "
      f"{fmt_opt(bw['avg_loss_pct'])}%, exits stop {bw['outcomes'].get('stop', 0)} / close below level "
      f"{bw['outcomes'].get('level_close', 0)}, average hold {hold_w} hours. Test half win rate "
      f"{pct_str(bt['win_rate_pct'], 1)} ({bt['wins']}/{bt['trades']}), average win "
      f"{fmt_opt(bt['avg_win_pct'])}%, average loss {fmt_opt(bt['avg_loss_pct'])}%.")
    mfe_w = bw.get("max_favorable_pct_mean")
    A(f"- **Diagnosis:** neither the level detection nor the entry is the main fault; the exit rule is. "
      f"The rule buys above the level (break of the retest candle's high) and every exit is below the level "
      f"(a close below the level, or the stop 0.3% under the level). So no closed trade can finish above "
      f"entry. On the whole year, {bw['exit_above_entry_raw']} of {bw['trades']} ZECUSD {doc['best_tf']}m "
      f"trades exited above entry; all {bw['trades']} were losses. The level detection works: "
      f"{f['levels_formed']:,} levels formed, {f['flips']:,} flips, {f['retests']:,} retests "
      f"({100.0 * f['retests'] / max(1, f['flips']):.1f}% of flips), and {f['entries_candidates']:,} entry "
      f"candidates ({100.0 * f['entries_candidates'] / max(1, f['flips']):.1f}% of flips). The entry also "
      f"found upward moves: average best run-up after entry "
      f"{'-' if mfe_w is None else f'{mfe_w:.2f}'}%, with {bw['trades_mfe_ge_05pct']} of {bw['trades']} "
      f"trades at least +0.5% above entry and {bw['trades_mfe_ge_10pct']} at least +1.0% above entry, before "
      f"giving it back at the below-level exit. With no target and only a below-level exit, the rule cannot "
      f"keep any gain.")
    A("")
    A("## Limits")
    A("")
    A("- The 3 ZEC time frames are picked on the 56-day tune half (12 starts); the test half (37.06 days, "
      "8 starts) is the only out-of-sample check. Whole-year starts share overlapping days.")
    A("- Swing highs are confirmed two candles after the high, so a level uses only information available "
      "at the bar. Touches drop out after 200 candles.")
    A("- Positions still open at tape end are not closed and not counted.")
    A("- The full-walk worst balance keeps the $1,000 slot through every trade, even when the balance falls "
      "below $970; contest floor touches, passes and median days stop at the floor. Average win is '-' in "
      "the tables because there are no winning trades.")
    A("- Depth uses bar volume; 5m/15m volume is the sum of valid 1m volume in the bucket. Stop fills at the "
      "stop level, not at a worse gap price.")
    A("- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_resistance_flip_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_resistance_flip_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_RESISTANCE_FLIP_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
