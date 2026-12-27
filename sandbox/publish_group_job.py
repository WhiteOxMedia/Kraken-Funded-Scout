"""Build and publish the fast/middle/slow group contest job file.

The job file gives every worker one exact command per shard. The coordinator
(running here) writes the specs and decides settings; workers only run the
command and write the result back.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ("1k", "10k", "25k", "100k")
GROUPS = ("fast", "middle", "slow")
WINDOWS = ("learned", "tune", "back_unseen")


def main():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    base = cfg["active_setting"]
    groups_doc = json.loads((ROOT / "speed_groups.json").read_text(encoding="utf-8"))
    settings_doc = json.loads((ROOT / "group_settings.json").read_text(encoding="utf-8"))
    if "best" not in settings_doc:
        raise SystemExit("group_settings.json has no best settings")
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%S")
    job_id = f"job_{stamp}_group_speed"
    specs_dir = ROOT / "sweep_specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "sweep_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    shards = []
    n = 0
    for tier in TIERS:
        for group in GROUPS:
            gs = settings_doc["best"][group]["settings"]
            coins = groups_doc["groups"][group]
            for window in WINDOWS:
                if window == "learned":
                    starts = list(range(0, 62))
                elif window == "tune":
                    starts = list(range(62, 92))
                else:
                    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
                    starts = list(range(0, int(meta["unseen_days"])))
                spec_rel = f"sweep_specs/{job_id}__shard_{n}.json"
                out_rel = f"sweep_out/{job_id}__shard_{n}__race_contest.json"
                spec = {
                    "format": "scout_group_contest_spec_v1",
                    "job_id": job_id,
                    "shard": n,
                    "tier": tier,
                    "group": group,
                    "window": window,
                    "coins": list(coins),
                    "setting": dict(gs),
                    "base_setting": base,
                    "starts": starts,
                    "read_days_92_122": False,
                }
                (ROOT / spec_rel).write_text(json.dumps(spec, indent=2) + "\n",
                                             encoding="utf-8")
                cmd = ["python", "race_group_contest.py",
                       "--spec", spec_rel, "--out", out_rel]
                shards.append({
                    "shard": n,
                    "runner": "race_contest",
                    "tier": tier,
                    "group": group,
                    "window": window,
                    "coins": list(coins),
                    "setting": dict(gs),
                    "starts": starts,
                    "coin_rule": "all_coins",
                    "spec": spec_rel,
                    "out": out_rel,
                    "cmd": cmd,
                })
                n += 1
    # Keep the running Overwatch controller's grid/push work in the same job
    # file so its existing job-ensure code does not overwrite this job before
    # the remote workers finish.
    state = {}
    try:
        state = json.loads((ROOT / "overwatch_state.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    off = int(state.get("offset") or 1330)
    rnd = int(state.get("round") or 71)
    # Keep enough controller grid/push work in this job for several hours so
    # the old loaded Overwatch process cannot overwrite the contest shards
    # before remote workers finish them.
    GUARD_N = 96
    for i in range(GUARD_N):
        shards.append({"shard": n, "runner": "race_grid", "seed": rnd,
                       "offset": off + 14 * i, "rows": 14})
        n += 1
    for i in range(GUARD_N):
        shards.append({"shard": n, "runner": "race_push", "seed": 0,
                       "offset": rnd * 7 + 7 * i, "rows": 7})
        n += 1
    job = {
        "format": "scout_sweep_job_v1",
        "job_id": job_id,
        "created_at": now.isoformat(),
        "purpose": "fast/middle/slow group contest shards (4 tiers x 3 groups x 3 windows) plus controller grid/push work",
        "tape": {
            "bars": "race_bars.npz",
            "front_days": [0, 61],
            "tune_days": [62, 91],
            "days_92_122_read": False,
            "back_bars": "race_bars_back.npz",
            "back_meta": "race_tape_back.json",
            "back_unseen_days": 224,
            "coin_timing": "racer_coin_timing.json",
        },
        "out_dir": "sweep_out",
        "claim_dir": "sweep_claims",
        "merge": {
            "race_grid": "race_grid_results.jsonl",
            "race_push": "race_push_results.jsonl",
            "race_contest": "group_contest_results.jsonl",
        },
        "coordinator": {
            "groups": groups_doc["groups"],
            "group_settings": {g: settings_doc["best"][g]["settings"] for g in GROUPS},
            "speed_table": "speed_table.json",
            "shard_rule": "one shard = one tier + one group + one window; exact cmd is in the shard",
            "rule_edits_in_job": False,
        },
        "shards": shards,
    }
    tmp = ROOT / "sweep_job.json.tmp"
    tmp.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ROOT / "sweep_job.json")
    n_guard = 2 * GUARD_N
    print(f"wrote sweep_job.json job_id={job_id} shards={len(shards)} "
          f"contest={n - n_guard} grid_push={n_guard}")
    for s in shards[:n - n_guard]:
        print(s["shard"], s["tier"], s["group"], s["window"], " ".join(s["cmd"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
