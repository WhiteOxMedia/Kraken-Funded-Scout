"""Anthony's five entries combined: rows 1-5 on ZEC, then best row on 13 coins (Rocky).

Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or
phone push changed. No model file changed.

Choices made before the run (also printed to stdout and copied to the report):
  * Entries exactly as tested, own entry rules:
      a. keeper fast: 1m close >= +2.5% above the close 24 minutes before; watch
         row at that signal close; push $0.10 net above watch price after the
         coin's own spread within 180m; buy at the push price (open if gap).
         Setup signal minute = signal bar; entry minute = push bar.
      b. resistance flip: 15m candles; swing high 2 before/2 after; 2+ touches
         within 0.2% in the last 200 candles; level = mean touch price; flip =
         close > 0.1% above level with previous close <= level; retest = later
         low within 0.1% above level and close > level; buy the break of the
         retest candle high (open if gap). Setup signal minute = retest candle
         start. Entry minute = first 1m bar in the 15m break bucket that reaches
         the retest high (gap at bucket open).
      c. John Wick: daily 50-day filter = last completed UTC daily close > 50-day
         simple average; 5m candle body <= 35% of range, lower wick >= 3x body,
         close below the close 5 bars ago, low is the lowest low of the 5-candle
         stretch ending at the candle, close above that low; arm; first later
         5m bar in the same UTC day and same New York date with high > John Wick
         high; buy at that high or gap open; close below John Wick low before
         entry voids; setup expires at day change. No ATR skip (the shared exit
         replaces the tested target). Setup signal minute = John Wick candle
         start; entry minute = first 1m bar in the 5m break bucket that reaches
         the John Wick high.
      d. 4/8/16 own rule: SMA on 15m candles; fresh 4-over-8/16 cross; first
         pullback candle with low <= 8 x 1.001 and close > open and close >= 8
         sets the trigger at its high; buy later break of that high (open if
         gap); stop = 16 at entry bar close; exit on any close below the
         current 16; stop first on same-bar tie; no goal, no time cap. Used only
         in row 5 as its own trade stream with its own exit.
      e. Initial Balance: 1m candles; IB 9:30-10:30 New York time each day;
         skip day if IB width > 20-day average UTC daily high-low range (20
         completed UTC days before session day, from whole-tape history);
         breakdown = first close below IB low after 10:30 ET; steam-out = two
         consecutive candles with no new low below leg low and one with lower
         wick >= 0.5x body (new low resets; failed pair voids day); back to value
         = later close above IB low; retest = later candle low within 0.1% of IB
         low and close above IB low; buy break of retest high (open if gap);
         close below IB low before retest/entry voids; one setup per ET day.
         Setup signal minute = retest candle start; entry minute = 1m break bar.
  * Shared exit for rows 1-4 and single a/b/c/e baselines: goal +1.5% (entry x
    1.015), stop -1.0% (entry x 0.990), hold 180 one-minute bars; exits scan the
    next 180 1m bars after the entry bar (entry bar low not used); stop first on
    a same-bar tie with the goal; if neither, exit at the close of the last
    valid 1m bar in the 180-bar window. Full $1,000 slot, coin's own spread and
    own depth: entry excess at entry bar high, exit excess at exit bar low.
  * Rows 1-4 and single baselines: one position at a time, no swap; buy the
    first free entry trigger; sort by entry minute, same-minute priority
    a, b, c, e; next entry must be at or after the last exit minute (same-bar
    re-entry allowed, as in the tested keeper path); ties inside one entry bar
    use the push timestamp and signal number (keeper path), then setup priority.
    A start takes only setups whose setup signal minute is at or after the start
    minute. Positions with no valid exit window are skipped.
  * Row 2: daily 50-day filter added on top of every entry: at the entry minute,
    last completed UTC daily close > 50-day simple average; fewer than 50
    completed days -> skip.
  * Rows 3-4 agreement uses setup signal minutes. Row 3: at least 2 distinct
    setups (including its own) have setup signals in a 60-minute window
    containing the candidate's own signal, all signals at or before its entry
    minute. Row 4: the same with all 4 shared-exit setups a, b, c, e. No lookahead.
    Agreement is counted on setup signals, not entry triggers.
  * Row 5: row 1 trades plus the 4/8/16 rule running beside it as its own trade
    stream with its own exit. Each sleeve keeps one position at a time; each
    trade uses the full $1,000 slot; overlap between the two sleeves is allowed.
    Net is the sum. Worst balance checks realised balance plus the sum of open
    trades' worst marks (conservative), and pass/floor are checked at exits and
    entry marks. 4/8/16 trades are selected with its own tested sequence and
    start rule (cross candle minute at or after the start).
  * Keeper compared on the same tape and start days with its tested rule (+2.5%
    over 24m, watch row, $0.10 push, wait 180m, goal +1.5%, stop -1.0%, hold
    180m, own spread and depth).
  * ZEC tune half 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56 days, 12 starts
    0..55 every 5); test half 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625
    days, 8 starts 0..35 every 5); whole year 2026-01-01 00:00 -> 2026-12-23
    01:30 UTC (356.0625 days, 72 starts 0..355 every 5). Daily 50-day bias and
    the 20-day IB range for tune/test come from the whole ZEC tape; signals and
    trades run on the slice. Best row among rows 1-5 is picked on the ZEC tune
    half by passes, net, fewer floor touches, fewer trades (tie -> lower row).
    That row then runs on all 13 coins for the whole year. Single a/b/c/e
    baselines and 4/8/16 alone are shown for "combining beats one setup alone".
  * Contest path every run: $1,000 start, target +12% ($1,120), floor -3%
    ($970) on worst open mark and realised close; pass = target before any floor
    touch; full $1,000 slot. Positions open at tape end are not counted.
"""
from __future__ import annotations

import bisect
import collections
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
import sequence_anthony_initial_balance_2026_12_23 as IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_anthony_combo_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ANTHONY_COMBO_2026_12_23.md"
COINS = W.COINS
SETUPS = ["keeper", "resistance", "johnwick", "ib"]
SETUP_LABEL = {"keeper": "a keeper fast", "resistance": "b resistance flip",
               "johnwick": "c John Wick", "ib": "e Initial Balance"}
PRIORITY = {"keeper": 0, "resistance": 1, "johnwick": 2, "ib": 3}
ROW_LABELS = {
    "1": "1 Any setup (a, b, c, e)",
    "2": "2 Any setup + daily 50-day filter",
    "3": "3 Two or more setups agree within 60m",
    "4": "4 All four setups agree within 60m",
    "5": "5 Row 1 + 4/8/16 own trades beside it",
}
BASE_LABELS = {
    "single_keeper": "a keeper fast alone",
    "single_resistance": "b resistance flip alone",
    "single_johnwick": "c John Wick alone",
    "single_ib": "e Initial Balance alone",
    "four_eight_sixteen": "d 4/8/16 alone (own exit)",
}
EPS = 1e-12
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
TARGET_PCT = 0.015
STOP_PCT = 0.010
HOLD_MIN = 180
PUSH_USD = 0.10
KEEPER_WIN = 24
KEEPER_MOVE = 0.025
WAIT_MIN = 180
AGREE_MIN = 60
FRESH_MIN = W.FRESH_MIN
OLD_MIN = W.OLD_MIN
WHOLE_MIN = W.WHOLE_MIN
TUNE_MIN = W.TUNE_MINUTES
TEST_MIN = W.TEST_MINUTES
TUNE_STARTS = Z.TUNE_STARTS
TEST_STARTS = Z.TEST_STARTS
WHOLE_STARTS = W.WHOLE_STARTS
TUNE_OFF = OLD_MIN
TEST_OFF = OLD_MIN + TUNE_MIN
WHOLE_OFF = 0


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


def setup_counts_str(d):
    if not d:
        return "-"
    keys = list(SETUPS) + ["four_eight_sixteen"]
    parts = []
    for k in keys:
        v = d.get(k, 0)
        if v:
            parts.append(f"{k} {v}")
    return ", ".join(parts) if parts else "-"


def bias_at(entry_min, slice_offset, daily):
    gm = int(entry_min) + int(slice_offset)
    day = gm // 1440
    if day < 0 or day >= len(daily["has_bias"]):
        return False
    return bool(daily["has_bias"][day]) and bool(daily["bias"][day])


def keeper_candidates(arr, cost_rt, coin):
    C = arr["C"].tolist(); O = arr["O"].tolist(); V = arr["valid"].tolist()
    n = len(C)
    rows = []
    for i in range(KEEPER_WIN, n):
        if not V[i] or not V[i - KEEPER_WIN]:
            continue
        prev = C[i - KEEPER_WIN]
        cur = C[i]
        if prev <= 0 or cur < prev * (1.0 + KEEPER_MOVE) - 1e-12:
            continue
        add = i + 1
        if add >= n or not V[add] or O[add] <= 0:
            continue
        rows.append({"signal_no": len(rows) + 1, "signal_bar": int(i),
                     "watch_bar": int(i), "watch_price": float(cur)})
    pm = G.push_table(rows, arr, cost_rt, [PUSH_USD], [WAIT_MIN], None)
    out = []
    for e in pm[(PUSH_USD, WAIT_MIN)]:
        out.append({"setup": "keeper", "signal_min": int(e["signal_bar"]),
                    "entry_min": int(e["entry_bar"]), "entry_px": float(e["entry_px"]),
                    "push_ts_s": float(e.get("push_ts_s", e["entry_bar"] * 60.0)),
                    "signal_no": int(e.get("signal_no", 0))})
    return out, {"raw_watch_rows": len(rows), "push_entries": len(out)}


def resistance_candidates(arr, cost_rt, coin):
    bars15 = W.resample(arr, 15)
    trades, funnel = R.run_resistance(bars15, cost_rt, coin)
    starts15 = bars15["start_min"]; H15 = bars15["H"]
    n1 = len(arr["C"]); H1 = arr["H"]; valid1 = arr["valid"]
    out = []
    for t in trades:
        ret_i = int(t["trigger_bar"]); ent_i = int(t["entry_bar"])
        s15 = int(starts15[ent_i]); rh = float(H15[ret_i])
        j = None
        for k in range(s15, min(s15 + 15, n1)):
            if valid1[k] and H1[k] >= rh - EPS:
                j = k
                break
        if j is None:
            for k in range(s15, min(s15 + 15, n1)):
                if valid1[k]:
                    j = k
                    break
        if j is None:
            continue
        out.append({"setup": "resistance", "signal_min": int(starts15[ret_i]),
                    "entry_min": int(j), "entry_px": float(t["entry_px"])})
    return out, {"tested_entries": len(trades), "mapped_entries": len(out),
                 "flips": funnel.get("flips"), "retests": funnel.get("retests")}


def johnwick_candidates(arr, slice_offset, offs, daily_whole, cost_rt, coin):
    bars5 = W.resample(arr, 5)
    ctx = T.make_ctx(bars5, slice_offset, offs, daily_whole)
    flags = T.jw_flags(bars5, 3)
    starts5 = bars5["start_min"]
    n1 = len(arr["C"]); H1 = arr["H"]; valid1 = arr["valid"]
    Hl = bars5["H"].tolist(); Ll = bars5["L"].tolist()
    Cl = bars5["C"].tolist(); Ol = bars5["O"].tolist()
    bias = ctx["bias_long"]; has = ctx["has_bias"]
    ud = ctx["utc_day"]; et = ctx["et_day"]
    nb = len(Hl)
    out = []
    setup = None
    for i in range(nb):
        if setup is not None:
            if int(ud[i]) != setup["ud"] or int(et[i]) != setup["et"]:
                setup = None
                continue
            if Hl[i] > setup["high"] + EPS:
                s5 = int(starts5[i])
                entry_px = max(Ol[i], setup["high"])
                j = None
                for k in range(s5, min(s5 + 5, n1)):
                    if valid1[k] and H1[k] > setup["high"] + EPS:
                        j = k
                        break
                if j is None:
                    for k in range(s5, min(s5 + 5, n1)):
                        if valid1[k]:
                            j = k
                            break
                if j is not None:
                    out.append({"setup": "johnwick",
                                "signal_min": int(starts5[setup["jw_bar"]]),
                                "entry_min": int(j), "entry_px": float(entry_px)})
                setup = None
                continue
            if Cl[i] < setup["low"] - EPS:
                setup = None
                continue
            continue
        if bool(flags[i]) and bool(has[i]) and bool(bias[i]):
            setup = {"jw_bar": i, "high": Hl[i], "low": Ll[i],
                     "ud": int(ud[i]), "et": int(et[i])}
    return out, {"jw_candles": int(flags.sum()), "bias_long_at_jw": int((flags & has & bias).sum()),
                 "mapped_entries": len(out)}


def ib_candidates(arr, slice_offset, offs, avg20, has20):
    bars1m = W.resample(arr, 1)
    ctx = IB.time_ctx(bars1m, slice_offset, offs)
    ib = IB.build_ib(bars1m, ctx)
    H = bars1m["H"].tolist(); L = bars1m["L"].tolist()
    C = bars1m["C"].tolist(); O = bars1m["O"].tolist()
    starts = bars1m["start_min"]
    nb = len(H)
    lm = ctx["local_mod"]; et = ctx["et_day"]
    day_set = set(int(x) for x in et)
    ib_days = sorted(d for d in ib if d in day_set)
    filt = {"ib_days": len(ib_days), "days_skipped_wide": 0, "days_skipped_no_range": 0}
    eligible = set()
    for d in ib_days:
        if d < 0 or d >= len(has20) or not bool(has20[d]) or not np.isfinite(avg20[d]):
            filt["days_skipped_no_range"] += 1
            continue
        if ib[d]["width"] > float(avg20[d]) + EPS:
            filt["days_skipped_wide"] += 1
            continue
        eligible.add(d)
    filt["eligible_days"] = len(eligible)
    breakdown_days = set(); retest_days = set(); entry_days = set()
    out = []
    cur_day = None; st = None; day_used = None
    for i in range(nb):
        d = int(et[i]); m = int(lm[i])
        o = O[i]; h = H[i]; l = L[i]; c = C[i]
        if d != cur_day:
            cur_day = d; st = None; day_used = None
        if d not in eligible or day_used == d or m < IB.BREAKDOWN_AFTER:
            continue
        ib_low = ib[d]["low"]
        if st is None:
            st = {"phase": "seek", "leg_low": None, "stall_count": 0,
                  "stall_wicks": [], "breakdown_bar": None}
        phase = st["phase"]
        if phase == "seek":
            if c < ib_low - EPS:
                st["phase"] = "steam_wait"; st["leg_low"] = l
                st["breakdown_bar"] = i; st["stall_count"] = 0; st["stall_wicks"] = []
                breakdown_days.add(d)
            continue
        if phase == "steam_wait":
            if l < st["leg_low"] - EPS:
                st["leg_low"] = l; st["stall_count"] = 0; st["stall_wicks"] = []
            else:
                body = abs(c - o); lower = min(o, c) - l
                wick_ok = (lower > EPS) and (lower >= IB.WICK_BODY * body - EPS)
                st["stall_count"] += 1; st["stall_wicks"].append(bool(wick_ok))
                if st["stall_count"] >= 2:
                    pair = st["stall_wicks"][-2:]
                    if pair[0] or pair[1]:
                        st["phase"] = "back_wait"; st["steam_bar"] = i
                    else:
                        day_used = d; st = None; continue
            continue
        if phase == "back_wait":
            if l < st["leg_low"] - EPS:
                st["leg_low"] = l; st["stall_count"] = 0; st["stall_wicks"] = []
                st["phase"] = "steam_wait"; continue
            if c > ib_low + EPS:
                st["back_bar"] = i; st["phase"] = "retest_wait"
            continue
        if phase == "retest_wait":
            if c < ib_low - EPS:
                day_used = d; st = None; continue
            if (l <= ib_low * (1.0 + IB.RETEST_TOL) + EPS
                    and l >= ib_low * (1.0 - IB.RETEST_TOL) - EPS
                    and c > ib_low + EPS):
                st["retest_bar"] = i; st["retest_high"] = h
                st["leg_low"] = min(st["leg_low"], l)
                st["phase"] = "entry_wait"; retest_days.add(d)
            else:
                st["leg_low"] = min(st["leg_low"], l)
            continue
        if phase == "entry_wait":
            if c < ib_low - EPS:
                day_used = d; st = None; continue
            if h > st["retest_high"] + EPS:
                entry_px = max(o, st["retest_high"])
                out.append({"setup": "ib", "signal_min": int(starts[st["retest_bar"]]),
                            "entry_min": int(starts[i]), "entry_px": float(entry_px)})
                entry_days.add(d); day_used = d; st = None; continue
            st["leg_low"] = min(st["leg_low"], l)
            continue
    filt.update({"breakdown_days": len(breakdown_days), "retest_days": len(retest_days),
                 "entry_days": len(entry_days), "raw_entries": len(out)})
    return out, filt


def shared_exit_trade(arr, cand, cost_rt, coin):
    H = arr["H"]; L = arr["L"]; C = arr["C"]; V = arr["V"]; VALID = arr["valid"]
    n = len(C)
    eb = int(cand["entry_min"]); entry_px = float(cand["entry_px"])
    if eb < 0 or eb >= n or entry_px <= 0:
        return None
    idx0 = eb + 1
    idx1 = min(idx0 + HOLD_MIN, n)
    if idx1 <= idx0:
        return None
    hh = H[idx0:idx1]; ll = L[idx0:idx1]; cc = C[idx0:idx1]
    vv = VALID[idx0:idx1]
    if not vv.any():
        return None
    cap = int(np.flatnonzero(vv)[-1])
    stop_px = entry_px * (1.0 - STOP_PCT)
    goal_px = entry_px * (1.0 + TARGET_PCT)
    hs = (ll <= stop_px + EPS) & vv
    hg = (hh >= goal_px - EPS) & vv
    INF = 10 ** 9
    si = int(np.argmax(hs)) if hs.any() else INF
    gi = int(np.argmax(hg)) if hg.any() else INF
    if si <= cap and si <= gi:
        off = si; ex_px = stop_px; outcome = "stop"
    elif gi <= cap and gi < si:
        off = gi; ex_px = goal_px; outcome = "goal"
    else:
        off = cap; ex_px = float(cc[cap]); outcome = "time"
    if not np.isfinite(ex_px) or ex_px <= 0:
        return None
    xb = idx0 + off
    lowest = float(np.min(ll[:off + 1][vv[:off + 1]])) if vv[:off + 1].any() else ex_px
    ebh = float(H[eb]); ebv = float(V[eb]) if np.isfinite(V[eb]) and V[eb] > 0 else 0.0
    xbv = float(V[xb]) if np.isfinite(V[xb]) and V[xb] > 0 else 0.0
    qty = ORDER_USD / entry_px
    fit_e = min(qty, ebv); ex_e = max(0.0, qty - fit_e)
    entry_fill = (fit_e * entry_px + ex_e * ebh) / qty
    fit_x = min(qty, xbv); ex_x = max(0.0, qty - fit_x)
    exit_fill = (fit_x * ex_px + ex_x * float(L[xb])) / qty
    gross = exit_fill / entry_fill - 1.0
    net_d = (gross - cost_rt) * 100.0
    net_base = (ex_px / entry_px - 1.0 - cost_rt) * 100.0
    hi_after = float(np.max(H[eb:xb + 1]))
    mfe = (hi_after / entry_px - 1.0) * 100.0
    worst_g = min(gross, lowest / entry_px - 1.0)
    worst_base = (worst_g - cost_rt) * 100.0
    worst_d = worst_base + min(0.0, net_d - net_base)
    pnl = ORDER_USD * net_d / 100.0
    worst_usd = ORDER_USD * min(0.0, worst_d) / 100.0
    return {
        "coin": coin, "setup": cand["setup"], "signal_min": int(cand["signal_min"]),
        "push_ts_s": float(cand.get("push_ts_s", eb * 60.0)),
        "signal_no": int(cand.get("signal_no", 0)),
        "cross_min": int(cand["signal_min"]), "entry_min": eb, "entry_bar": eb,
        "exit_min": xb, "exit_bar": xb, "entry_px": round(entry_px, 8),
        "exit_px": round(ex_px, 8), "stop_px": round(stop_px, 8),
        "goal_px": round(goal_px, 8), "outcome": outcome, "net_d": float(net_d),
        "worst_d": float(worst_d), "pnl_usd": float(pnl), "worst_usd": float(worst_usd),
        "max_favorable_pct": float(mfe), "hold_min": int(xb - eb),
        "hold_bars": int(xb - eb),
        "depth": {"entry_excess_frac": round(ex_e / qty, 4) if qty else 0.0,
                  "exit_excess_frac": round(ex_x / qty, 4) if qty else 0.0,
                  "drag_pct": round(net_d - net_base, 6)},
    }


def build_segment(arr, slice_offset, daily_whole, avg20, has20, offs, cost_rt, coin):
    kc, kf = keeper_candidates(arr, cost_rt, coin)
    rc, rf = resistance_candidates(arr, cost_rt, coin)
    jc, jf = johnwick_candidates(arr, slice_offset, offs, daily_whole, cost_rt, coin)
    ic, ibf = ib_candidates(arr, slice_offset, offs, avg20, has20)
    cand_by = {"keeper": kc, "resistance": rc, "johnwick": jc, "ib": ic}
    allc = kc + rc + jc + ic
    shared = []
    for c in allc:
        tr = shared_exit_trade(arr, c, cost_rt, coin)
        if tr is not None:
            shared.append(tr)
    signal_sets = {s: sorted(set(int(c["signal_min"]) for c in cand_by[s])) for s in SETUPS}
    bars15 = W.resample(arr, 15)
    d_trades = W.run_rule(bars15, "sma", cost_rt, coin)
    for t in d_trades:
        t["signal_min"] = int(t["cross_min"])
        t["setup"] = "four_eight_sixteen"
    return {
        "coin": coin, "raw_by_setup": {s: len(cand_by[s]) for s in SETUPS},
        "shared": shared, "d_trades": d_trades, "signals": signal_sets,
        "agreement_clusters_2": count_clusters(signal_sets, 2),
        "agreement_clusters_4": count_clusters(signal_sets, 4),
        "funnels": {"keeper": kf, "resistance": rf, "johnwick": jf, "ib": ibf},
    }


def count_clusters(signal_sets, n_types):
    events = sorted(set((int(s), typ) for typ in SETUPS for s in signal_sets[typ]))
    i = 0; count = 0
    while i < len(events):
        start = events[i][0]; types = set(); j = i
        while j < len(events) and events[j][0] <= start + AGREE_MIN:
            types.add(events[j][1]); j += 1
        if len(types) >= n_types:
            count += 1; i = j
        else:
            i += 1
    return count


def agree_ok(t, n_types, signal_sets):
    own = t["setup"]; own_s = int(t["signal_min"]); entry = int(t["entry_min"])
    if own_s > entry:
        return False
    if n_types <= 1:
        return True
    starts_c = [own_s]
    for s in SETUPS:
        lst = signal_sets[s]
        lo = bisect.bisect_left(lst, own_s - AGREE_MIN)
        hi = bisect.bisect_right(lst, own_s)
        for x in lst[lo:hi]:
            if x <= entry:
                starts_c.append(int(x))
    starts_c = sorted(set(starts_c))
    for L in starts_c:
        Rr = L + AGREE_MIN
        types = set()
        for s in SETUPS:
            lst = signal_sets[s]
            hi = bisect.bisect_right(lst, min(Rr, entry)) - 1
            if hi >= 0 and lst[hi] >= L:
                types.add(s)
        if own in types and len(types) >= n_types:
            return True
    return False


def select_shared(trades, start_min, filter_fn):
    ts = [t for t in trades if int(t["signal_min"]) >= start_min and filter_fn(t)]
    ts.sort(key=lambda t: (int(t["entry_min"]), PRIORITY[t["setup"]],
                           float(t.get("push_ts_s", int(t["entry_min"]) * 60.0)),
                           int(t.get("signal_no", 0)), int(t["signal_min"])))
    out = []
    last_exit = -1
    for t in ts:
        if int(t["entry_min"]) < last_exit:
            continue
        out.append(t)
        last_exit = int(t["exit_min"])
    return out


def full_stats_seq(seq):
    bal = START_BAL; worst = START_BAL
    wins = []; losses = []; outcomes = collections.Counter(); by = collections.Counter()
    holds = []
    for t in seq:
        wm = bal + t["worst_usd"]
        worst = min(worst, wm)
        nb = bal + t["pnl_usd"]
        worst = min(worst, nb)
        bal = nb
        (wins if t["net_d"] > 0 else losses).append(t["net_d"])
        outcomes[t["outcome"]] += 1
        by[t["setup"]] += 1
        holds.append(t.get("hold_min", 0))
    return {
        "trades": len(seq), "wins": len(wins), "losses": len(losses),
        "win_rate_pct": round(100.0 * len(wins) / len(seq), 2) if seq else None,
        "avg_win_pct": round(float(np.mean(wins)), 4) if wins else None,
        "avg_loss_pct": round(float(np.mean(losses)), 4) if losses else None,
        "best_trade_pct": round(max((t["net_d"] for t in seq), default=0.0), 4) if seq else None,
        "worst_trade_pct": round(min((t["net_d"] for t in seq), default=0.0), 4) if seq else None,
        "net_usd": round(sum(t["pnl_usd"] for t in seq), 2),
        "worst_balance": round(worst, 2),
        "outcomes": dict(outcomes), "trades_by_setup": dict(by),
        "avg_hold_min": round(float(np.mean(holds)), 2) if holds else None,
    }


def walk_single(seq, sm, period_min):
    if not seq:
        return {"start_day": None, "pass": False, "result": "FAIL_no_trades", "days": None,
                "floor_touch": None, "trades_executed": 0, "worst_balance": START_BAL,
                "final_balance": START_BAL}
    bal = START_BAL; worst = START_BAL; outcome = None
    end_min = period_min; floor = None; n_done = 0
    for t in seq:
        wm = bal + t["worst_usd"]
        worst = min(worst, wm)
        if wm <= FLOOR_BAL + 1e-9:
            outcome = "FAIL_floor"; end_min = int(t["exit_min"])
            floor = {"at": "open_mark", "entry_minute": int(t["entry_min"]),
                     "worst_mark_usd": round(wm, 2)}
            n_done += 1; break
        nb = bal + t["pnl_usd"]; n_done += 1
        if nb <= FLOOR_BAL + 1e-9:
            outcome = "FAIL_floor"; end_min = int(t["exit_min"])
            floor = {"at": "close", "entry_minute": int(t["entry_min"]),
                     "exit_minute": int(t["exit_min"]), "balance_after": round(nb, 2)}
            break
        bal = nb; worst = min(worst, nb)
        if bal >= TARGET_BAL - 1e-9:
            outcome = "PASS"; end_min = int(t["exit_min"]); break
    else:
        outcome = "FAIL_no_target"
    days = round((end_min - sm) / 1440.0, 4) if outcome in ("PASS", "FAIL_floor") else None
    return {"start_day": None, "pass": outcome == "PASS", "result": outcome, "days": days,
            "floor_touch": floor, "trades_executed": n_done,
            "worst_balance": round(worst, 2), "final_balance": round(bal, 2)}


def summarize_starts(rows):
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    return {
        "starts": len(rows), "passes": len(passes),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
        "no_trades": sum(1 for r in rows if r["result"] == "FAIL_no_trades"),
    }


def metrics_shared(trades, starts, period_min, filter_fn):
    def seq_for(sm):
        return select_shared(trades, sm, filter_fn)
    full = full_stats_seq(seq_for(0))
    rows = []
    for s in starts:
        sm = int(s) * 1440
        w = walk_single(seq_for(sm), sm, period_min)
        w["start_day"] = int(s)
        rows.append(w)
    st = summarize_starts(rows)
    out = dict(full); out.update(st)
    return out


def combined_walk(trades, sm, period_min, stop=True):
    if not trades:
        return {"pass": False, "result": "FAIL_no_trades", "days": None,
                "floor_touch": None, "worst_balance": START_BAL,
                "final_balance": START_BAL, "minute": None}
    ev = {}
    for ti, t in enumerate(trades):
        em = int(t["entry_min"]); xm = int(t["exit_min"])
        d = ev.setdefault(em, {"entries": [], "exits": [], "instant": []})
        if em == xm:
            d["instant"].append(ti)
        else:
            d["entries"].append(ti)
            ev.setdefault(xm, {"entries": [], "exits": [], "instant": []})["exits"].append(ti)
    open_marks = {}
    bal = START_BAL; worst = START_BAL; outcome = None; end_min = None; floor = None
    for tm in sorted(ev):
        d = ev[tm]
        for ti in d["exits"]:
            if ti not in open_marks:
                continue
            t = trades[ti]
            bal += t["pnl_usd"]
            del open_marks[ti]
            mark = bal + sum(open_marks.values())
            worst = min(worst, mark, bal)
            if stop and bal <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; end_min = tm
                floor = {"at": "close", "exit_minute": tm, "balance_after": round(bal, 2)}
                break
            if stop and bal >= TARGET_BAL - 1e-9:
                outcome = "PASS"; end_min = tm; break
        if stop and outcome is not None:
            break
        for ti in d["instant"]:
            t = trades[ti]
            mark = bal + min(0.0, float(t["worst_usd"]))
            worst = min(worst, mark)
            if stop and mark <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; end_min = tm
                floor = {"at": "open_mark", "entry_minute": tm, "worst_mark_usd": round(mark, 2)}
                break
            bal += t["pnl_usd"]
            worst = min(worst, bal)
            if stop and bal <= FLOOR_BAL + 1e-9:
                outcome = "FAIL_floor"; end_min = tm
                floor = {"at": "close", "exit_minute": tm, "balance_after": round(bal, 2)}
                break
            if stop and bal >= TARGET_BAL - 1e-9:
                outcome = "PASS"; end_min = tm; break
        if stop and outcome is not None:
            break
        for ti in d["entries"]:
            t = trades[ti]
            open_marks[ti] = min(0.0, float(t["worst_usd"]))
        mark = bal + sum(open_marks.values())
        worst = min(worst, mark)
        if stop and mark <= FLOOR_BAL + 1e-9:
            outcome = "FAIL_floor"; end_min = tm
            floor = {"at": "open_mark", "entry_minute": tm, "worst_mark_usd": round(mark, 2)}
            break
    if outcome is None:
        if stop:
            outcome = "FAIL_no_target"; end_min = None
        else:
            outcome = "DONE"
    days = (round((end_min - sm) / 1440.0, 4)
            if (stop and outcome in ("PASS", "FAIL_floor") and end_min is not None) else None)
    return {"pass": outcome == "PASS", "result": outcome, "days": days,
            "floor_touch": floor, "worst_balance": round(worst, 2),
            "final_balance": round(bal, 2), "minute": end_min}


def metrics_row5(shared, d_trades, starts, period_min, row1_filter):
    def seq1(sm):
        return select_shared(shared, sm, row1_filter)

    def seqd(sm):
        return W.seq_trades(d_trades, sm)

    alltr = seq1(0) + seqd(0)
    bal = START_BAL; wins = []; losses = []; outcomes = collections.Counter(); by = collections.Counter()
    holds = []
    for t in alltr:
        (wins if t["net_d"] > 0 else losses).append(t["net_d"])
        outcomes[t["outcome"]] += 1
        by[t["setup"]] += 1
        holds.append(t.get("hold_min", 0))
    wf = combined_walk(alltr, 0, period_min, stop=False)
    rows = []
    for s in starts:
        sm = int(s) * 1440
        tr = seq1(sm) + seqd(sm)
        w = combined_walk(tr, sm, period_min, stop=True)
        w["start_day"] = int(s)
        w["trades_executed"] = len(tr)
        rows.append(w)
    st = summarize_starts(rows)
    return {
        "trades": len(alltr), "wins": len(wins), "losses": len(losses),
        "win_rate_pct": round(100.0 * len(wins) / len(alltr), 2) if alltr else None,
        "avg_win_pct": round(float(np.mean(wins)), 4) if wins else None,
        "avg_loss_pct": round(float(np.mean(losses)), 4) if losses else None,
        "best_trade_pct": round(max((t["net_d"] for t in alltr), default=0.0), 4) if alltr else None,
        "worst_trade_pct": round(min((t["net_d"] for t in alltr), default=0.0), 4) if alltr else None,
        "net_usd": round(sum(t["pnl_usd"] for t in alltr), 2),
        "worst_balance": wf["worst_balance"], "outcomes": dict(outcomes),
        "trades_by_setup": dict(by),
        "avg_hold_min": round(float(np.mean(holds)), 2) if holds else None,
        **st,
    }


def metrics_d_alone(trades, starts, period_min):
    full = W.full_stats(trades, 0)
    st = W.eval_starts(trades, starts, period_min)
    st.pop("per_start", None)
    out = dict(full); out.update(st)
    out["win_rate_pct"] = (round(100.0 * full["wins"] / full["trades"], 2)
                           if full.get("trades") else None)
    out["trades_by_setup"] = {"four_eight_sixteen": full.get("trades", 0)}
    out["avg_hold_min"] = round(60.0 * full["avg_hold_hours"], 2) if full.get("avg_hold_hours") is not None else None
    return out


def evaluate_segment(seg, starts, period_min, slice_offset, daily_whole):
    shared = seg["shared"]; d = seg["d_trades"]; signals = seg["signals"]
    f1 = lambda t: True
    f2 = lambda t: bias_at(t["entry_min"], slice_offset, daily_whole)
    f3 = lambda t: agree_ok(t, 2, signals)
    f4 = lambda t: agree_ok(t, 4, signals)
    rows = {
        "1": metrics_shared(shared, starts, period_min, f1),
        "2": metrics_shared(shared, starts, period_min, f2),
        "3": metrics_shared(shared, starts, period_min, f3),
        "4": metrics_shared(shared, starts, period_min, f4),
        "5": metrics_row5(shared, d, starts, period_min, f1),
    }
    for k in rows:
        rows[k]["row_label"] = ROW_LABELS[k]
    bases = {
        "single_keeper": metrics_shared(shared, starts, period_min,
                                        lambda t: t["setup"] == "keeper"),
        "single_resistance": metrics_shared(shared, starts, period_min,
                                            lambda t: t["setup"] == "resistance"),
        "single_johnwick": metrics_shared(shared, starts, period_min,
                                          lambda t: t["setup"] == "johnwick"),
        "single_ib": metrics_shared(shared, starts, period_min,
                                    lambda t: t["setup"] == "ib"),
        "four_eight_sixteen": metrics_d_alone(d, starts, period_min),
    }
    for k in bases:
        bases[k]["row_label"] = BASE_LABELS[k]
    elig3 = sum(1 for t in shared if f3(t))
    elig4 = sum(1 for t in shared if f4(t))
    diag = {
        "raw_candidates": seg["raw_by_setup"],
        "shared_trades_ready": len(shared),
        "shared_ready_by_setup": dict(collections.Counter(t["setup"] for t in shared)),
        "signal_counts": {s: len(signals[s]) for s in SETUPS},
        "agreement_clusters_2": seg["agreement_clusters_2"],
        "agreement_clusters_4": seg["agreement_clusters_4"],
        "row3_eligible_trades": elig3,
        "row4_eligible_trades": elig4,
        "four_eight_sixteen_trades": len(d),
        "funnels": seg["funnels"],
    }
    return rows, bases, diag


def rank_key(r):
    return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])


def eval_row_by_id(seg, rid, starts, period_min, slice_offset, daily_whole):
    shared = seg["shared"]; d = seg["d_trades"]; signals = seg["signals"]
    if rid == "1":
        m = metrics_shared(shared, starts, period_min, lambda t: True)
    elif rid == "2":
        m = metrics_shared(shared, starts, period_min,
                           lambda t: bias_at(t["entry_min"], slice_offset, daily_whole))
    elif rid == "3":
        m = metrics_shared(shared, starts, period_min, lambda t: agree_ok(t, 2, signals))
    elif rid == "4":
        m = metrics_shared(shared, starts, period_min, lambda t: agree_ok(t, 4, signals))
    elif rid == "5":
        m = metrics_row5(shared, d, starts, period_min, lambda t: True)
    else:
        raise ValueError(rid)
    m["row_label"] = ROW_LABELS[rid]
    return m


def metric_cells(m):
    wr = m.get("win_rate_pct")
    if wr is None and m.get("trades"):
        wr = round(100.0 * m["wins"] / m["trades"], 2)
    return (f"{m.get('trades', 0)} | {pct_str(wr, 1)} | {fmt_opt(m.get('avg_win_pct'))} | "
            f"{fmt_opt(m.get('avg_loss_pct'))} | {m.get('passes', 0)}/{m.get('starts', 0)} | "
            f"{G.fmt_days(m.get('median_days'))} | {usd(m.get('net_usd'))} | "
            f"{usd(m.get('worst_balance'))} | {m.get('floor_touches', 0)} | "
            f"{setup_counts_str(m.get('trades_by_setup'))}")


def table_header():
    return ("| Row | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | "
            "Worst balance | Floor touches | Trades by setup |\n"
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print("CHOICES BEFORE THE RUN:", flush=True)
    print("  Entries a-e exactly as tested (keeper fast; resistance flip 15m; John Wick daily50 5m 3x wick; "
          "4/8/16 SMA 15m own exit; Initial Balance 1m breakdown-steam-back-retest).", flush=True)
    print("  Shared exit rows 1-4 and single baselines: goal +1.5%, stop -1.0%, hold 180m; exits scan next 180 "
          "1m bars; stop first on tie; timeout at close of last valid bar; full $1,000 slot, own spread/depth; "
          "one position, no swap; next entry at or after last exit minute (same-bar re-entry allowed as keeper path); "
          "start needs setup signal minute >= start.", flush=True)
    print("  Row 2 adds daily 50-day filter at entry. Rows 3/4 require 2+/all 4 setups with setup signals within "
          "60m of each other (all signals <= entry minute). Row 5 runs row 1 + 4/8/16 own stream beside it; "
          "full slot each, overlap allowed; worst checks realised plus open worst marks (conservative).", flush=True)
    print("  ZEC tune 56d (12 starts), test 37.0625d (8 starts), whole year 356.0625d (72 starts); daily/IB "
          "history from whole tape. Best row 1-5 picked on tune; runs on 13 coins whole year. Keeper same tape.", flush=True)

    spreads = M.load_spread()
    assert W.FRESH_ZEC.exists() and W.FRESH_ALL.exists() and W.OLD_TAPE.exists()
    zf = np.load(str(W.FRESH_ZEC))
    zo = np.load(str(W.OLD_TAPE))
    assert int(zf["ZECUSD_C"].shape[0]) == FRESH_MIN
    assert int(zo["ZECUSD_C"].shape[0]) == OLD_MIN
    zec_fresh = Z.load_slice(zf, "ZECUSD", 0, FRESH_MIN)
    zec_old = M.load_coin_slice(zo, "ZECUSD", 0, 263)
    zec_whole = W.join_arr(zec_old, zec_fresh)
    assert len(zec_whole["C"]) == WHOLE_MIN
    zec_tune = Z.load_slice(zf, "ZECUSD", 0, TUNE_MIN)
    zec_test = Z.load_slice(zf, "ZECUSD", TUNE_MIN, FRESH_MIN)
    cost_zec = spreads["ZECUSD"]["cost_rt"]
    daily_zec = T.build_daily(zec_whole)
    avg20_zec, has20_zec = IB.daily_range20(zec_whole)
    nd_zec = len(avg20_zec)
    offs_zec = T.ny_offsets(nd_zec)

    segs = {
        "tune": {"arr": zec_tune, "off": TUNE_OFF, "starts": TUNE_STARTS, "period": TUNE_MIN},
        "test": {"arr": zec_test, "off": TEST_OFF, "starts": TEST_STARTS, "period": TEST_MIN},
        "whole": {"arr": zec_whole, "off": WHOLE_OFF, "starts": WHOLE_STARTS, "period": WHOLE_MIN},
    }
    zec_out = {}
    for name, sd in segs.items():
        ts = time.time()
        seg = build_segment(sd["arr"], sd["off"], daily_zec, avg20_zec, has20_zec,
                            offs_zec, cost_zec, "ZECUSD")
        rows, bases, diag = evaluate_segment(seg, sd["starts"], sd["period"], sd["off"], daily_zec)
        keep = W.keeper_summary(sd["arr"], cost_zec, sd["starts"])
        zec_out[name] = {"rows": rows, "baselines": bases, "keeper": keep, "diag": diag}
        print(f"\nZEC {name}: raw {diag['raw_candidates']} shared {diag['shared_trades_ready']} "
              f"d4816 {diag['four_eight_sixteen_trades']} clusters2={diag['agreement_clusters_2']} "
              f"clusters4={diag['agreement_clusters_4']} ({time.time()-ts:.1f}s)", flush=True)
        print(f"  KEEPER {keep['passes']}/{keep['starts']} net={keep['net_usd']} tr={keep['trades']} "
              f"floor={keep['floor_touches']} worst={keep['worst_balance']} med={keep['median_days']}", flush=True)
        for rid in ("1", "2", "3", "4", "5"):
            m = rows[rid]
            print(f"  ROW {rid}: trades={m['trades']} wr={m['win_rate_pct']} aw={m['avg_win_pct']} "
                  f"al={m['avg_loss_pct']} passes={m['passes']}/{m['starts']} net={m['net_usd']} "
                  f"worst={m['worst_balance']} floor={m['floor_touches']} med={m['median_days']} "
                  f"by={m['trades_by_setup']}", flush=True)
        for bk in ("single_keeper", "single_resistance", "single_johnwick", "single_ib", "four_eight_sixteen"):
            m = bases[bk]
            print(f"    BASE {bk:18s}: trades={m.get('trades')} wr={m.get('win_rate_pct')} "
                  f"passes={m.get('passes')}/{m.get('starts')} net={m.get('net_usd')} "
                  f"floor={m.get('floor_touches')}", flush=True)

    keep_test = zec_out["test"]["keeper"]
    assert keep_test["passes"] == 3 and abs(keep_test["net_usd"] - 598.17) < 0.01, keep_test
    assert keep_test["trades"] == 276 and keep_test["floor_touches"] == 5, keep_test
    keep_whole = zec_out["whole"]["keeper"]
    assert keep_whole["passes"] == 35 and abs(keep_whole["net_usd"] - 1684.86) < 0.01, keep_whole
    for _nm in ("tune", "test", "whole"):
        _sk = zec_out[_nm]["baselines"]["single_keeper"]
        _kp = zec_out[_nm]["keeper"]
        assert _sk["trades"] == _kp["trades"], (_nm, "single keeper trades", _sk["trades"], _kp["trades"])
        assert _sk["passes"] == _kp["passes"], (_nm, "single keeper passes", _sk["passes"], _kp["passes"])
        assert abs(_sk["net_usd"] - _kp["net_usd"]) < 0.01, (_nm, "single keeper net", _sk["net_usd"], _kp["net_usd"])
        assert _sk["floor_touches"] == _kp["floor_touches"], (_nm, "single keeper floor", _sk["floor_touches"], _kp["floor_touches"])
    print("single_keeper baseline matches keeper on tune/test/whole: OK", flush=True)

    tune_rows = zec_out["tune"]["rows"]
    best_rid = max(("1", "2", "3", "4", "5"),
                   key=lambda rid: (rank_key(tune_rows[rid]), -int(rid)))
    print(f"\nBEST ROW on ZEC tune: row {best_rid} {ROW_LABELS[best_rid]}", flush=True)

    # 13 coins whole year with the best row
    zfa = np.load(str(W.FRESH_ALL))
    assert int(zfa["ZECUSD_C"].shape[0]) == FRESH_MIN
    zec_all_chk = Z.load_slice(zfa, "ZECUSD", 0, FRESH_MIN)
    assert np.array_equal(zec_all_chk["valid"], zec_fresh["valid"])
    assert np.array_equal(zec_all_chk["C"], zec_fresh["C"])
    coins_out = []
    for c in COINS:
        tc = time.time()
        if c == "ZECUSD":
            arr = zec_whole; daily = daily_zec; avg20 = avg20_zec; has20 = has20_zec
            offs = offs_zec; cost = cost_zec
            m = dict(zec_out["whole"]["rows"][best_rid])
            keep = keep_whole
            diag = zec_out["whole"]["diag"]
        else:
            fresh = Z.load_slice(zfa, c, 0, FRESH_MIN)
            old = M.load_coin_slice(zo, c, 0, 263)
            arr = W.join_arr(old, fresh)
            assert len(arr["C"]) == WHOLE_MIN, (c, len(arr["C"]))
            cost = spreads[c]["cost_rt"]
            daily = T.build_daily(arr)
            avg20, has20 = IB.daily_range20(arr)
            offs = T.ny_offsets(len(avg20))
            seg = build_segment(arr, 0, daily, avg20, has20, offs, cost, c)
            m = eval_row_by_id(seg, best_rid, WHOLE_STARTS, WHOLE_MIN, 0, daily)
            keep = W.keeper_summary(arr, cost, WHOLE_STARTS)
            diag = {"raw_candidates": seg["raw_by_setup"],
                    "shared_trades_ready": len(seg["shared"]),
                    "agreement_clusters_4": seg["agreement_clusters_4"],
                    "four_eight_sixteen_trades": len(seg["d_trades"])}
        m["beats_keeper"] = bool(rank_key(m) > rank_key(keep))
        rec = {
            "coin": c, "spread_rt_pct": spreads[c]["spread_rt_pct"],
            "row": m, "keeper": keep,
            "beats_keeper": m["beats_keeper"],
            "diag": diag,
        }
        coins_out.append(rec)
        print(f"13COIN {c:8s} {best_rid}: {m['trades']:4d} tr wr={m['win_rate_pct']} "
              f"passes={m['passes']:2d}/72 net=${m['net_usd']:8.2f} floor={m['floor_touches']:2d} "
              f"worst=${m['worst_balance']:8.2f} | keeper {keep['passes']:2d}/72 "
              f"net=${keep['net_usd']:8.2f} tr={keep['trades']:4d} floor={keep['floor_touches']:2d} "
              f"beats={m['beats_keeper']} ({time.time()-tc:.1f}s)", flush=True)

    # Row 4 ever fires?
    row4_trades = {k: zec_out[k]["rows"]["4"]["trades"] for k in ("tune", "test", "whole")}
    row4_elig = {k: zec_out[k]["diag"]["row4_eligible_trades"] for k in ("tune", "test", "whole")}
    row4_clusters = {k: zec_out[k]["diag"]["agreement_clusters_4"] for k in ("tune", "test", "whole")}
    row4_fires = any(v > 0 for v in row4_trades.values())
    row4_signals_ever = any(v > 0 for v in row4_clusters.values()) or any(v > 0 for v in row4_elig.values())

    beats_coins = [r["coin"] for r in coins_out if r["beats_keeper"]]
    real_beats = [r["coin"] for r in coins_out
                  if r["beats_keeper"] and r["row"]["net_usd"] > r["keeper"]["net_usd"]
                  and r["row"]["passes"] >= r["keeper"]["passes"]]
    all4_13 = sum(int(r["diag"].get("agreement_clusters_4") or 0) for r in coins_out)
    # Verdict helpers
    best_base_tune = max(zec_out["tune"]["baselines"],
                         key=lambda k: rank_key(zec_out["tune"]["baselines"][k]))
    tune_best_single = zec_out["tune"]["baselines"][best_base_tune]
    best_base_whole = max(zec_out["whole"]["baselines"],
                          key=lambda k: rank_key(zec_out["whole"]["baselines"][k]))
    whole_best_single = zec_out["whole"]["baselines"][best_base_whole]
    tune_win = zec_out["tune"]["rows"][best_rid]
    test_win = zec_out["test"]["rows"][best_rid]
    whole_win = zec_out["whole"]["rows"][best_rid]
    beats_keeper = {
        "tune": rank_key(tune_win) > rank_key(zec_out["tune"]["keeper"]),
        "test": rank_key(test_win) > rank_key(zec_out["test"]["keeper"]),
        "whole": rank_key(whole_win) > rank_key(zec_out["whole"]["keeper"]),
    }
    beats_best_single = {
        "tune": rank_key(tune_win) > rank_key(tune_best_single),
        "test": rank_key(test_win) > rank_key(zec_out["test"]["baselines"][max(
            ("single_keeper", "single_resistance", "single_johnwick", "single_ib", "four_eight_sixteen"),
            key=lambda k: rank_key(zec_out["test"]["baselines"][k]))]),
        "whole": rank_key(whole_win) > rank_key(whole_best_single),
    }
    row1_whole = zec_out["whole"]["rows"]["1"]
    row5_whole = zec_out["whole"]["rows"]["5"]

    doc = {
        "format": "scout_anthony_combo_v1",
        "kind": "anthony_five_entries_combined_contest",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "choices_before_run": {
            "entries": {
                "a_keeper_fast": "+2.5% 1m close move over 24m; watch row at signal close; push $0.10 net above watch price after coin spread within 180m; buy at push price (gap open). Setup signal = signal bar; entry = push bar.",
                "b_resistance_flip": "15m candles; swing high 2 before/2 after; 2+ touches within 0.2% in last 200 candles; level=mean touch; flip close >0.1% above level with prev close <= level; retest low within 0.1% above level and close > level; buy break of retest high (gap open); close below level before retest/entry voids. Setup signal = retest candle start; entry = first 1m bar in 15m break bucket reaching retest high.",
                "c_john_wick": "daily 50-day filter (completed UTC daily closes); 5m JW: body <=35% range, lower wick >=3x body, close below close 5 bars ago, low lowest of 5-candle stretch, close above low; arm; first later 5m bar same UTC day and NY date with high > JW high; buy JW high or gap open; close below JW low voids; expires at day change; no ATR skip because shared exit replaces tested target. Setup signal = JW candle start; entry = first 1m bar in 5m break bucket reaching JW high.",
                "d_4_8_16": "SMA 15m; fresh 4-over-8/16 cross; first pullback candle low <=8x1.001, close>open, close>=8 sets trigger at its high; later break of high; stop=16 at entry bar close; exit on close below current 16; stop first on tie; no goal/time cap. Used only in row 5 with its own exit.",
                "e_initial_balance": "1m; IB 9:30-10:30 ET; skip day if IB width > 20-day avg UTC daily H-L range (whole-tape history); breakdown close < IB low after 10:30 ET; steam-out two candles no new low below leg low with one lower wick >=0.5x body (new low resets; failed pair voids day); back above IB low; retest low within 0.1% of IB low and close above it; buy break of retest high (gap open); close below IB low before retest/entry voids; one setup per ET day. Setup signal = retest candle start; entry = 1m break bar.",
            },
            "shared_exit": "goal +1.5%, stop -1.0%, hold 180 one-minute bars; exits scan next 180 1m bars after entry bar; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread/depth; entry excess at entry bar high, exit excess at exit bar low; positions with no valid exit window skipped.",
            "sequencing": "Rows 1-4 and single baselines: one position at a time, no swap; sort by entry minute, priority a,b,c,e, push timestamp, signal number; next entry must be at or after last exit minute (same-bar re-entry allowed as in the tested keeper path); start takes setups with setup signal minute >= start minute.",
            "row2_filter": "At entry minute, last completed UTC daily close > 50-day simple average; fewer than 50 completed days -> skip.",
            "row3_row4_agreement": "Uses setup signal minutes. Row 3: at least 2 distinct setups including own have setup signals in a 60-minute window containing own signal, all signals at or before entry minute. Row 4: all 4 shared setups a,b,c,e. No lookahead.",
            "row5": "Row 1 plus 4/8/16 own trades running beside it; each sleeve one position at a time and own exit; each trade full $1,000 slot; overlap between sleeves allowed; net sum; worst checks realised balance plus sum of open worst marks (conservative); pass/floor at exits and entry marks.",
            "split": "ZEC tune 2026-09-21->2026-11-16 (56d, 12 starts); test 2026-11-16->2026-12-23 (37.0625d, 8 starts); whole year 2026-01-01->2026-12-23 (356.0625d, 72 starts). Daily/IB history from whole tape. Best row 1-5 picked on tune by passes, net, fewer floor touches, fewer trades (tie -> lower row); runs on all 13 coins whole year.",
            "keeper": "+2.5% 24m 1m close move, $0.10 push, wait 180m, goal +1.5%, stop -1.0%, hold 180m, own spread/depth, same starts.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close"},
        "split": {
            "tune": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-11-16 00:00",
                     "days": 56, "starts": len(TUNE_STARTS)},
            "test": {"from_utc": "2026-11-16 00:00", "to_utc": "2026-12-23 01:30",
                     "days": 37.0625, "starts": len(TEST_STARTS)},
            "whole": {"from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
                      "days": 356.0625, "starts": len(WHOLE_STARTS)},
        },
        "zec": zec_out,
        "best_row_on_tune": best_rid,
        "best_row_label": ROW_LABELS[best_rid],
        "row4": {"trades_by_segment": row4_trades, "eligible_trades_by_segment": row4_elig,
                 "signal_clusters_by_segment": row4_clusters, "ever_fires": row4_fires,
                 "any_all4_signals": row4_signals_ever,
                 "all4_signal_clusters_13coins": all4_13},
        "verdict": {
            "beats_keeper": beats_keeper,
            "beats_best_single": beats_best_single,
            "best_row_on_tune": best_rid,
            "best_single_on_tune": best_base_tune,
            "best_single_on_whole": best_base_whole,
            "row1_whole": {"passes": row1_whole["passes"], "net_usd": row1_whole["net_usd"],
                           "trades": row1_whole["trades"], "floor_touches": row1_whole["floor_touches"]},
            "row5_whole": {"passes": row5_whole["passes"], "net_usd": row5_whole["net_usd"],
                           "trades": row5_whole["trades"], "floor_touches": row5_whole["floor_touches"]},
            "coins_13_beating_keeper": beats_coins,
            "coins_13_beating_keeper_count": len(beats_coins),
            "coins_13_passes_and_net_improve": real_beats,
            "coins_13_passes_and_net_improve_count": len(real_beats),
            "rank_key": "passes, net, fewer floor touches, fewer trades",
        },
        "coins_13": coins_out,
        "models_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"\nbest row {best_rid}; row4 fires={row4_fires}; 13 coins beat keeper {beats_coins}")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def segment_table(doc, seg_name):
    z = doc["zec"][seg_name]
    L = [table_header()]
    A = L.append
    for rid in ("1", "2", "3", "4", "5"):
        m = z["rows"][rid]
        A(f"| {ROW_LABELS[rid]} | {metric_cells(m)} |")
    k = z["keeper"]
    A(f"| Keeper (1m fast rule) | {metric_cells(k)} |")
    for bk in ("single_keeper", "single_resistance", "single_johnwick", "single_ib", "four_eight_sixteen"):
        m = z["baselines"][bk]
        A(f"| Base: {BASE_LABELS[bk]} | {metric_cells(m)} |")
    return L


def build_report(doc):
    L = []; A = L.append
    z = doc["zec"]; v = doc["verdict"]; best = doc["best_row_on_tune"]
    A("# Anthony's five entries combined: rows 1-5 on ZEC, best row on 13 coins (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, "
      "console, Rainforest job or phone push changed. No model file changed.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open "
      "mark and realised close; pass = target before any floor touch; full $1,000 slot; coin's own spread and "
      "own depth (entry excess at entry bar high, exit excess at exit bar low).")
    A("- Fresh tape split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test "
      "2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to "
      "2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day. Tune/test daily 50-day bias and "
      "20-day IB range use whole-tape history; signals and trades run on the slice.")
    A("")
    A("## Choices made before the run")
    A("")
    ch = doc["choices_before_run"]
    for key in ("a_keeper_fast", "b_resistance_flip", "c_john_wick", "d_4_8_16", "e_initial_balance"):
        A(f"- Entry {key}: {ch['entries'][key]}")
    A(f"- Shared exit: {ch['shared_exit']}")
    A(f"- Sequencing: {ch['sequencing']}")
    A(f"- Row 2 filter: {ch['row2_filter']}")
    A(f"- Rows 3 and 4 agreement: {ch['row3_row4_agreement']}")
    A(f"- Row 5: {ch['row5']}")
    A(f"- Split and best-row pick: {ch['split']}")
    A(f"- Keeper: {ch['keeper']}")
    A("- Days shown for passes are median days to pass over passing starts; '-' when no start passed. "
      "Trades by setup counts the closed trades selected in that row. Single a/b/c/e baselines use the shared "
      "exit; 4/8/16 alone uses its own exit.")
    A("")
    A("## 1. ZECUSD — tune half (2026-09-21 to 2026-11-16)")
    A("")
    L.extend(segment_table(doc, "tune"))
    A("")
    A("## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick the row)")
    A("")
    L.extend(segment_table(doc, "test"))
    A("")
    A("## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23)")
    A("")
    L.extend(segment_table(doc, "whole"))
    A("")
    A("## 4. Agreement and row 4 diagnostics")
    A("")
    A("| Segment | Raw candidates a/b/c/e | Shared ready trades | Signal counts a/b/c/e | 2+ clusters | All-4 clusters | Row 3 eligible trades | Row 4 eligible trades | Row 3 trades | Row 4 trades |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("tune", "test", "whole"):
        d = z[name]["diag"]
        rc = d["raw_candidates"]; sc = d["signal_counts"]
        A(f"| ZEC {name} | {rc.get('keeper',0)}/{rc.get('resistance',0)}/{rc.get('johnwick',0)}/{rc.get('ib',0)} | "
          f"{d['shared_trades_ready']} | {sc.get('keeper',0)}/{sc.get('resistance',0)}/{sc.get('johnwick',0)}/{sc.get('ib',0)} | "
          f"{d['agreement_clusters_2']} | {d['agreement_clusters_4']} | {d['row3_eligible_trades']} | "
          f"{d['row4_eligible_trades']} | {z[name]['rows']['3']['trades']} | {z[name]['rows']['4']['trades']} |")
    A("")
    r4 = doc["row4"]
    A(f"- **Row 4 ever fires?** {'Yes' if r4['ever_fires'] else 'No'}. Row 4 trades: tune "
      f"{r4['trades_by_segment']['tune']}, test {r4['trades_by_segment']['test']}, whole "
      f"{r4['trades_by_segment']['whole']}. Eligible row 4 entry candidates before slot sequencing: tune "
      f"{r4['eligible_trades_by_segment']['tune']}, test {r4['eligible_trades_by_segment']['test']}, whole "
      f"{r4['eligible_trades_by_segment']['whole']}. All-4 signal clusters: tune "
      f"{r4['signal_clusters_by_segment']['tune']}, test {r4['signal_clusters_by_segment']['test']}, whole "
      f"{r4['signal_clusters_by_segment']['whole']}; across the 13-coin whole-year diagnostics: "
      f"{r4.get('all4_signal_clusters_13coins', 0)}. The four shared-exit setups never agree within 60 minutes.")
    A("")
    A("## 5. Best row on ZEC tune and all 13 coins whole year")
    A("")
    A(f"- **Best row picked on the ZEC tune half:** row {best} — {doc['best_row_label']}.")
    A("")
    A("| Coin | Row trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Trades by setup | Keeper passes | Keeper net $ | Keeper trades | Keeper floor | Beats keeper? |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|")
    for c in doc["coins_13"]:
        m = c["row"]; k = c["keeper"]
        wr = m.get("win_rate_pct")
        if wr is None and m.get("trades"):
            wr = round(100.0 * m["wins"] / m["trades"], 2)
        A(f"| {c['coin']} | {m.get('trades',0)} | {pct_str(wr,1)} | {fmt_opt(m.get('avg_win_pct'))} | "
          f"{fmt_opt(m.get('avg_loss_pct'))} | {m.get('passes',0)}/{m.get('starts',0)} | "
          f"{G.fmt_days(m.get('median_days'))} | {usd(m.get('net_usd'))} | {usd(m.get('worst_balance'))} | "
          f"{m.get('floor_touches',0)} | {setup_counts_str(m.get('trades_by_setup'))} | "
          f"{k.get('passes',0)}/{k.get('starts',0)} | {usd(k.get('net_usd'))} | {k.get('trades',0)} | "
          f"{k.get('floor_touches',0)} | {'YES' if c['beats_keeper'] else 'NO'} |")
    A("")
    A(f"- Coins where row {best} beats its keeper on the rank key (passes, net, fewer floor touches, fewer "
      f"trades): {v['coins_13_beating_keeper_count']}/13"
      + (f" ({', '.join(v['coins_13_beating_keeper'])})" if v['coins_13_beating_keeper'] else "") + ".")
    A("")
    A("## 6. Verdict")
    A("")
    A(f"- **Which row wins:** by the pre-set tune rule, row {best} wins the ZEC tune half among rows 1-5 "
      f"({z['tune']['rows'][best]['passes']}/{z['tune']['rows'][best]['starts']} passes, "
      f"{usd(z['tune']['rows'][best]['net_usd'])}; row 5 {z['tune']['rows']['5']['passes']}/12, "
      f"{usd(z['tune']['rows']['5']['net_usd'])}; row 3 {z['tune']['rows']['3']['passes']}/12; rows 2 and 4 zero). "
      f"Row {best} also leads the rows on test ({z['test']['rows'][best]['passes']}/"
      f"{z['test']['rows'][best]['starts']}, {usd(z['test']['rows'][best]['net_usd'])} vs row 3 "
      f"{z['test']['rows']['3']['passes']}/8 and row 5 {z['test']['rows']['5']['passes']}/8). On the ZEC whole "
      f"year no row dominates: row 3 has the most passes ({z['whole']['rows']['3']['passes']}/72, "
      f"{usd(z['whole']['rows']['3']['net_usd'])}), row 5 has the best net "
      f"({usd(z['whole']['rows']['5']['net_usd'])} on {z['whole']['rows']['5']['passes']}/72), row 1 has "
      f"{z['whole']['rows']['1']['passes']}/72 and {usd(z['whole']['rows']['1']['net_usd'])}. Keeper on the "
      f"whole year: {z['whole']['keeper']['passes']}/72, {usd(z['whole']['keeper']['net_usd'])}.")
    A(f"- **Against the keeper on ZEC:** row {best} {'beats' if v['beats_keeper']['tune'] else 'does not beat'} "
      f"the keeper on tune ({z['tune']['rows'][best]['passes']}/12 vs 5/12, "
      f"{usd(z['tune']['rows'][best]['net_usd'])} vs {usd(z['tune']['keeper']['net_usd'])}), "
      f"{'beats' if v['beats_keeper']['test'] else 'does not beat'} it on test "
      f"({z['test']['rows'][best]['passes']}/8 vs 3/8, {usd(z['test']['rows'][best]['net_usd'])} vs "
      f"{usd(z['test']['keeper']['net_usd'])}, {z['test']['rows'][best]['floor_touches']} vs "
      f"{z['test']['keeper']['floor_touches']} floor touches), and "
      f"{'beats' if v['beats_keeper']['whole'] else 'does not beat'} it on the whole year "
      f"({z['whole']['rows'][best]['passes']}/72 vs 35/72, {usd(z['whole']['rows'][best]['net_usd'])} vs "
      f"{usd(z['whole']['keeper']['net_usd'])}; row {best} has higher net but {z['whole']['rows'][best]['floor_touches']} "
      f"floor touches vs {z['whole']['keeper']['floor_touches']}).")
    _best_test_k = max(('single_keeper','single_resistance','single_johnwick','single_ib','four_eight_sixteen'),
                       key=lambda k: rank_key(z['test']['baselines'][k]))
    A(f"- **Does combining beat one setup alone?** Best single baseline on tune is {BASE_LABELS[v['best_single_on_tune']]} "
      f"({z['tune']['baselines'][v['best_single_on_tune']]['passes']}/12, "
      f"{usd(z['tune']['baselines'][v['best_single_on_tune']]['net_usd'])}); row {best} "
      f"{'beats' if v['beats_best_single']['tune'] else 'does not beat'} it on tune. On test, row {best} "
      f"{('beats' if v['beats_best_single']['test'] else 'does not beat')} best single "
      f"{BASE_LABELS[_best_test_k]} ({z['test']['baselines'][_best_test_k]['passes']}/8, "
      f"{usd(z['test']['baselines'][_best_test_k]['net_usd'])}). On the whole year best single is "
      f"{BASE_LABELS[v['best_single_on_whole']]} ({z['whole']['baselines'][v['best_single_on_whole']]['passes']}/72, "
      f"{usd(z['whole']['baselines'][v['best_single_on_whole']]['net_usd'])}); row {best} "
      f"{'beats' if v['beats_best_single']['whole'] else 'does not beat'} it ({z['whole']['rows'][best]['passes']}/72, "
      f"{usd(z['whole']['rows'][best]['net_usd'])}). Row 5 has higher whole-year net "
      f"({usd(z['whole']['rows']['5']['net_usd'])}) but only {z['whole']['rows']['5']['passes']}/72 passes and "
      f"{z['whole']['rows']['5']['floor_touches']} floor touches; row 3 gets {z['whole']['rows']['3']['passes']}/72 passes "
      f"but {usd(z['whole']['rows']['3']['net_usd'])} net. So combining does not beat the keeper alone on tune or "
      f"whole, but row {best} beats it on the test half.")
    A(f"- **Row 1 vs row 5 (does 4/8/16 beside row 1 help?):** whole year row 1 "
      f"{v['row1_whole']['passes']}/72, {usd(v['row1_whole']['net_usd'])}, {v['row1_whole']['trades']} trades, "
      f"{v['row1_whole']['floor_touches']} floor touches; row 5 {v['row5_whole']['passes']}/72, "
      f"{usd(v['row5_whole']['net_usd'])}, {v['row5_whole']['trades']} trades, "
      f"{v['row5_whole']['floor_touches']} floor touches.")
    A(f"- **Rows on the ZEC whole year (passes, net):** "
      + "; ".join(f"row {rid} {z['whole']['rows'][rid]['passes']}/72, {usd(z['whole']['rows'][rid]['net_usd'])}"
                  for rid in ("1", "2", "3", "4", "5")) + ".")
    A(f"- **Row 4 ever fires:** {'yes' if r4['ever_fires'] else 'no'}."
      f"{' All-4 signal clusters exist, but no row 4 trade was taken.' if r4['any_all4_signals'] and not r4['ever_fires'] else ''}")
    A(f"- **Best row on 13 coins whole year:** row {best} beats its keeper on the pass-first rank on "
      f"{v['coins_13_beating_keeper_count']}/13 coins"
      + (f" ({', '.join(v['coins_13_beating_keeper'])})" if v['coins_13_beating_keeper'] else "") + ". "
      f"Only {v.get('coins_13_passes_and_net_improve_count', 0)}/13 improve both passes and net: "
      + (', '.join(v.get('coins_13_passes_and_net_improve', [])) if v.get('coins_13_passes_and_net_improve') else 'none')
      + ". ADAUSD ties keeper passes (11/72) with higher net (+$63.51 vs +$24.44); BTCUSD and UNIUSD gain passes and "
      "net. SOLUSD, TAOUSD and TRXUSD gain passes but lose more money, so they are not real wins. ZECUSD, AVAXUSD, "
      "ETHUSD, HYPEUSD, NEARUSD, SUIUSD and XRPUSD do not beat their keeper.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Limits")
    A("")
    A("- Entry triggers from the tested scripts are reused exactly; shared exit replaces each test's own exit "
      "on rows 1-4. Entry bar low is not used for stop/worst (same as keeper exit scan). Stops fill at the stop "
      "price, goals at the goal price; depth excess uses the bar high on entry and bar low on exit. Rows 1-4 and "
      "single baselines allow the next entry at or after the last exit minute (same-bar re-entry, as in the tested "
      "keeper path); single a alone reproduces the keeper exactly on all three ZEC segments.")
    A("- Agreement uses setup signal minutes (bar start times) and requires all signals at or before the entry "
      "minute; a setup signal may be older than 60 minutes as long as the agreeing set fits inside a 60-minute "
      "window containing the candidate's own signal. Row 3/4 windows are not required to be disjoint across "
      "candidates; slot sequencing selects the actual trades.")
    A("- Row 5 allows overlap between the row 1 sleeve and the 4/8/16 sleeve; worst balance sums open trades' "
      "worst marks, which is conservative when the worst marks do not occur at the same minute.")
    A("- Tune/test slices rebuild 1m/5m/15m bars from the slice only; daily 50-day bias and 20-day IB range use "
      "whole-tape history. Whole-year starts share overlapping days. Mean/median days only cover passing starts.")
    A("- The all-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_anthony_combo_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_anthony_combo_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ANTHONY_COMBO_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
