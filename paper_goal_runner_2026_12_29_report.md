# Paper goal-plus-runner vs plain bank-at-goal (2026-12-29) - PAPER ONLY

No live change. No restart. Old paper files untouched. Every record has `paper:true`, `sent:false`, `phone_push:false`; no phone pushes.

## Setup
- All 6 contest rules ON. Goal +5.0%, stop -2.90%, hold 240m, one $5,000 slot, slots=1, size_frac=0, same funded side kept.
- Cost model: old study's exact per-coin round-trip table (54 coins, mean 0.3385%), charged half on entry and half on exit. Runner pays its own exit spread.
- Same 138 starts, 20 runs per unresolved attempt, 5-day block bootstrap, 8x cap, same seeds `sha256('2026-12-29|tier|start_day|run_idx')[:16]`.
- Same poor-coin snapshot as rules6 study (live stand-in, 3 of 54 coins): JTOUSD, PNUTUSD, SUSD.
- Cells: baseline plain bank at goal; runner20_a; runner20_b; runner25_a; runner25_b. At goal, bank (1-r), keep r. Variant a stop fixed at goal; variant b once goal+2% is hit, stop moves to goal+1%, then trails 1% behind peak. If one full goal exit would pass the contest target, bank the whole position and keep no runner.

## Stand-ins and modeling notes
- **setup**: same tape, 138 starts, 20 runs per unresolved attempt, 5-day block bootstrap, 8x cap, seeds sha256('2026-12-29|tier|start_day|run_idx')[:16]; all 6 contest rules ON; same funded side kept
- **baseline**: plain bank at goal: whole position exits at max(open, goal), as in rules6 all_on
- **runner_touchdown**: on the first bar with high >= goal: bank (1-r) at max(open, goal), keep r at goal price; runner stop checks start on the NEXT bar; runner high-water starts at touchdown high. Because the stop starts next bar, a touchdown bar that closes below goal can stop the runner at the next open below goal, and a goal bar that opens above goal banks at open while the runner stop stays at goal; this can make average extra profit negative
- **runner_stop**: runner exit is a stop fill at min(open, stop) on any later bar, with its own per-coin exit spread (half the 0.3385% mean round trip); variant a stop fixed at goal price; variant b when high reaches goal*1.02 (2% past goal price) the stop becomes max(goal*1.01, 0.99*peak) for the NEXT bar, then trails 1% behind peak high
- **runner_hold**: runner is still part of the 240m trade: if no stop before entry_i+240m it exits at that bar close with exit spread
- **runner_no_runner**: if the coast-to-finish rule sees that one goal hit would pass the contest (cash before entry*(1+goal) >= target), or a full goal exit at max(open, goal) would reach the target, the whole position banks at goal and no runner is kept
- **runner_spread**: entry spread paid on full original position; banked part and runner each pay exit spread on their own proceeds
- **runner_target_floor**: if runner equity reaches contest target or floor at a close, runner exits at that close (same base-engine convention); runner floor flush counts as floor exit, not stop; at 8x cap an open runner is marked at close and counted as open_end / ran on
- **rule4**: goal touchdown counts as a non-stop exit for the losing-streak breaker; a later runner stop does not add a losing stop because the trade already banked profit (stand-in choice)
- **past_goal_measure**: percent past goal is measured on max high after touchdown: (peak high / goal price - 1)*100; exit past goal also recorded
- **extra_profit**: extra profit = runner exit proceeds minus what the runner share would have received if banked at touchdown fill max(open, goal), after the runner exit spread; percent of ticket uses full initial trade size N at entry; percent of runner stake also recorded
- **ticket_size**: ticket = full initial trade notional N (USD) at entry
- **poor_coin_snapshot**: same fixed poor-coin snapshot as rules6 study (live coin matrix stand-in, not historical); BTC 1h trend modeled causally on completed hourly closes
- **rule6**: single-slot engine already enforces max 1 open trade

- **Reading the runner table**: extra profit is measured against banking the runner share at the touchdown fill max(open, goal). Because the runner stop checks start on the next bar and fills at min(open, stop), a touchdown bar that closes below goal, or a goal bar that opens above goal, can make average extra negative even when median past-goal MFE is positive. Percent past goal uses the peak high after touchdown; exit past goal is recorded separately in the JSON. Variant b trigger is goal price *1.02 and its raised stop is goal price *1.01.

## Per-rung results (5 cells x 4 tiers)
| Cell | Tier | Pass % | Break-even % | Clears BE | Gap pt | Floor hit % | Floor survival % | Cap unres % | Median days to pass | Flag >1% |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|
| baseline | 1k | 37.03 | 17.35 | True | +19.68 | 62.97 | 37.03 | 0.00 | 106.63 | False |
| baseline | 10k | 32.90 | 18.77 | True | +14.13 | 67.10 | 32.90 | 0.00 | 147.01 | False |
| baseline | 25k | 30.91 | 19.07 | True | +11.83 | 69.06 | 30.94 | 0.04 | 243.87 | False |
| baseline | 100k | 4.60 | 29.72 | False | -25.11 | 57.97 | 42.03 | 37.43 | 830.65 | True |
| runner20_a | 1k | 34.49 | 17.35 | True | +17.15 | 65.51 | 34.49 | 0.00 | 89.76 | False |
| runner20_a | 10k | 35.18 | 18.77 | True | +16.41 | 64.82 | 35.18 | 0.00 | 154.40 | False |
| runner20_a | 25k | 33.62 | 19.07 | True | +14.55 | 66.23 | 33.77 | 0.14 | 262.53 | False |
| runner20_a | 100k | 3.37 | 29.72 | False | -26.35 | 54.35 | 45.65 | 42.28 | 859.68 | True |
| runner20_b | 1k | 26.88 | 17.35 | True | +9.54 | 73.12 | 26.88 | 0.00 | 112.92 | False |
| runner20_b | 10k | 15.58 | 18.77 | False | -3.19 | 84.38 | 15.62 | 0.04 | 140.91 | False |
| runner20_b | 25k | 15.54 | 19.07 | False | -3.53 | 84.38 | 15.62 | 0.07 | 269.76 | False |
| runner20_b | 100k | 0.65 | 29.72 | False | -29.06 | 76.96 | 23.04 | 22.39 | 877.07 | True |
| runner25_a | 1k | 34.09 | 17.35 | True | +16.75 | 65.91 | 34.09 | 0.00 | 90.02 | False |
| runner25_a | 10k | 34.64 | 18.77 | True | +15.87 | 65.36 | 34.64 | 0.00 | 154.92 | False |
| runner25_a | 25k | 33.04 | 19.07 | True | +13.97 | 66.78 | 33.22 | 0.18 | 264.50 | False |
| runner25_a | 100k | 3.12 | 29.72 | False | -26.60 | 54.75 | 45.25 | 42.14 | 866.50 | True |
| runner25_b | 1k | 26.45 | 17.35 | True | +9.10 | 73.55 | 26.45 | 0.00 | 112.92 | False |
| runner25_b | 10k | 15.25 | 18.77 | False | -3.51 | 84.71 | 15.29 | 0.04 | 143.13 | False |
| runner25_b | 25k | 15.00 | 19.07 | False | -4.07 | 84.93 | 15.07 | 0.07 | 269.08 | False |
| runner25_b | 100k | 0.62 | 29.72 | False | -29.10 | 78.30 | 21.70 | 21.09 | 869.76 | True |

## Runner behavior per cell and tier
| Cell | Tier | Runner wins | No-runner goal wins | Mean % past goal | Median % past goal | Hit stop % | Ran on % | Extra $ per runner win | Extra % full ticket |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 1k | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| baseline | 10k | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| baseline | 25k | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| baseline | 100k | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| runner20_a | 1k | 76604 | 8714 | 1.66 | 0.31 | 94.33 | 5.67 | -0.076 | 0.0019 |
| runner20_a | 10k | 93523 | 13178 | 1.67 | 0.31 | 94.42 | 5.58 | -1.031 | -0.0033 |
| runner20_a | 25k | 141385 | 30721 | 1.77 | 0.31 | 94.22 | 5.78 | -1.839 | 0.0010 |
| runner20_a | 100k | 582930 | 33961 | 1.85 | 0.31 | 94.01 | 5.99 | -2.213 | 0.0046 |
| runner20_b | 1k | 92277 | 6361 | 1.30 | 0.31 | 99.38 | 0.62 | -0.059 | -0.0246 |
| runner20_b | 10k | 125426 | 5430 | 1.41 | 0.31 | 99.32 | 0.68 | -0.610 | -0.0255 |
| runner20_b | 25k | 168561 | 13189 | 1.45 | 0.31 | 99.29 | 0.71 | -1.365 | -0.0246 |
| runner20_b | 100k | 502142 | 6060 | 1.51 | 0.31 | 99.21 | 0.79 | -1.962 | -0.0253 |
| runner25_a | 1k | 76971 | 8652 | 1.66 | 0.31 | 94.34 | 5.66 | -0.094 | 0.0021 |
| runner25_a | 10k | 94883 | 12780 | 1.68 | 0.31 | 94.43 | 5.57 | -1.278 | -0.0045 |
| runner25_a | 25k | 141517 | 29931 | 1.77 | 0.31 | 94.23 | 5.77 | -2.298 | 0.0011 |
| runner25_a | 100k | 581723 | 32336 | 1.85 | 0.31 | 94.01 | 5.99 | -2.767 | 0.0059 |
| runner25_b | 1k | 92893 | 6183 | 1.29 | 0.31 | 99.38 | 0.62 | -0.075 | -0.0308 |
| runner25_b | 10k | 125533 | 5279 | 1.41 | 0.31 | 99.32 | 0.68 | -0.771 | -0.0321 |
| runner25_b | 25k | 168412 | 12751 | 1.45 | 0.31 | 99.29 | 0.71 | -1.701 | -0.0309 |
| runner25_b | 100k | 496407 | 5522 | 1.51 | 0.31 | 99.21 | 0.79 | -2.450 | -0.0317 |

Definitions: runner wins are goal touchdowns that kept a runner. Mean/median past goal are max high after touchdown vs goal price. Ran on = did not hit runner stop (hold, contest target, floor, or still open at cap). Extra profit subtracts what the runner share would have banked at goal, after the runner exit spread; percent of full initial ticket N.

### Runner exits and high-water details (ladder aggregate)
| Cell | Runner wins | Mean % past goal | Median % past goal | Hit stop % | Ran on % | Hold exit % | Contest target % | Open at cap % | Extra $/runner win | Extra % ticket | Extra % runner stake |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| runner20_a | 894442 | 1.80 | 0.31 | 94.12 | 5.88 | 5.88 | 0.00 | 0.00 | -1.848 | 0.0030 | 0.0150 |
| runner20_b | 888406 | 1.46 | 0.31 | 99.26 | 0.74 | 0.74 | 0.00 | 0.00 | -1.460 | -0.0251 | -0.1256 |
| runner25_a | 895094 | 1.80 | 0.31 | 94.12 | 5.88 | 5.88 | 0.00 | 0.00 | -2.305 | 0.0037 | 0.0148 |
| runner25_b | 883245 | 1.46 | 0.31 | 99.26 | 0.74 | 0.74 | 0.00 | 0.00 | -1.818 | -0.0315 | -0.1260 |

## Ladder per cell (kept funded side)
| Cell | Days to funded $100k first check | Net external cash $ | Failing rungs | Min BE gap pt | Max cap unres % | Flag >1% |
|---|---:|---:|---|---:|---:|---|
| baseline | 83365.67 | 84596.56 | 100k | -25.11 | 37.43 | 100k |
| runner20_a | 115415.52 | 118579.55 | 100k | -26.35 | 42.28 | 100k |
| runner20_b | 590791.10 | 656065.32 | 10k,25k,100k | -29.06 | 22.39 | 100k |
| runner25_a | 125423.00 | 129058.19 | 100k | -26.60 | 42.14 | 100k |
| runner25_b | 620130.88 | 695210.30 | 10k,25k,100k | -29.10 | 21.09 | 100k |

### Expected days on each rung
| Cell | 1k | 10k | 25k | 100k |
|---|---:|---:|---:|---:|
| baseline | 740.04 | 1861.65 | 2796.24 | 77967.74 |
| runner20_a | 672.86 | 1830.22 | 2768.43 | 110144.01 |
| runner20_b | 1059.80 | 3665.90 | 5981.83 | 580083.57 |
| runner25_a | 682.08 | 1863.29 | 2834.58 | 120043.06 |
| runner25_b | 1076.51 | 3799.40 | 6178.19 | 609076.77 |

## Cell vs baseline comparison
| Cell | Avg pass % (base / cell) | Failing rungs (base / cell) | Min BE gap pt (base / cell) | Days to funded 100k (base / cell) | 100k pass Δ pp | 100k gap Δ pt | 100k cap Δ pp |
|---|---|---|---|---|---:|---:|---:|
| runner20_a | 26.36 / 26.67 | 100k / 100k | -25.11 / -26.35 | 83365.67 / 115415.52 | -1.23 | -1.23 | +4.86 |
| runner20_b | 26.36 / 14.66 | 100k / 10k,25k,100k | -25.11 / -29.06 | 83365.67 / 590791.10 | -3.95 | -3.95 | -15.04 |
| runner25_a | 26.36 / 26.22 | 100k / 100k | -25.11 / -26.60 | 83365.67 / 125423.00 | -1.49 | -1.49 | +4.71 |
| runner25_b | 26.36 / 14.33 | 100k / 10k,25k,100k | -25.11 / -29.10 | 83365.67 / 620130.88 | -3.99 | -3.99 | -16.34 |

## What the runner does to the 100k rung (the bottleneck)
- baseline: pass 4.60% (BE 29.72%, gap -25.11 pt), cap-unresolved 37.43%, median days 830.65, ladder days 83365.67 [FLAG >1% cap]
- runner20_a: pass 3.37% (BE 29.72%, gap -26.35 pt), cap-unresolved 42.28%, median days 859.68, ladder days 115415.52 [FLAG >1% cap]
- runner20_b: pass 0.65% (BE 29.72%, gap -29.06 pt), cap-unresolved 22.39%, median days 877.07, ladder days 590791.10 [FLAG >1% cap]
- runner25_a: pass 3.12% (BE 29.72%, gap -26.60 pt), cap-unresolved 42.14%, median days 866.50, ladder days 125423.00 [FLAG >1% cap]
- runner25_b: pass 0.62% (BE 29.72%, gap -29.10 pt), cap-unresolved 21.09%, median days 869.76, ladder days 620130.88 [FLAG >1% cap]

**Plain English verdict:** Drop the runner and keep plain bank at goal. No runner cell improves the 100k bottleneck: the best runner cell (20% variant a) has 100k pass rate 3.37% vs 4.60% baseline, gap -26.35 pt vs -25.11 pt, cap-unresolved 42.28% vs 37.43%, and ladder days to funded $100k check 115415.52 vs 83365.67.

## Flagged cells over 1% cap-unresolved
- baseline 100k: cap-unresolved 37.43% (over 1%).
- runner20_a 100k: cap-unresolved 42.28% (over 1%).
- runner20_b 100k: cap-unresolved 22.39% (over 1%).
- runner25_a 100k: cap-unresolved 42.14% (over 1%).
- runner25_b 100k: cap-unresolved 21.09% (over 1%).

## Paper-only check
- All checked detail/ladder/boot/verdict rows have paper:true, sent:false, phone_push:false: True.
- No phone pushes, no live orders, no live settings changed, no restart by this study.
