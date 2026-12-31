"""Precompute per-coin exit models and liquidity-gate calibration for ABC test.

Reads the repaired twin cache (read-only) from C:/scout_twin/scout_sandbox.
Outputs:
  - coin_models_fit.json: per-coin goal/stop/hold fit on early tape, test later.
  - liquidity_calibration.json: rolling 60-bar dollar volume gates and
    counterfactual outcomes of skipped push candidates.
"""
from __future__ import annotations

import json
import math
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SB = Path(os.environ.get("SCOUT_SANDBOX_DIR", r"C:\scout_twin\scout_sandbox"))
OUT_DIR = Path(__file__).resolve().parent
Z = np.load(SB / "paper_twin_2026_12_29_cache.npz")
META = json.loads((SB / "paper_twin_2026_12_29_cache_meta.json").read_text(encoding="utf-8"))
O = Z["O"].astype(np.float64)
H = Z["H"].astype(np.float64)
L = Z["L"].astype(np.float64)
C = Z["C"].astype(np.float64)
V = Z["V"].astype(np.float64)
N0 = int(META["N0"])
T = int(META["T"])
START_TS = int(META["START_TS"])
COINS = list(__import__("importlib").import_module("sys").modules.get("x", []) or [])
# Coin order from the cost table / cache rows: use table pair_in_sim order.
OLD = json.loads((SB / "paper_ladder_livematch_2026_12_29.json").read_text(encoding="utf-8"))
cost_rows = OLD["exact_cost_table_used"]
COINS = [str(r["pair_in_sim"]) for r in cost_rows]
HALF = {str(r["pair_in_sim"]): float(r["total_roundtrip_pct"]) / 100.0 / 2.0
        for r in cost_rows}
CI = {c: i for i, c in enumerate(COINS)}
NCOINS = len(COINS)
assert NCOINS == C.shape[0], (NCOINS, C.shape)
BASE = json.loads((Path(os.environ.get("SCOUT_LIVE_DIR", r"C:\scout_twin\scout_sandbox"))
                   / "racer_config.json").read_text(encoding="utf-8"))["active_setting"]
BASE_GOAL = float(BASE["goal"])
BASE_STOP = float(BASE["stop"])
BASE_HOLD = int(BASE["hold"])
BASE_MV = float((BASE.get("params") or {}).get("mv") or 0.0)


def regime_profile(reg):
    if reg == "TREND_UP":
        return BASE_GOAL, BASE_STOP, 720, BASE_MV * 0.85, False
    if reg == "CHOP_RANGE":
        return BASE_GOAL * 0.75, BASE_STOP * 0.75, 240, BASE_MV * 1.25, False
    if reg == "HIGH_VOL":
        return BASE_GOAL * 0.80, BASE_STOP * 1.25, 180, BASE_MV * 1.50, False
    return BASE_GOAL * 0.60, BASE_STOP * 0.60, 120, BASE_MV * 1.75, True


# ---------------------------------------------------------------------------
# Events from the live push overlay: one candidate per (coin, minute, source).
# ---------------------------------------------------------------------------
EVENTS_BY_COIN = defaultdict(list)
for gs, evs in META["events_by_t"].items():
    g = int(gs)
    for ev in evs:
        ci = int(ev[0])
        if 0 <= ci < NCOINS and 1 <= g < N0:
            EVENTS_BY_COIN[ci].append(g)
for ci in EVENTS_BY_COIN:
    EVENTS_BY_COIN[ci] = sorted(set(EVENTS_BY_COIN[ci]))
N_EVENTS = sum(len(v) for v in EVENTS_BY_COIN.values())
print("events", N_EVENTS, "coins", len(EVENTS_BY_COIN), flush=True)

# Split: first half (days 0..69) fit; second half (days 69..end) test.
SPLIT_G = int((T // 2) // 1440 * 1440)  # day 69 -> 99,360
SPLIT_TS = START_TS + SPLIT_G * 60
print("split", SPLIT_G,
      datetime.fromtimestamp(START_TS, timezone.utc).isoformat(),
      datetime.fromtimestamp(SPLIT_TS, timezone.utc).isoformat(),
      datetime.fromtimestamp(START_TS + N0 * 60, timezone.utc).isoformat(), flush=True)


def _first_exit(ci, g, goal_pct, stop_pct, hold_min, half):
    """Independent fixed goal/stop/hold exit from bar close at g."""
    if g + 1 >= N0:
        return None
    ep = C[ci, g]
    if not (ep > 0 and np.isfinite(ep)):
        return None
    if g + 1 >= N0:
        return None
    hold = int(hold_min)
    g0 = g + 1
    g1 = min(N0, g0 + hold)
    o = O[ci, g0:g1]; h = H[ci, g0:g1]; l = L[ci, g0:g1]; c = C[ci, g0:g1]
    valid = ~((o <= 0) & (h <= 0) & (l <= 0) & (c <= 0)) & np.isfinite(c) & (c > 0)
    if not valid.any():
        return None
    stop_px = ep * (1.0 - stop_pct / 100.0)
    goal_px = ep * (1.0 + goal_pct / 100.0)
    sh = valid & (l <= stop_px)
    gh = valid & (h >= goal_px)
    si = int(np.argmax(sh)) if sh.any() else 10**9
    gi = int(np.argmax(gh)) if gh.any() else 10**9
    if si <= gi and si < 10**9:
        k = si; px = min(o[si], stop_px); kind = "stop"
    elif gi < 10**9:
        k = gi; px = max(o[gi], goal_px); kind = "goal"
    else:
        vk = np.flatnonzero(valid)
        if len(vk) == 0:
            return None
        k = int(vk[-1]); px = c[k]; kind = "time"
    if not (px > 0 and np.isfinite(px)):
        return None
    net_frac = (px / ep) * (1.0 - half) - 1.0 - half
    return {"exit_g": int(g0 + k), "kind": kind, "net_pct": net_frac * 100.0,
            "net_usd": net_frac * 1000.0}


# ---------------------------------------------------------------------------
# Per-coin models: fit on early tape, test frozen params on later tape.
# ---------------------------------------------------------------------------
GOALS = [1.5, 2.0, 2.5, 3.0, 4.0, 5.0]
STOPS = [1.0, 1.5, 2.0, 2.5, 3.0]
HOLDS = [90, 120, 180, 240, 480, 720]
COMBOS = [(g, s, h) for g in GOALS for s in STOPS for h in HOLDS]
COIN_MODELS = {}
PER_COIN_TABLE = []


def _eval_events(ci, events, goal, stop, hold, half):
    rows = []
    for g in events:
        r = _first_exit(ci, g, goal, stop, hold, half)
        if r is not None:
            rows.append(r)
    if not rows:
        return {"trades": 0, "wins": 0, "win_rate_pct": None,
                "net_usd": 0.0, "net_pct_per_trade": None}
    net = [x["net_usd"] for x in rows]
    wins = sum(1 for x in net if x > 0)
    return {"trades": len(rows), "wins": wins,
            "win_rate_pct": round(100.0 * wins / len(rows), 2),
            "net_usd": round(sum(net), 2),
            "net_pct_per_trade": round(sum(x["net_pct"] for x in rows) / len(rows), 4)}


for ci in range(NCOINS):
    coin = COINS[ci]
    half = HALF.get(coin, 0.0016925)
    evs = EVENTS_BY_COIN.get(ci, [])
    fit_ev = [g for g in evs if g < SPLIT_G]
    test_ev = [g for g in evs if g >= SPLIT_G]
    best = None
    if fit_ev:
        for (g, s, h) in COMBOS:
            r = _eval_events(ci, fit_ev, g, s, h, half)
            if r["trades"] < 1:
                continue
            score = (r["net_usd"], -abs(g - BASE_GOAL * 100), -abs(s - BASE_STOP * 100))
            if best is None or score > best[0]:
                best = (score, g, s, h, r)
    if best is None:
        gg, ss, hh = round(BASE_GOAL * 100, 3), round(BASE_STOP * 100, 3), min(BASE_HOLD, 720)
        fit_r = _eval_events(ci, fit_ev, gg, ss, hh, half) if fit_ev else \
            {"trades": 0, "wins": 0, "win_rate_pct": None, "net_usd": 0.0,
             "net_pct_per_trade": None}
        fallback = True
    else:
        _, gg, ss, hh, fit_r = best
        fallback = False
    test_r = _eval_events(ci, test_ev, gg, ss, hh, half) if test_ev else \
        {"trades": 0, "wins": 0, "win_rate_pct": None, "net_usd": 0.0,
         "net_pct_per_trade": None}
    COIN_MODELS[coin] = {"goal_pct": float(gg), "stop_pct": float(ss),
                         "hold_min": int(hh), "fallback": bool(fallback),
                         "fit": fit_r, "test": test_r}
    PER_COIN_TABLE.append({"coin": coin, **COIN_MODELS[coin]})
    print("coin", coin, "fit", fit_r, "test", test_r, "params", gg, ss, hh,
          "fallback", fallback, flush=True)

coin_out = {
    "kind": "twin_arm_b_coin_models_early_fit_later_test",
    "paper_only": True,
    "fit_window": {"start_g": 0, "end_g": SPLIT_G,
                   "start_utc": datetime.fromtimestamp(START_TS, timezone.utc).isoformat(),
                   "end_utc": datetime.fromtimestamp(SPLIT_TS, timezone.utc).isoformat()},
    "test_window": {"start_g": SPLIT_G, "end_g": N0,
                    "start_utc": datetime.fromtimestamp(SPLIT_TS, timezone.utc).isoformat(),
                    "end_utc": datetime.fromtimestamp(START_TS + N0 * 60, timezone.utc).isoformat()},
    "fit_method": "per-coin grid goal 1.5/2/2.5/3/4/5%, stop 1/1.5/2/2.5/3%, hold 90/120/180/240/480/720m; live push entry at bar close; fixed goal/stop/hold exit; per-coin measured round-trip half cost; highest fit net USD.",
    "grid": {"goals_pct": GOALS, "stops_pct": STOPS, "holds_min": HOLDS},
    "base_setting": {"goal_pct": BASE_GOAL * 100, "stop_pct": BASE_STOP * 100,
                     "hold_min": BASE_HOLD},
    "models": COIN_MODELS,
    "per_coin_table": PER_COIN_TABLE,
}
(OUT_DIR / "coin_models_fit.json").write_text(json.dumps(coin_out, indent=1), encoding="utf-8")

# ---------------------------------------------------------------------------
# Liquidity gate: rolling 60-bar dollar volume and three thresholds.
# ---------------------------------------------------------------------------
ROLL = np.zeros_like(C, dtype=np.float64)
for ci in range(NCOINS):
    dv = np.where((C[ci] > 0) & (V[ci] > 0) & np.isfinite(C[ci]) & np.isfinite(V[ci]),
                  C[ci] * V[ci], 0.0)
    cs = np.concatenate([[0.0], np.cumsum(dv)])
    roll = np.full(N0, np.nan, dtype=np.float64)
    if N0 >= 60:
        roll[59:] = cs[60:] - cs[:-60]
    ROLL[ci] = roll

THRESH = {}
for ci, coin in enumerate(COINS):
    vals = ROLL[ci]
    ok = np.isfinite(vals) & (vals > 0)
    if ok.any():
        p20 = float(np.percentile(vals[ok], 20))
        p40 = float(np.percentile(vals[ok], 40))
    else:
        p20 = p40 = 2000.0
    THRESH[coin] = {"p20_usd_per_min": round(p20, 4),
                    "p40_usd_per_min": round(p40, 4),
                    "flat2000_usd_per_min": 2000.0}


def _gate_eval(gate_name):
    """Counterfactual outcomes of push candidates blocked by one gate."""
    blocked = []
    all_rows = []
    regime_by_g = META.get("regime_by_g") or {}
    by_coin = defaultdict(lambda: {"skipped": 0, "trades": 0, "net_usd": 0.0, "wins": 0})
    for ci in range(NCOINS):
        coin = COINS[ci]
        half = HALF.get(coin, 0.0016925)
        thr = THRESH[coin][{"p20": "p20_usd_per_min", "p40": "p40_usd_per_min",
                            "flat2000": "flat2000_usd_per_min"}[gate_name]]
        for g in EVENTS_BY_COIN.get(ci, []):
            rv = ROLL[ci, g]
            if not np.isfinite(rv):
                continue
            reg = regime_by_g.get(str(g), "CHOP_RANGE")
            goal_pct, stop_pct, hold, mv, sit = regime_profile(reg)
            if sit:
                continue
            r = _first_exit(ci, g, goal_pct * 100.0, stop_pct * 100.0, hold, half)
            if r is None:
                continue
            all_rows.append((coin, reg, rv, r))
            if rv < thr:
                blocked.append((coin, reg, rv, r))
                b = by_coin[coin]
                b["skipped"] += 1
                b["trades"] += 1
                b["net_usd"] += r["net_usd"]
                if r["net_usd"] > 0:
                    b["wins"] += 1
    def _agg(rows):
        n = len(rows)
        if not n:
            return {"candidates": 0, "trades": 0, "wins": 0, "win_rate_pct": None,
                    "mean_net_pct": None, "mean_usd_per_1000": None,
                    "total_usd_per_1000": 0.0}
        wins = sum(1 for x in rows if x[3]["net_usd"] > 0)
        return {
            "candidates": n, "trades": n, "wins": wins,
            "win_rate_pct": round(100.0 * wins / n, 2),
            "mean_net_pct": round(sum(x[3]["net_pct"] for x in rows) / n, 4),
            "mean_usd_per_1000": round(sum(x[3]["net_usd"] for x in rows) / n, 2),
            "total_usd_per_1000": round(sum(x[3]["net_usd"] for x in rows), 2),
        }
    ks = sorted(by_coin, key=lambda c: (by_coin[c]["net_usd"], -by_coin[c]["skipped"]))
    return {
        "gate": gate_name,
        "all_candidates": _agg(all_rows),
        "skipped": _agg(blocked),
        "skipped_share_pct": round(100.0 * len(blocked) / max(1, len(all_rows)), 2),
        "by_coin": {c: {"skipped": by_coin[c]["skipped"],
                        "wins": by_coin[c]["wins"],
                        "net_usd_per_1000": round(by_coin[c]["net_usd"], 2)}
                    for c in ks},
    }

liq_out = {
    "kind": "twin_arm_c_liquidity_gate_calibration",
    "paper_only": True,
    "roll_window_bars": 60,
    "dollar_volume": "close * volume, summed over trailing 60 one-minute bars",
    "thresholds": THRESH,
    "gates": {name: _gate_eval(name) for name in ("p20", "p40", "flat2000")},
    "method": "push candidates only; baseline live regime exit fixed goal/stop/hold; per-coin measured half spread; each blocked candidate priced alone on $1,000 notional; no floor/trend exit.",
}
(OUT_DIR / "liquidity_calibration.json").write_text(json.dumps(liq_out, indent=1), encoding="utf-8")
print("wrote", OUT_DIR / "coin_models_fit.json", OUT_DIR / "liquidity_calibration.json")
