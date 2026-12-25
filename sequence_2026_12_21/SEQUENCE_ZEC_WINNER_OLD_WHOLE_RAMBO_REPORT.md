# Frozen ZEC+SUI+NEAR winner: old tape, whole stretch, and quarters (Rambo)

- Created: 2026-12-23T02:23:31+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.
- Frozen winner from `63c5d68`: **ZECUSD + SUIUSD + NEARUSD**, fast rule (+2.5%/24m close move, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), one position, earliest push takes the slot, exact tie order ZECUSD, SUIUSD, NEARUSD.
- Funded rule: $20 fee each challenge start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal (pass balance), withdraw 12% of principal as one paycheck, keep 12% cushion, repeat. Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.
- Tapes: old `race_bars_back.npz` 2026-01-01 00:00 to 2026-09-21 00:00 UTC (**263 days**). Fresh `race_bars_gap_2026_09_20.npz` slice 2026-09-21 00:00 to 2026-12-23 01:30 UTC (**93.0625 days**; Sep 20 overlap day excluded; last bar 01:29). Whole = old joined directly to fresh, 2026-01-01 00:00 to 2026-12-23 01:30 UTC (**356.0625 days**).

## 1. Old tape (2026-01-01..2026-09-20, 263 days)

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ZECUSD + SUIUSD + NEARUSD (old) | 13 | 3 | 3 | 1.73, 79.59, 107.18 | 62.83 | 107.18 | 6 | $811.26 | $649.01 | $260.00 | $389.01 | 0.694 |

- Challenge pass rate 23.08% (3/13 completed); funded accounts ended by loss line 2, alive at tape end 1; pending 24h withdrawals 0 (gross $0.00, kept $0.00).

## 2. Whole stretch as one continuous run (2026-01-01..2026-12-23, 356.06 days)

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ZECUSD + SUIUSD + NEARUSD (whole) | 17 | 6 | 6 | 1.73, 79.59, 111.00, 0.39, 75.32, 0.18 | 44.70 | 111.00 | 10 | $1,351.19 | $1,080.95 | $340.00 | $740.95 | 0.855 |
| Fresh-only reference (63c5d68) | 12 | 3 | 3 | 0.39, 75.32, 0.18 | 25.29 | 75.32 | 4 | $539.93 | $431.94 | $240.00 | $191.94 | 1.308 |

- Challenge pass rate 35.29% (6/17 completed); funded accounts ended by loss line 5, alive at tape end 1; pending 24h withdrawals 0 (gross $0.00, kept $0.00).

## 3. Quarter-by-quarter from the continuous whole run

- Calendar quarters. Net per quarter = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter. A quarter holds here if it has at least one paycheck and positive net after fees.

| Quarter | Dates | Days | Challenges started | Passes | Paychecks | Target paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Holds? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Q1 2026 | 2026-01-01..2026-03-31 | 90.00 | 9 | 2 | 0 | 2.96 | 0.000 | $0.00 | $0.00 | $180.00 | $-180.00 | NO |
| Q2 2026 | 2026-04-01..2026-06-30 | 91.00 | 4 | 1 | 4 | 2.99 | 1.338 | $541.72 | $433.38 | $80.00 | $353.38 | YES |
| Q3 2026 | 2026-07-01..2026-09-30 | 92.00 | 2 | 2 | 2 | 3.02 | 0.662 | $269.54 | $215.63 | $40.00 | $175.63 | YES |
| Q4 2026 | 2026-10-01..2026-12-23 | 83.06 | 2 | 1 | 4 | 2.73 | 1.466 | $539.93 | $431.94 | $40.00 | $391.94 | YES |

- **Quarter holds:** 3/4. Failed quarters: Q1 2026.

## 4. Does the winner hold, or is fresh one lucky funded account?

- Old tape: **HOLDS** — 3 passes in 13 challenges, 6 paychecks = 0.694/month, net $389.01.
- Whole stretch: **HOLDS** — 6 passes in 17 challenges, 10 paychecks = 0.855/month, net $740.95.
- Fresh-only: 4 paychecks = 1.308/month, net $191.94; one funded account made 4 of 4 paychecks (100.0%).
- Whole-stretch payout concentration: largest funded account (#5) made 4 of 10 paychecks (40.0%).
- **Plain answer:** The winner holds on the old tape and on the whole stretch; fresh is not only one lucky funded account.

## 5. Funded account details

**Old tape**
- #1 2026-02-14..2026-02-16 1.73d loss_line principal=$1,125.50 loss_line=$1,091.73 trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-03-17..2026-06-05 79.59d loss_line principal=$1,130.42 loss_line=$1,096.51 trades=356 paychecks=3 withdrawn=$406.95 kept=$325.56
- #3 2026-06-05..2026-09-21 107.18d tape_end principal=$1,123.08 loss_line=$1,089.39 trades=453 paychecks=3 withdrawn=$404.31 kept=$323.45

**Whole stretch**
- #1 2026-02-14..2026-02-16 1.73d loss_line principal=$1,125.50 loss_line=$1,091.73 trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-03-17..2026-06-05 79.59d loss_line principal=$1,130.42 loss_line=$1,096.51 trades=356 paychecks=3 withdrawn=$406.95 kept=$325.56
- #3 2026-06-05..2026-09-24 111.00d loss_line principal=$1,123.08 loss_line=$1,089.39 trades=514 paychecks=3 withdrawn=$404.31 kept=$323.45
- #4 2026-09-25..2026-09-25 0.39d loss_line principal=$1,120.48 loss_line=$1,086.87 trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #5 2026-09-27..2026-12-11 75.32d loss_line principal=$1,124.85 loss_line=$1,091.11 trades=371 paychecks=4 withdrawn=$539.93 kept=$431.94
- #6 2026-12-22..2026-12-23 0.18d tape_end principal=$1,124.06 loss_line=$1,090.34 trades=11 paychecks=0 withdrawn=$0.00 kept=$0.00

## 6. Controls and limits

- Frozen winner from 63c5d68; no rule change. ZECUSD+SUIUSD+NEARUSD, earliest push, exact tie ZECUSD, SUIUSD, NEARUSD.
- Old tape: race_bars_back.npz, 263 days 2026-01-01..2026-09-20. Whole: old joined to fresh from 2026-09-21 00:00 (Sep20 overlap excluded), ends 2026-12-23 01:30, 356.0625 days, one continuous run.
- Quarter net uses cash-flow dates in the continuous run: withdrawn kept in quarter minus challenge fees started in quarter. Paychecks counted at request minute; pending 24h at tape end counted as taken.
- Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony principal question still open, kept as prior run.
- No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_zec_winner_old_whole_rambo.json`, `sequence_zec_winner_old_whole_2026_12_23.py`, this report.
