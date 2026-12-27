# Coin repeat robustness check — AVAXUSD dip and ZECUSD hump

- Created: 2026-12-21T19:50:29.924030+00:00
- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.
- Tape: `race_bars_back.npz`, strict unseen window 2026-01-01..2026-08-12 (224 days, 13 coins).
- Cost: 0.08% round trip, charged once on exit. Stop = entry move X. Stop wins a same-bar tie.
- Tune half: first 112 days; test half: second 112 days. Best setting picked on the tune half only (tune trades >= 10).
- Expanded grid: W 10/15/20/30 min; X 1.5..3.5% in 0.25% steps; pullback/bounce 0.2/0.25/0.35/0.5 of X; goal 3/4/5/6/8%; hold 60/120/180/240 min = 2880 settings per coin and pattern.
- Shuffle: 20 runs, same seed base as the first batch. Permute whole UTC day blocks inside tune half and inside test half, stitch each day at previous close.
  - Winner main pass: each shuffled run re-runs the expanded grid, picks the best setting on the shuffled tune half, and records its shuffled test net. The winner must beat the max of those 20 values and the fixed-setting 20-shuffle max.
  - Neighbour rows and swap check: fixed setting on the same 20 shuffled tapes; compare test net to the max of those 20.

## Winner and expanded-grid result

| Coin | Pattern | Candidate | Setting | Tune net % (n) | Test net % (n) | Shuffle max grid % | Shuffle max fixed % | Result |
|---|---|---|---|---|---|---|---|---|
| AVAXUSD | dip | original winner | W15 X2.5% P0.25 G5% H60 | 0.7291 (29) | 1.1175 (19) | n/a | 0.8871 | PASS |
| AVAXUSD | dip | expanded tune pick | W20 X3.5% P0.2 G8% H60 | 1.5218 (16) | 1.4678 (7) | 1.4678 | 1.4678 | FAIL |
| ZECUSD | hump | original winner | W15 X2.5% P0.25 G5% H240 | 0.2683 (117) | 0.1840 (171) | n/a | 0.2618 | FAIL |
| ZECUSD | hump | expanded tune pick | W30 X3.25% P0.35 G6% H240 | 1.3072 (76) | -0.5047 (121) | -0.3282 | -0.1818 | FAIL |

## Neighbourhood tables

A neighbour differs from the centre by one step in one axis of the expanded grid. A neighbour passes when its own test net is above 0, test trades >= 10, and test net beats its own fixed-setting 20-shuffle max.

### AVAXUSD dip — around expanded-grid winner W20 X3.5% P0.2 G8% H60

- Neighbours: 6. Neighbours that pass: 2.

| Relation | Setting | Tune net % (n) | Test net % (n) | Shuffle max fixed % | Pays test (net>0) | Trades >= 10 | Beats shuffle | Pass |
|---|---|---|---|---|---|---|---|---|
| winner | W20 X3.5% P0.2 G8% H60 | 1.5218 (16) | 1.4678 (7) | 1.4678 | yes | no | no | FAIL |
| window_min -5min | W15 X3.5% P0.2 G8% H60 | 1.6617 (8) | 1.3900 (5) | 1.1557 | yes | no | yes | FAIL |
| window_min +10min | W30 X3.5% P0.2 G8% H60 | 1.2294 (24) | 1.3017 (12) | 1.3017 | yes | yes | yes | PASS |
| entry_move_pct -0.25% | W20 X3.25% P0.2 G8% H60 | 1.2897 (21) | 1.2426 (11) | 1.0916 | yes | yes | yes | PASS |
| pullback_frac +0.05xX | W20 X3.5% P0.25 G8% H60 | 1.1837 (14) | 1.2170 (7) | 1.2170 | yes | no | yes | FAIL |
| goal_pct -2% | W20 X3.5% P0.2 G6% H60 | 1.3788 (16) | 1.4678 (7) | 1.4678 | yes | no | no | FAIL |
| hold_min +60min | W20 X3.5% P0.2 G8% H120 | 1.3834 (16) | 2.5964 (7) | 2.5964 | yes | no | no | FAIL |

### AVAXUSD dip — around original winner W15 X2.5% P0.25 G5% H60

- Neighbours: 9. Neighbours that pass: 8.

| Relation | Setting | Tune net % (n) | Test net % (n) | Shuffle max fixed % | Pays test (net>0) | Trades >= 10 | Beats shuffle | Pass |
|---|---|---|---|---|---|---|---|---|
| winner | W15 X2.5% P0.25 G5% H60 | 0.7291 (29) | 1.1175 (19) | 0.8871 | yes | yes | yes | PASS |
| window_min -5min | W10 X2.5% P0.25 G5% H60 | 0.5749 (17) | 0.6201 (15) | 0.4911 | yes | yes | yes | PASS |
| window_min +5min | W20 X2.5% P0.25 G5% H60 | 0.7924 (35) | 0.5675 (30) | 0.6009 | yes | yes | no | FAIL |
| entry_move_pct -0.25% | W15 X2.25% P0.25 G5% H60 | 0.5978 (38) | 0.8194 (27) | 0.6355 | yes | yes | yes | PASS |
| entry_move_pct +0.25% | W15 X2.75% P0.25 G5% H60 | 0.5986 (24) | 0.9249 (13) | 0.9249 | yes | yes | yes | PASS |
| pullback_frac -0.05xX | W15 X2.5% P0.2 G5% H60 | 0.5392 (32) | 1.1474 (19) | 0.9242 | yes | yes | yes | PASS |
| pullback_frac +0.1xX | W15 X2.5% P0.35 G5% H60 | 0.4754 (25) | 1.0010 (16) | 0.8543 | yes | yes | yes | PASS |
| goal_pct -1% | W15 X2.5% P0.25 G4% H60 | 0.6257 (29) | 1.1325 (19) | 0.9000 | yes | yes | yes | PASS |
| goal_pct +1% | W15 X2.5% P0.25 G6% H60 | 0.8326 (29) | 1.0336 (19) | 0.8146 | yes | yes | yes | PASS |
| hold_min +60min | W15 X2.5% P0.25 G5% H120 | 0.3427 (29) | 1.7831 (19) | 1.5247 | yes | yes | yes | PASS |

### ZECUSD hump — around expanded-grid winner W30 X3.25% P0.35 G6% H240

- Neighbours: 8. Neighbours that pass: 0.

| Relation | Setting | Tune net % (n) | Test net % (n) | Shuffle max fixed % | Pays test (net>0) | Trades >= 10 | Beats shuffle | Pass |
|---|---|---|---|---|---|---|---|---|
| winner | W30 X3.25% P0.35 G6% H240 | 1.3072 (76) | -0.5047 (121) | -0.1818 | no | yes | no | FAIL |
| window_min -10min | W20 X3.25% P0.35 G6% H240 | 0.6116 (58) | -0.6417 (93) | -0.3010 | no | yes | no | FAIL |
| entry_move_pct -0.25% | W30 X3% P0.35 G6% H240 | 0.9253 (100) | -0.4043 (145) | -0.1600 | no | yes | no | FAIL |
| entry_move_pct +0.25% | W30 X3.5% P0.35 G6% H240 | 1.2704 (65) | -0.7892 (104) | -0.3282 | no | yes | no | FAIL |
| pullback_frac -0.1xX | W30 X3.25% P0.25 G6% H240 | 0.8829 (93) | -0.5817 (138) | -0.2824 | no | yes | no | FAIL |
| pullback_frac +0.15xX | W30 X3.25% P0.5 G6% H240 | 0.9352 (64) | -0.1603 (97) | 0.0828 | no | yes | no | FAIL |
| goal_pct -1% | W30 X3.25% P0.35 G5% H240 | 1.0801 (76) | -0.4802 (121) | -0.1766 | no | yes | no | FAIL |
| goal_pct +2% | W30 X3.25% P0.35 G8% H240 | 1.0242 (76) | -0.4161 (121) | -0.0847 | no | yes | no | FAIL |
| hold_min -60min | W30 X3.25% P0.35 G6% H180 | 1.1482 (76) | -0.5565 (121) | -0.3437 | no | yes | no | FAIL |

### ZECUSD hump — around original winner W15 X2.5% P0.25 G5% H240

- Neighbours: 9. Neighbours that pass: 0.

| Relation | Setting | Tune net % (n) | Test net % (n) | Shuffle max fixed % | Pays test (net>0) | Trades >= 10 | Beats shuffle | Pass |
|---|---|---|---|---|---|---|---|---|
| winner | W15 X2.5% P0.25 G5% H240 | 0.2683 (117) | 0.1840 (171) | 0.2618 | yes | yes | no | FAIL |
| window_min -5min | W10 X2.5% P0.25 G5% H240 | 0.2007 (93) | 0.0787 (131) | 0.2074 | yes | yes | no | FAIL |
| window_min +5min | W20 X2.5% P0.25 G5% H240 | 0.1325 (164) | -0.1260 (216) | 0.0035 | no | yes | no | FAIL |
| entry_move_pct -0.25% | W15 X2.25% P0.25 G5% H240 | 0.1099 (168) | 0.2171 (220) | 0.3309 | yes | yes | no | FAIL |
| entry_move_pct +0.25% | W15 X2.75% P0.25 G5% H240 | 0.1973 (90) | -0.1647 (136) | 0.0771 | no | yes | no | FAIL |
| pullback_frac -0.05xX | W15 X2.5% P0.2 G5% H240 | -0.0028 (135) | 0.1424 (184) | 0.2431 | yes | yes | no | FAIL |
| pullback_frac +0.1xX | W15 X2.5% P0.35 G5% H240 | 0.1178 (104) | -0.1131 (155) | 0.1331 | no | yes | no | FAIL |
| goal_pct -1% | W15 X2.5% P0.25 G4% H240 | 0.2214 (117) | -0.0286 (171) | 0.0851 | no | yes | no | FAIL |
| goal_pct +1% | W15 X2.5% P0.25 G6% H240 | 0.4008 (117) | 0.1151 (171) | 0.2978 | yes | yes | no | FAIL |
| hold_min -60min | W15 X2.5% P0.25 G5% H180 | 0.1786 (117) | 0.1497 (171) | 0.2226 | yes | yes | no | FAIL |

## Month-by-month net (full 224-day tape)

### AVAXUSD dip — expanded-grid winner W20 X3.5% P0.2 G8% H60

| Month | Trades | Mean net % | Sum net % | Pays | Half |
|---|---|---|---|---|---|
| 2026-01 | 5 | 0.7845 | 3.9223 | yes | tune |
| 2026-02 | 10 | 2.0071 | 20.0710 | yes | tune |
| 2026-03 | 1 | 0.3553 | 0.3553 | yes | tune |
| 2026-04 | 0 | 0.0000 | 0.0000 | no | tune+test |
| 2026-05 | 0 | 0.0000 | 0.0000 | no | test |
| 2026-06 | 7 | 1.4678 | 10.2748 | yes | test |
| 2026-07 | 0 | 0.0000 | 0.0000 | no | test |
| 2026-08 | 0 | 0.0000 | 0.0000 | no | test |

- Months that pay (mean net > 0): 4 of 4 months with trades (of 8 calendar months).
- Test-half months that pay: 1 of 1 months with trades.
- Biggest single test trade: 3.7108% on day 154; test total net 10.2748% (7 trades); share = 36.1%.

### AVAXUSD dip — original winner W15 X2.5% P0.25 G5% H60

| Month | Trades | Mean net % | Sum net % | Pays | Half |
|---|---|---|---|---|---|
| 2026-01 | 11 | 0.4147 | 4.5613 | yes | tune |
| 2026-02 | 15 | 1.0270 | 15.4049 | yes | tune |
| 2026-03 | 2 | 0.5195 | 1.0390 | yes | tune |
| 2026-04 | 1 | 0.1398 | 0.1398 | yes | tune+test |
| 2026-05 | 2 | 0.9122 | 1.8244 | yes | test |
| 2026-06 | 14 | 1.3760 | 19.2636 | yes | test |
| 2026-07 | 0 | 0.0000 | 0.0000 | no | test |
| 2026-08 | 3 | 0.0484 | 0.1451 | yes | test |

- Months that pay (mean net > 0): 7 of 7 months with trades (of 8 calendar months).
- Test-half months that pay: 3 of 3 months with trades.
- Biggest single test trade: 4.9200% on day 170; test total net 21.2331% (19 trades); share = 23.2%.

### ZECUSD hump — expanded-grid winner W30 X3.25% P0.35 G6% H240

| Month | Trades | Mean net % | Sum net % | Pays | Half |
|---|---|---|---|---|---|
| 2026-01 | 17 | 0.7517 | 12.7781 | yes | tune |
| 2026-02 | 25 | 0.4394 | 10.9842 | yes | tune |
| 2026-03 | 14 | 2.1639 | 30.2948 | yes | tune |
| 2026-04 | 21 | 2.1428 | 44.9997 | yes | tune+test |
| 2026-05 | 25 | 0.1907 | 4.7663 | yes | test |
| 2026-06 | 89 | -0.6257 | -55.6906 | no | test |
| 2026-07 | 6 | -1.6427 | -9.8562 | no | test |
| 2026-08 | 0 | 0.0000 | 0.0000 | no | test |

- Months that pay (mean net > 0): 5 of 7 months with trades (of 8 calendar months).
- Test-half months that pay: 1 of 4 months with trades.
- Biggest single test trade: not defined (test net total is not positive).

### ZECUSD hump — original winner W15 X2.5% P0.25 G5% H240

| Month | Trades | Mean net % | Sum net % | Pays | Half |
|---|---|---|---|---|---|
| 2026-01 | 26 | 0.0062 | 0.1623 | yes | tune |
| 2026-02 | 51 | -0.1934 | -9.8635 | no | tune |
| 2026-03 | 20 | 1.0722 | 21.4447 | yes | tune |
| 2026-04 | 22 | 0.9941 | 21.8713 | yes | tune+test |
| 2026-05 | 33 | 0.7549 | 24.9110 | yes | test |
| 2026-06 | 131 | 0.0086 | 1.1210 | yes | test |
| 2026-07 | 5 | 0.6409 | 3.2047 | yes | test |
| 2026-08 | 0 | 0.0000 | 0.0000 | no | test |

- Months that pay (mean net > 0): 6 of 7 months with trades (of 8 calendar months).
- Test-half months that pay: 4 of 4 months with trades.
- Biggest single test trade: 4.9200% on day 124; test total net 31.4602% (171 trades); share = 15.6%.

## Halves swapped (first half test, second half tune)

Setup fixed per row. Tune half = days 112-223 (second half); test half = days 0-111 (first half). Shuffle max = max of 20 fixed-setting shuffles with swapped halves.

| Coin | Pattern | Setup | Swap tune net % (n) | Swap test net % (n) | Swap shuffle max % | Result |
|---|---|---|---|---|---|---|
| AVAXUSD | dip | expanded winner W20 X3.5% P0.2 G8% H60 | 1.4678 (7) | 1.5218 (16) | 1.7782 | FAIL |
| AVAXUSD | dip | original winner W15 X2.5% P0.25 G5% H60 | 1.1175 (19) | 0.7291 (29) | 0.6902 | PASS |
| ZECUSD | hump | expanded winner W30 X3.25% P0.35 G6% H240 | -0.5047 (121) | 1.3072 (76) | 1.2457 | FAIL |
| ZECUSD | hump | original winner W15 X2.5% P0.25 G5% H240 | 0.1840 (171) | 0.2683 (117) | 0.1176 | PASS |

## Final verdict

Pass rule: expanded-grid tune pick passes (tune and test net > 0, both trades >= 10, test > shuffle max); swap check of that pick passes; hill has at least 3 passing neighbours; biggest test trade share is 50% or less; at least half of active months pay.

| Coin | Pattern | Expanded | Swap | Hill | Biggest trade <=50% | Months pay | Verdict | Reasons |
|---|---|---|---|---|---|---|---|---|
| AVAXUSD | dip | FAIL | FAIL | False (2/6) | yes | 4/4 | FAIL | test_trades<10, test_net<=shuffle_max, swap_fail, hill<3_neighbours |
| ZECUSD | hump | FAIL | FAIL | False (0/8) | no | 5/7 | FAIL | test_net<=0, test_net<=shuffle_max, swap_fail, hill<3_neighbours, biggest_trade_share_na_(test_net<=0) |

### Original-setup diagnostic (first-batch pass setting)

Pass rule for this diagnostic: fixed-shuffle pass, hill >= 3 passing neighbours around the original setting, swap pass, biggest share <= 50%, at least half of active months pay.

| Coin | Pattern | Original setting | Tune net % (n) | Test net % (n) | Fixed shuffle max % | Neighbours pass | Swap | Biggest share | Months pay | Fixed-shuffle pass | Overall |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AVAXUSD | dip | W15 X2.5% P0.25 G5% H60 | 0.7291 (29) | 1.1175 (19) | 0.8871 | 8/9 | PASS | 23.2% | 7/7 | PASS | PASS |
| ZECUSD | hump | W15 X2.5% P0.25 G5% H240 | 0.2683 (117) | 0.1840 (171) | 0.2618 | 0/9 | PASS | 15.6% | 6/7 | FAIL | FAIL |

Note: the original-setup diagnostic uses the fixed-setting 20-shuffle max; its neighbour rows are one grid step from the original setting. The main verdict above is for the expanded-grid tune pick; the diagnostic verdict asks whether the first-batch pass setup itself has a hill and survives the other checks.

