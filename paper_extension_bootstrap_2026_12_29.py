#!/usr/bin/env python3
"""Resolve unfinished fresh daily contest attempts with real bars + block bootstrap (PAPER ONLY).

Method:
  - Same settled engine and 138 chronological fresh daily starts per tier.
  - First run each fresh attempt on the original tape and through all real bars
    that exist after the old tape end in kraken_scout/ohlcv_cache.db.
  - If still unresolved, continue with a block bootstrap of whole days from the
    original tape: 5 whole days per block, 134 possible block starts (days 0..133),
    blocks drawn uniformly with replacement. Each block keeps its whole-day bars
    and its original day entry-signal minutes together.
  - 20 independent bootstrap runs per unfinished attempt per tier.
  - Each attempt runs up to 4 x original tape length from its own start, or stops
    when it passes (+12%) or hits the floor (-3%).
  - No live change, no restart, no new rule. Old files kept. Every row has
    paper:true, sent:false, phone_push:false.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import multiprocessing as mp
import random
import sqlite3
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import scout_paths

SB = scout_paths.sandbox_dir()
DB = scout_paths.live_file("ohlcv_cache.db")
sys.path.insert(0, str(SB))
import paper_accounting_settlement_2026_12_29 as s

OUT_JSON = SB / "paper_extension_bootstrap_2026_12_29.json"
OUT_JOURNAL = SB / "paper_extension_bootstrap_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_extension_bootstrap_2026_12_29_report.md"
PRIOR_FRESH = SB / "paper_contest_fresh_daily_2026_12_29.json"
PRIOR_LADDER = SB / "paper_ladder_settled_2026_12_29.json"

T = int(s.T)
COINS = list(s.COINS)
RISK = float(s.RISK_VALUE)
COOLDOWN = int(s.COOLDOWN_MIN)
GOAL = 0.050
HOLD = 240
STARTS = [int(x) for x in s.STARTS]
WHOLE_DAYS = T // 1440
BLOCK_DAYS = 5
N_BLOCK_STARTS = WHOLE_DAYS - BLOCK_DAYS + 1
RUNS = 20
NWORKERS = 6
MAX_MULT = 4
END_TS = int(s.END_TS)
START_TS = int(s.START)


def flags():
    return {"paper": True, "sent": False, "phone_push": False}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def tier_contest_cfg(tn):
    if tn == "100k":
        # Live 100k contest ticket: 20 slots of $5,000, live stop 2.60%.
        return {
            "tier": "100k", "principal": 100000.0,
            "slots": 20, "slot_usd": 5000.0, "size_frac": 0.0,
            "stop": 0.026, "goal": GOAL, "hold": HOLD,
            "label": "live 100k: 20 slots x $5,000 (5% each, 100% total), stop 2.60%",
            "ticket_pct_start": 1.0, "slot_count": 20,
        }
    # Steps 3-4 ladder contest settings for 1k, 10k, 25k: one whole $5,000 slot, 2.90% stop.
    return {
        "tier": tn, "principal": {"1k": 1000.0, "10k": 10000.0, "25k": 25000.0}[tn],
        "slots": 1, "slot_usd": 5000.0, "size_frac": 0.0,
        "stop": 0.029, "goal": GOAL, "hold": HOLD,
        "label": "one whole $5,000 slot (cash-capped), stop 2.90%" if tn == "1k"
                 else f"one whole $5,000 slot ({5000.0 / {'10k': 10000.0, '25k': 25000.0}[tn] * 100:.0f}% of start), stop 2.90%",
        "ticket_pct_start": 5000.0 / {"1k": 1000.0, "10k": 10000.0, "25k": 25000.0}[tn],
        "slot_count": 1,
    }


def load_extended_tape():
    t0 = time.time()
    bars, px, sig_lists = s.pf.load_main()
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    max_ts = int(con.execute("select max(ts) from ohlcv1m where ts>?", (END_TS,)).fetchone()[0])
    E = int((max_ts - END_TS) // 60)
    ext = {c: {k: np.zeros(E, dtype=np.float32) for k in "OHLCV"} for c in COINS}
    rows = con.execute(
        "select pair,ts,open,high,low,close,volume from ohlcv1m where ts>? and ts<=? order by ts",
        (END_TS, max_ts)).fetchall()
    filled = 0
    seen = {c: 0 for c in COINS}
    for pair, ts, o, h, l, cl, v in rows:
        if pair not in ext:
            continue
        i = (int(ts) - (END_TS + 60)) // 60
        if 0 <= i < E and cl:
            ext[pair]["O"][i] = o or cl
            ext[pair]["H"][i] = h or cl
            ext[pair]["L"][i] = l or cl
            ext[pair]["C"][i] = cl
            ext[pair]["V"][i] = float(v or 0)
            seen[pair] += 1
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
    # Combined bars arrays.
    for c in COINS:
        for k in "OHLCV":
            bars[c][k] = np.concatenate([bars[c][k].astype(np.float32), ext[c][k].astype(np.float32)])
    N0 = T + E
    # Combined visible/signal price px: last valid close when volume>0 and close>0.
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
    # Original signal map, then live-formula signals for real extension bars.
    sig_by_t = s.build_sig_by_t(sig_lists)
    orig_sig_by_t_copy = {k: list(v) for k, v in sig_by_t.items()}
    for c in COINS:
        if s.fx.spread_pct(c) > s.fx.SPREAD_CAP_PCT:
            continue
        C = bars[c]["C"].astype(np.float64)
        PX = px_ext[c]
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
        "original_minutes_T": T,
        "original_whole_days": WHOLE_DAYS,
        "original_end_utc": iso(END_TS),
        "real_extension_start_utc": iso(END_TS + 60),
        "real_extension_end_utc": iso(max_ts),
        "real_extension_end_ts": max_ts,
        "real_extension_minutes": E,
        "real_extension_missing_bars_forward_filled": filled,
        "real_extension_rows_in_db": len(rows),
        "combined_minutes_N0": N0,
        **flags(),
    }
    print("loaded extended tape", round(time.time() - t0, 1), "s", info, flush=True)
    return bars, px_ext, sig_by_t, orig_sig_by_t_copy, E, N0, info


def run_window(bars, px, sig_by_j, event_times, start_j, end_j, state, *,
               target, floor, goal, stop, hold, slots, slot_usd, size_frac,
               idx_map=None, return_state=False):
    """Run the settled contest cycle on a local bar window, keeping state across windows."""
    cash = float(state["cash"]) if state else 0.0
    openp = [dict(p) for p in state["openp"]] if state else []
    last_entry = dict(state["last_entry"]) if state else {}
    j = int(start_j)
    end_j = int(end_j)

    def baridx(jj):
        return int(idx_map[jj]) if idx_map is not None else jj

    while j < end_j:
        if openp:
            oi = baridx(j)
            eq_open = cash
            for p in openp:
                eq_open += p["N"] * (float(bars[p["coin"]]["O"][oi]) / p["entry_px"] - p["spread"])
            if eq_open <= floor + 1e-9:
                for p in openp:
                    c = p["coin"]
                    pr = min(float(bars[c]["O"][oi]), p["entry_px"])
                    cash += p["N"] * (pr / p["entry_px"] - p["spread"])
                return {"outcome": "loss", "end_idx": j, "balance": cash, "note": "floor_gap"}
            keep = []
            for p in openp:
                c = p["coin"]
                o = float(bars[c]["O"][oi]); l = float(bars[c]["L"][oi])
                sl = p["entry_px"] * (1.0 - stop)
                if l <= sl:
                    pr = min(o, sl)
                    cash += p["N"] * (pr / p["entry_px"] - p["spread"])
                else:
                    keep.append(p)
            openp = keep
            if openp:
                eq_low = cash
                for p in openp:
                    eq_low += p["N"] * (float(bars[p["coin"]]["L"][oi]) / p["entry_px"] - p["spread"])
                if eq_low <= floor + 1e-9:
                    for p in openp:
                        c = p["coin"]
                        pr = min(float(bars[c]["L"][oi]), p["entry_px"])
                        cash += p["N"] * (pr / p["entry_px"] - p["spread"])
                    return {"outcome": "loss", "end_idx": j, "balance": cash, "note": "floor_low"}
            keep = []
            for p in openp:
                c = p["coin"]
                o = float(bars[c]["O"][oi]); h = float(bars[c]["H"][oi]); cl = float(bars[c]["C"][oi])
                gl = p["entry_px"] * (1.0 + goal)
                if h >= gl:
                    pr = max(o, gl)
                    cash += p["N"] * (pr / p["entry_px"] - p["spread"])
                elif j >= p["entry_i"] + hold:
                    cash += p["N"] * (cl / p["entry_px"] - p["spread"])
                else:
                    keep.append(p)
            openp = keep
            eq_close = cash
            for p in openp:
                eq_close += p["N"] * (float(bars[p["coin"]]["C"][oi]) / p["entry_px"] - p["spread"])
            if eq_close >= target - 1e-9:
                for p in openp:
                    c = p["coin"]
                    cash += p["N"] * (float(bars[c]["C"][oi]) / p["entry_px"] - p["spread"])
                return {"outcome": "target", "end_idx": j, "balance": cash, "note": "target_close"}
            if eq_close <= floor + 1e-9:
                for p in openp:
                    c = p["coin"]
                    cash += p["N"] * (float(bars[c]["C"][oi]) / p["entry_px"] - p["spread"])
                return {"outcome": "loss", "end_idx": j, "balance": cash, "note": "floor_close"}
        if j < end_j - 1 and len(openp) < slots:
            oi = baridx(j)
            for c in sig_by_j.get(oi, ()):
                if len(openp) >= slots:
                    break
                if any(p["coin"] == c for p in openp):
                    continue
                le = last_entry.get(c)
                if le is not None and (j - le) < COOLDOWN:
                    continue
                px0 = float(px[c][oi])
                if not (px0 > 0):
                    continue
                visible = float(bars[c]["V"][oi]) * px0
                if visible <= 0:
                    continue
                eq_now = cash
                for p in openp:
                    eq_now += p["N"] * (float(bars[p["coin"]]["C"][oi]) / p["entry_px"])
                intended = min(float(slot_usd), RISK * eq_now / stop)
                if size_frac > 0:
                    intended = min(intended, float(size_frac) * eq_now)
                N = min(intended, max(0.0, cash), visible)
                if N < 1e-9:
                    continue
                last_entry[c] = j
                cash -= N
                openp.append({"coin": c, "entry_i": j, "entry_px": px0,
                              "N": N, "spread": float(s.fx.SPREAD[c])})
        if not openp:
            if j + 1 >= end_j:
                break
            pos = bisect.bisect_left(event_times, j + 1)
            if pos >= len(event_times):
                j = end_j
                break
            j = int(event_times[pos])
        else:
            j += 1
    oi = baridx(end_j - 1)
    marked = cash
    for p in openp:
        marked += p["N"] * (float(bars[p["coin"]]["C"][oi]) / p["entry_px"] - p["spread"])
    res = {"outcome": "unresolved", "end_idx": end_j - 1, "balance": marked,
           "cash": cash, "openp": openp, "last_entry": last_entry, "note": "window_end"}
    return res


# Shared-memory worker state.
_W = {}


def _put_shm(key, arr, specs, handles):
    from multiprocessing import shared_memory
    shm = shared_memory.SharedMemory(create=True, size=arr.nbytes)
    view = np.ndarray(arr.shape, dtype=arr.dtype, buffer=shm.buf)
    view[:] = arr
    handles.append(shm)
    specs[key] = {"name": shm.name, "shape": list(arr.shape), "dtype": arr.dtype.str}


def init_worker(specs):
    from multiprocessing import shared_memory
    handles = {}
    arrs = {}
    for key, sp in specs.items():
        shm = shared_memory.SharedMemory(name=sp["name"])
        arrs[key] = np.ndarray(tuple(sp["shape"]), dtype=np.dtype(sp["dtype"]), buffer=shm.buf)
        handles[key] = shm
    bars = {}
    px = {}
    for i, c in enumerate(COINS):
        bars[c] = {k: arrs[k][i] for k in ("O", "H", "L", "C", "V")}
        px[c] = arrs["px"][i]
    SIG = arrs["sig"]
    sig_by_t = {}
    for i, c in enumerate(COINS):
        ts = np.flatnonzero(SIG[i])
        for t in ts:
            sig_by_t.setdefault(int(t), []).append(c)
    orig_mask = np.zeros(T, dtype=bool)
    for t in sig_by_t.keys():
        if 0 <= t < T:
            orig_mask[t] = True
    _W.update({"handles": handles, "bars": bars, "px": px, "sig_by_t": sig_by_t,
               "orig_sig_mask": orig_mask, "combined_N0": arrs["O"].shape[1]})


def make_seed(tn, start_day, run_idx):
    key = f"2026-12-29|{tn}|{start_day}|{run_idx}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:16], 16)


def worker_boot(task):
    (tn, start_day, run_idx, st, state_boot, allowed, cfg, n0, seed) = task
    rng = random.Random(seed)
    days_needed = (allowed + 1439) // 1440
    nblocks = (days_needed + BLOCK_DAYS - 1) // BLOCK_DAYS
    days = np.empty(nblocks * BLOCK_DAYS, dtype=np.int32)
    used_blocks = []
    for k in range(nblocks):
        b = rng.randrange(N_BLOCK_STARTS)
        used_blocks.append(b)
        days[k * BLOCK_DAYS:(k + 1) * BLOCK_DAYS] = np.arange(b, b + BLOCK_DAYS, dtype=np.int32)
    days = days[:days_needed]
    idx_map = (days[:, None] * 1440 + np.arange(1440, dtype=np.int32)[None, :]).ravel()[:allowed]
    idx_map = np.ascontiguousarray(idx_map, dtype=np.int32)
    event_times = np.flatnonzero(_W["orig_sig_mask"][idx_map])
    res = run_window(
        _W["bars"], _W["px"], _W["sig_by_t"], event_times, 0, allowed, state_boot,
        target=cfg["principal"] * 1.12, floor=cfg["principal"] * 0.97,
        goal=cfg["goal"], stop=cfg["stop"], hold=cfg["hold"],
        slots=cfg["slots"], slot_usd=cfg["slot_usd"], size_frac=cfg["size_frac"],
        idx_map=idx_map,
    )
    if res["outcome"] in ("target", "loss"):
        global_end = n0 + int(res["end_idx"])
        days_total = (global_end - st) / 1440.0
        at_cap = False
    else:
        days_total = (n0 + allowed - 1 - st) / 1440.0
        at_cap = True
    return {
        "event": "bootstrap_attempt_run",
        "tier": tn,
        "start_day": int(start_day),
        "run": int(run_idx),
        "seed": str(seed),
        "outcome": res["outcome"],
        "days_total": round(days_total, 6),
        "at_cap": bool(at_cap),
        "blocks_drawn": int(nblocks),
        "days_needed": int(days_needed),
        "allowed_minutes": int(allowed),
        "cap_total_days": round(MAX_MULT * T / 1440.0, 6),
        "paper": True, "sent": False, "phone_push": False,
    }


def main():
    t0 = time.time()
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = load_extended_tape()
    ev_orig_T = np.array(sorted([k for k in sig_by_t.keys() if k < T]), dtype=np.int64)
    ev_ext_local = np.array(sorted([k - T for k in sig_by_t.keys() if k >= T]), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)
    prior_fresh = json.load(open(PRIOR_FRESH, encoding="utf-8"))
    prior_fresh_contests = prior_fresh["contests"]
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}

    tiers = ("1k", "10k", "25k", "100k")
    tier_data = {}
    all_boot_tasks = []
    for tn in tiers:
        cfg = tier_contest_cfg(tn)
        P = cfg["principal"]
        ts = time.time()
        det_pass_days = []
        orig_pass = orig_loss = orig_unres = 0
        real_pass = real_loss = real_unres = 0
        unres_states = []
        step2_rows = []
        for st in STARTS:
            start_day = st // 1440
            resT = run_window(
                bars, px, sig_by_t, ev_orig_T, st, T, {"cash": P, "openp": [], "last_entry": {}},
                target=P * 1.12, floor=P * 0.97, goal=cfg["goal"], stop=cfg["stop"],
                hold=cfg["hold"], slots=cfg["slots"], slot_usd=cfg["slot_usd"],
                size_frac=cfg["size_frac"],
            )
            if resT["outcome"] == "target":
                orig_pass += 1
                det_pass_days.append((resT["end_idx"] - st) / 1440.0)
                continue
            if resT["outcome"] == "loss":
                orig_loss += 1
                continue
            orig_unres += 1
            if tn == "100k":
                marked = float(resT["balance"])
                step2_rows.append({
                    "tier": tn, "start_day": int(start_day),
                    "marked_balance_at_tape_end_usd": round(marked, 4),
                    "principal_usd": P,
                    "floor_usd": P * 0.97,
                    "above_floor": bool(marked > P * 0.97 + 1e-9),
                    "above_start_still_climbing": bool(marked > P + 1e-9),
                    "balance_pct_of_start": round(marked / P * 100.0, 4),
                    **flags(),
                })
            state_ext = {
                "cash": resT["cash"],
                "openp": [dict(p, entry_i=p["entry_i"] - T) for p in resT["openp"]],
                "last_entry": {c: v - T for c, v in resT["last_entry"].items()},
            }
            resE = run_window(
                bars, px, sig_by_t, ev_ext_local, 0, E, state_ext,
                target=P * 1.12, floor=P * 0.97, goal=cfg["goal"], stop=cfg["stop"],
                hold=cfg["hold"], slots=cfg["slots"], slot_usd=cfg["slot_usd"],
                size_frac=cfg["size_frac"], idx_map=idx_ext,
            )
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
            allowed = int(st + MAX_MULT * T - N0)
            if allowed <= 0:
                unres_states.append({"start_day": start_day, "start_i": st, "state": state_boot,
                                     "allowed": 0, "seed_base": None, **flags()})
                continue
            for run_idx in range(RUNS):
                seed = make_seed(tn, start_day, run_idx)
                all_boot_tasks.append((tn, start_day, run_idx, st, state_boot, allowed, cfg, N0, seed))
            unres_states.append({"start_day": start_day, "start_i": st, "state": state_boot,
                                 "allowed": allowed, **flags()})
        tier_data[tn] = {
            "cfg": cfg, "det_pass_days": det_pass_days,
            "orig_pass": orig_pass, "orig_loss": orig_loss, "orig_unres": orig_unres,
            "real_pass": real_pass, "real_loss": real_loss, "real_unres": real_unres,
            "unres_states": unres_states, "step2_rows": step2_rows,
            "det_passes": orig_pass + real_pass,
            "det_losses": orig_loss + real_loss,
        }
        # Validation of original phase against prior fresh study where the setting matches.
        prior_key = None
        if tn == "100k":
            prior_key = (prior_fresh_contests["100k"]["fresh_passes"], prior_fresh_contests["100k"]["fresh_losses"],
                         prior_fresh_contests["100k"]["fresh_unresolved"])
        elif tn == "25k":
            # prior scan best row: 25k slots1 stop2.9: passes54, losses8, unresolved76
            for r in prior_fresh["contest_scan_rows"]:
                if r["tier"] == "25k" and r["slots"] == 1 and abs(r["stop"] - 0.029) < 1e-9:
                    prior_key = (r["passes"], r["losses"], r["unresolved"])
        tier_data[tn]["validation_prior_original"] = (
            None if prior_key is None else
            {"prior": prior_key, "now": (orig_pass, orig_loss, orig_unres),
             "matches": bool(prior_key == (orig_pass, orig_loss, orig_unres)), **flags()}
        )
        print("PHASE", tn, "cfg", cfg["label"], "orig", orig_pass, orig_loss, orig_unres,
              "real", real_pass, real_loss, real_unres, "unres", len(unres_states),
              "tasks", len(unres_states) * RUNS, "sec", round(time.time() - ts, 1), flush=True)
        print(" VALID", tn, tier_data[tn]["validation_prior_original"], flush=True)

    # Build shared arrays for bootstrap workers.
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
    _put_shm("O", O, specs, handles)
    _put_shm("H", H, specs, handles)
    _put_shm("L", L, specs, handles)
    _put_shm("C", C, specs, handles)
    _put_shm("V", V, specs, handles)
    _put_shm("px", PX, specs, handles)
    _put_shm("sig", SIG, specs, handles)
    del O, H, L, C, V, PX, SIG
    boot_rows = []
    try:
        print("BOOT tasks", len(all_boot_tasks), "workers", NWORKERS, "sec prep", round(time.time() - ts, 1), flush=True)
        with mp.Pool(processes=NWORKERS, initializer=init_worker, initargs=(specs,)) as pool:
            n = 0
            for row in pool.imap_unordered(worker_boot, all_boot_tasks, chunksize=1):
                boot_rows.append(row)
                n += 1
                if n % 200 == 0:
                    print(" BOOT done", n, "/", len(all_boot_tasks), "elapsed", round(time.time() - ts, 1), flush=True)
        print("BOOT all done", len(boot_rows), "sec", round(time.time() - ts, 1), flush=True)
    finally:
        for shm in handles:
            try:
                shm.close()
                shm.unlink()
            except Exception:
                pass

    # Aggregate bootstrap rows by tier.
    for tn in tiers:
        td = tier_data[tn]
        rows = [r for r in boot_rows if r["tier"] == tn]
        td["boot_rows"] = rows
        td["boot_passes"] = sum(1 for r in rows if r["outcome"] == "target")
        td["boot_losses"] = sum(1 for r in rows if r["outcome"] == "loss")
        td["boot_unres"] = sum(1 for r in rows if r["outcome"] == "unresolved")
        td["boot_pass_days"] = [r["days_total"] for r in rows if r["outcome"] == "target"]
        den = len(STARTS) * RUNS
        td["denominator_attempt_runs"] = den
        td["weighted_passes"] = td["det_passes"] * RUNS + td["boot_passes"]
        td["weighted_losses"] = td["det_losses"] * RUNS + td["boot_losses"]
        td["pass_share"] = td["weighted_passes"] / den
        td["floor_share"] = td["weighted_losses"] / den
        td["unresolved_cap_share"] = td["boot_unres"] / den
        pass_days_weighted = td["det_pass_days"] * RUNS + td["boot_pass_days"]
        td["pass_days_weighted"] = pass_days_weighted
        td["median_days_to_pass"] = (round(float(statistics.median(pass_days_weighted)), 6)
                                     if pass_days_weighted else None)
        td["mean_days_to_pass"] = (round(float(statistics.mean(pass_days_weighted)), 6)
                                   if pass_days_weighted else None)
        print("FINAL", tn, f"pass {td['weighted_passes']}/{den} = {td['pass_share']*100:.2f}%",
              f"floor {td['weighted_losses']}/{den}={td['floor_share']*100:.2f}%",
              f"cap {td['boot_unres']}/{den}={td['unresolved_cap_share']*100:.2f}%",
              "median_days", td["median_days_to_pass"], flush=True)

    # Step 2: unfinished 100k at tape end.
    s2rows = tier_data["100k"]["step2_rows"]
    n_unfin = len(s2rows)
    n_above = sum(1 for r in s2rows if r["above_floor"])
    n_climb = sum(1 for r in s2rows if r["above_start_still_climbing"])
    n_both = sum(1 for r in s2rows if r["above_floor"] and r["above_start_still_climbing"])
    above_share = n_above / n_unfin if n_unfin else None
    climb_share = n_both / n_unfin if n_unfin else None
    step2_summary = {
        "tier": "100k",
        "unfinished_at_tape_end": n_unfin,
        "total_starts": len(STARTS),
        "unfinished_share_of_138": round(n_unfin / len(STARTS), 8),
        "above_floor_count": n_above,
        "above_floor_share_of_unfinished": round(above_share, 8) if above_share is not None else None,
        "above_floor_share_pct": round(above_share * 100.0, 4) if above_share is not None else None,
        "above_start_still_climbing_count": n_climb,
        "above_floor_and_still_climbing_count": n_both,
        "above_floor_and_still_climbing_share_of_unfinished": round(climb_share, 8) if climb_share is not None else None,
        "above_floor_and_still_climbing_share_pct": round(climb_share * 100.0, 4) if climb_share is not None else None,
        "median_marked_balance_unfinished_usd": round(float(statistics.median(
            [r["marked_balance_at_tape_end_usd"] for r in s2rows])), 2) if s2rows else None,
        "still_climbing_definition": "marked balance at tape end (open positions valued at last close net of spread) is above the starting principal",
        "paper": True, "sent": False, "phone_push": False,
    }
    print("STEP2", step2_summary, flush=True)

    # Step 4: ladder with per-tier contest settings and kept funded side.
    fees = {"1k": 20.0, "10k": 90.0, "25k": 250.0, "100k": 1000.0}
    rung_rows = []
    for tn in tiers:
        td = tier_data[tn]
        cfg = td["cfg"]
        ps = prior_solved[tn]
        P = cfg["principal"]
        N = 0.096 * P
        q1 = float(ps["first_climb_share_q1"])
        c1 = float(ps["first_climb_mean_days_c1"])
        F = float(ps["funded_paychecks_per_attempt_F"])
        p = float(td["pass_share"])
        dc = td["median_days_to_pass"]
        fee = fees[tn]
        finite = p > 0 and dc is not None and q1 > 0
        if finite:
            attempts = 1.0 / (p * q1)
            days = dc / (p * q1) + c1 / q1
            fees_paid = fee * attempts
            net_external = fees_paid - N
            basis = "measured (contest extension; funded side kept measured)"
        else:
            # Mark estimate explicitly; use lower measured tier contest p/dc as fallback if available.
            src = "10k" if tn in ("25k", "100k") else "10k"
            p_fb = tier_data[src]["pass_share"] if tier_data.get(src, {}).get("pass_share", 0) > 0 else None
            dc_fb = tier_data[src]["median_days_to_pass"] if src in tier_data else None
            if p_fb and dc_fb:
                attempts = 1.0 / (p_fb * q1)
                days = dc_fb / (p_fb * q1) + c1 / q1
                fees_paid = fee * attempts
                net_external = fees_paid - N
                basis = f"estimate: contest p and dc taken from {src} measured extension because {tn} has no measured passes"
            else:
                attempts = days = fees_paid = net_external = None
                basis = "estimate: no measured contest pass"
        rung_rows.append({
            "tier": tn,
            "contest_setting": cfg["label"],
            "contest_slots": cfg["slots"],
            "contest_slot_usd": cfg["slot_usd"],
            "contest_ticket_pct_start": round(cfg["ticket_pct_start"], 6),
            "contest_stop": cfg["stop"],
            "contest_pass_share_p": p,
            "contest_pass_share_pct": round(p * 100.0, 4),
            "contest_median_days_dc": dc,
            "funded_setting_kept": f"{ps['funded_size_frac']*100:.0f}% size, {ps['funded_stop']*100:.2f}% stop",
            "funded_q1": q1,
            "funded_c1_days": c1,
            "funded_qR": float(ps["repeat_share_qR"]),
            "funded_F": F,
            "net_paycheck_N_usd": round(N, 2),
            "fee_usd": fee,
            "expected_attempts_to_promotion": round(attempts, 4) if attempts is not None else None,
            "expected_days_to_promotion": round(days, 4) if days is not None else None,
            "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
            "net_check_usd": round(N, 2),
            "net_external_cash_to_promotion_usd": round(net_external, 2) if net_external is not None else None,
            "basis": basis,
            **flags(),
        })
    # Paths from a $1k start.
    path_defs = [
        ("to $10k challenge (next rung)", ["1k"]),
        ("to $25k challenge (next rung)", ["1k", "10k"]),
        ("to $100k challenge (next rung)", ["1k", "10k", "25k"]),
        ("to funded $100k first net check", ["1k", "10k", "25k", "100k"]),
    ]
    by_t = {r["tier"]: r for r in rung_rows}
    path_rows = []
    for label, rungs in path_defs:
        rs = [by_t[t] for t in rungs]
        finite = all(r["expected_days_to_promotion"] is not None for r in rs)
        basis = "measured" if all(r["basis"].startswith("measured") for r in rs) and finite else "estimate"
        if finite:
            days = sum(r["expected_days_to_promotion"] for r in rs)
            fees_paid = sum(r["expected_fees_paid_usd"] for r in rs)
            checks = sum(r["net_check_usd"] for r in rs)
            net_ext = fees_paid - checks
        else:
            days = fees_paid = checks = net_ext = None
        path_rows.append({
            "start": "1k", "path": label, "rungs": "+".join(rungs),
            "expected_days": round(days, 2) if days is not None else None,
            "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
            "net_checks_received_usd": round(checks, 2) if checks is not None else None,
            "net_external_cash_usd": round(net_ext, 2) if net_ext is not None else None,
            "basis": basis,
            **flags(),
        })
        print("PATH", label, path_rows[-1], flush=True)
    worst_rung = max(rung_rows, key=lambda r: (r["expected_days_to_promotion"] if r["expected_days_to_promotion"] is not None else 1e18,
                                               1.0 - r["contest_pass_share_p"]))
    print("WORST", worst_rung["tier"], worst_rung["expected_days_to_promotion"], worst_rung["contest_pass_share_pct"], flush=True)

    # Build tier result rows.
    tier_rows = []
    for tn in tiers:
        td = tier_data[tn]; cfg = td["cfg"]
        tier_rows.append({
            "tier": tn,
            "contest_setting": cfg["label"],
            "contest_slots": cfg["slots"], "contest_slot_usd": cfg["slot_usd"],
            "contest_stop": cfg["stop"],
            "original_tape_passes": td["orig_pass"],
            "original_tape_floor_hits": td["orig_loss"],
            "original_tape_unresolved": td["orig_unres"],
            "real_extension_passes": td["real_pass"],
            "real_extension_floor_hits": td["real_loss"],
            "real_extension_unresolved": td["real_unres"],
            "unfinished_attempts_entering_bootstrap": len(td["unres_states"]),
            "bootstrap_runs_per_attempt": RUNS,
            "bootstrap_attempt_runs": len(td["boot_rows"]),
            "bootstrap_passes": td["boot_passes"],
            "bootstrap_floor_hits": td["boot_losses"],
            "bootstrap_unresolved_at_cap": td["boot_unres"],
            "attempt_runs_denominator": td["denominator_attempt_runs"],
            "weighted_passes": td["weighted_passes"],
            "weighted_floor_hits": td["weighted_losses"],
            "final_pass_share": round(td["pass_share"], 8),
            "final_pass_share_pct": round(td["pass_share"] * 100.0, 4),
            "final_floor_share": round(td["floor_share"], 8),
            "final_floor_share_pct": round(td["floor_share"] * 100.0, 4),
            "final_unresolved_at_cap_share": round(td["unresolved_cap_share"], 8),
            "final_unresolved_at_cap_share_pct": round(td["unresolved_cap_share"] * 100.0, 4),
            "median_days_to_pass": td["median_days_to_pass"],
            "mean_days_to_pass": td["mean_days_to_pass"],
            "validation_prior_original": td["validation_prior_original"],
            **flags(),
        })

    out = {
        "format": "paper_extension_bootstrap_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False, "old_files_kept": True,
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "engine": "settled live-ticket engine: 24m +2.601% entry; goal +5.0%; stop per tier (2.90% ladder settings, 2.60% live 100k); hold 240m; zero fees; spread once at exit; stops first; floor inside every trade; ticket min($5,000 slot, risk, cash, visible minute dollar volume); compounding.",
        "tape": {"original_minutes": T, "original_whole_days": WHOLE_DAYS,
                 "original_start_utc": iso(START_TS), "original_end_utc": iso(END_TS),
                 "daily_starts": len(STARTS), **flags()},
        "real_extension": ext_info,
        "bootstrap_rules": {
            "method": "block bootstrap of whole original tape days after real extension bars end",
            "block_length_whole_days": BLOCK_DAYS,
            "block_length_minutes": BLOCK_DAYS * 1440,
            "possible_block_starts": N_BLOCK_STARTS,
            "block_start_range_days": "0 through 133 inclusive",
            "sampling": "blocks drawn uniformly with replacement via Python random.Random(seed).randrange(134); block start b gives original days b..b+4 in order; concatenated; last block truncated to allowed minutes",
            "blocks_per_run": "ceil(days_needed / 5), where days_needed = ceil(allowed_minutes / 1440) and allowed_minutes = start_i + 4*original_tape_minutes - (original_tape_minutes + real_extension_minutes); max blocks recorded per row",
            "blocks_drawn_min": int(min(r["blocks_drawn"] for r in boot_rows)) if boot_rows else None,
            "blocks_drawn_max": int(max(r["blocks_drawn"] for r in boot_rows)) if boot_rows else None,
            "days_needed_min": int(min(r["days_needed"] for r in boot_rows)) if boot_rows else None,
            "days_needed_max": int(max(r["days_needed"] for r in boot_rows)) if boot_rows else None,
            "day_trades_rule": "each sampled block copies its original whole-day bars and its original whole-day entry-signal minutes; no signal is recomputed across block seams",
            "runs_per_unfinished_attempt": RUNS,
            "max_attempt_duration": "4 x original tape length = 795,188 minutes from each attempt start; stops earlier on pass +12% or floor -3%",
            "seed_rule": "int(sha256('2026-12-29|tier|start_day|run_idx').hexdigest()[:16],16) passed to random.Random",
            "ensemble_counting": "deterministic attempts resolved before bootstrap carry their outcome in all 20 runs; denominator = 138 starts x 20 runs = 2760 attempt-runs per tier; median pass days over all passing attempt-runs weighted the same way",
            **flags(),
        },
        "tier_extension_results": tier_rows,
        "step2_unfinished_100k_at_tape_end": step2_summary,
        "step2_unfinished_100k_rows": s2rows,
        "ladder_rung_rows": rung_rows,
        "ladder_paths_from_1k": path_rows,
        "worst_rung": worst_rung["tier"],
        "funded_side_kept": "not re-solved: 1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%",
        **flags(),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    with open(OUT_JOURNAL, "w", encoding="utf-8") as jf:
        def jw(row):
            jf.write(json.dumps(row, separators=(",", ":")) + "\n")
        jw({"event": "engine", "engine": out["engine"], "tape": out["tape"], "real_extension": ext_info, **flags()})
        jw({"event": "bootstrap_rules", **out["bootstrap_rules"]})
        for r in tier_rows:
            jw({"event": "tier_extension_result", **{k: v for k, v in r.items() if k != "validation_prior_original"}, **flags()})
            if r["validation_prior_original"]:
                jw({"event": "validation", "tier": r["tier"], **r["validation_prior_original"]})
        for r in boot_rows:
            jw(r)
        jw({"event": "step2_summary", **step2_summary})
        for r in s2rows:
            jw({"event": "step2_unfinished_100k", **r})
        for r in rung_rows:
            jw({"event": "ladder_rung", **r})
        for r in path_rows:
            jw({"event": "ladder_path", **r})

    # Report.
    def fmt_num(v):
        return "n/a" if v is None else f"{v:.2f}"

    def fmt_usd(v):
        return "n/a" if v is None else f"${v:,.2f}"

    L = []
    A = L.append
    A("# Contest extension with real bars and block bootstrap - 2026-12-29 (PAPER ONLY)")
    A("")
    A("Paper only. No live change. No restart. No new rule. Old files kept. Every data row has `paper:true`, `sent:false`, `phone_push:false`.")
    A("")
    A("**Engine:** the settled live-ticket engine only. Entry 24m +2.601%; goal +5.0%; hold 240m; zero fees; spread once on exit; stops first; floor inside every trade; ticket `min($5,000 slot, risk, cash, visible minute dollar volume)`; compounding. Stops: 2.90% for the 1k/10k/25k ladder contest settings; 2.60% for the live 100k contest setting.")
    A("")
    A("## Rules used (exact)")
    A("")
    A(f"- **Original tape:** {T:,} minutes = {WHOLE_DAYS} whole days, {iso(START_TS)} through {iso(END_TS)}; 138 chronological fresh daily starts.")
    A(f"- **Real bars after tape end:** `kraken_scout/ohlcv_cache.db` bars from {iso(END_TS + 60)} through {iso(ext_info['real_extension_end_ts'])} = **{E} real minute bars**. Missing values are forward-filled from the last close with volume 0. Live entry signals are computed on the extended real series with the same formula. Attempts continue with balance, open positions and cooldowns intact.")
    A(f"- **Block bootstrap after real bars end:** {BLOCK_DAYS} whole original days per block ({BLOCK_DAYS*1440:,} minutes); **{N_BLOCK_STARTS} possible block starts** (original day 0 through 133). Blocks are drawn uniformly with replacement. Each sampled block keeps its whole-day bars and its original whole-day entry-signal minutes together; no signal is recomputed across block seams. The block count per run is `ceil(days_needed / 5)`, where `days_needed = ceil(allowed_minutes / 1440)` and `allowed_minutes = start_i + 4 x {T:,} - {N0:,}`; the final block is truncated to allowed minutes. Across the {len(boot_rows)} bootstrap runs actually drawn: **{min(r['blocks_drawn'] for r in boot_rows)} to {max(r['blocks_drawn'] for r in boot_rows)} blocks per run** ({min(r['days_needed'] for r in boot_rows)} to {max(r['days_needed'] for r in boot_rows)} days drawn; max {max(r['blocks_drawn'] for r in boot_rows)} blocks).")
    A(f"- **Runs per attempt:** **{RUNS} independent bootstrap runs per unfinished attempt per tier**. Seed = `int(sha256('2026-12-29|tier|start_day|run_idx').hexdigest()[:16],16)` passed to Python `random.Random`.")
    A(f"- **Attempt cap:** up to **4 x original tape length = {MAX_MULT*T:,} minutes** from each attempt start, or earlier on pass (+12%) or floor (-3%).")
    A("- **Ensemble counting:** attempts resolved before bootstrap carry the same outcome in all 20 runs. Denominator = 138 starts x 20 runs = 2,760 attempt-runs per tier. Pass share, floor share and cap-unresolved share use that denominator; median days to pass is over all passing attempt-runs with deterministic passes weighted the same way.")
    A("")

    A("## 1-3. Extension results for all four tiers")
    A("")
    A("| Tier | Contest setting | Original tape pass / floor / unres | Real bars pass / floor / unres | Bootstrap pass / floor / cap-unres (attempt-runs) | Final pass share | Final floor share | Still unresolved at 4x | Median days to pass |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for tn in tiers:
        r = next(x for x in tier_rows if x["tier"] == tn)
        A(f"| {tn} | {r['contest_setting']} | {r['original_tape_passes']} / {r['original_tape_floor_hits']} / {r['original_tape_unresolved']} | "
          f"{r['real_extension_passes']} / {r['real_extension_floor_hits']} / {r['real_extension_unresolved']} | "
          f"{r['bootstrap_passes']} / {r['bootstrap_floor_hits']} / {r['bootstrap_unresolved_at_cap']} of {r['bootstrap_attempt_runs']} | "
          f"**{r['final_pass_share_pct']:.2f}%** ({r['weighted_passes']}/{r['attempt_runs_denominator']}) | "
          f"{r['final_floor_share_pct']:.2f}% | {r['final_unresolved_at_cap_share_pct']:.2f}% | "
          f"{fmt_num(r['median_days_to_pass'])} |")
    A("")
    for tn in tiers:
        v = tier_data[tn]["validation_prior_original"]
        if v:
            A(f"- Validation of original-tape phase at {tn} against the prior fresh study: prior {v['prior']}, now {v['now']}, matches: **{v['matches']}**.")
    A("")

    A("## 2. Unfinished 100k attempts at the old tape end")
    A("")
    A(f"- **Unfinished 100k attempts at old tape end:** {step2_summary['unfinished_at_tape_end']}/138 = {step2_summary['unfinished_share_of_138']*100:.2f}%.")
    A(f"- **Still above the floor at old tape end:** **{step2_summary['above_floor_count']}/{step2_summary['unfinished_at_tape_end']} = {step2_summary['above_floor_share_pct']:.2f}%** of unfinished attempts.")
    A(f"- **Above the floor and still climbing (marked balance above starting principal):** **{step2_summary['above_floor_and_still_climbing_count']}/{step2_summary['unfinished_at_tape_end']} = {step2_summary['above_floor_and_still_climbing_share_pct']:.2f}%** of unfinished attempts.")
    A(f"- **Median marked balance of unfinished 100k attempts at tape end:** ${step2_summary['median_marked_balance_unfinished_usd']:,.2f}.")
    A("")
    A("Marked balance values open positions at the last tape close net of spread, the same way the engine marks equity. The floor is $97,000 and the start is $100,000. The above-floor share shows that 0 of the 96 unfinished attempts were real floor fails at tape end; the continuing climb share is the part still above start.")

    A("## 4. Ladder with per-tier contest settings and kept funded side")
    A("")
    A("Funded side is kept unchanged and not re-solved: 1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%. Formula: expected attempts to promotion = `1/(p x q1)`; days on rung = `dc/(p x q1) + c1/q1`; fees = `fee x attempts`; net external cash = fees minus net check `N`; `N = 9.6% of principal`. Positive net external cash = cash put in; negative = net cash received.")
    A("")
    A("| Tier | Contest setting | Contest p | dc middle days | Funded setting kept | q1 | c1 days | F | N | Fee | Attempts | Days on rung | Fees paid | Net external cash | Basis |")
    A("|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in rung_rows:
        A(f"| {r['tier']} | {r['contest_setting']} | {r['contest_pass_share_pct']:.2f}% | "
          f"{fmt_num(r['contest_median_days_dc'])} | "
          f"{r['funded_setting_kept']} | {r['funded_q1']*100:.2f}% | {r['funded_c1_days']:.2f} | {r['funded_F']:.4f} | "
          f"${r['net_paycheck_N_usd']:,.0f} | ${r['fee_usd']:,.0f} | "
          f"{fmt_num(r['expected_attempts_to_promotion'])} | "
          f"{fmt_num(r['expected_days_to_promotion'])} | "
          f"{fmt_usd(r['expected_fees_paid_usd'])} | "
          f"{fmt_usd(r['net_external_cash_to_promotion_usd'])} | {r['basis']} |")
    A("")
    A("### Paths from a $1k start")
    A("")
    A("| Path | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |")
    A("|---|---|---:|---:|---:|---:|---|")
    for p in path_rows:
        A(f"| {p['path']} | {p['rungs']} | {fmt_num(p['expected_days'])} | "
          f"{fmt_usd(p['expected_fees_paid_usd'])} | "
          f"{fmt_usd(p['net_checks_received_usd'])} | "
          f"{fmt_usd(p['net_external_cash_usd'])} | {p['basis']} |")
    A("")
    A("Worst rung by expected days on the rung: **" + worst_rung["tier"] + "** (" +
      (f"{worst_rung['expected_days_to_promotion']:.2f} days" if worst_rung['expected_days_to_promotion'] is not None else "n/a") +
      f", contest pass {worst_rung['contest_pass_share_pct']:.2f}%).")
    A("")

    A("## End five lines")
    r100 = next(r for r in tier_rows if r["tier"] == "100k")
    A(f"- **100k pass share after the extension:** {r100['final_pass_share_pct']:.2f}% ({r100['weighted_passes']}/{r100['attempt_runs_denominator']} attempt-runs; median days to pass {fmt_num(r100['median_days_to_pass'])}; floor {r100['final_floor_share_pct']:.2f}%).")
    A(f"- **Share of unfinished 100k attempts still above the floor:** {step2_summary['above_floor_count']}/{step2_summary['unfinished_at_tape_end']} = {step2_summary['above_floor_share_pct']:.2f}%; {step2_summary['above_floor_and_still_climbing_count']}/{step2_summary['unfinished_at_tape_end']} = {step2_summary['above_floor_and_still_climbing_share_pct']:.2f}% were also above starting principal (still climbing).")
    worst_days_txt = 'n/a' if worst_rung['expected_days_to_promotion'] is None else f"{worst_rung['expected_days_to_promotion']:.2f} days on the rung"
    A(f"- **Worst rung in the ladder:** {worst_rung['tier']} at {worst_rung['contest_pass_share_pct']:.2f}% contest pass, {worst_days_txt}.")
    pfull = path_rows[-1]
    pfull_days = 'n/a' if pfull['expected_days'] is None else f"{pfull['expected_days']:.2f} days"
    A(f"- **Days to the funded $100k first check from $1k:** {pfull_days} (net external cash {fmt_usd(pfull['net_external_cash_usd'])}; basis {pfull['basis']}).")
    all_paths_finite = all(p["expected_days"] is not None for p in path_rows)
    if all_paths_finite:
        reach = "Yes, on this extension measurement: every rung has a positive measured pass share with the current entry, so the whole ladder is reachable in finite expected time, though the 100k rung is slow."
    else:
        reach = "No, not on measured passes: at least one rung still has no measured passes, so the whole ladder is not reachable on measured data."
    A(f"- **Is the whole ladder reachable with the current entry?** {reach}")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name, "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
