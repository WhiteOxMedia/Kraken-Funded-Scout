# Cash needed before the first paycheck — strict $100,000 rung (Rambo)

- Created: 2026-12-23T06:52:30+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.
- **Plain record from the small tiers:** On the strict engine the $10,000 rung loses money, and the old $130,380 was a bug number. This report tests whether the paying $100,000 rung can reach a paycheck and how much outside cash it needs to do that.
- **Rule:** ZECUSD keeper entry (+2.5% 1m close move over 24m, watch row at signal close, $0.10 push on a $1,000 row, buy at push price, goal +5%, stop -1.0%, hold 180m, re-arm after a close while the keeper signal is still on). Direct $100,000 rung from day one: challenge +12% ($112,000) before the $97,000 floor, $1,000 fee per challenge start; funded starts fresh at $100,000, loss line $97,000 ($3,000 under start), compound to +24% ($124,000), take the 12% paycheck ($12,000), keep 12% cushion ($112,000), repeat. Passed contest rolls into funded with no fee; failed contest or funded loss pays $1,000 for the next challenge.
- **Rows:** ten $10,000 slots, five $10,000 slots, two $10,000 slots. Each row is run with fills half as costly (0.5x), as used (1.0x), and twice as costly (2.0x).
- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day; each start runs to tape end.
- **Strict engine:** same bar-by-bar engine as the audited $100k row. Every open slot is marked at the bar low on every bar after its entry bar through its exit bar; only negative marks reduce equity; account dies on the breach bar before exits or entries on that bar. Re-arm checks the keeper signal at the exit bar close and enters at the next bar open. Timing checks: keeper entries **4446**; entry not after signal violations **0**; push timestamp outside entry bar **0**; entry price outside bar **0**; base trades **4446**; exit before entry+1 **0**; exit past 180m **0**.

## 1. Cash needed before the first paycheck (as-used fills)

| Row | Starts with paycheck | Most fees before first paycheck $ (all / paid starts) | Median fees before first paycheck $ (all / paid starts) | Worst no-paycheck fee run $ and days | Worst no-paycheck run by days | Wallet to first paycheck max / median $ (paid starts) | Full-run wallet max / median $ (all starts) | Net cash $ | Paychecks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ten $10,000 slots | 67/72 | $19,000.00 / $19,000.00 | $5,000.00 / $5,000.00 | $19,000.00 / 336.61 d | 336.61 d / $19,000.00 | $19,000.00 / $5,000.00 | $19,000.00 / $5,000.00 | $884,000.00 | 122 |
| Five $10,000 slots | 12/72 | $8,000.00 / $3,000.00 | $2,000.00 / $2,000.00 | $8,000.00 / 226.06 d | 346.06 d / $6,000.00 | $3,000.00 / $2,000.00 | $8,000.00 / $2,000.00 | $74,000.00 | 23 |
| Two $10,000 slots | 0/72 | $3,000.00 / - | $1,000.00 / - | $3,000.00 / 351.06 d | 356.06 d / $2,000.00 | - / - | $3,000.00 / $1,000.00 | -$94,000.00 | 0 |

- Starts with no paycheck count all fees paid in the 'all' fee-before-first figures. 'Paid starts' medians use only starts that got a first paycheck. Wallet to first paycheck is fees paid before that first paycheck. Full-run wallet is the smallest outside wallet that never goes negative over the whole start when fees come out of it and paychecks refill it.
- Ten $10,000 slots: starts with first paycheck **67/72**, no paycheck **5/72**, no-paycheck starts max fees **$4,000.00**, max full-run wallet **$4,000.00**.
- Five $10,000 slots: starts with first paycheck **12/72**, no paycheck **60/72**, no-paycheck starts max fees **$8,000.00**, max full-run wallet **$8,000.00**.
- Two $10,000 slots: starts with first paycheck **0/72**, no paycheck **72/72**, no-paycheck starts max fees **$3,000.00**, max full-run wallet **$3,000.00**.

## 2. Cash-needed line, per start (as-used fills)

- Smallest outside wallet that pays all fees until the first paycheck arrives, in start-day order (starts every 5 days from day 0 to day 355). Starts that never got a paycheck are shown as `none`.
- Ten $10,000 slots: $19,000, $19,000, $17,000, $7,000, $7,000, $17,000, $6,000, $7,000, $15,000, $15,000, $3,000, $3,000, $2,000, $13,000, $1,000, $12,000, $16,000, $11,000, $13,000, $13,000, $15,000, $12,000, $14,000, $14,000, $14,000, $13,000, $13,000, $13,000, $12,000, $11,000, $10,000, $11,000, $4,000, $5,000, $6,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $5,000, $4,000, $3,000, $3,000, $4,000, $4,000, $3,000, $2,000, $1,000, $1,000, $1,000, $1,000, $2,000, $3,000, $3,000, $2,000, $2,000, $1,000, $1,000, $1,000, $1,000, none, none, none, none, none
- Five $10,000 slots: $3,000, $3,000, none, none, $2,000, $2,000, $2,000, $2,000, $1,000, $3,000, none, $2,000, $2,000, none, $1,000, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, $2,000, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none
- Two $10,000 slots: none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none, none

## 3. Cost cases — every row, three fill costs

### Ten $10,000 slots

| Case | Trades | Net cash $ | Paychecks | Fees $ | Net per fee $ | Worst funded mark $ | Starts with paycheck | Most fees before first $ (all / paid) | Median fees before first $ (all / paid) | Worst no-paycheck fee run $ / days | Worst no-paycheck day run days / $ | Wallet to first paycheck max / median $ | Full-run wallet max / median $ | Fill drag $/trade | Full fill drag $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 140,695 | $1,021,000.00 | 130 | $539,000.00 | 1.8942 | $95,149.66 | 67/72 | $15,000.00 / $15,000.00 | $5,000.00 / $5,000.00 | $15,000.00 / 256.61 | 281.61 / $13,000.00 | $15,000.00 / $5,000.00 | $15,000.00 / $5,000.00 | -$0.99 | -$139,489.69 |
| Fills as used (1x) | 140,977 | $884,000.00 | 122 | $580,000.00 | 1.5241 | $94,717.55 | 67/72 | $19,000.00 / $19,000.00 | $5,000.00 / $5,000.00 | $19,000.00 / 336.61 | 336.61 / $19,000.00 | $19,000.00 / $5,000.00 | $19,000.00 / $5,000.00 | -$1.98 | -$278,706.60 |
| Fills twice cost (2x) | 141,140 | $409,000.00 | 82 | $575,000.00 | 0.7113 | $95,336.58 | 67/72 | $16,000.00 / $16,000.00 | $5,000.00 / $5,000.00 | $16,000.00 / 256.61 | 261.61 / $12,000.00 | $16,000.00 / $5,000.00 | $16,000.00 / $5,000.00 | -$3.98 | -$561,557.54 |

### Five $10,000 slots

| Case | Trades | Net cash $ | Paychecks | Fees $ | Net per fee $ | Worst funded mark $ | Starts with paycheck | Most fees before first $ (all / paid) | Median fees before first $ (all / paid) | Worst no-paycheck fee run $ / days | Worst no-paycheck day run days / $ | Wallet to first paycheck max / median $ | Full-run wallet max / median $ | Fill drag $/trade | Full fill drag $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 90,947 | $218,000.00 | 33 | $178,000.00 | 1.2247 | $96,859.75 | 19/72 | $8,000.00 / $3,000.00 | $2,000.00 / $2,000.00 | $8,000.00 / 231.06 | 333.97 / $3,000.00 | $3,000.00 / $2,000.00 | $8,000.00 / $2,000.00 | -$1.10 | -$99,813.62 |
| Fills as used (1x) | 90,815 | $74,000.00 | 23 | $202,000.00 | 0.3663 | $96,754.66 | 12/72 | $8,000.00 / $3,000.00 | $2,000.00 / $2,000.00 | $8,000.00 / 226.06 | 346.06 / $6,000.00 | $3,000.00 / $2,000.00 | $8,000.00 / $2,000.00 | -$2.19 | -$198,829.57 |
| Fills twice cost (2x) | 90,720 | -$59,000.00 | 12 | $203,000.00 | -0.2906 | $96,270.54 | 12/72 | $8,000.00 / $4,000.00 | $2,500.00 / $3,000.00 | $8,000.00 / 346.06 | 346.06 / $8,000.00 | $4,000.00 / $3,000.00 | $8,000.00 / $2,500.00 | -$4.38 | -$397,782.58 |

### Two $10,000 slots

| Case | Trades | Net cash $ | Paychecks | Fees $ | Net per fee $ | Worst funded mark $ | Starts with paycheck | Most fees before first $ (all / paid) | Median fees before first $ (all / paid) | Worst no-paycheck fee run $ / days | Worst no-paycheck day run days / $ | Wallet to first paycheck max / median $ | Full-run wallet max / median $ | Fill drag $/trade | Full fill drag $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 44,711 | -$93,000.00 | 0 | $93,000.00 | -1.0 | $96,852.47 | 0/72 | $3,000.00 / - | $1,000.00 / - | $3,000.00 / 356.06 | 356.06 / $3,000.00 | - / - | $3,000.00 / $1,000.00 | -$1.08 | -$48,401.71 |
| Fills as used (1x) | 44,692 | -$94,000.00 | 0 | $94,000.00 | -1.0 | $96,905.02 | 0/72 | $3,000.00 / - | $1,000.00 / - | $3,000.00 / 351.06 | 356.06 / $2,000.00 | - / - | $3,000.00 / $1,000.00 | -$2.16 | -$96,724.47 |
| Fills twice cost (2x) | 44,718 | -$123,000.00 | 0 | $123,000.00 | -1.0 | $96,729.36 | 0/72 | $5,000.00 / - | $1,500.00 / - | $5,000.00 / 321.06 | 356.06 / $2,000.00 | - / - | $5,000.00 / $1,500.00 | -$4.32 | -$192,958.59 |

- Cost cases scale only the depth-excess fill component (entry bar high excess and exit bar low excess); spread and bar-price part of fills are unchanged. The whole 72-start simulation is rerun for each case.

## 4. Answer

- **Least outside cash to reach the first paycheck on the strict engine: $3,000.00 with Five $10,000 slots at as-used fills (only 12/72 starts reach a paycheck; $8,000.00 covers the full year); that plan pays after that money is spent (net $74,000.00).**
- Ten $10,000 slots as used: first-paycheck wallet max **$19,000.00**, full-year wallet max **$19,000.00**, starts with paycheck **67/72**, net **$884,000.00**, paychecks **122**.
- Five $10,000 slots as used: first-paycheck wallet max **$3,000.00**, full-year wallet max **$8,000.00**, starts with paycheck **12/72**, net **$74,000.00**, paychecks **23**.
- Two $10,000 slots as used: first-paycheck wallet max **-**, full-year wallet max **$3,000.00**, starts with paycheck **0/72**, net **-$94,000.00**, paychecks **0**.

## Limits

- Wallet to first paycheck is fees paid before that first paycheck; it assumes no other outside cash is needed because challenge fees are the only outside outflow before a paycheck. Full-run wallet adds the requirement that the wallet never goes negative over the whole start while paychecks refill it.
- A start that never gets a paycheck cannot be carried to a first paycheck by any wallet; those starts are flagged separately.
- Entry bar low is not used in the loss-line mark; marks start on the bar after the entry bar. Re-arm enters at the next bar open. Open trades when a phase ends are dropped with the account at that bar; their fill drag is counted because they executed.
- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_100k_cash_needed_rambo.json`, `sequence_100k_cash_needed_2026_12_23.py`, this report.
