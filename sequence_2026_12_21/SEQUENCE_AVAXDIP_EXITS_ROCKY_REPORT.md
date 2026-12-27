# AVAXUSD dip — exit variants on the tuned tape and 39 unseen days (Rocky)

- Created: 2026-12-21T22:05:22.192241+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, market entry at the next 1m open, one position, $1,000 order, stop wins same-bar ties, 0.08% round trip cost on exit. Holdout days 92-122 are never read.
- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC, 39 days), loaded as its own slice like the forecast unseen run.
- 45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. On unseen days the slice allows 8 starts (every 5th day, days 0..35); 39 days is shorter than the 70-90 day median pass time, so all unseen rows pass 0/8. Use unseen as a net and drawdown check.
- Half-trail rule: sell half at +2% when the trade high reaches it; trail the rest at peak high x (1 - trail); the -2% stop stays; ties: stop, then half target, then trail; trail exit price = min(close, trail stop), same as Rambo's faster sweep; time exit at close of the hold; cost 0.08% per half notional.
- Trend time stop: from the close of minute 20 through minute 60, exit at the first close below the entry price; stop and goal still take priority.

## 1. Hold time (goal 5%, stop 2%)

| Hold (min) | Trades | Win % | Net $ (tuned) | vs 60m $ | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ | Unseen win % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 35 | 57.1 | 137.68 | -130.32 | 7/45 | 155.31 | 2 | 986.91 | 40.30 | 75.0 |
| 45 | 34 | 61.8 | 141.61 | -126.39 | 7/45 | 155.31 | 5 | 993.69 | 41.55 | 75.0 |
| 60 | 33 | 69.7 | 268.00 | +0.00 | 27/45 | 70.31 | 1 | 991.28 | 38.00 | 75.0 |
| 90 | 33 | 69.7 | 309.57 | +41.57 | 31/45 | 76.25 | 1 | 996.80 | 56.53 | 50.0 |
| 120 | 33 | 63.6 | 241.15 | -26.85 | 27/45 | 66.25 | 5 | 983.16 | 77.92 | 75.0 |

- Cutting the 60-minute hold costs money: at 30 minutes net falls $130.32 to $137.68 and 45-start passes fall from 27 to 7; at 45 minutes net falls $126.39 to $141.61 with 7/45 passes and 5 floor touches.
- Extending to 90 minutes adds $41.57 tuned ($309.57) and $18.53 unseen ($56.53), raises 45-start passes from 27 to 31/45, keeps 1 floor touch (base 1), median 76.25 vs 70.31 days. Unseen win rate falls to 50.0% (4/8) but unseen net is higher: the biggest unseen winner runs to 4.71% ($47.08) and the average win rises from $13.27 to $27.10.
- Extending to 120 minutes loses $26.85 tuned vs 60 ($241.15), keeps 27/45 passes, but floor touches rise to 5/45 and unseen net is $77.92.

## 2. Goal and stop together (hold 60 minutes)

| Goal % | Stop % | Trades | Win % | Net $ (tuned) | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 1.5 | 38 | 60.5 | 187.18 | 26/45 | 82.81 | 5 | 991.28 | 78.58 |
| 3 | 2 | 33 | 69.7 | 233.91 | 8/45 | 56.68 | 1 | 991.28 | 63.58 |
| 3 | 2.5 | 33 | 69.7 | 213.91 | 7/45 | 119.91 | 2 | 991.28 | 75.81 |
| 4 | 1.5 | 38 | 60.5 | 204.87 | 26/45 | 81.21 | 5 | 991.28 | 74.60 |
| 4 | 2 | 33 | 69.7 | 251.09 | 25/45 | 75.31 | 1 | 991.28 | 64.60 |
| 4 | 2.5 | 33 | 69.7 | 231.09 | 20/45 | 97.81 | 2 | 991.28 | 54.60 |
| 5 | 1.5 | 38 | 60.5 | 212.02 | 26/45 | 82.81 | 5 | 991.28 | 48.00 |
| 5 | 2.5 | 33 | 69.7 | 248.00 | 25/45 | 75.31 | 2 | 991.28 | 28.00 |
| 6 | 1.5 | 38 | 60.5 | 206.08 | 26/45 | 82.83 | 5 | 991.28 | 48.00 |
| 6 | 2 | 33 | 69.7 | 262.06 | 16/45 | 97.62 | 1 | 991.28 | 38.00 |
| 6 | 2.5 | 33 | 69.7 | 242.06 | 8/45 | 28.53 | 2 | 991.28 | 28.00 |
| 8 | 1.5 | 38 | 60.5 | 226.08 | 26/45 | 62.83 | 5 | 991.28 | 48.00 |
| 8 | 2 | 33 | 69.7 | 282.06 | 16/45 | 92.83 | 1 | 991.28 | 38.00 |
| 8 | 2.5 | 33 | 69.7 | 262.06 | 8/45 | 23.55 | 2 | 991.28 | 28.00 |

- Plain goal 5% / stop 2% (row hold_60 above) has the best 45-start pass count of the grid: 27/45. Best grid net is goal 8% / stop 2% at $282.06, but it passes only 16/45. Stop 1.5% rows take 38 trades, pass 26/45, but hit the floor 5/45 (base 1). Stop 2.5% rows hit the floor 2/45 and pass at most 25/45. Raising the goal to 6% or 8% (stop 2%) adds net but cuts passes to 16/45; lowering the goal to 3-4% (stop 2% or 2.5%) adds unseen net ($54.60-$75.81) but passes 7-25/45 tuned.
What the hold and the grid say: the 60-minute plain 5/2 row is a solid centre, but the 90-minute hold beats every grid cell on the judge.

## 3. Half at 2% then trail, against the plain goal 5%

| Exit | Trades | Win % | Net $ (tuned) | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Plain goal 5%, stop 2%, hold 60 | 33 | 69.7 | 268.00 | 27/45 | 70.31 | 1 | 991.28 | 38.00 |
| Sell half at +2%, trail 1%, stop 2%, hold 60 | 36 | 72.2 | 214.41 | 16/45 | 123.08 | 1 | 991.28 | 29.08 |
| Sell half at +2%, trail 1.5%, stop 2%, hold 60 | 36 | 72.2 | 209.68 | 8/45 | 123.08 | 1 | 991.28 | 41.36 |
| Sell half at +2%, trail 2%, stop 2%, hold 60 | 36 | 72.2 | 236.49 | 25/45 | 104.91 | 1 | 991.28 | 32.30 |

- Plain goal 5% makes more: $268.00 vs the best trail row $236.49 (trail 2%). It also passes more starts: 27/45 vs 25/45 for trail 2% and 8-16/45 for trails 1-1.5%.
- Floor touches are the same: 1/45 for plain and all three trail rows (worst day-0 balance $991.28 vs $991.28). The trail rows win a bit more often (72.2% vs 69.7%) but cut the big winners, so net is lower.
- Unseen net: plain $38.00; trails $29.08 (1%), $41.36 (1.5%), $32.30 (2%). Trail 1.5% is slightly ahead on unseen but far behind on tuned passes (8/45).

## 4. Time stop with a trend check (exit below entry after 20 minutes) vs hold 60

| Exit | Trades | Win % | Net $ (tuned) | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Trend exit below entry from minute 20 | 37 | 32.4 | 45.70 | 0/45 | - | 12 | 934.32 | 39.50 |
| Plain hold 60 (goal 5%, stop 2%) | 33 | 69.7 | 268.00 | 27/45 | 70.31 | 1 | 991.28 | 38.00 |

- The trend time stop is much worse: net $45.70 vs $268.00, win rate 32.4% vs 69.7%, 45-start passes 0/45 vs 27/45, floor touches 12 vs 1, worst balance $934.32. Early exits cut winners and many small losses follow.

## 5. Best eight rows (ranked by 45-start pass count, then tuned net)

| Rank | Variant | Net $ (tuned) | Trades | Win % | 45-start pass | Median days | Floor touches | Unseen net $ |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Hold 90m, goal 5%, stop 2% | 309.57 | 33 | 69.7 | 31/45 | 76.25 | 1 | 56.53 |
| 2 | Hold 60m, goal 5%, stop 2% (base) | 268.00 | 33 | 69.7 | 27/45 | 70.31 | 1 | 38.00 |
| 3 | Hold 120m, goal 5%, stop 2% | 241.15 | 33 | 63.6 | 27/45 | 66.25 | 5 | 77.92 |
| 4 | Goal 8%, stop 1.5%, hold 60m | 226.08 | 38 | 60.5 | 26/45 | 62.83 | 5 | 48.00 |
| 5 | Goal 5%, stop 1.5%, hold 60m | 212.02 | 38 | 60.5 | 26/45 | 82.81 | 5 | 48.00 |
| 6 | Goal 6%, stop 1.5%, hold 60m | 206.08 | 38 | 60.5 | 26/45 | 82.83 | 5 | 48.00 |
| 7 | Goal 4%, stop 1.5%, hold 60m | 204.87 | 38 | 60.5 | 26/45 | 81.21 | 5 | 74.60 |
| 8 | Goal 3%, stop 1.5%, hold 60m | 187.18 | 38 | 60.5 | 26/45 | 82.81 | 5 | 78.58 |

- Rank rule: highest 45-start pass count; tie-break highest tuned net. The floor-touch column shows risk: rows 4-8 (stop 1.5%) pass 26/45 but hit the floor 5 times out of 45 against 1 for the 60- and 90-minute hold.

## 6. Recommendation

**Move the hold from 60 to 90 minutes; keep goal 5% and stop 2%.** Hold 90 beats hold 60 on the 45-start judge: 31/45 passes vs 27/45, with the same 1 floor touch, median 76.25 vs 70.31 days, tuned net $309.57 vs $268.00 (+$41.57), and unseen net $56.53 vs $38.00 (+$18.53; 4/8 wins). Shorter holds lose money: 30m $137.68 and 45m $141.61 with 7/45 and 7/45 passes; 120m makes $241.15 with 5 floor touches. The goal/stop grid has no row that beats hold 90: plain 5/2 is the grid's best pass count (27/45), stop 1.5% passes 26/45 but hits the floor 5/45, and goal 8/stop 2 makes $282.06 tuned but only 16/45 passes. Selling half at +2% with a 1-2% trail loses to plain goal 5% ($236.49 best trail vs $268.00) with the same 1 floor touch. The 20-minute trend exit fails (0/45 passes, 12 floor touches, net $45.70). So plain goal 5% and stop 2% stay; the 60-minute hold does not stay.

## Limits

- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.
- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. The half-trail row assumes the +2% half sale happens on the first bar whose high reaches +2% and books the trail exit at min(close, trail stop). The trend row checks closes from the 20th minute after entry.
- Unseen slice is 39 days (12 raw signals, 8-10 trades). A single trade moves the unseen net a lot; the unseen 8-start judge cannot produce a pass because the slice is shorter than the median pass time.
- The whole grid is in-sample on the tuned 224-day tape. The 90-minute hold is better on both tapes here, but the unseen sample is small.

Files: `sweep_out/sequence_avaxdip_exits_rocky.json`, `sequence_avaxdip_exits_2026_12_21.py`, this report.
