# AVAXUSD dip — limit-entry grid hill check (Rocky)

- Created: 2026-12-21T21:51:29.345127+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.
- Rule and method: same as the limit-entry test (`sequence_avaxdip_limit_2026_12_21.py`). AVAX/USD, 1m bars, first 224 days (2026-01-01..2026-08-12) of `race_bars_back.npz`; holdout days 92-122 are never read. Buy limit at trigger close x (1 - k) after the 0.625% turn-up; fill = limit price if any of the next N bars trades down to it; exits from the fill bar: goal +5%, stop -2%, hold 60 minutes, one position, 0.08% round trip cost. No fill in N minutes = miss.
- 45-start judge: fresh $1,000 on every 5th day (45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. Net $ is on filled trades only at a $1,000 order over 224 days.
- Class: **good** = 45-start passes >= 23 and net > 0. **hill** = good cell with at least 2 good in-grid neighbours, at least half of its in-grid neighbours good, and net within 25% of the mean net of its good neighbours. **spike** = good cell that fails that test. **below bar** = not good.

## 1. Grid table (36 cells)

| Limit below trigger | Wait (min) | Net $ (filled) | Fills | Misses | 45-start passes | Median days | Floor touches | Class |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.12% | 6 | 202.04 | 29 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.12% | 7 | 202.04 | 29 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.12% | 8 | 202.04 | 29 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.12% | 10 | 223.83 | 30 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.12% | 12 | 219.50 | 31 | 6 | 30/45 | 92.81 | 1 | hill |
| 0.12% | 15 | 219.50 | 31 | 6 | 30/45 | 92.81 | 1 | hill |
| 0.15% | 6 | 212.52 | 26 | 10 | 30/45 | 92.81 | 1 | hill |
| 0.15% | 7 | 212.52 | 26 | 10 | 30/45 | 92.81 | 1 | hill |
| 0.15% | 8 | 228.55 | 27 | 9 | 30/45 | 92.81 | 1 | hill |
| 0.15% | 10 | 250.65 | 28 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.15% | 12 | 246.62 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.15% | 15 | 246.62 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.18% | 6 | 167.09 | 24 | 12 | 7/45 | 139.13 | 1 | below bar |
| 0.18% | 7 | 216.29 | 25 | 11 | 30/45 | 92.81 | 1 | hill |
| 0.18% | 8 | 232.54 | 27 | 9 | 30/45 | 92.81 | 1 | hill |
| 0.18% | 10 | 254.95 | 28 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.18% | 12 | 251.22 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.18% | 15 | 251.22 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.20% | 6 | 169.76 | 24 | 12 | 7/45 | 139.13 | 1 | below bar |
| 0.20% | 7 | 218.96 | 25 | 11 | 30/45 | 92.81 | 1 | hill |
| 0.20% | 8 | 235.61 | 27 | 9 | 30/45 | 92.81 | 1 | hill |
| 0.20% | 10 | 258.22 | 28 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.20% | 12 | 254.69 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.20% | 15 | 254.69 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.22% | 6 | 173.41 | 24 | 12 | 7/45 | 139.13 | 1 | below bar |
| 0.22% | 7 | 222.61 | 25 | 11 | 30/45 | 92.81 | 1 | hill |
| 0.22% | 8 | 239.36 | 26 | 10 | 30/45 | 92.81 | 1 | hill |
| 0.22% | 10 | 262.96 | 28 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.22% | 12 | 259.62 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.22% | 15 | 259.62 | 29 | 7 | 30/45 | 92.81 | 1 | hill |
| 0.25% | 6 | 160.06 | 22 | 14 | 7/45 | 139.13 | 1 | below bar |
| 0.25% | 7 | 209.26 | 23 | 13 | 30/45 | 92.81 | 1 | hill |
| 0.25% | 8 | 231.50 | 25 | 11 | 30/45 | 92.81 | 1 | hill |
| 0.25% | 10 | 255.70 | 27 | 9 | 30/45 | 92.81 | 1 | hill |
| 0.25% | 12 | 252.67 | 28 | 8 | 30/45 | 92.81 | 1 | hill |
| 0.25% | 15 | 252.67 | 28 | 8 | 30/45 | 92.81 | 1 | hill |

- Cells: 32 hill, 0 spike, 4 below bar. Net $ runs from $160.06 to $262.96.
- Fills and misses move smoothly with the grid. The only drop is the 6-minute wait at 0.18-0.25% below: those 4 cells pass 7/45 and fail the good bar. The 12- and 15-minute rows are identical because no limit fills between 12 and 15 minutes.

## 2. Is 0.20% / 10m a hill or a spike?

- **0.20% / 10m is inside a hill, not a spike.** It is a 'hill' cell: 8 of its 8 neighbours are good, net $258.22 vs the 8-neighbour average of $248.87 (+$9.35, 3.8%).
- 8 neighbours of 0.20% / 10m: average net $248.87 (range $232.54 to $262.96), average passes 30.0/45, average floor touches 1.0, average median days 92.81, average fills 27.88, average misses 8.12.
- The whole upper-right block (0.18-0.25% below, 7-15 minute waits) passes 30/45 with 1 floor touch and median 92.81 days. The 3-minute row in the prior test was the left edge of the hill; within this grid the pass count falls at 6 minutes, not at 10.
- One cell is slightly better than 0.20% / 10m: 0.22% / 10m, net $262.96, 30/45 passes. Lone spikes in this grid: none.

## 3. Steadier setting

- **Steadiest setting: 0.22% below the trigger close, 12-minute wait** (label `limit_below_0.22pct_wait_12m`). It has the highest 3x3 neighbourhood average net among interior hill cells ($256.76) with its own cell at $259.62 and an 8-neighbour average of $256.40.
- 0.22% / 12m: fills 29, misses 7, 45-start passes 30/45, median 92.81 days, floor touches 1, worst day-0 balance $987.12, win rate 72.4%, net $259.62.
- Its 3x3 neighbourhood (cell plus 8 neighbours) averages $256.76 net and 30.0/45 passes.
- Missed-signal cost at 0.22% / 12m: 7 missed signals; at the next open they would have made $39.24. Filled trades made $259.62 vs $245.65 for the same signals bought at the next open ($+13.97).

## 4. Limit order vs paying market at the push (0.05% worse fill)

| Entry | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches | Misses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Market at next open (no delay) | 33 | 69.7 | 268.00 | 0.81 | 991.28 | 27/45 | 70.31 | 1 | 0 |
| Market at push, 0.05% worse fill | 33 | 66.7 | 251.36 | 0.76 | 990.29 | 25/45 | 75.31 | 1 | 0 |
| Limit 0.20%, 10m (prior winner) | 28 | 75.0 | 258.22 | 0.92 | 986.92 | 30/45 | 92.81 | 1 | 8 |
| Steadiest limit 0.22%, 12m | 29 | 72.4 | 259.62 | 0.90 | 987.12 | 30/45 | 92.81 | 1 | 7 |
| Top-net limit 0.22%, 10m | 28 | 75.0 | 262.96 | 0.94 | 987.12 | 30/45 | 92.81 | 1 | 8 |

- Plain answer: the limit is worth the missed signals only by a little. At 0.22% / 12m the limit makes $259.62 vs $251.36 for market at the push with a 0.05% worse fill ($8.26 higher over 224 days), and passes 30/45 starts vs 25/45. It gives up 7 missed signals that would have made $39.24 at the next open, and it passes slower (median 92.81 vs 75.31 days). The prior winner 0.20% / 10m makes $258.22 ($6.86 higher than market 0.05% worse fill) with 30/45 passes and 8 misses; the top net cell 0.22% / 10m makes $262.96 ($11.60 higher) with 30/45 passes and 8 misses. So the limit adds only about $7-$12 of net over 224 days and 5 more starts of 45; it is worth it if the order can be placed at the push and left to work, and it is not a big edge over simply paying market at the push if the fill is close to the push price.

## 5. Recommendation for a hand-trader

**Use a buy limit 0.22% below the trigger close with a 12-minute wait** (0.22% / 10m has the top net cell at $262.96; 0.20% / 10m is inside the same hill); the hill edges out paying market at the push with a 0.05% worse fill by about $7-$12 net over 224 days and 5 more 45-start passes while giving up 7-8 missed signals.

## Limits

- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.
- Fill = limit price even when the bar opens below it (conservative). Exit scan starts the bar after the fill bar. 1m OHLC bars cannot show the order inside a minute.
- The 48 raw signals give 21-33 filled trades per cell. The hill is smooth in net and fills, but the pass count has a cliff at the 6-minute wait, and the whole grid is in-sample on the tuned 224-day tape.

Files: `sweep_out/sequence_avaxdip_limit_hill_rocky.json`, `sequence_avaxdip_limit_hill_2026_12_21.py`, this report.
