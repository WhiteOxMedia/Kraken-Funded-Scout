# Corrected contest money model — AVAX dip, fast best 3, and mixed (Rambo)

- Created: 2026-12-23T01:27:15+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched.
- Corrected model: contest starts at $1,000; pass = reach +12% ($1,120), fail = touch the -3% floor ($970); restart at fresh $1,000. Fee is **$20 only on a floor fail**; a passed contest costs **$0** and rolls into the next contest.
- Paycheck: one paycheck for each maximal streak of **2 or more passes in a row**; paycheck = **80% of the total won by that streak**. Total won by the streak = sum of actual contest balance at pass minus $1,000, including exit overshoot above +12%. A 3-pass streak gives one paycheck, not two; a single pass earns no paycheck.
- Versions chained: live AVAX dip (goal 12%, cushion slot) alone; fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD); mixed sleeve (same tie rule as `e364ca9`).

## 1. Chain attempts and pass streaks

| Version | Attempts | Passes | Floor fails | Unfinished | Fail rate | Longest pass streak | Streaks of 2+ | Paychecks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Live AVAX dip alone (goal 12%, cushion slot) | 4 | 3 | 0 | 1 | 0.00% | 3 | 1 | 1 |
| Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD) | 34 | 16 | 17 | 1 | 50.00% | 4 | 3 | 3 |
| Mixed: live AVAX dip + fast best 3 | 49 | 21 | 27 | 1 | 55.10% | 4 | 4 | 4 |

- Fail rate = floor fails / all attempts started. Last column: streak lengths in order: Live AVAX dip alone (goal 12%, cushion slot): [3]; Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD): [4, 1, 1, 1, 1, 3, 3, 1, 1]; Mixed: live AVAX dip + fast best 3: [1, 1, 1, 4, 1, 1, 1, 1, 2, 1, 4, 1, 2].
- Every pass raises the streak; a floor fail ends the streak. The final unfinished tail is not a pass, not a floor fail, and costs $0.

## 2. Money over the 263-day tape

| Version | Paychecks | Total won by paying streaks $ | Total paychecks $ (80%) | Mean paycheck $ | Median paycheck $ | Min $ | Max $ | Fees paid $ | Net after fees $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Live AVAX dip alone (goal 12%, cushion slot) | 1 | $406.88 | $325.50 | $325.50 | $325.50 | $325.50 | $325.50 | $0.00 | $325.50 |
| Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD) | 3 | $1,271.20 | $1,016.96 | $338.99 | $308.39 | $304.89 | $403.68 | $340.00 | $676.96 |
| Mixed: live AVAX dip + fast best 3 | 4 | $1,527.65 | $1,222.12 | $305.53 | $305.48 | $206.15 | $405.01 | $540.00 | $682.12 |

- Fees paid = $20 x floor fails only. Passed contests and the unfinished tail pay $0. Net after fees = total paychecks - fees paid.
- Paycheck details:
  - Live AVAX dip alone (goal 12%, cushion slot): attempts [1, 2, 3] (streak 3), 2026-01-01..2026-09-19, total won $406.88, paycheck $325.50.
  - Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD): attempts [3, 4, 5, 6] (streak 4), 2026-02-05..2026-04-07, total won $504.60, paycheck $403.68.
  - Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD): attempts [22, 23, 24] (streak 3), 2026-06-05..2026-06-07, total won $385.49, paycheck $308.39.
  - Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD): attempts [27, 28, 29] (streak 3), 2026-06-10..2026-08-19, total won $381.11, paycheck $304.89.
  - Mixed: live AVAX dip + fast best 3: attempts [12, 13, 14, 15] (streak 4), 2026-02-14..2026-04-09, total won $506.26, paycheck $405.01.
  - Mixed: live AVAX dip + fast best 3: attempts [33, 34] (streak 2), 2026-06-05..2026-06-05, total won $257.69, paycheck $206.15.
  - Mixed: live AVAX dip + fast best 3: attempts [39, 40, 41, 42] (streak 4), 2026-06-10..2026-08-21, total won $498.69, paycheck $398.95.
  - Mixed: live AVAX dip + fast best 3: attempts [47, 48] (streak 2), 2026-09-03..2026-09-20, total won $265.01, paycheck $212.01.

## 3. Pace and what must change for one paycheck a month

| Version | Passes/month | Attempts/month | Paychecks over 263d | Paychecks/month | Paychecks needed for 1/month | Attempts needed at current paycheck yield | Multiple of current attempts |
|---|---:|---:|---:|---:|---:|---:|---:|
| Live AVAX dip alone (goal 12%, cushion slot) | 0.35 | 0.46 | 1 | 0.116 | 8.64 | 35 | 8.75 |
| Fast rule alone on best 3 (SUIUSD, ZECUSD, AVAXUSD) | 1.85 | 3.93 | 3 | 0.347 | 8.64 | 98 | 2.882 |
| Mixed: live AVAX dip + fast best 3 | 2.43 | 5.67 | 4 | 0.463 | 8.64 | 106 | 2.163 |

- One paycheck a month over the 263-day tape needs **8.64 paychecks** (263 / 30.4375).
- Under this model a longer streak increases the **size** of a paycheck but not the **number** of paychecks: a 3-pass streak still pays once, not twice. The count of paychecks is capped by the number of passes: at most floor(passes / 2) paychecks if every pass sits in a pair.
- **Live AVAX dip: 3 passes, 0 fails, 1 paycheck(s), longest streak 3; even if every pass were paired, 3 passes cap at 1 paycheck(s) vs 8.64 needed.**
- **Fast best 3: 16 passes, 17 fails, 3 paycheck(s), longest streak 4; even if every pass were paired, 16 passes cap at 8 paycheck(s) vs 8.64 needed.**
- **Mixed: 21 passes, 27 fails, 4 paycheck(s), longest streak 4; even if every pass were paired, 21 passes cap at 10 paycheck(s) vs 8.64 needed.**
- **Lower fail rate matters most for the mixed version's paycheck count and money, but faster pass is the hard cap for the other two.** Mixed has 21 passes and 27 floor fails (55.10% fail rate). Only 12 of its 21 passes sit in paying streaks; 9 are single passes that earn no paycheck because a fail breaks the run. Pairing those singletons could add at most 4 paychecks (4 -> up to 8), still short of 9 paychecks over 263 days; the 27 fails also cost $540.00, which is most of why net is $682.12. Faster pass alone at the current yield would need about 106 attempts vs 49 now (2.16x). Best 3 fast has 16 passes (cap 8 < 9), so even perfect pairing cannot reach 9 paychecks without more passes: it needs faster passes plus fewer fails; at the current yield it would need about 98 attempts vs 34 (2.88x). Live AVAX has 0 fails and cannot lower its fail rate; its 3 passes cap at 1 paycheck, so only a much faster pass can raise its count (about 35 attempts vs 4 at current yield, 8.75x).
- **One-line answer:** for mixed, cut the fail rate to stop wasting 9 singleton passes and to cut the $540.00 fee bill; for AVAX and best 3, the faster pass is the hard gate because their pass count cannot fill 9 paychecks even with perfect pairing. Longer streak only makes each paycheck bigger.

## 4. Which version to run by hand each day

- **Mixed (live AVAX dip + fast best 3)** is the only version with a chance at the paycheck target on this tape: 4 paycheck(s), 0.463/month, net $682.12, fees $540.00. It has the most passes (21) and the longest streak (4), but it also has 27 floor fails and a fail rate of 55.10%.
- **Live AVAX dip alone** is the safest: 0 floor fails, $0 fees, 3 passes in one streak, 1 paycheck of $325.50 over 263 days, net $325.50. It is slow (0.116 paychecks/month) but clean.
- **Fast best 3 alone** sits between: 3 paycheck(s), 0.347/month, net $676.96 after $340.00 fees, but 17 floor fails.
- **Plain pick if traded by hand daily: live AVAX dip alone.** It had zero floor fails, paid $0 fees, and made one clean 3-pass paycheck of $325.50. Mixed made only $6.16 more net ($682.12 vs $676.96 for best 3 fast) while paying $540 in fees and failing 27 times; by hand, that is a lot of screens and fee risk for almost no extra net. Fast best 3 has 17 floor fails and $340 fees. If Anthony wants to chase one paycheck a month, mixed is the only version with enough passes, but it is not the hand-trading pick.

## 5. Controls and limits

- Tape: 263 days (2026-01-01..2026-09-20), full continuous trade sequence from day 0; one position, no swap; paper Scout spread cost per coin; no BTC gate for the fast rule.
- Contest chain: start fresh $1,000; pass at +12% ($1,120), fail at floor $970 (-3%, checked on worst open mark and realised close); restart at fresh $1,000 with the next trade. Every started attempt counts; the final unfinished tail is counted as an attempt, not a pass and not a floor fail.
- Fee: $20 only on a floor fail. Passed contests cost $0. A final unfinished tail costs $0.
- Paycheck definition used here: one paycheck per maximal run (streak) of 2 or more passes in a row. A single pass followed by a fail is a streak of 1 and earns no paycheck. A streak of 3 earns one paycheck, not two.
- Total won by a streak: sum of (actual contest balance at pass - $1,000) for the passed contests in that streak; this includes any exit-trade overshoot above the $1,120 target. Paycheck = 80% of that total. Fees paid and unpaid single-pass gains are not included in a paycheck.
- Net after fees over the tape = sum of all paychecks - $20 x floor fails. It does not add gains from single-pass streaks or gains above the 80% share, because the model says he is paid 80% only through a qualifying streak paycheck.
- Same rules and ties as e364ca9: live AVAX dip with cushion slot (full $1,000 above $990, half $500 at $990 or below); fast rule on SUIUSD, ZECUSD, AVAXUSD with full $1,000 slot, +2.5% move over 24 minutes, $0.10 push, goal +1.50%, stop -1.25%, hold 180m; mixed earliest push takes the slot, exact same-time tie: live AVAX dip first, then SUIUSD, ZECUSD, AVAXUSD. Exact same-timestamp tie pairs on the full tape: 0.
- The $10,000 tier was not touched. No live rule, book, bot, console, Rainforest job, or phone push was changed.

Files: `sweep_out/sequence_fast_sleeve_paycheck_model_rambo.json`, `sequence_fast_sleeve_paycheck_model_2026_12_23.py`, this report.
