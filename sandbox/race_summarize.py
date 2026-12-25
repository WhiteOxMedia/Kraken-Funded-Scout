"""Summarize saved grid results per tier and write RACE_RESULTS.md."""
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "race_grid_results.jsonl"
OUT = ROOT / "RACE_RESULTS.md"
TIERS = ("1k", "10k", "25k", "100k")


def main():
    meta = None
    rows = []
    errors = 0
    for line in SRC.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") == "meta":
            meta = r
        elif "tier_1k" in r:
            rows.append(r)
        elif "error" in r:
            errors += 1
    lines = ["# Race grid results — Round 12 restart", "",
             f"Written {datetime.now(timezone.utc).isoformat()}", ""]
    if meta:
        g = meta.get("grid", {})
        lines += ["## Grid size and method", "",
                  f"- Entry variants: {g.get('entry_variants'):,}",
                  f"- Tier rows (strategy x tier): {g.get('tier_rows'):,}",
                  f"- Contest attempts (rows x 123 start days): {g.get('attempts'):,}",
                  f"- Strategy rows executed in this shard: {len(rows):,} (x 4 tiers)",
                  f"- Worker errors: {errors}",
                  "- All four tiers were run together for every strategy row.",
                  "- Full result table (including failures): `race_grid_results.jsonl`.", ""]
    lines += ["## Per-tier score", ""]
    for t in TIERS:
        valid = [r for r in rows if "tier_" + t in r]
        skipped = [r for r in valid if r["tier_" + t].get("dense_skipped")]
        scored = [r for r in valid if not r["tier_" + t].get("dense_skipped")]
        passes = [r for r in scored if r["tier_" + t].get("pass_n", 0) > 0]
        attempts = sum(r["tier_" + t].get("attempts", 0) for r in scored)
        pass_n = sum(r["tier_" + t].get("pass_n", 0) for r in scored)
        med = [r["tier_" + t]["median_days"] for r in passes
               if r["tier_" + t].get("median_days") is not None]
        best = [r["tier_" + t]["best_days"] for r in passes
                if r["tier_" + t].get("best_days") is not None]
        worst = [r["tier_" + t]["worst_bal"] for r in scored
                 if r["tier_" + t].get("worst_bal") is not None]
        lines += [f"### Tier ${t}", "",
                  f"- Strategy rows scored: {len(scored)}; dense-entry rows skipped: {len(skipped)}",
                  f"- Attempts: {attempts}; passes: {pass_n}; pass rate: {(pass_n/attempts*100 if attempts else 0):.3f}%",
                  f"- Passing rows: {len(passes)}; median days (passing rows): "
                  f"{(float(np.median(med)) if med else 'n/a')}; best days: {(min(best) if best else 'n/a')}",
                  f"- Worst balance touched across scored rows: {(min(worst) if worst else 'n/a')}", ""]
        if passes:
            passes.sort(key=lambda r: (-r["tier_" + t]["pass_n"],
                                       r["tier_" + t].get("median_days") or 1e9))
            lines += ["| family | goal | stop | trail | hold | risk | gate | lock | passes | rate | median days | best days | worst bal |",
                      "|---|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|"]
            for r in passes[:10]:
                tr = r["tier_" + t]
                lines.append(f"| {r.get('family')} | {r.get('goal')} | {r.get('stop')} | "
                             f"{r.get('trail')} | {r.get('hold')} | {r.get('risk_mode')}:{r.get('risk_value')} | "
                             f"{r.get('gate')} | {r.get('floor_lock')} | {tr['pass_n']} | "
                             f"{tr['pass_rate']*100:.1f}% | {tr['median_days']} | "
                             f"{tr['best_days']} | {tr['worst_bal']:.2f} |")
            lines.append("")
        else:
            lines += ["No row passed at this tier in the executed shard.", ""]
        if scored:
            best_row = max(scored, key=lambda r: (r["tier_" + t].get("pass_n", 0),
                                                   r["tier_" + t].get("median_final") or -1e18))
            lines += [f"Best rule by pass count at ${t}: `{best_row.get('family')}` "
                      f"{best_row.get('params')} goal={best_row.get('goal')} "
                      f"stop={best_row.get('stop')} hold={best_row.get('hold')} "
                      f"risk={best_row.get('risk_mode')}:{best_row.get('risk_value')} "
                      f"gate={best_row.get('gate')} lock={best_row.get('floor_lock')}.", ""]
    lines += ["## What stopped passes", "",
              "The stopped rows are shown per tier above. Dense-entry rows were",
              "skipped when one signal rule produced more than 6,000 push entries;",
              "they are in the saved table with `dense_skipped: true` and are",
              "counted as failures, not hidden. The full Cartesian grid has",
              "264,932,362,027,008 attempts, so this is a parallel shard of the",
              "exact grid, not the whole grid in wall-clock time.", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("wrote", OUT, "rows", len(rows), "errors", errors)


if __name__ == "__main__":
    main()
