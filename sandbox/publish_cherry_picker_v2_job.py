"""Add the blame-separated cherry-picker v2 shards to the shared job file.

Does not stop the controller or workers and does not touch live settings.
Keeps all older shards.  Idempotent for race_cherry_picker_v2 shards.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JOB_PATH = ROOT / "sweep_job.json"

SHARDS = [
    ("baseline_normal_v2", "baseline_all", "normal"),
    ("baseline_small_v2", "baseline_all", "small"),
    ("blame_learn_move_normal", "blame_learn_move", "normal"),
    ("blame_learn_move_small", "blame_learn_move", "small"),
    ("blame_breakout_30_normal", "blame_breakout_30", "normal"),
    ("blame_breakout_30_small", "blame_breakout_30", "small"),
    ("blame_breakout_60_normal", "blame_breakout_60", "normal"),
    ("blame_breakout_60_small", "blame_breakout_60", "small"),
]


def _sha(doc):
    return hashlib.sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def main():
    job = json.loads(JOB_PATH.read_text(encoding="utf-8"))
    if job.get("format") != "scout_sweep_job_v1":
        raise SystemExit("unexpected job format")
    job_id = job["job_id"]
    existing = [s for s in job.get("shards", [])
                if s.get("runner") != "race_cherry_picker_v2"]
    next_shard = max((int(s["shard"]) for s in existing), default=-1) + 1
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    base = copy.deepcopy(cfg["active_setting"])
    base["coin_rule"] = None
    timing_path = ROOT / "racer_coin_timing.json"
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    spec_dir = ROOT / "sweep_specs"; spec_dir.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "sweep_out"; out_dir.mkdir(parents=True, exist_ok=True)
    new_shards = []
    for i, (version, strategy, exit_set) in enumerate(SHARDS):
        shard = next_shard + i
        spec_rel = f"sweep_specs/{job_id}__shard_{shard}.json"
        out_rel = f"sweep_out/{job_id}__shard_{shard}__race_cherry_picker_v2.json"
        spec = {
            "format": "scout_cherry_picker_v2_spec_v1",
            "job_id": job_id, "shard": shard, "version": version,
            "strategy": strategy, "exit_set": exit_set,
            "base_setting": base, "setting_sha256": _sha(base),
            "timing": timing,
            "timing_sha256": hashlib.sha256(timing_path.read_bytes()).hexdigest(),
            "window": "back_unseen", "unseen_days": 224,
            "tiers": ["1k", "10k", "25k", "100k"],
            "read_days_92_122": False,
        }
        (ROOT / spec_rel).write_text(json.dumps(spec, indent=2) + "\n",
                                     encoding="utf-8")
        cmd = ["python", "race_cherry_picker_v2.py",
               "--spec", spec_rel, "--out", out_rel]
        new_shards.append({
            "shard": shard, "runner": "race_cherry_picker_v2",
            "version": version, "tier": "all", "group": version,
            "window": "back_unseen", "strategy": strategy,
            "exit_set": exit_set, "spec": spec_rel, "out": out_rel, "cmd": cmd,
        })
    job["shards"] = existing + new_shards
    merge = dict(job.get("merge") or {})
    merge["race_cherry_picker_v2"] = "cherry_picker_v2_results.jsonl"
    job["merge"] = merge
    job["cherry_picker_v2_test"] = {
        "added_at": datetime.now(timezone.utc).isoformat(),
        "versions": len(SHARDS),
        "unseen_window": "back tape 2026-01-01..2026-08-12, 224 start days",
        "read_days_92_122": False,
        "labels": "pick = raw move (+1%/+2%/+4% before -3%, 120m); "
                  "exit = capture ratio of net kept to best gain",
        "learning": "causal daily; RR rewards, pick-wrong corrects, "
                    "RW tunes exits only",
        "exit_sets": ["normal", "small"],
        "audit": "$100 real size with bot $100 min ticket and Kraken min order amounts",
    }
    tmp = JOB_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, JOB_PATH)
    print(f"job_id={job_id} shards={len(job['shards'])} "
          f"v2_shards={len(new_shards)} first={new_shards[0]['shard']} "
          f"last={new_shards[-1]['shard']}")
    for s in new_shards:
        print(s["shard"], s["version"], s["strategy"], s["exit_set"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
