# Lift pace and fix Q1: frozen ZEC+SUI+NEAR variants on the whole stretch (Rambo)

- Created: 2026-12-23T02:31:28+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.
- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**, old 263-day tape joined directly to the fresh tape from 2026-09-21 00:00 (Sep20 overlap excluded). Same funded rule and money report as `2105bdb`.
- Frozen winner: **ZECUSD + SUIUSD + NEARUSD**, fast rule (+2.5% close move over 24m, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), earliest push takes the slot, exact tie order ZECUSD, SUIUSD, NEARUSD.
- Challenge: $20 fee each start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal (pass balance), withdraw 12% of principal as one paycheck, keep 12% cushion, repeat. Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.

## Why HYPE and UNI before running

- In the fresh per-coin table (`63c5d68`), HYPE and UNI are the only coins outside ZEC+SUI+NEAR with **2 fresh challenge passes and positive fresh net**: HYPE 2/5, net $213.76; UNI 2/7, net $147.43. Every other outside coin had at most 1 fresh pass.
- **HYPE own rule (`3055ca5` own-rule sweep):** 15m drop 2.5%, turn up 0.500% from the low, push $0.10, goal +5%, stop -3%, hold 120m. Its own coin price, spread and watch row; tie after the base three. Fresh-tape full walk check: 17 trades, net $248.14 (positive).
- **UNI own rule (`9f7aa64` current UNI rule; Rocky's fresh check held weakly 1/19 passes, net $37.49 with depth):** window 30m, close 3% below 30m ago, turn up 0.9% from the low, push $0.25, goal +3%, stop -2%, hold 240m. Its own coin price, spread and watch row; tie after the base three. Fresh-tape plain full walk check here: 53 trades, net $42.04 (positive).

## One change aimed at Q1, stated before running

- **Change:** in Q1 2026 only (2026-01-01 00:00 to 2026-04-01 00:00 UTC), require a **+4.0% close move over 24 minutes** instead of +2.5% for ZEC, SUI and NEAR. Outside Q1 keep +2.5%. Exits, coins, tie order, slot, challenges and funded rule do not change.
- **Reason from per-coin results:** Q1 is the only losing quarter for the frozen winner (0 paychecks, -$180.00 net). The per-coin fast results show the 2.5% trigger is permissive and the basket is carried by ZEC; a 4.0% move aims to take only stronger cold-stretch entries. One change only.

## 1. Whole-stretch money report

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frozen ZEC+SUI+NEAR | 17 | 6 | 6 | 1.73, 79.59, 111.00, 0.39, 75.32, 0.18 | 44.70 | 111.00 | 10 | $1,351.19 | $1,080.95 | $340.00 | $740.95 | 0.855 |
| ZEC+SUI+NEAR+HYPE (HYPE own dip) | 10 | 6 | 6 | 0.88, 9.45, 1.73, 79.84, 111.20, 88.59 | 48.61 | 111.20 | 11 | $1,485.27 | $1,188.22 | $200.00 | $988.22 | 0.940 |
| ZEC+SUI+NEAR+UNI (UNI own dip) | 15 | 5 | 5 | 0.93, 1.73, 79.77, 109.81, 88.58 | 56.16 | 109.81 | 13 | $1,752.51 | $1,402.01 | $300.00 | $1,102.01 | 1.111 |
| ZEC+SUI+NEAR - Q1 +4.0% move | 13 | 5 | 5 | 58.44, 111.00, 0.39, 75.32, 0.18 | 49.06 | 111.00 | 9 | $1,215.87 | $972.70 | $260.00 | $712.70 | 0.769 |

## 2. Four quarter totals for each variant (paychecks / net $)

- Calendar quarters; net per quarter = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter, inside the single continuous whole run.

| Run | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net | Q1 result |
|---|---|---|---|---|---|
| Frozen ZEC+SUI+NEAR | 0 / $-180.00 | 4 / $353.38 | 2 / $175.63 | 4 / $391.94 | FAIL |
| ZEC+SUI+NEAR+HYPE (HYPE own dip) | 0 / $-160.00 | 3 / $303.43 | 3 / $306.37 | 5 / $538.42 | FAIL |
| ZEC+SUI+NEAR+UNI (UNI own dip) | 0 / $-220.00 | 4 / $411.58 | 4 / $372.60 | 5 / $537.83 | FAIL |
| ZEC+SUI+NEAR - Q1 +4.0% move | 0 / $-100.00 | 3 / $245.12 | 2 / $175.63 | 4 / $391.94 | FAIL |

## 3. Verdict against frozen ZEC+SUI+NEAR

- Pace better = higher whole-stretch paychecks/month. Q1 better = Q1 is fixed (at least 1 paycheck and positive net after fees); the frozen winner Q1 has 0 paychecks and -$180.00, so a smaller Q1 loss does not count as a Q1 win.
- **ZEC+SUI+NEAR+HYPE (HYPE own dip):** **UNPROVEN**. Pace 0.940/month vs 0.855 (better); Q1 0 paycheck(s), net $-160.00 vs 0, $-180.00 (not better); whole net $988.22 vs $740.95.
- **ZEC+SUI+NEAR+UNI (UNI own dip):** **UNPROVEN**. Pace 1.111/month vs 0.855 (better); Q1 0 paycheck(s), net $-220.00 vs 0, $-180.00 (not better); whole net $1,102.01 vs $740.95.
- **ZEC+SUI+NEAR - Q1 +4.0% move:** **WORSE**. Pace 0.769/month vs 0.855 (not better); Q1 0 paycheck(s), net $-100.00 vs 0, $-180.00 (not better); whole net $712.70 vs $740.95.
- **One I would keep:** **Frozen ZEC+SUI+NEAR** — no variant beats the frozen winner on both pace and Q1, so keep the frozen winner.

## 4. Distance from one paycheck a month

- **Kept version — Frozen ZEC+SUI+NEAR:** 10 paychecks over 356.06 days = **0.855/month**, net $740.95.
- One paycheck a month on 356.06 days needs **11.70 paychecks**; the kept version has 10, so it is **1.70 paychecks short** or **0.145 paychecks/month short of 1.000**.
- **Best pace variant — ZEC+SUI+NEAR+UNI (UNI own dip):** 13 paychecks = **1.111/month**; target 11.70 paychecks, so it is **1.30 paychecks above target** (0.111/month above 1.000). It is not kept because Q1 still fails with 0 paychecks.

## 5. Funded account details

**Frozen ZEC+SUI+NEAR**
- #1 2026-02-14..2026-02-16 1.73d loss_line trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-03-17..2026-06-05 79.59d loss_line trades=356 paychecks=3 withdrawn=$406.95 kept=$325.56
- #3 2026-06-05..2026-09-24 111.00d loss_line trades=514 paychecks=3 withdrawn=$404.31 kept=$323.45
- #4 2026-09-25..2026-09-25 0.39d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #5 2026-09-27..2026-12-11 75.32d loss_line trades=371 paychecks=4 withdrawn=$539.93 kept=$431.94
- #6 2026-12-22..2026-12-23 0.18d tape_end trades=11 paychecks=0 withdrawn=$0.00 kept=$0.00

**ZEC+SUI+NEAR+HYPE (HYPE own dip)**
- #1 2026-01-30..2026-01-31 0.88d loss_line trades=2 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-02-02..2026-02-11 9.45d loss_line trades=64 paychecks=0 withdrawn=$0.00 kept=$0.00
- #3 2026-02-14..2026-02-16 1.73d loss_line trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00
- #4 2026-03-17..2026-06-05 79.84d loss_line trades=391 paychecks=3 withdrawn=$404.29 kept=$323.43
- #5 2026-06-05..2026-09-25 111.20d loss_line trades=509 paychecks=3 withdrawn=$407.96 kept=$326.37
- #6 2026-09-25..2026-12-23 88.59d tape_end trades=396 paychecks=5 withdrawn=$673.02 kept=$538.42

**ZEC+SUI+NEAR+UNI (UNI own dip)**
- #1 2026-02-06..2026-02-07 0.93d loss_line trades=4 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-02-14..2026-02-16 1.73d loss_line trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00
- #3 2026-03-17..2026-06-05 79.77d loss_line trades=383 paychecks=3 withdrawn=$404.29 kept=$323.43
- #4 2026-06-05..2026-09-23 109.81d loss_line trades=498 paychecks=5 withdrawn=$675.94 kept=$540.75
- #5 2026-09-25..2026-12-23 88.58d tape_end trades=429 paychecks=5 withdrawn=$672.29 kept=$537.83

**ZEC+SUI+NEAR - Q1 +4.0% move**
- #1 2026-04-07..2026-06-05 58.44d loss_line trades=329 paychecks=2 withdrawn=$271.63 kept=$217.31
- #2 2026-06-05..2026-09-24 111.00d loss_line trades=514 paychecks=3 withdrawn=$404.31 kept=$323.45
- #3 2026-09-25..2026-09-25 0.39d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #4 2026-09-27..2026-12-11 75.32d loss_line trades=371 paychecks=4 withdrawn=$539.93 kept=$431.94
- #5 2026-12-22..2026-12-23 0.18d tape_end trades=11 paychecks=0 withdrawn=$0.00 kept=$0.00

## 6. Controls and limits

- Whole stretch only: 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Frozen winner and funded rule from 63c5d68/2105bdb unchanged. HYPE and UNI each use their own coin rule; they are added one at a time to the base three and only take a slot after ZEC, SUI, NEAR on an exact tie.
- Q1 variant changes one thing only: +4.0% 24m move threshold inside Q1 2026 for ZEC/SUI/NEAR; +2.5% outside Q1. Same exits, slots, ties and funded rule.
- Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in the quarter. Pending 24h at tape end counted as taken.
- Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony's principal question is still open and unchanged from prior run.
- HYPE own rule comes from 3055ca5 and has positive fresh full-walk net $248.14 on 17 trades; UNI own rule held the fresh check weakly (1/19) with fresh full-walk net $42.04 on 53 trades. Treat both additions as paper tests.
- No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_zec_lift_pace_q1_rambo.json`, `sequence_zec_lift_pace_q1_2026_12_23.py`, this report.
