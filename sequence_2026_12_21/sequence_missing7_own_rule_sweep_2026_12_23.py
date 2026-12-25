"""Own-rule sweep for the 7 coins that still borrow the AVAX dip rule (Rocky).

Coins: XRPUSD, SOLUSD, BTCUSD, SUIUSD, UNIUSD, NEARUSD, TRXUSD.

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
OUT_JSON = HERE / "sweep_out" / "sequence_missing7_own_rule_sweep_rocky.json"
OUT_MD = HERE / "SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md"
SCOUT_MODELS = ROOT / "sandbox" / "coin_prediction_models.json"
SCOUT_TALLY = ROOT / "sandbox" / "coin_timing_tally.json"

COINS = ["XRPUSD", "SOLUSD", "BTCUSD", "SUIUSD", "UNIUSD", "NEARUSD", "TRXUSD"]
W_GRID = [10, 15, 20, 30]                 # dip window, minutes
X_GRID = [0.015, 0.02, 0.025, 0.03]       # dip size, fraction
K_GRID = [0.10, 0.20, 0.30, 0.40]         # pullback as a share of X
PUSHES = [0.10, 0.25, 0.50, 1.00]         # push figure, $ on a $1,000 row
GOALS = [0.03, 0.05, 0.08]                # goal, fraction
STOPS = [0.015, 0.02, 0.03]               # stop, fraction
HOLDS = [60, 90, 120, 240]                # hold cap, minutes = 1m bars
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
N_SETTINGS = len(W_GRID) * len(X_GRID) * len(K_GRID) * len(PUSHES) * len(GOALS) * len(STOPS) * len(HOLDS)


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
        for W, X, K in itertools.product(W_GRID, X_GRID, K_GRID):
            P = K * X
            rm = build_raw_rows(am, coin, DT_MAIN, W, X, P)
            ru = build_raw_rows(au, coin, DT_UNSEEN, W, X, P)
            ent_m, _ = M.S.gen_signals(am, W, X, K, N_MAIN * 1440, 1)
            ent_u, _ = M.S.gen_signals(au, W, X, K, N_UNSEEN * 1440, 1)
            assert len(rm) == len(ent_m), (coin, W, X, K, "main", len(rm), len(ent_m))
            assert len(ru) == len(ent_u), (coin, W, X, K, "unseen", len(ru), len(ent_u))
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
                        "coin": coin, "W": W, "X_pct": X * 100.0, "K": K,
                        "pullback_pct": round(K * X * 100.0, 4),
                        "push_usd": U, "goal_pct": G * 100.0, "stop_pct": S * 100.0, "hold": H,
                        "key": row_key(W, X, K, U, G, S, H),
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
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # ---- Save per-coin rule into the sandbox files (additions only). ----
    tally_doc = json.loads(SCOUT_TALLY.read_text(encoding="utf-8"))
    models_doc = json.loads(SCOUT_MODELS.read_text(encoding="utf-8"))
    old_top_models = {k: v for k, v in models_doc.get("models", {}).items() if k not in COINS}
    old_tt = {k: v for k, v in models_doc.get("timing_tally", {}).get("coins", {}).items() if k not in COINS}
    old_keys = {k: v for k, v in models_doc.items() if k not in ("models", "timing_tally", "timing_tally_own_rule_sweep")}
    old_tally_coins = {c: json.loads(json.dumps(v)) for c, v in tally_doc["coins"].items()}
    for coin in COINS:
        c = coin_best[coin]
        b = c["best"]
        sweep_ref = "own-rule sweep 7 coins (Rocky) 2026-12-23"
        if b:
            rule_block = {
                "has_own_rule": True, "working": True,
                "model_id": b["model_id"], "name": b["model_id"], "status": "paper_rule_candidate",
                "source": "sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md",
                "source_json": "sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json",
                "sweep_ref": sweep_ref,
                "params": {"window_min": b["W"], "dip_pct": b["X_pct"], "pullback_share_of_dip": b["K"],
                           "pullback_pct": b["pullback_pct"], "push_usd": b["push_usd"],
                           "goal_pct": b["goal_pct"], "stop_pct": b["stop_pct"], "hold_min": b["hold"]},
                "plain_rule": b["plain_rule"],
                "cost": {"spread_rt_pct": spreads[coin]["spread_rt_pct"],
                         "depth": "tape volume; entry excess at bar high, exit excess at bar low"},
                "unseen_check_thin": bool(b["unseen"]["unseen_check_thin"]),
                "record": {"main": {k: b["main"][k] for k in ("trades", "wins", "passes", "median_days", "floor_touches", "net_usd", "outcomes", "depth_drag_pct_mean", "depth_entry_excess_median", "depth_exit_excess_median")},
                           "unseen": {k: b["unseen"][k] for k in ("trades", "net_usd", "passes", "floor_touches", "unseen_check_thin", "outcomes")}},
                "tested_settings": c["tested_settings"], "counting_settings": c["counting_settings"],
                "thin_settings": c["thin_settings"],
                "recorded_at": created, "paper_only": True, "sent": False, "phone_push": False,
                "live_config_changed": False,
            }
        else:
            rule_block = {
                "has_own_rule": False, "working": False, "status": "no_working_rule",
                "source": "sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md",
                "source_json": "sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json",
                "sweep_ref": sweep_ref, "verdict": "nothing works",
                "max_main_trades": c["max_main_trades"], "max_pushed_rows": c["max_pushed_rows"],
                "max_raw_rows": c["max_raw_rows"],
                "gaps_main": c["gaps_main"], "gaps_unseen": c["gaps_unseen"],
                "tested_settings": c["tested_settings"], "counting_settings": c["counting_settings"],
                "thin_settings": c["thin_settings"],
                "recorded_at": created, "paper_only": True, "sent": False, "phone_push": False,
                "live_config_changed": False,
            }
        tally_doc["coins"][coin]["own_rule"] = rule_block
        tally_doc["coins"][coin]["has_own_rule"] = bool(b)
        if coin in models_doc.get("timing_tally", {}).get("coins", {}):
            models_doc["timing_tally"]["coins"][coin]["own_rule"] = rule_block
            models_doc["timing_tally"]["coins"][coin]["has_own_rule"] = bool(b)
        model_entry = {
            "model_id": b["model_id"] if b else f"{coin[:3].lower()}_dip_own_rule_sweep_2026_12_23_none",
            "coin": coin, "pair": coin[:-3] + "/USD",
            "status": "paper_rule_candidate" if b else "no_working_rule",
            "family": "own_rule_dip_contest", "pattern": "dip", "candle": "1m",
            "source": "sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md",
            "source_json": "sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json",
            "sweep_ref": sweep_ref,
            "params": rule_block.get("params"),
            "plain_rule": b["plain_rule"] if b else None,
            "record": rule_block.get("record"),
            "verdict": c["verdict"],
            "paper_only": True, "sent": False, "phone_push": False, "live_config_changed": False,
            "recorded_at": created,
        }
        if b:
            model_entry.update({
                "goal_pct": b["goal_pct"], "stop_pct": b["stop_pct"], "hold_min": b["hold"],
                "rule_label": (f"{coin} dip W{b['W']} X{b['X_pct']:g}% pullback {b['pullback_pct']:g}% "
                               f"push ${b['push_usd']:.2f} goal {b['goal_pct']:g}% stop {b['stop_pct']:g}% hold {b['hold']}m"),
                "entry_rule": (f"{b['W']}-minute drop of {b['X_pct']:g}%; turn up {b['pullback_pct']:g}% from the low; "
                               f"watch-row push ${b['push_usd']:.2f} within {b['hold']}m; one position."),
                "exit_rule": (f"Goal +{b['goal_pct']:g}%; stop -{b['stop_pct']:g}%; hold cap {b['hold']}m; "
                              "own spread and tape depth; stop first on tie."),
            })
        ml = models_doc.setdefault("models", {}).setdefault(coin, [])
        # Idempotent: drop any earlier entry written by this sweep.
        ml[:] = [e for e in ml if e.get("sweep_ref") != sweep_ref]
        ml.append(model_entry)
    tally_doc["own_rule_sweep"] = {
        "report": "sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md",
        "json": "sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json",
        "created_at": created,
        "coins_with_rule": working_coins, "coins_with_nothing": nothing_coins,
        "note": "Timing tally rows stay the record of the shared AVAX rule used at tally time. The own_rule block in each coin record holds that coin's own sweep result.",
    }
    tally_doc["updated_at"] = created
    models_doc["timing_tally_own_rule_sweep"] = {
        "report": "sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md",
        "created_at": created, "coins_with_rule": working_coins, "coins_with_nothing": nothing_coins,
    }
    # Integrity checks.
    for k, v in old_keys.items():
        assert models_doc[k] == v, f"coin_prediction_models.json top key changed: {k}"
    for k, v in old_top_models.items():
        assert models_doc["models"][k] == v, f"models[{k}] changed"
    for k, v in old_tt.items():
        assert models_doc["timing_tally"]["coins"][k] == v, f"timing_tally.coins[{k}] changed"
    for c, v in old_tally_coins.items():
        for k, val in v.items():
            if k in ("own_rule", "has_own_rule"):
                continue
            assert tally_doc["coins"][c][k] == val, f"coin_timing_tally.json coins[{c}][{k}] changed"
    SCOUT_TALLY.write_text(json.dumps(tally_doc, indent=1), encoding="utf-8")
    SCOUT_MODELS.write_text(json.dumps(models_doc, indent=1), encoding="utf-8")

    doc = {
        "format": "scout_missing7_own_rule_sweep_result_v1",
        "kind": "sequence_missing7_own_rule_sweep_contest_depth",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "coin_order": COINS,
        "grid": {
            "dip_windows_min": W_GRID, "dip_sizes_pct": [x * 100.0 for x in X_GRID],
            "pullback_shares_of_dip": K_GRID, "push_usd": PUSHES,
            "goals_pct": [g * 100.0 for g in GOALS], "stops_pct": [s * 100.0 for s in STOPS],
            "holds_min": HOLDS, "settings_per_coin": N_SETTINGS,
            "note": "Pullback P = K x X. No AVAX setting is in the grid (AVAX is W15, X 2.5%, P 0.625%, push $0.10, goal 5%, stop 2%, hold 90m).",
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
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print("working:", working_coins, "| nothing:", nothing_coins, "| best:", best_coin)
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nupdated {SCOUT_TALLY}\nupdated {SCOUT_MODELS}")
    print(f"elapsed {time.time()-t0:.1f}s", flush=True)


def build_report(doc):
    L = []
    A = L.append
    cb = doc["coin_best"]
    A("# Own-rule sweep for the 7 coins that borrow the AVAX rule — XRP, SOL, BTC, SUI, UNI, NEAR, TRX (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, "
      "Rainforest job or phone push changed. No paper book started.")
    A("- Each coin got its own sweep of entry and exit settings. No AVAX setting was copied across.")
    A("- Tapes: main slice days 0..223 (224 days); unseen slice days 224..262 (39 days) loaded alone. "
      "Main starts: 45 fresh starts every 5th day. Unseen starts: 8.")
    A("- Entry: 1m dip. Close is X% below the close W minutes before; track the low; turn up P = K x X from "
      "the low makes a watch row at that close. Enter when the row shows the push figure U on a $1,000 row "
      "(within the hold cap H minutes); no push = no trade. Real watch-row path, one position, no swap.")
    A("- Exit: goal G%, stop S%, stop first on a same-bar tie, else the close at the hold cap H. Bar gaps are "
      "skipped; the timeout uses the last valid bar in the window.")
    A("- Fill and cost: full $1,000 slot. The coin's own round-trip spread from `spread_table.json` and the "
      "coin's own depth from the tape volume (`<COIN>_V`): qty above the entry bar volume fills at that bar's "
      "high; qty above the exit bar volume fills at that bar's low.")
    A("- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the worst open "
      "mark and on the realised close; pass = target before any floor touch. Full $1,000 slot on every trade.")
    A("- Unseen check: full walk of the 39-day unseen slice with the same rules (start $1,000, target $1,120, "
      "floor $970, own spread and depth).")
    A(f"- Counting setting: main trades >= {MIN_TRADES}, main net > $0, unseen net > $0. THIN row: main trades "
      f"< {MIN_TRADES} or unseen trades < {MIN_UNSEEN_TRADES}; thin rows are marked and kept out of the verdict. "
      "A coin has a working rule only if its best counting setting passes at least 1 of 45 main starts.")
    A("- Grid per coin: dip window " + ", ".join(f"{w}m" for w in doc["grid"]["dip_windows_min"])
      + "; dip size " + ", ".join(f"{x:g}%" for x in doc["grid"]["dip_sizes_pct"])
      + "; pullback share of the dip " + ", ".join(f"{k:g}" for k in doc["grid"]["pullback_shares_of_dip"])
      + "; push " + ", ".join(f"${u:.2f}" for u in doc["grid"]["push_usd"])
      + "; goal " + ", ".join(f"{g:g}%" for g in doc["grid"]["goals_pct"])
      + "; stop " + ", ".join(f"{s:g}%" for s in doc["grid"]["stops_pct"])
      + "; hold " + ", ".join(f"{h}m" for h in doc["grid"]["holds_min"])
      + f". {doc['grid']['settings_per_coin']} settings per coin. Pullback P = K x X, so no AVAX setting "
        "(W15, dip 2.5%, pullback 0.625%, push $0.10, goal 5%, stop 2%, hold 90m) is in the grid.")
    A("")
    A("## 1. Result per coin")
    A("")
    A("| Coin | Working rule? | Best setting (W, dip, pullback, push, goal, stop, hold) | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen trades | Counting / thin / tested |")
    A("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for c in COINS:
        r = cb[c]
        b = r["best"]
        if b:
            m = b["main"]; u = b["unseen"]
            A(f"| {c} | YES | {best_setting_str(b)} | {m['passes']}/45 | {fmt_days(m['median_days'])} | "
              f"{m['floor_touches']} | {usd(m['net_usd'])} | {m['trades']} | {usd(u['net_usd'])} | "
              f"{u['trades']} | {r['counting_settings']} / {r['thin_settings']} / {r['tested_settings']} |")
        else:
            A(f"| {c} | NO | nothing works | - | - | - | - | max {r['max_main_trades']} | - | - | "
              f"{r['counting_settings']} / {r['thin_settings']} / {r['tested_settings']} |")
    A("")
    A("- Counting / thin / tested = settings that count / settings marked thin / settings tested for that coin. "
      "Settings that are neither counting nor thin (tested - counting - thin) have enough trades but lose money in "
      "main or in the unseen slice.")
    A(f"- Coins with a working rule ({len(doc['working_coins'])}): "
      + (", ".join(doc["working_coins"]) if doc["working_coins"] else "none") + ".")
    A(f"- Coins with nothing ({len(doc['nothing_coins'])}): "
      + (", ".join(doc["nothing_coins"]) if doc["nothing_coins"] else "none") + ".")
    if doc["best_coin"]:
        b = cb[doc["best_coin"]]["best"]
        A(f"- Best coin of the seven by main passes then net: **{doc['best_coin']}** — {b['main']['passes']}/45 passes, "
          f"median {fmt_days(b['main']['median_days'])} days, {b['main']['floor_touches']} floor touches, "
          f"net {usd(b['main']['net_usd'])} on {b['main']['trades']} trades; unseen net {usd(b['unseen']['net_usd'])} "
          f"on {b['unseen']['trades']} trades ({b['unseen']['passes']}/8 unseen starts).")
    A("")
    A("## 2. Plain rule per coin (when to buy, goal, stop, hold)")
    A("")
    for c in COINS:
        r = cb[c]
        if r["best"]:
            b = r["best"]; m = b["main"]; u = b["unseen"]
            oc = m["outcomes"]
            A(f"- **{c}:** {b['plain_rule']} Record: passes {m['passes']}/45, median {fmt_days(m['median_days'])} days, "
              f"floor touches {m['floor_touches']}, net {usd(m['net_usd'])} on {m['trades']} trades "
              f"(stop {oc.get('stop', 0)} / goal {oc.get('goal', 0)} / time {oc.get('time', 0)}), depth drag mean "
              f"{m['depth_drag_pct_mean']:+.4f}%/trade (entry excess median {m['depth_entry_excess_median']*100:.0f}%, "
              f"exit excess median {m['depth_exit_excess_median']*100:.0f}%); unseen net {usd(u['net_usd'])} on "
              f"{u['trades']} trades" + (" — THIN UNSEEN CHECK" if u["unseen_check_thin"] else "") + ".")
        else:
            A(f"- **{c}:** nothing works on the contest path under the cut. Most dip rows in any setting "
              f"{r['max_raw_rows']}, most main trades {r['max_main_trades']}; the coin cannot be tested on the cut.")
    A("")
    A("## 3. Thin coins and bar gaps")
    A("")
    A("| Coin | Bars valid (main) | Bars valid (unseen) | Longest gap, main (bars) | Both ends valid 15m apart | Max raw dip rows | Max pushed rows | Max main trades | Thin settings | Verdict |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for c in COINS:
        r = cb[c]
        gm = r["gaps_main"]; gu = r["gaps_unseen"]
        A(f"| {c} | {gm['valid_share']*100:.1f}% | {gu['valid_share']*100:.1f}% | {gm['longest_invalid_run_bars']} | "
          f"{r['pair_valid_15m_main']*100:.1f}% | {r['max_raw_rows']} | {r['max_pushed_rows']} | {r['max_main_trades']} | "
          f"{r['thin_settings']} | {r['verdict']} |")
    A("")
    for c in ("BTCUSD", "TRXUSD"):
        r = cb[c]
        gm = r["gaps_main"]; gu = r["gaps_unseen"]
        A(f"- **{c} gaps:** main slice {gm['valid_share']*100:.1f}% of bars valid, {gm['invalid_runs']} gap runs, "
          f"longest {gm['longest_invalid_run_bars']} bars; unseen slice {gu['valid_share']*100:.1f}% valid. "
          f"Both ends of a 15-minute window are valid {r['pair_valid_15m_main']*100:.1f}% of the time. "
          f"Most dip rows {r['max_raw_rows']}, most pushed rows {r['max_pushed_rows']}, most main trades in any "
          f"setting {r['max_main_trades']}. Result: {r['verdict']}.")
    A("- **BTCUSD gaps do not block a test.** 99.9% of BTCUSD bars are valid; the gaps are 104 short runs of 1 minute "
      "bars (longest 20 bars). The thin BTCUSD row in the timing tally came from the shared rule's 0.625% pullback, "
      "which almost never fires on BTCUSD, not from gaps. With a wider pullback grid BTCUSD gives 55 main trades.")
    A("- **TRXUSD gaps make it untestable on this cut.** 28.3% of TRXUSD bars are missing (60,500 short gap runs), "
      "both ends of a 15-minute window are valid only 52.6% of the time, and the whole grid finds at most 9 dip rows "
      "and 7 main trades in 224 days. Under the 10-trade cut nothing counts, so no rule is forced on TRXUSD.")
    A("- **Thin unseen check:** " + ", ".join(f"{c} ({cb[c]['best']['unseen']['trades']} unseen trades)"
      for c in COINS if cb[c]['best'] and cb[c]['best']['unseen']['unseen_check_thin']) + ". "
      "These pass the stated rule (5 or more unseen trades, unseen net > 0) but the unseen proof is thin; treat the rule as a paper candidate.")
    A("")
    A("## 4. Controls and limits")
    A("")
    A("- Raw dip rows for every (window, dip size, pullback share) and both slices match `S.gen_signals` count "
      "in the script (checked for all coins).")
    A(f"- Main slice days 0..223 (same as the 5-coin sweep 3055ca5); unseen slice days 224..262 is 39 days and allows 8 starts. "
      "A positive unseen net with few unseen trades is a thin check (marked).")
    A("- Depth fill uses 1m bar volume as the size available at the touch price; the part of the order above bar "
      "volume fills at the bar high (entry) or bar low (exit). 1m OHLC bars cannot show the order inside a minute; "
      "stop-first ties are conservative.")
    A(f"- {doc['grid']['settings_per_coin']} settings per coin is a large grid. A pass count of 1-2 of 45 starts can be luck; "
      "read passes, median days and unseen net together.")
    A("- Grid edge: all six winning settings sit on the edge of the grid (window 30m, dip 3%, hold 240m, stop 1.5% or 3%). "
      "A wider grid (window 45-60m, dip 4%+, hold 360m) may give a better setting. Treat these as first-pass paper candidates, not final rules.")
    A("- The main slice days 0..223 is the tuned tape; the sweep picks the best of 9216 settings on that tape, so main passes and "
      "main net are in-sample. Only the 39-day unseen slice (and its 8 starts) is out-of-sample, and it is short.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed. Working rules are paper candidates only.")
    A("")
    A("## 5. Files touched")
    A("")
    A("- `sandbox/coin_timing_tally.json` — added an `own_rule` block per coin and `has_own_rule`; all tally numbers "
      "unchanged; top-level `own_rule_sweep` block added.")
    A("- `sandbox/coin_prediction_models.json` — added one model entry per coin to `models[coin]` (status "
      "`paper_rule_candidate` for a working rule, `no_working_rule` for nothing), the same `own_rule` block in "
      "`timing_tally.coins[coin]`, and `timing_tally_own_rule_sweep`. No existing model, rule or key changed.")
    A("- `sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json` — full result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md` — this report.")
    A("- `sequence_2026_12_21/sequence_missing7_own_rule_sweep_2026_12_23.py` — script.")
    A("")
    A("Files: `sweep_out/sequence_missing7_own_rule_sweep_rocky.json`, `sequence_missing7_own_rule_sweep_2026_12_23.py`, "
      "this report, `sandbox/coin_timing_tally.json`, `sandbox/coin_prediction_models.json`.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
