"""Build the calibration-search candidate list for strict-unseen scoring.

Includes every candidate in the tune calibration cache
(split_tune_cache_tune91.json, 103 settings, including the live rule) plus
targeted neighbours around the live rule (gates including depth, exit-plan
combinations, risk, hold, stop, trail and fixed-goal variants).

Writes calibration_candidates.json.  Never writes racer_config.json.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def key(s):
    return json.dumps(s, sort_keys=True, separators=(",", ":"))


def live():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    return copy.deepcopy(cfg["active_setting"])


def main():
    base = live()
    out = []
    seen = set()

    def add(origin, setting):
        k = key(setting)
        if k in seen:
            return
        seen.add(k)
        out.append({"id": len(out), "origin": origin, "setting": setting})

    cache_p = ROOT / "split_tune_cache_tune91.json"
    cache = json.loads(cache_p.read_text(encoding="utf-8"))
    for idx, entry in enumerate(cache.values()):
        add("calibration_cache", entry["setting"])
    add("live_active", base)

    gates = [
        "depth", "loudest_hours", "btc_trend", "vol_confirm", "spread_filter",
        "anti_chase", "session_open", "history_hour_veto",
        "history_hour_up_veto", "history_spread_veto", "history_usual_low_veto",
        "history_move_veto", "history_capacity_veto", "history_combo_veto",
    ]
    for g in gates:
        s = copy.deepcopy(base)
        s["gate"] = g
        add("supp_gate", s)

    for p in ("none", "half1", "half2", "half3"):
        for la in ("none", "trail2", "2step", "3step"):
            s = copy.deepcopy(base)
            s["partial"] = p
            s["ladder"] = la
            add("supp_exit_plan", s)

    for rv in (0.03, 0.08, 0.10, 0.15):
        s = copy.deepcopy(base)
        s["risk_mode"] = "percent"; s["risk_value"] = rv
        add("supp_risk", s)
    for rv in (25.0, 50.0, 100.0):
        s = copy.deepcopy(base)
        s["risk_mode"] = "dollar"; s["risk_value"] = rv
        add("supp_risk", s)

    for hold in (480, 960):
        s = copy.deepcopy(base); s["hold"] = hold
        add("supp_hold", s)
    for stop in (0.026, 0.036):
        s = copy.deepcopy(base); s["stop"] = stop
        add("supp_stop", s)
    for trail in (0.005, 0.010, 0.020, 0.030):
        s = copy.deepcopy(base); s["trail"] = trail
        add("supp_trail", s)
    for goal in (0.03, 0.05):
        s = copy.deepcopy(base); s["goal"] = goal
        add("supp_goal", s)

    for p, la in (("half1", "2step"), ("half1", "trail2"),
                  ("half1", "none"), ("half2", "3step"),
                  ("none", "3step"), ("none", "2step")):
        s = copy.deepcopy(base)
        s["gate"] = "depth"; s["partial"] = p; s["ladder"] = la
        add("supp_depth_combo", s)
    for goal in (0.01, 0.02):
        s = copy.deepcopy(base)
        s["gate"] = "depth"; s["goal"] = goal
        add("supp_depth_goal", s)
    for stop in (0.036,):
        s = copy.deepcopy(base)
        s["gate"] = "depth"; s["stop"] = stop
        add("supp_depth_stop", s)

    doc = {
        "format": "scout_calibration_candidates_v1",
        "live_setting": base,
        "counts": {
            "total": len(out),
            "calibration_cache": sum(1 for x in out if x["origin"] == "calibration_cache"),
            "supplemental": sum(1 for x in out if x["origin"].startswith("supp_")),
        },
        "candidates": out,
    }
    p = ROOT / "calibration_candidates.json"
    p.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(doc["counts"], indent=2))
    print(f"wrote {p}")


if __name__ == "__main__":
    main()
