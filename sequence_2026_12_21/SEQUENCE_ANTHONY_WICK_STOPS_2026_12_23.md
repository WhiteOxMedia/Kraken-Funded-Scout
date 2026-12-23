# Anthony's 4/8/16 wick rule: one stop-variant round (Rocky)

- Created: 2026-12-23T03:51:00+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Entry is exactly the tested version: SMA on 15-minute candles; fresh 4-over-8-over-16 cross; pullback low within 0.1% of the 8; bullish close at or above the 8; buy on the break of that candle's high; fresh cross after every exit.
- One thing changes: the stop. All three fixed-stop versions keep the close-below-16 exit. The fourth has no fixed stop, exits only on a close below the 16, and uses a $500 half-size entry.
- Stop 1.0% = entry x 0.990; stop 0.5% = entry x 0.995; stop at the 8 = the 8's value at the entry-candle close. If a stop is at or above entry at that close, the trade exits at that close. Stop fills at the stop level; stop first on a same-bar tie.
- Contest path: $1,000 start, +12% target ($1,120), -3% floor ($970); floor on worst open mark and realised close; one position, no swap; coin's own spread and own depth. Half-size version uses a $500 order on the same contest path.
- Tapes: fresh ZEC and the 13-coin fresh tape are the accepted local Kraken Trades rebuilds (2026-09-21 00:00 to 2026-12-23 01:30 UTC). Whole year joins the old tape (2026-01-01 to 2026-09-20) directly to the fresh tape. Split: tune 56 days (12 starts), test 37.0625 days (8 starts), whole year 356.0625 days (72 starts), every 5th day.
- Keeper: fast rule (+2.5% over 24m on 1m, $0.10 push wait 180m, goal +1.5%, stop -1.0%, hold 180m) on the same tape and engine.

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)

| Row | Order $ | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| stop at the 8 plus close below 16 | 1000 | 94 | 19 | 75 | +2.22 | -0.44 | 5/12 | 25.12 | $92.11 | $993.89 | 5 |
| stop -0.5% plus close below 16 | 1000 | 93 | 19 | 74 | +2.19 | -0.50 | 3/12 | 20.12 | $47.59 | $991.77 | 7 |
| stop -1.0% plus close below 16 | 1000 | 92 | 21 | 71 | +2.17 | -0.73 | 2/12 | 16.94 | -$60.25 | $937.19 | 9 |
| no fixed stop, $500 half-size entry, close below 16 only | 500 | 91 | 21 | 70 | +2.17 | -0.71 | 0/12 | - | -$19.51 | $978.24 | 7 |
| Keeper (fast rule) | 1000 | 100 | 46 | 54 | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a setting)

| Row | Order $ | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| stop at the 8 plus close below 16 | 1000 | 67 | 14 | 53 | +1.39 | -0.60 | 0/8 | - | -$122.85 | $867.95 | 5 |
| stop -0.5% plus close below 16 | 1000 | 67 | 15 | 52 | +1.38 | -0.55 | 0/8 | - | -$77.10 | $893.00 | 5 |
| stop -1.0% plus close below 16 | 1000 | 66 | 17 | 49 | +1.29 | -0.83 | 0/8 | - | -$188.34 | $808.32 | 5 |
| no fixed stop, $500 half-size entry, close below 16 only | 500 | 65 | 19 | 46 | +1.31 | -0.92 | 0/8 | - | -$86.74 | $911.59 | 5 |
| Keeper (fast rule) | 1000 | 276 | 141 | 135 | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 |

## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)

| Row | Order $ | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| stop at the 8 plus close below 16 | 1000 | 633 | 158 | 475 | +2.48 | -0.50 | 36/72 | 16.36 | $1,518.43 | $995.21 | 34 |
| stop -0.5% plus close below 16 | 1000 | 623 | 150 | 473 | +2.41 | -0.51 | 28/72 | 14.79 | $1,183.52 | $990.55 | 41 |
| stop -1.0% plus close below 16 | 1000 | 609 | 170 | 439 | +2.45 | -0.75 | 23/72 | 13.21 | $882.52 | $953.05 | 47 |
| no fixed stop, $500 half-size entry, close below 16 only | 500 | 600 | 174 | 426 | +2.48 | -0.85 | 23/72 | 30.40 | $346.37 | $937.11 | 46 |
| Keeper (fast rule) | 1000 | 1236 | 592 | 644 | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 |

- **Best variant by the ZEC tune half:** **stop at the 8 plus close below 16** (tune 5/12 passes, $92.11 on 94 trades, 5 floor touches). Test half: 0/8 passes, -$122.85 on 67 trades, worst balance $867.95, 5 floor touches.

## 4. All 13 contest coins — whole year with the best variant and the keeper

- Best variant applied to every coin: **stop at the 8 plus close below 16** ($ order 1000).

| Coin | Variant trades | Variant passes | Variant net $ | Variant worst bal | Variant floor | Keeper trades | Keeper passes | Keeper net $ | Keeper worst bal | Keeper floor | Variant beats keeper? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ADAUSD | 685 | 11/72 | $239.59 | $927.06 | 55 | 165 | 11/72 | $24.44 | $904.91 | 55 | YES |
| AVAXUSD | 692 | 9/72 | $86.10 | $753.57 | 58 | 131 | 49/72 | $304.65 | $983.95 | 7 | no |
| BTCUSD | 866 | 18/72 | $182.71 | $959.34 | 51 | 51 | 0/72 | -$30.18 | $932.09 | 27 | YES |
| ETHUSD | 847 | 19/72 | $53.28 | $950.59 | 48 | 121 | 61/72 | $453.78 | $973.09 | 5 | no |
| HYPEUSD | 689 | 19/72 | $428.03 | $900.31 | 48 | 340 | 31/72 | $273.13 | $962.91 | 36 | no |
| NEARUSD | 650 | 12/72 | -$252.90 | $720.89 | 58 | 661 | 20/72 | $284.49 | $792.80 | 50 | no |
| SOLUSD | 798 | 14/72 | $146.95 | $922.53 | 51 | 124 | 6/72 | -$6.99 | $880.50 | 24 | YES |
| SUIUSD | 701 | 12/72 | $532.30 | $998.52 | 55 | 285 | 47/72 | $522.01 | $937.35 | 19 | no |
| TAOUSD | 681 | 5/72 | -$404.07 | $438.11 | 65 | 335 | 9/72 | -$23.75 | $881.03 | 60 | no |
| TRXUSD | 889 | 50/72 | $412.65 | $998.78 | 0 | 35 | 0/72 | -$44.89 | $940.24 | 61 | YES |
| UNIUSD | 644 | 10/72 | $540.79 | $873.30 | 58 | 343 | 3/72 | $61.93 | $763.55 | 63 | YES |
| XRPUSD | 756 | 13/72 | $259.35 | $998.22 | 48 | 154 | 19/72 | -$115.74 | $843.47 | 27 | no |
| ZECUSD | 633 | 36/72 | $1,518.43 | $995.21 | 34 | 1236 | 35/72 | $1,684.86 | $735.13 | 37 | YES |

- Coins where the best variant beats the keeper on the whole year: **6/13** (ADAUSD, BTCUSD, SOLUSD, TRXUSD, UNIUSD, ZECUSD).
- 'Beats keeper' = rank by passes first, then net, fewer floor touches, fewer trades. Net and worst balance are shown so the trade-off is visible.

## 5. Variant details on ZECUSD (whole year)

| Row | Outcomes | Avg stop below entry % | Median % | Worst % | Avg hold h | Win rate % |
|---|---|---:|---:|---:|---:|---:|
| stop at the 8 plus close below 16 | stop 418, close below 16 215 | +0.50 | +0.38 | +6.19 | 1.6 | 25.0 |
| stop -0.5% plus close below 16 | stop 351, close below 16 272 | +0.50 | +0.50 | +0.50 | 1.7 | 24.1 |
| stop -1.0% plus close below 16 | stop 178, close below 16 431 | +1.00 | +1.00 | +1.00 | 2.0 | 27.9 |
| no fixed stop, $500 half-size entry, close below 16 only | stop 0, close below 16 600 | - | - | - | 2.2 | 29.0 |

## 6. Does any stop choice beat the keeper? Which part fails?

- **Plain answer:** On the fresh test half, **no stop choice beats the keeper**: all four stop versions get 0/8 passes and a negative net, while the keeper gets 3/8 passes and $598.17. The best variant by the tune half is **stop at the 8 plus close below 16**. On the whole year it edges the keeper on passes (36/72 vs 35/72) and floor touches (34 vs 37), but not on net ($1,518.43 vs $1,684.86). Under the test-half rule, it does not beat the keeper.
- Best variant: tune 5/12 passes, $92.11 on 94 trades, worst balance $993.89, 5 floor touches. Test 0/8 passes, -$122.85 on 67 trades, worst balance $867.95, 5 floor touches. Whole year 36/72, $1,518.43 on 633 trades, worst balance $995.21, 34 floor touches.
- Keeper: tune 5/12, $89.63 on 100 trades; test 3/8, $598.17 on 276 trades; whole year 35/72, $1,684.86 on 1236 trades.
- Stop distance for the best variant: whole-year average 0.50% below entry (median 0.38%, range 0.00% to 6.19%); test-half average 0.66%.
- Stop-choice table (ZEC whole-year passes and net): stop at the 8 plus close below 16: 36/72, $1,518.43; stop -0.5% plus close below 16: 28/72, $1,183.52; stop -1.0% plus close below 16: 23/72, $882.52; no fixed stop, $500 half-size entry, close below 16 only: 23/72, $346.37.
- **Which part fails: the entry.** Changing the stop helps on the tune and whole-year tape: the stop at the 8 lifts whole-year passes from 23/72 (16 stop) to 36/72, and the tighter stops cut the average loss from -0.75% (1.0% stop) to -0.50% (stop at the 8). But the entry still loses too often: the best variant wins 25.0% of whole-year trades (158/633) and 20.9% on the test half, and every stop choice is 0/8 on the test half. The exit is not the failure: the close-below-16 exit lets winners run (average win +2.48% vs average loss -0.50% for the 8 stop; 215 of 633 exits are close below 16). Removing the fixed stop (exit only, half size) lowers the whole year to 23/72 and $346.37. The entry is the part that fails.

## Limits

- The 4 stop variants are picked on the 56-day tune half (12 starts); the test half (37.06 days, 8 starts) is the only out-of-sample check. Whole-year starts share overlapping days.
- The entry and the close-below-16 exit are unchanged from the tested rule; only the stop, and in the fourth version the order size, changed.
- Depth uses 15m bar volume; stop fills at the stop level; quiet 1m minutes are skipped when building 15m bars.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_wick_stops_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_wick_stops_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_WICK_STOPS_2026_12_23.md` — this report.
