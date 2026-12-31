"""Run the hold-winner contest arm (exit mode H) on the true-twin 1k twin.

Paper only. No live orders, no live state writes, no phone pushes.

Arm rule (Anthony's idea):
  - Enter exactly like live (same true-twin entries, sizing, guards, 1k rules).
  - No stop loss that sells at a loss. No hold clock and no trend sell.
  - Hold until a bar close is strictly above entry + 0.40% round-trip cost,
    then close at that bar close (exit mode H).
  - The contest death line still applies: account equity at or below $970
    ($1,000 - 3%) ends the attempt.
  - Long only; bearish setup is treated as sell / no-entry only.

Starts: same 966 start-path runs as the baseline row: 138 starts per path,
paths 0,1,2,3,4,5,6. Tier 1k, cushion 0.4, max mult 8, live entries.

Run from the repo root on a worker with enough RAM (Rocky or Rambo), never
on Rainforest while it is low on memory:

  TWIN_WORKERS=12 python run_hold_winner_arm_2026_12_31.py

Output goes to the shared sandbox by default:
  <scout sandbox>/hold_winner_runs/hold_winner_1k.json
  <scout sandbox>/hold_winner_runs/hold_winner_1k.log
  <scout sandbox>/hold_winner_runs/HOLD_WINNER_1K_REPORT.md
Override with HOLD_OUT_DIR or --out-dir. Use --with-baseline to also run the
baseline live setting (exit mode A) on the same starts for a fresh row; if no
measured baseline file exists, the report prints the user-supplied Rocky
baseline row as context, clearly marked as not measured on this machine.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TWIN = HERE / "paper_twin_2026_12_29.py"
try:
    import scout_paths
    _SB = Path(scout_paths.sandbox_dir())
except Exception:
    _SB = HERE

DEFAULT_PATHS = "0,1,2,3,4,5,6"
_SHARED_SB = Path(r"C:/Users/birds/Workspace/scout_sandbox")
_DEFAULT_SB = _SHARED_SB if _SHARED_SB.exists() else _SB
DEFAULT_OUT_DIR = Path(os.environ.get("HOLD_OUT_DIR") or str(_DEFAULT_SB / "hold_winner_runs"))
DEFAULT_WORKERS = os.environ.get("TWIN_WORKERS", "8")

# Baseline row supplied by the user from the repaired 1k run on Rocky.
# It is context only; no result file for it is on Rainforest.
SUPPLIED_BASELINE = {
    "label": "Baseline live setting (exit A)",
    "source": "user-supplied Rocky repaired 1k context; result file not on Rainforest",
    "starts": 966,
    "passes": 181,
    "pass_rate_pct": 18.74,
    "median_days": 51.08,
    "trades": 24271,
    "net_per_trade": 0.267,
    "net_dollars": 6480.32,
}


def _run_twin(exit_mode: str, out_json: Path, log_path: Path,
              paths: str, workers: str) -> int:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({
        "TWIN_MAX_MULT": "8",
        "TWIN_WORKERS": str(workers),
        "TWIN_EXIT_MODE": exit_mode,
    })
    cmd = [
        sys.executable, "-X", "utf8", str(TWIN),
        "--run", "--one-tier", "1k",
        "--paths", paths,
        "--exit-mode", exit_mode,
        "--max-mult", "8",
        "--out-json", str(out_json),
    ]
    print("run", exit_mode, "->", out_json, flush=True)
    print("cmd", " ".join(cmd), flush=True)
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write("START exit_mode=%s %s\n" % (exit_mode, cmd))
        fh.flush()
        rc = subprocess.call(cmd, env=env, stdout=fh, stderr=subprocess.STDOUT)
        fh.write("EXIT %s\n" % rc)
    print("exit", exit_mode, rc, "log", log_path, flush=True)
    return int(rc)


def _fmt(v, nd=4, sign=False):
    if v is None:
        return "MISSING"
    if isinstance(v, float):
        return f"{v:+.{nd}f}" if sign else f"{v:.{nd}f}"
    if isinstance(v, int):
        return f"{v:+d}" if sign else f"{v:,}"
    return str(v)


def _measured_row(doc: dict, label: str) -> dict:
    ts = (doc.get("tier_summaries") or {}).get("1k") or {}
    counters = (doc.get("tier_counters") or {}).get("1k") or {}
    closed = ts.get("total_closed_trades")
    if closed is None:
        closed = counters.get("trades")
    net_dollars = ts.get("net_dollars_realized")
    if net_dollars is None:
        net_dollars = sum(int(counters.get(f"realized_cents_{s}", 0))
                          for s in ("push", "racer", "champion")) / 100.0
    net_per_trade = ts.get("net_dollars_per_trade")
    if net_per_trade is None and closed:
        net_per_trade = net_dollars / float(closed)
    worst_trade = ts.get("worst_trade_usd")
    if worst_trade is None and counters.get("worst_trade_cents") is not None:
        worst_trade = round(float(counters.get("worst_trade_cents")) / 100.0, 2)
    return {
        "label": label,
        "source": "measured by this run",
        "starts": ts.get("starts_total"),
        "passes": ts.get("passes_total"),
        "pass_rate_pct": ts.get("pass_rate_all_starts_pct"),
        "median_days": ts.get("median_days_to_pass_median"),
        "trades": closed,
        "net_per_trade": net_per_trade,
        "net_dollars": net_dollars,
        "floor_hits": ts.get("floor_hits_total"),
        "worst_trade": worst_trade,
        "unresolved": ts.get("unresolved_total"),
        "exits": {k: int(v) for k, v in counters.items()
                  if str(k).startswith("exits_") or k in ("stops", "floor_hits", "passes")},
        "created_at_utc": doc.get("created_at_utc"),
        "exit_mode": doc.get("exit_mode"),
        "paths": doc.get("paths_run"),
        "start_days": len(doc.get("start_days_run") or []),
        "zero_bars_skipped_total": ((doc.get("summary") or {}).get("zero_bar_repair") or {}).get("total_bars"),
    }


def build_report(out_dir: Path, hold_json: Path, baseline_json: Path,
                 paths: str) -> Path:
    hold_doc = json.loads(hold_json.read_text(encoding="utf-8")) if hold_json.exists() else None
    base_doc = json.loads(baseline_json.read_text(encoding="utf-8")) if baseline_json.exists() else None
    rows = []
    if base_doc:
        rows.append(_measured_row(base_doc, "Baseline live setting (exit A)"))
    else:
        rows.append(dict(SUPPLIED_BASELINE))
    if hold_doc:
        rows.append(_measured_row(hold_doc, "Hold-winner (exit H)"))
    else:
        rows.append({"label": "Hold-winner (exit H)", "source": "MISSING: run did not finish"})

    lines = [
        "# Hold-winner contest arm at 1k (exit mode H)",
        "",
        "Paper only. Same true-twin 1k rules, starts, entries, sizing and guards as live.",
        "No live order, no live state, no phone push.",
        "",
        "## Rule",
        "",
        "- Long only. Bearish setup is sell / no-entry only.",
        "- No stop loss that sells at a loss, no hold clock, no trend sell.",
        "- Close on the first bar close strictly above entry x 1.004 (entry plus 0.40% round-trip cost); fill at that bar close.",
        "- Contest death line stays: equity at or below $970 ends the attempt.",
        "- Everything else stays live: entries, sizing, guards, learner chain, live cost table (mean 0.3385% RT, no contest fee).",
        "",
        "## Setup",
        "",
        f"- Tier: 1k ($1,000 start, target +12% = $1,120, floor -3% = $970).",
        f"- Starts: 138 starts x 7 paths = 966 start-path runs; paths {paths}.",
        "- Cushion 0.4, max mult 8, normal bootstrap paths.",
        f"- Hold JSON: `{hold_json}`",
        f"- Baseline JSON: `{baseline_json}` (measured if present, else supplied row).",
        "",
        "## Result table",
        "",
        "| Arm | Starts | Passes | Pass rate % | Median days to pass | Closed trades | Net $/trade | Net $ | Floor hits | Worst trade $ | Unresolved | Source |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r.get('label')} | {_fmt(r.get('starts'))} | {_fmt(r.get('passes'))} | "
            f"{_fmt(r.get('pass_rate_pct'), 4)} | {_fmt(r.get('median_days'), 2)} | "
            f"{_fmt(r.get('trades'))} | {_fmt(r.get('net_per_trade'), 4, sign=True)} | "
            f"{_fmt(r.get('net_dollars'), 2, sign=True)} | {_fmt(r.get('floor_hits'))} | "
            f"{_fmt(r.get('worst_trade'), 2, sign=True)} | "
            f"{_fmt(r.get('unresolved'))} | {r.get('source')} |"
        )
    lines += [
        "",
        "## Hold arm exit counts",
        "",
    ]
    hrow = rows[-1] if hold_doc else None
    if hrow and hrow.get("exits"):
        for k, v in sorted(hrow["exits"].items()):
            lines.append(f"- {k}: {v}")
    else:
        lines.append("- MISSING: hold run did not finish; no counts.")
    lines += [
        "",
        "## Notes",
        "",
        "- Baseline row values (181/966, 18.74%, median 51.08 days, 24,271 trades, +$0.267/trade, +$6,480.32) are user-supplied Rocky context when no local baseline JSON exists.",
        "- Net $/trade uses the twin's realized cents across push, racer and champion closes divided by all closed trades.",
        "- Pass rate is passes divided by all 966 starts (bootstrap-extended).",
        "- The hold arm's only loss exit is the contest $970 death line; every other close is a green close above entry plus cost.",
        "",
    ]
    rp = out_dir / "HOLD_WINNER_1K_REPORT.md"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print("wrote", rp, flush=True)
    return rp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    ap.add_argument("--paths", default=DEFAULT_PATHS)
    ap.add_argument("--workers", default=DEFAULT_WORKERS)
    ap.add_argument("--with-baseline", action="store_true",
                    help="also run exit mode A baseline on the same starts (if JSON missing)")
    ap.add_argument("--report-only", action="store_true",
                    help="do not launch the twin; only rebuild the report from existing JSON")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hold_json = out_dir / "hold_winner_1k.json"
    hold_log = out_dir / "hold_winner_1k.log"
    base_json = out_dir / "baseline_live_1k.json"
    base_log = out_dir / "baseline_live_1k.log"

    if not args.report_only:
        if args.with_baseline and not base_json.exists():
            rc = _run_twin("A", base_json, base_log, args.paths, args.workers)
            if rc != 0:
                print("baseline run failed; continuing to hold arm", flush=True)
        rc = _run_twin("H", hold_json, hold_log, args.paths, args.workers)
        if rc != 0:
            print("hold arm run failed with exit", rc, flush=True)
    build_report(out_dir, hold_json, base_json, args.paths)
    return 0 if hold_json.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
