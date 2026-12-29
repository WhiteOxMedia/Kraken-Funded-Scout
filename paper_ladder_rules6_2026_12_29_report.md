# Paper ladder check with the 6 contest rules (2026-12-29) - PAPER ONLY

No live change. No restart. Old study files untouched. Every record has `paper:true`, `sent:false`, `phone_push:false`.

## Setup
- Goal +5.0%, stop -2.90%, hold 240m, bank at goal, one $5,000 slot, slots=1, size_frac=0. Base risk sizing 5% when rule 1 is OFF.
- Cost model: old study's exact per-coin round-trip table (54 coins, mean 0.3385%, median 0.2694%, range 0.0746%-2.8670%), charged half on entry and half on exit.
- Same 138 starts, 20 runs per unresolved attempt, 5-day block bootstrap, 8x cap, same seeds `sha256('2026-12-29|tier|start_day|run_idx')[:16]`.
- Runs: all 6 ON, then each single rule OFF (rule1_off ... rule6_off).
- Rule 5 poor-coin snapshot (live stand-in, 3 of 54 coins): JTOUSD, PNUTUSD, SUSD.

## Which rules the sim could not model exactly (stand-ins)
- **rule1**: modeled exactly (20% of cash-floor risk budget; slot/cash/visible caps kept)
- **rule2**: modeled exactly (size cap = (target-cash)/goal when one goal reaches target)
- **rule3**: modeled on 1m bars: trigger at high>=entry*1.025, stop becomes entry*1.0034 for the next bar; stop checked before goal; live ticker may trigger slightly earlier within a minute
- **rule4**: modeled in-sim with paper picks at the pick price (goal +5%, stop -2.9%, hold 240m); one stand-in: when a paper pick hits goal all open paper picks from that pause episode are cleared (live leaves other paper picks open)
- **rule5**: BTC 1h trend modeled causally on completed hourly closes from the same tape (EMA20<EMA50); poor-coin list is a FIXED SNAPSHOT of the live coin matrix at study time (judged>=5 and losses>wins), not a historical replay, so look-ahead is possible and some coins may be skipped from minute one
- **rule6**: not separately observable: the base engine is single-slot and never holds two open trades, so rule6_off is identical to all_on by construction

## Per-rung results (7 runs x 4 tiers)
| Run | Tier | Pass % | Break-even % | Clears BE | Gap pt | Floor hit % | Floor survival % | Cap unres % | Median days to pass | Flag >1% |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|
| all_on | 1k | 37.03 | 17.35 | True | +19.68 | 62.97 | 37.03 | 0.00 | 106.63 | False |
| all_on | 10k | 32.90 | 18.77 | True | +14.13 | 67.10 | 32.90 | 0.00 | 147.01 | False |
| all_on | 25k | 30.91 | 19.07 | True | +11.83 | 69.06 | 30.94 | 0.04 | 243.87 | False |
| all_on | 100k | 4.60 | 29.72 | False | -25.11 | 57.97 | 42.03 | 37.43 | 830.65 | True |
| rule1_off | 1k | 31.70 | 17.35 | True | +14.36 | 68.30 | 31.70 | 0.00 | 84.92 | False |
| rule1_off | 10k | 21.16 | 18.77 | True | +2.39 | 78.84 | 21.16 | 0.00 | 100.92 | False |
| rule1_off | 25k | 29.17 | 19.07 | True | +10.10 | 70.83 | 29.17 | 0.00 | 229.68 | False |
| rule1_off | 100k | 4.64 | 29.72 | False | -25.08 | 59.86 | 40.14 | 35.51 | 832.21 | True |
| rule2_off | 1k | 35.94 | 17.35 | True | +18.60 | 64.06 | 35.94 | 0.00 | 81.00 | False |
| rule2_off | 10k | 33.04 | 18.77 | True | +14.28 | 66.96 | 33.04 | 0.00 | 123.87 | False |
| rule2_off | 25k | 30.47 | 19.07 | True | +11.40 | 69.49 | 30.51 | 0.04 | 214.92 | False |
| rule2_off | 100k | 4.78 | 29.72 | False | -24.93 | 57.97 | 42.03 | 37.25 | 816.43 | True |
| rule3_off | 1k | 31.70 | 17.35 | True | +14.36 | 68.30 | 31.70 | 0.00 | 34.71 | False |
| rule3_off | 10k | 32.25 | 18.77 | True | +13.48 | 67.75 | 32.25 | 0.00 | 103.68 | False |
| rule3_off | 25k | 27.64 | 19.07 | True | +8.57 | 72.36 | 27.64 | 0.00 | 210.90 | False |
| rule3_off | 100k | 7.17 | 29.72 | False | -22.54 | 61.09 | 38.91 | 31.74 | 811.61 | True |
| rule4_off | 1k | 20.22 | 17.35 | True | +2.87 | 79.78 | 20.22 | 0.00 | 34.84 | False |
| rule4_off | 10k | 16.63 | 18.77 | False | -2.14 | 83.37 | 16.63 | 0.00 | 57.83 | False |
| rule4_off | 25k | 15.40 | 19.07 | False | -3.67 | 84.60 | 15.40 | 0.00 | 188.76 | False |
| rule4_off | 100k | 2.17 | 29.72 | False | -27.54 | 81.23 | 18.77 | 16.59 | 858.08 | True |
| rule5_off | 1k | 38.84 | 17.35 | True | +21.50 | 61.16 | 38.84 | 0.00 | 45.81 | False |
| rule5_off | 10k | 25.47 | 18.77 | True | +6.70 | 74.53 | 25.47 | 0.00 | 62.36 | False |
| rule5_off | 25k | 36.09 | 19.07 | True | +17.02 | 63.91 | 36.09 | 0.00 | 80.76 | False |
| rule5_off | 100k | 31.56 | 29.72 | True | +1.84 | 62.28 | 37.72 | 6.16 | 418.76 | True |
| rule6_off | 1k | 37.03 | 17.35 | True | +19.68 | 62.97 | 37.03 | 0.00 | 106.63 | False |
| rule6_off | 10k | 32.90 | 18.77 | True | +14.13 | 67.10 | 32.90 | 0.00 | 147.01 | False |
| rule6_off | 25k | 30.91 | 19.07 | True | +11.83 | 69.06 | 30.94 | 0.04 | 243.87 | False |
| rule6_off | 100k | 4.60 | 29.72 | False | -25.11 | 57.97 | 42.03 | 37.43 | 830.65 | True |

## Ladder per run (kept funded side)
| Run | Days to funded $100k first check | Net external cash $ | Failing rungs | Min BE gap pt | Max cap unres % |
|---|---:|---:|---|---:|---:|
| all_on | 83365.67 | 84596.56 | 100k | -25.11 | 37.43 |
| rule1_off | 82966.60 | 84647.09 | 100k | -25.08 | 35.51 |
| rule2_off | 78417.03 | 81084.60 | 100k | -24.93 | 37.25 |
| rule3_off | 53290.96 | 51354.66 | 100k | -22.54 | 31.74 |
| rule4_off | 176537.38 | 193156.84 | 10k,25k,100k | -27.54 | 16.59 |
| rule5_off | 8128.03 | 4458.95 | none | +1.84 | 6.16 |
| rule6_off | 83365.67 | 84596.56 | 100k | -25.11 | 37.43 |

### Expected days on each rung
| Run | 1k | 10k | 25k | 100k |
|---|---:|---:|---:|---:|
| all_on | 740.04 | 1861.65 | 2796.24 | 77967.74 |
| rule1_off | 691.39 | 1980.42 | 2790.93 | 77503.86 |
| rule2_off | 588.50 | 1577.88 | 2514.41 | 73736.25 |
| rule3_off | 307.91 | 1367.53 | 2708.10 | 48907.43 |
| rule4_off | 460.09 | 1470.91 | 4266.29 | 170340.09 |
| rule5_off | 328.37 | 1065.10 | 893.61 | 5840.96 |
| rule6_off | 740.04 | 1861.65 | 2796.24 | 77967.74 |

## What each rule did to the paper results (all ON vs that rule OFF)
- **Rule 1 (cushion sizing, switch `rule1_cushion_on`)**: Rule 1 (cushion sizing) made the paper results worse: with it OFF the average rung pass rate is 21.67% vs 26.36% with it ON, failing rungs 1 vs 1, min break-even gap -25.08 vs -25.11 pt, days to funded $100k check 82966.6 vs 83365.67. Anthony can turn it off with the console switch rule1_cushion_on.
- **Rule 2 (coast near finish, switch `rule2_coast_on`)**: Rule 2 (coast near finish) made the paper results worse: with it OFF the average rung pass rate is 26.06% vs 26.36% with it ON, failing rungs 1 vs 1, min break-even gap -24.93 vs -25.11 pt, days to funded $100k check 78417.03 vs 83365.67. Anthony can turn it off with the console switch rule2_coast_on.
- **Rule 3 (break-even stop, switch `rule3_breakeven_on`)**: Rule 3 (break-even stop) made the paper results worse: with it OFF the average rung pass rate is 24.69% vs 26.36% with it ON, failing rungs 1 vs 1, min break-even gap -22.54 vs -25.11 pt, days to funded $100k check 53290.96 vs 83365.67. Anthony can turn it off with the console switch rule3_breakeven_on.
- **Rule 4 (losing-streak breaker, switch `rule4_streak_on`)**: Rule 4 (losing-streak breaker) did not make the paper results worse: with it OFF the average rung pass rate is 13.61% vs 26.36% ON, failing rungs 3 vs 1, min break-even gap -27.54 vs -25.11 pt.
- **Rule 5 (coin + BTC 1h filter, switch `rule5_filter_on`)**: Rule 5 (coin + BTC 1h filter) made the paper results worse: with it OFF the average rung pass rate is 32.99% vs 26.36% with it ON, failing rungs 0 vs 1, min break-even gap +1.84 vs -25.11 pt, days to funded $100k check 8128.03 vs 83365.67. Anthony can turn it off with the console switch rule5_filter_on.
- **Rule 6 (max 1 open trade, switch `rule6_one_open_on`)**: Rule 6 (max 1 open trade) is already enforced by the single-slot engine; turning it off gives identical results in this paper sim (stand-in).

## Paper-only check
- All detail rows have paper:true, sent:false, phone_push:false: True.
- No phone pushes, no live orders, no live settings changed by this study.
