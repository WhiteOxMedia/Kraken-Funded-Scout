# Funded-stage test of the rank 1 live rule — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. No live rule, config, fee, scanner, cache, DB, racer or push was changed.

## Rule and funded shape

- Rule: momentum >= 2.601% over 24m; price above 1h average; 5m trend down; spread <= 2.50%; all hours UTC; same-coin cooldown 14m; stop -2.671%; hold 1127m; 0.08% round-trip cost; one position at a time; entry at signal-minute close.
- Funded account: $1,000 principal start, loss line $970 (-3% under start), target $1,240 (+24% of principal), profits compound in the account until target or line. At target the paycheck is 12% of principal = $120 gross, $96 net after the 80% player share.
- Position size = slice of current balance per trade: 100%, 50% or 25%. A normal stop costs 2.671%, 1.34% or 0.67% of the account. No depth cap is applied in this slice model.
- Funded accounts start every 5th day inside each tape half: Tape A is the 13-coin whole-year tape (2026-01-01 00:00 -> 2026-12-24 22:16 UTC); Tape B is the newest 15-coin tape (2026-10-13 00:00 -> 2026-12-24 22:16 UTC). Each half starts fresh with cooldown reset.
- Data: newest settled minute 2026-12-24 22:16 UTC. Floor is checked on closed balance and on the worst open mark inside each trade; target is checked on closed balance.

## Validation against the rank 1 search

- Exact live rule (goal +3.022%) matches the neighborhood-search tape trades: A H1 218 trades (mean +0.145%), A H2 201 (+0.360%), B H1 43 (+0.347%), B H2 66 (+0.604%).

## Results per run

Median days = median days to target or line for resolved accounts. Best/worst account = final account dollars, days, and status. Paycheck = total gross ($120 each) / net ($96 each) if every account that reached +24% took a paycheck.

### Exact live rule · 100% slice

| Group | Started | Reached +24% | Hit 3% line | Unresolved | Median days | Best account | Worst account | Paycheck gross / net |
|---|---:|---:|---:|---:|---:|---|---|---|
| A H1 | 36 | 6 (16.7%) | 29 (80.6%) | 1 | 5.64 | $1,274.48 · 36.96d · TARGET | $934.02 · 0.80d · FAIL_LINE | $720.00 / $576.00 |
| A H2 | 36 | 7 (19.4%) | 27 (75.0%) | 2 | 5.56 | $1,265.24 · 7.70d · TARGET | $937.37 · 3.81d · FAIL_LINE | $840.00 / $672.00 |
| A total | 72 | 13 (18.1%) | 56 (77.8%) | 3 | 5.64 | $1,274.48 · 36.96d · TARGET | $934.02 · 0.80d · FAIL_LINE | $1,560.00 / $1,248.00 |
| B H1 | 8 | 0 (0.0%) | 4 (50.0%) | 4 | 2.65 | $1,141.32 · 34.71d · NO_TARGET | $944.86 · 2.76d · FAIL_LINE | $0.00 / $0.00 |
| B H2 | 8 | 3 (37.5%) | 3 (37.5%) | 2 | 4.48 | $1,273.42 · 10.11d · TARGET | $944.71 · 2.24d · FAIL_LINE | $360.00 / $288.00 |
| B total | 16 | 3 (18.8%) | 7 (43.8%) | 6 | 3.19 | $1,273.42 · 10.11d · TARGET | $944.71 · 2.24d · FAIL_LINE | $360.00 / $288.00 |
| Both tapes | 88 | 16 (18.2%) | 63 (71.6%) | 9 | 5.29 | $1,274.48 · 36.96d · TARGET | $934.02 · 0.80d · FAIL_LINE | $1,920.00 / $1,536.00 |

### Exact live rule · 50% slice

| Group | Started | Reached +24% | Hit 3% line | Unresolved | Median days | Best account | Worst account | Paycheck gross / net |
|---|---:|---:|---:|---:|---:|---|---|---|
| A H1 | 36 | 9 (25.0%) | 20 (55.6%) | 7 | 19.54 | $1,250.63 · 104.74d · TARGET | $958.73 · 2.46d · FAIL_LINE | $1,080.00 / $864.00 |
| A H2 | 36 | 9 (25.0%) | 15 (41.7%) | 12 | 21.91 | $1,253.48 · 73.18d · TARGET | $958.86 · 3.80d · FAIL_LINE | $1,080.00 / $864.00 |
| A total | 72 | 18 (25.0%) | 35 (48.6%) | 19 | 19.54 | $1,253.48 · 73.18d · TARGET | $958.73 · 2.46d · FAIL_LINE | $2,160.00 / $1,728.00 |
| B H1 | 8 | 0 (0.0%) | 3 (37.5%) | 5 | 7.92 | $1,072.90 · 34.71d · NO_TARGET | $961.75 · 12.76d · FAIL_LINE | $0.00 / $0.00 |
| B H2 | 8 | 2 (25.0%) | 2 (25.0%) | 4 | 15.79 | $1,248.07 · 25.36d · TARGET | $959.19 · 2.79d · FAIL_LINE | $240.00 / $192.00 |
| B total | 16 | 2 (12.5%) | 5 (31.2%) | 9 | 7.92 | $1,248.07 · 25.36d · TARGET | $959.19 · 2.79d · FAIL_LINE | $240.00 / $192.00 |
| Both tapes | 88 | 20 (22.7%) | 40 (45.5%) | 28 | 17.79 | $1,253.48 · 73.18d · TARGET | $958.73 · 2.46d · FAIL_LINE | $2,400.00 / $1,920.00 |

### Exact live rule · 25% slice

| Group | Started | Reached +24% | Hit 3% line | Unresolved | Median days | Best account | Worst account | Paycheck gross / net |
|---|---:|---:|---:|---:|---:|---|---|---|
| A H1 | 36 | 0 (0.0%) | 8 (22.2%) | 28 | 11.47 | $1,118.95 · 152.37d · NO_TARGET | $964.04 · 31.13d · FAIL_LINE | $0.00 / $0.00 |
| A H2 | 36 | 0 (0.0%) | 5 (13.9%) | 31 | 11.25 | $1,192.44 · 178.77d · NO_TARGET | $965.86 · 11.25d · FAIL_LINE | $0.00 / $0.00 |
| A total | 72 | 0 (0.0%) | 13 (18.1%) | 59 | 11.25 | $1,192.44 · 178.77d · NO_TARGET | $964.04 · 31.13d · FAIL_LINE | $0.00 / $0.00 |
| B H1 | 8 | 0 (0.0%) | 0 (0.0%) | 8 | - | $1,036.92 · 34.71d · NO_TARGET | $1,000.00 · 1.46d · NO_TARGET | $0.00 / $0.00 |
| B H2 | 8 | 0 (0.0%) | 1 (12.5%) | 7 | 3.75 | $1,141.52 · 31.27d · NO_TARGET | $965.93 · 3.75d · FAIL_LINE | $0.00 / $0.00 |
| B total | 16 | 0 (0.0%) | 1 (6.2%) | 15 | 3.75 | $1,141.52 · 31.27d · NO_TARGET | $965.93 · 3.75d · FAIL_LINE | $0.00 / $0.00 |
| Both tapes | 88 | 0 (0.0%) | 14 (15.9%) | 74 | 10.14 | $1,192.44 · 178.77d · NO_TARGET | $964.04 · 31.13d · FAIL_LINE | $0.00 / $0.00 |

### Goal +2.00% · 50% slice

| Group | Started | Reached +24% | Hit 3% line | Unresolved | Median days | Best account | Worst account | Paycheck gross / net |
|---|---:|---:|---:|---:|---:|---|---|---|
| A H1 | 36 | 0 (0.0%) | 32 (88.9%) | 4 | 13.50 | $1,050.67 · 16.66d · NO_TARGET | $958.32 · 10.71d · FAIL_LINE | $0.00 / $0.00 |
| A H2 | 36 | 3 (8.3%) | 23 (63.9%) | 10 | 25.33 | $1,251.04 · 78.67d · TARGET | $958.34 · 37.42d · FAIL_LINE | $360.00 / $288.00 |
| A total | 72 | 3 (4.2%) | 55 (76.4%) | 14 | 16.23 | $1,251.04 · 78.67d · TARGET | $958.32 · 10.71d · FAIL_LINE | $360.00 / $288.00 |
| B H1 | 8 | 0 (0.0%) | 3 (37.5%) | 5 | 7.92 | $1,040.63 · 24.69d · NO_TARGET | $964.92 · 2.92d · FAIL_LINE | $0.00 / $0.00 |
| B H2 | 8 | 0 (0.0%) | 3 (37.5%) | 5 | 3.63 | $1,110.84 · 31.16d · NO_TARGET | $967.90 · 12.19d · FAIL_LINE | $0.00 / $0.00 |
| B total | 16 | 0 (0.0%) | 6 (37.5%) | 10 | 5.77 | $1,110.84 · 31.16d · NO_TARGET | $964.92 · 2.92d · FAIL_LINE | $0.00 / $0.00 |
| Both tapes | 88 | 3 (3.4%) | 61 (69.3%) | 24 | 15.06 | $1,251.04 · 78.67d · TARGET | $958.32 · 10.71d · FAIL_LINE | $360.00 / $288.00 |

### Goal +1.50% · 50% slice

| Group | Started | Reached +24% | Hit 3% line | Unresolved | Median days | Best account | Worst account | Paycheck gross / net |
|---|---:|---:|---:|---:|---:|---|---|---|
| A H1 | 36 | 0 (0.0%) | 27 (75.0%) | 9 | 11.28 | $1,173.49 · 31.60d · NO_TARGET | $959.18 · 6.55d · FAIL_LINE | $0.00 / $0.00 |
| A H2 | 36 | 0 (0.0%) | 22 (61.1%) | 14 | 13.73 | $1,170.91 · 113.65d · NO_TARGET | $958.86 · 3.80d · FAIL_LINE | $0.00 / $0.00 |
| A total | 72 | 0 (0.0%) | 49 (68.1%) | 23 | 13.67 | $1,173.49 · 31.60d · NO_TARGET | $958.86 · 3.80d · FAIL_LINE | $0.00 / $0.00 |
| B H1 | 8 | 0 (0.0%) | 6 (75.0%) | 2 | 10.16 | $1,000.00 · 1.46d · NO_TARGET | $960.86 · 3.88d · FAIL_LINE | $0.00 / $0.00 |
| B H2 | 8 | 0 (0.0%) | 2 (25.0%) | 6 | 3.26 | $1,076.31 · 31.15d · NO_TARGET | $965.97 · 2.89d · FAIL_LINE | $0.00 / $0.00 |
| B total | 16 | 0 (0.0%) | 8 (50.0%) | 8 | 5.82 | $1,076.31 · 31.15d · NO_TARGET | $960.86 · 3.88d · FAIL_LINE | $0.00 / $0.00 |
| Both tapes | 88 | 0 (0.0%) | 57 (64.8%) | 31 | 11.28 | $1,173.49 · 31.60d · NO_TARGET | $958.86 · 3.80d · FAIL_LINE | $0.00 / $0.00 |

## Plain verdict

- Exact live rule at 100% slice: 16 of 88 funded accounts reached +24%, 63 hit the 3% line, median time to resolution 5.287 days.
- At 50% slice: 20/88 reached +24% and 40/88 hit the line; at 25% slice: 0/88 reached +24% and 14/88 hit the line.
- Goal +2.00% at 50% slice: 3/88 reached +24% and 61/88 hit the line; goal +1.50%: 0/88 reached +24% and 57/88 hit the line.
- Plain verdict: YES, the new live rule survives the funded stage at that slice — it reached +24% before the 3% line on 16 funded account(s).
- Best slice by reached +24% count: 50% slice — 20/88 reached +24%, 40/88 hit the 3% line, median days 17.786.

## Files

- `contest_funded_stage_2026_12_24.json` — full JSON (all account rows and run summaries).
- `CONTEST_FUNDED_STAGE_2026_12_24.md` — this report.
- `contest_funded_stage_2026_12_24.py` — script.

