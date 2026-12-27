# Widen the tight-stop fast sleeve and chain it with live AVAX dip (Rambo)

- Created: 2026-12-23T01:36:35+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched.
- Tape: 263 days (2026-01-01..2026-09-20). Fast rule tight stop **-1.00%**, goal +1.50%, hold 180m, full $1,000 slot; live AVAX dip sleeve with goal +12% and cushion slot; earliest push takes the slot, AVAX first on an exact tie.
- Money model: $20 fee only on a floor fail; one paycheck per maximal streak of 2+ passes = 80% of actual total won by the streak (balance at pass minus $1,000). Net after fees = total paychecks - fees paid.

## 1. Tight-stop fast rule on each of the 13 contest coins (263-day tape)

| Coin | Attempts | Passes | Fail rate | Median pass days | Net after fees $ | Floors | Main net $ | Main trades | Unseen net $ | Unseen trades | Cut? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| XRPUSD | 10 | 1 | 80.00% | 99.51 | $-160.00 | 8 | $-119.48 | 74 | $26.43 | 48 | no |
| SOLUSD | 6 | 1 | 66.67% | 198.59 | $-80.00 | 4 | $-8.74 | 69 | $22.20 | 20 | no |
| HYPEUSD | 4 | 1 | 50.00% | 2.84 | $-40.00 | 2 | $79.69 | 215 | $15.29 | 31 | YES |
| SUIUSD | 6 | 2 | 50.00% | 97.31 | $139.13 | 3 | $163.09 | 160 | $62.10 | 38 | YES |
| AVAXUSD | 3 | 2 | 0.00% | 131.01 | $200.41 | 0 | $215.94 | 62 | $56.08 | 34 | YES |
| UNIUSD | 10 | 2 | 70.00% | 21.02 | $-140.00 | 7 | $-91.55 | 114 | $102.96 | 96 | no |
| ADAUSD | 5 | 1 | 80.00% | 152.07 | $-80.00 | 4 | $87.27 | 96 | $-71.20 | 28 | no |
| NEARUSD | 11 | 3 | 72.73% | 14.10 | $49.35 | 8 | $-61.56 | 280 | $170.63 | 116 | no |
| TAOUSD | 10 | 2 | 70.00% | 76.84 | $-140.00 | 7 | $13.47 | 239 | $-4.22 | 24 | no |
| TRXUSD | 1 | 0 | 0.00% | - | $0.00 | 0 | $-0.33 | 1 | $0.00 | 0 | no |
| BTCUSD | 3 | 0 | 66.67% | - | $-40.00 | 2 | $-50.03 | 15 | $4.91 | 5 | no |
| ETHUSD | 3 | 2 | 0.00% | 115.44 | $207.46 | 0 | $179.77 | 67 | $133.46 | 24 | YES |
| ZECUSD | 37 | 13 | 62.16% | 7.55 | $544.55 | 23 | $869.74 | 708 | $164.03 | 152 | YES |

- Attempts/passes/fail rate/median pass days/net after fees/floors are from the single-coin 263-day chain with the tight-stop fast rule and full $1,000 slot. Main net/trades are the full no-swap main half (224 days); unseen net/trades are the full no-swap unseen half (39 days).
- Cut = main net > $0, unseen net > $0, main trades >= 10. Both-half 10+ list (also requires unseen trades >=10): HYPEUSD, SUIUSD, AVAXUSD, ETHUSD, ZECUSD.

## 2. Wide fast sleeve

- **Coins that make the cut (5):** HYPEUSD, SUIUSD, AVAXUSD, ETHUSD, ZECUSD.
- **Coins that do not make the cut (8):** XRPUSD, SOLUSD, UNIUSD, ADAUSD, NEARUSD, TAOUSD, TRXUSD, BTCUSD.
  - XRPUSD: main net $-119.48 <= 0.
  - SOLUSD: main net $-8.74 <= 0.
  - UNIUSD: main net $-91.55 <= 0.
  - ADAUSD: unseen net $-71.20 <= 0.
  - NEARUSD: main net $-61.56 <= 0.
  - TAOUSD: unseen net $-4.22 <= 0.
  - TRXUSD: main net $-0.33 <= 0; unseen net $0.00 <= 0; main trades 1 < 10.
  - BTCUSD: main net $-50.03 <= 0.

## 3. Chained results: tight-stop 3-coin control vs wide fast vs wide mix

| Version | Attempts | Passes | Fails | Unfinished | Fail rate | Longest streak | Streaks 2+ | Paychecks | Fees $ | Net after fees $ | Paychecks/month | Floors | Worst balance $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tight 3 mixed control (8499302) | 42 | 18 | 23 | 1 | 54.76% | 5 | 4 | 4 | $460.00 | $866.73 | 0.463 | 23 | $957.59 |
| Wide fast sleeve alone | 48 | 19 | 28 | 1 | 58.33% | 3 | 5 | 5 | $560.00 | $666.67 | 0.579 | 28 | $958.07 |
| Live AVAX dip + wide fast sleeve | 45 | 19 | 25 | 1 | 55.56% | 4 | 4 | 4 | $500.00 | $724.72 | 0.463 | 25 | $960.81 |

- Wide mix streak lengths in order: [1, 1, 1, 4, 1, 1, 2, 1, 4, 2, 1].
- Wide mix paycheck details:
  - attempts [15, 16, 17, 18] (streak 4), 2026-03-15..2026-05-05, total won $508.71, paycheck $406.97.
  - attempts [28, 29] (streak 2), 2026-06-05..2026-06-06, total won $260.19, paycheck $208.15.
  - attempts [35, 36, 37, 38] (streak 4), 2026-06-10..2026-08-21, total won $515.73, paycheck $412.58.
  - attempts [40, 41] (streak 2), 2026-08-21..2026-09-11, total won $246.27, paycheck $197.02.
- Worst balance is the lowest balance reached in any single fresh-$1,000 attempt, including the worst open mark. Floors = floor fails.

## 4. Gap to one paycheck a month and what is still short

- One paycheck a month over 263 days needs **8.64 paychecks**. Wide mix makes **4 paychecks = 0.463/month**.
- It is **4.64 paychecks short** (53.7% below the one-a-month pace). At its current paycheck yield it would need about 98 attempts vs 45 now (2.18x).
- Attempts are the main gap: wide mix has 45 attempts and 19 passes; only 12 passes sit in paying streaks and 7 are singletons. Pairing all singleton passes could add at most 3 paychecks; the pass count caps paychecks at 9 vs 8.64 needed. Fail rate is still 55.56% (25 floor fails, $500.00 fees). So more attempts (faster passes) is the main shortfall, with lower fail rate next because it turns singleton passes into paying streaks and cuts fees.

## 5. Did adding coins raise paychecks without wrecking safety?

- **Paychecks:** wide mix 4 vs tight-3 control 4 (+0); pace 0.463 vs 0.463/month (+0.000); net $724.72 vs $866.73 ($-142.01).
- **Safety:** floor touches 25 vs 23 control (+2); fail rate 55.56% vs 54.76% (+0.79 pp); worst balance $960.81 vs $957.59 control ($3.22); fees $500.00 vs $460.00 ($40.00).
- **Plain answer:** Adding coins did not raise the paycheck count. Floor touches changed by +2 and worst balance changed by $3.22. Safety is mixed: floor touches rose by 2, but the worst balance improved by $3.22. It did not wreck the worst balance, but the wider sleeve touched the floor more often and net fell by $142.01 after $40.00 more fees.

## 6. Controls and limits

- Tape: 263 days (2026-01-01..2026-09-20), full continuous trade sequence from day 0; one position; no swap; own coin paper spread; no BTC gate for fast rule.
- Fast rule tight stop: +2.5% close move over 24 minutes, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot. Fast-only tie order: SUIUSD, ZECUSD, AVAXUSD (prior best-3 order), then HYPEUSD, ETHUSD and the other coins in funded13 order.
- Live AVAX dip sleeve: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, $0.10 push, wait 90m, goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990, half $500 at $990 or below.
- Mixed wide tie rule: earliest push takes the slot; exact same-time tie: live AVAX dip first, then fast wide coins in the tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD, then other funded13 coins.
- Wide cut: main half (224 days) net > $0, unseen half (39 days) net > $0, and main trades >= 10; the table also shows whether unseen has >=10 trades. Both-half 10+ list is shown in the report for comparison.
- Contest chain money: fresh $1,000; pass at +12% ($1,120), fail at floor $970 (-3%, worst open mark and realised close); restart with next trade. Fee $20 only on floor fail. One paycheck per maximal streak of 2+ passes = 80% of actual streak gains (sum of balance at pass minus $1,000). Net after fees = total paychecks - $20 x floor fails. Final unfinished tail is an attempt, $0 fee, and ends a streak.
- Worst balance over the tape is the lowest contest balance reached in any single attempt (fresh $1,000 each attempt), including the worst open mark. Floor touches = floor fails.
- Tight-stop 3-coin mixed control matches 8499302: 42 attempts, 18 passes, 23 floor fails, 4 paychecks, $460 fees, net $866.73. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was touched.

Files: `sweep_out/sequence_fast_sleeve_wide_rambo.json`, `sequence_fast_sleeve_wide_2026_12_23.py`, this report.
