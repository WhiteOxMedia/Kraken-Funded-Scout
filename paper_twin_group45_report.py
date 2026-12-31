"""Group 4/5 before-and-after report for the real-fill twin (Dec 31, 2026).

Paper only. Reads the five variant JSON files written by
paper_twin_2026_12_29.py and writes one markdown report per tier plus a
funded-stage section. Every missing measurement is printed as missing.

Usage:
  python paper_twin_group45_report.py --runs-dir <dir> --out <report.md>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

VARIANT_ORDER = (
    ("baseline", "Baseline (polled stops, drift OFF, floor OFF)"),
    ("exchange_only", "Exchange stop only"),
    ("drift_only", "Drift guard only"),
    ("floor_only", "Small-profit exit floor only"),
    ("all_three", "All three"),
)
TIERS = ("1k", "10k", "25k", "100k")


def _fmt(v, nd=4, suffix=""):
    if v is None:
        return "missing"
    if isinstance(v, float):
        return f"{v:.{nd}f}{suffix}"
    return f"{v}{suffix}"


def _lag_text(ts):
    lag = ts.get("stop_lag") or {}
    if not lag or not lag.get("n"):
        return "missing"
    return (f"{_fmt(lag.get('median_min'), 1)} "
            f"(range {lag.get('min_min')}-{lag.get('max_min')}, n={lag.get('n')})")


def _load_variant_tier(runs_dir: Path, name: str, tier: str):
    """Load one tier from a full-run JSON or a per-tier JSON."""
    candidates = [runs_dir / f"{name}.json",
                  runs_dir / f"{name}_{tier}.json"]
    for p in candidates:
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        ts = (doc.get("tier_summaries") or {}).get(tier)
        if ts:
            return doc, ts
    return None, None


def build_report(runs_dir: Path):

    lines = []
    a = lines.append
    a("# Real-fill twin test: Groups 4 and 5 (2026-12-31)")
    a("")
    a("Paper only. No live orders, no phone pushes, no live state changes.")
    a("Every decision comes from the live Scout code.")
    a("")
    a("## What was tested")
    a("")
    a("- Twin: `paper_twin_2026_12_29.py`, exit mode A, cushion 0.4, max mult 8.")
    a("- Starts: 138 per path, paths 0 to 6 (966 start-path runs per tier, same seeds and paths as the existing twin report).")
    a("- Tiers: 1k, 10k, 25k, 100k.")
    a("- Entries: push, racer and champion fill at the real 1 minute bar close.")
    a("- Stop fills are never exact stop-price fills:")
    a("  - polled stops: breach-to-detection lag 5 to 18 minutes (measured six rows: five at 18, one at 5; median 18), then sell at the detection bar close.")
    a("  - exchange stop-market: near-zero trigger-to-fill lag, then 0.10% market slippage below the trigger (open on a gap through the stop).")
    a("- Drift guard: skip an entry when current price is more than 3.0% above the signal price.")
    a("- Small-profit exit floor: block a non-stop exit when profit is above 0 and below the round-trip cost (spot 0.3385%, contest 0%).")
    a("")
    a("## Results by tier (before baseline and each idea)")
    a("")
    a("| Tier | Variant | Stop fill | Starts | Passes | Pass rate % | Net $/trade | Stop-exit lag, median min | Skipped drift entries | Blocked small-profit exits | Floor hits (starts) |")
    a("|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|")
    for tier in TIERS:
        for name, label in VARIANT_ORDER:
            doc, ts = _load_variant_tier(runs_dir, name, tier)
            if not doc or not ts:
                a(f"| {tier} | {label} | missing | missing | missing | missing | missing | missing | missing | missing | missing |")
                continue
            a(f"| {tier} | {label} | {ts.get('stop_model') or doc.get('stop_model') or 'missing'} | "
              f"{_fmt(ts.get('starts_total'))} | {_fmt(ts.get('passes_total'))} | "
              f"{_fmt(ts.get('pass_rate_all_starts_pct'), 4)} | "
              f"{_fmt(ts.get('net_dollars_per_trade'), 4)} | {_lag_text(ts)} | "
              f"{_fmt(ts.get('drift_skipped_entries'))} | "
              f"{_fmt(ts.get('small_profit_exits_blocked'))} | "
              f"{_fmt(ts.get('floor_hits_total'))} |")
    a("")
    a("Notes:")
    a("- Pass rate is passes divided by all 966 starts (bootstrap-extended).")
    a("- Net $/trade is total realized dollars across push, racer and champion closes divided by all closed trades.")
    a("- Stop-exit lag is the minutes from stop breach to the fill decision. Exchange stop-market lag is 0 minutes by model.")
    a("- Floor hits count starts that ended at the 3% contest floor.")
    a("")
    a("## Funded stage")
    a("")
    funded_any = False
    for name, label in VARIANT_ORDER:
        for tier in TIERS:
            fp = runs_dir / f"funded_{name}_{tier}.json"
            if fp.exists():
                funded_any = True
                fd = json.loads(fp.read_text(encoding="utf-8"))
                sums = [r for r in (fd.get("funded_summaries") or []) if r.get("tier") == tier]
                if not sums:
                    a(f"- {label}, {tier}: missing funded summary")
                    continue
                fs = sums[0]
                a(f"- {label}, {tier}: accounts {fs.get('funded_accounts')}, "
                  f"mean paychecks/account {_fmt(fs.get('paychecks_per_funded_account_mean'), 3)}, "
                  f"loss-line hits {_fmt(fs.get('loss_line_hits'))}, "
                  f"unresolved {_fmt(fs.get('unresolved_at_tape_end'))}")
    if not funded_any:
        a("Missing. No funded-stage run is available for the five new real-fill variants.")
        a("Older Dec 30 funded files exist under `scout_sandbox/paper_twin_2026_12_30_funded_*_A.json`, "
          "but those used `no_racer_entries=True` and exact stop fills, so they do not match this test.")
    a("")
    a("## Context from Rocky (not measured on this machine)")
    a("")
    a("- The repaired 1k run on Rocky was reported as net +$6,480 over 966 starts, 181 passes, "
      "with the best paths passing in a median 45.5 to 51 days. That result file is not on this "
      "machine, so it is not included in the table above; it remains user-supplied context only.")
    a("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    text = build_report(Path(args.runs_dir))
    Path(args.out).write_text(text, encoding="utf-8")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
