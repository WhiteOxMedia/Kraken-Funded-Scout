# Fresh-tape ZEC funded rule: ZEC alone and ZEC+SUI+NEAR (Rambo)

- Created: 2026-12-23T02:20:04+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched. Old tape was not run.
- Fresh tape: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), **93.0625 days**, 93 full start days plus a 1.5h Dec23 tail. Source: `C:\Users\Rambo\Poly+Kalshi\polymarket-kalshi-weather-bot\scout_queue\sequence_2026_12_21\fresh_tape_build\race_bars_gap_2026_09_20.npz`.
- Fast rule: +2.5%/24m close move, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 challenge slot.
- Challenge: $20 fee each start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line is 3% under funded starting balance (Anthony confirmed). Funded payout rule: compound to +24% of principal, withdraw 12% of principal as one paycheck, keep 12% of principal as cushion, repeat while alive. Each withdrawal is one paycheck; gross leaves balance, he keeps 80%, firm keeps 20%; cash reaches spot 24h after request (pending requests counted as taken and shown). No only-at-end schedule.

## 1. Results on fresh tape

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ZECUSD alone | 6 | 3 | 3 | 31.48, 0.00, 22.10 | 17.86 | 31.48 | 2 | $269.15 | $215.32 | $120.00 | $95.32 | 0.654 |
| ZECUSD + SUIUSD + NEARUSD | 12 | 3 | 3 | 0.39, 75.32, 0.18 | 25.29 | 75.32 | 4 | $539.93 | $431.94 | $240.00 | $191.94 | 1.308 |

- **ZECUSD alone:** challenge pass rate 50.00% (3/6 completed); funded accounts ended by loss line 2, alive at tape end 1; pending 24h withdrawals at tape end 1 (gross $134.57, kept $107.66).
- **ZECUSD + SUIUSD + NEARUSD:** challenge pass rate 25.00% (3/12 completed); funded accounts ended by loss line 2, alive at tape end 1; pending 24h withdrawals at tape end 0 (gross $0.00, kept $0.00).
- **Winner by net after fees (tie kept, then pace): ZECUSD + SUIUSD + NEARUSD**, net $191.94.

## 2. Funded days needed for one paycheck a month

- Target on 93.06 days: 3.06 paychecks. Winner (ZECUSD + SUIUSD + NEARUSD) has 4 paycheck(s) = 1.308/month, gap -0.94 paychecks.
- Winner funded days: total 75.88, mean 25.29 days, longest 75.32 days.
- **Winner needs 0.00 more funded days for one paycheck a month:** it already makes 4 paychecks (1.308/month), 0.94 paychecks above the 3.06 target on 93 fresh days.
- For comparison, ZEC alone (2 paychecks = 0.654/month) would need **28.33 more funded days** (from 53.58 to 81.91) for one paycheck a month at its current payout rate.
- **Single change with the most expected funded life (said before running):** a **smaller funded slot**. It halves each trade's dollar loss, so the account needs about twice as many bad trades to reach the 3% loss line. A wider funded trade stop risks a bigger loss each time and is not clearly longer. A faster withdrawal only speeds cash arrival; the payout request already leaves the funded balance at request, so it adds no funded days in this model.

## 3. Variant test: smaller funded slot ($500) on the winner

- **Why before run:** I choose a smaller funded slot ($500 instead of $1,000) on the winner. A smaller slot halves the dollar loss of each trade, so a losing run needs about twice as many bad trades to reach the 3% loss line. ZEC trades often on fresh bars, so this should add the most funded days. A wider trade stop risks a larger loss each time it is hit and is less clearly longer. A faster withdrawal changes only when cash reaches spot; a payout request already leaves the funded balance at request, so it adds no funded days in this model.

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ZECUSD + SUIUSD + NEARUSD | 12 | 3 | 3 | 0.39, 75.32, 0.18 | 25.29 | 75.32 | 4 | $539.93 | $431.94 | $240.00 | $191.94 | 1.308 |
| ZECUSD + SUIUSD + NEARUSD - smaller funded slot $500 | 9 | 1 | 1 | 88.58 | 88.58 | 88.58 | 1 | $134.46 | $107.57 | $180.00 | $-72.43 | 0.327 |

- **Variant result:** mean funded life 88.58 days vs 25.29 winner (+63.29 days); paychecks 1 vs 4; net $-72.43 vs $191.94.
- **Verdict on variant:** smaller funded slot adds funded life (+63.29 mean days) and does not improve net.

## 4. Funded account details

**ZECUSD alone**
- #1 2026-10-20..2026-11-21 31.48d loss_line principal=$1,131.23 loss_line=$1,097.30 trades=77 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-11-23..2026-11-23 0.00d loss_line principal=$1,132.05 loss_line=$1,098.08 trades=3 paychecks=0 withdrawn=$0.00 kept=$0.00
- #3 2026-11-30..2026-12-23 22.10d tape_end principal=$1,121.45 loss_line=$1,087.80 trades=200 paychecks=2 withdrawn=$269.15 kept=$215.32

**ZECUSD + SUIUSD + NEARUSD**
- #1 2026-09-25..2026-09-25 0.39d loss_line principal=$1,120.48 loss_line=$1,086.87 trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-09-27..2026-12-11 75.32d loss_line principal=$1,124.85 loss_line=$1,091.11 trades=371 paychecks=4 withdrawn=$539.93 kept=$431.94
- #3 2026-12-22..2026-12-23 0.18d tape_end principal=$1,124.06 loss_line=$1,090.34 trades=11 paychecks=0 withdrawn=$0.00 kept=$0.00

**ZECUSD + SUIUSD + NEARUSD - smaller funded slot $500**
- #1 2026-09-25..2026-12-23 88.58d tape_end principal=$1,120.48 loss_line=$1,086.87 trades=435 paychecks=1 withdrawn=$134.46 kept=$107.57

## 5. Is ZEC alone worth a paper forward book?

- ZEC alone: 6 challenges paid, 3 passed, 3 funded accounts, 2 paycheck(s), withdrawn $269.15, kept $215.32, fees $120.00, net $95.32, 0.654 paychecks/month.
- **Plain answer:** ZEC alone is worth a small paper forward book, not live. It has positive fresh net after fees and at least one real payout, but the sample is only 93 fresh days and the funded account can still hit its loss line; run it paper-only and forward only.

## 6. Controls and limits

- Fresh tape only: 2026-09-21 00:00 to 2026-12-23 01:30 UTC, 93.0625 days; old tape not run.
- Fast rule: +2.5%/24m close move, $0.10 push wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 challenge slot.
- ZEC+SUI+NEAR: one position, earliest push takes slot, exact tie order ZECUSD, SUIUSD, NEARUSD.
- Challenge fee $20 at each start; pass +12% ($1,120), fail $970; funded starts at pass balance; funded loss line 3% under funded start (Anthony confirmed); funded full $1,000 slot, variant $500 funded slot only.
- Funded payout rule: compound to +24% of principal, withdraw 12% of principal, keep 12% cushion, repeat; each withdrawal is one paycheck; gross leaves balance; 80% kept; 24h settlement tracked; no only-at-end schedule.
- No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_fresh_zec_funded_rule_rambo.json`, `sequence_fresh_zec_funded_rule_2026_12_23.py`, this report.
