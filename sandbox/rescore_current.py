"""Re-score the current exit at all four tiers after the last_shot sizing fix.

Includes resolved-path counts and final balances for unresolved starts so a
tier with no floor hits is not hidden as 0/0.
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_exit_sweep as es
import race_grid as rg
import race_grid_core as core
import racer_learn as rl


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
    tiers_out = {}
    for tier in es.TIERS:
        ent = entries[tier]
        out = core.build_outcomes(D, ent, ec["goal"], ec["trail"], ec["hold"],
                                  plan, only_si=None, timing=timing, coins=coins)
        out = es._cap_outcomes_at_unseen(D, ent, out, coins, T_end)
        states = es._simulate_tier(
            D, ent, out, tier, ec["risk_mode"], ec["risk_value"], si,
            ec["gate"], ec["floor_lock"], ec["goal"], T_end, kw)
        agg = es._summary(states)
        agg["above_cost_share"] = es._above_cost_share(
            out, ent, coins, si, T_end, D)
        finals = [float(s["unfinished_balance"]) for s in states
                  if s.get("unfinished_balance") is not None]
        all_worst = [float(s.get("worst_bal")) for s in states
                     if s.get("worst_bal") is not None]
        agg["final_balance_median"] = (round(statistics.median(finals), 2)
                                       if finals else None)
        agg["final_balance_min"] = round(min(finals), 2) if finals else None
        agg["final_balance_max"] = round(max(finals), 2) if finals else None
        agg["starts_ending_above_start"] = sum(
            1 for f in finals if f > float(rg.TIERS[tier]["start"]))
        agg["starts_touching_floor"] = sum(
            1 for w in all_worst
            if w <= float(rg.TIERS[tier]["floor"]) + 1e-6)
        agg["sizing_start_stop_pct"] = 0.0075
        tiers_out[tier] = agg
        print(tier, json.dumps(agg), flush=True)
    res = {
        "version": "current_exit",
        "style": "current",
        "goal": ec["goal"],
        "stop": ec["stop"],
        "risk_mode": ec["risk_mode"],
        "risk_value": ec["risk_value"],
        "tiers": tiers_out,
        "elapsed_s": round(time.time() - t0, 2),
    }
    out_path = ROOT / "exit_sweep_current_rescore.json"
    doc = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "what": "current exit re-scored after last_shot stop normalized by tier start",
        "change": "sandbox/race_grid_core.py last_shot: sp = risk_d / start_bal "
                  "(was risk_d / base_slot)",
        "version": res,
        "elapsed_s": round(time.time() - t0, 2),
    }
    out_path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print("wrote", out_path, "elapsed", doc["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
