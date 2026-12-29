#!/usr/bin/env python3
"""Extend only the 100k contest rung to 8x and 12x tape caps (PAPER ONLY) - 2026-12-29.

Uses the exact same real-bar snapshot, block-bootstrap method, runs per attempt
(20), seeds and honest engine as paper_extension_bootstrap_liverule_2026_12_29.
Caps tried in order: 8x tape and 12x tape from each attempt start. Stop trying
higher caps for a rule once cap-unresolved is under 1%.

Two contest rules:
  live: autopilot setting 4ceb5811: goal +3.022%, stop -2.671%, hold 1127m,
        sizes 25/50/20/5% of equity, live slots 1/2/5/20, $5,000 slot cap.
        At 100k: 20 slots, 5% size = $5,000 per position.
  solved_slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%,
        hold 240m, one slot.

Funded side kept unchanged. All rows paper:true, sent:false, phone_push:false.
Older files untouched (except the required VOID marker in the prior liverule
report and ladder file, which stays as a record).
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SB = Path(r"C:/Users/birds/Workspace/scout_sandbox")
sys.path.insert(0, str(SB))
import paper_extension_bootstrap_2026_12_29 as base
import paper_extension_bootstrap_liverule_2026_12_29 as lr
import paper_accounting_settlement_2026_12_29 as s

OUT_JSON = SB / "paper_100k_cap_extend_2026_12_29.json"
OUT_JOURNAL = SB / "paper_100k_cap_extend_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_100k_cap_extend_2026_12_29_report.md"
PRIOR_LIVERULE = SB / "paper_extension_bootstrap_liverule_2026_12_29.json"
PRIOR_EXT = SB / "paper_extension_bootstrap_2026_12_29.json"
PRIOR_LADDER = SB / "paper_ladder_settled_2026_12_29.json"

T = int(lr.T)
COINS = list(lr.COINS)
STARTS = list(lr.STARTS)
RUNS = int(lr.RUNS)
NWORKERS = 8
CAPS = [8, 12]
RULES = ("live", "solved_slot")
TIERS = ("1k", "10k", "25k", "100k")
FEES = dict(lr.FEES)
PRINCIPALS = dict(lr.PRINCIPALS)


def flags():
    return {"paper": True, "sent": False, "phone_push": False}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main():
    t0 = time.time()
    prior_lr = json.load(open(PRIOR_LIVERULE, encoding="utf-8"))
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}
    prior_detail = {(r["rule"], r["tier"]): r for r in prior_lr["detail_rows"]}
    cutoff = int(prior_lr["real_extension"]["real_extension_end_ts"])
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = lr.load_extended_tape_cutoff(cutoff)
    ev_orig_T = np.array(sorted([k for k in sig_by_t.keys() if k < T]), dtype=np.int64)
    ev_ext_local = np.array(sorted([k - T for k in sig_by_t.keys() if k >= T]), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)

    # Break-even for 100k (funded side kept).
    P100 = PRINCIPALS["100k"]
    ps100 = prior_solved["100k"]
    F100 = float(ps100["funded_paychecks_per_attempt_F"])
    N100 = 0.096 * P100
    BE100 = FEES["100k"] / (FEES["100k"] + F100 * N100)
    be_rows = []
    for tn in TIERS:
        P = PRINCIPALS[tn]; ps = prior_solved[tn]; F = float(ps["funded_paychecks_per_attempt_F"])
        N = 0.096 * P; fee = FEES[tn]; be = fee / (fee + F * N)
        be_rows.append({"tier": tn, "fee_usd": fee, "funded_F": F, "funded_N_usd": round(N, 2),
                        "F_times_N_usd": round(F * N, 2), "break_even_pass_rate": round(be, 8),
                        "break_even_pct": round(be * 100.0, 4), **flags()})

    # Initial tape + real extension phase for 100k under both rules (same as prior run).
    phase = {}
    for rule in RULES:
        cfg = lr.rule_cfg(rule, "100k")
        P = cfg["principal"]
        ts = time.time()
        det_pass_days = []
        orig_pass = orig_loss = orig_unres = 0
        real_pass = real_loss = real_unres = 0
        unres_states = []
        for st in STARTS:
            start_day = st // 1440
            resT = base.run_window(
                bars, px, sig_by_t, ev_orig_T, st, T, {"cash": P, "openp": [], "last_entry": {}},
                target=P * 1.12, floor=P * 0.97, goal=cfg["goal"], stop=cfg["stop"],
                hold=cfg["hold"], slots=cfg["slots"], slot_usd=cfg["slot_usd"], size_frac=cfg["size_frac"])
            if resT["outcome"] == "target":
                orig_pass += 1; det_pass_days.append((resT["end_idx"] - st) / 1440.0); continue
            if resT["outcome"] == "loss":
                orig_loss += 1; continue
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
                real_pass += 1; det_pass_days.append((T + resE["end_idx"] - st) / 1440.0); continue
            if resE["outcome"] == "loss":
                real_loss += 1; continue
            real_unres += 1
            state_boot = {
                "cash": resE["cash"],
                "openp": [dict(p, entry_i=p["entry_i"] - E) for p in resE["openp"]],
                "last_entry": {c: v - E for c, v in resE["last_entry"].items()},
            }
            unres_states.append({"start_day": start_day, "start_i": st, "state": state_boot,
                                 "start_unres": True, **flags()})
        phase[rule] = {"cfg": cfg, "det_pass_days": det_pass_days,
                       "orig_pass": orig_pass, "orig_loss": orig_loss, "orig_unres": orig_unres,
                       "real_pass": real_pass, "real_loss": real_loss, "real_unres": real_unres,
                       "det_passes": orig_pass + real_pass, "det_losses": orig_loss + real_loss,
                       "unres_states": unres_states}
        pr = prior_detail.get((rule, "100k"))
        val = None
        if pr:
            val = {"rule": rule, "tier": "100k",
                   "prior_original": [pr["original_tape_passes"], pr["original_tape_floor_hits"], pr["original_tape_unresolved"]],
                   "now_original": [orig_pass, orig_loss, orig_unres],
                   "matches_original": bool(pr["original_tape_passes"] == orig_pass and
                                            pr["original_tape_floor_hits"] == orig_loss and
                                            pr["original_tape_unresolved"] == orig_unres), **flags()}
        phase[rule]["validation_prior"] = val
        print("PHASE", rule, "orig", orig_pass, orig_loss, orig_unres,
              "real", real_pass, real_loss, real_unres, "unres", len(unres_states),
              "sec", round(time.time() - ts, 1), "valid", val, flush=True)

    # Shared arrays for bootstrap workers.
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
    specs = {}; handles = []
    base._put_shm("O", O, specs, handles)
    base._put_shm("H", H, specs, handles)
    base._put_shm("L", L, specs, handles)
    base._put_shm("C", C, specs, handles)
    base._put_shm("V", V, specs, handles)
    base._put_shm("px", PX, specs, handles)
    base._put_shm("sig", SIG, specs, handles)
    del O, H, L, C, V, PX, SIG

    cap_results = []
    selected = {}
    boot_rows_by_tag = {}
    try:
        for cap in CAPS:
            rules_todo = [r for r in RULES if selected.get(r) is None]
            if not rules_todo:
                break
            tasks = []
            for rule in rules_todo:
                ph = phase[rule]; cfg = ph["cfg"]
                tag = f"100k|{rule}|cap{cap}"
                for ust in ph["unres_states"]:
                    st = int(ust["start_i"]); start_day = int(ust["start_day"])
                    allowed = int(st + cap * T - N0)
                    if allowed <= 0:
                        continue
                    for run_idx in range(RUNS):
                        seed = base.make_seed("100k", start_day, run_idx)
                        tasks.append((tag, start_day, run_idx, st, ust["state"], allowed, cfg, N0, seed))
            print("BOOT cap", cap, "rules", rules_todo, "tasks", len(tasks),
                  "workers", NWORKERS, "prep sec", round(time.time() - ts, 1), flush=True)
            ts_cap = time.time(); n = 0
            with mp.Pool(processes=NWORKERS, initializer=base.init_worker, initargs=(specs,)) as pool:
                for row in pool.imap_unordered(base.worker_boot, tasks, chunksize=1):
                    tag = row["tier"]; rule = tag.split("|")[1]
                    row["rule"] = rule; row["cap_mult"] = cap
                    row["cap_total_days"] = round(cap * T / 1440.0, 6)
                    boot_rows_by_tag.setdefault((rule, cap), []).append(row)
                    n += 1
                    if n % 400 == 0:
                        print(" BOOT cap", cap, "done", n, "/", len(tasks), "elapsed", round(time.time() - ts_cap, 1), flush=True)
            print("BOOT cap", cap, "all done", n, "sec", round(time.time() - ts_cap, 1), flush=True)
            for rule in rules_todo:
                ph = phase[rule]
                rows = boot_rows_by_tag.get((rule, cap), [])
                boot_passes = sum(1 for r in rows if r["outcome"] == "target")
                boot_losses = sum(1 for r in rows if r["outcome"] == "loss")
                boot_unres = sum(1 for r in rows if r["outcome"] == "unresolved")
                boot_pass_days = [r["days_total"] for r in rows if r["outcome"] == "target"]
                den = len(STARTS) * RUNS
                weighted_passes = ph["det_passes"] * RUNS + boot_passes
                weighted_losses = ph["det_losses"] * RUNS + boot_losses
                pass_share = weighted_passes / den
                floor_share = weighted_losses / den
                cap_share = boot_unres / den
                pass_days = ph["det_pass_days"] * RUNS + boot_pass_days
                med = round(float(statistics.median(pass_days)), 6) if pass_days else None
                mean = round(float(statistics.mean(pass_days)), 6) if pass_days else None
                gap_pts = (pass_share - BE100) * 100.0
                chosen = cap_share < 0.01
                row = {
                    "rule": rule, "tier": "100k", "cap_mult": cap,
                    "cap_total_days": round(cap * T / 1440.0, 4),
                    "cap_total_minutes": int(cap * T),
                    "contest_setting": ph["cfg"]["label"],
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
                    "floor_share": round(floor_share, 8),
                    "floor_share_pct": round(floor_share * 100.0, 4),
                    "cap_unresolved_share": round(cap_share, 8),
                    "cap_unresolved_share_pct": round(cap_share * 100.0, 4),
                    "median_days_to_pass": med,
                    "mean_days_to_pass": mean,
                    "break_even_pass_rate": round(BE100, 8),
                    "break_even_pct": round(BE100 * 100.0, 4),
                    "gap_to_break_even_points": round(gap_pts, 4),
                    "clears_break_even": bool(pass_share >= BE100),
                    "cap_unresolved_under_1pct": bool(chosen),
                    "selected_for_ladder": bool(chosen),
                    "validation_prior_original": phase[rule]["validation_prior"],
                    **flags(),
                }
                cap_results.append(row)
                print("CAPRESULT", rule, f"{cap}x", f"pass {weighted_passes}/{den}={pass_share*100:.2f}%",
                      f"floor {floor_share*100:.2f}%", f"cap {cap_share*100:.2f}%",
                      "median", med, f"gap {gap_pts:+.2f} pt", "UNDER1", chosen, flush=True)
                if chosen:
                    selected[rule] = row
        # If cap8 selected, no cap12 rows exist for that rule; mark clearly in report.
    finally:
        for shm in handles:
            try:
                shm.close(); shm.unlink()
            except Exception:
                pass

    # Final ladders using only selected caps (cap-unresolved under 1%).
    ladder_by_rule = {}
    clearance = {}
    for rule in RULES:
        rung_rows = []
        for tn in TIERS:
            ps = prior_solved[tn]
            P = PRINCIPALS[tn]
            N = 0.096 * P
            q1 = float(ps["first_climb_share_q1"])
            c1 = float(ps["first_climb_mean_days_c1"])
            F = float(ps["funded_paychecks_per_attempt_F"])
            fee = FEES[tn]
            if tn == "100k":
                sel = selected.get(rule)
                if sel is None:
                    p = None; dc = None; basis = "not used: cap-unresolved still 1% or more at 12x"
                else:
                    p = float(sel["pass_share"]); dc = sel["median_days_to_pass"]
                    basis = f"measured extension at {sel['cap_mult']}x cap (cap-unresolved {sel['cap_unresolved_share_pct']:.2f}%)"
                contest_label = lr.rule_cfg(rule, "100k")["label"]
            else:
                pr = prior_detail[(rule, tn)]
                p = float(pr["pass_share"]); dc = pr["median_days_to_pass"]
                basis = "measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%)"
                contest_label = pr["contest_setting"]
            finite = p is not None and p > 0 and dc is not None and q1 > 0
            if finite:
                attempts = 1.0 / (p * q1)
                days = dc / (p * q1) + c1 / q1
                fees_paid = fee * attempts
                net_ext = fees_paid - N
            else:
                attempts = days = fees_paid = net_ext = None
            be = FEES[tn] / (FEES[tn] + F * N)
            clears = bool(p is not None and p >= be)
            rung_rows.append({
                "rule": rule, "tier": tn, "contest_setting": contest_label,
                "contest_pass_share_p": p,
                "contest_pass_share_pct": None if p is None else round(p * 100.0, 4),
                "contest_median_days_dc": dc,
                "funded_setting_kept": f"{ps['funded_size_frac']*100:.0f}% size, {ps['funded_stop']*100:.2f}% stop",
                "funded_q1": q1, "funded_c1_days": c1,
                "funded_qR": float(ps["repeat_share_qR"]),
                "funded_F": F, "net_paycheck_N_usd": round(N, 2), "fee_usd": fee,
                "break_even_pass_rate": round(be, 8), "break_even_pct": round(be * 100.0, 4),
                "gap_to_break_even_points": None if p is None else round((p - be) * 100.0, 4),
                "clears_break_even": clears,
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
                basis = "not available: a rung has cap-unresolved 1% or more"
            path_rows.append({"rule": rule, "start": "1k", "path": label, "rungs": "+".join(rungs),
                              "expected_days": round(days, 2) if days is not None else None,
                              "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                              "net_checks_received_usd": round(checks, 2) if checks is not None else None,
                              "net_external_cash_usd": round(net_ext, 2) if net_ext is not None else None,
                              "basis": basis, **flags()})
        finite_rungs = [r for r in rung_rows if r["expected_days_to_promotion"] is not None]
        worst = max(finite_rungs, key=lambda r: r["expected_days_to_promotion"]) if finite_rungs else None
        ladder_by_rule[rule] = {"rung_rows": rung_rows, "path_rows": path_rows,
                                "worst_rung": worst["tier"] if worst else None,
                                "selected_cap_mult": selected[rule]["cap_mult"] if selected.get(rule) else None,
                                **flags()}
        fails = [{"tier": r["tier"], "pass_share_pct": r["contest_pass_share_pct"],
                  "break_even_pct": r["break_even_pct"],
                  "shortfall_points": None if r["contest_pass_share_pct"] is None else round(r["break_even_pct"] - r["contest_pass_share_pct"], 4),
                  **flags()} for r in rung_rows if not r["clears_break_even"]]
        clearance[rule] = {"rule": rule, "every_rung_clears": len(fails) == 0,
                           "failing_rungs": fails,
                           "selected_cap_mult": selected[rule]["cap_mult"] if selected.get(rule) else None,
                           **flags()}
        print("LADDER", rule, "selected cap", ladder_by_rule[rule]["selected_cap_mult"],
              "worst", ladder_by_rule[rule]["worst_rung"],
              "total days", path_rows[-1]["expected_days"],
              "net external", path_rows[-1]["net_external_cash_usd"],
              "clearance", clearance[rule], flush=True)

    out = {
        "format": "paper_100k_cap_extend_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False,
        "old_files_kept": True, "live_rule_autopilot_setting": "4ceb5811",
        "live_rule": "goal +3.022%, stop -2.671%, hold 1127 min, sizes 25%/50%/20%/5%",
        "void_49p28_ladder_comparisons": "Any ladder comparison built on 49.28% as the 1k live rule is VOID; 49.28% came from goal +5.0% / stop -2.6% / hold 240m. This run uses live rule 4ceb5811.",
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "engine": "honest settled engine: 1-minute real bars; stops first; stop fill min(open, stop); goal fill max(open, goal); no future lows; zero contest fees; spread once on exit; floor inside every trade; compounding.",
        "real_extension": ext_info,
        "bootstrap_rules_same": {**prior_lr["bootstrap_rules_kept"],
                                 "caps_tried_order": CAPS,
                                 "stop_rule": "for each rule, stop trying higher caps when cap-unresolved share is under 1%; 8x tried for both rules, 12x only for a rule not under 1% at 8x",
                                 "paper": True, "sent": False, "phone_push": False},
        "break_even_by_tier": be_rows,
        "cap_results": cap_results,
        "selected_by_rule": {r: selected.get(r) for r in RULES},
        "ladder_by_rule": {**ladder_by_rule, **flags()},
        "clearance_by_rule": {**{r: clearance[r] for r in RULES}, **flags()},
        "funded_side_kept": prior_lr["funded_side_kept"],
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        def jw(row):
            jf.write(json.dumps(row, separators=(",", ":")) + "\n")
        jw({"event": "engine", "engine": out["engine"], "real_extension": ext_info, **flags()})
        jw({"event": "bootstrap_rules", **{k: v for k, v in out["bootstrap_rules_same"].items()
                                            if k not in ("paper", "sent", "phone_push")}, **flags()})
        for r in be_rows:
            jw({"event": "break_even", **r})
        for row in cap_results:
            jw({"event": "cap_result", **{k: v for k, v in row.items() if k != "validation_prior_original"}})
            if row.get("validation_prior_original"):
                jw({"event": "validation", **row["validation_prior_original"]})
        for rows in boot_rows_by_tag.values():
            for row in rows:
                jw(row)
        for rule in RULES:
            for r in ladder_by_rule[rule]["rung_rows"]:
                jw({"event": "ladder_rung", **r})
            for r in ladder_by_rule[rule]["path_rows"]:
                jw({"event": "ladder_path", **r})
            jw({"event": "clearance", **clearance[rule]})

    def fn(v):
        return "n/a" if v is None else f"{v:.2f}"

    def fu(v):
        return "n/a" if v is None else f"${v:,.2f}"

    L = []
    A = L.append
    A("# 100k rung cap extension under both contest rules - 2026-12-29 (PAPER ONLY)")
    A("")
    A("Paper only. No live change. No rule change. Old files kept as records. Every data row has `paper:true`, `sent:false`, `phone_push:false`.")
    A("")
    A(f"**VOID note:** Any ladder comparison built on the old 1k figure 49.28% is VOID because that figure used goal +5.0% / stop -2.6% / hold 240m, not the live rule. The live rule is autopilot setting `4ceb5811`: goal +3.022%, stop -2.671%, hold 1127 min, sizes 25%/50%/20%/5%. The prior `paper_extension_bootstrap_liverule_2026_12_29_report.md` and its ladder JSON carry the VOID marker.")
    A("")
    A("**Method (unchanged from prior extension):** fixed real-bar snapshot to 2026-12-29 18:10 UTC (1,014 bars); 5 whole original days per block; 134 block starts; 20 runs per unfinished attempt; same seeds per tier/start/run; deterministic outcomes before bootstrap repeated in all 20 runs. Only the 100k cap is changed: try 8× tape first, then 12× tape from each attempt start for a rule only if its 8× cap-unresolved share is still 1% or more.")
    A("")
    A("## 100k cap results by rule")
    A("")
    A("| Rule | Cap | Attempt-runs | Pass share | Floor share | Cap-unresolved share | Median days to pass | Gap to 29.72% break-even (points) | Selected? |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in sorted(cap_results, key=lambda x: (RULES.index(x["rule"]), x["cap_mult"])):
        A(f"| {r['rule']} | {r['cap_mult']}x | {r['attempt_runs_denominator']} | "
          f"{r['pass_share_pct']:.2f}% ({r['weighted_passes']}/{r['attempt_runs_denominator']}) | "
          f"{r['floor_share_pct']:.2f}% | {r['cap_unresolved_share_pct']:.2f}% | {fn(r['median_days_to_pass'])} | "
          f"{r['gap_to_break_even_points']:+.2f} | {'YES' if r['selected_for_ladder'] else 'NO'} |")
    A("")
    for rule in RULES:
        sel = selected.get(rule)
        if sel:
            A(f"- **{rule} selected cap:** {sel['cap_mult']}x. Cap-unresolved {sel['cap_unresolved_share_pct']:.2f}% (under 1%).")
        else:
            A(f"- **{rule} selected cap:** none; cap-unresolved is still 1% or more at 12x.")
        v = phase[rule]["validation_prior"]
        if v:
            A(f"- Validation of original tape at 100k ({rule}) against prior run: {v['matches_original']} ({v['prior_original']} vs {v['now_original']}).")
    A("")

    A("## Final ladders from $1k to funded $100k first check")
    A("")
    A("Funded side kept: 1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%. Only 100k numbers with cap-unresolved under 1% are used. 1k, 10k, 25k use the prior 4x extension numbers (cap-unresolved 0.00%). Formula as before: attempts = `1/(p × q1)`; days on rung = `dc/(p × q1) + c1/q1`; net external cash = fees − net check `N`; positive cash put in, negative cash received.")
    A("")
    for rule in RULES:
        A(f"### Rule set: {rule}")
        A("")
        A("| Tier | Contest setting | p | dc days | Days on rung | Fees paid | Net external cash | Break-even | Clears? | Basis |")
        A("|---|---|---:|---:|---:|---:|---:|---:|---|---|")
        for r in ladder_by_rule[rule]["rung_rows"]:
            A(f"| {r['tier']} | {r['contest_setting']} | {fn(r['contest_pass_share_pct'])}% | {fn(r['contest_median_days_dc'])} | "
              f"{fn(r['expected_days_to_promotion'])} | {fu(r['expected_fees_paid_usd'])} | {fu(r['net_external_cash_to_promotion_usd'])} | "
              f"{r['break_even_pct']:.2f}% | {'YES' if r['clears_break_even'] else 'NO'} | {r['basis']} |")
        A("")
        A("| Path from $1k | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |")
        A("|---|---|---:|---:|---:|---:|---|")
        for p in ladder_by_rule[rule]["path_rows"]:
            A(f"| {p['path']} | {p['rungs']} | {fn(p['expected_days'])} | {fu(p['expected_fees_paid_usd'])} | "
              f"{fu(p['net_checks_received_usd'])} | {fu(p['net_external_cash_usd'])} | {p['basis']} |")
        A("")
        w = ladder_by_rule[rule]["worst_rung"]
        worst_row = next((x for x in ladder_by_rule[rule]["rung_rows"] if x["tier"] == w), None)
        if worst_row:
            A(f"**Bottleneck rung:** **{w}** at {fn(worst_row['expected_days_to_promotion'])} days on the rung, contest pass {fn(worst_row['contest_pass_share_pct'])}%, net external cash {fu(worst_row['net_external_cash_to_promotion_usd'])}.")
        c = clearance[rule]
        if c["every_rung_clears"]:
            A(f"**Clearance:** every rung clears its own break-even.")
        else:
            bits = "; ".join(f"{f['tier']} fails by {f['shortfall_points']:.2f} points" if f['shortfall_points'] is not None else f"{f['tier']} not cleared" for f in c["failing_rungs"])
            A(f"**Clearance:** not every rung clears: {bits}.")
        A("")

    A("## Headline per rule")
    for rule in RULES:
        sel = selected.get(rule)
        if sel:
            A(f"- **{rule}:** 100k at {sel['cap_mult']}x cap: pass {sel['pass_share_pct']:.2f}% ({sel['weighted_passes']}/{sel['attempt_runs_denominator']}), floor {sel['floor_share_pct']:.2f}%, cap-unresolved {sel['cap_unresolved_share_pct']:.2f}%, median {fn(sel['median_days_to_pass'])} days, gap to 29.72% break-even {sel['gap_to_break_even_points']:+.2f} points; ladder to funded $100k first check {fn(ladder_by_rule[rule]['path_rows'][-1]['expected_days'])} days, net external cash {fu(ladder_by_rule[rule]['path_rows'][-1]['net_external_cash_usd'])}, bottleneck {ladder_by_rule[rule]['worst_rung']}.")
        else:
            A(f"- **{rule}:** 100k still cap-unresolved 1% or more at 12x; not reported as clearing.")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name, "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
