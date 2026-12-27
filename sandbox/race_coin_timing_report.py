"""Per-coin check: values used by the simulator and result change on the tape.

For each coin, run a one-coin tier-1 contest on the tape twice:
  off = global active rule only (no coin timing memory)
  on  = coin uses its own entry_hours, thrust_mins, thrust_move,
        wait_before_entry_min and trail_width from racer_coin_timing.json
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl


def run():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = cfg.get("active_setting")
    ec = rl._cfg_for_eval(setting)
    timing = core.load_coin_timing() or rl._load_coin_timing()
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    only_si = (ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent")
               else None)
    off_ent, off_outs = core.get_outcomes(
        D, ec["family"], ec["params"], "1k", ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing=False)
    on_ent, on_outs = core.get_outcomes(
        D, ec["family"], ec["params"], "1k", ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")

    def one_coin(ent, outs, coin):
        st = core.simulate_tier(
            D, ent, outs, "1k", ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            coins=[coin])
        return {
            "entries": int(len(ent[coin]["t"])),
            "passes": st["pass_n"],
            "best_days": round(st["best_days"], 4) if st["best_days"] is not None else None,
            "worst_bal": round(st["worst_bal"], 2) if st["worst_bal"] is not None else None,
            "worst_passing_bal": (round(st["worst_passing_bal"], 2)
                                  if st["worst_passing_bal"] is not None else None),
            "first_pass_attempt": st["first_pass_attempt"],
            "mean_final": round(st["mean_final"], 2),
        }

    rows = {}
    t0 = time.time()
    for c in rg.COINS:
        tk = timing.get(c) or {}
        hours = [int(h) for h in tk.get("entry_hours", range(24))]
        excluded = sorted(set(range(24)) - set(hours))
        old = one_coin(off_ent, off_outs, c)
        new = one_coin(on_ent, on_outs, c)
        rows[c] = {
            "values_used": {
                "entry_hours_allowed": len(hours),
                "entry_hours": hours,
                "entry_hours_cut": excluded,
                "thrust_mins": tk.get("thrust_mins"),
                "thrust_move": tk.get("thrust_move"),
                "wait_before_entry_min": tk.get("wait_before_entry_min"),
                "trail_width": tk.get("trail_width"),
                "trail_kind": tk.get("trail_kind"),
            },
            "result_without_coin_timing": old,
            "result_with_coin_timing": new,
            "change": {
                "entries": new["entries"] - old["entries"],
                "passes": new["passes"] - old["passes"],
                "best_days": (round(new["best_days"] - old["best_days"], 4)
                              if new["best_days"] is not None and old["best_days"] is not None else None),
                "worst_bal": round(new["worst_bal"] - old["worst_bal"], 2),
                "mean_final": round(new["mean_final"] - old["mean_final"], 2),
            },
        }
    return {
        "at": datetime.now(timezone.utc).isoformat(),
        "setting": setting,
        "note": "One-coin tier-1 contest on the same tape. Entries are push fills for that coin.",
        "coins": rows,
        "elapsed_s": round(time.time() - t0, 2),
    }


def main():
    doc = run()
    (ROOT / "coin_timing_report.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    for c, r in doc["coins"].items():
        v = r["values_used"]; o = r["result_without_coin_timing"]; n = r["result_with_coin_timing"]
        print(f"{c:<8} hours={v['entry_hours_allowed']}/24 cut={v['entry_hours_cut']} "
              f"mins={v['thrust_mins']} move={v['thrust_move']} wait={v['wait_before_entry_min']} "
              f"trail={v['trail_width']} | off: ent={o['entries']} pass={o['passes']} "
              f"worst={o['worst_bal']} final={o['mean_final']} | on: ent={n['entries']} "
              f"pass={n['passes']} best={n['best_days']} worst={n['worst_bal']} final={n['mean_final']}")
    print("wrote coin_timing_report.json")


if __name__ == "__main__":
    main()
