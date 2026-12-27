# Contest exit grid — entry +2.50%/24m (2026-12-24)

Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.

- Coins: the 13 contest coins with a whole-year 1m tape (BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD). Left out (41): see the previous report (`CONTEST_COIN_TEST_2026_12_24.md`).
- Tape: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, 512730 minutes (356.0625 days). Entry: 24-minute close move >= +2.50%, entered at the signal minute close.
- Contest: $1,000 start, goal +12% ($1,120), loss line $970 (-3%), one slot, one position, 72 starts (every 5th day, days 0..355).
- Exit: stop at the row stop, goal at the row goal, else close at the hold cap; 1m high/low taps; stop fills at min(open, stop line), goal at max(open, goal line); stop wins a same-minute tie.
- Stake: fixed $1,000 per trade, no compounding and no scaling by stop size. A smaller stop makes each loss smaller in dollars, and a smaller goal makes each win smaller in dollars. A pass needs +$120 net (for example 16 wins of +$7.50 with goal +0.75%), a floor touch needs -$30 net (8 losses of -$4.00 with stop -0.40%).
- Fill drag: qty = $1,000 / entry price; excess over the entry 5m bar's volume fills at its high; excess over the exit 5m bar's volume fills at its low. Own coin round-trip spread from `spread_table.json`.
- Passes column uses the spread-only net (same as the current-rule reports); the with-drag passes are in the next column. The engine has one slot and no cooldown.

| Row | Goal | Stop | Hold | Passes /72 (spread) | Passes /72 (drag) | Median days | Worst days | Runs hitting -3% | Win rate | Trades/day | Fill drag $/trade | Full-walk net $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | +0.75% | -0.40% | 60m | 0/72 | 0/72 | - | - | 71 | 34.2% | 12.18 | $0.00 | $-2,785.24 |
| 2 | +0.75% | -0.40% | 180m | 0/72 | 0/72 | - | - | 71 | 34.2% | 12.18 | $0.00 | $-2,788.66 |
| 3 | +0.75% | -0.60% | 60m | 1/72 | 1/72 | 6.79 | 6.79 | 69 | 42.9% | 10.12 | $0.00 | $-2,728.59 |
| 4 | +0.75% | -0.60% | 180m | 1/72 | 1/72 | 6.79 | 6.79 | 69 | 42.9% | 10.12 | $0.00 | $-2,719.74 |
| 5 | +0.75% | -0.80% | 60m | 2/72 | 2/72 | 7.40 | 8.20 | 70 | 49.5% | 8.76 | $0.00 | $-2,601.41 |
| 6 | +0.75% | -0.80% | 180m | 2/72 | 2/72 | 4.90 | 6.61 | 70 | 49.7% | 8.75 | $0.00 | $-2,560.19 |
| 7 | +0.75% | -1.00% | 60m | 4/72 | 4/72 | 9.91 | 17.40 | 68 | 54.6% | 7.90 | $0.00 | $-2,473.06 |
| 8 | +0.75% | -1.00% | 180m | 4/72 | 4/72 | 9.91 | 17.41 | 68 | 55.1% | 7.86 | $0.01 | $-2,428.40 |
| 9 | +1.00% | -0.40% | 60m | 1/72 | 1/72 | 6.61 | 6.61 | 70 | 29.1% | 10.61 | $0.00 | $-1,946.28 |
| 10 | +1.00% | -0.40% | 180m | 1/72 | 1/72 | 6.61 | 6.61 | 70 | 29.1% | 10.61 | $0.00 | $-1,954.56 |
| 11 | +1.00% | -0.60% | 60m | 3/72 | 3/72 | 6.61 | 8.19 | 68 | 37.2% | 8.76 | $0.00 | $-1,948.89 |
| 12 | +1.00% | -0.60% | 180m | 4/72 | 4/72 | 7.40 | 16.78 | 67 | 37.2% | 8.75 | $0.00 | $-1,953.44 |
| 13 | +1.00% | -0.80% | 60m | 6/72 | 6/72 | 7.40 | 13.20 | 65 | 43.4% | 7.52 | $0.00 | $-1,955.85 |
| 14 | +1.00% | -0.80% | 180m | 5/72 | 5/72 | 6.60 | 13.20 | 66 | 43.6% | 7.51 | $0.00 | $-1,893.39 |
| 15 | +1.00% | -1.00% | 60m | 6/72 | 6/72 | 7.71 | 17.37 | 65 | 48.5% | 6.83 | $0.00 | $-1,790.56 |
| 16 | +1.00% | -1.00% | 180m | 10/72 | 10/72 | 10.64 | 17.40 | 61 | 49.0% | 6.80 | $0.01 | $-1,724.04 |
| 17 | +1.50% | -0.40% | 60m | 8/72 | 8/72 | 8.99 | 23.88 | 64 | 22.8% | 8.62 | $0.00 | $-1,054.84 |
| 18 | +1.50% | -0.40% | 180m | 6/72 | 5/72 | 6.43 | 23.88 | 66 | 22.5% | 8.60 | $0.01 | $-1,074.06 |
| 19 | +1.50% | -0.60% | 60m | 11/72 | 11/72 | 7.68 | 16.89 | 61 | 29.8% | 7.07 | $0.00 | $-1,129.77 |
| 20 | +1.50% | -0.60% | 180m | 8/72 | 8/72 | 5.69 | 14.67 | 64 | 29.1% | 7.03 | $0.00 | $-1,263.25 |
| 21 | +1.50% | -0.80% | 60m | 12/72 | 12/72 | 7.52 | 19.66 | 60 | 35.7% | 6.21 | $0.00 | $-1,112.76 |
| 22 | +1.50% | -0.80% | 180m | 12/72 | 12/72 | 7.86 | 15.39 | 60 | 35.2% | 6.16 | $0.00 | $-1,097.07 |
| 23 | +1.50% | -1.00% | 60m | 7/72 | 7/72 | 8.08 | 17.85 | 65 | 39.8% | 5.64 | $0.01 | $-1,300.52 |
| 24 | +1.50% | -1.00% | 180m | 7/72 | 7/72 | 8.08 | 18.08 | 65 | 39.7% | 5.57 | $0.01 | $-1,289.06 |
| 25 | +2.00% | -0.40% | 60m | 8/72 | 8/72 | 8.13 | 23.81 | 64 | 18.9% | 7.52 | $0.00 | $-933.22 |
| 26 | +2.00% | -0.40% | 180m | 10/72 | 10/72 | 6.52 | 23.81 | 62 | 18.1% | 7.50 | $0.00 | $-867.45 |
| 27 | +2.00% | -0.60% | 60m | 12/72 | 12/72 | 7.88 | 23.85 | 59 | 25.1% | 6.15 | $0.00 | $-1,091.65 |
| 28 | +2.00% | -0.60% | 180m | 13/72 | 12/72 | 9.24 | 23.85 | 58 | 23.7% | 6.08 | $0.00 | $-1,136.46 |
| 29 | +2.00% | -0.80% | 60m | 13/72 | 13/72 | 7.72 | 23.87 | 59 | 30.8% | 5.41 | $0.00 | $-990.08 |
| 30 | +2.00% | -0.80% | 180m | 14/72 | 14/72 | 9.58 | 28.08 | 58 | 29.4% | 5.29 | $0.01 | $-869.46 |
| 31 | +2.00% | -1.00% | 60m | 11/72 | 11/72 | 8.20 | 15.80 | 61 | 34.9% | 4.92 | $0.00 | $-1,233.02 |
| 32 | +2.00% | -1.00% | 180m | 17/72 | 17/72 | 8.58 | 15.80 | 55 | 33.9% | 4.81 | $0.01 | $-839.67 |

Notes:
- Every one of the 32 rows has a negative full-walk net over the year. Passing more contests is not the same as making money: the tight-stop rows avoid a few fast losses but need many more wins to add +$120, and the wider rows pass more because one win adds more dollars.
- For comparison, the previous test's current rule (goal +1.50%, stop -1.25%, hold 180m; stop -1.25% is outside this grid) passed 9/72; the best row here (goal +2.00%, stop -1.00%, hold 180m) passes 17/72.
- Win rate and full-walk net come from the single greedy full-year walk of that row (one position at a time).
- Fill drag is small in every row: entries happen on high-volume signal bars and fit inside the 5m bar's volume; total drag over the year is in the JSON.
- Run outcomes per row are in `contest_exit_grid_2026_12_24.json` (`rows[i].spread_only`, `rows[i].with_fill_drag`).

**Answer:** Best row: goal +2.00%, stop -1.00%, hold 180m passes 17/72. Yes: 4 rows pass more than 12 of 72, the top is 17/72.

Files: `contest_exit_grid_2026_12_24.py`, `contest_exit_grid_2026_12_24.json`, `CONTEST_EXIT_GRID_2026_12_24.md`.
