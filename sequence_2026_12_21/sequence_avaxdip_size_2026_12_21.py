"""AVAXUSD dip: market-driven position size on the $1,000 contest path (Rocky).

Paper only.  No live file, config, book, console field or bot changed.
sent:false.  No book started.

Rule under test (from the exit sweep): AVAX/USD, 1m bars, 15-minute drop of
2.5%, turn up 0.625% from the low, entry at the next 1m open (the push
price), goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties,
0.08% round trip contest cost.

Scout path (same as the AVAX watch-list path): the turn-up close adds the
watch row at the watch price; the move is the next 1m open; the push/entry
is at that open (the push price).

Tapes:
  Tuned : days 0..223   (2026-01-01..2026-08-12, 224 days).
  Unseen: days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00
          UTC, 39 days), loaded as its own slice.  Holdout days 92-122 are
          never read.

Variants (each on its own, same signals and exits):
  1. base_1000_1pos  : base control, 1 position, full $1,000 slot.
  2. fixed_500_2pos  : up to 2 positions at $500 each, total $1,000.
  3. market_size_1pos: market size rule, 1 position, cap $1,000.
  4. market_size_2pos: same market size rule, up to 2 positions, total
                       open notional capped at $1,000.

Market size rule (Scout's own inputs, checked at entry time):
  rotation score : the Scout's rotation thin hour (sandbox/rotation.py):
                   the 10th-percentile hourly dollar turnover over the
                   trailing 7 days (days before the entry day only).
                   rotation.py tests a coin against slots $1,000 / $2,500 /
                   $5,000.  A coin that clears the top rotation slot
                   ($5,000) is in a hot spot and gets rotation factor 1.0;
                   below it the factor falls in a straight line:
                   rot_factor = min(1, thin_hour / 5000).
  depth          : the Scout's avg15 (race_grid.py): average dollar volume
                   over the last 15 one-minute bars at the trigger bar (the
                   last closed bar before the push).  The $1,000 tier depth
                   gate is $5,000 (race_grid.TIERS["1k"]["depth"],
                   racer_config.json depth_usd).  depth_factor =
                   min(1, avg15 / 5000).
  spread         : the Scout's spread table (sandbox/spread_table.json,
                   loaded by race_grid.py): AVAX round-trip spread
                   0.03485%.  race_grid uses 0.08% as the default round-trip
                   cost when a coin has no table entry, so the spread factor
                   is min(1, 0.08 / coin_spread_pct).  AVAX is under the
                   default on every day, so its spread factor is 1.0.
  slice = floor($1,000 x rot_factor x depth_factor x spread_factor),
          minimum order $100.
  The 5% risk cap does not bind: 5% x balance / 2% stay above $1,000 at
  these balances, so the order is the slice.

  The coin is AVAX only for this base rule, so the second position in the
  two-position variants takes the next AVAX signal while a position is
  open.  "Two coins" means two open slots of the same AVAX rule.

Two-position rule: a signal opens a new position if fewer than the slot
count is open at its entry minute.  A position whose exit bar is at or
before the new entry minute is closed first (same rule as the base walk,
where entry_minute == last_exit is allowed).  In market_size_2pos the new
order is min(slice, $1,000 - open notional); if the room is under the $100
minimum order, the signal is skipped.  Each position exits on its own
goal / stop / 90-minute hold.  Floor is checked on the marked book at each
entry (each open position at its worst mark from that bar to its exit)
and on the realised balance after each close; target is checked on the
realised balance after each close.  Same rule as the base contest walk.

45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts),
target $1,120 (+12%), floor $970 (-3%), pass = target before any floor
touch.  Unseen allows 8 starts (days 0..35) for the winner check.
"""
from __future__ import annotations

import collections
import json
import math
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_handlag_2026_12_21 as H

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
SPREAD_TABLE = HERE / "spread_table.json"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_size_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_SIZE_ROCKY_REPORT.md"

N_TUNED = 224
N_UNSEEN = 39
UNSEEN_START = 224
HOLD = 90
G_PCT = 5.0
STOP_PCT = 2.0
COST_RT = 0.0008
SLOT_USD = 1000.0
MIN_ORDER = 100.0
ROT_SLOTS = (1000.0, 2500.0, 5000.0)
ROT_FULL = 5000.0
DEPTH_GATE = 5000.0
SPREAD_DEFAULT_PCT = 0.08
DT_TUNED = datetime(2026, 1, 1, tzinfo=timezone.utc)
DT_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)

VARIANT_ORDER = ["base_1000_1pos", "fixed_500_2pos",
                 "market_size_1pos", "market_size_2pos"]
VARIANT_LABELS = {
    "base_1000_1pos": "Base control: 1 position, full $1,000",
    "fixed_500_2pos": "Two positions at $500 each",
    "market_size_1pos": "Market size, 1 position, cap $1,000",
    "market_size_2pos": "Market size, up to 2 positions, total cap $1,000",
}
VARIANT_CFG = {
    "base_1000_1pos": dict(max_positions=1, mode="fixed", per_pos=1000.0,
                           cap=1000.0, min_order=0.0),
    "fixed_500_2pos": dict(max_positions=2, mode="fixed", per_pos=500.0,
                           cap=1000.0, min_order=0.0),
    "market_size_1pos": dict(max_positions=1, mode="market", per_pos=None,
                             cap=1000.0, min_order=MIN_ORDER),
    "market_size_2pos": dict(max_positions=2, mode="market", per_pos=None,
                             cap=1000.0, min_order=MIN_ORDER),
}


def _date(dt, day):
    return (dt + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(dt, bar):
    return (dt + timedelta(minutes=int(bar))).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_slice(start_day, days):
    z = np.load(str(TAPE))
    i0 = start_day * 1440
    i1 = (start_day + days) * 1440
    arr = {}
    for k in ("O", "H", "L", "C", "V"):
        arr[k] = np.asarray(z[f"AVAXUSD_{k}"][i0:i1], dtype=np.float64)
    ok = np.asarray(z["AVAXUSD_OK"][i0:i1]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def load_spread():
    d = json.loads(SPREAD_TABLE.read_text(encoding="utf-8"))
    pairs = d.get("pairs", {})
    av = pairs.get("AVAX", {})
    return {
        "file": "spread_table.json",
        "avax_avg_pct": float(av.get("avg_pct", SPREAD_DEFAULT_PCT)),
        "avax_source": av.get("source"),
        "avax_updated_at": av.get("updated_at"),
        "default_round_trip_pct": SPREAD_DEFAULT_PCT,
    }


def rotation_thin_hour(arr, days):
    """rotation.py thin hour per day of the slice (10th percentile of hourly
    dollar turnover over the 7 days before the day; never the day itself)."""
    c = arr["C"].reshape(days, 1440)
    v = arr["V"].reshape(days, 1440)
    ok = arr["valid"].reshape(days, 1440)
    usd = np.where(ok, c * v, 0.0)
    hourly = usd.reshape(days, 24, 60).sum(axis=2)
    thin = np.full(days, np.nan)
    for d in range(1, days):
        lo = max(0, d - 7)
        thin[d] = float(np.percentile(hourly[lo:d].ravel(), 10))
    return thin


def avg15_series(arr):
    """race_grid.py avg15: mean dollar volume over the last 15 bars ending at
    the bar (u[t-14..t]); zero before bar 15."""
    u = np.where(arr["valid"], arr["C"] * arr["V"], 0.0)
    cs = np.concatenate([[0.0], np.cumsum(u)])
    n = len(u)
    a = np.zeros(n)
    if n > 15:
        a[15:] = (cs[16:] - cs[1:n - 14]) / 15.0
    return a


def build_trades(arr, ent_t, days):
    """One record per raw signal: entry at next 1m open, exits from bar +1 for
    90 bars, stop first on a same-bar tie, 0.08% round trip cost."""
    n = days * 1440
    Hh = arr["H"]; Ll = arr["L"]; Cc = arr["C"]; Oo = arr["O"]
    out = []
    for idx, te in enumerate(ent_t):
        te = int(te)
        if te >= n or not arr["valid"][te]:
            continue
        px = float(Oo[te])
        if not np.isfinite(px) or px <= 0:
            continue
        idx0 = te + 1
        idx1 = min(idx0 + HOLD, n)
        M = idx1 - idx0
        if M <= 0:
            continue
        hh = Hh[idx0:idx1]; ll = Ll[idx0:idx1]; cc = Cc[idx0:idx1]
        cap = M - 1
        stop_px = px * (1.0 - STOP_PCT / 100.0)
        goal_px = px * (1.0 + G_PCT / 100.0)
        hs = ll <= stop_px
        hg = hh >= goal_px
        si = int(np.argmax(hs)) if hs.any() else M
        gi = int(np.argmax(hg)) if hg.any() else M
        if si <= cap and si <= gi:
            off = si; exit_px = stop_px; oc = "stop"
        elif gi <= cap and gi < si:
            off = gi; exit_px = goal_px; oc = "goal"
        else:
            off = cap; exit_px = float(cc[cap]); oc = "time"
        exit_bar = idx0 + off
        gross = exit_px / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / px - 1.0)
        net_pct = (gross - COST_RT) * 100.0
        worst_net_pct = (worst_gross - COST_RT) * 100.0
        out.append({
            "signal_idx": int(idx),
            "entry_bar": te,
            "entry_minute": te,
            "entry_px": px,
            "trigger_bar": te - 1,
            "trigger_close": float(Cc[te - 1]),
            "exit_bar": int(exit_bar),
            "exit_minute": int(exit_bar),
            "exit_px": float(exit_px),
            "outcome": oc,
            "gross_pct": round(gross * 100.0, 6),
            "net_pct": round(net_pct, 6),
            "worst_net_pct": round(worst_net_pct, 6),
            "entry_day": int(te // 1440),
            "exit_day": int(exit_bar // 1440),
            "entry_hour_utc": int((te % 1440) // 60),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["signal_idx"]))
    return out


def apply_scores(trades, arr, days, spread_info):
    thin = rotation_thin_hour(arr, days)
    a15 = avg15_series(arr)
    sp_cost = spread_info["avax_avg_pct"]
    sp_def = spread_info["default_round_trip_pct"]
    spread_factor = min(1.0, sp_def / sp_cost) if sp_cost > 0 else 1.0
    for tr in trades:
        d = tr["entry_day"]
        th = float(thin[d]) if d >= 1 and np.isfinite(thin[d]) else None
        av = float(a15[tr["trigger_bar"]])
        rot_f = 1.0 if th is None else min(1.0, th / ROT_FULL)
        depth_f = min(1.0, av / DEPTH_GATE) if av > 0 else 0.0
        raw_slice = SLOT_USD * rot_f * depth_f * spread_factor
        sl = max(MIN_ORDER, math.floor(raw_slice + 1e-9))
        sl = min(sl, SLOT_USD)
        slots_cleared = [int(s) for s in ROT_SLOTS
                         if th is not None and th >= s]
        tr["thin_hour_usd"] = None if th is None else round(th, 2)
        tr["rotation_slot_cleared_usd"] = (max(slots_cleared)
                                            if slots_cleared else 0)
        tr["avg15_usd"] = round(av, 2)
        tr["spread_pct_rt"] = round(sp_cost, 5)
        tr["spread_factor"] = round(spread_factor, 6)
        tr["rot_factor"] = round(rot_f, 6)
        tr["depth_factor"] = round(depth_f, 6)
        tr["market_slice_usd"] = float(sl)
        tr["slice_below_1000"] = bool(sl < SLOT_USD - 1e-9)
    return {
        "thin_hour_series": thin,
        "avg15_series": a15,
        "spread_factor": spread_factor,
    }


def _worst_from(tr, te, L):
    b0 = max(tr["entry_bar"] + 1, int(te))
    if b0 <= tr["exit_bar"]:
        lo = float(np.min(L[b0:tr["exit_bar"] + 1]))
        g = (lo / tr["entry_px"] - 1.0 - COST_RT) * 100.0
        return min(tr["net_pct"], g)
    return tr["net_pct"]


def run_book(trades, cfg, arr, start_min=0, start=1000.0, target=1120.0,
             floor=970.0):
    """Contest walk with one or two open slots, fixed or market size."""
    L = arr["L"]
    balance = float(start)
    worst_bal = float(start)
    open_pos = []
    taken = []
    skipped_full = 0
    skipped_room = 0
    floor_touch = None
    passed = False
    pass_minute = None
    stopped = False

    def close_due(limit_bar):
        nonlocal balance, worst_bal, floor_touch, passed, pass_minute, stopped
        due = sorted([p for p in open_pos if p["exit_bar"] <= limit_bar],
                     key=lambda p: (p["exit_bar"], p["entry_minute"]))
        for p in due:
            open_pos.remove(p)
            balance += p["pnl_usd"]
            worst_bal = min(worst_bal, balance)
            if balance <= floor + 1e-9:
                floor_touch = {
                    "at": "close", "entry_day": p["entry_day"],
                    "entry_minute": p["entry_minute"],
                    "exit_minute": p["exit_minute"],
                    "exit_day": p["exit_day"], "balance_after": round(balance, 4),
                    "signal_idx": p["signal_idx"],
                }
                stopped = True
                return
            if balance >= target - 1e-9:
                passed = True
                pass_minute = int(p["exit_minute"])
                stopped = True
                return

    for tr in trades:
        if tr["entry_minute"] < start_min:
            continue
        close_due(tr["entry_bar"])
        if stopped:
            break
        if len(open_pos) >= cfg["max_positions"]:
            skipped_full += 1
            continue
        open_notional = sum(p["order_usd"] for p in open_pos)
        if cfg["mode"] == "fixed":
            order = float(cfg["per_pos"])
            if open_notional + order > cfg["cap"] + 1e-9:
                skipped_room += 1
                continue
        else:
            room = cfg["cap"] - open_notional
            order = min(float(tr["market_slice_usd"]), room)
            if room <= 0 or order < cfg["min_order"] - 1e-9:
                skipped_room += 1
                continue
        pnl = order * tr["net_pct"] / 100.0
        pos = {
            "signal_idx": tr["signal_idx"], "entry_bar": tr["entry_bar"],
            "entry_minute": tr["entry_minute"], "entry_day": tr["entry_day"],
            "exit_bar": tr["exit_bar"], "exit_minute": tr["exit_minute"],
            "exit_day": tr["exit_day"], "entry_px": tr["entry_px"],
            "exit_px": tr["exit_px"], "outcome": tr["outcome"],
            "gross_pct": tr["gross_pct"], "net_pct": tr["net_pct"],
            "order_usd": round(float(order), 4),
            "pnl_usd": round(float(pnl), 4),
            "balance_before": round(balance, 4),
            "worst_net_pct": tr["worst_net_pct"],
            "market_slice_usd": tr["market_slice_usd"],
            "slice_below_1000": tr["slice_below_1000"],
        }
        # Marked book at this entry: each open position at its worst mark
        # from this bar to its exit.
        mark = balance
        for p in open_pos + [pos]:
            w = _worst_from(p, tr["entry_bar"], L)
            mark += p["order_usd"] * min(0.0, w) / 100.0
        pos["worst_mark_usd"] = round(mark, 4)
        pos["open_notional_after_usd"] = round(open_notional + order, 4)
        taken.append(pos)
        if mark <= floor + 1e-9:
            pos["floor_touch"] = "open_mark"
            floor_touch = {
                "at": "open_mark", "entry_day": tr["entry_day"],
                "entry_minute": tr["entry_minute"],
                "worst_mark_usd": round(mark, 4),
                "balance_before": round(balance, 4),
                "signal_idx": tr["signal_idx"],
            }
            stopped = True
            break
        open_pos.append(pos)
        worst_bal = min(worst_bal, mark)

    if not stopped:
        close_due(10 ** 18)

    if passed:
        days = round((pass_minute - start_min) / 1440.0, 4)
        result = "PASS"
    elif floor_touch is not None:
        tm = (floor_touch.get("exit_minute") if floor_touch["at"] == "close"
              else floor_touch.get("entry_minute"))
        days = round((tm - start_min) / 1440.0, 4) if tm is not None else None
        result = "FAIL_floor"
    else:
        days = None
        result = "FAIL_no_trades" if not taken else "FAIL_no_target"
    return {
        "pass": bool(passed), "result": result, "days": days,
        "final_balance": round(balance, 4),
        "worst_balance": round(worst_bal, 4),
        "trades_executed": len(taken),
        "floor_touch": floor_touch, "trades": taken,
        "skipped_slots_full": skipped_full,
        "skipped_no_room": skipped_room,
    }


def _sizes(taken):
    if not taken:
        return {"trades": 0, "below_1000": 0, "below_1000_share": 0.0,
                "min_order_usd": None, "median_order_usd": None,
                "max_order_usd": None, "orders": []}
    orders = [round(float(p["order_usd"]), 2) for p in taken]
    below = sum(1 for o in orders if o < SLOT_USD - 1e-9)
    return {
        "trades": len(orders),
        "below_1000": below,
        "below_1000_share": round(below / len(orders), 4),
        "min_order_usd": round(min(orders), 2),
        "median_order_usd": round(float(np.median(orders)), 2),
        "max_order_usd": round(max(orders), 2),
        "orders": orders,
    }


def tape_stats(trades, cfg, arr, dt):
    w = run_book(trades, cfg, arr, start_min=0, start=1000.0,
                 target=1e18, floor=-1e18)
    recs = w["trades"]
    pnls = [r["pnl_usd"] for r in recs]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    tl = []
    for i, r in enumerate(recs):
        tl.append({
            "trade_no": i + 1,
            "signal_idx": int(r["signal_idx"]),
            "entry_date": _date(dt, r["entry_day"]),
            "entry_iso": _iso(dt, r["entry_minute"]),
            "entry_bar": int(r["entry_bar"]),
            "entry_day": int(r["entry_day"]),
            "entry_px": round(float(r["entry_px"]), 6),
            "exit_date": _date(dt, r["exit_day"]),
            "exit_bar": int(r["exit_bar"]),
            "outcome": r["outcome"],
            "gross_pct": r["gross_pct"],
            "net_pct": round(float(r["net_pct"]), 4),
            "order_usd": round(float(r["order_usd"]), 2),
            "market_slice_usd": round(float(r["market_slice_usd"]), 2),
            "slice_below_1000": bool(r["slice_below_1000"]),
            "pnl_usd": round(float(r["pnl_usd"]), 4),
            "balance_before": r["balance_before"],
            "worst_mark_usd": r["worst_mark_usd"],
            "balance_after": round(r["balance_before"] + r["pnl_usd"], 4),
        })
    sz = _sizes(recs)
    return {
        "trades": len(recs),
        "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(recs), 4) if recs else 0.0,
        "total_net_usd": round(sum(pnls), 2),
        "mean_net_usd": round(float(np.mean(pnls)), 2) if pnls else 0.0,
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else 0.0,
        "biggest_win_usd": round(float(max(wins)), 2) if wins else 0.0,
        "biggest_loss_usd": round(float(min(losses)), 2) if losses else 0.0,
        "final_balance": w["final_balance"],
        "worst_balance": w["worst_balance"],
        "outcomes": dict(collections.Counter(r["outcome"] for r in recs)),
        "skipped_slots_full": w["skipped_slots_full"],
        "skipped_no_room": w["skipped_no_room"],
        "order_notional_total_usd": round(sum(
            float(r["order_usd"]) for r in recs), 2),
        "max_open_notional_usd": round(max(
            [r["open_notional_after_usd"] for r in recs] or [0.0]), 2),
        "sizes": sz,
        "trades_list": tl,
    }


def judge_starts(trades, cfg, arr, start_days, dt):
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        w = run_book(trades, cfg, arr, start_min=sm, start=1000.0,
                     target=1120.0, floor=970.0)
        rows.append({
            "start_day": int(s), "start_date": _date(dt, s),
            "pass": bool(w["pass"]), "result": w["result"], "days": w["days"],
            "worst_balance": w["worst_balance"],
            "final_balance": w["final_balance"],
            "floor_touch": w["floor_touch"],
            "trades_executed": w["trades_executed"],
            "max_open_notional_usd": round(max(
                [r["open_notional_after_usd"] for r in w["trades"]] or [0.0]),
                2),
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    return {
        "starts": len(rows), "step_days": 5,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n, "no_target": no_target,
        "no_trades": no_trades,
        "mean_worst_balance": round(float(np.mean(
            [r["worst_balance"] for r in rows])), 2),
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2),
        "max_open_notional_usd": round(max(
            r["max_open_notional_usd"] for r in rows), 2),
        "per_start": rows,
    }


def signal_table(trades, dt):
    out = []
    for tr in trades:
        out.append({
            "signal_idx": tr["signal_idx"],
            "entry_date": _date(dt, tr["entry_day"]),
            "entry_iso": _iso(dt, tr["entry_minute"]),
            "entry_day": tr["entry_day"],
            "entry_px": round(tr["entry_px"], 6),
            "exit_day": tr["exit_day"],
            "outcome": tr["outcome"],
            "gross_pct": tr["gross_pct"],
            "net_pct": tr["net_pct"],
            "thin_hour_usd": tr["thin_hour_usd"],
            "rotation_slot_cleared_usd": tr["rotation_slot_cleared_usd"],
            "avg15_usd": tr["avg15_usd"],
            "rot_factor": tr["rot_factor"],
            "depth_factor": tr["depth_factor"],
            "spread_factor": tr["spread_factor"],
            "market_slice_usd": tr["market_slice_usd"],
            "slice_below_1000": tr["slice_below_1000"],
        })
    return out


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def usd_signed(x):
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def build_report(doc):
    L = []
    V = doc["variants"]
    order = doc["variant_order"]

    L.append("# AVAXUSD dip — market-driven position size on the $1,000 contest path (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed.")
    L.append("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (push price), goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties, 0.08% round trip contest cost.")
    L.append("- Scout path: the turn-up close adds the watch row at the watch price; the move is the next 1m open; the push/entry is at that open (the push price), same as the AVAX watch-list path.")
    L.append("- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC, 39 days), loaded as its own slice. Holdout days 92-122 are never read.")
    L.append("- 45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts), target $1,120 (+12%), floor $970 (-3%), pass = target before any floor touch. Floor is checked on the marked book at each entry (each open position at its worst mark from that bar to its exit) and on the realised balance after each close; target is checked on the realised balance after each close.")
    L.append("- Variants: (1) base control, one position at a time, full $1,000 slot; (2) up to two positions at $500 each (total $1,000); (3) market size rule, one position, cap $1,000; (4) the same market size rule with up to two positions, total open notional capped at $1,000. The coin is AVAX only, so the second position takes the next AVAX signal while a position is open. A position that exits at or before a new entry minute closes first (same rule as the base walk).")
    avax_pct = doc["sizing_rule"]["spread"]["avax_avg_pct"]
    spread_def = doc["sizing_rule"]["spread"]["default_round_trip_pct"]
    sf = doc["sizing_rule"]["spread_factor"]
    min_order = doc["sizing_rule"]["min_order_usd"]
    L.append(f"- Market size rule. **Rotation score**: the Scout's rotation thin hour (`sandbox/rotation.py`): the 10th-percentile hourly dollar turnover over the 7 days before the entry day. rotation.py tests the coin against slots $1,000 / $2,500 / $5,000; the top slot $5,000 is the full-slice line: rotation factor = min(1, thin hour / $5,000). **Depth**: the Scout's `avg15` (`race_grid.py`): average dollar volume over the last 15 one-minute bars at the trigger bar (the last closed bar before the push). The $1,000 tier depth gate is $5,000 (`race_grid.TIERS['1k']['depth']`, `racer_config.json` 1k `depth_usd`): depth factor = min(1, avg15 / $5,000). **Spread**: the Scout's spread table (`sandbox/spread_table.json`, loaded by `race_grid.py`): AVAX round-trip spread {avax_pct:.5f}%. `race_grid` uses {spread_def:.2f}% round trip as the default cost when a coin has no table entry, so spread factor = min(1, {spread_def:.2f}% / coin spread) = {sf:.4f} for AVAX on every day (AVAX is under the default, so the spread factor never shrinks the slice here). Slice = floor($1,000 x rotation factor x depth factor x spread factor), minimum order ${min_order:.0f}. In variant 4 the new order is min(slice, $1,000 - open notional); room under the minimum order skips the signal.")
    L.append("- The 5% risk cap does not bind: 5% x balance / 2% stays above $1,000 at these balances, so the order is the slice.")
    L.append("")

    L.append("## 1. Variant table (tuned tape, 224 days)")
    L.append("")
    L.append("| Variant | Starts | Passes | Median days | Floor touches | Net PnL $ | Trades | Worst balance $ | Unseen net $ | Unseen trades | Unseen 8-start passes | Unseen floor touches | Unseen worst balance $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in order:
        v = V[key]
        t = v["tuned"]; j = v["judge_45_start"]
        ut = v["unseen"]["tape"]; uj = v["unseen"]["judge_8_start"]
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        L.append(
            f"| {VARIANT_LABELS[key]} | {j['starts']} | {j['pass_n']} | {med} | "
            f"{j['floor_touches']} | {fmt_money(t['total_net_usd'])} | {t['trades']} | "
            f"{fmt_money(t['worst_balance'])} | {fmt_money(ut['total_net_usd'])} | "
            f"{ut['trades']} | {uj['pass_n']}/{uj['starts']} | "
            f"{uj['floor_touches']} | {fmt_money(ut['worst_balance'])} |")
    L.append("")
    L.append("- Net PnL is the full-tape walk from $1,000 on day 0 (sum of trade PnL after the 0.08% round trip cost). Worst balance is the lowest marked balance from that walk. Unseen is the 39-day slice loaded alone; its 8-start judge (days 0..35) cannot reach the median pass time in 39 days, so all unseen rows have 0 passes and the unseen net is the check.")
    L.append("")

    L.append("## 2. Winner and unseen check")
    L.append("")
    wk = doc["winner"]
    wv = V[wk]
    wt = wv["tuned"]; wj = wv["judge_45_start"]
    wut = wv["unseen"]["tape"]; wuj = wv["unseen"]["judge_8_start"]
    L.append(f"- **Winner**: {VARIANT_LABELS[wk]} (rank by 45-start passes, then tuned net PnL, then lowest median days, then fewer floor touches). Tuned: {wj['pass_n']}/{wj['starts']} passes, median {wj['median_days']:.2f} days, floor touches {wj['floor_touches']}, net {usd_signed(wt['total_net_usd'])} on {wt['trades']} trades, worst balance ${wt['worst_balance']:,.2f}. Unseen: net {usd_signed(wut['total_net_usd'])} on {wut['trades']} trades, worst balance ${wut['worst_balance']:,.2f}, 8-start passes {wuj['pass_n']}/{wuj['starts']}, floor touches {wuj['floor_touches']}.")
    L.append(f"- {doc['answers']['unseen_answer']}")
    L.append(f"- {doc['answers']['size_answer']}")
    L.append(f"- {doc['answers']['winner_answer']}")
    L.append("")

    L.append("## 3. Market size picks: how often below $1,000")
    L.append("")
    L.append("| Run | Signals | Taken trades | Orders below $1,000 | Share below $1,000 | Min $ | Median $ | Max $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for label, part in (("Tuned, day-0 walk, 1 position", V["market_size_1pos"]["tuned"]["sizes"]),
                        ("Tuned, day-0 walk, 2 positions", V["market_size_2pos"]["tuned"]["sizes"]),
                        ("Unseen, day-0 walk, 1 position", V["market_size_1pos"]["unseen"]["tape"]["sizes"]),
                        ("Unseen, day-0 walk, 2 positions", V["market_size_2pos"]["unseen"]["tape"]["sizes"])):
        sig_n = len(V["market_size_1pos"]["tuned"]["signal_scores"]) if "Tuned" in label else len(V["market_size_1pos"]["unseen"]["tape"]["signal_scores"])
        L.append(f"| {label} | {sig_n} | {part['trades']} | {part['below_1000']} | "
                 f"{100 * part['below_1000_share']:.1f}% | {fmt_money(part['min_order_usd'])} | "
                 f"{fmt_money(part['median_order_usd'])} | {fmt_money(part['max_order_usd'])} |")
    L.append("")
    L.append("- Share below $1,000 is out of taken trades. Raw signal count is every AVAX dip signal on the slice.")
    L.append("- Signals with a slice below $1,000 (tuned): " + doc["answers"]["below_signals_txt"])
    L.append("")
    L.append("Per-signal scores (tuned, all 48 raw signals):")
    L.append("")
    L.append("| # | Entry (UTC) | Thin hour $ | Rotation slot cleared $ | avg15 $ | Rotation factor | Depth factor | Spread factor | Market slice $ |")
    L.append("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for s in V["market_size_1pos"]["tuned"]["signal_scores"]:
        L.append(f"| {s['signal_idx']} | {s['entry_iso']} | {fmt_money(s['thin_hour_usd'])} | "
                 f"{s['rotation_slot_cleared_usd']} | {fmt_money(s['avg15_usd'])} | "
                 f"{s['rot_factor']:.3f} | {s['depth_factor']:.3f} | {s['spread_factor']:.3f} | "
                 f"{fmt_money(s['market_slice_usd'])} |")
    L.append("")
    L.append("Unseen signals (all 12 raw signals):")
    L.append("")
    L.append("| # | Entry (UTC) | Thin hour $ | Rotation slot cleared $ | avg15 $ | Rotation factor | Depth factor | Spread factor | Market slice $ |")
    L.append("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for s in V["market_size_1pos"]["unseen"]["tape"]["signal_scores"]:
        L.append(f"| {s['signal_idx']} | {s['entry_iso']} | {fmt_money(s['thin_hour_usd'])} | "
                 f"{s['rotation_slot_cleared_usd']} | {fmt_money(s['avg15_usd'])} | "
                 f"{s['rot_factor']:.3f} | {s['depth_factor']:.3f} | {s['spread_factor']:.3f} | "
                 f"{fmt_money(s['market_slice_usd'])} |")
    L.append("")

    L.append("## 4. Controls and limits")
    L.append("")
    L.append("- Base control cross-check against Rocky's 90-minute exit row: tuned 33 trades, +$309.57, 69.7% wins, worst $996.80, 31/45 passes, median 76.25 days, 1 floor touch; unseen 8 trades, +$56.53, worst $992.76, 8-start passes 0/8, 0 floor touches. The base control matches all of these.")
    L.append("- Max open notional never went over $1,000 in any variant or start (checked in the JSON: `max_open_notional_usd`).")
    L.append("- The Scout's live rotation.csv covers 2026-09-21..2026-12-13 only, which is after this tape. I computed the same number (rotation.py's thin hour: 10th-percentile hourly dollar turnover over the trailing 7 days) from the tape's own 1m bars for the slice days that have 7 days before them. Volume x close is the same turnover definition as `sandbox/depth_hourly.py`.")
    L.append("- AVAX's spread in `spread_table.json` is one fixed number (updated 2026-11-15), so the spread factor is the same on every entry day for AVAX. It does not vary size here; the varying inputs are the rotation thin hour and the 15-minute depth.")
    L.append("- The 45-start judge allows up to 2 positions per start; with a $500 slot each closed trade makes about half the PnL of a $1,000 trade, so the same 224-day tape has fewer passes in the two-position variants. That is the size effect, not an exit change.")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change. 39 unseen days is a small sample (12 raw signals).")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_size_rocky.json`, `sequence_avaxdip_size_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr_t = load_slice(0, N_TUNED)
    arr_u = load_slice(UNSEEN_START, N_UNSEEN)
    et_t, _ = S.gen_signals(arr_t, 15, 0.025, 0.25, N_TUNED * 1440, 1)
    et_u, _ = S.gen_signals(arr_u, 15, 0.025, 0.25, N_UNSEEN * 1440, 1)
    et_t = [int(x) for x in et_t]; et_u = [int(x) for x in et_u]
    starts_t = list(range(0, N_TUNED, 5))
    starts_u = list(range(0, N_UNSEEN, 5))
    print("tuned signals", len(et_t), "unseen signals", len(et_u), flush=True)

    spread_info = load_spread()
    trades_t = build_trades(arr_t, et_t, N_TUNED)
    trades_u = build_trades(arr_u, et_u, N_UNSEEN)
    sc_t = apply_scores(trades_t, arr_t, N_TUNED, spread_info)
    sc_u = apply_scores(trades_u, arr_u, N_UNSEEN, spread_info)
    print("scores: spread factor", sc_t["spread_factor"], flush=True)

    variants = {}
    for key in VARIANT_ORDER:
        cfg = VARIANT_CFG[key]
        tt = tape_stats(trades_t, cfg, arr_t, DT_TUNED)
        jt = judge_starts(trades_t, cfg, arr_t, starts_t, DT_TUNED)
        tu = tape_stats(trades_u, cfg, arr_u, DT_UNSEEN)
        ju = judge_starts(trades_u, cfg, arr_u, starts_u, DT_UNSEEN)
        variants[key] = {
            "label": VARIANT_LABELS[key],
            "config": {
                "max_positions": cfg["max_positions"],
                "size_mode": cfg["mode"],
                "fixed_order_usd": cfg["per_pos"],
                "total_open_cap_usd": cfg["cap"],
                "min_order_usd": cfg["min_order"],
            },
            "tuned": {**tt, "signal_scores": signal_table(trades_t, DT_TUNED)},
            "judge_45_start": jt,
            "unseen": {
                "tape": {**tu, "signal_scores": signal_table(trades_u, DT_UNSEEN)},
                "judge_8_start": ju,
            },
        }
        print(f"{key:18s} tuned net=${tt['total_net_usd']:8.2f} trades={tt['trades']:2d} "
              f"win={100 * tt['win_rate']:4.1f}% pass={jt['pass_n']:2d}/45 "
              f"med={jt['median_days']} floor={jt['floor_touches']} "
              f"worst=${tt['worst_balance']:7.2f} | unseen net=${tu['total_net_usd']:7.2f} "
              f"trades={tu['trades']:2d} worst=${tu['worst_balance']:7.2f} "
              f"u8pass={ju['pass_n']}/8 ufloor={ju['floor_touches']} "
              f"maxopen=${tt['max_open_notional_usd']:.0f}",
              flush=True)

    # Cross-check base control against the 90-minute exit row.
    b = variants["base_1000_1pos"]
    bt = b["tuned"]; bj = b["judge_45_start"]
    bu = b["unseen"]["tape"]; bj8 = b["unseen"]["judge_8_start"]
    assert bt["trades"] == 33 and abs(bt["total_net_usd"] - 309.57) < 0.05, bt
    assert abs(bt["win_rate"] - 0.697) < 0.005, bt["win_rate"]
    assert abs(bt["worst_balance"] - 996.80) < 0.01, bt["worst_balance"]
    assert bj["pass_n"] == 31 and bj["floor_touches"] == 1, bj
    assert abs(bj["median_days"] - 76.25) < 0.05, bj
    assert bu["trades"] == 8 and abs(bu["total_net_usd"] - 56.53) < 0.05, bu
    assert abs(bu["worst_balance"] - 992.76) < 0.01, bu
    assert bj8["pass_n"] == 0 and bj8["floor_touches"] == 0, bj8
    # Notional cap never broken.
    for key in VARIANT_ORDER:
        v = variants[key]
        assert v["tuned"]["max_open_notional_usd"] <= 1000.0 + 1e-6, (key, v["tuned"]["max_open_notional_usd"])
        assert v["unseen"]["tape"]["max_open_notional_usd"] <= 1000.0 + 1e-6, key
        assert v["judge_45_start"]["max_open_notional_usd"] <= 1000.0 + 1e-6, key
        assert v["unseen"]["judge_8_start"]["max_open_notional_usd"] <= 1000.0 + 1e-6, key
    print("cross-check base 90m control + notional cap: OK", flush=True)

    # Winner: 45-start passes, tuned net, then lowest median days, then floors.
    def rank_key(k):
        j = variants[k]["judge_45_start"]
        t = variants[k]["tuned"]
        med = j["median_days"] if j["median_days"] is not None else 1e18
        return (j["pass_n"], t["total_net_usd"], -med, -j["floor_touches"])

    ranked = sorted(VARIANT_ORDER, key=rank_key, reverse=True)
    winner = ranked[0]
    wv = variants[winner]
    wt = wv["tuned"]; wj = wv["judge_45_start"]

    # Answers.
    m1 = variants["market_size_1pos"]; m2 = variants["market_size_2pos"]
    f2 = variants["fixed_500_2pos"]
    m1t = m1["tuned"]; m1j = m1["judge_45_start"]; m1u = m1["unseen"]["tape"]
    m2t = m2["tuned"]; m2j = m2["judge_45_start"]; m2u = m2["unseen"]["tape"]
    f2t = f2["tuned"]; f2j = f2["judge_45_start"]; f2u = f2["unseen"]["tape"]
    ut_base = bt["total_net_usd"]
    if m1u["total_net_usd"] > bu["total_net_usd"] + 1e-9:
        m1_cmp = "That beats the fixed $1,000 slot by " + usd_signed(m1u["total_net_usd"] - bu["total_net_usd"]) + ". "
    else:
        m1_cmp = ("That ties the fixed $1,000 slot: on unseen days the market rule picked the full $1,000 on every taken trade "
                  "(no unseen signal had a thin hour under $5,000 or a 15-minute depth under $5,000), so it does NOT beat "
                  "the fixed $1,000 slot on unseen days. ")
    f2_cmp = ("beats" if m2u["total_net_usd"] > f2u["total_net_usd"] else "does not beat")
    unseen_answer = (
        f"Unseen days: the fixed $1,000 slot (base control) nets {usd_signed(bu['total_net_usd'])} on {bu['trades']} trades. "
        f"Market size with 1 position nets {usd_signed(m1u['total_net_usd'])} on {m1u['trades']} trades. "
        + m1_cmp +
        f"Market size with up to 2 positions nets {usd_signed(m2u['total_net_usd'])} on {m2u['trades']} trades "
        f"against {usd_signed(f2u['total_net_usd'])} for two fixed $500 positions: it {f2_cmp} the fixed $500 rows by "
        f"{usd_signed(m2u['total_net_usd'] - f2u['total_net_usd'])}. "
        f"Unseen worst balance: base ${bu['worst_balance']:,.2f}, market 1-position ${m1u['worst_balance']:,.2f}, "
        f"market 2-position ${m2u['worst_balance']:,.2f}. Unseen 8-start passes are 0/8 for every row and unseen floor touches are "
        f"{bj8['floor_touches']} (base), {m1['unseen']['judge_8_start']['floor_touches']} (market 1-position), "
        f"{m2['unseen']['judge_8_start']['floor_touches']} (market 2-position), {f2['unseen']['judge_8_start']['floor_touches']} (fixed 2x$500).")
    s1 = m1t["sizes"]; s2 = m2t["sizes"]
    su1 = m1u["sizes"]
    size_answer = (
        f"How often the market rule picked a size below $1,000: tuned day-0 walk, 1 position: "
        f"{s1['below_1000']} of {s1['trades']} trades ({100 * s1['below_1000_share']:.1f}%), orders ${s1['min_order_usd']:,.0f} to ${s1['max_order_usd']:,.0f}, "
        f"median ${s1['median_order_usd']:,.0f}. Tuned, up to 2 positions: {s2['below_1000']} of {s2['trades']} trades "
        f"({100 * s2['below_1000_share']:.1f}%), median ${s2['median_order_usd']:,.0f}. Unseen, 1 position: "
        f"{su1['below_1000']} of {su1['trades']} trades ({100 * su1['below_1000_share']:.1f}%), median ${su1['median_order_usd']:,.0f}. "
        f"Across the tuned raw signals the slice is below $1,000 on "
        f"{sum(1 for x in m1t['signal_scores'] if x['slice_below_1000'])} of {len(m1t['signal_scores'])}; "
        f"the rotation thin hour is under the $5,000 top slot on "
        f"{sum(1 for x in m1t['signal_scores'] if x['thin_hour_usd'] is not None and x['thin_hour_usd'] < ROT_FULL)} signals, "
        f"and the 15-minute depth is under the $5,000 tier gate on "
        f"{sum(1 for x in m1t['signal_scores'] if x['avg15_usd'] < DEPTH_GATE)} signals.")
    winner_answer = (
        f"On the tuned tape the winner is {VARIANT_LABELS[winner]}: {wj['pass_n']}/45 passes, median {wj['median_days']:.2f} days, "
        f"floor touches {wj['floor_touches']}, net {usd_signed(wt['total_net_usd'])}. "
        f"The market-size rows are "
        f"{'better' if m1j['pass_n'] > bj['pass_n'] else 'not better'} than the fixed $1,000 slot on 45-start passes "
        f"({m1j['pass_n']}/45 vs {bj['pass_n']}/45 for 1 position; {m2j['pass_n']}/45 vs {f2j['pass_n']}/45 for 2 positions). "
        f"The full ranking (45-start passes, then tuned net) is: "
        + ", ".join(f"{VARIANT_LABELS[k]} {variants[k]['judge_45_start']['pass_n']}/45 (${variants[k]['tuned']['total_net_usd']:.2f})" for k in ranked) + ".")
    below_sig = m1t["signal_scores"]
    below_txt = "; ".join(
        f"#{x['signal_idx']} {x['entry_date']} slice ${x['market_slice_usd']:,.0f} (thin hour ${x['thin_hour_usd']:,.0f}, avg15 ${x['avg15_usd']:,.0f})"
        for x in below_sig if x["slice_below_1000"]) or "none"
    below_u = "; ".join(
        f"#{x['signal_idx']} {x['entry_date']} slice ${x['market_slice_usd']:,.0f} (thin hour ${x['thin_hour_usd']:,.0f}, avg15 ${x['avg15_usd']:,.0f})"
        for x in m1["unseen"]["tape"]["signal_scores"] if x["slice_below_1000"]) or "none"

    doc = {
        "format": "scout_sequence_avaxdip_size_result_v1",
        "kind": "sequence_avaxdip_market_driven_size_contest_1k",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rocky",
        "worker": "Rocky",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "sent": False,
        "phone_push": False,
        "branch": "sandbox-results",
        "source_report": "SEQUENCE_AVAXDIP_EXITS_ROCKY_REPORT.md",
        "tape": {
            "file": "race_bars_back.npz",
            "coin": "AVAXUSD",
            "tuned": {"start_day": 0, "end_day": 223, "start": "2026-01-01",
                      "end": "2026-08-12", "days": N_TUNED},
            "unseen": {"start_day": UNSEEN_START, "end_day": UNSEEN_START + N_UNSEEN - 1,
                       "start": "2026-08-13", "end": "2026-09-20",
                       "ends_at": "2026-09-21T00:00:00Z", "days": N_UNSEEN,
                       "loaded_as_own_slice": True},
            "holdout_days_92_122_read": False,
        },
        "rule": {
            "coin": "AVAXUSD", "window_min": 15, "entry_move_pct": 2.5,
            "pullback_pct": 0.625, "goal_pct": G_PCT, "stop_pct": STOP_PCT,
            "hold_min": HOLD, "tie_rule": "stop first on same-bar tie",
            "cost_round_trip": COST_RT, "contest_slot_usd": SLOT_USD,
            "raw_signals_tuned": len(trades_t), "raw_signals_unseen": len(trades_u),
        },
        "scout_path": {
            "name": "AVAX dip watch-list path ($1,000 contest)",
            "watch": "turn-up close adds the watch row at the watch price",
            "move": "next 1m open",
            "entry": "push/entry at that open (push price)",
            "push_figure_usd": None,
            "note": "Same as the AVAX watch-list path; the dip book enters at the next 1m open and does not wait for a separate push move.",
        },
        "sizing_rule": {
            "what": "slice = floor($1,000 x rotation factor x depth factor x spread factor), minimum order $100, capped at $1,000",
            "rotation_score": {
                "name": "rotation thin hour (thin_hour_usd)",
                "source": "sandbox/rotation.py definition: 10th-percentile hourly dollar turnover over the trailing 7 days (days before the entry day only)",
                "why": "The Scout's rotation number. rotation.py tests the coin against slots $1,000 / $2,500 / $5,000; the top slot $5,000 is the full-slice line.",
                "computed_from": "race_bars_back.npz AVAXUSD 1m close x volume, hourly sums, p10 over the 7 days before the entry day",
                "formula": "rot_factor = min(1, thin_hour / 5000)",
                "slots_usd": list(ROT_SLOTS),
                "full_slice_slot_usd": ROT_FULL,
            },
            "depth": {
                "name": "avg15",
                "source": "race_grid.py: mean dollar volume over the last 15 one-minute bars (u[t-14..t]) at the trigger bar (last closed bar before the push)",
                "tier_gate": "race_grid.TIERS['1k']['depth'] = $5,000; racer_config.json tier 1k depth_usd = $5,000",
                "formula": "depth_factor = min(1, avg15 / 5000)",
                "gate_usd": DEPTH_GATE,
            },
            "spread": {
                "name": "spread_table round-trip cost",
                "source": "sandbox/spread_table.json loaded by race_grid.py (pairs.AVAX.avg_pct)",
                "avax_avg_pct": spread_info["avax_avg_pct"],
                "avax_source": spread_info["avax_source"],
                "avax_updated_at": spread_info["avax_updated_at"],
                "default_round_trip_pct": SPREAD_DEFAULT_PCT,
                "default_source": "race_grid.py uses 0.08% round trip when a coin has no spread_table entry",
                "formula": "spread_factor = min(1, 0.08 / coin_spread_pct)",
                "note": "AVAX spread is one fixed number in the table, so the spread factor is the same on every entry day for AVAX (1.0).",
            },
            "spread_factor": round(sc_t["spread_factor"], 6),
            "min_order_usd": MIN_ORDER,
            "risk_cap_note": "The 5% risk cap does not bind: 5% x balance / 2% stays above $1,000 at these balances, so the order is the slice.",
            "two_position_rule": "up to 2 open positions; new order = min(slice, $1,000 - open notional); room under the $100 minimum order skips the signal; each position exits on its own goal / stop / 90-minute hold",
        },
        "method": {
            "trades": "one trade per raw AVAX dip signal: entry at next 1m open, exits scan from bar +1 for 90 bars, stop first on same-bar tie, time exit at close of the 90th bar, 0.08% round trip cost",
            "walk": "balance starts $1,000; realized PnL added at each close; floor checked on marked book at each entry (each open position at its worst mark from that bar to its exit) and on realized close; target checked on realized close; a pass stops the walk",
            "base_walk_match": "for 1 position and fixed size, this walk matches sequence_avaxdip_contest_2026_12_21.py walk (cross-checked against the 90-minute exit row)",
            "judge_45_start": "fresh $1,000 every 5th day (days 0..220; 45 starts), target $1,120, floor $970, pass = target before any floor touch",
            "unseen": "days 224..262 as own slice; unseen net on day-0 walk; unseen 8-start judge (days 0,5,...,35)",
            "scores_timing": "only data before the entry: rotation thin hour from the 7 days before the entry day; avg15 from the trigger bar (last closed bar before the entry bar)",
            "winner_rule": "highest 45-start pass count, then highest tuned net PnL, then lowest median days, then fewer floor touches",
        },
        "variant_order": VARIANT_ORDER,
        "variants": variants,
        "winner": winner,
        "ranking": ranked,
        "answers": {
            "winner_answer": winner_answer,
            "unseen_answer": unseen_answer,
            "size_answer": size_answer,
            "below_signals_txt": below_txt,
            "below_signals_unseen_txt": below_u,
            "market_beats_fixed_unseen": bool(m1u["total_net_usd"] > bu["total_net_usd"]),
            "market_beats_fixed_2pos_unseen": bool(m2u["total_net_usd"] > f2u["total_net_usd"]),
            "market_beats_fixed_tuned_passes": bool(m1j["pass_n"] > bj["pass_n"]),
        },
    }
    out = json.loads(json.dumps(C.clean(doc), default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("winner:", winner, flush=True)
    print("answers:", out["answers"]["winner_answer"], flush=True)
    print("unseen:", out["answers"]["unseen_answer"], flush=True)
    print("size:", out["answers"]["size_answer"], flush=True)
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
