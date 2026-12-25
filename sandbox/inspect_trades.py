"""Inspect the book's own trade record so the calibration rests on real fields."""
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

P = Path.home() / "Workspace" / "kraken_scout" / "contest_trades.jsonl"
rows = []
for line in P.open(encoding="utf-8"):
    line = line.strip()
    if not line:
        continue
    try:
        rows.append(json.loads(line))
    except ValueError:
        continue

print("rows", len(rows))
print("keys", sorted(rows[-1].keys()))
pairs = Counter(r.get("pair") for r in rows)
print("pairs", len(pairs), pairs.most_common(15))
applied = Counter(str(r.get("applied")) for r in rows)
print("applied", applied)
closed = [r for r in rows if r.get("sold_at")]
print("with sold_at", len(closed))
print("held_min sample", [r.get("held_min") for r in closed[:8]])
print("pnl_net sample", [r.get("pnl_net") for r in closed[:8]])
print("cost_rt sample", [r.get("cost_rt") for r in closed[:8]])
print("size sample", [r.get("size") for r in closed[:5]])
print("exit reasons", Counter((r.get("exit_reason") or "")[:28] for r in closed).most_common(8))
print("closed_by", Counter(r.get("closed_by") for r in closed).most_common(8))
first = min(r["sold_at"] for r in closed)
last = max(r["sold_at"] for r in closed)
print("range", first, last)
# trades per day
per_day = defaultdict(int)
for r in closed:
    per_day[r["sold_at"][:10]] += 1
days = sorted(per_day)
print("days with a trade", len(days), "first", days[0], "last", days[-1])
print("trades per active day", round(len(closed) / len(days), 1))
print("worst/best pnl", min(r["pnl_net"] for r in closed), max(r["pnl_net"] for r in closed))
print("sum pnl_net", round(sum(r["pnl_net"] for r in closed), 2))
