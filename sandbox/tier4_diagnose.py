"""Diagnose why the current exit has 0 wins at $100k.

Read-only on live data; uses the strict unseen back tape and the same
current-exit path as race_exit_sweep.py.  Writes JSON evidence and prints a
short summary.
"""
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_exit_sweep as es
import race_grid as rg
import race_grid_core as core
import racer_learn as rl


def start_sizing(tier_name):
    t = rg.TIERS[tier_name]
    start = float(t["start"]); floor = float(t["floor"])
    slot = float(t["slot"]); cushion = max(0.0, start - floor)
    risk_d = (0.5 if cushion < 0.03 * start else 0.25) * cushion
    sp_raw = risk_d / slot
    sp = max(0.001, min(0.05, sp_raw))
    si = int(np.argmin(np.abs(rg.STOP_GRID - sp)))
    frac = es.ENTRY_PUSH_USD / slot + rg.PUSH_BUFFER
    return {
        "tier": tier_name, "start": start, "target": float(t["target"]),
        "floor": floor, "cushion": cushion,
        "n_slots": int(t["n_slots"]), "base_slot": slot,
        "max_exposure": int(t["n_slots"]) * slot,
        "tier_push_usd_config": float(t["push_usd"]),
        "sweep_entry_push_usd": es.ENTRY_PUSH_USD,
        "push_buffer": rg.PUSH_BUFFER,
        "entry_frac": frac,
        "entry_frac_pct": round(frac * 100.0, 4),
        "entry_offset_usd_on_slot": round(frac * slot, 4),
        "min_order_rule": "none (only notional < 1e-6 skipped)",
        "rounding": "none in sizing; stop snapped to nearest STOP_GRID; "
                    "trade log rounds pnl to 4dp and balance to 2dp",
        "risk_d_start": risk_d,
        "sp_raw": sp_raw,
        "sp_clipped": sp,
        "stop_idx": si,
        "stop_pct": float(rg.STOP_GRID[si]),
        "notional": slot,
    }


def trade_stats(states):
    logs = []
    for st in states:
        for rec in (st.get("wins_detail_all") or []):
            logs.extend(rec.get("trades_log") or [])
        for rec in (st.get("losses_detail_all") or []):
            logs.extend(rec.get("trades_log") or [])
    if not logs:
        return {"trades": 0}
    wins = [t for t in logs if t["pnl"] > 0]
    losses = [t for t in logs if t["pnl"] <= 0]
    costs = sum(t["notional"] * t["cost"] for t in logs)
    gross = sum(t["notional"] * t["exit_gross"] for t in logs)
    net = sum(t["pnl"] for t in logs)
    loss_gross = [t["exit_gross"] for t in losses]
    win_pnl = [t["pnl"] for t in wins]
    loss_pnl = [t["pnl"] for t in losses]
    deep = [t for t in losses if t["exit_gross"] <= -0.03]
    return {
        "trades": len(logs),
        "wins": len(wins), "losses": len(losses),
        "trade_win_rate": round(len(wins) / len(logs), 4),
        "cost_total_usd": round(costs, 2),
        "gross_pnl_usd": round(gross, 2),
        "net_pnl_usd": round(net, 2),
        "avg_win_usd": round(statistics.mean(win_pnl), 4) if win_pnl else None,
        "avg_loss_usd": round(statistics.mean(loss_pnl), 4) if loss_pnl else None,
        "median_loss_gross": round(statistics.median(loss_gross), 6) if loss_gross else None,
        "min_loss_gross": round(min(loss_gross), 6) if loss_gross else None,
        "losses_gross_le_-3pct": len(deep),
        "losses_gross_le_-3pct_share_of_losses": (
            round(len(deep) / len(losses), 4) if losses else None),
        "avg_cost_usd": round(costs / len(logs), 4),
        "avg_notional": round(statistics.mean(t["notional"] for t in logs), 4),
    }


def main():
    t0 = time.time()
    es._init_worker()
    D = es._G["D"]; entries = es._G["entries"]; coins = es._G["coins"]
    T_end = es._G["T_end"]; timing = es._G["timing"]
    version = es.build_versions()[0]
    ec = rl._cfg_for_eval(version["setting"])
    plan = list(ec.get("ladder_plan") or []) + list(ec.get("partial_plan") or [])
    kw = dict(no_rotate=bool(ec.get("no_rotate", False)),
              streak_pause_count=ec.get("streak_pause_count"),
              streak_pause_hours=ec.get("streak_pause_hours"))
    si = int(ec["stop_idx"])
    report = {"sizing": {}, "trade_sample_3_starts": {}, "tier4_full": {},
              "tier4_zero_cost": {}, "costs_pct": {}}
    for c in coins:
        report["costs_pct"][c] = round(float(D.cost[c]) * 100.0, 4)
    out_by_tier = {}
    for tier in es.TIERS:
        ent = entries[tier]
        out = core.build_outcomes(D, ent, ec["goal"], ec["trail"], ec["hold"],
                                  plan, only_si=None, timing=timing, coins=coins)
        out = es._cap_outcomes_at_unseen(D, ent, out, coins, T_end)
        out_by_tier[tier] = (ent, out)
        report["sizing"][tier] = start_sizing(tier)
        sample_states = []
        for d in range(3):
            sample_states.append(core.simulate_contest_sequence(
                D, ent, out, tier, ec["risk_mode"], ec["risk_value"], si,
                ec["gate"], ec["floor_lock"], ec["goal"], start_t=d * 1440,
                end_t=T_end, coins=coins, record_trades=True, **kw))
        report["trade_sample_3_starts"][tier] = trade_stats(sample_states)
        print("sizing", tier, json.dumps(report["sizing"][tier]), flush=True)
        print("sample3", tier, json.dumps(report["trade_sample_3_starts"][tier]),
              flush=True)
        if tier == "100k":
            full_states = []
            for d in range(es._G["unseen_days"]):
                full_states.append(core.simulate_contest_sequence(
                    D, ent, out, tier, ec["risk_mode"], ec["risk_value"], si,
                    ec["gate"], ec["floor_lock"], ec["goal"], start_t=d * 1440,
                    end_t=T_end, coins=coins, record_trades=True, **kw))
            report["tier4_full"] = es._summary(full_states)
            report["tier4_full"]["trade_stats"] = trade_stats(full_states)
            print("tier4_full", json.dumps(report["tier4_full"]), flush=True)
            # cost counterfactual: same rule, zero costs, all 224 starts
            saved = {c: D.cost[c] for c in D.cost}
            for c in D.cost:
                D.cost[c] = 0.0
            z_states = []
            for d in range(es._G["unseen_days"]):
                z_states.append(core.simulate_contest_sequence(
                    D, ent, out, tier, ec["risk_mode"], ec["risk_value"], si,
                    ec["gate"], ec["floor_lock"], ec["goal"], start_t=d * 1440,
                    end_t=T_end, coins=coins, record_trades=False, **kw))
            D.cost.clear(); D.cost.update(saved)
            report["tier4_zero_cost"] = es._summary(z_states)
            print("tier4_zero_cost", json.dumps(report["tier4_zero_cost"]), flush=True)
    report["elapsed_s"] = round(time.time() - t0, 2)
    out_path = ROOT / "tier4_diagnose_before.json"
    out_path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("wrote", out_path, "elapsed", report["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
