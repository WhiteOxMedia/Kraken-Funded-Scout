"""Blame-separated learning cherry picker on the strict unseen back tape.

Parts:
  1. Every picked entry gets an exit-independent pick label (coin reaches a
     gain target before touching -3% from the push price within 120 min) and
     an exit label (capture ratio = net return after spread cost divided by
     the best high gain in that same 120-min window; exit right when capture
     >= 0.5, or when there was no after-cost move to capture).
     Four buckets: RR, RW, WR, WW.
  2. Daily causal learner:
       - RR: keep feature in good-feature memory and ease pick threshold.
       - pick wrong (WR or WW): tighten pick threshold; drop persistent losers.
       - RW: do NOT change pick threshold or good-feature memory.  Only RW
         trades drive the exit-rule tuner.
       - exit candidate selection uses only RW trades closed before the UTC
         day start; candidate outcome must also be closed before that day.
  3. Gap checks: strict feature/label causality, cost charged once, bounded
     thresholds with recovery, min samples before tuning/dropping, merged-row
     dedup, and a $100 real-size audit using the bot's min ticket ($100) and
     live Kraken min order amounts.

This script never writes any live setting.
"""
from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")
EXIT_SETS = ("normal", "small")
PICK_TARGETS = (0.01, 0.02, 0.04)
PRIMARY_TARGET = 0.01
PICK_STOP = 0.03
PICK_WINDOW = 120
CAPTURE_MIN = 0.5
MIN_EXIT_SAMPLES = 10          # RW observations before exit tuning can trust a candidate
MIN_DROP_SAMPLES = 5           # pick outcomes before a coin can be cooldown-dropped
LOW_BUCKET_COUNT = 10

# Live Kraken min order amounts fetched read-only with ccxt on 2026-12-15.
BOT_MIN_ORDER_AMOUNT = {
    "ADA": 20.0, "AVAX": 0.5, "BTC": 0.00006, "ETH": 0.002,
    "HYPE": 0.06, "NEAR": 1.0, "SOL": 0.05, "SUI": 5.0,
    "TAO": 0.025, "TRX": 16.0, "UNI": 0.7, "XRP": 4.0, "ZEC": 0.004,
}
BOT_MIN_TICKET_USD = 100.0
BOT_TRADE_PCT = 99.0

STRATEGIES = {
    "baseline_all": dict(feature=None, step=0.0),
    "blame_learn_move": dict(feature="move15", step=0.005),
    "blame_breakout_30": dict(feature="breakout30", step=0.001),
    "blame_breakout_60": dict(feature="breakout60", step=0.001),
}

NORMAL_CANDIDATES = [
    dict(id="normal_base", base=True),
    dict(id="normal_g1_t15", goal=0.01, trail=0.015, hold=180, plan=[]),
    dict(id="normal_g2_t2", goal=0.02, trail=0.02, hold=180, plan=[]),
    dict(id="normal_g3_t3_h240", goal=0.03, trail=0.03, hold=240, plan=[]),
]
SMALL_CANDIDATES = [
    dict(id="small_base", stop=0.03, goal=0.04, arm=0.015, drop=0.012, hold=120),
    dict(id="small_trail08", stop=0.03, goal=0.04, arm=0.015, drop=0.008, hold=120),
    dict(id="small_arm10_trail08", stop=0.03, goal=0.04, arm=0.010, drop=0.008, hold=120),
    dict(id="small_hold180", stop=0.03, goal=0.04, arm=0.015, drop=0.012, hold=180),
]


def _now():
    return datetime.now(timezone.utc).isoformat()


def _summary(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    early = sum(int(s.get("early_stops") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    tw = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [float(d) for s in states for d in (s.get("win_days") or [])]
    worst = [s.get("worst_bal") for s in states if s.get("worst_bal") is not None]
    worst_win = [s.get("worst_winning_path") for s in states
                 if s.get("worst_winning_path") is not None]
    paths = wins + losses
    return {
        "starts": len(states), "attempts": paths, "paths": paths,
        "wins": wins, "losses": losses, "failed_paths": losses,
        "floor_hits": max(0, losses - early), "early_stops": early,
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "pass_n": wins,
        "win_rate": round(tw / trades, 4) if trades else 0.0,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / paths, 4) if paths else 0.0,
        "days_to_12pct_best": round(min(days), 4) if days else None,
        "days_to_12pct_median": round(statistics.median(days), 4) if days else None,
        "days_to_12pct_mean": round(statistics.mean(days), 4) if days else None,
        "worst_bal": round(float(min(worst)), 2) if worst else None,
        "worst_winning_bal": round(float(min(worst_win)), 2) if worst_win else None,
        "trades": trades, "trade_wins": tw,
    }


def _per_start(states):
    out = []
    for i, s in enumerate(states):
        wins = int(s.get("wins") or 0); losses = int(s.get("losses") or 0)
        out.append({
            "start_day": i, "wins": wins, "losses": losses,
            "paths": wins + losses, "trades": int(s.get("trades") or 0),
            "trade_wins": int(s.get("wins_trades") or 0),
            "worst_bal": round(float(s["worst_bal"]), 2)
            if s.get("worst_bal") is not None else None,
        })
    return out


def _timing_with_trail(timing, trail):
    if timing is None:
        return None
    out = copy.deepcopy(timing)
    for c, row in out.items():
        if isinstance(row, dict):
            row["trail_width"] = float(trail)
    return out


def _small_outcomes(D, entries, coins, stop=0.03, goal=0.04, arm=0.015,
                    drop=0.012, hold=120):
    """Small-balance exits copied into every stop column (gross thresholds)."""
    res = {}
    S = len(rg.STOP_GRID)
    for c in coins:
        e = entries[c]; n = len(e["t"])
        ex_idx = np.zeros((n, S), dtype=np.int32)
        ex_g = np.zeros((n, S), dtype=np.float64)
        w_g = np.zeros((n, S), dtype=np.float64)
        b = D.bars[c]
        H, L, O, C = b["H"], b["L"], b["O"], b["C"]
        T = len(C)
        for i in range(n):
            t = int(e["t"][i]); px = float(e["px"][i])
            t0 = t + 1; t1 = min(t0 + int(hold), T)
            if t1 <= t0:
                ex_idx[i, :] = min(t, T - 1)
                ex_g[i, :] = 0.0; w_g[i, :] = 0.0
                continue
            h = H[t0:t1]; l = L[t0:t1]; o = O[t0:t1]; cc = C[t0:t1]
            nbar = len(h)
            stop_px = px * (1.0 - stop)
            goal_px = px * (1.0 + goal)
            peak = px; ei = nbar - 1
            eg = float(cc[-1]) / px - 1.0
            for j in range(nbar):
                if float(l[j]) <= stop_px:
                    fill = min(float(o[j]), stop_px)
                    ei = j; eg = fill / px - 1.0; break
                if float(h[j]) > peak:
                    peak = float(h[j])
                if float(h[j]) >= goal_px:
                    fill = max(float(o[j]), goal_px)
                    ei = j; eg = fill / px - 1.0; break
                if peak >= px * (1.0 + arm):
                    trail_px = peak * (1.0 - drop)
                    if float(l[j]) <= trail_px:
                        fill = min(float(o[j]), trail_px)
                        ei = j; eg = fill / px - 1.0; break
            lowmin = float(np.min(l[:ei + 1])) if nbar else px
            wg = min(eg, lowmin / px - 1.0)
            ex_idx[i, :] = t0 + ei
            ex_g[i, :] = eg
            w_g[i, :] = wg
        res[c] = dict(exit_idx=ex_idx, exit_gross=ex_g, worst_gross=w_g)
    return res


def _cap_outcomes_at_unseen(D, entries, cand_out, coins, T_end):
    """Prevent worst_gross marks from reading bars after the unseen window.

    A position still open at T_end is left open by the contest simulator, but
    its mark-to-market floor check must only use unseen bars (< T_end).
    """
    for c in coins:
        e = entries[c]; out = cand_out[c]
        ex = out["exit_idx"]; wg = out["worst_gross"]
        b = D.bars[c]; L = b["L"]
        T = min(T_end, len(L))
        for i in range(len(e["t"])):
            t = int(e["t"][i]); px = float(e["px"][i])
            if px <= 0:
                continue
            t0 = t + 1
            if t0 >= T:
                low = 0.0
            else:
                low = float(np.min(L[t0:T])) / px - 1.0
            open_cols = ex[i] >= T_end
            if open_cols.any():
                wg[i, open_cols] = low
    return cand_out


def _candidate_outcomes(D, entries, coins, exit_set, ec, timing, plan,
                        norm_col):
    if exit_set == "normal":
        cands = []
        for cd in NORMAL_CANDIDATES:
            if cd.get("base"):
                goal = ec["goal"]; trail = ec["trail"]; hold = ec["hold"]
                use_plan = plan; tm = timing
            else:
                goal = cd["goal"]; trail = cd["trail"]; hold = cd["hold"]
                use_plan = list(cd.get("plan") or [])
                tm = _timing_with_trail(timing, trail)
            out = core.build_outcomes(
                D, entries, goal, trail, hold, use_plan, only_si=None,
                timing=tm, coins=coins)
            cands.append(dict(id=cd["id"], out=out,
                              params=dict(goal=goal, trail=trail, hold=hold,
                                          plan=use_plan)))
        return cands
    cands = []
    for cd in SMALL_CANDIDATES:
        out = _small_outcomes(
            D, entries, coins, stop=cd["stop"], goal=cd["goal"],
            arm=cd["arm"], drop=cd["drop"], hold=cd["hold"])
        cands.append(dict(id=cd["id"], out=out, params=dict(cd)))
    return cands


def _features(D, entries, feature, coins):
    out = {}
    for c in coins:
        t = entries[c]["t"]; px = entries[c]["px"]
        b = D.bars[c]; C = b["C"]; H = b["H"]
        if feature == "move15":
            j = t - 1; i = j - 15
            f = np.full(len(t), np.nan, dtype=np.float64)
            ok = (j >= 0) & (i >= 0)
            if ok.any():
                f[ok] = C[j[ok]] / C[i[ok]] - 1.0
        elif feature in ("breakout30", "breakout60"):
            lb = 30 if feature == "breakout30" else 60
            hi = pd.Series(H).rolling(lb, min_periods=1).max().shift(1).to_numpy()
            hi_t = hi[np.clip(t, 0, len(hi) - 1)]
            f = np.full(len(t), np.nan, dtype=np.float64)
            ok = np.isfinite(hi_t) & (hi_t > 0)
            if ok.any():
                f[ok] = px[ok] / hi_t[ok] - 1.0
        else:
            raise ValueError(f"unknown feature: {feature}")
        out[c] = f
    return out


def _move_labels(D, entries, coins, T_end):
    """Exit-independent move labels and best gain in the next 120 minutes.

    Only bars after entry are read here; these labels are not used for any
    pick or exit decision until the 120-minute window is closed and a later
    UTC day starts.
    """
    peaks = {}
    labels = {g: {} for g in PICK_TARGETS}
    for c in coins:
        e = entries[c]; n = len(e["t"])
        pk = np.zeros(n, dtype=np.float64)
        lb = {g: np.zeros(n, dtype=bool) for g in PICK_TARGETS}
        b = D.bars[c]; H = b["H"]; L = b["L"]
        for i in range(n):
            t = int(e["t"][i]); px = float(e["px"][i])
            t0 = t + 1; t1 = min(t0 + PICK_WINDOW, T_end, len(H))
            if t1 <= t0 or px <= 0:
                continue
            h = H[t0:t1]; l = L[t0:t1]
            pk[i] = float(np.max(h)) / px - 1.0
            stop_px = px * (1.0 - PICK_STOP)
            hit_s = l <= stop_px
            first_s = int(np.argmax(hit_s)) if hit_s.any() else 10 ** 9
            for g in PICK_TARGETS:
                hit_t = h >= px * (1.0 + g)
                first_t = int(np.argmax(hit_t)) if hit_t.any() else 10 ** 9
                lb[g][i] = bool(first_t < first_s)
        peaks[c] = pk
        for g in PICK_TARGETS:
            labels[g][c] = lb[g]
    return peaks, labels


def _ledger_for_candidate(D, cand, coins, col):
    outs = cand["out"]
    return {c: (outs[c]["exit_idx"][:, col].astype(np.int64),
                outs[c]["exit_gross"][:, col].astype(np.float64))
            for c in coins}


def _exit_label_arrays(led, costs, move_peak, coins):
    capture = {}; exit_right = {}; net = {}
    for c in coins:
        ex_idx, gross = led[c]
        cost = float(costs[c])
        n = len(gross)
        nt = gross - cost
        cap = np.full(n, np.nan, dtype=np.float64)
        er = np.ones(n, dtype=bool)
        for i in range(n):
            pk = float(move_peak[c][i])
            if pk > cost:
                r = float(nt[i]) / pk
                cap[i] = r
                er[i] = bool(r >= CAPTURE_MIN)
        net[c] = nt; capture[c] = cap; exit_right[c] = er
    return net, capture, exit_right


def _cherry_v2_learn(
    D, entries, feature, labels, move_peak, cand_leds, costs, step,
    unseen_days, coins, cand_ids, window=20, global_window=30, drop_days=3,
    min_exit_samples=MIN_EXIT_SAMPLES, min_drop_samples=MIN_DROP_SAMPLES,
):
    """Daily causal pick learner + exit tuner.  Returns masks + per-entry choice."""
    feats = _features(D, entries, feature, coins)
    T_end = unseen_days * 1440
    K = len(cand_leds)
    masks = {c: np.zeros(len(entries[c]["t"]), dtype=bool) for c in coins}
    choice = {c: np.zeros(len(entries[c]["t"]), dtype=np.int32) for c in coins}
    led_ex = {k: {c: cand_leds[k][c][0] for c in coins} for k in range(K)}
    # exit label arrays for each candidate (ledger column)
    net_k = {}; cap_k = {}; er_k = {}
    for k in range(K):
        nt, ca, er = _exit_label_arrays(cand_leds[k], costs, move_peak, coins)
        net_k[k] = nt; cap_k[k] = ca; er_k[k] = er
    events = []
    for c in coins:
        t = entries[c]["t"]
        for i in range(len(t)):
            ti = int(t[i])
            if ti < T_end:
                events.append((ti, c, i))
    events.sort(key=lambda x: (x[0], x[1], x[2]))
    coin_thr = {c: 0.0 for c in coins}
    coin_cd = {c: -1 for c in coins}
    coin_last_pick = {c: -999 for c in coins}
    global_thr = 0.0
    global_cd = -1
    global_last_pick = -999
    coin_good_feat = {c: [] for c in coins}
    global_good_feat = []
    coin_right_hist = {c: [] for c in coins}
    global_right_hist = []
    coin_last_adj_day = {c: -1 for c in coins}
    global_last_adj_day = -1
    pending = []          # picked entries waiting for current exit + label window
    exit_pending = []     # RW events waiting for candidate-specific outcomes
    current_cand = 0
    exit_stats = {k: [] for k in range(K)}       # list of (capture, net)
    exit_switches = 0
    exit_sel_history = []
    coin_cap = step * 5.0
    global_cap = step * 3.0
    updates = 0; drops = 0; global_drops = 0
    repeat_picks = 0
    observed_closed = 0
    ptr = 0
    for day in range(int(unseen_days)):
        day_start = day * 1440
        day_end = day_start + 1440
        # 1) fold picked entries whose current exit and 120-min label are closed
        still = []
        closed_today = []
        for item in pending:
            c = item["c"]; i = item["i"]; k = item["cand"]
            ready = max(int(led_ex[k][c][i]), int(item["t"]) + PICK_WINDOW)
            if ready < day_start:
                closed_today.append(item)
            else:
                still.append(item)
        pending = still
        # daily bucket counts by coin and global (pick_right counts remove exit blame)
        day_coin = {}
        day_rr_feats = {}
        day_global = {"right": 0, "wrong": 0, "rr": 0, "rw": 0}
        day_rw_events = []
        for item in closed_today:
            c = item["c"]; i = item["i"]; k = item["cand"]
            observed_closed += 1
            pr = bool(labels[PRIMARY_TARGET][c][i])
            er = bool(er_k[k][c][i])
            bucket = ("RR" if (pr and er) else
                      "RW" if (pr and not er) else
                      "WR" if (not pr and er) else "WW")
            if bucket == "RR":
                day_rr_feats.setdefault(c, []).append(float(item["feature"]))
                day_global["rr"] += 1
            if bucket == "RW":
                day_global["rw"] += 1
                day_rw_events.append(item)
            rec = day_coin.setdefault(c, {"right": 0, "wrong": 0, "rr": 0,
                                          "rw": 0})
            if pr:
                rec["right"] += 1; day_global["right"] += 1
            else:
                rec["wrong"] += 1; day_global["wrong"] += 1
            if bucket == "RR":
                rec["rr"] += 1
            elif bucket == "RW":
                rec["rw"] += 1
        # 2) pick threshold updates (only RR and pick-wrong; RW neutral)
        for c, rec in day_coin.items():
            # per-trade pick-right history for the drop rule
            for _ in range(rec["right"]):
                coin_right_hist[c].append(True)
            for _ in range(rec["wrong"]):
                coin_right_hist[c].append(False)
            changed = False
            if rec["rr"] > 0:
                coin_thr[c] = max(0.0, coin_thr[c] - step * 0.5)
                changed = True
                for fv in day_rr_feats.get(c, []):
                    coin_good_feat[c].append(fv)
                coin_good_feat[c] = coin_good_feat[c][-30:]
                global_good_feat.extend(day_rr_feats.get(c, []))
                global_good_feat = global_good_feat[-60:]
            if rec["wrong"] > 0:
                coin_thr[c] = min(coin_cap, coin_thr[c] + step)
                changed = True
            if changed:
                coin_last_adj_day[c] = day
                updates += 1
            hist = coin_right_hist[c][-window:]
            n = len(hist)
            if n >= min_drop_samples:
                wr = sum(1 for x in hist if x) / n
                last5 = coin_right_hist[c][-5:]
                if wr < 0.35 or (len(last5) >= 5 and not any(last5)):
                    coin_cd[c] = max(coin_cd[c], day + drop_days)
                    drops += 1
        for c in coins:
            if (c not in day_coin and day - coin_last_pick[c] > 2
                    and coin_thr[c] > 0.0):
                coin_thr[c] = max(0.0, coin_thr[c] - step * 0.5)
                updates += 1
        if day_global["right"] or day_global["wrong"]:
            for _ in range(day_global["right"]):
                global_right_hist.append(True)
            for _ in range(day_global["wrong"]):
                global_right_hist.append(False)
            if day_global["rr"] > 0:
                global_thr = max(0.0, global_thr - step * 0.5)
                updates += 1
            if day_global["wrong"] > 0:
                global_thr = min(global_cap, global_thr + step)
                updates += 1
            global_last_adj_day = day
            hist = global_right_hist[-global_window:]
            n = len(hist)
            if n >= 8:
                wr = sum(1 for x in hist if x) / n
                if wr < 0.35:
                    global_cd = max(global_cd, day + 1)
                    global_drops += 1
        elif day - global_last_pick > 2 and global_thr > 0.0:
            global_thr = max(0.0, global_thr - step * 0.5)
            updates += 1
        # 3) exit tuner: only RW events; candidate outcome must be closed too
        for item in day_rw_events:
            exit_pending.append({
                "c": item["c"], "i": item["i"], "t": item["t"],
                "seen": set(),
            })
        still_exit = []
        for ev in exit_pending:
            c = ev["c"]; i = ev["i"]; t = ev["t"]
            done = True
            for k in range(K):
                if k in ev["seen"]:
                    continue
                ready_k = max(int(led_ex[k][c][i]), int(t) + PICK_WINDOW)
                if ready_k < day_start:
                    capv = cap_k[k][c][i]
                    if not np.isfinite(capv):
                        capv = 0.0
                    exit_stats[k].append((float(capv), float(net_k[k][c][i])))
                    if len(exit_stats[k]) > 40:
                        exit_stats[k] = exit_stats[k][-40:]
                    ev["seen"].add(k)
                else:
                    done = False
            if not done:
                still_exit.append(ev)
        exit_pending = still_exit
        eligible = []
        for k in range(K):
            if len(exit_stats[k]) >= int(min_exit_samples):
                sc = statistics.mean(x[0] for x in exit_stats[k])
                nv = statistics.mean(x[1] for x in exit_stats[k])
                eligible.append((sc, nv, k))
        if eligible:
            eligible.sort(reverse=True)
            best_k = eligible[0][2]
            if best_k != current_cand:
                current_cand = best_k
                exit_switches += 1
                exit_sel_history.append({
                    "day": int(day), "candidate": cand_ids[best_k],
                })
        # 4) choose pushes today with current thresholds/good-feature lane
        day_blocked = day < global_cd
        while ptr < len(events) and events[ptr][0] < day_end:
            ti, c, i = events[ptr]
            ptr += 1
            f = feats[c][i]
            thr = max(coin_thr[c], global_thr)
            repeat_ok = False
            if np.isfinite(f):
                gmem = coin_good_feat[c]
                if len(gmem) >= 3:
                    mu = statistics.mean(gmem); sd = statistics.pstdev(gmem)
                    if abs(float(f) - mu) <= max(sd, step * 0.5):
                        repeat_ok = True
                if not repeat_ok and len(global_good_feat) >= 5:
                    mu = statistics.mean(global_good_feat)
                    sd = statistics.pstdev(global_good_feat)
                    if abs(float(f) - mu) <= max(sd, step * 0.5):
                        repeat_ok = True
            if (not day_blocked and day >= coin_cd[c] and np.isfinite(f)
                    and (f >= thr or repeat_ok)):
                masks[c][i] = True
                choice[c][i] = current_cand
                if repeat_ok and f < thr:
                    repeat_picks += 1
                coin_last_pick[c] = day
                global_last_pick = day
                pending.append({
                    "c": c, "i": i, "t": ti, "feature": float(f),
                    "cand": int(current_cand),
                })
    summary = {
        "feature": feature, "step": step,
        "picks": int(sum(int(m.sum()) for m in masks.values())),
        "closed_observed": observed_closed,
        "final_coin_thresholds": {c: round(float(coin_thr[c]), 6) for c in coins},
        "final_global_threshold": round(float(global_thr), 6),
        "updates": int(updates),
        "coin_drops": int(drops),
        "global_drops": int(global_drops),
        "good_feature_coin_counts": {c: len(coin_good_feat[c]) for c in coins},
        "good_feature_global_count": len(global_good_feat),
        "repeat_picks": int(repeat_picks),
        "exit_rw_events": int(max((len(v) for v in exit_stats.values()), default=0)),
        "exit_stats_counts": {
            cand_ids[k]: len(exit_stats[k]) for k in range(K)},
        "exit_selected": cand_ids[current_cand],
        "exit_switches": int(exit_switches),
        "exit_selection_history": exit_sel_history[-20:],
        "exit_mean_capture": {
            cand_ids[k]: (round(statistics.mean(x[0] for x in exit_stats[k]), 4)
                          if exit_stats[k] else None)
            for k in range(K)},
    }
    return masks, choice, summary, feats


def _bucket_counts(entries, labels, move_peak, cand_leds, choice, costs,
                   coins, T_end, primary_only=False):
    targets = (PRIMARY_TARGET,) if primary_only else PICK_TARGETS
    out = {f"{int(round(g * 100))}pct": {
        "pick_right_target": g, "pick_stop": PICK_STOP,
        "window_min": PICK_WINDOW, "exit_capture_min": CAPTURE_MIN,
        "buckets": {"RR": 0, "RW": 0, "WR": 0, "WW": 0},
        "capture_sum": 0.0, "capture_n": 0,
        "low_sample_buckets": [],
    } for g in targets}
    observed = 0; unobserved = 0
    # precompute exit labels for candidates
    er_all = {}; net_all = {}; cap_all = {}
    for k, led in enumerate(cand_leds):
        nt, ca, er = _exit_label_arrays(led, costs, move_peak, coins)
        net_all[k] = nt; cap_all[k] = ca; er_all[k] = er
    for c in coins:
        sel = np.flatnonzero(choice[c] >= 0)
        # choice is only set for selected entries; caller passes -1 elsewhere
        for i in sel:
            t = int(entries[c]["t"][i])
            k = int(choice[c][i])
            ready = max(int(cand_leds[k][c][0][i]), t + PICK_WINDOW)
            if ready >= T_end:
                unobserved += 1
                continue
            observed += 1
            er = bool(er_all[k][c][i])
            capv = cap_all[k][c][i]
            for g in targets:
                pr = bool(labels[g][c][i])
                key = ("RR" if (pr and er) else "RW" if (pr and not er)
                       else "WR" if (not pr and er) else "WW")
                d = out[f"{int(round(g * 100))}pct"]
                d["buckets"][key] += 1
                if np.isfinite(capv):
                    d["capture_sum"] += float(capv)
                    d["capture_n"] += 1
    for g in targets:
        d = out[f"{int(round(g * 100))}pct"]
        d["capture_mean"] = (round(d["capture_sum"] / d["capture_n"], 4)
                             if d["capture_n"] else None)
        d.pop("capture_sum", None)
        d["low_sample_buckets"] = [k for k, v in d["buckets"].items()
                                   if v < LOW_BUCKET_COUNT]
    out["observed_unique_picks"] = observed
    out["unobserved_unique_picks"] = unobserved
    return out


def _combine_selected_outcomes(sel_entries, sel_idx, choice, cand_outs,
                               coins):
    S = len(rg.STOP_GRID)
    res = {}
    for c in coins:
        nsel = len(sel_entries[c]["t"])
        ex = np.empty((nsel, S), dtype=np.int32)
        eg = np.empty((nsel, S), dtype=np.float64)
        wg = np.empty((nsel, S), dtype=np.float64)
        ch = choice[c][sel_idx[c]]
        for k, cand in enumerate(cand_outs):
            rows = np.flatnonzero(ch == k)
            if rows.size == 0:
                continue
            src = sel_idx[c][rows]
            o = cand["out"][c]
            ex[rows] = o["exit_idx"][src]
            eg[rows] = o["exit_gross"][src]
            wg[rows] = o["worst_gross"][src]
        res[c] = dict(exit_idx=ex, exit_gross=eg, worst_gross=wg)
    return res


def _subset(entries, masks, coins):
    out = {}
    for c in coins:
        e = entries[c]; m = masks[c]
        n = len(e["t"]); arr = {}
        for k, v in e.items():
            if isinstance(v, np.ndarray) and len(v) == n:
                arr[k] = v[m]
            else:
                arr[k] = v
        out[c] = arr
    return out


def _setting_kw(ec):
    return dict(
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01),
    )


def _simulate_100_bot(D, entries, outs, ec, symbols, unseen_days, coins):
    """Real-$100 audit: 99% spend, $100 min ticket, Kraken min order volume."""
    start_bal = 100.0; target = 112.0; floor = 97.0
    end_t = unseen_days * 1440
    wins = 0; losses = 0; days = []; trades = 0; tw = 0
    blocked_ticket = 0; min_order_fail = 0; unfinished = 0
    worst_all = start_bal
    for day in range(unseen_days):
        s = day * 1440
        ptr = {c: int(np.searchsorted(entries[c]["t"], s)) for c in coins}
        bal = start_bal; open_pos = None; attempt_start = s
        worst = start_bal
        while True:
            next_t = end_t + 1; next_c = None
            for c in coins:
                tc = entries[c]["t"]
                if ptr[c] < len(tc) and tc[ptr[c]] < next_t:
                    next_t = int(tc[ptr[c]]); next_c = c
            ex_t = open_pos["exit_time"] if open_pos else end_t + 1
            if ex_t > end_t:
                ex_t = end_t + 1
            if ex_t <= next_t and open_pos:
                pos = open_pos; open_pos = None
                pnl = pos["notional"] * (pos["exit_gross"] - pos["cost"])
                trades += 1
                if pnl > 0:
                    tw += 1
                bal += pnl; worst = min(worst, bal)
                if bal <= floor:
                    losses += 1
                    bal = start_bal; attempt_start = ex_t; worst = min(worst, bal)
                    continue
                if bal >= target:
                    wins += 1
                    days.append(max(0.0, (ex_t - attempt_start) / 1440.0))
                    bal = start_bal; attempt_start = ex_t; worst = min(worst, bal)
                    continue
                if bal < BOT_MIN_TICKET_USD:
                    # no position and cash below the bot's $100 min ticket
                    blocked_ticket += 1
                    unfinished += 1
                    break
                continue
            if next_c is None:
                break
            c = next_c; i = ptr[c]; ptr[c] += 1
            t = int(entries[c]["t"][i])
            if t >= end_t:
                break
            if open_pos is not None:
                continue  # no_rotate=True: one slot stays until exit
            if bal < BOT_MIN_TICKET_USD:
                blocked_ticket += 1
                continue
            if not core._gate_ok(D, entries, c, i, ec["gate"], 99.0,
                                 ec["goal"], D.cost[c]):
                continue
            px = float(entries[c]["px"][i])
            if px <= 0:
                continue
            spend = bal * (BOT_TRADE_PCT / 100.0)
            volume = spend / px
            min_vol = BOT_MIN_ORDER_AMOUNT.get(symbols[c], 0.0)
            if volume < min_vol:
                min_order_fail += 1
                continue
            cushion = max(0.0, bal - floor)
            risk_d = (0.5 if cushion < 0.03 * start_bal else 0.25) * cushion
            sp = max(0.001, min(0.05, risk_d / 99.0))
            si = int(np.argmin(np.abs(rg.STOP_GRID - sp)))
            o = outs[c]
            ex_idx = max(int(o["exit_idx"][i, si]), t + 1)
            pos = dict(coin=c, px=px, exit_time=ex_idx,
                       exit_gross=float(o["exit_gross"][i, si]),
                       cost=D.cost[c], notional=spend)
            open_pos = pos
            wmark = bal + spend * min(0.0, float(o["worst_gross"][i, si]) - D.cost[c])
            worst = min(worst, wmark)
            if worst <= floor:
                o_pos = open_pos; open_pos = None
                pnl = o_pos["notional"] * min(0.0, o_pos["exit_gross"] - o_pos["cost"])
                bal = floor; losses += 1
                bal = start_bal; attempt_start = t; worst = min(worst, bal)
        worst_all = min(worst_all, worst)
    paths = wins + losses
    return {
        "starts": unseen_days, "wins": wins, "losses": losses,
        "paths": paths,
        "path_win_rate": round(wins / paths, 4) if paths else 0.0,
        "days_to_12pct_best": round(min(days), 4) if days else None,
        "days_to_12pct_median": round(statistics.median(days), 4) if days else None,
        "trades": trades, "trade_wins": tw,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "blocked_min_ticket_entries": blocked_ticket,
        "min_order_fail_entries": min_order_fail,
        "unfinished_starts": unfinished,
        "worst_bal": round(worst_all, 2),
        "min_ticket_usd": BOT_MIN_TICKET_USD,
        "trade_pct": BOT_TRADE_PCT,
        "min_order_amounts": BOT_MIN_ORDER_AMOUNT,
    }


def _symbols_map(coins, D):
    out = {}
    for c in coins:
        base = c.replace("USD", "")
        out[c] = base
    return out


def run_spec(spec):
    strategy_name = spec["strategy"]; exit_set = spec["exit_set"]
    if strategy_name not in STRATEGIES:
        raise ValueError(f"unknown strategy: {strategy_name}")
    if exit_set not in EXIT_SETS:
        raise ValueError(f"unknown exit set: {exit_set}")
    strat = STRATEGIES[strategy_name]
    base_setting = copy.deepcopy(spec["base_setting"])
    base_setting["coin_rule"] = None
    ec = rl._cfg_for_eval(base_setting)
    timing = spec.get("timing")
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    back_file = ROOT / meta["file"]
    core._WORKER_DATA = None
    rg.use_tape(back_file, meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    unseen_days = int(meta["unseen_days"])
    T_end = unseen_days * 1440
    coins = list(rg.COINS)
    plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
    norm_col = int(ec["stop_idx"])
    kw = _setting_kw(ec)
    tiers_out = {}
    audit_100 = None
    symbols = _symbols_map(coins, D)
    for tier in TIERS:
        t0 = time.time()
        base_ent = core.get_entries(
            D, ec["family"], ec["params"], tier, ec["push_usd"], timing=timing)
        move_peak, labels = _move_labels(D, base_ent, coins, T_end)
        if strategy_name == "baseline_all":
            if exit_set == "normal":
                out0 = core.build_outcomes(
                    D, base_ent, ec["goal"], ec["trail"], ec["hold"], plan,
                    only_si=None, timing=timing, coins=coins)
                cand_outs = [dict(id="normal_base", out=out0, params={})]
            else:
                cd = SMALL_CANDIDATES[0]
                out0 = _small_outcomes(
                    D, base_ent, coins, stop=cd["stop"], goal=cd["goal"],
                    arm=cd["arm"], drop=cd["drop"], hold=cd["hold"])
                cand_outs = [dict(id="small_base", out=out0, params=dict(cd))]
            for co in cand_outs:
                co["out"] = _cap_outcomes_at_unseen(
                    D, base_ent, co["out"], coins, T_end)
            cand_leds = [
                _ledger_for_candidate(D, cand_outs[0], coins,
                                      norm_col if exit_set == "normal" else 0)
            ]
            masks = {c: (base_ent[c]["t"] < T_end) for c in coins}
            choice = {c: np.where(base_ent[c]["t"] < T_end, 0, -1).astype(np.int32)
                      for c in coins}
            learner_summary = None
            ent_f = _subset(base_ent, masks, coins)
            sel_idx = {c: np.flatnonzero(masks[c]) for c in coins}
            outs_all = cand_outs[0]["out"]
            outs_f = {}
            for c in coins:
                idx = sel_idx[c]
                oo = outs_all[c]
                outs_f[c] = dict(
                    exit_idx=oo["exit_idx"][idx],
                    exit_gross=oo["exit_gross"][idx],
                    worst_gross=oo["worst_gross"][idx],
                )
        else:
            cand_outs = _candidate_outcomes(
                D, base_ent, coins, exit_set, ec, timing, plan, norm_col)
            for co in cand_outs:
                co["out"] = _cap_outcomes_at_unseen(
                    D, base_ent, co["out"], coins, T_end)
            cand_leds = [
                _ledger_for_candidate(D, co, coins,
                                      norm_col if exit_set == "normal" else 0)
                for co in cand_outs
            ]
            masks, choice_full, learner_summary, _feats = _cherry_v2_learn(
                D, base_ent, strat["feature"], labels, move_peak, cand_leds,
                D.cost, float(strat["step"]), unseen_days, coins,
                [co["id"] for co in cand_outs])
            # store -1 for unpicked rows for bucket helper
            choice = {c: np.where(masks[c], choice_full[c], -1).astype(np.int32)
                      for c in coins}
            sel_idx = {c: np.flatnonzero(masks[c]) for c in coins}
            ent_f = _subset(base_ent, masks, coins)
            outs_f = _combine_selected_outcomes(ent_f, sel_idx, choice,
                                                cand_outs, coins)
        # buckets for all four tiers
        buckets = _bucket_counts(base_ent, labels, move_peak, cand_leds,
                                 choice, D.cost, coins, T_end)
        states = []
        for day in range(unseen_days):
            states.append(core.simulate_contest_sequence(
                D, ent_f, outs_f, tier, ec["risk_mode"], ec["risk_value"],
                ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                start_t=day * 1440, end_t=T_end, coins=coins,
                no_rotate=bool(ec.get("no_rotate", False)), **kw))
        agg = _summary(states)
        total_all = int(sum(len(base_ent[c]["t"]) for c in coins))
        total_window = int(sum(int((base_ent[c]["t"] < T_end).sum()) for c in coins))
        kept = int(sum(len(ent_f[c]["t"]) for c in coins))
        agg["entries_total"] = total_all
        agg["entries_window"] = total_window
        agg["entries_kept"] = kept
        agg["entry_keep_rate"] = round(kept / total_window, 4) if total_window else 0.0
        agg["active_coins"] = sorted(c for c in coins if len(ent_f[c]["t"]) > 0)
        agg["elapsed_s"] = round(time.time() - t0, 2)
        agg["per_start"] = _per_start(states)
        agg["buckets"] = buckets
        if learner_summary is not None:
            agg["learner"] = learner_summary
        tiers_out[tier] = agg
        if tier == "1k":
            audit_100 = _simulate_100_bot(D, ent_f, outs_f, ec, symbols,
                                          unseen_days, coins)
        print(f"{spec.get('version')} tier={tier} exit={exit_set} "
              f"wins={agg['wins']} paths={agg['paths']} "
              f"path_wr={agg['path_win_rate']:.4f} "
              f"trade_wr={agg['trade_win_rate']:.4f} keep={kept}/{total_window} "
              f"best={agg['days_to_12pct_best']} med={agg['days_to_12pct_median']} "
              f"elapsed={agg['elapsed_s']}s", flush=True)
    return {
        "format": "scout_cherry_picker_v2_result_v1",
        "created_at": _now(), "job_id": spec.get("job_id"),
        "shard": spec.get("shard"), "version": spec.get("version"),
        "strategy": strategy_name, "exit_set": exit_set,
        "feature": strat.get("feature"), "step": strat.get("step"),
        "base_setting": base_setting,
        "setting_sha256": spec.get("setting_sha256"),
        "timing_sha256": spec.get("timing_sha256"),
        "exit_candidates": [c["id"] for c in (
            NORMAL_CANDIDATES if exit_set == "normal" else SMALL_CANDIDATES)],
        "label_rule": {
            "pick_targets": list(PICK_TARGETS),
            "primary_target": PRIMARY_TARGET,
            "pick_stop": PICK_STOP, "window_min": PICK_WINDOW,
            "exit_right_capture_min": CAPTURE_MIN,
            "note": "pick label is raw coin move; exit label is net capture",
        },
        "gap_checks": {
            "features_prior_bars_only": True,
            "labels_folded_only_after_close_and_day_start": True,
            "pick_and_exit_labels_separated": True,
            "cost_charged_once": True,
            "cost_source": "per-coin spread cost in race_grid.Data.cost, subtracted once on exit",
            "min_exit_tune_samples": MIN_EXIT_SAMPLES,
            "min_drop_samples": MIN_DROP_SAMPLES,
            "low_bucket_count_flag": LOW_BUCKET_COUNT,
            "threshold_bounded_with_recovery": True,
            "merged_rows_dedup_by_version": True,
            "min_ticket_usd": BOT_MIN_TICKET_USD,
            "min_order_amounts": BOT_MIN_ORDER_AMOUNT,
        },
        "tape": {
            "mode": "back", "file": meta["file"],
            "window": "2026-01-01..2026-08-12",
            "start_days": unseen_days, "unseen_days": unseen_days,
            "overlap_excluded": True,
        },
        "read_days_92_122": False,
        "rule": "reach +12% before balance touches -3%; all four tiers at once",
        "tiers": tiers_out,
        "audit_100": audit_100,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spec_path = Path(args.spec)
    if not spec_path.is_absolute():
        spec_path = ROOT / spec_path
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t0 = time.time()
    doc = run_spec(spec)
    doc["elapsed_s"] = round(time.time() - t0, 2)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(out)
    print(f"wrote {out} total_elapsed={doc['elapsed_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
