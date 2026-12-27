# Monte Carlo funded-stage test of the rank 1 live rule — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache, DB, racer and push files. No live state was changed.

## Method

- Rule: exact live rule — momentum >= 2.601% over 24m; price above 1h average; 5m trend down; spread <= 2.50%; all hours UTC; cooldown 14m; goal +3.022%; stop -2.671%; hold 1127m; 0.08% round-trip cost; one position; entry at signal close.
- Trade pool: every exact-rule trade from both tapes and both halves: 528 trades (A_H1 218, A_H2 201, B_H1 43, B_H2 66).
- Each trade includes its net percentage move after cost and its worst open-mark percentage move after cost. Both are scaled by the balance slice: 50% or 100%.
- Monte Carlo: 10,000 funded accounts per tier and slice; each account draws trade outcomes one at a time, in order, with replacement. Fresh principal at account start; loss line at 3% under principal ($0.97 x principal); gross paycheck of 12% of principal at +24% of principal; 80% player share; repeat until the loss line. Each account is capped at 20,000 trades.
- The same 10,000 draws are used for each tier within a slice (common random numbers). Without a depth cap, the percentage path does not depend on principal. Principal and dollars scale by tier.
- A trade checks its worst open mark first, then its close balance. Stop wins a tie. An account that reaches the trade cap without hitting the line is reported as still alive.
- Seed: 20261224. Cap: 20,000 trades.

## 1. Trade outcome pool

| Slice | Trades | Mean net move after cost | Median net move | Win rate | Worst net move | Best net move | Mean worst open move |
|---|---:|---:|---:|---:|---:|---:|---:|
| 50% | 528 | 0.150% | 1.471% | 53.60% | -2.914% | 2.663% | -0.991% |
| 100% | 528 | 0.301% | 2.942% | 53.60% | -5.827% | 5.325% | -1.983% |

The pool is the full 528-trade record from both tapes and both halves. The 50% slice halves every percentage move; the 100% slice uses the full move.

## 2. Monte Carlo results per tier and slice

| Slice | Tier | Share hitting line | Share still alive at cap | Mean paychecks | Median paychecks | Best paychecks | Paid >=1 / >=2 / >=3 | Median trades to line | Worst trades to line | Net paycheck each | Expected net paycheck per funded account |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 50% | $1,000.00 | 100.00% | 0.00% | 3.5254 | 0.00 | 71 | 3456/3111/2822 | 19.0 | 3790 | $96.00 | $338.44 |
| 100% | $1,000.00 | 100.00% | 0.00% | 0.9944 | 0.00 | 38 | 2123/1682/1317 | 4.0 | 785 | $96.00 | $95.46 |
| 50% | $10,000.00 | 100.00% | 0.00% | 3.5254 | 0.00 | 71 | 3456/3111/2822 | 19.0 | 3790 | $960.00 | $3,384.38 |
| 100% | $10,000.00 | 100.00% | 0.00% | 0.9944 | 0.00 | 38 | 2123/1682/1317 | 4.0 | 785 | $960.00 | $954.62 |
| 50% | $25,000.00 | 100.00% | 0.00% | 3.5254 | 0.00 | 71 | 3456/3111/2822 | 19.0 | 3790 | $2,400.00 | $8,460.96 |
| 100% | $25,000.00 | 100.00% | 0.00% | 0.9944 | 0.00 | 38 | 2123/1682/1317 | 4.0 | 785 | $2,400.00 | $2,386.56 |
| 50% | $100,000.00 | 100.00% | 0.00% | 3.5254 | 0.00 | 71 | 3456/3111/2822 | 19.0 | 3790 | $9,600.00 | $33,843.84 |
| 100% | $100,000.00 | 100.00% | 0.00% | 0.9944 | 0.00 | 38 | 2123/1682/1317 | 4.0 | 785 | $9,600.00 | $9,546.24 |

Paycheck distribution is identical in percent across tiers within a slice (no depth cap). Counts and shares below are for each tier.

### Paycheck distribution — 50% slice (all tiers)

| Paychecks | Accounts (per tier) | Share |
|---|---:|---:|
| 0 | 6544 | 65.440% |
| 1 | 345 | 3.450% |
| 2 | 289 | 2.890% |
| 3 | 290 | 2.900% |
| 4 | 236 | 2.360% |
| 5 | 229 | 2.290% |
| 6-10 | 838 | 8.380% |
| 11-20 | 775 | 7.750% |
| 21-50 | 434 | 4.340% |
| 51+ | 20 | 0.200% |

### Paycheck distribution — 100% slice (all tiers)

| Paychecks | Accounts (per tier) | Share |
|---|---:|---:|
| 0 | 7877 | 78.770% |
| 1 | 441 | 4.410% |
| 2 | 365 | 3.650% |
| 3 | 299 | 2.990% |
| 4 | 200 | 2.000% |
| 5 | 181 | 1.810% |
| 6-10 | 441 | 4.410% |
| 11-20 | 178 | 1.780% |
| 21-50 | 18 | 0.180% |
| 51+ | 0 | 0.000% |

## 3. Money line per tier and slice

Formula: tier pass rate from the same tape x expected net paycheck per funded account, minus fee per attempt. Pass rates: $1,000.00 = 32.95%, $10,000.00 = 28.41%, $25,000.00 = 37.50%, $100,000.00 = 26.14%. Fee on every attempt = tier fee. Fee only on a lost attempt = (1 - pass rate) x tier fee.

| Slice | Tier | Pass rate | Expected net per funded account | Fee per attempt | Net per attempt: fee every attempt | Net per attempt: fee lost only | Above water: fee every attempt | Above water: fee lost only |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 50% | $1,000.00 | 32.95% | $338.44 | $20.00 | $91.53 | $98.12 | YES | YES |
| 100% | $1,000.00 | 32.95% | $95.46 | $20.00 | $11.46 | $18.05 | YES | YES |
| 50% | $10,000.00 | 28.41% | $3,384.38 | $90.00 | $871.47 | $897.04 | YES | YES |
| 100% | $10,000.00 | 28.41% | $954.62 | $90.00 | $181.20 | $206.77 | YES | YES |
| 50% | $25,000.00 | 37.50% | $8,460.96 | $250.00 | $2,922.86 | $3,016.61 | YES | YES |
| 100% | $25,000.00 | 37.50% | $2,386.56 | $250.00 | $644.96 | $738.71 | YES | YES |
| 50% | $100,000.00 | 26.14% | $33,843.84 | $1,000.00 | $7,845.55 | $8,106.91 | YES | YES |
| 100% | $100,000.00 | 26.14% | $9,546.24 | $1,000.00 | $1,495.04 | $1,756.40 | YES | YES |

## 4. Best case with depth cap

- Best case without depth cap: $100,000.00 tier at 50% slice (highest expected net per attempt with fee only on a lost attempt).
- Depth cap: each funded trade notional is capped at 20% of that coin's 1-minute dollar volume. The existing depth table gives median hourly USD turnover, so cap = median_hourly_usd x 0.20 / 60 = median_hourly_usd / 300. The existing `depth_usd` value is median_hourly_usd / 12 (5-minute volume), so this cap equals `depth_usd` / 25.
- The capped run uses 10,000 accounts, the same trade pool, the same slice and the 20,000-trade cap.

| Case | Share hitting line | Share still alive | Mean paychecks | Median paychecks | Best paychecks | Paid >=1 / >=2 / >=3 | Median trades to line | Worst trades to line | Expected net per funded account | Net per attempt: fee every attempt | Net per attempt: fee lost only |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| No depth cap | 100.00% | 0.00% | 3.5254 | 0.00 | 71 | 3456/3111/2822 | 19.0 | 3790 | $33,843.84 | $7,845.55 | $8,106.91 |
| Depth cap 20% of 1m volume | 0.00% | 100.00% | 3.3804 | 3.00 | 5 | 10000/10000/9877 | - | - | $32,451.84 | $7,481.73 | $7,743.09 |

- Capped trades share: 100.00% of active trades were reduced by the depth cap.
- Cap changes the money-line sign: NO.
- The depth cap does not flip the money-line sign for the best case, but it lowers the edge: expected net per funded account $33,843.84 becomes $32,451.84; net per attempt (fee lost only) goes from $8,106.91 to $7,743.09; 100.00% of capped accounts remain alive at the cap.
- Because 100.00% of capped accounts are still alive at the 20,000-trade cap, the capped expected net per funded account counts paychecks received up to the cap; it is not a line-resolved lifetime outcome.

## Plain verdict

- Without depth cap, best expected net per contest attempt is $8,106.91 at $100,000.00 / 50% slice (fee lost only), and $7,845.55 with fee on every attempt.
- With the depth cap, the same best case still gives $7,743.09 (fee lost only) and $7,481.73 (fee every attempt). The cap does not flip the verdict, but it changes the result: 100.00% of capped accounts are still alive at the 20,000-trade cap and 100.00% of active trades were capped.
- Uncapped above water, fee lost only: $1,000.00 50% ($98.12), $1,000.00 100% ($18.05), $10,000.00 50% ($897.04), $10,000.00 100% ($206.77), $25,000.00 50% ($3,016.61), $25,000.00 100% ($738.71), $100,000.00 50% ($8,106.91), $100,000.00 100% ($1,756.40). Uncapped above water, fee every attempt: $1,000.00 50% ($91.53), $1,000.00 100% ($11.46), $10,000.00 50% ($871.47), $10,000.00 100% ($181.20), $25,000.00 50% ($2,922.86), $25,000.00 100% ($644.96), $100,000.00 50% ($7,845.55), $100,000.00 100% ($1,495.04).
- After the depth cap on the best case: above water with fee every attempt and above water with fee lost only.

## Files

- `contest_funded_montecarlo_2026_12_24.json` — full JSON.
- `CONTEST_FUNDED_MONTECARLO_2026_12_24.md` — this report.
- `contest_funded_montecarlo_2026_12_24.py` — script.

