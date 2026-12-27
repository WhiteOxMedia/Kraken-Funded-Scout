# Q1 2026 tape read and one quiet-tape skip filter on frozen ZEC+SUI+NEAR (Rambo)

- Created: 2026-12-23T02:44:03+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.
- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**, old 263-day tape joined directly to the fresh tape from 2026-09-21 00:00 (Sep20 overlap excluded). Same funded rule and money report as `2105bdb` / `8d4e459`.
- Frozen rule: ZECUSD + SUIUSD + NEARUSD fast rule (+2.5% close move over 24m, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), earliest push takes the slot, exact tie ZECUSD, SUIUSD, NEARUSD.
- Funded rule: $20 fee each challenge start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal, withdraw 12% as one paycheck, keep 12% cushion, repeat; gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.

## 1. Q1 2026 tape numbers vs Q2-Q4 (frozen run, no opinions)

- These are actual trades taken by the frozen challenge/funded run; quarter is the trade entry quarter. Stop/timeout/goal is the trade exit. Average move is the average 24-minute close move at the signal bar that triggered the trade (the +2.5% rule buys a move above 2.5%).

| Quarter | Trades | Stops | Timeouts | Goals | Stop share | Avg 24m trigger move | Median 24m trigger move | Avg push move |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 267 | 149 | 5 | 113 | 55.81% | 3.12% | 2.86% | 0.086% |
| Q2 2026 | 570 | 306 | 2 | 262 | 53.68% | 3.47% | 2.90% | 0.100% |
| Q3 2026 | 384 | 206 | 1 | 177 | 53.65% | 3.34% | 2.86% | 0.081% |
| Q4 2026 | 398 | 207 | 1 | 190 | 52.01% | 3.54% | 2.94% | 0.090% |

- **Q1 vs the other quarters:** Q1 had **267 trades**, **149 stops**, **5 timeouts**, **113 goals**; Q2 had 570 trades, Q3 384, Q4 398. Q1 average trigger move was 3.12% vs Q2 3.47%, Q3 3.34%, Q4 3.54%.
- **Q1 quiet-tape reading:** among Q1 entry trades, prior-24h zero-volume share median 22.78% (mean 24.20%) vs Q2 11.42%, Q3 2.60%, Q4 3.75%.

## 2-3. One exact pre-entry filter, stated before the run

- **Exact test:** at the entry (push) bar, look at the **1,440 completed 1m bars immediately before it**. Count bars with **zero volume (V <= 0)**. If the zero-volume share is **above 25%**, skip the trade. If fewer than 1,440 prior bars exist, skip the trade. Nothing else changes: same entry, goal +1.50%, stop -1.00%, hold 180m, same coins, tie order, slot, challenges and funded rule.
- **Why this test before running:** Q1 entries had the highest prior-24h zero-volume share, the lowest average 24m trigger move, and the highest stop share. A quiet tape is the one condition a person can read before entering from bars already closed.
- **Why 25%:** Q1 entry median quiet share was 22.78%, while Q2/Q3/Q4 medians were 11.42% / 2.60% / 3.75%. The 25% line sits above the Q2-Q4 middle and near the Q1 middle.

| Quarter | Rule push candidates | Skipped by filter | Skipped % |
|---|---:|---:|---:|
| Q1 2026 | 1428 | 588 | 41.18% |
| Q2 2026 | 2786 | 323 | 11.59% |
| Q3 2026 | 2054 | 199 | 9.69% |
| Q4 2026 | 2235 | 39 | 1.74% |

## 4. Whole-stretch money report: frozen vs filter

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frozen ZEC+SUI+NEAR | 17 | 6 | 6 | 1.73, 79.59, 111.00, 0.39, 75.32, 0.18 | 44.70 | 111.00 | 10 | $1,351.19 | $1,080.95 | $340.00 | $740.95 | 0.855 |
| Frozen + quiet filter | 14 | 5 | 5 | 14.26, 58.23, 111.02, 0.39, 86.74 | 54.13 | 111.02 | 7 | $944.21 | $755.36 | $280.00 | $475.36 | 0.598 |

| Run | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net |
|---|---|---|---|---|
| Frozen ZEC+SUI+NEAR | 0 / $-180.00 | 4 / $353.38 | 2 / $175.63 | 4 / $391.94 |
| Frozen + quiet filter | 0 / $-140.00 | 2 / $115.78 | 2 / $175.63 | 3 / $323.96 |

## 5. Verdict

- **Filter verdict: WORSE.** Q1 is NOT fixed: filtered Q1 has 0 paycheck(s) and net $-140.00 vs frozen Q1 0 paycheck(s), $-180.00.
- Other quarters cut by filter: Q2, Q4 (a quarter counts as cut if paychecks or net after fees is lower than frozen).
- Whole stretch: paychecks 7 vs 10; fees $280.00 vs $340.00; net $475.36 vs $740.95; pace 0.598/month vs 0.855.
- **Plain answer:** the quiet-tape filter does **not** fix Q1. The Q1 problem stays open.
- **One I would keep:** Frozen ZEC+SUI+NEAR (no filter).

## 6. Filtered trade quarter counts

| Quarter | Filtered trades | Stops | Timeouts | Goals | Avg 24m trigger move |
|---|---:|---:|---:|---:|---:|
| Q1 2026 | 169 | 94 | 3 | 72 | 3.13% |
| Q2 2026 | 504 | 272 | 2 | 230 | 3.54% |
| Q3 2026 | 351 | 192 | 0 | 159 | 3.39% |
| Q4 2026 | 401 | 209 | 1 | 191 | 3.56% |

## 7. Funded account details

**Frozen ZEC+SUI+NEAR**
- #1 2026-02-14..2026-02-16 1.73d loss_line trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-03-17..2026-06-05 79.59d loss_line trades=356 paychecks=3 withdrawn=$406.95 kept=$325.56
- #3 2026-06-05..2026-09-24 111.00d loss_line trades=514 paychecks=3 withdrawn=$404.31 kept=$323.45
- #4 2026-09-25..2026-09-25 0.39d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #5 2026-09-27..2026-12-11 75.32d loss_line trades=371 paychecks=4 withdrawn=$539.93 kept=$431.94
- #6 2026-12-22..2026-12-23 0.18d tape_end trades=11 paychecks=0 withdrawn=$0.00 kept=$0.00

**Frozen + quiet filter**
- #1 2026-02-14..2026-03-01 14.26d loss_line trades=18 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-04-07..2026-06-05 58.23d loss_line trades=293 paychecks=2 withdrawn=$269.72 kept=$215.78
- #3 2026-06-05..2026-09-24 111.02d loss_line trades=450 paychecks=2 withdrawn=$269.54 kept=$215.63
- #4 2026-09-25..2026-09-25 0.39d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #5 2026-09-27..2026-12-23 86.74d tape_end trades=420 paychecks=3 withdrawn=$404.95 kept=$323.96

## 8. Controls and limits

- Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Q1 trade numbers are actual frozen-run trades; quarter by entry minute; exit outcome is goal/stop/time.
- One filter only: skip at entry if zero-volume share over the 1,440 completed prior bars is >25%, or if fewer than 1,440 prior bars exist. Entry, goal, stop, hold, coins, ties, slots and funded rule unchanged.
- Quiet minute = 1m bar with V <= 0 from the tape. Filter is fixed before the filtered run.
- Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in the quarter. Pending 24h at tape end counted as taken.
- Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony's principal question is still open and unchanged from prior runs.
- No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_zec_q1_market_filter_rambo.json`, `sequence_zec_q1_market_filter_2026_12_23.py`, this report.
