# AVAXUSD dip — human hand lag and slippage cost (Rocky)

- Created: 2026-12-21T21:36:17.289811+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.
- Rule (`SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md`): AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at next 1m open, goal +5%, stop -2%, hold 60 minutes, one position, 0.08% round trip cost. Tape: first 224 days (2026-01-01..2026-08-12) of `race_bars_back.npz`. Holdout days 92-122 are never read.
- Note: this is the stop-2% forecast rule. The earlier start-day report used stop 2.5%, so its 25/45 count is not the baseline here.
- Net $ is over the 224-day tape at a $1,000 order. Win % counts trades with net > 0 after cost. Worst balance is the lowest marked balance from the day-0 $1,000 walk (realised close and worst open mark). The 45-start judge starts fresh at $1,000 on every 5th day (45 starts), $1,000 order, target $1,120, floor $970, pass = target before a floor touch.
- Method: a delay enters at a real later bar price and runs the same rule from that entry (levels and 60-bar hold from the delayed entry; one-position pick redone). 30 seconds is below the 1m bar grid: entry price is the midpoint of the entry bar's open and close, with the same 60 bars scanned after the entry bar. A worse fill raises the buy price by s%; exit levels, exit times and the 0.08% cost stay those of the rule. No-delay row matches the forecast sheet (33 trades, 69.7% wins, $268.00 net, worst $991.28).

## 1. Delay test (enter and exit later)

| Delay | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ (day-0 walk) | Worst bal $ (45 starts, worst) | 45-start pass | Median days | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| No delay | 33 | 69.7 | 268.00 | 0.81 | 991.28 | 962.53 | 27/45 | 70.31 | 1 |
| 30 seconds | 34 | 70.6 | 266.59 | 0.78 | 985.77 | 960.30 | 27/45 | 70.31 | 1 |
| 1 minute | 35 | 71.4 | 215.06 | 0.61 | 982.94 | 956.98 | 25/45 | 105.31 | 1 |
| 2 minutes | 34 | 61.8 | 232.62 | 0.68 | 978.56 | 960.30 | 30/45 | 92.81 | 1 |
| 5 minutes | 31 | 67.7 | 317.21 | 1.02 | 982.61 | 962.74 | 31/45 | 60.31 | 3 |

- Hand cost at 30s vs no delay: net $-1.41, win rate +0.9 points, worst balance $-5.51, 45-start passes +0.
- Hand cost at 1m vs no delay: net $-52.94, win rate +1.7 points, 45-start passes -2 (median pass days 105.31 vs 70.31).
- The delayed exits re-pick trades, so trade counts and entries differ slightly from the no-delay row. With only 33 base trades, single signals move the totals.

## 2. Slippage test (worse entry fill, no delay)

| Worse fill | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ (day-0 walk) | Worst bal $ (45 starts, worst) | 45-start pass | Median days | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| None | 33 | 69.7 | 268.00 | 0.81 | 991.28 | 962.53 | 27/45 | 70.31 | 1 |
| 0.05% | 33 | 66.7 | 251.36 | 0.76 | 990.29 | 961.55 | 25/45 | 75.31 | 1 |
| 0.10% | 33 | 66.7 | 234.74 | 0.71 | 989.29 | 960.56 | 25/45 | 85.31 | 1 |
| 0.25% | 33 | 63.6 | 184.97 | 0.56 | 986.31 | 957.63 | 7/45 | 139.13 | 1 |

- Each worse fill costs about its own size per trade: net $ falls from $268.00 to $251.36 at 0.05%, $234.74 at 0.10% and $184.97 at 0.25%. Win rate falls because a few small wins turn into losses.
- The 45-start judge drops hard at 0.25% fill: 7/45 passes (37 starts do not reach $1,120 before the tape ends) because each pass needs +$120 on a $1,000 order.
- Note: the contest floor is checked on the open mark with the worse fill, so worst balance is lower than no delay at each slip level.

## 3. Combined realistic case: 1 minute late + 0.10% worse fill

| Case | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ (day-0 walk) | Worst bal $ (45 starts, worst) | 45-start pass | Median days | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1m + 0.10% | 35 | 65.7 | 179.85 | 0.51 | 980.90 | 955.02 | 8/45 | 136.63 | 1 |

- Full-tape: 35 trades, win rate 65.7%, net $179.85 (mean 0.51% per trade), worst balance $980.90.
- Contest walk from $1,000 (day 0, target $1,120, floor $970): **PASS**, 154.13 days, final $1,122.33, worst balance $980.90, 22 trades, floor touch: none. 45-start judge: 8/45 passes, 36 starts run out of tape without the target.
- Target hit on 2026-06-04 (day 154), balance $1122.33. Balance path: $991.87, $990.07, $996.57, $1016.09, $1025.18, $1024.40, $1037.02, $1046.34, $1074.57, $1052.79, $1031.01, $1037.09, $1046.09, $1024.31, $1072.46, $1068.30, $1073.42, $1078.14, $1077.44, $1083.58, $1091.69, $1122.33.

## 4. Phone speed and largest surviving delay

- A phone trader who taps 20 to 40 seconds after the push is near the 30-second row. **Yes, the rule still works at that speed**: net $266.59 vs $268.00 ($-1.41), win rate 70.6% vs 69.7%, worst balance $985.77 vs $991.28, 45-start pass 27/45 vs 27/45.
- Survival bar: total net on the 224-day tape > 0 AND the 45-start judge passes at least half the starts (>= 23 of 45).
- Largest tested delay that survives: **35 minutes** (net $119.84, win 56.0%, 45-start pass 23/45, floor touches 7). First tested delay that fails: 40 minutes (net $72.73, 45-start pass 0/45).
- If you also require no more floor touches than no delay (1 of 45), the largest clean delay is **10 minutes**: net $253.45, win 63.6%, 45-start pass 31/45.
- Read the long delays with care. At 30-35 minutes the floor touches rise to 7 of 45 (no delay: 1) and the pass count sits at the bar (23-24 of 45). The 33-trade tape makes the result bumpy: 40 minutes fails with 0/45, 45 minutes passes 8/45, 60-90 minutes pass 0/45, 120 minutes has negative net. Delays up to 10 minutes keep 25-31 of 45 passes and net $215-$342, but 3 of 45 starts hit the floor at 3-7 minutes. All of this is in-sample on the tuned 224-day tape; it does not prove forward results.

| Delay (min) | Trades | Win % | Net $ | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches | Beats bar |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 33 | 69.7 | 268.00 | 0.81 | 991.28 | 27/45 | 70.31 | 1 | yes |
| 0.5 | 34 | 70.6 | 266.59 | 0.78 | 985.77 | 27/45 | 70.31 | 1 | yes |
| 1 | 35 | 71.4 | 215.06 | 0.61 | 982.94 | 25/45 | 105.31 | 1 | yes |
| 2 | 34 | 61.8 | 232.62 | 0.68 | 978.56 | 30/45 | 92.81 | 1 | yes |
| 3 | 32 | 65.6 | 215.54 | 0.67 | 987.58 | 30/45 | 92.81 | 3 | yes |
| 4 | 30 | 73.3 | 341.91 | 1.14 | 986.51 | 31/45 | 55.31 | 3 | yes |
| 5 | 31 | 67.7 | 317.21 | 1.02 | 982.61 | 31/45 | 60.31 | 3 | yes |
| 7 | 30 | 83.3 | 339.45 | 1.13 | 985.73 | 31/45 | 41.24 | 3 | yes |
| 10 | 33 | 63.6 | 253.45 | 0.77 | 985.79 | 31/45 | 90.31 | 1 | yes |
| 15 | 28 | 75.0 | 272.22 | 0.97 | 988.08 | 31/45 | 56.23 | 2 | yes |
| 20 | 30 | 73.3 | 220.08 | 0.73 | 982.29 | 31/45 | 81.23 | 2 | yes |
| 30 | 27 | 74.1 | 148.34 | 0.55 | 968.23 | 24/45 | 77.34 | 7 | yes |
| 35 | 25 | 56.0 | 119.84 | 0.48 | 954.01 | 23/45 | 74.85 | 7 | yes |
| 40 | 26 | 46.1 | 72.73 | 0.28 | 938.25 | 0/45 | - | 7 | no |
| 45 | 24 | 50.0 | 107.10 | 0.45 | 970.93 | 8/45 | 152.35 | 0 | no |
| 60 | 27 | 44.4 | 46.96 | 0.17 | 929.26 | 0/45 | - | 11 | no |
| 90 | 24 | 66.7 | 96.55 | 0.40 | 981.64 | 0/45 | - | 4 | no |
| 120 | 21 | 52.4 | -18.89 | -0.09 | 947.18 | 0/45 | - | 31 | no |

## Limits

- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.
- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. 30 seconds is a half-bar estimate from the 1m bar midpoint, not tick data.
- Trades are picked from 48 raw signals on 224 days; delays change the picked set. These rows are in-sample sensitivities of one rule.

Files: `sweep_out/sequence_avaxdip_handlag_rocky.json`, `sequence_avaxdip_handlag_2026_12_21.py`, this report.
