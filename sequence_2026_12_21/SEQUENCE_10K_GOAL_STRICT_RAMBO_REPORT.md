# Strict $10,000 goal test (Rambo)

- Created: 2026-12-23T06:43:45+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Plain record:** **On the strict engine the $10,000 rung loses money. The old $130,380 was a bug number from the old engine.** Do not trust any earlier old-engine number: that engine used a trade's full-life future worst low at entry, did not mark open equity bar by bar, and filled gap-up entries below the entry bar low.
- **Rule:** combo row 1 (keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m), shared exit stop -1.0%, hold 180 minutes, goal set by row; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order).
- **Setup:** direct $10,000 rung from day one, funded account starts at $10,000; every challenge start pays the $90 fee; challenge passes at +12% ($11,200) before the -$300 floor ($9,700); a passed contest rolls into funded with no extra fee; funded starts fresh at $10,000, loss line $9,700 ($300 under start), compounds to +24% of principal ($12,400), takes the 12% paycheck ($1,200), keeps 12% cushion ($11,200), repeats; failed challenge or funded loss pays $90 for the next challenge. Two $5,000 slots on two coins (top two strongest signals on different coins when both slots are free; strongest new signal when one slot is open, same coin allowed). Full gross paycheck counted as cash; no 80/20 split.
- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day; each start runs to tape end.
- **Strict engine:** every open slot is marked at the bar low on every bar after its entry bar through its exit bar; only negative low marks reduce marked equity; if marked equity is at or under the floor, the account dies on that bar before exits or entries on that bar. Entries at bar t use only slots free at the start of bar t; a slot freed by an exit on bar t is not reused on bar t. Exits scan the next 180 one-minute bars after the entry bar; stop first on a same-bar tie; timeout at the last valid bar close. Gap-up buy stops fill at the bar open and their exit path is rebuilt; no fill is below the bar open.
- **Daily caps:** per start account, count executed entries (trades opened) per UTC day; take the first N executed entries of that UTC day; signals skipped while both slots are busy do not use a tap; after N no new trade opens until the next UTC day.
- **Trades a day** below = executed trades divided by the sum over the 72 starts of each start's run days (start day to tape end): trades per active start-day. **Average minutes in a trade** = mean of exit minute minus entry minute across executed trades.

## Timing and fill checks by goal

| Goal | Candidates | Trades rebuilt | Gap-up entries filled at bar open | Entry not after signal violations | Exit before entry+1 / past 180m violations | Entry price outside bar violations | Stop/goal touch violations | Time exit not bar close violations |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.5% | 11,028 | 11,028 | 635 | 0 | 0/0 | 0 | 0/0 | 0 |
| 3% | 11,028 | 11,028 | 635 | 0 | 0/0 | 0 | 0/0 | 0 |
| 5% | 11,028 | 11,028 | 635 | 0 | 0/0 | 0 | 0/0 | 0 |
| 8% | 11,028 | 11,028 | 635 | 0 | 0/0 | 0 | 0/0 | 0 |
| 5% | 11,028 | 11,028 | 635 | 0 | 0/0 | 0 | 0/0 | 0 |
| 5% | 11,028 | 11,028 | 635 | 0 | 0/0 | 0 | 0/0 | 0 |

## Results

| Row | Trades | Trades / start-day | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days | Avg minutes in trade |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Goal +1.5% | 196,502 | 15.28 | 443 | 0 | -$175,860.00 | $175,860.00 | -1.0000 | $9,637.98 | 1882 | - (n=0) | 81.69 |
| Goal +3% | 167,479 | 13.03 | 480 | 84 | -$63,540.00 | $164,340.00 | -0.3866 | $9,551.72 | 1754 | 115.39 / 265.91 (n=66) | 105.02 |
| Goal +5% | 154,335 | 12.00 | 589 | 68 | -$110,010.00 | $191,610.00 | -0.5741 | $9,643.32 | 2057 | 74.95 / 174.95 (n=49) | 116.63 |
| Goal +8% | 145,662 | 11.33 | 420 | 68 | -$95,880.00 | $177,480.00 | -0.5402 | $9,551.72 | 1900 | 89.96 / 175.05 (n=50) | 124.01 |
| Goal +5%, first 6 signals a day | 74,016 | 5.76 | 157 | 52 | -$25,800.00 | $88,200.00 | -0.2925 | $9,678.51 | 908 | 133.20 / 248.20 (n=47) | 128.20 |
| Goal +5%, first 3 signals a day | 37,985 | 2.95 | 57 | 0 | -$60,390.00 | $60,390.00 | -1.0000 | $9,691.08 | 599 | - (n=0) | 128.93 |

- Worst funded mark is the lowest marked funded equity after strict per-bar low marks. First paycheck days are from the start day to the first paycheck, over starts that got one.
- Fee/floor/payout checks across rows: Goal +1.5%: fee-at-funded-open 0, paycheck-before-target 0, wrong-paycheck 0, cushion-below-start 0, floor-violations 0; Goal +3%: fee-at-funded-open 0, paycheck-before-target 0, wrong-paycheck 0, cushion-below-start 0, floor-violations 0; Goal +5%: fee-at-funded-open 0, paycheck-before-target 0, wrong-paycheck 0, cushion-below-start 0, floor-violations 0; Goal +8%: fee-at-funded-open 0, paycheck-before-target 0, wrong-paycheck 0, cushion-below-start 0, floor-violations 0; Goal +5%, first 6 signals a day: fee-at-funded-open 0, paycheck-before-target 0, wrong-paycheck 0, cushion-below-start 0, floor-violations 0; Goal +5%, first 3 signals a day: fee-at-funded-open 0, paycheck-before-target 0, wrong-paycheck 0, cushion-below-start 0, floor-violations 0

## Cost cases for every positive row

- **No row ends positive at as-used fills. No cost cases were run.**

## Answer

- **NO: no $10,000 version pays on the strict engine.**
- Every tested row loses cash at as-used fills: Goal +1.5% -$175,860.00, Goal +3% -$63,540.00, Goal +5% -$110,010.00, Goal +8% -$95,880.00, Goal +5%, first 6 signals a day -$25,800.00, Goal +5%, first 3 signals a day -$60,390.00.
- **Plain record:** on the strict engine the $10,000 rung loses money, and the old $130,380 was a bug number. Do not soften or reuse that old number.

## Limits

- Direct $10,000 rung from day one, as requested; there is no $1,000 climb. Prior old-engine ladder numbers are not trusted and are not comparable.
- Entry bar low is not used in open marks; marks start on the bar after entry. Open-mark equity counts only negative low marks, not gains at the low. A slot freed by an exit on a bar cannot take a new entry on that same bar.
- Daily-cap rows count executed entries per start account per UTC day; signals skipped while both slots are busy do not use a tap.
- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_10k_goal_strict_rambo.json`, `sequence_10k_goal_strict_2026_12_23.py`, this report.
