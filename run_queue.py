"""Run a queue of twin arms and append one scoreboard row per arm.

Each arm runs the frozen twin through the shard runner with explicit
--exit-mode, --arm, --entry and --learners flags. The result JSON is read
back and one row per arm is appended to scoreboard.md:

  arm, exit mode, entry, tier, learners on/off, learners_close_runs,
  contests, passes, pass rate, median days to pass, net $/trade, total net,
  floor hits, worst trade, commit, date

Paper only. No live order, no live trade, no live state write.

Example:
  TWIN_WORKERS=12 python run_queue.py \
      --arms off,market,coin,liquidity,combo \
      --tier 1k --exit-mode A --entry push --learners on
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TWIN = HERE / "paper_twin_2026_12_29.py"
SHARD = HERE / "paper_twin_2026_12_29_shard_runner.py"
ARMS = ("off", "market", "coin", "liquidity", "combo")
COLUMNS = (
    "arm", "exit mode", "entry", "tier", "learners", "learners_close_runs",
    "contests", "passes", "pass rate %", "median days to pass",
    "net $/trade", "total net $", "floor hits", "worst trade $",
    "commit", "date",
)
try:
    import scout_paths
    _SB = Path(scout_paths.sandbox_dir())
except Exception:
    _SB = HERE
DEFAULT_OUT_DIR = _SB / "twin_queue"


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=str(HERE),
            text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _fmt(v, nd=4, sign=False):
    if v is None:
        return "MISSING"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return f"{v:+d}" if sign else f"{v:,}"
    if isinstance(v, float):
        return f"{v:+.{nd}f}" if sign else f"{v:.{nd}f}"
    return str(v)


def _read_row(doc: dict, arm: str, exit_mode: str, entry: str, tier: str,
              learners: str, commit: str, date: str) -> dict:
    ts = (doc.get("tier_summaries") or {}).get(tier) or {}
    counters = (doc.get("tier_counters") or {}).get(tier) or {}
    lcr = doc.get("learners_close_runs")
    if lcr is None:
        lcr = ts.get("learners_close_runs")
    if lcr is None:
        lcr = counters.get("learners_close_runs", 0)
    worst = ts.get("worst_trade_usd")
    if worst is None and counters.get("worst_trade_cents") is not None:
        worst = round(float(counters.get("worst_trade_cents")) / 100.0, 2)
    return {
        "arm": arm,
        "exit mode": exit_mode,
        "entry": entry,
        "tier": tier,
        "learners": learners,
        "learners_close_runs": int(lcr or 0),
        "contests": ts.get("starts_total"),
        "passes": ts.get("passes_total"),
        "pass rate %": ts.get("pass_rate_all_starts_pct"),
        "median days to pass": ts.get("median_days_to_pass_median"),
        "net $/trade": ts.get("net_dollars_per_trade"),
        "total net $": ts.get("net_dollars_realized"),
        "floor hits": ts.get("floor_hits_total"),
        "worst trade $": worst,
        "commit": commit,
        "date": date,
    }


def _append_scoreboard(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    need_header = (not path.exists()) or path.stat().st_size == 0
    if not need_header:
        try:
            text = path.read_text(encoding="utf-8")
            need_header = "| arm |" not in text
        except OSError:
            need_header = True
    lines = []
    if need_header:
        lines.append("# Twin scoreboard")
        lines.append("")
        lines.append("| " + " | ".join(COLUMNS) + " |")
        lines.append("|" + "|".join(["---"] * len(COLUMNS)) + "|")
    vals = [
        row.get("arm"), row.get("exit mode"), row.get("entry"),
        row.get("tier"), row.get("learners"),
        _fmt(row.get("learners_close_runs")),
        _fmt(row.get("contests")), _fmt(row.get("passes")),
        _fmt(row.get("pass rate %"), 4),
        _fmt(row.get("median days to pass"), 2),
        _fmt(row.get("net $/trade"), 4, sign=True),
        _fmt(row.get("total net $"), 2, sign=True),
        _fmt(row.get("floor hits")),
        _fmt(row.get("worst trade $"), 2, sign=True),
        row.get("commit"), row.get("date"),
    ]
    lines.append("| " + " | ".join("" if v is None else str(v) for v in vals) + " |")
    prefix = ""
    if not need_header:
        try:
            old = path.read_text(encoding="utf-8")
            prefix = "" if old.endswith("\n") else "\n"
        except OSError:
            prefix = ""
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(prefix + "\n".join(lines) + "\n")


def _run_one(arm: str, args, out_dir: Path, commit: str, date: str) -> dict:
    tag = f"{arm}_{args.exit_mode}_{args.entry}_{args.learners}_{args.tier}"
    out_json = out_dir / f"queue_{tag}.json"
    log_path = out_dir / f"queue_{tag}.log"
    cmd = [
        sys.executable, "-X", "utf8", str(SHARD), "--run",
        "--tiers", args.tier,
        "--max-mult", str(args.max_mult),
        "--exit-mode", args.exit_mode,
        "--arm", arm,
        "--entry", args.entry,
        "--learners", args.learners,
        "--out-json", str(out_json),
    ]
    if args.paths:
        cmd += ["--paths", args.paths]
    if args.start_days:
        cmd += ["--start-days", args.start_days]
    env = dict(os.environ)
    if args.workers:
        env["TWIN_WORKERS"] = str(args.workers)
    out_dir.mkdir(parents=True, exist_ok=True)
    print("queue arm", arm, "->", out_json, flush=True)
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write("START %s\n%s\n" % (date, " ".join(cmd)))
        fh.flush()
        rc = subprocess.call(cmd, env=env, cwd=str(HERE),
                             stdout=fh, stderr=subprocess.STDOUT)
        fh.write("EXIT %s\n" % rc)
    if rc != 0 or not out_json.exists():
        print("queue arm", arm, "FAILED rc", rc, "log", log_path, flush=True)
        return {
            "arm": arm, "exit mode": args.exit_mode, "entry": args.entry,
            "tier": args.tier, "learners": args.learners,
            "learners_close_runs": "FAILED", "contests": "FAILED",
            "passes": "FAILED", "pass rate %": "FAILED",
            "median days to pass": "FAILED", "net $/trade": "FAILED",
            "total net $": "FAILED", "floor hits": "FAILED",
            "worst trade $": "FAILED", "commit": commit, "date": date,
        }
    doc = json.loads(out_json.read_text(encoding="utf-8"))
    row = _read_row(doc, arm, args.exit_mode, args.entry, args.tier,
                    args.learners, commit, date)
    print("queue arm", arm, "row", json.dumps(row), flush=True)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="off,market,coin,liquidity,combo",
                    help="comma list of arms: off,market,coin,liquidity,combo")
    ap.add_argument("--exit-mode", default="A",
                    choices=["A", "B", "C", "D", "E", "H"])
    ap.add_argument("--entry", default="push", choices=["push", "popup"])
    ap.add_argument("--learners", default="on", choices=["on", "off"])
    ap.add_argument("--tier", default="1k", help="one tier, e.g. 1k")
    ap.add_argument("--paths", default=None,
                    help="comma list of path seeds passed to the shard runner")
    ap.add_argument("--start-days", default=None,
                    help="comma list of start-day indexes for a short smoke run")
    ap.add_argument("--max-mult", type=int, default=8)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--scoreboard", default=str(HERE / "scoreboard.md"))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    args = ap.parse_args()
    arms = [x.strip().lower() for x in args.arms.split(",") if x.strip()]
    bad = [a for a in arms if a not in ARMS]
    if bad or not arms:
        print("REFUSED: bad arms:", bad or args.arms, file=sys.stderr)
        return 2
    if "," in str(args.tier):
        print("REFUSED: one tier per queue row", file=sys.stderr)
        return 2
    out_dir = Path(args.out_dir)
    scoreboard = Path(args.scoreboard)
    commit = _git_commit()
    date = _now()
    rows = []
    failed = False
    for arm in arms:
        row = _run_one(arm, args, out_dir, commit, date)
        _append_scoreboard(scoreboard, row)
        rows.append(row)
        if row.get("contests") == "FAILED":
            failed = True
    print("queue done", len(rows), "arms; scoreboard", scoreboard, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
