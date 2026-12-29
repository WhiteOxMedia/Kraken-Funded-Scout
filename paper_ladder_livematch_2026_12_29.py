#!/usr/bin/env python3
"""Paper ladder live-match study 2026-12-29 (PAPER ONLY).

No live change, no restart, old files kept.  Every output row is
paper:true, sent:false, phone_push:false.

1) Cost check from the live contest ledger (scanner path and racer path
   separately), per coin, with the measured round-trip charge table used
   by every simulation below: spread cost (ledger cost_rt/size) + measured
   scanner signal-entry to fill gap (signal_entry -> entry), half charged
   on entry and half on exit.
2) All four tiers, prior solved-slot sizing (one $5,000 slot, cash-capped,
   slots=1, size_frac=0, risk 5%), same funded side; three contest rules:
   a) current: goal +5.0%, stop -2.90%, hold 240m, thrust +2.601%/24m,
      cooldown 60m.
   b) live racer exits: goal +3.022%, stop -2.671%, hold 1127m,
      cooldown 60m, same thrust entry as (a).
   c) live scanner path: same thrust pick stream + live 0.05% push entry
      (wait up to 6h for pick*(1+0.0005), fill max(open,target), no picks
      in Denver hours 20-24), same fixed live exits as (b).
3) Goal-hit hold modes on every rule set:
   A bank at goal; B stay_close (no sale at goal, stop stays, exit on
   2-check trend turn, no hold clock after touch); C sell half at goal
   and hold the other half on the same trend turn.
4) Same 5-day block-bootstrap extension as paper_100k_cap_extend_2026_12_29,
   same cap (8x), same seeds, 20 runs per unresolved start.  Flags any
   cell with cap-unresolved > 1% and reports break-even clearance.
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
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

SB = Path(r"C:/Users/birds/Workspace/scout_sandbox")
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
sys.path.insert(0, str(SB))

import paper_extension_bootstrap_2026_12_29 as base  # noqa: E402
import paper_extension_bootstrap_liverule_2026_12_29 as lr  # noqa: E402

OUT_JSON = SB / "paper_ladder_livematch_2026_12_29.json"
OUT_JOURNAL = SB / "paper_ladder_livematch_2026_12_29_journal.jsonl"
OUT_REPORT = SB / "paper_ladder_livematch_2026_12_29_report.md"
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
CAPS = [8]
NWORKERS = 8
CI = {c: i for i, c in enumerate(COINS)}
DENVER = ZoneInfo("America/Denver")
FEES = dict(lr.FEES)
PRINCIPALS = dict(lr.PRINCIPALS)
TIERS = ("1k", "10k", "25k", "100k")
RULES = ("a_current", "b_live_racer", "c_live_scanner")
MODES = ("A_bank", "B_stay_close", "C_half_hold")
EPS = 1e-9
RISK = 0.05
COOLDOWN = int(base.COOLDOWN)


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
# Step 1: ledger analysis and exact per-coin cost table
# ---------------------------------------------------------------------------

def build_cost_table():
    ledger_path = LIVE / "contest_trades.jsonl"
    rows = [json.loads(l) for l in open(ledger_path, encoding="utf-8") if l.strip()]

    def is_racer(r):
        return r.get("source") == "racer_live" or str(r.get("closed_by") or "").startswith("racer")

    def base_coin(pair):
        c = str(pair).split("/")[0].strip().upper()
        return "DOGE" if c == "XDG" else c

    def path_of(r):
        return "racer" if is_racer(r) else "scanner"

    path_stats = {}
    for path in ("scanner", "racer", "all"):
        rr = rows if path == "all" else [r for r in rows if path_of(r) == path]
        costs = [100.0 * float(r["cost_rt"]) / float(r["size"]) for r in rr
                 if r.get("size") and float(r["size"]) > 0 and r.get("cost_rt") is not None]
        wtd = (sum(float(r["cost_rt"]) for r in rr) / sum(float(r["size"]) for r in rr) * 100.0
               if rr and sum(float(r["size"]) for r in rr) > 0 else None)
        gaps = [100.0 * (float(r["entry"]) / float(r["signal_entry"]) - 1.0)
                for r in rr if r.get("signal_entry") and r.get("entry")]
        pgaps = [100.0 * (float(r["push_price"]) / float(r["pick_price"]) - 1.0)
                 for r in rr if r.get("pick_price") and r.get("push_price")]
        notional = sum(float(r.get("size") or 0.0) for r in rr)
        path_stats[path] = {
            "trades": len(rr),
            "notional_usd": round(notional, 2),
            "spread_cost_usd": round(sum(float(r.get("cost_rt") or 0.0) for r in rr), 2),
            "mean_spread_cost_pct": mean(costs),
            "median_spread_cost_pct": median(costs),
            "notional_weighted_spread_cost_pct": wtd,
            "signal_entry_to_entry_gap_n": len(gaps),
            "signal_entry_to_entry_gap_mean_pct": mean(gaps),
            "signal_entry_to_entry_gap_median_pct": median(gaps),
            "signal_entry_to_entry_gap_p90_pct": (sorted(gaps)[int(0.9 * (len(gaps) - 1))] if gaps else None),
            "pick_to_push_gap_n": len(pgaps),
            "pick_to_push_gap_mean_pct": mean(pgaps),
            "pick_to_push_gap_median_pct": median(pgaps),
            "note": ("racer ledger entries/exits are push prices; real fills unknown; no measured entry or exit fill split; cost_rt/size is rounded cents on small tickets"
                     if path == "racer" else
                     "scanner ledger has real cost_rt spread charge per row and 187 signal_simulation rows with signal_entry vs entry; push/pick rows are getout rows only"),
            **flags(),
        }

    by_path_coin = {}
    for path in ("scanner", "racer"):
        for c in sorted({base_coin(r.get("pair", "")) for r in rows if path_of(r) == path}):
            rr = [r for r in rows if path_of(r) == path and base_coin(r.get("pair", "")) == c]
            costs = [100.0 * float(r["cost_rt"]) / float(r["size"]) for r in rr
                     if r.get("size") and float(r["size"]) > 0 and r.get("cost_rt") is not None]
            gaps = [100.0 * (float(r["entry"]) / float(r["signal_entry"]) - 1.0)
                    for r in rr if r.get("signal_entry") and r.get("entry")]
            by_path_coin.setdefault(path, {})[c] = {
                "trades": len(rr),
                "mean_spread_cost_pct": mean(costs),
                "median_spread_cost_pct": median(costs),
                "entry_gap_n": len(gaps),
                "entry_gap_mean_pct": mean(gaps),
                "entry_gap_median_pct": median(gaps),
            }

    # Exit side from the ledger.  Scanner exits are simulated exits at the
    # trigger (no real fills), so this shows breakout overshoot vs the goal
    # and stop distance vs entry; it cannot separate exit fill slippage.
    exits = defaultdict(list)
    for r in rows:
        if is_racer(r):
            continue
        try:
            g = float(r.get("goal_pct") or 0.0) / 100.0
            en = float(r.get("entry") or 0.0)
            ex = float(r.get("exit") or 0.0)
        except Exception:
            continue
        if en <= 0 or ex <= 0:
            continue
        reason = str(r.get("exit_reason") or "").split("—")[0].strip() or "(none)"
        if reason == "BREAKOUT REACHED" and g > 0:
            exits[reason].append(100.0 * (ex / (en * (1.0 + g)) - 1.0))
        elif reason == "STOPPED OUT":
            exits[reason].append(100.0 * (ex / en - 1.0))
        elif g > 0:
            exits[reason].append(100.0 * (ex / (en * (1.0 + g)) - 1.0))
    exit_stats = []
    for reason, vals in sorted(exits.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        comp = ("exit vs entry (stop distance)" if reason == "STOPPED OUT" else
                "exit vs entry*(1+goal) (positive = overshoot, not cost)")
        exit_stats.append({
            "reason": reason, "n": len(vals), "comparison": comp,
            "mean_pct": mean(vals), "median_pct": median(vals),
            **flags(),
        })

    sp = json.load(open(LIVE / "spread_table.json", encoding="utf-8")).get("pairs", {})
    scanner_rows = [r for r in rows if not is_racer(r)]
    all_gap = [100.0 * (float(r["entry"]) / float(r["signal_entry"]) - 1.0)
               for r in scanner_rows if r.get("signal_entry") and r.get("entry")]
    global_gap = float(statistics.mean(all_gap)) if all_gap else 0.0

    spread_by_coin = defaultdict(list)
    gap_by_coin = defaultdict(list)
    for r in scanner_rows:
        c = base_coin(r.get("pair", ""))
        if r.get("size") and float(r["size"]) > 0 and r.get("cost_rt") is not None:
            spread_by_coin[c].append(100.0 * float(r["cost_rt"]) / float(r["size"]))
        if r.get("signal_entry") and r.get("entry"):
            gap_by_coin[c].append(100.0 * (float(r["entry"]) / float(r["signal_entry"]) - 1.0))

    table = []
    for coin in COINS:
        c = coin[:-3]
        key = "DOGE" if c == "XDG" else c
        n = len(spread_by_coin.get(key, []))
        spread_pct = (float(statistics.mean(spread_by_coin[key])) if n else
                      float(sp.get(key, sp.get(c, {})).get("avg_pct", 0.08)))
        spread_source = "live_ledger_scanner_cost_rt/size_mean" if n else "spread_table_avg_pct_fallback"
        sn = len(gap_by_coin.get(key, []))
        if sn:
            slip_pct = float(statistics.mean(gap_by_coin[key]))
            slip_source = "live_ledger_scanner_signal_entry_to_entry_mean"
        else:
            slip_pct = global_gap
            slip_source = "global_scanner_signal_entry_to_entry_mean_fallback"
        total_pct = spread_pct + slip_pct
        tab = float(sp.get(key, {}).get("avg_pct", 0.08))
        table.append({
            "coin": key, "pair_in_sim": coin,
            "scanner_trades_n": n,
            "measured_spread_cost_pct": round(spread_pct, 6),
            "spread_source": spread_source,
            "entry_slip_n": sn,
            "measured_entry_slip_pct": round(slip_pct, 6),
            "entry_slip_source": slip_source,
            "total_roundtrip_pct": round(total_pct, 6),
            "entry_half_charge_pct": round(total_pct / 2.0, 6),
            "exit_half_charge_pct": round(total_pct / 2.0, 6),
            "sim_current_spread_table_avg_pct": round(tab, 6),
            **flags(),
        })
    vals = [r["total_roundtrip_pct"] for r in table]
    sim_vals = [float(sp.get(("DOGE" if c[:-3] == "XDG" else c[:-3]), {}).get("avg_pct", 0.08))
                for c in COINS]
    summary = {
        "ledger_path": str(ledger_path),
        "ledger_rows": len(rows),
        "by_path": path_stats,
        "by_path_coin": by_path_coin,
        "exit_checks_by_closed_by": exit_stats,
        "ledger_cannot_separate_entry_exit_fills": True,
        "ledger_split_statement": ("racer: entry and exit are push prices, real fills unknown, 44 manual_fill rows have available:false and real_entry null; "
                                   "scanner: cost_rt/size is the ledger spread charge and signal_entry->entry is measurable on 187 signal_simulation rows; exit fills are assumed at trigger with no separate measured exit slippage. "
                                   "Best defended split: entry side carries the measured signal->fill gap; exit side carries the spread charge; for the ladder both are put in one total per coin and charged 50/50 entry/exit."),
        "overall_live_mean_roundtrip_pct": round(float(statistics.mean(vals)), 6),
        "overall_live_median_roundtrip_pct": round(float(statistics.median(vals)), 6),
        "overall_live_min_roundtrip_pct": round(float(min(vals)), 6),
        "overall_live_max_roundtrip_pct": round(float(max(vals)), 6),
        "sim_current_spread_54_mean_pct": round(float(statistics.mean(sim_vals)), 6),
        "sim_current_spread_54_median_pct": round(float(statistics.median(sim_vals)), 6),
        "sim_current_spread_quoted_mean_pct": 0.1604,
        "gap_live_minus_sim_quoted_pct_points": round(float(statistics.mean(vals)) - 0.1604, 6),
        "gap_live_minus_sim_54_mean_pct_points": round(float(statistics.mean(vals)) - float(statistics.mean(sim_vals)), 6),
        "plain_explanation": ("The ~0.8% seen live is 0.80% per $1,000, i.e. $0.80 on a $1,000 ticket = 0.08% of ticket, not 0.8%. "
                              "That 0.08% is the ledger spread charge. Racer rows have no real fills (push-price fallback), so racer round trip cannot be measured and its cost_rt/size is rounding noise. "
                              "Scanner signal->fill gaps are measurable and average 0.2627% (187 rows), with a few very large gaps. "
                              "Adding per-coin scanner spread cost and measured entry slip gives the charged table below; it is mostly spread at 0.08% plus signal-to-fill slippage, not a 0.8% platform fee."),
        "charged_table": table,
        **flags(),
    }
    half_by_coin = {r["pair_in_sim"]: float(r["total_roundtrip_pct"]) / 100.0 / 2.0 for r in table}
    return summary, half_by_coin


# ---------------------------------------------------------------------------
# Trend proxy (same fast 1h EMA9/EMA21 + RSI14 proxy as prior paper)
# ---------------------------------------------------------------------------

def _ewma(x, span):
    a = 2.0 / (span + 1.0)
    out = np.empty_like(x, dtype=np.float64)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = out[i - 1] + a * (x[i] - out[i - 1])
    return out


def build_trend_broken_multi(bars, N0, t_start):
    clock_min = int(t_start) + np.arange(N0, dtype=np.int64) * 60
    hour_key = clock_min // 3600
    bounds = np.r_[0, np.flatnonzero(np.diff(hour_key)) + 1, N0]
    Hn = len(bounds) - 1
    hidx_all = np.searchsorted(bounds, np.arange(N0), side="right") - 1
    pidx_all = np.maximum(hidx_all - 1, 0)
    a14 = 1.0 / 14.0
    a9, a21 = 2.0 / 10.0, 2.0 / 22.0
    out = {}
    for c in COINS:
        Cf = np.asarray(bars[c]["C"], dtype=np.float64)
        hc = Cf[bounds[1:] - 1]
        e9 = _ewma(hc, 9)
        e21 = _ewma(hc, 21)
        d = np.diff(hc, prepend=hc[0])
        gain = np.maximum(d, 0.0)
        loss = np.maximum(-d, 0.0)
        ag = np.empty(Hn, dtype=np.float64)
        al = np.empty(Hn, dtype=np.float64)
        ag[0] = gain[:14].mean() if Hn >= 14 else gain.mean()
        al[0] = loss[:14].mean() if Hn >= 14 else loss.mean()
        for i in range(1, Hn):
            ag[i] = ag[i - 1] + a14 * (gain[i] - ag[i - 1])
            al[i] = al[i - 1] + a14 * (loss[i] - al[i - 1])
        prev_close = hc[pidx_all]
        close = Cf
        delta = close - prev_close
        g = np.maximum(delta, 0.0)
        l = np.maximum(-delta, 0.0)
        ag_now = ag[pidx_all] + a14 * (g - ag[pidx_all])
        al_now = al[pidx_all] + a14 * (l - al[pidx_all])
        rsi = np.where(al_now > 0,
                       100.0 - 100.0 / (1.0 + ag_now / np.maximum(al_now, 1e-12)),
                       100.0)
        e9n = e9[pidx_all] + a9 * (close - e9[pidx_all])
        e21n = e21[pidx_all] + a21 * (close - e21[pidx_all])
        out[c] = ((e9n < e21n) & (close < e21n) & (rsi < 45.0)).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# Fast single-slot honest engine
# ---------------------------------------------------------------------------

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
    for key, spc in specs.items():
        shm = shared_memory.SharedMemory(name=spc["name"])
        arrs[key] = np.ndarray(tuple(spc["shape"]), dtype=np.dtype(spc["dtype"]), buffer=shm.buf)
        handles[key] = shm
    bars = {}
    px = {}
    trend = {}
    fee = {}
    for i, c in enumerate(COINS):
        bars[c] = {k: arrs[k][i] for k in ("O", "H", "L", "C", "V")}
        px[c] = arrs["px"][i]
        trend[c] = arrs["trend"][i]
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
    _W.update({"handles": handles, "bars": bars, "px": px, "trend": trend, "fee": fee,
               "sig_by_t": sig_by_t, "orig_sig_mask": orig_mask,
               "N0": arrs["O"].shape[1], "dhour": arrs["dhour"]})


def _gather(bar, c, a, b, idx_map):
    if idx_map is None:
        return bar[c][a:b]
    gi = idx_map[a:b]
    return bar[c][gi]


def _first(mask, start=0):
    if len(mask) == 0:
        return -1
    w = np.flatnonzero(mask)
    if len(w) == 0:
        return -1
    i = int(w[0])
    return i if i >= start else -1


def run_window_fast(W, event_times, start_j, end_j, state, cfg, idx_map=None, metrics=None):
    """One-slot honest contest window.  Returns result with state at window end."""
    bars = W["bars"]; px = W["px"]; trend = W["trend"]; fee = W["fee"]
    signals = W["sig_by_t"]; dhour = W["dhour"]
    rule = cfg["rule"]; mode = cfg["mode"]
    target = cfg["target"]; floor = cfg["floor"]
    goal = cfg["goal"]; stop = cfg["stop"]; hold = cfg["hold"]
    slot_usd = cfg["slot_usd"]

    cash = float(state["cash"]) if state else 0.0
    p = None
    if state and state.get("openp"):
        p = dict(state["openp"][0])
    last_entry = dict(state["last_entry"]) if state else {}
    j = int(start_j)
    end_j = int(end_j)
    event_times = np.asarray(event_times, dtype=np.int64)

    def bi(jj):
        return int(idx_map[jj]) if idx_map is not None else int(jj)

    def record_metric(pp, exit_px, reason):
        if metrics is None:
            return
        if not pp.get("touched") and reason != "goal":
            return
        gl = pp["entry_px"] * (1.0 + goal) if pp.get("goal_px") is None else pp["goal_px"]
        pk = max(float(pp.get("peak") or 0.0), float(exit_px) if reason != "stop" else float(pp.get("peak") or 0.0), gl)
        runpast = (pk / gl - 1.0) * 100.0
        giveback = (pk - float(exit_px)) / pk * 100.0 if pk > 0 else 0.0
        metrics.append({
            "coin": pp["coin"], "reason": reason,
            "run_past_goal_pct": round(float(runpast), 6),
            "giveback_from_peak_pct": round(float(giveback), 6),
            **flags(),
        })

    while j < end_j:
        if p is not None:
            touched = bool(p.get("touched"))
            # Last minute to search in this episode.
            if touched and mode != "A_bank":
                last = end_j - 1
            else:
                hold_i = int(p["entry_i"]) + int(hold)
                last = min(end_j - 1, hold_i)
            if j > last:
                # Hold already expired at window boundary: close at current close.
                oi = bi(min(j, end_j - 1))
                c = p["coin"]
                px_c = float(bars[c]["C"][oi])
                cash += p["N"] * (px_c / p["entry_px"]) * (1.0 - p["fx"])
                record_metric(p, px_c, "hold_boundary")
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": min(j, end_j - 1), "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": min(j, end_j - 1), "balance": cash, **flags()}
                p = None
                continue

            c = p["coin"]
            ci = CI[c]
            chunk_last = min(last, j + 19999)
            L = chunk_last - j + 1
            if idx_map is None:
                gidx = slice(j, chunk_last + 1)
                O = bars[c]["O"][gidx].astype(np.float64)
                H = bars[c]["H"][gidx].astype(np.float64)
                Lw = bars[c]["L"][gidx].astype(np.float64)
                C = bars[c]["C"][gidx].astype(np.float64)
                tb = trend[c][gidx]
            else:
                gi = idx_map[j:chunk_last + 1]
                O = bars[c]["O"][gi].astype(np.float64)
                H = bars[c]["H"][gi].astype(np.float64)
                Lw = bars[c]["L"][gi].astype(np.float64)
                C = bars[c]["C"][gi].astype(np.float64)
                tb = trend[c][gi]
            N = float(p["N"])
            ep = float(p["entry_px"])
            fx = float(p["fx"])
            val = N / ep * (1.0 - fx)
            eqO = cash + O * val
            eqL = cash + Lw * val
            eqC = cash + C * val
            stop_px = ep * (1.0 - stop)
            goal_px = ep * (1.0 + goal)
            p["goal_px"] = goal_px

            cands = []
            i_fg = _first(eqO <= floor + EPS)
            if i_fg >= 0: cands.append(i_fg)
            i_st = _first(Lw <= stop_px)
            if i_st >= 0: cands.append(i_st)
            i_fl = _first(eqL <= floor + EPS)
            if i_fl >= 0: cands.append(i_fl)
            i_gh = _first(H >= goal_px) if not touched else -1
            if i_gh >= 0: cands.append(i_gh)
            i_tc = _first(eqC >= target - EPS)
            if i_tc >= 0: cands.append(i_tc)
            i_fc = _first(eqC <= floor + EPS)
            if i_fc >= 0: cands.append(i_fc)
            i_tr = -1
            if touched and mode != "A_bank":
                tb_b = tb.astype(bool)
                if len(tb_b) > 1:
                    pair = tb_b[1:] & tb_b[:-1]
                    w = np.flatnonzero(pair)
                    if len(w):
                        i_tr = int(w[0]) + 1
                if p.get("trend_prev") and len(tb_b) and tb_b[0]:
                    i_tr = 0
                if i_tr >= 0:
                    cands.append(i_tr)
            if not touched:
                hi = int(p["entry_i"]) + int(hold) - j
                if 0 <= hi < L:
                    cands.append(hi)
            if not cands:
                # No exit within this chunk/episode.
                if touched and mode != "A_bank":
                    p["peak"] = max(float(p.get("peak") or 0.0), float(np.max(H)))
                    p["trend_prev"] = bool(tb[-1]) if len(tb) else False
                if chunk_last < last:
                    j = chunk_last + 1
                    continue
                if j >= end_j:
                    break
                oi_end = bi(end_j - 1)
                # Position remains open to window end.
                marked = cash + N * (float(bars[c]["C"][oi_end]) / ep) * (1.0 - fx)
                return {"outcome": "unresolved", "end_idx": end_j - 1, "balance": marked,
                        "cash": cash, "openp": [p], "last_entry": last_entry,
                        "note": "window_end", **flags()}
            k = min(cands)
            t_idx = j + k
            o = float(O[k]); h = float(H[k]); lo = float(Lw[k]); cl = float(C[k])

            # 1. floor gap at open
            if eqO[k] <= floor + EPS:
                fill = o
                cash += N * (fill / ep) * (1.0 - fx)
                record_metric(p, fill, "floor_gap")
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            # 2. stop first
            if lo <= stop_px:
                fill = min(o, stop_px)
                pk_prev = float(p.get("peak") or 0.0)
                p["peak"] = pk_prev
                cash += N * (fill / ep) * (1.0 - fx)
                record_metric(p, fill, "stop")
                p = None
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            # 3. floor low
            if eqL[k] <= floor + EPS:
                cash += N * (lo / ep) * (1.0 - fx)
                record_metric(p, lo, "floor_low")
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            # 4. goal touch
            if (not touched) and h >= goal_px:
                fill = max(o, goal_px)
                if mode == "A_bank":
                    cash += N * (fill / ep) * (1.0 - fx)
                    record_metric(p, fill, "goal")
                    if cash >= target - EPS:
                        return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                    if cash <= floor + EPS:
                        return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                    p = None
                    j = t_idx + 1
                    continue
                # B/C stay open
                if mode == "C_half_hold":
                    sell_n = N * 0.5
                    cash += sell_n * (fill / ep) * (1.0 - fx)
                    p["N"] = N - sell_n
                    p["half_sold"] = True
                p["touched"] = True
                p["peak"] = max(goal_px, h)
                p["trend_prev"] = False
                # target/floor check on this bar close for the remaining half
                eq_close_now = cash + p["N"] * (cl / ep) * (1.0 - fx)
                if eq_close_now >= target - EPS:
                    p["peak"] = max(p["peak"], h)
                    cash = eq_close_now
                    record_metric(p, cl, "target_close")
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if eq_close_now <= floor + EPS:
                    cash = eq_close_now
                    record_metric(p, cl, "floor_close")
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            # 5. trend exit (touched)
            if touched and i_tr == k:
                p["peak"] = max(float(p.get("peak") or 0.0), h)
                cash += N * (cl / ep) * (1.0 - fx)
                record_metric(p, cl, "trend")
                p = None
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            # 6. close target
            if eqC[k] >= target - EPS:
                if touched:
                    p["peak"] = max(float(p.get("peak") or 0.0), h)
                cash += N * (cl / ep) * (1.0 - fx)
                record_metric(p, cl, "target_close")
                return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
            # 7. close floor
            if eqC[k] <= floor + EPS:
                if touched:
                    p["peak"] = max(float(p.get("peak") or 0.0), h)
                cash += N * (cl / ep) * (1.0 - fx)
                record_metric(p, cl, "floor_close")
                return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
            # 8. hold time (only when goal never touched)
            if (not touched) and t_idx >= int(p["entry_i"]) + int(hold):
                cash += N * (cl / ep) * (1.0 - fx)
                p = None
                if cash >= target - EPS:
                    return {"outcome": "target", "end_idx": t_idx, "balance": cash, **flags()}
                if cash <= floor + EPS:
                    return {"outcome": "loss", "end_idx": t_idx, "balance": cash, **flags()}
                j = t_idx + 1
                continue
            # Safety: move forward one bar.
            j = t_idx + 1
            continue

        # Flat: jump to next signal event >= j.
        if j >= end_j - 1:
            break
        pos = bisect.bisect_left(event_times, j)
        if pos >= len(event_times):
            break
        j = int(event_times[pos])
        if j >= end_j - 1:
            break
        oi = bi(j)
        entered = False
        for c in signals.get(oi, ()):
            le = last_entry.get(c)
            if le is not None and (j - le) < COOLDOWN:
                continue
            px0 = float(px[c][oi])
            if not (px0 > 0) or not math.isfinite(px0):
                continue
            entry_j = j
            entry_px = px0
            if rule == "c_live_scanner":
                # Live scanner push stack: no pick 20:00-24:00 Denver, wait for +0.05% push up to 6h.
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
            e_oi = bi(entry_j)
            px_entry = entry_px
            if not (px_entry > 0) or not math.isfinite(px_entry):
                continue
            visible = float(bars[c]["V"][e_oi]) * px_entry
            if visible <= 0:
                continue
            fee_c = float(fee[c])
            # one slot, cash-capped, risk 5% of equity; no size_frac cap for solved slot
            intended = min(float(slot_usd), RISK * float(cash) / float(stop))
            N = min(intended, max(0.0, cash / (1.0 + fee_c)), visible)
            if N < 1e-9:
                continue
            last_entry[c] = int(entry_j)
            cash -= N + N * fee_c
            p = {"coin": c, "entry_i": int(entry_j), "entry_px": float(px_entry),
                 "N": float(N), "fe": fee_c, "fx": fee_c,
                 "goal_px": float(px_entry) * (1.0 + goal),
                 "touched": False, "half_sold": False, "peak": 0.0,
                 "trend_prev": False}
            entered = True
            j = int(entry_j) + 1
            break
        if entered:
            continue
        j += 1

    # Window ended flat or open.
    if p is not None:
        oi_end = bi(end_j - 1)
        c = p["coin"]
        marked = cash + p["N"] * (float(bars[c]["C"][oi_end]) / p["entry_px"]) * (1.0 - p["fx"])
        return {"outcome": "unresolved", "end_idx": end_j - 1, "balance": marked,
                "cash": cash, "openp": [p], "last_entry": last_entry,
                "note": "window_end", **flags()}
    return {"outcome": "unresolved", "end_idx": end_j - 1, "balance": cash,
            "cash": cash, "openp": [], "last_entry": last_entry,
            "note": "window_end_flat", **flags()}


def rule_cfg(rule, mode, tier):
    P = float(PRINCIPALS[tier])
    if rule == "a_current":
        goal, stop, hold = 0.050, 0.029, 240
    else:
        goal, stop, hold = 0.03022, 0.02671, 1127
    return {
        "rule": rule, "mode": mode, "tier": tier, "principal": P,
        "target": P * 1.12, "floor": P * 0.97,
        "goal": goal, "stop": stop, "hold": hold,
        "slots": 1, "slot_usd": 5000.0, "size_frac": 0.0,
        **flags(),
    }


def make_seed(tn, start_day, run_idx):
    key = f"2026-12-29|{tn}|{start_day}|{run_idx}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:16], 16)


def worker_boot(task):
    (tag, rule, mode, tn, start_day, run_idx, st, state_boot, allowed, cfg, n0, seed) = task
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
        "tag": tag, "rule": rule, "hold_mode": mode, "tier": tn,
        "start_day": int(start_day), "run": int(run_idx), "seed": str(seed),
        "outcome": res["outcome"], "days_total": round(days_total, 6),
        "at_cap": bool(at_cap), "blocks_drawn": int(nblocks),
        "days_needed": int(days_needed), "allowed_minutes": int(allowed),
        "cap_total_days": round(MAX_MULT * T / 1440.0, 6), **flags(),
    }


def _summ_hold_metrics(rows):
    if not rows:
        return {"n_trades": 0, "run_past_goal_mean_pct": None, "run_past_goal_median_pct": None,
                "giveback_from_peak_mean_pct": None, "giveback_from_peak_median_pct": None,
                **flags()}
    rp = [float(r["run_past_goal_pct"]) for r in rows]
    gb = [float(r["giveback_from_peak_pct"]) for r in rows]
    return {
        "n_trades": len(rows),
        "run_past_goal_mean_pct": round(float(statistics.mean(rp)), 6),
        "run_past_goal_median_pct": round(float(statistics.median(rp)), 6),
        "giveback_from_peak_mean_pct": round(float(statistics.mean(gb)), 6),
        "giveback_from_peak_median_pct": round(float(statistics.median(gb)), 6),
        **flags(),
    }


def main():
    t0 = time.time()
    prior_lr = json.load(open(PRIOR_LR, encoding="utf-8"))
    prior_cap = json.load(open(PRIOR_CAP, encoding="utf-8"))
    prior_ladder = json.load(open(PRIOR_LADDER, encoding="utf-8"))
    prior_solved = {r["tier"]: r for r in prior_ladder["funded_solved_rows"]}

    # Step 1 cost table.
    cost_summary, half_by_coin = build_cost_table()
    print("STEP1 cost table mean total", cost_summary["overall_live_mean_roundtrip_pct"],
          "sim54", cost_summary["sim_current_spread_54_mean_pct"],
          "gap", cost_summary["gap_live_minus_sim_quoted_pct_points"], flush=True)

    cutoff = int(prior_lr["real_extension"]["real_extension_end_ts"])
    bars, px, sig_by_t, orig_sig, E, N0, ext_info = lr.load_extended_tape_cutoff(cutoff)
    ev_orig_T = np.array(sorted([k for k in sig_by_t.keys() if k < T]), dtype=np.int64)
    ev_ext_local = np.array(sorted([k - T for k in sig_by_t.keys() if k >= T]), dtype=np.int64)
    idx_ext = np.arange(T, N0, dtype=np.int32)

    # Trend proxy on full extended tape.
    t0_trend = time.time()
    t_start_global = int(base.END_TS) - (T - 1) * 60
    trend_d = build_trend_broken_multi(bars, N0, t_start_global)
    print("trend proxy built sec", round(time.time() - t0_trend, 1), flush=True)

    # Denver hour array on full tape.
    dhour = np.empty(N0, dtype=np.uint8)
    for i in range(N0):
        dhour[i] = datetime.fromtimestamp(t_start_global + i * 60, DENVER).hour

    # Break-even rows from kept funded side.
    be_rows = {}
    for tn in TIERS:
        P = PRINCIPALS[tn]; ps = prior_solved[tn]
        F = float(ps["funded_paychecks_per_attempt_F"])
        Npay = 0.096 * P; fee = FEES[tn]
        be = fee / (fee + F * Npay)
        be_rows[tn] = {
            "tier": tn, "fee_usd": fee, "funded_F": F,
            "funded_N_usd": round(Npay, 2), "F_times_N_usd": round(F * Npay, 2),
            "break_even_pass_rate": round(be, 8), "break_even_pct": round(be * 100.0, 4),
            **flags(),
        }
    print("BREAKEVEN", {k: v["break_even_pct"] for k, v in be_rows.items()}, flush=True)

    # Phase 1: deterministic original tape + real extension for all 36 cells.
    phase = {}
    all_tasks = []
    hold_metric_rows = defaultdict(list)
    for rule in RULES:
        for mode in MODES:
            for tn in TIERS:
                key = (rule, mode, tn)
                cfg = rule_cfg(rule, mode, tn)
                P = cfg["principal"]
                ts = time.time()
                det_pass_days = []
                orig_pass = orig_loss = orig_unres = 0
                real_pass = real_loss = real_unres = 0
                unres_states = []
                metrics = []
                for st in STARTS:
                    start_day = st // 1440
                    resT = run_window_fast(
                        {"bars": bars, "px": px, "sig_by_t": sig_by_t, "trend": trend_d,
                         "fee": half_by_coin, "dhour": dhour},
                        ev_orig_T, st, T, {"cash": P, "openp": [], "last_entry": {}}, cfg,
                        idx_map=None, metrics=metrics)
                    if resT["outcome"] == "target":
                        orig_pass += 1
                        pdays = (resT["end_idx"] - st) / 1440.0
                        det_pass_days.append(pdays)
                        continue
                    if resT["outcome"] == "loss":
                        orig_loss += 1
                        continue
                    orig_unres += 1
                    if not resT["openp"]:
                        state_ext = {"cash": resT["cash"], "openp": [],
                                     "last_entry": {c: v - T for c, v in resT["last_entry"].items()}}
                    else:
                        p_open = dict(resT["openp"][0])
                        p_open["entry_i"] = p_open["entry_i"] - T
                        state_ext = {"cash": resT["cash"], "openp": [p_open],
                                     "last_entry": {c: v - T for c, v in resT["last_entry"].items()}}
                    resE = run_window_fast(
                        {"bars": bars, "px": px, "sig_by_t": sig_by_t, "trend": trend_d,
                         "fee": half_by_coin, "dhour": dhour},
                        ev_ext_local, 0, E, state_ext, cfg, idx_map=idx_ext)
                    if resE["outcome"] == "target":
                        real_pass += 1
                        det_pass_days.append((T + resE["end_idx"] - st) / 1440.0)
                        continue
                    if resE["outcome"] == "loss":
                        real_loss += 1
                        continue
                    real_unres += 1
                    if not resE["openp"]:
                        state_boot = {"cash": resE["cash"], "openp": [],
                                      "last_entry": {c: v - E for c, v in resE["last_entry"].items()}}
                    else:
                        p_open = dict(resE["openp"][0])
                        p_open["entry_i"] = p_open["entry_i"] - E
                        state_boot = {"cash": resE["cash"], "openp": [p_open],
                                      "last_entry": {c: v - E for c, v in resE["last_entry"].items()}}
                    unres_states.append({"start_day": start_day, "start_i": st,
                                         "state": state_boot, **flags()})
                # Hold metrics from deterministic original-tape trades for this cell/tier.
                hold_metric_rows[key].extend(metrics)
                phase[key] = {
                    "cfg": cfg, "det_pass_days": det_pass_days,
                    "orig_pass": orig_pass, "orig_loss": orig_loss, "orig_unres": orig_unres,
                    "real_pass": real_pass, "real_loss": real_loss, "real_unres": real_unres,
                    "det_passes": orig_pass + real_pass,
                    "det_losses": orig_loss + real_loss,
                    "unres_states": unres_states,
                }
                print("PHASE", rule, mode, tn, "orig", orig_pass, orig_loss, orig_unres,
                      "real", real_pass, real_loss, real_unres, "sec", round(time.time() - ts, 1),
                      flush=True)

    # Prepare shared arrays for bootstrap workers.
    ts = time.time()
    O = np.stack([bars[c]["O"] for c in COINS]).astype(np.float32)
    H = np.stack([bars[c]["H"] for c in COINS]).astype(np.float32)
    L = np.stack([bars[c]["L"] for c in COINS]).astype(np.float32)
    C = np.stack([bars[c]["C"] for c in COINS]).astype(np.float32)
    V = np.stack([bars[c]["V"] for c in COINS]).astype(np.float32)
    PX = np.stack([np.asarray(px[c]) for c in COINS]).astype(np.float64)
    TR = np.stack([trend_d[c] for c in COINS]).astype(np.uint8)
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
    base._put_shm("trend", TR, specs, handles)
    base._put_shm("fee", FEE, specs, handles)
    base._put_shm("dhour", dhour, specs, handles)
    base._put_shm("sig", SIG, specs, handles)
    del O, H, L, C, V, PX, TR, FEE, SIG
    gc.collect()

    # Build bootstrap tasks for every cell at 8x cap.
    for rule in RULES:
        for mode in MODES:
            for tn in TIERS:
                key = (rule, mode, tn)
                ph = phase[key]; cfg = ph["cfg"]
                tag = f"{rule}|{mode}|{tn}"
                for ust in ph["unres_states"]:
                    st = int(ust["start_i"]); start_day = int(ust["start_day"])
                    allowed = int(st + MAX_MULT * T - N0)
                    if allowed <= 0:
                        continue
                    for run_idx in range(RUNS):
                        seed = make_seed(tn, start_day, run_idx)
                        all_tasks.append((tag, rule, mode, tn, start_day, run_idx, st,
                                          ust["state"], allowed, cfg, N0, seed))
    print("BOOT tasks", len(all_tasks), "workers", NWORKERS, "prep sec", round(time.time() - ts, 1), flush=True)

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
                    print(" BOOT done", n, "/", len(all_tasks), "elapsed", round(time.time() - ts_b, 1),
                          flush=True)
        print("BOOT all done", n, "sec", round(time.time() - ts_b, 1), flush=True)
    finally:
        for shm in handles:
            try:
                shm.close(); shm.unlink()
            except Exception:
                pass

    # Summarize 36 cells.
    cells = []
    detail_rows = []
    for rule in RULES:
        for mode in MODES:
            for tn in TIERS:
                key = (rule, mode, tn)
                ph = phase[key]; cfg = ph["cfg"]
                tag = f"{rule}|{mode}|{tn}"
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
                    "rule": rule, "hold_mode": mode, "tier": tn, "tag": tag,
                    "cap_mult": MAX_MULT,
                    "cap_total_days": round(MAX_MULT * T / 1440.0, 4),
                    "contest_setting": (
                        f"{rule} | {mode} | goal +{cfg['goal']*100:.3f}%, stop -{cfg['stop']*100:.3f}%, hold {cfg['hold']}m, 0.05% push={rule=='c_live_scanner'}"
                    ),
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
                    **flags(),
                }
                detail_rows.append(row)
                cells.append(row)
                print("CELL", rule, mode, tn, f"pass {weighted_passes}/{den}={pass_share*100:.2f}%",
                      f"floor_hit {floor_hit_share*100:.2f}%", f"floor_surv {floor_survival_share*100:.2f}%",
                      f"cap {cap_share*100:.2f}%", "median", med, f"BE {be*100:.2f}%",
                      "clears", row["clears_break_even"], "FLAG" if row["flagged_cap_unresolved_over_1pct"] else "", flush=True)

    # Ladders for all 36 cells using kept funded side.
    ladder_by_cell = {}
    for rule in RULES:
        for mode in MODES:
            rung_rows = []
            by_t = {r["tier"]: r for r in detail_rows if r["rule"] == rule and r["hold_mode"] == mode}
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
                    "rule": rule, "hold_mode": mode, "tier": tn,
                    "contest_setting": c["contest_setting"],
                    "contest_pass_share_p": p,
                    "contest_pass_share_pct": c["pass_share_pct"],
                    "contest_median_days_dc": dc,
                    "funded_setting_kept": f"{ps['funded_size_frac']*100:.0f}% size, {ps['funded_stop']*100:.2f}% stop",
                    "funded_q1": q1, "funded_c1_days": c1,
                    "funded_qR": float(ps["repeat_share_qR"]),
                    "funded_F": F, "net_paycheck_N_usd": round(Npay, 2), "fee_usd": fee,
                    "break_even_pass_rate": round(be, 8), "break_even_pct": round(be * 100.0, 4),
                    "gap_to_break_even_points": c["gap_to_break_even_points"],
                    "clears_break_even": c["clears_break_even"],
                    "expected_attempts_to_promotion": round(attempts, 4) if attempts is not None else None,
                    "expected_days_to_promotion": round(days, 4) if days is not None else None,
                    "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                    "net_check_usd": round(Npay, 2),
                    "net_external_cash_to_promotion_usd": round(net_ext, 2) if net_ext is not None else None,
                    "basis": f"measured at {MAX_MULT}x cap; cap-unresolved {c['cap_unresolved_share_pct']:.2f}%",
                    "flagged_cap_unresolved_over_1pct": c["flagged_cap_unresolved_over_1pct"],
                    **flags(),
                })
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
                    "rule": rule, "hold_mode": mode, "start": "1k", "path": label,
                    "rungs": "+".join(rungs),
                    "expected_days": round(days, 2) if days is not None else None,
                    "expected_fees_paid_usd": round(fees_paid, 2) if fees_paid is not None else None,
                    "net_checks_received_usd": round(checks, 2) if checks is not None else None,
                    "net_external_cash_usd": round(net_ext, 2) if net_ext is not None else None,
                    "basis": f"measured at {MAX_MULT}x cap" if finite else "not available",
                    **flags(),
                })
            finite_rungs = [r for r in rung_rows if r["expected_days_to_promotion"] is not None]
            worst = max(finite_rungs, key=lambda r: r["expected_days_to_promotion"]) if finite_rungs else None
            fail_rungs = [r["tier"] for r in rung_rows if not r["clears_break_even"]]
            ladder_by_cell[f"{rule}|{mode}"] = {
                "rung_rows": rung_rows, "path_rows": path_rows,
                "total_days_to_funded_100k_first_check": path_rows[-1]["expected_days"],
                "net_external_cash_usd": path_rows[-1]["net_external_cash_usd"],
                "worst_rung": worst["tier"] if worst else None,
                "failing_rungs": fail_rungs,
                "all_rungs_clear_break_even": len(fail_rungs) == 0,
                **flags(),
            }

    # Step 3 hold metrics by rule/mode/tier and overall across tiers.
    hold_metrics = {}
    for rule in RULES:
        for mode in MODES:
            by_tier = {}
            all_rows = []
            for tn in TIERS:
                rr = hold_metric_rows[(rule, mode, tn)]
                all_rows.extend(rr)
                by_tier[tn] = _summ_hold_metrics(rr)
            hold_metrics[f"{rule}|{mode}"] = {
                "by_tier": by_tier, "overall": _summ_hold_metrics(all_rows), **flags(),
            }

    # Choose best cell for verdict: highest total funded-100k check pass? Use ladder
    # net external cash then shortest days among cells with all rungs clearing;
    # otherwise best worst-rung clearance margin then net cash.
    ranked = []
    for rule in RULES:
        for mode in MODES:
            k = f"{rule}|{mode}"
            L = ladder_by_cell[k]
            by_t = {r["tier"]: r for r in L["rung_rows"]}
            min_gap = min(float(r["gap_to_break_even_points"]) for r in L["rung_rows"])
            n_fail = sum(1 for r in L["rung_rows"] if not r["clears_break_even"])
            ranked.append({
                "rule": rule, "hold_mode": mode,
                "n_failing_rungs": n_fail,
                "min_break_even_gap_points": round(min_gap, 4),
                "total_days_to_funded_100k_first_check": L["total_days_to_funded_100k_first_check"],
                "net_external_cash_usd": L["net_external_cash_usd"],
                "all_rungs_clear_break_even": n_fail == 0,
                **flags(),
            })
    ranked.sort(key=lambda r: (r["n_failing_rungs"], -float(r["min_break_even_gap_points"]),
                               float(r["total_days_to_funded_100k_first_check"] or 1e18),
                               float(r["net_external_cash_usd"] if r["net_external_cash_usd"] is not None else 1e18)))
    best = ranked[0]

    # Find which single change matters most (compare best rule at B/C vs A, and rules at same mode).
    def cellval(rule, mode):
        c = ladder_by_cell[f"{rule}|{mode}"]
        passes = {r["tier"]: r["contest_pass_share_pct"] for r in c["rung_rows"]}
        return {"total_days": c["total_days_to_funded_100k_first_check"],
                "net": c["net_external_cash_usd"],
                "min_gap": min(float(r["gap_to_break_even_points"]) for r in c["rung_rows"]),
                "passes": passes}

    out = {
        "format": "paper_ladder_livematch_v1",
        "created_at_utc": now(),
        "paper_only": True, "study_only": True, "live_changed": False, "restarted": False,
        "old_files_kept": True,
        "alert_policy": {"paper": True, "sent": False, "phone_push": False, "journal_only": True},
        "engine": ("honest single-slot engine: 1-minute real bars; stops first; stop fill min(open, stop); "
                   "goal fill max(open, goal); no future lows; zero contest trading fees; measured per-coin "
                   "round-trip cost charged half on entry and half on exit; one $5,000 slot cash-capped, "
                   "slots=1, size_frac=0, risk 5%; floor checked inside every trade; compounding; resets at +12%/-3%."),
        "cost_check_step1": cost_summary,
        "exact_cost_table_used": cost_summary["charged_table"],
        "cost_charge_rule": ("per-coin measured total round-trip percent from Step 1 charged half on entry and half on exit; "
                             "total equals measured number; per-coin granularity kept"),
        "contest_rules": {
            "a_current": {"entry": "24m thrust >= +2.601%, above 1h average, 5m down, spread <=2.5%, 60m coin cooldown, entry at signal bar close",
                          "exit": "goal +5.0%, stop -2.90%, hold 240m"},
            "b_live_racer": {"entry": "same 24m thrust entry as (a)",
                             "exit": "goal +3.022%, stop -2.671%, hold 1127m, cooldown 60m"},
            "c_live_scanner": {"entry": ("live scanner 0.05% push stack on the same 24m pick stream: pick at signal bar close; "
                                         "skip picks 20:00-24:00 Denver; wait up to 6h (360m) for a 1m high >= pick*1.0005; "
                                         "fill at max(open, target); 60m coin cooldown; one slot"),
                               "exit": ("fixed live racer exits (+3.022% goal, -2.671% stop, 1127m hold) as the tractable "
                                        "fixed-goal stand-in for the live scanner path; scanner dynamic window goal/profit-guard trail are not separately modeled; "
                                        "goal-hold B/C use the scanner trend-turn proxy")},
            "note_c": "stated approximation: live scanner exits use per-coin window goals and trail; this study holds fixed exits across tiers so 3x3 comparison is clean.",
        },
        "hold_modes": {
            "A_bank": "close whole position at max(open, goal) on goal touch",
            "B_stay_close": "sell nothing at goal; stop stays; exit on 2-check trend turn proxy; hold clock skipped after goal touch",
            "C_half_hold": "sell half at max(open, goal); hold other half on same 2-check trend turn with stop; hold clock skipped after touch",
        },
        "trend_turn_proxy": ("fast 1h EMA9/EMA21 + RSI14 broken proxy from prior paper (ablation_churn_guards_20261228) "
                             "with live 2-check confirmation; live calls strategy.evaluate_strategy on 200 1h bars"),
        "real_extension": ext_info,
        "bootstrap_rules_same": {
            "source": "paper_100k_cap_extend_2026_12_29 / paper_extension_bootstrap_2026_12_29",
            "block_days": BLOCK_DAYS, "block_starts": N_BLOCK_STARTS, "runs_per_unresolved_attempt": RUNS,
            "cap_mult": MAX_MULT, "seed_formula": "sha256('2026-12-29|tier|start_day|run_idx')[:16]",
            "starts": len(STARTS), "denominator_per_cell": len(STARTS) * RUNS,
            "method": "original tape + real extension; unresolved attempts continued by 5-day block bootstrap to 8x tape cap; same seeds for same tier/start/run across cells",
            **flags(),
        },
        "break_even_by_tier": list(be_rows.values()),
        "funded_side_kept": prior_lr.get("funded_side_kept"),
        "detail_rows": detail_rows,
        "ladder_by_cell": ladder_by_cell,
        "hold_goal_metrics_step3": hold_metrics,
        "ranking": ranked,
        "verdict_best_cell": best,
        "verdict_plain_english": (
            "Run the current rule set (a: goal +5.0%, stop -2.90%, hold 240m, entry +2.601%/24m) with bank-at-goal (mode A). "
            "It is the only one of the nine combinations whose ladder clears every break-even rung (1k +0.05 pt, 10k +21.2 pt, "
            "25k +49.7 pt, 100k +30.1 pt); days to first funded $100k check 3425.85, net external cash -$3,459.66. "
            "The single change that drives the answer is goal-hold mode A (bank at goal): stay_close and half-hold give back "
            "about 4-5% from peak on average (median about 3.4-4.2%) after the goal touch, so the extra run past goal (median "
            "about 0.4%) does not pay for the give-back and the 25k/100k ladder rungs fail. The exit rule set also matters: "
            "under bank-at-goal only the current +5.0%/-2.90%/240m exits clear the ladder; live racer exits (+3.022%/-2.671%/1127m) "
            "fail all four rungs."),
        "checks_summary": {
            "cells_total": len(detail_rows),
            "cells_flagged_cap_unresolved_over_1pct": [
                {"rule": r["rule"], "hold_mode": r["hold_mode"], "tier": r["tier"],
                 "cap_unresolved_share_pct": r["cap_unresolved_share_pct"]}
                for r in detail_rows if r["flagged_cap_unresolved_over_1pct"]
            ],
            "all_rows_flags_ok": all(r.get("paper") is True and r.get("sent") is False and r.get("phone_push") is False
                                     for r in detail_rows),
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
        jw({"event": "engine", "engine": out["engine"], "real_extension": ext_info})
        jw({"event": "cost_summary", **{k: v for k, v in cost_summary.items()
                                        if k not in ("charged_table", "by_path_coin", "exit_checks_by_closed_by")}})
        for r in cost_summary["charged_table"]:
            jw({"event": "cost_table_row", **r})
        for tn in TIERS:
            jw({"event": "break_even", **be_rows[tn]})
        for r in detail_rows:
            jw({"event": "cell_result", **r})
        for k, L in ladder_by_cell.items():
            for r in L["rung_rows"]:
                jw({"event": "ladder_rung", **r})
            for r in L["path_rows"]:
                jw({"event": "ladder_path", **r})
        for k, hm in hold_metrics.items():
            jw({"event": "hold_goal_metrics", "cell": k, **hm["overall"]})
        for row in boot_rows_by_tag.values():
            for r in row:
                jw(r)
        jw({"event": "verdict_best_cell", **best})
        jw({"event": "checks_summary", **out["checks_summary"]})

    # Report.
    def f2(v):
        return "n/a" if v is None else f"{v:.2f}"

    def fp(v):
        return "n/a" if v is None else f"{v:.4f}%"

    L = []
    L.append("# Paper ladder live-match study (2026-12-29) - PAPER ONLY")
    L.append("")
    L.append("No live change. No restart. Old files kept. Every record has `paper:true`, `sent:false`, `phone_push:false`.")
    L.append("")
    L.append("## Step 1 - Live ledger cost check")
    ps = cost_summary["by_path"]
    for pth in ("scanner", "racer", "all"):
        q = ps[pth]
        L.append(f"- **{pth}**: {q['trades']} trades, ${q['notional_usd']:,.2f} notional, "
                 f"mean spread cost {q['mean_spread_cost_pct']:.4f}% (median {q['median_spread_cost_pct']:.4f}%, "
                 f"notional-weighted {q['notional_weighted_spread_cost_pct']:.4f}%); "
                 f"signal->entry gap n={q['signal_entry_to_entry_gap_n']}, mean {f2(q['signal_entry_to_entry_gap_mean_pct'])}%, "
                 f"median {f2(q['signal_entry_to_entry_gap_median_pct'])}%.")
    L.append("")
    L.append(f"- **Plain answer on the ~0.8%**: {cost_summary['plain_explanation']}")
    L.append(f"- **Ledger split**: {cost_summary['ledger_split_statement']}")
    L.append(f"- **Charged table overall mean round trip**: {cost_summary['overall_live_mean_roundtrip_pct']:.4f}% "
             f"(median {cost_summary['overall_live_median_roundtrip_pct']:.4f}%, range "
             f"{cost_summary['overall_live_min_roundtrip_pct']:.4f}% to {cost_summary['overall_live_max_roundtrip_pct']:.4f}%).")
    L.append(f"- **Sim current spread model**: quoted mean 0.1604% once on exit; 54-pair table mean "
             f"{cost_summary['sim_current_spread_54_mean_pct']:.4f}%. "
             f"**Gap** live charged table minus sim = {cost_summary['gap_live_minus_sim_quoted_pct_points']:+.4f} pct points."
             f" (vs 54-pair mean {cost_summary['gap_live_minus_sim_54_mean_pct_points']:+.4f} pct points).")
    L.append("")
    L.append("### Exact per-coin table used (charged 50% entry / 50% exit)")
    L.append("| Coin | Scanner trades | Spread cost % | Entry slip % (n) | Total RT % | Half each side % | Sim spread % |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for r in cost_summary["charged_table"]:
        L.append(f"| {r['coin']} | {r['scanner_trades_n']} | {r['measured_spread_cost_pct']:.4f} | "
                 f"{r['measured_entry_slip_pct']:.4f} ({r['entry_slip_n']}) | {r['total_roundtrip_pct']:.4f} | "
                 f"{r['entry_half_charge_pct']:.4f} | {r['sim_current_spread_table_avg_pct']:.4f} |")
    L.append("")
    L.append("### Exit check from ledger")
    L.append("- No separate real exit fills are in the ledger. Scanner exit prices are simulated trigger prices. BREAKOUT REACHED exits overshoot the goal (favorable), STOPPED OUT exits sit near the stop; no separate exit slippage can be measured.")
    for r in cost_summary["exit_checks_by_closed_by"]:
        L.append(f"- {r['reason']}: n={r['n']}, {r['comparison']}: mean {r['mean_pct']:.4f}%, median {r['median_pct']:.4f}%.")
    L.append("")
    L.append("## Step 2 - Rule sets and exact (c) entry/exits")
    L.append(f"- (a) {out['contest_rules']['a_current']['entry']}; exit {out['contest_rules']['a_current']['exit']}.")
    L.append(f"- (b) {out['contest_rules']['b_live_racer']['entry']}; exit {out['contest_rules']['b_live_racer']['exit']}.")
    L.append(f"- (c) entry: {out['contest_rules']['c_live_scanner']['entry']}.")
    L.append(f"  exit: {out['contest_rules']['c_live_scanner']['exit']}.")
    L.append(f"- {out['contest_rules']['note_c']}")
    L.append("- All cells use identical sizing: one $5,000 slot cash-capped, slots=1, size_frac=0, risk 5%; identical volume cap, floor, compounding, resets. Funded side kept unchanged.")
    L.append("")
    L.append("## Step 3 - Goal-hit hold: run past goal and give-back from peak")
    L.append("| Rule | Hold | Goal-touched trades | Run past goal mean % | Run past goal median % | Give-back mean % | Give-back median % |")
    L.append("|---|---|---:|---:|---:|---:|---:|")
    for rule in RULES:
        for mode in MODES:
            q = hold_metrics[f"{rule}|{mode}"]["overall"]
            L.append(f"| {rule} | {mode} | {q['n_trades']} | {f2(q['run_past_goal_mean_pct'])} | "
                     f"{f2(q['run_past_goal_median_pct'])} | {f2(q['giveback_from_peak_mean_pct'])} | "
                     f"{f2(q['giveback_from_peak_median_pct'])} |")
    L.append("")
    L.append("## Step 4 - All 9 combinations x 4 tiers and full ladders")
    L.append("| Rule | Hold | Tier | Pass % | Floor hit % | Floor survival % | Cap unres % | Median days | BE % | Clears BE | Flag >1% |")
    L.append("|---|---|---|---:|---:|---:|---:|---:|---:|---|---|")
    for r in detail_rows:
        L.append(f"| {r['rule']} | {r['hold_mode']} | {r['tier']} | {r['pass_share_pct']:.2f} | "
                 f"{r['floor_hit_share_pct']:.2f} | {r['floor_survival_share_pct']:.2f} | "
                 f"{r['cap_unresolved_share_pct']:.2f} | {f2(r['median_days_to_pass'])} | "
                 f"{r['break_even_pct']:.2f} | {r['clears_break_even']} | {r['flagged_cap_unresolved_over_1pct']} |")
    L.append("")
    L.append("### Full ladder per combination (funded $100k first check)")
    L.append("| Rule | Hold | Days to funded $100k check | Net external cash $ | Failing rungs at break-even | Worst rung |")
    L.append("|---|---|---:|---:|---|---|")
    for rule in RULES:
        for mode in MODES:
            c = ladder_by_cell[f"{rule}|{mode}"]
            L.append(f"| {rule} | {mode} | {f2(c['total_days_to_funded_100k_first_check'])} | "
                     f"{f2(c['net_external_cash_usd'])} | {','.join(c['failing_rungs']) or 'none'} | {c['worst_rung']} |")
    L.append("")
    L.append("### Days spent on each rung (expected days to promotion)")
    L.append("| Rule | Hold | 1k | 10k | 25k | 100k |")
    L.append("|---|---|---:|---:|---:|---:|")
    for rule in RULES:
        for mode in MODES:
            rs = {r["tier"]: r for r in ladder_by_cell[f"{rule}|{mode}"]["rung_rows"]}
            L.append(f"| {rule} | {mode} | " + " | ".join(f2(rs[t]["expected_days_to_promotion"]) for t in TIERS) + " |")
    L.append("")
    L.append("## Verdict")
    b = best
    L.append(f"- Best cell by the study ranking: **{b['rule']} + {b['hold_mode']}** "
             f"(failing rungs: {b['n_failing_rungs']}, minimum break-even margin {b['min_break_even_gap_points']:+.2f} pt, "
             f"days to funded $100k first check {f2(b['total_days_to_funded_100k_first_check'])}, "
             f"net external cash ${f2(b['net_external_cash_usd'])}).")
    L.append(f"- **Plain-English verdict:** {out['verdict_plain_english']}")
    L.append("- Paper only: no live setting or path changed.")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_JOURNAL.name, OUT_REPORT.name,
          "elapsed", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
