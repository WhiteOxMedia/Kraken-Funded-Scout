# AVAX live rule as a chain of contest attempts — $1,000 and $10,000 (Rambo)

- Created: 2026-12-23T01:13:03+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- Live rule: frozen entry (15m drop 2.5%, 0.625% turn up, push 0.01% of order, wait cap 90m); goal +12%, stop -2%, hold 90m; cushion full slot while balance > 99% of stake, half slot at 99% or below. One position, no swap. Contest path: start at stake, target +12%, floor -3% (floor checked on worst open mark and realised close); pass = target before floor.
- Attempt chain: start each attempt at fresh stake; take the next chronological trades until target or floor; then restart at fresh stake with the next trade. Every attempt counts. Tape: 263 days (2026-01-01..2026-09-20).
- $10,000 tier: same percentage rule scaled 10x: full $10,000, half $5,000, cushion line $9,900, target $11,200, floor $9,700, watch push $1.00 on $10,000 row; depth fill from AVAXUSD_V on entry and exit bars. Fee $90 per attempt. $1,000 tier: full $1,000, half $500, line $990, target $1,120, floor $970, plain fill, fee $20 per attempt.
- Payout side: no 10% payout rule/config is on this tape or in this repository; break-even line is not available here, so only passes per month are reported.

## 1. Attempt chain summary

| Tier | Attempts run | Passes | Fail rate | Pass share | Fee per pass | Fee total | Days tape | Passes/month | Floor fails | Unfinished tail | Valid chronological trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 tier | 4 | 3 | 25.00% | 75.00% | $26.67 | $80.00 | 263 | 0.35 | 0 | 1 | 39 |
| $10,000 tier | 4 | 3 | 25.00% | 75.00% | $120.00 | $360.00 | 263 | 0.35 | 0 | 1 | 39 |

- $1,000 tier fee per pass = attempts x $20 / passes. $10,000 tier fee per pass = attempts x $90 / passes. Days per month = 30.4375; passes/month = passes x 30.4375 / 263.
- Every attempt started is counted, including the last unfinished tail that reached tape end: 4 attempts = 3 passes + 1 unfinished tail; 0 floor fails. Without the unfinished tail it would be 3/3 completed passes and $20/pass at $1k, but the task says every attempt counts, so the table uses 4 attempts.

## 2. Attempts detail

### $1,000 tier

| Attempt | Start | End | Days | Outcome | Trades | Net $ | Worst balance $ | Fee $ |
|---:|---|---|---:|---|---:|---:|---:|---:|
| 1 | 2026-01-01 | 2026-02-06 | 36.08 | PASS | 15 | $138.78 | $997.25 | $20.00 |
| 2 | 2026-02-06 | 2026-06-06 | 120.18 | PASS | 11 | $145.49 | $981.05 | $20.00 |
| 3 | 2026-06-06 | 2026-09-19 | 105.33 | PASS | 11 | $122.61 | $982.57 | $20.00 |
| 4 | 2026-09-19 | 2026-09-20 | 1.41 | FAIL_no_target | 2 | $39.05 | $996.35 | $20.00 |


### $10,000 tier

| Attempt | Start | End | Days | Outcome | Trades | Net $ | Worst balance $ | Fee $ |
|---:|---|---|---:|---|---:|---:|---:|---:|
| 1 | 2026-01-01 | 2026-02-06 | 36.08 | PASS | 15 | $1,244.37 | $9,950.96 | $90.00 |
| 2 | 2026-02-06 | 2026-06-06 | 120.18 | PASS | 11 | $1,343.30 | $9,796.28 | $90.00 |
| 3 | 2026-06-06 | 2026-09-20 | 106.33 | PASS | 12 | $1,639.95 | $9,814.88 | $90.00 |
| 4 | 2026-09-20 | 2026-09-20 | 0.41 | FAIL_no_target | 1 | $-84.79 | $9,870.05 | $90.00 |

- Depth use across 39 attempt trades: entry excess over bar volume on 25 trades, exit excess on 33; median entry excess 40.75%, median exit excess 97.51%; mean depth drag -0.0811% per trade, worst drag -0.5155%.

## 3. Thin tape call at $10,000

- **The tape is too thin at $10,000 to trust the fee-per-pass number.** It has only 4 attempts (3 passes, 1 unfinished tail, 0 floor fails) and 39 chronological trades. Depth fill hit the bar volume limit on 25/39 entry bars and 33/39 exit bars; median exit excess 97.51%, mean depth drag -0.0811% per trade, worst -0.5155%. Treat the $120 fee per pass as a rough paper mark, not a reliable rate.

## 4. One extra pass per month

- $1,000 tier pace is 3 pass(es) over 263 days = 0.35 passes/month. One extra pass a month means about 1.35 passes/month, or about 12 passes in 263 days vs 3 now. The binding need is a **faster pass or a bigger step size**, not a lower fail rate: there are 0 floor fails and only 1 unfinished tail, and even a 100% pass rate on 4 attempts would give only 4 passes over 263 days (0.46/month). The chain needs more attempts in the tape, or each attempt must reach +12% in fewer trades/days. The tape has only 39 chronological trades, so this is a paper target, not a live promise.

## 5. Controls and limits

- AVAXUSD only; real watch-row path; own spread 0.0348%; one position; no swap; all 263 tape days (2026-01-01..2026-09-20).
- Live rule: frozen entry (15m drop 2.5%, pullback 0.625%, push 0.01% of order, wait cap 90m); goal +12%, stop -2%, hold 90m; cushion full slot while balance > 99% of stake, half slot at 99% or below.
- $1,000 tier: full $1,000, half $500, cushion line $990, target $1,120, floor $970, plain fill, fee $20 per attempt.
- $10,000 tier: same percentage rule scaled 10x: full $10,000, half $5,000, cushion line $9,900, target $11,200, floor $9,700, watch push $1.00 on $10,000 row; depth fill from AVAXUSD_V (entry excess at bar high, exit excess at bar low); fee $90 per attempt.
- Attempt chain: start each attempt at fresh stake; take the next chronological trades until target or floor; on pass or floor, restart at fresh stake with the next trade. Every attempt started counts, including a final attempt that reaches tape end.
- Payout side: no 10% payout rule/config is present on this tape or in this repository; break-even line is not computed. Passes per month are reported only.

Files: `sweep_out/sequence_avaxdip_attempt_chain_rambo.json`, `sequence_avaxdip_attempt_chain_2026_12_23.py`, this report.
