"""Exit-rule sweep on the strict unseen back tape.

Entry is fixed to the best setting so far:
  thrust, all coins, +2.50% over 24 minutes, push $0.10, gate btc_trend.

Scored exit families:
  single  - one sell at the goal (goal > round-trip cost 0.08%)
  ladder  - sell part at step 1, part at step 2 (and step 3 for 3-step),
            the rest on a trailing stop; several part sizes
  current - the live exit setting for reference

Every version is scored on the strict unseen back tape (224 start days,
days 0-223) in all four tiers apart, by the +12% before -3% rule.

This script never writes any live setting.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import statistics
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")
ENTRY_FAMILY = "thrust"
ENTRY_PARAMS = {"mins": 24, "mv": 0.025}
ENTRY_PUSH_USD = 0.10
ENTRY_GATE = "btc_trend"
RISK_DOLLAR = 100.0  # full tier slot notional at every tested stop
STREAK_PAUSE_COUNT = 3
STREAK_PAUSE_HOURS = 8

# Live Kraken min order amounts fetched read-only with ccxt on 2026-12-15.
BOT_MIN_ORDER_AMOUNT = {
    "ADA": 20.0, "AVAX": 0.5, "BTC": 0.00006, "ETH": 0.002,
    "HYPE": 0.06, "NEAR": 1.0, "SOL": 0.05, "SUI": 5.0,
    "TAO": 0.025, "TRX": 16.0, "UNI": 0.7, "XRP": 4.0, "ZEC": 0.004,
}
BOT_MIN_TICKET_USD = 100.0
BOT_TRADE_PCT = 99.0

_SINGLE_GOALS = [0.0025, 0.0040, 0.0050, 0.0075, 0.0100,
                 0.0150, 0.0200, 0.0300, 0.0500, 0.0800]
_SINGLE_STOPS = [0.0028, 0.0040, 0.0055, 0.0075, 0.0100]
_SINGLE_HOLDS = [60, 180]
_LADDER_GOALS = [0.0025, 0.0050, 0.0100, 0.0200]
_LADDER_STOPS = [0.0040, 0.0075]
_LADDER_HOLDS = [180]
_LADDER_TRAIL = 0.0050
_LADDER_PLANS = [
    ("2step_50_25_25", [0.50, 0.25], [1.0, 2.0]),
    ("2step_40_30_30", [0.40, 0.30], [1.0, 2.0]),
    ("2step_30_30_40", [0.30, 0.30], [1.0, 2.0]),
    ("3step_40_30_20_10", [0.40, 0.30, 0.20], [1.0, 2.0, 3.0]),
    ("3step_30_30_30_10", [0.30, 0.30, 0.30], [1.0, 2.0, 3.0]),
    ("3step_25_25_25_25", [0.25, 0.25, 0.25], [1.0, 2.0, 3.0]),
]

_G: dict = {}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _pct(x):
    return f"{float(x) * 100:.2f}".replace(".", "p")


def build_versions():
    """All exit versions in the sweep, including the live reference."""
    versions = []
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    base = copy.deepcopy(cfg.get("active_setting") or {})
    base["coin_rule"] = None
    versions.append({
        "version": "current_exit",
        "style": "current",
        "goal": base.get("goal"),
        "stop": base.get("stop"),
        "trail": base.get("trail"),
        "hold": base.get("hold"),
        "setting": base,
    })
    for goal in _SINGLE_GOALS:
        for stop in _SINGLE_STOPS:
            for hold in _SINGLE_HOLDS:
                versions.append({
                    "version": f"single_g{_pct(goal)}_s{_pct(stop)}_h{hold}",
                    "style": "single",
                    "goal": float(goal),
                    "stop": float(stop),
                    "trail": None,
                    "hold": int(hold),
                })
    for plan_id, parts, mults in _LADDER_PLANS:
        for goal in _LADDER_GOALS:
            for stop in _LADDER_STOPS:
                for hold in _LADDER_HOLDS:
                    versions.append({
                        "version": (f"ladder_{plan_id}_g{_pct(goal)}"
                                    f"_s{_pct(stop)}_h{hold}"
                                    f"_tr{_pct(_LADDER_TRAIL)}"),
                        "style": "ladder",
                        "ladder": plan_id,
                        "parts": [float(x) for x in parts],
                        "steps_mult": [float(x) for x in mults],
                        "goal": float(goal),
                        "stop": float(stop),
                        "trail": float(_LADDER_TRAIL),
                        "hold": int(hold),
                    })
    return versions


def _window_entries(ent, coins, T_end):
    out = {}
    for c in coins:
        e = ent[c]
        m = e["t"] < T_end
        out[c] = {
            k: (v[m] if isinstance(v, np.ndarray) and len(v) == len(e["t"]) else v)
            for k, v in e.items()
        }
    return out


def _init_worker():
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    rg.use_tape(ROOT / meta["file"], meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    D.sig_cache.clear()
    D.entry_cache.clear()
    D.out_cache.clear()
    unseen_days = int(meta["unseen_days"])
    T_end = unseen_days * 1440
    coins = list(rg.COINS)
    timing = json.loads((ROOT / "racer_coin_timing.json").read_text(
        encoding="utf-8"))
    entries = {}
    for tier in TIERS:
        ent = core.get_entries(D, ENTRY_FAMILY, ENTRY_PARAMS, tier,
                               ENTRY_PUSH_USD, timing=timing)
        entries[tier] = _window_entries(ent, coins, T_end)
    sufmin = {}
    for c in coins:
        l_end = D.bars[c]["L"][:T_end]
        s = np.empty(len(l_end) + 1, dtype=np.float64)
        s[-1] = np.inf
        if len(l_end):
            s[:-1] = np.minimum.accumulate(l_end[::-1])[::-1]
        sufmin[c] = s
    _G.clear()
    _G.update(D=D, entries=entries, coins=coins, T_end=T_end,
              unseen_days=unseen_days, timing=timing, sufmin=sufmin)


def _stop_index(stop):
    return int(np.argmin(np.abs(rg.STOP_GRID - float(stop))))


def _cap_outcomes_at_unseen(D, entries, cand_out, coins, T_end):
    sufmin = _G.get("sufmin") or {}
    for c in coins:
        e = entries[c]
        out = cand_out[c]
        ex = out["exit_idx"]
        wg = out["worst_gross"]
        if len(e["t"]) == 0:
            continue
        b = D.bars[c]
        L = b["L"]
        T = min(T_end, len(L))
        open_mask = ex >= T_end
        rows = np.flatnonzero(open_mask.any(axis=1))
        if rows.size == 0:
            continue
        sm = sufmin.get(c)
        for i in rows:
            t = int(e["t"][i])
            px = float(e["px"][i])
            if px <= 0:
                continue
            t0 = t + 1
            if t0 >= T:
                low = 0.0
            elif sm is not None and t0 < len(sm):
                low = float(sm[t0]) / px - 1.0
            else:
                low = float(np.min(L[t0:T])) / px - 1.0
            cols = open_mask[i]
            wg[i, cols] = low
    return cand_out


def _ladder_outcomes(D, entries, coins, goal, hold, mults, parts,
                     trail_width, stop_idx):
    """Sequential part-sell ladder with the remainder on a trail.

    Returns the same array shape/keys as core.build_outcomes, filling the
    requested stop column. Steps are at goal * mults; parts are fractions of
    the original position sold at each step; the remainder trails from the
    peak high after the first step. Hard stop and time stop always apply.
    """
    stop = float(rg.STOP_GRID[stop_idx])
    levels = [float(goal) * float(m) for m in mults]
    parts = [float(p) for p in parts]
    trail = float(trail_width)
    S = len(rg.STOP_GRID)
    res = {}
    for c in coins:
        e = entries[c]
        n = len(e["t"])
        ex_idx = np.zeros((n, S), dtype=np.int32)
        ex_g = np.zeros((n, S), dtype=np.float64)
        w_g = np.zeros((n, S), dtype=np.float64)
        b = D.bars[c]
        H, L, O, C = b["H"], b["L"], b["O"], b["C"]
        T = len(C)
        for i in range(n):
            t = int(e["t"][i])
            px = float(e["px"][i])
            idx0 = t + 1
            idx1 = min(t + int(hold) + 1, T)
            if idx1 <= idx0 or px <= 0:
                ex_idx[i, stop_idx] = min(t, T - 1)
                ex_g[i, stop_idx] = 0.0
                w_g[i, stop_idx] = 0.0
                continue
            h = H[idx0:idx1]
            l = L[idx0:idx1]
            o = O[idx0:idx1]
            cc = C[idx0:idx1]
            nbar = len(h)
            stop_px = px * (1.0 - stop)
            level_px = [px * (1.0 + lev) for lev in levels]
            remaining = 1.0
            gross = 0.0
            step = 0
            armed = False
            peak = px
            exit_i = nbar - 1
            for j in range(nbar):
                o_j = float(o[j])
                h_j = float(h[j])
                l_j = float(l[j])
                if remaining > 1e-12 and l_j <= stop_px:
                    fill = min(o_j, stop_px)
                    gross += remaining * (fill / px - 1.0)
                    remaining = 0.0
                    exit_i = j
                    break
                while step < len(parts) and h_j >= level_px[step]:
                    frac = min(parts[step], remaining)
                    if frac > 0:
                        fill = max(o_j, level_px[step])
                        gross += frac * (fill / px - 1.0)
                        remaining -= frac
                    step += 1
                    armed = True
                    exit_i = j
                if remaining <= 1e-12:
                    break
                if h_j > peak:
                    peak = h_j
                if armed:
                    trail_px = peak * (1.0 - trail)
                    if l_j <= trail_px:
                        fill = min(o_j, trail_px)
                        gross += remaining * (fill / px - 1.0)
                        remaining = 0.0
                        exit_i = j
                        break
            if remaining > 1e-12:
                gross += remaining * (float(cc[-1]) / px - 1.0)
                exit_i = nbar - 1
            lowmin = float(np.min(l[:exit_i + 1])) if nbar else px
            wg = min(gross, lowmin / px - 1.0)
            ex_idx[i, stop_idx] = idx0 + exit_i
            ex_g[i, stop_idx] = gross
            w_g[i, stop_idx] = wg
        res[c] = dict(exit_idx=ex_idx, exit_gross=ex_g, worst_gross=w_g)
    return res


def _above_cost_share(out, entries, coins, si, T_end, D):
    above = 0
    total = 0
    for c in coins:
        e = entries[c]
        if len(e["t"]) == 0:
            continue
        oo = out[c]
        ex = oo["exit_idx"][:, si]
        eg = oo["exit_gross"][:, si]
        valid = (e["t"] < T_end) & (ex <= T_end) & (ex > e["t"])
        total += int(valid.sum())
        above += int((eg[valid] > D.cost[c]).sum())
    return round(above / total, 4) if total else 0.0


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


def _setting_kw(ec):
    return dict(
        no_rotate=bool(ec.get("no_rotate", False)),
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01),
    )


def _simulate_tier(D, ent, outs, tier, risk_mode, risk_value, si, gate,
                   ratchet, goal, T_end, kw):
    states = []
    for day in range(_G["unseen_days"]):
        states.append(core.simulate_contest_sequence(
            D, ent, outs, tier, risk_mode, risk_value, si, gate, ratchet,
            goal, start_t=day * 1440, end_t=T_end, coins=_G["coins"], **kw))
    return states


def _run_version(version):
    t0 = time.time()
    D = _G["D"]
    entries = _G["entries"]
    coins = _G["coins"]
    T_end = _G["T_end"]
    timing = _G.get("timing")
    style = version["style"]
    tiers_out = {}
    if style == "current":
        ec = rl._cfg_for_eval(version["setting"])
        plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
        kw = dict(no_rotate=bool(ec.get("no_rotate", False)),
                  streak_pause_count=ec.get("streak_pause_count"),
                  streak_pause_hours=ec.get("streak_pause_hours"))
        si = int(ec["stop_idx"])
        for tier in TIERS:
            ent = entries[tier]
            out = core.build_outcomes(
                D, ent, ec["goal"], ec["trail"], ec["hold"], plan,
                only_si=None, timing=timing, coins=coins)
            out = _cap_outcomes_at_unseen(D, ent, out, coins, T_end)
            states = _simulate_tier(
                D, ent, out, tier, ec["risk_mode"], ec["risk_value"], si,
                ec["gate"], ec["floor_lock"], ec["goal"], T_end, kw)
            agg = _summary(states)
            agg["above_cost_share"] = _above_cost_share(
                out, ent, coins, si, T_end, D)
            tiers_out[tier] = agg
    elif style == "single":
        si = _stop_index(version["stop"])
        stop = float(rg.STOP_GRID[si])
        goal = float(version["goal"])
        hold = int(version["hold"])
        kw = dict(no_rotate=True, streak_pause_count=STREAK_PAUSE_COUNT,
                  streak_pause_hours=STREAK_PAUSE_HOURS)
        for tier in TIERS:
            ent = entries[tier]
            out = core.build_outcomes(
                D, ent, goal, None, hold, [], only_si=si,
                timing=None, coins=coins)
            out = _cap_outcomes_at_unseen(D, ent, out, coins, T_end)
            states = _simulate_tier(
                D, ent, out, tier, "dollar", RISK_DOLLAR, si,
                ENTRY_GATE, "none", goal, T_end, kw)
            agg = _summary(states)
            agg["above_cost_share"] = _above_cost_share(
                out, ent, coins, si, T_end, D)
            tiers_out[tier] = agg
        version = dict(version, stop=stop)
    elif style == "ladder":
        si = _stop_index(version["stop"])
        stop = float(rg.STOP_GRID[si])
        goal = float(version["goal"])
        hold = int(version["hold"])
        kw = dict(no_rotate=True, streak_pause_count=STREAK_PAUSE_COUNT,
                  streak_pause_hours=STREAK_PAUSE_HOURS)
        for tier in TIERS:
            ent = entries[tier]
            out = _ladder_outcomes(
                D, ent, coins, goal, hold, version["steps_mult"],
                version["parts"], version["trail"], si)
            out = _cap_outcomes_at_unseen(D, ent, out, coins, T_end)
            states = _simulate_tier(
                D, ent, out, tier, "dollar", RISK_DOLLAR, si,
                ENTRY_GATE, "none", goal, T_end, kw)
            agg = _summary(states)
            agg["above_cost_share"] = _above_cost_share(
                out, ent, coins, si, T_end, D)
            tiers_out[tier] = agg
        version = dict(version, stop=stop)
    else:
        raise ValueError(f"unknown style: {style}")
    return {
        "version": version["version"],
        "style": style,
        "goal": version.get("goal"),
        "stop": version.get("stop"),
        "trail": version.get("trail"),
        "hold": version.get("hold"),
        "ladder": version.get("ladder"),
        "parts": version.get("parts"),
        "steps_mult": version.get("steps_mult"),
        "risk_mode": (version.get("setting") or {}).get("risk_mode")
        if style == "current" else "dollar",
        "risk_value": (version.get("setting") or {}).get("risk_value")
        if style == "current" else RISK_DOLLAR,
        "tiers": tiers_out,
        "elapsed_s": round(time.time() - t0, 2),
    }


def _task(version):
    try:
        return _run_version(version)
    except Exception as exc:
        return {
            "version": version.get("version"),
            "style": version.get("style"),
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }


def _enrich_audit(doc):
    """Add the $100 Kraken minimum-order part-sell feasibility audit."""
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    rg.use_tape(ROOT / meta["file"], meta["t0"], meta["days"])
    core.T = rg.T
    D = core._init_worker()
    prices = {}
    for c in rg.COINS:
        b = D.bars[c]
        last = b["C"][int(meta["unseen_days"]) * 1440 - 1]
        prices[c] = float(last)
    rows = []
    for c in rg.COINS:
        base = c.replace("USD", "")
        px = prices[c]
        min_vol = float(BOT_MIN_ORDER_AMOUNT.get(base, 0.0))
        min_notional = min_vol * px
        ticket = BOT_MIN_TICKET_USD * (BOT_TRADE_PCT / 100.0)
        min_part_frac = min_notional / ticket if ticket > 0 else None
        rows.append({
            "coin": base, "pair": c, "price_at_unseen_end": round(px, 6),
            "min_order_volume": min_vol,
            "min_order_notional_usd": round(min_notional, 4),
            "ticket_usd": round(ticket, 2),
            "min_part_fraction_possible": (
                round(min_part_frac, 4) if min_part_frac is not None else None),
            "part_25pct_possible": bool(min_notional <= ticket * 0.25),
            "part_40pct_possible": bool(min_notional <= ticket * 0.40),
            "part_50pct_possible": bool(min_notional <= ticket * 0.50),
        })
    doc["part_sell_at_100"] = {
        "min_ticket_usd": BOT_MIN_TICKET_USD,
        "trade_pct": BOT_TRADE_PCT,
        "price_source": "race_bars_back.npz close at unseen day 224",
        "min_order_amounts": BOT_MIN_ORDER_AMOUNT,
        "coins": rows,
        "all_25pct_possible": all(r["part_25pct_possible"] for r in rows),
        "all_40pct_possible": all(r["part_40pct_possible"] for r in rows),
        "all_50pct_possible": all(r["part_50pct_possible"] for r in rows),
    }
    return doc


def run_spec(spec):
    versions = list(spec.get("versions") or [])
    workers = int(spec.get("workers") or min(14, os.cpu_count() or 1))
    t0 = time.time()
    if workers > 1 and len(versions) > 1:
        with ProcessPoolExecutor(
            max_workers=min(workers, len(versions)),
            initializer=_init_worker,
        ) as ex:
            results = list(ex.map(_task, versions, chunksize=1))
    else:
        _init_worker()
        results = [_task(v) for v in versions]
    doc = {
        "format": "scout_exit_sweep_result_v1",
        "created_at": _now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "window": "back_unseen",
        "unseen_days": int(spec.get("unseen_days", 224)),
        "read_days_92_122": False,
        "entry": {
            "family": ENTRY_FAMILY, "params": ENTRY_PARAMS,
            "push_usd": ENTRY_PUSH_USD, "gate": ENTRY_GATE,
            "coins": "all 13", "timing": None,
        },
        "rule": "reach +12% on $1,000 before balance touches -3% ($970); "
                "all four tiers apart; strict unseen back tape",
        "versions": results,
        "elapsed_s": round(time.time() - t0, 2),
    }
    if spec.get("include_audit_at_100"):
        doc = _enrich_audit(doc)
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()
    spec_path = Path(args.spec)
    if not spec_path.is_absolute():
        spec_path = ROOT / spec_path
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if args.workers is not None:
        spec["workers"] = args.workers
    t0 = time.time()
    doc = run_spec(spec)
    doc["elapsed_s"] = round(time.time() - t0, 2)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    tmp.replace(out)
    print(f"wrote {out} versions={len(doc.get('versions') or [])} "
          f"elapsed={doc['elapsed_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
