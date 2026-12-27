"""Add the hot-coin filter shards to the shared sweep job file.

Does not stop the controller and does not touch live settings.  Existing
shards stay untouched.  Shard numbers start after the highest existing shard
and the call is idempotent: it replaces old race_hot_coin shards only.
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

VERSIONS = [
    ("baseline_all", {"mode": "all"}),
    # 1. coin's own move over the last N minutes (bar t-1 known at push time)
    ("move_5_pos", {"mode": "move", "minutes": 5, "min_move": 0.0, "strict": True}),
    ("move_15_pos", {"mode": "move", "minutes": 15, "min_move": 0.0, "strict": True}),
    ("move_30_pos", {"mode": "move", "minutes": 30, "min_move": 0.0, "strict": True}),
    ("move_60_pos", {"mode": "move", "minutes": 60, "min_move": 0.0, "strict": True}),
    ("move_120_pos", {"mode": "move", "minutes": 120, "min_move": 0.0, "strict": True}),
    ("move_240_pos", {"mode": "move", "minutes": 240, "min_move": 0.0, "strict": True}),
    # 2. cross-section: coin is in the top K of the N-minute move
    ("top3_move_30", {"mode": "topk", "minutes": 30, "top_k": 3}),
    ("top5_move_30", {"mode": "topk", "minutes": 30, "top_k": 5}),
    ("top3_move_60", {"mode": "topk", "minutes": 60, "top_k": 3}),
    # 3. fast spike: short N-minute move must clear a threshold
    ("spike_1m_1pct", {"mode": "spike", "minutes": 1, "min_move": 0.01}),
    ("spike_3m_1pct", {"mode": "spike", "minutes": 3, "min_move": 0.01}),
    ("spike_5m_1pct", {"mode": "spike", "minutes": 5, "min_move": 0.01}),
    ("spike_5m_2pct", {"mode": "spike", "minutes": 5, "min_move": 0.02}),
    ("spike_10m_2pct", {"mode": "spike", "minutes": 10, "min_move": 0.02}),
    ("spike_15m_3pct", {"mode": "spike", "minutes": 15, "min_move": 0.03}),
    # 4. recent win record: prior closed trades of that coin before push bar
    ("winrec_last3_50", {"mode": "winrec", "closed_n": 3, "min_closed": 3, "min_win_rate": 0.5}),
    ("winrec_last5_50", {"mode": "winrec", "closed_n": 5, "min_closed": 3, "min_win_rate": 0.5}),
    ("winrec_last10_50", {"mode": "winrec", "closed_n": 10, "min_closed": 3, "min_win_rate": 0.5}),
    ("winrec_last20_50", {"mode": "winrec", "closed_n": 20, "min_closed": 3, "min_win_rate": 0.5}),
    ("winrec_last10_60", {"mode": "winrec", "closed_n": 10, "min_closed": 5, "min_win_rate": 0.6}),
    ("winrec_7d_50", {"mode": "winrec", "days": 7, "min_closed": 3, "min_win_rate": 0.5}),
    ("winrec_14d_50", {"mode": "winrec", "days": 14, "min_closed": 3, "min_win_rate": 0.5}),
    ("winrec_30d_50", {"mode": "winrec", "days": 30, "min_closed": 3, "min_win_rate": 0.5}),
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
                if s.get("runner") != "race_hot_coin"]
    next_shard = max((int(s["shard"]) for s in existing), default=-1) + 1
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    base = copy.deepcopy(cfg["active_setting"])
    base["coin_rule"] = None
    timing_path = ROOT / "racer_coin_timing.json"
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    spec_dir = ROOT / "sweep_specs"
    spec_dir.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "sweep_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    hot_shards = []
    for i, (version, flt) in enumerate(VERSIONS):
        shard = next_shard + i
        spec_rel = f"sweep_specs/{job_id}__shard_{shard}.json"
        out_rel = f"sweep_out/{job_id}__shard_{shard}__race_hot_coin.json"
        spec = {
            "format": "scout_hot_coin_spec_v1",
            "job_id": job_id,
            "shard": shard,
            "version": version,
            "filter": flt,
            "base_setting": base,
            "setting_sha256": _sha(base),
            "timing": timing,
            "timing_sha256": hashlib.sha256(
                timing_path.read_bytes()).hexdigest(),
            "window": "back_unseen",
            "unseen_days": 224,
            "tiers": ["1k", "10k", "25k", "100k"],
            "read_days_92_122": False,
        }
        (ROOT / spec_rel).write_text(json.dumps(spec, indent=2) + "\n",
                                     encoding="utf-8")
        cmd = ["python", "race_hot_coin.py",
               "--spec", spec_rel, "--out", out_rel]
        hot_shards.append({
            "shard": shard,
            "runner": "race_hot_coin",
            "version": version,
            "tier": "all",
            "group": version,
            "window": "back_unseen",
            "filter": flt,
            "spec": spec_rel,
            "out": out_rel,
            "cmd": cmd,
        })
    job["shards"] = existing + hot_shards
    merge = dict(job.get("merge") or {})
    merge["race_hot_coin"] = "hot_coin_results.jsonl"
    job["merge"] = merge
    job["hot_coin_test"] = {
        "added_at": datetime.now(timezone.utc).isoformat(),
        "versions": len(VERSIONS),
        "unseen_window": "back tape 2026-01-01..2026-08-12, 224 start days",
        "read_days_92_122": False,
        "rule": "same exits, stops, costs and tiers; only coin pushes filtered",
    }
    tmp = JOB_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, JOB_PATH)
    print(f"job_id={job_id} shards={len(job['shards'])} "
          f"hot_shards={len(hot_shards)} first={hot_shards[0]['shard']} "
          f"last={hot_shards[-1]['shard']}")
    for s in hot_shards:
        print(s["shard"], s["version"], s["runner"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
