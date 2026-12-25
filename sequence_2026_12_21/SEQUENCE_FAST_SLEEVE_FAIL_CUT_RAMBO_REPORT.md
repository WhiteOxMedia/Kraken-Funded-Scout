# Cutting the mixed-sleeve fail rate — three one-at-a-time tests (Rambo)

- Created: 2026-12-23T01:30:24+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched.
- Tape: 263 days (2026-01-01..2026-09-20). Same slot and tie rules as `9977395`.
- Money model: $20 fee only on a floor fail; one paycheck per maximal streak of 2+ passes = 80% of total won by that streak (sum of actual contest balance at pass minus $1,000, including overshoot). Net after fees = total paychecks - fees paid.

## 1. Why each change should cut fails (said before running)

- **A. Half slot on fast sleeve only ($500):** Why expect fewer fails before running: a fast stop loses about half as much money on the $500 slot, so the account needs more bad fast trades to reach the $970 floor.
- **B. Fast sleeve 60-minute cool-down after a floor fail:** Why expect fewer fails before running: after a floor fail, the fast sleeve sits out 60 minutes while the AVAX sleeve keeps running, which avoids a quick second fast loss on the same move.
- **C. Fast sleeve stop -1.0% instead of -1.25%:** Why expect fewer fails before running: each bad fast trade loses about 1.0% plus spread instead of 1.25% plus spread, so it takes less from the account toward the $970 floor. Risk: a tighter stop can also cut passes.

## 2. Results and comparison against mixed control

| Version | Attempts | Passes | Fails | Unfinished | Fail rate | Longest streak | Streaks 2+ | Paychecks | Fees $ | Net after fees $ | Paychecks/month |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Mixed control (live AVAX dip + fast best 3) | 49 | 21 | 27 | 1 | 55.10% | 4 | 4 | 4 | $540.00 | $682.12 | 0.463 |
| A. Half slot on fast sleeve only ($500) | 14 | 10 | 3 | 1 | 21.43% | 4 | 3 | 3 | $60.00 | $852.83 | 0.347 |
| B. Fast sleeve 60-minute cool-down after a floor fail | 42 | 19 | 22 | 1 | 52.38% | 5 | 3 | 3 | $440.00 | $674.79 | 0.347 |
| C. Fast sleeve stop -1.0% instead of -1.25% | 42 | 18 | 23 | 1 | 54.76% | 5 | 4 | 4 | $460.00 | $866.73 | 0.463 |

| Version | Fail rate vs control | Passes vs control | Fails vs control | Paychecks vs control | Fees vs control | Net vs control | Pace vs control | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Mixed control (live AVAX dip + fast best 3) | - | - | - | - | - | - | - | Control |
| A. Half slot on fast sleeve only ($500) | -33.67 pp | -11 | -24 | -1 | $-480.00 | $170.71 | -0.116 | **worse** |
| B. Fast sleeve 60-minute cool-down after a floor fail | -2.72 pp | -2 | -5 | -1 | $-100.00 | $-7.33 | -0.116 | **worse** |
| C. Fast sleeve stop -1.0% instead of -1.25% | -0.34 pp | -3 | -4 | +0 | $-80.00 | $184.61 | +0.000 | **better** |

- Streak lengths in order: Mixed control (live AVAX dip + fast best 3): [1, 1, 1, 4, 1, 1, 1, 1, 2, 1, 4, 1, 2]; A. Half slot on fast sleeve only ($500): [4, 2, 1, 3]; B. Fast sleeve 60-minute cool-down after a floor fail: [1, 1, 1, 4, 1, 1, 2, 1, 5, 1, 1]; C. Fast sleeve stop -1.0% instead of -1.25%: [1, 4, 2, 1, 2, 1, 5, 1, 1].
- Paycheck details:
  - A. Half slot on fast sleeve only ($500): attempts [1, 2, 3, 4] (streak 4), 2026-01-01..2026-05-10, total won $493.76, paycheck $395.01.
  - A. Half slot on fast sleeve only ($500): attempts [6, 7] (streak 2), 2026-05-31..2026-06-06, total won $246.00, paycheck $196.80.
  - A. Half slot on fast sleeve only ($500): attempts [11, 12, 13] (streak 3), 2026-06-19..2026-09-20, total won $401.27, paycheck $321.02.
  - B. Fast sleeve 60-minute cool-down after a floor fail: attempts [12, 13, 14, 15] (streak 4), 2026-02-16..2026-04-09, total won $499.75, paycheck $399.80.
  - B. Fast sleeve 60-minute cool-down after a floor fail: attempts [25, 26] (streak 2), 2026-06-05..2026-06-05, total won $257.69, paycheck $206.15.
  - B. Fast sleeve 60-minute cool-down after a floor fail: attempts [31, 32, 33, 34, 35] (streak 5), 2026-06-10..2026-08-23, total won $636.05, paycheck $508.84.
  - C. Fast sleeve stop -1.0% instead of -1.25%: attempts [8, 9, 10, 11] (streak 4), 2026-02-06..2026-04-09, total won $514.20, paycheck $411.36.
  - C. Fast sleeve stop -1.0% instead of -1.25%: attempts [13, 14] (streak 2), 2026-04-13..2026-05-10, total won $249.56, paycheck $199.65.
  - C. Fast sleeve stop -1.0% instead of -1.25%: attempts [25, 26] (streak 2), 2026-06-05..2026-06-06, total won $261.44, paycheck $209.15.
  - C. Fast sleeve stop -1.0% instead of -1.25%: attempts [33, 34, 35, 36, 37] (streak 5), 2026-06-10..2026-08-22, total won $633.21, paycheck $506.57.

## 3. Judgment against the mixed control

- **A. Half slot on fast sleeve only ($500) — WORSE.** Fail rate 21.43% vs 55.10% control (-33.67 pp), paychecks 3 vs 4 control (-1), net $852.83 vs $682.12 ($170.71). It cuts the fail rate. It cuts the paycheck count.
- **B. Fast sleeve 60-minute cool-down after a floor fail — WORSE.** Fail rate 52.38% vs 55.10% control (-2.72 pp), paychecks 3 vs 4 control (-1), net $674.79 vs $682.12 ($-7.33). It cuts the fail rate. It cuts the paycheck count.
- **C. Fast sleeve stop -1.0% instead of -1.25% — BETTER.** Fail rate 54.76% vs 55.10% control (-0.34 pp), paychecks 4 vs 4 control (+0), net $866.73 vs $682.12 ($184.61). It cuts the fail rate. It keeps the paycheck count.

- **Single change that matters most: C. Fast sleeve stop -1.0% instead of -1.25%.** It is the best of the three one-at-a-time changes: fail rate 54.76%, paychecks 4 (0.463/month), net $866.73.

## 4. Best mix vs one paycheck a month

- One paycheck a month over the 263-day tape needs **8.64 paychecks** (263 / 30.4375). Best mix is **C. Fast sleeve stop -1.0% instead of -1.25%**: 4 paycheck(s) over 263 days = **0.463/month**.
- It stays **4.64 paychecks short** over the 263 days, or 53.7% below the one-a-month pace. To reach 8.64 paychecks at its current paycheck yield it would need about 91 attempts vs 42 now (2.17x faster attempts), or more passes per streak with the same attempt count.
- Under Anthony's model the best mix still pays 4 paycheck(s): total paychecks $1,326.73, fees $460.00, net $866.73. One paycheck a month is still not reached on this tape.

## 5. Controls and limits

- Tape: 263 days (2026-01-01..2026-09-20), full continuous tape from day 0; one position; no swap; own coin paper spread; no BTC gate for fast rule.
- Mixed rules and tie order unchanged: live AVAX dip (15m drop 2.5%, 0.625% turn up, $0.10 push, wait 90m, goal +12%, stop -2%, hold 90m, cushion slot); fast rule on SUIUSD, ZECUSD, AVAXUSD (+2.5%/24m, $0.10 push, wait 180m, goal +1.50%, stop -1.25%, hold 180m, full $1,000 slot); earliest push takes the slot; exact same-time tie: live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD.
- Variant A (half fast slot): fast orders are $500 always; AVAX dip still uses the cushion slot (full $1,000 above $990, half $500 at $990 or below).
- Variant B (fast cool-down): after any floor fail in the mixed chain, a new fast trade is blocked for 60 minutes from the fail exit time; AVAX dip candidates are never blocked. Fast candidates in the blocked window are skipped.
- Variant C (fast stop -1.0%): fast entries, push, goal +1.50%, hold 180m are unchanged; only fast stop changes from -1.25% to -1.0%. AVAX dip unchanged.
- Money model: contest starts fresh $1,000; pass at +12% ($1,120), floor fail at $970 (-3%, worst open mark and realised close); restart with next trade. Fee $20 only on floor fail. One paycheck per maximal streak of 2+ passes = 80% of total won by that streak, where total won = sum of actual contest balance at pass minus $1,000. Net after fees = total paychecks - $20 x floor fails. Final unfinished tail is an attempt, $0 fee, and ends a streak.
- Verdict rule fixed before results: better = fail rate lower than control AND paychecks not lower than control AND net after fees not lower; worse = fail rate not lower OR paychecks lower; unproven = fail rate lower and paychecks not lower but net lower.
- Control matches 9977395: 49 attempts, 21 passes, 27 floor fails, 1 unfinished, 4 paychecks, $540 fees, net $682.12. The $10,000 tier and all live/books/bot/console/Rainforest/phone systems were not touched.

Files: `sweep_out/sequence_fast_sleeve_fail_cut_rambo.json`, `sequence_fast_sleeve_fail_cut_2026_12_23.py`, this report.
