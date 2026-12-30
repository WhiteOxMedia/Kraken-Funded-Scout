#!/usr/bin/env python3
"""Paper-only auto-pilot-in-the-sim study 2026-12-29.

Paper only.  No live change, no restart, no phone pushes, Little Brother
untouched.  Every record carries paper:true, sent:false, phone_push:false.

Same honest engine, cost model, starts, pairs, extension and bootstrap as
paper_rules_tune_2026_12_29 (measured per-coin round trip mean 0.3385%
charged half on entry and half on exit, contest no entry fees, goal +5.0%,
stop -2.90%, hold 240m, bank at goal, 138 daily starts per tier, 54 pairs,
5-day block bootstrap, 8x tape cap).

Inside the simulation the auto-pilot reads the tier's recent paper-pick
record at causal checkpoints (every 200 resolved paper picks and at each
attempt reset) and switches setting on a reachable grid:
  cushion 20/30/40/50%; rules 1,2,3,4 each on/off; rule 5 BTC modes:
  off, block 1h < -1.0%, block 1h < -1.5%, block 4h EMA20<EMA50, halve size
  on 1h < -1.0%.  Rule 6 stays ON (single-slot engine).

Three tuner versions, each with 5 independent seeded paths (4 bootstrap
runs per unresolved attempt per path, 20 total per unresolved attempt):
  cautious      one field change at a time, only when score beats current
                by a clear margin
  free_rein     any number of fields may change at a checkpoint
  locked_floor  free rein but rules 3 and 4 can never be switched off

Paper picks: every scanner signal seen on the tape while the attempt is
flat OR busy is graded on paper at the signal price: goal +5.0%, stop
-2.90%, hold 240m, stop checked before goal on the same bar, fill at min/
max(open, threshold), round-trip fee charged half entry/half exit
(2*half_fee).  Rule-3 variant graded separately (once high >= entry*1.025,
stop becomes entry*1.0034 from the next bar).  A pick becomes available
to the tuner only at max(resolution_default, resolution_rule3), strictly
before the checkpoint minute.  Checkpoints occur at the first minute after
every 200th resolved pick (ties at the same minute included) and a new
attempt (contest reset) restarts on the current stack.

Run: python -u paper_autopilot_2026_12_29.py
Writes: paper_autopilot_2026_12_29.json, paper_autopilot_2026_12_29.md
"""
from __future__ import annotations

import bisect
import gc
import hashlib
import heapq
import json
import math
import multiprocessing as mp
import random
import statistics
import sys
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

import paper_rules_tune_2026_12_29 as tune
import paper_extension_bootstrap_2026_12_29 as base
import paper_extension_bootstrap_liverule_2026_12_29 as lr

SB = Path(r"C:/Users/birds/Workspace/scout_sandbox")
OUT_JSON = SB / "paper_autopilot_2026_12_29.json"
OUT_REPORT = SB / "paper_autopilot_2026_12_29.md"
PRIOR_TUNE = SB / "paper_rules_tune_2026_12_29.json"
PRIOR_LR = SB / "paper_extension_bootstrap_liverule_2026_12_29.json"
PRIOR_LADDER = SB / "paper_ladder_settled_2026_12_29.json"

T = int(lr.T)
COINS = list(lr.COINS)
STARTS = list(lr.STARTS)
BLOCK_DAYS = int(base.BLOCK_DAYS)
N_BLOCK_STARTS = int(base.N_BLOCK_STARTS)
MAX_MULT = 8
NWORKERS = 12
CI = {c: i for i, c in enumerate(COINS)}
FEES = dict(lr.FEES)
PRINCIPALS = dict(lr.PRINCIPALS)
TIERS = ("1k", "10k", "25k", "100k")
EPS = 1e-9
RISK = 0.05
GOAL = 0.050
STOP = 0.029
HOLD = 240
SLOT = 5000.0
BE_TRIGGER = 0.025
BE_COST = 0.0034

CUSHIONS = (0.20, 0.30, 0.40, 0.50)
BTC_MODES = ("off", "block_1p0", "block_1p5", "block_4h", "halve_1p0")
CURRENT_SETTING = (0, True, True, True, True, "off")
VERSIONS = ("cautious", "free_rein", "locked_floor")
VERSION_LABELS = {
    "cautious": "Cautious: one setting change at a time, only when recent record clearly better",
    "free_rein": "Free rein: any number of settings can change at each checkpoint",
    "locked_floor": "Locked floor: free rein, rules 3 and 4 can never be switched off",
}
PATHS = tuple(range(5))
RUNS_PER_PATH = 4
FIELD_NAMES = ("cushion", "rule1", "rule2", "rule3", "rule4", "rule5_btc")
MARGIN_REL = 0.10
MARGIN_SIZE_FRAC = 0.002
TIE_EPS = 1e-9

DENVER = ZoneInfo("America/Denver")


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


def pct(xs, q):
    if not xs:
        return None
    return float(np.percentile(np.asarray(xs, dtype=np.float64), q))


def bump(counters, key, n=1):
    counters[key] = counters.get(key, 0) + int(n)


def merge_counters(dst, src):
    if not src:
        return
    for k, v in src.items():
        dst[k] = dst.get(k, 0) + int(v)


def setting_to_cfg(setting, tier, version_tag):
    ci, r1, r2, r3, r4, btc = setting
    P = float(PRINCIPALS[tier])
    return {
        "rule": version_tag, "job": "AUTOPILOT", "label": version_tag,
        "tier": tier, "principal": P,
        "target": P * 1.12, "floor": P * 0.97,
        "goal": GOAL, "stop": STOP, "hold": HOLD,
        "slots": 1, "slot_usd": SLOT,
        "rules": [bool(r1), bool(r2), bool(r3), bool(r4), btc != "off", True],
        "cushion_frac": float(CUSHIONS[ci]),
        "coin_mode": "off", "btc_mode": btc,
        "autopilot": True, **flags(),
    }


def setting_to_json(setting):
    ci, r1, r2, r3, r4, btc = setting
    return {
        "cushion_pct": int(round(CUSHIONS[ci] * 100)),
        "rule1_on": bool(r1), "rule2_on": bool(r2),
        "rule3_on": bool(r3), "rule4_on": bool(r4),
        "rule5_btc": btc, "rule6_on": True,
    }


def make_all_grid(locked_floor=False):
    out = []
    for ci in range(len(CUSHIONS)):
        for r1 in (False, True):
            for r2 in (False, True):
                r3_opts = (True,) if locked_floor else (False, True)
                r4_opts = (True,) if locked_floor else (False, True)
                for r3 in r3_opts:
                    for r4 in r4_opts:
                        for btc in BTC_MODES:
                            out.append((ci, r1, r2, r3, r4, btc))
    return out


ALL_GRID = make_all_grid(False)
LOCKED_GRID = make_all_grid(True)
GRID_INDEX = {s: i for i, s in enumerate(ALL_GRID)}


def neighbors(setting):
    ci, r1, r2, r3, r4, btc = setting
    out = []
    for j in range(len(CUSHIONS)):
        if j != ci:
            out.append((j, r1, r2, r3, r4, btc))
    out.append((ci, not r1, r2, r3, r4, btc))
    out.append((ci, r1, not r2, r3, r4, btc))
    out.append((ci, r1, r2, not r3, r4, btc))
    out.append((ci, r1, r2, r3, not r4, btc))
    for m in BTC_MODES:
        if m != btc:
            out.append((ci, r1, r2, r3, r4, m))
    return out


def calc_size(setting, cash, floor, target):
    ci, r1, r2, _r3, _r4, _btc = setting
    if r1:
        size = min(SLOT, CUSHIONS[ci] * max(0.0, cash - floor) / STOP)
    else:
        size = min(SLOT, RISK * max(0.0, cash) / STOP)
    if r2 and cash * (1.0 + GOAL) >= target - EPS:
        cap_t = max(0.0, (target - cash) / GOAL)
        if cap_t < size:
            size = cap_t
    return max(0.0, float(size))


def build_score_sums(hist):
    """Return dict (rule3_on, btc_mode) -> total net fractional return sum
    across the recent resolved-pick record."""
    arr = np.asarray(hist, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] == 0:
        return {key: 0.0 for key in ()}
    r0 = arr[:, 0]
    r3 = arr[:, 1]
    b0 = arr[:, 2]
    b15 = arr[:, 3]
    b4 = arr[:, 4]
    ones = np.ones_like(r0)
    w = {
        "off": ones,
        "block_1p0": 1.0 - b0,
        "block_1p5": 1.0 - b15,
        "block_4h": 1.0 - b4,
        "halve_1p0": 1.0 - 0.5 * b0,
    }
    out = {}
    R = {False: r0, True: r3}
    for r3on in (False, True):
        rv = R[r3on]
        for m in BTC_MODES:
            out[(r3on, m)] = float(np.dot(rv, w[m]))
    return out


def score_setting(setting, sums, cash, floor, target):
    ci, r1, r2, r3, r4, btc = setting
    size = calc_size(setting, cash, floor, target)
    return size * float(sums.get((bool(r3), btc), 0.0))


def note_choice(counters, current, new):
    bump(counters, "ckpts")
    ci, r1, r2, r3, r4, btc = new
    bump(counters, f"time_cushion_{int(round(CUSHIONS[ci] * 100))}")
    if not r1:
        bump(counters, "time_rule1_off")
    if not r2:
        bump(counters, "time_rule2_off")
    if not r3:
        bump(counters, "time_rule3_off")
    if not r4:
        bump(counters, "time_rule4_off")
    bump(counters, f"time_btc_{btc}")
    if new != current:
        bump(counters, "switches")
        for idx, (a, b) in enumerate(zip(current, new)):
            if a == b:
                continue
            label = FIELD_NAMES[idx]
            bump(counters, f"chg_{label}")
            if idx == 0:
                bump(counters,
                     f"chg_cushion_{int(round(CUSHIONS[a]*100))}_to_{int(round(CUSHIONS[b]*100))}")
            elif idx in (1, 2, 3, 4):
                bump(counters,
                     f"chg_rule{idx}_{'on' if a else 'off'}_to_{'on' if b else 'off'}")
            else:
                bump(counters, f"chg_btc_{a}_to_{b}")


def choose_setting(version, current, hist, cash, floor, target, counters):
    """Causal tuner choice using only the passed recent resolved record."""
    new = current
    if hist:
        sums = build_score_sums(hist)
        cur_score = score_setting(current, sums, cash, floor, target)
        if version == "cautious":
            cur_size = calc_size(current, cash, floor, target)
            margin = max(MARGIN_REL * abs(cur_score), MARGIN_SIZE_FRAC * max(cur_size, 1.0))
            best = current
            best_s = cur_score
            for nb in neighbors(current):
                s = score_setting(nb, sums, cash, floor, target)
                if s > best_s + 1e-12:
                    best = nb
                    best_s = s
            if best != current and best_s > cur_score + margin:
                new = best
        else:
            grid = ALL_GRID if version == "free_rein" else LOCKED_GRID
            best_s = -1e300
            for s in grid:
                v = score_setting(s, sums, cash, floor, target)
                if v > best_s:
                    best_s = v
            tol = TIE_EPS * max(1.0, abs(best_s))
            cands = [s for s in grid
                     if score_setting(s, sums, cash, floor, target) >= best_s - tol]
            if version == "locked_floor":
                cands = [s for s in cands if s[3] and s[4]]
            # current is already in the grid and stays in cands only when its
            # score is within the tie tolerance of the best score.
            def change_count(s):
                return sum(1 for a, b in zip(current, s) if a != b)
            cands.sort(key=lambda s: (change_count(s), GRID_INDEX.get(s, 999999)))
            pick = cands[0]
            if version == "locked_floor":
                pick = (pick[0], pick[1], pick[2], True, True, pick[5])
            new = pick
    note_choice(counters, current, new)
    return new


# ---------------------------------------------------------------------------
# Paper-pick grading on bars (causal outcome grading, fees included)
# ---------------------------------------------------------------------------

def grade_pick_arrays(ep, O, H, L, C, fee_half):
    """Grade one paper pick entered at price ep.

    O,H,L,C start at entry minute + 1 and cover up to HOLD bars.
    Returns (res_off, r0, r3) where res_off is minutes from entry at which
    both default and rule-3 outcomes are known; or None if the pick does
    not fully resolve inside the supplied bars.  r0/r3 are net fractional
    returns per unit notional after paying half-fee on entry and exit.
    """
    n = len(O)
    if n <= 0:
        return None
    stop_px = ep * (1.0 - STOP)
    goal_px = ep * (1.0 + GOAL)
    be_px = ep * (1.0 + BE_COST)
    trig_px = ep * (1.0 + BE_TRIGGER)
    fh = float(fee_half)
    complete = n >= HOLD

    def ret(px):
        return (float(px) / ep) * (1.0 - fh) - (1.0 + fh)

    stop_hit = L <= stop_px
    goal_hit = H >= goal_px
    i_st = int(np.argmax(stop_hit)) if bool(stop_hit.any()) else -1
    i_gh = int(np.argmax(goal_hit)) if bool(goal_hit.any()) else -1
    if i_st >= 0 and (i_gh < 0 or i_st <= i_gh):
        res0 = i_st + 1
        r0 = ret(min(float(O[i_st]), stop_px))
    elif i_gh >= 0:
        res0 = i_gh + 1
        r0 = ret(max(float(O[i_gh]), goal_px))
    elif complete:
        res0 = HOLD
        r0 = ret(float(C[-1]))
    else:
        res0 = None
        r0 = None

    trig_hit = H >= trig_px
    i_tx = int(np.argmax(trig_hit)) if bool(trig_hit.any()) else -1
    if i_tx < 0:
        res3, r3 = res0, r0
    else:
        pre = i_tx + 1
        st_pre_hit = L[:pre] <= stop_px
        gh_pre_hit = H[:pre] >= goal_px
        ist = int(np.argmax(st_pre_hit)) if bool(st_pre_hit.any()) else -1
        igh = int(np.argmax(gh_pre_hit)) if bool(gh_pre_hit.any()) else -1
        if ist >= 0 and (igh < 0 or ist <= igh):
            res3 = ist + 1
            r3 = ret(min(float(O[ist]), stop_px))
        elif igh >= 0:
            res3 = igh + 1
            r3 = ret(max(float(O[igh]), goal_px))
        else:
            s = pre
            if s < n:
                L2 = L[s:]
                H2 = H[s:]
                O2 = O[s:]
                st2_hit = L2 <= be_px
                gh2_hit = H2 >= goal_px
                i2st = int(np.argmax(st2_hit)) if bool(st2_hit.any()) else -1
                i2gh = int(np.argmax(gh2_hit)) if bool(gh2_hit.any()) else -1
                if i2st >= 0 and (i2gh < 0 or i2st <= i2gh):
                    res3 = s + i2st + 1
                    r3 = ret(min(float(O2[i2st]), be_px))
                elif i2gh >= 0:
                    res3 = s + i2gh + 1
                    r3 = ret(max(float(O2[i2gh]), goal_px))
                elif complete:
                    res3 = HOLD
                    r3 = ret(float(C[-1]))
                else:
                    res3 = None
                    r3 = None
            elif complete:
                res3 = HOLD
                r3 = ret(float(C[-1]))
            else:
                res3 = None
                r3 = None
    if res0 is None or res3 is None:
        return None
    return (max(int(res0), int(res3)), float(r0), float(r3))


# ---------------------------------------------------------------------------
# Global pick outcomes (precomputed on the contiguous original+extension tape)
# ---------------------------------------------------------------------------

def precompute_pick_out(bars, px, sig_by_t, btc_ret1h, btc_4h_down, N0, half_by_coin):
    out = {}
    for g in sorted(sig_by_t.keys()):
        if g < 0 or g >= N0 or g + HOLD > N0 - 1:
            continue
        f0 = 1 if float(btc_ret1h[g]) < -0.010 else 0
        f15 = 1 if float(btc_ret1h[g]) < -0.015 else 0
        f4 = 1 if bool(btc_4h_down[g]) else 0
        for c in sig_by_t[g]:
            ep = float(px[c][g])
            if not (ep > 0) or not math.isfinite(ep):
                continue
            sl = slice(g + 1, g + 1 + HOLD)
            O = bars[c]["O"][sl].astype(np.float64)
            H = bars[c]["H"][sl].astype(np.float64)
            L = bars[c]["L"][sl].astype(np.float64)
            C = bars[c]["C"][sl].astype(np.float64)
            if len(O) < HOLD:
                continue
            graded = grade_pick_arrays(ep, O, H, L, C, half_by_coin[c])
            if graded is None:
                continue
            dt, r0, r3 = graded
            out[(CI[c], int(g))] = (int(dt), float(r0), float(r3),
                                    int(f0), int(f15), int(f4))
    return out


# ---------------------------------------------------------------------------
# Shared-memory workers
# ---------------------------------------------------------------------------

_W = {}


def init_worker_ap(specs, pick_out):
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
    fees = {}
    for i, c in enumerate(COINS):
        bars[c] = {k: arrs[k][i] for k in ("O", "H", "L", "C", "V")}
        px[c] = arrs["px"][i]
        fees[c] = float(arrs["fee"][i])
    SIG = arrs["sig"]
    N0 = arrs["O"].shape[1]
    sig_by_t = {}
    for i, c in enumerate(COINS):
        for t in np.flatnonzero(SIG[i]):
            sig_by_t.setdefault(int(t), []).append(c)
    orig_mask = np.zeros(N0, dtype=bool)
    for t in sig_by_t:
        if 0 <= t < N0:
            orig_mask[t] = True
    gp = []
    for g in sorted(sig_by_t.keys()):
        if g < 0 or g >= N0:
            continue
        for c in sig_by_t[g]:
            ci = CI[c]
            po = pick_out.get((ci, int(g)))
            if po is None:
                continue
            dt, r0, r3, f0, f15, f4 = po
            res_g = int(g) + int(dt)
            if res_g < N0:
                gp.append((int(g), int(ci), res_g, float(r0), float(r3),
                           int(f0), int(f15), int(f4)))
    gp.sort(key=lambda p: (p[0], p[1]))
    entries_g = [p[0] for p in gp]
    ev_orig = np.array(sorted(int(t) for t in sig_by_t if t < T), dtype=np.int64)
    ev_ext = np.array(sorted(int(t) - T for t in sig_by_t if T <= t < N0), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)
    _W.clear()
    _W.update({
        "handles": handles, "bars": bars, "px": px, "fee": fees,
        "sig_by_t": sig_by_t, "orig_sig_mask": orig_mask,
        "N0": N0, "dhour": arrs["dhour"],
        "btc_ret1h": arrs["btcr"], "btc_4h_down": arrs["btc4d"],
        "pick_out": pick_out, "global_picks": gp, "entries_g": entries_g,
        "ev_orig": ev_orig, "ev_ext": ev_ext, "idx_ext": idx_ext,
    })


def build_det_schedule(start):
    N0 = _W["N0"]
    gp = _W["global_picks"]
    entries_g = _W["entries_g"]
    i0 = bisect.bisect_left(entries_g, int(start))
    picks = list(gp[i0:])
    picks.sort(key=lambda p: (p[2], p[0], p[1]))
    n = len(picks)
    ckpts = []
    for i in range(199, n, 200):
        R = picks[i][2]
        j = i + 1
        while j < n and picks[j][2] <= R:
            j += 1
        hi = max(0, j - 200)
        hist = [(p[3], p[4], p[5], p[6], p[7]) for p in picks[hi:j]]
        B = int(R) + 1
        if B <= N0:
            if ckpts and ckpts[-1][0] == B:
                ckpts[-1] = (B, hist)
            else:
                ckpts.append((B, hist))
    end_hist = [(p[3], p[4], p[5], p[6], p[7]) for p in picks[max(0, n - 200):]]
    return {"ckpts": ckpts, "end_hist": end_hist, "end_count": int(n)}


def run_det_autopilot(version, tier, start, schedule, counters):
    N0 = _W["N0"]
    E = N0 - T
    P = float(PRINCIPALS[tier])
    floor = P * 0.97
    target = P * 1.12
    state = {"cash": P, "openp": [], "last_entry": {}}
    current = CURRENT_SETTING
    ckpts = schedule["ckpts"]
    nck = len(ckpts)
    ck = 0
    phase = "orig"
    off = 0
    phase_end = T
    phase_len = T
    jcur = int(start)
    ev = _W["ev_orig"]
    imap = None
    while True:
        Gcur = off + jcur
        while ck < nck and ckpts[ck][0] <= Gcur:
            ck += 1
        nb = ckpts[ck][0] if (ck < nck and ckpts[ck][0] <= phase_end) else None
        seg_end_G = nb if nb is not None else phase_end
        local_end = int(seg_end_G - off)
        cfg = setting_to_cfg(current, tier, version)
        res = tune.run_window_fast(_W, ev, jcur, local_end, state, cfg,
                                   idx_map=imap, counters=counters)
        if res["outcome"] in ("target", "loss"):
            Gend = off + int(res["end_idx"])
            days = (Gend - int(start)) / 1440.0
            return {"outcome": res["outcome"], "days": float(days),
                    "counters": counters, "final_setting": list(current)}
        at_phase_end = (local_end >= phase_len)
        if nb is not None:
            hist = ckpts[ck][1]
            current = choose_setting(version, current, hist, res["balance"],
                                     floor, target, counters)
            ck += 1
        if at_phase_end:
            if phase == "orig":
                state = tune.next_state(res, T)
                phase = "ext"
                off = T
                phase_end = N0
                phase_len = E
                jcur = 0
                ev = _W["ev_ext"]
                imap = _W["idx_ext"]
                continue
            state = tune.next_state(res, E)
            return {"outcome": "unresolved", "days": None,
                    "state": state,
                    "ap_state": {"setting": list(current),
                                 "history": schedule["end_hist"],
                                 "count": int(schedule["end_count"])},
                    "counters": counters, "final_setting": list(current)}
        state = tune.next_state(res, 0)
        jcur = local_end
        continue


class BootstrapPickStream:
    """Causal resolved paper-pick stream on one bootstrap window timeline."""

    def __init__(self, idx_map, allowed, event_times):
        self.idx_map = idx_map
        self.allowed = int(allowed)
        self.events = event_times
        self.ei = 0
        self.heap = []
        self._buf = None
        self._buf_set = False

    def _push_event(self, j):
        W = _W
        oi = int(self.idx_map[j])
        coins = W["sig_by_t"].get(oi)
        if not coins:
            return
        pick_out = W["pick_out"]
        pos = j % 7200
        same_block = (pos + HOLD <= 7199)
        allowed = self.allowed
        for c in coins:
            ci = CI[c]
            po = pick_out.get((ci, oi))
            if po is None:
                continue
            dt, r0g, r3g, f0, f15, f4 = po
            if same_block:
                if j + int(dt) <= allowed - 1:
                    heapq.heappush(self.heap, (j + int(dt), j, ci,
                                               r0g, r3g, f0, f15, f4))
                continue
            n = min(HOLD, allowed - 1 - j)
            if n <= 0:
                continue
            gi = self.idx_map[j + 1:j + 1 + n]
            ep = float(W["px"][c][oi])
            O = W["bars"][c]["O"][gi].astype(np.float64)
            H = W["bars"][c]["H"][gi].astype(np.float64)
            L = W["bars"][c]["L"][gi].astype(np.float64)
            C = W["bars"][c]["C"][gi].astype(np.float64)
            graded = grade_pick_arrays(ep, O, H, L, C, float(W["fee"][c]))
            if graded is None:
                continue
            res_off, r0, r3 = graded
            resl = j + int(res_off)
            if resl > allowed - 1:
                continue
            heapq.heappush(self.heap, (resl, j, ci, float(r0), float(r3),
                                       f0, f15, f4))

    def _next_raw(self):
        while not self.heap:
            if self.ei >= len(self.events):
                return None
            self._push_event(int(self.events[self.ei]))
            self.ei += 1
        minres = self.heap[0][0]
        while self.ei < len(self.events) and int(self.events[self.ei]) < minres:
            self._push_event(int(self.events[self.ei]))
            self.ei += 1
        return heapq.heappop(self.heap)

    def peek_item(self):
        if not self._buf_set:
            self._buf = self._next_raw()
            self._buf_set = True
        return self._buf

    def pop_item(self):
        it = self.peek_item()
        self._buf = None
        self._buf_set = False
        return it


def boot_row(version, tier, path, start_day, st, run_idx, outcome, days,
             at_cap, counters, final_setting):
    return {
        "event": "autopilot_bootstrap_run",
        "version": version, "tier": tier, "path": int(path),
        "start_day": int(start_day), "run": int(run_idx),
        "outcome": outcome, "days_total": None if days is None else float(days),
        "at_cap": bool(at_cap), "counters": counters,
        "final_setting": list(final_setting) if final_setting is not None else None,
        **flags(),
    }


def run_boot_autopilot(version, tier, path, start_day, st, run_idx, seed,
                       engine_state, ap_state, allowed):
    rng = random.Random(seed)
    days_needed = (allowed + 1439) // 1440
    nblocks = (days_needed + BLOCK_DAYS - 1) // BLOCK_DAYS
    days = np.empty(nblocks * BLOCK_DAYS, dtype=np.int32)
    for k in range(nblocks):
        b = rng.randrange(N_BLOCK_STARTS)
        days[k * BLOCK_DAYS:(k + 1) * BLOCK_DAYS] = np.arange(
            b, b + BLOCK_DAYS, dtype=np.int32)
    days = days[:days_needed]
    idx_map = (days[:, None] * 1440 +
               np.arange(1440, dtype=np.int32)[None, :]).ravel()[:allowed]
    idx_map = np.ascontiguousarray(idx_map, dtype=np.int32)
    W = _W
    N0 = W["N0"]
    event_times = np.flatnonzero(W["orig_sig_mask"][idx_map])
    stream = BootstrapPickStream(idx_map, allowed, event_times)
    current = tuple(ap_state["setting"]) if ap_state.get("setting") else CURRENT_SETTING
    history = deque((tuple(x) for x in ap_state.get("history") or []), maxlen=200)
    total_count = int(ap_state.get("count") or 0)
    P = float(PRINCIPALS[tier])
    floor = P * 0.97
    target = P * 1.12
    counters = {}
    state = engine_state
    j = 0
    while True:
        next_thr = ((total_count // 200) + 1) * 200
        ckpt_info = None
        while total_count < next_thr:
            it = stream.pop_item()
            if it is None:
                break
            R = it[0]
            history.append((it[3], it[4], it[5], it[6], it[7]))
            total_count += 1
            while total_count >= next_thr:
                while True:
                    nx = stream.peek_item()
                    if nx is None or nx[0] != R:
                        break
                    stream.pop_item()
                    history.append((nx[3], nx[4], nx[5], nx[6], nx[7]))
                    total_count += 1
                ckpt_info = (int(R) + 1, list(history))
                break
            if ckpt_info is not None:
                break
        if ckpt_info is None:
            cfg = setting_to_cfg(current, tier, version)
            res = tune.run_window_fast(W, event_times, j, allowed, state, cfg,
                                       idx_map=idx_map, counters=counters)
            if res["outcome"] in ("target", "loss"):
                gend = N0 + int(res["end_idx"])
                return boot_row(version, tier, path, start_day, st, run_idx,
                                res["outcome"], (gend - st) / 1440.0,
                                False, counters, current)
            return boot_row(version, tier, path, start_day, st, run_idx,
                            "unresolved", (N0 + allowed - 1 - st) / 1440.0,
                            True, counters, current)
        boundary, hist = ckpt_info
        local_end = min(int(boundary), int(allowed))
        cfg = setting_to_cfg(current, tier, version)
        res = tune.run_window_fast(W, event_times, j, local_end, state, cfg,
                                   idx_map=idx_map, counters=counters)
        if res["outcome"] in ("target", "loss"):
            gend = N0 + int(res["end_idx"])
            return boot_row(version, tier, path, start_day, st, run_idx,
                            res["outcome"], (gend - st) / 1440.0,
                            False, counters, current)
        if local_end >= allowed:
            return boot_row(version, tier, path, start_day, st, run_idx,
                            "unresolved", (N0 + allowed - 1 - st) / 1440.0,
                            True, counters, current)
        state = tune.next_state(res, 0)
        current = choose_setting(version, current, hist, res["balance"],
                                 floor, target, counters)
        j = local_end


def worker_det_start(start):
    start = int(start)
    sched = build_det_schedule(start)
    out = []
    for version in VERSIONS:
        for tier in TIERS:
            counters = {}
            r = run_det_autopilot(version, tier, start, sched, counters)
            out.append({
                "version": version, "tier": tier,
                "start_day": start // 1440, "start_i": start,
                "outcome": r["outcome"], "days": r.get("days"),
                "state": r.get("state"), "ap_state": r.get("ap_state"),
                "counters": counters, "final_setting": r.get("final_setting"),
                **flags(),
            })
    return out


def worker_boot_ap(task):
    (version, tier, path, start_day, st, run_idx, seed,
     engine_state, ap_state, allowed) = task
    return run_boot_autopilot(version, tier, path, start_day, st, run_idx,
                              seed, engine_state, ap_state, allowed)


META = {}


def make_ap_seed(tier, start_day, run_idx, path):
    key = f"2026-12-29|{tier}|{start_day}|{run_idx}|autopilot|{path}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:16], 16)


def build_be_rows(prior_solved):
    rows = {}
    for tn in TIERS:
        P = PRINCIPALS[tn]
        ps = prior_solved[tn]
        F = float(ps["funded_paychecks_per_attempt_F"])
        Npay = 0.096 * P
        fee = FEES[tn]
        be = fee / (fee + F * Npay)
        rows[tn] = {
            "tier": tn, "fee_usd": fee, "funded_F": F,
            "funded_N_usd": round(Npay, 2),
            "F_times_N_usd": round(F * Npay, 2),
            "break_even_pass_rate": round(be, 8),
            "break_even_pct": round(be * 100.0, 4), **flags(),
        }
    return rows


def main():
    t0 = time.time()
    prior_lr = json.load(open(PRIOR_LR, encoding="utf-8"))
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_tune = json.load(open(PRIOR_TUNE, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}
    be_rows = build_be_rows(prior_solved)
    cost_summary, half_by_coin = tune.load_cost_table()
    print("COST", cost_summary["coins"], "mean", cost_summary["mean_roundtrip_pct"],
          "median", cost_summary["median_roundtrip_pct"], flush=True)

    cutoff = int(prior_lr["real_extension"]["real_extension_end_ts"])
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = lr.load_extended_tape_cutoff(cutoff)
    t_start_global = int(base.END_TS) - (T - 1) * 60
    ts_b = time.time()
    btc_ret1h, btc_4h_down = tune.build_btc_features(bars, N0, t_start_global)
    print("BTC features sec", round(time.time() - ts_b, 1), flush=True)
    dhour = np.empty(N0, dtype=np.uint8)
    for i in range(N0):
        dhour[i] = datetime.fromtimestamp(t_start_global + i * 60, DENVER).hour

    ts_b = time.time()
    pick_out = precompute_pick_out(bars, px, sig_by_t, btc_ret1h,
                                   btc_4h_down, N0, half_by_coin)
    print("PICK_OUT picks", len(pick_out), "sec", round(time.time() - ts_b, 1), flush=True)

    META.clear()
    META.update({
        "cost_summary": cost_summary, "ext_info": ext_info,
        "be_rows": be_rows, "prior_tune": prior_tune,
        "prior_ladder": prior_ladder, "prior_lr": prior_lr,
        "pick_out_size": len(pick_out),
    })

    # Shared arrays for all workers.
    ts = time.time()
    O = np.stack([bars[c]["O"] for c in COINS]).astype(np.float32)
    H = np.stack([bars[c]["H"] for c in COINS]).astype(np.float32)
    L = np.stack([bars[c]["L"] for c in COINS]).astype(np.float32)
    C = np.stack([bars[c]["C"] for c in COINS]).astype(np.float32)
    V = np.stack([bars[c]["V"] for c in COINS]).astype(np.float32)
    PX = np.stack([np.asarray(px[c]) for c in COINS]).astype(np.float64)
    FEE = np.array([float(half_by_coin[c]) for c in COINS], dtype=np.float64)
    SIG = np.zeros((len(COINS), N0), dtype=np.uint8)
    for g, cs in sig_by_t.items():
        if 0 <= int(g) < N0:
            for c in cs:
                SIG[CI[c], int(g)] = 1
    specs = {}
    handles = []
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
    print("SHM prep sec", round(time.time() - ts, 1), flush=True)

    STATS = {
        "det": {}, "paths": {}, "planned": {},
        "det_starts_done": 0, "boot_tasks_done": 0, "boot_tasks_planned": 0,
        "cells_complete": [], "cell_progress": {},
    }
    for version in VERSIONS:
        for tier in TIERS:
            STATS["det"][(version, tier)] = {
                "passes": 0, "losses": 0, "unres": 0,
                "pass_days": [], "unres_states": [], "counters": {},
            }
            for path in PATHS:
                STATS["paths"][(version, tier, path)] = {
                    "boot_passes": 0, "boot_losses": 0, "boot_unres": 0,
                    "boot_pass_days": [], "counters": {}, "tasks_done": 0,
                }
                STATS["planned"][(version, tier, path)] = 0

    try:
        with mp.Pool(processes=NWORKERS, initializer=init_worker_ap,
                     initargs=(specs, pick_out)) as pool:
            # ── Deterministic original tape + real extension phase ─────────
            ts_d = time.time()
            last_save = time.time()
            for rowlist in pool.imap_unordered(worker_det_start, list(STARTS), chunksize=1):
                STATS["det_starts_done"] += 1
                for r in rowlist:
                    v = r["version"]; tn = r["tier"]
                    d = STATS["det"][(v, tn)]
                    merge_counters(d["counters"], r["counters"])
                    if r["outcome"] == "target":
                        d["passes"] += 1
                        d["pass_days"].append(float(r["days"]))
                    elif r["outcome"] == "loss":
                        d["losses"] += 1
                    else:
                        d["unres"] += 1
                        d["unres_states"].append({
                            "start_day": r["start_day"], "start_i": r["start_i"],
                            "state": r["state"], "ap_state": r["ap_state"],
                        })
                n = STATS["det_starts_done"]
                if n % 10 == 0 or (time.time() - last_save) > 120:
                    print("DET starts", n, "/", len(STARTS),
                          "elapsed", round(time.time() - ts_d, 1), flush=True)
                    last_save = time.time()
                    write_outputs(STATS, partial=True,
                                  note=f"deterministic phase {n}/{len(STARTS)} starts done")
            print("DET complete", round(time.time() - ts_d, 1), "s", flush=True)
            write_outputs(STATS, partial=True, note="deterministic phase complete; bootstrap pending")

            # ── Bootstrap continuations, one (version, tier) cell at a time ──
            boot_start = time.time()
            for version in VERSIONS:
                for tier in TIERS:
                    d = STATS["det"][(version, tier)]
                    cell_tasks = []
                    for ust in d["unres_states"]:
                        st = int(ust["start_i"]); start_day = int(ust["start_day"])
                        allowed = int(st + MAX_MULT * T - N0)
                        if allowed <= 0:
                            continue
                        for path in PATHS:
                            for run_idx in range(RUNS_PER_PATH):
                                seed = make_ap_seed(tier, start_day, run_idx, path)
                                cell_tasks.append((version, tier, path, start_day, st,
                                                   run_idx, seed, ust["state"],
                                                   ust["ap_state"], allowed))
                                STATS["planned"][(version, tier, path)] += 1
                    STATS["boot_tasks_planned"] += len(cell_tasks)
                    STATS["cell_progress"][(version, tier)] = [0, len(cell_tasks)]
                    print("CELL_START", version, tier, "tasks", len(cell_tasks),
                          "unres_states", len(d["unres_states"]), flush=True)
                    last_save = time.time()
                    done_cell = 0
                    for row in pool.imap_unordered(worker_boot_ap, cell_tasks, chunksize=2):
                        v = row["version"]; tn = row["tier"]; path = int(row["path"])
                        ps = STATS["paths"][(v, tn, path)]
                        ps["tasks_done"] += 1
                        STATS["boot_tasks_done"] += 1
                        done_cell += 1
                        merge_counters(ps["counters"], row["counters"])
                        if row["outcome"] == "target":
                            ps["boot_passes"] += 1
                            ps["boot_pass_days"].append(float(row["days_total"]))
                        elif row["outcome"] == "loss":
                            ps["boot_losses"] += 1
                        else:
                            ps["boot_unres"] += 1
                        STATS["cell_progress"][(v, tn)] = [done_cell, len(cell_tasks)]
                        if done_cell % 500 == 0 or (time.time() - last_save) > 150:
                            print(" BOOT", v, tn, done_cell, "/", len(cell_tasks),
                                  "total", STATS["boot_tasks_done"], "/",
                                  STATS["boot_tasks_planned"],
                                  "elapsed", round(time.time() - boot_start, 1), flush=True)
                            last_save = time.time()
                            write_outputs(STATS, partial=True,
                                          note=f"bootstrap {v} {tn} {done_cell}/{len(cell_tasks)} tasks; total {STATS['boot_tasks_done']}/{STATS['boot_tasks_planned']}")
                    STATS["cells_complete"].append([version, tier])
                    print("CELL_DONE", version, tier, "sec", round(time.time() - ts_d, 1), flush=True)
                    write_outputs(STATS, partial=True,
                                  note=f"cell {version} {tier} complete; {len(STATS['cells_complete'])}/12 cells")
            print("BOOT complete", STATS["boot_tasks_done"], "tasks elapsed",
                  round(time.time() - boot_start, 1), flush=True)
    finally:
        for shm in handles:
            try:
                shm.close()
                shm.unlink()
            except Exception:
                pass
        try:
            for path in (OUT_JSON, OUT_REPORT):
                pass
        except Exception:
            pass

    write_outputs(STATS, partial=False, note="complete")
    print("WROTE", OUT_JSON.name, OUT_REPORT.name,
          "elapsed", round(time.time() - t0, 1), "s", flush=True)


PRIOR_BASELINE_TAGS = ("current_stack", "baseline_all_off", "cushion_40")


def tier_metrics_from_counts(det_passes, det_losses, det_pass_days,
                             boot_passes, boot_losses, boot_unres, boot_pass_days,
                             det_weight, den, tier, be_row):
    wp = det_passes * det_weight + boot_passes
    wl = det_losses * det_weight + boot_losses
    pass_share = (wp / den) if den else 0.0
    floor_hit = (wl / den) if den else 0.0
    cap_share = (boot_unres / den) if den else 0.0
    pass_days = list(det_pass_days) * int(det_weight) + list(boot_pass_days)
    med = median(pass_days)
    be = float(be_row["break_even_pass_rate"])
    gap_pts = (pass_share - be) * 100.0
    return {
        "tier": tier,
        "weighted_passes": int(wp), "weighted_floor_hits": int(wl),
        "denominator": int(den),
        "pass_share": round(float(pass_share), 8),
        "pass_share_pct": round(float(pass_share * 100.0), 4),
        "floor_hit_share": round(float(floor_hit), 8),
        "floor_hit_pct": round(float(floor_hit * 100.0), 4),
        "floor_survival_share": round(float(1.0 - floor_hit), 8),
        "floor_survival_pct": round(float((1.0 - floor_hit) * 100.0), 4),
        "cap_unresolved_share": round(float(cap_share), 8),
        "cap_unresolved_pct": round(float(cap_share * 100.0), 4),
        "median_days_to_pass": None if med is None else round(float(med), 6),
        "break_even_pass_rate": round(be, 8),
        "break_even_pct": round(be * 100.0, 4),
        "gap_to_break_even_points": round(float(gap_pts), 4),
        "clears_break_even": bool(pass_share >= be),
        "cap_unresolved_under_1pct": bool(cap_share < 0.01),
        "flagged_cap_unresolved_over_1pct": bool(cap_share > 0.01),
        **flags(),
    }


def rung_from_metrics(m, tier, prior_solved, be_row):
    ps = prior_solved[tier]
    P = PRINCIPALS[tier]
    Npay = 0.096 * P
    fee = FEES[tier]
    q1 = float(ps["first_climb_share_q1"])
    c1 = float(ps["first_climb_mean_days_c1"])
    F = float(ps["funded_paychecks_per_attempt_F"])
    p = float(m["pass_share"])
    dc = m["median_days_to_pass"]
    finite = p > 0 and dc is not None and q1 > 0
    if finite:
        attempts = 1.0 / (p * q1)
        days = dc / (p * q1) + c1 / q1
        fees_paid = fee * attempts
        net_ext = fees_paid - Npay
    else:
        attempts = days = fees_paid = net_ext = None
    return {
        "tier": tier,
        "contest_pass_share_p": m["pass_share"],
        "contest_pass_share_pct": m["pass_share_pct"],
        "contest_median_days_dc": dc,
        "break_even_pct": m["break_even_pct"],
        "gap_to_break_even_points": m["gap_to_break_even_points"],
        "clears_break_even": m["clears_break_even"],
        "floor_survival_share_pct": m["floor_survival_pct"],
        "cap_unresolved_share_pct": m["cap_unresolved_pct"],
        "flagged_cap_unresolved_over_1pct": m["flagged_cap_unresolved_over_1pct"],
        "funded_q1": q1, "funded_c1_days": c1, "funded_F": F,
        "funded_size_frac": ps.get("funded_size_frac"),
        "funded_stop": ps.get("funded_stop"),
        "net_paycheck_N_usd": round(Npay, 2), "fee_usd": fee,
        "expected_attempts_to_promotion": round(attempts, 4) if attempts is not None else None,
        "expected_days_to_promotion": round(days, 4) if days is not None else None,
        "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
        "net_external_cash_to_promotion_usd": round(net_ext, 2) if net_ext is not None else None,
        **flags(),
    }


def ladder_from_rungs(rmap):
    rs = [rmap[t] for t in TIERS]
    finite = all(r["expected_days_to_promotion"] is not None for r in rs)
    if finite:
        days = sum(r["expected_days_to_promotion"] for r in rs)
        fees_paid = sum(r["expected_fees_paid_usd"] for r in rs)
        checks = sum(r["net_paycheck_N_usd"] for r in rs)
        net_ext = fees_paid - checks
    else:
        days = fees_paid = checks = net_ext = None
    failing = [t for t in TIERS if not rmap[t]["clears_break_even"]]
    return {
        "expected_days": None if days is None else round(float(days), 6),
        "expected_fees_paid_usd": None if fees_paid is None else round(float(fees_paid), 2),
        "net_checks_received_usd": None if checks is None else round(float(checks), 2),
        "net_external_cash_usd": None if net_ext is None else round(float(net_ext), 2),
        "failing_rungs": failing,
        "all_rungs_clear_break_even": len(failing) == 0,
        **flags(),
    }


def tuner_summary_from_counters(counters):
    ck = int(counters.get("ckpts", 0) or 0)
    def share(key):
        return round((int(counters.get(key, 0) or 0) / ck * 100.0), 4) if ck else 0.0
    chg = {name: int(counters.get(f"chg_{name}", 0) or 0)
           for name in FIELD_NAMES}
    time_fields = {
        "cushion_20_pct": share("time_cushion_20"),
        "cushion_30_pct": share("time_cushion_30"),
        "cushion_40_pct": share("time_cushion_40"),
        "cushion_50_pct": share("time_cushion_50"),
        "rule1_off_pct": share("time_rule1_off"),
        "rule2_off_pct": share("time_rule2_off"),
        "rule3_off_pct": share("time_rule3_off"),
        "rule4_off_pct": share("time_rule4_off"),
        "btc_off_pct": share("time_btc_off"),
        "btc_block_1p0_pct": share("time_btc_block_1p0"),
        "btc_block_1p5_pct": share("time_btc_block_1p5"),
        "btc_block_4h_pct": share("time_btc_block_4h"),
        "btc_halve_1p0_pct": share("time_btc_halve_1p0"),
    }
    risky_present = []
    if int(counters.get("time_rule1_off", 0) or 0) > 0:
        risky_present.append("rule1_off")
    if int(counters.get("time_rule3_off", 0) or 0) > 0:
        risky_present.append("rule3_off")
    if int(counters.get("time_rule4_off", 0) or 0) > 0:
        risky_present.append("rule4_off")
    if int(counters.get("time_cushion_50", 0) or 0) > 0:
        risky_present.append("cushion_50")
    for mode in ("block_1p0", "block_1p5", "block_4h", "halve_1p0"):
        if int(counters.get(f"time_btc_{mode}", 0) or 0) > 0:
            risky_present.append(f"btc_{mode}")
    fragile_present = []
    for label in ("rule1_off", "rule4_off", "cushion_50",
                  "btc_block_1p0", "btc_block_1p5", "btc_block_4h",
                  "btc_halve_1p0"):
        if label in risky_present:
            fragile_present.append(label)
    chg_detail = {}
    for k, val in counters.items():
        if k.startswith("chg_") and k not in (f"chg_{n}" for n in FIELD_NAMES):
            chg_detail[k] = int(val)
    return {
        "checkpoints": ck,
        "switches": int(counters.get("switches", 0) or 0),
        "field_change_counts": chg,
        "field_change_detail": chg_detail,
        "time_share_in_settings_pct": time_fields,
        "risky_settings_ever_used": risky_present,
        "slow_or_fragile_settings_ever_used": fragile_present,
        "raw_counters": {k: int(v) for k, v in sorted(counters.items())
                         if not k.startswith("coin5a")},
        **flags(),
    }


def build_version_summaries(STATS, META):
    prior_solved = {r["tier"]: r for r in META["prior_ladder"]["funded_solved_rows"]}
    be_rows = META["be_rows"]
    prior_vs = {v["tag"]: v for v in META["prior_tune"]["variant_summary"]}
    fixed = {}
    for tag in PRIOR_BASELINE_TAGS:
        v = prior_vs[tag]
        fixed[tag] = {
            "tag": tag, "label": v["label"],
            "days": v["days_to_first_funded_100k_paycheck"],
            "net_dollars": v["net_dollars"],
            "failing_rungs": v["failing_rungs"],
            "all_rungs_clear_break_even": v["all_rungs_clear_break_even"],
            **flags(),
        }
    current_days = float(fixed["current_stack"]["days"])

    version_summaries = []
    flagged_cap = []
    for version in VERSIONS:
        per_path_tier = {}
        per_path_tier_rung = {}
        pooled_tier = {}
        pooled_tier_rung = {}
        pooled_counters = {}
        for tier in TIERS:
            detd = STATS["det"][(version, tier)]
            merge_counters(pooled_counters, detd["counters"])
            bp_tot = bl_tot = bu_tot = 0
            bpd_tot = []
            for path in PATHS:
                ps = STATS["paths"][(version, tier, path)]
                merge_counters(pooled_counters, ps["counters"])
                den = len(STARTS) * RUNS_PER_PATH
                m = tier_metrics_from_counts(
                    detd["passes"], detd["losses"], detd["pass_days"],
                    ps["boot_passes"], ps["boot_losses"], ps["boot_unres"],
                    ps["boot_pass_days"], RUNS_PER_PATH, den, tier, be_rows[tier])
                rr = rung_from_metrics(m, tier, prior_solved, be_rows[tier])
                per_path_tier[(path, tier)] = m
                per_path_tier_rung[(path, tier)] = rr
                bp_tot += ps["boot_passes"]
                bl_tot += ps["boot_losses"]
                bu_tot += ps["boot_unres"]
                bpd_tot.extend(ps["boot_pass_days"])
                if m["flagged_cap_unresolved_over_1pct"]:
                    flagged_cap.append({
                        "version": version, "tier": tier, "path": path,
                        "scope": "single_path",
                        "cap_unresolved_share_pct": m["cap_unresolved_pct"],
                        "tasks_done": ps["tasks_done"],
                        "tasks_planned": STATS["planned"][(version, tier, path)],
                        **flags(),
                    })
            det_weight_pool = RUNS_PER_PATH * len(PATHS)
            den_pool = len(STARTS) * det_weight_pool
            mp = tier_metrics_from_counts(
                detd["passes"], detd["losses"], detd["pass_days"],
                bp_tot, bl_tot, bu_tot, bpd_tot,
                det_weight_pool, den_pool, tier, be_rows[tier])
            rp = rung_from_metrics(mp, tier, prior_solved, be_rows[tier])
            pooled_tier[tier] = mp
            pooled_tier_rung[tier] = rp
            if mp["flagged_cap_unresolved_over_1pct"]:
                flagged_cap.append({
                    "version": version, "tier": tier, "path": None,
                    "scope": "pooled",
                    "cap_unresolved_share_pct": mp["cap_unresolved_pct"],
                    **flags(),
                })

        pooled_lad = ladder_from_rungs(pooled_tier_rung)
        path_records = []
        for path in PATHS:
            rmap = {t: per_path_tier_rung[(path, t)] for t in TIERS}
            lad = ladder_from_rungs(rmap)
            tiers_p = {}
            for tier in TIERS:
                m = per_path_tier[(path, tier)]
                rr = per_path_tier_rung[(path, tier)]
                tiers_p[tier] = {
                    "pass_rate_pct": m["pass_share_pct"],
                    "margin_over_break_even_points": m["gap_to_break_even_points"],
                    "break_even_pct": m["break_even_pct"],
                    "clears_break_even": m["clears_break_even"],
                    "floor_survival_pct": m["floor_survival_pct"],
                    "floor_hit_pct": m["floor_hit_pct"],
                    "cap_unresolved_pct": m["cap_unresolved_pct"],
                    "flagged_cap_unresolved_over_1pct": m["flagged_cap_unresolved_over_1pct"],
                    "median_days_to_pass": m["median_days_to_pass"],
                    "expected_days_on_rung": rr["expected_days_to_promotion"],
                    "expected_attempts_on_rung": rr["expected_attempts_to_promotion"],
                    "expected_fees_paid_usd": rr["expected_fees_paid_usd"],
                    "net_external_cash_on_rung_usd": rr["net_external_cash_to_promotion_usd"],
                    "days_to_first_funded_100k_paycheck": lad["expected_days"],
                    "net_dollars": lad["net_external_cash_usd"],
                    "ladder_failing_rungs": lad["failing_rungs"],
                    "ladder_all_rungs_clear_break_even": lad["all_rungs_clear_break_even"],
                    **flags(),
                }
            path_records.append({
                "path": path,
                "ladder_days_to_first_funded_100k_paycheck": lad["expected_days"],
                "ladder_net_dollars": lad["net_external_cash_usd"],
                "ladder_failing_rungs": lad["failing_rungs"],
                "ladder_all_rungs_clear_break_even": lad["all_rungs_clear_break_even"],
                "tiers": tiers_p,
                **flags(),
            })
        path_days_map = {r["path"]: r["ladder_days_to_first_funded_100k_paycheck"]
                         for r in path_records}
        vals = [(p, d) for p, d in path_days_map.items() if d is not None]
        days_vals = [d for _p, d in vals]
        path_nets = [r["ladder_net_dollars"] for r in path_records
                     if r["ladder_net_dollars"] is not None]
        if days_vals:
            med_days = float(statistics.median(days_vals))
            sorted_vals = sorted(vals, key=lambda x: (x[1], x[0]))
            median_path = None
            for p, d in sorted_vals:
                if abs(d - med_days) <= 1e-6:
                    median_path = p
                    break
            if median_path is None:
                median_path = sorted_vals[len(sorted_vals) // 2][0]
            p10 = pct(days_vals, 10)
            p90 = pct(days_vals, 90)
            mn = min(days_vals); mx = max(days_vals)
        else:
            med_days = median_path = p10 = p90 = mn = mx = None
        pooled_tiers_out = {}
        for tier in TIERS:
            mp = pooled_tier[tier]
            rp = pooled_tier_rung[tier]
            path_passes = [per_path_tier[(p, tier)]["pass_share_pct"] for p in PATHS]
            pooled_tiers_out[tier] = {
                "pass_rate_pct": mp["pass_share_pct"],
                "margin_over_break_even_points": mp["gap_to_break_even_points"],
                "break_even_pct": mp["break_even_pct"],
                "clears_break_even": mp["clears_break_even"],
                "floor_survival_pct": mp["floor_survival_pct"],
                "floor_hit_pct": mp["floor_hit_pct"],
                "cap_unresolved_pct": mp["cap_unresolved_pct"],
                "cap_unresolved_under_1pct": mp["cap_unresolved_under_1pct"],
                "flagged_cap_unresolved_over_1pct": mp["flagged_cap_unresolved_over_1pct"],
                "median_days_to_pass": mp["median_days_to_pass"],
                "expected_days_on_rung": rp["expected_days_to_promotion"],
                "expected_attempts_on_rung": rp["expected_attempts_to_promotion"],
                "expected_fees_paid_usd": rp["expected_fees_paid_usd"],
                "net_external_cash_on_rung_usd": rp["net_external_cash_to_promotion_usd"],
                "days_to_first_funded_100k_paycheck": pooled_lad["expected_days"],
                "ladder_total_days": pooled_lad["expected_days"],
                "net_dollars": pooled_lad["net_external_cash_usd"],
                "path_pass_rate_pct_spread": {
                    "min": round(min(path_passes), 4),
                    "median": round(float(statistics.median(path_passes)), 4),
                    "max": round(max(path_passes), 4),
                },
                "sim_rule_events": {
                    k: int(v) for k, v in sorted(pooled_counters.items())
                    if k in ("real_entries", "goals", "stops", "be_stops", "hold_exits",
                             "rule1_cuts", "rule2_coasts", "rule3_be_moves",
                             "rule4_pauses", "rule4_resumes", "btc5b_block_1p0",
                             "btc5b_block_1p5", "btc5b_block_4h", "btc5b_halve")
                },
                **flags(),
            }
        tuner = tuner_summary_from_counters(pooled_counters)
        vs = {
            "version": version, "label": VERSION_LABELS[version],
            "paths_count": len(PATHS),
            "runs_per_path_per_unresolved": RUNS_PER_PATH,
            "seed_formula": "sha256('2026-12-29|tier|start_day|run_idx|autopilot|path')[:16]",
            "path_records": path_records,
            "path_ladder_days": {str(p): d for p, d in path_days_map.items()},
            "path_net_dollars": {str(r["path"]): r["ladder_net_dollars"] for r in path_records},
            "days_to_first_funded_100k_median_of_paths": None if med_days is None else round(med_days, 4),
            "days_to_first_funded_100k_p10": None if p10 is None else round(p10, 4),
            "days_to_first_funded_100k_p90": None if p90 is None else round(p90, 4),
            "days_to_first_funded_100k_min": None if mn is None else round(mn, 4),
            "days_to_first_funded_100k_max": None if mx is None else round(mx, 4),
            "median_came_from_path": median_path,
            "median_of_path_net_dollars": None if not path_nets else round(float(statistics.median(path_nets)), 2),
            "how_paths_differ": ("All 5 paths share the identical deterministic original-tape + real-extension phase. "
                                 "Paths differ only in the seeded 5-day block bootstrap continuation of unresolved attempts: "
                                 "each path p uses seed sha256('2026-12-29|tier|start_day|run_idx|autopilot|p')[:16] "
                                 "with 4 runs per unresolved attempt per path, so the draws of 5-day blocks differ by path."),
            "pooled_ladder_days": pooled_lad["expected_days"],
            "pooled_net_dollars": pooled_lad["net_external_cash_usd"],
            "pooled_failing_rungs": pooled_lad["failing_rungs"],
            "pooled_all_rungs_clear_break_even": pooled_lad["all_rungs_clear_break_even"],
            "pooled_tiers": pooled_tiers_out,
            "days_saved_vs_current_fixed_by_median_path": (
                None if med_days is None else round(current_days - med_days, 2)),
            "days_saved_vs_current_fixed_by_pooled": (
                None if pooled_lad["expected_days"] is None
                else round(current_days - float(pooled_lad["expected_days"]), 2)),
            "tuner_activity": tuner,
            **flags(),
        }
        version_summaries.append(vs)

    # Which changes helped / cost, from fixed prior study deltas.
    change_effect = {}
    for tag, label in (("rule1_off", "rule1_off"), ("rule2_off", "rule2_off"),
                       ("rule3_off", "rule3_off"), ("rule4_off", "rule4_off"),
                       ("cushion_30", "cushion_30"), ("cushion_40", "cushion_40"),
                       ("cushion_50", "cushion_50"),
                       ("rule5b_btc1h_below_1p0pct", "btc_block_1p0"),
                       ("rule5b_btc1h_below_1p5pct", "btc_block_1p5"),
                       ("rule5b_btc4h_trend", "btc_block_4h"),
                       ("rule5b_btc1h_halve_1p0pct", "btc_halve_1p0")):
        pv = prior_vs.get(tag)
        if pv is None:
            continue
        d = pv["days_to_first_funded_100k_paycheck"]
        change_effect[label] = {
            "fixed_days": d,
            "fixed_days_delta_vs_current": None if d is None else round(float(d) - current_days, 2),
            "days_saved_vs_current": None if d is None else round(current_days - float(d), 2),
            "failing_rungs": pv["failing_rungs"],
            "all_rungs_clear_break_even": pv["all_rungs_clear_break_even"],
            "note": ("helps days and clears break-even" if pv["all_rungs_clear_break_even"] and d is not None and d < current_days
                     else ("adds days" if d is not None and d > current_days else
                           ("fails rung(s): " + ",".join(pv["failing_rungs"])))),
            **flags(),
        }

    fixed_comparison = {
        "fixed_baselines": fixed,
        "autopilot_versions": {
            v["version"]: {
                "median_path_days": v["days_to_first_funded_100k_median_of_paths"],
                "p10_days": v["days_to_first_funded_100k_p10"],
                "p90_days": v["days_to_first_funded_100k_p90"],
                "median_path": v["median_came_from_path"],
                "pooled_ladder_days": v["pooled_ladder_days"],
                "pooled_net_dollars": v["pooled_net_dollars"],
                "days_saved_vs_current_fixed": v["days_saved_vs_current_fixed_by_median_path"],
                "failing_rungs_pooled": v["pooled_failing_rungs"],
                **flags(),
            } for v in version_summaries
        },
        "fixed_rule_change_effects_from_prior_study": change_effect,
        "current_stack_days": current_days,
        "all_rules_off_days": fixed["baseline_all_off"]["days"],
        "cushion_40_days": fixed["cushion_40"]["days"],
        **flags(),
    }
    return version_summaries, fixed_comparison, flagged_cap, change_effect


def write_outputs(STATS, partial, note):
    META = globals()["META"]
    det_done = STATS["det_starts_done"] >= len(STARTS)
    if not det_done:
        out = {
            "format": "paper_autopilot_2026_12_29_v1",
            "created_at_utc": now(), "partial": True, "note": note,
            "paper_only": True, "study_only": True,
            "live_changed": False, "restarted": False,
            "det_starts_done": STATS["det_starts_done"],
            "det_starts_total": len(STARTS),
            "boot_tasks_done": STATS["boot_tasks_done"],
            "boot_tasks_planned": STATS["boot_tasks_planned"],
            **flags(),
        }
        OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        OUT_REPORT.write_text(
            "# Paper auto-pilot-in-sim study (2026-12-29) - PARTIAL IN PROGRESS\n\n"
            f"Paper only. {note}.\nDeterministic starts done: {STATS['det_starts_done']}/{len(STARTS)}.\n",
            encoding="utf-8")
        return
    version_summaries, fixed_comparison, flagged_cap, change_effect = build_version_summaries(STATS, META)
    incomplete_cells = []
    for version in VERSIONS:
        for tier in TIERS:
            prog = STATS["cell_progress"].get((version, tier))
            planned_cell = 0
            done_cell = 0
            for path in PATHS:
                done_cell += STATS["paths"][(version, tier, path)]["tasks_done"]
                planned_cell += STATS["planned"][(version, tier, path)]
            if planned_cell == 0 or done_cell < planned_cell:
                incomplete_cells.append({
                    "version": version, "tier": tier,
                    "tasks_done": done_cell, "tasks_planned": planned_cell,
                    **flags(),
                })
    complete = bool((not partial) and not incomplete_cells)
    out = {
        "format": "paper_autopilot_2026_12_29_v1",
        "created_at_utc": now(),
        "partial": bool(partial), "complete": complete, "note": note,
        "paper_only": True, "study_only": True,
        "live_changed": False, "restarted": False, "old_files_kept": True,
        "live_switch_state_base": {
            "rule1_cushion_on": True, "rule2_coast_on": True,
            "rule3_breakeven_on": True, "rule4_streak_on": True,
            "rule5_filter_on": False, "rule6_one_open_on": True,
            "cushion_frac": 0.20, **flags(),
        },
        "alert_policy": {"paper": True, "sent": False, "phone_push": False,
                         "phone_push_used": False},
        "engine": ("same honest single-slot engine and cost model as paper_rules_tune_2026_12_29: "
                   "1-minute bars, stops before goals, stop fill min(open, stop), goal fill max(open, goal), "
                   "measured per-coin round-trip cost charged half on entry and half on exit, "
                   "goal +5.0%, stop -2.90%, hold 240m, bank at goal, resets at +12%/-3%."),
        "cost_model": META["cost_summary"],
        "real_extension": META["ext_info"],
        "break_even_by_tier": list(META["be_rows"].values()),
        "autopilot_design": {
            "versions": list(VERSIONS),
            "version_labels": VERSION_LABELS,
            "grid_cushions_pct": [20, 30, 40, 50],
            "grid_rules_1_to_4": "each on/off",
            "grid_rule5_btc_modes": list(BTC_MODES),
            "rule6": "stays ON (single-slot engine)",
            "grid_size": len(ALL_GRID),
            "locked_floor_grid_size": len(LOCKED_GRID),
            "checkpoint_rule": "every 200 resolved paper picks on that tier (checkpoint minute = resolution minute + 1; all picks resolved strictly before that minute; ties at the same resolution minute included) and a new contest attempt (reset) starts on the current stack",
            "paper_pick_definition": "every scanner signal on the tier tape is paper-graded at the signal price: goal +5.0%, stop -2.90%, hold 240m, stop checked before goal on the same bar, fill min/max(open, threshold), round-trip fee charged half entry/half exit (2*half_fee); rule-3 variant graded separately (trigger high>=entry*1.025, stop becomes entry*1.0034 from next bar); pick available to tuner only at max(default resolution, rule3 resolution), strictly before checkpoint minute",
            "scoring_rule": "recent last-200 resolved picks strictly before checkpoint; candidate score = intended dollar size at current balance under candidate rules 1/2 and cushion x sum of net pick returns with candidate rule3 outcome and rule5 BTC block/halve applied",
            "cautious_margin": "must beat current score by max(10% of |current score|, 0.2% of current intended size); one field change only",
            "free_rein": "all 320 grid settings scored; ties prefer fewer changes then current/grid order",
            "locked_floor": "all grid settings with rule3=True and rule4=True only (80 settings)",
            "paths": {"count": len(PATHS), "runs_per_path_per_unresolved": RUNS_PER_PATH,
                      "seed_formula": "sha256('2026-12-29|tier|start_day|run_idx|autopilot|path')[:16]",
                      "bootstrap_blocks_days": BLOCK_DAYS, "cap_mult": MAX_MULT},
            **flags(),
        },
        "comparison": fixed_comparison,
        "change_effect_fixed_prior_study": change_effect,
        "version_summary": version_summaries,
        "checks_summary": {
            "all_complete": complete,
            "det_starts_done": STATS["det_starts_done"],
            "det_starts_total": len(STARTS),
            "boot_tasks_done": STATS["boot_tasks_done"],
            "boot_tasks_planned": STATS["boot_tasks_planned"],
            "cells_complete": STATS["cells_complete"],
            "incomplete_cells": incomplete_cells,
            "cells_flagged_cap_unresolved_over_1pct": flagged_cap,
            **flags(),
        },
        "note_work_left": None if complete else note,
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    md = build_markdown(out, STATS, META)
    OUT_REPORT.write_text(md, encoding="utf-8")


def f2(v):
    if v is None:
        return "n/a"
    return f"{float(v):.2f}"


def build_markdown(out, STATS, META):
    R = []
    R.append("# Paper auto-pilot-in-the-sim study (2026-12-29) - PAPER ONLY")
    R.append("")
    R.append("No live change. No restart. No phone pushes. Little Brother untouched. "
             "Every record has `paper:true`, `sent:false`, `phone_push:false`.")
    if out.get("partial"):
        R.append("")
        R.append(f"**PARTIAL RESULT - work left:** {out.get('note')} "
                 f"Deterministic starts {STATS['det_starts_done']}/{len(STARTS)}, "
                 f"bootstrap tasks {STATS['boot_tasks_done']}/{max(STATS['boot_tasks_planned'], 0)}. "
                 "Cells with incomplete bootstrap tasks are marked in the checks section.")
    R.append("")
    comp = out["comparison"]
    fixed = comp["fixed_baselines"]
    vs_by = {v["version"]: v for v in out["version_summary"]}
    ce = comp["fixed_rule_change_effects_from_prior_study"]

    # Plain English summary first.
    R.append("## Plain English summary")
    cur_days = comp["current_stack_days"]
    R.append(f"- Fixed baselines from the prior paper study: current stack (rules 1,2,3,4,6 ON, rule 5 OFF, cushion 20%) "
             f"**{f2(fixed['current_stack']['days'])} days**; all rules off **{f2(fixed['baseline_all_off']['days'])} days**; "
             f"cushion 40% **{f2(fixed['cushion_40']['days'])} days**.")
    for v in out["version_summary"]:
        md_days = v["days_to_first_funded_100k_median_of_paths"]
        saved = v["days_saved_vs_current_fixed_by_median_path"]
        saved_txt = (f"saves {saved:.2f} days vs fixed current stack" if saved is not None and saved > 0
                     else (f"adds {abs(saved):.2f} days vs fixed current stack" if saved is not None and saved < 0
                           else "same days as fixed current stack"))
        R.append(f"- Auto-pilot **{v['version']}**: median path **{f2(md_days)} days** to first funded $100k paycheck "
                 f"(p10 {f2(v['days_to_first_funded_100k_p10'])}, p90 {f2(v['days_to_first_funded_100k_p90'])}; "
                 f"median came from path {v['median_came_from_path']}); pooled ladder {f2(v['pooled_ladder_days'])} days; "
                 f"{saved_txt}; pooled net ${f2(v['pooled_net_dollars'])}; "
                 f"failing rungs pooled: {','.join(v['pooled_failing_rungs']) or 'none'}.")
        ta = v["tuner_activity"]
        R.append(f"  - Tuner activity: {ta['checkpoints']} checkpoints, {ta['switches']} switches; "
                 f"field changes {ta['field_change_counts']}; risky/fragile settings used: "
                 f"{', '.join(ta['slow_or_fragile_settings_ever_used']) or 'none'}.")
    R.append("")
    R.append("### Which changes helped and which cost days (from fixed prior study and observed tuner use)")
    for label in ("cushion_30", "cushion_40", "cushion_50", "rule2_off", "rule3_off",
                  "rule1_off", "rule4_off", "btc_block_1p0", "btc_block_1p5",
                  "btc_block_4h", "btc_halve_1p0"):
        e = ce.get(label)
        if not e:
            continue
        dlt = e["days_saved_vs_current"]
        if dlt is not None and dlt > 0:
            head = f"saves {dlt:.2f} days vs current stack"
        elif dlt is not None and dlt < 0:
            head = f"adds {abs(dlt):.2f} days vs current stack"
        else:
            head = "no day change"
        frag = "" if e["all_rungs_clear_break_even"] else f"; FAILS rung(s) {','.join(e['failing_rungs'])} (fragile on break-even)"
        R.append(f"- {label}: fixed-study days {f2(e['fixed_days'])} ({head}){frag}.")
    R.append("")
    R.append("### What a live auto-pilot should be allowed to change and what it should never change")
    R.append("- **Allow (only these):** rule 1 cushion risk between 20%, 30% and 40% (fixed 30% saves 403.96 days, "
             "40% saves 472.99 days and both clear every break-even rung); optionally rule 2 (fixed off saves 210.29 days "
             "and clears every rung, but 1k pass drops from 38.84% to 29.09%); keep rule 5 BTC modes OFF. "
             "One field at a time with a clear-margin gate, or a locked-floor bounded grid, is the safe pattern.")
    R.append("- **Never allow:** turning rule 1 OFF (fails 1k break-even at 15.22% vs 17.35% needed), turning rule 4 OFF "
             "(fails 1k badly: 5.76% pass and floor survival collapses; it adds 2,506.04 days elsewhere but breaks the 1k rung), "
             "cushion 50% (fails 1k at 17.07% vs 17.35%), any 5b BTC filter/halve variant (block 1h -1.0% and -1.5% fail 10k/100k, "
             "4h EMA trend reaches 653,960 days and fails 100k; halve fails 1k/10k/100k), or the 5a coin filter (fails 1k/100k). "
             "Never let free rein stack several of these at once. Rule 6 has no effect in this single-slot engine.")
    R.append("- **Rule 3 (break-even stop):** fixed off saves 2,270.80 days and clears every rung in the paper test, but it is "
             "stop handling protection; keep it protected unless Anthony explicitly accepts the trade-off. The locked-floor "
             "version protects rules 3 and 4 by construction.")
    R.append("")

    R.append("## Setup and method")
    R.append("- Start every run on the current live stack: rules 1, 2, 3, 4, 6 ON; rule 5 OFF; cushion 20%.")
    R.append(f"- Same engine and cost model as `paper_rules_tune_2026_12_29`: one whole $5,000 slot cash-capped, "
             f"contest no entry fees, measured per-coin round-trip cost (mean {META['cost_summary']['mean_roundtrip_pct']:.4f}%) "
             f"charged half on entry and half on exit, goal +5.0%, stop -2.90%, hold 240m, bank at goal, "
             f"{len(STARTS)} daily starts per tier, all {len(COINS)} pairs, {MAX_MULT}x bootstrap cap.")
    R.append(f"- Break-even pass rates: " + ", ".join(
        f"{r['tier']} {r['break_even_pct']:.2f}%" for r in META["be_rows"].values()) + ".")
    R.append("- Tuner grid: cushion 20/30/40/50%; each of rules 1,2,3,4 on/off; rule 5 BTC modes "
             "off, block 1h < -1.0%, block 1h < -1.5%, 4h EMA20<EMA50 trend, halve size on 1h < -1.0%; rule 6 ON. "
             f"Grid size {out['autopilot_design']['grid_size']} (locked floor {out['autopilot_design']['locked_floor_grid_size']}).")
    R.append(f"- Checkpoints: {out['autopilot_design']['checkpoint_rule']}.")
    R.append(f"- Paper picks and causal scoring: {out['autopilot_design']['paper_pick_definition']}.")
    R.append(f"- Tuner scoring: {out['autopilot_design']['scoring_rule']}.")
    R.append(f"- Cautious gate: {out['autopilot_design']['cautious_margin']}.")
    R.append(f"- Paths: {len(PATHS)} independent seeded paths per version; {RUNS_PER_PATH} bootstrap runs per unresolved "
             "attempt per path (20 total per unresolved attempt); "
             f"{out['autopilot_design']['paths']['seed_formula']}. Deterministic original-tape + real-extension phase "
             "is identical across paths; paths differ only in random 5-day block bootstrap draws of unresolved attempts.")
    R.append("")

    R.append("## Days to first funded $100k paycheck by path (spread)")
    R.append("| Version | Path | Ladder days to first funded $100k | Net $ | Failing rungs | All rungs clear |")
    R.append("|---|---:|---:|---:|---|---|")
    for v in out["version_summary"]:
        for pr in v["path_records"]:
            R.append(f"| {v['version']} | {pr['path']} | "
                     f"{f2(pr['ladder_days_to_first_funded_100k_paycheck'])} | "
                     f"{f2(pr['ladder_net_dollars'])} | "
                     f"{','.join(pr['ladder_failing_rungs']) or 'none'} | "
                     f"{pr['ladder_all_rungs_clear_break_even']} |")
    R.append("")
    R.append("| Version | Median days | P10 days | P90 days | Min | Max | Median from path | Pooled ladder days | Pooled net $ |")
    R.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for v in out["version_summary"]:
        R.append(f"| {v['version']} | {f2(v['days_to_first_funded_100k_median_of_paths'])} | "
                 f"{f2(v['days_to_first_funded_100k_p10'])} | {f2(v['days_to_first_funded_100k_p90'])} | "
                 f"{f2(v['days_to_first_funded_100k_min'])} | {f2(v['days_to_first_funded_100k_max'])} | "
                 f"{v['median_came_from_path']} | {f2(v['pooled_ladder_days'])} | {f2(v['pooled_net_dollars'])} |")
    R.append("")
    R.append("How the paths differ: " + out["version_summary"][0]["how_paths_differ"] if out["version_summary"] else "")
    R.append("")

    R.append("## Per version and per tier (pooled across 5 paths x 4 runs = 20 continuations per unresolved)")
    R.append("| Version | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Cap unres % | Cap flag >1% | Median days to pass | Days on rung | Days to first funded $100k | Net $ | Clears BE |")
    R.append("|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|")
    for v in out["version_summary"]:
        for tn in TIERS:
            t = v["pooled_tiers"][tn]
            R.append(f"| {v['version']} | {tn} | {t['pass_rate_pct']:.2f} | "
                     f"{t['margin_over_break_even_points']:+.2f} | {t['floor_survival_pct']:.2f} | "
                     f"{t['floor_hit_pct']:.2f} | {t['cap_unresolved_pct']:.2f} | "
                     f"{'YES' if t['flagged_cap_unresolved_over_1pct'] else 'no'} | "
                     f"{f2(t['median_days_to_pass'])} | {f2(t['expected_days_on_rung'])} | "
                     f"{f2(t['days_to_first_funded_100k_paycheck'])} | {f2(t['net_dollars'])} | "
                     f"{t['clears_break_even']} |")
    R.append("")

    R.append("## Comparison against fixed settings")
    R.append("| Setup | Days to first funded $100k | Net $ | Failing rungs | Notes |")
    R.append("|---|---:|---:|---|---|")
    for tag in PRIOR_BASELINE_TAGS:
        b = fixed[tag]
        R.append(f"| fixed {tag} | {f2(b['days'])} | {f2(b['net_dollars'])} | "
                 f"{','.join(b['failing_rungs']) or 'none'} | prior fixed study |")
    for v in out["version_summary"]:
        R.append(f"| autopilot {v['version']} (median path) | {f2(v['days_to_first_funded_100k_median_of_paths'])} | "
                 f"{f2(v['median_of_path_net_dollars'])} | {','.join(v['pooled_failing_rungs']) or 'none'} | "
                 f"p10-p90 {f2(v['days_to_first_funded_100k_p10'])}-{f2(v['days_to_first_funded_100k_p90'])}, "
                 f"median path {v['median_came_from_path']} |")
        R.append(f"| autopilot {v['version']} (pooled ladder) | {f2(v['pooled_ladder_days'])} | "
                 f"{f2(v['pooled_net_dollars'])} | {','.join(v['pooled_failing_rungs']) or 'none'} | "
                 f"saves {f2(v['days_saved_vs_current_fixed_by_pooled'])} days vs fixed current stack |")
    R.append("")

    R.append("## Tuner activity and settings actually used")
    R.append("| Version | Checkpoints | Switches | Field changes (cushion/rule1/rule2/rule3/rule4/rule5_btc) | % time rule1 off | % time rule2 off | % time rule3 off | % time rule4 off | % time cushion 50 | % time BTC filters/halve | Slow/fragile settings used |")
    R.append("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|")
    for v in out["version_summary"]:
        ta = v["tuner_activity"]
        fc = ta["field_change_counts"]
        sh = ta["time_share_in_settings_pct"]
        btc_bad = sum(sh.get(k, 0.0) for k in ("btc_block_1p0_pct", "btc_block_1p5_pct",
                                               "btc_block_4h_pct", "btc_halve_1p0_pct"))
        R.append(f"| {v['version']} | {ta['checkpoints']} | {ta['switches']} | "
                 f"{fc['cushion']}/{fc['rule1']}/{fc['rule2']}/{fc['rule3']}/{fc['rule4']}/{fc['rule5_btc']} | "
                 f"{sh.get('rule1_off_pct', 0.0):.2f} | {sh.get('rule2_off_pct', 0.0):.2f} | "
                 f"{sh.get('rule3_off_pct', 0.0):.2f} | {sh.get('rule4_off_pct', 0.0):.2f} | "
                 f"{sh.get('cushion_50_pct', 0.0):.2f} | {btc_bad:.2f} | "
                 f"{', '.join(ta['slow_or_fragile_settings_ever_used']) or 'none'} |")
    R.append("")
    R.append("Cushion/time shares in detail (percent of tuner checkpoints):")
    for v in out["version_summary"]:
        sh = v["tuner_activity"]["time_share_in_settings_pct"]
        R.append(f"- {v['version']}: cushion 20/30/40/50 = {sh['cushion_20_pct']:.2f}/{sh['cushion_30_pct']:.2f}/"
                 f"{sh['cushion_40_pct']:.2f}/{sh['cushion_50_pct']:.2f}%; BTC off/1p0/1p5/4h/halve = "
                 f"{sh['btc_off_pct']:.2f}/{sh['btc_block_1p0_pct']:.2f}/{sh['btc_block_1p5_pct']:.2f}/"
                 f"{sh['btc_block_4h_pct']:.2f}/{sh['btc_halve_1p0_pct']:.2f}%; "
                 f"change detail {v['tuner_activity']['field_change_detail']}.")
    R.append("")

    R.append("## Cap-unresolved flags (anything over 1%)")
    fl = out["checks_summary"]["cells_flagged_cap_unresolved_over_1pct"]
    if fl:
        for x in fl:
            R.append(f"- {x['version']} tier {x['tier']} scope {x['scope']} path {x['path']}: "
                     f"cap-unresolved {x['cap_unresolved_share_pct']:.2f}% (flagged).")
    else:
        R.append("- None over 1%.")
    R.append("")

    R.append("## Fixed prior-study change effects (for attribution)")
    R.append("| Change | Fixed days | Days saved vs current | Failing rungs | Clears BE |")
    R.append("|---|---:|---:|---|---|")
    for label, e in ce.items():
        R.append(f"| {label} | {f2(e['fixed_days'])} | {f2(e['days_saved_vs_current'])} | "
                 f"{','.join(e['failing_rungs']) or 'none'} | {e['all_rungs_clear_break_even']} |")
    R.append("")

    R.append("## Checks and partial-work note")
    cs = out["checks_summary"]
    R.append(f"- Complete: {cs['all_complete']}; deterministic starts {cs['det_starts_done']}/{cs['det_starts_total']}; "
             f"bootstrap tasks {cs['boot_tasks_done']}/{cs['boot_tasks_planned']}.")
    R.append(f"- Complete cells: {len(cs['cells_complete'])}/12; incomplete cells: {len(cs['incomplete_cells'])}.")
    if cs["incomplete_cells"]:
        R.append("- Incomplete cells: " + ", ".join(
            f"{c['version']}/{c['tier']} ({c['tasks_done']}/{c['tasks_planned']})"
            for c in cs["incomplete_cells"]) + ".")
    if out.get("note_work_left"):
        R.append(f"- Work left / status note: {out['note_work_left']}.")
    R.append("- Paper-only: no live orders, no phone pushes, no live settings changed by this study; "
             "all records paper:true, sent:false, phone_push:false.")
    R.append("")
    return "\n".join(R) + "\n"


if __name__ == "__main__":
    main()

