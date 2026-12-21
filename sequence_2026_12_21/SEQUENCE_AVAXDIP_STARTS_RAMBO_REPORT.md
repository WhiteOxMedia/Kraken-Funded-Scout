# AVAXUSD dip — start-day test, shuffled coin, neighbour coins

- Created: 2026-12-21T20:21:18.660672+00:00
- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.
- Tape: `race_bars_back.npz`, 224 days (2026-01-01..2026-08-12), 1m bars. Same cost 0.08% round trip. Same setup: AVAXUSD dip W15 X2.5% P0.25 G5% H60. Same contest rule: $1,000 start, 5% risk with $1,000 slot cap (order $1,000), target $1,120 (+12%), floor $970 (-3%), floor checked on worst open mark and realised close, one position at a time.
- Start days: every 5th day, days 0..220, 45 starts.

## 1. Start-day test — AVAXUSD dip

- Starts: 45
- Passes: 25 / 45 (55.6%)
- Resolved starts (pass or floor): 27; pass rate among resolved: 92.6%
- Median days to pass: 75.3097
- Best days to pass: 21.0257; worst days to pass: 130.3097
- Floor touches: 2; no target by tape end: 18 (no trades: 0)
- Worst balance across starts: $957.53 (mean $989.44)

| Start day | Start date | Pass | Result | Days | Worst balance $ | Trades |
|---:|---|---|---|---:|---:|---:|
| 0 | 2026-01-01 | PASS | PASS | 36.03 | 991.28 | 14 |
| 5 | 2026-01-06 | PASS | PASS | 31.03 | 991.28 | 14 |
| 10 | 2026-01-11 | PASS | PASS | 26.03 | 991.28 | 14 |
| 15 | 2026-01-16 | PASS | PASS | 21.03 | 991.28 | 14 |
| 20 | 2026-01-21 | PASS | PASS | 38.32 | 986.47 | 15 |
| 25 | 2026-01-26 | PASS | PASS | 33.32 | 986.47 | 15 |
| 30 | 2026-01-31 | PASS | PASS | 124.13 | 987.33 | 17 |
| 35 | 2026-02-05 | FAIL | FAIL_floor | 0.64 | 957.53 | 2 |
| 40 | 2026-02-10 | PASS | PASS | 130.31 | 977.45 | 14 |
| 45 | 2026-02-15 | PASS | PASS | 125.31 | 977.45 | 14 |
| 50 | 2026-02-20 | PASS | PASS | 120.31 | 977.45 | 14 |
| 55 | 2026-02-25 | PASS | PASS | 115.31 | 982.98 | 13 |
| 60 | 2026-03-02 | PASS | PASS | 110.31 | 982.90 | 12 |
| 65 | 2026-03-07 | PASS | PASS | 105.31 | 982.90 | 12 |
| 70 | 2026-03-12 | PASS | PASS | 100.31 | 982.90 | 12 |
| 75 | 2026-03-17 | PASS | PASS | 95.31 | 982.90 | 12 |
| 80 | 2026-03-22 | PASS | PASS | 90.31 | 982.90 | 12 |
| 85 | 2026-03-27 | PASS | PASS | 85.31 | 997.62 | 11 |
| 90 | 2026-04-01 | PASS | PASS | 80.31 | 997.62 | 11 |
| 95 | 2026-04-06 | PASS | PASS | 75.31 | 997.62 | 11 |
| 100 | 2026-04-11 | PASS | PASS | 70.31 | 997.62 | 11 |
| 105 | 2026-04-16 | PASS | PASS | 65.31 | 996.22 | 10 |
| 110 | 2026-04-21 | PASS | PASS | 60.31 | 996.22 | 10 |
| 115 | 2026-04-26 | PASS | PASS | 55.31 | 996.22 | 10 |
| 120 | 2026-05-01 | PASS | PASS | 50.31 | 996.22 | 10 |
| 125 | 2026-05-06 | PASS | PASS | 45.31 | 996.22 | 10 |
| 130 | 2026-05-11 | FAIL | FAIL_no_target | - | 999.20 | 14 |
| 135 | 2026-05-16 | FAIL | FAIL_no_target | - | 999.20 | 14 |
| 140 | 2026-05-21 | FAIL | FAIL_no_target | - | 997.89 | 13 |
| 145 | 2026-05-26 | FAIL | FAIL_no_target | - | 997.89 | 13 |
| 150 | 2026-05-31 | FAIL | FAIL_no_target | - | 997.89 | 13 |
| 155 | 2026-06-05 | FAIL | FAIL_no_target | - | 975.91 | 12 |
| 160 | 2026-06-10 | FAIL | FAIL_no_target | - | 984.47 | 8 |
| 165 | 2026-06-15 | FAIL | FAIL_no_target | - | 984.47 | 8 |
| 170 | 2026-06-20 | FAIL | FAIL_no_target | - | 988.07 | 6 |
| 175 | 2026-06-25 | FAIL | FAIL_floor | 0.58 | 969.51 | 1 |
| 180 | 2026-06-30 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 185 | 2026-07-05 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 190 | 2026-07-10 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 195 | 2026-07-15 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 200 | 2026-07-20 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 205 | 2026-07-25 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 210 | 2026-07-30 | FAIL | FAIL_no_target | - | 994.32 | 3 |
| 215 | 2026-08-04 | FAIL | FAIL_no_target | - | 990.36 | 2 |
| 220 | 2026-08-09 | FAIL | FAIL_no_target | - | 995.34 | 1 |

## 2. Shuffled coin — AVAX series shuffled in 20 day blocks

- Shuffles: 20 (same seeds/permutations as prior checks), each shuffle runs the same 45-start test.
- Primary (real dip entry times, entry/exit prices from shuffled AVAX): pass total 0 / 900 starts; mean 0.00 / 45 per shuffle; median 0.00 / 45; range 0..0 / 45.
- Secondary (whole dip setup rerun on shuffled AVAX): pass total 175 / 900 starts; mean 8.75 / 45 per shuffle; median 9.00; range 1..19.

| Shuffle | Primary passes /45 | Secondary passes /45 | Primary median days |
|---:|---:|---:|---:|
| 0 | 0 | 9 | - |
| 1 | 0 | 16 | - |
| 2 | 0 | 6 | - |
| 3 | 0 | 19 | - |
| 4 | 0 | 6 | - |
| 5 | 0 | 7 | - |
| 6 | 0 | 7 | - |
| 7 | 0 | 3 | - |
| 8 | 0 | 11 | - |
| 9 | 0 | 9 | - |
| 10 | 0 | 8 | - |
| 11 | 0 | 9 | - |
| 12 | 0 | 4 | - |
| 13 | 0 | 9 | - |
| 14 | 0 | 13 | - |
| 15 | 0 | 6 | - |
| 16 | 0 | 13 | - |
| 17 | 0 | 1 | - |
| 18 | 0 | 9 | - |
| 19 | 0 | 10 | - |

## 3. Neighbour coins — 30-day correlation top three

Correlation definition: Pearson correlation of daily close-to-close returns over rolling 30-day windows, averaged over all windows in the 224-day tape.

| Rank | Coin | Mean 30d corr | Median 30d corr | Full-tape daily corr |
|---:|---|---:|---:|---:|
| 1 | SOLUSD | 0.8488 | 0.9034 | 0.8504 |
| 2 | ADAUSD | 0.8298 | 0.9151 | 0.8196 |
| 3 | SUIUSD | 0.8081 | 0.8285 | 0.7891 |
| 4 | XRPUSD | 0.8062 | 0.8548 | 0.7811 |
| 5 | ETHUSD | 0.7912 | 0.8499 | 0.8208 |
| 6 | BTCUSD | 0.7597 | 0.7932 | 0.7947 |
| 7 | UNIUSD | 0.7223 | 0.8535 | 0.7218 |
| 8 | NEARUSD | 0.6388 | 0.6126 | 0.6245 |
| 9 | TAOUSD | 0.6054 | 0.5752 | 0.6077 |
| 10 | ZECUSD | 0.5226 | 0.5205 | 0.5193 |
| 11 | HYPEUSD | 0.4654 | 0.4531 | 0.4226 |
| 12 | TRXUSD | 0.2314 | 0.2124 | 0.3185 |

Same dip rule and same 45-start test at 1k (plain fill, 5% risk, slot cap):

| Coin | Mean 30d corr | Passes / 45 | Pass rate | Median days | Best days | Worst days | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|
| SOLUSD | 0.8488 | 0 / 45 | 0.0% | - | - | - | 8 |
| ADAUSD | 0.8298 | 0 / 45 | 0.0% | - | - | - | 10 |
| SUIUSD | 0.8081 | 3 / 45 | 6.7% | 17.18 | 7.18 | 22.18 | 25 |

## 4. Verdict

- PHONE PUSH (research verdict only): AVAX dip passed 25/45 starts (92.6% of the 27 starts that resolved before tape end), median 75.3097 days, 2 floor touches; shuffled coin primary mean 0.0/45 (total 0/900), secondary mean 8.8/45; neighbour best 3/45. Live forward proof is still not started and no live file changed.
