# Corrected funded basis ($1,000 principal) and two paycheck sizes on frozen ZEC+SUI+NEAR (Rambo)

- Created: 2026-12-23T02:47:22+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.
- **Correction applied:** challenge unchanged ($20 fee, fresh $1,000, pass +12% to $1,120 before $970 floor). After pass, the funded account starts fresh at **$1,000**. Principal = **$1,000**; funded loss line = 3% under that = **$970**; payout trigger = +24% of principal = **$1,240**.
- **Paycheck A:** at balance >= $1,240, take **$120** (12% of principal) as one paycheck; leave the rest as cushion; repeat while the account lives.
- **Paycheck B:** at balance >= $1,240, take **80% of the funded balance at that moment** as one paycheck, leaving 20%; repeat while the account lives. If the balance left is <= $970, the account is below the loss line and ends.
- Frozen rule unchanged: ZECUSD+SUIUSD+NEARUSD fast rule (+2.5%/24m close move, watch row, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m), earliest push, exact tie ZECUSD, SUIUSD, NEARUSD. ZEC alone is the same rule on ZECUSD only.
- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 (Sep20 overlap excluded). Prior reports used the pass balance as principal; this report replaces those money numbers.

## 1. Whole-stretch money report on corrected $1,000 basis

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Total funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZEC+SUI+NEAR - A ($120 fixed) | 23 | 8 | 8 | 1.73, 79.31, 109.53, 0.39, 54.44, 2.97, 0.67, 19.48 | 33.56 | 109.53 | 268.51 | 10 | $1,200.00 | $960.00 | $460.00 | $500.00 | 0.855 |
| ZEC+SUI+NEAR - B (80% of balance) | 47 | 12 | 12 | 1.73, 23.08, 28.15, 9.65, 22.89, 1.57, 0.39, 23.26, 0.01, 2.97, 0.67, 19.48 | 11.15 | 28.15 | 133.84 | 5 | $4,996.46 | $3,997.16 | $940.00 | $3,057.16 | 0.427 |
| ZEC alone - A ($120 fixed) | 12 | 3 | 3 | 3.19, 73.93, 200.66 | 92.59 | 200.66 | 277.77 | 13 | $1,560.00 | $1,248.00 | $240.00 | $1,008.00 | 1.111 |
| ZEC alone - B (80% of balance) | 39 | 13 | 13 | 3.19, 17.38, 0.04, 2.34, 0.43, 0.37, 66.85, 31.21, 0.01, 2.97, 0.06, 4.76, 0.18 | 9.98 | 66.85 | 129.80 | 4 | $3,992.07 | $3,193.66 | $780.00 | $2,413.66 | 0.342 |

## 2. Which paycheck size keeps the account alive longer?

- **ZEC+SUI+NEAR:** A mean funded days 33.56, longest 109.53, total 268.51 vs B mean 11.15, longest 28.15, total 133.84. A funded day is one day one funded account is open.
- **ZEC alone:** A mean funded days 92.59, longest 200.66, total 277.77 vs B mean 9.98, longest 66.85, total 129.80. A funded day is one day one funded account is open.
- **Plain answer:** paycheck **A** keeps the account alive longer on both scopes. B takes 80% at the first payout, leaves about 20% of the balance (~$248), which is below the $970 loss line, so each B funded account ends at its first paycheck. B funded accounts ended by that payout: ZEC+SUI+NEAR 5, ZEC alone 4.

## 3. Four-quarter totals on corrected basis

- Quarter net = kept 80% from paychecks requested in that quarter minus $20 fees for challenges started in that quarter. Pending 24h at tape end counted as taken.

**ZEC+SUI+NEAR - paycheck A ($120 fixed)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 9 | 2 | 0 | 0.000 | $0.00 | $0.00 | $180.00 | $-180.00 |
| Q2 2026 | 6 | 1 | 5 | 1.672 | $600.00 | $480.00 | $120.00 | $360.00 |
| Q3 2026 | 4 | 2 | 3 | 0.993 | $360.00 | $288.00 | $80.00 | $208.00 |
| Q4 2026 | 4 | 3 | 2 | 0.733 | $240.00 | $192.00 | $80.00 | $112.00 |
| **Four-quarter total** | **23** | **8** | **10** | **0.855** | **$1,200.00** | **$960.00** | **$460.00** | **$500.00** |

**ZEC+SUI+NEAR - paycheck B (80% of balance)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 9 | 2 | 0 | 0.000 | $0.00 | $0.00 | $180.00 | $-180.00 |
| Q2 2026 | 16 | 3 | 3 | 1.003 | $2,998.01 | $2,398.41 | $320.00 | $2,078.41 |
| Q3 2026 | 12 | 3 | 1 | 0.331 | $1,001.06 | $800.85 | $240.00 | $560.85 |
| Q4 2026 | 10 | 4 | 1 | 0.366 | $997.38 | $797.91 | $200.00 | $597.91 |
| **Four-quarter total** | **47** | **12** | **5** | **0.427** | **$4,996.45** | **$3,997.17** | **$940.00** | **$3,057.17** |

**ZEC alone - paycheck A ($120 fixed)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 11 | 2 | 0 | 0.000 | $0.00 | $0.00 | $220.00 | $-220.00 |
| Q2 2026 | 1 | 1 | 5 | 1.672 | $600.00 | $480.00 | $20.00 | $460.00 |
| Q3 2026 | 0 | 0 | 2 | 0.662 | $240.00 | $192.00 | $0.00 | $192.00 |
| Q4 2026 | 0 | 0 | 6 | 2.199 | $720.00 | $576.00 | $0.00 | $576.00 |
| **Four-quarter total** | **12** | **3** | **13** | **1.111** | **$1,560.00** | **$1,248.00** | **$240.00** | **$1,008.00** |

**ZEC alone - paycheck B (80% of balance)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 11 | 2 | 0 | 0.000 | $0.00 | $0.00 | $220.00 | $-220.00 |
| Q2 2026 | 14 | 5 | 2 | 0.669 | $1,995.16 | $1,596.13 | $280.00 | $1,316.13 |
| Q3 2026 | 2 | 1 | 1 | 0.331 | $999.75 | $799.80 | $40.00 | $759.80 |
| Q4 2026 | 12 | 5 | 1 | 0.366 | $997.16 | $797.73 | $240.00 | $557.73 |
| **Four-quarter total** | **39** | **13** | **4** | **0.342** | **$3,992.07** | **$3,193.66** | **$780.00** | **$2,413.66** |

## 4. Funded account details

**ZEC+SUI+NEAR - A**
- #1 2026-02-14..2026-02-16 1.73d loss_line trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #2 2026-03-17..2026-06-05 79.31d loss_line trades=347 paychecks=4 withdrawn=$480.00 kept=$384.00 final=$970.00
- #3 2026-06-05..2026-09-23 109.53d loss_line trades=488 paychecks=4 withdrawn=$480.00 kept=$384.00 final=$970.00
- #4 2026-09-25..2026-09-25 0.39d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #5 2026-09-27..2026-11-20 54.44d loss_line trades=162 paychecks=2 withdrawn=$240.00 kept=$192.00 final=$970.00
- #6 2026-11-27..2026-11-30 2.97d loss_line trades=8 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #7 2026-12-02..2026-12-03 0.67d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #8 2026-12-03..2026-12-23 19.48d tape_end trades=172 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$1,125.02

**ZEC+SUI+NEAR - B**
- #1 2026-02-14..2026-02-16 1.73d loss_line trades=12 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #2 2026-03-17..2026-04-09 23.08d loss_line_after_payout trades=50 paychecks=1 withdrawn=$997.48 kept=$797.99 final=$249.37
- #3 2026-05-05..2026-06-03 28.15d loss_line_after_payout trades=211 paychecks=1 withdrawn=$998.94 kept=$799.15 final=$249.73
- #4 2026-06-05..2026-06-15 9.65d loss_line_after_payout trades=159 paychecks=1 withdrawn=$1,001.59 kept=$801.27 final=$250.40
- #5 2026-08-19..2026-09-11 22.89d loss_line_after_payout trades=145 paychecks=1 withdrawn=$1,001.06 kept=$800.85 final=$250.27
- #6 2026-09-20..2026-09-22 1.57d loss_line trades=37 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #7 2026-09-25..2026-09-25 0.39d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #8 2026-09-27..2026-10-20 23.26d loss_line_after_payout trades=70 paychecks=1 withdrawn=$997.38 kept=$797.91 final=$249.35
- #9 2026-11-06..2026-11-06 0.01d loss_line trades=3 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #10 2026-11-27..2026-11-30 2.97d loss_line trades=8 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #11 2026-12-02..2026-12-03 0.67d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #12 2026-12-03..2026-12-23 19.48d tape_end trades=172 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$1,125.02

**ZEC alone - A**
- #1 2026-02-14..2026-02-18 3.19d loss_line trades=15 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #2 2026-03-23..2026-06-05 73.93d loss_line trades=240 paychecks=2 withdrawn=$240.00 kept=$192.00 final=$970.00
- #3 2026-06-05..2026-12-23 200.66d tape_end trades=776 paychecks=11 withdrawn=$1,320.00 kept=$1,056.00 final=$1,130.56

**ZEC alone - B**
- #1 2026-02-14..2026-02-18 3.19d loss_line trades=15 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #2 2026-03-23..2026-04-09 17.38d loss_line_after_payout trades=45 paychecks=1 withdrawn=$998.45 kept=$798.76 final=$249.61
- #3 2026-05-05..2026-05-05 0.04d loss_line trades=7 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #4 2026-06-02..2026-06-05 2.34d loss_line trades=36 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #5 2026-06-05..2026-06-05 0.43d loss_line_after_payout trades=57 paychecks=1 withdrawn=$996.71 kept=$797.37 final=$249.18
- #6 2026-06-05..2026-06-06 0.37d loss_line trades=22 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #7 2026-06-15..2026-08-21 66.85d loss_line_after_payout trades=59 paychecks=1 withdrawn=$999.75 kept=$799.80 final=$249.94
- #8 2026-10-20..2026-11-20 31.21d loss_line trades=74 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #9 2026-11-23..2026-11-23 0.01d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #10 2026-11-27..2026-11-30 2.97d loss_line trades=8 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #11 2026-12-03..2026-12-03 0.06d loss_line_after_payout trades=31 paychecks=1 withdrawn=$997.16 kept=$797.73 final=$249.29
- #12 2026-12-05..2026-12-10 4.76d loss_line trades=31 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$970.00
- #13 2026-12-22..2026-12-23 0.18d tape_end trades=20 paychecks=0 withdrawn=$0.00 kept=$0.00 final=$1,088.03

## 5. Plain recommendation

- Use the corrected **$1,000 principal** basis: Anthony says the funded account starts at $1,000, so the loss line is $970 and a 12% paycheck is $120.
- Use **paycheck A ($120 fixed)**: it keeps about $1,120 in the account after each paycheck, above the $970 loss line, so the account can pay again; B leaves about $248 and falls below $970 at the first paycheck, so it ends the account.

## 6. Result and Anthony

- **Result:** corrected basis with paycheck A gives ZEC+SUI+NEAR **10 paychecks**, **0.855/month**, net **$500.00**; ZEC alone gives **13 paychecks**, **1.111/month**, net **$1,008.00**. Paycheck B gives ZEC+SUI+NEAR **5 paychecks**, **0.427/month**, net **$3,057.16**; ZEC alone **4 paychecks**, **0.342/month**, net **$2,413.66**. Frozen ZEC+SUI+NEAR with paycheck A stays the keeper; Q1 still has 0 paychecks under the corrected basis.
- **Need from Anthony:** confirm that an 80% paycheck which leaves the account below $970 ends the funded account immediately. This report treats that as a loss-line end. No other input is needed; the $1,000 principal correction is applied.

## 7. Controls and limits

- Corrected principal per Anthony: funded starts fresh at $1,000, loss line $970, payout trigger $1,240. Challenge unchanged: $20 fee, fresh $1,000, pass +12% ($1,120) before $970 floor, fail at $970 (worst open mark and realised close).
- Paycheck A: $120 = 12% of principal at balance >= $1,240; rest stays as cushion; repeat while the account lives.
- Paycheck B: 80% of funded balance at balance >= $1,240; leaves 20%; repeat while the account lives. If leftover <= $970, account ends below loss line.
- Gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken; no only-at-end sweep.
- Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Quarter net uses cash-flow dates: kept 80% from withdrawals requested in the quarter minus $20 fees for challenges started in the quarter.
- Frozen rule unchanged; ZEC alone uses the same fast rule on ZECUSD only.
- No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_zec_corrected_principal_paycheck_rambo.json`, `sequence_zec_corrected_principal_paycheck_2026_12_23.py`, this report.
