# Random-search winner in the real contest shape — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. No live rule, config, fee, book, scanner, cache, DB, racer or push was changed.

## Rule under test (exact random-search winner)

- Entry: momentum >= 2.42% over 24 minutes (exact stored value 2.422%), at the signal minute close; long only.
- Filters: price above its 1-hour average; 5-minute trend down; hours 09-21 UTC (12-hour block 09:00-20:59 UTC); spread <= 2.50%; same-coin cooldown 15 minutes.
- Exit: goal +4.53%, stop -3.10% (exact stored value 3.098%), hold limit 1440 minutes.
- Cost: 0.08% round trip charged on every trade. No commission.
- Honest exits: 1m high/low taps; stop fills at min(bar open, stop line); goal fills at max(bar open, goal line); stop wins a same-minute tie; hold exits at the close at the hold limit; no future lows.

## Contest shape and method

- Every run uses start balances **$1,000, $10,000, $25,000 and $100,000** on the same tape. One position at a time. Pass at +12% of the start before -3% of the start; no time limit.
- Contest starts every 5th day within each tape half; days to pass is a speed score only. The floor is checked on the closed balance and on the worst open mark inside each trade.
- Position size is fixed per trade at `min(tier size, measured 5-minute depth)` (same measured depth cap as the earlier contest reports); no compounding. The 0.08% round-trip cost is charged on every trade.
- Both tapes are split at the midpoint into H1 and H2; every half starts fresh with one position and resets the cooldown. Tape A is the whole-year 13-coin tape; Tape B is the newest 15-coin tape (adds SUSD and AIXBTUSD) from 2026-10-13.
- Runs: (1) exact winner; (2) stop -2.50%, -2.00%, -1.50% crossed with goal +4.53% and +3.00%; (3) winner with ZECUSD removed at the best stop from run 2, both goals; (4) control with 200 shuffled entry-time runs.

## Data

- Newest settled 1-minute minute: **2026-12-24 21:59 UTC**.
- Tape A: 2026-01-01 00:00 -> 2026-12-24 21:59 UTC, 357.92 days, 13 coins: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD. Half split minute 257700 (H1 36 starts/tier, H2 36 starts/tier).
- Tape B: 2026-10-13 00:00 -> 2026-12-24 21:59 UTC, 72.92 days, 15 coins: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD, SUSD, AIXBTUSD. Half split minute 52500 (H1 8 starts/tier, H2 8 starts/tier).
- Sources (read only): `scout_sandbox/race_bars_combined_2026_01_01_now.npz`, `kraken_scout/ohlcv_cache.db` ohlcv1m, `sandbox/sandbox_new_coins_2026_12_22.db`, `scout_sandbox/sandbox.db` depth_hourly, `sequence_2026_12_21/spread_table.json`.

### Measured depth cap (same as earlier reports)

| Coin | Median hourly turnover | Measured 5-min depth | Capped at tier |
|---|---:|---:|---|
| BTCUSD | $4,308,184 | $359,015 | none |
| ETHUSD | $1,197,473 | $99,789 | $100,000 |
| AVAXUSD | $46,891 | $3,908 | $10,000, $25,000, $100,000 |
| ADAUSD | $80,551 | $6,713 | $10,000, $25,000, $100,000 |
| NEARUSD | $252,455 | $21,038 | $25,000, $100,000 |
| SOLUSD | $500,674 | $41,723 | $100,000 |
| UNIUSD | $48,640 | $4,053 | $10,000, $25,000, $100,000 |
| XRPUSD | $559,824 | $46,652 | $100,000 |
| SUIUSD | $126,555 | $10,546 | $25,000, $100,000 |
| TAOUSD | $96,271 | $8,023 | $10,000, $25,000, $100,000 |
| TRXUSD | $25,065 | $2,089 | $10,000, $25,000, $100,000 |
| HYPEUSD | $191,887 | $15,991 | $25,000, $100,000 |
| ZECUSD | $503,451 | $41,954 | $100,000 |
| SUSD | $1,174 | $98 | $1,000, $10,000, $25,000, $100,000 |
| AIXBTUSD | $107 | $9 | $1,000, $10,000, $25,000, $100,000 |

## Run 1 — exact winner

- Pooled both tapes: **336 scheduled trades**, mean net per trade **+0.424%**, worst run of losses **7**. Contests 95/352 passed (27.0% across all tiers), positive halves 4 of 4 (A H1 +0.349%, A H2 +0.387%, B H1 +0.121%, B H2 +0.971%).

### Tape A — exact winner

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 18 | 25.0% | 9.23 | 49.76 | +0.368% | 7 | yes | yes | yes |
| $10,000 | 72 | 22 | 30.6% | 9.26 | 54.62 | +0.368% | 7 | yes | yes | yes |
| $25,000 | 72 | 21 | 29.2% | 9.73 | 59.62 | +0.368% | 7 | yes | yes | yes |
| $100,000 | 72 | 20 | 27.8% | 41.20 | 161.92 | +0.368% | 7 | yes | yes | yes |

### Tape B — exact winner

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 4 | 25.0% | 7.85 | 16.28 | +0.619% | 7 | yes | yes | yes |
| $10,000 | 16 | 4 | 25.0% | 8.78 | 16.28 | +0.619% | 7 | yes | yes | yes |
| $25,000 | 16 | 4 | 25.0% | 8.78 | 16.28 | +0.619% | 7 | yes | yes | yes |
| $100,000 | 16 | 2 | 12.5% | 16.19 | 21.28 | +0.619% | 7 | yes | yes | yes |

## Run 2 — stop and goal grid

Six settings: stop -2.50%, -2.00%, -1.50%; goal +4.53% and +3.00%. Each table has Tape A and Tape B rows per tier.

### Goal +4.53% / stop -2.50%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 15 | 20.8% | 8.84 | 18.80 | +0.161% | 8 | yes | yes | yes |
| $10,000 | 72 | 16 | 22.2% | 9.26 | 28.77 | +0.161% | 8 | yes | yes | yes |
| $25,000 | 72 | 19 | 26.4% | 13.77 | 68.63 | +0.161% | 8 | yes | yes | yes |
| $100,000 | 72 | 10 | 13.9% | 50.60 | 64.72 | +0.161% | 8 | yes | yes | yes |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 4 | 25.0% | 7.85 | 14.42 | +0.638% | 7 | yes | yes | yes |
| $10,000 | 16 | 4 | 25.0% | 7.85 | 16.28 | +0.638% | 7 | yes | yes | yes |
| $25,000 | 16 | 5 | 31.2% | 6.41 | 14.42 | +0.638% | 7 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.638% | 7 | yes | yes | yes |

- Pooled mean net/trade: Tape A +0.161% (worst run 8), Tape B +0.638% (worst run 7).

### Goal +3.00% / stop -2.50%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 12 | 16.7% | 11.74 | 19.92 | +0.095% | 6 | yes | yes | yes |
| $10,000 | 72 | 10 | 13.9% | 9.28 | 28.78 | +0.095% | 6 | yes | yes | yes |
| $25,000 | 72 | 9 | 12.5% | 13.80 | 28.75 | +0.095% | 6 | yes | yes | yes |
| $100,000 | 72 | 3 | 4.2% | 94.90 | 109.90 | +0.095% | 6 | yes | yes | yes |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 3 | 18.8% | 13.88 | 18.88 | +0.411% | 6 | yes | yes | yes |
| $10,000 | 16 | 1 | 6.2% | 0.19 | 0.19 | +0.411% | 6 | yes | yes | yes |
| $25,000 | 16 | 1 | 6.2% | 0.21 | 0.21 | +0.411% | 6 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.411% | 6 | yes | yes | yes |

- Pooled mean net/trade: Tape A +0.095% (worst run 6), Tape B +0.411% (worst run 6).

### Goal +4.53% / stop -2.00%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 16 | 22.2% | 9.26 | 33.77 | +0.015% | 10 | yes | no | no |
| $10,000 | 72 | 17 | 23.6% | 9.69 | 31.90 | +0.015% | 10 | yes | no | no |
| $25,000 | 72 | 18 | 25.0% | 13.21 | 24.48 | +0.015% | 10 | yes | no | no |
| $100,000 | 72 | 11 | 15.3% | 53.05 | 74.88 | +0.015% | 10 | yes | no | no |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 4 | 25.0% | 5.71 | 9.42 | +0.503% | 8 | yes | yes | yes |
| $10,000 | 16 | 4 | 25.0% | 5.71 | 9.42 | +0.503% | 8 | yes | yes | yes |
| $25,000 | 16 | 4 | 25.0% | 5.73 | 9.42 | +0.503% | 8 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.503% | 8 | yes | yes | yes |

- Pooled mean net/trade: Tape A +0.015% (worst run 10), Tape B +0.503% (worst run 8).

### Goal +3.00% / stop -2.00%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 12 | 16.7% | 11.74 | 28.75 | -0.033% | 10 | no | no | no |
| $10,000 | 72 | 12 | 16.7% | 14.26 | 28.78 | -0.033% | 10 | no | no | no |
| $25,000 | 72 | 10 | 13.9% | 14.22 | 28.75 | -0.033% | 10 | no | no | no |
| $100,000 | 72 | 4 | 5.6% | 71.28 | 99.64 | -0.033% | 10 | no | no | no |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 4 | 25.0% | 9.54 | 18.88 | +0.399% | 7 | yes | yes | yes |
| $10,000 | 16 | 4 | 25.0% | 9.54 | 18.88 | +0.399% | 7 | yes | yes | yes |
| $25,000 | 16 | 2 | 12.5% | 2.69 | 5.19 | +0.399% | 7 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.399% | 7 | yes | yes | yes |

- Pooled mean net/trade: Tape A -0.033% (worst run 10), Tape B +0.399% (worst run 7).

### Goal +4.53% / stop -1.50%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 11 | 15.3% | 9.73 | 33.77 | -0.091% | 14 | no | no | no |
| $10,000 | 72 | 11 | 15.3% | 9.73 | 31.90 | -0.091% | 14 | no | no | no |
| $25,000 | 72 | 12 | 16.7% | 14.28 | 34.48 | -0.091% | 14 | no | no | no |
| $100,000 | 72 | 9 | 12.5% | 48.59 | 74.88 | -0.091% | 14 | no | no | no |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 2 | 12.5% | 3.42 | 5.43 | +0.304% | 9 | yes | yes | yes |
| $10,000 | 16 | 2 | 12.5% | 3.42 | 5.43 | +0.304% | 9 | yes | yes | yes |
| $25,000 | 16 | 2 | 12.5% | 4.64 | 7.14 | +0.304% | 9 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.304% | 9 | yes | yes | yes |

- Pooled mean net/trade: Tape A -0.091% (worst run 14), Tape B +0.304% (worst run 9).

### Goal +3.00% / stop -1.50%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 9 | 12.5% | 9.79 | 28.78 | -0.095% | 10 | no | no | no |
| $10,000 | 72 | 9 | 12.5% | 9.74 | 28.78 | -0.095% | 10 | no | no | no |
| $25,000 | 72 | 14 | 19.4% | 18.71 | 56.88 | -0.095% | 10 | no | no | no |
| $100,000 | 72 | 7 | 9.7% | 79.64 | 89.79 | -0.095% | 10 | no | no | no |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 2 | 12.5% | 2.84 | 5.34 | +0.218% | 7 | yes | yes | yes |
| $10,000 | 16 | 2 | 12.5% | 2.84 | 5.34 | +0.218% | 7 | yes | yes | yes |
| $25,000 | 16 | 2 | 12.5% | 2.93 | 5.43 | +0.218% | 7 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.218% | 7 | yes | yes | yes |

- Pooled mean net/trade: Tape A -0.095% (worst run 10), Tape B +0.218% (worst run 7).

## Run 3 — no ZECUSD at the best stop from run 2

Best stop selection: highest pooled contest pass rate across all four tiers, both tapes, both goals and both halves; mean net per trade breaks ties.

| Stop | Pooled passes/contests | Pooled pass rate | Pooled mean net/trade | At goal +4.53% | At goal +3.00% |
|---|---:|---:|---:|---:|---:|
| -2.50% | 112/704 | 15.9% | +0.212% | 20.7% | 11.1% |
| -2.00% | 122/704 | 17.3% | +0.088% | 21.0% | 13.6% |
| -1.50% | 94/704 | 13.3% | -0.020% | 13.9% | 12.8% |

Selected best stop: **-2.00%**.

### No ZECUSD — goal +4.53% / stop -2.00%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 11 | 15.3% | 13.59 | 57.59 | +0.034% | 8 | no | yes | no |
| $10,000 | 72 | 11 | 15.3% | 13.59 | 28.59 | +0.034% | 8 | no | yes | no |
| $25,000 | 72 | 15 | 20.8% | 31.86 | 116.77 | +0.034% | 8 | no | yes | no |
| $100,000 | 72 | 0 | 0.0% | - | - | +0.034% | 8 | no | yes | no |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 4 | 25.0% | 7.31 | 10.13 | +0.798% | 6 | yes | yes | yes |
| $10,000 | 16 | 3 | 18.8% | 5.18 | 10.09 | +0.798% | 6 | yes | yes | yes |
| $25,000 | 16 | 4 | 25.0% | 7.78 | 15.18 | +0.798% | 6 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.798% | 6 | yes | yes | yes |

- Tape A: with ZEC +0.015% / 298 trades (H1 positive, H2 negative), without ZEC +0.034% / 200 trades (H1 negative, H2 positive); Tape B: with ZEC +0.503% / 81 trades (H1 positive, H2 positive), without ZEC +0.798% / 59 trades (H1 positive, H2 positive).

### No ZECUSD — goal +3.00% / stop -2.00%

**Tape A**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 72 | 12 | 16.7% | 16.18 | 49.74 | -0.064% | 8 | no | yes | no |
| $10,000 | 72 | 12 | 16.7% | 16.20 | 62.62 | -0.064% | 8 | no | yes | no |
| $25,000 | 72 | 6 | 8.3% | 15.14 | 62.63 | -0.064% | 8 | no | yes | no |
| $100,000 | 72 | 0 | 0.0% | - | - | -0.064% | 8 | no | yes | no |

**Tape B**

| Tier | Contests | Passes | Pass rate | Median days to pass | Worst days to pass | Mean net/trade | Worst run of losses | H1 positive | H2 positive | Both halves positive |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| $1,000 | 16 | 3 | 18.8% | 5.15 | 10.13 | +0.468% | 5 | yes | yes | yes |
| $10,000 | 16 | 3 | 18.8% | 5.15 | 10.13 | +0.468% | 5 | yes | yes | yes |
| $25,000 | 16 | 4 | 25.0% | 8.72 | 15.43 | +0.468% | 5 | yes | yes | yes |
| $100,000 | 16 | 0 | 0.0% | - | - | +0.468% | 5 | yes | yes | yes |

- Tape A: with ZEC -0.033% / 327 trades (H1 negative, H2 negative), without ZEC -0.064% / 225 trades (H1 negative, H2 positive); Tape B: with ZEC +0.399% / 88 trades (H1 positive, H2 positive), without ZEC +0.468% / 66 trades (H1 positive, H2 positive).

## Run 4 — shuffled-entry control (200 runs)

For each tape half, take the exact winner's real scheduled trades and keep one entry per real trade with the same coin; replace each real entry minute with a uniformly random valid bar minute in that tape half; sort, then apply the same one-position, 15-minute cooldown, goal +4.53%, stop -3.10%, hold 1440 and 0.08% round-trip cost. Repeat 200 times with independent seeds.

| Metric | Real rule | Control min | Control median | Control mean | Control max | Control beats real | Ties |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mean net per trade | +0.42385% | -0.76661% | -0.23079% | -0.24108% | +0.22274% | 0/200 (0.0%) | 0/200 |
| Pass rate, all four tiers/both tapes | 27.0% | 2.0% | 11.9% | 12.5% | 25.9% | 0/200 (0.0%) | 0/200 |
| Pass rate, $1,000 tier | 25.0% | 3.4% | 14.8% | 14.2% | 30.7% | 3/200 (1.5%) | 2/200 |
| Pass rate, $10,000 tier | 29.6% | 1.1% | 14.8% | 14.4% | 28.4% | 0/200 (0.0%) | 0/200 |
| Pass rate, $25,000 tier | 28.4% | 0.0% | 14.8% | 14.8% | 30.7% | 1/200 (0.5%) | 0/200 |
| Pass rate, $100,000 tier | 25.0% | 0.0% | 3.4% | 6.5% | 31.8% | 4/200 (2.0%) | 2/200 |

- Control scheduled trades per shuffle: mean 244.9, median 244.0, range 224-261 (real rule 336).
- Control worst run of losses: mean 9.3, median 9.0, max 18 (real rule 7).
- Control runs positive on all four half-runs: 0/200 (real rule: yes).

## Plain verdict

- Real contest shape: the exact winner had mean net per trade +0.424% across all four half-runs; positive halves 4 of 4. Pass rate across all four tiers and both tapes was 27.0% ($1k 25.0%, $10k 29.6%, $25k 28.4%, $100k 25.0%).
- Control: random entry times beat the real rule in 0 of 200 shuffles on mean net per trade and in 0 of 200 on all-tier pass rate.
- Best stop from run 2 was -2.00% (pooled pass rate 17.3% across both goals). With ZECUSD removed at that stop: goal +4.53%: pass rate 13.6%, mean net +0.208% per trade, positive halves 3/4; goal +3.00%: pass rate 11.4%, mean net +0.057% per trade, positive halves 3/4.
- Plain verdict — real contest shape: YES, the winner survives this test. It is positive in 4 of 4 halves, passes at every tier (25.0% at $1k, 29.6% at $10k, 28.4% at $25k, 25.0% at $100k), and no shuffled control beat it in 200 runs on mean net or overall pass rate.
- Plain verdict — without ZECUSD: NO, the edge does not cleanly live without ZEC. At the best stop, removing ZEC keeps mean net positive but cuts the pass rate from 21.0% to 13.6% at goal +4.53% (from 13.6% to 11.4% at goal +3.00%), leaves only 3 of 4 positive halves, and gives 0/88 passes at $100k. The usable contest edge leans on ZECUSD.

Files: `contest_winner_reality_test_2026_12_24.py`, `contest_winner_reality_test_2026_12_24.json`, `CONTEST_WINNER_REALITY_TEST_2026_12_24.md`.
