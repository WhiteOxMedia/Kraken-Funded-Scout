"""Portable sweep worker for Scout job files.

Run the same job file on any computer:
  python sweep_worker.py --job-file sweep_job.json --list
  python sweep_worker.py --job-file sweep_job.json --claim --runner race_contest
  python sweep_worker.py --job-file sweep_job.json --shard 3 --workers 14
"""
import argparse
import json
import os
import platform
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

RUNNERS = {
    "race_grid": "race_grid_run.py",
    "race_push": "race_push.py",
    "race_split_tune": "race_split_tune.py",
    "race_contest": "race_unseen_offsets.py",
    "race_hot_coin": "race_hot_coin.py",
    "race_cherry_picker": "race_cherry_picker.py",
    "race_cherry_picker_v2": "race_cherry_picker_v2.py",
    "race_exit_sweep": "race_exit_sweep.py",
    "calibration_scan": "calibration_scan.py",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def claim_dir(job, base):
    cd = base / job.get("claim_dir", "sweep_claims")
    cd.mkdir(parents=True, exist_ok=True)
    return cd


def claim_path(job, base, shard):
    cd = claim_dir(job, base)
    return cd / f"{job['job_id']}__shard_{int(shard)}.json"


def claim_files(job, base, shard):
    """All files that name this job and shard.

    OneDrive conflict copies add a suffix before .json, for example
    `job__shard_3-worker-b.json` or `job__shard_3-worker-b-2.json`.
    Any one of them means the shard is owned.
    """
    cd = claim_dir(job, base)
    stem = f"{job['job_id']}__shard_{int(shard)}"
    found = []
    for pat in (f"{stem}.json", f"{stem}-*.json", f"{stem}.json-*"):
        for p in cd.glob(pat):
            if p.name.endswith(".tmp") or p.name.endswith(".merge.lock"):
                continue
            if p not in found:
                found.append(p)
    found.sort(key=lambda p: (p.name != f"{stem}.json", p.name))
    return found


def read_claim(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_claim(path, doc):
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def atomic_claim(path, doc, guards=None):
    """Create one claim file exclusively.

    guards lists other claim files (including OneDrive conflict copies) that
    must not exist. The O_EXCL create is atomic on one machine; the guards
    stop a worker from taking a shard that another computer owns when sync
    renamed its claim to a `-worker-b` copy.
    """
    for g in guards or []:
        try:
            if Path(g).exists():
                return False
        except OSError:
            return False
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, indent=2))
    return True


def load_job(path):
    p = Path(path)
    base = p.resolve().parent
    job = json.loads(p.read_text(encoding="utf-8"))
    if job.get("format") != "scout_sweep_job_v1":
        raise SystemExit(f"unsupported job format: {job.get('format')}")
    if "job_id" not in job or "shards" not in job:
        raise SystemExit("job file needs job_id and shards")
    seen = set()
    for s in job["shards"]:
        if "shard" not in s:
            raise SystemExit(f"shard missing shard: {s}")
        if int(s["shard"]) in seen:
            raise SystemExit(f"duplicate shard number: {s['shard']}")
        seen.add(int(s["shard"]))
        if s.get("cmd"):
            if not isinstance(s["cmd"], list) or not s["cmd"]:
                raise SystemExit(f"shard cmd must be a non-empty list: {s}")
        runner = s.get("runner")
        if runner not in RUNNERS:
            raise SystemExit(f"unknown runner: {runner}")
        if s.get("cmd"):
            continue
        if runner == "race_contest":
            for k in ("tier", "starts"):
                if k not in s:
                    raise SystemExit(f"contest shard missing {k}: {s}")
        else:
            for k in ("offset", "rows"):
                if k not in s:
                    raise SystemExit(f"shard missing {k}: {s}")
    return job, base


def shard_status(job, base, shard):
    p = claim_path(job, base, shard["shard"])
    files = claim_files(job, base, shard["shard"])
    if not files:
        return "free", p, None
    claims = [(q, read_claim(q)) for q in files]
    statuses = [str(c.get("status") or "running") for _, c in claims]
    if "running" in statuses:
        st = "running"
    elif "done" in statuses:
        st = "done"
    elif "failed" in statuses:
        st = "failed"
    else:
        st = statuses[0]
    canonical = next((x for x in claims if x[0] == p), claims[0])
    c = dict(canonical[1])
    c["status"] = st
    if len(files) > 1:
        c["conflict_files"] = [q.name for q in files]
        c["conflict"] = True
    return st, canonical[0], c


def list_shards(job, base):
    for s in job["shards"]:
        st, p, c = shard_status(job, base, s)
        extra = ""
        if c:
            extra = f" worker={c.get('worker_id')} rc={c.get('rc')}"
            if c.get("conflict"):
                extra += f" conflict={len(c.get('conflict_files') or [])}"
        if s.get("cmd"):
            label = (f"tier={s.get('tier', '?'):<4} group={s.get('group', '?'):<7} "
                     f"window={s.get('window', '?'):<11}")
            print(f"shard {int(s['shard']):>4} runner={s['runner']:<14} "
                  f"{label} status={st}{extra}")
        elif s["runner"] == "race_contest":
            starts = s.get("starts") or []
            span = f"{starts[0]}-{starts[-1]}" if starts else "?"
            print(f"shard {int(s['shard']):>4} runner={s['runner']:<14} "
                  f"tier={s.get('tier'):<4} starts={span:<7} "
                  f"coin={s.get('coin_rule', 'learned_leader'):<14} status={st}{extra}")
        else:
            print(f"shard {int(s['shard']):>4} runner={s['runner']:<14} "
                  f"offset={s['offset']:<6} rows={s['rows']:<4} status={st}{extra}")


def choose_claim(job, base, runner=None):
    for s in job["shards"]:
        if runner and s["runner"] != runner:
            continue
        st, p, c = shard_status(job, base, s)
        if st == "free":
            return s
    return None


def build_cmd(job, base, shard, workers, write_spec=True):
    runner = shard["runner"]
    out_dir = base / job.get("out_dir", "sweep_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    if shard.get("cmd"):
        cmd = [str(x) for x in shard["cmd"]]
        if cmd and cmd[0] in ("python", "python3", "py"):
            cmd[0] = sys.executable
        out_value = shard.get("out")
        if not out_value and "--out" in cmd:
            i = cmd.index("--out")
            if i + 1 < len(cmd):
                out_value = cmd[i + 1]
        out = Path(out_value) if out_value else (out_dir / f"{job['job_id']}__shard_{int(shard['shard'])}.out")
        if not out.is_absolute():
            out = base / out
        return cmd, out
    if runner == "race_contest":
        out = out_dir / f"{job['job_id']}__shard_{int(shard['shard'])}__{runner}.json"
        spec_path = out.with_suffix(".spec.json")
        rule = shard.get("coin_rule", "learned_leader")
        mode = shard.get("mode") or {
            "learned_leader": "leader",
            "recent_leader": "recent",
            "random": "random",
            "all_coins": "all",
        }.get(rule, "leader")
        spec = {
            "job_id": job["job_id"], "shard": shard["shard"],
            "setting": shard.get("setting") or job.get("setting"),
            "tier": shard["tier"], "starts": shard["starts"],
            "window_days": int(shard.get("window_days", 0)),
            "mode": mode, "coin_rule": rule,
            "recent_days": int(shard.get("recent_days", 14)),
            "seed": int(shard.get("seed", 0)), "out": str(out),
        }
        if write_spec:
            spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        cmd = [sys.executable, str(base / RUNNERS[runner]),
               "--spec", str(spec_path), "--out", str(out),
               "--workers", str(workers)]
    elif runner == "race_split_tune":
        out = out_dir / f"{job['job_id']}__shard_{int(shard['shard'])}__{runner}.json"
        cmd = [sys.executable, str(base / RUNNERS[runner]),
               "--mode", shard.get("mode", "cycle"),
               "--workers", str(workers), "--out", str(out)]
    else:
        out = out_dir / f"{job['job_id']}__shard_{int(shard['shard'])}__{runner}.jsonl"
        script = base / RUNNERS[runner]
        cmd = [sys.executable, str(script),
               "--rows", str(shard["rows"]),
               "--offset", str(shard["offset"]),
               "--workers", str(workers),
               "--out", str(out)]
        if runner == "race_grid":
            cmd += ["--seed", str(shard.get("seed", 0))]
    return cmd, out


def merge_output(job, base, runner, out):
    merge = (job.get("merge") or {}).get(runner)
    if not merge or not out.exists():
        return None
    target = base / merge
    target.parent.mkdir(parents=True, exist_ok=True)
    lock = target.with_name(target.name + ".merge.lock")
    deadline = time.time() + 120
    got = False
    while time.time() < deadline:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            got = True
            break
        except FileExistsError:
            time.sleep(0.2)
    if not got:
        raise RuntimeError(f"merge lock timeout: {lock}")
    try:
        if runner in ("race_cherry_picker", "race_cherry_picker_v2"):
            # JSON-line results keyed by version: replace an old row on rerun
            # so merged results never contain doubled rows or miss the latest.
            new_doc = json.loads(out.read_text(encoding="utf-8"))
            ver = new_doc.get("version")
            fmt = new_doc.get("format")
            kept = []
            if target.exists():
                for line in target.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        old = json.loads(line)
                    except Exception:
                        kept.append(line)
                        continue
                    if old.get("format") == fmt and old.get("version") == ver:
                        continue
                    kept.append(line)
            kept.append(json.dumps(new_doc, separators=(",", ":")))
            tmp_target = target.with_name(target.name + ".tmp")
            tmp_target.write_text("\n".join(kept) + "\n", encoding="utf-8")
            os.replace(tmp_target, target)
        else:
            if runner == "race_contest":
                doc = json.loads(out.read_text(encoding="utf-8"))
                data = json.dumps(doc, separators=(",", ":")) + "\n"
            else:
                data = out.read_text(encoding="utf-8")
                if data and not data.endswith("\n"):
                    data += "\n"
            with target.open("a", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
    finally:
        try:
            lock.unlink()
        except OSError:
            pass
    return str(target)


def run_shard(job, base, shard, workers, worker_id, force_claim=False):
    num = int(shard["shard"])
    p = claim_path(job, base, num)
    files = claim_files(job, base, num)
    variant_files = [q for q in files if q != p]
    existing = read_claim(p) if p.exists() else {}
    if variant_files and not force_claim:
        names = ", ".join(q.name for q in variant_files[:4])
        print(f"shard {num} is owned by another claim file ({names}); not running",
              flush=True)
        return 2
    if p.exists() and not force_claim:
        st = existing.get("status")
        if st in ("running", "done"):
            print(f"shard {num} already {st}; not running", flush=True)
            return 2
        if st != "failed":
            print(f"shard {num} already claimed ({st}); not running", flush=True)
            return 2
        try:
            p.unlink()
        except OSError:
            pass
    if force_claim:
        for q in files:
            try:
                q.unlink()
            except OSError:
                pass
    claim = {
        "job_id": job["job_id"], "shard": num,
        "runner": shard["runner"], "offset": shard.get("offset"),
        "rows": shard.get("rows"), "tier": shard.get("tier"),
        "group": shard.get("group"), "window": shard.get("window"),
        "version": shard.get("version"),
        "starts": shard.get("starts"), "coin_rule": shard.get("coin_rule"),
        "cmd": shard.get("cmd"), "out": shard.get("out"),
        "worker_id": worker_id,
        "machine": socket.gethostname(), "platform": platform.platform(),
        "pid": os.getpid(), "status": "running", "started_at": now(),
    }
    guard_paths = [q for q in claim_files(job, base, num) if q != p]
    if not atomic_claim(p, claim, guards=guard_paths):
        print(f"shard {num} was claimed by another worker; not running", flush=True)
        return 2
    cmd, out = build_cmd(job, base, shard, workers)
    logs = base / job.get("out_dir", "sweep_out") / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"{job['job_id']}__shard_{num}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    print("run:", " ".join(cmd), flush=True)
    try:
        with log.open("w", encoding="utf-8") as lf:
            proc = subprocess.run(cmd, cwd=str(base), stdout=lf,
                                  stderr=subprocess.STDOUT, text=True, timeout=1800)
            rc = proc.returncode
    except Exception as e:
        rc = -1
        with log.open("a", encoding="utf-8") as lf:
            lf.write(f"\nworker error: {type(e).__name__}: {e}\n")
    elapsed = round(time.time() - t0, 2)
    merged = None
    merge_err = None
    if rc == 0 and shard["runner"] != "race_split_tune":
        try:
            merged = merge_output(job, base, shard["runner"], out)
        except Exception as e:
            merge_err = f"{type(e).__name__}: {e}"
    claim.update({
        "status": "done" if rc == 0 and not merge_err else "failed",
        "rc": rc, "elapsed_s": elapsed, "finished_at": now(),
        "out": str(out), "log": str(log), "merged_to": merged,
        "merge_error": merge_err,
    })
    write_claim(p, claim)
    print(json.dumps({k: claim.get(k) for k in
                      ("job_id", "shard", "runner", "tier", "group", "window",
                       "status", "rc", "elapsed_s", "out", "merged_to",
                       "worker_id")}), flush=True)
    return 0 if claim["status"] == "done" else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-file", required=True)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--claim", action="store_true")
    ap.add_argument("--runner", default=None)
    ap.add_argument("--shard", type=int, default=None)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--worker-id", default=socket.gethostname())
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    job, base = load_job(args.job_file)
    if args.list:
        list_shards(job, base)
        return 0
    shard = None
    if args.shard is not None:
        for s in job["shards"]:
            if int(s["shard"]) == int(args.shard):
                shard = s
                break
        if shard is None:
            raise SystemExit(f"shard {args.shard} not in job file")
    elif args.claim:
        shard = choose_claim(job, base, args.runner)
        if shard is None:
            print("no free shard", flush=True)
            return 3
    else:
        raise SystemExit("use --list, --claim, or --shard N")
    if args.dry_run:
        cmd, out = build_cmd(job, base, shard, args.workers, write_spec=False)
        print("shard:", json.dumps(shard))
        print("cmd:", " ".join(cmd))
        print("out:", out)
        return 0
    return run_shard(job, base, shard, args.workers, args.worker_id, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
