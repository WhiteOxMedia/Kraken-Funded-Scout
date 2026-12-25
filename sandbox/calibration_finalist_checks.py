"""Extra checks on finalist candidates: mandatory depth filter and raw entry timing.

Reads calibration_scan_results.json, takes the top N candidates by trade-bar
rank plus the live rule (if present), and scores each on the strict unseen tape:
  1. mandatory depth: gate forced to 'depth' at all tiers
  2. raw timing=None: the live rule's own thrust parameters (no coin-timing
     overrides) are used, matching what racer_live.py runs

Writes calibration_finalist_checks.json.  Never writes racer_config.json.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import calibration_eval as ce
import calibration_scan as scan
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")


def _task(args):
    cid, setting, origin, leaders = args
    t0 = time.time()
    ce.switch_tape("back")
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    out = {"id": cid, "origin": origin, "setting": setting,
           "leaders_used": leaders}
    # 1) mandatory depth gate
    s_depth = copy.deepcopy(setting)
    s_depth["gate"] = "depth"
    out["mandatory_depth"] = scan.score_setting(D, s_depth, leaders, timing=None)
    # 2) raw entry parameters (timing=None), original gate
    out["raw_timing"] = scan.score_setting(D, setting, leaders, timing=None)
    out["elapsed_s"] = round(time.time() - t0, 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=8)
    a = ap.parse_args()
    doc = json.loads((ROOT / "calibration_scan_results.json").read_text(encoding="utf-8"))
    rows = doc["rows"]
    # top by trade bar ranking (same as report)
    rows.sort(key=lambda x: (
        1 if x["all_tiers_pass_trade_75"] else 0,
        x["trade_pass_count"],
        x["min_tier_trade_win_rate"],
        x["avg_tier_trade_win_rate"],
        x["min_tier_path_win_rate"],
        x["total_wins"],
        x["total_trades"]), reverse=True)
    chosen = []
    seen = set()
    for x in rows:
        if x["origin"] == "live_active":
            if str(x["id"]) not in seen:
                chosen.append(x); seen.add(str(x["id"]))
    for x in rows:
        if len(chosen) >= a.top + 1:
            break
        if str(x["id"]) in seen:
            continue
        chosen.append(x); seen.add(str(x["id"]))
    tasks = [(str(x["id"]), x["setting"], x["origin"],
              x.get("leaders_used") or {}) for x in chosen]
    out = []
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=min(10, len(tasks))) as ex:
        for res in ex.map(_task, tasks):
            out.append(res)
            d = res["mandatory_depth"]; r = res["raw_timing"]
            print(f"finalist {res['id']} depth trade_pass={d['trade_pass_count']}/4 "
                  f"raw trade_pass={r['trade_pass_count']}/4 "
                  f"raw tWR={[r['tiers'][t]['trade_win_rate'] for t in TIERS]} "
                  f"raw pWR={[r['tiers'][t]['path_win_rate'] for t in TIERS]} "
                  f"elapsed={res['elapsed_s']}s", flush=True)
    res_doc = {
        "format": "scout_calibration_finalist_checks_v1",
        "window": "strict unseen back tape 2026-01-01..2026-08-12, 224 starts, all 4 tiers",
        "checks": ["mandatory_depth_gate", "raw_timing_no_coin_overrides"],
        "results": out,
        "elapsed_s": round(time.time() - t0, 2),
    }
    p = ROOT / "calibration_finalist_checks.json"
    p.write_text(json.dumps(res_doc, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {p} in {res_doc['elapsed_s']}s")


if __name__ == "__main__":
    main()
