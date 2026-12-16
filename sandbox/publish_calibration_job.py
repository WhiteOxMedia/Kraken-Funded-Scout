"""Append calibration_scan shards to the shared sweep_job.json.

Keeps every existing shard so the running Overwatch controller and any remote
workers keep their job file.  Shards are small (2 candidates each) so worker-a
and local workers can claim them dynamically.  Does not touch live config.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JOB_PATH = ROOT / "sweep_job.json"
SHARD_SIZE = 2


def main():
    job = json.loads(JOB_PATH.read_text(encoding="utf-8"))
    if job.get("format") != "scout_sweep_job_v1":
        raise SystemExit("unexpected job format")
    job_id = job["job_id"]
    doc = json.loads((ROOT / "calibration_candidates.json").read_text(encoding="utf-8"))
    leaders = json.loads((ROOT / "calibration_leaders.json").read_text(encoding="utf-8"))
    cands = doc["candidates"]
    # Idempotent: drop only our previous calibration_scan shards.
    existing = [s for s in job.get("shards", [])
                if s.get("runner") != "calibration_scan"]
    next_shard = max((int(s["shard"]) for s in existing), default=-1) + 1
    spec_dir = ROOT / "sweep_specs"
    spec_dir.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "sweep_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    new = []
    for idx in range(0, len(cands), SHARD_SIZE):
        chunk = cands[idx:idx + SHARD_SIZE]
        shard = next_shard + len(new)
        spec_rel = f"sweep_specs/{job_id}__shard_{shard}.json"
        out_rel = f"sweep_out/{job_id}__shard_{shard}__calibration_scan.json"
        lead_sub = {str(c["id"]): leaders.get("leader_by_candidate", {}).get(str(c["id"]), {})
                    for c in chunk}
        spec = {
            "format": "scout_calibration_scan_spec_v1",
            "job_id": job_id,
            "shard": shard,
            "candidates": chunk,
            "leaders": lead_sub,
            "window": "strict unseen back tape 2026-01-01..2026-08-12",
            "starts": 224,
            "path": {"timing": "auto", "cost_mult": 1.0},
            "read_days_92_122": False,
        }
        (ROOT / spec_rel).write_text(json.dumps(spec, separators=(",", ":")) + "\n",
                                     encoding="utf-8")
        new.append({
            "shard": shard,
            "runner": "calibration_scan",
            "tier": "all",
            "group": "calibration",
            "window": "back_unseen",
            "candidates": len(chunk),
            "spec": spec_rel,
            "out": out_rel,
            "cmd": ["python", "calibration_scan.py", "--spec", spec_rel,
                    "--out", out_rel],
        })
    job["shards"] = existing + new
    job["calibration_scan_test"] = {
        "added_at": datetime.now(timezone.utc).isoformat(),
        "candidates": len(cands),
        "shards": len(new),
        "window": "strict unseen back tape 2026-01-01..2026-08-12, 224 start days",
        "all_tiers": True,
        "cost": "real spread_table.json cost, cost_mult=1.0",
        "bar": "closed-trade win rate > 0.75 and at least one winning path per tier",
        "read_days_92_122": False,
    }
    tmp = JOB_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, JOB_PATH)
    print(f"job_id={job_id} shards={len(job['shards'])} "
          f"calibration_shards={len(new)} first={new[0]['shard']} "
          f"last={new[-1]['shard']} candidates={len(cands)}")


if __name__ == "__main__":
    main()
