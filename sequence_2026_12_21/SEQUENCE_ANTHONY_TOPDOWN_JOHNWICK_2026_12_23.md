# Anthony's top-down method: daily 50-day bias, 5m John Wick, opening-range targets (Rocky)

- Created: 2026-12-23T04:24:53+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from `spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).
- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.
- Daily history for tune and test comes from the whole tape (old tape from 2026-01-01), so the 50-day average and ATR(14) are warm at the start of both halves.

## Choices made before the run

- Daily bias: UTC daily candles from valid 1m bars; long only when last completed daily close > 50-day simple average; fewer than 50 completed days -> no trade.
- Daily ATR: Daily ATR(14) = mean true range of the 14 completed UTC daily bars before the current UTC day; no lookahead.
- John Wick candle: 5m range > 0; body = |close-open| <= 35% of range; lower wick = min(open,close)-low >= 2x body (3x version also tested); close < close 5 bars ago; low is the lowest low of the 5-candle stretch ending here; close above that low.
- Entry: Arm JW while flat under long bias; first later 5m candle in the same UTC day and same NY date with high > JW high; buy at JW high, or open on a gap above. Close below JW low before entry voids. Setup expires at UTC day end or NY date change. One position, no swap.
- Stop: JW low x 0.999 (0.1% under the JW low), fixed.
- Targets: OR high = high of NY date 9:30-10:00 ET 5m bars; 1:2 = entry + 2 x (entry - stop); IB mid = midpoint of NY date 9:30-10:30 ET high and low. NY time uses America/New_York with DST; OR usable from 10:00 ET, IB from 10:30 ET; JW before target range complete is skipped; target fixed at entry.
- ATR skip: Skip when target price - entry price > daily ATR(14). First break of JW high is the only trigger; a skip drops the setup. OR/IB target at or below entry also skips.
- Same-bar rule: Stop checked before target on a same-bar tie, including the entry bar. No time cap. Positions open at tape end not counted.
- Fresh start: A fresh start only takes setups whose JW candle is at or after the start minute. Daily history for tune/test comes from the whole tape (old tape from 2026-01-01).
- Versions: 2x and 3x John Wick x three targets (OR high, 1:2, IB mid) = 6 versions, tested on ZEC tune/test/whole.
- Best version: Picked on the ZEC tune half only by passes, net, fewer floor touches, fewer trades. Diagnostics with bias/ATR off are not rule choices.

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)

| Version | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET | 54 | 17 | 37 | 31.5% | +2.00 | -0.69 | 0/12 | - | $85.22 | $943.85 | 4 | 1 | 1.8 |
| jw2_ib_mid — John Wick 2x wick, IB mid 9:30-10:30 ET | 61 | 20 | 41 | 32.8% | +1.84 | -0.76 | 0/12 | - | $54.26 | $928.61 | 4 | 1 | 1.6 |
| jw3_or_high — John Wick 3x wick, NY opening range high 9:30-10:00 ET | 64 | 14 | 50 | 21.9% | +2.47 | -0.65 | 0/12 | - | $21.74 | $971.32 | 6 | 2 | 3.0 |
| jw2_or_high — John Wick 2x wick, NY opening range high 9:30-10:00 ET | 79 | 19 | 60 | 24.1% | +1.99 | -0.70 | 0/12 | - | -$41.47 | $926.41 | 7 | 2 | 2.5 |
| jw2_r2 — John Wick 2x wick, 1:2 reward against stop | 182 | 68 | 114 | 37.4% | +0.95 | -0.66 | 0/12 | - | -$107.26 | $885.52 | 8 | 0 | 0.0 |
| jw3_r2 — John Wick 3x wick, 1:2 reward against stop | 146 | 50 | 96 | 34.2% | +0.94 | -0.63 | 0/12 | - | -$137.91 | $854.87 | 8 | 0 | 0.0 |
| Keeper (1m fast rule) | 100 | 46 | 54 | 46.0% | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 | - | - |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a version)

| Version | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| jw2_ib_mid — John Wick 2x wick, IB mid 9:30-10:30 ET | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| jw3_or_high — John Wick 3x wick, NY opening range high 9:30-10:00 ET | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| jw2_or_high — John Wick 2x wick, NY opening range high 9:30-10:00 ET | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| jw2_r2 — John Wick 2x wick, 1:2 reward against stop | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| jw3_r2 — John Wick 3x wick, 1:2 reward against stop | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| Keeper (1m fast rule) | 276 | 141 | 135 | 51.1% | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 | - | - |

- All six versions took 0 trades on the test half: ZEC's daily close stayed below its 50-day simple average on every test-half day (0 of 10,670 five-minute bars bias long; 10,670 bars had daily history). The keeper made 3/8 passes and +$598.17 on the same half.
## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)

| Version | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET | 222 | 67 | 155 | 30.2% | +1.42 | -0.65 | 5/72 | 16.22 | -$59.83 | $798.80 | 50 | 2 | 0.9 |
| jw2_ib_mid — John Wick 2x wick, IB mid 9:30-10:30 ET | 274 | 84 | 190 | 30.7% | +1.35 | -0.68 | 3/72 | 13.87 | -$168.97 | $705.38 | 53 | 3 | 1.1 |
| jw3_or_high — John Wick 3x wick, NY opening range high 9:30-10:00 ET | 273 | 70 | 203 | 25.6% | +1.68 | -0.64 | 3/72 | 14.08 | -$129.04 | $776.95 | 55 | 3 | 1.1 |
| jw2_or_high — John Wick 2x wick, NY opening range high 9:30-10:00 ET | 334 | 86 | 248 | 25.8% | +1.58 | -0.67 | 0/72 | - | -$304.57 | $663.32 | 59 | 4 | 1.2 |
| jw2_r2 — John Wick 2x wick, 1:2 reward against stop | 985 | 359 | 626 | 36.5% | +0.99 | -0.64 | 1/72 | 12.16 | -$491.38 | $501.40 | 60 | 2 | 0.2 |
| jw3_r2 — John Wick 3x wick, 1:2 reward against stop | 786 | 277 | 509 | 35.2% | +1.01 | -0.62 | 2/72 | 28.53 | -$380.93 | $611.41 | 59 | 2 | 0.2 |
| Keeper (1m fast rule) | 1236 | 592 | 644 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | - | - |

- **Best version by the tune half:** **jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET**. Tune 0/12, $85.22; test 0/8, $0.00; whole year 5/72, -$59.83, 50 floor touches, worst balance $798.80 on 222 trades.

## 4. Funnel and ATR skips (ZECUSD whole year, all versions)

| Version | JW candles (bias long / all) | Bias-long bars % | Signals armed | Target not ready at JW | Target below entry | Voided before entry | Entry triggers | ATR skips | ATR skip % of checks | Entries | Target hits / stop exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| jw3_ib_mid | 1287 / 2750 | 52.0 | 614 | 510 | 237 | 141 | 461 | 2 | 0.9 | 222 | 70 / 152 |
| jw2_ib_mid | 1757 / 3847 | 52.0 | 794 | 689 | 314 | 186 | 591 | 3 | 1.1 | 274 | 87 / 187 |
| jw3_or_high | 1287 / 2750 | 52.0 | 615 | 471 | 188 | 139 | 464 | 3 | 1.1 | 273 | 72 / 201 |
| jw2_or_high | 1757 / 3847 | 52.0 | 793 | 634 | 250 | 188 | 588 | 4 | 1.2 | 334 | 89 / 245 |
| jw2_r2 | 1757 / 3847 | 52.0 | 1314 | 0 | 0 | 311 | 987 | 2 | 0.2 | 985 | 359 / 626 |
| jw3_r2 | 1287 / 2750 | 52.0 | 1025 | 0 | 0 | 225 | 788 | 2 | 0.2 | 786 | 277 / 509 |

| Best version / half | Trades | Win rate | Break-even WR % | Avg win % | Avg loss % | Target / stop | Avg target dist % | Avg target / ATR | ATR skips | ATR skip % | Entries |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| jw3_ib_mid tune | 54 | 31.5% | 25.6 | +2.00 | -0.69 | 17 / 37 | 2.83 | 0.28 | 1 | 1.8 | 54 |
| jw3_ib_mid test | 0 | - | - | - | - | 0 / 0 | - | - | 0 | - | 0 |
| jw3_ib_mid whole | 222 | 30.2% | 31.5 | +1.42 | -0.65 | 70 / 152 | 2.37 | 0.26 | 2 | 0.9 | 222 |

- ATR rule: skipped 2 of 224 target-valid entry triggers on the whole year (0.9%), 0 of 0 on the test half (-%), and 1 of 55 on the tune half (1.8%).
- Daily context (ZEC whole tape): 357 UTC days, 357 with daily bars, 307 with a 50-day average, 159 of those bias long, 343 with ATR(14).

## 5. Diagnostics for the best version (ZECUSD; not rule choices)

| Diagnostic | Tune passes | Tune net $ | Tune trades | Test passes | Test net $ | Test trades | Whole passes | Whole net $ | Whole trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| base — rule as tested (bias + ATR skip) | 0/12 | $85.22 | 54 | 0/8 | $0.00 | 0 | 5/72 | -$59.83 | 222 |
| no_bias — daily bias filter off | 0/12 | $73.21 | 107 | 0/8 | -$197.78 | 65 | 9/72 | -$222.72 | 502 |
| no_atr — ATR skip off | 0/12 | $70.53 | 55 | 0/8 | $0.00 | 0 | 5/72 | -$91.52 | 224 |
| no_bias_no_atr — daily bias filter off and ATR skip off | 0/12 | -$52.32 | 111 | 0/8 | -$222.61 | 66 | 12/72 | -$298.25 | 533 |

## 6. All 13 contest coins — whole year with the best version

- Best version applied to every coin: **jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET** on 5-minute candles.

| Coin | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | Keeper passes | Keeper net $ | Beats keeper |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| UNIUSD | 145 | 48 | 97 | 33.1% | +1.34 | -0.52 | 44/72 | 146.81 | $132.55 | $980.25 | 10 | 4 | 3/72 | $61.93 | yes |
| TAOUSD | 189 | 60 | 129 | 31.8% | +1.19 | -0.55 | 17/72 | 45.05 | -$0.52 | $906.00 | 38 | 4 | 9/72 | -$23.75 | yes |
| NEARUSD | 211 | 67 | 144 | 31.8% | +1.39 | -0.63 | 9/72 | 16.95 | $25.78 | $926.81 | 52 | 7 | 20/72 | $284.49 | no |
| ADAUSD | 157 | 57 | 100 | 36.3% | +0.92 | -0.46 | 5/72 | 32.62 | $64.39 | $895.19 | 49 | 2 | 11/72 | $24.44 | no |
| ZECUSD | 222 | 67 | 155 | 30.2% | +1.42 | -0.65 | 5/72 | 16.22 | -$59.83 | $798.80 | 50 | 2 | 35/72 | $1,684.86 | no |
| ETHUSD | 197 | 88 | 109 | 44.7% | +0.49 | -0.33 | 0/72 | - | $68.85 | $983.45 | 8 | 5 | 61/72 | $453.78 | no |
| AVAXUSD | 119 | 40 | 79 | 33.6% | +0.89 | -0.45 | 0/72 | - | $0.40 | $883.70 | 55 | 0 | 49/72 | $304.65 | no |
| TRXUSD | 149 | 66 | 83 | 44.3% | +0.21 | -0.18 | 0/72 | - | -$11.74 | $985.66 | 24 | 7 | 0/72 | -$44.89 | yes |
| SUIUSD | 148 | 42 | 106 | 28.4% | +1.20 | -0.50 | 0/72 | - | -$31.30 | $895.65 | 47 | 0 | 47/72 | $522.01 | no |
| BTCUSD | 199 | 71 | 128 | 35.7% | +0.40 | -0.26 | 0/72 | - | -$49.26 | $947.51 | 57 | 2 | 0/72 | -$30.18 | no |
| XRPUSD | 129 | 38 | 91 | 29.5% | +0.60 | -0.33 | 0/72 | - | -$70.93 | $912.30 | 55 | 3 | 19/72 | -$115.74 | no |
| SOLUSD | 168 | 53 | 115 | 31.6% | +0.50 | -0.34 | 0/72 | - | -$123.11 | $859.59 | 51 | 1 | 6/72 | -$6.99 | no |
| HYPEUSD | 265 | 77 | 188 | 29.1% | +0.95 | -0.49 | 0/72 | - | -$195.92 | $735.47 | 51 | 5 | 31/72 | $273.13 | no |

- **Best three coins by passes:** 1. UNIUSD 44/72 passes, $132.55, 10 floor touches, 145 trades, worst balance $980.25, ATR skips 4 (keeper 3/72, $61.93); 2. TAOUSD 17/72 passes, -$0.52, 38 floor touches, 189 trades, worst balance $906.00, ATR skips 4 (keeper 9/72, -$23.75); 3. NEARUSD 9/72 passes, $25.78, 52 floor touches, 211 trades, worst balance $926.81, ATR skips 7 (keeper 20/72, $284.49).

## 7. Verdict: does it beat the keeper? Which part fails?

- **Plain answer:** No. No version beats the keeper on the tune half, the test half or the whole year.
- Best version jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET: tune 0/12, $85.22; test 0/8, $0.00; whole 5/72, -$59.83 (keeper whole 35/72, $1,684.86).
- Tune half: closest by rank is jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET: 0/12 passes vs keeper 5/12 (gap -5); net $85.22 vs $89.63 (gap -$4.41).
- Test half: closest by rank is jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET: 0/8 passes vs keeper 3/8 (gap -3); net $0.00 vs $598.17 (gap -$598.17).
- Whole year: closest by rank is jw3_ib_mid — John Wick 3x wick, IB mid 9:30-10:30 ET: 5/72 passes vs keeper 35/72 (gap -30); net -$59.83 vs $1,684.86 (gap -$1,744.69).
- On the 13-coin whole year with jw3_ib_mid, it beats its coin keeper row on 3 of 13 coins by the rank key: TAOUSD 17/72 -$0.52 vs keeper 9/72 -$23.75; TRXUSD 0/72 -$11.74 vs keeper 0/72 -$44.89; UNIUSD 44/72 $132.55 vs keeper 3/72 $61.93.
- **Which part fails:** two parts. First, the daily filter blocks the whole test half: ZEC's daily close was below its 50-day average on all test days (0 of 10,670 five-minute bars bias long; tune 46.5%, whole year 52.0% of bars with history). Every version took 0 trades on the test half (0/8) while the keeper made 3/8 and +$598.17. With the daily filter off, the best version takes 65 test trades and still ends at -$197.78 (0/8); whole year it gets 9/72 and -$222.72 (502 trades) against 5/72 and -$59.83 with the filter on.
- **John Wick entry and target:** with the bias long, the best version sees 1,287 John Wick candles of 2,750, arms 614, and enters 222. Whole year it wins 30.2% (67/222) against 31.5% needed at average win +1.42% and average loss -0.65%; 70 targets vs 152 stops. At the 3x wick, the three whole-year targets: ib_mid 30.2% win rate vs 31.5% needed, -$59.83, 5/72; or_high 25.6% win rate vs 27.7% needed, -$129.04, 3/72; r2 35.2% win rate vs 38.2% needed, -$380.93, 2/72. IB mid is the best target, but it is still about 1.3 points under break-even on the whole year and its tune net ($85.22) is just under the keeper's ($89.63) while passing 0/12 against the keeper's 5/12.
- **ATR skip:** skipped only 2 of 224 target-valid entry triggers on the whole year (0.9%), 1 of 55 on the tune half, and 0 on the test half. With the ATR skip off, tune is $70.53 and whole year is -$91.52 (vs $85.22 and -$59.83 with it on). The ATR skip is not the cause.
- **Plain diagnosis:** the daily filter is the direct blocker on the test half (it blocks every trade, and with it off the test half still loses); when trades happen, the John Wick entry does not clear break-even with any target. IB mid is the best target and closest to the keeper, but the rule is not a keeper beater.

## Limits

- Daily bias and ATR use only completed UTC daily candles; the first 50 UTC days of the whole tape have no 50-day average, so no bias-long trades there in the base rule. Tune/test use the old tape history and are warm.
- New York opening range/IB uses America/New_York with DST. OR high is only known from 10:00 ET and IB mid from 10:30 ET; John Wick signals before the range is complete are skipped. OR/IB target is fixed at entry and belongs to the entry's New York date.
- Setup expires at the end of the signal's UTC day or New York date change. The first break of the John Wick high is the only trigger; an ATR skip or target-at/below-entry skip drops the setup.
- Stop is checked before target on a same-bar tie, including the entry bar. Stop fills at the stop level, not a worse gap price; target fills at the target price. Depth excess sells at the bar low.
- One position, no swap; after an exit, a new John Wick candle is needed. Fresh starts only take setups whose John Wick candle is at or after the start minute. Positions open at tape end are not counted.
- Whole-year starts share overlapping days; test half is the only out-of-sample check. The full-walk worst balance keeps the $1,000 slot even below $970.
- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).
- Diagnostics with the daily bias off or the ATR skip off are for diagnosis only and are not rule choices.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_topdown_johnwick_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_topdown_johnwick_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_TOPDOWN_JOHNWICK_2026_12_23.md` — this report.
