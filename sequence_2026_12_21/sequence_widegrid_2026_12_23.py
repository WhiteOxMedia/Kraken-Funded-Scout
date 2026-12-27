"""Wide-grid own-rule check for UNIUSD only (Rocky).

Copy of sequence_missing7_own_rule_sweep_2026_12_23.py. Coin: UNIUSD.
Grid widened past the 9f7aa64 edges. Sandbox model files are not written.

Paper only.  sent:false.  No live rule, book, bot, console, Rainforest job or
phone push changed.  No paper book started.

Question (Anthony): give each of the 7 coins its own sweep, the same way as
a coin with no history.  Each coin gets its own entry and exit settings; no
AVAX setting is copied across.

Method (same base as the 5-coin own-rule sweep 3055ca5, plus a wider grid):
  * Tape: `race_bars_back.npz`.  Main slice days 0..223 (224 days); unseen
    slice days 224..262 (39 days) loaded alone.  Main starts: 45 fresh starts
    every 5th day (days 0..220).  Unseen starts: 8 (days 0..35 every 5).
  * Dip entry (each coin's own price):
      - dip window W minutes: close at bar i is <= close at bar i-W x (1 - X)
      - X = dip size
      - track the lowest 1m close from the armed bar; the turn up is the first
        valid close >= low x (1 + P), with P = K x X (K = pullback share)
      - watch row at the turn-up close; row net = push figure U ($ on a $1,000
        row) after the coin's own round-trip spread.  Wait up to the rule hold
        cap (H bars) for the first bar whose open or high reaches the push
        price.  Enter at the push price/time (open if it gaps through, else
        the push threshold inside the bar).  No push in the cap = no trade.
      - one position, no swap, one coin at a time.
  * Exits: scan the next H bars after the entry bar: goal G, stop S, stop
    first on a same-bar tie, else timeout at the close of the hold bar.  Bar
    gaps are skipped; the timeout uses the last valid bar in the window.
  * Fill and cost: full $1,000 slot; plain fill then DEPTH from the coin's own
    tape volume (`<COIN>_V`): qty = order / entry price; the part of the qty
    above the entry bar volume fills at that bar's high; the part of the exit
    qty above the exit bar volume fills at that bar's low (same depth model as
    the AVAX attempt chain 2026-12-23).  Spread = the coin's own round-trip
    spread from `spread_table.json`.
  * Contest path: $1,000 start, target $1,120 (+12%), floor $970 (-3%);
    floor checked on the worst open mark and on the realised close; pass =
    target before any floor touch.  Full $1,000 slot on every trade.
  * Unseen check: full walk of the 39-day unseen slice with the same rules
    (start $1,000, target $1,120, floor $970, depth, own spread).

Qualification and thin rows (set before the run):
  * A setting counts only if main trades >= 10, main net > $0, and the unseen
    slice net > $0.
  * THIN row: main trades < 10, OR unseen trades < 5 (the unseen check would
    be too thin to read).  Thin rows are marked and kept out of the verdict.
  * A coin has a working rule only if its best counting setting passes at
    least 1 of the 45 main starts.
  * Rank of counting settings: main passes, main net, fewer floor touches,
    unseen net, fewer main trades (same as 3055ca5).
  * No setting is forced on a coin with thin data.

Outputs:
  sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json
  sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md
  sandbox/coin_prediction_models.json  (per-coin model entry + timing_tally
      own_rule block; additions only)
  sandbox/coin_timing_tally.json       (per-coin own_rule block; additions only)
"""
from __future__ import annotations

import itertools
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_JSON = HERE / "sweep_out" / "sequence_widegrid_uni_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_WIDEGRID_UNI_2026_12_23.md"
SCOUT_MODELS = ROOT / "sandbox" / "coin_prediction_models.json"
SCOUT_TALLY = ROOT / "sandbox" / "coin_timing_tally.json"

COINS = ["UNIUSD"]
W_GRID = [10, 15, 20, 30, 45, 60]                          # dip window, minutes (added 45, 60)
X_GRID = [0.015, 0.02, 0.025, 0.03, 0.04, 0.05, 0.06]     # dip size, fraction (added 4.0, 5.0, 6.0%)
PULLBACKS = [0.003, 0.006, 0.009, 0.012, 0.015, 0.020]    # turn up from the low, fraction (added 1.50%, 2.00%)
PUSHES = [0.10, 0.25, 0.50, 1.00, 2.50, 5.00]             # push figure, $ on a $1,000 row (added $2.50, $5.00)
GOALS = [0.03, 0.05, 0.08]                # goal, fraction
STOPS = [0.015, 0.02, 0.03]               # stop, fraction
HOLDS = [60, 90, 120, 240, 360]           # hold cap, minutes = 1m bars (added 360)
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
START_STEP = 5
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN
MIN_TRADES = 10
MIN_UNSEEN_TRADES = 5
N_STARTS_MAIN = len(range(0, N_MAIN, START_STEP))      # 45
N_STARTS_UNSEEN = len(range(0, N_UNSEEN, START_STEP))  # 8
N_SETTINGS = len(W_GRID) * len(X_GRID) * len(PULLBACKS) * len(PUSHES) * len(GOALS) * len(STOPS) * len(HOLDS)


def usd(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_raw_rows(arr, coin, dt_start, W, X, P_frac):
    """Dip raw watch rows for one coin, one dip window/size and one pullback."""
    C_l = arr["C"].tolist(); O_l = arr["O"].tolist(); V_l = arr["valid"].tolist()
    n = len(C_l)
    rows = []
    i = W
    while i < n - 1:
        if not V_l[i] or not V_l[i - W]:
            i += 1
            continue
        if C_l[i] <= C_l[i - W] * (1.0 - X) + 1e-12:
            armed = i
            armed_close = C_l[i]
            close_ago = C_l[i - W]
            low = armed_close
            low_bar = i
            j = i + 1
            while j < n:
                if not V_l[j]:
                    j += 1
                    continue
                cj = C_l[j]
                if cj < low:
                    low = cj
                    low_bar = j
                elif cj >= low * (1.0 + P_frac) - 1e-12:
                    add_bar = j + 1
                    if add_bar >= n or not V_l[add_bar] or O_l[add_bar] <= 0:
                        i = j + 1
                        break
                    rows.append({
                        "coin": coin,
                        "signal_no": len(rows) + 1,
                        "armed_bar": int(armed),
                        "armed_close": float(armed_close),
                        "close_w_ago": float(close_ago),
                        "drop_pct": (armed_close / close_ago - 1.0) * 100.0,
                        "signal_bar": int(j),
                        "watch_bar": int(j),
                        "watch_price": float(cj),
                        "dip_low": float(low),
                        "low_bar": int(low_bar),
                        "pullback_pct": (cj / low - 1.0) * 100.0,
                    })
                    i = j + 1
                    break
                j += 1
            else:
                break
            continue
        i += 1
    return rows


def push_table(rows, arr, cost_rt, pushes, holds, dt_start):
    """All pushed entries for each (push, hold); one scan per row and push."""
    O_l = arr["O"].tolist(); H_l = arr["H"].tolist(); V_l = arr["valid"].tolist()
    n = len(O_l)
    max_h = max(holds)
    out = {(U, H): [] for U in pushes for H in holds}
    for r in rows:
        wp = float(r["watch_price"])
        add = int(r["watch_bar"]) + 1
        kend = min(add + max_h, n)
        for U in pushes:
            thr = wp * (1.0 + (U + ORDER_USD * cost_rt) / ORDER_USD)
            hit = None
            k = add
            while k < kend:
                if V_l[k] and O_l[k] > 0 and H_l[k] > 0:
                    if O_l[k] >= thr - 1e-12:
                        hit = (k, float(O_l[k]), 0.0)
                        break
                    if H_l[k] >= thr - 1e-12:
                        denom = H_l[k] - O_l[k]
                        frac = (thr - O_l[k]) / denom if denom > 0 else 0.0
                        hit = (k, float(min(max(thr, O_l[k]), H_l[k])),
                               float(max(0.0, min(60.0, frac * 60.0))))
                        break
                k += 1
            if hit is None:
                continue
            hb, hpx, hoff = hit
            for H in holds:
                if hb - add < H:
                    row = dict(r)
                    row.update({
                        "entry_bar": int(hb), "push_bar": int(hb),
                        "entry_minute": int(hb), "entry_px": float(hpx),
                        "entry_day": int(hb // 1440),
                        "push_offset_s": hoff,
                        "push_ts_s": round(float(hb * 60.0 + hoff), 4),
                        "push_net_usd": float(ORDER_USD * (hpx / wp - 1.0) - ORDER_USD * cost_rt),
                        "cost_rt": float(cost_rt),
                    })
                    out[(U, H)].append(row)
    return out


def _bar_vol(V, k):
    v = float(V[k])
    return v if math.isfinite(v) and v > 0 else 0.0


def net_depth(t, order_usd, cost_rt):
    """Depth fill net and worst net for one trade; depth from the tape volume."""
    entry_base = float(t["entry_px"])
    qty = order_usd / entry_base
    v_ent = float(t["entry_bar_vol"])
    fit_ent = min(qty, v_ent)
    ex_ent = max(0.0, qty - fit_ent)
    entry_fill = (fit_ent * entry_base + ex_ent * float(t["entry_bar_high"])) / qty
    v_ex = float(t["exit_bar_vol"])
    fit_ex = min(qty, v_ex)
    ex_ex = max(0.0, qty - fit_ex)
    exit_fill = (fit_ex * float(t["exit_base_px"]) + ex_ex * float(t["exit_bar_low"])) / qty
    gross = exit_fill / entry_fill - 1.0
    net = (gross - cost_rt) * 100.0
    worst = float(t["worst_base_pct"]) + min(0.0, net - float(t["net_pct_base"]))
    return net, worst, {
        "entry_excess_frac": round(ex_ent / qty, 4) if qty else 0.0,
        "exit_excess_frac": round(ex_ex / qty, 4) if qty else 0.0,
        "drag_pct": round(net - float(t["net_pct_base"]), 6),
    }


def exits_all(e, arr, cost_rt, goals, stops, hold, dt_start):
    """All (goal, stop) exit records for one entry with one window slice."""
    H = arr["H"]; L = arr["L"]; C = arr["C"]; V = arr["V"]; VALID = arr["valid"]
    n = len(C)
    eb = int(e["entry_bar"])
    entry_px = float(e["entry_px"])
    idx0 = eb + 1
    idx1 = min(idx0 + int(hold), n)
    if idx1 <= idx0 or entry_px <= 0:
        return {}
    hh = H[idx0:idx1]; ll = L[idx0:idx1]; cc = C[idx0:idx1]
    vv = VALID[idx0:idx1]
    if not vv.any():
        return {}
    valid_idx = np.flatnonzero(vv)
    cap = int(valid_idx[-1])
    inf = 10 ** 9
    stop_fire = {}
    for S in stops:
        spx = entry_px * (1.0 - S)
        hs = (ll <= spx) & vv
        stop_fire[S] = (int(np.argmax(hs)) if hs.any() else inf, spx)
    goal_fire = {}
    for G in goals:
        gpx = entry_px * (1.0 + G)
        hg = (hh >= gpx) & vv
        goal_fire[G] = (int(np.argmax(hg)) if hg.any() else inf, gpx)
    cummin = np.minimum.accumulate(np.where(vv, ll, np.inf))
    ebh = float(H[eb]); ebl = float(L[eb]); ebv = _bar_vol(V, eb)
    out = {}
    for G in goals:
        gi, gpx = goal_fire[G]
        for S in stops:
            si, spx = stop_fire[S]
            if si <= cap and si <= gi:
                off = si; ex_px = spx; outcome = "stop"
            elif gi <= cap and gi < si:
                off = gi; ex_px = gpx; outcome = "goal"
            else:
                off = cap; ex_px = float(cc[cap]); outcome = "time"
            if not math.isfinite(ex_px) or ex_px <= 0:
                continue
            xb = idx0 + off
            gross = ex_px / entry_px - 1.0
            lowest = float(cummin[off])
            if not math.isfinite(lowest):
                lowest = ex_px
            worst_g = min(gross, lowest / entry_px - 1.0)
            rec = dict(e)
            rec.update({
                "exit_bar": int(xb), "exit_minute": int(xb), "exit_day": int(xb // 1440),
                "exit_px": float(ex_px), "exit_base_px": float(ex_px),
                "outcome": outcome,
                "net_pct_base": (gross - cost_rt) * 100.0,
                "worst_base_pct": (worst_g - cost_rt) * 100.0,
                "entry_bar_high": ebh, "entry_bar_low": ebl, "entry_bar_vol": ebv,
                "exit_bar_high": float(H[xb]), "exit_bar_low": float(L[xb]),
                "exit_bar_vol": _bar_vol(V, xb),
            })
            net_d, worst_d, dinfo = net_depth(rec, ORDER_USD, cost_rt)
            rec["net_d"] = net_d
            rec["worst_d"] = worst_d
            rec["pnl_usd"] = ORDER_USD * net_d / 100.0
            rec["worst_usd"] = ORDER_USD * min(0.0, worst_d) / 100.0
            rec["depth"] = dinfo
            out[(G, S)] = rec
    return out


def greedy_sequence(cands, start_min):
    """No-swap single-coin sequence: first free row, then next free row."""
    out = []
    last_exit = -1
    for c in cands:
        if int(c["signal_bar"]) < start_min:
            continue
        if int(c["entry_bar"]) < last_exit:
            continue
        out.append(c)
        last_exit = int(c["exit_bar"])
    return out


def walk_trades(trades, target, floor):
    """Quick contest walk on precomputed trade nets (full $1,000 slot)."""
    bal = START_BAL
    for t in trades:
        wm = bal + t["worst_usd"]
        if wm <= floor + 1e-9:
            return {"pass": False, "result": "FAIL_floor", "at": "open_mark",
                    "minute": int(t["entry_minute"]), "trades": 0, "worst_balance": wm,
                    "final_balance": bal, "floor_touch": {"at": "open_mark", "entry_day": t["entry_day"],
                                                          "entry_minute": int(t["entry_minute"]),
                                                          "worst_mark_usd": round(wm, 4)}}
        nb = bal + t["pnl_usd"]
        if nb <= floor + 1e-9:
            return {"pass": False, "result": "FAIL_floor", "at": "close",
                    "minute": int(t["exit_minute"]), "trades": 0, "worst_balance": wm,
                    "final_balance": nb, "floor_touch": {"at": "close", "entry_day": t["entry_day"],
                                                         "entry_minute": int(t["entry_minute"]),
                                                         "exit_minute": int(t["exit_minute"]),
                                                         "balance_after": round(nb, 4)}}
        bal = nb
        if bal >= target - 1e-9:
            return {"pass": True, "result": "PASS", "at": "target", "minute": int(t["exit_minute"]),
                    "trades": 0, "worst_balance": wm, "final_balance": bal, "floor_touch": None}
    return {"pass": False, "result": "FAIL_no_target", "at": None, "minute": None, "trades": 0,
            "worst_balance": bal, "final_balance": bal, "floor_touch": None}


def eval_starts(cands_sorted, days, dt_start):
    rows = []
    for s in days:
        sm = int(s) * 1440
        seq = greedy_sequence(cands_sorted, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False, "result": "FAIL_no_trades",
                         "days": None, "floor_touch": None, "trades_executed": 0})
            continue
        w = walk_trades(seq, TARGET_BAL, FLOOR_BAL)
        d = None
        if w["minute"] is not None:
            d = round((w["minute"] - sm) / 1440.0, 4)
        rows.append({"start_day": int(s), "pass": w["pass"], "result": w["result"],
                     "days": d, "floor_touch": w["floor_touch"], "trades_executed": len(seq)})
    return rows


def summarize_eval(rows):
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    return {
        "passes": len(passes),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
    }


def plain_rule(c, r):
    return (
        f"Buy {c} when the 1m close is {r['X_pct']:g}% below the close {r['W']} minutes before "
        f"and then turns up {r['pullback_pct']:g}% from the low; enter when the watch row shows "
        f"+${r['push_usd']:.2f} profit (up to {r['hold']} minutes after the turn up); "
        f"goal +{r['goal_pct']:g}%, stop -{r['stop_pct']:g}%, hold {r['hold']} minutes."
    )


def row_key(W, X, K, U, G, S, H):
    return f"W{W}_X{X*100:g}_K{K:g}_U{U:.2f}_G{G*100:g}_S{S*100:g}_H{H}"


def count_out(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


def best_setting_str(b):
    return (f"W {b['W']}m, dip {b['X_pct']:g}%, pullback {b['pullback_pct']:g}%, "
            f"push ${b['push_usd']:.2f}, goal {b['goal_pct']:g}%, stop {b['stop_pct']:g}%, hold {b['hold']}m")


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    main_days = list(range(0, N_MAIN, START_STEP))
    unseen_days = list(range(0, N_UNSEEN, START_STEP))
    assert len(main_days) == N_STARTS_MAIN and len(unseen_days) == N_STARTS_UNSEEN

    coin_best = {}
    for coin in COINS:
        tc = time.time()
        cost_rt = spreads[coin]["cost_rt"]
        am = M.load_coin_slice(z, coin, 0, N_MAIN)
        au = M.load_coin_slice(z, coin, UNSEEN_START, N_UNSEEN)

        def gap_stats(v):
            inv = ~v
            runs = []
            cnt = 0
            for b in inv.tolist():
                if b:
                    cnt += 1
                elif cnt:
                    runs.append(cnt); cnt = 0
            if cnt:
                runs.append(cnt)
            return {"valid_share": round(float(v.mean()), 4), "invalid_bars": int(inv.sum()),
                    "longest_invalid_run_bars": int(max(runs)) if runs else 0, "invalid_runs": len(runs)}

        gm = gap_stats(am["valid"]); gu = gap_stats(au["valid"])
        pair_ok = float(np.mean(am["valid"][15:] & am["valid"][:-15]))

        tested = 0
        counting = []
        thin_settings = 0
        max_trades = 0
        max_pushed = 0
        max_raw = 0
        for W, X, P in itertools.product(W_GRID, X_GRID, PULLBACKS):
            rm = build_raw_rows(am, coin, DT_MAIN, W, X, P)
            ru = build_raw_rows(au, coin, DT_UNSEEN, W, X, P)
            ent_m, _ = M.S.gen_signals(am, W, X, P / X, N_MAIN * 1440, 1)
            ent_u, _ = M.S.gen_signals(au, W, X, P / X, N_UNSEEN * 1440, 1)
            assert len(rm) == len(ent_m), (coin, W, X, P, "main", len(rm), len(ent_m))
            assert len(ru) == len(ent_u), (coin, W, X, P, "unseen", len(ru), len(ent_u))
            max_raw = max(max_raw, len(rm))
            pm = push_table(rm, am, cost_rt, PUSHES, HOLDS, DT_MAIN)
            pu = push_table(ru, au, cost_rt, PUSHES, HOLDS, DT_UNSEEN)
            for U, H in itertools.product(PUSHES, HOLDS):
                em = pm[(U, H)]; eu = pu[(U, H)]
                max_pushed = max(max_pushed, len(em))
                # Exit records for all (goal, stop) per entry (one window slice per entry).
                mm = {}
                for e in em:
                    for gs, rec in exits_all(e, am, cost_rt, GOALS, STOPS, H, DT_MAIN).items():
                        mm.setdefault(gs, []).append(rec)
                uu = {}
                for e in eu:
                    for gs, rec in exits_all(e, au, cost_rt, GOALS, STOPS, H, DT_UNSEEN).items():
                        uu.setdefault(gs, []).append(rec)
                for G, S in itertools.product(GOALS, STOPS):
                    tested += 1
                    cm = sorted(mm.get((G, S), []), key=lambda c: (c["push_ts_s"], c["signal_no"]))
                    cu = sorted(uu.get((G, S), []), key=lambda c: (c["push_ts_s"], c["signal_no"]))
                    seq_m = greedy_sequence(cm, 0)
                    seq_u = greedy_sequence(cu, 0)
                    trades_m = len(seq_m)
                    max_trades = max(max_trades, trades_m)
                    unseen_trades = len(seq_u)
                    net_m = sum(t["pnl_usd"] for t in seq_m) if seq_m else 0.0
                    unseen_net = sum(t["pnl_usd"] for t in seq_u) if seq_u else 0.0
                    thin_reasons = []
                    if trades_m < MIN_TRADES:
                        thin_reasons.append(f"trades {trades_m} < {MIN_TRADES}")
                    if unseen_trades < MIN_UNSEEN_TRADES:
                        thin_reasons.append(f"unseen trades {unseen_trades} < {MIN_UNSEEN_TRADES}")
                    thin = bool(thin_reasons)
                    if thin:
                        thin_settings += 1
                    if thin or net_m <= 0 or unseen_net <= 0:
                        continue
                    mrows = eval_starts(cm, main_days, DT_MAIN)
                    urows = eval_starts(cu, unseen_days, DT_UNSEEN)
                    ms = summarize_eval(mrows); us = summarize_eval(urows)
                    r = {
                        "coin": coin, "W": W, "X_pct": X * 100.0, "K": round(P / X, 6),
                        "pullback_pct": round(P * 100.0, 4),
                        "push_usd": U, "goal_pct": G * 100.0, "stop_pct": S * 100.0, "hold": H,
                        "key": row_key(W, X, P / X, U, G, S, H),
                        "main": {"trades": trades_m, "wins": sum(1 for t in seq_m if t["net_d"] > 0),
                                 "net_usd": round(net_m, 2),
                                 "depth_drag_pct_mean": round(float(np.mean([t["depth"]["drag_pct"] for t in seq_m])), 4),
                                 "depth_entry_excess_median": round(float(np.median([t["depth"]["entry_excess_frac"] for t in seq_m])), 4),
                                 "depth_exit_excess_median": round(float(np.median([t["depth"]["exit_excess_frac"] for t in seq_m])), 4),
                                 "outcomes": count_out(t["outcome"] for t in seq_m), **ms},
                        "unseen": {"trades": unseen_trades, "net_usd": round(unseen_net, 2),
                                   "unseen_check_thin": bool(unseen_trades < 10),
                                   "outcomes": count_out(t["outcome"] for t in seq_u), **us},
                        "thin": False, "counts": True,
                    }
                    counting.append(r)
        counting.sort(key=lambda r: (r["main"]["passes"], r["main"]["net_usd"],
                                     -r["main"]["floor_touches"], r["unseen"]["net_usd"],
                                     -r["main"]["trades"]), reverse=True)
        working = bool(counting) and counting[0]["main"]["passes"] >= 1
        best = dict(counting[0]) if working else None
        if best:
            best["plain_rule"] = plain_rule(coin, best)
            best["model_id"] = (f"{coin[:3].lower()}_dip_w{best['W']}_x{best['X_pct']:g}"
                                f"_p{best['pullback_pct']:g}_u{best['push_usd']:.2f}"
                                f"_g{best['goal_pct']:g}_s{best['stop_pct']:g}_h{best['hold']}")
        coin_best[coin] = {
            "coin": coin, "spread_rt_pct": spreads[coin]["spread_rt_pct"],
            "working_rule": working, "verdict": ("this coin has its own working rule" if working else "nothing works"),
            "tested_settings": tested, "counting_settings": len(counting), "thin_settings": thin_settings,
            "max_main_trades": max_trades, "max_pushed_rows": max_pushed, "max_raw_rows": max_raw,
            "gaps_main": gm, "gaps_unseen": gu, "pair_valid_15m_main": round(pair_ok, 4),
            "best": best, "top_counting": counting[:10],
        }
        b = best
        if b:
            print(f"{coin:8s} WORKING {b['key']} | pass={b['main']['passes']}/45 med={b['main']['median_days']} "
                  f"floor={b['main']['floor_touches']} net=${b['main']['net_usd']:.2f} tr={b['main']['trades']} "
                  f"| unseen net=${b['unseen']['net_usd']:.2f} tr={b['unseen']['trades']} pass8={b['unseen']['passes']} "
                  f"| counting={len(counting)}/{tested} thin={thin_settings} raw={max_raw} pushed={max_pushed} "
                  f"({time.time()-tc:.1f}s)", flush=True)
        else:
            print(f"{coin:8s} NOTHING | counting={len(counting)}/{tested} thin={thin_settings} raw={max_raw} "
                  f"pushed={max_pushed} max_trades={max_trades} valid={gm['valid_share']} ({time.time()-tc:.1f}s)", flush=True)

    working_coins = [c for c in COINS if coin_best[c]["working_rule"]]
    nothing_coins = [c for c in COINS if not coin_best[c]["working_rule"]]
    if working_coins:
        best_coin = sorted(working_coins, key=lambda c: (
            coin_best[c]["best"]["main"]["passes"], coin_best[c]["best"]["main"]["net_usd"],
            coin_best[c]["best"]["unseen"]["net_usd"]), reverse=True)[0]
    else:
        best_coin = None
    assert COINS == ["UNIUSD"] and len(COINS) == 1
    old_match = [r for r in counting if r["W"] == 30 and abs(r["X_pct"] - 3.0) < 1e-9
                 and abs(r["pullback_pct"] - 0.9) < 1e-6 and abs(r["push_usd"] - 0.25) < 1e-9
                 and abs(r["goal_pct"] - 3.0) < 1e-9 and abs(r["stop_pct"] - 2.0) < 1e-9 and r["hold"] == 240]
    assert len(old_match) == 1, ("old UNI rule row not found in the new grid", len(old_match))
    old_row = old_match[0]
    assert old_row["main"]["passes"] == 32 and abs(old_row["main"]["net_usd"] - 284.83) < 0.01, old_row["main"]
    assert abs(old_row["unseen"]["net_usd"] - 136.52) < 0.01 and old_row["unseen"]["trades"] == 18, old_row["unseen"]
    assert old_row["main"]["trades"] == 44 and old_row["main"]["floor_touches"] == 9, old_row["main"]
    best_u = coin_best["UNIUSD"]["best"]

    def _rank(r):
        return (r["main"]["passes"], r["main"]["net_usd"], -r["main"]["floor_touches"],
                r["unseen"]["net_usd"], -r["main"]["trades"])

    best_edge = edge_fields(best_u) if best_u else None
    beats_old = bool(best_u and _rank(best_u) > _rank(old_row))
    wgc = {
        "old_rule": {"setting": best_setting_str(old_row), "W": old_row["W"], "dip_pct": old_row["X_pct"],
                     "pullback_pct": old_row["pullback_pct"], "push_usd": old_row["push_usd"],
                     "goal_pct": old_row["goal_pct"], "stop_pct": old_row["stop_pct"], "hold": old_row["hold"],
                     "main": old_row["main"], "unseen": old_row["unseen"],
                     "previous_record": {"passes": 32, "median_days": 59.7059, "floor_touches": 9,
                                         "net_usd": 284.83, "trades": 44, "unseen_net_usd": 136.52, "unseen_trades": 18},
                     "reproduced_in_new_grid": True},
        "best_off_edge": (len(best_edge) == 0) if best_u else None,
        "best_edge_fields": best_edge,
        "beats_old": beats_old,
        "best_rank": list(_rank(best_u)) if best_u else None,
        "old_rank": list(_rank(old_row)),
    }
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")

    doc = {
        "format": "scout_missing7_own_rule_sweep_result_v1",
        "kind": "sequence_missing7_own_rule_sweep_contest_depth",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "coin_order": COINS,
        "grid": {
            "dip_windows_min": W_GRID, "dip_sizes_pct": [x * 100.0 for x in X_GRID],
            "pullbacks_pct": [p * 100.0 for p in PULLBACKS], "push_usd": PUSHES,
            "goals_pct": [g * 100.0 for g in GOALS], "stops_pct": [s * 100.0 for s in STOPS],
            "holds_min": HOLDS, "settings_per_coin": N_SETTINGS,
            "note": "Pullback P is an absolute turn-up percent (the 9f7aa64 grid gave it as a share of the dip). Widened past the 9f7aa64 edges: windows 45 and 60 min, dips 4/5/6%, holds 360 min, push $2.50 and $5.00, pullbacks 1.50% and 2.00%. UNIUSD only.",
        },
        "contest": {"start_bal": START_BAL, "target_bal": TARGET_BAL, "floor_bal": FLOOR_BAL,
                    "slot_usd": ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close",
                    "fill": "depth from the coin's own tape volume: entry excess at bar high, exit excess at bar low",
                    "spread": "coin's own round-trip spread from spread_table.json",
                    "main_starts": N_STARTS_MAIN, "unseen_starts": N_STARTS_UNSEEN,
                    "main_days": N_MAIN, "unseen_days": N_UNSEEN, "unseen_start_day": UNSEEN_START},
        "qualification": {"trades": f"main trades >= {MIN_TRADES}", "net": "main net > $0",
                          "unseen": "unseen net > $0",
                          "thin": f"main trades < {MIN_TRADES} OR unseen trades < {MIN_UNSEEN_TRADES}; thin rows kept out of the verdict",
                          "working_rule": "best counting setting passes >= 1 of 45 main starts"},
        "coin_best": coin_best, "best_coin": best_coin,
        "working_coins": working_coins, "nothing_coins": nothing_coins,
        "wide_grid_check": wgc,
        "previous_ref": "9f7aa64 (own-rule sweep 7 coins)",
        "sandbox_files_changed": False,
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print_top10(doc)
    print("working:", working_coins, "| nothing:", nothing_coins, "| best:", best_coin)
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\n(sandbox model files not changed)")
    print(f"elapsed {time.time()-t0:.1f}s", flush=True)


def grid_edges():
    return {
        "W": (min(W_GRID), max(W_GRID)),
        "dip_pct": (min(X_GRID) * 100.0, max(X_GRID) * 100.0),
        "pullback_pct": (min(PULLBACKS) * 100.0, max(PULLBACKS) * 100.0),
        "push_usd": (min(PUSHES), max(PUSHES)),
        "goal_pct": (min(GOALS) * 100.0, max(GOALS) * 100.0),
        "stop_pct": (min(STOPS) * 100.0, max(STOPS) * 100.0),
        "hold": (min(HOLDS), max(HOLDS)),
    }


def edge_fields(r):
    """Parameter names where a row sits on the min or max of the new grid."""
    e = grid_edges()
    v = {"W": r["W"], "dip_pct": r["X_pct"], "pullback_pct": r["pullback_pct"], "push_usd": r["push_usd"],
         "goal_pct": r["goal_pct"], "stop_pct": r["stop_pct"], "hold": r["hold"]}
    out = []
    for k, val in v.items():
        lo, hi = e[k]
        if abs(val - lo) < 1e-9:
            out.append(f"{k} at min {lo:g}")
        if abs(val - hi) < 1e-9:
            out.append(f"{k} at max {hi:g}")
    return out


def print_top10(doc):
    c = doc["coin_best"]["UNIUSD"]
    rows = c["top_counting"]
    print("")
    print("UNIUSD wide grid: top 10 counting rows by rank (passes, net, fewer floor touches, unseen net, fewer trades)")
    print("rank   W  dip%  pull%  push$  goal%  stop%  hold | passes  median_days     net_$  trades   unseen_net_$  unseen_tr  floor  edge")
    for i, r in enumerate(rows[:10], 1):
        ef = edge_fields(r)
        print(f"{i:>4}  {r['W']:>2}  {r['X_pct']:>4g}  {r['pullback_pct']:>5g}  {r['push_usd']:>5.2f}  "
              f"{r['goal_pct']:>4g}  {r['stop_pct']:>5g}  {r['hold']:>4} | {r['main']['passes']:>5}/45  "
              f"{fmt_days(r['main']['median_days']):>11}  {r['main']['net_usd']:>8.2f}  {r['main']['trades']:>6}  "
              f"{r['unseen']['net_usd']:>12.2f}  {r['unseen']['trades']:>9}  {r['main']['floor_touches']:>5}  "
              + ("off edge" if not ef else "EDGE (" + ", ".join(ef) + ")"))
    print(f"tested {c['tested_settings']} | counting {c['counting_settings']} | thin {c['thin_settings']}")


def build_report(doc):
    L = []
    A = L.append
    c = doc["coin_best"]["UNIUSD"]
    b = c["best"]
    w = doc["wide_grid_check"]
    old = w["old_rule"]
    m = b["main"]; u = b["unseen"]
    A("# Wide-grid check for UNIUSD — one coin past the 9f7aa64 edge (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, "
      "Rainforest job or phone push changed. No paper book started. The sandbox model files were not changed.")
    A("- Copy of `sequence_missing7_own_rule_sweep_2026_12_23.py`, run for UNIUSD only, with a wider grid. "
      "Same tape (main days 0..223, unseen days 224..262), same cut (main trades >= 10, main net > $0, unseen "
      "net > $0, unseen trades >= 5, thin rows out), same contest path ($1,000 start, target +12% = $1,120, "
      "floor -3% = $970, full $1,000 slot, floor on worst open mark and realised close), same own spread "
      f"({c['spread_rt_pct']:.4f}% round trip) and own depth from the tape volume.")
    A("- Grid changes vs 9f7aa64: dip windows 10, 15, 20, 30, 45, 60 minutes; dip sizes 1.5, 2.0, 2.5, 3.0, 4.0, "
      "5.0, 6.0%; holds 60, 90, 120, 240, 360 minutes; push $0.10, $0.25, $0.50, $1.00, $2.50, $5.00; "
      "pullbacks 0.30, 0.60, 0.90, 1.20, 1.50, 2.00% (the old grid gave the pullback as a share of the dip; "
      "it is now an absolute turn-up percent so 1.50% and 2.00% can be tested); goal 3, 5, 8%; stop 1.5, 2, 3%.")
    A(f"- {c['tested_settings']} settings tested; {c['counting_settings']} count; {c['thin_settings']} marked thin.")
    A("")
    A("## 1. Top 10 rows by rank (passes, then net)")
    A("")
    A("| Rank | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes /45 | Median days | Net $ | Trades | Unseen net $ | Unseen trades | Floor touches | Edge? |")
    A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for i, r in enumerate(c["top_counting"][:10], 1):
        ef = edge_fields(r)
        A(f"| {i} | {r['W']} | {r['X_pct']:g} | {r['pullback_pct']:g} | {r['push_usd']:.2f} | {r['goal_pct']:g} | "
          f"{r['stop_pct']:g} | {r['hold']} | {r['main']['passes']}/45 | {fmt_days(r['main']['median_days'])} | "
          f"{usd(r['main']['net_usd'])} | {r['main']['trades']} | {usd(r['unseen']['net_usd'])} | "
          f"{r['unseen']['trades']} | {r['main']['floor_touches']} | "
          + ("off edge" if not ef else "EDGE: " + ", ".join(ef)) + " |")
    A("")
    A("- Edge = a value at the min or max of the new grid for its field. Off edge = every field inside the grid.")
    A("")
    A("## 2. The two answers")
    A("")
    ef = w["best_edge_fields"]
    A(f"- **Is the best row inside the grid?** " + ("**YES.** Every field is inside the new grid." if w["best_off_edge"]
      else "**NO — still on the edge:** " + "; ".join(ef) + "."))
    A(f"- **Does it beat the current UNI rule?** " + (
      f"**YES.** New best: {best_setting_str(b)} — {m['passes']}/45 passes, median {fmt_days(m['median_days'])} "
      f"days, floor touches {m['floor_touches']}, net {usd(m['net_usd'])} on {m['trades']} trades, unseen net "
      f"{usd(u['net_usd'])} on {u['trades']} trades. Current rule on the same grid: {old['setting']} — "
      f"{old['main']['passes']}/45 passes, median {fmt_days(old['main']['median_days'])} days, "
      f"floor touches {old['main']['floor_touches']}, net {usd(old['main']['net_usd'])} on {old['main']['trades']} "
      f"trades, unseen net {usd(old['unseen']['net_usd'])} on {old['unseen']['trades']} trades."
      if w["beats_old"] else
      f"**NO.** New best: {best_setting_str(b)} — {m['passes']}/45 passes, median {fmt_days(m['median_days'])} "
      f"days, floor touches {m['floor_touches']}, net {usd(m['net_usd'])} on {m['trades']} trades, unseen net "
      f"{usd(u['net_usd'])} on {u['trades']} trades. The current rule stays: {old['setting']} — "
      f"{old['main']['passes']}/45 passes, net {usd(old['main']['net_usd'])} on {old['main']['trades']} trades."))
    A(f"- Cross-check: the current rule is inside the new grid and repeats its 9f7aa64 record exactly "
      f"({old['main']['passes']}/45 passes, median {fmt_days(old['main']['median_days'])} days, "
      f"{old['main']['floor_touches']} floor touches, {usd(old['main']['net_usd'])} on {old['main']['trades']} "
      f"trades, unseen {usd(old['unseen']['net_usd'])} on {old['unseen']['trades']} trades).")
    if not w["best_off_edge"]:
        A("- A rule that only exists at the edge is not proven: do not update the UNI model entry from this run.")
    A("")
    A("## 3. Limits")
    A("")
    A(f"- {c['tested_settings']} settings on the 224-day main slice for one coin: the top row is picked on that "
      "same tape (in-sample). The unseen check is the 39-day slice (days 224..262) with 8 starts; it is short.")
    A("- Depth fill uses 1m bar volume: the part of the order above bar volume fills at the bar high (entry) or "
      "bar low (exit). 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.")
    A("- Thin rows (main trades < 10 or unseen trades < 5) stay out of the verdict, as before.")
    A("- Sandbox model and tally files were not changed; the UNI model entry still holds the 9f7aa64 rule.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## 4. Files")
    A("")
    A("- `sequence_2026_12_21/sequence_widegrid_2026_12_23.py` — script (copy of the 7-coin sweep, UNIUSD only, wide grid).")
    A("- `sequence_2026_12_21/sweep_out/sequence_widegrid_uni_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_WIDEGRID_UNI_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
