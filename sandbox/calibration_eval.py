"""Shared scoring helpers for the calibration audit.

Scores settings on the strict unseen back tape (2026-01-01..2026-08-12),
224 start days, all four tiers separately, using the same simulator and
tier rules as race_back_score.py.  It never writes racer_config.json.
"""
from __future__ import annotations

import copy
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")
FRONT_T0 = 1786579200
FRONT_DAYS = 123


def live_settings():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    return copy.deepcopy(cfg.get("active_setting") or {})


def switch_tape(which):
    """Point the simulator at the front or back tape in a fresh worker."""
    core._WORKER_DATA = None
    rg._FEATURE_CACHE.clear()
    if which == "back":
        meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
        rg.use_tape(ROOT / meta["file"], meta["t0"], meta["days"])
        core.T = rg.T
        return meta
    rg.use_tape(ROOT / "race_bars.npz", FRONT_T0, FRONT_DAYS)
    core.T = rg.T
    return {"file": "race_bars.npz", "t0": FRONT_T0, "days": FRONT_DAYS,
            "unseen_days": FRONT_DAYS}


def build_context(setting, tier, tape, timing=None):
    switch_tape(tape)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    ec = rl._cfg_for_eval(setting)
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing=timing)
    return D, ec, ent, outs


def simulate(D, ec, ent, outs, tier, starts, end_fn=None, end_t=None,
             cost_mult=1.0, gate=None, coins=None, record_trades=False):
    states = []
    for day in starts:
        if end_fn is not None:
            stop_t = int(end_fn(int(day)))
        else:
            stop_t = end_t
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"] if gate is None else gate,
            ec["floor_lock"], ec["goal"],
            start_t=int(day) * 1440, end_t=stop_t, coins=coins,
            cost_mult=float(cost_mult),
            no_rotate=bool(ec.get("no_rotate", False)),
            record_trades=record_trades,
            streak_pause_count=ec.get("streak_pause_count"),
            streak_pause_hours=ec.get("streak_pause_hours"),
            attempt_loss_stop=ec.get("attempt_loss_stop"),
            loss_size_step=ec.get("loss_size_step"),
            loss_size_min=ec.get("loss_size_min", 0.25),
            leader_recover_after=ec.get("leader_recover_after"),
            leader_recover_pct=ec.get("leader_recover_pct", 0.01))
        states.append(st)
    return states


def summarize(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    early = sum(int(s.get("early_stops") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    trade_wins = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [float(d) for s in states for d in (s.get("win_days") or [])]
    worst = [float(s["worst_bal"]) for s in states
             if s.get("worst_bal") is not None]
    paths = wins + losses
    return {
        "starts": len(states),
        "paths": paths,
        "wins": wins,
        "losses": losses,
        "floor_hits": max(0, losses - early),
        "early_stops": early,
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "trades": trades,
        "trade_wins": trade_wins,
        "trade_losses": trades - trade_wins,
        "trade_win_rate": round(trade_wins / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / paths, 4) if paths else 0.0,
        "days_per_win_mean": round(statistics.mean(days), 4) if days else None,
        "days_per_win_median": round(statistics.median(days), 4) if days else None,
        "days_per_win_best": round(min(days), 4) if days else None,
        "worst_bal": round(min(worst), 2) if worst else None,
        "pass_trade_75": bool(wins > 0 and trades > 0 and
                              trade_wins / trades > 0.75),
        "pass_path_75": bool(paths > 0 and wins / paths > 0.75),
    }


def per_start(states, starts):
    rows = []
    for day, st in zip(starts, states):
        trades = int(st.get("trades") or 0)
        tw = int(st.get("wins_trades") or 0)
        wins = int(st.get("wins") or 0)
        losses = int(st.get("losses") or 0)
        rows.append({
            "start_day": int(day),
            "wins": wins,
            "losses": losses,
            "floor_hits": max(0, losses - int(st.get("early_stops") or 0)),
            "trades": trades,
            "trade_wins": tw,
            "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
            "path_win_rate": round(wins / (wins + losses), 4)
            if (wins + losses) else 0.0,
            "worst_bal": round(float(st["worst_bal"]), 2)
            if st.get("worst_bal") is not None else None,
            "unfinished": bool(st.get("unfinished")),
        })
    return rows


def window_summary(rows, window_days=30):
    """Summarise independent fixed-length windows (one row per start day)."""
    paths = sum(r["wins"] + r["losses"] for r in rows)
    wins = sum(r["wins"] for r in rows)
    trades = sum(r["trades"] for r in rows)
    tw = sum(r["trade_wins"] for r in rows)
    with_win = [r for r in rows if r["wins"] > 0]
    with_trade = [r for r in rows if r["trades"] > 0]
    pass_trade = [r for r in with_trade
                  if r["trade_wins"] / r["trades"] > 0.75]
    pass_trade_win = [r for r in with_trade
                      if r["wins"] > 0 and r["trade_wins"] / r["trades"] > 0.75]
    trades_list = [r["trades"] for r in with_trade]
    returns = {"trades_min_med_max": (
        min(trades_list) if trades_list else 0,
        round(statistics.median(trades_list), 1) if trades_list else 0,
        max(trades_list) if trades_list else 0)}
    return {
        "windows": len(rows),
        "start_days": [rows[0]["start_day"], rows[-1]["start_day"]] if rows else [],
        "window_days": window_days,
        "paths": paths,
        "wins": wins,
        "losses": paths - wins,
        "path_win_rate": round(wins / paths, 4) if paths else 0.0,
        "trades": trades,
        "trade_wins": tw,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "windows_with_win": len(with_win),
        "windows_with_win_rate": round(len(with_win) / len(rows), 4) if rows else 0.0,
        "windows_trade_gt_75": len(pass_trade),
        "windows_trade_gt_75_rate": round(len(pass_trade) / len(rows), 4) if rows else 0.0,
        "windows_win_and_trade_gt_75": len(pass_trade_win),
        "windows_win_and_trade_gt_75_rate": (round(len(pass_trade_win) / len(rows), 4)
                                              if rows else 0.0),
        "trades_min_med_max": returns["trades_min_med_max"],
        "per_window": rows,
    }


def front_coin_nets(setting, tier, timing=None):
    """Net and trade counts by coin for learn days 0-61 on the front tape."""
    D, ec, ent, outs = build_context(setting, tier, "front", timing=timing)
    si = ec["stop_idx"]
    out = {}
    for c in rg.COINS:
        e = ent[c]
        o = outs[c]
        net = 0.0
        n = 0
        for i in range(len(e["t"])):
            t = int(e["t"][i])
            if t < 0 or t >= 62 * 1440:
                continue
            if not core._gate_ok(D, ent, c, i, ec["gate"],
                                 rg.TIERS[tier]["slot"], ec["goal"], D.cost[c]):
                continue
            ex = int(o["exit_idx"][i, si])
            if ex <= t:
                continue
            g = float(o["exit_gross"][i, si])
            if ec["goal"] is not None and g >= float(ec["goal"]):
                pass
            net += g - D.cost[c]
            n += 1
        out[c] = {"net": round(net, 4), "trades": n}
    return out


def summarize_windows_for_setting(setting, tier, tape, timing=None, starts=(),
                                  window_days=30, cost_mult=1.0,
                                  gate=None, coins=None):
    D, ec, ent, outs = build_context(setting, tier, tape, timing=timing)
    st = simulate(D, ec, ent, outs, tier, starts,
                  end_fn=lambda d: (d + window_days) * 1440,
                  cost_mult=cost_mult, gate=gate, coins=coins)
    rows = per_start(st, starts)
    return window_summary(rows, window_days=window_days)
