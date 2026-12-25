# Direct $100,000 rung from day one: ten $10,000 slots, whole year (Rambo)

- Created: 2026-12-23T05:59:01+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.
- **Setup:** direct $100,000 rung from day one, no climb from below. Each of the 72 start days pays the $1,000 challenge fee once at the start, challenge at +12% ($112,000) before the -$3,000 floor ($97,000); a passed challenge opens a funded account at $100,000 with loss line $97,000; Anthony's funded rule compounds to +24% of principal ($124,000), takes a 12% paycheck ($12,000), keeps the other 12% as cushion and repeats. A failed challenge or funded loss line pays the $1,000 fee again and retries. Totals sum all 72 starts. Cash = full gross paycheck minus fees; no 80/20 split is stated in the request.
- **Slots and fills:** ten slots of $10,000, one position per slot, up to ten trades open at once; a signal while all slots are busy is skipped; exits free slots before entries on the same minute. Account floor/target are checked on realised balance at exits and worst open marks at entries; other open trades close with the account at a pass/floor/payout minute and are not counted. Own spread and 1m depth at $10,000 per trade; fill drag is $10,000 x (net with depth - net without depth) per executed trade. The old 80% clean-fill gate is dropped; drag is reported in dollars per trade and in total, not as a pass mark.
- **Entries and rows:** rows 1-4 use ZECUSD and the keeper entry (+2.5% 1m close move over 24m, watch row, $0.10 push on a $1,000 row, wait 180m, buy push price). Row 1 keeper exit goal +1.5%, stop -1.0%, hold 180m; row 2 goal +5%; row 3 goal +3% (stop and hold unchanged); row 4 row 2 plus immediate re-arm: after a trade closes, if the keeper signal is still on at that bar's close (+2.5% close move over 24m), the slot enters again at the next 1m bar open without a fresh push signal; re-armed entries get a free slot before new signals on the same bar. Row 5 runs the combo rule (any of keeper fast, resistance flip 15m, John Wick daily 50-day filter, Initial Balance 1m) on ZEC/BTC/UNI, keeper exit +1.5%/-1.0%/180m, on the ten $10,000 slots, ordered by entry minute, setup priority a,b,c,e, push timestamp, signal number, signal minute, coin rank.
- **Exits:** scan the next 180 1m bars after the entry bar; stop first on tie; timeout at close of last valid bar; entry bar low not used. Depth excess fills at entry bar high (buy) / exit bar low (sell).

## $100,000 verdict table

| Row | Contests passed | Paychecks | Starts with paycheck | Days to first paycheck median (worst) | Net cash $ | Fees $ | Net per fee $ | Fill drag $/trade | Total fill drag $ |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| 1) ZEC keeper exit: goal +1.5%, stop -1.0%, hold 180m | 107 | 0 | 0/72 | - (-) | -$360,000.00 | $360,000.00 | -1.0 | -$1.73 | -$281,712.98 |
| 2) ZEC keeper: goal +5%, stop -1.0%, hold 180m | 155 | 52 | 28/72 | 159.88 (233.16) | $177,000.00 | $447,000.00 | 0.396 | -$2.05 | -$268,671.18 |
| 3) ZEC keeper: goal +3%, stop -1.0%, hold 180m | 85 | 65 | 32/72 | 184.11 (261.61) | $564,000.00 | $216,000.00 | 2.6111 | -$1.85 | -$271,318.22 |
| 4) Row 2 + immediate re-arm while keeper signal is on | 193 | 123 | 67/72 | 136.61 (336.61) | $873,000.00 | $603,000.00 | 1.4478 | -$1.99 | -$274,981.70 |
| 5) Combo rule (any setup) + keeper exit on ten slots | 116 | 0 | 0/72 | - (-) | -$462,000.00 | $462,000.00 | -1.0 | -$3.90 | -$1,578,861.63 |

## Why: diagnostic detail

| Row | Exits goal / stop / time | Avg net $/trade | Avg $/trade before drag | Paid challenges / passed / failed | Funded accounts / losses | Max funded balance seen $ | Max challenge balance seen $ | Floor touches |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| r1 | 72949 / 87442 / 726 | $6.01 | $7.74 | 360 / 107 / 248 | 107 / 40 | $110,848.27 | $112,140.22 | 288 |
| r2 | 23014 / 93641 / 12471 | $23.87 | $25.91 | 447 / 155 / 287 | 155 / 88 | $124,460.29 | $112,482.16 | 375 |
| r3 | 43249 / 96086 / 6432 | $18.54 | $20.39 | 216 / 85 / 126 | 85 / 18 | $124,275.71 | $112,284.94 | 144 |
| r4 | 25451 / 96982 / 12534 | $28.54 | $30.52 | 603 / 193 / 404 | 193 / 127 | $124,372.11 | $112,482.16 | 531 |
| r5 | 138906 / 177391 / 87110 | $1.34 | $5.24 | 462 / 116 / 340 | 116 / 50 | $106,169.95 | $112,133.24 | 390 |

- **Execution diagnostics:** row 1 executed 162,883 trades, mean net $6.01/trade, mean fill drag -$1.73/trade, total fill drag -$281,712.98; row 2 131,371 trades, mean net $23.87/trade, mean drag -$2.05/trade, total drag -$268,671.18; row 3 146,787 trades, mean net $18.54/trade, mean drag -$1.85/trade, total drag -$271,318.22; row 4 138,429 trades, mean net $28.54/trade, mean drag -$1.99/trade, total drag -$274,981.70; row 5 404,979 trades, mean net $1.34/trade, mean drag -$3.90/trade, total drag -$1,578,861.63.

## Plain answer

- **Does the $100,000 rung pay on its own?** **Yes.** Paycheck rows: r2 (52 paycheck(s) in 28/72 starts; median 159.88 days, worst 233.16), r3 (65 paycheck(s) in 32/72 starts; median 184.11 days, worst 261.61), r4 (123 paycheck(s) in 67/72 starts; median 136.61 days, worst 336.61).
- **Best row by net cash:** **row r4: 4) Row 2 + immediate re-arm while keeper signal is on** with **$873,000.00** net cash on $603,000.00 fees (1.4478 per fee dollar), 123 paycheck(s), fill drag -$1.99/trade and -$274,981.70 total.
- **Per-row net:** r1 -$360,000.00 (107 contest pass, 0 paycheck, drag -$281,712.98); r2 $177,000.00 (155 contest pass, 52 paycheck, drag -$268,671.18); r3 $564,000.00 (85 contest pass, 65 paycheck, drag -$271,318.22); r4 $873,000.00 (193 contest pass, 123 paycheck, drag -$274,981.70); r5 -$462,000.00 (116 contest pass, 0 paycheck, drag -$1,578,861.63).
- **Why rows 1 and 5 do not pay:** row 1 (goal +1.5%) had 72,949 goal exits and 87,442 stop exits, mean net $6.01/trade (mean $7.74 before drag), and fill drag -$1.73/trade (-$281,712.98 total). Funded accounts peaked at $110,848.27 (median max $107,186.58), under the $124,000 payout trigger; 40 funded loss lines ended them after 107 contest passes. The goal is too small against the stop and win rate to compound +24% before the $3,000 loss line. Row 5 (combo, keeper exit) had 404,979 trades with mean net only $1.34/trade against $5.24/trade before drag; fill drag -$3.90/trade (-$1,578,861.63 total) ate about 74% of the edge; funded accounts peaked at $106,169.95 (median max $104,901.86), under $124,000, with 50 funded loss lines after 116 contest passes. Drag on the $10,000 slots plus the thin goal/stop edge killed it before the payout trigger.
- **Why rows 2-4 pay:** row 2 goal +5% made 52 paychecks in 28/72 starts (net $177,000); row 3 goal +3% made 65 paychecks in 32/72 starts (net $564,000); row 4 goal +5% plus re-arm made 123 paychecks in 67/72 starts (net $873,000), lifting paychecks from row 2's 52 to 123 with similar fill drag (-$1.99/trade vs -$2.05/trade). Row 4 also beats the prior stay-at-$10,000 baseline net of $130,380.

## Limits

- The direct rung starts with a $1,000 challenge from day one before the funded account; each of the 72 starts retries a failed challenge or funded loss line to tape end. This is the same challenge/funded rung money model as the prior $100,000 tests, with no lower-rung climb.
- Open trades still open when a challenge/funded phase ends are closed with the account at that minute and not counted in balance; their fill drag is counted because they executed.
- Row 4 re-arm uses the next 1m bar open after the exit bar and checks the keeper signal at the exit bar close; it does not use a new push signal.
- No clean-fill pass mark is used. Fill drag is the dollar cost of depth excess versus the same trade at the bar price; it is reported per executed trade and in total.

Files: `sweep_out/sequence_100k_ten_slots_rambo.json`, `sequence_100k_ten_slots_2026_12_23.py`, this report.
