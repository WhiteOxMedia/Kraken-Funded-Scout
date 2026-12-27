# Anthony's trendline + slow stochastic idea on ZECUSD (Rambo)

- Created: 2026-12-23T05:17:56+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout ZECUSD only.
- **Indicators:** Slow Stochastic 14 length, 3 for %K, 3 for %D, oversold 20, overbought 80 on 5m bars. Uptrend line through two or more confirmed swing lows with the most touches; 2-bar fractal swing lows (same as prior rounds); 0.2% zone (+/-0.2% around the line). Long only.
- **Trendline rule:** positive-slope line through two confirmed swing lows, last 30 confirmed swing lows; a touch is within +/-0.2% of the line at a swing bar; most touches wins; ties: more recent second anchor, steeper normalised slope, higher line at current bar. Rebuilt only when a new swing low confirms. A 5m close below line x 0.998 breaks the line; the line is off until a new line is built. No lookahead.
- **Tape and split:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days); old tape joined to fresh from 2026-09-21. Tune 2026-09-21..2026-11-15 (56 days), test 2026-11-16..2026-12-23 (37.0625 days). Each slice is loaded alone.
- **Part A entry:** keeper fast rule: ZEC +2.5% close move over 24 minutes, watch row, wait up to 180m for $0.10 push, buy at push price; one position greedily by signal time; own spread cost (no depth, same as keeper). All pushed entry signals are used, so row 1 reproduces the keeper walk.
- **Part A rows:** 1 keeper exit; 2 sell when %K > 80 and %K crosses below %D (5m close); 3 sell on 5m close below line x 0.998; 4 whichever of 2 or 3 first; 5 row 4 plus -1.0% stop and 180m cap (no +1.5% goal). Rows 2-4 are pure signal exits with no keeper stop or time cap; if a signal never comes the trade exits at the last valid 5m close of the slice.
- **Part B entry:** price comes within 0.2% of a valid line (bar range overlaps line +/-0.2%) -> after that slow %K dips under 20 -> after the dip %K crosses above %D; signal candle = cross-up candle; buy stop at that candle's high for the next 5m bar only (fill at max(cross high, next open) if the high reaches it); stop 0.3% under the latest confirmed swing low at the signal bar; target 2R; stop first on a same-bar tie; entry bar low counts as a stop touch; own spread cost plus 5m tape depth.
- **Contest path:** $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; full $1,000 slot, one position. Trades/net from the full greedy walk from day 0; passes, median days, floor touches and worst balance across starts every 5th day: tune 12, test 8, whole 72. Average time in trade is mean exit minute minus entry minute over the full greedy walk trades.

## Part A — ZEC — tune half (2026-09-21..2026-11-15)

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches | Avg time in trade (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) keeper exit: goal +1.5%, stop -1.0%, hold 180m | 94 | 46.8% | $14.38 | $-10.60 | 1.357 | 5/12 | 23.90 | $102.62 | $960.79 | $928.56 | 4 | 26.0 |
| 2) sell on stochastic >80 and %K cross below %D | 65 | 49.2% | $11.76 | $-11.46 | 1.026 | 1/12 | 24.59 | $-1.73 | $878.19 | $894.33 | 10 | 73.0 |
| 3) sell on 5m close below uptrend line | 45 | 42.2% | $22.72 | $-11.76 | 1.932 | 3/12 | 18.01 | $125.83 | $953.77 | $873.64 | 6 | 166.9 |
| 4) sell on whichever of 2 or 3 comes first | 68 | 45.6% | $11.42 | $-7.53 | 1.517 | 0/12 | - | $75.30 | $941.34 | $973.07 | 5 | 35.7 |
| 5) row 4 plus -1.0% stop and 180m cap | 75 | 40.0% | $11.29 | $-6.74 | 1.675 | 0/12 | - | $35.39 | $960.55 | $972.64 | 6 | 18.4 |

## Part A — ZEC — test half (2026-11-16..2026-12-23)

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches | Avg time in trade (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) keeper exit: goal +1.5%, stop -1.0%, hold 180m | 234 | 45.3% | $14.40 | $-10.60 | 1.358 | 2/8 | 5.08 | $169.95 | $962.15 | $862.23 | 6 | 10.1 |
| 2) sell on stochastic >80 and %K cross below %D | 87 | 55.2% | $18.26 | $-20.43 | 0.894 | 2/8 | 5.09 | $80.12 | $920.85 | $905.75 | 6 | 108.3 |
| 3) sell on 5m close below uptrend line | 57 | 35.1% | $49.15 | $-20.49 | 2.399 | 3/8 | 5.14 | $224.93 | $936.23 | $853.78 | 5 | 149.8 |
| 4) sell on whichever of 2 or 3 comes first | 100 | 48.0% | $19.52 | $-15.47 | 1.262 | 2/8 | 5.12 | $132.40 | $946.01 | $926.48 | 6 | 46.2 |
| 5) row 4 plus -1.0% stop and 180m cap | 133 | 35.3% | $18.32 | $-9.42 | 1.945 | 2/8 | 7.15 | $51.13 | $963.01 | $886.58 | 6 | 14.8 |

## Part A — ZEC — whole year (2026-01-01..2026-12-23)

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches | Avg time in trade (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) keeper exit: goal +1.5%, stop -1.0%, hold 180m | 1078 | 45.8% | $14.40 | $-10.57 | 1.362 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 | 15.3 |
| 2) sell on stochastic >80 and %K cross below %D | 526 | 50.6% | $15.39 | $-15.96 | 0.964 | 14/72 | 14.41 | $-56.02 | $549.53 | $194.48 | 58 | 99.7 |
| 3) sell on 5m close below uptrend line | 325 | 36.0% | $40.65 | $-18.19 | 2.235 | 16/72 | 8.61 | $971.56 | $844.09 | $544.79 | 56 | 208.2 |
| 4) sell on whichever of 2 or 3 comes first | 583 | 46.3% | $15.81 | $-13.46 | 1.175 | 14/72 | 14.41 | $54.92 | $844.09 | $396.23 | 58 | 50.8 |
| 5) row 4 plus -1.0% stop and 180m cap | 719 | 34.8% | $15.32 | $-8.51 | 1.8 | 10/72 | 19.92 | $-159.71 | $955.49 | $675.74 | 62 | 18.1 |

## Part B — ZEC entry test

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches | Avg time in trade (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Part B — tune | 132 | 33.3% | $14.90 | $-9.22 | 1.616 | 0/12 | - | $-156.22 | $939.88 | $762.82 | 11 | 113.4 |
| Part B — test | 89 | 23.6% | $23.71 | $-9.47 | 2.504 | 1/8 | 7.58 | $-145.70 | $952.37 | $853.47 | 6 | 115.1 |
| Part B — whole | 766 | 33.7% | $16.27 | $-9.21 | 1.767 | 6/72 | 15.28 | $-482.77 | $905.13 | $516.40 | 65 | 114.3 |

- **Part B setup counts:** tune: zone touches 1028, crosses 279, entries 170, missed/cancelled 109; test: zone touches 678, crosses 189, entries 114, missed/cancelled 75; whole: zone touches 6027, crosses 1623, entries 956, missed/cancelled 667.
- **Trendline counts:** tune: 2211 swing lows, 12640 bars with line, 801 breaks; test: 1471 swing lows, 8030 bars with line, 555 breaks; whole: 13573 swing lows, 79958 bars with line, 4757 breaks.

## Plain answer

- **Beat definition:** a row beats the keeper when it has more passes, or the same passes with higher net, on that half.
- **Part A:** No exit row beats the keeper on both halves. 
  - 1) keeper exit: goal +1.5%, stop -1.0%, hold 180m: keeper baseline — tune 5/12 $102.62; test 2/8 $169.95.
  - 2) sell on stochastic >80 and %K cross below %D: tune 1/12 $-1.73 vs keeper 5/12 $102.62 -> loses; test 2/8 $80.12 vs keeper 2/8 $169.95 -> loses.
  - 3) sell on 5m close below uptrend line: tune 3/12 $125.83 vs keeper 5/12 $102.62 -> loses; test 3/8 $224.93 vs keeper 2/8 $169.95 -> beats.
  - 4) sell on whichever of 2 or 3 comes first: tune 0/12 $75.30 vs keeper 5/12 $102.62 -> loses; test 2/8 $132.40 vs keeper 2/8 $169.95 -> loses.
  - 5) row 4 plus -1.0% stop and 180m cap: tune 0/12 $35.39 vs keeper 5/12 $102.62 -> loses; test 2/8 $51.13 vs keeper 2/8 $169.95 -> loses.
- **Part A go-live test:** a row would go live only if it beats the keeper on both tune and test halves. No row does. Whole-year keeper: 36/72, $939.22.
- **Part B:** Part B does not come near the keeper on passes and net in tune, test or whole year.
  - Tune: 132 trades, 0/12, $-156.22 vs keeper 5/12, $102.62.
  - Test: 89 trades, 1/8, $-145.70 vs keeper 2/8, $169.95.
  - Whole year: 766 trades, 6/72, $-482.77 vs keeper 36/72, $939.22.

## Limits

- Trendline and stochastic use 5m closes only; a stop or entry touch inside a 5m candle is not modelled except the 1m stop in Part A row 5. Stop-first on same-bar ties is conservative.
- Part B entry bar low counts as a stop touch (conservative because the buy stop may fill after the low). Part B buy-stop order is live only on the next 5m bar.
- The line is built from swing lows confirmed at the bar close, so a new line can start on the same bar as confirmation; no forward data is used.
- Depth fills in Part B apply the same 5m volume engine as the prior demand round; Part A uses own spread only, like the keeper.

Files: `sweep_out/sequence_trendline_stoch_rambo.json`, `sequence_trendline_stoch_2026_12_23.py`, this report.
