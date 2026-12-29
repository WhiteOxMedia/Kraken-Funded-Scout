#!/usr/bin/env python3
"""Block-bootstrap contest extension under TWO contest rules (PAPER ONLY).

Reuses the exact extension method from paper_extension_bootstrap_2026_12_29:
  - fixed real extension snapshot to 2026-12-29 18:10 UTC (1,014 bars)
  - 5 whole original days per block, 134 possible block starts (days 0..133)
  - blocks drawn uniformly with replacement
  - 20 runs per unfinished attempt per tier
  - 4x original tape cap from attempt start
  - same seed rule: sha256('2026-12-29|tier|start_day|run_idx')[:16]
  - deterministic outcomes before bootstrap repeated in all 20 runs
  - denominator 138 starts x 20 runs = 2,760 attempt-runs per tier/rule

Rule sets:
  live: live exits goal +3.022%, stop -2.671%, hold 1127m; sizes 25/50/20/5%
        of equity capped by $5,000 slot and cash; live slots 1/2/5/20.
  solved_slot: one whole $5,000 slot (cash-capped), stop 2.90%, goal +5.0%,
        hold 240m, size_frac 0 (the previously used per-tier solved setting).

No live change, no restart, no new live rule. Old extension files untouched.
All rows paper:true, sent:false, phone_push:false.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import sqlite3
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SB = Path(r"C:/Users/birds/Workspace/scout_sandbox")
DB = Path(r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
sys.path.insert(0, str(SB))
import paper_extension_bootstrap_2026_12_29 as base
import paper_accounting_settlement_2026_12_29 as s

OUT_JSON = SB / "paper_extension_bootstrap_liverule_2026_12_29.json"
OUT_JOURNAL = SB / "paper_extension_bootstrap_liverule_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_extension_bootstrap_liverule_2026_12_29_report.md"
PRIOR_EXT = SB / "paper_extension_bootstrap_2026_12_29.json"
PRIOR_LADDER = SB / "paper_ladder_settled_2026_12_29.json"
PRIOR_FRESH = SB / "paper_contest_fresh_daily_2026_12_29.json"

T = int(base.T)
COINS = list(base.COINS)
STARTS = list(base.STARTS)
RUNS = int(base.RUNS)
NWORKERS = 8
FEES = {"1k": 20.0, "10k": 90.0, "25k": 250.0, "100k": 1000.0}
TIERS = ("1k", "10k", "25k", "100k")
RULES = ("live", "solved_slot")
PRINCIPALS = {"1k": 1000.0, "10k": 10000.0, "25k": 25000.0, "100k": 100000.0}


def flags():
    return {"paper": True, "sent": False, "phone_push": False}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def rule_cfg(rule, tn):
    P = PRINCIPALS[tn]
    if rule == "live":
        size = {"1k": 0.25, "10k": 0.50, "25k": 0.20, "100k": 0.05}[tn]
        slots = {"1k": 1, "10k": 2, "25k": 5, "100k": 20}[tn]
        return {
            "rule": "live", "tier": tn, "principal": P,
            "slots": slots, "slot_usd": 5000.0, "size_frac": size,
            "stop": 0.02671, "goal": 0.03022, "hold": 1127,
            "label": f"live: goal +3.022%, stop -2.671%, hold 1127m, {size*100:.0f}% size, {slots} slot(s), $5,000 cap",
            **flags(),
        }
    return {
        "rule": "solved_slot", "tier": tn, "principal": P,
        "slots": 1, "slot_usd": 5000.0, "size_frac": 0.0,
        "stop": 0.029, "goal": 0.050, "hold": 240,
        "label": "solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m",
        **flags(),
    }


def load_extended_tape_cutoff(max_ts):
    t0 = time.time()
    bars, px, sig_lists = base.s.pf.load_main()
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    E = int((max_ts - base.END_TS) // 60)
    ext = {c: {k: np.zeros(E, dtype=np.float32) for k in "OHLCV"} for c in COINS}
    rows = con.execute(
        "select pair,ts,open,high,low,close,volume from ohlcv1m where ts>? and ts<=? order by ts",
        (base.END_TS, max_ts)).fetchall()
    filled = 0
    for pair, ts, o, h, l, cl, v in rows:
        if pair not in ext:
            continue
        i = (int(ts) - (base.END_TS + 60)) // 60
        if 0 <= i < E and cl:
            ext[pair]["O"][i] = o or cl; ext[pair]["H"][i] = h or cl
            ext[pair]["L"][i] = l or cl; ext[pair]["C"][i] = cl
            ext[pair]["V"][i] = float(v or 0)
    con.close()
    for c in COINS:
        last = (float(bars[c]["O"][T - 1]), float(bars[c]["H"][T - 1]),
                float(bars[c]["L"][T - 1]), float(bars[c]["C"][T - 1]))
        for i in range(E):
            if ext[c]["C"][i] <= 0:
                ext[c]["O"][i], ext[c]["H"][i], ext[c]["L"][i], ext[c]["C"][i] = last
                ext[c]["V"][i] = 0.0
                filled += 1
            else:
                last = (float(ext[c]["O"][i]), float(ext[c]["H"][i]),
                        float(ext[c]["L"][i]), float(ext[c]["C"][i]))
    for c in COINS:
        for k in "OHLCV":
            bars[c][k] = np.concatenate([bars[c][k].astype(np.float32), ext[c][k].astype(np.float32)])
    N0 = T + E
    px_ext = {}
    for c in COINS:
        p = np.array(px[c], dtype=np.float64)
        last = float(p[T - 1]) if np.isfinite(p[T - 1]) else float(bars[c]["C"][T - 1])
        pe = np.empty(E, dtype=np.float64)
        V = bars[c]["V"]; C = bars[c]["C"]
        for i in range(T, N0):
            if V[i] > 0 and C[i] > 0:
                last = float(C[i])
            pe[i - T] = last
        px_ext[c] = np.concatenate([p, pe])
    sig_by_t = s.build_sig_by_t(sig_lists)
    orig_sig_by_t = {k: list(v) for k, v in sig_by_t.items()}
    for c in COINS:
        if s.fx.spread_pct(c) > s.fx.SPREAD_CAP_PCT:
            continue
        C = bars[c]["C"].astype(np.float64); PX = px_ext[c]
        cs = np.concatenate([[0.0], np.cumsum(C)])
        ii = np.arange(T, N0)
        avg = (cs[ii + 1] - cs[ii - 59] - C[ii] + PX[ii]) / 60.0
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = PX[ii] / C[ii - 24] - 1.0
        ok = (C[ii] > 0) & (C[ii - 24] > 0) & (PX[ii] > avg) & \
             (PX[ii] < C[ii - 5]) & (ratio >= s.fx.MV)
        for local in np.flatnonzero(ok):
            sig_by_t.setdefault(T + int(local), []).append(c)
    info = {
        "original_minutes_T": T, "original_end_utc": iso(base.END_TS),
        "real_extension_start_utc": iso(base.END_TS + 60),
        "real_extension_end_utc": iso(max_ts), "real_extension_end_ts": int(max_ts),
        "real_extension_minutes": E,
        "real_extension_missing_bars_forward_filled": filled,
        "real_extension_rows_in_db": len(rows),
        "combined_minutes_N0": N0,
        "snapshot_note": "fixed to the same real-extension end timestamp as paper_extension_bootstrap_2026_12_29",
        **flags(),
    }
    print("loaded extended tape", round(time.time() - t0, 1), "s", info, flush=True)
    return bars, px_ext, sig_by_t, orig_sig_by_t, E, N0, info


def main():
    t0 = time.time()
    prior_ext = json.load(open(PRIOR_EXT, encoding="utf-8"))
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}
    prior_tier_ext = {r["tier"]: r for r in prior_ext["tier_extension_results"]}
    cutoff = int(prior_ext["real_extension"]["real_extension_end_ts"])
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = load_extended_tape_cutoff(cutoff)
    ev_orig_T = np.array(sorted([k for k in sig_by_t.keys() if k < T]), dtype=np.int64)
    ev_ext_local = np.array(sorted([k - T for k in sig_by_t.keys() if k >= T]), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)

    keys = [(rule, tn) for rule in RULES for tn in TIERS]
    data = {}
    all_tasks = []
    for rule, tn in keys:
        cfg = rule_cfg(rule, tn)
        P = cfg["principal"]
        ts = time.time()
        det_pass_days = []
        orig_pass = orig_loss = orig_unres = 0
        orig_pass_days = []
        real_pass = real_loss = real_unres = 0
        unres_states = []
        for st in STARTS:
            start_day = st // 1440
            resT = base.run_window(
                bars, px, sig_by_t, ev_orig_T, st, T, {"cash": P, "openp": [], "last_entry": {}},
                target=P * 1.12, floor=P * 0.97, goal=cfg["goal"], stop=cfg["stop"],
                hold=cfg["hold"], slots=cfg["slots"], slot_usd=cfg["slot_usd"], size_frac=cfg["size_frac"])
            if resT["outcome"] == "target":
                orig_pass += 1
                orig_pass_days.append((resT["end_idx"] - st) / 1440.0)
                det_pass_days.append((resT["end_idx"] - st) / 1440.0)
                continue
            if resT["outcome"] == "loss":
                orig_loss += 1
                continue
            orig_unres += 1
            state_ext = {
                "cash": resT["cash"],
                "openp": [dict(p, entry_i=p["entry_i"] - T) for p in resT["openp"]],
                "last_entry": {c: v - T for c, v in resT["last_entry"].items()},
            }
            resE = base.run_window(
                bars, px, sig_by_t, ev_ext_local, 0, E, state_ext,
                target=P * 1.12, floor=P * 0.97, goal=cfg["goal"], stop=cfg["stop"],
                hold=cfg["hold"], slots=cfg["slots"], slot_usd=cfg["slot_usd"],
                size_frac=cfg["size_frac"], idx_map=idx_ext)
            if resE["outcome"] == "target":
                real_pass += 1
                det_pass_days.append((T + resE["end_idx"] - st) / 1440.0)
                continue
            if resE["outcome"] == "loss":
                real_loss += 1
                continue
            real_unres += 1
            state_boot = {
                "cash": resE["cash"],
                "openp": [dict(p, entry_i=p["entry_i"] - E) for p in resE["openp"]],
                "last_entry": {c: v - E for c, v in resE["last_entry"].items()},
            }
            allowed = int(st + base.MAX_MULT * T - N0)
            if allowed <= 0:
                unres_states.append({"start_day": start_day, "start_i": st, "allowed": 0, **flags()})
                continue
            for run_idx in range(RUNS):
                seed = base.make_seed(tn, start_day, run_idx)
                # Same seed per (tier, start_day, run_idx) across the two rule sets.
                task_key = f"{tn}|{rule}"
                all_tasks.append((task_key, start_day, run_idx, st, state_boot, allowed, cfg, N0, seed))
            unres_states.append({"start_day": start_day, "start_i": st, "allowed": allowed, **flags()})
        data[(rule, tn)] = {
            "cfg": cfg, "det_pass_days": det_pass_days,
            "orig_pass": orig_pass, "orig_loss": orig_loss, "orig_unres": orig_unres,
            "orig_pass_days": orig_pass_days,
            "real_pass": real_pass, "real_loss": real_loss, "real_unres": real_unres,
            "unres_states": unres_states,
            "det_passes": orig_pass + real_pass, "det_losses": orig_loss + real_loss,
        }
        print("PHASE", rule, tn, "orig", orig_pass, orig_loss, orig_unres,
              "real", real_pass, real_loss, real_unres, "unres", len(unres_states),
              "tasks", len(unres_states) * RUNS, "sec", round(time.time() - ts, 1), flush=True)

    # Shared arrays for bootstrap workers (exact same worker code as prior extension).
    ts = time.time()
    O = np.stack([bars[c]["O"] for c in COINS]).astype(np.float32)
    H = np.stack([bars[c]["H"] for c in COINS]).astype(np.float32)
    L = np.stack([bars[c]["L"] for c in COINS]).astype(np.float32)
    C = np.stack([bars[c]["C"] for c in COINS]).astype(np.float32)
    V = np.stack([bars[c]["V"] for c in COINS]).astype(np.float32)
    PX = np.stack([np.asarray(px[c]) for c in COINS]).astype(np.float64)
    SIG = np.zeros((len(COINS), T), dtype=np.uint8)
    idx_coin = {c: i for i, c in enumerate(COINS)}
    for j, cs in orig_sig.items():
        if 0 <= int(j) < T:
            for c in cs:
                SIG[idx_coin[c], int(j)] = 1
    specs = {}
    handles = []
    base._put_shm("O", O, specs, handles)
    base._put_shm("H", H, specs, handles)
    base._put_shm("L", L, specs, handles)
    base._put_shm("C", C, specs, handles)
    base._put_shm("V", V, specs, handles)
    base._put_shm("px", PX, specs, handles)
    base._put_shm("sig", SIG, specs, handles)
    del O, H, L, C, V, PX, SIG
    boot_rows = []
    try:
        print("BOOT tasks", len(all_tasks), "workers", NWORKERS, "prep sec", round(time.time() - ts, 1), flush=True)
        with mp.Pool(processes=NWORKERS, initializer=base.init_worker, initargs=(specs,)) as pool:
            n = 0
            for row in pool.imap_unordered(base.worker_boot, all_tasks, chunksize=1):
                boot_rows.append(row)
                n += 1
                if n % 400 == 0:
                    print(" BOOT done", n, "/", len(all_tasks), "elapsed", round(time.time() - ts, 1), flush=True)
        print("BOOT all done", len(boot_rows), "sec", round(time.time() - ts, 1), flush=True)
    finally:
        for shm in handles:
            try:
                shm.close(); shm.unlink()
            except Exception:
                pass

    # Aggregate results by (rule, tier).
    for rule, tn in keys:
        td = data[(rule, tn)]
        tag = f"{tn}|{rule}"
        rows = [r for r in boot_rows if r["tier"] == tag]
        td["boot_rows"] = rows
        td["boot_passes"] = sum(1 for r in rows if r["outcome"] == "target")
        td["boot_losses"] = sum(1 for r in rows if r["outcome"] == "loss")
        td["boot_unres"] = sum(1 for r in rows if r["outcome"] == "unresolved")
        td["boot_pass_days"] = [r["days_total"] for r in rows if r["outcome"] == "target"]
        den = len(STARTS) * RUNS
        td["den"] = den
        td["weighted_passes"] = td["det_passes"] * RUNS + td["boot_passes"]
        td["weighted_losses"] = td["det_losses"] * RUNS + td["boot_losses"]
        td["pass_share"] = td["weighted_passes"] / den
        td["floor_share"] = td["weighted_losses"] / den
        td["cap_share"] = td["boot_unres"] / den
        pass_days = td["det_pass_days"] * RUNS + td["boot_pass_days"]
        td["median_days_to_pass"] = round(float(statistics.median(pass_days)), 6) if pass_days else None
        td["mean_days_to_pass"] = round(float(statistics.mean(pass_days)), 6) if pass_days else None
        orig_den = len(STARTS)
        td["orig_pass_share"] = td["orig_pass"] / orig_den
        td["orig_floor_share"] = td["orig_loss"] / orig_den
        td["orig_unres_share"] = td["orig_unres"] / orig_den
        td["orig_median_days_to_pass"] = round(float(statistics.median(td["orig_pass_days"])), 6) if td["orig_pass_days"] else None
        print("FINAL", rule, tn,
              f"pass {td['weighted_passes']}/{den}={td['pass_share']*100:.2f}%",
              f"floor {td['floor_share']*100:.2f}%", f"cap {td['cap_share']*100:.2f}%",
              "median", td["median_days_to_pass"],
              f"orig {td['orig_pass']}/{td['orig_loss']}/{td['orig_unres']}", flush=True)

    # Break-even per tier (funded side kept same for both rule sets).
    be_by_tier = {}
    for tn in TIERS:
        P = PRINCIPALS[tn]
        ps = prior_solved[tn]
        F = float(ps["funded_paychecks_per_attempt_F"])
        N = 0.096 * P
        fee = FEES[tn]
        be = fee / (fee + F * N)
        be_by_tier[tn] = {
            "tier": tn, "funded_F": F, "funded_N_usd": round(N, 2), "F_times_N_usd": round(F * N, 2),
            "fee_usd": fee, "break_even_pass_rate": round(be, 8), "break_even_pct": round(be * 100.0, 4),
            "strict_fee_over_FN_pct": round(fee / (F * N) * 100.0, 4) if F * N > 0 else None,
            "basis": "funded side kept from paper_ladder_settled_2026_12_29; not re-solved",
            **flags(),
        }

    # Build detail rows for both rule sets and validations.
    detail_rows = []
    for rule, tn in keys:
        td = data[(rule, tn)]; cfg = td["cfg"]; be = be_by_tier[tn]
        delta_pts = (td["pass_share"] - be["break_even_pass_rate"]) * 100.0
        validation = None
        if rule == "solved_slot" and tn in ("1k", "10k", "25k"):
            pr = prior_tier_ext[tn]
            ok = (pr["original_tape_passes"] == td["orig_pass"] and
                  pr["original_tape_floor_hits"] == td["orig_loss"] and
                  pr["original_tape_unresolved"] == td["orig_unres"])
            ok_final = round(pr["final_pass_share"], 8) == round(td["pass_share"], 8)
            validation = {"tier": tn, "rule": rule,
                          "prior_original": [pr["original_tape_passes"], pr["original_tape_floor_hits"], pr["original_tape_unresolved"]],
                          "now_original": [td["orig_pass"], td["orig_loss"], td["orig_unres"]],
                          "matches_original": bool(ok),
                          "prior_final_pass_share": pr["final_pass_share"],
                          "now_final_pass_share": round(td["pass_share"], 8),
                          "matches_final": bool(ok_final), **flags()}
        detail_rows.append({
            "rule": rule, "tier": tn, "contest_setting": cfg["label"],
            "goal": cfg["goal"], "stop": cfg["stop"], "hold": cfg["hold"],
            "slots": cfg["slots"], "slot_usd": cfg["slot_usd"], "size_frac": cfg["size_frac"],
            "original_tape_passes": td["orig_pass"],
            "original_tape_floor_hits": td["orig_loss"],
            "original_tape_unresolved": td["orig_unres"],
            "original_tape_pass_share": round(td["orig_pass_share"], 8),
            "original_tape_pass_share_pct": round(td["orig_pass_share"] * 100.0, 4),
            "original_tape_floor_share_pct": round(td["orig_floor_share"] * 100.0, 4),
            "original_tape_unresolved_share_pct": round(td["orig_unres_share"] * 100.0, 4),
            "original_tape_median_days_to_pass": td["orig_median_days_to_pass"],
            "real_extension_passes": td["real_pass"],
            "real_extension_floor_hits": td["real_loss"],
            "real_extension_unresolved": td["real_unres"],
            "unfinished_entering_bootstrap": len(td["unres_states"]),
            "bootstrap_runs_per_attempt": RUNS,
            "bootstrap_attempt_runs": len(td["boot_rows"]),
            "bootstrap_passes": td["boot_passes"],
            "bootstrap_floor_hits": td["boot_losses"],
            "bootstrap_unresolved_at_cap": td["boot_unres"],
            "attempt_runs_denominator": td["den"],
            "weighted_passes": td["weighted_passes"],
            "weighted_floor_hits": td["weighted_losses"],
            "pass_share": round(td["pass_share"], 8),
            "pass_share_pct": round(td["pass_share"] * 100.0, 4),
            "floor_share": round(td["floor_share"], 8),
            "floor_share_pct": round(td["floor_share"] * 100.0, 4),
            "cap_unresolved_share": round(td["cap_share"], 8),
            "cap_unresolved_share_pct": round(td["cap_share"] * 100.0, 4),
            "median_days_to_pass": td["median_days_to_pass"],
            "mean_days_to_pass": td["mean_days_to_pass"],
            "break_even_pass_rate": be["break_even_pass_rate"],
            "break_even_pct": be["break_even_pct"],
            "margin_vs_break_even_points": round(delta_pts, 4),
            "clears_break_even": bool(td["pass_share"] >= be["break_even_pass_rate"]),
            "validation_prior": validation,
            "paper": True, "sent": False, "phone_push": False,
        })
        print("CHECK", rule, tn, f"p={td['pass_share']*100:.2f}% BE={be['break_even_pct']:.2f}%",
              "clears", td["pass_share"] >= be["break_even_pass_rate"], "delta", round(delta_pts, 2), flush=True)
        if validation:
            print(" VALID", validation, flush=True)

    # Ladder for each rule set.
    def build_ladder(rule):
        rung_rows = []
        for tn in TIERS:
            td = data[(rule, tn)]
            ps = prior_solved[tn]
            P = PRINCIPALS[tn]
            N = 0.096 * P
            q1 = float(ps["first_climb_share_q1"])
            c1 = float(ps["first_climb_mean_days_c1"])
            F = float(ps["funded_paychecks_per_attempt_F"])
            p = float(td["pass_share"])
            dc = td["median_days_to_pass"]
            fee = FEES[tn]
            finite = p > 0 and dc is not None and q1 > 0
            attempts = days = fees_paid = net_ext = None
            if finite:
                attempts = 1.0 / (p * q1)
                days = dc / (p * q1) + c1 / q1
                fees_paid = fee * attempts
                net_ext = fees_paid - N
                basis = "measured (contest extension; funded side kept measured)"
            else:
                basis = "estimate: no measured contest pass"
            rung_rows.append({
                "rule": rule, "tier": tn,
                "contest_setting": td["cfg"]["label"],
                "contest_pass_share_p": p,
                "contest_pass_share_pct": round(p * 100.0, 4),
                "contest_median_days_dc": dc,
                "funded_setting_kept": f"{ps['funded_size_frac']*100:.0f}% size, {ps['funded_stop']*100:.2f}% stop",
                "funded_q1": q1, "funded_c1_days": c1,
                "funded_qR": float(ps["repeat_share_qR"]),
                "funded_F": F, "net_paycheck_N_usd": round(N, 2), "fee_usd": fee,
                "expected_attempts_to_promotion": round(attempts, 4) if attempts is not None else None,
                "expected_days_to_promotion": round(days, 4) if days is not None else None,
                "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                "net_check_usd": round(N, 2),
                "net_external_cash_to_promotion_usd": round(net_ext, 2) if net_ext is not None else None,
                "basis": basis, **flags(),
            })
        path_defs = [("to $10k challenge (next rung)", ["1k"]),
                     ("to $25k challenge (next rung)", ["1k", "10k"]),
                     ("to $100k challenge (next rung)", ["1k", "10k", "25k"]),
                     ("to funded $100k first net check", ["1k", "10k", "25k", "100k"])]
        by_t = {r["tier"]: r for r in rung_rows}
        path_rows = []
        for label, rungs in path_defs:
            rs = [by_t[t] for t in rungs]
            finite = all(r["expected_days_to_promotion"] is not None for r in rs)
            if finite:
                days = sum(r["expected_days_to_promotion"] for r in rs)
                fees_paid = sum(r["expected_fees_paid_usd"] for r in rs)
                checks = sum(r["net_check_usd"] for r in rs)
                net_ext = fees_paid - checks
                basis = "measured" if all(r["basis"].startswith("measured") for r in rs) else "estimate"
            else:
                days = fees_paid = checks = net_ext = None
                basis = "estimate"
            path_rows.append({
                "rule": rule, "start": "1k", "path": label, "rungs": "+".join(rungs),
                "expected_days": round(days, 2) if days is not None else None,
                "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                "net_checks_received_usd": round(checks, 2) if checks is not None else None,
                "net_external_cash_usd": round(net_ext, 2) if net_ext is not None else None,
                "basis": basis, **flags(),
            })
        finite_rungs = [r for r in rung_rows if r["expected_days_to_promotion"] is not None]
        worst = max(finite_rungs, key=lambda r: r["expected_days_to_promotion"]) if finite_rungs else None
        return rung_rows, path_rows, worst

    ladders = {}
    for rule in RULES:
        rr, pp, w = build_ladder(rule)
        ladders[rule] = {"rung_rows": rr, "path_rows": pp, "worst_rung": w["tier"] if w else None,
                         "worst_rung_detail": w}
        print("LADDER", rule, "worst", w["tier"] if w else None,
              "total_days_funded100k", pp[-1]["expected_days"],
              "net_external", pp[-1]["net_external_cash_usd"], flush=True)

    # Clearance statement per rule set.
    clearance = {}
    for rule in RULES:
        fails = []
        for r in detail_rows:
            if r["rule"] != rule:
                continue
            if not r["clears_break_even"]:
                fails.append({
                    "tier": r["tier"], "pass_share_pct": r["pass_share_pct"],
                    "break_even_pct": r["break_even_pct"],
                    "shortfall_points": round(r["break_even_pct"] - r["pass_share_pct"], 4),
                    **flags(),
                })
        clearance[rule] = {
            "rule": rule,
            "every_rung_clears": len(fails) == 0,
            "failing_rungs": fails,
            **flags(),
        }
        print("CLEARANCE", rule, clearance[rule], flush=True)

    out = {
        "format": "paper_extension_bootstrap_liverule_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False,
        "new_live_rule": False, "old_extension_files_kept": True,
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "engine": "honest settled engine: 1-minute real bars; stops first; stop fill min(open, stop); goal fill max(open, goal); no future lows; zero contest fees; spread once on exit; floor inside every trade; compounding.",
        "real_extension": ext_info,
        "bootstrap_rules_kept": {
            **prior_ext["bootstrap_rules"],
            "snapshot_unchanged": True,
            "seed_note": "same seed per (tier, start_day, run_idx) across the live and solved_slot rule sets",
            "paper": True, "sent": False, "phone_push": False,
        },
        "rule_sets": {**{r: [rule_cfg(r, tn) for tn in TIERS] for r in RULES}, **flags()},
        "detail_rows": detail_rows,
        "break_even_by_tier": [be_by_tier[tn] for tn in TIERS],
        "ladder_by_rule": {**{r: {"rung_rows": ladders[r]["rung_rows"],
                               "path_rows": ladders[r]["path_rows"],
                               "worst_rung": ladders[r]["worst_rung"],
                               **flags()} for r in RULES}, **flags()},
        "clearance_by_rule": {**{r: clearance[r] for r in RULES}, **flags()},
        "funded_side_kept": "1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%; not re-solved",
        "contest_rule_note": "solved_slot uses one whole $5,000 slot cash-capped, goal +5.0%, stop 2.90%, hold 240m; live uses goal +3.022%, stop -2.671%, hold 1127m, sizes 25/50/20/5% and live slots 1/2/5/20 with $5,000 slot cap.",
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        def jw(row):
            jf.write(json.dumps(row, separators=(",", ":")) + "\n")
        jw({"event": "engine", "engine": out["engine"], "real_extension": ext_info, **flags()})
        jw({"event": "bootstrap_rules", **{k: v for k, v in out["bootstrap_rules_kept"].items() if k not in ("paper", "sent", "phone_push")}, **flags()})
        for row in detail_rows:
            v = row.pop("validation_prior", None)
            jw({"event": "tier_rule_result", **row})
            if v:
                jw({"event": "validation", **v})
            row["validation_prior"] = v
        for row in boot_rows:
            jw(row)
        for r in be_by_tier.values():
            jw({"event": "break_even", **r})
        for rule in RULES:
            for r in ladders[rule]["rung_rows"]:
                jw({"event": "ladder_rung", **r})
            for r in ladders[rule]["path_rows"]:
                jw({"event": "ladder_path", **r})
            jw({"event": "clearance", **clearance[rule]})

    # Report.
    def fn(v):
        return "n/a" if v is None else f"{v:.2f}"

    def fu(v):
        return "n/a" if v is None else f"${v:,.2f}"

    L = []
    A = L.append
    A("# Contest extension under live rule vs per-tier solved slot rule - 2026-12-29 (PAPER ONLY)")
    A("")
    A("Paper only. No live change. No rule change. No restart. Old extension files untouched. Every data row has `paper:true`, `sent:false`, `phone_push:false`.")
    A("")
    A("**Honest engine:** 1-minute real bars; stops first; stop fill `min(open, stop)`; goal fill `max(open, goal)`; no future lows; zero contest fees; spread once on exit; floor checked inside every trade; compounding.")
    A("")
    A("## Rules and extension method (kept exactly)")
    A("")
    A("- **Rule set A — live contest rule:** goal +3.022%, stop -2.671%, hold 1127m; sizes 25% / 50% / 20% / 5% of equity for 1k / 10k / 25k / 100k; live slots 1 / 2 / 5 / 20; $5,000 slot cap; capped by risk, cash and visible minute dollar volume.")
    A("- **Rule set B — per-tier solved slot rule:** one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m, one slot, no size-fraction cap.")
    A(f"- **Real extension:** fixed to the same snapshot as the prior extension: {ext_info['real_extension_minutes']} real bars, {ext_info['real_extension_start_utc']} through {ext_info['real_extension_end_utc']}; {ext_info['real_extension_missing_bars_forward_filled']} missing coin-minutes forward-filled with volume 0.")
    A("- **Bootstrap (unchanged):** 5 whole original days per block (7,200 minutes); 134 possible block starts (original days 0..133); blocks drawn uniformly with replacement; each block keeps its original whole-day bars and entry-signal minutes; no signal recomputed at seams; 20 independent runs per unfinished attempt; 4× original tape cap (795,188 minutes from the attempt start); seed `int(sha256('2026-12-29|tier|start_day|run_idx').hexdigest()[:16],16)`, same seed per tier/start/run across both rule sets.")
    A("- **Counting:** deterministic attempts before bootstrap repeated in all 20 runs; denominator = 138 starts × 20 runs = 2,760 attempt-runs per tier and rule. Median days to pass over all passing attempt-runs, weighted the same way.")
    A("- **Funded side kept:** 1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%; not re-solved. Break-even pass rate = `fee / (fee + F × N)`, N = 9.6% of principal.")
    A("")

    A("## 1. Headline comparison: extension results by tier and rule")
    A("")
    A("| Rule | Tier | Pass share out of 2,760 | Break-even pass rate | Margin (points) | Clears BE? | Floor share | Cap-unresolved share | Median days to pass |")
    A("|---|---|---:|---:|---:|---|---:|---:|---:|")
    for rule in RULES:
        for r in detail_rows:
            if r["rule"] != rule:
                continue
            A(f"| {rule} | {r['tier']} | {r['pass_share_pct']:.2f}% ({r['weighted_passes']}/{r['attempt_runs_denominator']}) | "
              f"{r['break_even_pct']:.2f}% | {r['margin_vs_break_even_points']:+.2f} | {'YES' if r['clears_break_even'] else 'NO'} | "
              f"{r['floor_share_pct']:.2f}% | {r['cap_unresolved_share_pct']:.2f}% | {fn(r['median_days_to_pass'])} |")
    A("")

    A("## 2. Original-tape figures (no extension; 138 fresh daily starts)")
    A("")
    A("These are before real bars and bootstrap, so the two methods stay comparable. The three lowest tiers (1k, 10k, 25k) are shown first in each rule block.")
    A("")
    A("| Rule | Tier | Passes / 138 | Pass share | Floors / 138 | Floor share | Unresolved / 138 | Unresolved share | Median days to pass |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for rule in RULES:
        ordered = ["1k", "10k", "25k", "100k"]
        for tn in ordered:
            r = next(x for x in detail_rows if x["rule"] == rule and x["tier"] == tn)
            A(f"| {rule} | {r['tier']} | {r['original_tape_passes']}/138 | {r['original_tape_pass_share_pct']:.2f}% | "
              f"{r['original_tape_floor_hits']}/138 | {r['original_tape_floor_share_pct']:.2f}% | "
              f"{r['original_tape_unresolved']}/138 | {r['original_tape_unresolved_share_pct']:.2f}% | "
              f"{fn(r['original_tape_median_days_to_pass'])} |")
    A("")
    for r in detail_rows:
        v = r.get("validation_prior")
        if v:
            A(f"- Validation of solved_slot original phase at {r['tier']} against prior extension: original {v['now_original']} matches {v['prior_original']}: **{v['matches_original']}**; final pass share {v['now_final_pass_share']:.4f} matches prior {v['prior_final_pass_share']:.4f}: **{v['matches_final']}**.")
    A("")

    A("## 3. Ladders from $1k to funded $100k first check (funded side kept)")
    A("")
    A("Formula: attempts = `1/(p × q1)`; days on rung = `dc/(p × q1) + c1/q1`; fees = `fee × attempts`; net external cash = fees − net check `N`; path totals sum rungs; positive net external cash = cash put in; negative = net cash received.")
    A("")
    for rule in RULES:
        A(f"### Rule set: {rule}")
        A("")
        A("| Tier | Contest setting | p | dc days | Funded setting kept | q1 | c1 days | Fee | Attempts | Days on rung | Fees paid | Net external cash | Basis |")
        A("|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|")
        for r in ladders[rule]["rung_rows"]:
            A(f"| {r['tier']} | {r['contest_setting']} | {r['contest_pass_share_pct']:.2f}% | {fn(r['contest_median_days_dc'])} | "
              f"{r['funded_setting_kept']} | {r['funded_q1']*100:.2f}% | {r['funded_c1_days']:.2f} | ${r['fee_usd']:,.0f} | "
              f"{fn(r['expected_attempts_to_promotion'])} | {fn(r['expected_days_to_promotion'])} | "
              f"{fu(r['expected_fees_paid_usd'])} | {fu(r['net_external_cash_to_promotion_usd'])} | {r['basis']} |")
        A("")
        A("| Path from $1k | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |")
        A("|---|---|---:|---:|---:|---:|---|")
        for p in ladders[rule]["path_rows"]:
            A(f"| {p['path']} | {p['rungs']} | {fn(p['expected_days'])} | {fu(p['expected_fees_paid_usd'])} | "
              f"{fu(p['net_checks_received_usd'])} | {fu(p['net_external_cash_usd'])} | {p['basis']} |")
        worst = ladders[rule]["worst_rung_detail"]
        if worst:
            A("")
            A(f"**Bottleneck rung:** **{worst['tier']}** at {fn(worst['expected_days_to_promotion'])} days on the rung; contest pass {worst['contest_pass_share_pct']:.2f}%, net external cash on that rung {fu(worst['net_external_cash_to_promotion_usd'])}.")
        A("")

    A("## 4. Break-even clearance by rule set")
    A("")
    for rule in RULES:
        c = clearance[rule]
        if c["every_rung_clears"]:
            A(f"- **{rule}:** every rung clears its own break-even.")
        else:
            bits = "; ".join(f"{f['tier']} fails by {f['shortfall_points']:.2f} points ({f['pass_share_pct']:.2f}% vs {f['break_even_pct']:.2f}%)" for f in c["failing_rungs"])
            A(f"- **{rule}:** not every rung clears its own break-even: {bits}.")
    A("")
    A("## End summary")
    A(f"- Ran both rule sets at all four tiers through the exact same real-bars + block-bootstrap extension, 2,760 attempt-runs per tier/rule, and rebuilt both ladders from $1k to funded $100k first check.")
    for rule in RULES:
        p100 = next(r for r in detail_rows if r["rule"] == rule and r["tier"] == "100k")
        full = ladders[rule]["path_rows"][-1]
        A(f"- **{rule}:** 1k {next(r for r in detail_rows if r['rule']==rule and r['tier']=='1k')['pass_share_pct']:.2f}%, "
          f"10k {next(r for r in detail_rows if r['rule']==rule and r['tier']=='10k')['pass_share_pct']:.2f}%, "
          f"25k {next(r for r in detail_rows if r['rule']==rule and r['tier']=='25k')['pass_share_pct']:.2f}%, "
          f"100k {p100['pass_share_pct']:.2f}%; to funded $100k first check: {fn(full['expected_days'])} days, net external cash {fu(full['net_external_cash_usd'])}; bottleneck {ladders[rule]['worst_rung']}.")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name, "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
