#!/usr/bin/env python3
"""Paper-only tuning study 2026-12-29 on top of the live switch state.

Live state tested as the base: rules 1, 2, 3, 4, 6 ON; rule 5 OFF
(state commit 15dd179).  No live change, no restart, no phone push.  Every
output row is paper:true, sent:false, phone_push:false.

Same honest engine and cost model as paper_ladder_rules6_2026_12_29:
bar-by-bar fills, no future lows, no fills below bar open, ledger-measured
per-coin round trip (mean 0.3385%) charged half on entry and half on exit,
contest no fees, goal +5.0%, stop -2.90%, hold 240m, bank at goal, one whole
$5,000 slot cash-capped, 138 daily starts per tier, all 54 pairs, same 8x
5-day block bootstrap, same 20 runs and same seeds
sha256('2026-12-29|tier|start_day|run_idx')[:16].

Jobs:
  A: all-six-off baseline; current five-rule stack (confirm 8,128 days);
     each of rules 1,2,3,4,6 OFF alone.
  B: rule 1 cushion risk sweep 20%, 30%, 40%, 50%.
  C: rule 5 split.  5a = causal rolling last-10 paper-pick coin filter.
     5b = four BTC variants (block 1h<-1.0%, block 1h<-1.5%, block 4h
     EMA20<EMA50 trend, halve size on 1h<-1.0%).  Each tested alone.
"""
from __future__ import annotations

import bisect
import gc
import hashlib
import json
import math
import multiprocessing as mp
import random
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

SB = Path(r"C:/Users/birds/Workspace/scout_sandbox")
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
sys.path.insert(0, str(SB))

import paper_extension_bootstrap_2026_12_29 as base  # noqa: E402
import paper_extension_bootstrap_liverule_2026_12_29 as lr  # noqa: E402

OLD_JSON = SB / "paper_ladder_livematch_2026_12_29.json"
OUT_JSON = SB / "paper_rules_tune_2026_12_29.json"
OUT_REPORT = SB / "paper_rules_tune_2026_12_29.md"
OLD_RULES6_JSON = SB / "paper_ladder_rules6_2026_12_29.json"
PRIOR_EXT = SB / "paper_extension_bootstrap_2026_12_29.json"
PRIOR_LR = SB / "paper_extension_bootstrap_liverule_2026_12_29.json"
PRIOR_CAP = SB / "paper_100k_cap_extend_2026_12_29.json"
PRIOR_LADDER = SB / "paper_ladder_settled_2026_12_29.json"

T = int(lr.T)
COINS = list(lr.COINS)
STARTS = list(lr.STARTS)
RUNS = int(lr.RUNS)
BLOCK_DAYS = int(base.BLOCK_DAYS)
N_BLOCK_STARTS = int(base.N_BLOCK_STARTS)
MAX_MULT = 8
NWORKERS = 12
CI = {c: i for i, c in enumerate(COINS)}
DENVER = ZoneInfo("America/Denver")
FEES = dict(lr.FEES)
PRINCIPALS = dict(lr.PRINCIPALS)
TIERS = ("1k", "10k", "25k", "100k")
EPS = 1e-9
RISK = 0.05
COOLDOWN = int(base.COOLDOWN)
GOAL = 0.050
STOP = 0.029
HOLD = 240
CUSHION_FRAC = 0.20
BE_TRIGGER = 0.025
BE_COST = 0.0034
STREAK_STOPS = 2
COIN_WINDOW = 10
COIN_MIN_WINS = 5

CURRENT_RULES = [True, True, True, True, False, True]  # 1,2,3,4,6 ON; rule 5 OFF
VARIANT_SPECS = [
    {"tag": "baseline_all_off", "job": "A",
     "label": "Job A baseline: all six rules OFF, no filters",
     "rules": [False, False, False, False, False, False], "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "current_stack", "job": "A",
     "label": "Job A current stack: rules 1,2,3,4,6 ON, rule 5 OFF",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "rule1_off", "job": "A",
     "label": "Job A: current stack with rule 1 OFF alone",
     "rules": [False, True, True, True, False, True], "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "rule2_off", "job": "A",
     "label": "Job A: current stack with rule 2 OFF alone",
     "rules": [True, False, True, True, False, True], "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "rule3_off", "job": "A",
     "label": "Job A: current stack with rule 3 OFF alone",
     "rules": [True, True, False, True, False, True], "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "rule4_off", "job": "A",
     "label": "Job A: current stack with rule 4 OFF alone",
     "rules": [True, True, True, False, False, True], "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "rule6_off", "job": "A",
     "label": "Job A: current stack with rule 6 OFF alone",
     "rules": [True, True, True, True, False, False], "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "cushion_20", "job": "B",
     "label": "Job B: rule 1 cushion risk 20% (equals current stack)",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "cushion_30", "job": "B",
     "label": "Job B: rule 1 cushion risk 30%",
     "rules": CURRENT_RULES, "cushion": 0.30,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "cushion_40", "job": "B",
     "label": "Job B: rule 1 cushion risk 40%",
     "rules": CURRENT_RULES, "cushion": 0.40,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "cushion_50", "job": "B",
     "label": "Job B: rule 1 cushion risk 50%",
     "rules": CURRENT_RULES, "cushion": 0.50,
     "coin_mode": "off", "btc_mode": "off"},
    {"tag": "rule5a_coin_filter", "job": "C",
     "label": "Job C 5a: causal last-10-pick coin filter only, 5b OFF",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "dynamic", "btc_mode": "off"},
    {"tag": "rule5b_btc1h_below_1p0pct", "job": "C",
     "label": "Job C 5b(i): block buys when BTC 1h < -1.0%, 5a OFF",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "block_1p0"},
    {"tag": "rule5b_btc1h_below_1p5pct", "job": "C",
     "label": "Job C 5b(ii): block buys when BTC 1h < -1.5%, 5a OFF",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "block_1p5"},
    {"tag": "rule5b_btc4h_trend", "job": "C",
     "label": "Job C 5b(iii): block buys when BTC 4h EMA20<EMA50, 5a OFF",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "block_4h"},
    {"tag": "rule5b_btc1h_halve_1p0pct", "job": "C",
     "label": "Job C 5b(iv): halve size when BTC 1h < -1.0%, 5a OFF",
     "rules": CURRENT_RULES, "cushion": 0.20,
     "coin_mode": "off", "btc_mode": "halve_1p0"},
]
VARIANT_TAGS = tuple(s["tag"] for s in VARIANT_SPECS)

SWITCH_KEYS = {
    1: ("rule1_cushion_on", "cushion sizing"),
    2: ("rule2_coast_on", "coast near finish"),
    3: ("rule3_breakeven_on", "break-even stop"),
    4: ("rule4_streak_on", "losing-streak breaker"),
    5: ("rule5_filter_on", "coin + BTC 1h filter"),
    6: ("rule6_one_open_on", "max 1 open trade"),
}


def flags():
    return {"paper": True, "sent": False, "phone_push": False}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def mean(xs):
    return float(statistics.mean(xs)) if xs else None


def median(xs):
    return float(statistics.median(xs)) if xs else None


# ---------------------------------------------------------------------------
# Cost table: reuse the corrected measured table from the old study file
# ---------------------------------------------------------------------------

def load_cost_table():
    old = json.load(open(OLD_JSON, encoding="utf-8"))
    table = old["exact_cost_table_used"]
    half_by_coin = {}
    vals = []
    for r in table:
        key = str(r["pair_in_sim"])
        total = float(r["total_roundtrip_pct"])
        vals.append(total)
        half_by_coin[key] = total / 100.0 / 2.0
    if len(half_by_coin) != len(COINS):
        missing = [c for c in COINS if c not in half_by_coin]
        raise RuntimeError(f"cost table mismatch missing {missing}")
    summary = {
        "source": str(OLD_JSON),
        "source_field": "exact_cost_table_used",
        "coins": len(table),
        "mean_roundtrip_pct": round(float(statistics.mean(vals)), 4),
        "median_roundtrip_pct": round(float(statistics.median(vals)), 4),
        "min_roundtrip_pct": round(float(min(vals)), 4),
        "max_roundtrip_pct": round(float(max(vals)), 4),
        "charge_rule": "per-coin total round-trip charged half on entry and half on exit",
        "table": table,
        **flags(),
    }
    return summary, half_by_coin


# ---------------------------------------------------------------------------
# Rule 5 stand-ins: live poor-coin snapshot + causal BTC 1h EMA20/50
# ---------------------------------------------------------------------------

def build_poor_snapshot():
    sys.path.insert(0, str(LIVE))
    import contest_rules6 as r6
    out = {}
    for pair in COINS:
        _p = pair[:-3] + "/USD"
        if pair == "XDGUSD":
            _p = "DOGE/USD"
        st = r6.coin_matrix_stats(_p)
        v = r6.is_coin_poor(st)
        out[pair] = {
            "coin": v.get("coin") or pair[:-3],
            "judged": int(v.get("judged") or 0),
            "wins": int(v.get("wins") or 0),
            "stops": int(v.get("stops") or 0),
            "losses": int(v.get("losses") or 0),
            "poor": bool(v.get("poor")),
            "paper": True, "sent": False, "phone_push": False,
        }
    return out


def build_btc_features(bars, N0, t_start_global):
    """Causal BTC features from completed closes on the same tape.

    ret1h[i] = close of previous completed 1m bar / close 60m before it - 1.
    trend4h[i] = 1 when EMA20 < EMA50 on completed 4h closes (at least 50).
    """
    C = np.asarray(bars["BTCUSD"]["C"], dtype=np.float64)
    ret1h = np.zeros(N0, dtype=np.float64)
    if N0 > 61:
        ret1h[61:] = C[60:N0 - 1] / C[:N0 - 61] - 1.0
    T0 = int(t_start_global)
    ts = T0 + np.arange(N0, dtype=np.int64) * 60
    blocks = ts // 14400  # 4-hour UTC blocks
    bounds = np.r_[0, np.flatnonzero(np.diff(blocks)) + 1, N0]
    Bn = len(bounds) - 1
    bc = C[bounds[1:] - 1]
    a20 = 2.0 / 21.0
    a50 = 2.0 / 51.0
    e20_after = np.empty(Bn, dtype=np.float64)
    e50_after = np.empty(Bn, dtype=np.float64)
    e20 = e50 = float(bc[0]) if Bn else 0.0
    for k in range(Bn):
        if k > 0:
            e20 = e20 + a20 * (float(bc[k]) - e20)
            e50 = e50 + a50 * (float(bc[k]) - e50)
        e20_after[k] = e20
        e50_after[k] = e50
    down = np.zeros(N0, dtype=np.uint8)
    for k in range(Bn):
        if k >= 50:  # completed blocks 0..k-1, need at least 50 closes
            d = 1 if e20_after[k - 1] < e50_after[k - 1] else 0
            down[bounds[k]:bounds[k + 1]] = d
    return ret1h, down


# ---------------------------------------------------------------------------
# Fast single-slot honest engine with rules 1-6
# ---------------------------------------------------------------------------

_W = {}


def init_worker(specs):
    from multiprocessing import shared_memory
    handles = {}
    arrs = {}
    for key, spc in specs.items():
        shm = shared_memory.SharedMemory(name=spc["name"])
        arrs[key] = np.ndarray(tuple(spc["shape"]), dtype=np.dtype(spc["dtype"]),
                               buffer=shm.buf)
        handles[key] = shm
    bars = {}
    px = {}
    fee = {}
    for i, c in enumerate(COINS):
        bars[c] = {k: arrs[k][i] for k in ("O", "H", "L", "C", "V")}
        px[c] = arrs["px"][i]
        fee[c] = float(arrs["fee"][i])
    SIG = arrs["sig"]
    sig_by_t = {}
    for i, c in enumerate(COINS):
        for t in np.flatnonzero(SIG[i]):
            sig_by_t.setdefault(int(t), []).append(c)
    orig_mask = np.zeros(T, dtype=bool)
    for t in sig_by_t:
        if 0 <= t < T:
            orig_mask[t] = True
    _W.clear()
    _W.update({"handles": handles, "bars": bars, "px": px, "fee": fee,
               "sig_by_t": sig_by_t, "orig_sig_mask": orig_mask,
               "N0": arrs["O"].shape[1], "dhour": arrs["dhour"],
               "btc_ret1h": arrs["btcr"], "btc_4h_down": arrs["btc4d"]})


def _first(mask, start=0):
    if len(mask) == 0:
        return -1
    w = np.flatnonzero(mask)
    if len(w) == 0:
        return -1
    i = int(w[0])
    return i if i >= start else -1


def run_window_fast(W, event_times, start_j, end_j, state, cfg,
                    idx_map=None, counters=None):
    bars = W["bars"]; px = W["px"]; fee = W["fee"]
    signals = W["sig_by_t"]; dhour = W["dhour"]
    btc_ret1h = W["btc_ret1h"]; btc_4h_down = W["btc_4h_down"]
    on1, on2, on3, on4, on5, on6 = cfg["rules"]
    cushion_frac = float(cfg.get("cushion_frac", CUSHION_FRAC))
    coin_mode = cfg.get("coin_mode", "off")
    btc_mode = cfg.get("btc_mode", "off")
    target = cfg["target"]; floor = cfg["floor"]
    goal = cfg["goal"]; stop = cfg["stop"]; hold = int(cfg["hold"])
    slot_usd = cfg["slot_usd"]

    def bump(k, n=1):
        if counters is not None:
            counters[k] = counters.get(k, 0) + n

    cash = float(state["cash"]) if state else 0.0
    p = None
    if state and state.get("openp"):
        p = dict(state["openp"][0])
    last_entry = dict(state["last_entry"]) if state else {}
    stop_streak = int((state or {}).get("stop_streak") or 0)
    paused = bool((state or {}).get("paused")) and on4
    paper_picks = [dict(x) for x in ((state or {}).get("paper_picks") or [])] if on4 else []
    coin_hist = {}
    coin_pending = []
    if coin_mode == "dynamic":
        coin_hist = {c: list(v) for c, v in ((state or {}).get("coin_hist") or {}).items()}
        coin_pending = [dict(x) for x in ((state or {}).get("coin_pending") or [])]
    j = int(start_j)
    end_j = int(end_j)
    event_times = np.asarray(event_times, dtype=np.int64)

    def bi(jj):
        return int(idx_map[jj]) if idx_map is not None else int(jj)

    def bar_arr(c, k, a, b):
        if idx_map is None:
            return bars[c][k][a:b]
        return bars[c][k][idx_map[a:b]]

    def out_unresolved(end_idx, cash_v, p_obj):
        return {"outcome": "unresolved", "end_idx": int(end_idx),
                "balance": cash_v,
                "cash": cash,
                "openp": ([p_obj] if p_obj is not None else []),
                "last_entry": last_entry,
                "stop_streak": stop_streak,
                "paused": bool(paused and on4),
                "paper_picks": paper_picks if on4 else [],
                "coin_hist": ({c: list(v) for c, v in coin_hist.items()}
                              if coin_mode == "dynamic" else {}),
                "coin_pending": ([dict(x) for x in coin_pending]
                                 if coin_mode == "dynamic" else []),
                **flags()}

    # ── Rule 5a causal coin track record (paper-graded picks) ───────────
    def grade_pick_from_local(ei, c, ep, start_local):
        """Outcome of a paper pick entered at local bar ei, price ep.
        Checks bars from max(start_local, ei+1) through ei+hold.
        Returns (res_at_local, outcome) or (None, None) if unresolved here.
        outcome 1 = goal first, 0 = stop first or hold expiry."""
        hold_i = int(ei) + hold
        s = max(int(start_local), int(ei) + 1, 0)
        e = min(hold_i, end_j - 1)
        if hold_i < 0 or e < s:
            return (None, None)
        Hseq = bar_arr(c, "H", s, e + 1).astype(np.float64)
        Lseq = bar_arr(c, "L", s, e + 1).astype(np.float64)
        stop_px = float(ep) * (1.0 - stop)
        goal_px = float(ep) * (1.0 + goal)
        i_st = _first(Lseq <= stop_px)
        i_gh = _first(Hseq >= goal_px)
        if i_st >= 0 and (i_gh < 0 or i_st <= i_gh):
            return (s + i_st, 0)
        if i_gh >= 0:
            return (s + i_gh, 1)
        if hold_i <= end_j - 1:
            return (hold_i, 0)
        return (None, None)

    def flush_coin_hist(jnow):
        nonlocal coin_pending
        if coin_mode != "dynamic" or not coin_pending:
            return
        keep = []
        for pp in coin_pending:
            r = pp.get("res_at")
            if r is not None and int(r) >= 0 and int(r) < int(jnow):
                c = pp["coin"]
                h = coin_hist.setdefault(c, [])
                before_poor = (len(h) >= COIN_WINDOW
                               and sum(h[-COIN_WINDOW:]) < COIN_MIN_WINS)
                h.append(int(pp["outcome"]))
                if len(h) > COIN_WINDOW:
                    del h[:-COIN_WINDOW]
                if int(pp["outcome"]):
                    bump("coin5a_paper_wins")
                else:
                    bump("coin5a_paper_losses")
                after_poor = (len(h) >= COIN_WINDOW
                              and sum(h[-COIN_WINDOW:]) < COIN_MIN_WINS)
                if before_poor and not after_poor:
                    bump("coin5a_recovers")
            else:
                keep.append(pp)
        coin_pending = keep

    def coin_is_poor(c):
        h = coin_hist.get(c)
        if not h or len(h) < COIN_WINDOW:
            return False
        return sum(h[-COIN_WINDOW:]) < COIN_MIN_WINS

    if coin_mode == "dynamic":
        # Carried pending picks: try to resolve them in this window from 0.
        for pp in coin_pending:
            if pp.get("res_at") is None:
                r, oc = grade_pick_from_local(int(pp["entry_i"]), pp["coin"],
                                              float(pp["entry_px"]), 0)
                pp["res_at"] = r
                pp["outcome"] = oc

    def finalize_unresolved(end_idx, cash_v, p_obj):
        if coin_mode == "dynamic":
            flush_coin_hist(end_j)
        return out_unresolved(end_idx, cash_v, p_obj)

    def on_real_exit(is_stop):
        nonlocal stop_streak, paused
        if not on4:
            return
        if is_stop:
            if not paused:
                stop_streak += 1
                if stop_streak >= STREAK_STOPS:
                    paused = True
                    bump("rule4_pauses")
            bump("real_stops" if stop_streak else "real_stops")
        else:
            if stop_streak > 0 and not paused:
                stop_streak = 0
            bump("real_nonstop_exits")

    def resolve_paper_picks_at(jnow):
        """Resolve open paper picks up to < jnow; return True if resumed."""
        nonlocal paused, stop_streak, paper_picks
        if not on4 or not paper_picks:
            return False
        keep = []
        resumed = False
        for pp in paper_picks:
            ei = int(pp["entry_i"])
            hold_i = ei + hold
            if jnow > hold_i:
                bump("paper_expired")
                continue
            if jnow <= ei:
                keep.append(pp)
                continue
            lim = min(hold_i, end_j - 1)
            if lim < jnow:
                bump("paper_expired")
                continue
            c = pp["coin"]
            Hseg = bar_arr(c, "H", jnow, lim + 1).astype(np.float64)
            Lseg = bar_arr(c, "L", jnow, lim + 1).astype(np.float64)
            stop_px = float(pp["stop_px"])
            goal_px = float(pp["goal_px"])
            i_st = _first(Lseg <= stop_px)
            i_gh = _first(Hseg >= goal_px)
            if i_st >= 0 and (i_gh < 0 or i_st <= i_gh):
                # paper stop: drop, stay paused
                bump("paper_stops")
                continue
            if i_gh >= 0:
                bump("paper_goals")
                resumed = True
                continue
            if hold_i <= end_j - 1 and hold_i < jnow:
                bump("paper_expired")
                continue
            # Still open at this time; keep (expiry handled when time reaches it)
            keep.append(pp)
        paper_picks = keep
        if resumed:
            paused = False
            stop_streak = 0
            paper_picks = []  # stand-in: paper-track episode closes on goal hit
            bump("rule4_resumes")
        return resumed

    def next_paper_resolution(jnow):
        """Earliest local minute >= jnow when an open paper pick resolves."""
        if not on4 or not paper_picks:
            return None
        best_i = None
        for pp in paper_picks:
            ei = int(pp["entry_i"])
            hold_i = ei + hold
            c = pp["coin"]
            if jnow > hold_i:
                cand = jnow
            elif hold_i > end_j - 1:
                # no expiry inside window; still can hit goal/stop
                lim = end_j - 1
                if lim < jnow:
                    continue
                Hseg = bar_arr(c, "H", jnow, lim + 1).astype(np.float64)
                Lseg = bar_arr(c, "L", jnow, lim + 1).astype(np.float64)
                stop_px = float(pp["stop_px"])
                goal_px = float(pp["goal_px"])
                i_st = _first(Lseg <= stop_px)
                i_gh = _first(Hseg >= goal_px)
                r = None
                if i_st >= 0 and (i_gh < 0 or i_st <= i_gh):
                    r = jnow + i_st
                elif i_gh >= 0:
                    r = jnow + i_gh
                cand = r
            else:
                lim = max(ei + 1, hold_i)
                lim = min(lim, end_j - 1)
                if jnow > lim:
                    cand = jnow
                else:
                    Hseg = bar_arr(c, "H", jnow, lim + 1).astype(np.float64)
                    Lseg = bar_arr(c, "L", jnow, lim + 1).astype(np.float64)
                    stop_px = float(pp["stop_px"])
                    goal_px = float(pp["goal_px"])
                    i_st = _first(Lseg <= stop_px)
                    i_gh = _first(Hseg >= goal_px)
                    if i_st >= 0 and (i_gh < 0 or i_st <= i_gh):
                        r = jnow + i_st
                    elif i_gh >= 0:
                        r = jnow + i_gh
                    else:
                        r = hold_i
                    cand = r
            if cand is not None and jnow <= cand <= end_j - 1:
                if best_i is None or cand < best_i:
                    best_i = cand
        return best_i

    while j < end_j:
        if p is not None:
            hold_i = int(p["entry_i"]) + hold
            last = min(end_j - 1, hold_i)
            if j > last:
                oi = bi(min(j, end_j - 1))
                c = p["coin"]
                px_c = float(bars[c]["C"][oi])
                cash += p["N"] * (px_c / p["entry_px"]) * (1.0 - p["fx"])
                on_real_exit(False)
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": min(j, end_j - 1),
                            "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": min(j, end_j - 1),
                            "balance": cash, **flags()}
                p = None
                continue

            c = p["coin"]
            chunk_last = min(last, j + 19999)
            L = chunk_last - j + 1
            if idx_map is None:
                gidx = slice(j, chunk_last + 1)
                O = bars[c]["O"][gidx].astype(np.float64)
                H = bars[c]["H"][gidx].astype(np.float64)
                Lw = bars[c]["L"][gidx].astype(np.float64)
                C = bars[c]["C"][gidx].astype(np.float64)
            else:
                gi = idx_map[j:chunk_last + 1]
                O = bars[c]["O"][gi].astype(np.float64)
                H = bars[c]["H"][gi].astype(np.float64)
                Lw = bars[c]["L"][gi].astype(np.float64)
                C = bars[c]["C"][gi].astype(np.float64)
            N = float(p["N"])
            ep = float(p["entry_px"])
            fx = float(p["fx"])
            val = N / ep * (1.0 - fx)
            stop_px = float(p.get("stop_px") or (ep * (1.0 - stop)))
            goal_px = float(p.get("goal_px") or (ep * (1.0 + goal)))
            p["goal_px"] = goal_px
            if not p.get("stop_px"):
                p["stop_px"] = stop_px

            # Rule 3: once high >= entry*1.025, move stop for the NEXT bar.
            i_be = -1
            if on3 and not p.get("be_done"):
                w_be = np.flatnonzero(H >= ep * (1.0 + BE_TRIGGER))
                if len(w_be):
                    i_be = int(w_be[0])
                    # process only through the trigger bar; stop still old here
                    chunk_last = j + i_be
                    L = i_be + 1
                    O = O[:L]; H = H[:L]; Lw = Lw[:L]; C = C[:L]

            eqO = cash + O * val
            eqL = cash + Lw * val
            eqC = cash + C * val

            cands = []
            i_fg = _first(eqO <= floor + EPS)
            if i_fg >= 0: cands.append(i_fg)
            i_st = _first(Lw <= stop_px)
            if i_st >= 0: cands.append(i_st)
            i_fl = _first(eqL <= floor + EPS)
            if i_fl >= 0: cands.append(i_fl)
            i_gh = _first(H >= goal_px)
            if i_gh >= 0: cands.append(i_gh)
            i_tc = _first(eqC >= target - EPS)
            if i_tc >= 0: cands.append(i_tc)
            i_fc = _first(eqC <= floor + EPS)
            if i_fc >= 0: cands.append(i_fc)
            hi = hold_i - j
            if 0 <= hi < L:
                cands.append(hi)
            if not cands:
                if i_be >= 0 and not p.get("be_done"):
                    p["stop_px"] = ep * (1.0 + BE_COST)
                    p["be_done"] = True
                    bump("rule3_be_moves")
                if chunk_last < last:
                    j = chunk_last + 1
                    continue
                if j >= end_j:
                    break
                oi_end = bi(end_j - 1)
                marked = cash + N * (float(bars[c]["C"][oi_end]) / ep) * (1.0 - fx)
                return finalize_unresolved(end_j - 1, marked, p)
            k = min(cands)
            t_idx = j + k
            o = float(O[k]); h = float(H[k]); lo = float(Lw[k]); cl = float(C[k])

            if eqO[k] <= floor + EPS:
                cash += N * (o / ep) * (1.0 - fx)
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            if lo <= stop_px:
                fill = min(o, stop_px)
                is_be = bool(p.get("be_done") and stop_px > ep * (1.0 - stop) + 1e-12)
                cash += N * (fill / ep) * (1.0 - fx)
                bump("be_stops" if is_be else "stops")
                on_real_exit(True)
                p = None
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            if eqL[k] <= floor + EPS:
                cash += N * (lo / ep) * (1.0 - fx)
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            if h >= goal_px:
                fill = max(o, goal_px)
                cash += N * (fill / ep) * (1.0 - fx)
                bump("goals")
                on_real_exit(False)
                p = None
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            if eqC[k] >= target - EPS:
                cash += N * (cl / ep) * (1.0 - fx)
                return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
            if eqC[k] <= floor + EPS:
                cash += N * (cl / ep) * (1.0 - fx)
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            if t_idx >= int(p["entry_i"]) + hold:
                cash += N * (cl / ep) * (1.0 - fx)
                bump("hold_exits")
                on_real_exit(False)
                p = None
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            j = t_idx + 1
            continue

        # ── Flat: paused paper tracking or next signal ────────────────────
        if j >= end_j - 1:
            break
        if coin_mode == "dynamic":
            flush_coin_hist(j)

        if on4 and paused:
            pos_sig = bisect.bisect_left(event_times, j)
            next_sig = int(event_times[pos_sig]) if pos_sig < len(event_times) else end_j
            next_res = next_paper_resolution(j)
            if next_res is not None and next_res <= next_sig and next_res <= end_j - 1:
                # Resolve at next_res: evaluate picks up to next_res (inclusive)
                resumed = resolve_paper_picks_at(next_res + 1)
                if resumed:
                    j = next_res
                    continue
                j = next_res + 1
                continue

        pos = bisect.bisect_left(event_times, j)
        if pos >= len(event_times):
            break
        j = int(event_times[pos])
        if j >= end_j - 1:
            break
        oi = bi(j)
        entered = False
        made_paper = False
        btc_block = False
        btc_halve = False
        if btc_mode == "block_1p0":
            btc_block = bool(btc_ret1h[oi] < -0.010)
        elif btc_mode == "block_1p5":
            btc_block = bool(btc_ret1h[oi] < -0.015)
        elif btc_mode == "block_4h":
            btc_block = bool(btc_4h_down[oi])
        elif btc_mode == "halve_1p0":
            btc_halve = bool(btc_ret1h[oi] < -0.010)
        for c in signals.get(oi, ()):
            px0 = float(px[c][oi])
            px_ok = (px0 > 0) and math.isfinite(px0)
            if coin_mode == "dynamic" and px_ok:
                res_at, outcome = grade_pick_from_local(j, c, px0, j + 1)
                coin_pending.append({"coin": c, "entry_i": int(j),
                                     "entry_px": float(px0),
                                     "res_at": res_at, "outcome": outcome})
            if coin_mode == "dynamic" and coin_is_poor(c):
                bump("coin5a_skip")
                continue
            le = last_entry.get(c)
            if le is not None and (j - le) < COOLDOWN:
                continue
            if not px_ok:
                continue
            if btc_block:
                if btc_mode == "block_1p0":
                    bump("btc5b_block_1p0")
                elif btc_mode == "block_1p5":
                    bump("btc5b_block_1p5")
                else:
                    bump("btc5b_block_4h")
                continue
            if cfg["rule"] == "c_live_scanner":
                if int(dhour[oi]) >= 20:
                    continue
                tgt = px0 * 1.0005
                lim = min(end_j - 1, j + 360)
                if lim < j + 1:
                    continue
                if idx_map is None:
                    seg = bars[c]["H"][j + 1:lim + 1]
                else:
                    seg = bars[c]["H"][idx_map[j + 1:lim + 1]]
                hits = np.flatnonzero(seg >= tgt)
                if len(hits) == 0:
                    continue
                entry_j = j + 1 + int(hits[0])
                e_oi = bi(entry_j)
                entry_px = max(float(bars[c]["O"][e_oi]), tgt)
            else:
                entry_j = j
                entry_px = px0

            if on4 and paused:
                # Rule 5 already passed; paper-track this pick, no real entry.
                paper_picks.append({
                    "coin": c, "entry_i": int(entry_j),
                    "entry_px": float(px0),
                    "goal_px": float(px0) * (1.0 + goal),
                    "stop_px": float(px0) * (1.0 - stop),
                })
                last_entry[c] = int(j)
                bump("paper_picks")
                made_paper = True
                continue

            if not (entry_px > 0) or not math.isfinite(entry_px):
                continue
            e_oi = bi(entry_j)
            visible = float(bars[c]["V"][e_oi]) * entry_px
            if visible <= 0:
                continue
            fee_c = float(fee[c])

            # ── Rules 1 and 2 sizing ──────────────────────────────────────
            if on1:
                intended = min(float(slot_usd),
                               cushion_frac * max(0.0, cash - floor) / stop)
                if intended < float(slot_usd) - 1e-9:
                    bump("rule1_cuts")
            else:
                intended = min(float(slot_usd), RISK * cash / stop)
            if on2:
                if cash * (1.0 + goal) >= target - EPS:
                    cap_t = max(0.0, (target - cash) / goal)
                    if cap_t < intended - 1e-9:
                        bump("rule2_coasts")
                    intended = min(intended, cap_t)
            if btc_halve:
                intended *= 0.5
                bump("btc5b_halve")
            N = min(intended, max(0.0, cash / (1.0 + fee_c)), visible)
            if N < 1e-9:
                bump("sizing_zero")
                continue
            last_entry[c] = int(j)
            cash -= N + N * fee_c
            p = {"coin": c, "entry_i": int(entry_j), "entry_px": float(entry_px),
                 "N": float(N), "fe": fee_c, "fx": fee_c,
                 "goal_px": float(entry_px) * (1.0 + goal),
                 "stop_px": float(entry_px) * (1.0 - stop),
                 "be_done": False, "peak": 0.0}
            bump("real_entries")
            entered = True
            j = int(entry_j) + 1
            break
        if entered:
            continue
        if made_paper:
            j += 1
            continue
        j += 1

    if p is not None:
        oi_end = bi(end_j - 1)
        c = p["coin"]
        marked = cash + p["N"] * (float(bars[c]["C"][oi_end]) / p["entry_px"]) * (1.0 - p["fx"])
        return finalize_unresolved(end_j - 1, marked, p)
    return finalize_unresolved(end_j - 1, cash, None)


def make_cfg(spec, tier):
    P = float(PRINCIPALS[tier])
    return {
        "rule": spec["tag"], "job": spec["job"], "label": spec["label"],
        "tier": tier, "principal": P,
        "target": P * 1.12, "floor": P * 0.97,
        "goal": GOAL, "stop": STOP, "hold": HOLD,
        "slots": 1, "slot_usd": 5000.0,
        "rules": list(spec["rules"]),
        "cushion_frac": float(spec.get("cushion", CUSHION_FRAC)),
        "coin_mode": spec.get("coin_mode", "off"),
        "btc_mode": spec.get("btc_mode", "off"),
        **flags(),
    }


def make_seed(tn, start_day, run_idx):
    key = f"2026-12-29|{tn}|{start_day}|{run_idx}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:16], 16)


def next_state(res, offset):
    opens = []
    if res.get("openp"):
        po = dict(res["openp"][0])
        po["entry_i"] = po["entry_i"] - offset
        opens = [po]
    pps = []
    for pp in res.get("paper_picks") or []:
        q = dict(pp)
        q["entry_i"] = q["entry_i"] - offset
        pps.append(q)
    hist = {c: list(v) for c, v in (res.get("coin_hist") or {}).items()}
    pend = []
    for pp in res.get("coin_pending") or []:
        q = dict(pp)
        q["entry_i"] = int(q["entry_i"]) - int(offset)
        if q.get("res_at") is not None:
            q["res_at"] = int(q["res_at"]) - int(offset)
        pend.append(q)
    return {
        "cash": res["cash"],
        "openp": opens,
        "last_entry": {c: v - offset for c, v in res["last_entry"].items()},
        "stop_streak": int(res.get("stop_streak") or 0),
        "paused": bool(res.get("paused")),
        "paper_picks": pps,
        "coin_hist": hist,
        "coin_pending": pend,
    }


def worker_boot(task):
    (tag, rule_tag, tn, start_day, run_idx, st, state_boot, allowed, cfg, n0, seed) = task
    rng = random.Random(seed)
    days_needed = (allowed + 1439) // 1440
    nblocks = (days_needed + BLOCK_DAYS - 1) // BLOCK_DAYS
    days = np.empty(nblocks * BLOCK_DAYS, dtype=np.int32)
    for k in range(nblocks):
        b = rng.randrange(N_BLOCK_STARTS)
        days[k * BLOCK_DAYS:(k + 1) * BLOCK_DAYS] = np.arange(b, b + BLOCK_DAYS, dtype=np.int32)
    days = days[:days_needed]
    idx_map = (days[:, None] * 1440 + np.arange(1440, dtype=np.int32)[None, :]).ravel()[:allowed]
    idx_map = np.ascontiguousarray(idx_map, dtype=np.int32)
    event_times = np.flatnonzero(_W["orig_sig_mask"][idx_map])
    res = run_window_fast(_W, event_times, 0, allowed, state_boot, cfg, idx_map=idx_map)
    if res["outcome"] in ("target", "loss"):
        global_end = n0 + int(res["end_idx"])
        days_total = (global_end - st) / 1440.0
        at_cap = False
    else:
        days_total = (n0 + allowed - 1 - st) / 1440.0
        at_cap = True
    return {
        "event": "bootstrap_attempt_run",
        "tag": tag, "rule": rule_tag, "tier": tn,
        "start_day": int(start_day), "run": int(run_idx), "seed": str(seed),
        "outcome": res["outcome"], "days_total": round(days_total, 6),
        "at_cap": bool(at_cap), "blocks_drawn": int(nblocks),
        "days_needed": int(days_needed), "allowed_minutes": int(allowed),
        "cap_total_days": round(MAX_MULT * T / 1440.0, 6), **flags(),
    }


def main():
    t0 = time.time()
    prior_lr = json.load(open(PRIOR_LR, encoding="utf-8"))
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}

    cost_summary, half_by_coin = load_cost_table()
    print("COST", cost_summary["coins"], "mean", cost_summary["mean_roundtrip_pct"],
          "median", cost_summary["median_roundtrip_pct"], flush=True)

    cutoff = int(prior_lr["real_extension"]["real_extension_end_ts"])
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = lr.load_extended_tape_cutoff(cutoff)
    ev_orig_T = np.array(sorted([k for k in sig_by_t.keys() if k < T]), dtype=np.int64)
    ev_ext_local = np.array(sorted([k - T for k in sig_by_t.keys() if k >= T]), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)

    t_start_global = int(base.END_TS) - (T - 1) * 60
    ts_b = time.time()
    btc_ret1h, btc_4h_down = build_btc_features(bars, N0, t_start_global)
    print("BTC 1h below -1.0% share",
          round(float(np.mean(btc_ret1h < -0.010)) * 100.0, 2),
          "%, below -1.5% share",
          round(float(np.mean(btc_ret1h < -0.015)) * 100.0, 2),
          "%, 4h EMA-down share",
          round(float(np.mean(btc_4h_down)) * 100.0, 2),
          "% sec", round(time.time() - ts_b, 1), flush=True)

    dhour = np.empty(N0, dtype=np.uint8)
    for i in range(N0):
        dhour[i] = datetime.fromtimestamp(t_start_global + i * 60, DENVER).hour

    be_rows = {}
    for tn in TIERS:
        P = PRINCIPALS[tn]; ps = prior_solved[tn]
        F = float(ps["funded_paychecks_per_attempt_F"])
        Npay = 0.096 * P; fee = FEES[tn]
        be = fee / (fee + F * Npay)
        be_rows[tn] = {
            "tier": tn, "fee_usd": fee, "funded_F": F,
            "funded_N_usd": round(Npay, 2), "F_times_N_usd": round(F * Npay, 2),
            "break_even_pass_rate": round(be, 8),
            "break_even_pct": round(be * 100.0, 4), **flags(),
        }
    print("BREAKEVEN", {k: v["break_even_pct"] for k, v in be_rows.items()}, flush=True)

    # Deterministic original tape + real extension for all variants x 4 tiers.
    phase = {}
    spec_by_tag = {s["tag"]: s for s in VARIANT_SPECS}
    for spec in VARIANT_SPECS:
        rule_tag = spec["tag"]
        for tn in TIERS:
            ts = time.time()
            cfg = make_cfg(spec, tn)
            P = cfg["principal"]
            det_pass_days = []
            orig_pass = orig_loss = orig_unres = 0
            real_pass = real_loss = real_unres = 0
            unres_states = []
            counters = {}
            W0 = {"bars": bars, "px": px, "sig_by_t": sig_by_t,
                  "dhour": dhour, "btc_ret1h": btc_ret1h,
                  "btc_4h_down": btc_4h_down, "fee": half_by_coin}
            for st in STARTS:
                start_day = st // 1440
                resT = run_window_fast(
                    W0, ev_orig_T, st, T,
                    {"cash": P, "openp": [], "last_entry": {}},
                    cfg, idx_map=None, counters=counters)
                if resT["outcome"] == "target":
                    orig_pass += 1
                    det_pass_days.append((resT["end_idx"] - st) / 1440.0)
                    continue
                if resT["outcome"] == "loss":
                    orig_loss += 1
                    continue
                orig_unres += 1
                resE = run_window_fast(
                    W0, ev_ext_local, 0, E, next_state(resT, T),
                    cfg, idx_map=idx_ext, counters=counters)
                if resE["outcome"] == "target":
                    real_pass += 1
                    det_pass_days.append((T + resE["end_idx"] - st) / 1440.0)
                    continue
                if resE["outcome"] == "loss":
                    real_loss += 1
                    continue
                real_unres += 1
                unres_states.append({
                    "start_day": start_day, "start_i": st,
                    "state": next_state(resE, E),
                    "paper_picks_open": len(resE.get("paper_picks") or []),
                    "paused": bool(resE.get("paused")),
                    **flags(),
                })
            phase[(rule_tag, tn)] = {
                "cfg": cfg, "det_pass_days": det_pass_days,
                "orig_pass": orig_pass, "orig_loss": orig_loss,
                "orig_unres": orig_unres, "real_pass": real_pass,
                "real_loss": real_loss, "real_unres": real_unres,
                "det_passes": orig_pass + real_pass,
                "det_losses": orig_loss + real_loss,
                "unres_states": unres_states,
                "counters": counters,
            }
            print("PHASE", rule_tag, tn, "orig", orig_pass, orig_loss, orig_unres,
                  "real", real_pass, real_loss, real_unres,
                  "sec", round(time.time() - ts, 1),
                  "events", {k: v for k, v in counters.items() if k in
                             ("rule1_cuts", "rule2_coasts", "rule3_be_moves",
                              "be_stops", "rule4_pauses", "rule4_resumes",
                              "paper_picks", "paper_goals", "coin5a_skip",
                              "coin5a_recovers", "coin5a_paper_wins",
                              "coin5a_paper_losses", "btc5b_block_1p0",
                              "btc5b_block_1p5", "btc5b_block_4h",
                              "btc5b_halve")}, flush=True)

    # Shared arrays for bootstrap workers.
    ts = time.time()
    O = np.stack([bars[c]["O"] for c in COINS]).astype(np.float32)
    H = np.stack([bars[c]["H"] for c in COINS]).astype(np.float32)
    L = np.stack([bars[c]["L"] for c in COINS]).astype(np.float32)
    C = np.stack([bars[c]["C"] for c in COINS]).astype(np.float32)
    V = np.stack([bars[c]["V"] for c in COINS]).astype(np.float32)
    PX = np.stack([np.asarray(px[c]) for c in COINS]).astype(np.float64)
    FEE = np.array([float(half_by_coin[c]) for c in COINS], dtype=np.float64)
    SIG = np.zeros((len(COINS), T), dtype=np.uint8)
    for j, cs in orig_sig.items():
        if 0 <= int(j) < T:
            for c in cs:
                SIG[CI[c], int(j)] = 1
    specs = {}; handles = []
    base._put_shm("O", O, specs, handles)
    base._put_shm("H", H, specs, handles)
    base._put_shm("L", L, specs, handles)
    base._put_shm("C", C, specs, handles)
    base._put_shm("V", V, specs, handles)
    base._put_shm("px", PX, specs, handles)
    base._put_shm("fee", FEE, specs, handles)
    base._put_shm("dhour", dhour, specs, handles)
    base._put_shm("sig", SIG, specs, handles)
    base._put_shm("btcr", btc_ret1h.astype(np.float64), specs, handles)
    base._put_shm("btc4d", btc_4h_down, specs, handles)
    del O, H, L, C, V, PX, FEE, SIG
    gc.collect()

    all_tasks = []
    for rule_tag in VARIANT_TAGS:
        for tn in TIERS:
            ph = phase[(rule_tag, tn)]; cfg = ph["cfg"]
            tag = f"{rule_tag}|{tn}"
            for ust in ph["unres_states"]:
                st = int(ust["start_i"]); start_day = int(ust["start_day"])
                allowed = int(st + MAX_MULT * T - N0)
                if allowed <= 0:
                    continue
                for run_idx in range(RUNS):
                    seed = make_seed(tn, start_day, run_idx)
                    all_tasks.append((tag, rule_tag, tn, start_day, run_idx, st,
                                      ust["state"], allowed, cfg, N0, seed))
    print("BOOT tasks", len(all_tasks), "workers", NWORKERS,
          "prep sec", round(time.time() - ts, 1), flush=True)

    boot_rows_by_tag = defaultdict(list)
    boot_pass_days_by_tag = defaultdict(list)
    try:
        ts_b = time.time()
        n = 0
        with mp.Pool(processes=NWORKERS, initializer=init_worker, initargs=(specs,)) as pool:
            for row in pool.imap_unordered(worker_boot, all_tasks, chunksize=2):
                tag = row["tag"]
                boot_rows_by_tag[tag].append(row)
                if row["outcome"] == "target":
                    boot_pass_days_by_tag[tag].append(float(row["days_total"]))
                n += 1
                if n % 1000 == 0:
                    print(" BOOT done", n, "/", len(all_tasks),
                          "elapsed", round(time.time() - ts_b, 1), flush=True)
        print("BOOT all done", n, "sec", round(time.time() - ts_b, 1), flush=True)
    finally:
        for shm in handles:
            try:
                shm.close(); shm.unlink()
            except Exception:
                pass

    # Summarize all variant x 4 cells.
    detail_rows = []
    for rule_tag in VARIANT_TAGS:
        spec = spec_by_tag[rule_tag]
        for tn in TIERS:
            ph = phase[(rule_tag, tn)]; cfg = ph["cfg"]
            tag = f"{rule_tag}|{tn}"
            rows = boot_rows_by_tag.get(tag, [])
            boot_passes = sum(1 for r in rows if r["outcome"] == "target")
            boot_losses = sum(1 for r in rows if r["outcome"] == "loss")
            boot_unres = sum(1 for r in rows if r["outcome"] == "unresolved")
            den = len(STARTS) * RUNS
            weighted_passes = ph["det_passes"] * RUNS + boot_passes
            weighted_losses = ph["det_losses"] * RUNS + boot_losses
            pass_share = weighted_passes / den
            floor_hit_share = weighted_losses / den
            cap_share = boot_unres / den
            floor_survival_share = 1.0 - floor_hit_share
            pass_days = ph["det_pass_days"] * RUNS + boot_pass_days_by_tag.get(tag, [])
            med = round(float(statistics.median(pass_days)), 6) if pass_days else None
            mean_d = round(float(statistics.mean(pass_days)), 6) if pass_days else None
            be = be_rows[tn]["break_even_pass_rate"]
            gap_pts = (pass_share - be) * 100.0
            row = {
                "rule_run": rule_tag, "variant_run": rule_tag,
                "job": spec["job"], "variant_label": spec["label"],
                "tier": tn, "tag": tag,
                "cap_mult": MAX_MULT,
                "cap_total_days": round(MAX_MULT * T / 1440.0, 4),
                "contest_setting": (
                    f"{rule_tag} | goal +{GOAL*100:.3f}%, stop -{STOP*100:.3f}%, "
                    f"hold {HOLD}m, bank at goal, cost per-coin mean 0.3385% RT half each side"),
                "original_tape_passes": ph["orig_pass"],
                "original_tape_floor_hits": ph["orig_loss"],
                "original_tape_unresolved": ph["orig_unres"],
                "real_extension_passes": ph["real_pass"],
                "real_extension_floor_hits": ph["real_loss"],
                "real_extension_unresolved": ph["real_unres"],
                "bootstrap_runs_per_attempt": RUNS,
                "bootstrap_attempt_runs": len(rows),
                "bootstrap_passes": boot_passes,
                "bootstrap_floor_hits": boot_losses,
                "bootstrap_unresolved_at_cap": boot_unres,
                "attempt_runs_denominator": den,
                "weighted_passes": weighted_passes,
                "weighted_floor_hits": weighted_losses,
                "pass_share": round(pass_share, 8),
                "pass_share_pct": round(pass_share * 100.0, 4),
                "floor_hit_share": round(floor_hit_share, 8),
                "floor_hit_share_pct": round(floor_hit_share * 100.0, 4),
                "floor_survival_share": round(floor_survival_share, 8),
                "floor_survival_share_pct": round(floor_survival_share * 100.0, 4),
                "cap_unresolved_share": round(cap_share, 8),
                "cap_unresolved_share_pct": round(cap_share * 100.0, 4),
                "median_days_to_pass": med,
                "mean_days_to_pass": mean_d,
                "break_even_pass_rate": round(be, 8),
                "break_even_pct": round(be * 100.0, 4),
                "gap_to_break_even_points": round(gap_pts, 4),
                "clears_break_even": bool(pass_share >= be),
                "cap_unresolved_under_1pct": bool(cap_share < 0.01),
                "flagged_cap_unresolved_over_1pct": bool(cap_share > 0.01),
                "sim_rule_events": dict(ph.get("counters") or {}),
                **flags(),
            }
            detail_rows.append(row)
            print("CELL", rule_tag, tn, f"pass {weighted_passes}/{den}={pass_share*100:.2f}%",
                  f"floor_surv {floor_survival_share*100:.2f}%",
                  f"cap {cap_share*100:.2f}%", "median", med,
                  f"BE {be*100:.2f}%", "clears", row["clears_break_even"],
                  "FLAG" if row["flagged_cap_unresolved_over_1pct"] else "", flush=True)

    # Ladders for all variants using the kept funded side.
    ladder_by_run = {}
    for rule_tag in VARIANT_TAGS:
        rung_rows = []
        by_t = {r["tier"]: r for r in detail_rows if r["rule_run"] == rule_tag}
        for tn in TIERS:
            c = by_t[tn]; ps = prior_solved[tn]
            P = PRINCIPALS[tn]; Npay = 0.096 * P; fee = FEES[tn]
            q1 = float(ps["first_climb_share_q1"])
            c1 = float(ps["first_climb_mean_days_c1"])
            F = float(ps["funded_paychecks_per_attempt_F"])
            p = float(c["pass_share"]); dc = c["median_days_to_pass"]
            finite = p > 0 and dc is not None and q1 > 0
            if finite:
                attempts = 1.0 / (p * q1)
                days = dc / (p * q1) + c1 / q1
                fees_paid = fee * attempts
                net_ext = fees_paid - Npay
            else:
                attempts = days = fees_paid = net_ext = None
            be = float(c["break_even_pass_rate"])
            rung_rows.append({
                "rule_run": rule_tag, "tier": tn,
                "contest_setting": c["contest_setting"],
                "contest_pass_share_p": p,
                "contest_pass_share_pct": c["pass_share_pct"],
                "contest_median_days_dc": dc,
                "funded_setting_kept": f"{ps['funded_size_frac']*100:.0f}% size, {ps['funded_stop']*100:.2f}% stop",
                "funded_q1": q1, "funded_c1_days": c1,
                "funded_qR": float(ps["repeat_share_qR"]),
                "funded_F": F, "net_paycheck_N_usd": round(Npay, 2), "fee_usd": fee,
                "break_even_pass_rate": round(be, 8),
                "break_even_pct": round(be * 100.0, 4),
                "gap_to_break_even_points": c["gap_to_break_even_points"],
                "clears_break_even": c["clears_break_even"],
                "floor_survival_share_pct": c["floor_survival_share_pct"],
                "cap_unresolved_share_pct": c["cap_unresolved_share_pct"],
                "expected_attempts_to_promotion": round(attempts, 4) if attempts is not None else None,
                "expected_days_to_promotion": round(days, 4) if days is not None else None,
                "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                "net_check_usd": round(Npay, 2),
                "net_external_cash_to_promotion_usd": round(net_ext, 2) if net_ext is not None else None,
                "basis": f"measured at {MAX_MULT}x cap; cap-unresolved {c['cap_unresolved_share_pct']:.2f}%",
                "flagged_cap_unresolved_over_1pct": c["flagged_cap_unresolved_over_1pct"],
                **flags(),
            })
        rung_rows.sort(key=lambda r: TIERS.index(r["tier"]))
        path_defs = [("to $10k challenge (next rung)", ["1k"]),
                     ("to $25k challenge (next rung)", ["1k", "10k"]),
                     ("to $100k challenge (next rung)", ["1k", "10k", "25k"]),
                     ("to funded $100k first net check", ["1k", "10k", "25k", "100k"])]
        rb = {r["tier"]: r for r in rung_rows}
        path_rows = []
        for label, rungs in path_defs:
            rs = [rb[t] for t in rungs]
            finite = all(r["expected_days_to_promotion"] is not None for r in rs)
            if finite:
                days = sum(r["expected_days_to_promotion"] for r in rs)
                fees_paid = sum(r["expected_fees_paid_usd"] for r in rs)
                checks = sum(r["net_check_usd"] for r in rs)
                net_ext = fees_paid - checks
            else:
                days = fees_paid = checks = net_ext = None
            path_rows.append({
                "rule_run": rule_tag, "start": "1k", "path": label,
                "rungs": "+".join(rungs),
                "expected_days": round(days, 2) if days is not None else None,
                "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                "net_checks_received_usd": round(checks, 2) if checks is not None else None,
                "net_external_cash_usd": round(net_ext, 2) if net_ext is not None else None,
                "basis": f"measured at {MAX_MULT}x cap" if finite else "not available",
                **flags(),
            })
        fail_rungs = [r["tier"] for r in rung_rows if not r["clears_break_even"]]
        min_gap = min(float(r["gap_to_break_even_points"]) for r in rung_rows)
        ladder_by_run[rule_tag] = {
            "rung_rows": rung_rows, "path_rows": path_rows,
            "total_days_to_funded_100k_first_check": path_rows[-1]["expected_days"],
            "net_external_cash_usd": path_rows[-1]["net_external_cash_usd"],
            "failing_rungs": fail_rungs,
            "all_rungs_clear_break_even": len(fail_rungs) == 0,
            "min_break_even_gap_points": round(min_gap, 4),
            "max_cap_unresolved_share_pct": max(
                float(r["cap_unresolved_share_pct"]) for r in detail_rows
                if r["rule_run"] == rule_tag),
            **flags(),
        }

    # ── Per-variant summary for Jobs A, B, C ──────────────────────────────
    variant_summary = []
    for spec in VARIANT_SPECS:
        tag = spec["tag"]
        Lr = ladder_by_run[tag]
        cells = {r["tier"]: r for r in detail_rows if r["rule_run"] == tag}
        rmap = {r["tier"]: r for r in Lr["rung_rows"]}
        tiers_out = {}
        for tn in TIERS:
            c = cells[tn]
            rr = rmap[tn]
            tiers_out[tn] = {
                "pass_rate_pct": c["pass_share_pct"],
                "margin_over_break_even_points": c["gap_to_break_even_points"],
                "break_even_pct": c["break_even_pct"],
                "clears_break_even": c["clears_break_even"],
                "floor_survival_pct": c["floor_survival_share_pct"],
                "floor_hit_pct": c["floor_hit_share_pct"],
                "cap_unresolved_pct": c["cap_unresolved_share_pct"],
                "median_days_to_pass": c["median_days_to_pass"],
                "expected_days_on_rung": rr["expected_days_to_promotion"],
                "expected_attempts_on_rung": rr["expected_attempts_to_promotion"],
                "expected_fees_paid_usd": rr["expected_fees_paid_usd"],
                "net_external_cash_on_rung_usd": rr["net_external_cash_to_promotion_usd"],
                "days_to_first_funded_100k_paycheck": Lr["total_days_to_funded_100k_first_check"],
                "ladder_total_days": Lr["total_days_to_funded_100k_first_check"],
                "net_dollars": Lr["net_external_cash_usd"],
                "sim_rule_events": c["sim_rule_events"],
                **flags(),
            }
        variant_summary.append({
            "job": spec["job"], "tag": tag, "label": spec["label"],
            "rules_on": {f"rule{i + 1}": bool(spec["rules"][i]) for i in range(6)},
            "cushion_frac": spec["cushion"],
            "coin_mode": spec["coin_mode"], "btc_mode": spec["btc_mode"],
            "tiers": tiers_out,
            "days_to_first_funded_100k_paycheck": Lr["total_days_to_funded_100k_first_check"],
            "ladder_total_days": Lr["total_days_to_funded_100k_first_check"],
            "net_dollars": Lr["net_external_cash_usd"],
            "failing_rungs": Lr["failing_rungs"],
            "all_rungs_clear_break_even": Lr["all_rungs_clear_break_even"],
            "min_break_even_gap_points": Lr["min_break_even_gap_points"],
            "max_cap_unresolved_share_pct": Lr["max_cap_unresolved_share_pct"],
            **flags(),
        })
    vs_by_tag = {v["tag"]: v for v in variant_summary}

    # Confirm current_stack against the old rules6 rule5_off run (8,128 days).
    old = json.load(open(OLD_RULES6_JSON, encoding="utf-8"))
    old_rule5_off_L = old["ladder_by_run"]["rule5_off"]
    old_detail = {r["tier"]: r for r in old["detail_rows"] if r["rule_run"] == "rule5_off"}
    cur_cells = {r["tier"]: r for r in detail_rows if r["rule_run"] == "current_stack"}
    equiv_checks = []
    for tn in TIERS:
        o = old_detail[tn]
        n = cur_cells[tn]
        equiv_checks.append({
            "tier": tn,
            "old_pass_pct": o["pass_share_pct"],
            "new_pass_pct": n["pass_share_pct"],
            "old_floor_survival_pct": o["floor_survival_share_pct"],
            "new_floor_survival_pct": n["floor_survival_share_pct"],
            "old_median_days": o["median_days_to_pass"],
            "new_median_days": n["median_days_to_pass"],
            "old_orig_pass_unres": [o["original_tape_passes"], o["original_tape_unresolved"]],
            "new_orig_pass_unres": [n["original_tape_passes"], n["original_tape_unresolved"]],
            "old_bootstrap_runs": o["bootstrap_attempt_runs"],
            "new_bootstrap_runs": n["bootstrap_attempt_runs"],
            **flags(),
        })
    old_days = old_rule5_off_L["total_days_to_funded_100k_first_check"]
    new_days = current_equiv_L = ladder_by_run["current_stack"]["total_days_to_funded_100k_first_check"]
    equiv = {
        "old_source": str(OLD_RULES6_JSON),
        "old_rule5_off_days": old_days,
        "new_current_stack_days": new_days,
        "days_diff": round(float(new_days) - float(old_days), 6)
        if (new_days is not None and old_days is not None) else None,
        "old_rule5_off_net_usd": old_rule5_off_L["net_external_cash_usd"],
        "new_current_stack_net_usd": ladder_by_run["current_stack"]["net_external_cash_usd"],
        "tier_checks": equiv_checks,
        "all_exact_match": all(
            c["old_pass_pct"] == c["new_pass_pct"]
            and c["old_floor_survival_pct"] == c["new_floor_survival_pct"]
            and c["old_orig_pass_unres"] == c["new_orig_pass_unres"]
            and c["old_bootstrap_runs"] == c["new_bootstrap_runs"]
            for c in equiv_checks)
        and old_rule5_off_L["net_external_cash_usd"] == ladder_by_run["current_stack"]["net_external_cash_usd"],
        **flags(),
    }
    print("CURRENT_STACK_CONFIRM old_days", old_days, "new_days", new_days,
          "exact", equiv["all_exact_match"], flush=True)

    # ── Job A plain-words analysis ────────────────────────────────────────
    def f2(v):
        return "n/a" if v is None else f"{v:.2f}"

    cur_L = ladder_by_run["current_stack"]
    base_L = ladder_by_run["baseline_all_off"]
    cur_rmap = {r["tier"]: r for r in cur_L["rung_rows"]}
    cur_total = cur_L["total_days_to_funded_100k_first_check"]
    base_total = base_L["total_days_to_funded_100k_first_check"]
    rung_days = {t: cur_rmap[t]["expected_days_to_promotion"] for t in TIERS}
    rung_shares = {
        t: (round(rung_days[t] / cur_total * 100.0, 2)
            if (rung_days[t] is not None and cur_total) else None)
        for t in TIERS}
    big_rung = max(TIERS, key=lambda t: rung_days[t] if rung_days[t] is not None else -1.0)
    rule_effects = []
    for no in (1, 2, 3, 4, 6):
        tag = f"rule{no}_off"
        Lr = ladder_by_run[tag]
        d_off = Lr["total_days_to_funded_100k_first_check"]
        delta = (round(d_off - cur_total, 2)
                 if (d_off is not None and cur_total is not None) else None)
        # positive delta means rule ON saves days; negative means rule ON adds days
        if no == 6:
            effect = "no effect (single-slot engine already enforces one open trade)"
        elif delta is None:
            effect = "n/a (ladder unavailable)"
        elif delta > 0.01:
            effect = f"rule ON saves {delta:.2f} days (OFF gives {f2(d_off)} days)"
        elif delta < -0.01:
            effect = f"rule ON adds {abs(delta):.2f} days (OFF gives {f2(d_off)} days)"
        else:
            effect = "no measurable day effect"
        rule_effects.append({
            "rule": no, "rule_name": SWITCH_KEYS[no][1],
            "tag": tag,
            "days_with_rule_off": d_off,
            "days_current_stack": cur_total,
            "delta_days_off_minus_current": delta,
            "rule_on_saves_days": bool(delta is not None and delta > 0.01),
            "rule_on_adds_days": bool(delta is not None and delta < -0.01),
            "failing_rungs_off": Lr["failing_rungs"],
            "all_rungs_clear_break_even_off": Lr["all_rungs_clear_break_even"],
            "plain": effect, **flags(),
        })
    base_fail = base_L["failing_rungs"]
    diff_vs_base = (round(cur_total - base_total, 2)
                    if (cur_total is not None and base_total is not None) else None)
    job_a_plain_words = (
        f"Where the 8,128 days come from: the ladder total is the sum of the four rung expected-day values "
        f"on the 1k -> 10k -> 25k -> 100k path: 1k {f2(rung_days['1k'])} + 10k {f2(rung_days['10k'])} + "
        f"25k {f2(rung_days['25k'])} + 100k {f2(rung_days['100k'])} = {f2(cur_total)} days. "
        f"The {big_rung} rung eats the time: {f2(rung_days[big_rung])} days "
        f"({f2(rung_shares[big_rung])}% of the total). Rung shares: 1k {f2(rung_shares['1k'])}%, "
        f"10k {f2(rung_shares['10k'])}%, 25k {f2(rung_shares['25k'])}%, 100k {f2(rung_shares['100k'])}%. "
        f"All-six-rules-OFF baseline ladder: {f2(base_total)} days, failing rungs "
        f"{','.join(base_fail) or 'none'}; the current five-rule stack is {f2(diff_vs_base)} days "
        f"{'faster' if (diff_vs_base is not None and diff_vs_base < 0) else 'slower/other'} than that baseline. "
        + " ".join(f"Rule {e['rule']} ({e['rule_name']}): {e['plain']}." for e in rule_effects)
    )
    job_a_plain = {
        "current_stack_total_days": cur_total,
        "baseline_all_off_total_days": base_total,
        "baseline_all_off_failing_rungs": base_fail,
        "current_minus_baseline_days": diff_vs_base,
        "rung_days_current_stack": rung_days,
        "rung_share_pct_current_stack": rung_shares,
        "rung_that_eats_time": big_rung,
        "rules_off_effects": rule_effects,
        "plain_words": job_a_plain_words,
        **flags(),
    }

    # ── Job B floor-loss details ──────────────────────────────────────────
    job_b_floor_loss = []
    for tag in ("cushion_20", "cushion_30", "cushion_40", "cushion_50"):
        spec = spec_by_tag[tag]
        Lr = ladder_by_run[tag]
        cells = {r["tier"]: r for r in detail_rows if r["rule_run"] == tag}
        fl = {tn: cells[tn]["floor_hit_share_pct"] for tn in TIERS}
        most = max(TIERS, key=lambda tn: fl[tn])
        plain = (
            f"Cushion risk {int(round(spec['cushion'] * 100))}%: ladder {f2(Lr['total_days_to_funded_100k_first_check'])} "
            f"days, net ${f2(Lr['net_external_cash_usd'])}, failing rungs "
            f"{','.join(Lr['failing_rungs']) or 'none'}. Floor is lost (hit %) at 1k {fl['1k']:.2f}%, "
            f"10k {fl['10k']:.2f}%, 25k {fl['25k']:.2f}%, 100k {fl['100k']:.2f}%; worst at {most}. "
            f"Floor survival stays {min(cells[tn]['floor_survival_share_pct'] for tn in TIERS):.2f}%-"
            f"{max(cells[tn]['floor_survival_share_pct'] for tn in TIERS):.2f}% across tiers."
        )
        job_b_floor_loss.append({
            "tag": tag, "cushion_pct": int(round(spec["cushion"] * 100)),
            "ladder_total_days": Lr["total_days_to_funded_100k_first_check"],
            "net_dollars": Lr["net_external_cash_usd"],
            "failing_rungs": Lr["failing_rungs"],
            "all_rungs_clear_break_even": Lr["all_rungs_clear_break_even"],
            "floor_hit_pct_by_tier": fl,
            "floor_survival_pct_by_tier": {tn: cells[tn]["floor_survival_share_pct"] for tn in TIERS},
            "floor_hits_original_tape_by_tier": {tn: cells[tn]["original_tape_floor_hits"] for tn in TIERS},
            "floor_hits_real_extension_by_tier": {tn: cells[tn]["real_extension_floor_hits"] for tn in TIERS},
            "worst_floor_loss_tier": most,
            "plain": plain, **flags(),
        })

    # ── Job C definitions ────────────────────────────────────────────────
    job_c_notes = {
        "5a_coin_filter": (
            "Causal rolling track record per coin from paper-graded picks. Every scanner pick seen while flat "
            "(including picks skipped by the coin filter or cooldown) is paper-graded from the pick price with "
            "goal +5.0%, stop -2.90%, hold 240m, stop checked before goal on the same bar, no fees. "
            "A pick counts only after it resolves strictly before the next entry minute; unresolved picks carry "
            "across tape segments. A coin needs 10 resolved picks in its rolling window; it is skipped when "
            "wins among its last 10 picks are < 5 (poor), and allowed again as soon as wins recover to >= 5. "
            "No fixed snapshot and no future list: status uses only picks resolved before the entry."),
        "5b_btc_1h_return": (
            "Causal BTC 1h return from completed 1m bars: close of previous bar / close 60m before it - 1. "
            "Block variants skip the buy when that return is below -1.0% or below -1.5% at the signal minute."),
        "5b_btc_4h_trend": (
            "Causal BTC 4h trend: EMA20 < EMA50 on completed 4h UTC closes (at least 50 closes); block buys while down."),
        "5b_btc_1h_halve": (
            "Same causal trigger as 5b(i), BTC 1h return below -1.0%, but intended size is multiplied by 0.5 "
            "before the $5,000 slot, cash and visible-volume caps instead of blocking the buy."),
        **flags(),
    }

    # ── Final verdict ────────────────────────────────────────────────────
    cur_total = ladder_by_run["current_stack"]["total_days_to_funded_100k_first_check"]
    cur_net = ladder_by_run["current_stack"]["net_external_cash_usd"]
    challengers = [
        v for v in variant_summary
        if v["tag"] != "current_stack" and v["all_rungs_clear_break_even"]
        and v["ladder_total_days"] is not None
    ]
    best_ch = (min(challengers, key=lambda v: (v["ladder_total_days"],
                                               VARIANT_TAGS.index(v["tag"])))
               if challengers else None)
    if best_ch is not None and best_ch["ladder_total_days"] < cur_total - 0.01:
        verdict_tag = best_ch["tag"]
        verdict_days = best_ch["ladder_total_days"]
        verdict_net = best_ch["net_dollars"]
        beats = True
        verdict = (
            f"Verdict: the fastest setup that clears every rung is {best_ch['tag']} "
            f"({best_ch['label']}): it reaches the first funded $100k paycheck in {f2(verdict_days)} days "
            f"with net ${f2(verdict_net)}. That beats the current stack (rules 1,2,3,4,6 ON, rule 5 OFF), "
            f"which takes {f2(cur_total)} days and net ${f2(cur_net)}, by {f2(cur_total - verdict_days)} days. "
            f"Every rung clears break-even for the winner (min gap "
            f"{best_ch['min_break_even_gap_points']:+.2f} pt). This is paper-only and does not change live switches.")
    else:
        verdict_tag = "current_stack"
        verdict_days = cur_total
        verdict_net = cur_net
        beats = False
        ch_txt = (f"The best challenger was {best_ch['tag']} at {f2(best_ch['ladder_total_days'])} days "
                  f"(net ${f2(best_ch['net_dollars'])})" if best_ch is not None
                  else "No challenger variant cleared every rung")
        verdict = (
            f"Verdict: the current stack (rules 1,2,3,4,6 ON, rule 5 OFF) is the fastest setup that clears "
            f"every rung at {f2(cur_total)} days and net ${f2(cur_net)}. {ch_txt}, so no tested variant beat "
            f"the current stack. This is paper-only and does not change live switches.")
    verdict_obj = {
        "fastest_clearing_tag": verdict_tag,
        "fastest_clearing_days": verdict_days,
        "fastest_clearing_net_dollars": verdict_net,
        "beats_current_stack": bool(beats),
        "current_stack_days": cur_total,
        "current_stack_net_dollars": cur_net,
        "best_challenger_tag": best_ch["tag"] if best_ch is not None else None,
        "best_challenger_days": best_ch["ladder_total_days"] if best_ch is not None else None,
        "plain_english": verdict,
        **flags(),
    }

    standins = {
        "rule1": "modeled exactly for each cushion risk tested (cushion_frac * (cash - floor) / stop budget; slot/cash/visible caps kept)",
        "rule2": "modeled exactly (size cap = (target-cash)/goal when one goal reaches target)",
        "rule3": "modeled on 1m bars: trigger at high>=entry*1.025, stop becomes entry*1.0034 for the next bar; stop checked before goal; live ticker may trigger slightly earlier within a minute",
        "rule4": "modeled in-sim with paper picks at the pick price (goal +5%, stop -2.9%, hold 240m); one stand-in: when a paper pick hits goal all open paper picks from that pause episode are cleared (live leaves other paper picks open)",
        "rule5a": job_c_notes["5a_coin_filter"],
        "rule5b": job_c_notes["5b_btc_1h_return"] + " " + job_c_notes["5b_btc_4h_trend"] + " " + job_c_notes["5b_btc_1h_halve"],
        "rule6": "not separately observable: the base engine is single-slot and never holds two open trades, so rule6_off is identical to current_stack by construction",
    }

    checks = {
        "cells_total": len(detail_rows),
        "variants_total": len(VARIANT_TAGS),
        "jobs": {j: [s["tag"] for s in VARIANT_SPECS if s["job"] == j] for j in ("A", "B", "C")},
        "current_stack_confirms_old_rule5_off": equiv,
        "cells_flagged_cap_unresolved_over_1pct": [
            {"rule_run": r["rule_run"], "tier": r["tier"],
             "cap_unresolved_share_pct": r["cap_unresolved_share_pct"]}
            for r in detail_rows if r["flagged_cap_unresolved_over_1pct"]
        ],
        "all_rows_flags_ok": all(
            r.get("paper") is True and r.get("sent") is False
            and r.get("phone_push") is False for r in detail_rows),
        **flags(),
    }

    out = {
        "format": "paper_rules_tune_2026_12_29_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False,
        "old_files_kept": True,
        "live_switch_state_base": {
            "state_commit": "15dd179",
            "rule1_cushion_on": True, "rule2_coast_on": True,
            "rule3_breakeven_on": True, "rule4_streak_on": True,
            "rule5_filter_on": False, "rule6_one_open_on": True,
            "paper": True, "sent": False, "phone_push": False,
        },
        "alert_policy": {"paper": True, "sent": False, "phone_push": False,
                         "phone_push_used": False},
        "engine": ("honest single-slot engine: 1-minute real bars; stops first; stop fill min(open, stop); "
                   "goal fill max(open, goal); no future lows; zero contest trading fees; old study's exact "
                   "per-coin measured round-trip cost charged half on entry and half on exit; goal +5.0%, "
                   "stop -2.90%, hold 240m, bank at goal; floor checked inside every trade; compounding; "
                   "resets at +12%/-3%."),
        "cost_model": cost_summary,
        "exact_cost_table_used": cost_summary["table"],
        "rule_switch_keys": {str(k): {"key": v[0], "name": v[1]} for k, v in SWITCH_KEYS.items()},
        "variant_specs": VARIANT_SPECS,
        "modeling_standins": standins,
        "job_c_notes": job_c_notes,
        "real_extension": ext_info,
        "bootstrap_rules_same": {
            "source": "paper_100k_cap_extend_2026_12_29 / paper_extension_bootstrap_2026_12_29",
            "block_days": BLOCK_DAYS, "block_starts": N_BLOCK_STARTS,
            "runs_per_unresolved_attempt": RUNS,
            "cap_mult": MAX_MULT,
            "seed_formula": "sha256('2026-12-29|tier|start_day|run_idx')[:16]",
            "starts": len(STARTS),
            "denominator_per_cell": len(STARTS) * RUNS,
            "method": "original tape + real extension; unresolved attempts continued by 5-day block bootstrap to 8x tape cap; same seeds for same tier/start/run across cells",
            **flags(),
        },
        "break_even_by_tier": list(be_rows.values()),
        "funded_side_kept": prior_lr.get("funded_side_kept"),
        "detail_rows": detail_rows,
        "ladder_by_run": ladder_by_run,
        "variant_summary": variant_summary,
        "job_a_plain_words": job_a_plain,
        "job_b_floor_loss": job_b_floor_loss,
        "verdict": verdict_obj,
        "checks_summary": checks,
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # ── Markdown report ───────────────────────────────────────────────────
    R = []
    R.append("# Paper rules tuning on top of live switch state (2026-12-29) - PAPER ONLY")
    R.append("")
    R.append("No live change. No restart. No phone pushes. Trading bot untouched. Every record has "
             "`paper:true`, `sent:false`, `phone_push:false`.")
    R.append("")
    R.append("## Setup")
    R.append("- Base live switch state: rules 1, 2, 3, 4, 6 ON; rule 5 OFF (state commit `15dd179`).")
    R.append("- Same honest engine and cost model as `paper_ladder_rules6_2026_12_29`: bar-by-bar fills, "
             "no future lows, no fills below bar open, contest no fees, bank at goal.")
    R.append(f"- Goal +5.0%, stop -2.90%, hold 240m, bank at goal, one whole $5,000 slot cash-capped, "
             f"{len(STARTS)} daily starts per tier, all {len(COINS)} pairs.")
    R.append(f"- Cost model: exact per-coin measured round trip (54 coins, mean "
             f"{cost_summary['mean_roundtrip_pct']:.4f}%, median {cost_summary['median_roundtrip_pct']:.4f}%, "
             f"range {cost_summary['min_roundtrip_pct']:.4f}%-{cost_summary['max_roundtrip_pct']:.4f}%), "
             f"charged half on entry and half on exit.")
    R.append(f"- Bootstrap: {RUNS} runs per unresolved attempt, {BLOCK_DAYS}-day blocks, {MAX_MULT}x cap, "
             f"same seeds `sha256('2026-12-29|tier|start_day|run_idx')[:16]`.")
    be_txt = ", ".join(f"{r['tier']} {r['break_even_pct']:.2f}%" for r in be_rows.values())
    R.append(f"- Break-even pass rates: {be_txt}.")
    R.append("")
    R.append("## Definitions and stand-ins")
    R.append(f"- **Rule 5a coin filter**: {job_c_notes['5a_coin_filter']}")
    R.append(f"- **Rule 5b (i)/(ii) BTC 1h**: {job_c_notes['5b_btc_1h_return']}")
    R.append(f"- **Rule 5b (iii) BTC 4h**: {job_c_notes['5b_btc_4h_trend']}")
    R.append(f"- **Rule 5b (iv) BTC halve**: {job_c_notes['5b_btc_1h_halve']}")
    R.append(f"- **Rule 1**: {standins['rule1']}")
    R.append(f"- **Rule 2**: {standins['rule2']}")
    R.append(f"- **Rule 3**: {standins['rule3']}")
    R.append(f"- **Rule 4**: {standins['rule4']}")
    R.append(f"- **Rule 6**: {standins['rule6']}")
    R.append("")
    R.append("## Job A: baseline and the reason for 8,128 days")
    R.append("")
    R.append("### Per-tier results (Job A)")
    R.append("| Variant | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Median days to pass | Days on rung | Days to first funded $100k | Ladder total days | Net $ | Clears BE |")
    R.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for tag in ["baseline_all_off", "current_stack", "rule1_off", "rule2_off",
                "rule3_off", "rule4_off", "rule6_off"]:
        v = vs_by_tag[tag]
        for tn in TIERS:
            t = v["tiers"][tn]
            R.append(
                f"| {tag} | {tn} | {t['pass_rate_pct']:.2f} | {t['margin_over_break_even_points']:+.2f} | "
                f"{t['floor_survival_pct']:.2f} | {t['floor_hit_pct']:.2f} | "
                f"{f2(t['median_days_to_pass'])} | {f2(t['expected_days_on_rung'])} | "
                f"{f2(t['days_to_first_funded_100k_paycheck'])} | {f2(t['ladder_total_days'])} | "
                f"{f2(t['net_dollars'])} | {t['clears_break_even']} |")
    R.append("")
    R.append("### Days per rung (Job A)")
    R.append("| Variant | 1k | 10k | 25k | 100k | Total days | Net $ | Failing rungs |")
    R.append("|---|---:|---:|---:|---:|---:|---:|---|")
    for tag in ["baseline_all_off", "current_stack", "rule1_off", "rule2_off",
                "rule3_off", "rule4_off", "rule6_off"]:
        v = vs_by_tag[tag]
        R.append(f"| {tag} | " + " | ".join(
            f2(v["tiers"][tn]["expected_days_on_rung"]) for tn in TIERS) +
            f" | {f2(v['ladder_total_days'])} | {f2(v['net_dollars'])} | "
            f"{','.join(v['failing_rungs']) or 'none'} |")
    R.append("")
    R.append("### Confirmation of the current five-rule stack")
    R.append(f"- Old `rule5_off` ladder from `paper_ladder_rules6_2026_12_29.json`: {f2(old_days)} days, "
             f"net ${f2(old_rule5_off_L['net_external_cash_usd'])}.")
    R.append(f"- New `current_stack` ladder: {f2(new_days)} days, net "
             f"${f2(ladder_by_run['current_stack']['net_external_cash_usd'])}. "
             f"Exact match on all tier checks: {equiv['all_exact_match']}.")
    R.append("")
    R.append("### Where the 8,128 days come from (plain words)")
    R.append(job_a_plain_words)
    R.append("")
    R.append("## Job B: rule 1 cushion risk sweep (20%, 30%, 40%, 50%)")
    R.append("")
    R.append("| Variant | Cushion % | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Median days to pass | Days on rung | Days to first funded $100k | Ladder total days | Net $ | Clear BE |")
    R.append("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for tag in ("cushion_20", "cushion_30", "cushion_40", "cushion_50"):
        v = vs_by_tag[tag]
        for tn in TIERS:
            t = v["tiers"][tn]
            R.append(
                f"| {tag} | {v['cushion_frac']*100:.0f} | {tn} | {t['pass_rate_pct']:.2f} | "
                f"{t['margin_over_break_even_points']:+.2f} | {t['floor_survival_pct']:.2f} | "
                f"{t['floor_hit_pct']:.2f} | {f2(t['median_days_to_pass'])} | "
                f"{f2(t['expected_days_on_rung'])} | {f2(t['days_to_first_funded_100k_paycheck'])} | "
                f"{f2(t['ladder_total_days'])} | {f2(t['net_dollars'])} | {t['clears_break_even']} |")
    R.append("")
    R.append("### Job B floor loss")
    for b in job_b_floor_loss:
        R.append(f"- {b['plain']}")
    R.append("")
    R.append("## Job C: rule 5 split into 5a coin filter and 5b BTC filter")
    R.append("")
    R.append("| Variant | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Median days to pass | Days on rung | Days to first funded $100k | Ladder total days | Net $ | Clear BE |")
    R.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for tag in ["rule5a_coin_filter", "rule5b_btc1h_below_1p0pct",
                "rule5b_btc1h_below_1p5pct", "rule5b_btc4h_trend",
                "rule5b_btc1h_halve_1p0pct"]:
        v = vs_by_tag[tag]
        for tn in TIERS:
            t = v["tiers"][tn]
            R.append(
                f"| {tag} | {tn} | {t['pass_rate_pct']:.2f} | {t['margin_over_break_even_points']:+.2f} | "
                f"{t['floor_survival_pct']:.2f} | {t['floor_hit_pct']:.2f} | "
                f"{f2(t['median_days_to_pass'])} | {f2(t['expected_days_on_rung'])} | "
                f"{f2(t['days_to_first_funded_100k_paycheck'])} | {f2(t['ladder_total_days'])} | "
                f"{f2(t['net_dollars'])} | {t['clears_break_even']} |")
    R.append("")
    R.append("### Job C days per rung and filter activity")
    R.append("| Variant | 1k | 10k | 25k | 100k | Total days | Net $ | Failing rungs | Rule events (all tiers) |")
    R.append("|---|---:|---:|---:|---:|---:|---:|---|---|")
    for tag in ["rule5a_coin_filter", "rule5b_btc1h_below_1p0pct",
                "rule5b_btc1h_below_1p5pct", "rule5b_btc4h_trend",
                "rule5b_btc1h_halve_1p0pct"]:
        v = vs_by_tag[tag]
        ev_tot = {}
        for tn in TIERS:
            for k, val in (v["tiers"][tn]["sim_rule_events"] or {}).items():
                if k in ("coin5a_skip", "coin5a_recovers", "coin5a_paper_wins",
                         "coin5a_paper_losses", "btc5b_block_1p0", "btc5b_block_1p5",
                         "btc5b_block_4h", "btc5b_halve"):
                    ev_tot[k] = ev_tot.get(k, 0) + int(val)
        ev_txt = ", ".join(f"{k}={v2}" for k, v2 in sorted(ev_tot.items())) or "none"
        R.append(f"| {tag} | " + " | ".join(
            f2(v["tiers"][tn]["expected_days_on_rung"]) for tn in TIERS) +
            f" | {f2(v['ladder_total_days'])} | {f2(v['net_dollars'])} | "
            f"{','.join(v['failing_rungs']) or 'none'} | {ev_txt} |")
    R.append("")
    R.append("## Paper-only check")
    R.append(f"- All detail rows have paper:true, sent:false, phone_push:false: {checks['all_rows_flags_ok']}.")
    R.append("- No phone pushes, no live orders, no live settings changed by this study.")
    R.append("")
    R.append("## Verdict")
    R.append(verdict)
    OUT_REPORT.write_text("\n".join(R) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_REPORT.name,
          "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
