"""Phase 1 sequence test runner: S3 same-bar exit order and S4 push-to-buy timing.

Uses the strict unseen back tape (race_bars_back.npz, first 224 days,
2026-01-01..2026-08-12) and the fee-first bar.  One fixed rule is held for
all tests (default: locked live rule 71 in racer_config.json active_setting,
raw entry timing).  Only the exit order (S3) or the push-to-buy timing (S4)
changes.

S3 exit orders:
  stop_first   stop wins a same-bar tie (current / conservative)
  goal_first   goal wins a same-bar tie
  trail_first  trail wins a same-bar tie, then stop, then goal
  time_first   hold-end close wins a tie on the final hold bar

S4 push-to-buy timings (after the push bar k reaches the push level):
  push_fill_now  current: fill max(open[k], level) on bar k
  same_bar_close fill close[k] on bar k
  next_bar_open  fill open[k+1] on bar k+1
  plus_60s       fill close[k+1] (one minute after the same-bar close)

Fee-first bar (per variant, checked on all four tiers):
  * Scout Funded round trip 0.08% charged once on exit (0.12% stress also
    reported),
  * strict unseen back tape: half 1 and half 2 mean net > 0 with at least
    10 trades in each half, at least 3 of 4 quarters positive (tier 1k),
  * all four tiers checked; tier 100k must trade and be positive.
  * Beats shuffled control (S8) and live forward proof are still required
    before any promotion.  This runner never promotes or edits a live rule.

This script only simulates.  It reads sandbox tape files and racer_config.json
(active_setting, read-only) and writes only the --result file (and --report
when asked).  It never reads holdout front days 92-122 and never clips past
the 224 unseen days.

Usage:
    python race_sequence_tests.py
    python race_sequence_tests.py --spec sweep_specs/sequence_s3_s4_back.json \
        --result sweep_out/sequence_s3_s4_back_result.json \
        --report SEQUENCE_S3_S4_REPORT.md --workers 4
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

S3_ORDERS = ("stop_first", "goal_first", "trail_first", "time_first")
S4_TIMINGS = ("push_fill_now", "same_bar_close", "next_bar_open", "plus_60s")
S1_VARIANTS = ("gate_before_pick", "pick_before_gate")
S2_VARIANTS = ("memory_before_pick", "memory_after_pick")
S5_VARIANTS = ("reserve_before_pick", "reserve_after_pick")
S6_VARIANTS = ("each_trade", "daily", "weekly")
S7_VARIANTS = ("current_order", "deliver_before_validate")
S8_VARIANTS = ("best_sequence",)
VARIANTS_BY_TEST = {
    "S3": S3_ORDERS,
    "S4": S4_TIMINGS,
    "S1": S1_VARIANTS,
    "S2": S2_VARIANTS,
    "S5": S5_VARIANTS,
    "S6": S6_VARIANTS,
    "S7": S7_VARIANTS,
    "S8": S8_VARIANTS,
}
TESTS = ("S3", "S4", "S1", "S2", "S5", "S6", "S7", "S8")
S3_QUESTIONS = {
    "S3": "Which same-bar exit order is honest and best after fees?",
    "S4": "Does delay from push to paper buy lose the edge?",
    "S1": "Gate before pick vs pick before gate: same entries? Less work?",
    "S2": "Coin memory before pick vs after pick: avoid bad coins or cut winners?",
    "S5": "Floor and fee reserve check before pick vs after pick: fewer broken floors, fewer fee-negative trades?",
    "S6": "Overwatch tune cadence: each trade, daily, weekly: better forward numbers without overfit?",
    "S7": "Push chain order: generate, validate, deliver, ledger write, console: no orphan push, no ledger gap?",
    "S8": "Shuffled control for the best sequence: is the gain real or luck?",
}
ALL_TIERS = ("1k", "10k", "25k", "100k")
DEFAULT_SHUFFLES = 20
SHUFFLE_BASE_SEED = 20261221
SUPPORTED_GATES = ("none", "depth", "loudest_hours", "btc_trend", "vol_confirm",
                   "spread_filter", "anti_chase", "session_open")
ORDER_PRIORITY = {
    "stop_first": {"stop": 0, "goal": 1, "trail": 2, "time": 3},
    "goal_first": {"goal": 0, "stop": 1, "trail": 2, "time": 3},
    "trail_first": {"trail": 0, "stop": 1, "goal": 2, "time": 3},
    "time_first": {"time": 0, "stop": 1, "goal": 2, "trail": 3},
}
ORDER_NOTE = {
    "stop_first": "stop wins same-bar ties (conservative, honest under 1m bars)",
    "goal_first": "goal wins same-bar ties (optimistic when a bar touches goal and stop)",
    "trail_first": "trail wins same-bar ties, then stop, then goal",
    "time_first": "hold-end close wins ties on the final hold bar",
}
FEE_FIRST_COST_RT = 0.0008
FEE_FIRST_STRESS_RT = 0.0012
MIN_HALF_TRADES = 10


def _now():
    return datetime.now(timezone.utc).isoformat()


def _setting_sha(setting):
    raw = json.dumps(setting, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


# ── Entries ──────────────────────────────────────────────────────────────
def push_candidates(bars, sigs, slot, push_usd, T_end, coins=None):
    """Push validity: first bar k in [ts, ts+60) whose high reaches the push level."""
    frac = float(push_usd) / float(slot) + rg.PUSH_BUFFER
    coin_list = list(sigs.keys() if coins is None else coins)
    out = {}
    for c in coin_list:
        b = bars[c]
        ks = []
        lvls = []
        for (ts, spx, _strength) in sigs.get(c, []):
            ts = int(ts)
            if ts >= T_end:
                continue
            lvl = float(spx) * (1.0 + frac)
            hi = b["H"][ts:min(ts + 60, T_end)]
            if len(hi) == 0:
                continue
            hit = hi >= lvl
            if not hit.any():
                continue
            k = ts + int(np.argmax(hit))
            ks.append(k)
            lvls.append(lvl)
        out[c] = (np.asarray(ks, dtype=np.int64),
                  np.asarray(lvls, dtype=np.float64))
    return out


def entries_for_timing(bars, pushes, timing, T_end, D=None, tier_name=None,
                       gate="none"):
    """Build entries for one S4 timing variant from the same valid pushes."""
    if timing not in S4_TIMINGS:
        raise ValueError(f"unknown S4 timing: {timing}")
    need_flags = gate not in ("none", None)
    if need_flags and (D is None or tier_name is None):
        raise ValueError("gate flags need tape data D and tier_name")
    out = {}
    for c, (ks, lvls) in pushes.items():
        b = bars[c]
        ts = []
        pxs = []
        for k, lvl in zip(ks, lvls):
            k = int(k)
            lvl = float(lvl)
            if timing == "push_fill_now":
                t = k
                px = max(float(b["O"][k]), lvl)
            elif timing == "same_bar_close":
                t = k
                px = float(b["C"][k])
            elif timing == "next_bar_open":
                if k + 1 >= T_end:
                    continue
                t = k + 1
                px = float(b["O"][k + 1])
            else:  # plus_60s
                if k + 1 >= T_end:
                    continue
                t = k + 1
                px = float(b["C"][k + 1])
            if t >= T_end or not math.isfinite(px) or px <= 0.0:
                continue
            ts.append(t)
            pxs.append(px)
        t_arr = np.asarray(ts, dtype=np.int64)
        px_arr = np.asarray(pxs, dtype=np.float64)
        ent = {"t": t_arr, "px": px_arr}
        if need_flags:
            tier = rg.TIERS[tier_name]
            ent["depth"] = D.avg15[c][t_arr] >= tier["depth"]
            ent["vol"] = b["V"][t_arr] > D.volmed20[c][t_arr]
            ent["loud"] = np.asarray(
                [((int(k) % 1440) // 60) in D.loud_hours for k in t_arr],
                dtype=bool)
            ent["spread"] = np.full(len(t_arr), bool(D.spread_ok[c]), dtype=bool)
            prev = np.where(t_arr >= 60, b["C"][np.maximum(t_arr - 60, 0)],
                            b["O"][0])
            ent["chase"] = (b["C"][t_arr] / prev - 1.0) <= 0.02
            ent["session"] = np.asarray(
                [12 <= ((int(k) % 1440) // 60) < 16 for k in t_arr],
                dtype=bool)
        out[c] = ent
    return out


# ── Exits ────────────────────────────────────────────────────────────────
def build_exits(bars, entries, stop_idx, stop, goal, trail, hold, plan,
                order, T_end, coins=None):
    """Build exits with one same-bar order rule.

    Returns (outs, ties, reasons).  Arrays have len(STOP_GRID) columns and
    only the stop_idx column is filled; this runner supports risk modes that
    use one fixed stop index (rule 71: percent 5%).
    """
    if order not in ORDER_PRIORITY:
        raise ValueError(f"unknown S3 order: {order}")
    prio = ORDER_PRIORITY[order]
    ncol = len(rg.STOP_GRID)
    stop_idx = int(stop_idx)
    stop = float(stop)
    coin_list = list(entries.keys() if coins is None else coins)
    plan = list(plan or [])
    outs = {}
    ties = {
        "stop_and_goal_same_bar": 0,
        "stop_and_trail_same_bar": 0,
        "goal_and_trail_same_bar": 0,
        "stop_on_hold_end_bar": 0,
        "goal_on_hold_end_bar": 0,
        "trail_on_hold_end_bar": 0,
    }
    reasons = Counter()
    for c in coin_list:
        ent = entries[c]
        b = bars[c]
        n = len(ent["t"])
        ex_idx = np.zeros((n, ncol), dtype=np.int64)
        ex_g = np.zeros((n, ncol), dtype=np.float64)
        w_g = np.zeros((n, ncol), dtype=np.float64)
        for i in range(n):
            t = int(ent["t"][i])
            px = float(ent["px"][i])
            idx0 = t + 1
            idx1 = min(t + int(hold) + 1, T_end)
            if idx1 <= idx0:
                ex_idx[i, stop_idx] = min(t, T_end - 1)
                ex_g[i, stop_idx] = 0.0
                w_g[i, stop_idx] = 0.0
                continue
            h = b["H"][idx0:idx1]
            l = b["L"][idx0:idx1]
            cc = b["C"][idx0:idx1]
            M = len(h)
            gi = M
            if goal is not None:
                hit_g = h >= px * (1.0 + float(goal))
                if hit_g.any():
                    gi = int(np.argmax(hit_g))
            si = M
            hit_s = l <= px * (1.0 - stop)
            if hit_s.any():
                si = int(np.argmax(hit_s))
            ti = M
            tr_g = 0.0
            if trail is not None:
                peak = np.maximum.accumulate(h)
                tstop = peak * (1.0 - float(trail))
                hit_t = l <= tstop
                if hit_t.any():
                    ti = int(np.argmax(hit_t))
                    tr_g = min(float(cc[ti]), float(tstop[ti])) / px - 1.0
            if si < M and gi < M and si == gi:
                ties["stop_and_goal_same_bar"] += 1
            if si < M and ti < M and si == ti:
                ties["stop_and_trail_same_bar"] += 1
            if gi < M and ti < M and gi == ti:
                ties["goal_and_trail_same_bar"] += 1
            if si == M - 1:
                ties["stop_on_hold_end_bar"] += 1
            if gi == M - 1:
                ties["goal_on_hold_end_bar"] += 1
            if ti == M - 1:
                ties["trail_on_hold_end_bar"] += 1
            time_g = float(cc[-1]) / px - 1.0
            events = [(M - 1, prio["time"], "time", time_g)]
            if si < M:
                events.append((si, prio["stop"], "stop", -stop))
            if gi < M:
                events.append((gi, prio["goal"], "goal", float(goal)))
            if ti < M:
                events.append((ti, prio["trail"], "trail", tr_g))
            ei, _p, reason, eg = min(events, key=lambda z: (z[0], z[1]))
            reasons[reason] += 1
            if plan:
                hit_frac = 0.0
                add = 0.0
                for frac, lev in plan:
                    if frac <= 0:
                        continue
                    hitl = h[:ei + 1] >= px * (1.0 + float(lev))
                    if hitl.any():
                        hit_frac += frac
                        add += frac * lev
                if hit_frac > 0:
                    take = min(hit_frac, 0.8)
                    eg = add * (take / hit_frac) + (1.0 - take) * eg
            low = float(np.min(l[:ei + 1])) / px - 1.0
            ex_idx[i, stop_idx] = idx0 + ei
            ex_g[i, stop_idx] = eg
            w_g[i, stop_idx] = min(eg, low)
        outs[c] = {"exit_idx": ex_idx, "exit_gross": ex_g,
                   "worst_gross": w_g}
    return outs, ties, dict(reasons)


# ── Scoring and the fee-first bar ────────────────────────────────────────
def _seg(rows):
    n = len(rows)
    if n == 0:
        return {"trades": 0, "wins": 0, "win_rate": 0.0, "mean_net_pct": 0.0}
    w = sum(1 for x in rows if x > 0)
    return {"trades": n, "wins": w, "win_rate": round(100.0 * w / n, 2),
            "mean_net_pct": round(sum(rows) / n, 4)}


def trade_scoring(ent, outs, stop_idx, unseen_days, cost, coins, D=None,
                  gate="none", tier=None, goal=None):
    """Trade-level mean net % after one round-trip cost, by half and quarter."""
    T_end = int(unseen_days) * 1440
    half_days = int(unseen_days) // 2
    q_days = max(1, int(unseen_days) // 4)
    rows_half = {1: [], 2: []}
    rows_q = {1: [], 2: [], 3: [], 4: []}
    all_rows = []
    stop_idx = int(stop_idx)
    for c in coins:
        e = ent[c]
        o = outs[c]
        n = len(e["t"])
        for i in range(n):
            t = int(e["t"][i])
            if t >= T_end:
                continue
            if gate not in ("none", None):
                if D is None or tier is None:
                    raise ValueError("gate check needs D and tier")
                if not core._gate_ok(D, ent, c, i, gate, rg.TIERS[tier]["slot"],
                                     goal, float(cost)):
                    continue
            eg = float(o["exit_gross"][i, stop_idx])
            if not math.isfinite(eg):
                continue
            pct = (eg - float(cost)) * 100.0
            all_rows.append(pct)
            day = int(t // 1440)
            rows_half[1 if day < half_days else 2].append(pct)
            rows_q[min(4, day // q_days + 1)].append(pct)
    h1 = _seg(rows_half[1])
    h2 = _seg(rows_half[2])
    qs = [_seg(rows_q[k]) for k in (1, 2, 3, 4)]
    full = _seg(all_rows)
    full["mean_net_pct_exact"] = (
        round(sum(all_rows) / n, 6) if (n := len(all_rows)) else 0.0)
    return {
        "full": full,
        "half1": h1,
        "half2": h2,
        "quarters": {f"q{i + 1}": qs[i] for i in range(4)},
    }


def tier_gate_pass(sc, min_half=MIN_HALF_TRADES):
    h1 = sc["half1"]
    h2 = sc["half2"]
    qs = [sc["quarters"][f"q{i + 1}"]["mean_net_pct"] for i in range(4)]
    return bool(
        h1["trades"] >= int(min_half) and h1["mean_net_pct"] > 0.0
        and h2["trades"] >= int(min_half) and h2["mean_net_pct"] > 0.0
        and sum(1 for q in qs if q > 0.0) >= 3)


def assess_fee_first(tier_results, min_half=MIN_HALF_TRADES,
                     cost_rt=FEE_FIRST_COST_RT,
                     tiers_expected=ALL_TIERS):
    """Check one variant against the fee-first back-tape bar."""
    failing = []
    checks = {}
    cost_ok = float(cost_rt) >= FEE_FIRST_COST_RT - 1e-12
    checks["cost_law_funded_0.08pct_rt"] = bool(cost_ok)
    if not cost_ok:
        failing.append(f"cost_law.cost_rt={cost_rt}<0.0008")
    missing = [t for t in tiers_expected if t not in tier_results]
    all_four = not missing
    checks["all_four_tiers_checked"] = bool(all_four)
    for t in missing:
        failing.append(f"{t}.missing")
    primary = "1k" if "1k" in tier_results else (
        tiers_expected[0] if tiers_expected[0] in tier_results else None)
    if primary is not None:
        gd = tier_results[primary]["gate_detail"]
        h1_ok = (gd["half1_trades"] >= int(min_half)
                 and gd["half1_mean_net_pct"] > 0.0)
        h2_ok = (gd["half2_trades"] >= int(min_half)
                 and gd["half2_mean_net_pct"] > 0.0)
        qs = list(gd["quarter_means_pct"])
        q_ok = sum(1 for q in qs if q > 0.0) >= 3
        checks["primary_half1_positive_min10"] = bool(h1_ok)
        checks["primary_half2_positive_min10"] = bool(h2_ok)
        checks["primary_3of4_quarters_positive"] = bool(q_ok)
        if gd["half1_trades"] < int(min_half):
            failing.append(f"{primary}.half1_trades<{min_half}")
        if gd["half1_mean_net_pct"] <= 0.0:
            failing.append(f"{primary}.half1_mean_net_pct<=0")
        if gd["half2_trades"] < int(min_half):
            failing.append(f"{primary}.half2_trades<{min_half}")
        if gd["half2_mean_net_pct"] <= 0.0:
            failing.append(f"{primary}.half2_mean_net_pct<=0")
        if not q_ok:
            failing.append(f"{primary}.quarters_positive<3")
    else:
        h1_ok = h2_ok = q_ok = False
        checks["primary_half1_positive_min10"] = False
        checks["primary_half2_positive_min10"] = False
        checks["primary_3of4_quarters_positive"] = False
    t100 = tier_results.get("100k")
    t100_trades = bool(t100 and t100["trades"] > 0)
    t100_pos = bool(t100 and t100["mean_net_pct"] > 0.0)
    checks["tier_100k_trades"] = t100_trades
    checks["tier_100k_positive"] = t100_pos
    if not t100_trades:
        failing.append("100k.no_trades")
    elif not t100_pos:
        failing.append("100k.mean_net_pct<=0")
    base_pass = bool(
        cost_ok and all_four and primary is not None
        and h1_ok and h2_ok and q_ok and t100_trades and t100_pos)
    return {
        "checks": checks,
        "failing_cells": failing,
        "fee_first_bar_pass": base_pass,
        "beats_shuffled_control": "not_run_S8",
        "live_forward_proof": "not_started",
        "promotable": False,
        "still_required": list(failing) + ["S8 shuffled control",
                                           "live forward proof"],
    }


# ── Contest run (same shape as race_evidence_back.py) ────────────────────
def run_contest(D, ent, outs, tier, ec, T_end, unseen_days, coins):
    kw = dict(
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01),
    )
    wins = losses = trades = tw = 0
    floor_hits = unfinished = 0
    worst = []
    bests = []
    for day in range(int(unseen_days)):
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=day * 1440, end_t=T_end, coins=coins,
            no_rotate=bool(ec.get("no_rotate", False)), **kw)
        w = int(st.get("wins") or 0)
        l = int(st.get("losses") or 0)
        wins += w
        losses += l
        trades += int(st.get("trades") or 0)
        tw += int(st.get("wins_trades") or 0)
        floor_hits += max(0, l - int(st.get("early_stops") or 0))
        unfinished += 1 if st.get("unfinished") else 0
        if st.get("worst_bal") is not None:
            worst.append(float(st["worst_bal"]))
        if st.get("best_days") is not None:
            bests.append(st["best_days"])
    return {
        "starts": int(unseen_days),
        "paths": wins + losses,
        "wins": wins,
        "losses": losses,
        "floor_hits": floor_hits,
        "unfinished": unfinished,
        "trades": trades,
        "trade_wins": tw,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "worst_bal": round(min(worst), 2) if worst else None,
        "best_days": min(bests) if bests else None,
    }


# ── S1-S8 helpers and 20-shuffle control ─────────────────────────────────
class _TapeView:
    """Light-weight tape view for shuffled day blocks (same fixed rule path)."""

    def __init__(self, bars, cost, tape_name="race_bars_back.npz"):
        self.bars = bars
        self.cost = cost
        self.tape_name = tape_name
        self.sig_cache = {}
        self.entry_cache = {}
        self.out_cache = {}


def _shuffled_view(D, unseen_days, rng):
    """Permute whole UTC day blocks inside tune half and test half; stitch."""
    days = int(unseen_days)
    T_use = days * 1440
    half = days // 2
    perm = np.r_[rng.permutation(half), half + rng.permutation(days - half)]
    bars = {}
    for c in rg.COINS:
        b = D.bars[c]
        O0 = np.asarray(b["O"][:T_use], dtype=np.float64).reshape(days, 1440)
        C0 = np.asarray(b["C"][:T_use], dtype=np.float64).reshape(days, 1440)
        prev = float(C0[0, -1])
        if not np.isfinite(prev) or prev <= 0:
            prev = 1.0
        scales = np.ones(days, dtype=np.float64)
        for di, src in enumerate(perm):
            src = int(src)
            op = float(O0[src, 0])
            if not np.isfinite(op) or op <= 0:
                op = prev
            scale = prev / op
            scales[di] = scale
            cl = float(C0[src, -1]) * scale
            if np.isfinite(cl) and cl > 0:
                prev = cl
        out_c = {}
        for k in "OHLCV":
            src = np.asarray(b[k][:T_use], dtype=np.float64).reshape(days, 1440)
            arr = src[perm].copy()
            if k != "V":
                arr *= scales[:, None]
            out_c[k] = arr.reshape(-1)
        bars[c] = out_c
    return _TapeView(bars, D.cost, getattr(D, "tape_name", "race_bars_back.npz"))


def _load_coin_memory():
    p = ROOT / "racer_coin_timing.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else None
    except Exception:
        return None


def _base_sigs_pushes(D, ec, tier_name, T_end, timing=None):
    sigs = rg.signals_for(D, ec["family"], ec["params"], timing)
    pushes = push_candidates(D.bars, sigs, rg.TIERS[tier_name]["slot"],
                             ec["push_usd"], T_end, rg.COINS)
    return sigs, pushes


def _ent_from_pushes(D, ec, tier_name, pushes, timing, T_end):
    has_flags = hasattr(D, "avg15")
    return entries_for_timing(D.bars, pushes, timing, T_end,
                              D=D if has_flags else None,
                              tier_name=tier_name if has_flags else None,
                              gate=ec["gate"])


def _empty_ent_like(ent, mask_fn):
    out = {}
    for c, e in ent.items():
        t = e["t"]
        mask = mask_fn(c, t)
        out[c] = {k: (v[mask] if hasattr(v, "shape") else v)
                  for k, v in e.items()}
    return out


def entries_with_coin_timing(D, sigs, slot, push_usd, T_end, timing, coins=None):
    """Build push entries with per-coin memory wait/hours (S2 before pick)."""
    frac = float(push_usd) / float(slot) + rg.PUSH_BUFFER
    out = {}
    for c in list(sigs.keys() if coins is None else coins):
        b = D.bars[c]
        tk = timing.get(c) if timing else None
        wait = max(0, int(tk.get("wait_before_entry_min", 0))) if tk else 0
        allowed = None
        if tk and tk.get("entry_hours") is not None:
            allowed = set(int(h) for h in tk["entry_hours"])
        ts = []
        pxs = []
        for (sig_ts, spx, _strength) in sigs.get(c, []):
            sig_ts = int(sig_ts)
            start = sig_ts + wait
            if start >= T_end:
                continue
            lvl = float(spx) * (1.0 + frac)
            hi = b["H"][start:min(start + 60, T_end)]
            if len(hi) == 0:
                continue
            hit = hi >= lvl
            if not hit.any():
                continue
            k = start + int(np.argmax(hit))
            if allowed is not None and ((k % 1440) // 60) not in allowed:
                continue
            px = max(float(b["O"][k]), lvl)
            if not math.isfinite(px) or px <= 0.0:
                continue
            ts.append(k)
            pxs.append(px)
        out[c] = {"t": np.asarray(ts, dtype=np.int64),
                  "px": np.asarray(pxs, dtype=np.float64)}
    return out


def _signal_time_entries(sigs, T_end, coins=None):
    out = {}
    for c in list(sigs.keys() if coins is None else coins):
        ts = []
        pxs = []
        for (t, px, _strength) in sigs.get(c, []):
            t = int(t)
            px = float(px)
            if t >= T_end or not math.isfinite(px) or px <= 0.0:
                continue
            ts.append(t)
            pxs.append(px)
        out[c] = {"t": np.asarray(ts, dtype=np.int64),
                  "px": np.asarray(pxs, dtype=np.float64)}
    return out


def _reserve_before_filter(ent, ec, tier_name, cost_rt, T_end):
    tier = rg.TIERS[tier_name]
    start = float(tier["start"])
    floor = float(tier["floor"])
    slot = float(tier["slot"])
    cushion = start - floor
    stop = float(ec.get("stop") or 0.0)
    mode = ec.get("risk_mode", "percent")
    rv = float(ec.get("risk_value", 0.25))
    if mode == "percent":
        risk_d = rv * start
    elif mode == "dollar":
        risk_d = rv * float(tier.get("unit", 1.0))
    else:
        risk_d = 0.5 * cushion
    notional = min(slot, risk_d / stop) if stop > 0 else 0.0
    worst_loss = notional * stop
    fee = notional * float(cost_rt)
    goal = ec.get("goal")
    fee_ok = (goal is None) or (float(goal) > float(cost_rt))
    floor_ok = cushion > (worst_loss + fee)
    keep_ok = bool(fee_ok and floor_ok)
    before = int(sum(len(e["t"]) for e in ent.values()))
    out = _empty_ent_like(ent, lambda c, t: (t < T_end) & keep_ok)
    after = int(sum(len(e["t"]) for e in out.values()))
    return out, {
        "reserve_check_pass": keep_ok,
        "cushion_usd": round(cushion, 4),
        "worst_loss_usd": round(worst_loss, 4),
        "fee_usd": round(fee, 4),
        "fee_ok": fee_ok,
        "floor_ok": floor_ok,
        "gated_entries": before - after,
    }


def _entry_records(ent, outs, stop_idx, cost_rt, T_end):
    recs = []
    for ci, c in enumerate(rg.COINS):
        if c not in ent:
            continue
        e = ent[c]
        o = outs[c]
        n = len(e["t"])
        for i in range(n):
            ti = int(e["t"][i])
            if ti >= T_end:
                continue
            eg = float(o["exit_gross"][i, stop_idx])
            if not math.isfinite(eg):
                continue
            ex_t = int(o["exit_idx"][i, stop_idx])
            net = (eg - float(cost_rt)) * 100.0
            recs.append((ti, ci, i, c, ex_t, net))
    recs.sort(key=lambda r: (r[0], r[1], r[2]))
    return recs


def _cadence_filter(ent, outs, recs, cadence, T_end):
    keep = {c: np.zeros(len(ent[c]["t"]), dtype=bool) for c in ent}
    trades_sorted = sorted(recs, key=lambda r: (r[4], r[0], r[1], r[2]))
    stats = {}
    allowed = {}
    state = {"i": 0}

    def apply_closed(until):
        while (state["i"] < len(trades_sorted)
               and trades_sorted[state["i"]][4] <= until):
            r = trades_sorted[state["i"]]
            s = stats.setdefault(r[3], [0, 0.0])
            s[0] += 1
            s[1] += r[5]
            state["i"] += 1

    def refresh():
        for c in rg.COINS:
            s = stats.get(c)
            allowed[c] = (s is None or s[0] == 0 or (s[1] / s[0]) > 0.0)

    refresh()
    if cadence == "each_trade":
        for r in recs:
            apply_closed(r[0])
            refresh()
            if allowed.get(r[3], True):
                keep[r[3]][r[2]] = True
    elif cadence in ("daily", "weekly"):
        step = 1 if cadence == "daily" else 7
        cur_bucket = None
        for r in recs:
            day = int(r[0] // 1440)
            bucket = (day // step) * step * 1440
            if bucket != cur_bucket:
                apply_closed(bucket)
                refresh()
                cur_bucket = bucket
            if allowed.get(r[3], True):
                keep[r[3]][r[2]] = True
    else:
        raise ValueError(f"unknown cadence: {cadence}")
    out = {}
    for c in ent:
        mask = keep[c]
        out[c] = {k: (v[mask] if hasattr(v, "shape") else v)
                  for k, v in ent[c].items()}
    outs2 = {}
    for c in outs:
        mask = keep.get(c)
        if mask is None:
            outs2[c] = outs[c]
        else:
            outs2[c] = {k: (v[mask] if hasattr(v, "shape") and v.ndim >= 1
                            and len(v) == len(mask) else v)
                        for k, v in outs[c].items()}
    kept = int(sum(int(v.sum()) for v in keep.values()))
    return out, outs2, {"records": len(recs), "kept": kept,
                        "dropped": len(recs) - kept}


def _choose_s8_sequence():
    best = None
    for test in ("S1", "S2", "S5", "S6", "S7"):
        p = ROOT / "sweep_out" / f"sequence_{test}_back_result.json"
        if not p.exists():
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        td = (doc.get("tests") or {}).get(test) or {}
        for variant, vd in (td.get("variants") or {}).items():
            s = vd.get("summary") or {}
            val = s.get("primary_test_half_mean_net_pct")
            if val is None:
                val = s.get("primary_mean_net_pct")
            if val is None:
                continue
            cand = (float(val), test, variant, p.name)
            if best is None or cand[0] > best[0]:
                best = cand
    if best is None:
        return {"test": "S3", "variant": "stop_first",
                "from_result": None, "reason": "no prior S1/S2/S5/S6/S7 result"}
    return {"test": best[1], "variant": best[2],
            "from_result": best[3],
            "test_half_mean_net_pct": best[0]}


def _build_variant(D, ec, test, variant, tier, T_end, cost_rt, s8_choice=None):
    plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
    meta = {"sequence_test": test, "variant": variant}
    eff_test = test
    eff_variant = variant
    ec_eval = ec
    if test == "S8":
        ch = s8_choice or _choose_s8_sequence()
        eff_test = ch.get("test", "S3")
        eff_variant = ch.get("variant", "stop_first")
        meta["chosen_from"] = ch
        meta["sequence_test"] = eff_test
        meta["variant"] = eff_variant
    ties = {"stop_and_goal_same_bar": 0, "stop_and_trail_same_bar": 0,
            "goal_and_trail_same_bar": 0, "stop_on_hold_end_bar": 0,
            "goal_on_hold_end_bar": 0, "trail_on_hold_end_bar": 0}
    reasons = {}
    sigs = None
    if eff_test == "S3":
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, None)
        ent = _ent_from_pushes(D, ec, tier, pushes, "push_fill_now", T_end)
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, eff_variant, T_end, rg.COINS)
        meta["exit_order"] = eff_variant
    elif eff_test == "S4":
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, None)
        ent = _ent_from_pushes(D, ec, tier, pushes, eff_variant, T_end)
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
        meta["push_timing"] = eff_variant
    elif eff_test == "S1":
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, None)
        ent = _ent_from_pushes(D, ec, tier, pushes, "push_fill_now", T_end)
        total = int(sum(len(e["t"]) for e in ent.values()))
        gate = ec.get("gate", "none")
        gated = 0
        if eff_variant == "gate_before_pick":
            if gate not in ("none", None) and hasattr(D, "avg15"):
                ent2 = {}
                for c, e in ent.items():
                    n = len(e["t"])
                    keep = np.zeros(n, dtype=bool)
                    for i in range(n):
                        if int(e["t"][i]) >= T_end:
                            continue
                        keep[i] = core._gate_ok(
                            D, ent, c, i, gate, rg.TIERS[tier]["slot"],
                            ec["goal"], float(cost_rt))
                    ent2[c] = {k: (v[keep] if hasattr(v, "shape") else v)
                               for k, v in e.items()}
                ent = ent2
                gated = total - int(sum(len(e["t"]) for e in ent.values()))
                ec_eval = copy.copy(ec)
                ec_eval["gate"] = "none"
            meta["gate_check"] = "before pick"
        else:
            meta["gate_check"] = "after pick (inside contest)"
        meta["candidates_before_gate"] = total
        meta["gated_before_pick"] = gated
        meta["same_entries_as_pick_before_gate"] = (gate in ("none", None))
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    elif eff_test == "S2":
        timing = _load_coin_memory() if eff_variant == "memory_before_pick" else None
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, timing)
        if eff_variant == "memory_before_pick":
            ent = entries_with_coin_timing(
                D, sigs, rg.TIERS[tier]["slot"], ec["push_usd"], T_end,
                timing, rg.COINS)
        else:
            ent = _ent_from_pushes(D, ec, tier, pushes, "push_fill_now", T_end)
        meta["coin_memory_used"] = timing is not None
        meta["coin_memory_coins"] = len(timing or {})
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    elif eff_test == "S5":
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, None)
        ent = _ent_from_pushes(D, ec, tier, pushes, "push_fill_now", T_end)
        if eff_variant == "reserve_before_pick":
            ent, fmeta = _reserve_before_filter(ent, ec, tier, cost_rt, T_end)
        else:
            fmeta = {"reserve_check_pass": None, "gated_entries": 0,
                     "check_timing": "after pick (contest floor and fee exit)"}
        meta.update(fmeta)
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    elif eff_test == "S6":
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, None)
        ent = _ent_from_pushes(D, ec, tier, pushes, "push_fill_now", T_end)
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
        recs = _entry_records(ent, outs, ec["stop_idx"], cost_rt, T_end)
        ent, outs, cmeta = _cadence_filter(ent, outs, recs, eff_variant, T_end)
        meta.update(cmeta)
        meta["cadence"] = eff_variant
    elif eff_test == "S7":
        sigs, pushes = _base_sigs_pushes(D, ec, tier, T_end, None)
        base_ent = _ent_from_pushes(D, ec, tier, pushes, "push_fill_now", T_end)
        gen = int(sum(1 for c in rg.COINS for (t, _px, _s) in sigs.get(c, [])
                      if int(t) < T_end))
        validated = int(sum(len(e["t"]) for e in base_ent.values()))
        if eff_variant == "current_order":
            ent = base_ent
            outs, ties, reasons = build_exits(
                D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
                ec["hold"], plan, "stop_first", T_end, rg.COINS)
            delivered = validated
            ledger_rows = validated
            console_rows = ledger_rows
            orphan = 0
            gap = 0
        else:
            ent = _signal_time_entries(sigs, T_end, rg.COINS)
            outs, ties, reasons = build_exits(
                D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
                ec["hold"], plan, "stop_first", T_end, rg.COINS)
            delivered = int(sum(len(e["t"]) for e in ent.values()))
            matched = int(sum(min(len(ent[c]["t"]), len(base_ent[c]["t"]))
                              for c in rg.COINS))
            ledger_rows = matched
            console_rows = matched
            orphan = max(0, delivered - matched)
            gap = max(0, delivered - ledger_rows - orphan)
        meta.update({
            "chain_order": eff_variant,
            "generated": gen, "validated": validated, "delivered": delivered,
            "ledger_rows": ledger_rows, "console_rows": console_rows,
            "orphan_pushes": orphan, "ledger_gaps": gap,
        })
    else:
        raise ValueError(f"unknown test: {test}")
    return ent, outs, ties, reasons, ec_eval, meta


def _run_shuffle_check(D, ec, test, variant, tier, T_end, unseen_days,
                       cost_rt, n_shuffles, real_test_pct, s8_choice=None):
    if int(n_shuffles) <= 0:
        return {"runs": 0, "test_nets_pct": [], "max_test_net_pct": None,
                "median_test_net_pct": None, "beats_shuffle": False,
                "real_test_net_pct": real_test_pct}
    test_idx = TESTS.index(test) if test in TESTS else 0
    var_idx = list(VARIANTS_BY_TEST.get(test, (variant,))).index(variant) \
        if variant in VARIANTS_BY_TEST.get(test, (variant,)) else 0
    vals = []
    for rep in range(int(n_shuffles)):
        rng = np.random.default_rng(
            SHUFFLE_BASE_SEED + 100003 * test_idx + 1009 * var_idx + 97 * rep)
        view = _shuffled_view(D, unseen_days, rng)
        ent, outs, _ties, _reasons, ec_eval, _meta = _build_variant(
            view, ec, test, variant, tier, T_end, cost_rt, s8_choice)
        sc = trade_scoring(ent, outs, ec_eval["stop_idx"], unseen_days, cost_rt,
                           rg.COINS, D=None, gate="none", tier=tier,
                           goal=ec_eval["goal"])
        vals.append(float(sc["half2"]["mean_net_pct"]))
    mx = max(vals) if vals else None
    med = float(np.median(vals)) if vals else None
    return {
        "runs": len(vals),
        "test_nets_pct": [round(v, 6) for v in vals],
        "max_test_net_pct": round(mx, 6) if mx is not None else None,
        "median_test_net_pct": round(med, 6) if med is not None else None,
        "real_test_net_pct": round(float(real_test_pct), 6)
        if real_test_pct is not None else None,
        "beats_shuffle": bool(mx is not None and real_test_pct is not None
                              and float(real_test_pct) > float(mx)),
    }


# ── Worker ───────────────────────────────────────────────────────────────
_W = {}


def _init_worker(tape_path, meta_path, setting, cost_rt, stress_rt,
                 unseen_days, min_half, n_shuffles=DEFAULT_SHUFFLES,
                 primary_tier="1k", s8_choice=None):
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    rg.use_tape(tape_path, meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    ec = rl._cfg_for_eval(setting)
    _W.clear()
    _W.update({
        "D": D, "ec": ec, "setting": setting, "cost_rt": cost_rt,
        "stress_rt": stress_rt, "unseen_days": int(unseen_days),
        "min_half": int(min_half), "sigs": None, "pushes": {},
        "n_shuffles": int(n_shuffles),
        "primary_tier": primary_tier,
        "s8_choice": s8_choice,
    })


def _tier_task(task):
    test, variant, tier = task
    ec = _W["ec"]
    D = _W["D"]
    unseen_days = _W["unseen_days"]
    T_end = unseen_days * 1440
    cost_rt = float(_W["cost_rt"])
    stress_rt = float(_W["stress_rt"])
    for c in rg.COINS:
        D.cost[c] = cost_rt
    ent, outs, ties, reasons, ec_eval, meta = _build_variant(
        D, ec, test, variant, tier, T_end, cost_rt, _W.get("s8_choice"))
    gate_used = ec_eval.get("gate", "none")
    sc = trade_scoring(ent, outs, ec_eval["stop_idx"], unseen_days, cost_rt,
                       rg.COINS, D=D, gate=gate_used, tier=tier,
                       goal=ec_eval["goal"])
    sc_stress = trade_scoring(ent, outs, ec_eval["stop_idx"], unseen_days,
                              stress_rt, rg.COINS, D=D, gate=gate_used,
                              tier=tier, goal=ec_eval["goal"])
    contest = run_contest(D, ent, outs, tier, ec_eval, T_end, unseen_days,
                          rg.COINS)
    q_means = [sc["quarters"][f"q{i + 1}"]["mean_net_pct"] for i in range(4)]
    sq_means = [sc_stress["quarters"][f"q{i + 1}"]["mean_net_pct"]
                for i in range(4)]
    shuffle = None
    if tier == _W.get("primary_tier") and _W.get("n_shuffles", 0) > 0:
        shuffle = _run_shuffle_check(
            D, ec, test, variant, tier, T_end, unseen_days, cost_rt,
            _W["n_shuffles"], sc["half2"]["mean_net_pct"],
            _W.get("s8_choice"))
    return (test, variant, tier, {
        "tier": tier,
        "trades": sc["full"]["trades"],
        "win_rate": sc["full"]["win_rate"],
        "mean_net_pct": sc["full"]["mean_net_pct"],
        "mean_net_pct_exact": sc["full"]["mean_net_pct_exact"],
        "net_negative_trades": max(0, sc["full"]["trades"] - sc["full"]["wins"]),
        "gate_pass": tier_gate_pass(sc, _W["min_half"]),
        "gate_detail": {
            "min_trades_per_half": _W["min_half"],
            "half1_trades": sc["half1"]["trades"],
            "half2_trades": sc["half2"]["trades"],
            "half1_mean_net_pct": sc["half1"]["mean_net_pct"],
            "half2_mean_net_pct": sc["half2"]["mean_net_pct"],
            "tune_half": sc["half1"],
            "test_half": sc["half2"],
            "quarter_means_pct": q_means,
            "quarters": sc["quarters"],
        },
        "stress": {
            "cost_rt": stress_rt,
            "trades": sc_stress["full"]["trades"],
            "mean_net_pct": sc_stress["full"]["mean_net_pct"],
            "mean_net_pct_exact": sc_stress["full"]["mean_net_pct_exact"],
            "gate_pass": tier_gate_pass(sc_stress, _W["min_half"]),
            "half1_trades": sc_stress["half1"]["trades"],
            "half2_trades": sc_stress["half2"]["trades"],
            "half1_mean_net_pct": sc_stress["half1"]["mean_net_pct"],
            "half2_mean_net_pct": sc_stress["half2"]["mean_net_pct"],
            "quarter_means_pct": sq_means,
        },
        "contest": contest,
        "same_bar_ties": ties,
        "exit_reasons": reasons,
        "shuffle": shuffle,
        "sequence_metrics": meta,
    })


# ── Summaries and report ─────────────────────────────────────────────────
def _honesty(order, ties, trail):
    if order == "stop_first":
        return {
            "tie_policy": ORDER_NOTE[order],
            "honest_under_1m_bars": True,
            "ties_stop_and_goal": ties["stop_and_goal_same_bar"],
            "ties_stop_and_trail": ties["stop_and_trail_same_bar"],
            "ties_goal_and_trail": ties["goal_and_trail_same_bar"],
        }
    if order == "goal_first":
        return {
            "tie_policy": ORDER_NOTE[order],
            "honest_under_1m_bars": ties["stop_and_goal_same_bar"] == 0,
            "ties_stop_and_goal": ties["stop_and_goal_same_bar"],
        }
    if order == "trail_first":
        if trail is None:
            return {
                "tie_policy": ORDER_NOTE[order],
                "trail_enabled": False,
                "honest_under_1m_bars": True,
                "note": "trail is off in the fixed rule, so trail_first equals stop_first",
            }
        return {
            "tie_policy": ORDER_NOTE[order],
            "trail_enabled": True,
            "honest_under_1m_bars": (ties["stop_and_trail_same_bar"] == 0
                                     and ties["goal_and_trail_same_bar"] == 0),
            "ties_stop_and_trail": ties["stop_and_trail_same_bar"],
            "ties_goal_and_trail": ties["goal_and_trail_same_bar"],
        }
    # time_first
    t = (ties["stop_on_hold_end_bar"] + ties["goal_on_hold_end_bar"]
         + ties["trail_on_hold_end_bar"])
    return {
        "tie_policy": ORDER_NOTE[order],
        "honest_under_1m_bars": t == 0,
        "ties_at_hold_end_bar": t,
        "ties_stop_at_hold_end": ties["stop_on_hold_end_bar"],
        "ties_goal_at_hold_end": ties["goal_on_hold_end_bar"],
        "ties_trail_at_hold_end": ties["trail_on_hold_end_bar"],
    }


def _variant_summary(tier_results, test, variant, ec, min_half, cost_rt,
                     tiers_expected):
    assessment = assess_fee_first(tier_results, min_half, cost_rt,
                                  tiers_expected)
    tr = sum(int(t["trades"]) for t in tier_results.values())
    tot = sum(float(t["trades"]) * float(t.get("mean_net_pct_exact",
                                                 t["mean_net_pct"]))
              for t in tier_results.values())
    weighted = round(tot / tr, 6) if tr else 0.0
    primary = "1k" if "1k" in tier_results else None
    summary = {
        "primary_tier": primary,
        "primary_trades": tier_results[primary]["trades"] if primary else 0,
        "primary_mean_net_pct": (tier_results[primary]["mean_net_pct"]
                                 if primary else None),
        "primary_mean_net_pct_exact": (
            tier_results[primary].get("mean_net_pct_exact",
                                      tier_results[primary]["mean_net_pct"])
            if primary else None),
        "primary_gate_pass": (tier_results[primary]["gate_pass"]
                              if primary else False),
        "all_tiers_trades": tr,
        "weighted_mean_net_pct": weighted,
        "all_tiers_gate_pass": bool(tier_results)
        and all(t["gate_pass"] for t in tier_results.values()),
        "fee_first_bar": assessment,
    }
    primary_rd = (tier_results.get(primary) if primary
                  else (next(iter(tier_results.values()))
                        if tier_results else None))
    if primary_rd:
        gd = primary_rd["gate_detail"]
        summary["primary_tune_half"] = {
            "trades": gd["half1_trades"],
            "mean_net_pct": gd["half1_mean_net_pct"],
        }
        summary["primary_test_half"] = {
            "trades": gd["half2_trades"],
            "mean_net_pct": gd["half2_mean_net_pct"],
        }
        summary["primary_tune_half_trades"] = gd["half1_trades"]
        summary["primary_test_half_trades"] = gd["half2_trades"]
        summary["primary_tune_half_mean_net_pct"] = gd["half1_mean_net_pct"]
        summary["primary_test_half_mean_net_pct"] = gd["half2_mean_net_pct"]
        summary["shuffle"] = primary_rd.get("shuffle")
        summary["beats_shuffle"] = bool(
            (primary_rd.get("shuffle") or {}).get("beats_shuffle"))
        summary["sequence_metrics"] = primary_rd.get("sequence_metrics")
        summary["contest_floor_hits"] = (primary_rd.get("contest") or {}).get(
            "floor_hits")
        summary["net_negative_trades"] = primary_rd.get(
            "net_negative_trades")
    if test == "S3":
        ties = (tier_results[primary]["same_bar_ties"] if primary
                else next(iter(tier_results.values()))["same_bar_ties"])
        summary["honesty"] = _honesty(variant, ties, ec.get("trail"))
        summary["same_bar_ties_primary"] = ties
    return summary


def build_report(doc):
    lines = []
    t = doc["tape"]
    fr = doc["fixed_rule"]
    lines.append("# Phase 1 sequence tests S3 and S4 (back tape)\n")
    lines.append(f"- Created: {doc['created_at']}")
    lines.append(f"- Tape: `{t['file']}` strict unseen window "
                 f"{t['start']}..{t['end']} ({t['unseen_days']} days). "
                 "Exits are clipped at the unseen end; holdout front days "
                 "92-122 are never read.")
    lines.append(f"- Fixed rule: `racer_config.json` active_setting (rule 71, "
                 f"locked={fr['rule_71_locked']}), raw entry timing.")
    lines.append(f"- Cost: flat {fr['cost_rt'] * 100:.2f}% round trip on the "
                 f"Scout Funded path, charged once on exit "
                 f"(stress {fr['stress_rt'] * 100:.2f}%).")
    lines.append("- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of "
                 "4 quarters positive on tier 1k; all four tiers checked; tier "
                 "100k must trade and be positive. S8 shuffled control and live "
                 "forward proof are still required. No promotion.\n")
    for test in ("S3", "S4"):
        if test not in doc["tests"]:
            continue
        td = doc["tests"][test]
        lines.append(f"## {test} — {td['question']}\n")
        lines.append("| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | "
                     "Half 2 % (n) | Q positive | Gate | Contest wins/paths | "
                     "Contest worst $ | Stop+goal ties |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for variant, vd in td["variants"].items():
            for tier, rd in vd["tiers"].items():
                gd = rd["gate_detail"]
                qs = gd["quarter_means_pct"]
                qpos = sum(1 for q in qs if q > 0)
                c = rd["contest"]
                ties = rd["same_bar_ties"]["stop_and_goal_same_bar"]
                lines.append(
                    f"| {variant} | {tier} | {rd['trades']} | {rd['win_rate']} | "
                    f"{rd['mean_net_pct']} | {gd['half1_mean_net_pct']} "
                    f"({gd['half1_trades']}) | {gd['half2_mean_net_pct']} "
                    f"({gd['half2_trades']}) | {qpos}/4 | {rd['gate_pass']} | "
                    f"{c['wins']}/{c['paths']} | {c['worst_bal']} | {ties} |")
        lines.append("")
        lines.append("| Variant | Fee-first bar | Failing cells | Stress mean % "
                     "(1k) |")
        lines.append("|---|---|---|---|")
        for variant, vd in td["variants"].items():
            fb = vd["summary"]["fee_first_bar"]
            p = "1k" if "1k" in vd["tiers"] else None
            sm = vd["tiers"][p]["stress"]["mean_net_pct"] if p else None
            lines.append(
                f"| {variant} | {fb['fee_first_bar_pass']} | "
                f"{', '.join(fb['failing_cells']) or 'none'} | {sm} |")
        lines.append("")
        if test == "S3":
            lines.append("Honesty and ranking:")
            for variant, vd in td["variants"].items():
                s = vd["summary"]
                h = s["honesty"]
                extra = ""
                if variant == "goal_first":
                    extra = (f" stop+goal same-bar ties="
                             f"{h.get('ties_stop_and_goal', 0)}.")
                elif variant == "trail_first":
                    if h.get("note"):
                        extra = f" {h['note']}."
                    else:
                        extra = (f" stop+trail ties="
                                 f"{h.get('ties_stop_and_trail', 0)}, "
                                 f"goal+trail ties="
                                 f"{h.get('ties_goal_and_trail', 0)}.")
                elif variant == "time_first":
                    extra = (f" ties at hold-end bar="
                             f"{h.get('ties_at_hold_end_bar', 0)}"
                             f" (stop={h.get('ties_stop_at_hold_end', 0)}, "
                             f"goal={h.get('ties_goal_at_hold_end', 0)}).")
                lines.append(
                    f"- {variant}: honest_under_1m_bars="
                    f"{h['honest_under_1m_bars']}; {h['tie_policy']}."
                    + extra)
            best = td["comparison"].get("best_primary_tier")
            if best:
                diff = td["comparison"]["between_variant_differences_pct"]
                lines.append(
                    f"- Best by tier-1k mean net: {best} "
                    f"({td['variants'][best]['summary']['primary_mean_net_pct']}%, "
                    f"exact {td['variants'][best]['summary']['primary_mean_net_pct_exact']}%).")
                lines.append("- Difference vs stop_first at tier 1k (percentage points, "
                             "6 dp): " + ", ".join(
                                 f"{v}={diff[v]}" for v in diff) + ".")
            lines.append("")
        else:
            d = td["comparison"].get("delta_vs_baseline", {})
            lines.append("Delta in mean net % vs current push fill (tier 1k):")
            for variant, dv in d.items():
                if "1k" in dv:
                    lines.append(f"- {variant}: {dv['1k']['mean_net_pct_delta']} "
                                 f"(trades delta {dv['1k']['trades_delta']}).")
            lines.append("")
    lines.append("## Limits\n")
    lines.append("- This is simulation only. No live rule, book, bot, console or "
                 "`active_setting` changes.")
    lines.append("- Rule 71 stays locked. A sequence change is promoted only "
                 "after S8 shuffled control and live forward proof.")
    lines.append("- 1-minute OHLC bars cannot show the order inside a bar. "
                 "stop_first is the conservative tie fill; goal_first and "
                 "trail_first assume a favorable tie when a tie exists.")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=None)
    ap.add_argument("--result", default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    t0 = time.time()
    spec = {}
    if args.spec:
        sp = Path(args.spec)
        if not sp.is_absolute():
            sp = ROOT / sp
        spec = json.loads(sp.read_text(encoding="utf-8"))
        if spec.get("format") != "scout_sequence_spec_v1":
            raise SystemExit(f"unsupported spec format: {spec.get('format')}")
    tests = list(spec.get("tests") or ["S3", "S4"])
    for test in tests:
        if test not in TESTS:
            raise SystemExit(f"unknown test: {test}")
    tiers_expected = list(spec.get("tiers") or ALL_TIERS)
    for tier in tiers_expected:
        if tier not in rg.TIERS:
            raise SystemExit(f"unknown tier: {tier}")
    meta_path = ROOT / spec.get("tape_meta", "race_tape_back.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    tape_path = ROOT / spec.get("tape", meta.get("file", "race_bars_back.npz"))
    if not tape_path.exists():
        raise SystemExit(f"back tape missing: {tape_path}")
    unseen_days = int(spec.get("days") or meta.get("unseen_days") or 224)
    cost_rt = float(spec.get("cost_rt", FEE_FIRST_COST_RT))
    stress_rt = float(spec.get("stress_rt", FEE_FIRST_STRESS_RT))
    min_half = int(spec.get("min_trades_per_half", MIN_HALF_TRADES))

    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = copy.deepcopy(spec.get("setting") or cfg["active_setting"])
    cfg_before = _setting_sha(cfg["active_setting"])
    lock = cfg.get("live_rule_lock") or {}
    if setting.get("gate", "none") not in SUPPORTED_GATES:
        raise SystemExit(f"gate not supported by this runner: {setting.get('gate')}")
    if setting.get("risk_mode", "percent") not in ("dollar", "percent", "last_shot"):
        raise SystemExit("risk_mode must use one fixed stop (dollar/percent/last_shot)")

    tasks = []
    for test in tests:
        variants = S3_ORDERS if test == "S3" else S4_TIMINGS
        for variant in variants:
            for tier in tiers_expected:
                tasks.append((test, variant, tier))

    raw = {}
    workers = max(1, int(args.workers))
    if workers == 1:
        _init_worker(str(tape_path), str(meta_path), setting, cost_rt,
                     stress_rt, unseen_days, min_half)
        for task in tasks:
            test, variant, tier, rec = _tier_task(task)
            raw[(test, variant, tier)] = rec
            print(f"{test} {variant} {tier} trades={rec['trades']} "
                  f"mean={rec['mean_net_pct']}% gate={rec['gate_pass']}",
                  flush=True)
    else:
        with ProcessPoolExecutor(
                max_workers=workers, initializer=_init_worker,
                initargs=(str(tape_path), str(meta_path), setting, cost_rt,
                          stress_rt, unseen_days, min_half)) as ex:
            futs = {ex.submit(_tier_task, task): task for task in tasks}
            for fut in as_completed(futs):
                test, variant, tier, rec = fut.result()
                raw[(test, variant, tier)] = rec
                print(f"{test} {variant} {tier} trades={rec['trades']} "
                      f"mean={rec['mean_net_pct']}% gate={rec['gate_pass']}",
                      flush=True)

    ec = rl._cfg_for_eval(setting)
    tests_doc = {}
    for test in tests:
        variants = S3_ORDERS if test == "S3" else S4_TIMINGS
        vdoc = {}
        for variant in variants:
            tiers_doc = {}
            for tier in tiers_expected:
                if (test, variant, tier) in raw:
                    tiers_doc[tier] = raw[(test, variant, tier)]
            summary = _variant_summary(tiers_doc, test, variant, ec, min_half,
                                       cost_rt, tiers_expected)
            vdoc[variant] = {"tiers": tiers_doc, "summary": summary}
        comparison = {}
        if test == "S3":
            def _pex(v):
                s = vdoc[v]["summary"]
                x = s.get("primary_mean_net_pct_exact")
                return x if x is not None else -1e9
            ranked = sorted(vdoc, key=_pex, reverse=True)
            base_exact = _pex("stop_first") if "stop_first" in vdoc else 0.0
            comparison = {
                "ranking_by_primary_tier_mean_net_pct": ranked,
                "best_primary_tier": ranked[0] if ranked else None,
                "baseline": "stop_first",
                "between_variant_differences_pct": {
                    v: round(_pex(v) - base_exact, 6) for v in vdoc
                },
            }
        else:
            base = vdoc.get("push_fill_now", {}).get("tiers", {})
            deltas = {}
            for v in vdoc:
                if v == "push_fill_now":
                    continue
                deltas[v] = {}
                for tier, tr in vdoc[v]["tiers"].items():
                    b = base.get(tier)
                    if not b:
                        continue
                    deltas[v][tier] = {
                        "mean_net_pct_delta": round(
                            float(tr.get("mean_net_pct_exact",
                                         tr["mean_net_pct"]))
                            - float(b.get("mean_net_pct_exact",
                                         b["mean_net_pct"])), 6),
                        "trades_delta": tr["trades"] - b["trades"],
                    }
            comparison = {"baseline": "push_fill_now",
                          "delta_vs_baseline": deltas}
        tests_doc[test] = {
            "question": S3_QUESTIONS[test],
            "variants": vdoc,
            "comparison": comparison,
        }

    cfg_after = _setting_sha(json.loads(
        (ROOT / "racer_config.json").read_text(encoding="utf-8"))["active_setting"])
    doc = {
        "format": "scout_sequence_result_v1",
        "created_at": _now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "label": spec.get("label") or "sequence_s3_s4_back",
        "phase": "Phase 1 — Scout finds its own mind",
        "tape": {
            "file": tape_path.name,
            "source": meta.get("source", "prints_back.db"),
            "start": "2026-01-01",
            "end": "2026-08-12",
            "unseen_days": unseen_days,
            "loaded_days": int(meta.get("days") or unseen_days),
            "clipped_at_unseen_end": True,
            "read_days_92_122": False,
        },
        "fixed_rule": {
            "source": ("spec setting" if spec.get("setting")
                       else "racer_config.json active_setting"),
            "setting": setting,
            "setting_sha256": _setting_sha(setting),
            "active_setting_sha256": cfg_before,
            "active_setting_changed": cfg_before != cfg_after,
            "rule_71_locked": bool(lock.get("locked")),
            "timing": "raw entry timing (no per-coin timing memory)",
            "cost_rt": cost_rt,
            "stress_rt": stress_rt,
            "cost_path": "Kraken Funded (Scout) 0.08% round trip",
            "charged": "once on exit",
            "min_trades_per_half": min_half,
        },
        "fee_first_bar": {
            "tiers_checked": tiers_expected,
            "bar": ("halves mean net > 0 with >= 10 trades each and >= 3 of 4 "
                    "quarters positive on tier 1k; all four tiers checked; "
                    "tier 100k must trade and be positive; S8 shuffled control "
                    "and live forward proof still required"),
            "promotion_in_this_run": False,
            "rule_71_stays_locked": True,
        },
        "tests": tests_doc,
        "live_files_touched": [],
        "date": str(spec.get("date") or "2026-12-18"),
        "elapsed_s": round(time.time() - t0, 2),
    }
    result_path = args.result or spec.get("result") or (
        "sweep_out/sequence_s3_s4_back_result.json")
    out_path = Path(result_path)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    print(f"wrote {out_path} elapsed={doc['elapsed_s']}s")
    if args.report:
        report_path = Path(args.report)
        if not report_path.is_absolute():
            report_path = ROOT / report_path
        report_path.write_text(build_report(doc), encoding="utf-8")
        print(f"wrote {report_path}")
    return 0


def build_report(doc):
    lines = []
    t = doc["tape"]
    fr = doc["fixed_rule"]
    tests_present = list(doc["tests"].keys())
    lines.append(f"# Phase 1 sequence tests {', '.join(tests_present)} (back tape)\n")
    if doc.get("short_slice_proof_only"):
        lines.append("> SHORT SLICE PROOF ONLY — NOT A RESULT.\n")
    lines.append(f"- Created: {doc['created_at']}")
    lines.append(f"- Spec: `{doc.get('spec_file') or 'inline'}`")
    lines.append(f"- Tape: `{t['file']}` strict unseen window "
                 f"{t['start']}..{t['end']} ({t['unseen_days']} days). "
                 "Exits are clipped at the unseen end; holdout front days "
                 "92-122 are never read.")
    lines.append(f"- Fixed rule: `racer_config.json` active_setting "
                 f"(rule 71 locked={fr['rule_71_locked']}).")
    lines.append(f"- Cost: flat {fr['cost_rt'] * 100:.2f}% round trip on the "
                 f"Scout Funded path, charged once on exit "
                 f"(stress {fr['stress_rt'] * 100:.2f}%).")
    sh = doc.get("shuffle_check") or {}
    lines.append(f"- Shuffle control: {sh.get('runs', 0)} runs; "
                 "permute whole UTC day blocks inside tune half and test "
                 "half, stitch at previous close, compare test-half mean "
                 "net % to the shuffle max.")
    lines.append("- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of "
                 "4 quarters positive on tier 1k; all four tiers checked; tier "
                 "100k must trade and be positive. No promotion.\n")
    for test in tests_present:
        td = doc["tests"][test]
        lines.append(f"## {test} — {td['question']}\n")
        lines.append("| Variant | Tier | Trades | Win % | Mean net % | Tune half % (n) | "
                     "Test half % (n) | Q positive | Gate | Contest wins/paths | "
                     "Contest worst $ | Shuffle max test % | Beats shuffle |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for variant, vd in td["variants"].items():
            for tier, rd in vd["tiers"].items():
                gd = rd["gate_detail"]
                qpos = sum(1 for q in gd["quarter_means_pct"] if q > 0)
                c = rd["contest"]
                sv = rd.get("shuffle") or {}
                lines.append(
                    f"| {variant} | {tier} | {rd['trades']} | {rd['win_rate']} | "
                    f"{rd['mean_net_pct']} | {gd['half1_mean_net_pct']} "
                    f"({gd['half1_trades']}) | {gd['half2_mean_net_pct']} "
                    f"({gd['half2_trades']}) | {qpos}/4 | {rd['gate_pass']} | "
                    f"{c['wins']}/{c['paths']} | {c['worst_bal']} | "
                    f"{sv.get('max_test_net_pct')} | {sv.get('beats_shuffle')} |")
        lines.append("")
        lines.append("| Variant | Fee-first bar | Failing cells | Stress mean % "
                     "(1k) | Shuffle runs | Real test half % | Shuffle max % | "
                     "Beats shuffle |")
        lines.append("|---|---|---|---|---:|---|---|---|")
        for variant, vd in td["variants"].items():
            fb = vd["summary"]["fee_first_bar"]
            p = "1k" if "1k" in vd["tiers"] else None
            sm = vd["tiers"][p]["stress"]["mean_net_pct"] if p else None
            sv = vd["summary"].get("shuffle") or {}
            lines.append(
                f"| {variant} | {fb['fee_first_bar_pass']} | "
                f"{', '.join(fb['failing_cells']) or 'none'} | {sm} | "
                f"{sv.get('runs')} | {sv.get('real_test_net_pct')} | "
                f"{sv.get('max_test_net_pct')} | {sv.get('beats_shuffle')} |")
        lines.append("")
        if test == "S3":
            lines.append("Honesty and ranking:")
            for variant, vd in td["variants"].items():
                s = vd["summary"]
                h = s["honesty"]
                extra = ""
                if variant == "goal_first":
                    extra = (f" stop+goal same-bar ties="
                             f"{h.get('ties_stop_and_goal', 0)}.")
                elif variant == "trail_first":
                    if h.get("note"):
                        extra = f" {h['note']}."
                    else:
                        extra = (f" stop+trail ties="
                                 f"{h.get('ties_stop_and_trail', 0)}, "
                                 f"goal+trail ties="
                                 f"{h.get('ties_goal_and_trail', 0)}.")
                elif variant == "time_first":
                    extra = (f" ties at hold-end bar="
                             f"{h.get('ties_at_hold_end_bar', 0)}"
                             f" (stop={h.get('ties_stop_at_hold_end', 0)}, "
                             f"goal={h.get('ties_goal_at_hold_end', 0)}).")
                lines.append(
                    f"- {variant}: honest_under_1m_bars="
                    f"{h['honest_under_1m_bars']}; {h['tie_policy']}."
                    + extra)
            best = td["comparison"].get("best_primary_tier")
            if best:
                lines.append(
                    f"- Best by tier-1k mean net: {best} "
                    f"({td['variants'][best]['summary']['primary_mean_net_pct']}%).")
            lines.append("")
        elif test == "S4":
            d = td["comparison"].get("delta_vs_baseline", {})
            lines.append("Delta in mean net % vs current push fill (tier 1k):")
            for variant, dv in d.items():
                if "1k" in dv:
                    lines.append(f"- {variant}: {dv['1k']['mean_net_pct_delta']} "
                                 f"(trades delta {dv['1k']['trades_delta']}).")
            lines.append("")
        else:
            for variant, vd in td["variants"].items():
                s = vd["summary"]
                sm = s.get("sequence_metrics") or {}
                sv = s.get("shuffle") or {}
                keep = {k: v for k, v in sm.items()
                        if k not in ("sequence_test", "variant")}
                lines.append(
                    f"- {variant}: tune half {s.get('primary_tune_half_trades')} "
                    f"trades {s.get('primary_tune_half_mean_net_pct')}%, "
                    f"test half {s.get('primary_test_half_trades')} trades "
                    f"{s.get('primary_test_half_mean_net_pct')}%, "
                    f"beats shuffle={sv.get('beats_shuffle')}; "
                    f"metrics={json.dumps(keep, sort_keys=True)}.")
            best = td["comparison"].get("best")
            if best:
                lines.append(f"- Best by test-half mean net: {best}.")
            if test == "S8":
                lines.append("- Chosen sequence: " + json.dumps(
                    td.get("s8_choice"), sort_keys=True) + ".")
            lines.append("")
    lines.append("## Limits\n")
    lines.append("- This is simulation only. No live rule, book, bot, console or "
                 "`active_setting` changes.")
    lines.append("- Rule 71 stays locked. A sequence change is promoted only "
                 "after S8 shuffled control and live forward proof.")
    lines.append("- 1-minute OHLC bars cannot show the order inside a bar. "
                 "stop_first is the conservative tie fill.")
    if doc.get("short_slice_proof_only"):
        lines.append("- This run is a SHORT SLICE PROOF ONLY. It is not a result.")
    return "\n".join(lines) + "\n"


def run_spec(spec_path, result_path=None, report_path=None, slice_days=None,
             tiers=None, shuffles=None, workers=1, quiet=False):
    t0 = time.time()
    sp = Path(spec_path)
    if not sp.is_absolute():
        sp = ROOT / sp
    spec = json.loads(sp.read_text(encoding="utf-8"))
    if spec.get("format") != "scout_sequence_spec_v1":
        raise SystemExit(f"unsupported spec format: {spec.get('format')}")
    tests = list(spec.get("tests") or ["S3", "S4"])
    for test in tests:
        if test not in TESTS:
            raise SystemExit(f"unknown test: {test}")
    tiers_expected = list(tiers if tiers is not None
                          else spec.get("tiers") or ALL_TIERS)
    for tier in tiers_expected:
        if tier not in rg.TIERS:
            raise SystemExit(f"unknown tier: {tier}")
    meta_path = ROOT / spec.get("tape_meta", "race_tape_back.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    tape_path = ROOT / spec.get("tape", meta.get("file", "race_bars_back.npz"))
    if not tape_path.exists():
        raise SystemExit(f"back tape missing: {tape_path}")
    unseen_days = int(spec.get("days") or meta.get("unseen_days") or 224)
    short_slice = False
    if slice_days is not None:
        unseen_days = max(2, min(unseen_days, int(slice_days)))
        short_slice = True
    n_shuffles = int(shuffles if shuffles is not None
                     else spec.get("shuffles", DEFAULT_SHUFFLES))
    cost_rt = float(spec.get("cost_rt", FEE_FIRST_COST_RT))
    stress_rt = float(spec.get("stress_rt", FEE_FIRST_STRESS_RT))
    min_half = int(spec.get("min_trades_per_half", MIN_HALF_TRADES))
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = copy.deepcopy(spec.get("setting") or cfg["active_setting"])
    cfg_before = _setting_sha(cfg["active_setting"])
    lock = cfg.get("live_rule_lock") or {}
    if setting.get("gate", "none") not in SUPPORTED_GATES:
        raise SystemExit(f"gate not supported by this runner: {setting.get('gate')}")
    if setting.get("risk_mode", "percent") not in ("dollar", "percent", "last_shot"):
        raise SystemExit("risk_mode must use one fixed stop (dollar/percent/last_shot)")
    s8_choice = _choose_s8_sequence() if "S8" in tests else None
    primary_tier = tiers_expected[0] if tiers_expected else "1k"
    tasks = []
    for test in tests:
        for variant in VARIANTS_BY_TEST[test]:
            for tier in tiers_expected:
                tasks.append((test, variant, tier))
    raw = {}
    workers = max(1, int(workers))
    initargs = (str(tape_path), str(meta_path), setting, cost_rt, stress_rt,
                unseen_days, min_half, n_shuffles, primary_tier, s8_choice)
    if workers == 1:
        _init_worker(*initargs)
        for task in tasks:
            test, variant, tier, rec = _tier_task(task)
            raw[(test, variant, tier)] = rec
            if not quiet:
                print(f"{test} {variant} {tier} trades={rec['trades']} "
                      f"mean={rec['mean_net_pct']}% gate={rec['gate_pass']}",
                      flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers,
                                 initializer=_init_worker,
                                 initargs=initargs) as ex:
            futs = {ex.submit(_tier_task, task): task for task in tasks}
            for fut in as_completed(futs):
                test, variant, tier, rec = fut.result()
                raw[(test, variant, tier)] = rec
                if not quiet:
                    print(f"{test} {variant} {tier} trades={rec['trades']} "
                          f"mean={rec['mean_net_pct']}% gate={rec['gate_pass']}",
                          flush=True)
    ec = rl._cfg_for_eval(setting)
    tests_doc = {}
    for test in tests:
        variants_list = VARIANTS_BY_TEST[test]
        vdoc = {}
        for variant in variants_list:
            tiers_doc = {}
            for tier in tiers_expected:
                if (test, variant, tier) in raw:
                    tiers_doc[tier] = raw[(test, variant, tier)]
            summary = _variant_summary(tiers_doc, test, variant, ec,
                                       min_half, cost_rt, tiers_expected)
            vdoc[variant] = {"tiers": tiers_doc, "summary": summary}
        comparison = {}

        def _test_metric(v):
            s = vdoc[v]["summary"]
            x = s.get("primary_test_half_mean_net_pct")
            if x is None:
                x = s.get("primary_mean_net_pct")
            return x if x is not None else -1e9

        ranked = sorted(vdoc, key=_test_metric, reverse=True)
        if test == "S3":
            def _pex(v):
                s = vdoc[v]["summary"]
                x = s.get("primary_mean_net_pct_exact")
                return x if x is not None else -1e9
            ranked3 = sorted(vdoc, key=_pex, reverse=True)
            base_exact = _pex("stop_first") if "stop_first" in vdoc else 0.0
            comparison = {
                "ranking_by_primary_tier_mean_net_pct": ranked3,
                "best_primary_tier": ranked3[0] if ranked3 else None,
                "baseline": "stop_first",
                "between_variant_differences_pct": {
                    v: round(_pex(v) - base_exact, 6) for v in vdoc
                },
            }
        elif test == "S4":
            base = vdoc.get("push_fill_now", {}).get("tiers", {})
            deltas = {}
            for v in vdoc:
                if v == "push_fill_now":
                    continue
                deltas[v] = {}
                for tier, tr in vdoc[v]["tiers"].items():
                    b = base.get(tier)
                    if not b:
                        continue
                    deltas[v][tier] = {
                        "mean_net_pct_delta": round(
                            float(tr.get("mean_net_pct_exact",
                                         tr["mean_net_pct"]))
                            - float(b.get("mean_net_pct_exact",
                                         b["mean_net_pct"])), 6),
                        "trades_delta": tr["trades"] - b["trades"],
                    }
            comparison = {"baseline": "push_fill_now",
                          "delta_vs_baseline": deltas}
        else:
            comparison = {
                "ranking_by_test_half_mean_net_pct": ranked,
                "best": ranked[0] if ranked else None,
            }
            if test == "S8":
                comparison["chosen_from"] = s8_choice
        tests_doc[test] = {
            "question": S3_QUESTIONS[test],
            "variants": vdoc,
            "comparison": comparison,
        }
        if test == "S8":
            tests_doc[test]["s8_choice"] = s8_choice
    cfg_after = _setting_sha(json.loads(
        (ROOT / "racer_config.json").read_text(encoding="utf-8"))["active_setting"])
    doc = {
        "format": "scout_sequence_result_v1",
        "created_at": _now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "label": spec.get("label") or "sequence_s3_s4_back",
        "spec_file": sp.name,
        "short_slice_proof_only": bool(short_slice),
        "phase": "Phase 1 — Scout finds its own mind",
        "tape": {
            "file": tape_path.name,
            "source": meta.get("source", "prints_back.db"),
            "start": "2026-01-01",
            "end": "2026-08-12",
            "unseen_days": unseen_days,
            "loaded_days": int(meta.get("days") or unseen_days),
            "clipped_at_unseen_end": True,
            "read_days_92_122": False,
        },
        "fixed_rule": {
            "source": ("spec setting" if spec.get("setting")
                       else "racer_config.json active_setting"),
            "setting": setting,
            "setting_sha256": _setting_sha(setting),
            "active_setting_sha256": cfg_before,
            "active_setting_changed": cfg_before != cfg_after,
            "rule_71_locked": bool(lock.get("locked")),
            "timing": "raw entry timing (no per-coin timing memory)",
            "cost_rt": cost_rt,
            "stress_rt": stress_rt,
            "cost_path": "Kraken Funded (Scout) 0.08% round trip",
            "charged": "once on exit",
            "min_trades_per_half": min_half,
        },
        "shuffle_check": {
            "runs": n_shuffles,
            "rule": ("permute whole UTC day blocks inside tune half and "
                     "inside test half, stitch each day at previous close, "
                     "compare real test-half mean net % to max shuffle "
                     "test-half mean net %"),
        },
        "fee_first_bar": {
            "tiers_checked": tiers_expected,
            "bar": ("halves mean net > 0 with >= 10 trades each and >= 3 of 4 "
                    "quarters positive on tier 1k; all four tiers checked; "
                    "tier 100k must trade and be positive; S8 shuffled control "
                    "and live forward proof still required"),
            "promotion_in_this_run": False,
            "rule_71_stays_locked": True,
        },
        "tests": tests_doc,
        "live_files_touched": [],
        "date": str(spec.get("date") or "2026-12-18"),
        "elapsed_s": round(time.time() - t0, 2),
    }
    if result_path is not None:
        out_path = Path(result_path)
        if not out_path.is_absolute():
            out_path = ROOT / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_suffix(out_path.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        tmp.replace(out_path)
        if not quiet:
            print(f"wrote {out_path} elapsed={doc['elapsed_s']}s")
    if report_path is not None:
        report_path_obj = Path(report_path)
        if not report_path_obj.is_absolute():
            report_path_obj = ROOT / report_path_obj
        report_path_obj.write_text(build_report(doc), encoding="utf-8")
        if not quiet:
            print(f"wrote {report_path_obj}")
    if not quiet:
        for test in tests:
            for variant, vd in tests_doc[test]["variants"].items():
                s = vd["summary"]
                sv = s.get("shuffle") or {}
                print(
                    f"SUMM {test} {variant} "
                    f"tune_trades={s.get('primary_tune_half_trades')} "
                    f"test_trades={s.get('primary_test_half_trades')} "
                    f"tune_net={s.get('primary_tune_half_mean_net_pct')} "
                    f"test_net={s.get('primary_test_half_mean_net_pct')} "
                    f"beats_shuffle={sv.get('beats_shuffle')}",
                    flush=True)
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=None)
    ap.add_argument("--result", default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--slice-days", type=int, default=None,
                    help="short tape slice for a runner proof only")
    ap.add_argument("--tiers", default=None,
                    help="comma list of tiers, e.g. 1k")
    ap.add_argument("--shuffles", type=int, default=None,
                    help="number of shuffle control runs")
    args = ap.parse_args()
    spec = {}
    spec_path = None
    if args.spec:
        spec_path = Path(args.spec)
        if not spec_path.is_absolute():
            spec_path = ROOT / spec_path
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    tiers = ([x.strip() for x in args.tiers.split(",") if x.strip()]
             if args.tiers else None)
    result_path = args.result
    if result_path is None and args.spec:
        label = spec.get("label") or "sequence_s3_s4_back"
        result_path = spec.get("result") or f"sweep_out/{label}_result.json"
    run_spec(spec_path, result_path=result_path, report_path=args.report,
             slice_days=args.slice_days, tiers=tiers, shuffles=args.shuffles,
             workers=args.workers, quiet=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
