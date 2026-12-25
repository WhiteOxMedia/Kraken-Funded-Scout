# Repeat-paycheck funded test of the rank 1 live rule — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. No live rule, config, fee, scanner, cache, DB, racer or push was changed.

## Rule and repeat-paycheck shape

- Rule: exact live rule — momentum >= 2.601% over 24m; price above 1h average; 5m trend down; spread <= 2.50%; all hours UTC; cooldown 14m; stop -2.671%; hold 1127m; goal +3.022%; 0.08% round-trip cost; one position; entry at signal close.
- Funded account: starts fresh at tier principal ($1k, $10k, $25k, $100k); loss line fixed at 3% under principal ($0.97 * principal) for the whole life; each time balance reaches principal + 24% ($1.24 * principal), take a gross paycheck of 12% of principal, deduct it from the account, and aim at $1.24 * principal again. Player keeps 80% of each paycheck. Counting stops at the loss line.
- Funded position size = slice of current balance per trade: 50% or 100%. No depth cap is applied in this funded slice stage.
- Contest stage: same tier test — 88 starts per tier (every 5th day inside each tape half), pass at +12% of tier start before -3% loss line, contest size = min(tier start, measured 5-minute depth). Each pass starts a fresh funded account at its actual pass minute on the same tape.
- Fees: $20 / $1,000, $90 / $10,000, $250 / $25,000, $1,000 / $100,000. Fee is paid only on a lost contest before a pass; fee paid per pass = ((1 - pass rate) / pass rate) * fee. The first contest is treated as already running.
- Data: newest settled minute 2026-12-24 22:16 UTC. Tape A = 13-coin whole-year tape; Tape B = newest 15-coin tape; both split into H1/H2 halves.

## Validation

- Exact live rule trade counts match the rank 1 search: A H1 218, A H2 201, B H1 43, B H2 66 trades.
- Contest pass counts match the rank 1 tier test: $1,000 29/88 (33.0%), $10,000 25/88 (28.4%), $25,000 33/88 (37.5%), $100,000 23/88 (26.1%).

## How to read the dollar lines

- `Net paycheck per funded account` = mean paychecks per funded account x net paycheck after the 80% share. Contest fees are not subtracted from this line.
- `Fee per attempt` = tier challenge fee. `Expected fee per attempt` = lost-attempt share (1 - pass rate) x fee. `Fee paid per pass (losses only)` = ((1 - pass rate) / pass rate) x fee (old money-model convention: first contest already running). `Fee paid per pass (every attempt)` = fee / pass rate.
- `Expected net per contest attempt` = pass rate x net paycheck per funded account - (1 - pass rate) x fee. The stricter all-attempt case is also shown.
- `Above water` means expected net per contest attempt is positive. The report also shows the stricter case where the fee is paid on every attempt including a pass.

## 50% slice

### 1. Contest stage and fees

| Tier | Contests started | Passes | Pass rate | Contests per pass | Fee per attempt | Expected fee per attempt | Fee paid per pass (losses only) | Fee paid per pass (every attempt) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 88 | 29 | 33.0% | 3.03 | $20.00 | $13.41 | $40.69 | $60.69 |
| $10,000.00 | 88 | 25 | 28.4% | 3.52 | $90.00 | $64.43 | $226.80 | $316.80 |
| $25,000.00 | 88 | 33 | 37.5% | 2.67 | $250.00 | $156.25 | $416.67 | $666.67 |
| $100,000.00 | 88 | 23 | 26.1% | 3.83 | $1,000.00 | $738.64 | $2,826.09 | $3,826.09 |

### 2. Paychecks per funded account

| Tier | Funded accounts | Mean | Median | Best | Paid >=1 | Paid >=2 | Paid >=3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 29 | 0.000 | 0.000 | 0 | 0 | 0 | 0 |
| $10,000.00 | 25 | 0.040 | 0.000 | 1 | 1 | 0 | 0 |
| $25,000.00 | 33 | 0.030 | 0.000 | 1 | 1 | 0 | 0 |
| $100,000.00 | 23 | 0.000 | 0.000 | 0 | 0 | 0 | 0 |

### 3. Dollars per tier

| Tier | Net paycheck each | Net paycheck per funded account | Fee paid per pass | Net per funded account after fees | Expected net per contest attempt | Net per attempt if fee upfront | Above water (fee on loss) | Above water (fee upfront) |
|---|---:|---:|---:|---:|---:|---:|---|---|
| $1,000.00 | $96.00 | $0.00 | $40.69 | $-40.69 | $-13.41 | $-20.00 | NO | NO |
| $10,000.00 | $960.00 | $38.40 | $226.80 | $-188.40 | $-53.52 | $-79.09 | NO | NO |
| $25,000.00 | $2,400.00 | $72.73 | $416.67 | $-343.94 | $-128.98 | $-222.73 | NO | NO |
| $100,000.00 | $9,600.00 | $0.00 | $2,826.09 | $-2,826.09 | $-738.64 | $-1,000.00 | NO | NO |

### 4. Days from first contest attempt

| Tier | Accounts with a paycheck | Median days to first paycheck | Median days to last counted paycheck |
|---|---:|---:|---:|
| $1,000.00 | 0 | - | - |
| $10,000.00 | 1 | 157.62 | 157.62 |
| $25,000.00 | 1 | 157.62 | 157.62 |
| $100,000.00 | 0 | - | - |

## 100% slice

### 1. Contest stage and fees

| Tier | Contests started | Passes | Pass rate | Contests per pass | Fee per attempt | Expected fee per attempt | Fee paid per pass (losses only) | Fee paid per pass (every attempt) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 88 | 29 | 33.0% | 3.03 | $20.00 | $13.41 | $40.69 | $60.69 |
| $10,000.00 | 88 | 25 | 28.4% | 3.52 | $90.00 | $64.43 | $226.80 | $316.80 |
| $25,000.00 | 88 | 33 | 37.5% | 2.67 | $250.00 | $156.25 | $416.67 | $666.67 |
| $100,000.00 | 88 | 23 | 26.1% | 3.83 | $1,000.00 | $738.64 | $2,826.09 | $3,826.09 |

### 2. Paychecks per funded account

| Tier | Funded accounts | Mean | Median | Best | Paid >=1 | Paid >=2 | Paid >=3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| $1,000.00 | 29 | 0.172 | 0.000 | 2 | 4 | 1 | 0 |
| $10,000.00 | 25 | 0.080 | 0.000 | 1 | 2 | 0 | 0 |
| $25,000.00 | 33 | 0.121 | 0.000 | 1 | 4 | 0 | 0 |
| $100,000.00 | 23 | 0.000 | 0.000 | 0 | 0 | 0 | 0 |

### 3. Dollars per tier

| Tier | Net paycheck each | Net paycheck per funded account | Fee paid per pass | Net per funded account after fees | Expected net per contest attempt | Net per attempt if fee upfront | Above water (fee on loss) | Above water (fee upfront) |
|---|---:|---:|---:|---:|---:|---:|---|---|
| $1,000.00 | $96.00 | $16.55 | $40.69 | $-24.14 | $-7.95 | $-14.55 | NO | NO |
| $10,000.00 | $960.00 | $76.80 | $226.80 | $-150.00 | $-42.61 | $-68.18 | NO | NO |
| $25,000.00 | $2,400.00 | $290.91 | $416.67 | $-125.76 | $-47.16 | $-140.91 | NO | NO |
| $100,000.00 | $9,600.00 | $0.00 | $2,826.09 | $-2,826.09 | $-738.64 | $-1,000.00 | NO | NO |

### 4. Days from first contest attempt

| Tier | Accounts with a paycheck | Median days to first paycheck | Median days to last counted paycheck |
|---|---:|---:|---:|
| $1,000.00 | 4 | 25.69 | 28.21 |
| $10,000.00 | 2 | 25.69 | 25.69 |
| $25,000.00 | 4 | 73.38 | 73.38 |
| $100,000.00 | 0 | - | - |

## Plain verdict

- 50% slice: above water by expected net per contest attempt: none; not above water: $1,000.00, $10,000.00, $25,000.00, $100,000.00. With the fee charged on every attempt: none. Closest case: $1,000.00 tier, net paycheck $0.00 per funded account vs $40.69 fee paid per pass, expected net $-13.41 per contest attempt.
- 100% slice: above water by expected net per contest attempt: none; not above water: $1,000.00, $10,000.00, $25,000.00, $100,000.00. With the fee charged on every attempt: none. Closest case: $1,000.00 tier, net paycheck $16.55 per funded account vs $40.69 fee paid per pass, expected net $-7.95 per contest attempt.
- Plain verdict: at no tier and at neither slice do repeat paychecks beat the fees. Closest is $1,000.00 at the 100% slice, still negative by $7.95 per contest attempt.

## Files

- `contest_funded_repeat_2026_12_24.json` — full JSON.
- `CONTEST_FUNDED_REPEAT_2026_12_24.md` — this report.
- `contest_funded_repeat_2026_12_24.py` — script.

