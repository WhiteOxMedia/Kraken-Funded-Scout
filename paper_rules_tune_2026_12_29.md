# Paper rules tuning on top of live switch state (2026-12-29) - PAPER ONLY

No live change. No restart. No phone pushes. Trading bot untouched. Every record has `paper:true`, `sent:false`, `phone_push:false`.

## Setup
- Base live switch state: rules 1, 2, 3, 4, 6 ON; rule 5 OFF (state commit `15dd179`).
- Same honest engine and cost model as `paper_ladder_rules6_2026_12_29`: bar-by-bar fills, no future lows, no fills below bar open, contest no fees, bank at goal.
- Goal +5.0%, stop -2.90%, hold 240m, bank at goal, one whole $5,000 slot cash-capped, 138 daily starts per tier, all 54 pairs.
- Cost model: exact per-coin measured round trip (54 coins, mean 0.3385%, median 0.2694%, range 0.0746%-2.8670%), charged half on entry and half on exit.
- Bootstrap: 20 runs per unresolved attempt, 5-day blocks, 8x cap, same seeds `sha256('2026-12-29|tier|start_day|run_idx')[:16]`.
- Break-even pass rates: 1k 17.35%, 10k 18.77%, 25k 19.07%, 100k 29.72%.

## Definitions and stand-ins
- **Rule 5a coin filter**: Causal rolling track record per coin from paper-graded picks. Every scanner pick seen while flat (including picks skipped by the coin filter or cooldown) is paper-graded from the pick price with goal +5.0%, stop -2.90%, hold 240m, stop checked before goal on the same bar, no fees. A pick counts only after it resolves strictly before the next entry minute; unresolved picks carry across tape segments. A coin needs 10 resolved picks in its rolling window; it is skipped when wins among its last 10 picks are < 5 (poor), and allowed again as soon as wins recover to >= 5. No fixed snapshot and no future list: status uses only picks resolved before the entry.
- **Rule 5b (i)/(ii) BTC 1h**: Causal BTC 1h return from completed 1m bars: close of previous bar / close 60m before it - 1. Block variants skip the buy when that return is below -1.0% or below -1.5% at the signal minute.
- **Rule 5b (iii) BTC 4h**: Causal BTC 4h trend: EMA20 < EMA50 on completed 4h UTC closes (at least 50 closes); block buys while down.
- **Rule 5b (iv) BTC halve**: Same causal trigger as 5b(i), BTC 1h return below -1.0%, but intended size is multiplied by 0.5 before the $5,000 slot, cash and visible-volume caps instead of blocking the buy.
- **Rule 1**: modeled exactly for each cushion risk tested (cushion_frac * (cash - floor) / stop budget; slot/cash/visible caps kept)
- **Rule 2**: modeled exactly (size cap = (target-cash)/goal when one goal reaches target)
- **Rule 3**: modeled on 1m bars: trigger at high>=entry*1.025, stop becomes entry*1.0034 for the next bar; stop checked before goal; live ticker may trigger slightly earlier within a minute
- **Rule 4**: modeled in-sim with paper picks at the pick price (goal +5%, stop -2.9%, hold 240m); one stand-in: when a paper pick hits goal all open paper picks from that pause episode are cleared (live leaves other paper picks open)
- **Rule 6**: not separately observable: the base engine is single-slot and never holds two open trades, so rule6_off is identical to current_stack by construction

## Job A: baseline and the reason for 8,128 days

### Per-tier results (Job A)
| Variant | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Median days to pass | Days on rung | Days to first funded $100k | Ladder total days | Net $ | Clears BE |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| baseline_all_off | 1k | 17.39 | +0.05 | 17.39 | 82.61 | 1.47 | 63.29 | 3425.85 | 3425.85 | -3459.66 | True |
| baseline_all_off | 10k | 39.93 | +21.16 | 39.93 | 60.07 | 24.46 | 341.37 | 3425.85 | 3425.85 | -3459.66 | True |
| baseline_all_off | 25k | 68.73 | +49.66 | 68.73 | 31.27 | 84.80 | 555.64 | 3425.85 | 3425.85 | -3459.66 | True |
| baseline_all_off | 100k | 59.86 | +30.14 | 61.70 | 38.30 | 325.76 | 2465.55 | 3425.85 | 3425.85 | -3459.66 | True |
| current_stack | 1k | 38.84 | +21.50 | 38.84 | 61.16 | 45.81 | 328.37 | 8128.03 | 8128.03 | 4458.95 | True |
| current_stack | 10k | 25.47 | +6.70 | 25.47 | 74.53 | 62.36 | 1065.10 | 8128.03 | 8128.03 | 4458.95 | True |
| current_stack | 25k | 36.09 | +17.02 | 36.09 | 63.91 | 80.76 | 893.61 | 8128.03 | 8128.03 | 4458.95 | True |
| current_stack | 100k | 31.56 | +1.84 | 37.72 | 62.28 | 418.76 | 5840.96 | 8128.03 | 8128.03 | 4458.95 | True |
| rule1_off | 1k | 15.22 | -2.13 | 15.22 | 84.78 | 19.72 | 356.65 | 7650.85 | 7650.85 | 4097.17 | False |
| rule1_off | 10k | 35.72 | +16.96 | 35.72 | 64.28 | 49.76 | 648.94 | 7650.85 | 7650.85 | 4097.17 | True |
| rule1_off | 25k | 38.12 | +19.04 | 38.12 | 61.88 | 79.76 | 844.68 | 7650.85 | 7650.85 | 4097.17 | True |
| rule1_off | 100k | 31.63 | +1.91 | 37.64 | 62.36 | 416.76 | 5800.58 | 7650.85 | 7650.85 | 4097.17 | True |
| rule2_off | 1k | 29.09 | +11.75 | 29.09 | 70.91 | 36.59 | 347.31 | 7917.74 | 7917.74 | 4497.35 | True |
| rule2_off | 10k | 25.36 | +6.60 | 25.36 | 74.64 | 58.76 | 1013.23 | 7917.74 | 7917.74 | 4497.35 | True |
| rule2_off | 25k | 36.23 | +17.16 | 36.23 | 63.77 | 73.76 | 825.57 | 7917.74 | 7917.74 | 4497.35 | True |
| rule2_off | 100k | 31.56 | +1.84 | 37.75 | 62.25 | 410.76 | 5731.63 | 7917.74 | 7917.74 | 4497.35 | True |
| rule3_off | 1k | 40.51 | +23.16 | 40.51 | 59.49 | 39.76 | 280.49 | 5857.23 | 5857.23 | -555.38 | True |
| rule3_off | 10k | 47.75 | +28.99 | 47.75 | 52.25 | 46.76 | 485.84 | 5857.23 | 5857.23 | -555.38 | True |
| rule3_off | 25k | 49.42 | +30.35 | 49.42 | 50.58 | 68.76 | 608.66 | 5857.23 | 5857.23 | -555.38 | True |
| rule3_off | 100k | 43.41 | +13.69 | 51.01 | 48.99 | 439.22 | 4482.24 | 5857.23 | 5857.23 | -555.38 | True |
| rule4_off | 1k | 5.76 | -11.58 | 5.76 | 94.24 | 14.78 | 664.19 | 5621.99 | 5621.99 | -999.41 | False |
| rule4_off | 10k | 28.84 | +10.07 | 28.84 | 71.16 | 67.39 | 1021.11 | 5621.99 | 5621.99 | -999.41 | True |
| rule4_off | 25k | 54.49 | +35.42 | 54.49 | 45.51 | 90.07 | 696.71 | 5621.99 | 5621.99 | -999.41 | True |
| rule4_off | 100k | 51.09 | +21.37 | 54.78 | 45.22 | 369.78 | 3239.99 | 5621.99 | 5621.99 | -999.41 | True |
| rule6_off | 1k | 38.84 | +21.50 | 38.84 | 61.16 | 45.81 | 328.37 | 8128.03 | 8128.03 | 4458.95 | True |
| rule6_off | 10k | 25.47 | +6.70 | 25.47 | 74.53 | 62.36 | 1065.10 | 8128.03 | 8128.03 | 4458.95 | True |
| rule6_off | 25k | 36.09 | +17.02 | 36.09 | 63.91 | 80.76 | 893.61 | 8128.03 | 8128.03 | 4458.95 | True |
| rule6_off | 100k | 31.56 | +1.84 | 37.72 | 62.28 | 418.76 | 5840.96 | 8128.03 | 8128.03 | 4458.95 | True |

### Days per rung (Job A)
| Variant | 1k | 10k | 25k | 100k | Total days | Net $ | Failing rungs |
|---|---:|---:|---:|---:|---:|---:|---|
| baseline_all_off | 63.29 | 341.37 | 555.64 | 2465.55 | 3425.85 | -3459.66 | none |
| current_stack | 328.37 | 1065.10 | 893.61 | 5840.96 | 8128.03 | 4458.95 | none |
| rule1_off | 356.65 | 648.94 | 844.68 | 5800.58 | 7650.85 | 4097.17 | 1k |
| rule2_off | 347.31 | 1013.23 | 825.57 | 5731.63 | 7917.74 | 4497.35 | none |
| rule3_off | 280.49 | 485.84 | 608.66 | 4482.24 | 5857.23 | -555.38 | none |
| rule4_off | 664.19 | 1021.11 | 696.71 | 3239.99 | 5621.99 | -999.41 | 1k |
| rule6_off | 328.37 | 1065.10 | 893.61 | 5840.96 | 8128.03 | 4458.95 | none |

### Confirmation of the current five-rule stack
- Old `rule5_off` ladder from `paper_ladder_rules6_2026_12_29.json`: 8128.03 days, net $4458.95.
- New `current_stack` ladder: 8128.03 days, net $4458.95. Exact match on all tier checks: True.

### Where the 8,128 days come from (plain words)
Where the 8,128 days come from: the ladder total is the sum of the four rung expected-day values on the 1k -> 10k -> 25k -> 100k path: 1k 328.37 + 10k 1065.10 + 25k 893.61 + 100k 5840.96 = 8128.03 days. The 100k rung eats the time: 5840.96 days (71.86% of the total). Rung shares: 1k 4.04%, 10k 13.10%, 25k 10.99%, 100k 71.86%. All-six-rules-OFF baseline ladder: 3425.85 days, failing rungs none; the current five-rule stack is 4702.18 days slower/other than that baseline. Rule 1 (cushion sizing): rule ON adds 477.18 days (OFF gives 7650.85 days). Rule 2 (coast near finish): rule ON adds 210.29 days (OFF gives 7917.74 days). Rule 3 (break-even stop): rule ON adds 2270.80 days (OFF gives 5857.23 days). Rule 4 (losing-streak breaker): rule ON adds 2506.04 days (OFF gives 5621.99 days). Rule 6 (max 1 open trade): no effect (single-slot engine already enforces one open trade).

## Job B: rule 1 cushion risk sweep (20%, 30%, 40%, 50%)

| Variant | Cushion % | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Median days to pass | Days on rung | Days to first funded $100k | Ladder total days | Net $ | Clear BE |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| cushion_20 | 20 | 1k | 38.84 | +21.50 | 38.84 | 61.16 | 45.81 | 328.37 | 8128.03 | 8128.03 | 4458.95 | True |
| cushion_20 | 20 | 10k | 25.47 | +6.70 | 25.47 | 74.53 | 62.36 | 1065.10 | 8128.03 | 8128.03 | 4458.95 | True |
| cushion_20 | 20 | 25k | 36.09 | +17.02 | 36.09 | 63.91 | 80.76 | 893.61 | 8128.03 | 8128.03 | 4458.95 | True |
| cushion_20 | 20 | 100k | 31.56 | +1.84 | 37.72 | 62.28 | 418.76 | 5840.96 | 8128.03 | 8128.03 | 4458.95 | True |
| cushion_30 | 30 | 1k | 38.62 | +21.28 | 38.62 | 61.38 | 36.62 | 272.37 | 7724.07 | 7724.07 | 4131.89 | True |
| cushion_30 | 30 | 10k | 29.78 | +11.02 | 29.78 | 70.22 | 51.76 | 784.99 | 7724.07 | 7724.07 | 4131.89 | True |
| cushion_30 | 30 | 25k | 37.36 | +18.28 | 37.36 | 62.64 | 79.76 | 859.03 | 7724.07 | 7724.07 | 4131.89 | True |
| cushion_30 | 30 | 100k | 31.67 | +1.95 | 37.72 | 62.28 | 417.76 | 5807.70 | 7724.07 | 7724.07 | 4131.89 | True |
| cushion_40 | 40 | 1k | 32.07 | +14.72 | 32.07 | 67.93 | 32.94 | 291.54 | 7655.04 | 7655.04 | 3995.20 | True |
| cushion_40 | 40 | 10k | 33.26 | +14.49 | 33.26 | 66.74 | 49.76 | 689.62 | 7655.04 | 7655.04 | 3995.20 | True |
| cushion_40 | 40 | 25k | 38.26 | +19.19 | 38.26 | 61.74 | 80.21 | 846.03 | 7655.04 | 7655.04 | 3995.20 | True |
| cushion_40 | 40 | 100k | 31.63 | +1.91 | 37.75 | 62.25 | 418.76 | 5827.85 | 7655.04 | 7655.04 | 3995.20 | True |
| cushion_50 | 50 | 1k | 17.07 | -0.28 | 17.07 | 82.93 | 23.14 | 371.11 | 7679.88 | 7679.88 | 4066.72 | False |
| cushion_50 | 50 | 10k | 35.33 | +16.56 | 35.33 | 64.67 | 48.81 | 644.51 | 7679.88 | 7679.88 | 4066.72 | True |
| cushion_50 | 50 | 25k | 38.51 | +19.44 | 38.51 | 61.49 | 80.46 | 843.52 | 7679.88 | 7679.88 | 4066.72 | True |
| cushion_50 | 50 | 100k | 31.59 | +1.88 | 37.68 | 62.32 | 417.76 | 5820.74 | 7679.88 | 7679.88 | 4066.72 | True |

### Job B floor loss
- Cushion risk 20%: ladder 8128.03 days, net $4458.95, failing rungs none. Floor is lost (hit %) at 1k 61.16%, 10k 74.53%, 25k 63.91%, 100k 62.28%; worst at 10k. Floor survival stays 25.47%-38.84% across tiers.
- Cushion risk 30%: ladder 7724.07 days, net $4131.89, failing rungs none. Floor is lost (hit %) at 1k 61.38%, 10k 70.22%, 25k 62.64%, 100k 62.28%; worst at 10k. Floor survival stays 29.78%-38.62% across tiers.
- Cushion risk 40%: ladder 7655.04 days, net $3995.20, failing rungs none. Floor is lost (hit %) at 1k 67.93%, 10k 66.74%, 25k 61.74%, 100k 62.25%; worst at 1k. Floor survival stays 32.07%-38.26% across tiers.
- Cushion risk 50%: ladder 7679.88 days, net $4066.72, failing rungs 1k. Floor is lost (hit %) at 1k 82.93%, 10k 64.67%, 25k 61.49%, 100k 62.32%; worst at 1k. Floor survival stays 17.07%-38.51% across tiers.

## Job C: rule 5 split into 5a coin filter and 5b BTC filter

| Variant | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Median days to pass | Days on rung | Days to first funded $100k | Ladder total days | Net $ | Clear BE |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| rule5a_coin_filter | 1k | 16.74 | -0.61 | 16.74 | 83.26 | 51.00 | 780.54 | 31178.36 | 31178.36 | 38289.60 | False |
| rule5a_coin_filter | 10k | 18.80 | +0.04 | 18.80 | 81.20 | 68.76 | 1541.47 | 31178.36 | 31178.36 | 38289.60 | True |
| rule5a_coin_filter | 25k | 22.50 | +3.43 | 22.68 | 77.32 | 143.76 | 2290.90 | 31178.36 | 31178.36 | 38289.60 | True |
| rule5a_coin_filter | 100k | 9.49 | -20.22 | 35.58 | 64.42 | 582.16 | 26565.45 | 31178.36 | 31178.36 | 38289.60 | False |
| rule5b_btc1h_below_1p0pct | 1k | 21.99 | +4.65 | 21.99 | 78.01 | 53.81 | 635.16 | 12085.15 | 12085.15 | 17904.81 | True |
| rule5b_btc1h_below_1p0pct | 10k | 7.64 | -11.12 | 7.64 | 92.36 | 28.67 | 1578.65 | 12085.15 | 12085.15 | 17904.81 | False |
| rule5b_btc1h_below_1p0pct | 25k | 23.95 | +4.88 | 23.95 | 76.05 | 91.36 | 1424.30 | 12085.15 | 12085.15 | 17904.81 | True |
| rule5b_btc1h_below_1p0pct | 100k | 19.09 | -10.62 | 22.72 | 77.28 | 368.76 | 8447.03 | 12085.15 | 12085.15 | 17904.81 | False |
| rule5b_btc1h_below_1p5pct | 1k | 28.62 | +11.28 | 28.62 | 71.38 | 46.81 | 438.75 | 10229.81 | 10229.81 | 9865.18 | True |
| rule5b_btc1h_below_1p5pct | 10k | 17.36 | -1.41 | 17.36 | 82.64 | 66.76 | 1616.43 | 10229.81 | 10229.81 | 9865.18 | False |
| rule5b_btc1h_below_1p5pct | 25k | 31.16 | +12.09 | 31.16 | 68.84 | 84.75 | 1055.86 | 10229.81 | 10229.81 | 9865.18 | True |
| rule5b_btc1h_below_1p5pct | 100k | 23.95 | -5.77 | 28.99 | 71.01 | 388.76 | 7118.78 | 10229.81 | 10229.81 | 9865.18 | False |
| rule5b_btc4h_trend | 1k | 71.67 | +54.32 | 71.67 | 28.33 | 65.76 | 264.99 | 653960.24 | 653960.24 | 1180584.38 | True |
| rule5b_btc4h_trend | 10k | 46.52 | +27.75 | 46.52 | 53.48 | 69.76 | 690.99 | 653960.24 | 653960.24 | 1180584.38 | True |
| rule5b_btc4h_trend | 25k | 32.86 | +13.79 | 32.86 | 67.14 | 99.36 | 1158.05 | 653960.24 | 653960.24 | 1180584.38 | True |
| rule5b_btc4h_trend | 100k | 0.36 | -29.35 | 8.62 | 91.38 | 547.56 | 651846.20 | 653960.24 | 653960.24 | 1180584.38 | False |
| rule5b_btc1h_halve_1p0pct | 1k | 11.99 | -5.35 | 11.99 | 88.01 | 23.93 | 525.92 | 10178.50 | 10178.50 | 9060.53 | False |
| rule5b_btc1h_halve_1p0pct | 10k | 14.24 | -4.53 | 14.24 | 85.76 | 65.76 | 1920.63 | 10178.50 | 10178.50 | 9060.53 | False |
| rule5b_btc1h_halve_1p0pct | 25k | 31.56 | +12.49 | 31.56 | 68.44 | 83.76 | 1033.70 | 10178.50 | 10178.50 | 9060.53 | True |
| rule5b_btc1h_halve_1p0pct | 100k | 26.05 | -3.67 | 31.16 | 68.84 | 397.47 | 6698.26 | 10178.50 | 10178.50 | 9060.53 | False |

### Job C days per rung and filter activity
| Variant | 1k | 10k | 25k | 100k | Total days | Net $ | Failing rungs | Rule events (all tiers) |
|---|---:|---:|---:|---:|---:|---:|---|---|
| rule5a_coin_filter | 780.54 | 1541.47 | 2290.90 | 26565.45 | 31178.36 | 38289.60 | 1k,100k | coin5a_paper_losses=696943, coin5a_paper_wins=225663, coin5a_recovers=15429, coin5a_skip=538083 |
| rule5b_btc1h_below_1p0pct | 635.16 | 1578.65 | 1424.30 | 8447.03 | 12085.15 | 17904.81 | 10k,100k | btc5b_block_1p0=52367 |
| rule5b_btc1h_below_1p5pct | 438.75 | 1616.43 | 1055.86 | 7118.78 | 10229.81 | 9865.18 | 10k,100k | btc5b_block_1p5=28952 |
| rule5b_btc4h_trend | 264.99 | 690.99 | 1158.05 | 651846.20 | 653960.24 | 1180584.38 | 100k | btc5b_block_4h=1637541 |
| rule5b_btc1h_halve_1p0pct | 525.92 | 1920.63 | 1033.70 | 6698.26 | 10178.50 | 9060.53 | 1k,10k,100k | btc5b_halve=6621 |

## Paper-only check
- All detail rows have paper:true, sent:false, phone_push:false: True.
- No phone pushes, no live orders, no live settings changed by this study.

## Verdict
Verdict: the fastest setup that clears every rung is baseline_all_off (Job A baseline: all six rules OFF, no filters): it reaches the first funded $100k paycheck in 3425.85 days with net $-3459.66. That beats the current stack (rules 1,2,3,4,6 ON, rule 5 OFF), which takes 8128.03 days and net $4458.95, by 4702.18 days. Every rung clears break-even for the winner (min gap +0.05 pt). This is paper-only and does not change live switches.
