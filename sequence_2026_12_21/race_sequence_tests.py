"""Phase 1 sequence test runner: S1 gate order, S2 coin memory order,
S8 shuffled control, S3 same-bar exit order and S4 push-to-buy timing.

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
S1_VARIANTS = ("pick_before_gate", "gate_before_pick")
S2_VARIANTS = ("memory_after_pick", "memory_before_pick")
S8_SEEDS = (20261221, 20261222, 20261223)
S8_VARIANTS = ("real",) + tuple(f"shuffle_{s}" for s in S8_SEEDS)
TESTS = ("S1", "S2", "S3", "S4", "S8")
TEST_QUESTIONS = {
    "S1": "Does a gate before the pick give the same entries with less work?",
    "S2": "Does coin memory before the pick avoid bad coins or cut winners?",
    "S3": "Which same-bar exit order is honest and best after fees?",
    "S4": "Does delay from push to paper buy lose the edge?",
    "S8": "Is the gain of the best sequence real or luck?",
}
S3_QUESTIONS = {
    "S3": TEST_QUESTIONS["S3"],
    "S4": TEST_QUESTIONS["S4"],
}
S1_ORDER_NOTE = {
    "pick_before_gate": "current: pick the next entry, then check the entry gate",
    "gate_before_pick": "gate the entry stream first, then pick only gated entries",
}
S2_ORDER_NOTE = {
    "memory_after_pick": "raw pick first, coin memory entry hours veto it after the pick",
    "memory_before_pick": "coin memory shapes signals, wait and entry hours before the pick",
}
S8_SHUFFLE_MODE = ("same entry count per coin per UTC day, random minute inside "
                   "that day, same exits, risk, gate and cost")
ALL_TIERS = ("1k", "10k", "25k", "100k")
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


def variants_for(test):
    if test == "S1":
        return S1_VARIANTS
    if test == "S2":
        return S2_VARIANTS
    if test == "S3":
        return S3_ORDERS
    if test == "S4":
        return S4_TIMINGS
    if test == "S8":
        return S8_VARIANTS
    raise ValueError(f"unknown test: {test}")


def load_coin_memory():
    """Read per-coin timing memory (read-only input for S2 and S8)."""
    try:
        doc = json.loads((ROOT / "racer_coin_timing.json").read_text(
            encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _entry_flags(D, bars, c, t_arr, tier):
    b = bars[c]
    prev = np.where(t_arr >= 60, b["C"][np.maximum(t_arr - 60, 0)],
                    b["O"][0])
    return {
        "depth": D.avg15[c][t_arr] >= tier["depth"],
        "vol": b["V"][t_arr] > D.volmed20[c][t_arr],
        "loud": np.asarray([((int(k) % 1440) // 60) in D.loud_hours
                            for k in t_arr], dtype=bool),
        "spread": np.full(len(t_arr), bool(D.spread_ok[c]), dtype=bool),
        "chase": (b["C"][t_arr] / prev - 1.0) <= 0.02,
        "session": np.asarray([12 <= ((int(k) % 1440) // 60) < 16
                               for k in t_arr], dtype=bool),
    }


def push_candidates_memory(bars, sigs, tier, push_usd, T_end, memory,
                           coins=None):
    """Push validity with coin memory before the pick.

    Signals come from signals_for(..., timing=memory): each coin uses its
    thrust_mins / thrust_move.  The push window starts after the coin's
    wait_before_entry_min and the entry hour must be in its entry_hours.
    """
    frac = float(push_usd) / float(tier["slot"]) + rg.PUSH_BUFFER
    coin_list = list(sigs.keys() if coins is None else coins)
    out = {}
    for c in coin_list:
        b = bars[c]
        tk = (memory or {}).get(c) or {}
        wait = max(0, int(tk.get("wait_before_entry_min", 0)))
        hours = tk.get("entry_hours")
        allowed = set(int(h) for h in hours) if hours is not None else None
        ks = []
        lvls = []
        for (ts, spx, _strength) in sigs.get(c, []):
            ts = int(ts)
            start = ts + wait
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
            ks.append(k)
            lvls.append(lvl)
        out[c] = (np.asarray(ks, dtype=np.int64),
                  np.asarray(lvls, dtype=np.float64))
    return out


def _subset_entries(ent, keep_by_coin):
    out = {}
    for c, e in ent.items():
        n = len(e["t"])
        idx = np.asarray(keep_by_coin[c], dtype=np.int64)
        out[c] = {k: (v[idx] if (isinstance(v, np.ndarray) and len(v) == n)
                      else v) for k, v in e.items()}
    return out


def filter_entries_by_gate(D, ent, gate, slot, goal, cost, coins=None):
    """Gate the entry stream before the pick; return streams and work counts."""
    coin_list = list(ent.keys() if coins is None else coins)
    keep = {}
    stats = {"stream_entries_before_gate": 0,
             "gate_rejections_before_pick": 0,
             "stream_entries_after_gate": 0, "rejected_by_coin": {}}
    for c in coin_list:
        e = ent[c]
        n = len(e["t"])
        stats["stream_entries_before_gate"] += n
        kept = []
        for i in range(n):
            if core._gate_ok(D, ent, c, i, gate, slot, goal, cost):
                kept.append(i)
            else:
                stats["gate_rejections_before_pick"] += 1
        keep[c] = kept
        stats["stream_entries_after_gate"] += len(kept)
        rej = n - len(kept)
        if rej:
            stats["rejected_by_coin"][c] = rej
    return _subset_entries(ent, keep), stats


def memory_veto_entries(ent, memory, coins=None):
    """Split entries by the coin memory entry_hours veto (after-pick check)."""
    coin_list = list(ent.keys() if coins is None else coins)
    keep = {}
    drop = {}
    stats = {"raw_entries": 0, "memory_kept": 0, "memory_rejected": 0,
             "rejected_by_coin": {}}
    for c in coin_list:
        e = ent[c]
        n = len(e["t"])
        stats["raw_entries"] += n
        hours = ((memory or {}).get(c) or {}).get("entry_hours")
        allowed = set(int(h) for h in hours) if hours is not None else None
        kept = []
        dropped = []
        for i in range(n):
            hour = (int(e["t"][i]) % 1440) // 60
            if allowed is None or hour in allowed:
                kept.append(i)
            else:
                dropped.append(i)
        keep[c] = kept
        drop[c] = dropped
        stats["memory_kept"] += len(kept)
        stats["memory_rejected"] += len(dropped)
        if dropped:
            stats["rejected_by_coin"][c] = len(dropped)
    return _subset_entries(ent, keep), _subset_entries(ent, drop), stats


def shuffle_entries(D, ent, seed, T_end, tier, coins=None):
    """Shuffled control: same count per coin per UTC day, random minute in
    that day, same exit/risk/gate rule."""
    rng = np.random.default_rng(int(seed))
    coin_list = list(ent.keys() if coins is None else coins)
    out = {}
    for c in coin_list:
        e = ent[c]
        n = len(e["t"])
        if n == 0:
            t_new = np.zeros(0, dtype=np.int64)
        else:
            t_new = np.empty(n, dtype=np.int64)
            days = e["t"] // 1440
            for day in np.unique(days):
                idx = np.where(days == day)[0]
                lo = int(day) * 1440
                hi = min(lo + 1440, int(T_end))
                if hi <= lo:
                    t_new[idx] = min(lo, int(T_end) - 1)
                else:
                    t_new[idx] = rng.integers(lo, hi, size=len(idx))
            t_new = np.clip(t_new, 0, int(T_end) - 1)
            order = np.argsort(t_new)
            t_new = t_new[order]
        arr = {"t": t_new,
               "px": D.bars[c]["O"][t_new].astype(np.float64)}
        arr.update(_entry_flags(D, D.bars, c, t_new, tier))
        out[c] = arr
    return out


def _seg_summary(sc):
    if not sc:
        return None
    f = sc["full"]
    return {
        "trades": f["trades"], "wins": f["wins"],
        "win_rate": f["win_rate"], "mean_net_pct": f["mean_net_pct"],
        "half1_trades": sc["half1"]["trades"],
        "half1_mean_net_pct": sc["half1"]["mean_net_pct"],
        "half2_trades": sc["half2"]["trades"],
        "half2_mean_net_pct": sc["half2"]["mean_net_pct"],
    }


def _shuffle_compare(tier_results):
    ex = {}
    for tier, rec in tier_results.items():
        sh = rec.get("shuffle")
        if not sh:
            continue
        real_x = float(rec.get("mean_net_pct_exact", rec.get("mean_net_pct", 0.0)))
        sh_x = float(sh.get("mean_net_pct_exact", sh.get("mean_net_pct", 0.0)))
        ex[tier] = {
            "real_mean_net_pct_exact": real_x,
            "shuffle_mean_net_pct_exact": sh_x,
            "delta_exact": round(real_x - sh_x, 6),
            "beats_shuffle": bool(real_x > sh_x),
            "shuffle_seed": sh.get("seed"),
        }
    if not ex:
        return None
    return {
        "primary": ex.get("1k"),
        "by_tier": ex,
        "beats_shuffle": all(v["beats_shuffle"] for v in ex.values()),
        "beats_shuffle_primary_1k": ex.get("1k", {}).get("beats_shuffle", False),
        "mode": S8_SHUFFLE_MODE,
    }


def build_chosen_entries(D, ec, tier, T_end, choice, raw_pushes, memory):
    """Build the entry stream for the sequence chosen by S8."""
    test = choice.get("test")
    variant = choice.get("variant")
    cost_rt = float(_W.get("cost_rt", FEE_FIRST_COST_RT))
    if test == "S2" and variant == "memory_before_pick":
        sigs_m = rg.signals_for(D, ec["family"], ec["params"], memory)
        pushes_m = push_candidates_memory(D.bars, sigs_m, rg.TIERS[tier],
                                          ec["push_usd"], T_end, memory,
                                          rg.COINS)
        ent = entries_for_timing(D.bars, pushes_m, "push_fill_now", T_end,
                                 D=D, tier_name=tier, gate=ec["gate"])
        return ent, ec["gate"]
    if test == "S2" and variant == "memory_after_pick":
        ent_all = entries_for_timing(D.bars, raw_pushes, "push_fill_now",
                                     T_end, D=D, tier_name=tier,
                                     gate=ec["gate"])
        ent, _drop, _stats = memory_veto_entries(ent_all, memory, rg.COINS)
        return ent, ec["gate"]
    if test == "S1" and variant == "gate_before_pick":
        ent_all = entries_for_timing(D.bars, raw_pushes, "push_fill_now",
                                     T_end, D=D, tier_name=tier,
                                     gate=ec["gate"])
        ent, _stats = filter_entries_by_gate(
            D, ent_all, ec["gate"], rg.TIERS[tier]["slot"], ec["goal"],
            cost_rt, rg.COINS)
        return ent, "none"
    ent = entries_for_timing(D.bars, raw_pushes, "push_fill_now", T_end,
                             D=D, tier_name=tier, gate=ec["gate"])
    return ent, ec["gate"]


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
                     tiers_expected=ALL_TIERS, beats_shuffle=None):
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
    if beats_shuffle is None:
        beats_val = "not_run_S8"
        still = list(failing) + ["S8 shuffled control", "live forward proof"]
    else:
        beats_val = bool(beats_shuffle)
        still = (list(failing)
                 + ([] if beats_val else ["S8 shuffled control"])
                 + ["live forward proof"])
    return {
        "checks": checks,
        "failing_cells": failing,
        "fee_first_bar_pass": base_pass,
        "beats_shuffled_control": beats_val,
        "live_forward_proof": "not_started",
        "promotable": False,
        "still_required": still,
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


# ── Worker ───────────────────────────────────────────────────────────────
_W = {}


def _init_worker(tape_path, meta_path, setting, cost_rt, stress_rt,
                 unseen_days, min_half, extra=None):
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
        "extra": extra or {},
    })


def _tier_task(task):
    test, variant, tier = task
    ec = _W["ec"]
    D = _W["D"]
    unseen_days = _W["unseen_days"]
    T_end = unseen_days * 1440
    cost_rt = float(_W["cost_rt"])
    stress_rt = float(_W["stress_rt"])
    min_half = int(_W["min_half"])
    for c in rg.COINS:
        D.cost[c] = cost_rt
    if _W["sigs"] is None:
        _W["sigs"] = rg.signals_for(D, ec["family"], ec["params"], None)
    if tier not in _W["pushes"]:
        _W["pushes"][tier] = push_candidates(
            D.bars, _W["sigs"], rg.TIERS[tier]["slot"], ec["push_usd"],
            T_end, rg.COINS)
    pushes = _W["pushes"][tier]
    plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
    memory = load_coin_memory()
    gate_run = ec["gate"]
    extra = {}
    if test == "S3":
        ent = entries_for_timing(D.bars, pushes, "push_fill_now", T_end,
                                 D=D, tier_name=tier, gate=ec["gate"])
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, variant, T_end, rg.COINS)
    elif test == "S4":
        ent = entries_for_timing(D.bars, pushes, variant, T_end,
                                 D=D, tier_name=tier, gate=ec["gate"])
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    elif test == "S1":
        ent_all = entries_for_timing(D.bars, pushes, "push_fill_now", T_end,
                                     D=D, tier_name=tier, gate=ec["gate"])
        n_all = int(sum(len(ent_all[c]["t"]) for c in rg.COINS))
        if variant == "pick_before_gate":
            ent = ent_all
            gate_run = ec["gate"]
            extra["work"] = {
                "order_note": S1_ORDER_NOTE[variant],
                "gate": ec["gate"],
                "stream_entries_before_gate": n_all,
                "gate_rejections_before_pick": 0,
                "stream_entries_after_gate": n_all,
                "pick_stream_entries": n_all,
            }
        elif variant == "gate_before_pick":
            ent, wstats = filter_entries_by_gate(
                D, ent_all, ec["gate"], rg.TIERS[tier]["slot"], ec["goal"],
                cost_rt, rg.COINS)
            gate_run = "none"
            extra["work"] = dict(
                wstats, order_note=S1_ORDER_NOTE[variant], gate=ec["gate"],
                pick_stream_entries=int(sum(len(ent[c]["t"])
                                            for c in rg.COINS)))
        else:
            raise ValueError(f"unknown S1 variant: {variant}")
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    elif test == "S2":
        raw_ent = entries_for_timing(D.bars, pushes, "push_fill_now", T_end,
                                     D=D, tier_name=tier, gate=ec["gate"])
        raw_kept, raw_drop, raw_stats = memory_veto_entries(
            raw_ent, memory, rg.COINS)

        def _scored(sub):
            if sum(len(sub[c]["t"]) for c in rg.COINS) == 0:
                return None
            o, _t, _r = build_exits(
                D.bars, sub, ec["stop_idx"], ec["stop"], ec["goal"],
                ec["trail"], ec["hold"], plan, "stop_first", T_end,
                rg.COINS)
            return _seg_summary(trade_scoring(
                sub, o, ec["stop_idx"], unseen_days, cost_rt, rg.COINS,
                D=D, gate=ec["gate"], tier=tier, goal=ec["goal"]))

        diag = {
            "raw_entries": raw_stats["raw_entries"],
            "allowed_hours_trades": raw_stats["memory_kept"],
            "blocked_hours_trades": raw_stats["memory_rejected"],
            "blocked_hours_outcomes": _scored(raw_drop),
            "allowed_hours_outcomes": _scored(raw_kept),
        }
        if variant == "memory_after_pick":
            ent = raw_kept
            gate_run = ec["gate"]
            stream_n = raw_stats["raw_entries"]
        elif variant == "memory_before_pick":
            sigs_m = rg.signals_for(D, ec["family"], ec["params"], memory)
            pushes_m = push_candidates_memory(
                D.bars, sigs_m, rg.TIERS[tier], ec["push_usd"], T_end,
                memory, rg.COINS)
            ent = entries_for_timing(D.bars, pushes_m, "push_fill_now",
                                     T_end, D=D, tier_name=tier,
                                     gate=ec["gate"])
            gate_run = ec["gate"]
            stream_n = int(sum(len(ent[c]["t"]) for c in rg.COINS))
        else:
            raise ValueError(f"unknown S2 variant: {variant}")
        extra["memory"] = {
            "order_note": S2_ORDER_NOTE[variant],
            "memory_source": "racer_coin_timing.json (read only)",
            "raw_hour_veto": diag,
            "pick_stream_entries": int(stream_n),
            "entries_after_memory": int(sum(len(ent[c]["t"])
                                            for c in rg.COINS)),
        }
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    elif test == "S8":
        choice = ((_W.get("extra") or {}).get("s8_choice") or {})
        ent_real, gate_run = build_chosen_entries(
            D, ec, tier, T_end, choice, pushes, memory)
        if variant == "real":
            ent = ent_real
        elif variant.startswith("shuffle_"):
            seed = int(variant.split("_", 1)[1])
            ent = shuffle_entries(D, ent_real, seed, T_end, rg.TIERS[tier],
                                  rg.COINS)
        else:
            raise ValueError(f"unknown S8 variant: {variant}")
        outs, ties, reasons = build_exits(
            D.bars, ent, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
    else:
        raise ValueError(f"unknown test: {test}")
    sc = trade_scoring(ent, outs, ec["stop_idx"], unseen_days, cost_rt,
                       rg.COINS, D=D, gate=gate_run, tier=tier,
                       goal=ec["goal"])
    sc_stress = trade_scoring(ent, outs, ec["stop_idx"], unseen_days, stress_rt,
                              rg.COINS, D=D, gate=gate_run, tier=tier,
                              goal=ec["goal"])
    ec_run = dict(ec)
    ec_run["gate"] = gate_run
    contest = run_contest(D, ent, outs, tier, ec_run, T_end, unseen_days,
                          rg.COINS)
    q_means = [sc["quarters"][f"q{i + 1}"]["mean_net_pct"] for i in range(4)]
    sq_means = [sc_stress["quarters"][f"q{i + 1}"]["mean_net_pct"]
                for i in range(4)]
    rec = {
        "tier": tier,
        "trades": sc["full"]["trades"],
        "win_rate": sc["full"]["win_rate"],
        "mean_net_pct": sc["full"]["mean_net_pct"],
        "mean_net_pct_exact": sc["full"]["mean_net_pct_exact"],
        "gate_pass": tier_gate_pass(sc, min_half),
        "gate_detail": {
            "min_trades_per_half": min_half,
            "half1_trades": sc["half1"]["trades"],
            "half2_trades": sc["half2"]["trades"],
            "half1_mean_net_pct": sc["half1"]["mean_net_pct"],
            "half2_mean_net_pct": sc["half2"]["mean_net_pct"],
            "quarter_means_pct": q_means,
            "quarters": sc["quarters"],
        },
        "stress": {
            "cost_rt": stress_rt,
            "trades": sc_stress["full"]["trades"],
            "mean_net_pct": sc_stress["full"]["mean_net_pct"],
            "mean_net_pct_exact": sc_stress["full"]["mean_net_pct_exact"],
            "gate_pass": tier_gate_pass(sc_stress, min_half),
            "half1_trades": sc_stress["half1"]["trades"],
            "half2_trades": sc_stress["half2"]["trades"],
            "half1_mean_net_pct": sc_stress["half1"]["mean_net_pct"],
            "half2_mean_net_pct": sc_stress["half2"]["mean_net_pct"],
            "quarter_means_pct": sq_means,
        },
        "contest": contest,
        "same_bar_ties": ties,
        "exit_reasons": reasons,
    }
    if extra:
        rec.update(extra)
    if test in ("S1", "S2"):
        seed = int(S8_SEEDS[0])
        ent_sh = shuffle_entries(D, ent, seed, T_end, rg.TIERS[tier], rg.COINS)
        outs_sh, _ties_sh, _reasons_sh = build_exits(
            D.bars, ent_sh, ec["stop_idx"], ec["stop"], ec["goal"], ec["trail"],
            ec["hold"], plan, "stop_first", T_end, rg.COINS)
        sc_sh = trade_scoring(ent_sh, outs_sh, ec["stop_idx"], unseen_days,
                              cost_rt, rg.COINS, D=D, gate=gate_run, tier=tier,
                              goal=ec["goal"])
        contest_sh = run_contest(D, ent_sh, outs_sh, tier, ec_run, T_end,
                                 unseen_days, rg.COINS)
        rec["shuffle"] = {
            "seed": seed,
            "mode": S8_SHUFFLE_MODE,
            "trades": sc_sh["full"]["trades"],
            "mean_net_pct": sc_sh["full"]["mean_net_pct"],
            "mean_net_pct_exact": sc_sh["full"]["mean_net_pct_exact"],
            "half1_trades": sc_sh["half1"]["trades"],
            "half1_mean_net_pct": sc_sh["half1"]["mean_net_pct"],
            "half2_trades": sc_sh["half2"]["trades"],
            "half2_mean_net_pct": sc_sh["half2"]["mean_net_pct"],
            "gate_pass": tier_gate_pass(sc_sh, min_half),
            "contest": contest_sh,
        }
    return (test, variant, tier, rec)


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
                     tiers_expected, beats_shuffle=None):
    assessment = assess_fee_first(tier_results, min_half, cost_rt,
                                  tiers_expected, beats_shuffle=beats_shuffle)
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
    if test == "S3":
        ties = (tier_results[primary]["same_bar_ties"] if primary
                else next(iter(tier_results.values()))["same_bar_ties"])
        summary["honesty"] = _honesty(variant, ties, ec.get("trail"))
        summary["same_bar_ties_primary"] = ties
    return summary


def collect_sequence_candidates(result_dir):
    """Read S1, S2, S5, S6, S7 result files and rank their variants."""
    out = []
    for test in ("S1", "S2", "S5", "S6", "S7"):
        p = Path(result_dir) / f"sequence_{test}_back_result.json"
        if not p.exists():
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        td = (doc.get("tests") or {}).get(test) or {}
        for variant, vd in (td.get("variants") or {}).items():
            s = vd.get("summary") or {}
            exact = s.get("primary_mean_net_pct_exact")
            if exact is None:
                exact = s.get("primary_mean_net_pct")
            if exact is None:
                continue
            out.append({
                "test": test,
                "variant": variant,
                "primary_mean_net_pct_exact": float(exact),
                "weighted_mean_net_pct": s.get("weighted_mean_net_pct"),
                "fee_first_bar_pass": bool(
                    (s.get("fee_first_bar") or {}).get("fee_first_bar_pass")),
                "beats_shuffle": s.get("beats_shuffle"),
                "source": p.name,
            })
    out.sort(key=lambda r: -r["primary_mean_net_pct_exact"])
    return out


def select_s8_choice(result_dir):
    """Pick the best available S1/S2/S5/S6/S7 sequence for S8."""
    candidates = collect_sequence_candidates(result_dir)
    if not candidates:
        raise SystemExit(
            "S8 needs at least one S1/S2/S5/S6/S7 result file in sweep_out/")
    best = candidates[0]
    replayable = [c for c in candidates
                  if c["test"] in ("S1", "S2")
                  and c["variant"] in (S1_VARIANTS + S2_VARIANTS)]
    chosen = best if best in replayable else (replayable[0] if replayable else None)
    if chosen is None:
        raise SystemExit("S8: no replayable S1/S2 sequence result found")
    return {
        "best_ranked": best,
        "chosen": chosen,
        "replayable": best is chosen,
        "fallback_reason": (None if best is chosen else
                            "best ranked sequence is not replayable by this runner"),
        "candidates": candidates,
    }


def build_report(doc):
    lines = []
    t = doc["tape"]
    fr = doc["fixed_rule"]
    tests = list(doc["tests"].keys())
    lines.append("# Phase 1 sequence tests " + ", ".join(tests) + " (back tape)\n")
    lines.append(f"- Created: {doc['created_at']}")
    lines.append(f"- Tape: `{t['file']}` strict unseen window "
                 f"{t['start']}..{t['end']} ({t['unseen_days']} days). "
                 "Exits are clipped at the unseen end; holdout front days "
                 "92-122 are never read.")
    lines.append(f"- Fixed rule: `racer_config.json` active_setting (rule 71, "
                 f"locked={fr['rule_71_locked']}). S3/S4 use raw entry timing; "
                 "S2 uses racer_coin_timing.json as the test input on purpose.")
    lines.append(f"- Cost: flat {fr['cost_rt'] * 100:.2f}% round trip on the "
                 f"Scout Funded path, charged once on exit "
                 f"(stress {fr['stress_rt'] * 100:.2f}%).")
    lines.append("- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of "
                 "4 quarters positive on tier 1k; all four tiers checked; tier "
                 "100k must trade and be positive. Shuffled control is required "
                 "and checked here. No promotion without live forward proof.\n")
    for test in tests:
        td = doc["tests"][test]
        lines.append(f"## {test} — {td['question']}\n")
        lines.append("| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | "
                     "Half 2 % (n) | Q positive | Gate | Contest wins/paths | "
                     "Contest worst $ | Shuffle mean net % | Beats shuffle |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for variant, vd in td["variants"].items():
            for tier, rd in vd["tiers"].items():
                gd = rd["gate_detail"]
                qs = gd["quarter_means_pct"]
                qpos = sum(1 for q in qs if q > 0)
                c = rd["contest"]
                sh = rd.get("shuffle")
                sh_net = sh["mean_net_pct"] if sh else "-"
                if sh:
                    beat = (float(rd.get("mean_net_pct_exact", 0.0))
                            > float(sh.get("mean_net_pct_exact", 0.0)))
                elif test == "S8" and variant.startswith("shuffle_"):
                    beat = "-"
                else:
                    beat = (vd["summary"].get("beats_shuffle")
                            if tier == "1k" else "-")
                lines.append(
                    f"| {variant} | {tier} | {rd['trades']} | {rd['win_rate']} | "
                    f"{rd['mean_net_pct']} | {gd['half1_mean_net_pct']} "
                    f"({gd['half1_trades']}) | {gd['half2_mean_net_pct']} "
                    f"({gd['half2_trades']}) | {qpos}/4 | {rd['gate_pass']} | "
                    f"{c['wins']}/{c['paths']} | {c['worst_bal']} | "
                    f"{sh_net} | {beat} |")
        lines.append("")
        lines.append("| Variant | Fee-first bar | Failing cells | Stress mean % "
                     "(1k) | Shuffle check | Verdict |")
        lines.append("|---|---|---|---|---|---|")
        for variant, vd in td["variants"].items():
            s = vd["summary"]
            fb = s["fee_first_bar"]
            p = "1k" if "1k" in vd["tiers"] else None
            sm = vd["tiers"][p]["stress"]["mean_net_pct"] if p else None
            sc = s.get("beats_shuffle")
            if test == "S8" and variant != "real":
                verdict = "control"
            elif test == "S8":
                verdict = s.get("verdict", "FAIL")
            else:
                verdict = s.get("verdict", "-")
            lines.append(
                f"| {variant} | {fb['fee_first_bar_pass']} | "
                f"{', '.join(fb['failing_cells']) or 'none'} | {sm} | "
                f"{sc} | {verdict} |")
        lines.append("")
        if test == "S1":
            for variant, vd in td["variants"].items():
                w = (vd["tiers"].get("1k") or {}).get("work") or {}
                lines.append(
                    f"- {variant}: {w.get('order_note')}; stream before "
                    f"gate={w.get('stream_entries_before_gate')}, gate "
                    f"rejected={w.get('gate_rejections_before_pick')}, "
                    f"pick stream={w.get('pick_stream_entries')}.")
            comp = td.get("comparison") or {}
            if comp.get("answer"):
                lines.append(f"- Answer: {comp['answer']}")
            lines.append("")
        elif test == "S2":
            for variant, vd in td["variants"].items():
                m = (vd["tiers"].get("1k") or {}).get("memory") or {}
                lines.append(
                    f"- {variant}: {m.get('order_note')}; pick stream="
                    f"{m.get('pick_stream_entries')}, entries after memory="
                    f"{m.get('entries_after_memory')}.")
                diag = m.get("raw_hour_veto") or {}
                bl = diag.get("blocked_hours_outcomes")
                al = diag.get("allowed_hours_outcomes")
                if bl and al:
                    lines.append(
                        f"  Raw entries blocked by coin memory hours: "
                        f"{bl['trades']} trades, win {bl['win_rate']}%, mean "
                        f"net {bl['mean_net_pct']}% ({bl['wins']} winners). "
                        f"Allowed: {al['trades']} trades, win {al['win_rate']}%, "
                        f"mean net {al['mean_net_pct']}%.")
            comp = td.get("comparison") or {}
            if comp.get("answer"):
                lines.append(f"- Answer: {comp['answer']}")
            lines.append("")
        elif test == "S3":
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
        elif test == "S4":
            d = td["comparison"].get("delta_vs_baseline", {})
            lines.append("Delta in mean net % vs current push fill (tier 1k):")
            for variant, dv in d.items():
                if "1k" in dv:
                    lines.append(f"- {variant}: {dv['1k']['mean_net_pct_delta']} "
                                 f"(trades delta {dv['1k']['trades_delta']}).")
            lines.append("")
        elif test == "S8":
            comp = td.get("comparison") or {}
            sel = comp.get("selection") or {}
            chosen = comp.get("choice") or {}
            best = sel.get("best_ranked") or {}
            lines.append(
                f"- Chosen sequence: {chosen.get('test')} {chosen.get('variant')} "
                f"(best ranked: {best.get('test')} {best.get('variant')}; "
                f"replayable={sel.get('replayable')}).")
            if sel.get("fallback_reason"):
                lines.append(f"- Fallback note: {sel.get('fallback_reason')}.")
            lines.append(f"- Shuffle: {comp.get('shuffle_mode')}; "
                         f"seeds={comp.get('shuffle_seeds')}.")
            for tier, v in (comp.get("by_tier") or {}).items():
                lines.append(
                    f"- Tier {tier}: real {v['real_mean_net_pct_exact']}% vs "
                    f"shuffle mean {v['shuffle_mean_net_pct_exact']}% (min "
                    f"{v['shuffle_min_exact']}%, max {v['shuffle_max_exact']}%); "
                    f"beats mean={v['beats_shuffle_mean']}, beats every "
                    f"shuffle={v['beats_every_shuffle']}.")
            lines.append(f"- Beats its shuffle: {comp.get('beats_shuffle')}. "
                         f"Fee-first bar: {comp.get('fee_first_bar_pass')}. "
                         f"Verdict: {comp.get('verdict')}.")
            if not comp.get("beats_shuffle"):
                lines.append("- This test did not beat its shuffle. It is a FAIL.")
            lines.append("")
    lines.append("## Limits\n")
    lines.append("- This is simulation only. No live rule, book, bot, console or "
                 "`active_setting` changes.")
    lines.append("- Rule 71 stays locked. A sequence change is promoted only "
                 "after the fee-first bar, shuffled control and live forward proof.")
    lines.append("- 1-minute OHLC bars cannot show the order inside a bar. "
                 "stop_first is the conservative tie fill.")
    lines.append("- S8 ranks the best available S1/S2/S5/S6/S7 result in "
                 "`sweep_out/` at run time. S5-S7 results from Rambo are used "
                 "only if they are present.")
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

    extra = {}
    s8_sel = None
    if "S8" in tests:
        s8_sel = select_s8_choice(ROOT / "sweep_out")
        extra["s8_choice"] = {"test": s8_sel["chosen"]["test"],
                              "variant": s8_sel["chosen"]["variant"]}

    tasks = []
    for test in tests:
        variants = variants_for(test)
        for variant in variants:
            for tier in tiers_expected:
                tasks.append((test, variant, tier))

    raw = {}
    workers = max(1, int(args.workers))
    if workers == 1:
        _init_worker(str(tape_path), str(meta_path), setting, cost_rt,
                     stress_rt, unseen_days, min_half, extra)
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
                          stress_rt, unseen_days, min_half, extra)) as ex:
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
        variants = variants_for(test)
        vdoc = {}
        for variant in variants:
            tiers_doc = {}
            for tier in tiers_expected:
                if (test, variant, tier) in raw:
                    tiers_doc[tier] = raw[(test, variant, tier)]
            sh_cmp = (_shuffle_compare(tiers_doc)
                      if test in ("S1", "S2") else None)
            summary = _variant_summary(
                tiers_doc, test, variant, ec, min_half, cost_rt,
                tiers_expected,
                beats_shuffle=(sh_cmp["beats_shuffle"] if sh_cmp else None))
            if sh_cmp:
                summary["shuffle"] = sh_cmp
                summary["beats_shuffle"] = sh_cmp["beats_shuffle"]
                fb = summary["fee_first_bar"]
                summary["verdict"] = (
                    "PASS" if (fb["fee_first_bar_pass"]
                               and sh_cmp["beats_shuffle"]) else "FAIL")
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
        elif test == "S1":
            a = vdoc.get("pick_before_gate", {}).get("tiers", {}).get("1k")
            b = vdoc.get("gate_before_pick", {}).get("tiers", {}).get("1k")
            if a and b:
                wa = a.get("work") or {}
                wb = b.get("work") or {}
                same_trades = a["trades"] == b["trades"]
                same_exact = (a.get("mean_net_pct_exact")
                              == b.get("mean_net_pct_exact"))
                saved = (int(wa.get("pick_stream_entries", 0))
                         - int(wb.get("pick_stream_entries", 0)))
                gate = wa.get("gate")
                if same_trades and same_exact and saved == 0:
                    answer = ("Same entries and same net. With fixed gate "
                              f"'{gate}', gating before the pick rejects no "
                              "entries and saves no pick work.")
                elif same_trades and same_exact:
                    answer = ("Same entries and same net. Gating before the "
                              f"pick removes {saved} entries from the pick "
                              "stream (less work).")
                else:
                    answer = ("Entries or net differ between gate-before-pick "
                              "and pick-before-gate.")
                comparison = {
                    "same_primary_trades": same_trades,
                    "same_primary_mean_net_pct": same_exact,
                    "gate": gate,
                    "work_saved_entries": saved,
                    "answer": answer,
                }
        elif test == "S2":
            a = vdoc.get("memory_after_pick", {}).get("tiers", {}).get("1k")
            b = vdoc.get("memory_before_pick", {}).get("tiers", {}).get("1k")
            if a and b:
                diag = ((a.get("memory") or {}).get("raw_hour_veto") or {})
                blocked = diag.get("blocked_hours_outcomes") or {}
                allowed = diag.get("allowed_hours_outcomes") or {}
                delta = round(float(b.get("mean_net_pct_exact", 0.0))
                              - float(a.get("mean_net_pct_exact", 0.0)), 6)
                parts = [f"memory before pick minus memory after pick = "
                         f"{delta} percentage points at tier 1k."]
                if blocked and allowed:
                    parts.append(
                        f"Raw entries blocked by coin memory hours: "
                        f"{blocked['trades']} trades, win {blocked['win_rate']}%, "
                        f"mean net {blocked['mean_net_pct']}% "
                        f"({blocked['wins']} winners). Allowed: "
                        f"{allowed['trades']} trades, mean net "
                        f"{allowed['mean_net_pct']}%.")
                    if (blocked.get("mean_net_pct", 0.0)
                            < allowed.get("mean_net_pct", 0.0)
                            and blocked.get("win_rate", 0.0)
                            <= allowed.get("win_rate", 0.0)):
                        parts.append("The block avoids more bad trades than it "
                                     "cuts winners.")
                    elif blocked.get("wins", 0) > 0:
                        parts.append("The block cuts some winners too.")
                comparison = {
                    "memory_after_pick_primary_mean_net_pct":
                        a.get("mean_net_pct_exact"),
                    "memory_before_pick_primary_mean_net_pct":
                        b.get("mean_net_pct_exact"),
                    "delta_before_minus_after_pct": delta,
                    "answer": " ".join(parts),
                }
        elif test == "S8":
            real = vdoc.get("real", {})
            sh_variants = [v for v in vdoc if v.startswith("shuffle_")]
            per_tier = {}
            for tier in tiers_expected:
                r = raw.get((test, "real", tier))
                shs = [raw.get((test, v, tier)) for v in sh_variants
                       if (test, v, tier) in raw]
                if not r or not shs:
                    continue
                real_ex = float(r.get("mean_net_pct_exact", r["mean_net_pct"]))
                sh_exs = [float(s.get("mean_net_pct_exact", s["mean_net_pct"]))
                          for s in shs]
                sh_mean = round(sum(sh_exs) / len(sh_exs), 6)
                per_tier[tier] = {
                    "real_mean_net_pct_exact": real_ex,
                    "real_trades": r["trades"],
                    "shuffle_mean_net_pct_exact": sh_mean,
                    "shuffle_min_exact": min(sh_exs),
                    "shuffle_max_exact": max(sh_exs),
                    "shuffle_means_exact": sh_exs,
                    "delta_vs_shuffle_mean_pct": round(real_ex - sh_mean, 6),
                    "beats_shuffle_mean": bool(real_ex > sh_mean),
                    "beats_every_shuffle": bool(real_ex > max(sh_exs)),
                }
            primary_name = "1k" if "1k" in per_tier else None
            primary = per_tier.get(primary_name, {}) if primary_name else {}
            all_beat = bool(per_tier) and all(
                v["beats_shuffle_mean"] and v["beats_every_shuffle"]
                for v in per_tier.values())
            primary_beat = bool(
                primary
                and primary.get("beats_shuffle_mean")
                and primary.get("beats_every_shuffle"))
            beats = bool(all_beat and primary_beat)
            real_sum = real.get("summary", {})
            fb = real_sum.get("fee_first_bar") or {}
            if fb:
                fb["beats_shuffled_control"] = bool(beats)
                fb["still_required"] = (
                    list(fb.get("failing_cells", []))
                    + ([] if beats else ["S8 shuffled control"])
                    + ["live forward proof"])
            verdict = ("PASS" if (beats and fb.get("fee_first_bar_pass"))
                       else "FAIL")
            if real_sum:
                real_sum["beats_shuffle"] = beats
                real_sum["verdict"] = verdict
            comparison = {
                "choice": extra.get("s8_choice"),
                "selection": s8_sel,
                "shuffle_seeds": list(S8_SEEDS),
                "shuffle_mode": S8_SHUFFLE_MODE,
                "by_tier": per_tier,
                "primary_tier": primary_name,
                "real_primary_mean_net_pct_exact":
                    primary.get("real_mean_net_pct_exact"),
                "shuffle_primary_mean_net_pct_exact":
                    primary.get("shuffle_mean_net_pct_exact"),
                "beats_shuffle": beats,
                "beats_shuffle_primary_1k": primary_beat,
                "fee_first_bar_pass": bool(fb.get("fee_first_bar_pass")),
                "verdict": verdict,
                "promotable": False,
                "still_required": fb.get("still_required"),
            }
        tests_doc[test] = {
            "question": TEST_QUESTIONS[test],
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
        "label": spec.get("label") or "sequence_back",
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
            "timing": ("raw entry timing for S1/S3/S4; S2 uses the coin "
                       "memory file racer_coin_timing.json as the test input"),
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
                    "tier 100k must trade and be positive; shuffled control "
                    "checked here; live forward proof still required"),
            "promotion_in_this_run": False,
            "rule_71_stays_locked": True,
        },
        "tests": tests_doc,
        "s8_selection": s8_sel,
        "live_files_touched": [],
        "date": str(spec.get("date") or "2026-12-21"),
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


if __name__ == "__main__":
    raise SystemExit(main())
