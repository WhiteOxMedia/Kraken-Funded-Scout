# Anthony's resistance-flip rule: exit-variant round (Rocky)

- Created: 2026-12-23T04:11:22+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from `spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).
- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.
- Entry is exactly the tested 15-minute resistance flip on ZECUSD. Entries are frozen from that run: 149 tune, 95 test, 952 whole-year candidate entries, the same set for every exit.

## Choices made before the run

- Resistance level: Two or more swing highs in the last 200 candles all within 0.2% of each other; level = mean of touching swing highs; touches drop out after 200 candles.
- Swing high: High strictly higher than the two candles before and two after; counts two candles later.
- Flip: Previous close <= level and close > level x 1.001.
- Retest: Later candle low <= level x 1.001 and close > level.
- Entry: Later candle breaks the retest candle's high: fill at that high, or at the open on a gap.
- Safety stop: Level x 0.997 fixed; close below the level is kept as the safety exit in all four variants; stop first on a same-bar tie.
- Frozen entries: The same candidate entries from the tested 15m ZEC run are used for every exit; no new entries are created.
- Exit checks: Exit checks start on the bar after the entry bar; an entry bar closing below the level exits at that close.
- Intrabar order: Per bar: safety stop first; then bank exit (target or trail); then close below the level at the bar close. Trail old level checked before high update; then high update and new trail. Split: trail sells the whole position before the half target; after the half target fills, the rest trails from the next bar.
- Trail: High-water starts at entry and uses highs from the next bar onward; trail active when high-water >= entry x 1.01; sells at high-water x 0.99.
- Split: Half at +1.5%; remaining half on the same 1.0% trail from +1.0%; safety stop or close below the level exits the rest. Worst open mark uses the whole position at the lowest low (conservative).
- Fills: Target/trail fills at the trigger price; depth excess sells at the bar low; entry depth at bar high. Coin spread from spread_table.json.
- Run-up kept: Average net percent per trade / average best run-up in percent under the tested exit (base MFE) x 100, on the same selected entries. Tested exit whole-year 15m average run-up = 5.96%.
- Best exit: Picked among the 4 variants on the ZEC tune half only by passes, net, fewer floor touches, fewer trades.
- Wins = net after spread and depth > 0; average win and loss are net percent per trade; base run-up is the best high after entry under the tested exit for the same selected entries; kept % = average net percent / average base run-up x 100 (negative means the exit loses money on trades that ran up).

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)

| Exit | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg net % | Base run-up % | Kept % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| target_3p0 — target +3.0% | 91 | 24 | 67 | 26.4% | +2.94 | -1.03 | 3/12 | 13.62 | $17.09 | $905.51 | 8 | 0.02 | 2.94 | 0.6 |
| target_1p5 — target +1.5% | 112 | 45 | 67 | 40.2% | +1.44 | -0.98 | 0/12 | - | -$7.85 | $919.61 | 7 | -0.01 | 2.82 | -0.2 |
| split_1p5_trail — half at +1.5%, rest on 1.0% trail from +1.0% | 115 | 56 | 59 | 48.7% | +0.80 | -0.90 | 0/12 | - | -$81.05 | $893.34 | 10 | -0.07 | 2.78 | -2.5 |
| trail_1p0 — rising 1.0% trail from +1.0% | 115 | 56 | 59 | 48.7% | +0.80 | -0.90 | 0/12 | - | -$83.84 | $890.55 | 10 | -0.07 | 2.78 | -2.6 |
| Tested exit (reference) | 42 | 0 | 42 | 0.0% | - | -0.97 | 0/12 | - | -$406.10 | $588.83 | 11 | -0.97 | 3.46 | -27.9 |
| Keeper (1m fast rule) | 100 | 46 | 54 | 46.0% | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 | - | - | - |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick an exit)

| Exit | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg net % | Base run-up % | Kept % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| target_3p0 — target +3.0% | 59 | 18 | 41 | 30.5% | +2.94 | -1.08 | 1/8 | 13.86 | $84.67 | $972.58 | 3 | 0.14 | 3.18 | 4.5 |
| target_1p5 — target +1.5% | 74 | 35 | 39 | 47.3% | +1.44 | -1.04 | 1/8 | 13.56 | $99.35 | $963.93 | 4 | 0.13 | 2.90 | 4.6 |
| split_1p5_trail — half at +1.5%, rest on 1.0% trail from +1.0% | 80 | 38 | 42 | 47.5% | +1.24 | -0.96 | 1/8 | 13.86 | $69.98 | $940.50 | 4 | 0.09 | 2.79 | 3.1 |
| trail_1p0 — rising 1.0% trail from +1.0% | 80 | 38 | 42 | 47.5% | +1.30 | -0.96 | 1/8 | 13.86 | $91.84 | $946.63 | 4 | 0.11 | 2.79 | 4.1 |
| Tested exit (reference) | 33 | 0 | 33 | 0.0% | - | -1.27 | 0/8 | - | -$418.40 | $578.02 | 6 | -1.27 | 3.79 | -33.5 |
| Keeper (1m fast rule) | 276 | 141 | 135 | 51.1% | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 | - | - | - |

## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)

| Exit | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg net % | Base run-up % | Kept % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| target_3p0 — target +3.0% | 596 | 158 | 438 | 26.5% | +2.94 | -1.01 | 15/72 | 9.51 | $241.98 | $791.97 | 53 | 0.04 | 5.75 | 0.7 |
| target_1p5 — target +1.5% | 727 | 303 | 424 | 41.7% | +1.44 | -0.98 | 11/72 | 14.94 | $223.81 | $910.07 | 58 | 0.03 | 5.46 | 0.6 |
| split_1p5_trail — half at +1.5%, rest on 1.0% trail from +1.0% | 748 | 350 | 398 | 46.8% | +0.95 | -0.91 | 8/72 | 10.82 | -$286.87 | $583.66 | 62 | -0.04 | 5.48 | -0.7 |
| trail_1p0 — rising 1.0% trail from +1.0% | 748 | 350 | 398 | 46.8% | +0.94 | -0.91 | 6/72 | 10.82 | -$322.34 | $532.45 | 64 | -0.04 | 5.48 | -0.8 |
| Tested exit (reference) | 128 | 0 | 128 | 0.0% | - | -1.07 | 0/72 | - | -$1,365.61 | -$369.18 | 71 | -1.07 | 5.96 | -17.9 |
| Keeper (1m fast rule) | 1236 | 592 | 644 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | - | - | - |

- Tested 15m exit whole-year average run-up is 5.96% on 128 selected trades. Base exit keeps -17.9% of it in net.
- Best exit by the tune half: **target_3p0 — target +3.0%**. Whole year it keeps 0.7% of its selected entries' base run-up (average net 0.04% per trade).

## 4. Exit outcomes and hold detail (ZECUSD)

| Exit / half | Avg win % | Avg loss % | Win rate | Outcomes | Avg hold h | Avg actual run-up % | Base run-up % | Kept % |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| target_3p0 test | +2.94 | -1.08 | 30.5% | stop 25, level_close 16, target 18 | 2.5 | 1.99 | 3.18 | 4.5 |
| target_3p0 whole | +2.94 | -1.01 | 26.5% | stop 291, level_close 147, target 158 | 2.9 | 1.69 | 5.75 | 0.7 |
| target_1p5 test | +1.44 | -1.04 | 47.3% | stop 24, level_close 15, target 35 | 1.3 | 1.51 | 2.90 | 4.6 |
| target_1p5 whole | +1.44 | -0.98 | 41.7% | stop 266, level_close 158, target 303 | 1.5 | 1.28 | 5.46 | 0.6 |
| split_1p5_trail test | +1.24 | -0.96 | 47.5% | stop 23, level_close 16, trail 37, target_trail 4 | 0.9 | 1.42 | 2.79 | 3.1 |
| split_1p5_trail whole | +0.95 | -0.91 | 46.8% | stop 228, level_close 149, trail 323, target_trail 48 | 1.2 | 1.21 | 5.48 | -0.7 |
| trail_1p0 test | +1.30 | -0.96 | 47.5% | stop 23, level_close 16, trail 41 | 0.9 | 1.42 | 2.79 | 4.1 |
| trail_1p0 whole | +0.94 | -0.91 | 46.8% | stop 228, level_close 149, trail 371 | 1.2 | 1.21 | 5.48 | -0.8 |
| base_tested test | - | -1.27 | 0.0% | stop 22, level_close 11 | 12.7 | 3.79 | 3.79 | -33.5 |
| base_tested whole | - | -1.07 | 0.0% | stop 80, level_close 48 | 54.2 | 5.96 | 5.96 | -17.9 |

## 5. All 13 contest coins — whole year with the best exit

- Best exit applied to every coin: **target_3p0 — target +3.0%** on 15-minute candles.

| Coin | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Keeper passes | Keeper net $ | Beats keeper |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| TRXUSD | 146 | 25 | 121 | 17.1% | +2.99 | -0.32 | 26/72 | 63.44 | $356.47 | $995.89 | 13 | 0/72 | -$44.89 | yes |
| ZECUSD | 596 | 158 | 438 | 26.5% | +2.94 | -1.01 | 15/72 | 9.51 | $241.98 | $791.97 | 53 | 35/72 | $1,684.86 | no |
| NEARUSD | 597 | 149 | 448 | 25.0% | +2.95 | -0.95 | 15/72 | 41.06 | $130.03 | $831.65 | 55 | 20/72 | $284.49 | no |
| TAOUSD | 599 | 134 | 465 | 22.4% | +2.94 | -0.88 | 14/72 | 7.84 | -$136.79 | $830.10 | 55 | 9/72 | -$23.75 | yes |
| HYPEUSD | 536 | 108 | 428 | 20.1% | +2.98 | -0.82 | 14/72 | 16.30 | -$313.94 | $556.18 | 54 | 31/72 | $273.13 | no |
| ADAUSD | 532 | 103 | 429 | 19.4% | +2.94 | -0.77 | 13/72 | 37.93 | -$288.50 | $637.81 | 57 | 11/72 | $24.44 | yes |
| XRPUSD | 433 | 70 | 363 | 16.2% | +2.99 | -0.65 | 10/72 | 39.78 | -$275.02 | $713.88 | 60 | 19/72 | -$115.74 | no |
| UNIUSD | 571 | 125 | 446 | 21.9% | +2.93 | -0.84 | 9/72 | 14.27 | -$97.09 | $484.82 | 60 | 3/72 | $61.93 | yes |
| AVAXUSD | 477 | 76 | 401 | 15.9% | +2.96 | -0.69 | 8/72 | 33.89 | -$528.98 | $419.41 | 60 | 49/72 | $304.65 | no |
| SOLUSD | 468 | 81 | 387 | 17.3% | +2.99 | -0.65 | 6/72 | 43.17 | -$94.93 | $849.28 | 63 | 6/72 | -$6.99 | no |
| ETHUSD | 419 | 65 | 354 | 15.5% | +2.99 | -0.62 | 4/72 | 30.34 | -$241.13 | $663.24 | 65 | 61/72 | $453.78 | no |
| SUIUSD | 517 | 80 | 437 | 15.5% | +2.98 | -0.78 | 4/72 | 9.51 | -$1,007.90 | -$66.82 | 65 | 47/72 | $522.01 | no |
| BTCUSD | 347 | 46 | 301 | 13.3% | +3.00 | -0.54 | 3/72 | 67.05 | -$239.75 | $760.25 | 68 | 0/72 | -$30.18 | yes |

- **Best three coins by passes:** 1. TRXUSD 26/72 passes, $356.47, 13 floor touches, 146 trades, worst balance $995.89, kept 8.1% of base run-up (keeper 0/72, -$44.89); 2. ZECUSD 15/72 passes, $241.98, 53 floor touches, 596 trades, worst balance $791.97, kept 0.7% of base run-up (keeper 35/72, $1,684.86); 3. NEARUSD 15/72 passes, $130.03, 55 floor touches, 597 trades, worst balance $831.65, kept 0.5% of base run-up (keeper 20/72, $284.49).

## 6. Verdict: does any exit beat the keeper? Which exit got closest?

- **Plain answer:** No. No exit beats the keeper on the tune half, the test half or the whole year.
- **Best exit overall by the tune half:** target_3p0 — target +3.0%. It turns the tested exit from 0/72, -$1,365.61 into 15/72, $241.98 on the whole year, and from 0/8, -$418.40 into 1/8, $84.67 on the test half.
- On the 13-coin whole year with target_3p0, it beats its coin keeper row on 5 of 13 coins by the rank key (passes, then net): TRXUSD 26/72 $356.47 vs keeper 0/72 -$44.89; TAOUSD 14/72 -$136.79 vs keeper 9/72 -$23.75; ADAUSD 13/72 -$288.50 vs keeper 11/72 $24.44; UNIUSD 9/72 -$97.09 vs keeper 3/72 $61.93; BTCUSD 3/72 -$239.75 vs keeper 0/72 -$30.18. On ZECUSD it does not beat the keeper (15/72 vs 35/72).
- Tune half: closest by rank is **target_3p0 — target +3.0%**: 3/12 passes vs keeper 5/12 (gap -2); net $17.09 vs $89.63 (gap -$72.54); worst balance $905.51 vs $928.56.
- Test half: closest by rank is **target_1p5 — target +1.5%**: 1/8 passes vs keeper 3/8 (gap -2); net $99.35 vs $598.17 (gap -$498.82); worst balance $963.93 vs $903.08.
- Whole year: closest by rank is **target_3p0 — target +3.0%**: 15/72 passes vs keeper 35/72 (gap -20); net $241.98 vs $1,684.86 (gap -$1,442.88); worst balance $791.97 vs $735.13.
- Every exit compared with the keeper on test and whole year:
  - target_3p0 — target +3.0%: test 1/8, $84.67, 3 floor touches, kept 4.5%, beats keeper: no; whole 15/72, $241.98, 53 floor touches, kept 0.7%, beats keeper: no.
  - target_1p5 — target +1.5%: test 1/8, $99.35, 4 floor touches, kept 4.6%, beats keeper: no; whole 11/72, $223.81, 58 floor touches, kept 0.6%, beats keeper: no.
  - split_1p5_trail — half at +1.5%, rest on 1.0% trail from +1.0%: test 1/8, $69.98, 4 floor touches, kept 3.1%, beats keeper: no; whole 8/72, -$286.87, 62 floor touches, kept -0.7%, beats keeper: no.
  - trail_1p0 — rising 1.0% trail from +1.0%: test 1/8, $91.84, 4 floor touches, kept 4.1%, beats keeper: no; whole 6/72, -$322.34, 64 floor touches, kept -0.8%, beats keeper: no.

## Limits

- Entries are frozen from the tested 15m run. A faster exit can free the one-position slot earlier, so more of the same frozen candidate entries can be selected by the no-swap rule; no new entries are added.
- Exit checks start on the bar after entry, as in the tested rule; an entry bar closing below the level exits at that close. Targets and trails are not filled on the entry bar.
- On a same bar with a safety stop and a bank exit, the safety stop wins. On a bar with a bank exit and a close below the level, the bank exit is filled first (intrabar before the close).
- Trail high-water starts at entry and uses highs from the bar after entry. If a bar both updates the high and reaches the new trail, the exit is at the new trail. For the split, a trail touch on a bar that also reaches +1.5% sells the whole position (conservative); after the half target fills, the rest trails from the next bar.
- Split worst open mark uses the whole position at the lowest low (conservative); target/trail depth excess sells at the bar low.
- Whole-year starts share overlapping days; test half is the only out-of-sample check. Positions open at tape end are not counted. The full-walk worst balance keeps the $1,000 slot even below $970.
- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_resistance_exits_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_resistance_exits_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_RESISTANCE_EXITS_2026_12_23.md` — this report.
