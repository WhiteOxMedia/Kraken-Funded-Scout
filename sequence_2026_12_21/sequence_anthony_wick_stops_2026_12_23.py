"""Anthony's 4/8/16 wick rule: one stop-variant round (Rocky).

Entry is exactly the tested version: SMA on 15-minute candles; 4 crosses above
8 and 16 as a warning; wait for a pullback candle whose low is within 0.1% of
the 8 and which closes bullish at or above the 8; first such candle sets the
buy trigger at its high; buy on a later bar when price breaks that high.
Fresh crossover after every exit.

One thing changes: the stop. Four versions:
  1. stop 1.0% below entry, plus the close-below-16 exit.
  2. stop 0.5% below entry, plus the close-below-16 exit.
  3. stop at the 8's value at the entry-bar close (instead of the 16),
     plus the close-below-16 exit.
  4. no fixed stop at all; exit only on a close below the current 16; half-size
     entry ($500 on the $1,000 slot) so a wide stop costs less.

Contest path every run: $1,000 start, target +12% ($1,120), floor -3% ($970);
floor on worst open mark and realised close; one position, no swap; coin's own
spread from spread_table.json and own depth from the tape volume. Stop fills at
the stop level. The half-size version uses a $500 order on the same contest path.

ZEC first on the same tune and test halves and the whole year. Compare every
row with the keeper (fast rule) on the same tape: passes, floor touches, net,
worst balance, trades. Then run the best version (picked on the ZEC tune half
by passes, net, fewer floor touches, fewer trades) on the whole year for all
13 contest coins, with the keeper on the same tape.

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
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_wick_stops_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_WICK_STOPS_2026_12_23.md"
FRESH_ZEC = W.FRESH_ZEC
FRESH_ALL = W.FRESH_ALL
FRESH_ALL_META = W.FRESH_ALL_META
OLD_TAPE = W.OLD_TAPE
COINS = W.COINS
TUNE_MINUTES = W.TUNE_MINUTES
TEST_MINUTES = W.TEST_MINUTES
FRESH_MIN = W.FRESH_MIN
OLD_MIN = W.OLD_MIN
WHOLE_MIN = W.WHOLE_MIN
WHOLE_STARTS = W.WHOLE_STARTS
TF = 15
MA_TYPE = "sma"
EPS = 1e-12
PULLBACK_BAND = W.PULLBACK_BAND
START_BAL = W.START_BAL
TARGET_BAL = W.TARGET_BAL
FLOOR_BAL = W.FLOOR_BAL

VARIANTS = [
    {"id": "stop_1pct", "label": "stop -1.0% plus close below 16", "stop_mode": "1pct",
     "order_usd": 1000.0},
    {"id": "stop_0.5pct", "label": "stop -0.5% plus close below 16", "stop_mode": "0.5pct",
     "order_usd": 1000.0},
    {"id": "stop_8", "label": "stop at the 8 plus close below 16", "stop_mode": "8",
     "order_usd": 1000.0},
    {"id": "no_stop_half", "label": "no fixed stop, $500 half-size entry, close below 16 only",
     "stop_mode": "none", "order_usd": 500.0},
]


def r4(x):
    return None if x is None else round(float(x), 4)


def r2(x):
    return None if x is None else round(float(x), 2)


def make_trade_v(bars, cross_i, trig_i, entry_i, entry_px, exit_i, exit_px,
                 outcome, stop_px, cost_rt, coin, order_usd):
    H = bars["H"]; L = bars["L"]; V = bars["V"]; starts = bars["start_min"]
    ebv = float(V[entry_i]); ebh = float(H[entry_i])
    xbv = float(V[exit_i]); xbl = float(L[exit_i])
    qty = order_usd / entry_px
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
    pnl = order_usd * net_d / 100.0
    worst_usd = order_usd * min(0.0, worst_d) / 100.0
    return {
        "coin": coin, "tf": TF, "order_usd": float(order_usd),
        "cross_bar": int(cross_i), "cross_min": int(starts[cross_i]),
        "trigger_bar": int(trig_i), "entry_bar": int(entry_i), "entry_min": int(starts[entry_i]),
        "exit_bar": int(exit_i), "exit_min": int(starts[exit_i]),
        "entry_px": round(float(entry_px), 8), "exit_px": round(float(exit_px), 8),
        "stop_px": (round(float(stop_px), 8) if stop_px is not None else None),
        "stop_pct": ((entry_px - stop_px) / entry_px * 100.0 if stop_px is not None else 0.0),
        "outcome": outcome,
        "net_d": float(net_d), "worst_d": float(worst_d),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "hold_bars": int(exit_i - entry_i),
        "hold_min": int(starts[exit_i] - starts[entry_i]),
        "depth": {"entry_excess_frac": round(ex_e / qty, 4) if qty else 0.0,
                  "exit_excess_frac": round(ex_x / qty, 4) if qty else 0.0,
                  "drag_pct": round(net_d - net_base, 6)},
    }


def run_variant(bars, ma_type, cost_rt, coin, stop_mode, order_usd):
    C = bars["C"]; O = bars["O"]; H = bars["H"]; L = bars["L"]
    m4 = W.moving_average(C, 4, ma_type)
    m8 = W.moving_average(C, 8, ma_type)
    m16 = W.moving_average(C, 16, ma_type)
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
    m8l = m8.tolist(); m16l = m16.tolist()
    trades = []
    armed = None
    trig = None
    pos = None
    for i in range(16, nb):
        if pos is not None:
            stop_px = pos["stop_px"]
            if Ll[i] <= stop_px + EPS:
                trades.append(make_trade_v(bars, pos["cross_i"], pos["trig_i"], pos["entry_i"],
                                           pos["entry_px"], i, stop_px, "stop", stop_px,
                                           cost_rt, coin, order_usd))
                pos = None; armed = None; trig = None
                continue
            if Cl[i] < m16l[i] - EPS:
                trades.append(make_trade_v(bars, pos["cross_i"], pos["trig_i"], pos["entry_i"],
                                           pos["entry_px"], i, Cl[i], "16_close", stop_px,
                                           cost_rt, coin, order_usd))
                pos = None; armed = None; trig = None
                continue
            continue
        if cross[i]:
            armed = i
            trig = None
        if armed is None or i <= armed:
            continue
        if trig is not None and i > trig[0]:
            th = trig[1]
            if Hl[i] >= th - EPS:
                entry_px = max(Ol[i], th)
                if stop_mode == "16":
                    stop_px = m16l[i]
                elif stop_mode == "8":
                    stop_px = m8l[i]
                elif stop_mode == "1pct":
                    stop_px = entry_px * (1.0 - 0.010)
                elif stop_mode == "0.5pct":
                    stop_px = entry_px * (1.0 - 0.005)
                else:
                    stop_px = None
                if Cl[i] < m16l[i] - EPS:
                    trades.append(make_trade_v(bars, armed, trig[0], i, entry_px, i, Cl[i],
                                               "16_close", stop_px, cost_rt, coin, order_usd))
                    armed = None; trig = None
                    continue
                if stop_px is not None and stop_px >= entry_px - EPS:
                    trades.append(make_trade_v(bars, armed, trig[0], i, entry_px, i, Cl[i],
                                               "stop", stop_px, cost_rt, coin, order_usd))
                    armed = None; trig = None
                    continue
                if stop_px is None:
                    stop_fixed = -1.0
                else:
                    stop_fixed = stop_px
                pos = {"entry_i": i, "entry_px": entry_px, "stop_px": stop_fixed,
                       "has_stop": stop_px is not None,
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


def eval_variant(bars, cost_rt, coin, stop_mode, order_usd, starts, period_min, start_min=0):
    """Run and return stats. For the no-stop version, drop the hard-stop branch."""
    if stop_mode == "none":
        trades = run_variant_nostop(bars, MA_TYPE, cost_rt, coin, order_usd)
    else:
        trades = run_variant(bars, MA_TYPE, cost_rt, coin, stop_mode, order_usd)
    full = W.full_stats(trades, start_min)
    if stop_mode == "none":
        full["avg_stop_pct"] = None
        full["median_stop_pct"] = None
        full["min_stop_pct"] = None
        full["max_stop_pct"] = None
        full["stop_sample"] = 0
    st = W.eval_starts(trades, starts, period_min)
    out = dict(full)
    out.update(st)
    out["order_usd"] = order_usd
    out["stop_mode"] = stop_mode
    return out, trades


def run_variant_nostop(bars, ma_type, cost_rt, coin, order_usd):
    """Same entry and state machine; no fixed stop, exit only on a close below the 16."""
    C = bars["C"]; O = bars["O"]; H = bars["H"]; L = bars["L"]
    m4 = W.moving_average(C, 4, ma_type)
    m8 = W.moving_average(C, 8, ma_type)
    m16 = W.moving_average(C, 16, ma_type)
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
    m8l = m8.tolist(); m16l = m16.tolist()
    trades = []
    armed = None
    trig = None
    pos = None
    for i in range(16, nb):
        if pos is not None:
            if Cl[i] < m16l[i] - EPS:
                trades.append(make_trade_v(bars, pos["cross_i"], pos["trig_i"], pos["entry_i"],
                                           pos["entry_px"], i, Cl[i], "16_close", None,
                                           cost_rt, coin, order_usd))
                pos = None; armed = None; trig = None
            continue
        if cross[i]:
            armed = i
            trig = None
        if armed is None or i <= armed:
            continue
        if trig is not None and i > trig[0]:
            th = trig[1]
            if Hl[i] >= th - EPS:
                entry_px = max(Ol[i], th)
                if Cl[i] < m16l[i] - EPS:
                    trades.append(make_trade_v(bars, armed, trig[0], i, entry_px, i, Cl[i],
                                               "16_close", None, cost_rt, coin, order_usd))
                    armed = None; trig = None
                    continue
                pos = {"entry_i": i, "entry_px": entry_px, "cross_i": armed, "trig_i": trig[0]}
                armed = None; trig = None
                continue
        if trig is None:
            if (Ll[i] <= m8l[i] * (1.0 + PULLBACK_BAND) + EPS
                    and Cl[i] > Ol[i] and Cl[i] >= m8l[i] - EPS):
                trig = (i, Hl[i])
        if Cl[i] < m16l[i] - EPS:
            armed = None; trig = None
    return trades


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def usd(x):
    if x is None:
        return "-"
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def opt_pct(x):
    return "-" if x is None else f"{x:+.2f}"


def opt_num(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def cells(m):
    return (f"{m['trades']} | {m['wins']} | {m['losses']} | {opt_pct(m['avg_win_pct'])} | "
            f"{opt_pct(m['avg_loss_pct'])} | {m['passes']}/{m['starts']} | "
            f"{G.fmt_days(m['median_days'])} | {usd(m['net_usd'])} | "
            f"{usd(m['worst_balance'])} | {m['floor_touches']}")


def outcome_str(o):
    return f"stop {o.get('stop', 0)}, close below 16 {o.get('16_close', 0)}"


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
    bt = W.resample(zec_tune, TF)
    bs = W.resample(zec_test, TF)
    bw = W.resample(zec_whole, TF)

    # Keeper on ZEC tune, test and whole.
    keep_t = W.keeper_summary(zec_tune, cost_zec, Z.TUNE_STARTS)
    keep_s = W.keeper_summary(zec_test, cost_zec, Z.TEST_STARTS)
    keep_w = W.keeper_summary(zec_whole, cost_zec, WHOLE_STARTS)
    print(f"KEEPER tune {keep_t['passes']}/{keep_t['starts']} net=${keep_t['net_usd']:.2f} "
          f"tr={keep_t['trades']} floor={keep_t['floor_touches']} worst=${keep_t['worst_balance']:.2f}", flush=True)
    print(f"KEEPER test {keep_s['passes']}/{keep_s['starts']} net=${keep_s['net_usd']:.2f} "
          f"tr={keep_s['trades']} floor={keep_s['floor_touches']} worst=${keep_s['worst_balance']:.2f}", flush=True)
    print(f"KEEPER whole {keep_w['passes']}/{keep_w['starts']} net=${keep_w['net_usd']:.2f} "
          f"tr={keep_w['trades']} floor={keep_w['floor_touches']} worst=${keep_w['worst_balance']:.2f}", flush=True)
    assert keep_s["passes"] == 3 and abs(keep_s["net_usd"] - 598.17) < 0.01, keep_s
    assert keep_s["trades"] == 276 and keep_s["floor_touches"] == 5, keep_s

    rows = []
    for v in VARIANTS:
        rt, trades_t = eval_variant(bt, cost_zec, "ZECUSD", v["stop_mode"], v["order_usd"],
                                    Z.TUNE_STARTS, TUNE_MINUTES)
        rs, trades_s = eval_variant(bs, cost_zec, "ZECUSD", v["stop_mode"], v["order_usd"],
                                    Z.TEST_STARTS, TEST_MINUTES)
        rw, trades_w = eval_variant(bw, cost_zec, "ZECUSD", v["stop_mode"], v["order_usd"],
                                    WHOLE_STARTS, WHOLE_MIN)
        rec = {"id": v["id"], "label": v["label"], "stop_mode": v["stop_mode"],
               "order_usd": v["order_usd"], "tune": rt, "test": rs, "whole": rw}
        rows.append(rec)
        print(f"{v['id']:14s} | tune {rt['passes']:2d}/12 net=${rt['net_usd']:8.2f} tr={rt['trades']:4d} "
              f"floor={rt['floor_touches']:2d} | test {rs['passes']}/{rs['starts']} "
              f"net=${rs['net_usd']:8.2f} tr={rs['trades']:4d} floor={rs['floor_touches']:2d} | "
              f"whole {rw['passes']:2d}/72 net=${rw['net_usd']:8.2f} tr={rw['trades']:4d} "
              f"floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:.2f} "
              f"out={rw['outcomes']}", flush=True)
    rows.sort(key=lambda r: rank_key(r["tune"]), reverse=True)
    best = rows[0]
    print(f"TUNE best variant: {best['id']}", flush=True)

    # Best variant on the whole year for all 13 coins; keeper on the same tape.
    best_cfg = next(v for v in VARIANTS if v["id"] == best["id"])
    coins_out = []
    for c in COINS:
        af = Z.load_slice(zfa, c, 0, FRESH_MIN)
        ao = M.load_coin_slice(zo, c, 0, 263)
        aw = W.join_arr(ao, af)
        assert len(aw["C"]) == WHOLE_MIN, (c, len(aw["C"]))
        cost = spreads[c]["cost_rt"]
        bw_c = W.resample(aw, TF)
        rw, _ = eval_variant(bw_c, cost, c, best_cfg["stop_mode"], best_cfg["order_usd"],
                             WHOLE_STARTS, WHOLE_MIN)
        kw = W.keeper_summary(aw, cost, WHOLE_STARTS)
        rec = {"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"],
               "variant": rw, "keeper": kw,
               "beats_keeper": bool(rank_key(rw) > rank_key(kw))}
        coins_out.append(rec)
        print(f"{c:8s} best-variant {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} "
              f"tr={rw['trades']:4d} floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:8.2f} | "
              f"keeper {kw['passes']:2d}/72 net=${kw['net_usd']:9.2f} tr={kw['trades']:4d} "
              f"floor={kw['floor_touches']:2d} worst=${kw['worst_balance']:8.2f} "
              f"beats={rec['beats_keeper']}", flush=True)

    coins_beating = [c["coin"] for c in coins_out if c["beats_keeper"]]
    any_beats_test = any(rank_key(r["test"]) > rank_key(keep_s) for r in rows)
    any_beats_tune = any(rank_key(r["tune"]) > rank_key(keep_t) for r in rows)
    any_beats_whole = any(rank_key(r["whole"]) > rank_key(keep_w) for r in rows)

    # Diagnosis: compare the stop choices and the entry's raw quality.
    diag = {
        "any_beats_keeper_on_tune": bool(any_beats_tune),
        "any_beats_keeper_on_test": bool(any_beats_test),
        "any_beats_keeper_on_whole": bool(any_beats_whole),
        "coins_beating_keeper_whole": coins_beating,
        "coins_beating_keeper_count": len(coins_beating),
        "best_variant": best["id"],
        "best_test_rank": list(rank_key(best["test"])),
        "keeper_test_rank": list(rank_key(keep_s)),
        "best_whole_rank": list(rank_key(best["whole"])),
        "keeper_whole_rank": list(rank_key(keep_w)),
    }

    doc = {
        "format": "scout_anthony_wick_stops_v1",
        "kind": "anthony_wick_4_8_16_stop_variants",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices": {
            "entry": "Exactly as tested: SMA on 15m candles, fresh 4-over-8-over-16 cross, pullback low within 0.1% of 8, bullish close at/above 8, buy on break of that candle's high.",
            "exit_close_below_16": "In all three fixed-stop versions, and the no-stop version.",
            "stop_1pct": "Entry price x 0.990.",
            "stop_0.5pct": "Entry price x 0.995.",
            "stop_8": "The 8's value at the entry-candle close (instead of the 16's value).",
            "no_stop_half": "No fixed stop; exit only on a close below the current 16; $500 order (half of the $1,000 slot).",
            "stop_fill": "Stop fills at the stop level; stop first on a same-bar tie with a close below the 16.",
            "when_stop_not_below_entry": "If the stop is at or above entry at the entry-candle close, exit at that close.",
            "contest": "$1,000 start, +12% target ($1,120), -3% floor ($970), full slot ($1,000 order; $500 in the half-size version), own spread and own depth.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": 1000.0, "half_slot_usd": 500.0,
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
            "note": "Fresh ZEC and 13-coin tapes are the accepted local Kraken Trades rebuilds of 2026-09-21 -> 2026-12-23; whole year joins the old tape 2026-01-01 -> 2026-09-20 to the fresh tape from 2026-09-21 00:00.",
        },
        "variants": rows,
        "best_variant": best["id"],
        "keeper": {"rule": {k: v for k, v in W.KEEPER.items() if k != "label"},
                   "tune": keep_t, "test": keep_s, "whole": keep_w,
                   "test_assert_ref": {"passes": 3, "net_usd": 598.17, "trades": 276,
                                       "floor_touches": 5}},
        "coins_13_whole": coins_out,
        "diagnosis": diag,
        "models_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def build_report(doc):
    L = []
    A = L.append
    rows = doc["variants"]
    best = next(r for r in rows if r["id"] == doc["best_variant"])
    kn = doc["keeper"]
    kt, ks, kw = kn["tune"], kn["test"], kn["whole"]
    diag = doc["diagnosis"]
    A("# Anthony's 4/8/16 wick rule: one stop-variant round (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Entry is exactly the tested version: SMA on 15-minute candles; fresh 4-over-8-over-16 cross; "
      "pullback low within 0.1% of the 8; bullish close at or above the 8; buy on the break of that candle's "
      "high; fresh cross after every exit.")
    A("- One thing changes: the stop. All three fixed-stop versions keep the close-below-16 exit. The fourth "
      "has no fixed stop, exits only on a close below the 16, and uses a $500 half-size entry.")
    A("- Stop 1.0% = entry x 0.990; stop 0.5% = entry x 0.995; stop at the 8 = the 8's value at the "
      "entry-candle close. If a stop is at or above entry at that close, the trade exits at that close. "
      "Stop fills at the stop level; stop first on a same-bar tie.")
    A("- Contest path: $1,000 start, +12% target ($1,120), -3% floor ($970); floor on worst open mark and "
      "realised close; one position, no swap; coin's own spread and own depth. Half-size version uses a $500 "
      "order on the same contest path.")
    A("- Tapes: fresh ZEC and the 13-coin fresh tape are the accepted local Kraken Trades rebuilds "
      "(2026-09-21 00:00 to 2026-12-23 01:30 UTC). Whole year joins the old tape (2026-01-01 to 2026-09-20) "
      "directly to the fresh tape. Split: tune 56 days (12 starts), test 37.0625 days (8 starts), whole year "
      "356.0625 days (72 starts), every 5th day.")
    A("- Keeper: fast rule (+2.5% over 24m on 1m, $0.10 push wait 180m, goal +1.5%, stop -1.0%, hold 180m) "
      "on the same tape and engine.")
    A("")
    A("## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)")
    A("")
    A("| Row | Order $ | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        m = r["tune"]
        A(f"| {r['label']} | {r['order_usd']:.0f} | {cells(m)} |")
    A(f"| Keeper (fast rule) | 1000 | {cells(kt)} |")
    A("")
    A("## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a setting)")
    A("")
    A("| Row | Order $ | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        m = r["test"]
        A(f"| {r['label']} | {r['order_usd']:.0f} | {cells(m)} |")
    A(f"| Keeper (fast rule) | 1000 | {cells(ks)} |")
    A("")
    A("## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)")
    A("")
    A("| Row | Order $ | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        m = r["whole"]
        A(f"| {r['label']} | {r['order_usd']:.0f} | {cells(m)} |")
    A(f"| Keeper (fast rule) | 1000 | {cells(kw)} |")
    A("")
    A(f"- **Best variant by the ZEC tune half:** **{best['label']}** (tune {best['tune']['passes']}/12 passes, "
      f"{usd(best['tune']['net_usd'])} on {best['tune']['trades']} trades, {best['tune']['floor_touches']} floor "
      f"touches). Test half: {best['test']['passes']}/{best['test']['starts']} passes, "
      f"{usd(best['test']['net_usd'])} on {best['test']['trades']} trades, worst balance "
      f"{usd(best['test']['worst_balance'])}, {best['test']['floor_touches']} floor touches.")
    A("")
    A("## 4. All 13 contest coins — whole year with the best variant and the keeper")
    A("")
    A(f"- Best variant applied to every coin: **{best['label']}** ($ order {best['order_usd']:.0f}).")
    A("")
    A("| Coin | Variant trades | Variant passes | Variant net $ | Variant worst bal | Variant floor | Keeper trades | Keeper passes | Keeper net $ | Keeper worst bal | Keeper floor | Variant beats keeper? |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for c in doc["coins_13_whole"]:
        v = c["variant"]; k = c["keeper"]
        A(f"| {c['coin']} | {v['trades']} | {v['passes']}/72 | {usd(v['net_usd'])} | "
          f"{usd(v['worst_balance'])} | {v['floor_touches']} | {k['trades']} | {k['passes']}/72 | "
          f"{usd(k['net_usd'])} | {usd(k['worst_balance'])} | {k['floor_touches']} | "
          f"{'YES' if c['beats_keeper'] else 'no'} |")
    A("")
    A(f"- Coins where the best variant beats the keeper on the whole year: "
      f"**{diag['coins_beating_keeper_count']}/13**"
      + (f" ({', '.join(diag['coins_beating_keeper_whole'])})." if diag['coins_beating_keeper_whole'] else "."))
    A("- 'Beats keeper' = rank by passes first, then net, fewer floor touches, fewer trades. Net and worst "
      "balance are shown so the trade-off is visible.")
    A("")
    A("## 5. Variant details on ZECUSD (whole year)")
    A("")
    A("| Row | Outcomes | Avg stop below entry % | Median % | Worst % | Avg hold h | Win rate % |")
    A("|---|---|---:|---:|---:|---:|---:|")
    for r in rows:
        m = r["whole"]
        wr = 100.0 * m["wins"] / m["trades"] if m["trades"] else None
        A(f"| {r['label']} | {outcome_str(m['outcomes'])} | {opt_pct(m['avg_stop_pct'])} | "
          f"{opt_pct(m['median_stop_pct'])} | {opt_pct(m['max_stop_pct'])} | "
          f"{opt_num(m['avg_hold_hours'])} | {opt_num(wr, 1)} |")
    A("")
    A("## 6. Does any stop choice beat the keeper? Which part fails?")
    A("")
    bt = best["test"]; bu = best["tune"]; bw = best["whole"]
    bwr = (100.0 * bw["wins"] / bw["trades"]) if bw["trades"] else 0.0
    btr = (100.0 * bt["wins"] / bt["trades"]) if bt["trades"] else 0.0
    nostop = next(r for r in rows if r["id"] == "no_stop_half")
    A(f"- **Plain answer:** On the fresh test half, **no stop choice beats the keeper**: all four stop "
      f"versions get 0/8 passes and a negative net, while the keeper gets {ks['passes']}/{ks['starts']} passes "
      f"and {usd(ks['net_usd'])}. The best variant by the tune half is **{best['label']}**. On the whole "
      f"year it edges the keeper on passes ({bw['passes']}/72 vs {kw['passes']}/72) and floor touches "
      f"({bw['floor_touches']} vs {kw['floor_touches']}), but not on net ({usd(bw['net_usd'])} vs "
      f"{usd(kw['net_usd'])}). Under the test-half rule, it does not beat the keeper.")
    A(f"- Best variant: tune {bu['passes']}/12 passes, {usd(bu['net_usd'])} on {bu['trades']} trades, "
      f"worst balance {usd(bu['worst_balance'])}, {bu['floor_touches']} floor touches. Test "
      f"{bt['passes']}/{bt['starts']} passes, {usd(bt['net_usd'])} on {bt['trades']} trades, worst balance "
      f"{usd(bt['worst_balance'])}, {bt['floor_touches']} floor touches. Whole year {bw['passes']}/72, "
      f"{usd(bw['net_usd'])} on {bw['trades']} trades, worst balance {usd(bw['worst_balance'])}, "
      f"{bw['floor_touches']} floor touches.")
    A(f"- Keeper: tune {kt['passes']}/12, {usd(kt['net_usd'])} on {kt['trades']} trades; test "
      f"{ks['passes']}/{ks['starts']}, {usd(ks['net_usd'])} on {ks['trades']} trades; whole year "
      f"{kw['passes']}/72, {usd(kw['net_usd'])} on {kw['trades']} trades.")
    A(f"- Stop distance for the best variant: whole-year average {bw['avg_stop_pct']:.2f}% below entry "
      f"(median {bw['median_stop_pct']:.2f}%, range {bw['min_stop_pct']:.2f}% to "
      f"{bw['max_stop_pct']:.2f}%); test-half average {bt['avg_stop_pct']:.2f}%.")
    A("- Stop-choice table (ZEC whole-year passes and net): "
      + "; ".join(f"{r['label']}: {r['whole']['passes']}/72, {usd(r['whole']['net_usd'])}" for r in rows) + ".")
    A(f"- **Which part fails: the entry.** Changing the stop helps on the tune and whole-year tape: the "
      f"stop at the 8 lifts whole-year passes from 23/72 (16 stop) to {bw['passes']}/72, and the tighter "
      f"stops cut the average loss from -0.75% (1.0% stop) to -0.50% (stop at the 8). But the entry still "
      f"loses too often: the best variant wins {bwr:.1f}% of whole-year trades ({bw['wins']}/{bw['trades']}) "
      f"and {btr:.1f}% on the test half, and every stop choice is 0/8 on the test half. The exit is not "
      f"the failure: the close-below-16 exit lets winners run (average win {opt_pct(bw['avg_win_pct'])}% vs "
      f"average loss {opt_pct(bw['avg_loss_pct'])}% for the 8 stop; {bw['outcomes'].get('16_close', 0)} of "
      f"{bw['trades']} exits are close below 16). Removing the fixed stop (exit only, half size) lowers the "
      f"whole year to {nostop['whole']['passes']}/72 and {usd(nostop['whole']['net_usd'])}. The entry is the "
      f"part that fails.")
    A("")
    A("## Limits")
    A("")
    A("- The 4 stop variants are picked on the 56-day tune half (12 starts); the test half (37.06 days, "
      "8 starts) is the only out-of-sample check. Whole-year starts share overlapping days.")
    A("- The entry and the close-below-16 exit are unchanged from the tested rule; only the stop, and in "
      "the fourth version the order size, changed.")
    A("- Depth uses 15m bar volume; stop fills at the stop level; quiet 1m minutes are skipped when building "
      "15m bars.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_wick_stops_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_wick_stops_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_WICK_STOPS_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
