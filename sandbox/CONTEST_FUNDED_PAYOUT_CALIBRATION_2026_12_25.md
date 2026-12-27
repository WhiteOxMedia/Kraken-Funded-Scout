# Funded payout calibration on chosen double-pass rules — 2026-12-25

Paper test only. No live setting, config, cache, bot or book was changed.

Data: 43 usable coins; 2026-08-13 00:00 -> 2026-12-25 15:05 UTC. Cost 0.08% round trip, no commission. Honest 1-minute bars: stop fills min(open, stop), goal fills max(open, goal), stop wins a same-minute tie. One position at a time. Notional = min(tier size, median hourly turnover / 12). Starts: 67 per tier, one every 2 days.

## Assumptions

- Contest pass: +12% of principal before -3% floor, no time limit. A pass starts a fresh funded account at principal `P` with no new fee.
- Funded floor: fixed at `0.97 * P` for the whole funded account in every policy.
- Funded win: balance rises `+24% of principal` above the cycle start balance. After a win, the next cycle starts from the balance after any paycheck.
- Paycheck: `12% of principal` gross is taken from the account. The player keeps 80% (`9.6% of principal` net). `Dollars paid` below is net to the player; gross is 1.25x that.
- Policy a: pay 12% at every funded win, keep 12% as buffer, repeat.
- Policy b: skip the first paycheck; keep all profit as buffer; pay the first paycheck after two funded wins in a row, then rule (a) (pay each later win).
- Policy c: no paycheck until two funded wins in a row; pay 12% of principal; repeat the two-win requirement from the new balance.
- Funded wins per start = total funded wins in all funded accounts divided by 67 starts. Longest streak = largest number of funded wins in one funded account. Median days to first paycheck is measured from contest start.

## Validation

| Tier | Rule | Passes / starts | Previous | Match |
|---|---|---:|---:|---|
| $1,000 | cand_248 | 36/67 | 36/67 | YES |
| $10,000 | cand_131 | 47/67 | 47/67 | YES |
| $25,000 | cand_147 | 48/67 | 48/67 | YES |
| $100,000 | cand_181 | 48/67 | 48/67 | YES |
| $100,000 | cand_179 | 36/67 | 36/67 | YES |

## Results by tier and policy

### $1,000 — cand_248

`mom>=3.19%/24m; 1h above 5m down 15m down allh sp<=0.5% cd20; goal +3.66%, stop -2.51%, hold 806m, hours all, cd 20m`

| Rank | Policy | Contest passes / starts | Funded wins / start | Longest streak | Paychecks | Dollars paid (net) | Net $ / start | Floor ended | Median days to first paycheck |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | a | 36/67 | 0.269 | 1 | 18 | $1,728.00 | $25.79 | 17/36 (47.2%) | 35.83 |
| 2 | b | 36/67 | 0.269 | 1 | 0 | $0.00 | $0.00 | 17/36 (47.2%) | - |
| 3 | c | 36/67 | 0.269 | 1 | 0 | $0.00 | $0.00 | 17/36 (47.2%) | - |

- Policy order: a > b > c.
- Funded wins per funded account: a 0.50, b 0.50, c 0.50.
- Gross paid: a $2,160.00, b $0.00, c $0.00.

### $10,000 — cand_131

`mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20; goal +10.00%, stop -1.86%, hold 720m, hours 09-21, cd 20m`

| Rank | Policy | Contest passes / starts | Funded wins / start | Longest streak | Paychecks | Dollars paid (net) | Net $ / start | Floor ended | Median days to first paycheck |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | a | 47/67 | 0.642 | 2 | 43 | $41,280.00 | $616.12 | 9/47 (19.1%) | 62.90 |
| 2 | b | 47/67 | 0.642 | 2 | 6 | $5,760.00 | $85.97 | 9/47 (19.1%) | 116.88 |
| 3 | c | 47/67 | 0.642 | 2 | 6 | $5,760.00 | $85.97 | 9/47 (19.1%) | 116.88 |

- Policy order: a > b > c.
- Funded wins per funded account: a 0.91, b 0.91, c 0.91.
- Gross paid: a $51,600.00, b $7,200.00, c $7,200.00.

### $25,000 — cand_147

`mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10; goal +2.14%, stop -4.25%, hold 720m, hours 18-06, cd 10m`

| Rank | Policy | Contest passes / starts | Funded wins / start | Longest streak | Paychecks | Dollars paid (net) | Net $ / start | Floor ended | Median days to first paycheck |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | a | 48/67 | 0.552 | 2 | 37 | $88,800.00 | $1,325.37 | 14/48 (29.2%) | 85.91 |
| 2 | b | 48/67 | 0.552 | 2 | 10 | $24,000.00 | $358.21 | 14/48 (29.2%) | 116.93 |
| 3 | c | 48/67 | 0.552 | 2 | 10 | $24,000.00 | $358.21 | 14/48 (29.2%) | 116.93 |

- Policy order: a > b > c.
- Funded wins per funded account: a 0.77, b 0.77, c 0.77.
- Gross paid: a $111,000.00, b $30,000.00, c $30,000.00.

### $100,000 — cand_181

`mom>=1.94%/24m; 4h above 5m up 15m up allh sp<=1.0% cd30; goal +9.47%, stop -4.36%, hold 480m, hours all, cd 30m`

| Rank | Policy | Contest passes / starts | Funded wins / start | Longest streak | Paychecks | Dollars paid (net) | Net $ / start | Floor ended | Median days to first paycheck |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | a | 48/67 | 0.060 | 1 | 4 | $38,400.00 | $573.13 | 37/48 (77.1%) | 106.32 |
| 2 | b | 48/67 | 0.060 | 1 | 0 | $0.00 | $0.00 | 37/48 (77.1%) | - |
| 3 | c | 48/67 | 0.060 | 1 | 0 | $0.00 | $0.00 | 37/48 (77.1%) | - |

- Policy order: a > b > c.
- Funded wins per funded account: a 0.08, b 0.08, c 0.08.
- Gross paid: a $48,000.00, b $0.00, c $0.00.

### $100,000 — cand_179

`mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0; goal +12.00%, stop -4.48%, hold 1440m, hours 13-21, cd 0m`

| Rank | Policy | Contest passes / starts | Funded wins / start | Longest streak | Paychecks | Dollars paid (net) | Net $ / start | Floor ended | Median days to first paycheck |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | a | 36/67 | 0.075 | 1 | 5 | $48,000.00 | $716.42 | 4/36 (11.1%) | 127.93 |
| 2 | b | 36/67 | 0.075 | 1 | 0 | $0.00 | $0.00 | 4/36 (11.1%) | - |
| 3 | c | 36/67 | 0.075 | 1 | 0 | $0.00 | $0.00 | 4/36 (11.1%) | - |

- Policy order: a > b > c.
- Funded wins per funded account: a 0.14, b 0.14, c 0.14.
- Gross paid: a $60,000.00, b $0.00, c $0.00.

## Pooled policy ranking by tier

| Tier | Policy ranking (net paychecks/start, streak, days to first paycheck) |
|---|---|
| $1,000 | cand_248:a > cand_248:b > cand_248:c |
| $10,000 | cand_131:a > cand_131:b > cand_131:c |
| $25,000 | cand_147:a > cand_147:b > cand_147:c |
| $100,000 | cand_179:a > cand_181:a > cand_181:b > cand_181:c > cand_179:b > cand_179:c |

## Robustness check on 134 starts (every 1 day)

| Tier | Rule | Policy | Passes / starts | Funded wins / start | Longest streak | Paychecks | Net $ / start | Floor ended |
|---|---|---|---:|---:|---:|---:|---:|---:|
| $100,000 | cand_179 | a | 72/134 | 0.067 | 1 | 9 | $644.78 | 8/72 (11.1%) |
| $100,000 | cand_179 | b | 72/134 | 0.067 | 1 | 0 | $0.00 | 8/72 (11.1%) |
| $100,000 | cand_179 | c | 72/134 | 0.067 | 1 | 0 | $0.00 | 8/72 (11.1%) |
| $100,000 | cand_181 | a | 94/134 | 0.052 | 1 | 7 | $501.49 | 74/94 (78.7%) |
| $100,000 | cand_181 | b | 94/134 | 0.052 | 1 | 0 | $0.00 | 74/94 (78.7%) |
| $100,000 | cand_181 | c | 94/134 | 0.052 | 1 | 0 | $0.00 | 74/94 (78.7%) |
| $10,000 | cand_131 | a | 97/134 | 0.672 | 2 | 90 | $644.78 | 19/97 (19.6%) |
| $10,000 | cand_131 | b | 97/134 | 0.672 | 2 | 14 | $100.30 | 19/97 (19.6%) |
| $10,000 | cand_131 | c | 97/134 | 0.672 | 2 | 14 | $100.30 | 19/97 (19.6%) |
| $1,000 | cand_248 | a | 70/134 | 0.261 | 1 | 35 | $25.07 | 33/70 (47.1%) |
| $1,000 | cand_248 | b | 70/134 | 0.261 | 1 | 0 | $0.00 | 33/70 (47.1%) |
| $1,000 | cand_248 | c | 70/134 | 0.261 | 1 | 0 | $0.00 | 33/70 (47.1%) |
| $25,000 | cand_147 | a | 94/134 | 0.530 | 2 | 71 | $1,271.64 | 27/94 (28.7%) |
| $25,000 | cand_147 | b | 94/134 | 0.530 | 2 | 19 | $340.30 | 27/94 (28.7%) |
| $25,000 | cand_147 | c | 94/134 | 0.530 | 2 | 19 | $340.30 | 27/94 (28.7%) |

## Live recommendation (not applied)

- Payout policy: **policy a, the current rule**, at every tier. Policies b and c pay fewer paychecks and never lift funded wins or floor survival in this test.
- Best paycheck tier rule: **$25,000 cand_147 with policy a** gives the highest net dollars per start ($1,325.37) and highest total net paid ($88,800) across 67 starts. `$10,000 cand_131` with policy a has more paychecks per start (43 vs 37) and a faster median first paycheck (62.90 vs 85.91 days), with a lower floor-ended rate (19.1% vs 29.2%).
- If live must stay at $1,000: use `$1,000 cand_248` with policy a.
- Exit changes for `$25,000 cand_147` against the live rule: goal +3.02% -> +2.14%, stop -2.67% -> -4.25%, hold 1127m -> 720m, hours all -> 18-06 UTC, cooldown 14m -> 10m. Entry threshold also changes from 2.60% to 3.10% over 24m and adds 1h above, 4h above and 15m up filters; spread cap stays 2.50%.
- Live settings were not touched.

