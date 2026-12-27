# Sequence coin repeat scan — hump and dip (back tape)

- Created: 2026-12-21T19:28:11.320968+00:00
- Batch: `rambo`; worker: Rambo; paper only.
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days); only these days are read; the 39 overlap days (2026-08-13..2026-09-21) are not read.
- Cost: contest 0.08% round trip, charged once on exit (stress 0.12%).
- Tune half: first 112 days. Test half: second 112 days. Best setting is picked on the tune half only (tune trades >= 10).
- Pass rule: tune net > 0, test net > 0, test trades >= 10, and test net > the max of 20 shuffle runs. permute whole UTC day blocks inside tune half and inside test half, stitch each day at previous close, run the same grid, pick the best setting on the shuffled tune half, compare real test net to max shuffled test net

## Coins

- Tape coins (13): ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD.
- Funded contest list (13): XRPUSD, SOLUSD, HYPEUSD, SUIUSD, AVAXUSD, UNIUSD, ADAUSD, NEARUSD, TAOUSD, TRXUSD, BTCUSD, ETHUSD, ZECUSD.
- Tape coins in the Funded contest list: ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD.
- Tape coins not in the Funded contest list: none.

## Patterns and grid

- Hump: fast rise of X% over 5 or 15 minutes; pullback of P = 0.25 x X% from the high; entry on the resumption (close rises P% from the pullback low).
- Dip: fast fall of X% over 5 or 15 minutes; bounce of P = 0.25 x X% from the low; entry on the turn up (close rises P% from the low).
- Entry: open of the next 1-minute bar after the trigger close. Exit: goal, stop = entry move X, hold cap; stop wins a same-bar tie. Grid: W 5/15 x X 0.5/1.0/1.5/2.0/2.5/3.0% x goal 2/3/5% x hold 60/120/240 min = 108 settings per coin and pattern.

## Pass table (all coins and patterns)

| Coin | Pattern | Best setting | Tune net % (n) | Test net % (n) | Shuffle max % | Result | Fail reason |
|---|---|---|---|---|---|---|---|
| ADAUSD | hump | W5 X2% G5% H60 | 0.2425 (19) | 0.6411 (7) | 0.4466 | FAIL | test_trades<10 |
| ADAUSD | dip | W15 X3% G5% H60 | 0.9478 (15) | 1.8950 (1) | 1.8950 | FAIL | test_trades<10, test_net<=shuffle_max |
| AVAXUSD | hump | W15 X3% G3% H120 | 0.9050 (11) | 0.0163 (5) | -0.3452 | FAIL | test_trades<10 |
| AVAXUSD | dip | W15 X2.5% G5% H60 | 0.7291 (29) | 1.1175 (19) | 0.8871 | PASS | - |
| BTCUSD | hump | W15 X2% G2% H240 | 0.5351 (15) | -0.2827 (4) | 0.0022 | FAIL | test_trades<10, test_net<=0, test_net<=shuffle_max |
| BTCUSD | dip | W15 X2% G2% H240 | 0.0577 (17) | 1.9200 (1) | 1.9200 | FAIL | test_trades<10, test_net<=shuffle_max |
| ETHUSD | hump | W5 X2% G5% H60 | 0.2174 (17) | 0.1537 (4) | 0.1537 | FAIL | test_trades<10, test_net<=shuffle_max |
| ETHUSD | dip | W15 X3% G3% H60 | 1.3152 (13) | 0.1470 (2) | 1.2169 | FAIL | test_trades<10, test_net<=shuffle_max |
| HYPEUSD | hump | W5 X3% G2% H240 | 0.5564 (11) | 1.4244 (3) | 0.0910 | FAIL | test_trades<10 |
| HYPEUSD | dip | W15 X3% G5% H120 | 2.4086 (12) | 1.2553 (10) | 1.2553 | FAIL | test_net<=shuffle_max |
| NEARUSD | hump | W15 X2.5% G3% H120 | 0.6405 (28) | -0.0149 (88) | 0.1173 | FAIL | test_net<=0, test_net<=shuffle_max |
| NEARUSD | dip | W15 X3% G5% H60 | 1.0283 (21) | -0.5049 (39) | -0.5608 | FAIL | test_net<=0 |
| SOLUSD | hump | W15 X3% G5% H240 | 1.3173 (11) | 0.2950 (2) | 1.2271 | FAIL | test_trades<10, test_net<=shuffle_max |
| SOLUSD | dip | W15 X3% G5% H60 | 1.1419 (21) | 2.4276 (3) | 2.4276 | FAIL | test_trades<10, test_net<=shuffle_max |
| SUIUSD | hump | W5 X1% G3% H240 | -0.0131 (272) | -0.2883 (188) | -0.1403 | FAIL | tune_net<=0, test_net<=0, test_net<=shuffle_max |
| SUIUSD | dip | W15 X3% G5% H60 | 0.7538 (26) | 0.2373 (9) | 1.6273 | FAIL | test_trades<10, test_net<=shuffle_max |
| TAOUSD | hump | W15 X3% G3% H240 | 0.5144 (38) | 0.6555 (15) | 0.8382 | FAIL | test_net<=shuffle_max |
| TAOUSD | dip | W5 X3% G3% H240 | 0.3121 (11) | -0.6800 (5) | -0.0406 | FAIL | test_trades<10, test_net<=0, test_net<=shuffle_max |
| TRXUSD | hump | W15 X0.5% G2% H240 | 0.0410 (46) | -0.3426 (25) | -0.3035 | FAIL | test_net<=0, test_net<=shuffle_max |
| TRXUSD | dip | W5 X0.5% G2% H120 | -0.0544 (20) | -0.0903 (28) | -0.0488 | FAIL | tune_net<=0, test_net<=0, test_net<=shuffle_max |
| UNIUSD | hump | W15 X3% G2% H240 | 0.6003 (16) | -0.0435 (7) | 1.9200 | FAIL | test_trades<10, test_net<=0, test_net<=shuffle_max |
| UNIUSD | dip | W5 X2% G2% H60 | 0.2193 (33) | -0.3118 (14) | 0.3576 | FAIL | test_net<=0, test_net<=shuffle_max |
| XRPUSD | hump | W15 X3% G5% H240 | 0.3698 (20) | 1.1520 (1) | 1.1520 | FAIL | test_trades<10, test_net<=shuffle_max |
| XRPUSD | dip | W15 X3% G5% H240 | 0.8074 (16) | 2.3234 (1) | 2.3234 | FAIL | test_trades<10, test_net<=shuffle_max |
| ZECUSD | hump | W15 X2.5% G5% H240 | 0.2683 (117) | 0.1840 (171) | -0.2348 | PASS | - |
| ZECUSD | dip | W5 X3% G5% H240 | 1.6545 (14) | -0.3413 (35) | 0.1180 | FAIL | test_net<=0, test_net<=shuffle_max |

## Summary

- Rows tested: 26 (13 coins x 2 patterns).
- Pass: 2. Fail: 24.
- Fail reasons (rows can have more than one): test_trades<10=15, test_net<=shuffle_max=20, test_net<=0=10, tune_net<=0=2.

## Top three setups by test net that beat their shuffle

1. AVAXUSD dip (W15 X2.5% G5% H60): test net 1.1175%, tune net 0.7291%, shuffle max 0.8871%.
2. ZECUSD hump (W15 X2.5% G5% H240): test net 0.1840%, tune net 0.2683%, shuffle max -0.2348%.

## Limits

- Simulation only. No live config, rule 71, live bot or paper book setting was changed.
- 1-minute OHLC bars cannot show the order inside a bar. Stop wins a same-bar tie (stop_first).
- Pullback/bounce size P = 0.25 x X is a fixed choice for this scan; it is not tuned.
