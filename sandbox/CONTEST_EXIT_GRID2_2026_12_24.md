# Contest exit grid refinement — entry +2.50%/24m (2026-12-24)

Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.

- Coins: the 13 contest coins with a whole-year 1m tape (BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD). Left out (41): see `CONTEST_COIN_TEST_2026_12_24.md`.
- Tape: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, 512730 minutes (356.0625 days). Entry: 24-minute close move >= +2.50%, entered at the signal minute close.
- Contest: $1,000 start, goal +12% ($1,120), loss line $970 (-3%), one slot, one position, 72 starts (every 5th day, days 0..355), fixed $1,000 stake per trade.
- Exit: stop at the row stop, goal at the row goal, else close at the hold cap; 1m high/low taps; stop fills at min(open, stop line), goal at max(open, goal line); stop wins a same-minute tie.
- Honest fills: own coin round-trip spread plus the 5m-volume depth drag (excess over the entry 5m bar volume fills at its high; excess over the exit 5m bar volume fills at its low). The main columns use honest fills; the spread-only passes are shown next to them for check.

| Row | Goal | Stop | Hold | Passes /72 (honest fills) | Passes /72 (spread only) | Median days | Worst days | Runs hitting -3% | Win rate | Trades/day | Fill drag $/trade | Full-walk net $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | +1.75% | -1.00% | 180m | 7/72 | 7/72 | 10.30 | 16.80 | 65 | 36.0% | 5.09 | $0.01 | $-1,345.95 |
| 2 | +1.75% | -1.00% | 360m | 8/72 | 8/72 | 9.00 | 16.80 | 64 | 36.0% | 5.04 | $0.00 | $-1,283.80 |
| 3 | +1.75% | -1.25% | 180m | 9/72 | 9/72 | 11.57 | 50.87 | 63 | 40.5% | 4.63 | $0.01 | $-1,494.35 |
| 4 | +1.75% | -1.25% | 360m | 5/72 | 5/72 | 11.57 | 14.67 | 67 | 40.5% | 4.54 | $0.01 | $-1,513.96 |
| 5 | +1.75% | -1.50% | 180m | 11/72 | 11/72 | 6.49 | 40.88 | 61 | 44.8% | 4.39 | $0.01 | $-1,403.56 |
| 6 | +1.75% | -1.50% | 360m | 14/72 | 14/72 | 7.53 | 43.09 | 58 | 44.9% | 4.29 | $0.00 | $-1,389.95 |
| 7 | +2.00% | -1.00% | 180m | 17/72 | 17/72 | 8.58 | 15.80 | 55 | 33.9% | 4.81 | $0.01 | $-852.19 |
| 8 | +2.00% | -1.00% | 360m | 16/72 | 16/72 | 8.70 | 15.80 | 56 | 33.8% | 4.77 | $0.00 | $-843.28 |
| 9 | +2.00% | -1.25% | 180m | 18/72 | 18/72 | 9.30 | 50.80 | 54 | 38.6% | 4.43 | $0.01 | $-867.41 |
| 10 | +2.00% | -1.25% | 360m | 16/72 | 16/72 | 9.30 | 53.20 | 56 | 38.4% | 4.36 | $0.01 | $-971.61 |
| 11 | +2.00% | -1.50% | 180m | 24/72 | 24/72 | 6.71 | 40.80 | 48 | 42.9% | 4.13 | $0.01 | $-679.39 |
| 12 | +2.00% | -1.50% | 360m | 20/72 | 20/72 | 7.52 | 42.32 | 52 | 43.0% | 4.06 | $0.01 | $-720.49 |
| 13 | +2.25% | -1.00% | 180m | 15/72 | 16/72 | 8.45 | 15.80 | 57 | 31.6% | 4.58 | $0.01 | $-766.42 |
| 14 | +2.25% | -1.00% | 360m | 18/72 | 18/72 | 8.27 | 15.80 | 54 | 31.4% | 4.54 | $0.01 | $-739.72 |
| 15 | +2.25% | -1.25% | 180m | 16/72 | 16/72 | 7.12 | 50.88 | 56 | 35.7% | 4.20 | $0.01 | $-1,054.33 |
| 16 | +2.25% | -1.25% | 360m | 15/72 | 15/72 | 6.83 | 18.19 | 57 | 35.5% | 4.12 | $0.01 | $-1,090.53 |
| 17 | +2.25% | -1.50% | 180m | 19/72 | 20/72 | 7.31 | 42.22 | 53 | 40.6% | 3.91 | $0.01 | $-571.85 |
| 18 | +2.25% | -1.50% | 360m | 19/72 | 19/72 | 6.94 | 43.19 | 53 | 40.5% | 3.81 | $0.01 | $-572.83 |
| 19 | +2.50% | -1.00% | 180m | 15/72 | 15/72 | 7.69 | 25.88 | 57 | 29.2% | 4.29 | $0.01 | $-1,048.02 |
| 20 | +2.50% | -1.00% | 360m | 17/72 | 17/72 | 8.01 | 35.88 | 55 | 28.4% | 4.23 | $0.01 | $-1,120.53 |
| 21 | +2.50% | -1.25% | 180m | 13/72 | 13/72 | 6.82 | 50.80 | 59 | 33.4% | 3.91 | $0.01 | $-1,264.51 |
| 22 | +2.50% | -1.25% | 360m | 11/72 | 11/72 | 7.66 | 23.85 | 61 | 32.5% | 3.79 | $0.00 | $-1,374.62 |
| 23 | +2.50% | -1.50% | 180m | 17/72 | 17/72 | 7.22 | 40.80 | 55 | 37.7% | 3.67 | $0.01 | $-1,016.40 |
| 24 | +2.50% | -1.50% | 360m | 15/72 | 15/72 | 6.89 | 43.20 | 57 | 37.0% | 3.54 | $0.00 | $-1,066.75 |

## Best row: the three questions

Best row: goal +2.00%, stop -1.50%, hold 180m — passes 24/72 with honest fills (spread only 24/72).

1. **$20 restart fee.** 72 starts x $20 = $1,440 in fees. $1,440 / 24 passes = **$60.00 per passed contest**.
2. **Passes per quarter (best row).** Q1: 3 of 18 starts, Q2: 6 of 19 starts, Q3: 10 of 18 starts, Q4: 5 of 17 starts. Passes are spread across the year.
3. **Hold 180m vs 360m and -3% hits.** Across the 12 matched goal/stop pairs, the 360m hold changes the runs hitting -3% by +0.58 on average (range -3 to +4). For the best row: 180m hold 48/72 starts hit -3%, 360m hold 52/72. A longer hold adds -3% hits.

| Goal | Stop | Runs hitting -3%, 180m | Runs hitting -3%, 360m | Change (360 - 180) | Passes 180m | Passes 360m |
|---:|---:|---:|---:|---:|---:|---:|
| +1.75% | -1.00% | 65 | 64 | -1 | 7 | 8 |
| +1.75% | -1.25% | 63 | 67 | +4 | 9 | 5 |
| +1.75% | -1.50% | 61 | 58 | -3 | 11 | 14 |
| +2.00% | -1.00% | 55 | 56 | +1 | 17 | 16 |
| +2.00% | -1.25% | 54 | 56 | +2 | 18 | 16 |
| +2.00% | -1.50% | 48 | 52 | +4 | 24 | 20 |
| +2.25% | -1.00% | 57 | 54 | -3 | 15 | 18 |
| +2.25% | -1.25% | 56 | 57 | +1 | 16 | 15 |
| +2.25% | -1.50% | 53 | 53 | +0 | 19 | 19 |
| +2.50% | -1.00% | 57 | 55 | -2 | 15 | 17 |
| +2.50% | -1.25% | 59 | 61 | +2 | 13 | 11 |
| +2.50% | -1.50% | 55 | 57 | +2 | 17 | 15 |

**Answer:** Best row: goal +2.00%, stop -1.50%, hold 180m passes 24/72 with honest fills. Yes: a row beats 17 of 72 (top is 24/72).

Files: `contest_exit_grid2_2026_12_24.py`, `contest_exit_grid2_2026_12_24.json`, `CONTEST_EXIT_GRID2_2026_12_24.md`.
