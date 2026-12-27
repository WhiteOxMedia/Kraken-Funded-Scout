"""Add the exit-sweep shards to the shared job file.

Does not stop the controller or workers and does not touch live settings.
Keeps all older shards. Idempotent for race_exit_sweep shards.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from race_exit_sweep import build_versions

ROOT = Path(__file__).resolve().parent
JOB_PATH = ROOT / "sweep_job.json"
SHARD_SIZE = 14


def main():
    job = json.loads(JOB_PATH.read_text(encoding="utf-8"))
    if job.get("format") != "scout_sweep_job_v1":
        raise SystemExit("unexpected job format")
    job_id = job["job_id"]
    existing = [s for s in job.get("shards", [])
                if s.get("runner") != "race_exit_sweep"]
    next_shard = max((int(s["shard"]) for s in existing), default=-1) + 1
    versions = build_versions()
    spec_dir = ROOT / "sweep_specs"
    spec_dir.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "sweep_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    new_shards = []
    chunks = [versions[i:i + SHARD_SIZE]
              for i in range(0, len(versions), SHARD_SIZE)]
    for idx, chunk in enumerate(chunks):
        shard = next_shard + idx
        spec_rel = f"sweep_specs/{job_id}__shard_{shard}.json"
        out_rel = (f"sweep_out/{job_id}__shard_{shard}"
                   f"__race_exit_sweep.json")
        spec = {
            "format": "scout_exit_sweep_spec_v1",
            "job_id": job_id,
            "shard": shard,
            "version_ids": [v["version"] for v in chunk],
            "versions": chunk,
            "window": "back_unseen",
            "unseen_days": 224,
            "read_days_92_122": False,
            "entry": {
                "family": "thrust", "params": {"mins": 24, "mv": 0.025},
                "push_usd": 0.10, "gate": "btc_trend",
                "coins": "all 13", "timing": None,
            },
            "include_audit_at_100": (idx == 0),
        }
        (ROOT / spec_rel).write_text(json.dumps(spec, indent=2) + "\n",
                                     encoding="utf-8")
        cmd = ["python", "race_exit_sweep.py",
               "--spec", spec_rel, "--out", out_rel]
        new_shards.append({
            "shard": shard,
            "runner": "race_exit_sweep",
            "version": f"exit_chunk_{idx}",
            "tier": "all",
            "group": "exit",
            "window": "back_unseen",
            "versions": len(chunk),
            "spec": spec_rel,
            "out": out_rel,
            "cmd": cmd,
        })
    job["shards"] = existing + new_shards
    merge = dict(job.get("merge") or {})
    merge["race_exit_sweep"] = "exit_sweep_results.jsonl"
    job["merge"] = merge
    job["exit_sweep_test"] = {
        "added_at": datetime.now(timezone.utc).isoformat(),
        "versions": len(versions),
        "shards": len(new_shards),
        "window": "back unseen 2026-01-01..2026-08-12, 224 start days",
        "entry": "thrust mins24 mv0.025 all coins push $0.10 gate btc_trend",
        "round_trip_cost_pct": 0.08,
        "single_goals": "0.25% up through 8%",
        "ladders": "2-step and 3-step, six part plans, trail 0.50%",
        "stops": "0.28%, 0.40%, 0.55%, 0.75%, 1.00% (single); "
                 "0.40%, 0.75% (ladder)",
        "time_stops": "60, 180 min (single); 180 min (ladder)",
        "read_days_92_122": False,
    }
    tmp = JOB_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, JOB_PATH)
    print(f"job_id={job_id} shards={len(job['shards'])} "
          f"exit_shards={len(new_shards)} first={new_shards[0]['shard']} "
          f"last={new_shards[-1]['shard']} versions={len(versions)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
