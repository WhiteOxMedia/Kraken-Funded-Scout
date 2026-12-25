# 39 unseen days — dip and hump discovery check (Rambo)

- Created: 2026-12-21T20:46:27.885982+00:00
- Branch: `sandbox-results`. Paper only; no book started; no live file changed.
- Tape: `race_bars_back.npz`, last 39 days 2026-08-13..2026-09-21 (56160 minutes), 13 coins. No setting was tuned on these days.
- This is a discovery check only. Any finding must be re-validated on the 224-day main tape (2026-01-01..2026-08-12) before it counts.
- Grid: same as earlier coin scan — patterns hump and dip; W 5/15 min; X 0.5/1.0/1.5/2.0/2.5/3.0%; P = 0.25*X; stop = X; goal 2/3/5%; hold 60/120/240 min; 108 settings per coin and pattern; 2,808 settings total.
- Cost: 0.08% round trip charged once on exit. Stop wins a same-bar tie. Entry at next 1m open.
- Best setting per coin and pattern: highest average net per trade on the 39 days with at least 1 trade. Raw grid nets use every trigger, as in the earlier coin scan. The floor walk uses one position at a time, $1,000 start, order = min($1,000, 5% * balance / stop), floor $970 on worst open mark and realised close, and walks the full 39 days.

## Coin table (best pattern per coin by average net per trade)

| Coin | Pattern | Best setting | Grid trades | Total net % | Avg net %/trade | Walk trades | Final $ | Worst $ | Floor OK | Main tape same pattern |
|---|---|---|---|---|---|---|---|---|---|---|
| ADAUSD | dip | W5 X3% G5% H60 | 5 | 6.76 | 1.353 | 5 | 1067.64 | 990.97 | yes | FAIL |
| AVAXUSD | hump | W15 X1.5% G5% H240 | 64 | 71.71 | 1.120 | 32 | 1239.54 | 938.39 | NO | FAIL |
| BTCUSD | hump | W5 X1.5% G2% H60 | 2 | 1.64 | 0.818 | 2 | 1016.36 | 999.20 | yes | FAIL |
| ETHUSD | hump | W15 X2.5% G5% H240 | 5 | 4.20 | 0.840 | 4 | 992.80 | 973.44 | yes | FAIL |
| HYPEUSD | dip | W5 X3% G5% H120 | 2 | 6.62 | 3.308 | 1 | 1049.20 | 1000.00 | yes | FAIL |
| NEARUSD | hump | W5 X3% G5% H240 | 4 | 8.29 | 2.073 | 4 | 1082.92 | 998.15 | yes | FAIL |
| SOLUSD | hump | W5 X3% G2% H240 | 1 | 1.92 | 1.920 | 1 | 1019.20 | 988.81 | yes | FAIL |
| SUIUSD | dip | W5 X3% G3% H240 | 5 | 8.65 | 1.730 | 5 | 1086.52 | 987.13 | yes | FAIL |
| TAOUSD | hump | W15 X3% G3% H120 | 5 | 6.85 | 1.370 | 5 | 1068.48 | 999.08 | yes | FAIL |
| TRXUSD | dip | W5 X1% G2% H120 | 1 | 0.57 | 0.567 | 1 | 1005.67 | 1000.00 | yes | FAIL |
| UNIUSD | dip | W5 X3% G5% H120 | 5 | 10.49 | 2.097 | 4 | 1072.42 | 999.58 | yes | FAIL |
| XRPUSD | hump | W15 X2.5% G5% H120 | 22 | 24.71 | 1.123 | 17 | 1214.50 | 996.83 | yes | FAIL |
| ZECUSD | dip | W5 X3% G3% H240 | 6 | 15.07 | 2.512 | 6 | 1150.72 | 988.54 | yes | FAIL |

## All 26 coin-pattern rows (sorted by average net per trade)

| Coin | Pattern | Best setting | Grid trades | Total net % | Avg net %/trade | Walk trades | Final $ | Worst $ | Floor OK | Main tape row |
|---|---|---|---|---|---|---|---|---|---|---|
| HYPEUSD | dip | W5 X3% G5% H120 | 2 | 6.62 | 3.308 | 1 | 1049.20 | 1000.00 | yes | FAIL |
| HYPEUSD | hump | W5 X2.5% G5% H120 | 3 | 7.69 | 2.563 | 3 | 1076.90 | 1000.00 | yes | FAIL |
| ZECUSD | dip | W5 X3% G3% H240 | 6 | 15.07 | 2.512 | 6 | 1150.72 | 988.54 | yes | FAIL |
| UNIUSD | dip | W5 X3% G5% H120 | 5 | 10.49 | 2.097 | 4 | 1072.42 | 999.58 | yes | FAIL |
| NEARUSD | hump | W5 X3% G5% H240 | 4 | 8.29 | 2.073 | 4 | 1082.92 | 998.15 | yes | FAIL |
| SOLUSD | hump | W5 X3% G2% H240 | 1 | 1.92 | 1.920 | 1 | 1019.20 | 988.81 | yes | FAIL |
| SUIUSD | dip | W5 X3% G3% H240 | 5 | 8.65 | 1.730 | 5 | 1086.52 | 987.13 | yes | FAIL |
| SUIUSD | hump | W5 X3% G5% H120 | 4 | 6.69 | 1.672 | 2 | 1009.07 | 956.47 | NO | FAIL |
| NEARUSD | dip | W5 X3% G2% H60 | 6 | 8.79 | 1.465 | 6 | 1087.90 | 995.50 | yes | FAIL |
| TAOUSD | hump | W15 X3% G3% H120 | 5 | 6.85 | 1.370 | 5 | 1068.48 | 999.08 | yes | FAIL |
| ADAUSD | dip | W5 X3% G5% H60 | 5 | 6.76 | 1.353 | 5 | 1067.64 | 990.97 | yes | FAIL |
| XRPUSD | hump | W15 X2.5% G5% H120 | 22 | 24.71 | 1.123 | 17 | 1214.50 | 996.83 | yes | FAIL |
| AVAXUSD | hump | W15 X1.5% G5% H240 | 64 | 71.71 | 1.120 | 32 | 1239.54 | 938.39 | NO | FAIL |
| SOLUSD | dip | W5 X3% G2% H120 | 2 | 1.95 | 0.973 | 1 | 1019.20 | 975.50 | yes | FAIL |
| AVAXUSD | dip | W5 X1% G5% H240 | 58 | 55.82 | 0.962 | 33 | 1365.11 | 999.20 | yes | PASS |
| ZECUSD | hump | W15 X2.5% G5% H240 | 69 | 64.03 | 0.928 | 49 | 1366.76 | 944.26 | NO | PASS |
| TAOUSD | dip | W5 X2% G2% H240 | 9 | 8.30 | 0.922 | 9 | 1083.00 | 993.56 | yes | FAIL |
| ETHUSD | hump | W15 X2.5% G5% H240 | 5 | 4.20 | 0.840 | 4 | 992.80 | 973.44 | yes | FAIL |
| BTCUSD | hump | W5 X1.5% G2% H60 | 2 | 1.64 | 0.818 | 2 | 1016.36 | 999.20 | yes | FAIL |
| XRPUSD | dip | W5 X3% G3% H60 | 8 | 5.31 | 0.664 | 8 | 1053.14 | 993.65 | yes | FAIL |
| TRXUSD | dip | W5 X1% G2% H120 | 1 | 0.57 | 0.567 | 1 | 1005.67 | 1000.00 | yes | FAIL |
| UNIUSD | hump | W5 X3% G5% H240 | 6 | 2.92 | 0.486 | 6 | 1029.15 | 946.14 | NO | FAIL |
| ADAUSD | hump | W15 X3% G5% H120 | 6 | 2.62 | 0.437 | 5 | 1017.75 | 987.20 | yes | FAIL |
| TRXUSD | hump | W5 X2% G2% H240 | 1 | 0.43 | 0.433 | 1 | 1004.33 | 998.62 | yes | FAIL |
| BTCUSD | dip | W15 X1% G2% H60 | 25 | 5.91 | 0.236 | 16 | 1058.13 | 995.31 | yes | FAIL |
| ETHUSD | dip | W15 X2% G2% H60 | 9 | 2.07 | 0.230 | 6 | 1026.20 | 990.15 | yes | FAIL |

## Floor check

- Paying coins: 13 of 13. Paying coin-pattern rows: 26 of 26.
- Coin-best rows that stay above $970: 12. Coin-best rows that dip under $970: 1.
  - AVAXUSD hump: worst $938.39, final $1239.54.
- Pattern rows that dip under $970 (4): AVAXUSD hump $938.39, SUIUSD hump $956.47, UNIUSD hump $946.14, ZECUSD hump $944.26.
- A coin that pays but dips under $970 is not useful for a contest.
- One-position walk final above $1,000: 12 of 13. Below $1,000: ETHUSD $992.80.
- Coin-best rows both above $970 and above $1,000 after the walk: 11 of 13.
- Note: ETHUSD's best grid row was positive on all triggers (+4.20% over 5 triggers), but the one-position walk ended at $992.80. Raw grid net and the walk can differ when triggers overlap.

## Answers to the three questions

1. Did AVAX dip stay the best? No on average net per trade: AVAX dip best grid row is rank 15/26 and AVAX coin is rank 10/13. Yes on total net and final balance among rows that stayed above $970: AVAX dip best grid row is rank 1/22 by total and rank 1/22 by final balance. Its best setting is W5 X1.0% G5% H240 (58 grid trades, total 55.82%, avg 0.962%/trade, walk 33 trades, final $1,365.11, worst $999.20). The old locked W15 X2.5% G5% H60 paid 2.80% over 8 trades, final $1,028.00, worst $992.76.
2. Did any other coin pay on its own? Yes. 12 other coins had a positive best grid row (all 13 of 13 coins did). In the one-position $1,000 walk, 11 of those other coins finished above $1,000; ETHUSD walk ended at $992.80.
3. Did any coin pay that failed on the main tape? Yes. Main tape first scan passed only AVAXUSD dip and ZECUSD hump. On 39 days all 26 coin-pattern rows paid; 24 of them failed their main-tape row, and 11 coins with no main-tape-passing row paid here: ADAUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD. In the one-position walk, 10 of those 11 coins finished above $1,000; ETHUSD ended at $992.80.

## What the 39 days can and cannot support

- Can support: a short discovery list of positive settings on 2026-08-13..2026-09-21; a first look at floor safety on that short path; a rough comparison of AVAX dip with the other 12 coins.
- Cannot support: a pass verdict, proof of edge, robustness, or live use. The slice is 39 days, much shorter than the 75-day tuned-tape median, and the scan tests 2,808 settings. Positive rows can come from selection. Re-validate every finding on the 224-day main tape first.

## One-line view

This 39-day slice is discovery only: all 13 coins had a positive best grid row, 11 coin-best rows were both above $970 and above $1,000 after the walk (AVAX hump breached $970; ETH ended $992.80), and AVAX dip is top floor-safe by total/final but not by average net per trade; it proves no edge until re-validated on the 224-day main tape.

Files: `sweep_out/sequence_unseen39_rambo.json`, `sequence_unseen39_2026_12_21.py`, this report. No book started; no live file changed.
