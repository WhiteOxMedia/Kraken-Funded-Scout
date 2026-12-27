# Contest money model — +2.00% / -1.50% / 180m tier test (2026-12-24)

Paper test only. Read-only on all live bot, Scout, contest, book and cache files. No live rule, fee, book, scanner, cache, DB or push was changed.

## Inputs and model

- Inputs: the existing `CONTEST_TIER_TEST_2026_12_24.md` / `contest_tier_test_2026_12_24.json` numbers on the same tape (newest minute 2026-12-24 18:49 UTC). Rule: +2.50% / 24m entry; goal +2.00%, stop -1.50%, hold 180m; 0.08% round-trip contest cost.
- Fee is paid only when a contest is lost and restarted; a passed contest rolls on with no fee. The first contest is treated as already running, so fees paid to get one pass = expected losses before the first pass x fee.
- A pass gives a fresh funded account at principal; loss line is 3% under principal; target is +24% of principal. At target he withdraws 12% of principal as a paycheck and keeps 12% as cushion; he keeps 80% of the paycheck (9.6% of principal).
- Funded stage uses the same fixed slot size and depth cap as the tier test, keeps profits in the account until target, and starts at the actual pass minute of each contest on the same tape. Funded outcomes are shown for information; the break-even survival rate is the required share of funded accounts that must reach +24% before the 3% line.

## Tape A — whole-year 13 coins

515210 minutes (357.7847 days), 2026-01-01 00:00 -> 2026-12-24 18:49 UTC. Trades: 16859 candidate trades before slot allocation.

| Tier | Pass rate | Median days to pass | Contests for 1 pass | Fees to 1 pass | Paycheck after 80% | Net per pass | Water | Break-even funded survival |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| $1,000 · 1 slot all-in ($1,000) | 29.17% | 9.77 | 3.429 | $48.57 | $96.00 | $47.43 | above | 50.60% |
| $10,000 · 1 slot all-in ($10,000) | 33.33% | 10.61 | 3.0 | $180.00 | $960.00 | $780.00 | above | 18.75% |
| $10,000 · 2 slots x $5,000 | 29.17% | 8.8 | 3.429 | $218.57 | $960.00 | $741.43 | above | 22.77% |
| $25,000 · 1 slot all-in ($25,000) | 34.72% | 10.88 | 2.88 | $470.00 | $2,400.00 | $1,930.00 | above | 19.58% |
| $100,000 · 1 slot all-in ($100,000) | 15.28% | 49.98 | 6.545 | $5,545.45 | $9,600.00 | $4,054.55 | above | 57.77% |

| Tier | Funded accounts | Paychecks | Tape funded survival | Break-even survival | Expected net per funded account at tape survival | Median days funded before 3% line | Days to pass + funded days to paycheck |
|---|---:|---:|---:|---:|---:|---:|---|
| $1,000 · 1 slot all-in ($1,000) | 21 | 0 | 0.00% | 50.60% | -$48.57 | 2.14 | not reached on tape |
| $10,000 · 1 slot all-in ($10,000) | 24 | 0 | 0.00% | 18.75% | -$180.00 | 4.73 | not reached on tape |
| $10,000 · 2 slots x $5,000 | 21 | 0 | 0.00% | 22.77% | -$218.57 | 0.8 | not reached on tape |
| $25,000 · 1 slot all-in ($25,000) | 25 | 0 | 0.00% | 19.58% | -$470.00 | 0.55 | not reached on tape |
| $100,000 · 1 slot all-in ($100,000) | 11 | 0 | 0.00% | 57.77% | -$5,545.45 | 11.12 | not reached on tape |

- **$1,000 · 1 slot all-in ($1,000)**: On Tape A: does not pay at the numbers we have: net before funded failure is $47.43 per pass, but tape funded survival is 0.00% versus 50.60% needed to break even. No funded account reached +24% on this tape (median funded-stage life 2.14 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$10,000 · 1 slot all-in ($10,000)**: On Tape A: does not pay at the numbers we have: net before funded failure is $780.00 per pass, but tape funded survival is 0.00% versus 18.75% needed to break even. No funded account reached +24% on this tape (median funded-stage life 4.73 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$10,000 · 2 slots x $5,000**: On Tape A: does not pay at the numbers we have: net before funded failure is $741.43 per pass, but tape funded survival is 0.00% versus 22.77% needed to break even. No funded account reached +24% on this tape (median funded-stage life 0.8 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$25,000 · 1 slot all-in ($25,000)**: On Tape A: does not pay at the numbers we have: net before funded failure is $1,930.00 per pass, but tape funded survival is 0.00% versus 19.58% needed to break even. No funded account reached +24% on this tape (median funded-stage life 0.55 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$100,000 · 1 slot all-in ($100,000)**: On Tape A: does not pay at the numbers we have: net before funded failure is $4,054.55 per pass, but tape funded survival is 0.00% versus 57.77% needed to break even. No funded account reached +24% on this tape (median funded-stage life 11.12 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.

## Tape B — newest 15-coin tape

104810 minutes (72.7847 days), 2026-10-13 00:00 -> 2026-12-24 18:49 UTC. Trades: 6123 candidate trades before slot allocation.

| Tier | Pass rate | Median days to pass | Contests for 1 pass | Fees to 1 pass | Paycheck after 80% | Net per pass | Water | Break-even funded survival |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| $1,000 · 1 slot all-in ($1,000) | 20.00% | 6.69 | 5.0 | $80.00 | $96.00 | $16.00 | above | 83.33% |
| $10,000 · 1 slot all-in ($10,000) | 33.33% | 10.86 | 3.0 | $180.00 | $960.00 | $780.00 | above | 18.75% |
| $10,000 · 2 slots x $5,000 | 20.00% | 7.43 | 5.0 | $360.00 | $960.00 | $600.00 | above | 37.50% |
| $25,000 · 1 slot all-in ($25,000) | 20.00% | 6.79 | 5.0 | $1,000.00 | $2,400.00 | $1,400.00 | above | 41.67% |
| $100,000 · 1 slot all-in ($100,000) | 0.00% | - | - | - | $9,600.00 | - | no pass | - |

| Tier | Funded accounts | Paychecks | Tape funded survival | Break-even survival | Expected net per funded account at tape survival | Median days funded before 3% line | Days to pass + funded days to paycheck |
|---|---:|---:|---:|---:|---:|---:|---|
| $1,000 · 1 slot all-in ($1,000) | 3 | 0 | 0.00% | 83.33% | -$80.00 | 0.68 | not reached on tape |
| $10,000 · 1 slot all-in ($10,000) | 5 | 0 | 0.00% | 18.75% | -$180.00 | 0.19 | not reached on tape |
| $10,000 · 2 slots x $5,000 | 3 | 0 | 0.00% | 37.50% | -$360.00 | 0.41 | not reached on tape |
| $25,000 · 1 slot all-in ($25,000) | 3 | 0 | 0.00% | 41.67% | -$1,000.00 | 0.32 | not reached on tape |
| $100,000 · 1 slot all-in ($100,000) | 0 | 0 | - | - | - | - | no funded account |

- **$1,000 · 1 slot all-in ($1,000)**: On Tape B: does not pay at the numbers we have: net before funded failure is $16.00 per pass, but tape funded survival is 0.00% versus 83.33% needed to break even. No funded account reached +24% on this tape (median funded-stage life 0.68 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$10,000 · 1 slot all-in ($10,000)**: On Tape B: does not pay at the numbers we have: net before funded failure is $780.00 per pass, but tape funded survival is 0.00% versus 18.75% needed to break even. No funded account reached +24% on this tape (median funded-stage life 0.19 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$10,000 · 2 slots x $5,000**: On Tape B: does not pay at the numbers we have: net before funded failure is $600.00 per pass, but tape funded survival is 0.00% versus 37.50% needed to break even. No funded account reached +24% on this tape (median funded-stage life 0.41 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$25,000 · 1 slot all-in ($25,000)**: On Tape B: does not pay at the numbers we have: net before funded failure is $1,400.00 per pass, but tape funded survival is 0.00% versus 41.67% needed to break even. No funded account reached +24% on this tape (median funded-stage life 0.32 days before the 3% line), so the first paycheck is not reached; funded survival rate moves the answer most.
- **$100,000 · 1 slot all-in ($100,000)**: On Tape B: does not pay, because 0 of 15 contests passed (pass rate 0.00%), so there is no funded account; pass rate moves the answer most.

## Plain lines per tier

- $1,000: above water before funded failure on both tapes ($47.43 whole-year, $16.00 newest), but it needs 50.60% and 83.33% funded survival and the tape gave 0%; it does not pay, and funded survival rate moves the answer most.
- $10,000: above water before funded failure on both tapes (one-slot $780.00 on both; two-slot $741.43 whole-year, $600.00 newest), but it needs 18.75% one-slot and 22.77%/37.50% two-slot funded survival and the tape gave 0%; neither layout pays, and funded survival rate moves the answer most.
- $25,000: above water before funded failure on both tapes ($1,930.00 whole-year, $1,400.00 newest), but it needs 19.58% and 41.67% funded survival and the tape gave 0%; it does not pay, and funded survival rate moves the answer most.
- $100,000: above water before funded failure on the whole year ($4,054.55 per pass), but it needs 57.77% funded survival and the tape gave 0%; the newest tape had 0/15 passes, so it does not pay, and funded survival rate moves the answer most (the newest tape first needs a pass).

## Notes

- `Net per pass` uses the full paycheck after the 80% share and the expected fees to get one pass. It assumes the funded account pays; the funded-stage table shows what the same tape actually did after each pass.
- Across both tapes, 116 funded accounts started at actual contest pass minutes; 0 reached +24% before the 3% line. The funded stage therefore gives no first paycheck on this tape.
- The funded loss line is checked on closed balance and on the worst open mark inside each trade, the same honest engine as the tier test; with fixed notional all-in, two -1.50% stops can reach the -3% line.
- `Break-even funded survival` = fees paid to get one pass / (12% paycheck x 80% share). It is the share of funded accounts that must reach +24% before the 3% line for the expected paycheck to cover contest fees.
- Tape A has 72 contest starts; Tape B has 15. Funded survival on Tape B uses only the contests that passed there (0 to 5 accounts), so its percentage is very noisy.
- If the first contest also charges the fee, add one fee per pass to the fees column; the break-even survival rises by that amount divided by the paycheck.

Files: `contest_money_model_2026_12_24.py`, `contest_money_model_2026_12_24.json`, `CONTEST_MONEY_MODEL_2026_12_24.md`.
