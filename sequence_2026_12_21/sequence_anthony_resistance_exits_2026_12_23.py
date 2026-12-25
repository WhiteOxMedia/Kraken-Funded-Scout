"""Anthony's resistance-flip rule: exit-variant round (Rocky).

Entry is exactly the tested 15-minute ZEC resistance flip:
  * Resistance level: two or more swing highs in the last 200 candles, all
    within 0.2% of each other; level = mean of touching swing highs. Swing high
    = high strictly above the two candles before and the two candles after,
    confirmed two candles later.
  * Flip: previous close <= level and close > level x 1.001.
  * Retest: later candle low <= level x 1.001 from above and close > level.
  * Entry: buy on a later break of the retest candle's high (fill at that high,
    or at the open on a gap).
  * Safety stop: level x 0.997 (0.3% under the level), fixed. Close back below
    the level is kept as the safety exit in all four versions.
  * 15-minute candles on ZECUSD.

Entries are frozen from the tested run: the same candidate entries are used
for every exit, so the comparison is exit-only. A variant that exits earlier
can let a later frozen entry fit the one-position no-swap slot; no new entries
are created.

Four exits on those entries:
  1. target +1.5%.
  2. target +3.0%.
  3. rising trail: starts when price is +1.0% above entry; sells when price
     falls 1.0% from the highest high since entry.
  4. split: sells half at +1.5%, trails the rest with the same 1.0% trail
     (start +1.0% above entry, sell 1.0% under the high).

Stated exit rules before the run:
  * Exit checks start on the bar after the entry bar (as in the tested rule).
    An entry bar that closes below the level exits at that close.
  * Per bar: safety stop first (stop first on a same-bar tie); then the bank
    exit (target / trail); then a close below the level at the bar close.
  * Trail high-water starts at entry and uses highs from the next bar onward.
    If the trail is already active and the bar low reaches the old trail, the
    exit is at the old trail. Otherwise the high-water is updated with the bar
    high and the exit is at high-water x 0.99 if the bar low reaches it.
  * Split: before the first half is sold, a trail exit sells the whole position.
    If the target is touched on a bar that also reaches the trail, the trail
    sells the whole position (conservative). After the target fills half, the
    remaining half's trail check starts on the next bar.
  * Target/trail fills at the trigger price; depth excess sells at the bar low
    (same depth model as the tested run). Split worst open mark uses the whole
    position at the lowest low (conservative).
  * Run-up kept = average net percent per trade / average best run-up in
    percent under the tested exit (base MFE) x 100, on the same selected
    entries. The tested exit's whole-year 15m average run-up is 5.96%.

Contest path every run: $1,000 start, target +12% ($1,120), floor -3% ($970),
worst open mark and realised close, full $1,000 slot, one position, no swap,
coin's own spread and own depth. Paper only. sent:false. No live rule, paper
book, bot, console, Rainforest job or phone push changed. No model file changed.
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

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_resistance_exits_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_RESISTANCE_EXITS_2026_12_23.md"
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
TF = 15
EPS = 1e-12
ORDER_USD = R.ORDER_USD
START_BAL = W.START_BAL
TARGET_BAL = W.TARGET_BAL
FLOOR_BAL = W.FLOOR_BAL
BASE_RUNUP_WHOLE = 5.9593

VARIANTS = [
    {"id": "target_1p5", "label": "target +1.5%", "mode": "target", "target": 0.015},
    {"id": "target_3p0", "label": "target +3.0%", "mode": "target", "target": 0.030},
    {"id": "trail_1p0", "label": "rising 1.0% trail from +1.0%", "mode": "trail",
     "activate": 0.010, "drop": 0.010},
    {"id": "split_1p5_trail", "label": "half at +1.5%, rest on 1.0% trail from +1.0%",
     "mode": "split", "target": 0.015, "activate": 0.010, "drop": 0.010},
]
BASE_CFG = {"id": "base_tested", "label": "tested exit (close below level only)", "mode": "base"}
OUTCOME_ORDER = ["stop", "level_close", "target", "trail", "target_trail", "target_stop",
                 "target_level_close"]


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
    keys = [k for k in OUTCOME_ORDER if k in o] + [k for k in o if k not in OUTCOME_ORDER]
    return ", ".join(f"{k} {o[k]}" for k in keys)


def exit_single(bars, cand, cfg):
    """Return (exit_bar, exit_px, outcome) for a target or trail variant."""
    H = bars["H"]; L = bars["L"]; C = bars["C"]
    entry_i = int(cand["entry_bar"]); entry_px = float(cand["entry_px"])
    stop_px = float(cand["stop_px"]); level = float(cand["level"])
    base_exit_i = int(cand["exit_bar"])
    mode = cfg["mode"]
    target_px = entry_px * (1.0 + cfg["target"]) if cfg.get("target") is not None else None
    act_thr = entry_px * (1.0 + cfg["activate"]) if cfg.get("activate") is not None else None
    high_water = entry_px
    active = False
    trail_px = None
    for i in range(entry_i + 1, base_exit_i + 1):
        if L[i] <= stop_px + EPS:
            return i, stop_px, "stop"
        if mode == "target":
            if H[i] >= target_px - EPS:
                return i, target_px, "target"
        else:
            if active and L[i] <= trail_px + EPS:
                return i, trail_px, "trail"
            if H[i] > high_water:
                high_water = float(H[i])
            if not active and high_water >= act_thr - EPS:
                active = True
            if active:
                trail_px = high_water * (1.0 - cfg["drop"])
                if L[i] <= trail_px + EPS:
                    return i, trail_px, "trail"
        if C[i] < level - EPS:
            return i, float(C[i]), "level_close"
    return base_exit_i, float(cand["exit_px"]), cand["outcome"]


def exit_split(bars, cand, cfg):
    """Return (legA_i, legA_px, legB_i, legB_px, outcome). legA None when the target never fills."""
    H = bars["H"]; L = bars["L"]; C = bars["C"]
    entry_i = int(cand["entry_bar"]); entry_px = float(cand["entry_px"])
    stop_px = float(cand["stop_px"]); level = float(cand["level"])
    base_exit_i = int(cand["exit_bar"])
    target_px = entry_px * (1.0 + cfg["target"])
    act_thr = entry_px * (1.0 + cfg["activate"])
    high_water = entry_px
    active = False
    trail_px = None
    legA_i = None
    legA_px = None
    for i in range(entry_i + 1, base_exit_i + 1):
        if L[i] <= stop_px + EPS:
            if legA_i is None:
                return None, None, i, stop_px, "stop"
            return legA_i, legA_px, i, stop_px, "target_stop"
        if legA_i is None:
            if active and L[i] <= trail_px + EPS:
                return None, None, i, trail_px, "trail"
            if H[i] > high_water:
                high_water = float(H[i])
            if not active and high_water >= act_thr - EPS:
                active = True
            if active:
                trail_px = high_water * (1.0 - cfg["drop"])
                if L[i] <= trail_px + EPS:
                    return None, None, i, trail_px, "trail"
            if H[i] >= target_px - EPS:
                legA_i = i
                legA_px = target_px
                if C[i] < level - EPS:
                    return legA_i, legA_px, i, float(C[i]), "target_level_close"
                continue
            if C[i] < level - EPS:
                return None, None, i, float(C[i]), "level_close"
        else:
            if active and L[i] <= trail_px + EPS:
                return legA_i, legA_px, i, trail_px, "target_trail"
            if H[i] > high_water:
                high_water = float(H[i])
            if not active and high_water >= act_thr - EPS:
                active = True
            if active:
                trail_px = high_water * (1.0 - cfg["drop"])
                if L[i] <= trail_px + EPS:
                    return legA_i, legA_px, i, trail_px, "target_trail"
            if C[i] < level - EPS:
                return legA_i, legA_px, i, float(C[i]), "target_level_close"
    if legA_i is None:
        return None, None, base_exit_i, float(cand["exit_px"]), cand["outcome"]
    return legA_i, legA_px, base_exit_i, float(cand["exit_px"]), "target_level_close"


def make_split_trade(bars, coin, cand, legA_i, legA_px, legB_i, legB_px, outcome, cost_rt):
    H = bars["H"]; L = bars["L"]; V = bars["V"]; starts = bars["start_min"]
    entry_i = int(cand["entry_bar"]); entry_px = float(cand["entry_px"])
    stop_px = float(cand["stop_px"]); level = float(cand["level"])
    qty = ORDER_USD / entry_px
    ebv = float(V[entry_i]); ebh = float(H[entry_i])
    fit_e = min(qty, ebv)
    ex_e = max(0.0, qty - fit_e)
    entry_fill = (fit_e * entry_px + ex_e * ebh) / qty

    def leg(exit_i, exit_px, frac):
        q = qty * frac
        xbv = float(V[exit_i]); xbl = float(L[exit_i])
        fit = min(q, xbv)
        ex = max(0.0, q - fit)
        fill = (fit * exit_px + ex * xbl) / q
        net = (fill / entry_fill - 1.0 - cost_rt) * 100.0
        return net, ORDER_USD * frac * net / 100.0, ex / q

    has_a = legA_i is not None
    if has_a:
        netA, pnlA, exA = leg(legA_i, legA_px, 0.5)
        fracB = 0.5
    else:
        netA, pnlA, exA = 0.0, 0.0, 0.0
        fracB = 1.0
    netB, pnlB, exB = leg(legB_i, legB_px, fracB)
    net_d = (pnlA + pnlB) / (ORDER_USD / 100.0)
    pnl = pnlA + pnlB
    gross = net_d / 100.0 + cost_rt
    if legB_i > entry_i:
        lowest = float(np.min(L[entry_i + 1:legB_i + 1]))
    else:
        lowest = float(legB_px)
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_d = (worst_g - cost_rt) * 100.0
    worst_usd = ORDER_USD * min(0.0, worst_d) / 100.0
    hi_after = float(np.max(H[entry_i:legB_i + 1]))
    mfe = (hi_after / entry_px - 1.0) * 100.0
    net_base = ((0.5 * (legA_px / entry_px - 1.0) if has_a else 0.0)
                + fracB * (legB_px / entry_px - 1.0) - cost_rt) * 100.0
    ex_frac = (0.5 * exA + fracB * exB) if has_a else exB
    return {
        "coin": coin, "tf": TF,
        "cross_bar": int(cand["cross_bar"]), "cross_min": int(cand["cross_min"]),
        "trigger_bar": int(cand["trigger_bar"]), "trigger_min": int(cand["trigger_min"]),
        "entry_bar": entry_i, "entry_min": int(starts[entry_i]),
        "exit_bar": int(legB_i), "exit_min": int(starts[legB_i]),
        "level": round(level, 8),
        "entry_px": round(entry_px, 8), "exit_px": round(float(legB_px), 8),
        "stop_px": round(stop_px, 8),
        "stop_pct": (entry_px - stop_px) / entry_px * 100.0,
        "outcome": outcome,
        "net_d": float(net_d), "worst_d": float(worst_d),
        "max_favorable_pct": float(mfe),
        "base_mfe_pct": float(cand["max_favorable_pct"]),
        "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "hold_bars": int(legB_i - entry_i),
        "hold_min": int(starts[legB_i] - starts[entry_i]),
        "leg_a_exit_bar": (int(legA_i) if has_a else None),
        "leg_a_exit_min": (int(starts[legA_i]) if has_a else None),
        "leg_a_exit_px": (round(float(legA_px), 8) if has_a else None),
        "leg_a_net_d": (float(netA) if has_a else None),
        "leg_b_net_d": float(netB),
        "depth": {"entry_excess_frac": round(ex_e / qty, 4) if qty else 0.0,
                  "exit_excess_frac": round(ex_frac, 4),
                  "drag_pct": round(net_d - net_base, 6)},
    }


def simulate(bars, cost_rt, coin, base_trades, cfg):
    out = []
    for cand in base_trades:
        if cfg["mode"] == "base" or int(cand["exit_bar"]) == int(cand["entry_bar"]):
            t = dict(cand)
            t["base_mfe_pct"] = float(cand["max_favorable_pct"])
            out.append(t)
            continue
        if cfg["mode"] == "split":
            a_i, a_px, b_i, b_px, oc = exit_split(bars, cand, cfg)
            t = make_split_trade(bars, coin, cand, a_i, a_px, b_i, b_px, oc, cost_rt)
        else:
            x_i, x_px, oc = exit_single(bars, cand, cfg)
            t = R.make_trade_rs(bars, coin, cand["cross_bar"], cand["trigger_bar"],
                                cand["entry_bar"], cand["entry_px"], x_i, x_px, oc,
                                cand["stop_px"], cand["level"], cost_rt)
            t["base_mfe_pct"] = float(cand["max_favorable_pct"])
        out.append(t)
    return out


def evaluate_frozen(bars, cost_rt, coin, base_trades, cfg, starts, period_min):
    trades = simulate(bars, cost_rt, coin, base_trades, cfg)
    full = R.full_stats_rs(trades, 0)
    seq = R.seq_rs(trades, 0)
    avg_net = float(np.mean([t["net_d"] for t in seq])) if seq else None
    avg_run = float(np.mean([t["base_mfe_pct"] for t in seq])) if seq else None
    kept = (100.0 * avg_net / avg_run) if (avg_net is not None and avg_run and avg_run > 0) else None
    full["avg_net_pct"] = round(avg_net, 4) if avg_net is not None else None
    full["avg_base_runup_pct"] = round(avg_run, 4) if avg_run is not None else None
    full["runup_kept_pct"] = round(kept, 2) if kept is not None else None
    full["avg_actual_runup_pct"] = full["max_favorable_pct_mean"]
    full["candidate_entries"] = len(base_trades)
    st = R.eval_starts_rs(trades, starts, period_min)
    out = dict(full)
    out.update(st)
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
            f"{usd(m.get('net_usd'))} | {usd(m.get('worst_balance'))} | {m.get('floor_touches', '-')}")


def ext_cells(m):
    return (f"{opt_num(m.get('avg_net_pct'), 2)} | {opt_num(m.get('avg_base_runup_pct'), 2)} | "
            f"{opt_num(m.get('runup_kept_pct'), 1)}")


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

    # Frozen candidate entries from the tested rule.
    base_trades_t, funnel_t = R.run_resistance(bt, cost_zec, "ZECUSD")
    base_trades_s, funnel_s = R.run_resistance(bs, cost_zec, "ZECUSD")
    base_trades_w, funnel_w = R.run_resistance(bw, cost_zec, "ZECUSD")
    base_rt, _ = evaluate_frozen(bt, cost_zec, "ZECUSD", base_trades_t, BASE_CFG,
                                 Z.TUNE_STARTS, TUNE_MINUTES)
    base_rs, _ = evaluate_frozen(bs, cost_zec, "ZECUSD", base_trades_s, BASE_CFG,
                                 Z.TEST_STARTS, TEST_MINUTES)
    base_rw, _ = evaluate_frozen(bw, cost_zec, "ZECUSD", base_trades_w, BASE_CFG,
                                 WHOLE_STARTS, WHOLE_MIN)
    assert base_rt["passes"] == 0 and base_rt["trades"] == 42 and abs(base_rt["net_usd"] + 406.10) < 0.02, base_rt
    assert base_rs["passes"] == 0 and base_rs["trades"] == 33 and abs(base_rs["net_usd"] + 418.40) < 0.02, base_rs
    assert base_rw["passes"] == 0 and base_rw["trades"] == 128 and abs(base_rw["net_usd"] + 1365.61) < 0.02, base_rw
    assert abs(base_rw["avg_base_runup_pct"] - BASE_RUNUP_WHOLE) < 0.01, base_rw["avg_base_runup_pct"]
    print(f"FROZEN entries: tune={len(base_trades_t)} test={len(base_trades_s)} whole={len(base_trades_w)}", flush=True)
    base_row = {"id": BASE_CFG["id"], "label": BASE_CFG["label"], "config": BASE_CFG,
                "tune": base_rt, "test": base_rs, "whole": base_rw}
    print(f"BASE 15m | tune {base_rt['passes']}/12 net=${base_rt['net_usd']:9.2f} tr={base_rt['trades']:3d} "
          f"kept={base_rt['runup_kept_pct']} | test {base_rs['passes']}/8 net=${base_rs['net_usd']:9.2f} "
          f"tr={base_rs['trades']:3d} kept={base_rs['runup_kept_pct']} | whole "
          f"{base_rw['passes']}/72 net=${base_rw['net_usd']:9.2f} tr={base_rw['trades']:3d} "
          f"kept={base_rw['runup_kept_pct']}", flush=True)

    rows = []
    for v in VARIANTS:
        rt, _ = evaluate_frozen(bt, cost_zec, "ZECUSD", base_trades_t, v, Z.TUNE_STARTS, TUNE_MINUTES)
        rs, _ = evaluate_frozen(bs, cost_zec, "ZECUSD", base_trades_s, v, Z.TEST_STARTS, TEST_MINUTES)
        rw, _ = evaluate_frozen(bw, cost_zec, "ZECUSD", base_trades_w, v, WHOLE_STARTS, WHOLE_MIN)
        rec = {"id": v["id"], "label": v["label"], "config": v,
               "tune": rt, "test": rs, "whole": rw,
               "beats_keeper": {"tune": bool(rank_key(rt) > rank_key(keep_t)),
                                "test": bool(rank_key(rs) > rank_key(keep_s)),
                                "whole": bool(rank_key(rw) > rank_key(keep_w))}}
        rows.append(rec)
        print(f"{v['id']:16s} | tune {rt['passes']:2d}/12 net=${rt['net_usd']:8.2f} tr={rt['trades']:3d} "
              f"float={rt['floor_touches']:2d} kept={rt['runup_kept_pct']}% | test {rs['passes']}/8 "
              f"net=${rs['net_usd']:8.2f} tr={rs['trades']:3d} floor={rs['floor_touches']:2d} "
              f"kept={rs['runup_kept_pct']}% | whole {rw['passes']}/72 net=${rw['net_usd']:8.2f} "
              f"tr={rw['trades']:3d} floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:.2f} "
              f"kept={rw['runup_kept_pct']}% out={rw['outcomes']}", flush=True)
    rows.sort(key=lambda r: rank_key(r["tune"]), reverse=True)
    best = rows[0]
    print(f"TUNE best exit: {best['id']}", flush=True)

    best_cfg = next(v for v in VARIANTS if v["id"] == best["id"])
    coins_out = []
    for c in COINS:
        af = Z.load_slice(zfa, c, 0, FRESH_MIN)
        ao = M.load_coin_slice(zo, c, 0, 263)
        aw = W.join_arr(ao, af)
        assert len(aw["C"]) == WHOLE_MIN, (c, len(aw["C"]))
        cost = spreads[c]["cost_rt"]
        bw_c = W.resample(aw, TF)
        base_c, funnel_c = R.run_resistance(bw_c, cost, c)
        rw, _ = evaluate_frozen(bw_c, cost, c, base_c, cfg=best_cfg,
                                starts=WHOLE_STARTS, period_min=WHOLE_MIN)
        kw = W.keeper_summary(aw, cost, WHOLE_STARTS)
        rec = {"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"],
               "candidate_entries": len(base_c), "variant": rw, "keeper": kw,
               "beats_keeper": bool(rank_key(rw) > rank_key(kw))}
        coins_out.append(rec)
        print(f"{c:8s} {best['id']:16s} whole {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} "
              f"tr={rw['trades']:3d} floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:8.2f} "
              f"kept={rw['runup_kept_pct']}% | keeper {kw['passes']:2d}/72 net=${kw['net_usd']:9.2f} "
              f"tr={kw['trades']:4d} floor={kw['floor_touches']:2d} beats={rec['beats_keeper']}", flush=True)
    coins_sorted = sorted(coins_out, key=lambda c: (
        c["variant"]["passes"], c["variant"]["net_usd"], -c["variant"]["floor_touches"],
        -c["variant"]["trades"]), reverse=True)
    top3 = coins_sorted[:3]
    coins_beating = [{"coin": c["coin"], "variant_passes": c["variant"]["passes"],
                      "variant_net_usd": c["variant"]["net_usd"],
                      "keeper_passes": c["keeper"]["passes"],
                      "keeper_net_usd": c["keeper"]["net_usd"]}
                     for c in coins_sorted if c["beats_keeper"]]

    any_beats = {
        "tune": [r["id"] for r in rows if r["beats_keeper"]["tune"]],
        "test": [r["id"] for r in rows if r["beats_keeper"]["test"]],
        "whole": [r["id"] for r in rows if r["beats_keeper"]["whole"]],
    }
    closest = {}
    for half, k in (("tune", keep_t), ("test", keep_s), ("whole", keep_w)):
        r = max(rows, key=lambda x: rank_key(x[half]))
        m = r[half]
        closest[half] = {
            "id": r["id"],
            "variant_passes": m["passes"], "keeper_passes": k["passes"],
            "passes_gap": m["passes"] - k["passes"],
            "variant_net_usd": m["net_usd"], "keeper_net_usd": k["net_usd"],
            "net_gap_usd": round(m["net_usd"] - k["net_usd"], 2),
            "variant_net_days_median": m["median_days"],
        }

    doc = {
        "format": "scout_anthony_resistance_exits_v1",
        "kind": "anthony_resistance_flip_exit_variants",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices": {
            "rule": "Tested 15m resistance flip on ZECUSD; entries frozen from the tested run.",
            "tf": TF,
            "swing_high": "High strictly higher than the two candles before and two after; counts two candles later.",
            "level": "Two or more swing highs in the last 200 candles all within 0.2% of each other; level = mean of touching swing highs; touches drop out after 200 candles.",
            "flip": "Previous close <= level and close > level x 1.001.",
            "retest": "Later candle low <= level x 1.001 and close > level.",
            "entry": "Later candle breaks the retest candle's high: fill at that high, or at the open on a gap.",
            "safety_stop": "Level x 0.997 fixed; close below the level is kept as the safety exit in all four variants; stop first on a same-bar tie.",
            "frozen_entries": "The same candidate entries from the tested 15m ZEC run are used for every exit; no new entries are created.",
            "exit_checks": "Exit checks start on the bar after the entry bar; an entry bar closing below the level exits at that close.",
            "intrabar_order": "Per bar: safety stop first; then bank exit (target or trail); then close below the level at the bar close. Trail old level checked before high update; then high update and new trail. Split: trail sells the whole position before the half target; after the half target fills, the rest trails from the next bar.",
            "trail": "High-water starts at entry and uses highs from the next bar onward; trail active when high-water >= entry x 1.01; sells at high-water x 0.99.",
            "split": "Half at +1.5%; remaining half on the same 1.0% trail from +1.0%; safety stop or close below the level exits the rest. Worst open mark uses the whole position at the lowest low (conservative).",
            "fills": "Target/trail fills at the trigger price; depth excess sells at the bar low; entry depth at bar high. Coin spread from spread_table.json.",
            "runup_kept": "Average net percent per trade / average best run-up in percent under the tested exit (base MFE) x 100, on the same selected entries. Tested exit whole-year 15m average run-up = 5.96%.",
            "best_exit": "Picked among the 4 variants on the ZEC tune half only by passes, net, fewer floor touches, fewer trades.",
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
        "frozen_entry_counts": {"tune": len(base_trades_t), "test": len(base_trades_s),
                                "whole": len(base_trades_w)},
        "base_reference": base_row,
        "zec_rows": rows,
        "best_exit": best["id"],
        "best_exit_label": best["label"],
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
            "base_runup_whole_pct": base_rw["avg_base_runup_pct"],
        },
        "coins_13_whole": coins_out,
        "top3_coins_by_passes": [{"coin": c["coin"], "passes": c["variant"]["passes"],
                                  "net_usd": c["variant"]["net_usd"],
                                  "floor_touches": c["variant"]["floor_touches"],
                                  "trades": c["variant"]["trades"],
                                  "worst_balance": c["variant"]["worst_balance"],
                                  "avg_net_pct": c["variant"]["avg_net_pct"],
                                  "runup_kept_pct": c["variant"]["runup_kept_pct"],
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
    return ("| Exit | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | "
            "Median days | Net $ | Worst balance | Floor touches | Avg net % | Base run-up % | Kept % |\n"
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")


def build_report(doc):
    L = []
    A = L.append
    rows = doc["zec_rows"]
    best = next(r for r in rows if r["id"] == doc["best_exit"])
    base_row = doc["base_reference"]
    kn = doc["keeper"]
    kt, ks, kw = kn["tune"], kn["test"], kn["whole"]
    v = doc["verdict"]
    fc = doc["frozen_entry_counts"]
    A("# Anthony's resistance-flip rule: exit-variant round (Rocky)")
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
    A("- Entry is exactly the tested 15-minute resistance flip on ZECUSD. Entries are frozen from that "
      f"run: {fc['tune']} tune, {fc['test']} test, {fc['whole']} whole-year candidate entries, the same "
      "set for every exit.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices"]
    A(f"- Resistance level: {ch['level']}")
    A(f"- Swing high: {ch['swing_high']}")
    A(f"- Flip: {ch['flip']}")
    A(f"- Retest: {ch['retest']}")
    A(f"- Entry: {ch['entry']}")
    A(f"- Safety stop: {ch['safety_stop']}")
    A(f"- Frozen entries: {ch['frozen_entries']}")
    A(f"- Exit checks: {ch['exit_checks']}")
    A(f"- Intrabar order: {ch['intrabar_order']}")
    A(f"- Trail: {ch['trail']}")
    A(f"- Split: {ch['split']}")
    A(f"- Fills: {ch['fills']}")
    A(f"- Run-up kept: {ch['runup_kept']}")
    A(f"- Best exit: {ch['best_exit']}")
    A("- Wins = net after spread and depth > 0; average win and loss are net percent per trade; "
      "base run-up is the best high after entry under the tested exit for the same selected entries; "
      "kept % = average net percent / average base run-up x 100 (negative means the exit loses money on trades that ran up).")
    A("")
    for sec, title, krow, part in (
        ("1", "ZECUSD — tune half (2026-09-21 to 2026-11-15)", kt, "tune"),
        ("2", "ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick an exit)", ks, "test"),
        ("3", "ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)", kw, "whole"),
    ):
        A(f"## {sec}. {title}")
        A("")
        A(header_table())
        for r in rows:
            A(f"| {r['id']} — {r['label']} | {cells(r[part])} | {ext_cells(r[part])} |")
        A(f"| Tested exit (reference) | {cells(base_row[part])} | {ext_cells(base_row[part])} |")
        A(f"| Keeper (1m fast rule) | {cells(krow)} | - | - | - |")
        A("")
        if part == "whole":
            A(f"- Tested 15m exit whole-year average run-up is {base_row['whole']['avg_base_runup_pct']:.2f}% "
              f"on {base_row['whole']['trades']} selected trades. Base exit keeps "
              f"{opt_num(base_row['whole']['runup_kept_pct'], 1)}% of it in net.")
            A(f"- Best exit by the tune half: **{best['id']} — {best['label']}**. Whole year it keeps "
              f"{opt_num(best['whole']['runup_kept_pct'], 1)}% of its selected entries' base run-up "
              f"(average net {opt_num(best['whole']['avg_net_pct'], 2)}% per trade).")
    A("")
    A("## 4. Exit outcomes and hold detail (ZECUSD)")
    A("")
    A("| Exit / half | Avg win % | Avg loss % | Win rate | Outcomes | Avg hold h | Avg actual run-up % | Base run-up % | Kept % |")
    A("|---|---:|---:|---:|---|---:|---:|---:|---:|")
    for r in rows + [base_row]:
        for part in ("test", "whole"):
            m = r[part]
            hold_s = opt_num(m.get("avg_hold_hours"), 1)
            A(f"| {r['id']} {part} | {fmt_opt(m.get('avg_win_pct'))} | {fmt_opt(m.get('avg_loss_pct'))} | "
              f"{pct_str(m.get('win_rate_pct'), 1)} | {outcome_str(m.get('outcomes'))} | {hold_s} | "
              f"{opt_num(m.get('avg_actual_runup_pct'), 2)} | {opt_num(m.get('avg_base_runup_pct'), 2)} | "
              f"{opt_num(m.get('runup_kept_pct'), 1)} |")
    A("")
    A("## 5. All 13 contest coins — whole year with the best exit")
    A("")
    A(f"- Best exit applied to every coin: **{best['id']} — {best['label']}** on 15-minute candles.")
    A("")
    A("| Coin | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Keeper passes | Keeper net $ | Beats keeper |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    coins_sorted = sorted(doc["coins_13_whole"], key=lambda c: (
        c["variant"]["passes"], c["variant"]["net_usd"], -c["variant"]["floor_touches"],
        -c["variant"]["trades"]), reverse=True)
    for c in coins_sorted:
        m = c["variant"]; kwc = c["keeper"]
        A(f"| {c['coin']} | {cells(m)} | {kwc['passes']}/72 | {usd(kwc['net_usd'])} | "
          f"{'yes' if c['beats_keeper'] else 'no'} |")
    A("")
    top3 = doc["top3_coins_by_passes"]
    A("- **Best three coins by passes:** " + "; ".join(
        f"{i}. {t['coin']} {t['passes']}/72 passes, {usd(t['net_usd'])}, {t['floor_touches']} floor "
        f"touches, {t['trades']} trades, worst balance {usd(t['worst_balance'])}, kept "
        f"{opt_num(t['runup_kept_pct'], 1)}% of base run-up "
        f"(keeper {t['keeper_passes']}/72, {usd(t['keeper_net_usd'])})"
        for i, t in enumerate(top3, 1)) + ".")
    A("")
    A("## 6. Verdict: does any exit beat the keeper? Which exit got closest?")
    A("")
    any_b = v["any_beats_keeper"]
    if v["any_beats_keeper_any_half"]:
        A("- **Plain answer:** " + "; ".join(
            f"{half}: {', '.join(ids) if ids else 'none'}" for half, ids in any_b.items()) + ".")
    else:
        A("- **Plain answer:** No. No exit beats the keeper on the tune half, the test half or the whole year.")
    A(f"- **Best exit overall by the tune half:** {best['id']} — {best['label']}. It turns the tested exit "
      f"from {base_row['whole']['passes']}/72, {usd(base_row['whole']['net_usd'])} into "
      f"{best['whole']['passes']}/72, {usd(best['whole']['net_usd'])} on the whole year, and from "
      f"{base_row['test']['passes']}/8, {usd(base_row['test']['net_usd'])} into {best['test']['passes']}/8, "
      f"{usd(best['test']['net_usd'])} on the test half.")
    cb = v.get("coins_beating_keeper_whole", [])
    A(f"- On the 13-coin whole year with {best['id']}, it beats its coin keeper row on "
      f"{len(cb)} of 13 coins by the rank key (passes, then net): "
      + ("; ".join(f"{c['coin']} {c['variant_passes']}/72 {usd(c['variant_net_usd'])} vs keeper "
                   f"{c['keeper_passes']}/72 {usd(c['keeper_net_usd'])}" for c in cb) if cb else "none")
      + f". On ZECUSD it does not beat the keeper ({best['whole']['passes']}/72 vs "
        f"{kw['passes']}/72).")
    for half, krow, label in (("tune", kt, "Tune half"), ("test", ks, "Test half"), ("whole", kw, "Whole year")):
        cl = v["closest_by_half"][half]
        r = next(x for x in rows if x["id"] == cl["id"])
        m = r[half]
        A(f"- {label}: closest by rank is **{r['id']} — {r['label']}**: {m['passes']}/{m['starts']} passes "
          f"vs keeper {krow['passes']}/{krow['starts']} (gap {cl['passes_gap']:+d}); "
          f"net {usd(m['net_usd'])} vs {usd(krow['net_usd'])} (gap {usd(cl['net_gap_usd'])}); "
          f"worst balance {usd(m['worst_balance'])} vs {usd(krow['worst_balance'])}.")
    A("- Every exit compared with the keeper on test and whole year:")
    for r in rows:
        mt = r["test"]; mw = r["whole"]
        A(f"  - {r['id']} — {r['label']}: test {mt['passes']}/8, {usd(mt['net_usd'])}, "
          f"{mt['floor_touches']} floor touches, kept {opt_num(mt['runup_kept_pct'], 1)}%, "
          f"beats keeper: {'yes' if r['beats_keeper']['test'] else 'no'}; whole {mw['passes']}/72, "
          f"{usd(mw['net_usd'])}, {mw['floor_touches']} floor touches, kept "
          f"{opt_num(mw['runup_kept_pct'], 1)}%, beats keeper: {'yes' if r['beats_keeper']['whole'] else 'no'}.")
    A("")
    A("## Limits")
    A("")
    A("- Entries are frozen from the tested 15m run. A faster exit can free the one-position slot earlier, "
      "so more of the same frozen candidate entries can be selected by the no-swap rule; no new entries are added.")
    A("- Exit checks start on the bar after entry, as in the tested rule; an entry bar closing below the level "
      "exits at that close. Targets and trails are not filled on the entry bar.")
    A("- On a same bar with a safety stop and a bank exit, the safety stop wins. On a bar with a bank exit "
      "and a close below the level, the bank exit is filled first (intrabar before the close).")
    A("- Trail high-water starts at entry and uses highs from the bar after entry. If a bar both updates the "
      "high and reaches the new trail, the exit is at the new trail. For the split, a trail touch on a bar "
      "that also reaches +1.5% sells the whole position (conservative); after the half target fills, the "
      "rest trails from the next bar.")
    A("- Split worst open mark uses the whole position at the lowest low (conservative); target/trail depth "
      "excess sells at the bar low.")
    A("- Whole-year starts share overlapping days; test half is the only out-of-sample check. Positions open "
      "at tape end are not counted. The full-walk worst balance keeps the $1,000 slot even below $970.")
    A("- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_resistance_exits_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_resistance_exits_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_RESISTANCE_EXITS_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
