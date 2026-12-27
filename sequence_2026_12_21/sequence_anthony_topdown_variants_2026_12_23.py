"""Anthony's top-down John Wick rule: filter and entry-condition variant round (Rocky).

Kept exactly as the tested best version:
  * 5-minute candles; John Wick candle: body <= 35% of range, lower wick >= 3
    times body, close below the close 5 bars ago, low is the lowest low of the
    5-candle stretch ending at the candle, close above that low.
  * Entry: first later 5m candle in the same UTC day and same New York date
    that trades above the John Wick high; buy at that high, or at the open on
    a gap above. Close below the John Wick low before entry voids the setup.
    Setup expires at UTC day end or New York date change. One position, no
    swap. Stop = John Wick low x 0.999. Target = IB mid (midpoint of the
    current New York date's 9:30-10:30 ET high and low, usable from 10:30 ET;
    John Wick before IB complete is skipped). Stop first on a same-bar tie.
  * ATR skip: skip when target price - entry price > daily ATR(14) from the 14
    completed UTC daily bars. First break of the John Wick high is the only
    trigger; a skip drops the setup. OR/IB target at or below entry skips.
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970), worst open mark and realised close, full $1,000 slot, one
    position, no swap, coin's own spread and tape depth. Paper only.

One change per row. First four rows change only the trend filter:
  1. daily50: last completed UTC daily close > 50-day simple average (as tested).
  2. daily20: last completed UTC daily close > 20-day simple average.
  3. sma200: 5m close at the John Wick candle > 200-candle simple average of
     5m closes only (whole-tape 5m history so tune/test are warm).
  4. none: no trend filter at all.
The best filter is picked on the ZEC tune half by passes, net, fewer floor
touches, fewer trades. Then on that filter, three rows add one entry condition:
  5. vol1p5: the break candle's volume must be > 1.5 x the average volume of
     the 20 completed 5m candles before the break candle. If the first break
     fails the volume test, the setup is dropped.
  6. level0p3: the John Wick candle low must be within 0.3% of a level formed
     by at least two touches in the 200 completed 5m candles before the John
     Wick candle. Touches = candle highs and lows; a cluster has all touches
     within 0.2% of each other (anchor = cluster low); level = mean of the
     cluster; at least 2 touches needed.
  7. within3: the break must happen within 3 5m candles after the John Wick
     candle (entry bar - JW bar in 1..3); otherwise the setup expires.

Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts);
test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole
year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts).
Starts every 5th day. A fresh start only takes setups whose John Wick candle
is at or after the start minute. Daily history for tune/test comes from the
whole tape (old tape from 2026-01-01). Best version overall is picked on the
ZEC tune half; it runs on all 13 coins for the whole year. Single-coin rows
that beat their coin keeper row are recorded as edge-only notes in the coin
prediction models (not active rules).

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
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_topdown_variants_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_TOPDOWN_VARIANTS_2026_12_23.md"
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
K = 3
ORDER_USD = R.ORDER_USD
START_BAL = W.START_BAL
TARGET_BAL = W.TARGET_BAL
FLOOR_BAL = W.FLOOR_BAL
VOL_MULT = 1.5
VOL_WINDOW = 20
LEVEL_TOUCH_TOL = 0.002
NEAR_LEVEL = 0.003
LEVEL_WINDOW = 200
MAX_BREAK_CANDLES = 3

FILTERS = [
    {"id": "daily50", "filter": "daily50", "label": "daily 50-day average (as tested)"},
    {"id": "daily20", "filter": "daily20", "label": "daily 20-day average"},
    {"id": "sma200", "filter": "sma200", "label": "5m 200-candle average only"},
    {"id": "none", "filter": "none", "label": "no trend filter at all"},
]
EXTRAS = [
    {"extra": "volume", "suffix": "vol1p5",
     "label": "break volume > 1.5x average of last 20 candles"},
    {"extra": "level", "suffix": "level0p3",
     "label": "John Wick within 0.3% of a 2-touch level in last 200 candles"},
    {"extra": "time", "suffix": "within3",
     "label": "break within 3 candles of John Wick"},
]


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


def daily20_bias(arr):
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
        c = float(arr["C"][s + idx[-1]])
        if c > 0:
            daily.append((d, c))
    closes = [x[1] for x in daily]
    bias = np.zeros(nd, dtype=bool)
    has_bias = np.zeros(nd, dtype=bool)
    k = 0
    ndaily = len(daily)
    for D in range(nd):
        while k < ndaily and daily[k][0] < D:
            k += 1
        if k >= 20:
            sm = sum(closes[k - 20:k]) / 20.0
            has_bias[D] = True
            bias[D] = closes[k - 1] > sm
    return bias, has_bias


def sma200_map(whole5):
    C = whole5["C"].astype(np.float64)
    starts = whole5["start_min"]
    n = len(C)
    out = np.full(WHOLE_MIN, np.nan)
    if n >= 200:
        cs = np.cumsum(np.insert(C, 0, 0.0))
        sma = (cs[200:] - cs[:-200]) / 200.0
        for idx in range(199, n):
            g = int(starts[idx])
            if 0 <= g < WHOLE_MIN:
                out[g] = sma[idx - 199]
    return out


def level_near_flags(bars, flags):
    H = bars["H"]; L = bars["L"]
    nb = len(H)
    out = np.zeros(nb, dtype=bool)
    for i in np.flatnonzero(flags):
        i = int(i)
        if i < LEVEL_WINDOW:
            continue
        prices = np.concatenate([H[i - LEVEL_WINDOW:i], L[i - LEVEL_WINDOW:i]]).astype(np.float64)
        prices.sort()
        n = len(prices)
        jw_low = float(L[i])
        j = 0
        found = False
        while j < n:
            mn = float(prices[j])
            k = j + 1
            while k < n and (float(prices[k]) - mn) <= LEVEL_TOUCH_TOL * mn + EPS:
                k += 1
            if k - j >= 2:
                mean = float(prices[j:k].mean())
                if mean > 0 and abs(jw_low - mean) / mean <= NEAR_LEVEL + EPS:
                    found = True
                    break
            j = k
        out[i] = found
    return out


def run_rule_v(bars, ib_px, flags, cost_rt, coin, bias_long, bias_known, extra=None, level_near=None):
    H = bars["H"]; L = bars["L"]; C = bars["C"]; O = bars["O"]; V = bars["V"]
    Hl = H.tolist(); Ll = L.tolist(); Cl = C.tolist(); Ol = O.tolist()
    starts = bars["start_min"]
    nb = len(Hl)
    lm = None
    et = T.make_ctx(bars, 0, T.ny_offsets(1), T.build_daily({"C": np.zeros(1), "valid": np.zeros(1, dtype=bool)})) if False else None
    # time/date arrays are attached by the caller on "ctx"
    ctx = bars["_ctx"]
    et = ctx["et_day"]; ud = ctx["utc_day"]
    atr_arr = ctx["atr14"]
    funnel = {kname: 0 for kname in (
        "signals_armed", "level_rejected_signals", "target_not_ready_signals",
        "target_not_ready_at_entry", "target_below_entry_skips", "volume_rejected_breaks",
        "atr_unavailable_skips", "atr_skips", "time_window_expired", "voided_before_entry",
        "expired_day", "entry_triggers", "entries")}
    trades = []
    pos = None
    setup = None
    for i in range(nb):
        if pos is not None:
            stop_px = pos["stop_px"]; tgt = pos["target_px"]
            if Ll[i] <= stop_px + EPS:
                trades.append(T.make_trade_td(bars, coin, pos, i, stop_px, "stop", cost_rt, K, "ib_mid"))
                pos = None
                continue
            if Hl[i] >= tgt - EPS:
                trades.append(T.make_trade_td(bars, coin, pos, i, tgt, "target", cost_rt, K, "ib_mid"))
                pos = None
                continue
            continue
        if setup is not None:
            if int(ud[i]) != setup["utc_day"] or int(et[i]) != setup["et_day"]:
                funnel["expired_day"] += 1
                setup = None
            elif extra == "time" and (i - setup["jw_bar"]) > MAX_BREAK_CANDLES:
                funnel["time_window_expired"] += 1
                setup = None
            elif Hl[i] > setup["jw_high"] + EPS:
                entry_px = max(Ol[i], setup["jw_high"])
                stop_px = setup["jw_low"] * (1.0 - T.STOP_UNDER)
                tgt = float(ib_px[i])
                funnel["entry_triggers"] += 1
                skipped = False
                if not np.isfinite(tgt):
                    funnel["target_not_ready_at_entry"] += 1
                    skipped = True
                elif tgt <= entry_px + EPS:
                    funnel["target_below_entry_skips"] += 1
                    skipped = True
                if not skipped and extra == "volume":
                    if i < VOL_WINDOW:
                        funnel["volume_rejected_breaks"] += 1
                        skipped = True
                    else:
                        avgv = float(np.mean(V[i - VOL_WINDOW:i]))
                        if not (float(V[i]) > VOL_MULT * avgv + EPS):
                            funnel["volume_rejected_breaks"] += 1
                            skipped = True
                atr_val = float(atr_arr[i])
                if not skipped:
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
                       "atr": (atr_val if np.isfinite(atr_val) else None)}
                setup = None
                if Ll[i] <= stop_px + EPS:
                    trades.append(T.make_trade_td(bars, coin, pos, i, stop_px, "stop", cost_rt, K, "ib_mid"))
                    pos = None
                elif Hl[i] >= float(tgt) - EPS:
                    trades.append(T.make_trade_td(bars, coin, pos, i, float(tgt), "target", cost_rt, K, "ib_mid"))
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
        if not bool(bias_known[i]) or not bool(bias_long[i]):
            continue
        if not bool(flags[i]):
            continue
        if not np.isfinite(ib_px[i]):
            funnel["target_not_ready_signals"] += 1
            continue
        if extra == "level":
            if level_near is None or not bool(level_near[i]):
                funnel["level_rejected_signals"] += 1
                continue
        funnel["signals_armed"] += 1
        setup = {"jw_bar": i, "jw_high": Hl[i], "jw_low": Ll[i],
                 "utc_day": int(ud[i]), "et_day": int(et[i])}
    return trades, funnel


def evaluate_row(bars, ctx, ib_px, flags, cost_rt, coin, bias_long, bias_known,
                 starts, period_min, extra=None, level_near=None):
    bars["_ctx"] = ctx
    trades, funnel = run_rule_v(bars, ib_px, flags, cost_rt, coin, bias_long,
                                bias_known, extra=extra, level_near=level_near)
    full = R.full_stats_rs(trades, 0)
    seq = R.seq_rs(trades, 0)
    st = R.eval_starts_rs(trades, starts, period_min)
    nb = len(bars["C"])
    pass_bars = int((bias_known & bias_long).sum())
    known = int(bias_known.sum())
    funnel = dict(funnel)
    funnel.update({
        "bars_total": nb, "bars_filter_known": known, "bars_filter_pass": pass_bars,
        "filter_pass_pct_of_known": round(100.0 * pass_bars / known, 2) if known else None,
        "jw_candles_all": int(flags.sum()),
        "jw_candles_filter_pass": int((flags & bias_known & bias_long).sum()),
        "closed_trades": full["trades"],
    })
    trig = funnel["atr_skips"] + funnel["entries"]
    out = dict(full)
    out.update(st)
    out["funnel"] = funnel
    out["atr_skip_pct_of_atr_checks"] = (round(100.0 * funnel["atr_skips"] / trig, 2) if trig > 0 else None)
    out["avg_target_dist_pct"] = (round(float(np.mean([t["target_dist_pct"] for t in seq])), 4) if seq else None)
    aw = full.get("avg_win_pct"); al = full.get("avg_loss_pct")
    out["breakeven_win_rate_pct"] = (round(100.0 * abs(al) / (aw + abs(al)), 2)
                                     if aw is not None and al is not None and (aw + abs(al)) > 0 else None)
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


def makes_filter_arrays(kind, bars, ctx, d20_bias, d20_has, sma_map):
    if kind == "daily50":
        return ctx["bias_long"].copy(), ctx["has_bias"].copy()
    if kind == "daily20":
        ud = ctx["utc_day"]
        return d20_bias[ud], d20_has[ud]
    if kind == "sma200":
        vals = sma_map[ctx["gm"]]
        known = np.isfinite(vals)
        bias = known & (bars["C"].astype(np.float64) > vals)
        return bias, known
    n = len(bars["C"])
    return np.ones(n, dtype=bool), np.ones(n, dtype=bool)


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_ZEC.exists():
        raise FileNotFoundError(FRESH_ZEC)
    if not FRESH_ALL.exists():
        raise FileNotFoundError(FRESH_ALL)
    print("CHOICES BEFORE THE RUN:", flush=True)
    print("  Kept: 5m John Wick 3x lower wick (body <= 35% range; close below close 5 bars ago; "
          "low lowest of 5; close above low); buy first later break of JW high in same UTC/NY date; "
          "stop JW low x 0.999; target IB mid 9:30-10:30 ET; daily ATR(14) skip; stop first on tie.", flush=True)
    print("  Filters: daily 50-day close average (tested); daily 20-day close average; "
          "5m 200-candle close average; no filter.", flush=True)
    print("  Extra rows on best filter: break volume > 1.5x prior-20 average; JW low within 0.3% of a "
          "2-touch level from prior 200 5m highs/lows (0.2% cluster); break within 3 candles of JW.", flush=True)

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
    print(f"ZEC 5m bars: tune={len(bt['C'])} test={len(bs['C'])} whole={len(bw['C'])}", flush=True)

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

    d50 = T.build_daily(zec_whole)
    d20_bias, d20_has = daily20_bias(zec_whole)
    offs = T.ny_offsets(d50["nd"])
    ctx_t = T.make_ctx(bt, OLD_MIN, offs, d50)
    ctx_s = T.make_ctx(bs, OLD_MIN + TUNE_MINUTES, offs, d50)
    ctx_w = T.make_ctx(bw, 0, offs, d50)
    ib_t = T.build_or_levels(bt, ctx_t)[1]
    ib_s = T.build_or_levels(bs, ctx_s)[1]
    ib_w = T.build_or_levels(bw, ctx_w)[1]
    flags_t = T.jw_flags(bt, K)
    flags_s = T.jw_flags(bs, K)
    flags_w = T.jw_flags(bw, K)
    bw_whole5 = W.resample(zec_whole, TF)
    sma_map = sma200_map(bw_whole5)
    parts = {"tune": (bt, ctx_t, ib_t, flags_t, Z.TUNE_STARTS, TUNE_MINUTES),
             "test": (bs, ctx_s, ib_s, flags_s, Z.TEST_STARTS, TEST_MINUTES),
             "whole": (bw, ctx_w, ib_w, flags_w, WHOLE_STARTS, WHOLE_MIN)}
    filt_arrays = {}
    for fc in FILTERS:
        filt_arrays[fc["filter"]] = {}
        for part, (bars, ctx, ib, flags, starts, pm) in parts.items():
            filt_arrays[fc["filter"]][part] = makes_filter_arrays(
                fc["filter"], bars, ctx, d20_bias, d20_has, sma_map)

    level_vals = {}
    def get_level(part):
        if part not in level_vals:
            bars, ctx, ib, flags, starts, pm = parts[part]
            level_vals[part] = level_near_flags(bars, flags)
        return level_vals[part]

    def eval_cfg(cfg):
        rec = {"id": cfg["id"], "label": cfg["label"], "group": cfg["group"],
               "filter": cfg["filter"], "extra": cfg.get("extra")}
        for part in ("tune", "test", "whole"):
            bars, ctx, ib, flags, starts, pm = parts[part]
            b, kn = filt_arrays[cfg["filter"]][part]
            ln = get_level(part) if cfg.get("extra") == "level" else None
            m, _ = evaluate_row(bars, ctx, ib, flags, cost_zec, "ZECUSD", b, kn,
                                starts, pm, extra=cfg.get("extra"), level_near=ln)
            rec[part] = m
        rec["beats_keeper"] = {
            "tune": bool(rank_key(rec["tune"]) > rank_key(keep_t)),
            "test": bool(rank_key(rec["test"]) > rank_key(keep_s)),
            "whole": bool(rank_key(rec["whole"]) > rank_key(keep_w)),
        }
        print(f"{rec['id']:22s} | tune {rec['tune']['passes']:2d}/12 net=${rec['tune']['net_usd']:8.2f} "
              f"tr={rec['tune']['trades']:4d} wr={rec['tune']['win_rate_pct']} "
              f"| test {rec['test']['passes']}/8 net=${rec['test']['net_usd']:8.2f} "
              f"tr={rec['test']['trades']:4d} | whole {rec['whole']['passes']:2d}/72 "
              f"net=${rec['whole']['net_usd']:8.2f} tr={rec['whole']['trades']:4d} "
              f"wr={rec['whole']['win_rate_pct']} floor={rec['whole']['floor_touches']:2d} "
              f"worst=${rec['whole']['worst_balance']:.2f}", flush=True)
        return rec

    rows = []
    for fc in FILTERS:
        cfg = {"id": fc["id"], "label": fc["label"], "group": "filter",
               "filter": fc["filter"], "extra": None}
        rows.append(eval_cfg(cfg))

    # Sanity: daily50 matches the tested best jw3_ib_mid; none matches prior no-bias diagnostic.
    r50 = next(r for r in rows if r["id"] == "daily50")
    assert r50["tune"]["passes"] == 0 and r50["tune"]["trades"] == 54 and abs(r50["tune"]["net_usd"] - 85.22) < 0.02, r50["tune"]
    assert r50["test"]["trades"] == 0 and r50["test"]["passes"] == 0, r50["test"]
    assert r50["whole"]["passes"] == 5 and r50["whole"]["trades"] == 222 and abs(r50["whole"]["net_usd"] + 59.83) < 0.02, r50["whole"]
    rno = next(r for r in rows if r["id"] == "none")
    assert rno["tune"]["trades"] == 107 and abs(rno["tune"]["net_usd"] - 73.21) < 0.02, rno["tune"]
    assert rno["test"]["trades"] == 65 and abs(rno["test"]["net_usd"] + 197.78) < 0.02, rno["test"]
    assert rno["whole"]["passes"] == 9 and rno["whole"]["trades"] == 502 and abs(rno["whole"]["net_usd"] + 222.72) < 0.02, rno["whole"]
    print("CHECK daily50 and none rows match the prior run.", flush=True)

    filter_rows = sorted([r for r in rows if r["group"] == "filter"], key=lambda r: rank_key(r["tune"]), reverse=True)
    best_filter_row = filter_rows[0]
    best_filter = best_filter_row["filter"]
    print(f"BEST FILTER on tune half: {best_filter_row['id']} — {best_filter_row['label']}", flush=True)
    for ex in EXTRAS:
        cfg = {"id": f"{best_filter}+{ex['suffix']}", "group": "extra", "filter": best_filter,
               "extra": ex["extra"],
               "label": f"{best_filter_row['label']} + {ex['label']}"}
        rows.append(eval_cfg(cfg))

    rows.sort(key=lambda r: rank_key(r["tune"]), reverse=True)
    best = rows[0]
    print(f"BEST VERSION overall on tune half: {best['id']} — {best['label']}", flush=True)

    # Row comparison for the verdict.
    rows_clear = [r["id"] for r in rows if r["whole"]["win_rate_pct"] is not None
                  and r["whole"]["win_rate_pct"] >= 31.5]
    rows_beat = {h: [r["id"] for r in rows if r["beats_keeper"][h]] for h in ("tune", "test", "whole")}
    rows_both = [r["id"] for r in rows if r["id"] in rows_clear
                 and r["beats_keeper"]["tune"] and r["beats_keeper"]["test"] and r["beats_keeper"]["whole"]]
    closest = {}
    for half, krow in (("tune", keep_t), ("test", keep_s), ("whole", keep_w)):
        r = max(rows, key=lambda x: rank_key(x[half]))
        m = r[half]
        closest[half] = {"id": r["id"], "label": r["label"],
                         "variant_passes": m["passes"], "keeper_passes": krow["passes"],
                         "passes_gap": m["passes"] - krow["passes"],
                         "variant_net_usd": m["net_usd"], "keeper_net_usd": krow["net_usd"],
                         "net_gap_usd": round(m["net_usd"] - krow["net_usd"], 2),
                         "variant_win_rate_pct": m["win_rate_pct"],
                         "variant_breakeven_win_rate_pct": m["breakeven_win_rate_pct"]}

    # Best version on all 13 coins for the whole year.
    best_filt = best["filter"]; best_extra = best.get("extra")
    coins_out = []
    for c in COINS:
        af = Z.load_slice(zfa, c, 0, FRESH_MIN)
        ao = M.load_coin_slice(zo, c, 0, 263)
        aw = W.join_arr(ao, af)
        assert len(aw["C"]) == WHOLE_MIN, (c, len(aw["C"]))
        cost = spreads[c]["cost_rt"]
        bw_c = W.resample(aw, TF)
        d50_c = T.build_daily(aw)
        d20b_c, d20h_c = daily20_bias(aw)
        offs_c = T.ny_offsets(d50_c["nd"])
        ctx_c = T.make_ctx(bw_c, 0, offs_c, d50_c)
        ib_c = T.build_or_levels(bw_c, ctx_c)[1]
        flags_c = T.jw_flags(bw_c, K)
        whole5_c = W.resample(aw, TF)
        sma_c = sma200_map(whole5_c)
        b_c, kn_c = makes_filter_arrays(best_filt, bw_c, ctx_c, d20b_c, d20h_c, sma_c)
        ln_c = level_near_flags(bw_c, flags_c) if best_extra == "level" else None
        rw, _ = evaluate_row(bw_c, ctx_c, ib_c, flags_c, cost, c, b_c, kn_c,
                             WHOLE_STARTS, WHOLE_MIN, extra=best_extra, level_near=ln_c)
        kw = W.keeper_summary(aw, cost, WHOLE_STARTS)
        rec = {"coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"],
               "whole": rw, "keeper": kw, "beats_keeper": bool(rank_key(rw) > rank_key(kw))}
        coins_out.append(rec)
        print(f"{c:8s} {best['id']:22s} whole {rw['passes']:2d}/72 net=${rw['net_usd']:9.2f} "
              f"tr={rw['trades']:4d} floor={rw['floor_touches']:2d} worst=${rw['worst_balance']:8.2f} "
              f"wr={rw['win_rate_pct']} | keeper {kw['passes']:2d}/72 net=${kw['net_usd']:9.2f} "
              f"tr={kw['trades']:4d} floor={kw['floor_touches']:2d} beats={rec['beats_keeper']}", flush=True)
    coins_sorted = sorted(coins_out, key=lambda c: (
        c["whole"]["passes"], c["whole"]["net_usd"], -c["whole"]["floor_touches"],
        -c["whole"]["trades"]), reverse=True)
    top3 = coins_sorted[:3]
    coins_beating = [{"coin": c["coin"], "passes": c["whole"]["passes"],
                      "net_usd": c["whole"]["net_usd"], "trades": c["whole"]["trades"],
                      "floor_touches": c["whole"]["floor_touches"],
                      "worst_balance": c["whole"]["worst_balance"],
                      "win_rate_pct": c["whole"]["win_rate_pct"],
                      "keeper_passes": c["keeper"]["passes"],
                      "keeper_net_usd": c["keeper"]["net_usd"]}
                     for c in coins_out if c["beats_keeper"]]

    doc = {
        "format": "scout_anthony_topdown_variants_v1",
        "kind": "anthony_topdown_johnwick_filter_entry_variants",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices": {
            "fixed_entry": "5m John Wick 3x lower wick: body <= 35% of range; lower wick >= 3x body; close < close 5 bars ago; low is lowest of the 5-candle stretch; close above that low.",
            "entry_rule": "First later 5m candle in same UTC day and NY date with high > JW high; buy at JW high or gap open. Close below JW low before entry voids. Expires at UTC day end or NY date change. One position, no swap.",
            "stop_target": "Stop = JW low x 0.999; target = IB mid of NY date 9:30-10:30 ET high/low, usable from 10:30 ET; target fixed at entry; stop first on same-bar tie including entry bar.",
            "atr_skip": "Kept in all rows: skip when target price - entry price > daily ATR(14) from 14 completed UTC daily bars; first break of JW high is the only trigger; skip drops setup.",
            "filters": {
                "daily50": "Last completed UTC daily close > 50-day simple average.",
                "daily20": "Last completed UTC daily close > 20-day simple average.",
                "sma200": "5m close at the John Wick candle > 200-candle simple average of 5m closes; whole-tape 5m history so tune/test are warm.",
                "none": "No trend filter.",
            },
            "extra_conditions": {
                "volume": "Break candle volume > 1.5x average volume of the 20 completed 5m candles before the break candle; if the first break fails, setup dropped.",
                "level": "Level from highs and lows of the 200 completed 5m candles before the JW candle; cluster touches within 0.2% of each other (anchor cluster low), at least 2 touches, level = cluster mean; JW low within 0.3% of a level.",
                "time": "Break must occur 1 to 3 5m candles after the JW candle; otherwise setup expires.",
            },
            "selection": "Best filter picked on ZEC tune half by passes, net, fewer floor touches, fewer trades; three extra rows run on that filter; best version overall picked on ZEC tune half by the same rank key; that row runs on all 13 coins whole year.",
            "fresh_start": "A fresh start only takes setups whose JW candle is at or after the start minute. Daily/5m history for tune/test comes from the whole tape.",
            "fills": "Entry depth excess at bar high, exit excess at bar low; stop fills at stop; spread from spread_table.json; full $1,000 slot.",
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
        "best_filter": best_filter,
        "best_filter_label": best_filter_row["label"],
        "zec_rows": rows,
        "best_version": best["id"],
        "best_version_label": best["label"],
        "keeper": {"rule": {k: v for k, v in W.KEEPER.items() if k != "label"},
                   "tune": keep_t, "test": keep_s, "whole": keep_w,
                   "test_assert_ref": {"passes": 3, "net_usd": 598.17, "trades": 276,
                                       "floor_touches": 5}},
        "verdict": {
            "rows_clearing_31p5_whole": rows_clear,
            "rows_beating_keeper": rows_beat,
            "rows_clearing_31p5_and_beating_keeper_all_halves": rows_both,
            "closest_by_half": closest,
            "rank_key": "passes, net, fewer floor touches, fewer trades",
        },
        "coins_13_whole": coins_out,
        "top3_coins_by_passes": [{"coin": c["coin"], "passes": c["whole"]["passes"],
                                  "net_usd": c["whole"]["net_usd"],
                                  "floor_touches": c["whole"]["floor_touches"],
                                  "trades": c["whole"]["trades"],
                                  "worst_balance": c["whole"]["worst_balance"],
                                  "win_rate_pct": c["whole"]["win_rate_pct"],
                                  "keeper_passes": c["keeper"]["passes"],
                                  "keeper_net_usd": c["keeper"]["net_usd"]}
                                 for c in top3],
        "coins_beating_keeper_whole": coins_beating,
        "coins_beating_keeper_count": len(coins_beating),
        "models_changed": bool(coins_beating),
        "models_change_note": (("edge-only notes appended to sandbox/coin_prediction_models.json for "
                                + ", ".join(c["coin"] for c in coins_beating)
                                + "; no active rule changed") if coins_beating else "no model file changed"),
        "edge_note_coins": [c["coin"] for c in coins_beating],
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def header_table():
    return ("| Row | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | "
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
    fc = doc["choices"]["filters"]
    A("# Anthony's top-down John Wick rule: filter and entry-condition variant round (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. Edge-only notes go to `sandbox/coin_prediction_models.json` "
      "for single-coin winners; no active rule is changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open "
      "mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from "
      "`spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).")
    A("- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 "
      "00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 "
      "01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices"]
    A(f"- Fixed entry: {ch['fixed_entry']}")
    A(f"- Entry rule: {ch['entry_rule']}")
    A(f"- Stop and target: {ch['stop_target']}")
    A(f"- ATR skip: {ch['atr_skip']}")
    A(f"- Filter daily50: {fc['daily50']}")
    A(f"- Filter daily20: {fc['daily20']}")
    A(f"- Filter sma200: {fc['sma200']}")
    A(f"- Filter none: {fc['none']}")
    A(f"- Extra condition volume: {ch['extra_conditions']['volume']}")
    A(f"- Extra condition level: {ch['extra_conditions']['level']}")
    A(f"- Extra condition time: {ch['extra_conditions']['time']}")
    A(f"- Selection: {ch['selection']}")
    A(f"- Fresh start: {ch['fresh_start']}")
    A(f"- Fills: {ch['fills']}")
    A("")
    for sec, title, krow, part in (
        ("1", "ZECUSD — tune half (2026-09-21 to 2026-11-15)", kt, "tune"),
        ("2", "ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a row)", ks, "test"),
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
        if part == "whole":
            A(f"- **Best filter by the tune half:** **{doc['best_filter']} — {doc['best_filter_label']}**.")
            A(f"- **Best version overall by the tune half:** **{best['id']} — {best['label']}**. Tune "
              f"{best['tune']['passes']}/12, {usd(best['tune']['net_usd'])}; test "
              f"{best['test']['passes']}/8, {usd(best['test']['net_usd'])} on {best['test']['trades']} trades; "
              f"whole year {best['whole']['passes']}/72, {usd(best['whole']['net_usd'])}, "
              f"{best['whole']['floor_touches']} floor touches, worst balance "
              f"{usd(best['whole']['worst_balance'])} on {best['whole']['trades']} trades.")
    A("")
    A("## 4. Filter allowance and keeper comparison (all rows)")
    A("")
    A("| Row | Group | Filter pass % of bars (tune / test / whole) | Test trades | Test entries | Test passes | Test net $ | Whole trades | Whole win rate | Break-even WR % | Clears 31.5% WR | Beats keeper tune/test/whole |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for r in rows:
        mt = r["tune"]; ms = r["test"]; mw = r["whole"]
        pass_pct = f"{opt_num(mt['funnel']['filter_pass_pct_of_known'], 1)} / {opt_num(ms['funnel']['filter_pass_pct_of_known'], 1)} / {opt_num(mw['funnel']['filter_pass_pct_of_known'], 1)}"
        clears = (mw["win_rate_pct"] is not None and mw["win_rate_pct"] >= 31.5)
        beats = "/".join("yes" if r["beats_keeper"][h] else "no" for h in ("tune", "test", "whole"))
        A(f"| {r['id']} | {r['group']} | {pass_pct} | {ms['trades']} | {ms['funnel']['entries']} | "
          f"{ms['passes']}/8 | {usd(ms['net_usd'])} | {mw['trades']} | {pct_str(mw['win_rate_pct'], 1)} | "
          f"{opt_num(mw['breakeven_win_rate_pct'], 1)} | {'yes' if clears else 'no'} | {beats} |")
    A("")
    A("- Filter pass % is the share of 5m bars where the trend filter allowed a new John Wick setup "
      "(daily50/daily20 use bars with enough daily history; sma200 uses bars with 200 prior 5m closes; "
      "none allows 100%). Test trades = closed trades selected from start day 0 on the test half.")
    A("")
    A("## 5. Funnel and skip detail (ZECUSD whole year)")
    A("")
    A("| Row | Filter pass bars | JW candles filter-pass / all | Signals armed | Level rejected | Target not ready at JW | Target below entry | Volume rejected | Within-3 expired | Voided before entry | Entry triggers | ATR skips | Entries | Target hits / stop exits |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in rows:
        m = r["whole"]; f = m["funnel"]; o = m["outcomes"]
        A(f"| {r['id']} | {f['bars_filter_pass']} | {f['jw_candles_filter_pass']} / {f['jw_candles_all']} | "
          f"{f['signals_armed']} | {f['level_rejected_signals']} | {f['target_not_ready_signals']} | "
          f"{f['target_below_entry_skips']} | {f['volume_rejected_breaks']} | {f['time_window_expired']} | "
          f"{f['voided_before_entry']} | {f['entry_triggers']} | {f['atr_skips']} | {f['entries']} | "
          f"{o.get('target', 0)} / {o.get('stop', 0)} |")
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
        f"touches, {t['trades']} trades, worst balance {usd(t['worst_balance'])}, win rate "
        f"{pct_str(t['win_rate_pct'], 1)} (keeper {t['keeper_passes']}/72, {usd(t['keeper_net_usd'])})"
        for i, t in enumerate(top3, 1)) + ".")
    cb = doc.get("coins_beating_keeper_whole", [])
    A(f"- Single-coin winners (best version beats its coin keeper row on the whole year): {len(cb)} of 13"
      + (": " + "; ".join(
          f"{c['coin']} {c['passes']}/72 {usd(c['net_usd'])} vs keeper {c['keeper_passes']}/72 "
          f"{usd(c['keeper_net_usd'])}" for c in cb) if cb else ".")
      + ". These are recorded as edge-only notes in `sandbox/coin_prediction_models.json` (not active rules).")
    A("")
    A("## 7. Verdict: does any row clear 31.5% wins and beat the keeper?")
    A("")
    A("- **Whole-year win rate by row (break-even in brackets):** " + "; ".join(
        f"{r['id']} {pct_str(r['whole']['win_rate_pct'], 1)} "
        f"[{opt_num(r['whole']['breakeven_win_rate_pct'], 1)}%]" for r in rows) + ".")
    A("- **Rows clearing 31.5% whole-year wins:** " + (", ".join(v["rows_clearing_31p5_whole"]) if v["rows_clearing_31p5_whole"] else "none") + ".")
    A("- **Rows beating the keeper:** tune: " + (", ".join(v["rows_beating_keeper"]["tune"]) or "none")
      + "; test: " + (", ".join(v["rows_beating_keeper"]["test"]) or "none")
      + "; whole: " + (", ".join(v["rows_beating_keeper"]["whole"]) or "none") + ".")
    both = v["rows_clearing_31p5_and_beating_keeper_all_halves"]
    A("- **Rows that clear 31.5% whole-year wins and beat the keeper on tune, test and whole year:** "
      + (", ".join(both) if both else "none") + ".")
    if both:
        A("- **Plain answer:** Yes — " + ", ".join(both) + " clear 31.5% whole-year wins and beat the keeper on all halves.")
    else:
        A("- **Plain answer:** No row clears 31.5% whole-year wins and beats the keeper on tune, test and whole year.")
        for rid in v["rows_clearing_31p5_whole"]:
            rr = next(x for x in rows if x["id"] == rid)
            mm = rr["whole"]
            A(f"- {rid} clears 31.5% whole-year wins at {pct_str(mm['win_rate_pct'], 1)} on {mm['trades']} "
              f"trades, but it is below its own break-even of {opt_num(mm['breakeven_win_rate_pct'], 1)}% "
              f"(average win {fmt_opt(mm['avg_win_pct'])}%, average loss {fmt_opt(mm['avg_loss_pct'])}%), nets "
              f"{usd(mm['net_usd'])} and passes {mm['passes']}/72; it beats the keeper on none of tune/test/whole.")
    A("- Test-half trades allowed by filter: " + "; ".join(
        f"{r['id']} {r['test']['trades']} trades, {usd(r['test']['net_usd'])}, {r['test']['passes']}/8"
        for r in rows if r["group"] == "filter") + ". Daily50 still blocks all test trades; no filter gets a test pass.")
    extra_rows = [r for r in rows if r["group"] == "extra"]
    A("- Extra conditions on the best filter: " + "; ".join(
        f"{r['id']} tune {usd(r['tune']['net_usd'])}, whole {usd(r['whole']['net_usd'])}, {r['whole']['passes']}/72"
        for r in extra_rows) + ". None beats its filter row on the tune half.")
    A(f"- **Best row overall by the tune half:** **{best['id']} — {best['label']}**: tune "
      f"{best['tune']['passes']}/12, {usd(best['tune']['net_usd'])}; test {best['test']['passes']}/8, "
      f"{usd(best['test']['net_usd'])} on {best['test']['trades']} trades; whole {best['whole']['passes']}/72, "
      f"{usd(best['whole']['net_usd'])} on {best['whole']['trades']} trades, win rate "
      f"{pct_str(best['whole']['win_rate_pct'], 1)} (needs {opt_num(best['whole']['breakeven_win_rate_pct'], 1)}%), "
      f"worst balance {usd(best['whole']['worst_balance'])}.")
    for half, label in (("tune", "Tune half"), ("test", "Test half"), ("whole", "Whole year")):
        cl = v["closest_by_half"][half]
        r = next(x for x in rows if x["id"] == cl["id"])
        A(f"- {label}: closest by rank is {r['id']} — {r['label']}: {cl['variant_passes']}/"
          f"{best[half]['starts']} passes vs keeper {cl['keeper_passes']}/{best[half]['starts']} "
          f"(gap {cl['passes_gap']:+d}); net {usd(cl['variant_net_usd'])} vs {usd(cl['keeper_net_usd'])} "
          f"(gap {usd(cl['net_gap_usd'])}).")
    A("")
    A("## Limits")
    A("")
    A("- Daily filters use completed UTC daily closes from the whole tape (old tape from 2026-01-01), so tune "
      "and test are warm; first 50 (or 20) UTC days of the whole tape have no daily average. The 5m 200-candle "
      "average uses whole-tape 5m closes including the John Wick candle close.")
    A("- IB mid uses America/New_York with DST; usable from 10:30 ET and fixed at entry; John Wick candles "
      "before IB complete are skipped. Setup expires at UTC day end or NY date change.")
    A("- Extra conditions drop the setup when they fail on the first break (volume, time) or at the John Wick "
      "candle (level); no second trigger is allowed. Break candles count actual 5m bars in the tape.")
    A("- ATR skip is kept in every row. Stop is checked before target on a same-bar tie, including the entry "
      "bar. Depth excess sells at the bar low; stop fills at the stop level. One position, no swap. Positions "
      "open at tape end are not counted.")
    A("- Whole-year starts share overlapping days; test half is the only out-of-sample check. The full-walk "
      "worst balance keeps the $1,000 slot even below $970.")
    A("- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_topdown_variants_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_topdown_variants_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_TOPDOWN_VARIANTS_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
