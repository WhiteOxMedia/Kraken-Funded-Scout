# How few combo trades a day can make money (Rambo)

- Created: 2026-12-23T06:23:06Z
- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Setup:** same combo rule, ZEC/BTC/UNI portfolio and account path as the last winning two-slot row, so row 1 reproduces that winner. Entries: keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m; keeper exit goal +1.5%, stop -1.0%, hold 180 minutes unless a row changes the goal. Start at $1,000, climb to $10,000 when cash covers the $90 fee, then stay at $10,000; at $10,000 two slots of $5,000, funded loss line $300 under the start ($9,700), compound to +24% ($12,400), take the 12% paycheck ($1,200), keep 12% cushion, repeat; $90 challenge fee on each $10,000 restart. Full gross paycheck counted as cash.
- **Daily cap:** per start account, count executed entries (trades opened) per UTC day. Take the first N executed signals of that UTC day; after that no new trade opens until the next UTC day. Signals skipped while both slots are busy do not use a tap.
- **Trades a day:** two views are shown. `Trades a day (account-day)` = total trades / total active account-days across the 72 start runs, which is the real phone-tap rate for one account. `72-start total / tape day` = total trades / 356.0625 days, the old arithmetic that produced 325/day; 72 overlapping start runs make that number much larger than one person's taps.
- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day.

## Rows

- **r1:** 1) No daily cap (winner baseline).
- **r2:** 2) First 6 signals a day.
- **r3:** 3) First 3 signals a day.
- **r4:** 4) First 1 signal a day.
- **r5:** 5) First 3 signals a day, goal +5%.
- **r6:** 6) First 3 signals a day, keeper move +4% over 24m.

## Results

| Row | Trades (72 starts) | Trades a day (account-day) | 72-start total / tape day | Win rate | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst balance $ | Floor touches | Avg minutes in trade |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) No daily cap (winner baseline) | 164,564 | 12.80 | 462.18 | 48.16% | 387 | 356 | $135,120.00 | $73,920.00 | 1.8279 | $904.05 | 1385 | 79.40 |
| 2) First 6 signals a day | 72,093 | 5.61 | 202.47 | 48.38% | 229 | 131 | -$17,590.00 | $33,310.00 | -0.5281 | $904.05 | 735 | 100.31 |
| 3) First 3 signals a day | 37,797 | 2.94 | 106.15 | 47.71% | 122 | 0 | -$11,700.00 | $11,700.00 | -1.0000 | $897.66 | 513 | 107.06 |
| 4) First 1 signal a day | 12,820 | 1.00 | 36.00 | 44.24% | 0 | 0 | -$10,060.00 | $10,060.00 | -1.0000 | $956.86 | 431 | 105.24 |
| 5) First 3 signals a day, goal +5% | 37,579 | 2.92 | 105.54 | 42.32% | 229 | 0 | -$25,360.00 | $25,360.00 | -1.0000 | $901.53 | 1196 | 130.93 |
| 6) First 3 signals a day, keeper move +4% over 24m | 37,189 | 2.89 | 104.45 | 50.45% | 187 | 56 | -$4,280.00 | $11,000.00 | -0.3891 | $897.66 | 461 | 115.30 |

- Row 1 baseline check: net **$135,120.00**, paychecks **356**, fees **$73,920.00**, trades **164,564**, contests passed **387**; expected $135,120, 356, $73,920, 164,564, 387. OK: **True**.
- The 118,254 trades quoted for the winner was the one-slot baseline's 72-start total. The two-slot winner traded **164,564** times across 72 overlapping start runs; that is **12.80 taps per active account-day** for one account. Divided by 356.0625 tape days the 72-start total is 462.18/day, which is not one person's tap count.

## Per-tier detail

| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Floor touches | Trades | Win rate | Avg hold min |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| r1 | $1,000 | $1,000 x 1 | 241 | 202 | $6,660.00 | $17,580.00 | 807 | 54,217 | 48.90% | 81.02 |
| r1 | $10,000 | $5,000 x 2 | 146 | 154 | $128,460.00 | $56,340.00 | 578 | 110,347 | 47.80% | 78.61 |
| r2 | $1,000 | $1,000 x 1 | 176 | 131 | $3,200.00 | $12,520.00 | 554 | 42,146 | 48.56% | 104.25 |
| r2 | $10,000 | $5,000 x 2 | 53 | 0 | -$20,790.00 | $20,790.00 | 181 | 29,947 | 48.14% | 94.77 |
| r3 | $1,000 | $1,000 x 1 | 122 | 0 | -$11,700.00 | $11,700.00 | 513 | 37,797 | 47.71% | 107.06 |
| r3 | $10,000 | $5,000 x 2 | 0 | 0 | $0.00 | $0.00 | 0 | 0 | - | - |
| r4 | $1,000 | $1,000 x 1 | 0 | 0 | -$10,060.00 | $10,060.00 | 431 | 12,820 | 44.24% | 105.24 |
| r4 | $10,000 | $5,000 x 2 | 0 | 0 | $0.00 | $0.00 | 0 | 0 | - | - |
| r5 | $1,000 | $1,000 x 1 | 229 | 0 | -$25,360.00 | $25,360.00 | 1196 | 37,579 | 42.32% | 130.93 |
| r5 | $10,000 | $5,000 x 2 | 0 | 0 | $0.00 | $0.00 | 0 | 0 | - | - |
| r6 | $1,000 | $1,000 x 1 | 187 | 56 | -$3,920.00 | $10,640.00 | 460 | 37,114 | 50.47% | 115.30 |
| r6 | $10,000 | $5,000 x 2 | 0 | 0 | -$360.00 | $360.00 | 1 | 75 | 40.00% | 116.73 |

## Plain answer

- **How few trades a day can still make real money?** Only the no-cap row: **12.80 taps per active account-day**, net **$135,120.00**, 356 paychecks, 0.82 net per trade. Caps of 6, 3 and 1 trades a day all lose money.
- **Best money per trade tapped by a person:** row 1 (no cap) at **$0.82 per trade** on $135,120.00 net; all capped rows are negative, with row 6 (move +4%, 3 taps) the closest at -$4,280.00.
- **Can 5 to 10 taps a day carry the $10,000 rung?** **No.** Row 2 (first 6 signals a day) averages **5.61 trades per account-day** and loses **$17,590.00** with 131 paychecks; row 3 (3 a day) loses $11,700.00, and row 4 (1 a day) loses $10,060.00. The no-cap row needs 12.80 taps per account-day to make $135,120.00.
- **Goal +5% and move +4% with 3 taps a day:** row 5 loses **$25,360.00** (0 paychecks, -0.67/trade); row 6 loses **$4,280.00** (56 paychecks, 2.89 trades/account-day, -0.12/trade), the closest capped row.

## Five lines

- Fewest taps that still make money: only row 1 (no daily cap) is positive, at 12.80 taps per active account-day (164,564 trades total), net $135,120.00; caps of 6, 3 and 1 all lose money.
- Trade-rate correction: the last winner took 164,564 trades across 72 overlapping start runs = 12.80 taps per active account-day, not 325/day; row 1 reproduces its net $135,120.00 and 356 paychecks.
- 5 to 10 taps cannot carry the rung: row 2 (cap 6) averages 5.61 taps/account-day and loses $17,590.00 with 131 paychecks and $33,310.00 fees.
- 3 taps a day (row 3) loses $11,700.00 with 0 paychecks; 1 tap a day (row 4) loses $10,060.00 with 0 paychecks.
- Best money per tap: row 1 at $0.82 per trade; goal +5% (row 5) loses $25,360.00, and move +4% (row 6) is the closest cap at -$4,280.00 with 56 paychecks.

### Limits

- Row 1 uses the same two-rung account path as the last winner so it reproduces $135,120; the funded $10,000 rules are unchanged. `Trades a day (account-day)` divides the 72-start total by the sum of active account-days (about 12,856 days), so it reflects one account's taps; dividing the 72-start total by 356 tape days gives a much larger number.
- When a contest passes or the account hits its loss line while another slot is open, other open slots are dropped at that minute and not counted. Paycheck withdrawals leave another open slot running. Pending trades at tape end are not counted.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_combo_daily_caps_rambo.json`, `sequence_combo_daily_caps_2026_12_23.py`, this report.
