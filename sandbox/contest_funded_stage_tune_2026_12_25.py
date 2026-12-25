"""Tune the funded stage separately from the contest stage (2026-12-25).

Paper only.  Read-only on all live files.  Contest entry and contest exits
stay fixed at the chosen rules:
  $1,000   cand_248
  $10,000  cand_131
  $25,000  cand_147
  $100,000 cand_181 and cand_179

Only the funded stage is tuned: goal, stop, hold, hours, cooldown, and the
notional slice per trade.  The entry signal, non-time filters and spread cap
stay those of the contest rule.  Funded notional = min(slice * principal,
median hourly turnover / 12).  The funded floor is fixed at 0.97 * principal.
Policy a is used: at each funded win (+24% of principal above the cycle start
balance) pay 12% of principal and keep 12% as buffer; start the next cycle
from the balance after the paycheck.

Honest engine: 1-minute real bars, 0.08% round trip, no commission, stop fills
min(open, stop line), goal fills max(open, goal line), stop wins a same-minute
tie, one position at a time.  Starts: 67 (every 2 days) primary and 134
(every 1 day) robustness check.

Usage:
  python contest_funded_stage_tune_2026_12_25.py --configs 600
"""
from __future__ import annotations

import argparse
import bisect
import copy
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

import contest_ladder_search_2026_12_25 as cls

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
import funded_score as _fs
OUT_JSON = ROOT / "contest_funded_stage_tune_2026_12_25.json"
OUT_MD = ROOT / "CONTEST_FUNDED_STAGE_TUNE_2026_12_25.md"

COST_RT = 0.0008
EPS = 1e-9
PLAYER_SHARE = 0.80
PAYCHECK_FRAC = 0.12
WIN_FRAC = 0.24
CONTEST_GOAL = 0.12
FLOOR = 0.97

SELECTION = [
    ("t1k", "$1,000", 1000.0, "cand_248"),
    ("t10k", "$10,000", 10000.0, "cand_131"),
    ("t25k", "$25,000", 25000.0, "cand_147"),
    ("t100k", "$100,000", 100000.0, "cand_181"),
    ("t100k", "$100,000", 100000.0, "cand_179"),
]

GOALS = [0.006, 0.008, 0.010, 0.012, 0.015, 0.020, 0.025, 0.030, 0.035,
         0.040, 0.050, 0.060, 0.075, 0.090, 0.110, 0.130, 0.150]
STOPS = [0.004, 0.006, 0.008, 0.010, 0.012, 0.015, 0.020, 0.025, 0.030,
         0.035, 0.040, 0.045, 0.050, 0.060]
HOLDS = [15, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1440,
         2880, 4320]
HOURS = [(0, 24), (0, 4), (0, 8), (2, 6), (4, 6), (6, 6), (7, 6), (7, 12),
         (8, 4), (9, 4), (9, 12), (10, 6), (12, 6), (12, 9), (13, 8),
         (14, 6), (16, 6), (16, 12), (18, 6), (18, 12), (20, 4), (22, 4),
         (22, 8)]
COOLDOWNS = [0, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180]
BASE_SLICES = [0.20, 0.25, 0.30, 0.33, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60,
                0.65, 0.67, 0.68, 0.69, 0.70, 0.75, 0.80, 0.85, 0.90, 1.00]


def find_setting(doc, tier_key, name):
    for r in doc["tier_rank_67"][tier_key]:
        if r.get("name") == name:
            return r
    raise KeyError((tier_key, name))


def load_tab(man):
    meta = man["tables"]["mom_w24"]
    return np.load(meta["path"])


def base_events(tab, s, ctx):
    """Static signal events: entry threshold, non-time filters and spread cap."""
    e = s["entry"]
    f = s["filters"]
    mask = tab["score"] >= np.float32(e["threshold"])
    if f.get("avg_1h") == "above":
        mask &= tab["f60"] > 0
    elif f.get("avg_1h") == "below":
        mask &= tab["f60"] < 0
    if f.get("avg_4h") == "above":
        mask &= tab["f240"] > 0
    elif f.get("avg_4h") == "below":
        mask &= tab["f240"] < 0
    if f.get("trend_5m") == "up":
        mask &= tab["f5"] > 0
    elif f.get("trend_5m") == "down":
        mask &= tab["f5"] < 0
    if f.get("trend_15m") == "up":
        mask &= tab["f15"] > 0
    elif f.get("trend_15m") == "down":
        mask &= tab["f15"] < 0
    sp = ctx["spread_arr"]
    cap = float(f.get("spread_cap_pct", 100.0))
    mask &= np.where(np.isfinite(sp), sp, 1e9)[tab["coin"]] <= cap
    idx = np.flatnonzero(mask)
    return {
        "t": np.asarray(tab["t"][idx], dtype=np.int64),
        "coin": np.asarray(tab["coin"][idx], dtype=np.int64),
        "px": np.asarray(tab["px"][idx], dtype=np.float64),
        "score": np.asarray(tab["score"][idx], dtype=np.float64),
        "hour": np.asarray(tab["hour"][idx], dtype=np.int16),
    }


def simulate_fast(ev, ctx, goal, stop, hold, hour_start, hour_len, cooldown_min):
    """Same trade rules as contest_ladder_search.simulate_trades.

    The static signal events are already filtered.  This function only adds
    the funded hours, cooldown and exit, then runs the honest one-position
    exit engine.
    """
    t = ev["t"]; coins = ev["coin"]; px = ev["px"]; score = ev["score"]
    hour = ev["hour"]
    if hour_len < 24:
        m = ((hour - hour_start) % 24) < hour_len
        t = t[m]; coins = coins[m]; px = px[m]; score = score[m]
    n = len(t)
    if n == 0:
        return []
    Lv = ctx["Lv"]
    last_buy = {}
    trades = []
    i = 0
    while i < n:
        ti = int(t[i])
        j = i + 1
        while j < n and int(t[j]) == ti:
            j += 1
        best_k = -1
        best_sc = -1e18
        best_rank = 999
        for k in range(i, j):
            c = int(coins[k])
            if cooldown_min > 0 and ti - last_buy.get(c, -10**9) < cooldown_min:
                continue
            sc = float(score[k])
            rk = c
            if sc > best_sc or (sc == best_sc and rk < best_rank):
                best_k = k; best_sc = sc; best_rank = rk
        if best_k < 0:
            i = j
            continue
        c = int(coins[best_k])
        entry_px = float(px[best_k])
        if not np.isfinite(entry_px) or entry_px <= 0:
            i = j
            continue
        out = cls.eval_exit(ctx, c, ti, entry_px, goal, stop, hold)
        if out is None:
            i = j
            continue
        exit_t, exit_px, reason = out
        gross = exit_px / entry_px - 1.0
        net = gross - COST_RT
        if reason == "stop":
            worst_g = gross
        else:
            seg = Lv[c, ti + 1:exit_t + 1]
            lo_min = float(seg.min()) if len(seg) else exit_px
            if not np.isfinite(lo_min):
                lo_min = exit_px
            worst_g = min(gross, lo_min / entry_px - 1.0)
        worst_frac = min(0.0, worst_g - COST_RT)
        trades.append((ti, int(exit_t), c, float(net), float(worst_frac)))
        last_buy[c] = ti
        i = j
        while i < n and int(t[i]) <= exit_t:
            i += 1
    return trades


def contest_pass_rows(trades, depth_arr, P, starts):
    """Contest pass rows with actual pass minutes for the fixed contest rule."""
    if not trades:
        return [], 0, len(starts)
    a = np.asarray(trades, dtype=np.float64)
    ci = a[:, 2].astype(np.int64)
    et = a[:, 0].astype(np.int64)
    xt = a[:, 1].astype(np.int64)
    notion = np.minimum(float(P), depth_arr[ci])
    pnl = notion * a[:, 3]
    worst = notion * a[:, 4]
    T = len(pnl)
    cum = np.empty(T + 1, dtype=np.float64)
    cum[0] = 0.0
    np.cumsum(pnl, out=cum[1:])
    target = P * (1.0 + CONTEST_GOAL)
    floor = P * FLOOR
    passes = []
    floor_hits = 0
    no_target = 0
    for sm in starts:
        i0 = int(np.searchsorted(et, sm, side="left"))
        if i0 >= T:
            no_target += 1
            continue
        base = cum[i0]
        bb = P + cum[i0:T] - base
        ba = P + cum[i0 + 1:T + 1] - base
        fail = (bb + worst[i0:T] <= floor + EPS) | (ba <= floor + EPS)
        pas = ba >= target - EPS
        lim = T - i0
        kp = int(np.argmax(pas)) if pas.any() else lim
        kf = int(np.argmax(fail)) if fail.any() else lim
        if kp < kf:
            k = i0 + kp
            pm = int(xt[k])
            passes.append((int(sm), pm, (pm - int(sm)) / 1440.0))
        elif kf < lim:
            floor_hits += 1
        else:
            no_target += 1
    return passes, floor_hits, no_target


def build_configs(doc, tier_key, name, n_random, seed):
    """Deterministic trade-config grid: baseline, one-way slices, random/focus."""
    rec = find_setting(doc, tier_key, name)
    s = rec["setting"]
    f = s["filters"]
    x = s["exit"]
    base = (round(float(x["goal"]), 5), round(float(x["stop"]), 5),
            int(x["hold_min"]), int(f.get("hour_start", 0)),
            int(f.get("hour_len", 24)), int(f.get("cooldown_min", 0)))
    configs = [base]
    seen = {base}

    def add(cfg):
        cfg = (round(cfg[0], 5), round(cfg[1], 5), int(cfg[2]), int(cfg[3]),
               int(cfg[4]), int(cfg[5]))
        if cfg not in seen:
            seen.add(cfg)
            configs.append(cfg)

    # One-dimensional sweeps around the current rule.
    for g in GOALS:
        add((g, base[1], base[2], base[3], base[4], base[5]))
    for st in STOPS:
        add((base[0], st, base[2], base[3], base[4], base[5]))
    for h in HOLDS:
        add((base[0], base[1], h, base[3], base[4], base[5]))
    for hs, hl in HOURS:
        add((base[0], base[1], base[2], hs, hl, base[5]))
    for cd in COOLDOWNS:
        add((base[0], base[1], base[2], base[3], base[4], cd))

    rng = np.random.default_rng(seed)
    # Focused mutations around the current exit/time plus broad random search.
    for i in range(n_random):
        if i % 3 == 0:
            g = float(rng.choice([base[0], base[0] * 0.6, base[0] * 0.8,
                                  base[0] * 1.25, base[0] * 1.5]))
            st = float(rng.choice([base[1], base[1] * 0.6, base[1] * 0.8,
                                   base[1] * 1.25, base[1] * 1.5]))
            hold = int(rng.choice([base[2], 30, 60, 120, 180, 360, 480,
                                   720, 1080, 1440]))
            hs, hl = HOURS[int(rng.integers(0, len(HOURS)))]
            if rng.random() < 0.45:
                hs, hl = base[3], base[4]
            cd = int(rng.choice([base[5], 0, 5, 10, 15, 20, 30, 45,
                                 60, 90, 120]))
        else:
            g = float(GOALS[int(rng.integers(0, len(GOALS)))])
            st = float(STOPS[int(rng.integers(0, len(STOPS)))])
            hold = int(HOLDS[int(rng.integers(0, len(HOLDS)))])
            hs, hl = HOURS[int(rng.integers(0, len(HOURS)))]
            cd = int(COOLDOWNS[int(rng.integers(0, len(COOLDOWNS)))])
        g = float(np.clip(g, 0.004, 0.20))
        st = float(np.clip(st, 0.003, 0.08))
        add((g, st, hold, hs, hl, cd))
    return rec, s, base, configs


def eval_funded(trades, pass_rows, starts_count, P, slice_frac, depth_arr, pay_net):
    """Policy a funded accounts from contest pass minutes.  Returns metrics."""
    if not trades:
        return {
            "starts": starts_count, "funded_accounts": 0,
            "funded_wins_total": 0, "funded_wins_per_start": 0.0,
            "paychecks": 0, "paychecks_per_start": 0.0,
            "dollars_paid_net": 0.0, "net_dollars_per_start": 0.0,
            "accounts_streak_ge2": 0, "streak_pairs": 0,
            "longest_streak": 0, "starts_with_paycheck": 0,
            "median_days_to_first_paycheck": None,
            "floor_ended": 0, "floor_ended_pct_of_funded": 0.0,
            "floor_ended_pct_of_starts": 0.0,
            "alive_end": 0,
            "max_single_trade_loss_pct_principal": 0.0,
        }
    a = np.asarray(trades, dtype=np.float64)
    et = a[:, 0].astype(np.int64)
    xt = a[:, 1].astype(np.int64)
    ci = a[:, 2].astype(np.int64)
    net = a[:, 3]
    worst = a[:, 4]
    cap = float(slice_frac) * float(P)
    notion = np.minimum(cap, depth_arr[ci])
    pnl = (notion * net).tolist()
    wd = (notion * worst).tolist()
    max_single_loss_pct = round(100.0 * float(np.max(-(notion * worst))) / float(P), 3) if len(pnl) else 0.0
    et_l = et.tolist()
    xt_l = xt.tolist()
    M = len(pnl)
    floor = float(P) * FLOOR
    win_amount = float(P) * WIN_FRAC
    pay = float(P) * PAYCHECK_FRAC
    total_pc = 0
    accounts_ge2 = 0
    streak_pairs = 0
    longest = 0
    fails = 0
    first_days = []
    for sm, pm, _dpass in pass_rows:
        j0 = bisect.bisect_left(et_l, pm)
        bal = float(P)
        baseline = float(P)
        target = baseline + win_amount
        wins = 0
        first_pay = None
        failed = False
        for ti in range(j0, M):
            if bal + wd[ti] <= floor + EPS:
                failed = True
                break
            nb = bal + pnl[ti]
            if nb <= floor + EPS:
                failed = True
                break
            bal = nb
            if bal >= target - EPS:
                while bal >= target - EPS:
                    wins += 1
                    if first_pay is None:
                        first_pay = xt_l[ti]
                    bal -= pay
                    baseline = bal
                    target = baseline + win_amount
        total_pc += wins
        if wins >= 2:
            accounts_ge2 += 1
            streak_pairs += wins - 1
        if wins > longest:
            longest = wins
        if failed:
            fails += 1
        if first_pay is not None:
            first_days.append((first_pay - sm) / 1440.0)
    nacc = len(pass_rows)
    return {
        "starts": starts_count,
        "funded_accounts": nacc,
        "funded_wins_total": int(total_pc),
        "funded_wins_per_start": round(total_pc / starts_count, 4) if starts_count else 0.0,
        "paychecks": int(total_pc),
        "paychecks_per_start": round(total_pc / starts_count, 4) if starts_count else 0.0,
        "dollars_paid_net": round(total_pc * pay_net, 2),
        "net_dollars_per_start": round(total_pc * pay_net / starts_count, 2) if starts_count else 0.0,
        "accounts_streak_ge2": int(accounts_ge2),
        "streak_pairs": int(streak_pairs),
        "longest_streak": int(longest),
        "starts_with_paycheck": len(first_days),
        "median_days_to_first_paycheck": (
            round(float(np.median(first_days)), 2) if first_days else None),
        "floor_ended": int(fails),
        "floor_ended_pct_of_funded": round(100.0 * fails / nacc, 2) if nacc else 0.0,
        "floor_ended_pct_of_starts": round(100.0 * fails / starts_count, 2) if starts_count else 0.0,
        "alive_end": int(nacc - fails),
        "max_single_trade_loss_pct_principal": max_single_loss_pct,
    }


def funded_rank_metrics(x):
    """Map one funded-stage row onto the shared funded-paycheck metrics."""
    x = x or {}
    P = float(x.get("principal") or 0.0)
    starts = int(x.get("starts") or 0)
    net_paid = float(x.get("dollars_paid_net") or 0.0)
    fees = float(x.get("entry_fees_usd"))
    fees = fees if x.get("entry_fees_usd") is not None else _fs.entry_fee_usd(P) * starts
    return {
        "contest_passes": int(x.get("funded_accounts") or 0),
        "contest_pass_eligible": int(x.get("funded_accounts") or 0) > 0,
        "funded_accounts": int(x.get("funded_accounts") or 0),
        "paychecks": int(x.get("paychecks") or 0),
        "lifetime_net_paychecks_usd": round(net_paid - fees, 2),
        "accounts_streak_ge2": int(x.get("accounts_streak_ge2") or 0),
        "longest_streak": int(x.get("longest_streak") or 0),
        "streak_pairs": int(x.get("streak_pairs") or 0),
        "floor_survival_pct": 100.0 - float(x.get("floor_ended_pct_of_funded") or 0.0),
        "floor_survival_rate": 1.0 - float(x.get("floor_ended_pct_of_funded") or 0.0) / 100.0,
        "post_payout_buffer_pct_principal": float(
            x.get("post_payout_buffer_pct_principal")
            if x.get("post_payout_buffer_pct_principal") is not None
            else (15.0 if int(x.get("paychecks") or 0) > 0 else 0.0)),
        "median_days_to_first_paycheck": x.get("median_days_to_first_paycheck"),
    }


def rank_key(x):
    """Ascending funded-paycheck rank key (lower is better)."""
    return _fs.sort_key(funded_rank_metrics(x))


def desc_setting(s, base_filters, goal, stop, hold, hs, hl, cd, sl):
    f = base_filters
    bits = []
    if f.get("avg_1h") not in (None, "any"):
        bits.append("1h " + f["avg_1h"])
    if f.get("avg_4h") not in (None, "any"):
        bits.append("4h " + f["avg_4h"])
    if f.get("trend_5m") not in (None, "any"):
        bits.append("5m " + f["trend_5m"])
    if f.get("trend_15m") not in (None, "any"):
        bits.append("15m " + f["trend_15m"])
    hours = "all" if hl >= 24 else f"{hs:02d}-{(hs + hl) % 24:02d}"
    return (f"mom>={s['entry']['threshold']*100:.2f}%/24m; "
            + " ".join(bits)
            + f" h{hours} sp<={f.get('spread_cap_pct')}% cd{cd}; "
            + f"goal +{goal*100:.2f}%, stop -{stop*100:.2f}%, hold {hold}m, "
            + f"slice {sl*100:.0f}%")


def fmt_days(x):
    return f"{x:.2f}" if x is not None else "-"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", type=int, default=1800,
                    help="random trade configs per tier (default 1800)")
    ap.add_argument("--local-configs", type=int, default=800,
                    help="extra local configs around stage-1 leaders")
    ap.add_argument("--slices", type=str, default="",
                    help="comma slices for all configs; empty uses focused slices")
    args = ap.parse_args()
    t0 = time.time()
    man, ctx = cls.load_ctx()
    doc = json.loads((ROOT / "contest_ladder_search_2026_12_25.json").read_text(encoding="utf-8"))
    tab = load_tab(man)
    starts67 = cls.starts_for(ctx["N"], 2, 0)
    starts134 = cls.starts_for(ctx["N"], 1, 0)
    slices_arg = [float(x) for x in args.slices.split(",") if x.strip()] if args.slices else None
    print(f"cache N={ctx['N']} coins={len(ctx['coins'])} starts67={len(starts67)} "
          f"starts134={len(starts134)} configs={args.configs}", flush=True)

    tiers_out = []
    all_rows_by_tier = {}
    for idx, (tier_key, tier_label, P, name) in enumerate(SELECTION):
        t_tier = time.time()
        rec, s, base, configs = build_configs(doc, tier_key, name, args.configs,
                                              seed=2026122500 + idx * 17)
        ev = base_events(tab, s, ctx)
        # Contest stage is fixed.  Validate fast equals original once.
        contest_orig = cls.simulate_trades(tab, s, ctx)
        f = s["filters"]; x = s["exit"]
        fast_base = simulate_fast(ev, ctx, float(x["goal"]), float(x["stop"]),
                                  int(x["hold_min"]), int(f.get("hour_start", 0)),
                                  int(f.get("hour_len", 24)),
                                  int(f.get("cooldown_min", 0)))
        validation_equal = (contest_orig == fast_base)
        passes67, floor67, no67 = contest_pass_rows(
            contest_orig, ctx["depth_arr"], P, starts67)
        passes134, floor134, no134 = contest_pass_rows(
            contest_orig, ctx["depth_arr"], P, starts134)
        pay_net = P * PAYCHECK_FRAC * PLAYER_SHARE
        print(f"{tier_label} {name}: events={len(ev['t'])} contest_trades={len(contest_orig)} "
              f"pass67={len(passes67)}/{len(starts67)} pass134={len(passes134)}/{len(starts134)} "
              f"fast_equal={validation_equal}", flush=True)

        # Candidate slices per config: evaluate a compact set first; then refine
        # the best trade configs across all BASE_SLICES.
        if slices_arg is not None:
            stage1_slices = slices_arg
            stage2_slices = slices_arg
        else:
            stage1_slices = [0.33, 0.50, 0.67, 0.75, 1.00]
            stage2_slices = BASE_SLICES

        rows = []
        trade_cache = {}
        seen_sig = set()

        def eval_cfg(cfg, slices):
            goal, stop, hold, hs, hl, cd = cfg
            key = cfg
            trades = trade_cache.get(key)
            if trades is None:
                trades = simulate_fast(ev, ctx, goal, stop, hold, hs, hl, cd)
                trade_cache[key] = trades
            out_rows = []
            for sl in slices:
                m = eval_funded(trades, passes67, len(starts67), P, sl,
                                ctx["depth_arr"], pay_net)
                sig = (goal, stop, hold, hs, hl, cd, round(sl, 4))
                if sig in seen_sig:
                    continue
                seen_sig.add(sig)
                risk_pct = 100.0 * float(sl) * (float(stop) + COST_RT)
                row = {
                    "tier": tier_key, "tier_label": tier_label, "principal": P,
                    "name": name, "contest_setting": s, "contest_desc": rec["desc"],
                    "goal": goal, "stop": stop, "hold_min": hold,
                    "hour_start": hs, "hour_len": hl, "cooldown_min": cd,
                    "slice": round(float(sl), 4),
                    "slice_notional_cap": round(float(sl) * P, 2),
                    "one_trade_stop_risk_pct_principal": round(risk_pct, 3),
                    "stop_risk_safe": bool(risk_pct <= 3.0 + 1e-9),
                    "funded_desc": desc_setting(s, f, goal, stop, hold, hs, hl, cd, sl),
                    "is_current": bool(cfg == base and abs(sl - 1.0) < 1e-9),
                    "is_base_exit": bool(cfg == base),
                    "trades_full_tape": len(trades),
                    **m,
                }
                out_rows.append(row)
            return out_rows

        for cfg in configs:
            rows.extend(eval_cfg(cfg, stage1_slices))

        # Local search around the first-stage safe leaders.  One-dimensional
        # sweeps around the top three plus random multi-dimension moves around
        # the top ten.
        local_cfgs = []
        if args.local_configs > 0:
            rows_by_cfg0 = {}
            for r in rows:
                k = (r["goal"], r["stop"], r["hold_min"], r["hour_start"], r["hour_len"],
                     r["cooldown_min"])
                rows_by_cfg0.setdefault(k, []).append(r)
            ranked_safe = []
            for k, rr in rows_by_cfg0.items():
                sr = [r for r in rr if r["stop_risk_safe"]]
                if not sr:
                    continue
                ranked_safe.append((min(sr, key=rank_key), k))
            ranked_safe.sort(key=lambda z: rank_key(z[0]))
            top_cfgs = [k for _, k in ranked_safe[:10]]
            seen_local = set()

            def add_local(cfg):
                cfg = (round(float(cfg[0]), 5), round(float(cfg[1]), 5),
                       int(cfg[2]), int(cfg[3]), int(cfg[4]), int(cfg[5]))
                if cfg in seen_local:
                    return
                seen_local.add(cfg)
                local_cfgs.append(cfg)

            for bcfg in top_cfgs[:3]:
                g0, st0, h0, hs0, hl0, cd0 = bcfg
                for fac in (0.82, 0.91, 1.00, 1.10, 1.22):
                    add_local((g0 * fac, st0, h0, hs0, hl0, cd0))
                    add_local((g0, st0 * fac, h0, hs0, hl0, cd0))
                for hv in HOLDS:
                    if 0.3 * h0 <= hv <= 3.0 * h0 or hv == h0:
                        add_local((g0, st0, hv, hs0, hl0, cd0))
                for hs, hl in HOURS:
                    add_local((g0, st0, h0, hs, hl, cd0))
                for cdv in COOLDOWNS:
                    add_local((g0, st0, h0, hs0, hl0, cdv))
            rng_l = np.random.default_rng(2026122599 + idx * 31)
            tries = 0
            while len(local_cfgs) < args.local_configs and tries < args.local_configs * 20:
                tries += 1
                bcfg = top_cfgs[int(rng_l.integers(0, len(top_cfgs)))]
                g0, st0, h0, hs0, hl0, cd0 = bcfg
                g = g0 * float(rng_l.choice([0.80, 0.90, 0.96, 1.04, 1.10, 1.20]))
                st = st0 * float(rng_l.choice([0.80, 0.90, 0.96, 1.04, 1.10, 1.20]))
                if rng_l.random() < 0.5:
                    cand_h = [hv for hv in HOLDS if 0.4 * h0 <= hv <= 2.5 * h0]
                    h = int(rng_l.choice(cand_h)) if cand_h else h0
                else:
                    h = h0
                if rng_l.random() < 0.35:
                    hs, hl = HOURS[int(rng_l.integers(0, len(HOURS)))]
                else:
                    hs, hl = hs0, hl0
                if rng_l.random() < 0.6:
                    cdv = 0 if rng_l.random() < 0.25 else int(rng_l.choice(COOLDOWNS))
                else:
                    cdv = cd0
                g = float(np.clip(g, 0.004, 0.20))
                st = float(np.clip(st, 0.003, 0.08))
                add_local((g, st, h, hs, hl, cdv))
            for cfg in local_cfgs:
                rows.extend(eval_cfg(cfg, stage1_slices))

        # Pick top configs for slice refinement: top 60 by rank + top 30 lowest
        # floor-ended rate among configs with at least one paycheck + all configs
        # that are current baseline exit.
        rows_by_cfg = {}
        for r in rows:
            k = (r["goal"], r["stop"], r["hold_min"], r["hour_start"], r["hour_len"],
                 r["cooldown_min"])
            rows_by_cfg.setdefault(k, []).append(r)
        ranked_cfgs = sorted(rows_by_cfg.items(),
                             key=lambda kv: rank_key(sorted(kv[1], key=rank_key)[0]))
        cut_cfgs = [k for k, _ in ranked_cfgs[:60]]
        by_floor = []
        for k, rr in rows_by_cfg.items():
            best_r = sorted(rr, key=rank_key)[0]
            if best_r["paychecks"] > 0:
                by_floor.append((best_r["floor_ended_pct_of_funded"], k))
        by_floor.sort()
        for _, k in by_floor[:30]:
            if k not in cut_cfgs:
                cut_cfgs.append(k)
        if base not in cut_cfgs:
            cut_cfgs.append(base)
        for cfg in cut_cfgs:
            rows.extend(eval_cfg(cfg, stage2_slices))

        # Dedupe and sort all tested settings for this tier/rule.
        rows_dedup = []
        seen2 = set()
        for r in rows:
            sig = (r["goal"], r["stop"], r["hold_min"], r["hour_start"],
                   r["hour_len"], r["cooldown_min"], round(r["slice"], 4))
            if sig in seen2:
                continue
            seen2.add(sig)
            rows_dedup.append(r)
        rows_dedup.sort(key=rank_key)
        for i, r in enumerate(rows_dedup, 1):
            r["rank_67_all"] = i
        safe_rows = [r for r in rows_dedup if r["stop_risk_safe"]]
        for i, r in enumerate(safe_rows, 1):
            r["rank_67_safe"] = i
        top = sorted(safe_rows, key=rank_key)[:15]
        # Best rule per tier/rule: top ranked setting whose single stop cannot
        # break the -3% floor (at stop + round-trip cost).
        best = sorted(safe_rows, key=rank_key)[0]
        # Floor cutter near the top: lowest floor-ended rate among safe settings
        # with at least 90% of the best paychecks.
        fc_pool = [r for r in safe_rows if r["paychecks"] >= max(1, math.ceil(0.9 * best["paychecks"] - 1e-9))]
        floor_cutter = sorted(fc_pool, key=lambda r: (
            r["floor_ended_pct_of_funded"], -r["paychecks_per_start"],
            r["median_days_to_first_paycheck"] if r["median_days_to_first_paycheck"] is not None
            else float("inf")))[0]
        # Current baseline = contest exit/time/cd with slice 1.0.
        current = next((r for r in rows_dedup if r["is_current"]), None)
        if current is None:
            # Evaluate explicitly if not in grid.
            cur_rows = eval_cfg(base, [1.0])
            current = cur_rows[0]
            rows_dedup.append(current)
            rows_dedup.sort(key=rank_key)
            for i, r in enumerate(rows_dedup, 1):
                r["rank_67_all"] = i
            safe_rows = [r for r in rows_dedup if r["stop_risk_safe"]]
            for i, r in enumerate(safe_rows, 1):
                r["rank_67_safe"] = i
            top = sorted(safe_rows, key=rank_key)[:15]
            best = sorted(safe_rows, key=rank_key)[0]
            fc_pool = [r for r in safe_rows if r["paychecks"] >= max(1, math.ceil(0.9 * best["paychecks"] - 1e-9))]
            floor_cutter = sorted(fc_pool, key=lambda r: (
                r["floor_ended_pct_of_funded"], -r["paychecks_per_start"],
                r["median_days_to_first_paycheck"] if r["median_days_to_first_paycheck"] is not None
                else float("inf")))[0]

        # Run 134-start robustness on best, current, floor cutter and top 15.
        robust_targets = []
        seen_t = set()
        for r in [best, current, floor_cutter] + top:
            sig = (r["goal"], r["stop"], r["hold_min"], r["hour_start"],
                   r["hour_len"], r["cooldown_min"], round(r["slice"], 4))
            if sig not in seen_t:
                seen_t.add(sig)
                robust_targets.append(r)
        robust_rows = []
        for r in robust_targets:
            cfg = (r["goal"], r["stop"], r["hold_min"], r["hour_start"],
                   r["hour_len"], r["cooldown_min"])
            trades = trade_cache.get(cfg)
            if trades is None:
                trades = simulate_fast(ev, ctx, *cfg)
                trade_cache[cfg] = trades
            m134 = eval_funded(trades, passes134, len(starts134), P, r["slice"],
                               ctx["depth_arr"], pay_net)
            r["metrics_134"] = m134
            robust_rows.append({**r, **{f"r134_{k}": v for k, v in m134.items()}})
        # Attach 134 metrics to all rows that were evaluated? current/best/top done.
        print(f"  evaluated settings={len(rows_dedup)} trade_configs={len(trade_cache)} "
              f"best: payoff pc/start={best['paychecks_per_start']:.3f} "
              f"streak2={best['accounts_streak_ge2']} floor={best['floor_ended_pct_of_funded']:.1f}% "
              f"({best['funded_desc']}) time={time.time()-t_tier:.1f}s", flush=True)

        tier_out = {
            "tier": tier_key, "tier_label": tier_label, "principal": P,
            "name": name,
            "contest_setting": rec["setting"], "contest_desc": rec["desc"],
            "expected_contest_passes_67": rec["passes"],
            "contest_passes_67": len(passes67),
            "contest_passes_134": len(passes134),
            "contest_floor_67": floor67, "contest_no_target_67": no67,
            "contest_floor_134": floor134, "contest_no_target_134": no134,
            "validation_fast_matches_original": validation_equal,
            "settings_tested": len(rows_dedup),
            "best": best,
            "best_unsafe_overall": rows_dedup[0],
            "floor_cutter_80pct": floor_cutter,
            "current": current,
            "top15": top,
            "robustness_134": robust_rows,
            "all_settings": rows_dedup,
        }
        tiers_out.append(tier_out)
        all_rows_by_tier[f"{tier_key}:{name}"] = rows_dedup

    out = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "paper_only": True,
        "live_rule_changed": False,
        "assumptions": {
            "engine": "honest 1-minute bars; stop fills min(open, stop); goal fills max(open, goal); stop wins same-minute tie; one position at a time",
            "cost": "0.08% round trip, no commission",
            "notional": "min(slice * principal, median hourly turnover / 12); slice is fraction of tier principal",
            "starts": "67 starts every 2 days primary; 134 starts every 1 day robustness",
            "contest": "+12% before -3% floor, no time limit; pass starts fresh funded account at principal P with no new fee",
            "funded_floor": "fixed at 0.97 * principal for the whole funded account",
            "funded_win": "balance rises +24% of principal above cycle start balance; next cycle starts from balance after paycheck",
            "payout": "policy a: 12% of principal gross paycheck deducted at each win; player keeps 80% (9.6% of principal net)",
            "ranking": "funded_score order: net paychecks after entry fees, 2+ win streak accounts/longest streak, floor survival (lowest floor-ended %), post-payout buffer; contest pass is a prerequisite only; chronological paths only",
            "ranking": "paychecks per start, then number of funded accounts with a streak of two or more wins, then median days to first paycheck; lower floor-ended rate breaks exact ties, then longest streak and streak pairs",
            "floor_first_class": "floor-ended rate is among funded accounts (contest passes) unless stated otherwise",
        },
        "data": {"window": doc["window"], "coins": len(ctx["coins"]),
                 "cache": str(cls.TMP), "starts67": len(starts67),
                 "starts134": len(starts134)},
        "tiers": tiers_out,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    # Report
    L = []
    A = L.append
    A("# Funded-stage tune with contest entry fixed — 2026-12-25")
    A("")
    A("Paper test only. No live setting, config, cache, bot or book was changed.")
    A("")
    A(f"Data: {len(ctx['coins'])} usable coins; {doc['window']['start_utc']} -> {doc['window']['end_utc']} UTC. Cost 0.08% round trip, no commission. Honest 1-minute bars: stop fills min(open, stop), goal fills max(open, goal), stop wins a same-minute tie. One position at a time. Funded notional = min(slice x principal, median hourly turnover / 12). Starts: 67 per tier (every 2 days), plus 134-start check (every 1 day).")
    A("")
    A("Contest stage stays fixed. Funded stage uses the same entry signal and static filters, with its own goal, stop, hold, hours, cooldown and slice. Funded floor is fixed at `0.97 * principal`. Policy a: at each +24% of principal funded win, pay 12% of principal gross (9.6% net to player), keep the buffer, and start the next win cycle from the post-paycheck balance. One funded win = one paycheck under policy a.")
    A("")
    A("## Summary")
    A("")
    A("| Tier | Contest rule | Settings tested | Best funded rule | Paychecks / start (67) | Back-to-back accounts (67) | Longest streak | Floor ended (67) | Current floor ended | Best floor ended |")
    A("|---|---|---:|---|---:|---:|---:|---:|---:|---:|")
    for t in tiers_out:
        b = t["best"]; c = t["current"]
        A(f"| {t['tier_label']} | {t['name']} | {t['settings_tested']} | `{b['funded_desc']}` | {b['paychecks_per_start']:.3f} | {b['accounts_streak_ge2']} | {b['longest_streak']} | {b['floor_ended']}/{b['funded_accounts']} ({b['floor_ended_pct_of_funded']:.1f}%) | {c['floor_ended']}/{c['funded_accounts']} ({c['floor_ended_pct_of_funded']:.1f}%) | {b['floor_ended_pct_of_funded']:.1f}% |")
    A("")
    A("## Best versus current, per tier")
    A("")
    for t in tiers_out:
        b = t["best"]; c = t["current"]; fc = t["floor_cutter_80pct"]
        A(f"### {t['tier_label']} — contest {t['name']}")
        A("")
        A(f"`{t['contest_desc']}`")
        A("")
        A("| Rule | Goal | Stop | Hold | Hours | Cooldown | Slice | Paychecks / start | Paychecks | Net $ / start | Net $ total | Back-to-back accounts | Longest streak | Floor ended | Median days to first paycheck |")
        A("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        rlist = [("Best ranked 67", b)]
        if (fc["goal"], fc["stop"], fc["hold_min"], fc["hour_start"], fc["hour_len"], fc["cooldown_min"], fc["slice"]) != (b["goal"], b["stop"], b["hold_min"], b["hour_start"], b["hour_len"], b["cooldown_min"], b["slice"]):
            rlist.append(("Floor cutter 67", fc))
        rlist.append(("Current 67", c))
        for label, r in rlist:
            hrs = "all" if r['hour_len']>=24 else f"{r['hour_start']:02d}-{(r['hour_start']+r['hour_len'])%24:02d}"
            A(f"| {label} | +{r['goal']*100:.2f}% | -{r['stop']*100:.2f}% | {r['hold_min']}m | {hrs} | {r['cooldown_min']}m | {r['slice']*100:.0f}% | {r['paychecks_per_start']:.3f} | {r['paychecks']} | ${r['net_dollars_per_start']:,.2f} | ${r['dollars_paid_net']:,.2f} | {r['accounts_streak_ge2']} | {r['longest_streak']} | {r['floor_ended']}/{r['funded_accounts']} ({r['floor_ended_pct_of_funded']:.1f}%) | {fmt_days(r['median_days_to_first_paycheck'])} |")
        m134b = b.get("metrics_134") or {}
        m134fc = fc.get("metrics_134") or {}
        m134c = c.get("metrics_134") or {}
        A("")
        if m134b:
            A(f"- 134-start best ranked: {m134b['paychecks']}/{m134b['starts']} starts paid ({m134b['paychecks_per_start']:.3f}/start), back-to-back accounts {m134b['accounts_streak_ge2']}, longest streak {m134b['longest_streak']}, floor ended {m134b['floor_ended']}/{m134b['funded_accounts']} ({m134b['floor_ended_pct_of_funded']:.1f}%), median days to first paycheck {fmt_days(m134b['median_days_to_first_paycheck'])}.")
        if m134fc and fc is not b:
            A(f"- 134-start floor cutter: {m134fc['paychecks']}/{m134fc['starts']} starts paid ({m134fc['paychecks_per_start']:.3f}/start), back-to-back accounts {m134fc['accounts_streak_ge2']}, longest streak {m134fc['longest_streak']}, floor ended {m134fc['floor_ended']}/{m134fc['funded_accounts']} ({m134fc['floor_ended_pct_of_funded']:.1f}%), median days to first paycheck {fmt_days(m134fc['median_days_to_first_paycheck'])}.")
        if m134c:
            A(f"- 134-start current: {m134c['paychecks']}/{m134c['starts']} starts paid ({m134c['paychecks_per_start']:.3f}/start), back-to-back accounts {m134c['accounts_streak_ge2']}, longest streak {m134c['longest_streak']}, floor ended {m134c['floor_ended']}/{m134c['funded_accounts']} ({m134c['floor_ended_pct_of_funded']:.1f}%), median days to first paycheck {fmt_days(m134c['median_days_to_first_paycheck'])}.")
        A("")
        A("Top 10 funded settings at 67 starts:")
        A("")
        A("| Rank | Goal | Stop | Hold | Hours | CD | Slice | Paychecks / start | Back-to-back accounts | Longest streak | Floor ended | Median days |")
        A("|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|")
        for r in t["top15"][:10]:
            hrs = "all" if r["hour_len"] >= 24 else f"{r['hour_start']:02d}-{(r['hour_start']+r['hour_len'])%24:02d}"
            A(f"| {r['rank_67_safe']} | +{r['goal']*100:.2f}% | -{r['stop']*100:.2f}% | {r['hold_min']}m | {hrs} | {r['cooldown_min']}m | {r['slice']*100:.0f}% | {r['paychecks_per_start']:.3f} | {r['accounts_streak_ge2']} | {r['longest_streak']} | {r['floor_ended']}/{r['funded_accounts']} ({r['floor_ended_pct_of_funded']:.1f}%) | {fmt_days(r['median_days_to_first_paycheck'])} |")
        # Which tested settings cut floor most (with at least one paycheck).
        paid_rows = [r for r in t["all_settings"] if r["paychecks"] > 0]
        paid_rows.sort(key=lambda r: (r["floor_ended_pct_of_funded"],
                                      -r["paychecks_per_start"],
                                      r["floor_ended"]))
        A("")
        A("Lowest floor-ended rates among settings with at least one paycheck:")
        A("")
        A("| Goal | Stop | Hold | Hours | CD | Slice | Floor ended | Paychecks / start |")
        A("|---:|---:|---:|---|---:|---:|---:|---:|")
        for r in paid_rows[:5]:
            hrs = "all" if r["hour_len"] >= 24 else f"{r['hour_start']:02d}-{(r['hour_start']+r['hour_len'])%24:02d}"
            A(f"| +{r['goal']*100:.2f}% | -{r['stop']*100:.2f}% | {r['hold_min']}m | {hrs} | {r['cooldown_min']}m | {r['slice']*100:.0f}% | {r['floor_ended']}/{r['funded_accounts']} ({r['floor_ended_pct_of_funded']:.1f}%) | {r['paychecks_per_start']:.3f} |")
        A("")
    A("## Contract sizes for bigger stops")
    A("")
    A("To keep a single stop at or under 3% of principal, funded notional must be at most `3% * principal / (stop + 0.08% round-trip cost)`. This ignores gap risk below the stop line; the honest engine fills `min(open, stop)` and can lose more on a gap.")
    A("")
    A("Reference for a -4% stop: max safe slice = 73.5% with the 0.08% round-trip cost (or 75% before cost). Max notional: $1,000 tier $735 ($750 before cost); $10,000 tier $7,352 ($7,500); $25,000 tier $18,382 ($18,750); $100,000 tier $73,529 ($75,000).")
    A("")
    A("| Tier | Rule | Principal | Stop | Max safe slice | Max safe notional | Chosen slice | Chosen max notional | Worst observed one-trade loss at chosen slice |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for t in tiers_out:
        P = t["principal"]; b = t["best"]; fc = t["floor_cutter_80pct"]
        for label, r in (("Best ranked", b), ("Floor cutter", fc)):
            if label == "Floor cutter" and (fc["goal"], fc["stop"], fc["hold_min"], fc["hour_start"], fc["hour_len"], fc["cooldown_min"], fc["slice"]) == (b["goal"], b["stop"], b["hold_min"], b["hour_start"], b["hour_len"], b["cooldown_min"], b["slice"]):
                continue
            safe_best = P * 0.03 / (r["stop"] + COST_RT)
            A(f"| {t['tier_label']} | {label} | ${P:,.0f} | -{r['stop']*100:.2f}% | {100*0.03/(r['stop']+COST_RT):.1f}% | ${math.floor(safe_best):,.0f} | {r['slice']*100:.0f}% | ${r['slice_notional_cap']:,.0f} | {r.get('max_single_trade_loss_pct_principal',0):.2f}% |")
    A("")
    A("## Notes")
    A("")
    A("- Ranking: paychecks per start, then number of funded accounts with a streak of two or more wins, then median days to first paycheck; lower floor-ended rate breaks exact ties, then longest streak and streak pairs. Only settings whose single stop plus round-trip cost is at most 3% of principal are eligible for the best pick; all tested settings are kept in the JSON with a `stop_risk_safe` flag.")
    A("- Floor cutter = lowest floor-ended rate among safe settings with at least 90% of the best-ranked paychecks. It is shown separately so the floor rate is treated as a first-class number.")
    A("- The current baseline is the contest exit/hours/cooldown with 100% slice, matching the previous calibration. Its per-trade stop risk is shown in its row; where it exceeds 3%, the current baseline itself can break the floor in one trade.")
    A("- Worst observed one-trade loss uses the honest stop fill min(open, stop); a gap below the stop can lose more than the nominal stop.")
    A("- Full settings list and top ranks are in the JSON. All tested settings were run on 67 starts; the best, current and top settings were run on 134 starts.")
    A("")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.name} and {OUT_MD.name} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
