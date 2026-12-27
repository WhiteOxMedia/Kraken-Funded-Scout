"""Merge calibration_scan shard results and rank candidates.

Reads all sweep_out/*__calibration_scan.json files, checks against the
candidate list, and writes calibration_scan_results.json and
calibration_report.json.  Never writes racer_config.json.
"""
from __future__ import annotations

import glob
import json
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ("1k", "10k", "25k", "100k")


def main():
    cand_doc = json.loads((ROOT / "calibration_candidates.json").read_text(encoding="utf-8"))
    candidates = {str(c["id"]): c for c in cand_doc["candidates"]}
    out_files = sorted(glob.glob(str(ROOT / "sweep_out" / "*__calibration_scan.json")))
    merged = {}
    for p in out_files:
        try:
            doc = json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"WARN bad shard file {p}: {exc}")
            continue
        for row in doc.get("results") or []:
            merged[str(row["id"])] = row
    missing = sorted(set(candidates) - set(merged), key=lambda x: int(x))
    print(f"candidate files={len(candidates)} merged={len(merged)} missing={len(missing)}")
    rows = []
    for cid in sorted(merged, key=lambda x: int(x)):
        row = merged[cid]
        r = row["result"]
        tiers = r["tiers"]
        trade_pass = [t for t in TIERS if tiers[t]["pass_75_trade"]]
        path_pass = [t for t in TIERS if tiers[t]["pass_75_path"]]
        rows.append({
            "id": row["id"],
            "origin": row.get("origin"),
            "setting": row["setting"],
            "leaders_used": row.get("leaders_used"),
            "tiers": tiers,
            "tiers_pass_trade_75": trade_pass,
            "tiers_pass_path_75": path_pass,
            "trade_pass_count": len(trade_pass),
            "path_pass_count": len(path_pass),
            "all_tiers_pass_trade_75": len(trade_pass) == 4,
            "all_tiers_pass_path_75": len(path_pass) == 4,
            "min_tier_trade_win_rate": round(min(tiers[t]["trade_win_rate"] for t in TIERS), 4),
            "min_tier_path_win_rate": round(min(tiers[t]["path_win_rate"] for t in TIERS), 4),
            "avg_tier_trade_win_rate": round(statistics.mean(tiers[t]["trade_win_rate"] for t in TIERS), 4),
            "total_trades": sum(tiers[t]["trades"] for t in TIERS),
            "total_trade_wins": sum(tiers[t]["trade_wins"] for t in TIERS),
            "total_paths": sum(tiers[t]["paths"] for t in TIERS),
            "total_wins": sum(tiers[t]["wins"] for t in TIERS),
            "wins_in_all_tiers": all(tiers[t]["wins"] > 0 for t in TIERS),
            "elapsed_s": row.get("elapsed_s"),
        })

    def rank_trade(x):
        return (1 if x["all_tiers_pass_trade_75"] else 0,
                x["trade_pass_count"],
                x["min_tier_trade_win_rate"],
                x["avg_tier_trade_win_rate"],
                x["min_tier_path_win_rate"],
                x["total_wins"],
                x["total_trades"])

    def rank_path(x):
        return (1 if x["all_tiers_pass_path_75"] else 0,
                x["path_pass_count"],
                x["min_tier_path_win_rate"],
                x["min_tier_trade_win_rate"],
                x["total_wins"])

    rows_trade = sorted(rows, key=rank_trade, reverse=True)
    rows_path = sorted(rows, key=rank_path, reverse=True)
    trade_pass_all = [x for x in rows_trade if x["all_tiers_pass_trade_75"]]
    path_pass_all = [x for x in rows_path if x["all_tiers_pass_path_75"]]

    per_tier_trade = {}
    per_tier_path = {}
    for t in TIERS:
        tp = [x for x in rows if x["tiers"][t]["pass_75_trade"]]
        tp.sort(key=lambda x: (x["tiers"][t]["trade_win_rate"],
                               x["tiers"][t]["wins"],
                               x["tiers"][t]["path_win_rate"]), reverse=True)
        pp = [x for x in rows if x["tiers"][t]["pass_75_path"]]
        pp.sort(key=lambda x: (x["tiers"][t]["path_win_rate"],
                               x["tiers"][t]["wins"],
                               x["tiers"][t]["trade_win_rate"]), reverse=True)
        per_tier_trade[t] = tp
        per_tier_path[t] = pp

    def compact(x):
        return {
            "id": x["id"],
            "origin": x["origin"],
            "setting": x["setting"],
            "leaders_used": x["leaders_used"],
            "trade_pass_count": x["trade_pass_count"],
            "path_pass_count": x["path_pass_count"],
            "all_tiers_pass_trade_75": x["all_tiers_pass_trade_75"],
            "all_tiers_pass_path_75": x["all_tiers_pass_path_75"],
            "min_tier_trade_win_rate": x["min_tier_trade_win_rate"],
            "min_tier_path_win_rate": x["min_tier_path_win_rate"],
            "avg_tier_trade_win_rate": x["avg_tier_trade_win_rate"],
            "total_trades": x["total_trades"],
            "total_paths": x["total_paths"],
            "total_wins": x["total_wins"],
            "tiers": {
                t: {k: x["tiers"][t][k] for k in (
                    "paths", "wins", "losses", "floor_hits", "trades",
                    "trade_wins", "trade_win_rate", "path_win_rate",
                    "pass_75_trade", "pass_75_path", "coin_set", "worst_bal")}
                for t in TIERS
            },
        }

    summary = {
        "format": "scout_calibration_report_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "candidate_count": len(candidates),
        "scored_count": len(rows),
        "missing_ids": missing,
        "window": "strict unseen back tape 2026-01-01..2026-08-12, 224 start days, all 4 tiers",
        "cost": "real spread_table.json cost_mult=1.0",
        "bar": "per tier: closed-trade win rate > 0.75 and at least one winning path",
        "bar_path_75": "per tier: path win rate > 0.75 (reported separately)",
        "all_tiers_trade_pass_count": len(trade_pass_all),
        "all_tiers_path_pass_count": len(path_pass_all),
        "wins_in_all_tiers_count": sum(1 for x in rows if x["wins_in_all_tiers"]),
        "trade_pass_count_distribution": dict(Counter(x["trade_pass_count"] for x in rows)),
        "path_pass_count_distribution": dict(Counter(x["path_pass_count"] for x in rows)),
        "per_tier_trade_pass": {
            t: {"count": len(per_tier_trade[t]),
                "top": [{"id": x["id"], "origin": x["origin"],
                         **{k: x["tiers"][t][k] for k in (
                             "paths", "wins", "trades", "trade_wins",
                             "trade_win_rate", "path_win_rate", "worst_bal")}}
                        for x in per_tier_trade[t][:10]]}
            for t in TIERS
        },
        "per_tier_path_pass": {
            t: {"count": len(per_tier_path[t]),
                "top": [{"id": x["id"], "origin": x["origin"],
                         **{k: x["tiers"][t][k] for k in (
                             "paths", "wins", "trades", "trade_wins",
                             "trade_win_rate", "path_win_rate", "worst_bal")}}
                        for x in per_tier_path[t][:10]]}
            for t in TIERS
        },
        "best_by_trade_bar": compact(rows_trade[0]) if rows_trade else None,
        "best_by_path_bar": compact(rows_path[0]) if rows_path else None,
        "top15_by_trade_bar": [compact(x) for x in rows_trade[:15]],
        "top10_by_path_bar": [compact(x) for x in rows_path[:10]],
        "all_tiers_trade_pass": [compact(x) for x in trade_pass_all[:20]],
        "all_tiers_path_pass": [compact(x) for x in path_pass_all[:20]],
        "elapsed_s_sum": round(sum(x.get("elapsed_s") or 0 for x in rows), 2),
    }
    (ROOT / "calibration_scan_results.json").write_text(
        json.dumps({"format": "scout_calibration_scan_merged_v1",
                    "at": summary["at"], "rows": rows}, indent=2) + "\n",
        encoding="utf-8")
    (ROOT / "calibration_report.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in (
        "scored_count", "missing_ids", "all_tiers_trade_pass_count",
        "all_tiers_path_pass_count", "wins_in_all_tiers_count",
        "trade_pass_count_distribution", "path_pass_count_distribution")}, indent=2))
    print("\nper-tier trade pass counts:",
          {t: summary["per_tier_trade_pass"][t]["count"] for t in TIERS})
    print("per-tier path pass counts:",
          {t: summary["per_tier_path_pass"][t]["count"] for t in TIERS})
    best = summary["best_by_trade_bar"]
    if best:
        print("\nBEST BY TRADE BAR id=", best["id"], "origin=", best["origin"],
              "trade_pass=", best["trade_pass_count"], "/4")
        print("setting:", json.dumps(best["setting"], sort_keys=True))
        for t in TIERS:
            x = best["tiers"][t]
            print(f"  {t:>4} paths={x['paths']} wins={x['wins']} trades={x['trades']} "
                  f"tWR={x['trade_win_rate']} pWR={x['path_win_rate']} "
                  f"floor={x['floor_hits']} worst={x['worst_bal']} "
                  f"tradePass={x['pass_75_trade']} pathPass={x['pass_75_path']}")
    print("\nwrote calibration_scan_results.json / calibration_report.json")


if __name__ == "__main__":
    main()
