# Contest extension under live rule vs per-tier solved slot rule - 2026-12-29 (PAPER ONLY)

> **VOID NOTICE (2026-12-29):** Any ladder comparison built on the old 1k pass share **49.28%** as the live contest rule is **VOID**. That 49.28% came from goal +5.0% / stop -2.6% / hold 240m, which is not the live rule. The live contest rule is autopilot setting `4ceb5811`: goal +3.022%, stop -2.671%, hold 1127 min, sizes 25%/50%/20%/5%. This report's live-rule ladder uses the live-rule numbers (1k 27.54% on the original tape and 29.09% extended), not 49.28%. The file is kept as a record with this VOID marker.

Paper only. No live change. No rule change. No restart. Old extension files untouched. Every data row has `paper:true`, `sent:false`, `phone_push:false`.

**Honest engine:** 1-minute real bars; stops first; stop fill `min(open, stop)`; goal fill `max(open, goal)`; no future lows; zero contest fees; spread once on exit; floor checked inside every trade; compounding.

## Rules and extension method (kept exactly)

- **Rule set A — live contest rule:** goal +3.022%, stop -2.671%, hold 1127m; sizes 25% / 50% / 20% / 5% of equity for 1k / 10k / 25k / 100k; live slots 1 / 2 / 5 / 20; $5,000 slot cap; capped by risk, cash and visible minute dollar volume.
- **Rule set B — per-tier solved slot rule:** one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m, one slot, no size-fraction cap.
- **Real extension:** fixed to the same snapshot as the prior extension: 1014 real bars, 2026-12-29T01:17:00+00:00 through 2026-12-29T18:10:00+00:00; 0 missing coin-minutes forward-filled with volume 0.
- **Bootstrap (unchanged):** 5 whole original days per block (7,200 minutes); 134 possible block starts (original days 0..133); blocks drawn uniformly with replacement; each block keeps its original whole-day bars and entry-signal minutes; no signal recomputed at seams; 20 independent runs per unfinished attempt; 4× original tape cap (795,188 minutes from the attempt start); seed `int(sha256('2026-12-29|tier|start_day|run_idx').hexdigest()[:16],16)`, same seed per tier/start/run across both rule sets.
- **Counting:** deterministic attempts before bootstrap repeated in all 20 runs; denominator = 138 starts × 20 runs = 2,760 attempt-runs per tier and rule. Median days to pass over all passing attempt-runs, weighted the same way.
- **Funded side kept:** 1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%; not re-solved. Break-even pass rate = `fee / (fee + F × N)`, N = 9.6% of principal.

## 1. Headline comparison: extension results by tier and rule

| Rule | Tier | Pass share out of 2,760 | Break-even pass rate | Margin (points) | Clears BE? | Floor share | Cap-unresolved share | Median days to pass |
|---|---|---:|---:|---:|---|---:|---:|---:|
| live | 1k | 29.09% (803/2760) | 17.35% | +11.75 | YES | 70.91% | 0.00% | 60.00 |
| live | 10k | 23.59% (651/2760) | 18.77% | +4.82 | YES | 76.41% | 0.00% | 12.62 |
| live | 25k | 15.00% (414/2760) | 19.07% | -4.07 | NO | 85.00% | 0.00% | 40.29 |
| live | 100k | 24.67% (681/2760) | 29.72% | -5.04 | NO | 75.33% | 0.00% | 128.76 |
| solved_slot | 1k | 20.65% (570/2760) | 17.35% | +3.31 | YES | 79.35% | 0.00% | 1.47 |
| solved_slot | 10k | 51.30% (1416/2760) | 18.77% | +32.54 | YES | 48.70% | 0.00% | 19.44 |
| solved_slot | 25k | 81.20% (2241/2760) | 19.07% | +62.12 | YES | 18.80% | 0.00% | 64.80 |
| solved_slot | 100k | 70.69% (1951/2760) | 29.72% | +40.97 | YES | 17.36% | 11.96% | 260.76 |

## 2. Original-tape figures (no extension; 138 fresh daily starts)

These are before real bars and bootstrap, so the two methods stay comparable. The three lowest tiers (1k, 10k, 25k) are shown first in each rule block.

| Rule | Tier | Passes / 138 | Pass share | Floors / 138 | Floor share | Unresolved / 138 | Unresolved share | Median days to pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| live | 1k | 38/138 | 27.54% | 95/138 | 68.84% | 5/138 | 3.62% | 61.50 |
| live | 10k | 25/138 | 18.12% | 101/138 | 73.19% | 12/138 | 8.70% | 16.53 |
| live | 25k | 1/138 | 0.72% | 100/138 | 72.46% | 37/138 | 26.81% | 18.65 |
| live | 100k | 0/138 | 0.00% | 2/138 | 1.45% | 136/138 | 98.55% | n/a |
| solved_slot | 1k | 28/138 | 20.29% | 109/138 | 78.99% | 1/138 | 0.72% | 1.42 |
| solved_slot | 10k | 64/138 | 46.38% | 64/138 | 46.38% | 10/138 | 7.25% | 20.13 |
| solved_slot | 25k | 54/138 | 39.13% | 8/138 | 5.80% | 76/138 | 55.07% | 70.77 |
| solved_slot | 100k | 0/138 | 0.00% | 0/138 | 0.00% | 138/138 | 100.00% | n/a |

- Validation of solved_slot original phase at 1k against prior extension: original [28, 109, 1] matches [28, 109, 1]: **True**; final pass share 0.2065 matches prior 0.2065: **True**.
- Validation of solved_slot original phase at 10k against prior extension: original [64, 64, 10] matches [64, 64, 10]: **True**; final pass share 0.5130 matches prior 0.5130: **True**.
- Validation of solved_slot original phase at 25k against prior extension: original [54, 8, 76] matches [54, 8, 76]: **True**; final pass share 0.8120 matches prior 0.8120: **True**.

## 3. Ladders from $1k to funded $100k first check (funded side kept)

Formula: attempts = `1/(p × q1)`; days on rung = `dc/(p × q1) + c1/q1`; fees = `fee × attempts`; net external cash = fees − net check `N`; path totals sum rungs; positive net external cash = cash put in; negative = net cash received.

### Rule set: live

| Tier | Contest setting | p | dc days | Funded setting kept | q1 | c1 days | Fee | Attempts | Days on rung | Fees paid | Net external cash | Basis |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1k | live: goal +3.022%, stop -2.671%, hold 1127m, 25% size, 1 slot(s), $5,000 cap | 29.09% | 60.00 | 42% size, 2.90% stop | 41.30% | 17.70 | $20 | 8.32 | 542.17 | $166.43 | $70.43 | measured (contest extension; funded side kept measured) |
| 10k | live: goal +3.022%, stop -2.671%, hold 1127m, 50% size, 2 slot(s), $5,000 cap | 23.59% | 12.62 | 42% size, 2.90% stop | 25.36% | 25.31 | $90 | 16.72 | 310.74 | $1,504.46 | $544.46 | measured (contest extension; funded side kept measured) |
| 25k | live: goal +3.022%, stop -2.671%, hold 1127m, 20% size, 5 slot(s), $5,000 cap | 15.00% | 40.29 | 40% size, 2.90% stop | 29.71% | 41.71 | $250 | 22.44 | 1044.44 | $5,609.76 | $3,209.76 | measured (contest extension; funded side kept measured) |
| 100k | live: goal +3.022%, stop -2.671%, hold 1127m, 5% size, 20 slot(s), $5,000 cap | 24.67% | 128.76 | 100% size, 2.90% stop | 23.19% | 27.48 | $1,000 | 17.48 | 2368.92 | $17,477.97 | $7,877.97 | measured (contest extension; funded side kept measured) |

| Path from $1k | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |
|---|---|---:|---:|---:|---:|---|
| to $10k challenge (next rung) | 1k | 542.17 | $166.43 | $96.00 | $70.43 | measured |
| to $25k challenge (next rung) | 1k+10k | 852.91 | $1,670.89 | $1,056.00 | $614.89 | measured |
| to $100k challenge (next rung) | 1k+10k+25k | 1897.35 | $7,280.65 | $3,456.00 | $3,824.65 | measured |
| to funded $100k first net check | 1k+10k+25k+100k | 4266.27 | $24,758.62 | $13,056.00 | $11,702.62 | measured |

**Bottleneck rung:** **100k** at 2368.92 days on the rung; contest pass 24.67%, net external cash on that rung $7,877.97.

### Rule set: solved_slot

| Tier | Contest setting | p | dc days | Funded setting kept | q1 | c1 days | Fee | Attempts | Days on rung | Fees paid | Net external cash | Basis |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 20.65% | 1.47 | 42% size, 2.90% stop | 41.30% | 17.70 | $20 | 11.72 | 60.09 | $234.46 | $138.46 | measured (contest extension; funded side kept measured) |
| 10k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 51.30% | 19.44 | 42% size, 2.90% stop | 25.36% | 25.31 | $90 | 7.69 | 249.16 | $691.67 | $-268.33 | measured (contest extension; funded side kept measured) |
| 25k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 81.20% | 64.80 | 40% size, 2.90% stop | 29.71% | 41.71 | $250 | 4.15 | 408.99 | $1,036.34 | $-1,363.66 | measured (contest extension; funded side kept measured) |
| 100k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 70.69% | 260.76 | 100% size, 2.90% stop | 23.19% | 27.48 | $1,000 | 6.10 | 1709.31 | $6,100.72 | $-3,499.28 | measured (contest extension; funded side kept measured) |

| Path from $1k | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |
|---|---|---:|---:|---:|---:|---|
| to $10k challenge (next rung) | 1k | 60.09 | $234.46 | $96.00 | $138.46 | measured |
| to $25k challenge (next rung) | 1k+10k | 309.25 | $926.13 | $1,056.00 | $-129.87 | measured |
| to $100k challenge (next rung) | 1k+10k+25k | 718.24 | $1,962.47 | $3,456.00 | $-1,493.53 | measured |
| to funded $100k first net check | 1k+10k+25k+100k | 2427.55 | $8,063.19 | $13,056.00 | $-4,992.81 | measured |

**Bottleneck rung:** **100k** at 1709.31 days on the rung; contest pass 70.69%, net external cash on that rung $-3,499.28.

## 4. Break-even clearance by rule set

- **live:** not every rung clears its own break-even: 25k fails by 4.07 points (15.00% vs 19.07%); 100k fails by 5.04 points (24.67% vs 29.72%).
- **solved_slot:** every rung clears its own break-even.

## End summary
- Ran both rule sets at all four tiers through the exact same real-bars + block-bootstrap extension, 2,760 attempt-runs per tier/rule, and rebuilt both ladders from $1k to funded $100k first check.
- **live:** 1k 29.09%, 10k 23.59%, 25k 15.00%, 100k 24.67%; to funded $100k first check: 4266.27 days, net external cash $11,702.62; bottleneck 100k.
- **solved_slot:** 1k 20.65%, 10k 51.30%, 25k 81.20%, 100k 70.69%; to funded $100k first check: 2427.55 days, net external cash $-4,992.81; bottleneck 100k.
