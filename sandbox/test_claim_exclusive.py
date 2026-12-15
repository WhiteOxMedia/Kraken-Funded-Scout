"""Claim exclusivity proof: canonical, -Rainforest, and .json-Rainforest files."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import sweep_worker as sw


def main():
    tmp = Path(tempfile.mkdtemp(prefix="claim_exclusive_"))
    job = {
        "format": "scout_sweep_job_v1",
        "job_id": "job_claim_test",
        "claim_dir": "sweep_claims",
        "out_dir": "sweep_out",
        "shards": [
            {"shard": 0, "runner": "race_grid", "offset": 0, "rows": 1},
            {"shard": 1, "runner": "race_grid", "offset": 1, "rows": 1},
        ],
    }
    job_path = tmp / "sweep_job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    (tmp / "sweep_claims").mkdir()
    p0 = sw.claim_path(job, tmp, 0)
    assert sw.atomic_claim(p0, {"status": "running", "worker_id": "A"})
    # OneDrive renames the canonical claim to a conflict copy.
    conflict = p0.with_name(p0.stem + "-Rainforest.json")
    p0.rename(conflict)
    assert sw.claim_files(job, tmp, 0), "conflict copy must count as a claim"
    assert sw.choose_claim(job, tmp, "race_grid")["shard"] == 1, \
        "worker must skip the -Rainforest-owned shard"
    # A second worker cannot take shard 0 through the canonical path.
    assert not sw.atomic_claim(p0, {"status": "running", "worker_id": "B"},
                               guards=sw.claim_files(job, tmp, 0))
    # The other OneDrive spelling is also an occupied claim.
    p1 = sw.claim_path(job, tmp, 1)
    p1.write_text(json.dumps({"status": "running"}), encoding="utf-8")
    p1.rename(p1.with_name(p1.name + "-Rainforest"))
    assert sw.claim_files(job, tmp, 1), ".json-Rainforest must count as a claim"
    assert sw.choose_claim(job, tmp, "race_grid") is None
    # Worker reloads a changed job file on the next invocation.
    job["shards"].append({"shard": 2, "runner": "race_grid", "offset": 2, "rows": 1})
    job_path.write_text(json.dumps(job), encoding="utf-8")
    job2, base2 = sw.load_job(job_path)
    assert sw.choose_claim(job2, base2, "race_grid")["shard"] == 2
    print(json.dumps({
        "ok": True,
        "rainforest_claim_skipped": True,
        "json_rainforest_claim_skipped": True,
        "second_worker_blocked": True,
        "changed_job_reloaded": True,
        "claims": sorted(p.name for p in (tmp / "sweep_claims").iterdir()),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
