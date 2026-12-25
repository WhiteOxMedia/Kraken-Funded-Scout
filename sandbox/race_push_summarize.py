"""Summarize owner's push-breakout family results."""
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "race_push_memory_results.jsonl"
if not SRC.exists():
    SRC = ROOT / "race_push_results.jsonl"
OUT = ROOT / "RACE_PUSH_RESULTS.md"
TIERS = ("1k", "10k", "25k", "100k")


def main():
    meta = None; rows = []
    for line in SRC.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") == "meta":
            meta = r
        elif "tier_1k" in r:
            rows.append(r)
    lines = ["# owner's push-breakout family — results", "",
             f"Written {datetime.now(timezone.utc).isoformat()}", ""]
    if meta:
        g = meta["grid"]
        lines += ["## Family grid", "",
                  f"- Watch variants: {g['watch_variants']}; watch windows: {g['windows']}",
                  f"- Push thresholds: {g['pushes']}; stop offsets (spread units): {g['stop_offsets']}",
                  f"- Trails: {g['trails']}; failed cuts: {g['cuts']}; memory modes: {g.get('memory_modes', 2)}",
                  f"- Strategy rows: {g['strategy_rows']:,}; tier rows: {g['tier_rows']:,}; attempts: {g['attempts']:,}",
                  f"- Rows executed in this shard: {len(rows)} (x 4 tiers)",
                  "- Rule: watch first; no push = no trade, no fee. Entry and clock start at the push.",
                  "- Hard stop is tested in real-spread units around push price; trail moves up only; never closes voluntarily negative (gap fills and the spread at the push stop are reported).", ""]
    # Best row overall
    def pn(r):
        return sum(r.get(f"tier_{t}", {}).get("pass_n", 0) for t in TIERS)
    best = max(rows, key=pn) if rows else None
    lines += ["## Per tier", ""]
    for t in TIERS:
        valid = [r for r in rows if "tier_" + t in r]
        passes = [r for r in valid if r["tier_" + t]["pass_n"] > 0]
        attempts = sum(r["tier_" + t]["attempts"] for r in valid)
        pn_total = sum(r["tier_" + t]["pass_n"] for r in valid)
        med = [r["tier_" + t]["median_days"] for r in passes if r["tier_" + t].get("median_days") is not None]
        bestd = [r["tier_" + t]["best_days"] for r in passes if r["tier_" + t].get("best_days") is not None]
        worst = [r["tier_" + t]["worst_bal"] for r in valid if r["tier_" + t].get("worst_bal") is not None]
        lines += [f"### ${t}", "",
                  f"- Attempts: {attempts}; passes: {pn_total}; pass rate: {(pn_total/attempts*100 if attempts else 0):.3f}%",
                  f"- Passing rows: {len(passes)}; median days: {(float(np.median(med)) if med else 'n/a')}; best days: {(min(bestd) if bestd else 'n/a')}",
                  f"- Worst balance touched: {(min(worst) if worst else 'n/a')}", ""]
        if best:
            b = best["tier_" + t]
            lines += [f"Best row at ${t}: `{best['watch']}` {best['watch_params']} window={best['window']} "
                      f"push=${best['push_usd']} stop_offset={best['stop_offset']} spread "
                      f"trail={best['trail_kind']}:{best['trail_value']} cut=${best['cut_usd']} memory={best.get('memory_mode','off')}. "
                      f"Passes={b['pass_n']}, median={b['median_days']}, best={b['best_days']}, "
                      f"worst={b['worst_bal']}, trades={b['trades_full']}, small-loss stops={b['small_loss_stops']}, "
                      f"failed signals={b['failed_signals']}, mean net={b['mean_net']:.4f}, "
                      f"total net={b['total_net_tape']:.2f}, halves={b['first_half_net']:.2f}/{b['second_half_net']:.2f}, "
                      f"trend up={b['trends_up']}.", ""]
        mp = b.get("memory_plans", {}) or {}
        if mp:
            lines += ["Memory exit plans at this tier (best row): " +
                      "; ".join(f"{k}: n={v['trades']} mean=${v['mean_net']:.4f} total=${v['total_net']:.2f} small_peaks={v['small_peaks']}"
                                for k, v in mp.items()), ""]
    if best:
        b = best["tier_1k"]
        lines += ["## Failed signals per coin (best row, $1k)", "",
                  "| coin | failed | median min after signal | failing hours (count) |",
                  "|---|---:|---:|---|"]
        fbc = b.get("failed_by_coin", {})
        ftm = b.get("failed_timing", {})
        for c in sorted(fbc, key=lambda x: -fbc[x]):
            info = ftm.get(c, {})
            hrs = sorted(info.get("hours", {}).items(), key=lambda kv: -kv[1])
            lines.append(f"| {c} | {fbc[c]} | {info.get('median_minutes_after_signal', 'n/a')} | "
                         f"{', '.join(k + ':' + str(v) for k, v in hrs[:5])} |")
        lines += ["", f"Spread cost of a stop at the push price (mean coin): ${b.get('spread_cost_stop_at_push', 0):.4f} at $1k slot. "
                  "A stop at the push price pays the spread and closes slightly negative; the stop offset +1.0 spread unit is the net-zero stop.", ""]
        lines += ["## Running total check", "",
                  f"Best row full-tape net: ${b['total_net_tape']:.2f}; first half ${b['first_half_net']:.2f}; "
                  f"second half ${b['second_half_net']:.2f}; trends up: {b['trends_up']}.", ""]
        lines += ["## Cautious vs confident exits", "",
                  "Plan-level totals are in `memory_plans` on every row above. The best row's plan means are printed under its tier; a positive plan mean with more trades is the better exit. Memory changed " +
                  f"{b.get('memory_changed', 0)} trades on the best row.", ""]
    lines += ["## Per-coin loop changes", ""]
    cl = ROOT / "racer_coin_lessons.jsonl"
    if cl.exists():
        for line in cl.read_text(encoding="utf-8").splitlines()[-20:]:
            try:
                r = json.loads(line)
            except Exception:
                continue
            lines.append(f"- {r.get('coin')}: failed={r.get('failed_count')} hours={r.get('failed_hours')} "
                         f"median_min_after_signal={r.get('median_minutes_after_signal')}; changes={r.get('changes')}")
    else:
        lines.append("- No coin-timing lesson written yet.")
    lines += ["", "## What stopped passes", "",
              "Every executed row and its failures are in `race_push_results.jsonl`.",
              "The family grid is 17,853,696 attempts; this shard runs the exact grid sample.",
              "The stop at push price pays the spread. A trail must earn more than that spread to move the running total up.", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("wrote", OUT, "rows", len(rows))


if __name__ == "__main__":
    main()
