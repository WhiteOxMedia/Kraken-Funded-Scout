# AVAX dip weakness fix and dip relatives (Rambo)

- Created: 2026-12-21T21:17:22.243249+00:00
- Branch: `sandbox-results`. Paper only; no book started; no live file changed.
- Tape: 224 days 2026-01-01..2026-08-12, 1m bars. 19 coins: 13 race-tape coins + 6 cheap archive coins (ARB, HBAR, ALGO, FARTCOIN, PENGU, PUMP).
- Only judge: 45 starts (every 5th day, days 0..220), $1,000 start, target $1,120, floor $970, one position, 5% risk with $1,000 slot cap unless marked, cost 0.08% round trip, floor on worst open mark and realised close.

## 1. AVAX dip smaller stop, same entries (W15 X2.5% G5% H60)

| Stop % | First trade half | Passes /45 | Floor touches | Median days | Best days | Worst days | Min worst $ |
|---:|---|---:|---:|---:|---:|---:|---:|
| 2.5 | no | 25 | 2 | 75.31 | 21.03 | 130.31 | 957.53 |
| 2.5 | yes | 25 | 2 | 75.31 | 21.03 | 130.31 | 964.12 |
| 2.0 | no | 27 | 1 | 70.31 | 11.03 | 130.31 | 962.53 |
| 2.0 | yes | 25 | 1 | 75.31 | 11.03 | 130.31 | 966.62 |
| 1.5 | no | 26 | 5 | 82.81 | 20.31 | 155.85 | 967.10 |
| 1.5 | yes | 27 | 4 | 85.31 | 20.31 | 155.85 | 943.09 |

- Stop 2.0% with first trade half=no is best: 27/45 passes, 1 floor touch(es), median 70.3097 days. Baseline 2.5% full: 25/45, 2 floors. Zero floor touches was not reached.

## 2. Position sizing with the best stop

Best stop from step 1: **2.0%**; first trade half: no.

| Rule | Risk % | Passes /45 | Floor touches | Median days | Min worst $ |
|---|---:|---:|---:|---:|---:|
| slot cap $1,000 | 3% | 27 | 1 | 70.31 | 962.53 |
| slot cap $1,000 | 5% | 27 | 1 | 70.31 | 962.53 |
| slot cap $1,000 | 7% | 27 | 1 | 70.31 | 962.53 |
| no slot cap | 3% | 27 | 5 | 38.71 | 960.30 |
| no slot cap | 5% | 19 | 17 | 29.13 | 933.83 |
| no slot cap | 7% | 14 | 23 | 36.63 | 907.36 |

- With the $1,000 slot cap, risk 3%, 5% and 7% give the same result (27/45 passes, 1 floor touch(es), median 70.3097 days) because the cap binds. Uncapped sensitivity: 3% gives 27/45 with 5 floor touches (median 38.7104 days); 5% gives 19/45 with 17 floors; 7% gives 14/45 with 23 floors. Use 5% with the slot cap for the wider hunt.

## 3. Four dip relatives on AVAX (same grid around each)

- Grid: X in {1.5, 2.5, 3.0}%, bounce 0.25*X, goal in {3,5}%, stop in {1.5, 2.0, 2.5}%, hold 60 min; 18 settings per relative.
- Definitions: {'4h_drop': '4-hour drop: close <= close 240 minutes earlier * (1-X); then track low, enter next open after close >= low*(1+0.25*X).', '3candle_drop': '3-candle drop: 3 consecutive lower 1m closes and close <= close 3 bars earlier * (1-X); then track low, enter next open after close >= low*(1+0.25*X).', '20bar_low': '20-bar low drop: close <= close 20 bars earlier * (1-X) and close below the lowest low of the prior 20 bars; then track low, enter next open after close >= low*(1+0.25*X).', 'spike_drop': 'drop after a spike: spike up X% over 15 minutes, then close falls 0.5*X from the high, then track low and enter next open after close >= low*(1+0.25*X).'}

| Relative | Best X % | Goal % | Stop % | Passes /45 | Floor touches | Median days | Best days | Worst days | Zero-floor passes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4-hour drop | 2.5 | 5 | 1.5 | 3 | 30 | 28.84 | 24.08 | 33.84 | - |
| 3-candle drop | 1.5 | 5 | 1.5 | 28 | 4 | 82.81 | 20.31 | 170.31 | - |
| drop below 20-bar low | 2.5 | 5 | 1.5 | 18 | 10 | 86.49 | 45.31 | 155.63 | - |
| drop after spike | 1.5 | 5 | 2.0 | 7 | 14 | 90.64 | 75.39 | 100.64 | - |

- Best rows: 4-hour drop 3/45 (floors 30, median 28.84 days; X2.5 G5 S1.5); 3-candle drop 28/45 (floors 4, median 82.81 days; X1.5 G5 S1.5); drop below 20-bar low 18/45 (floors 10, median 86.49 days; X2.5 G5 S1.5); drop after spike 7/45 (floors 14, median 90.64 days; X1.5 G5 S2.0). AVAX plain dip best is 27/45 with 1 floor touch(es). No relative beats the plain AVAX dip on both counts: 3-candle drop has more passes (28 vs 27) but more floor touches (4 vs 1).

## 4. Wider hunt: plain AVAX dip rule on all 18 other coins

- Rule: dip W15 X2.5% P0.625%, goal 5%, stop 2.0%, hold 60 min, risk 5% with $1,000 slot cap; 45-start judge only.

| Coin | Passes /45 | Floor touches | Median days | Best days | Worst days | Min worst $ |
|---|---:|---:|---:|---:|---:|---:|
| TAOUSD | 11 | 22 | 62.93 | 7.93 | 83.48 | 950.12 |
| UNIUSD | 11 | 25 | 82.41 | 17.41 | 107.41 | 945.58 |
| PUMPUSD | 8 | 31 | 28.47 | 11.23 | 115.70 | 904.40 |
| HYPEUSD | 7 | 28 | 15.76 | 2.32 | 30.76 | 950.48 |
| ETHUSD | 6 | 2 | 141.63 | 129.13 | 154.13 | 954.55 |
| HBARUSD | 6 | 22 | 19.69 | 11.03 | 32.19 | 957.61 |
| FARTCOINUSD | 5 | 32 | 5.80 | 2.18 | 20.80 | 942.98 |
| ZECUSD | 3 | 29 | 20.61 | 13.11 | 38.11 | 950.28 |
| SUIUSD | 2 | 26 | 7.27 | 7.18 | 7.35 | 953.59 |
| NEARUSD | 1 | 33 | 93.01 | 93.01 | 93.01 | 932.13 |
| BTCUSD | 0 | 0 | - | - | - | 988.88 |
| TRXUSD | 0 | 0 | - | - | - | 997.48 |
| XRPUSD | 0 | 1 | - | - | - | 967.58 |
| SOLUSD | 0 | 5 | - | - | - | 960.36 |
| ADAUSD | 0 | 8 | - | - | - | 953.45 |
| ARBUSD | 0 | 22 | - | - | - | 951.83 |
| ALGOUSD | 0 | 29 | - | - | - | 950.05 |
| PENGUUSD | 0 | 30 | - | - | - | 927.74 |

- Coins passing more than 20 of 45 starts: none.

## 5. Verdict

- Nothing beats the plain AVAX dip on both passes and floor touches: AVAX dip (stop 2.0%, risk 5% cap) passes 27/45 with 1 floor touch(es); 3-candle drop has 28/45 passes but 4 floor touches; zero floor touches was not reached; no other coin passes more than 20/45.

Files: `sweep_out/sequence_dip_relatives_rambo.json`, `sequence_dip_relatives_2026_12_21.py`, this report.
