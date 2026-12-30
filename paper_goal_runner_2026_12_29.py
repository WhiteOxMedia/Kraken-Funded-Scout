#!/usr/bin/env python3
"""Paper goal-plus-runner exit study 2026-12-29 (PAPER ONLY).

No live change, no restart, old study files untouched.  Every output row is
paper:true, sent:false, phone_push:false.

Same setup as paper_ladder_rules6_2026_12_29 (all 6 contest rules ON):
goal +5.0%, stop -2.90%, hold 240m, one $5,000 slot, slots=1, size_frac=0,
original 24m thrust pick stream, same funded side, same 8x 5-day block
bootstrap, same 20 runs and same seeds
sha256('2026-12-29|tier|start_day|run_idx')[:16].

Cost model: old study's exact per-coin measured round-trip table (54 coins,
mean 0.3385%), charged half on entry and half on exit.  The runner pays its
own exit spread from that table.

Five cells: baseline plain bank at goal, runner20_a, runner20_b, runner25_a,
runner25_b.  At goal, a runner cell banks (1-r) and keeps r of the position.
Variant a: runner stop fixed at the goal price.  Variant b: once the runner
reaches goal+2%, its stop becomes goal+1%, then trails 1% behind its peak.
If one full goal exit would reach the contest target, the whole position is
banked and there is no runner.
"""
from __future__ import annotations

import bisect
import gc
from array import array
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
PRIOR_RULES6 = SB / "paper_ladder_rules6_2026_12_29.json"
OUT_JSON = SB / "paper_goal_runner_2026_12_29.json"
OUT_JOURNAL = SB / "paper_goal_runner_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_goal_runner_2026_12_29_report.md"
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
NWORKERS = 8
CI = {c: i for i, c in enumerate(COINS)}
DENVER = ZoneInfo("America/Denver")
FEES = dict(lr.FEES)
PRINCIPALS = dict(lr.PRINCIPALS)
TIERS = ("1k", "10k", "25k", "100k")
CELL_TAGS = ("baseline", "runner20_a", "runner20_b", "runner25_a", "runner25_b")
RULE_TAGS = CELL_TAGS  # internal loop alias; output uses cell names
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
RUNNER_TRIGGER = 0.02
RUNNER_STEP = 0.01
RUNNER_ARRAY_KEYS = ("mfe_pct", "exit_pct", "extra_usd", "extra_pct_ticket", "extra_pct_runner")
CELL_SPECS = {
    "baseline": {"fraction": 0.0, "variant": None, "label": "Baseline: plain bank at goal"},
    "runner20_a": {"fraction": 0.20, "variant": "a",
                    "label": "Runner 20%: fixed stop at goal"},
    "runner20_b": {"fraction": 0.20, "variant": "b",
                    "label": "Runner 20%: step stop after goal+2%"},
    "runner25_a": {"fraction": 0.25, "variant": "a",
                    "label": "Runner 25%: fixed stop at goal"},
    "runner25_b": {"fraction": 0.25, "variant": "b",
                    "label": "Runner 25%: step stop after goal+2%"},
}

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
    """Use the exact fixed poor-coin snapshot from the rules6 study."""
    old = json.load(open(PRIOR_RULES6, encoding="utf-8"))
    snap = old["poor_coin_snapshot"]
    out = {}
    for pair in COINS:
        v = snap.get(pair) or {}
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


def new_runner_stats():
    return {
        "goal_wins": 0,
        "runner_created": 0,
        "no_runner_goal_wins": 0,
        "stop": 0,
        "hold": 0,
        "target": 0,
        "floor": 0,
        "open_end": 0,
        **{k: array("d") for k in RUNNER_ARRAY_KEYS},
    }


def pack_runner_stats(st):
    return {
        "counts": {k: int(v) for k, v in st.items() if not isinstance(v, array)},
        "arrays": {k: st[k].tobytes() for k in RUNNER_ARRAY_KEYS},
    }


def merge_runner_stats(dst, packed):
    for k, v in packed.get("counts", {}).items():
        dst[k] = int(dst.get(k, 0)) + int(v)
    for k in RUNNER_ARRAY_KEYS:
        b = packed.get("arrays", {}).get(k)
        if b:
            dst[k].frombytes(b)
    return dst


def record_runner_event(stats, peak_px, exit_px, goal_px, bank_fill,
                        entry_px, n_total, n_run, fx, reason):
    if stats is None:
        return
    stats[reason] = int(stats.get(reason, 0)) + 1
    mfe_pct = (peak_px / goal_px - 1.0) * 100.0 if goal_px > 0 else 0.0
    exit_pct = (exit_px / goal_px - 1.0) * 100.0 if goal_px > 0 else 0.0
    extra = n_run * ((exit_px - bank_fill) / entry_px) * (1.0 - fx)
    stats["mfe_pct"].append(float(mfe_pct))
    stats["exit_pct"].append(float(exit_pct))
    stats["extra_usd"].append(float(extra))
    stats["extra_pct_ticket"].append(float(extra / n_total * 100.0) if n_total > 0 else 0.0)
    stats["extra_pct_runner"].append(float(extra / n_run * 100.0) if n_run > 0 else 0.0)


def combine_runner_stats(stats_list):
    out = new_runner_stats()
    for st in stats_list:
        if st is None:
            continue
        for k, v in st.items():
            if isinstance(v, array):
                out[k].frombytes(v.tobytes())
            else:
                out[k] = int(out.get(k, 0)) + int(v)
    return out


def summarize_runner(det_stats, boot_stats, weight=RUNS):
    """Weight deterministic events x RUNS plus bootstrap events 1 each."""
    det_stats = det_stats or new_runner_stats()
    boot_stats = boot_stats or new_runner_stats()
    count_keys = ("goal_wins", "runner_created", "no_runner_goal_wins",
                  "stop", "hold", "target", "floor", "open_end")
    counts = {}
    for k in count_keys:
        counts[k] = int(int(det_stats.get(k, 0)) * weight + int(boot_stats.get(k, 0)))

    def arr(st, k):
        return np.frombuffer(st[k].tobytes(), dtype=np.float64)

    det_arrs = {k: arr(det_stats, k) for k in RUNNER_ARRAY_KEYS}
    boot_arrs = {k: arr(boot_stats, k) for k in RUNNER_ARRAY_KEYS}
    n_det = len(det_arrs["mfe_pct"])
    n_boot = len(boot_arrs["mfe_pct"])
    n_events = n_det * weight + n_boot

    def arr_weighted(k):
        parts = []
        if n_det:
            parts.append(np.repeat(det_arrs[k], weight))
        if n_boot:
            parts.append(boot_arrs[k])
        if not parts:
            return np.empty(0, dtype=np.float64)
        return parts[0] if len(parts) == 1 else np.concatenate(parts)

    def mean_k(k):
        if n_events <= 0:
            return None
        total = float(det_arrs[k].sum()) * weight + float(boot_arrs[k].sum())
        return total / n_events

    def med_k(k):
        if n_events <= 0:
            return None
        vals = arr_weighted(k)
        return float(np.median(vals)) if len(vals) else None

    created = counts["runner_created"]
    stop_n = counts["stop"]
    ran_on_n = max(0, created - stop_n)
    all_goals = counts["goal_wins"]
    extra_mean_all_wins = None
    if all_goals > 0 and n_events > 0:
        extra_mean_all_wins = mean_k("extra_usd")
        if extra_mean_all_wins is not None:
            extra_mean_all_wins = extra_mean_all_wins * created / all_goals

    def pct(num, den):
        return round(num / den * 100.0, 4) if den else None

    return {
        "weighted_deterministic_weight": int(weight),
        "goal_wins_weighted": all_goals,
        "no_runner_full_bank_goal_wins_weighted": counts["no_runner_goal_wins"],
        "runner_winning_trades_weighted": created,
        "runner_events_weighted": int(n_events),
        "runner_stop_count_weighted": stop_n,
        "runner_hold_exit_count_weighted": counts["hold"],
        "runner_contest_target_exit_count_weighted": counts["target"],
        "runner_floor_exit_count_weighted": counts["floor"],
        "runner_open_at_cap_count_weighted": counts["open_end"],
        "stop_share_pct": pct(stop_n, created),
        "ran_on_share_pct": pct(ran_on_n, created),
        "hold_exit_share_pct": pct(counts["hold"], created),
        "contest_target_exit_share_pct": pct(counts["target"], created),
        "floor_exit_share_pct": pct(counts["floor"], created),
        "open_at_cap_share_pct": pct(counts["open_end"], created),
        "past_goal_mfe_mean_pct": round(mean_k("mfe_pct"), 4) if mean_k("mfe_pct") is not None else None,
        "past_goal_mfe_median_pct": round(med_k("mfe_pct"), 4) if med_k("mfe_pct") is not None else None,
        "exit_past_goal_mean_pct": round(mean_k("exit_pct"), 4) if mean_k("exit_pct") is not None else None,
        "exit_past_goal_median_pct": round(med_k("exit_pct"), 4) if med_k("exit_pct") is not None else None,
        "extra_profit_mean_usd_per_runner_win": round(mean_k("extra_usd"), 4) if mean_k("extra_usd") is not None else None,
        "extra_profit_median_usd_per_runner_win": round(med_k("extra_usd"), 4) if med_k("extra_usd") is not None else None,
        "extra_profit_mean_pct_of_ticket": round(mean_k("extra_pct_ticket"), 4) if mean_k("extra_pct_ticket") is not None else None,
        "extra_profit_median_pct_of_ticket": round(med_k("extra_pct_ticket"), 4) if med_k("extra_pct_ticket") is not None else None,
        "extra_profit_mean_pct_of_runner_stake": round(mean_k("extra_pct_runner"), 4) if mean_k("extra_pct_runner") is not None else None,
        "extra_profit_mean_usd_per_all_goal_win": round(extra_mean_all_wins, 4) if extra_mean_all_wins is not None else None,
        "ticket_definition": "full initial trade size at entry (N at entry, USD); runner stake percent also given",
        **flags(),
    }


def build_btc_down(bars, N0, t_start_global):
    """Causal BTC 1h trend (EMA20 < EMA50 on completed hourly closes)."""
    C = np.asarray(bars["BTCUSD"]["C"], dtype=np.float64)
    T0 = int(t_start_global)
    ts = T0 + np.arange(N0, dtype=np.int64) * 60
    hours = ts // 3600
    bounds = np.r_[0, np.flatnonzero(np.diff(hours)) + 1, N0]
    Hn = len(bounds) - 1
    hc = C[bounds[1:] - 1]
    a20 = 2.0 / 21.0
    a50 = 2.0 / 51.0
    e20_after = np.empty(Hn, dtype=np.float64)
    e50_after = np.empty(Hn, dtype=np.float64)
    e20 = e50 = float(hc[0])
    for k in range(Hn):
        if k > 0:
            e20 = e20 + a20 * (float(hc[k]) - e20)
            e50 = e50 + a50 * (float(hc[k]) - e50)
        e20_after[k] = e20
        e50_after[k] = e50
    down = np.zeros(N0, dtype=np.uint8)
    for k in range(Hn):
        if k >= 50:  # completed hours 0..k-1, need at least 50 closes
            d = 1 if e20_after[k - 1] < e50_after[k - 1] else 0
            down[bounds[k]:bounds[k + 1]] = d
    return down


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
               "btc_down": arrs["btcd"]})


def _first(mask, start=0):
    if len(mask) == 0:
        return -1
    w = np.flatnonzero(mask)
    if len(w) == 0:
        return -1
    i = int(w[0])
    return i if i >= start else -1


def run_window_fast(W, event_times, start_j, end_j, state, cfg,
                    idx_map=None, counters=None, stats=None,
                    terminal_runner=False):
    bars = W["bars"]; px = W["px"]; fee = W["fee"]
    signals = W["sig_by_t"]; dhour = W["dhour"]; btc_down = W["btc_down"]
    on1, on2, on3, on4, on5, on6 = cfg["rules"]
    poor = cfg["poor"]
    target = cfg["target"]; floor = cfg["floor"]
    goal = cfg["goal"]; stop = cfg["stop"]; hold = int(cfg["hold"])
    slot_usd = cfg["slot_usd"]
    runner_frac = float(cfg.get("runner_fraction") or 0.0)
    runner_variant = cfg.get("runner_variant")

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
                **flags()}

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

    def runner_event(p_obj, exit_px, reason, peak_px):
        if stats is not None:
            record_runner_event(
                stats, float(peak_px), float(exit_px),
                float(p_obj["goal_px"]), float(p_obj["runner_bank_fill"]),
                float(p_obj["entry_px"]), float(p_obj["runner_ticket_usd"]),
                float(p_obj["N"]), float(p_obj["fx"]), reason)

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
            is_runner = bool(p.get("runner"))
            if j > last:
                oi = bi(min(j, end_j - 1))
                c = p["coin"]
                px_c = float(bars[c]["C"][oi])
                if is_runner:
                    runner_event(p, px_c, "hold",
                                 float(p.get("runner_peak_px") or p["goal_px"]))
                cash += p["N"] * (px_c / p["entry_px"]) * (1.0 - p["fx"])
                if not is_runner:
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
            if is_runner and p.get("runner_variant") == "b":
                # Step the runner stop bar by bar after touchdown.
                chunk_last = j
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
            goal_px = float(p.get("goal_px") or (ep * (1.0 + goal)))
            p["goal_px"] = goal_px

            i_be = -1
            if is_runner:
                stop_px = float(p["runner_stop_px"])
                peak = float(p.get("runner_peak_px") or goal_px)
            else:
                stop_px = float(p.get("stop_px") or (ep * (1.0 - stop)))
                if not p.get("stop_px"):
                    p["stop_px"] = stop_px
                # Rule 3: once high >= entry*1.025, move stop for the NEXT bar.
                if on3 and not p.get("be_done"):
                    w_be = np.flatnonzero(H >= ep * (1.0 + BE_TRIGGER))
                    if len(w_be):
                        i_be = int(w_be[0])
                        chunk_last = j + i_be
                        L = i_be + 1
                        O = O[:L]; H = H[:L]; Lw = Lw[:L]; C = C[:L]
                peak = goal_px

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
            i_gh = -1
            if not is_runner:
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
                if is_runner:
                    peak_new = max(peak, float(np.max(H))) if L > 0 else peak
                    if p.get("runner_variant") == "b" and peak_new >= float(p["runner_trigger_px"]):
                        p["runner_triggered"] = True
                        p["runner_stop_px"] = max(
                            float(p["runner_raised_floor_px"]),
                            peak_new * (1.0 - RUNNER_STEP))
                    p["runner_peak_px"] = peak_new
                else:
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
                if terminal_runner and is_runner and stats is not None:
                    runner_event(p, float(bars[c]["C"][oi_end]), "open_end",
                                 float(p.get("runner_peak_px") or goal_px))
                return out_unresolved(end_j - 1, marked, p)
            k = min(cands)
            t_idx = j + k
            o = float(O[k]); h = float(H[k]); lo = float(Lw[k]); cl = float(C[k])
            if is_runner:
                peak_prev = peak if k == 0 else max(peak, float(np.max(H[:k])))
                peak_with = max(peak_prev, h)
            else:
                peak_prev = peak_with = peak

            if eqO[k] <= floor + EPS:
                if is_runner:
                    runner_event(p, o, "floor", peak_prev)
                cash += N * (o / ep) * (1.0 - fx)
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            if lo <= stop_px:
                fill = min(o, stop_px)
                if is_runner:
                    runner_event(p, fill, "stop", peak_prev)
                    bump("runner_stops")
                    cash += N * (fill / ep) * (1.0 - fx)
                    p = None
                    if cash >= target - EPS:
                        return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                    if cash <= floor + EPS:
                        return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                    j = t_idx + 1
                    continue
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
                if is_runner:
                    runner_event(p, lo, "floor", peak_prev)
                cash += N * (lo / ep) * (1.0 - fx)
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            if (not is_runner) and h >= goal_px:
                fill = max(o, goal_px)
                full_cash = cash + N * (fill / ep) * (1.0 - fx)
                if stats is not None:
                    stats["goal_wins"] = int(stats.get("goal_wins", 0)) + 1
                bump("goals")
                cash_before_entry = cash + N * (1.0 + float(p.get("fe", fx)))
                coast_would_pass = cash_before_entry * (1.0 + goal) >= target - EPS
                if runner_frac <= 0.0 or coast_would_pass or full_cash >= target - EPS:
                    if runner_frac > 0.0 and stats is not None:
                        stats["no_runner_goal_wins"] = int(
                            stats.get("no_runner_goal_wins", 0)) + 1
                    cash = full_cash
                    on_real_exit(False)
                    p = None
                    if cash >= target - EPS:
                        return {"outcome": "target", "end_idx": t_idx,
                                "balance": cash, **flags()}
                    if cash <= floor + EPS:
                        return {"outcome": "loss", "end_idx": t_idx,
                                "balance": cash, **flags()}
                    j = t_idx + 1
                    continue
                n_total = N
                n_run = N * runner_frac
                n_bank = N - n_run
                cash += n_bank * (fill / ep) * (1.0 - fx)
                if stats is not None:
                    stats["runner_created"] = int(stats.get("runner_created", 0)) + 1
                bump("runner_created")
                on_real_exit(False)
                peak0 = max(goal_px, h)
                trigger_px = goal_px * (1.0 + RUNNER_TRIGGER)
                raised_px = goal_px * (1.0 + RUNNER_STEP)
                rp = {
                    "coin": c, "entry_i": int(p["entry_i"]), "entry_px": ep,
                    "N": float(n_run), "fe": p.get("fe", fx), "fx": fx,
                    "goal_px": goal_px, "stop_px": p.get("stop_px", ep * (1.0 - stop)),
                    "be_done": bool(p.get("be_done")), "peak": float(peak0),
                    "runner": True, "runner_variant": runner_variant,
                    "runner_stop_px": float(goal_px),
                    "runner_peak_px": float(peak0),
                    "runner_trigger_px": float(trigger_px),
                    "runner_raised_floor_px": float(raised_px),
                    "runner_triggered": False,
                    "runner_bank_fill": float(fill),
                    "runner_ticket_usd": float(n_total),
                }
                if runner_variant == "b" and peak0 >= trigger_px:
                    rp["runner_triggered"] = True
                    rp["runner_stop_px"] = max(raised_px, peak0 * (1.0 - RUNNER_STEP))
                p = rp
                j = t_idx + 1
                continue
            if eqC[k] >= target - EPS:
                if is_runner:
                    runner_event(p, cl, "target", peak_with)
                cash += N * (cl / ep) * (1.0 - fx)
                return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
            if eqC[k] <= floor + EPS:
                if is_runner:
                    runner_event(p, cl, "floor", peak_with)
                cash += N * (cl / ep) * (1.0 - fx)
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            if t_idx >= int(p["entry_i"]) + hold:
                if is_runner:
                    runner_event(p, cl, "hold", peak_with)
                else:
                    on_real_exit(False)
                cash += N * (cl / ep) * (1.0 - fx)
                bump("hold_exits")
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

        if on4 and paused:
            pos_sig = bisect.bisect_left(event_times, j)
            next_sig = int(event_times[pos_sig]) if pos_sig < len(event_times) else end_j
            next_res = next_paper_resolution(j)
            if next_res is not None and next_res <= next_sig and next_res <= end_j - 1:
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
        btc_is_down = bool(btc_down[oi]) if on5 else False
        for c in signals.get(oi, ()):
            if on5:
                if c in poor:
                    bump("rule5_skip_poor_coin")
                    continue
                if btc_is_down:
                    bump("rule5_skip_btc_down")
                    continue
            le = last_entry.get(c)
            if le is not None and (j - le) < COOLDOWN:
                continue
            px0 = float(px[c][oi])
            if not (px0 > 0) or not math.isfinite(px0):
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
                               CUSHION_FRAC * max(0.0, cash - floor) / stop)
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
        end_px = float(bars[c]["C"][oi_end])
        marked = cash + p["N"] * (end_px / p["entry_px"]) * (1.0 - p["fx"])
        if terminal_runner and p.get("runner") and stats is not None:
            runner_event(p, end_px, "open_end",
                         float(p.get("runner_peak_px") or p["goal_px"]))
        return out_unresolved(end_j - 1, marked, p)
    return out_unresolved(end_j - 1, cash, None)


def make_cfg(cell_tag, tier, poor):
    P = float(PRINCIPALS[tier])
    spec = CELL_SPECS[cell_tag]
    return {
        "rule": cell_tag, "cell": cell_tag, "tier": tier, "principal": P,
        "target": P * 1.12, "floor": P * 0.97,
        "goal": GOAL, "stop": STOP, "hold": HOLD,
        "slots": 1, "slot_usd": 5000.0,
        "rules": [True, True, True, True, True, True],
        "poor": sorted(poor),
        "runner_fraction": float(spec["fraction"]),
        "runner_variant": spec["variant"],
        "runner_label": spec["label"],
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
    return {
        "cash": res["cash"],
        "openp": opens,
        "last_entry": {c: v - offset for c, v in res["last_entry"].items()},
        "stop_streak": int(res.get("stop_streak") or 0),
        "paused": bool(res.get("paused")),
        "paper_picks": pps,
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
    rst = new_runner_stats()
    res = run_window_fast(_W, event_times, 0, allowed, state_boot, cfg,
                          idx_map=idx_map, stats=rst, terminal_runner=True)
    if res["outcome"] in ("target", "loss"):
        global_end = n0 + int(res["end_idx"])
        days_total = (global_end - st) / 1440.0
        at_cap = False
    else:
        days_total = (n0 + allowed - 1 - st) / 1440.0
        at_cap = True
    packed = pack_runner_stats(rst)
    return {
        "event": "bootstrap_attempt_run",
        "tag": tag, "rule": rule_tag, "tier": tn,
        "start_day": int(start_day), "run": int(run_idx), "seed": str(seed),
        "outcome": res["outcome"], "days_total": round(days_total, 6),
        "at_cap": bool(at_cap), "blocks_drawn": int(nblocks),
        "days_needed": int(days_needed), "allowed_minutes": int(allowed),
        "cap_total_days": round(MAX_MULT * T / 1440.0, 6),
        "runner_counts": packed["counts"],
        "_runner_packed": packed,
        **flags(),
    }


def main():
    t0 = time.time()
    prior_lr = json.load(open(PRIOR_LR, encoding="utf-8"))
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}

    cost_summary, half_by_coin = load_cost_table()
    print("COST", cost_summary["coins"], "mean", cost_summary["mean_roundtrip_pct"],
          "median", cost_summary["median_roundtrip_pct"], flush=True)

    poor_snapshot = build_poor_snapshot()
    poor_set = {c for c, v in poor_snapshot.items() if v["poor"]}
    print("RULE5 poor-coin snapshot:", len(poor_set), "of", len(COINS),
          sorted(poor_set), flush=True)

    cutoff = int(prior_lr["real_extension"]["real_extension_end_ts"])
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = lr.load_extended_tape_cutoff(cutoff)
    ev_orig_T = np.array(sorted([k for k in sig_by_t.keys() if k < T]), dtype=np.int64)
    ev_ext_local = np.array(sorted([k - T for k in sig_by_t.keys() if k >= T]), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)

    t_start_global = int(base.END_TS) - (T - 1) * 60
    ts_b = time.time()
    btc_down = build_btc_down(bars, N0, t_start_global)
    print("BTC 1h down share", round(float(np.mean(btc_down)) * 100.0, 2),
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

    # Deterministic original tape + real extension for 7 configs x 4 tiers.
    phase = {}
    for rule_tag in RULE_TAGS:
        for tn in TIERS:
            ts = time.time()
            cfg = make_cfg(rule_tag, tn, poor_set)
            P = cfg["principal"]
            det_pass_days = []
            orig_pass = orig_loss = orig_unres = 0
            real_pass = real_loss = real_unres = 0
            unres_states = []
            counters = {}
            cell_stats = new_runner_stats()
            W0 = {"bars": bars, "px": px, "sig_by_t": sig_by_t,
                  "dhour": dhour, "btc_down": btc_down, "fee": half_by_coin}
            for st in STARTS:
                start_day = st // 1440
                resT = run_window_fast(
                    W0, ev_orig_T, st, T,
                    {"cash": P, "openp": [], "last_entry": {}},
                    cfg, idx_map=None, counters=counters, stats=cell_stats)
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
                    cfg, idx_map=idx_ext, counters=counters, stats=cell_stats)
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
                "runner_stats": cell_stats,
            }
            print("PHASE", rule_tag, tn, "orig", orig_pass, orig_loss, orig_unres,
                  "real", real_pass, real_loss, real_unres,
                  "sec", round(time.time() - ts, 1),
                  "runner_det", {k: int(v) for k, v in cell_stats.items()
                                 if not isinstance(v, array)},
                  "events", {k: v for k, v in counters.items() if k in
                             ("real_entries", "goals", "stops", "be_stops",
                              "hold_exits", "runner_created", "runner_stops",
                              "rule1_cuts", "rule2_coasts", "rule3_be_moves",
                              "rule4_pauses", "rule4_resumes",
                              "paper_picks", "paper_goals", "rule5_skip_poor_coin",
                              "rule5_skip_btc_down")}, flush=True)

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
    base._put_shm("btcd", btc_down, specs, handles)
    del O, H, L, C, V, PX, FEE, SIG
    gc.collect()

    all_tasks = []
    for rule_tag in RULE_TAGS:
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
    boot_runner_by_tag = defaultdict(new_runner_stats)
    try:
        ts_b = time.time()
        n = 0
        with mp.Pool(processes=NWORKERS, initializer=init_worker, initargs=(specs,)) as pool:
            for row in pool.imap_unordered(worker_boot, all_tasks, chunksize=2):
                tag = row["tag"]
                packed = row.pop("_runner_packed", None)
                if packed is not None:
                    merge_runner_stats(boot_runner_by_tag[tag], packed)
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

    # Report number helpers (used by verdict too).
    def f2(v):
        return "n/a" if v is None else f"{v:.2f}"

    def f4(v):
        return "n/a" if v is None else f"{v:.4f}"

    def fsign(v):
        return "n/a" if v is None else f"{v:+.2f}"

    # Summarize 5 cells x 4 tiers.
    detail_rows = []
    for cell in CELL_TAGS:
        for tn in TIERS:
            ph = phase[(cell, tn)]; cfg = ph["cfg"]
            tag = f"{cell}|{tn}"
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
            rst = summarize_runner(ph["runner_stats"],
                                   boot_runner_by_tag.get(tag))
            row = {
                "cell": cell, "cell_label": cfg["runner_label"],
                "runner_fraction": float(cfg["runner_fraction"]),
                "runner_variant": cfg["runner_variant"],
                "tier": tn, "tag": tag,
                "cap_mult": MAX_MULT,
                "cap_total_days": round(MAX_MULT * T / 1440.0, 4),
                "contest_setting": (
                    f"{cell} | goal +{GOAL*100:.3f}%, stop -{STOP*100:.3f}%, "
                    f"hold {HOLD}m, 6 rules ON, runner {cfg['runner_fraction']*100:.0f}% "
                    f"variant {cfg['runner_variant'] or 'none'}, cost per-coin mean 0.3385% RT half each side"),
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
                "runner_summary": rst,
                "sim_rule_events": dict(ph.get("counters") or {}),
                **flags(),
            }
            detail_rows.append(row)
            print("CELL", cell, tn, f"pass {weighted_passes}/{den}={pass_share*100:.2f}%",
                  f"floor_surv {floor_survival_share*100:.2f}%",
                  f"cap {cap_share*100:.2f}%", "median", med,
                  f"BE {be*100:.2f}%", "clears", row["clears_break_even"],
                  "runner_wins_w", rst["runner_winning_trades_weighted"],
                  "mfe_mean", rst["past_goal_mfe_mean_pct"],
                  "extra_mean$", rst["extra_profit_mean_usd_per_runner_win"],
                  "FLAG" if row["flagged_cap_unresolved_over_1pct"] else "", flush=True)

    # Ladders for all 5 cells using the kept funded side.
    ladder_by_cell = {}
    for cell in CELL_TAGS:
        rung_rows = []
        by_t = {r["tier"]: r for r in detail_rows if r["cell"] == cell}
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
                "cell": cell, "cell_label": c["cell_label"], "tier": tn,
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
                "cell": cell, "start": "1k", "path": label,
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
        det_ladder_stats = combine_runner_stats(
            [phase[(cell, t)]["runner_stats"] for t in TIERS])
        boot_ladder_stats = combine_runner_stats(
            [boot_runner_by_tag.get(f"{cell}|{t}", new_runner_stats()) for t in TIERS])
        ladder_runner = summarize_runner(det_ladder_stats, boot_ladder_stats)
        ladder_by_cell[cell] = {
            "rung_rows": rung_rows, "path_rows": path_rows,
            "runner_summary": ladder_runner,
            "total_days_to_funded_100k_first_check": path_rows[-1]["expected_days"],
            "net_external_cash_usd": path_rows[-1]["net_external_cash_usd"],
            "expected_fees_paid_usd": path_rows[-1]["expected_fees_paid_usd"],
            "expected_net_checks_received_usd": path_rows[-1]["net_checks_received_usd"],
            "failing_rungs": fail_rungs,
            "all_rungs_clear_break_even": len(fail_rungs) == 0,
            "min_break_even_gap_points": round(min_gap, 4),
            "max_cap_unresolved_share_pct": max(
                float(r["cap_unresolved_share_pct"]) for r in detail_rows
                if r["cell"] == cell),
            "cap_flagged_tiers": [r["tier"] for r in detail_rows
                                  if r["cell"] == cell and r["flagged_cap_unresolved_over_1pct"]],
            **flags(),
        }

    # Compare each runner cell with baseline, per tier and ladder.
    base_cells = {r["tier"]: r for r in detail_rows if r["cell"] == "baseline"}
    base_L = ladder_by_cell["baseline"]
    cell_comparisons = []
    for cell in CELL_TAGS[1:]:
        cells = {r["tier"]: r for r in detail_rows if r["cell"] == cell}
        L = ladder_by_cell[cell]
        c100 = cells["100k"]; b100 = base_cells["100k"]
        days_c = L["total_days_to_funded_100k_first_check"]
        days_b = base_L["total_days_to_funded_100k_first_check"]
        extra = {
            "cell": cell, "cell_label": cells["1k"]["cell_label"],
            "runner_fraction_pct": cells["1k"]["runner_fraction"] * 100.0,
            "runner_variant": cells["1k"]["runner_variant"],
            "baseline_avg_pass_pct": round(mean([base_cells[t]["pass_share_pct"] for t in TIERS]), 4),
            "cell_avg_pass_pct": round(mean([cells[t]["pass_share_pct"] for t in TIERS]), 4),
            "pass_delta_by_tier_pp": {
                t: round(cells[t]["pass_share_pct"] - base_cells[t]["pass_share_pct"], 4)
                for t in TIERS},
            "baseline_failing_rungs": base_L["failing_rungs"],
            "cell_failing_rungs": L["failing_rungs"],
            "baseline_min_gap_pt": base_L["min_break_even_gap_points"],
            "cell_min_gap_pt": L["min_break_even_gap_points"],
            "baseline_days_to_funded_100k": days_b,
            "cell_days_to_funded_100k": days_c,
            "baseline_net_external_cash_usd": base_L["net_external_cash_usd"],
            "cell_net_external_cash_usd": L["net_external_cash_usd"],
            "100k_pass_delta_pp": round(c100["pass_share_pct"] - b100["pass_share_pct"], 4),
            "100k_gap_delta_pt": round(c100["gap_to_break_even_points"] - b100["gap_to_break_even_points"], 4),
            "100k_cap_unresolved_delta_pp": round(
                c100["cap_unresolved_share_pct"] - b100["cap_unresolved_share_pct"], 4),
            "100k_median_days_delta": (
                round(c100["median_days_to_pass"] - b100["median_days_to_pass"], 4)
                if c100["median_days_to_pass"] is not None and b100["median_days_to_pass"] is not None
                else None),
            **flags(),
        }
        cell_comparisons.append(extra)

    standins = {
        "setup": "same tape, 138 starts, 20 runs per unresolved attempt, 5-day block bootstrap, 8x cap, seeds sha256('2026-12-29|tier|start_day|run_idx')[:16]; all 6 contest rules ON; same funded side kept",
        "baseline": "plain bank at goal: whole position exits at max(open, goal), as in rules6 all_on",
        "runner_touchdown": "on the first bar with high >= goal: bank (1-r) at max(open, goal), keep r at goal price; runner stop checks start on the NEXT bar; runner high-water starts at touchdown high. Because the stop starts next bar, a touchdown bar that closes below goal can stop the runner at the next open below goal, and a goal bar that opens above goal banks at open while the runner stop stays at goal; this can make average extra profit negative",
        "runner_stop": "runner exit is a stop fill at min(open, stop) on any later bar, with its own per-coin exit spread (half the 0.3385% mean round trip); variant a stop fixed at goal price; variant b when high reaches goal*1.02 (2% past goal price) the stop becomes max(goal*1.01, 0.99*peak) for the NEXT bar, then trails 1% behind peak high",
        "runner_hold": "runner is still part of the 240m trade: if no stop before entry_i+240m it exits at that bar close with exit spread",
        "runner_no_runner": "if the coast-to-finish rule sees that one goal hit would pass the contest (cash before entry*(1+goal) >= target), or a full goal exit at max(open, goal) would reach the target, the whole position banks at goal and no runner is kept",
        "runner_spread": "entry spread paid on full original position; banked part and runner each pay exit spread on their own proceeds",
        "runner_target_floor": "if runner equity reaches contest target or floor at a close, runner exits at that close (same base-engine convention); runner floor flush counts as floor exit, not stop; at 8x cap an open runner is marked at close and counted as open_end / ran on",
        "rule4": "goal touchdown counts as a non-stop exit for the losing-streak breaker; a later runner stop does not add a losing stop because the trade already banked profit (stand-in choice)",
        "past_goal_measure": "percent past goal is measured on max high after touchdown: (peak high / goal price - 1)*100; exit past goal also recorded",
        "extra_profit": "extra profit = runner exit proceeds minus what the runner share would have received if banked at touchdown fill max(open, goal), after the runner exit spread; percent of ticket uses full initial trade size N at entry; percent of runner stake also recorded",
        "ticket_size": "ticket = full initial trade notional N (USD) at entry",
        "poor_coin_snapshot": "same fixed poor-coin snapshot as rules6 study (live coin matrix stand-in, not historical); BTC 1h trend modeled causally on completed hourly closes",
        "rule6": "single-slot engine already enforces max 1 open trade",
    }

    # Data-driven verdict.
    def rank_cell(cell):
        c = next(r for r in detail_rows if r["cell"] == cell and r["tier"] == "100k")
        L = ladder_by_cell[cell]
        return (
            1 if (c["clears_break_even"] and not base_cells["100k"]["clears_break_even"]) else 0,
            float(c["pass_share_pct"]),
            -float(c["cap_unresolved_share_pct"]),
            -(float(L["total_days_to_funded_100k_first_check"])
              if L["total_days_to_funded_100k_first_check"] is not None else 1e18),
            float(mean([r["pass_share_pct"] for r in detail_rows if r["cell"] == cell])),
        )

    best_cell = max(CELL_TAGS[1:], key=rank_cell)
    best_c = next(r for r in detail_rows if r["cell"] == best_cell and r["tier"] == "100k")
    best_L = ladder_by_cell[best_cell]
    b100 = base_cells["100k"]
    improves_100k = (
        best_c["pass_share_pct"] > b100["pass_share_pct"] + 0.05
        or (best_c["clears_break_even"] and not b100["clears_break_even"])
        or len(best_L["failing_rungs"]) < len(base_L["failing_rungs"])
    )
    best_frac_pct = int(round(best_c["runner_fraction"] * 100))
    best_var = best_c["runner_variant"]
    var_text = "a (fixed stop at goal)" if best_var == "a" else "b (goal+2% triggers goal+1% stop, then trails 1% behind peak)"
    if improves_100k:
        recommendation = f"keep_runner{best_frac_pct}_{best_var}"
        verdict_plain = (
            f"Keep the {best_frac_pct}% runner with stop variant {var_text}. "
            f"On the 100k bottleneck it lifts pass rate to {best_c['pass_share_pct']:.2f}% vs "
            f"{b100['pass_share_pct']:.2f}% for plain bank at goal, closes the break-even gap to "
            f"{best_c['gap_to_break_even_points']:+.2f} pt vs {b100['gap_to_break_even_points']:+.2f} pt, "
            f"and leaves cap-unresolved at {best_c['cap_unresolved_share_pct']:.2f}% vs "
            f"{b100['cap_unresolved_share_pct']:.2f}%. Days to first funded $100k check: "
            f"{f2(best_L['total_days_to_funded_100k_first_check'])} vs "
            f"{f2(base_L['total_days_to_funded_100k_first_check'])}."
        )
    else:
        recommendation = "drop_runner"
        verdict_plain = (
            f"Drop the runner and keep plain bank at goal. No runner cell improves the 100k bottleneck: "
            f"the best runner cell ({best_frac_pct}% variant {best_var}) has 100k pass rate "
            f"{best_c['pass_share_pct']:.2f}% vs {b100['pass_share_pct']:.2f}% baseline, gap "
            f"{best_c['gap_to_break_even_points']:+.2f} pt vs {b100['gap_to_break_even_points']:+.2f} pt, "
            f"cap-unresolved {best_c['cap_unresolved_share_pct']:.2f}% vs "
            f"{b100['cap_unresolved_share_pct']:.2f}%, and ladder days to funded $100k check "
            f"{f2(best_L['total_days_to_funded_100k_first_check'])} vs "
            f"{f2(base_L['total_days_to_funded_100k_first_check'])}."
        )
    verdict = {
        "recommendation": recommendation,
        "best_runner_cell": best_cell,
        "best_runner_fraction_pct": best_frac_pct,
        "best_stop_variant": best_var,
        "best_stop_variant_meaning": var_text,
        "improves_100k_bottleneck": bool(improves_100k),
        "plain_english": verdict_plain,
        "baseline_100k_pass_pct": b100["pass_share_pct"],
        "best_100k_pass_pct": best_c["pass_share_pct"],
        "baseline_100k_gap_pt": b100["gap_to_break_even_points"],
        "best_100k_gap_pt": best_c["gap_to_break_even_points"],
        "baseline_100k_cap_unresolved_pct": b100["cap_unresolved_share_pct"],
        "best_100k_cap_unresolved_pct": best_c["cap_unresolved_share_pct"],
        "baseline_days_to_funded_100k": base_L["total_days_to_funded_100k_first_check"],
        "best_days_to_funded_100k": best_L["total_days_to_funded_100k_first_check"],
        **flags(),
    }

    # 100k paragraph generated from the measured numbers.
    k100_lines = []
    for cell in CELL_TAGS:
        c = next(r for r in detail_rows if r["cell"] == cell and r["tier"] == "100k")
        L = ladder_by_cell[cell]
        k100_lines.append(
            f"{cell}: pass {c['pass_share_pct']:.2f}% (BE {c['break_even_pct']:.2f}%, gap "
            f"{c['gap_to_break_even_points']:+.2f} pt), cap-unresolved "
            f"{c['cap_unresolved_share_pct']:.2f}%, median days "
            f"{f2(c['median_days_to_pass'])}, ladder days "
            f"{f2(L['total_days_to_funded_100k_first_check'])}"
            + (" [FLAG >1% cap]" if c["flagged_cap_unresolved_over_1pct"] else ""))

    out = {
        "format": "paper_goal_runner_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False,
        "old_files_kept": True, "no_phone_pushes": True,
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "engine": (
            "honest single-slot engine: 1-minute real bars; stops first; stop fill min(open, stop); "
            "goal fill max(open, goal); no future lows; contest trading fees zero; old study's exact "
            "per-coin measured round-trip cost charged half on entry and half on exit; goal +5.0%, "
            "stop -2.90%, hold 240m; all 6 rules ON; floor checked inside every trade; compounding; "
            "resets at +12%/-3%. Runner cells bank (1-r) at goal and keep r at goal price; runner pays "
            "its own exit spread; stops checked from the next bar; variant b trails 1% after goal+2%."),
        "cell_specs": CELL_SPECS,
        "cost_model": cost_summary,
        "exact_cost_table_used": cost_summary["table"],
        "poor_coin_snapshot": poor_snapshot,
        "poor_coin_snapshot_note": "fixed snapshot copied from rules6 study (live stand-in, not historical)",
        "rule_switch_keys": {str(k): {"key": v[0], "name": v[1]} for k, v in SWITCH_KEYS.items()},
        "all_contest_rules_on": True,
        "modeling_standins": standins,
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
        "ladder_by_cell": ladder_by_cell,
        "cell_comparisons_vs_baseline": cell_comparisons,
        "verdict": verdict,
        "hundred_k_summary_lines": k100_lines,
        "checks_summary": {},
        **flags(),
    }
    all_flag_rows = (detail_rows
                     + [r for L in ladder_by_cell.values() for r in L["rung_rows"]]
                     + [r for L in ladder_by_cell.values() for r in L["path_rows"]]
                     + list(ladder_by_cell.values())
                     + cell_comparisons + [verdict]
                     + [r for rows in boot_rows_by_tag.values() for r in rows])
    out["checks_summary"] = {
        "cells_total": len(detail_rows),
        "cell_settings_total": len(CELL_TAGS),
        "tiers_total": len(TIERS),
        "bootstrap_attempt_runs_total": sum(len(v) for v in boot_rows_by_tag.values()),
        "cells_flagged_cap_unresolved_over_1pct": [
            {"cell": r["cell"], "tier": r["tier"],
             "cap_unresolved_share_pct": r["cap_unresolved_share_pct"]}
            for r in detail_rows if r["flagged_cap_unresolved_over_1pct"]],
        "all_rows_flags_ok": all(
            r.get("paper") is True and r.get("sent") is False
            and r.get("phone_push") is False for r in all_flag_rows),
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        def jw(row):
            base_row = flags()
            base_row.update(row)
            jf.write(json.dumps(base_row, separators=(",", ":")) + "\n")
        jw({"event": "engine", "engine": out["engine"],
            "modeling_standins": standins})
        jw({"event": "cost_model", **{k: v for k, v in cost_summary.items() if k != "table"}})
        for r in cost_summary["table"]:
            jw({"event": "cost_table_row", **r})
        for c, v in poor_snapshot.items():
            jw({"event": "poor_coin_snapshot", "pair": c, **v})
        for tn in TIERS:
            jw({"event": "break_even", **be_rows[tn]})
        for r in detail_rows:
            jw({"event": "cell_result", **r})
        for cell, L in ladder_by_cell.items():
            jw({"event": "ladder_runner_summary", "cell": cell, **L["runner_summary"]})
            for r in L["rung_rows"]:
                jw({"event": "ladder_rung", **r})
            for r in L["path_rows"]:
                jw({"event": "ladder_path", **r})
        for r in cell_comparisons:
            jw({"event": "cell_comparison", **r})
        for rows in boot_rows_by_tag.values():
            for r in rows:
                jw(r)
        jw({"event": "verdict", **verdict})
        jw({"event": "checks_summary", **out["checks_summary"]})

    # Report.
    L = []
    L.append("# Paper goal-plus-runner vs plain bank-at-goal (2026-12-29) - PAPER ONLY")
    L.append("")
    L.append("No live change. No restart. Old paper files untouched. Every record has "
             "`paper:true`, `sent:false`, `phone_push:false`; no phone pushes.")
    L.append("")
    L.append("## Setup")
    L.append("- All 6 contest rules ON. Goal +5.0%, stop -2.90%, hold 240m, one $5,000 slot, "
             "slots=1, size_frac=0, same funded side kept.")
    L.append(f"- Cost model: old study's exact per-coin round-trip table (54 coins, mean "
             f"{cost_summary['mean_roundtrip_pct']:.4f}%), charged half on entry and half on exit. "
             "Runner pays its own exit spread.")
    L.append(f"- Same {len(STARTS)} starts, {RUNS} runs per unresolved attempt, 5-day block bootstrap, "
             f"8x cap, same seeds `sha256('2026-12-29|tier|start_day|run_idx')[:16]`.")
    L.append("- Same poor-coin snapshot as rules6 study (live stand-in, "
             f"{len(poor_set)} of {len(COINS)} coins): {', '.join(sorted(poor_set)) or 'none'}.")
    L.append("- Cells: baseline plain bank at goal; runner20_a; runner20_b; runner25_a; runner25_b. "
             "At goal, bank (1-r), keep r. Variant a stop fixed at goal; variant b once goal+2% is hit, "
             "stop moves to goal+1%, then trails 1% behind peak. If one full goal exit would pass the "
             "contest target, bank the whole position and keep no runner.")
    L.append("")
    L.append("## Stand-ins and modeling notes")
    for k, v in standins.items():
        L.append(f"- **{k}**: {v}")
    L.append("- **Reading the runner table**: extra profit is measured against banking the runner share at the touchdown fill max(open, goal). Because the runner stop checks start on the next bar and fills at min(open, stop), a touchdown bar that closes below goal, or a goal bar that opens above goal, can make average extra negative even when median past-goal MFE is positive. Percent past goal uses the peak high after touchdown; exit past goal is recorded separately in the JSON. Variant b trigger is goal price *1.02 and its raised stop is goal price *1.01.")
    L.append("")
    L.append("## Per-rung results (5 cells x 4 tiers)")
    L.append("| Cell | Tier | Pass % | Break-even % | Clears BE | Gap pt | Floor hit % | Floor survival % | Cap unres % | Median days to pass | Flag >1% |")
    L.append("|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|")
    for r in detail_rows:
        L.append(f"| {r['cell']} | {r['tier']} | {r['pass_share_pct']:.2f} | "
                 f"{r['break_even_pct']:.2f} | {r['clears_break_even']} | "
                 f"{r['gap_to_break_even_points']:+.2f} | {r['floor_hit_share_pct']:.2f} | "
                 f"{r['floor_survival_share_pct']:.2f} | {r['cap_unresolved_share_pct']:.2f} | "
                 f"{f2(r['median_days_to_pass'])} | {r['flagged_cap_unresolved_over_1pct']} |")
    L.append("")
    L.append("## Runner behavior per cell and tier")
    L.append("| Cell | Tier | Runner wins | No-runner goal wins | Mean % past goal | Median % past goal | Hit stop % | Ran on % | Extra $ per runner win | Extra % full ticket |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in detail_rows:
        rs = r["runner_summary"]
        L.append(f"| {r['cell']} | {r['tier']} | {rs['runner_winning_trades_weighted']} | "
                 f"{rs['no_runner_full_bank_goal_wins_weighted']} | "
                 f"{f2(rs['past_goal_mfe_mean_pct'])} | {f2(rs['past_goal_mfe_median_pct'])} | "
                 f"{f2(rs['stop_share_pct'])} | {f2(rs['ran_on_share_pct'])} | "
                 f"{rs['extra_profit_mean_usd_per_runner_win']:.3f} | "
                 f"{rs['extra_profit_mean_pct_of_ticket']:.4f} |")
    L.append("")
    L.append("Definitions: runner wins are goal touchdowns that kept a runner. Mean/median past goal "
             "are max high after touchdown vs goal price. Ran on = did not hit runner stop (hold, "
             "contest target, floor, or still open at cap). Extra profit subtracts what the runner "
             "share would have banked at goal, after the runner exit spread; percent of full initial "
             "ticket N.")
    L.append("")
    L.append("### Runner exits and high-water details (ladder aggregate)")
    L.append("| Cell | Runner wins | Mean % past goal | Median % past goal | Hit stop % | Ran on % | Hold exit % | Contest target % | Open at cap % | Extra $/runner win | Extra % ticket | Extra % runner stake |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cell in CELL_TAGS:
        rs = ladder_by_cell[cell]["runner_summary"]
        L.append(f"| {cell} | {rs['runner_winning_trades_weighted']} | "
                 f"{f2(rs['past_goal_mfe_mean_pct'])} | {f2(rs['past_goal_mfe_median_pct'])} | "
                 f"{f2(rs['stop_share_pct'])} | {f2(rs['ran_on_share_pct'])} | "
                 f"{f2(rs['hold_exit_share_pct'])} | {f2(rs['contest_target_exit_share_pct'])} | "
                 f"{f2(rs['open_at_cap_share_pct'])} | "
                 f"{rs['extra_profit_mean_usd_per_runner_win']:.3f} | "
                 f"{rs['extra_profit_mean_pct_of_ticket']:.4f} | "
                 f"{rs['extra_profit_mean_pct_of_runner_stake']:.4f} |")
    L.append("")
    L.append("## Ladder per cell (kept funded side)")
    L.append("| Cell | Days to funded $100k first check | Net external cash $ | Failing rungs | Min BE gap pt | Max cap unres % | Flag >1% |")
    L.append("|---|---:|---:|---|---:|---:|---|")
    for cell in CELL_TAGS:
        c = ladder_by_cell[cell]
        L.append(f"| {cell} | {f2(c['total_days_to_funded_100k_first_check'])} | "
                 f"{f2(c['net_external_cash_usd'])} | {','.join(c['failing_rungs']) or 'none'} | "
                 f"{c['min_break_even_gap_points']:+.2f} | {c['max_cap_unresolved_share_pct']:.2f} | "
                 f"{','.join(c['cap_flagged_tiers']) or 'none'} |")
    L.append("")
    L.append("### Expected days on each rung")
    L.append("| Cell | 1k | 10k | 25k | 100k |")
    L.append("|---|---:|---:|---:|---:|")
    for cell in CELL_TAGS:
        rs = {r["tier"]: r for r in ladder_by_cell[cell]["rung_rows"]}
        L.append(f"| {cell} | " + " | ".join(
            f2(rs[t]["expected_days_to_promotion"]) for t in TIERS) + " |")
    L.append("")
    L.append("## Cell vs baseline comparison")
    L.append("| Cell | Avg pass % (base / cell) | Failing rungs (base / cell) | Min BE gap pt (base / cell) | Days to funded 100k (base / cell) | 100k pass Δ pp | 100k gap Δ pt | 100k cap Δ pp |")
    L.append("|---|---|---|---|---|---:|---:|---:|")
    for cmp in cell_comparisons:
        L.append(f"| {cmp['cell']} | {cmp['baseline_avg_pass_pct']:.2f} / {cmp['cell_avg_pass_pct']:.2f} | "
                 f"{','.join(cmp['baseline_failing_rungs']) or 'none'} / {','.join(cmp['cell_failing_rungs']) or 'none'} | "
                 f"{cmp['baseline_min_gap_pt']:+.2f} / {cmp['cell_min_gap_pt']:+.2f} | "
                 f"{f2(cmp['baseline_days_to_funded_100k'])} / {f2(cmp['cell_days_to_funded_100k'])} | "
                 f"{cmp['100k_pass_delta_pp']:+.2f} | {cmp['100k_gap_delta_pt']:+.2f} | "
                 f"{cmp['100k_cap_unresolved_delta_pp']:+.2f} |")
    L.append("")
    L.append("## What the runner does to the 100k rung (the bottleneck)")
    for line in k100_lines:
        L.append(f"- {line}")
    L.append("")
    L.append(f"**Plain English verdict:** {verdict_plain}")
    L.append("")
    L.append("## Flagged cells over 1% cap-unresolved")
    flagged = out["checks_summary"]["cells_flagged_cap_unresolved_over_1pct"]
    if not flagged:
        L.append("- None.")
    for f in flagged:
        L.append(f"- {f['cell']} {f['tier']}: cap-unresolved {f['cap_unresolved_share_pct']:.2f}% (over 1%).")
    L.append("")
    L.append("## Paper-only check")
    L.append(f"- All checked detail/ladder/boot/verdict rows have paper:true, sent:false, phone_push:false: "
             f"{out['checks_summary']['all_rows_flags_ok']}.")
    L.append("- No phone pushes, no live orders, no live settings changed, no restart by this study.")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name,
          "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
