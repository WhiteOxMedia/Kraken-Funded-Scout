# One life: challenge -> funded account, withdrawal schedules, and fresh tape (Rambo)

- Created: 2026-12-23T02:10:35+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or the $10,000 tier was changed.
- Money model: pay $20 challenge fee at each challenge start. Challenge starts fresh $1,000, passes at +12% ($1,120), fails at $970 (-3%, worst open mark and realised close). Pass opens a funded account from the pass balance. Funded trades the same rule at the same $1,000 slot (AVAX cushion slot: full $1,000 above $990, half $500 at or below; fast full $1,000). Funded loss line is **3% under the funded starting balance** (the pass balance): this is the funded account's own line, uses the same 3% buffer as the challenge, and stops the funded account at a clear drawdown limit. A loss-line hit ends the funded account and the next trade pays $20 for a new challenge. Funded withdrawal: gross W leaves the funded balance; he keeps 80% of W, firm keeps 20%. Withdrawal reaches his spot account 24 hours after request; pending requests at tape end are shown.
- A paycheck here is one positive withdrawal payout. Paychecks/month = withdrawal count x 30.4375 / tape days. Net after fees = total kept (80% of withdrawn) - $20 x challenges paid.

## 1. Old 263-day tape (2026-01-01..2026-09-20): three rules x four withdrawal schedules

| Version | Schedule | Challenges paid | Challenges passed | Funded accounts | Funded days each | Median funded days | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks | Paychecks/month |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| AVAX dip rule alone | Withdraw every winning day | 1 | 1 | 1 | 226.92 | 226.92 | $307.15 | $245.72 | $20.00 | $225.72 | 15 | 1.736 |
| AVAX dip rule alone | Withdraw when profit reaches 2% | 1 | 1 | 1 | 226.92 | 226.92 | $315.63 | $252.50 | $20.00 | $232.50 | 7 | 0.810 |
| AVAX dip rule alone | Withdraw when profit reaches 5% | 1 | 1 | 1 | 226.92 | 226.92 | $307.15 | $245.72 | $20.00 | $225.72 | 5 | 0.579 |
| AVAX dip rule alone | Withdraw only at the end | 1 | 1 | 1 | 226.92 | 226.92 | $307.15 | $245.72 | $20.00 | $225.72 | 1 | 0.116 |
| Fast rule on wide 5 alone | Withdraw every winning day | 29 | 11 | 11 | 1.52, 0.84, 3.19, 27.17, 8.73, 2.29, 3.82, 4.38, 43.06, 0.61, 0.48 | 3.19 | $1,202.65 | $962.12 | $580.00 | $382.12 | 25 | 2.893 |
| Fast rule on wide 5 alone | Withdraw when profit reaches 2% | 31 | 12 | 12 | 1.79, 1.19, 23.13, 2.89, 0.01, 1.84, 0.85, 0.72, 43.13, 0.25, 3.20, 0.50 | 1.49 | $1,083.98 | $867.19 | $620.00 | $247.19 | 37 | 4.282 |
| Fast rule on wide 5 alone | Withdraw when profit reaches 5% | 29 | 13 | 13 | 1.79, 1.19, 23.13, 2.89, 3.79, 2.29, 0.97, 0.72, 38.50, 0.00, 7.88, 0.61, 0.48 | 1.79 | $974.29 | $779.43 | $580.00 | $199.43 | 16 | 1.852 |
| Fast rule on wide 5 alone | Withdraw only at the end | 5 | 3 | 3 | 2.69, 29.42, 187.25 | 29.42 | $1,456.05 | $1,164.84 | $100.00 | $1,064.84 | 1 | 0.116 |
| Both together: AVAX dip + wide 5 fast | Withdraw every winning day | 32 | 11 | 11 | 0.82, 0.95, 1.73, 27.17, 8.73, 2.30, 3.82, 4.38, 50.38, 0.98, 0.97 | 2.30 | $1,262.51 | $1,010.01 | $640.00 | $370.01 | 31 | 3.588 |
| Both together: AVAX dip + wide 5 fast | Withdraw when profit reaches 2% | 42 | 18 | 18 | 0.80, 0.95, 0.12, 19.41, 0.01, 0.02, 2.89, 0.01, 2.24, 0.55, 0.73, 4.37, 38.52, 0.00, 0.09, 4.92, 0.98, 0.97 | 0.87 | $717.41 | $573.93 | $840.00 | $-266.07 | 24 | 2.778 |
| Both together: AVAX dip + wide 5 fast | Withdraw when profit reaches 5% | 34 | 14 | 14 | 1.14, 0.95, 1.73, 21.16, 3.44, 2.89, 7.10, 2.24, 0.55, 0.73, 65.34, 9.98, 0.98, 0.97 | 1.98 | $942.48 | $753.98 | $680.00 | $73.98 | 15 | 1.736 |
| Both together: AVAX dip + wide 5 fast | Withdraw only at the end | 13 | 4 | 4 | 1.14, 0.95, 1.73, 187.25 | 1.43 | $1,614.46 | $1,291.57 | $260.00 | $1,031.57 | 1 | 0.116 |

- Old tape target for one paycheck a month: 263 / 30.4375 = **8.64 paychecks**. Fresh tape target: 93.06 / 30.4375 = **3.06 paychecks**.
- Pending 24-hour withdrawals at old tape end (counted in withdrawn/kept above):
  - AVAX dip rule alone / Withdraw every winning day: 1 pending, gross $39.05, kept $31.24.
  - AVAX dip rule alone / Withdraw when profit reaches 2%: 1 pending, gross $68.05, kept $54.44.
  - AVAX dip rule alone / Withdraw when profit reaches 5%: 1 pending, gross $39.05, kept $31.24.
  - AVAX dip rule alone / Withdraw only at the end: 1 pending, gross $307.15, kept $245.72.
  - Fast rule on wide 5 alone / Withdraw every winning day: 1 pending, gross $41.45, kept $33.16.
  - Fast rule on wide 5 alone / Withdraw when profit reaches 2%: 3 pending, gross $70.76, kept $56.60.
  - Fast rule on wide 5 alone / Withdraw when profit reaches 5%: 1 pending, gross $41.45, kept $33.16.
  - Fast rule on wide 5 alone / Withdraw only at the end: 1 pending, gross $1,456.05, kept $1,164.84.
  - Both together: AVAX dip + wide 5 fast / Withdraw every winning day: 1 pending, gross $70.91, kept $56.73.
  - Both together: AVAX dip + wide 5 fast / Withdraw when profit reaches 2%: 2 pending, gross $81.14, kept $64.91.
  - Both together: AVAX dip + wide 5 fast / Withdraw when profit reaches 5%: 1 pending, gross $81.14, kept $64.91.
  - Both together: AVAX dip + wide 5 fast / Withdraw only at the end: 1 pending, gross $1,614.46, kept $1,291.57.

## 2. Withdrawal schedules: most money and longest funded life

| Version | Keeps most money | Kept $ | Net $ | Longest funded life | Mean funded days | Median funded days | Max funded days | Total funded days |
|---|---|---:|---:|---|---:|---:|---:|---:|
| AVAX dip rule alone | Withdraw when profit reaches 2% | $252.50 | $232.50 | Withdraw when profit reaches 2% | 226.92 | 226.92 | 226.92 | 226.92 |
| Fast rule on wide 5 alone | Withdraw only at the end | $1,164.84 | $1,064.84 | Withdraw only at the end | 73.12 | 29.42 | 187.25 | 219.36 |
| Both together: AVAX dip + wide 5 fast | Withdraw only at the end | $1,291.57 | $1,031.57 | Withdraw only at the end | 47.76 | 1.43 | 187.25 | 191.06 |

- **Overall most money:** Both together: AVAX dip + wide 5 fast with **Withdraw only at the end**, kept $1,291.57.
- **Overall longest funded life:** AVAX dip rule alone with **Withdraw when profit reaches 2%**, mean funded days 226.92, max 226.92. For AVAX alone all four schedules have the same single funded account (226.92 days); the tie-break picks the schedule with the most kept money.
- Best combo frozen before fresh tape: **Fast rule on wide 5 alone + Withdraw only at the end** (old net $1,064.84, kept $1,164.84, 0.116 paychecks/month).

## 3. Fresh tape 2026-09-21..2026-12-23 (never scored before): frozen best combo

- Fresh tape source: local rebuild from Kraken public Trades with the committed `sandbox/backfill_gap_1m_2026_12_23.py` script (same source and convention as Rainforest's `race_bars_gap_2026_09_20.npz`); Rainforest disk was not reachable from this machine. Slice uses the same window: starts 2026-09-21 00:00 UTC, ends 2026-12-23 01:30 UTC (last closed bar 01:29); tape days 93.0625.

| Version | Schedule | Challenges paid | Challenges passed | Funded accounts | Funded days each | Median funded days | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks | Paychecks/month |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| AVAX dip rule alone | Withdraw only at the end | 4 | 0 | 0 | - | - | $0.00 | $0.00 | $80.00 | $-80.00 | 0 | 0.000 |
| Fast rule on wide 5 alone | Withdraw only at the end | 5 | 1 | 1 | 83.39 | 83.39 | $537.66 | $430.13 | $100.00 | $330.13 | 1 | 0.327 |
| Both together: AVAX dip + wide 5 fast | Withdraw only at the end | 6 | 1 | 1 | 86.71 | 86.71 | $610.98 | $488.79 | $120.00 | $368.79 | 1 | 0.327 |

- **Frozen best combo on fresh tape:** Fast rule on wide 5 alone + Withdraw only at the end: 5 challenges paid, 1 passed, 1 funded accounts, funded days each [83.39], total withdrawn $537.66, kept $430.13, fees $100.00, net $330.13, 1 paychecks = **0.327/month**.
- **Plain answer on fresh tape:** It holds on the fresh tape for money: kept and net are positive. Fresh net $330.13 vs old $1,064.84; fresh pace 0.327/month vs old 0.116/month; fresh challenge pass rate 20.00% vs old 60.00%.

## 4. Funded account details (old tape, all combos)

- AVAX dip rule alone / Withdraw every winning day: #1 2026-02-06..2026-09-21 226.92d tape_end trades=24 withdrawn=$307.15.
- AVAX dip rule alone / Withdraw when profit reaches 2%: #1 2026-02-06..2026-09-21 226.92d tape_end trades=24 withdrawn=$315.63.
- AVAX dip rule alone / Withdraw when profit reaches 5%: #1 2026-02-06..2026-09-21 226.92d tape_end trades=24 withdrawn=$307.15.
- AVAX dip rule alone / Withdraw only at the end: #1 2026-02-06..2026-09-21 226.92d tape_end trades=24 withdrawn=$307.15.
- Fast rule on wide 5 alone / Withdraw every winning day: #1 2026-02-03..2026-02-04 1.52d loss_line trades=10 withdrawn=$63.04; #2 2026-02-06..2026-02-07 0.84d loss_line trades=6 withdrawn=$0.00; #3 2026-02-14..2026-02-18 3.19d loss_line trades=15 withdrawn=$8.42; #4 2026-03-17..2026-04-13 27.17d loss_line trades=69 withdrawn=$266.55; #5 2026-05-05..2026-05-14 8.73d loss_line trades=61 withdrawn=$131.82; #6 2026-06-02..2026-06-05 2.29d loss_line trades=37 withdrawn=$1.71; #7 2026-06-05..2026-06-09 3.82d loss_line trades=93 withdrawn=$257.18; #8 2026-06-15..2026-06-19 4.38d loss_line trades=14 withdrawn=$41.28; #9 2026-07-14..2026-08-27 43.06d loss_line trades=106 withdrawn=$391.19; #10 2026-09-17..2026-09-18 0.61d loss_line trades=4 withdrawn=$0.00; #11 2026-09-20..2026-09-21 0.48d tape_end trades=13 withdrawn=$41.45.
- Fast rule on wide 5 alone / Withdraw when profit reaches 2%: #1 2026-02-03..2026-02-04 1.79d loss_line trades=17 withdrawn=$58.87; #2 2026-02-14..2026-02-16 1.19d loss_line trades=14 withdrawn=$65.21; #3 2026-03-17..2026-04-09 23.13d loss_line trades=65 withdrawn=$308.95; #4 2026-05-05..2026-05-08 2.89d loss_line trades=24 withdrawn=$62.22; #5 2026-05-10..2026-05-10 0.01d loss_line trades=6 withdrawn=$29.58; #6 2026-06-02..2026-06-04 1.84d loss_line trades=28 withdrawn=$26.20; #7 2026-06-05..2026-06-06 0.85d loss_line trades=39 withdrawn=$169.06; #8 2026-06-15..2026-06-16 0.72d loss_line trades=10 withdrawn=$57.61; #9 2026-07-07..2026-08-19 43.13d loss_line trades=38 withdrawn=$144.11; #10 2026-08-21..2026-08-22 0.25d loss_line trades=18 withdrawn=$91.41; #11 2026-09-11..2026-09-14 3.20d loss_line trades=4 withdrawn=$0.00; #12 2026-09-20..2026-09-21 0.50d tape_end trades=15 withdrawn=$70.76.
- Fast rule on wide 5 alone / Withdraw when profit reaches 5%: #1 2026-02-03..2026-02-04 1.79d loss_line trades=17 withdrawn=$58.87; #2 2026-02-14..2026-02-16 1.19d loss_line trades=14 withdrawn=$65.21; #3 2026-03-17..2026-04-09 23.13d loss_line trades=65 withdrawn=$308.95; #4 2026-05-05..2026-05-08 2.89d loss_line trades=24 withdrawn=$62.22; #5 2026-05-10..2026-05-14 3.79d loss_line trades=16 withdrawn=$0.00; #6 2026-06-02..2026-06-05 2.29d loss_line trades=37 withdrawn=$0.00; #7 2026-06-05..2026-06-06 0.97d loss_line trades=42 withdrawn=$187.66; #8 2026-06-15..2026-06-16 0.72d loss_line trades=10 withdrawn=$57.61; #9 2026-07-07..2026-08-15 38.50d loss_line trades=17 withdrawn=$66.62; #10 2026-08-19..2026-08-19 0.00d loss_line trades=5 withdrawn=$0.00; #11 2026-08-21..2026-08-29 7.88d loss_line trades=51 withdrawn=$125.71; #12 2026-09-17..2026-09-18 0.61d loss_line trades=4 withdrawn=$0.00; #13 2026-09-20..2026-09-21 0.48d tape_end trades=13 withdrawn=$41.45.
- Fast rule on wide 5 alone / Withdraw only at the end: #1 2026-02-03..2026-02-05 2.69d loss_line trades=35 withdrawn=$0.00; #2 2026-02-14..2026-03-16 29.42d loss_line trades=79 withdrawn=$0.00; #3 2026-03-17..2026-09-21 187.25d tape_end trades=725 withdrawn=$1456.05.
- Both together: AVAX dip + wide 5 fast / Withdraw every winning day: #1 2026-02-03..2026-02-04 0.82d loss_line trades=7 withdrawn=$18.97; #2 2026-02-06..2026-02-07 0.95d loss_line trades=9 withdrawn=$0.00; #3 2026-02-14..2026-02-16 1.73d loss_line trades=12 withdrawn=$0.00; #4 2026-03-17..2026-04-13 27.17d loss_line trades=71 withdrawn=$271.96; #5 2026-05-05..2026-05-14 8.73d loss_line trades=61 withdrawn=$155.50; #6 2026-06-02..2026-06-05 2.30d loss_line trades=37 withdrawn=$25.29; #7 2026-06-05..2026-06-09 3.82d loss_line trades=87 withdrawn=$234.51; #8 2026-06-15..2026-06-19 4.38d loss_line trades=15 withdrawn=$41.28; #9 2026-07-07..2026-08-27 50.38d loss_line trades=110 withdrawn=$444.08; #10 2026-09-17..2026-09-18 0.98d loss_line trades=6 withdrawn=$0.00; #11 2026-09-20..2026-09-21 0.97d tape_end trades=11 withdrawn=$70.91.
- Both together: AVAX dip + wide 5 fast / Withdraw when profit reaches 2%: #1 2026-02-03..2026-02-04 0.80d loss_line trades=6 withdrawn=$29.57; #2 2026-02-06..2026-02-07 0.95d loss_line trades=9 withdrawn=$0.00; #3 2026-02-14..2026-02-14 0.12d loss_line trades=10 withdrawn=$36.41; #4 2026-03-17..2026-04-06 19.41d loss_line trades=28 withdrawn=$90.14; #5 2026-04-07..2026-04-07 0.01d loss_line trades=6 withdrawn=$0.00; #6 2026-04-09..2026-04-09 0.02d loss_line trades=5 withdrawn=$28.80; #7 2026-05-05..2026-05-08 2.89d loss_line trades=24 withdrawn=$62.22; #8 2026-05-10..2026-05-10 0.01d loss_line trades=6 withdrawn=$29.58; #9 2026-06-02..2026-06-04 2.24d loss_line trades=34 withdrawn=$49.47; #10 2026-06-05..2026-06-06 0.55d loss_line trades=23 withdrawn=$118.35; #11 2026-06-07..2026-06-08 0.73d loss_line trades=15 withdrawn=$0.00; #12 2026-06-15..2026-06-19 4.37d loss_line trades=14 withdrawn=$28.80; #13 2026-07-07..2026-08-15 38.52d loss_line trades=21 withdrawn=$84.98; #14 2026-08-19..2026-08-19 0.00d loss_line trades=5 withdrawn=$0.00; #15 2026-08-21..2026-08-21 0.09d loss_line trades=6 withdrawn=$28.80; #16 2026-08-22..2026-08-27 4.92d loss_line trades=21 withdrawn=$49.14; #17 2026-09-17..2026-09-18 0.98d loss_line trades=6 withdrawn=$0.00; #18 2026-09-20..2026-09-21 0.97d tape_end trades=11 withdrawn=$81.14.
- Both together: AVAX dip + wide 5 fast / Withdraw when profit reaches 5%: #1 2026-02-03..2026-02-04 1.14d loss_line trades=16 withdrawn=$0.00; #2 2026-02-06..2026-02-07 0.95d loss_line trades=9 withdrawn=$0.00; #3 2026-02-14..2026-02-16 1.73d loss_line trades=12 withdrawn=$0.00; #4 2026-03-17..2026-04-07 21.16d loss_line trades=43 withdrawn=$177.86; #5 2026-04-09..2026-04-13 3.44d loss_line trades=9 withdrawn=$0.00; #6 2026-05-05..2026-05-08 2.89d loss_line trades=24 withdrawn=$62.22; #7 2026-05-10..2026-05-17 7.10d loss_line trades=23 withdrawn=$0.00; #8 2026-06-02..2026-06-04 2.24d loss_line trades=34 withdrawn=$63.88; #9 2026-06-05..2026-06-06 0.55d loss_line trades=23 withdrawn=$118.35; #10 2026-06-07..2026-06-08 0.73d loss_line trades=15 withdrawn=$0.00; #11 2026-06-15..2026-08-19 65.34d loss_line trades=85 withdrawn=$305.88; #12 2026-08-21..2026-08-31 9.98d loss_line trades=49 withdrawn=$133.15; #13 2026-09-17..2026-09-18 0.98d loss_line trades=6 withdrawn=$0.00; #14 2026-09-20..2026-09-21 0.97d tape_end trades=11 withdrawn=$81.14.
- Both together: AVAX dip + wide 5 fast / Withdraw only at the end: #1 2026-02-03..2026-02-04 1.14d loss_line trades=16 withdrawn=$0.00; #2 2026-02-06..2026-02-07 0.95d loss_line trades=9 withdrawn=$0.00; #3 2026-02-14..2026-02-16 1.73d loss_line trades=12 withdrawn=$0.00; #4 2026-03-17..2026-09-21 187.25d tape_end trades=721 withdrawn=$1614.46.

## 5. What one paycheck a month needs (numbers)

- **Old tape frozen best** (Fast rule on wide 5 alone + Withdraw only at the end): 1 paychecks over 263.00 days = 0.116/month; target 8.64, gap 7.64. Kept $1,164.84, net $1,064.84.
  - Challenges paid 5 (60.00% pass); funded accounts opened 3; mean challenge 8.73 days; funded accounts mean 73.12 days, median 29.42 days; total challenge days 43.64, total funded days 219.36.
  - **More attempts/challenges:** at current yield (0.200 paychecks per challenge paid), need about 44 challenges paid vs 5 now (8.80x).
  - **Longer funded life:** at the current payout rate per funded day, need funded life to be 8.64x longer (mean funded days from 73.12 to 631.84), or 1676.1 extra funded days in total.
  - **Faster challenge:** cutting challenge time by 1676.1 days would add enough funded days; total challenge days are 43.64, so faster challenge alone cannot cover the gap.

- **Fresh tape frozen best** (Fast rule on wide 5 alone + Withdraw only at the end): 1 paychecks over 93.06 days = 0.327/month; target 3.06, gap 2.06. Kept $430.13, net $330.13.
  - Challenges paid 5 (20.00% pass); funded accounts opened 1; mean challenge 1.93 days; funded accounts mean 83.39 days, median 83.39 days; total challenge days 9.67, total funded days 83.39.
  - **More attempts/challenges:** at current yield (0.200 paychecks per challenge paid), need about 16 challenges paid vs 5 now (3.20x).
  - **Longer funded life:** at the current payout rate per funded day, need funded life to be 3.06x longer (mean funded days from 83.39 to 255.01), or 171.58 extra funded days in total.
  - **Faster challenge:** cutting challenge time by 171.58 days would add enough funded days; total challenge days are 9.67, so faster challenge alone cannot cover the gap.

## 6. Controls and limits

- Tape old: 263 days (2026-01-01..2026-09-20), full continuous trade sequence from day 0; one position; no swap; own coin paper spread; no BTC gate for fast rule.
- Tape fresh: 2026-09-21..2026-12-23; local rebuild from Kraken public Trades with committed backfill script (same source/convention as Rainforest gap tape); starts at 2026-09-21 00:00 UTC, excludes 2026-09-20 overlap day.
- Fast rule (wide 5: HYPEUSD, SUIUSD, AVAXUSD, ETHUSD, ZECUSD): +2.5% close move over 24 minutes, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot. Fast tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD.
- AVAX dip rule: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, $0.10 push, wait 90m, goal +12%, stop -2%, hold 90m, cushion slot: full $1,000 above $990 else half $500.
- Both together: earliest push takes the slot; exact same-time tie: AVAX dip first, then fast wide tie order.
- One life: challenge fee $20 at each challenge start; challenge fresh $1,000, pass +12% ($1,120), fail $970; pass opens funded at pass balance; funded loss line is 3% under the funded starting balance (its own line); loss ends funded and next trade opens new $20 challenge.
- Withdrawals: gross W leaves funded balance; kept 80% of W; settles 24h later; pending at tape end reported. Final profit above funded start is swept at tape end for all schedules. A paycheck is one positive withdrawal payout.
- Best combo frozen by old-tape net after fees (tie kept, then paychecks/month) before fresh tape was run. Fresh never used for selection. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.

Files: `sweep_out/sequence_one_life_funded_rambo.json`, `sequence_one_life_funded_2026_12_23.py`, this report.
