"""AVAXUSD dip: walk-forward check of the two-slot idea and a depth-line change (Rocky).

Paper only.  No live file, config, book, console field or bot changed.
sent:false.  No book started.

Rule under test (same as the sizing study): AVAX/USD, 1m bars, 15-minute
drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (the
push price), goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties,
0.08% round trip contest cost.

Tape: race_bars_back.npz, 263 days (days 0..262, 2026-01-01..2026-09-20
UTC, 378,720 bars).  Last bar day is day 262.

Walk-forward split (one pass over the tape, every scored day in one block
only):
  Train windows grow before each unseen block (history only; nothing is
  fitted on them):
    fold 1: train days 0..17  (18 days)  -> unseen block days 18..47  (30 days)
    fold 2: train days 0..47  (48 days)  -> unseen block days 48..91  (44 days)
    fold 3: train days 0..91  (92 days)  -> unseen block days 123..175 (53 days)
    fold 4: train days 0..91 + 123..175 (145 days) -> unseen block days
            176..223 (48 days)
  Holdout days 92..122 are never read (the bars are masked before any use).
  Days 224..262 were the unseen half of the last study (b6bef5b) and are
  not scored again.  Unseen blocks cover 175 days and 47 raw AVAX signals;
  every day is in exactly one block.

New variant (stated before the run):
  market_size_1pos_depth2500 = the sizing study's market size rule with one
  position and total cap $1,000, but the 15-minute depth line is $2,500
  instead of $5,000.  Why: in the sizing study the $5,000 depth line
  (race_grid.TIERS['1k']['depth']) caused 10 of the 12 slices below $1,000
  and the -$13.20 net cost, while the rotation thin hour ($5,000 top slot)
  cut only 2 signals.  $2,500 is the middle rotation slot in rotation.py.
  One setting changes.  The rotation thin hour line stays $5,000 and the
  AVAX spread factor stays 1.0 (spread_table AVAX 0.03485% < default 0.08%).

Variants:
  1. base_1000_1pos            : control, 1 position, full $1,000.
  2. fixed_500_2pos            : up to 2 positions at $500 each, total $1,000.
  3. market_size_1pos_5k       : market size, 1 position, depth line $5,000
                                 (last study's market rule, rerun on blocks).
  4. market_size_2pos_5k       : market size, up to 2 positions, depth line
                                 $5,000, total open notional capped $1,000.
  5. market_size_1pos_depth2500: new variant described above.

Scoring, per variant, per unseen block:
  - Contest walk: fresh $1,000 at the block start, target $1,120 (+12%),
    floor $970 (-3%), pass = target before any floor touch.  Floor is
    checked on the marked book at each entry (each open position at its
    worst mark from that bar to its exit) and on the realised balance
    after each close; target is checked on the realised balance after
    each close.  A pass or floor touch stops the block walk.
  - Open walk: same fresh $1,000 and same trades, no target or floor stop
    (all block signals traded).  Shown so the raw net and trade count are
    visible next to the contest result.
  Each block is scored once; totals add the four blocks.
"""
from __future__ import annotations

import collections
import json
import math
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_size_2026_12_21 as Z
import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
SPREAD_TABLE = HERE / "spread_table.json"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_walkforward_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_WALKFORWARD_ROCKY_REPORT.md"

N_TAPE = 263
LAST_BAR_DAY = 262
N_TUNED = 224
HOLD = 90
G_PCT = 5.0
STOP_PCT = 2.0
COST_RT = 0.0008
SLOT_USD = 1000.0
MIN_ORDER = 100.0
ROT_SLOTS = (1000.0, 2500.0, 5000.0)
ROT_FULL = 5000.0
DEPTH_GATE_5K = 5000.0
DEPTH_GATE_ALT = 2500.0
SPREAD_DEFAULT_PCT = 0.08
DT0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
HOLD0, HOLD1 = 92, 123                 # holdout days 92..122, never read
LAST0, LAST1 = 224, 263                # days 224..262 scored in b6bef5b

FOLDS = [
    dict(fold=1, train=[(0, 18)], block=(18, 48)),
    dict(fold=2, train=[(0, 48)], block=(48, 92)),
    dict(fold=3, train=[(0, 92)], block=(123, 176)),
    dict(fold=4, train=[(0, 92), (123, 176)], block=(176, 224)),
]

VARIANTS = [
    dict(key="base_1000_1pos",
         label="Base control: 1 position, full $1,000",
         gate=DEPTH_GATE_5K,
         cfg=dict(max_positions=1, mode="fixed", per_pos=1000.0,
                  cap=1000.0, min_order=0.0)),
    dict(key="fixed_500_2pos",
         label="Two slots at $500 each (2 x $500, cap $1,000)",
         gate=DEPTH_GATE_5K,
         cfg=dict(max_positions=2, mode="fixed", per_pos=500.0,
                  cap=1000.0, min_order=0.0)),
    dict(key="market_size_1pos_5k",
         label="Market size, 1 position, depth line $5,000",
         gate=DEPTH_GATE_5K,
         cfg=dict(max_positions=1, mode="market", per_pos=None,
                  cap=1000.0, min_order=MIN_ORDER)),
    dict(key="market_size_2pos_5k",
         label="Market size, up to 2 positions, depth line $5,000",
         gate=DEPTH_GATE_5K,
         cfg=dict(max_positions=2, mode="market", per_pos=None,
                  cap=1000.0, min_order=MIN_ORDER)),
    dict(key="market_size_1pos_depth2500",
         label="NEW: Market size, 1 position, depth line $2,500",
         gate=DEPTH_GATE_ALT,
         cfg=dict(max_positions=1, mode="market", per_pos=None,
                  cap=1000.0, min_order=MIN_ORDER)),
]
VARIANT_ORDER = [v["key"] for v in VARIANTS]
VLABEL = {v["key"]: v["label"] for v in VARIANTS}


def _date(day):
    return (DT0 + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(bar):
    return (DT0 + timedelta(minutes=int(bar))).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_masked():
    """Load days 0..223 only and mask holdout days 92..122 to NaN/invalid
    before any signal, score or trade touches them."""
    a = Z.load_slice(0, N_TUNED)
    m = np.zeros(N_TUNED * 1440, dtype=bool)
    m[HOLD0 * 1440:HOLD1 * 1440] = True
    for k in ("O", "H", "L", "C", "V"):
        a[k][m] = np.nan
    a["valid"] = a["valid"] & ~m
    a["OK"] = a["OK"] & ~m
    a["holdout_mask"] = m
    return a


def rotation_thin_hour(arr, days):
    """rotation.py thin hour per day, holdout days left out of the 7-day
    window (days before the entry day only; never the day itself)."""
    c = arr["C"].reshape(days, 1440)
    v = arr["V"].reshape(days, 1440)
    ok = arr["valid"].reshape(days, 1440)
    usd = np.where(ok, c * v, 0.0)
    hourly = usd.reshape(days, 24, 60).sum(axis=2)
    hs = set(range(HOLD0, HOLD1))
    thin = np.full(days, np.nan)
    for d in range(1, days):
        lo = max(0, d - 7)
        use = [x for x in range(lo, d) if x not in hs]
        if not use:
            continue
        thin[d] = float(np.percentile(
            np.concatenate([hourly[x] for x in use]), 10))
    return thin


def score_trades(trades, arr, days, spread_info, depth_gate):
    thin = rotation_thin_hour(arr, days)
    a15 = Z.avg15_series(arr)
    sp_cost = spread_info["avax_avg_pct"]
    sp_def = spread_info["default_round_trip_pct"]
    spread_factor = min(1.0, sp_def / sp_cost) if sp_cost > 0 else 1.0
    for tr in trades:
        d = tr["entry_day"]
        th = float(thin[d]) if d >= 1 and np.isfinite(thin[d]) else None
        av = float(a15[tr["trigger_bar"]])
        rot_f = 1.0 if th is None else min(1.0, th / ROT_FULL)
        depth_f = min(1.0, av / depth_gate) if av > 0 else 0.0
        raw = SLOT_USD * rot_f * depth_f * spread_factor
        sl = max(MIN_ORDER, math.floor(raw + 1e-9))
        sl = min(sl, SLOT_USD)
        tr["thin_hour_usd"] = None if th is None else round(th, 2)
        tr["avg15_usd"] = round(av, 2)
        tr["rot_factor"] = round(rot_f, 6)
        tr["depth_factor"] = round(depth_f, 6)
        tr["spread_factor"] = round(spread_factor, 6)
        tr["depth_gate_usd"] = float(depth_gate)
        tr["market_slice_usd"] = float(sl)
        tr["slice_below_1000"] = bool(sl < SLOT_USD - 1e-9)
    return {"thin_hour_series": thin, "avg15_series": a15,
            "spread_factor": spread_factor}


def fold_meta(f):
    tr = "; ".join(f"{_date(a)}..{_date(b - 1)} ({b - a} d)"
                   for a, b in f["train"])
    return {
        "fold": f["fold"],
        "train_windows": [{"start_day": a, "end_day": b - 1,
                           "start": _date(a), "end": _date(b - 1),
                           "days": b - a} for a, b in f["train"]],
        "train_text": tr,
        "train_days": sum(b - a for a, b in f["train"]),
        "block": {"start_day": f["block"][0], "end_day": f["block"][1] - 1,
                  "start": _date(f["block"][0]),
                  "end": _date(f["block"][1] - 1),
                  "days": f["block"][1] - f["block"][0]},
    }


def _trade_rec(p, rank):
    return {
        "trade_no": rank,
        "signal_idx": int(p["signal_idx"]),
        "entry_date": _date(p["entry_day"]),
        "entry_iso": _iso(p["entry_minute"]),
        "entry_day": int(p["entry_day"]),
        "entry_px": round(float(p["entry_px"]), 6),
        "exit_date": _date(p["exit_day"]),
        "exit_iso": _iso(p["exit_minute"]),
        "exit_day": int(p["exit_day"]),
        "outcome": p["outcome"],
        "gross_pct": p["gross_pct"],
        "net_pct": round(float(p["net_pct"]), 4),
        "order_usd": round(float(p["order_usd"]), 2),
        "market_slice_usd": round(float(p["market_slice_usd"]), 2),
        "slice_below_1000": bool(p["slice_below_1000"]),
        "pnl_usd": round(float(p["pnl_usd"]), 4),
        "balance_before": p["balance_before"],
        "worst_mark_usd": p["worst_mark_usd"],
        "balance_after": round(p["balance_before"] + p["pnl_usd"], 4),
        "open_notional_after_usd": p.get("open_notional_after_usd"),
    }


def eval_variant(v, trades_by_gate, arr):
    trades = trades_by_gate[v["gate"]]
    rows = []
    for f in FOLDS:
        b0, b1 = f["block"]
        bt = [t for t in trades
              if b0 * 1440 <= t["entry_minute"] < b1 * 1440]
        cw = Z.run_book(bt, v["cfg"], arr, start_min=b0 * 1440,
                        start=1000.0, target=1120.0, floor=970.0)
        ow = Z.run_book(bt, v["cfg"], arr, start_min=b0 * 1440,
                        start=1000.0, target=1e18, floor=-1e18)
        orders = [float(r["order_usd"]) for r in cw["trades"]]
        below = sum(1 for o in orders if o < SLOT_USD - 1e-9)
        meta = fold_meta(f)
        row = {
            **{k: meta[k] for k in ("fold", "train_windows", "train_text",
                                    "train_days")},
            **meta["block"],
            "raw_signals": len(bt),
            "pass": bool(cw["pass"]),
            "result": cw["result"],
            "days_to_pass": cw["days"],
            "final_balance": cw["final_balance"],
            "net_usd": round(cw["final_balance"] - 1000.0, 4),
            "trades": cw["trades_executed"],
            "floor_touch": cw["floor_touch"],
            "worst_balance": cw["worst_balance"],
            "max_open_notional_usd": round(max(
                [float(r["open_notional_after_usd"])
                 for r in cw["trades"]] or [0.0]), 2),
            "skipped_slots_full": cw["skipped_slots_full"],
            "skipped_no_room": cw["skipped_no_room"],
            "orders_below_1000": below,
            "min_order_usd": round(min(orders), 2) if orders else None,
            "median_order_usd": (round(float(np.median(orders)), 2)
                                 if orders else None),
            "max_order_usd": round(max(orders), 2) if orders else None,
            "open_net_usd": round(ow["final_balance"] - 1000.0, 4),
            "open_trades": ow["trades_executed"],
            "open_worst_balance": ow["worst_balance"],
            "outcomes": dict(collections.Counter(
                r["outcome"] for r in cw["trades"])),
            "trades_list": [_trade_rec(r, i + 1)
                            for i, r in enumerate(cw["trades"])],
        }
        rows.append(row)

    passed = [r for r in rows if r["pass"]]
    pd = [r["days_to_pass"] for r in passed
          if r["days_to_pass"] is not None]
    below_total = sum(r["orders_below_1000"] for r in rows)
    taken_orders = [t["order_usd"] for r in rows for t in r["trades_list"]]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    total = {
        "blocks": len(rows),
        "block_days_total": sum(r["days"] for r in rows),
        "raw_signals_total": sum(r["raw_signals"] for r in rows),
        "passes": len(passed),
        "median_days_to_pass": (round(float(np.median(pd)), 4)
                                if pd else None),
        "net_usd": round(sum(r["net_usd"] for r in rows), 2),
        "trades": sum(r["trades"] for r in rows),
        "floor_touches": floor_n,
        "worst_balance": round(min(r["worst_balance"] for r in rows), 2),
        "open_net_usd": round(sum(r["open_net_usd"] for r in rows), 2),
        "open_trades": sum(r["open_trades"] for r in rows),
        "open_floor_touches": sum(1 for r in rows
                                  if r["open_worst_balance"] <= 970.0 + 1e-9),
        "open_worst_balance": round(min(r["open_worst_balance"]
                                        for r in rows), 2),
        "max_open_notional_usd": round(max(
            r["max_open_notional_usd"] for r in rows), 2),
        "orders_below_1000": below_total,
        "orders_below_1000_share": (round(below_total / len(taken_orders), 4)
                                    if taken_orders else 0.0),
        "min_order_usd": round(min(taken_orders), 2) if taken_orders else None,
        "median_order_usd": (round(float(np.median(taken_orders)), 2)
                             if taken_orders else None),
        "max_order_usd": round(max(taken_orders), 2) if taken_orders else None,
        "skipped_slots_full": sum(r["skipped_slots_full"] for r in rows),
        "skipped_no_room": sum(r["skipped_no_room"] for r in rows),
    }
    return {
        "label": v["label"],
        "depth_gate_usd": v["gate"],
        "config": {
            "max_positions": v["cfg"]["max_positions"],
            "size_mode": v["cfg"]["mode"],
            "fixed_order_usd": v["cfg"]["per_pos"],
            "total_open_cap_usd": v["cfg"]["cap"],
            "min_order_usd": v["cfg"]["min_order"],
        },
        "blocks": rows,
        "totals": total,
    }


def usd_signed(x):
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def main():
    t0 = time.time()
    z = np.load(str(TAPE))
    bars_n = len(z["AVAXUSD_C"])
    last_ok = np.flatnonzero(np.asarray(z["AVAXUSD_OK"]).astype(bool))
    last_bar = int(last_ok.max()) if len(last_ok) else -1
    last_day = last_bar // 1440
    last_ts = _iso(last_bar)
    print("tape bars", bars_n, "days", bars_n / 1440.0,
          "last bar day", last_day, "last bar", last_ts, flush=True)
    assert bars_n == N_TAPE * 1440 and last_day == LAST_BAR_DAY, (
        bars_n, last_day)

    arr = load_masked()
    ent_t, _ = S.gen_signals(arr, 15, 0.025, 0.25, N_TUNED * 1440, 1)
    ent_t = [int(x) for x in ent_t]
    days_ent = [t // 1440 for t in ent_t]
    assert not any(HOLD0 <= d < HOLD1 for d in days_ent), "holdout signal"
    assert all(d < N_TUNED for d in days_ent)
    print("raw signals on days 0..223 (holdout masked):", len(ent_t),
          flush=True)

    spread_info = Z.load_spread()
    assert spread_info["avax_avg_pct"] > 0
    base_trades = Z.build_trades(arr, ent_t, N_TUNED)
    # No entry or exit may touch the holdout or days 224+.
    for tr in base_trades:
        assert not (HOLD0 <= tr["entry_day"] < HOLD1), tr
        assert not (HOLD0 <= tr["exit_day"] < HOLD1), tr
        assert tr["exit_day"] < N_TUNED, tr
    # Every signal must sit in exactly one unseen block.
    blk_of = []
    for tr in base_trades:
        hit = [i for i, f in enumerate(FOLDS)
               if f["block"][0] <= tr["entry_day"] < f["block"][1]]
        assert len(hit) == 1, (tr["signal_idx"], tr["entry_day"], hit)
        blk_of.append(hit[0])
    used_days = sorted(set(days_ent))
    assert all(any(a <= d < b for a, b in
                   (f["block"] for f in FOLDS)) for d in used_days)
    blocks_days = sum(b - a for _, a, b in
                      [(f["fold"], f["block"][0], f["block"][1])
                       for f in FOLDS])
    assert blocks_days == 175, blocks_days
    assert not any(LAST0 <= d < LAST1 for d in used_days)

    trades_by_gate = {}
    for gate in (DEPTH_GATE_5K, DEPTH_GATE_ALT):
        tl = [dict(t) for t in base_trades]
        sc = score_trades(tl, arr, N_TUNED, spread_info, gate)
        trades_by_gate[gate] = tl
        print(f"gate {gate:.0f}: spread_factor {sc['spread_factor']:.4f} "
              f"signals {len(tl)}", flush=True)

    # Which slices move when the depth line goes $5,000 -> $2,500.
    diff_sig = []
    for a, b in zip(trades_by_gate[DEPTH_GATE_5K],
                    trades_by_gate[DEPTH_GATE_ALT]):
        if a["market_slice_usd"] != b["market_slice_usd"]:
            diff_sig.append({
                "signal_idx": a["signal_idx"],
                "entry_date": _date(a["entry_day"]),
                "entry_day": a["entry_day"],
                "avg15_usd": a["avg15_usd"],
                "thin_hour_usd": a["thin_hour_usd"],
                "slice_5k": a["market_slice_usd"],
                "slice_2_5k": b["market_slice_usd"],
            })
    print("slices changed by depth line:", len(diff_sig), flush=True)
    for d in diff_sig:
        print("  ", d, flush=True)

    variants = {}
    for v in VARIANTS:
        variants[v["key"]] = eval_variant(v, trades_by_gate, arr)
        tt = variants[v["key"]]["totals"]
        print(f"{v['key']:28s} pass {tt['passes']}/4 "
              f"med={tt['median_days_to_pass']} net={tt['net_usd']:8.2f} "
              f"tr={tt['trades']:2d} floors={tt['floor_touches']} "
              f"worst={tt['worst_balance']:7.2f} | open net="
              f"{tt['open_net_usd']:8.2f} tr={tt['open_trades']:2d} "
              f"ow={tt['open_worst_balance']:7.2f} below={tt['orders_below_1000']} "
              f"maxopen={tt['max_open_notional_usd']:.0f}", flush=True)

    # Cross-checks.
    b = variants["base_1000_1pos"]
    bt = b["totals"]
    assert bt["passes"] == 1 and bt["trades"] == 27, bt
    assert abs(bt["net_usd"] - 250.22) < 0.05, bt["net_usd"]
    assert bt["open_trades"] == 32, bt["open_trades"]
    assert abs(bt["open_net_usd"] - 309.28) < 0.05, bt["open_net_usd"]
    assert abs(bt["worst_balance"] - 971.96) < 0.02, bt["worst_balance"]
    bals = [r["final_balance"] for r in b["blocks"]]
    for got, exp in zip(bals, [1107.02, 992.61, 1144.54, 1006.05]):
        assert abs(got - exp) < 0.02, (got, exp)
    assert abs(bt["median_days_to_pass"] - 33.25) < 0.01, bt
    assert b["blocks"][2]["pass"] and b["blocks"][2]["days_to_pass"] == 33.25
    # Cap never broken.
    for key in VARIANT_ORDER:
        vv = variants[key]
        assert vv["totals"]["max_open_notional_usd"] <= 1000.0 + 1e-6, key
        for r in vv["blocks"]:
            assert r["max_open_notional_usd"] <= 1000.0 + 1e-6, (key, r["fold"])
    # The new variant only changes cuts on the listed signals; all are real
    # tape rows in the unseen blocks.
    assert len(diff_sig) == 10, len(diff_sig)
    # Every day in each unseen block is inside 0..223 and outside the holdout.
    for f in FOLDS:
        a0, a1 = f["block"]
        assert 0 <= a0 < a1 <= N_TUNED
        assert a1 <= HOLD0 or a0 >= HOLD1, f
    print("cross-checks OK", flush=True)

    # Verdicts against the full $1,000 control.
    base_net = bt["net_usd"]
    base_open = bt["open_net_usd"]
    verdicts = {}
    for key in VARIANT_ORDER:
        if key == "base_1000_1pos":
            verdicts[key] = {
                "verdict": "control",
                "text": ("1/4 blocks pass (33.25 days), net "
                         f"{usd_signed(base_net)} on {bt['trades']} trades, "
                         f"worst ${bt['worst_balance']:,.2f}; open walk "
                         f"{usd_signed(base_open)} on {bt['open_trades']} trades."),
            }
            continue
        tt = variants[key]["totals"]
        dn = tt["net_usd"] - base_net
        do = tt["open_net_usd"] - base_open
        if tt["passes"] < bt["passes"]:
            vd = "worse"
        elif tt["passes"] > bt["passes"]:
            vd = "better"
        elif dn > 5.0 and do > 5.0:
            vd = "better"
        elif dn < -5.0 and do < -5.0:
            vd = "worse"
        else:
            vd = "still unproven"
        verdicts[key] = {"verdict": vd, "delta_net_usd": round(dn, 2),
                         "delta_open_net_usd": round(do, 2)}

    # Texts for the verdicts.
    f5 = variants["fixed_500_2pos"]["totals"]
    m1 = variants["market_size_1pos_5k"]["totals"]
    m2 = variants["market_size_2pos_5k"]["totals"]
    md = variants["market_size_1pos_depth2500"]["totals"]
    verdicts["fixed_500_2pos"]["text"] = (
        f"Same 1/4 block pass but it took {f5['median_days_to_pass']:.2f} days "
        f"against {bt['median_days_to_pass']:.2f} for the control. Net "
        f"{usd_signed(f5['net_usd'])} against {usd_signed(base_net)} "
        f"({usd_signed(f5['net_usd'] - base_net)}), open walk "
        f"{usd_signed(f5['open_net_usd'])} against {usd_signed(base_open)} "
        f"({usd_signed(f5['open_net_usd'] - base_open)}) on {f5['trades']} trades "
        f"against {bt['trades']}. Halving the slot still halves the money.")
    verdicts["market_size_1pos_5k"]["text"] = (
        f"Same 1/4 block pass at {m1['median_days_to_pass']:.2f} days, "
        f"net {usd_signed(m1['net_usd'])} against {usd_signed(base_net)} "
        f"({usd_signed(m1['net_usd'] - base_net)}); open walk "
        f"{usd_signed(m1['open_net_usd'])} against {usd_signed(base_open)} "
        f"({usd_signed(m1['open_net_usd'] - base_open)}). The $5,000 depth line "
        f"still costs money on these blocks.")
    verdicts["market_size_2pos_5k"]["text"] = (
        f"Same 1/4 block pass at {m2['median_days_to_pass']:.2f} days, "
        f"net {usd_signed(m2['net_usd'])} against {usd_signed(base_net)} "
        f"({usd_signed(m2['net_usd'] - base_net)}); open walk "
        f"{usd_signed(m2['open_net_usd'])} against {usd_signed(base_open)} "
        f"({usd_signed(m2['open_net_usd'] - base_open)}) on {m2['trades']} trades. "
        f"The second market-size slot adds one trade and no gain.")
    verdicts["market_size_1pos_depth2500"]["text"] = (
        f"Same 1/4 block pass at {md['median_days_to_pass']:.2f} "
        f"days, net {usd_signed(md['net_usd'])} against {usd_signed(base_net)} "
        f"({usd_signed(md['net_usd'] - base_net)}); open walk "
        f"{usd_signed(md['open_net_usd'])} against {usd_signed(base_open)} "
        f"({usd_signed(md['open_net_usd'] - base_open)}) on {md['trades']} trades. "
        f"It removes the $5,000 depth-line loss "
        f"({usd_signed(md['net_usd'] - m1['net_usd'])} against market size at "
        f"$5,000) but it does not beat the full $1,000 control.")

    keep = "base_1000_1pos"

    doc = {
        "format": "scout_sequence_avaxdip_walkforward_result_v1",
        "kind": "sequence_avaxdip_walkforward_2slot_depthline_contest_1k",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rocky",
        "worker": "Rocky",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "sent": False,
        "phone_push": False,
        "branch": "sandbox-results",
        "source_report": "SEQUENCE_AVAXDIP_SIZE_ROCKY_REPORT.md",
        "tape": {
            "file": TAPE.name,
            "coin": "AVAXUSD",
            "bars": int(bars_n),
            "days": int(N_TAPE),
            "last_bar_day": int(last_day),
            "last_bar_day_date": _date(last_day),
            "last_bar_iso": last_ts,
            "ends_at": "2026-09-21T00:00:00Z",
            "holdout_days": {"start_day": HOLD0, "end_day": HOLD1 - 1,
                             "read": False,
                             "note": "bars masked to NaN/invalid before any use"},
            "scored_last_study": {"start_day": LAST0, "end_day": LAST1 - 1,
                                  "scored_again": False,
                                  "note": "days 224..262 were the unseen half of b6bef5b"},
        },
        "split": {
            "type": "walk-forward, expanding train window, unseen blocks scored once each",
            "folds": [fold_meta(f) for f in FOLDS],
            "unseen_block_days_total": blocks_days,
            "unseen_raw_signals_total": len(base_trades),
            "train_note": ("The train window is history only: nothing is fitted or picked on it. "
                           "The rule and the variant settings come from earlier studies. "
                           "There are no AVAX dip signals on days 0..17, so the first train window holds no trades. "
                           "Later train windows repeat days already scored in earlier blocks; no train day is scored."),
            "block_sizes_plain": ("Fold 1 block is 30 days, fold 2 is 44 days, fold 3 is 53 days, fold 4 is 48 days "
                                  "(about one to two months each). Fold 1 starts on day 18 because days 0..17 cover the "
                                  "15-minute dip window and the 7-day rotation lookback. Fold 2 stops at day 91 because "
                                  "day 92 starts the holdout. Fold 3 starts at day 123 (first day after the holdout). "
                                  "Fold 4 stops at day 223 so that days 224..262 (scored last time) are not scored again."),
        },
        "rule": {
            "coin": "AVAXUSD", "window_min": 15, "entry_move_pct": 2.5,
            "pullback_pct": 0.625, "goal_pct": G_PCT, "stop_pct": STOP_PCT,
            "hold_min": HOLD, "tie_rule": "stop first on same-bar tie",
            "cost_round_trip": COST_RT, "contest_slot_usd": SLOT_USD,
            "contest_path": "fresh $1,000 at each unseen block start; target $1,120 (+12%); floor $970 (-3%); pass = target before any floor touch",
        },
        "new_variant_why_before_run": (
            "The sizing study (b6bef5b) showed the 15-minute depth line at $5,000 "
            "(race_grid.TIERS['1k']['depth']) caused 10 of the 12 slices below $1,000 and the "
            "-$13.20 net cost, while the rotation thin hour ($5,000 top slot) cut only 2 signals. "
            "So one setting changes: the depth line goes from $5,000 to $2,500 (the middle "
            "rotation slot in rotation.py). One position, total cap $1,000, rotation line $5,000, "
            "spread factor 1.0 for AVAX."),
        "sizing_rule": {
            "what": "slice = floor($1,000 x rotation factor x depth factor x spread factor), minimum order $100, capped at $1,000",
            "rotation_thin_hour": "sandbox/rotation.py thin hour: p10 of hourly dollar turnover over the 7 days before the entry day (holdout days left out of the window)",
            "rotation_full_line_usd": ROT_FULL,
            "depth_avg15": "race_grid.py avg15 at the trigger bar (last closed bar before entry)",
            "depth_line_5k_variants_usd": DEPTH_GATE_5K,
            "depth_line_new_variant_usd": DEPTH_GATE_ALT,
            "spread": {
                "avax_avg_pct": spread_info["avax_avg_pct"],
                "default_round_trip_pct": SPREAD_DEFAULT_PCT,
                "spread_factor": round(
                    score_trades([], arr, N_TUNED, spread_info,
                                 DEPTH_GATE_5K)["spread_factor"], 6),
            },
            "min_order_usd": MIN_ORDER,
            "two_slot_rule": "up to 2 open positions; new order = min(slice, $1,000 - open notional); room under the $100 minimum skips the signal; each position exits on its own goal / stop / 90-minute hold",
        },
        "method": {
            "trades": "one trade per raw AVAX dip signal: entry at next 1m open, exits scanned from bar +1 for 90 bars, stop first on same-bar tie, time exit at close of the 90th bar, 0.08% round trip cost",
            "contest_walk": "fresh $1,000 at each unseen block start; realized PnL added at each close; floor checked on marked book at each entry and on realized close; target checked on realized close; pass stops the block walk",
            "open_walk": "same fresh $1,000 per block and same trades, no target or floor stop (all block signals traded)",
            "days_to_pass": "minutes from the block start to the winning close / 1440; median over passing blocks",
            "net_usd": "sum over the four blocks of (block final balance - $1,000) on the contest walk; open net is the same on the open walk",
            "scored_once": "every day is in exactly one unseen block; holdout days 92..122 are masked and never read; days 224..262 are not loaded",
            "verdict_rule": "against the full $1,000 control: better = more block passes, or same passes with more net (+$5 or more) on both the contest and open walks; worse = fewer passes, or same passes with less net (-$5 or less) on both; otherwise still unproven",
            "winner_rule": "keep the full $1,000 control unless a variant is better on the unseen blocks",
        },
        "variant_order": VARIANT_ORDER,
        "variants": variants,
        "slices_changed_by_depth_line": diff_sig,
        "per_coin_rows": [
            {
                "coin": "AVAXUSD", "variant": key, "source": "real race_bars_back.npz rows",
                "blocks": 4, "passes": variants[key]["totals"]["passes"],
                "median_days_to_pass": variants[key]["totals"]["median_days_to_pass"],
                "net_usd": variants[key]["totals"]["net_usd"],
                "trades": variants[key]["totals"]["trades"],
                "floor_touches": variants[key]["totals"]["floor_touches"],
                "worst_balance": variants[key]["totals"]["worst_balance"],
                "unseen": "all four walk-forward blocks (days 18..47, 48..91, 123..175, 176..223)",
            } for key in VARIANT_ORDER
        ],
        "verdicts": verdicts,
        "keep": keep,
        "reference_previous_study": {
            "commit": "b6bef5b", "scored_again": False,
            "tuned_days_0_223_45_starts": {
                "base_1000_1pos": {"passes": 31, "median_days": 76.25, "net_usd": 309.57, "trades": 33},
                "fixed_500_2pos": {"passes": 27, "median_days": 100.31, "net_usd": 190.75, "trades": 43},
                "market_size_1pos": {"passes": 31, "median_days": 76.25, "net_usd": 296.37, "trades": 33},
                "market_size_2pos": {"passes": 31, "median_days": 76.25, "net_usd": 294.25, "trades": 34},
            },
            "unseen_days_224_262": {
                "base_1000_1pos": {"net_usd": 56.53, "trades": 8},
                "fixed_500_2pos": {"net_usd": 28.12, "trades": 11},
                "market_size_1pos": {"net_usd": 56.53, "trades": 8},
                "market_size_2pos": {"net_usd": 56.53, "trades": 8},
            },
        },
    }
    out = json.loads(json.dumps(
        doc, default=lambda o: float(o) if isinstance(o, np.floating)
        else int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("keep:", keep, flush=True)
    for key in VARIANT_ORDER:
        print(f"{key:28s} {verdicts[key]['verdict']:16s} {verdicts[key]['text']}", flush=True)
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("elapsed", round(time.time() - t0, 2))


def build_report(doc):
    L = []
    V = doc["variants"]
    order = doc["variant_order"]
    tp = doc["tape"]
    sp = doc["split"]
    L.append("# AVAXUSD dip — walk-forward check: two-slot idea and depth-line change on the $1,000 contest path (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed. No book started.")
    L.append("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (push price), goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties, 0.08% round trip contest cost.")
    L.append("- Scout path: the turn-up close adds the watch row at the watch price; the move is the next 1m open; the push/entry is at that open (the push price), same as the AVAX watch-list path.")
    L.append("- Contest path: fresh $1,000 at each unseen block start; target $1,120 (+12%); floor $970 (-3%); pass = target before any floor touch. Floor is checked on the marked book at each entry (each open position at its worst mark from that bar to its exit) and on the realised balance after each close; target is checked on the realised balance after each close.")
    L.append("")
    L.append("## 0. Tape size and split")
    L.append("")
    L.append(f"- Tape: `{tp['file']}`, {tp['bars']:,} one-minute bars = {tp['days']} days. Day 0 is 2026-01-01 UTC. Last bar day is day {tp['last_bar_day']} ({tp['last_bar_day_date']}), last bar {tp['last_bar_iso']}; the tape ends at {tp['ends_at']}.")
    L.append(f"- Holdout days {tp['holdout_days']['start_day']}..{tp['holdout_days']['end_day']} are masked to NaN/invalid before any use and are never read.")
    L.append(f"- Days {tp['scored_last_study']['start_day']}..{tp['scored_last_study']['end_day']} were the unseen half of the last study (b6bef5b). They are not loaded and not scored again.")
    L.append("- Split: an expanding train window, then an unseen block scored once each, moving forward through the tape. A train window is history only: nothing is fitted or picked on it (the rule and variant settings come from earlier studies). Every unseen day is in exactly one block.")
    L.append("")
    L.append("| Fold | Train window (days) | Train days | Unseen block | Block days | Raw AVAX signals |")
    L.append("|---|---|---:|---|---:|---:|")
    for f in sp["folds"]:
        b = f["block"]
        blk = [r for r in V["base_1000_1pos"]["blocks"] if r["fold"] == f["fold"]][0]
        L.append(f"| {f['fold']} | {f['train_text']} | {f['train_days']} | days {b['start_day']}..{b['end_day']} ({b['start']}..{b['end']}) | {b['days']} | {blk['raw_signals']} |")
    L.append("")
    L.append(f"- Unseen blocks total: {sp['unseen_block_days_total']} days, {sp['unseen_raw_signals_total']} raw AVAX signals.")
    L.append(f"- Block sizes in plain words: {sp['block_sizes_plain']}")
    L.append(f"- Train note: {sp['train_note']}")
    L.append("")
    L.append("## 1. New variant: why before the run")
    L.append("")
    L.append(f"- {doc['new_variant_why_before_run']}")
    L.append("")
    L.append("## 2. Variants")
    L.append("")
    for key in order:
        L.append(f"- `{key}`: {V[key]['label']}.")
    L.append("")
    L.append("## 3. Unseen half: results on the four walk-forward blocks (each day scored once)")
    L.append("")
    L.append("| Variant | Blocks passed | Days to pass (median) | Net $ (contest) | Trades | Floor touches | Worst balance $ | Open net $ | Open trades | Orders below $1,000 | Max open notional $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in order:
        t = V[key]["totals"]
        med = "-" if t["median_days_to_pass"] is None else f"{t['median_days_to_pass']:.2f}"
        L.append(f"| {V[key]['label']} | {t['passes']}/{t['blocks']} | {med} | {usd_signed(t['net_usd'])} | {t['trades']} | {t['floor_touches']} | {t['worst_balance']:,.2f} | {usd_signed(t['open_net_usd'])} | {t['open_trades']} | {t['orders_below_1000']} | {t['max_open_notional_usd']:,.0f} |")
    L.append("")
    L.append("- Net $ (contest) is the sum over the four blocks of (block final balance - $1,000) on the contest walk (a pass or floor touch stops that block's walk). Open net $ is the same fresh $1,000 per block and the same trades with no target/floor stop, so the raw net and trade count show next to the contest result.")
    L.append("- All rows use real AVAXUSD tape bars (per-coin row: AVAXUSD only, no shuffle or synthetic tape).")
    L.append("- The whole scored set is the unseen half. The train windows hold no signals of their own (the first AVAX dip signal is on day 18, inside block 1), and later train windows only repeat days already scored in earlier blocks.")
    L.append("")
    L.append("## 4. Per-block rows (each block scored once, fresh $1,000)")
    L.append("")
    L.append("| Variant | Fold | Block days | Raw signals | Pass | Days to pass | Final $ (contest) | Net $ (contest) | Trades | Worst balance $ | Open net $ | Open trades |")
    L.append("|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for key in order:
        for r in V[key]["blocks"]:
            d = "-" if r["days_to_pass"] is None else f"{r['days_to_pass']:.2f}"
            L.append(f"| {V[key]['label']} | {r['fold']} | {r['start_day']}..{r['end_day']} ({r['days']} d) | {r['raw_signals']} | {'PASS' if r['pass'] else 'fail' + (' (floor)' if r['floor_touch'] else '')} | {d} | {r['final_balance']:,.2f} | {usd_signed(r['net_usd'])} | {r['trades']} | {r['worst_balance']:,.2f} | {usd_signed(r['open_net_usd'])} | {r['open_trades']} |")
    L.append("")
    L.append("## 5. Verdicts (against the full $1,000 control)")
    L.append("")
    for key in order:
        vd = doc["verdicts"][key]
        L.append(f"- `{key}` — **{vd['verdict']}**. {vd['text']}")
    L.append("")
    L.append(f"- Keep: the full $1,000 control (`{doc['keep']}`).")
    L.append("")
    L.append("## 6. Slices moved by the depth line ($5,000 -> $2,500)")
    L.append("")
    L.append("| Signal # | Entry date | avg15 $ | Thin hour $ | Slice at $5,000 | Slice at $2,500 |")
    L.append("|---:|---|---:|---:|---:|---:|")
    for d in doc["slices_changed_by_depth_line"]:
        L.append(f"| {d['signal_idx']} | {d['entry_date']} | {d['avg15_usd']:,.2f} | {d['thin_hour_usd']:,.2f} | {d['slice_5k']:,.0f} | {d['slice_2_5k']:,.0f} |")
    L.append("")
    L.append("## 7. Reference (scored once in the last study; not scored again here)")
    L.append("")
    ref = doc["reference_previous_study"]
    L.append("| Variant | Tuned days 0..223: passes/45 | Median days | Net $ | Trades | Unseen days 224..262: net $ | Trades |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    names = {"base_1000_1pos": "Base control: 1 position, full $1,000",
             "fixed_500_2pos": "Two positions at $500 each",
             "market_size_1pos": "Market size, 1 position, cap $1,000",
             "market_size_2pos": "Market size, up to 2 positions, total cap $1,000"}
    for k in ("base_1000_1pos", "fixed_500_2pos", "market_size_1pos", "market_size_2pos"):
        a = ref["tuned_days_0_223_45_starts"][k]
        u = ref["unseen_days_224_262"][k]
        L.append(f"| {names[k]} | {a['passes']}/45 | {a['median_days']:.2f} | {usd_signed(a['net_usd'])} | {a['trades']} | {usd_signed(u['net_usd'])} | {u['trades']} |")
    L.append("")
    L.append("## 8. Controls and limits")
    L.append("")
    L.append("- Each unseen day is in exactly one block; holdout days 92..122 are masked and never read; days 224..262 are not loaded. No entry or exit touches the holdout or days 224+ (checked in the script).")
    L.append("- Max open notional stays at or under $1,000 in every variant and block (checked in the script). Both two-slot variants therefore stay inside the $1,000 contest slot; the 1k tier itself lists 1 slot (`race_grid.TIERS['1k']['n_slots'] = 1`), so the two-slot rows are an off-config test you asked for.")
    L.append("- Limit 1: the sizing study (b6bef5b) read days 0..223 as its tuned half. These blocks come from those days, so they are not fresh data that no study has seen. Each block is scored once and no day is scored twice, but the rule and the two settings were chosen with this tape visible. The truly untouched 39 days (224..262) were scored once in the last study and are not scored again here.")
    L.append("- Limit 2: four blocks give four fresh $1,000 contest starts per variant, so the pass count is coarse (1/4 for the control and for most variants). The net, trade count and per-block rows carry the comparison. 47 raw signals across 175 unseen days.")
    L.append("- Limit 3: the depth line of $2,500 is the middle rotation slot in `rotation.py`; the $1,000 tier's own depth gate is $5,000 (`race_grid.TIERS['1k']['depth']`, `racer_config.json`). It is one Scout number, not a new tuned value.")
    L.append("- Limit 4: the rotation thin hour is built from the tape's own 1m bars (close x volume hourly sums) with the same formula as `sandbox/rotation.py`. The live `rotation.csv` covers 2026-09-21..2026-12-13 only, after this tape. AVAX spread in `spread_table.json` is one fixed number (updated 2026-11-15), so the spread factor is 1.0 on every entry day.")
    L.append("- Limit 5: simulation on 1m bars only. No live rule, book, bot, console or `active_setting` change. No phone push.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_walkforward_rocky.json`, `sequence_avaxdip_walkforward_2026_12_23.py`, this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
