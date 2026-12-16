"""Round 12 contest engine: four tiers, push entries, cushion risk, ratchets.

Tape: race_bars.npz (4 months, 13 coins, 1-minute bars from prints).
All rules are long only. Cost is 0.08% round trip charged on the notional.
"""
import json
import math
import time
from pathlib import Path

import numpy as np

import race_signals as rs

OUT = Path(__file__).resolve().parent
T = rs.T
T0 = rs.T0
COINS = rs.COINS
NI = len(COINS)
COST = 0.0008
PUSH_BUFFER = 0.0007

# stop grid: price distance from entry (loss fraction at the stop adds COST)
STOP_GRID = np.array([0.0010, 0.0018, 0.0028, 0.0040, 0.0055, 0.0075,
                      0.0100, 0.0140, 0.0190, 0.0260, 0.0360, 0.0500])

TIERS = {
    "1k": dict(start=1000.0, target=1120.0, floor=970.0, n_slots=1,
               slot=1000.0, push_usd=0.10, depth=5000.0, ratchet_unit=1.0),
    "10k": dict(start=10000.0, target=11200.0, floor=9700.0, n_slots=2,
                slot=5000.0, push_usd=0.50, depth=25000.0, ratchet_unit=10.0),
    "25k": dict(start=25000.0, target=28000.0, floor=24250.0, n_slots=5,
                slot=5000.0, push_usd=1.25, depth=25000.0, ratchet_unit=25.0),
    "100k": dict(start=100000.0, target=112000.0, floor=97000.0, n_slots=20,
                 slot=5000.0, push_usd=5.00, depth=25000.0, ratchet_unit=100.0),
}

# Ratchet ladders as (trigger multiple of start, new floor multiple of start)
RATCHETS = {
    "none": [],
    "owner": [(0.04, 0.00), (0.08, 0.06), (0.11, 0.10)],
    "tight": [(0.03, 0.00), (0.06, 0.03), (0.09, 0.06), (0.11, 0.10)],
    "loose": [(0.06, 0.00), (0.10, 0.06)],
    "step2": [(0.04, 0.00), (0.07, 0.04), (0.10, 0.07), (0.11, 0.10)],
}


class Data:
    def __init__(self):
        self.bars = self._load()
        self.avg15 = {}
        for p in COINS:
            b = self.bars[p]
            u = b["V"] * b["C"]
            cs = np.concatenate([[0.0], np.cumsum(u)])
            a = np.zeros(T)
            a[15:] = (cs[16:] - cs[1:T - 14]) / 15.0
            self.avg15[p] = a
        self.sig_cache = {}
        self.entry_cache = {}
        self.out_cache = {}

    def _load(self):
        z = np.load(OUT / "race_bars.npz")
        out = {}
        for p in COINS:
            out[p] = {k: z[f"{p}_{k}"].astype(np.float64) for k in "OHLCV"}
        return out

    def signals(self, rule):
        if rule not in self.sig_cache:
            t = time.time()
            self.sig_cache[rule] = rs.RULES[rule](self.bars)
            print(f"  signals {rule}: "
                  f"{sum(len(v) for v in self.sig_cache[rule].values())} "
                  f"({time.time()-t:.1f}s)", flush=True)
        return self.sig_cache[rule]

    def entries(self, rule):
        """Pushed, depth-passed entries per tier plus a union outcome index."""
        if rule in self.entry_cache:
            return self.entry_cache[rule]
        sigs = self.signals(rule)
        union = []
        umap = {}
        tiers = {}
        for tn, tc in TIERS.items():
            frac = tc["push_usd"] / tc["slot"] + PUSH_BUFFER
            depth = tc["depth"]
            rows = []
            for ci, coin in enumerate(COINS):
                b = self.bars[coin]
                H = b["H"]; O = b["O"]
                av = self.avg15[coin]
                for tsig, px, strength in sigs[coin]:
                    lev = px * (1.0 + frac)
                    end = min(T, tsig + 60)
                    if tsig >= end:
                        continue
                    seg = H[tsig:end]
                    hits = np.where(seg >= lev)[0]
                    if len(hits) == 0:
                        continue
                    k = tsig + int(hits[0])
                    fill = max(lev, float(O[k]))
                    if av[k] < depth:
                        continue
                    key = (ci, k, round(fill, 8))
                    uid = umap.get(key)
                    if uid is None:
                        uid = len(union)
                        umap[key] = uid
                        union.append((ci, k, fill))
                    rows.append((uid, ci, int(tsig), k, fill, float(strength)))
            rows.sort(key=lambda r: (r[3], r[1], r[0]))
            tiers[tn] = dict(
                uid=np.array([r[0] for r in rows], dtype=np.int32),
                ci=np.array([r[1] for r in rows], dtype=np.int16),
                tsig=np.array([r[2] for r in rows], dtype=np.int32),
                push=np.array([r[3] for r in rows], dtype=np.int32),
                px=np.array([r[4] for r in rows], dtype=np.float64),
                strength=np.array([r[5] for r in rows], dtype=np.float64),
            )
            print(f"  entries {rule}/{tn}: {len(rows)}", flush=True)
        res = dict(union=union, tiers=tiers)
        self.entry_cache[rule] = res
        return res

    def outcomes(self, rule, goal=None, trail=None, hold_min=4320):
        key = (rule, goal, trail, hold_min)
        if key in self.out_cache:
            return self.out_cache[key]
        t = time.time()
        ent = self.entries(rule)
        union = ent["union"]
        n = len(union)
        S = len(STOP_GRID)
        ex = np.zeros((n, S), dtype=np.int32)
        eg = np.zeros((n, S), dtype=np.float32)
        mg = np.zeros((n, S), dtype=np.float32)
        spx = STOP_GRID[:, None]
        for i, (ci, e, P) in enumerate(union):
            b = self.bars[COINS[ci]]
            t0 = e + 1
            t1 = min(T, t0 + hold_min)
            if t1 <= t0:
                ex[i, :] = min(e, T - 1)
                eg[i, :] = 0.0
                mg[i, :] = 0.0
                continue
            M = t1 - t0
            Hs = b["H"][t0:t1]
            Ls = b["L"][t0:t1]
            Os = b["O"][t0:t1]
            Cs = b["C"][t0:t1]
            stop_px = P * (1.0 - STOP_GRID)
            if trail:
                hwm = np.maximum.accumulate(
                    np.concatenate(([P], Hs[:-1])))
                trail_lvl = hwm * (1.0 - trail)
                stop_lvl = np.maximum(stop_px[:, None], trail_lvl[None, :])
                cond = Ls[None, :] <= stop_lvl
                stop_at = np.arange(S)
            else:
                cond = Ls[None, :] <= stop_px[:, None]
                stop_lvl = None
                stop_at = np.arange(S)
            has_s = cond.any(axis=1)
            idx_s = cond.argmax(axis=1)
            idx_s = np.where(has_s, idx_s, M)
            if goal:
                gpx = P * (1.0 + goal)
                gh = Hs >= gpx
                has_g = bool(gh.any())
                idx_g = int(gh.argmax()) if has_g else M
            else:
                has_g = False
                idx_g = M
                gpx = 0.0
            if has_g:
                stop_win = has_s & (idx_s <= idx_g)
                goal_win = (~has_s) | (idx_g < idx_s)
            else:
                stop_win = has_s
                goal_win = np.zeros(S, dtype=bool)
            k = np.where(stop_win, idx_s,
                         np.where(goal_win, idx_g, M - 1))
            k_safe = np.minimum(k, M - 1)
            if trail:
                stp = stop_lvl[stop_at, k_safe]
            else:
                stp = stop_px
            f_stop = np.minimum(Os[k_safe], stp)
            fill = np.where(stop_win, f_stop,
                            np.where(goal_win, gpx, Cs[-1]))
            exit_idx = t0 + k
            gross = fill / P - 1.0
            cummin = np.minimum.accumulate(Ls)
            low_before = np.full(S, np.inf)
            pos = k > 0
            low_before[pos] = cummin[k[pos] - 1]
            worst_px = np.minimum(fill, low_before)
            min_gross = worst_px / P - 1.0
            ex[i] = exit_idx
            eg[i] = gross
            mg[i] = min_gross
        out = dict(ex=ex, eg=eg, mg=mg)
        self.out_cache[key] = out
        print(f"  outcomes {rule} goal={goal} trail={trail} hold={hold_min}: "
              f"n={n} ({time.time()-t:.1f}s)", flush=True)
        return out


def simulate(tier_name, ent_tier, out, start_bar, params, coin_only=None):
    """Run one contest from start_bar. Returns result dict."""
    tc = TIERS[tier_name]
    start_b = tc["start"]
    target = tc["target"]
    base_floor = tc["floor"]
    n_slots = tc["n_slots"]
    base_slot = tc["slot"]
    unit = tc["ratchet_unit"]

    uid = ent_tier["uid"]; ci_arr = ent_tier["ci"]
    tsig = ent_tier["tsig"]; push = ent_tier["push"]; px = ent_tier["px"]
    strength = ent_tier["strength"]
    if coin_only is not None:
        m = ci_arr == coin_only
        uid = uid[m]; ci_arr = ci_arr[m]; tsig = tsig[m]
        push = push[m]; px = px[m]; strength = strength[m]
    # signal must close at or after start
    i0 = int(np.searchsorted(tsig, start_bar, side="left"))
    uid = uid[i0:]; ci_arr = ci_arr[i0:]; push = push[i0:]
    tsig = tsig[i0:]; px = px[i0:]; strength = strength[i0:]

    ex = out["ex"]; eg = out["eg"]; mg = out["mg"]
    share = params.get("risk_share", 0.25)
    min_risk = params.get("min_risk", 0.005 * base_slot)
    max_risk = params.get("max_risk", 0.020 * base_slot)
    floor_mult = params.get("floor_mult", 1.0)
    fixed_stop = params.get("fixed_stop_idx", None)
    stop_cap_idx = params.get("stop_cap_idx", None)
    ratchet = RATCHETS[params.get("ratchet", "owner")]
    max_day = params.get("max_trades_per_day", None)
    hours = params.get("hours", None)
    rotate = params.get("rotate", "oldest")
    safety = params.get("safety", 0.001 * start_b)
    allow_extra = params.get("slot_rule", "shared")

    cash = start_b
    floor_eff = base_floor
    open_pos = {}
    worst_bal = start_b
    n_open = 0
    day_count = {}
    n_trades = 0
    failed = None
    passed = None
    end_time = None
    end_bal = None
    fail_bal = None
    halt = False

    out_bars = _BARS

    def equity_at(tbar):
        eq = cash
        idx = min(max(tbar, 0), T - 1)
        for ci, pos in open_pos.items():
            mark = out_bars[ci][idx] / pos["entry_px"]
            eq += pos["N"] * (mark - COST)
        return eq

    def worst_at(tbar):
        """Worst balance estimate at an event.  For one open slot this
        includes the trade's lowest intra-trade mark; for several slots it
        uses the marked equity at the event time (stops cap each slot)."""
        eq = equity_at(tbar)
        if len(open_pos) == 1:
            pos = next(iter(open_pos.values()))
            eqmin = cash + pos["N"] * (1.0 + pos["min_gross"] - COST)
            return min(eq, eqmin)
        return eq

    def check_state(mark_bar, event_bar):
        nonlocal floor_eff, failed, passed, end_time, end_bal, fail_bal, halt
        nonlocal worst_bal
        eq = equity_at(mark_bar)
        w = worst_at(mark_bar)
        if w < worst_bal:
            worst_bal = w
        if w <= floor_eff + 1e-9:
            failed = "ratchet" if floor_eff > base_floor + 1e-9 else "floor"
            fail_bal = w
            end_time = event_bar + 1
            halt = True
            return
        for trig_m, fl_m in ratchet:
            trig = start_b * (1.0 + trig_m)
            if eq >= trig - 1e-9:
                nf = start_b * (1.0 + fl_m)
                if nf > floor_eff:
                    floor_eff = nf
        if eq >= target - 1e-9:
            passed = True
            end_time = event_bar + 1
            end_bal = eq
            halt = True

    def close_pos(coin, close_bar, gross, scheduled=True):
        nonlocal cash, worst_bal
        pos = open_pos.pop(coin)
        N = pos["N"]
        cash += N * (1.0 + gross - COST)
        n_trades_local = 0
        return pos

    # We'll process entries in order, closing scheduled exits strictly before
    # each entry's minute and checking events on every exit.
    n = len(uid)
    idx = 0
    while idx < n and not halt:
        e = int(push[idx])
        # close scheduled exits strictly before this entry minute
        while True:
            if not open_pos:
                break
            ci_min = min(open_pos, key=lambda c: open_pos[c]["exit_idx"])
            pos = open_pos[ci_min]
            if pos["exit_idx"] >= e:
                break
            ex_bar = int(pos["exit_idx"])
            cash += pos["N"] * (1.0 + float(pos["exit_gross"]) - COST)
            open_pos.pop(ci_min)
            check_state(min(ex_bar, T - 1), ex_bar)
            if halt:
                break
        if halt:
            break
        coin = int(ci_arr[idx])
        # filters
        if coin in open_pos:
            idx += 1
            continue
        if hours is not None:
            hr = (e % 1440) // 60
            if hr not in hours:
                idx += 1
                continue
        if max_day is not None:
            day = e // 1440
            if day_count.get(day, 0) >= max_day:
                idx += 1
                continue
        # free a slot by rotation if full or no cash
        if len(open_pos) >= n_slots or cash < 1.0:
            if rotate is None or not open_pos:
                idx += 1
                continue
            # victim: oldest entry bar or weakest current unrealized
            if rotate == "weakest":
                best = None; victim = None
                for c2, p2 in open_pos.items():
                    b = _BARS[c2]
                    cur = b[min(max(e, 0), T - 1)] / p2["entry_px"] - 1.0
                    if best is None or cur < best:
                        best = cur; victim = c2
            else:
                victim = min(open_pos, key=lambda c: open_pos[c]["entry_bar"])
            p2 = open_pos[victim]
            g2 = _BARS[victim][min(max(e, 0), T - 1)] / p2["entry_px"] - 1.0
            cash += p2["N"] * (1.0 + g2 - COST)
            open_pos.pop(victim)
            check_state(min(e, T - 1), e)
            if halt:
                break
        if len(open_pos) >= n_slots or cash < 1.0:
            idx += 1
            continue
        # notional
        if n_slots == 1:
            N = cash
        else:
            N = min(base_slot, cash)
        if N <= 1.0:
            idx += 1
            continue
        eq_now = equity_at(e)
        cushion = max(0.0, eq_now - floor_eff)
        if cushion <= 0.5:
            idx += 1
            continue
        if fixed_stop is not None:
            sidx = int(fixed_stop)
        else:
            risk_d = share * cushion / n_slots
            risk_d = max(min_risk, min(max_risk, risk_d))
            risk_d = min(risk_d, max(0.0, cushion - safety))
            if risk_d <= 0.05:
                idx += 1
                continue
            d_des = risk_d / N - COST
            sidx = int(np.argmin(np.abs(STOP_GRID - d_des)))
            while sidx > 0 and N * (STOP_GRID[sidx] + COST) > cushion - safety + 1e-9:
                sidx -= 1
            if stop_cap_idx is not None:
                sidx = min(sidx, int(stop_cap_idx))
        u = int(uid[idx])
        exit_idx = int(ex[u, sidx])
        exit_gross = float(eg[u, sidx])
        min_gross = float(mg[u, sidx])
        open_pos[coin] = dict(
            N=N, entry_px=float(px[idx]), entry_bar=e, exit_idx=exit_idx,
            exit_gross=exit_gross, min_gross=min_gross, sidx=sidx)
        cash -= N
        day = e // 1440
        day_count[day] = day_count.get(day, 0) + 1
        n_trades += 1
        w = worst_at(min(e, T - 1))
        if w < worst_bal:
            worst_bal = w
        if w <= floor_eff + 1e-9:
            failed = "ratchet" if floor_eff > base_floor + 1e-9 else "floor"
            fail_bal = w
            end_time = e + 1
            halt = True
            break
        idx += 1

    # process exits in chronological order until none or halted
    if not halt:
        while open_pos and not halt:
            ci_min = min(open_pos, key=lambda c: open_pos[c]["exit_idx"])
            pos = open_pos[ci_min]
            ex_bar = int(pos["exit_idx"])
            cash += pos["N"] * (1.0 + float(pos["exit_gross"]) - COST)
            open_pos.pop(ci_min)
            check_state(min(ex_bar, T - 1), ex_bar)

    if not halt:
        failed = "unfinished"
        end_time = T - 1
        end_bal = cash if not open_pos else equity_at(T - 1)
        fail_bal = None
    if passed:
        return dict(result="PASS", days=(end_time - start_bar) / 1440.0,
                    balance=end_bal, worst=worst_bal, trades=n_trades,
                    cause="pass")
    if failed in ("floor", "ratchet"):
        return dict(result="FAIL", days=(end_time - start_bar) / 1440.0,
                    balance=fail_bal, worst=worst_bal, trades=n_trades,
                    cause=failed)
    return dict(result="UNFIN", days=(T - 1 - start_bar) / 1440.0,
                balance=end_bal if end_bal is not None else cash,
                worst=worst_bal, trades=n_trades, cause="tape_end")


_BARS = None


def set_bars(bars):
    global _BARS
    _BARS = {i: bars[p]["C"] for i, p in enumerate(COINS)}
