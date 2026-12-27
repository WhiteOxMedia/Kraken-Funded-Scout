# Split the $10,000 combo rung across two $5,000 coin slots (Rambo)

- Created: 2026-12-23T06:07:48Z
- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Rule:** combo row 1 (a keeper fast, b resistance flip 15m, c John Wick 5m daily 50-day filter, e Initial Balance 1m), shared exit +1.5% goal, -1.0% stop, 180m hold; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order as the baseline).
- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day.
- **Money:** same as the existing $130,380 baseline: start at $1,000, climb to $10,000 when cash covers the $90 fee; at $10,000 a fresh funded account has a $300 loss line ($9,700), compounds to +24% ($12,400), takes a 12% paycheck ($1,200), keeps 12% cushion, and repeats. Challenge fee $90 on each $10,000 restart. Full gross paycheck counted as cash.
- **Fill drag:** order size x depth drag % / 100; negative = cost. Clean entry/exit shares are shown for the record; there is no fill-share gate. The money decides.

## Rows

- **Row 1:** one $10,000 slot on the $10,000 rung (existing baseline).
- **Row 2:** two $5,000 slots on the $10,000 rung; when both slots are free, the top two strongest signals on different coins; when one slot is open, the strongest new signal takes the free slot (same coin allowed). Signal strength = setup priority a>b>c>e, then push timestamp, signal number, signal minute, coin rank.
- **Row 3:** row 2, but a new $10,000-rung trade may open only if it fills cleanly at $5,000 (entry bar 1m volume >= $5,000 / entry price; zero entry excess). Exit depth is still charged.
- **Row 4:** row 2, plus no second trade opens on the same coin while one is open.

## Results

| Row | Trades | Win rate | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst balance $ | Worst $10k balance $ | Floor touches | Fill drag $/trade | Fill drag total $ | $10k rung drag $/trade | $10k rung drag total $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) One $10,000 slot (baseline) | 118,254 | 48.91% | 583 | 405 | $130,380.00 | $137,460.00 | 0.9485 | $904.05 | $9,501.60 | 2091 | -$2.05 | -$242,912.49 | -$3.70 | -$236,787.27 |
| 2) Two $5,000 slots, strongest signal | 164,564 | 48.16% | 387 | 356 | $135,120.00 | $73,920.00 | 1.8279 | $904.05 | $9,619.58 | 1385 | -$0.89 | -$145,709.73 | -$1.26 | -$139,584.51 |
| 3) Two $5,000 slots, clean $5k entry only | 140,572 | 48.48% | 380 | 318 | $111,390.00 | $52,050.00 | 2.1401 | $904.05 | $9,567.99 | 1142 | -$0.20 | -$28,158.28 | -$0.26 | -$22,033.07 |
| 4) Row 2 + no same-coin overlap while open | 151,495 | 48.51% | 382 | 314 | $108,390.00 | $50,250.00 | 2.1570 | $904.05 | $9,492.51 | 1122 | -$0.88 | -$132,773.76 | -$1.30 | -$126,648.54 |

- Trades and win rate count every executed chain trade across both rungs (net_pct > 0 = win). Contests passed and paychecks are summed across the $1,000 and $10,000 rungs. Worst balance is the lowest marked account balance in dollars; worst $10k balance is the same at the $10,000 rung only. Floor touches = failed challenge floor hits plus funded loss-line hits.
- Row 1 baseline check: net **$130,380.00**, paychecks **405**, fees **$137,460.00**; expected $130,380, 405, $137,460. OK: **True**.

## Per-tier detail

| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Floor touches | Trades | Win rate | Fill drag $/trade | Fill drag total $ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| r1 | $1,000 | $1,000 x 1 | 241 | 202 | $6,660.00 | $17,580.00 | 807 | 54,217 | 48.90% | -$0.11 | -$6,125.22 |
| r1 | $10,000 | $10,000 x 1 | 342 | 203 | $123,720.00 | $119,880.00 | 1284 | 64,037 | 48.91% | -$3.70 | -$236,787.27 |
| r2 | $1,000 | $1,000 x 1 | 241 | 202 | $6,660.00 | $17,580.00 | 807 | 54,217 | 48.90% | -$0.11 | -$6,125.22 |
| r2 | $10,000 | $5,000 x 2 | 146 | 154 | $128,460.00 | $56,340.00 | 578 | 110,347 | 47.80% | -$1.26 | -$139,584.51 |
| r3 | $1,000 | $1,000 x 1 | 241 | 202 | $6,660.00 | $17,580.00 | 807 | 54,217 | 48.90% | -$0.11 | -$6,125.22 |
| r3 | $10,000 | $5,000 x 2 | 139 | 116 | $104,730.00 | $34,470.00 | 335 | 86,355 | 48.21% | -$0.26 | -$22,033.07 |
| r4 | $1,000 | $1,000 x 1 | 241 | 202 | $6,660.00 | $17,580.00 | 807 | 54,217 | 48.90% | -$0.11 | -$6,125.22 |
| r4 | $10,000 | $5,000 x 2 | 141 | 112 | $101,730.00 | $32,670.00 | 315 | 97,278 | 48.29% | -$1.30 | -$126,648.54 |

## Plain answer

- **Does splitting into two $5,000 coins beat one $10,000 slot on net cash?** **YES** — row 2 made **$135,120.00** vs row 1 **$130,380.00** ($4,740.00); paychecks 356 vs 405.
- **Does fill drag change that answer?** **NO.** Row 2 total fill drag is **-$145,709.73** (-$0.89/trade) and is already inside net cash. The clean $5,000 entry filter (row 3) changes net to **$111,390.00** vs row 2 (-$23,730.00) and saves **$117,551.45** of total drag ($10k rung: $117,551.44 saved). It does not close the gap to row 1.
- **Row 4 vs row 2:** row 4 made **$108,390.00** vs row 2 **$135,120.00** (-$26,730.00), 314 vs 356 paychecks; drag saved $12,935.97.

## Five lines

- Two $5,000 slots BEAT one $10,000 slot on net cash: $135,120.00 vs $130,380.00 (difference $4,740.00); paychecks 356 vs 405.
- Row 1 reproduces the $130,380 baseline: net $130,380.00, 405 paychecks, $137,460.00 fees, 118,254 trades, win rate 48.91%.
- Clean $5,000 entry filter (row 3): net $111,390.00 vs row 2 $135,120.00 (-$23,730.00); fill drag $-28,158.28 vs $-145,709.73 ($117,551.45 saved; $10k rung $117,551.44 saved).
- Fill drag does not change the answer: row 2 total drag -$145,709.73 (-$0.89/trade) is already inside net cash; row 3 avoids $117,551.45 of drag but its net is only $111,390.00, -$18,990.00 vs row 1.
- No same-coin overlap (row 4): net $108,390.00 vs row 2 $135,120.00 (-$26,730.00), 314 vs 356 paychecks; drag saved $12,935.97.

### Limits

- Row 1 keeps the same two-rung path as the existing $130,380 baseline ($1,000 climb then stay at $10,000). Rows 2-4 change only the $10,000 rung slots; the $1,000 rung and the funded money rules are unchanged.
- When a contest passes or the account hits its loss line while another slot is open, other open slots are dropped at that minute and not counted (same convention as the prior ladder runs). Paycheck withdrawals in a funded account leave an open slot running.
- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_combo_two_coin_split_rambo.json`, `sequence_combo_two_coin_split_2026_12_23.py`, this report.
