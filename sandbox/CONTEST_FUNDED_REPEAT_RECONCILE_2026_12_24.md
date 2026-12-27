# Reconciliation of the two funded-stage runs — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. No live rule, config, scanner, cache, DB, racer or push was changed.

## Short answer

- Run 2 did not use the same account start set as run 1. Run 1 started 88 fresh funded accounts per tier on the fixed 5-day grid inside each tape half. Run 2 started fresh funded accounts only at actual tier contest-pass minutes (29 / 25 / 33 / 23 passes per tier). Passes are often late in the tape, so many run 2 accounts had little tape left.
- Run 2 also averaged paychecks over all funded accounts, which put still-open accounts into the mean as zero paychecks. That made the mean look smaller. The report below shows finished and unfinished accounts separately.
- Both scripts start the funded account at fresh principal. Neither starts at the contest pass balance.
- On run 1's exact 88-start grid, the repeat rule reaches at least one paycheck on the same 16 (100%) / 20 (50%) accounts as run 1. Run 1 stopped each account at the first target; run 2 continues after each paycheck. So run 1 cannot count repeat paychecks, and run 2 cannot be compared to run 1 because of its different start set and zero-filled open accounts.

## 1. Run 2 original: resolved and still open counts

A funded account is **resolved** when it hits the 3% loss line. **Still open** means the tape ended before it hit the line. Some still-open accounts had already taken paychecks; those paychecks are real and are shown separately.

| Slice | Tier | Funded accounts | Resolved at loss line | Still open at tape end | Open with >=1 paycheck | Open with 0 paychecks | Resolved with >=1 paycheck |
|---|---:|---:|---:|---:|---:|---:|---:|
| 50% | $1,000.00 | 29 | 19 | 10 | 0 | 10 | 0 |
| 50% | $10,000.00 | 25 | 17 | 8 | 1 | 7 | 0 |
| 50% | $25,000.00 | 33 | 23 | 10 | 1 | 9 | 0 |
| 50% | $100,000.00 | 23 | 20 | 3 | 0 | 3 | 0 |
| 100% | $1,000.00 | 29 | 25 | 4 | 3 | 1 | 1 |
| 100% | $10,000.00 | 25 | 23 | 2 | 2 | 0 | 0 |
| 100% | $25,000.00 | 33 | 29 | 4 | 2 | 2 | 2 |
| 100% | $100,000.00 | 23 | 21 | 2 | 0 | 2 | 0 |

## 2. Fresh principal or contest pass balance?

| Script | Start balance | Line numbers | Meaning |
|---|---|---|---|
| Run 1: `contest_funded_stage_2026_12_24.py` | Fresh principal `PRINCIPAL` | `simulate_account`, line 158: `bal = PRINCIPAL`; called on the 5-day grid at lines 253-258 | Fresh funded account starts at $1,000 on each 5-day grid minute. |
| Run 2: `contest_funded_repeat_2026_12_24.py` | Fresh principal `P` | `simulate_repeat_account`, line 147: `bal = P`; called with actual contest pass rows at lines 212-214 | Funded account starts at fresh tier principal at the contest pass minute. The contest pass balance is not carried over. |

Both scripts discard the contest-stage balance and start the funded account at fresh principal, as Anthony's rule requires. The run difference is the start minute and the account count, not the starting balance.

## 3. Repeat rule on run 1's exact 88-account start set

Start set validated against run 1 JSON: 88 starts per tier per slice (A H1 36, A H2 36, B H1 8, B H2 8), fresh principal at each start minute. Finished = hit the 3% loss line. Unfinished = still open when the tape ended. The unfinished table is a separate row and is not mixed into the finished mean. `Open profit` = current balance minus principal.

### 50% slice

| Tier | Accounts started | Ever paid >=1 | Finished at line | Finished mean / median / best paychecks | Finished paid >=1/2/3 | Unfinished at end | Unfinished mean / median / best paychecks so far | Unfinished paid >=1/2/3 | Unfinished open profit mean / median |
|---|---:|---:|---:|---|---:|---:|---|---:|---|
| $1,000.00 | 88 | 20 (22.7%) | 43 | 0.07 / 0.0 / 1 | 3/0/0 | 45 | 0.511 / 0.0 / 2 | 17/6/0 | $118.77 / $122.31 |
| $10,000.00 | 88 | 20 (22.7%) | 43 | 0.07 / 0.0 / 1 | 3/0/0 | 45 | 0.511 / 0.0 / 2 | 17/6/0 | $1,187.71 / $1,223.13 |
| $25,000.00 | 88 | 20 (22.7%) | 43 | 0.07 / 0.0 / 1 | 3/0/0 | 45 | 0.511 / 0.0 / 2 | 17/6/0 | $2,969.28 / $3,057.84 |
| $100,000.00 | 88 | 20 (22.7%) | 43 | 0.07 / 0.0 / 1 | 3/0/0 | 45 | 0.511 / 0.0 / 2 | 17/6/0 | $11,877.10 / $12,231.34 |

Validation: `Ever paid >=1` matches run 1's first-target count exactly: 50% slice = 20/88, 100% slice = 16/88. This confirms the repeat rule uses the same trades and same starts as run 1.

Unfinished detail (50% slice): 45 open accounts, 17 paid at least once, 23 total paychecks so far, mean over all open accounts 0.511, mean over open paying accounts 1.353, best 2. The 28 open accounts with 0 paychecks so far are still open, not finished zero-paycheck accounts.

### 100% slice

| Tier | Accounts started | Ever paid >=1 | Finished at line | Finished mean / median / best paychecks | Finished paid >=1/2/3 | Unfinished at end | Unfinished mean / median / best paychecks so far | Unfinished paid >=1/2/3 | Unfinished open profit mean / median |
|---|---:|---:|---:|---|---:|---:|---|---:|---|
| $1,000.00 | 88 | 16 (18.2%) | 72 | 0.264 / 0.0 / 3 | 9/7/3 | 16 | 1.0 / 0.0 / 4 | 7/6/2 | $121.67 / $123.10 |
| $10,000.00 | 88 | 16 (18.2%) | 72 | 0.264 / 0.0 / 3 | 9/7/3 | 16 | 1.0 / 0.0 / 4 | 7/6/2 | $1,216.68 / $1,231.03 |
| $25,000.00 | 88 | 16 (18.2%) | 72 | 0.264 / 0.0 / 3 | 9/7/3 | 16 | 1.0 / 0.0 / 4 | 7/6/2 | $3,041.69 / $3,077.57 |
| $100,000.00 | 88 | 16 (18.2%) | 72 | 0.264 / 0.0 / 3 | 9/7/3 | 16 | 1.0 / 0.0 / 4 | 7/6/2 | $12,166.75 / $12,310.26 |

Validation: `Ever paid >=1` matches run 1's first-target count exactly: 50% slice = 20/88, 100% slice = 16/88. This confirms the repeat rule uses the same trades and same starts as run 1.

Unfinished detail (100% slice): 16 open accounts, 7 paid at least once, 16 total paychecks so far, mean over all open accounts 1.0, mean over open paying accounts 2.286, best 4. The 9 open accounts with 0 paychecks so far are still open, not finished zero-paycheck accounts.

## 4. Expected net paycheck per contest attempt: $1,000 and $10,000 tiers

Formula used for each row: `expected net per contest attempt = tier pass rate × expected net value per funded account − expected contest fee per attempt`. Use the old fee convention: fee is paid only on a lost contest before a pass, so expected fee per attempt = `(1 - pass rate) × fee`. Pass rate is from the rank 1 tier contest test: $1,000 = 29/88 (32.95%), $10,000 = 25/88 (28.41%).

Two treatments for unfinished accounts:

- **Excluded**: expected net value per funded account = mean net paycheck cash among finished accounts only (accounts that hit the loss line).
- **Counted at current open profit**: every funded account gets net paycheck cash received so far; each unfinished account also gets its current open profit (current balance minus principal). This table uses raw open profit. The report JSON also gives the stricter version that multiplies positive open profit by the 80% player share.

| Tier | Slice | Finished mean net cash | Mean mark with open profit | Excluded | Counted at open profit | Excluded, fee upfront | Counted at open profit, fee upfront |
|---|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 50% | $6.70 | $89.10 | $-11.20 | $15.95 | $-17.79 | $9.36 |
| $1,000.00 | 100% | $25.33 | $60.30 | $-5.06 | $6.46 | $-11.65 | $-0.13 |
| $10,000.00 | 50% | $66.98 | $890.99 | $-45.40 | $188.69 | $-70.97 | $163.12 |
| $10,000.00 | 100% | $253.33 | $603.03 | $7.54 | $106.88 | $-18.03 | $81.32 |

## Plain conclusion

- Run 2 was wrong for the repeat-paycheck comparison because it changed the account start set from run 1's 88 fixed 5-day starts to 29/25/33/23 actual contest-pass starts, and it averaged still-open accounts into the mean as zero paychecks. Run 1 was not wrong for its own first-paycheck test, but it stopped every account at the first target and could not count repeat paychecks.
- 50% slice, old fee convention: $1,000 tier is $-11.20 with unfinished excluded and $15.95 with unfinished counted at raw open profit ($12.00 at 80% player share); $10,000 tier is $-45.40 excluded and $188.69 counted at raw open profit ($154.64 at 80% player share).
- 100% slice, old fee convention: $1,000 tier is $-5.06 with unfinished excluded and $6.46 with unfinished counted at raw open profit ($5.01 at 80% player share); $10,000 tier is $7.54 excluded and $106.88 counted at raw open profit ($94.35 at 80% player share).
- With the fee charged on every attempt, the $1,000 tier at 100% counted at raw open profit falls to $-0.13; the other counted-at-open-profit cases stay positive.
- So Run 2 was wrong for this comparison; Run 1 was right for first paychecks but stopped at the first target and cannot count repeat paychecks.

## Files

- `contest_funded_repeat_reconcile_2026_12_24.json` — full JSON.
- `CONTEST_FUNDED_REPEAT_RECONCILE_2026_12_24.md` — this report.
- `contest_funded_repeat_reconcile_2026_12_24.py` — script.

