"""Part 4: the tier table for the best rule found in round 2.

Everything is a percent of the book: the 0.04% spread a side, the stop, the
target, the mean. So a rule's mean% is the same at $1k, $10k, $25k and $100k;
only the dollars change. This prints the arithmetic per tier.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent
TIERS = (("$1,000 plan", 1000, 20), ("$10,000 plan", 10000, 90),
         ("$25,000 plan", 25000, 250), ("$100,000 plan", 100000, 1000))
FLOOR = 0.03
TARGET = 0.12


def main():
    rows = json.loads((OUT / "round2_part1.json").read_text())
    pos = [r for r in rows if r["mean"] > 0 and r["n"] >= 100
           and r["h1"] > 0 and r["h2"] > 0 and r["ex_top_mean"] > 0]
    best = pos[0] if pos else rows[0]
    print("rule:", {k: best[k] for k in ("fam", "goal", "target", "start",
                                         "width", "cap", "T") if best.get(k)
                    is not None})
    print(f"n={best['n']} mean=${best['mean']:+.2f} per $1,000 "
          f"({best['mean'] / 10:+.3f}% of the book) win={best['win']:.1f}% "
          f"worst={best['worst']:+.2f} cap={100 * best['cap']:.0f}%")
    cap = best["cap"]
    mean_pct = best["mean"] / 1000.0
    print("\nAt full 1x stake (notional = book):")
    print(f"  {'tier':<15}{'book':>9}{'risk/trade $':>14}{'floor trades at once':>22}"
          f"{'12% target $':>14}{'trades to pass':>15}")
    for name, book, fee in TIERS:
        risk = cap * book
        once = FLOOR / cap
        need = TARGET * book
        trades = (math.ceil(need / best["mean"]) if best["mean"] > 0
                  else None)
        print(f"  {name:<15}{book:>9,}{risk:>14,.0f}{once:>22.2f}"
              f"{need:>14,.0f}{(str(trades) if trades else 'never'):>15}")
    print("\nWith a per-trade risk cap (size = min(1, risk budget / cap)):")
    print(f"  cap {100 * cap:.0f}% -> full stake risks {100 * cap:.1f}% a trade")
    for budget in (0.005, 0.01, 0.02):
        f = min(1.0, budget / cap)
        m = best["mean"] * f
        once = FLOOR / budget
        print(f"  risk budget {100 * budget:.1f}% of the book: size {100 * f:.0f}%, "
              f"risk/trade ${budget * 1000:.0f} per $1k, "
              f"floor allows {once:.1f} at once, mean ${m:+.3f}/trade, "
              f"trades to $120 on $1k: "
              f"{(math.ceil(120 / m) if m > 0 else 'never')}")
    return best


if __name__ == "__main__":
    main()
