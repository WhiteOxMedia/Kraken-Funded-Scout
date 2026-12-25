"""Print top unseen low-trade search results from unseen_lowtrade_results.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = ("1k", "10k", "25k", "100k")
doc = json.loads((ROOT / "unseen_lowtrade_results.json").read_text(encoding="utf-8"))
rows = doc["results"]
base = rows[0]
bt = base["result"]["tiers"]
base_pwr = {t: bt[t]["path_win_rate"] for t in TIERS}
base_trades = base["pooled_trades"]
print("BASELINE ID71 raw:",
      {t: (bt[t]["wins"], bt[t]["paths"], bt[t]["trades"],
           bt[t]["trade_win_rate"], bt[t]["path_win_rate"]) for t in TIERS},
      "total_trades", base_trades)


def line(r):
    t = r["result"]["tiers"]
    return (f"id={r['id']:>2} {r['group']:<11} {r['label']:<30} "
            f"pWR={[t[x]['path_win_rate'] for x in TIERS]} "
            f"tWR={[t[x]['trade_win_rate'] for x in TIERS]} "
            f"wins={[t[x]['wins'] for x in TIERS]} "
            f"paths={[t[x]['paths'] for x in TIERS]} "
            f"trades={[t[x]['trades'] for x in TIERS]} "
            f"tot_trades={r['pooled_trades']} "
            f"delta={[round(t[x]['path_win_rate']-base_pwr[x],4) for x in TIERS]}")


print("\nTOP BY MIN-TIER PATH WIN RATE (contest win rate)")
for r in sorted(rows, key=lambda z: (
        z["path_win_all"], z["pooled_path_win_rate"]), reverse=True)[:20]:
    print(line(r))

print("\nALL-TIER PATH-WR IMPROVEMENTS OVER ID71 (min tier > baseline)")
winners = []
for r in rows:
    t = r["result"]["tiers"]
    deltas = [t[x]["path_win_rate"] - base_pwr[x] for x in TIERS]
    if all(d > 0 for d in deltas):
        winners.append((min(deltas), r, deltas))
for mind, r, deltas in sorted(winners, key=lambda z: -z[0]):
    print(f"min_delta={mind:.4f} " + line(r))

print("\nFEWER TOTAL TRADES THAN ID71, sorted by min-tier pWR")
for r in sorted([x for x in rows if x["pooled_trades"] < base_trades],
                key=lambda z: (z["path_win_all"], z["pooled_path_win_rate"]),
                reverse=True)[:20]:
    print(line(r))

print("\nCATEGORY BEST (by min-tier pWR)")
by_group = {}
for r in rows:
    g = r["group"]
    if g not in by_group or (r["path_win_all"], r["pooled_path_win_rate"]) > (
            by_group[g]["path_win_all"], by_group[g]["pooled_path_win_rate"]):
        by_group[g] = r
for g, r in sorted(by_group.items()):
    print(line(r))

print("\nBEST PER TIER PATH WR")
for tier in TIERS:
    top = sorted(rows, key=lambda z: (
        z["result"]["tiers"][tier]["path_win_rate"],
        z["result"]["tiers"][tier]["wins"]), reverse=True)[:8]
    print(f"-- {tier}")
    for r in top:
        x = r["result"]["tiers"][tier]
        print(f"  id={r['id']:>2} {r['label']:<30} pWR={x['path_win_rate']} "
              f"wins={x['wins']} paths={x['paths']} trades={x['trades']} "
              f"tWR={x['trade_win_rate']}")

print("\nTRADE-BAR / PATH-BAR COUNTS")
print("trade_pass_count>=1:", sum(1 for r in rows if r["result"]["trade_pass_count"] >= 1))
print("trade_pass_count==4:", sum(1 for r in rows if r["result"]["trade_pass_count"] == 4))
print("path_pass_count>=1:", sum(1 for r in rows if r["result"]["path_pass_count"] >= 1))
print("path_pass_count==4:", sum(1 for r in rows if r["result"]["path_pass_count"] == 4))
