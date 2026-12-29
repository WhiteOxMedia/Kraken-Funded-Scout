#!/usr/bin/env python3
"""Paper ladder check for the six contest rules 2026-12-29 (PAPER ONLY).

No live change, no restart, old study files untouched.  Every output row is
paper:true, sent:false, phone_push:false.

Base contest setting (same as paper_ladder_livematch_2026_12_29 a_current):
goal +5.0%, stop -2.90%, hold 240m, bank at goal, one $5,000 slot,
slots=1, size_frac=0, risk 5% when rule 1 is OFF, original 24m thrust pick
stream, same funded side, same 8x 5-day block bootstrap, same 20 runs and
same seeds sha256('2026-12-29|tier|start_day|run_idx')[:16].

Cost model: old study's exact per-coin measured round-trip table (54 coins,
mean 0.3385%, median 0.2694%, range 0.0746%-2.8670%), charged half on entry
and half on exit.

Seven runs: all 6 rules ON, then each rule OFF alone (rule1_off ... rule6_off).
Rules modeled in the sim:
  1 cushion sizing: risk budget = 20% * (cash - floor); size <= budget/stop;
    still capped by $5,000 slot, cash and visible volume.
  2 coast to finish: when cash*(1+goal) >= target, size <= (target-cash)/goal.
  3 break-even stop: when a bar high reaches entry*1.025, stop moves to
    entry*1.0034 for the NEXT bar; stops are checked before goals on every bar.
  4 losing-streak breaker: two stop exits in a row pause real entries; each
    next pick is paper-tracked (goal +5%, stop -2.9%, hold 240m); a paper pick
    hitting goal resumes real entries.
  5 coin/BTC filter: skip poor coins and all picks while BTC 1h EMA20<EMA50.
  6 max one open trade: the single-slot engine already enforces this, so
    rule6_off is identical to all_on by construction (noted in report).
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
OUT_JSON = SB / "paper_ladder_rules6_2026_12_29.json"
OUT_JOURNAL = SB / "paper_ladder_rules6_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_ladder_rules6_2026_12_29_report.md"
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
RULE_TAGS = ("all_on", "rule1_off", "rule2_off", "rule3_off",
             "rule4_off", "rule5_off", "rule6_off")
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
                    idx_map=None, counters=None):
    bars = W["bars"]; px = W["px"]; fee = W["fee"]
    signals = W["sig_by_t"]; dhour = W["dhour"]; btc_down = W["btc_down"]
    on1, on2, on3, on4, on5, on6 = cfg["rules"]
    poor = cfg["poor"]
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
                return out_unresolved(end_j - 1, marked, p)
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
        marked = cash + p["N"] * (float(bars[c]["C"][oi_end]) / p["entry_px"]) * (1.0 - p["fx"])
        return out_unresolved(end_j - 1, marked, p)
    return out_unresolved(end_j - 1, cash, None)


def make_cfg(rule_tag, tier, poor):
    P = float(PRINCIPALS[tier])
    rules = [True, True, True, True, True, True]
    if rule_tag != "all_on":
        no = int(rule_tag[4])
        rules[no - 1] = False
    return {
        "rule": rule_tag, "tier": tier, "principal": P,
        "target": P * 1.12, "floor": P * 0.97,
        "goal": GOAL, "stop": STOP, "hold": HOLD,
        "slots": 1, "slot_usd": 5000.0,
        "rules": rules, "poor": sorted(poor),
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
            W0 = {"bars": bars, "px": px, "sig_by_t": sig_by_t,
                  "dhour": dhour, "btc_down": btc_down, "fee": half_by_coin}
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

    # Summarize 7 x 4 cells.
    detail_rows = []
    for rule_tag in RULE_TAGS:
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
                "rule_run": rule_tag, "tier": tn, "tag": tag,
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

    # Ladders for all 7 configs using the kept funded side.
    ladder_by_run = {}
    for rule_tag in RULE_TAGS:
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

    # Rule verdicts: does turning a rule OFF improve the ladder?
    all_on_L = ladder_by_run["all_on"]
    all_on_cells = {r["tier"]: r for r in detail_rows if r["rule_run"] == "all_on"}
    rule_verdicts = []
    for no in range(1, 7):
        key, name = SWITCH_KEYS[no]
        tag = f"rule{no}_off"
        off_L = ladder_by_run[tag]
        off_cells = {r["tier"]: r for r in detail_rows if r["rule_run"] == tag}
        pass_off = mean([off_cells[t]["pass_share_pct"] for t in TIERS])
        pass_on = mean([all_on_cells[t]["pass_share_pct"] for t in TIERS])
        days_on = all_on_L["total_days_to_funded_100k_first_check"]
        days_off = off_L["total_days_to_funded_100k_first_check"]
        fails_on = len(all_on_L["failing_rungs"])
        fails_off = len(off_L["failing_rungs"])
        gap_on = float(all_on_L["min_break_even_gap_points"])
        gap_off = float(off_L["min_break_even_gap_points"])
        helps_off = False
        if fails_off < fails_on:
            helps_off = True
        elif fails_off == fails_on:
            if gap_off > gap_on + 1e-6:
                helps_off = True
            elif abs(gap_off - gap_on) <= 1e-6 and days_off is not None and days_on is not None:
                if days_off < days_on - 1e-6:
                    helps_off = True
        worse = bool(helps_off)
        if no == 6:
            plain = ("Rule 6 (max 1 open trade) is already enforced by the single-slot engine; "
                     "turning it off gives identical results in this paper sim (stand-in).")
        elif worse:
            plain = (f"Rule {no} ({name}) made the paper results worse: with it OFF the average "
                     f"rung pass rate is {pass_off:.2f}% vs {pass_on:.2f}% with it ON, failing rungs "
                     f"{fails_off} vs {fails_on}, min break-even gap {gap_off:+.2f} vs {gap_on:+.2f} pt, "
                     f"days to funded $100k check {days_off if days_off is not None else 'n/a'} vs "
                     f"{days_on if days_on is not None else 'n/a'}. Anthony can turn it off with the "
                     f"console switch {key}.")
        elif abs(pass_off - pass_on) < 1e-4 and abs(gap_off - gap_on) < 1e-4:
            plain = (f"Rule {no} ({name}) had no measurable effect in this paper sim; keep it ON.")
        else:
            plain = (f"Rule {no} ({name}) did not make the paper results worse: with it OFF the "
                     f"average rung pass rate is {pass_off:.2f}% vs {pass_on:.2f}% ON, failing rungs "
                     f"{fails_off} vs {fails_on}, min break-even gap {gap_off:+.2f} vs {gap_on:+.2f} pt.")
        rule_verdicts.append({
            "rule": no, "rule_name": name, "switch_key": key,
            "all_on_avg_pass_pct": round(float(pass_on), 4),
            "rule_off_avg_pass_pct": round(float(pass_off), 4),
            "all_on_failing_rungs": all_on_L["failing_rungs"],
            "rule_off_failing_rungs": off_L["failing_rungs"],
            "all_on_min_gap_pt": round(gap_on, 4),
            "rule_off_min_gap_pt": round(gap_off, 4),
            "all_on_days_to_funded_100k": days_on,
            "rule_off_days_to_funded_100k": days_off,
            "turning_off_helps": worse,
            "plain_english": plain,
            **flags(),
        })

    standins = {
        "rule1": "modeled exactly (20% of cash-floor risk budget; slot/cash/visible caps kept)",
        "rule2": "modeled exactly (size cap = (target-cash)/goal when one goal reaches target)",
        "rule3": "modeled on 1m bars: trigger at high>=entry*1.025, stop becomes entry*1.0034 for the next bar; stop checked before goal; live ticker may trigger slightly earlier within a minute",
        "rule4": "modeled in-sim with paper picks at the pick price (goal +5%, stop -2.9%, hold 240m); one stand-in: when a paper pick hits goal all open paper picks from that pause episode are cleared (live leaves other paper picks open)",
        "rule5": "BTC 1h trend modeled causally on completed hourly closes from the same tape (EMA20<EMA50); poor-coin list is a FIXED SNAPSHOT of the live coin matrix at study time (judged>=5 and losses>wins), not a historical replay, so look-ahead is possible and some coins may be skipped from minute one",
        "rule6": "not separately observable: the base engine is single-slot and never holds two open trades, so rule6_off is identical to all_on by construction",
    }

    out = {
        "format": "paper_ladder_rules6_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False,
        "old_files_kept": True,
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "engine": ("honest single-slot engine: 1-minute real bars; stops first; stop fill min(open, stop); "
                   "goal fill max(open, goal); no future lows; zero contest trading fees; old study's exact "
                   "per-coin measured round-trip cost charged half on entry and half on exit; goal +5.0%, "
                   "stop -2.90%, hold 240m, bank at goal; floor checked inside every trade; compounding; "
                   "resets at +12%/-3%."),
        "cost_model": cost_summary,
        "exact_cost_table_used": cost_summary["table"],
        "poor_coin_snapshot": poor_snapshot,
        "poor_coin_snapshot_note": "live coin matrix snapshot stand-in for rule 5 (not historical)",
        "rule_switch_keys": {str(k): {"key": v[0], "name": v[1]} for k, v in SWITCH_KEYS.items()},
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
        "ladder_by_run": ladder_by_run,
        "rule_verdicts": rule_verdicts,
        "checks_summary": {
            "cells_total": len(detail_rows),
            "runs_total": len(RULE_TAGS),
            "cells_flagged_cap_unresolved_over_1pct": [
                {"rule_run": r["rule_run"], "tier": r["tier"],
                 "cap_unresolved_share_pct": r["cap_unresolved_share_pct"]}
                for r in detail_rows if r["flagged_cap_unresolved_over_1pct"]
            ],
            "all_rows_flags_ok": all(
                r.get("paper") is True and r.get("sent") is False
                and r.get("phone_push") is False for r in detail_rows),
            **flags(),
        },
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
        for k, L in ladder_by_run.items():
            for r in L["rung_rows"]:
                jw({"event": "ladder_rung", **r})
            for r in L["path_rows"]:
                jw({"event": "ladder_path", **r})
        for row in boot_rows_by_tag.values():
            for r in row:
                jw(r)
        for r in rule_verdicts:
            jw({"event": "rule_verdict", **r})
        jw({"event": "checks_summary", **out["checks_summary"]})

    # Report.
    def f2(v):
        return "n/a" if v is None else f"{v:.2f}"

    L = []
    L.append("# Paper ladder check with the 6 contest rules (2026-12-29) - PAPER ONLY")
    L.append("")
    L.append("No live change. No restart. Old study files untouched. Every record has "
             "`paper:true`, `sent:false`, `phone_push:false`.")
    L.append("")
    L.append("## Setup")
    L.append(f"- Goal +5.0%, stop -2.90%, hold 240m, bank at goal, one $5,000 slot, "
             f"slots=1, size_frac=0. Base risk sizing 5% when rule 1 is OFF.")
    L.append(f"- Cost model: old study's exact per-coin round-trip table (54 coins, mean "
             f"{cost_summary['mean_roundtrip_pct']:.4f}%, median {cost_summary['median_roundtrip_pct']:.4f}%, "
             f"range {cost_summary['min_roundtrip_pct']:.4f}%-{cost_summary['max_roundtrip_pct']:.4f}%), "
             f"charged half on entry and half on exit.")
    L.append(f"- Same {len(STARTS)} starts, {RUNS} runs per unresolved attempt, 5-day block bootstrap, "
             f"8x cap, same seeds `sha256('2026-12-29|tier|start_day|run_idx')[:16]`.")
    L.append("- Runs: all 6 ON, then each single rule OFF (rule1_off ... rule6_off).")
    L.append(f"- Rule 5 poor-coin snapshot (live stand-in, {len(poor_set)} of {len(COINS)} coins): "
             f"{', '.join(sorted(poor_set)) or 'none'}.")
    L.append("")
    L.append("## Which rules the sim could not model exactly (stand-ins)")
    for k, v in standins.items():
        L.append(f"- **{k}**: {v}")
    L.append("")
    L.append("## Per-rung results (7 runs x 4 tiers)")
    L.append("| Run | Tier | Pass % | Break-even % | Clears BE | Gap pt | Floor hit % | Floor survival % | Cap unres % | Median days to pass | Flag >1% |")
    L.append("|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|")
    for r in detail_rows:
        L.append(f"| {r['rule_run']} | {r['tier']} | {r['pass_share_pct']:.2f} | "
                 f"{r['break_even_pct']:.2f} | {r['clears_break_even']} | "
                 f"{r['gap_to_break_even_points']:+.2f} | {r['floor_hit_share_pct']:.2f} | "
                 f"{r['floor_survival_share_pct']:.2f} | {r['cap_unresolved_share_pct']:.2f} | "
                 f"{f2(r['median_days_to_pass'])} | {r['flagged_cap_unresolved_over_1pct']} |")
    L.append("")
    L.append("## Ladder per run (kept funded side)")
    L.append("| Run | Days to funded $100k first check | Net external cash $ | Failing rungs | Min BE gap pt | Max cap unres % |")
    L.append("|---|---:|---:|---|---:|---:|")
    for tag in RULE_TAGS:
        c = ladder_by_run[tag]
        L.append(f"| {tag} | {f2(c['total_days_to_funded_100k_first_check'])} | "
                 f"{f2(c['net_external_cash_usd'])} | {','.join(c['failing_rungs']) or 'none'} | "
                 f"{c['min_break_even_gap_points']:+.2f} | {c['max_cap_unresolved_share_pct']:.2f} |")
    L.append("")
    L.append("### Expected days on each rung")
    L.append("| Run | 1k | 10k | 25k | 100k |")
    L.append("|---|---:|---:|---:|---:|")
    for tag in RULE_TAGS:
        rs = {r["tier"]: r for r in ladder_by_run[tag]["rung_rows"]}
        L.append(f"| {tag} | " + " | ".join(
            f2(rs[t]["expected_days_to_promotion"]) for t in TIERS) + " |")
    L.append("")
    L.append("## What each rule did to the paper results (all ON vs that rule OFF)")
    for v in rule_verdicts:
        L.append(f"- **Rule {v['rule']} ({v['rule_name']}, switch `{v['switch_key']}`)**: "
                 f"{v['plain_english']}")
    L.append("")
    L.append("## Paper-only check")
    L.append(f"- All detail rows have paper:true, sent:false, phone_push:false: "
             f"{out['checks_summary']['all_rows_flags_ok']}.")
    L.append("- No phone pushes, no live orders, no live settings changed by this study.")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name,
          "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
