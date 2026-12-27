# Anthony's top-down John Wick rule: filter and entry-condition variant round (Rocky)

- Created: 2026-12-23T04:34:09+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. Edge-only notes go to `sandbox/coin_prediction_models.json` for single-coin winners; no active rule is changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from `spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).
- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.

## Choices made before the run

- Fixed entry: 5m John Wick 3x lower wick: body <= 35% of range; lower wick >= 3x body; close < close 5 bars ago; low is lowest of the 5-candle stretch; close above that low.
- Entry rule: First later 5m candle in same UTC day and NY date with high > JW high; buy at JW high or gap open. Close below JW low before entry voids. Expires at UTC day end or NY date change. One position, no swap.
- Stop and target: Stop = JW low x 0.999; target = IB mid of NY date 9:30-10:30 ET high/low, usable from 10:30 ET; target fixed at entry; stop first on same-bar tie including entry bar.
- ATR skip: Kept in all rows: skip when target price - entry price > daily ATR(14) from 14 completed UTC daily bars; first break of JW high is the only trigger; skip drops setup.
- Filter daily50: Last completed UTC daily close > 50-day simple average.
- Filter daily20: Last completed UTC daily close > 20-day simple average.
- Filter sma200: 5m close at the John Wick candle > 200-candle simple average of 5m closes; whole-tape 5m history so tune/test are warm.
- Filter none: No trend filter.
- Extra condition volume: Break candle volume > 1.5x average volume of the 20 completed 5m candles before the break candle; if the first break fails, setup dropped.
- Extra condition level: Level from highs and lows of the 200 completed 5m candles before the JW candle; cluster touches within 0.2% of each other (anchor cluster low), at least 2 touches, level = cluster mean; JW low within 0.3% of a level.
- Extra condition time: Break must occur 1 to 3 5m candles after the JW candle; otherwise setup expires.
- Selection: Best filter picked on ZEC tune half by passes, net, fewer floor touches, fewer trades; three extra rows run on that filter; best version overall picked on ZEC tune half by the same rank key; that row runs on all 13 coins whole year.
- Fresh start: A fresh start only takes setups whose JW candle is at or after the start minute. Daily/5m history for tune/test comes from the whole tape.
- Fills: Entry depth excess at bar high, exit excess at bar low; stop fills at stop; spread from spread_table.json; full $1,000 slot.

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)

| Row | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| daily50 — daily 50-day average (as tested) | 54 | 17 | 37 | 31.5% | +2.00 | -0.69 | 0/12 | - | $85.22 | $943.85 | 4 | 1 | 1.8 |
| none — no trend filter at all | 107 | 32 | 75 | 29.9% | +1.84 | -0.69 | 0/12 | - | $73.21 | $943.85 | 11 | 7 | 6.1 |
| daily20 — daily 20-day average | 52 | 16 | 36 | 30.8% | +1.95 | -0.68 | 0/12 | - | $67.21 | $947.34 | 3 | 2 | 3.7 |
| daily50+within3 — daily 50-day average (as tested) + break within 3 candles of John Wick | 54 | 16 | 38 | 29.6% | +1.85 | -0.64 | 0/12 | - | $50.73 | $958.69 | 4 | 1 | 1.8 |
| daily50+level0p3 — daily 50-day average (as tested) + John Wick within 0.3% of a 2-touch level in last 200 candles | 47 | 12 | 35 | 25.5% | +1.80 | -0.48 | 0/12 | - | $48.17 | $932.95 | 3 | 1 | 2.1 |
| sma200 — 5m 200-candle average only | 15 | 6 | 9 | 40.0% | +0.63 | -0.40 | 0/12 | - | $1.89 | $975.00 | 1 | 0 | 0.0 |
| daily50+vol1p5 — daily 50-day average (as tested) + break volume > 1.5x average of last 20 candles | 15 | 5 | 10 | 33.3% | +0.91 | -0.75 | 0/12 | - | -$29.19 | $902.49 | 3 | 0 | 0.0 |
| Keeper (1m fast rule) | 100 | 46 | 54 | 46.0% | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 | - | - |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a row)

| Row | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| daily50 — daily 50-day average (as tested) | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| none — no trend filter at all | 65 | 9 | 56 | 13.8% | +1.81 | -0.64 | 0/8 | - | -$197.78 | $784.45 | 8 | 1 | 1.5 |
| daily20 — daily 20-day average | 10 | 1 | 9 | 10.0% | +1.61 | -0.67 | 0/8 | - | -$44.23 | $943.88 | 4 | 1 | 9.1 |
| daily50+within3 — daily 50-day average (as tested) + break within 3 candles of John Wick | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| daily50+level0p3 — daily 50-day average (as tested) + John Wick within 0.3% of a 2-touch level in last 200 candles | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| sma200 — 5m 200-candle average only | 13 | 3 | 10 | 23.1% | +1.13 | -0.64 | 0/8 | - | -$30.65 | $962.22 | 2 | 0 | 0.0 |
| daily50+vol1p5 — daily 50-day average (as tested) + break volume > 1.5x average of last 20 candles | 0 | 0 | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | 0 | - |
| Keeper (1m fast rule) | 276 | 141 | 135 | 51.1% | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 | - | - |

## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)

| Row | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | ATR skips | ATR skip % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| daily50 — daily 50-day average (as tested) | 222 | 67 | 155 | 30.2% | +1.42 | -0.65 | 5/72 | 16.22 | -$59.83 | $798.80 | 50 | 2 | 0.9 |
| none — no trend filter at all | 502 | 144 | 358 | 28.7% | +1.42 | -0.63 | 9/72 | 21.22 | -$222.72 | $759.51 | 62 | 11 | 2.1 |
| daily20 — daily 20-day average | 225 | 68 | 157 | 30.2% | +1.32 | -0.65 | 11/72 | 47.64 | -$116.61 | $807.75 | 53 | 4 | 1.8 |
| daily50+within3 — daily 50-day average (as tested) + break within 3 candles of John Wick | 213 | 61 | 152 | 28.6% | +1.20 | -0.64 | 0/72 | - | -$245.21 | $662.75 | 55 | 2 | 0.9 |
| daily50+level0p3 — daily 50-day average (as tested) + John Wick within 0.3% of a 2-touch level in last 200 candles | 189 | 52 | 137 | 27.5% | +1.04 | -0.54 | 0/72 | - | -$197.67 | $687.11 | 55 | 1 | 0.5 |
| sma200 — 5m 200-candle average only | 85 | 37 | 48 | 43.5% | +0.59 | -0.53 | 0/72 | - | -$35.30 | $957.56 | 53 | 0 | 0.0 |
| daily50+vol1p5 — daily 50-day average (as tested) + break volume > 1.5x average of last 20 candles | 52 | 16 | 36 | 30.8% | +1.50 | -0.68 | 0/72 | - | -$5.26 | $926.42 | 55 | 0 | 0.0 |
| Keeper (1m fast rule) | 1236 | 592 | 644 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | - | - |

- **Best filter by the tune half:** **daily50 — daily 50-day average (as tested)**.
- **Best version overall by the tune half:** **daily50 — daily 50-day average (as tested)**. Tune 0/12, $85.22; test 0/8, $0.00 on 0 trades; whole year 5/72, -$59.83, 50 floor touches, worst balance $798.80 on 222 trades.

## 4. Filter allowance and keeper comparison (all rows)

| Row | Group | Filter pass % of bars (tune / test / whole) | Test trades | Test entries | Test passes | Test net $ | Whole trades | Whole win rate | Break-even WR % | Clears 31.5% WR | Beats keeper tune/test/whole |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| daily50 | filter | 46.5 / 0.0 / 52.0 | 0 | 0 | 0/8 | $0.00 | 222 | 30.2% | 31.5 | no | no/no/no |
| none | filter | 100.0 / 100.0 / 100.0 | 65 | 65 | 0/8 | -$197.78 | 502 | 28.7% | 30.9 | no | no/no/no |
| daily20 | filter | 42.8 / 16.4 / 48.9 | 10 | 10 | 0/8 | -$44.23 | 225 | 30.2% | 32.9 | no | no/no/no |
| daily50+within3 | extra | 46.5 / 0.0 / 52.0 | 0 | 0 | 0/8 | $0.00 | 213 | 28.6% | 34.9 | no | no/no/no |
| daily50+level0p3 | extra | 46.5 / 0.0 / 52.0 | 0 | 0 | 0/8 | $0.00 | 189 | 27.5% | 34.1 | no | no/no/no |
| sma200 | filter | 46.6 / 43.7 / 48.0 | 13 | 13 | 0/8 | -$30.65 | 85 | 43.5% | 47.3 | yes | no/no/no |
| daily50+vol1p5 | extra | 46.5 / 0.0 / 52.0 | 0 | 0 | 0/8 | $0.00 | 52 | 30.8% | 31.2 | no | no/no/no |

- Filter pass % is the share of 5m bars where the trend filter allowed a new John Wick setup (daily50/daily20 use bars with enough daily history; sma200 uses bars with 200 prior 5m closes; none allows 100%). Test trades = closed trades selected from start day 0 on the test half.

## 5. Funnel and skip detail (ZECUSD whole year)

| Row | Filter pass bars | JW candles filter-pass / all | Signals armed | Level rejected | Target not ready at JW | Target below entry | Volume rejected | Within-3 expired | Voided before entry | Entry triggers | ATR skips | Entries | Target hits / stop exits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| daily50 | 45307 | 1287 / 2750 | 614 | 0 | 510 | 237 | 0 | 0 | 141 | 461 | 2 | 222 | 70 / 152 |
| none | 101473 | 2750 / 2750 | 1320 | 0 | 1087 | 439 | 0 | 0 | 317 | 977 | 11 | 502 | 151 / 351 |
| daily20 | 46765 | 1302 / 2750 | 644 | 0 | 511 | 244 | 0 | 0 | 159 | 473 | 4 | 225 | 71 / 154 |
| daily50+within3 | 45307 | 1287 / 2750 | 626 | 0 | 514 | 231 | 0 | 40 | 129 | 446 | 2 | 213 | 63 / 150 |
| daily50+level0p3 | 45307 | 1287 / 2750 | 571 | 80 | 525 | 234 | 0 | 0 | 135 | 424 | 1 | 189 | 55 / 134 |
| sma200 | 48584 | 1119 / 2750 | 614 | 0 | 457 | 352 | 0 | 0 | 157 | 444 | 0 | 85 | 40 / 45 |
| daily50+vol1p5 | 45307 | 1287 / 2750 | 690 | 0 | 528 | 238 | 232 | 0 | 156 | 522 | 0 | 52 | 16 / 36 |

## 6. All 13 contest coins — whole year with the best version

- Best version applied to every coin: **daily50 — daily 50-day average (as tested)** on 5-minute candles.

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

- **Best three coins by passes:** 1. UNIUSD 44/72 passes, $132.55, 10 floor touches, 145 trades, worst balance $980.25, win rate 33.1% (keeper 3/72, $61.93); 2. TAOUSD 17/72 passes, -$0.52, 38 floor touches, 189 trades, worst balance $906.00, win rate 31.8% (keeper 9/72, -$23.75); 3. NEARUSD 9/72 passes, $25.78, 52 floor touches, 211 trades, worst balance $926.81, win rate 31.8% (keeper 20/72, $284.49).
- Single-coin winners (best version beats its coin keeper row on the whole year): 3 of 13: TAOUSD 17/72 -$0.52 vs keeper 9/72 -$23.75; TRXUSD 0/72 -$11.74 vs keeper 0/72 -$44.89; UNIUSD 44/72 $132.55 vs keeper 3/72 $61.93. These are recorded as edge-only notes in `sandbox/coin_prediction_models.json` (not active rules).

## 7. Verdict: does any row clear 31.5% wins and beat the keeper?

- **Whole-year win rate by row (break-even in brackets):** daily50 30.2% [31.5%]; none 28.7% [30.9%]; daily20 30.2% [32.9%]; daily50+within3 28.6% [34.9%]; daily50+level0p3 27.5% [34.1%]; sma200 43.5% [47.3%]; daily50+vol1p5 30.8% [31.2%].
- **Rows clearing 31.5% whole-year wins:** sma200.
- **Rows beating the keeper:** tune: none; test: none; whole: none.
- **Rows that clear 31.5% whole-year wins and beat the keeper on tune, test and whole year:** none.
- **Plain answer:** No row clears 31.5% whole-year wins and beats the keeper on tune, test and whole year.
- sma200 clears 31.5% whole-year wins at 43.5% on 85 trades, but it is below its own break-even of 47.3% (average win +0.59%, average loss -0.53%), nets -$35.30 and passes 0/72; it beats the keeper on none of tune/test/whole.
- Test-half trades allowed by filter: daily50 0 trades, $0.00, 0/8; none 65 trades, -$197.78, 0/8; daily20 10 trades, -$44.23, 0/8; sma200 13 trades, -$30.65, 0/8. Daily50 still blocks all test trades; no filter gets a test pass.
- Extra conditions on the best filter: daily50+within3 tune $50.73, whole -$245.21, 0/72; daily50+level0p3 tune $48.17, whole -$197.67, 0/72; daily50+vol1p5 tune -$29.19, whole -$5.26, 0/72. None beats its filter row on the tune half.
- **Best row overall by the tune half:** **daily50 — daily 50-day average (as tested)**: tune 0/12, $85.22; test 0/8, $0.00 on 0 trades; whole 5/72, -$59.83 on 222 trades, win rate 30.2% (needs 31.5%), worst balance $798.80.
- Tune half: closest by rank is daily50 — daily 50-day average (as tested): 0/12 passes vs keeper 5/12 (gap -5); net $85.22 vs $89.63 (gap -$4.41).
- Test half: closest by rank is daily50 — daily 50-day average (as tested): 0/8 passes vs keeper 3/8 (gap -3); net $0.00 vs $598.17 (gap -$598.17).
- Whole year: closest by rank is daily20 — daily 20-day average: 11/72 passes vs keeper 35/72 (gap -24); net -$116.61 vs $1,684.86 (gap -$1,801.47).

## Limits

- Daily filters use completed UTC daily closes from the whole tape (old tape from 2026-01-01), so tune and test are warm; first 50 (or 20) UTC days of the whole tape have no daily average. The 5m 200-candle average uses whole-tape 5m closes including the John Wick candle close.
- IB mid uses America/New_York with DST; usable from 10:30 ET and fixed at entry; John Wick candles before IB complete are skipped. Setup expires at UTC day end or NY date change.
- Extra conditions drop the setup when they fail on the first break (volume, time) or at the John Wick candle (level); no second trigger is allowed. Break candles count actual 5m bars in the tape.
- ATR skip is kept in every row. Stop is checked before target on a same-bar tie, including the entry bar. Depth excess sells at the bar low; stop fills at the stop level. One position, no swap. Positions open at tape end are not counted.
- Whole-year starts share overlapping days; test half is the only out-of-sample check. The full-walk worst balance keeps the $1,000 slot even below $970.
- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_topdown_variants_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_topdown_variants_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_TOPDOWN_VARIANTS_2026_12_23.md` — this report.
