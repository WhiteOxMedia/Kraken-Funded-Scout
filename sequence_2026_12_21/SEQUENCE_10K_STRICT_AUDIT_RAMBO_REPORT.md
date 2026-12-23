# Strict audit of the recommended $10,000 rung (Rambo)

- Created: 2026-12-23T06:35:32+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Warning from the $100k audit:** the old engine used a trade's full-life future worst low at entry and did not mark open equity bar by bar. **No earlier number from the old engine is to be trusted again.** This report uses the strict engine.
- **Rule:** combo row 1 (keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m), shared exit goal +1.5%, stop -1.0%, hold 180m; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order as prior report).
- **Money model:** direct $10,000 rung from day one, no $1,000 climb. Every challenge start pays the $90 fee. Challenge passes at +12% ($11,200) before the -$300 floor ($9,700); a passed contest rolls into funded with no extra fee. Funded starts fresh at $10,000, loss line $9,700 ($300 under start), compounds to +24% ($12,400), takes the 12% paycheck ($1,200), keeps 12% cushion ($11,200), repeats. A failed challenge or funded loss line pays the $90 fee for the next challenge. Full gross paycheck counted as cash; no 80/20 split.
- **Rows:** (1) two $5,000 slots on the $10,000 rung, top two strongest signals on different coins when both free and strongest new signal when one is open (same coin allowed), no daily cap; (2) one $10,000 slot, same everything; (3) row 1 with only the first 3 combo signals per UTC day; (4) row 1 with only the first 6 combo signals per UTC day.
- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day; each start runs to tape end.
- **Strict engine:** every open slot is marked at the bar low on every bar after its entry bar through its exit bar; only negative low marks reduce marked equity (same conservative rule as the audited $100k row); if marked equity is at or under the floor, the account dies on that bar before exits or entries on that bar. Entries at bar t use only slots free at the start of bar t; a slot freed by an exit on bar t is not reused on bar t. Exits are processed after the bar-low mark; realised closes are checked against the floor; paychecks only at a realised close at or above target; on same-bar closes losses are processed first.
- **Trade timing checks:** raw trades **11,028**; entry not after signal violations **0**; exit before entry+1 violations **0**; exit past 180m violations **0**; entry price outside entry bar violations **0**; stop/goal touch violations **0/0**; time exit not at bar close violations **0**.
- **Gap-up entry fill fix:** **635** resistance/John Wick entries had raw entry_px below the entry bar low (the old engine bought below the bar low). Strict engine fills them at the bar open and rebuilds the exit path; dropped trades **0**.
- **Trades a day** below = executed trades divided by the sum over the 72 starts of each start's run days (start day to tape end). This is trades per active start-day.

## Results

| Row | Trades | Trades / start-day | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Two $5,000 slots, no daily cap | 196,502 | 15.28 | 443 | 0 | -$175,860.00 | $175,860.00 | -1.0000 | $9,637.98 | 1882 | - (n=0) |
| One $10,000 slot, no daily cap | 114,547 | 8.91 | 566 | 0 | -$254,160.00 | $254,160.00 | -1.0000 | $9,609.80 | 2752 | - (n=0) |
| Two $5,000 slots, first 3 signals a day | 33,607 | 2.61 | 0 | 0 | -$32,040.00 | $32,040.00 | -1.0000 | - | 284 | - (n=0) |
| Two $5,000 slots, first 6 signals a day | 55,910 | 4.35 | 76 | 0 | -$55,530.00 | $55,530.00 | -1.0000 | $9,686.24 | 545 | - (n=0) |

- Worst funded mark is the lowest marked funded equity after the strict per-bar low marks. First paycheck days are from the start day to the first paycheck, over starts that got one.

## Per-tier detail

| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Trades | Worst funded mark $ | Floor touches | Fill drag $/trade | Fill drag total $ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| two_slot | $10,000 | $5,000 x 2 | 443 | 0 | -$175,860.00 | $175,860.00 | 196,502 | $9,637.98 | 1882 | -$1.14 | -$223,697.47 |
| one_slot | $10,000 | $10,000 x 1 | 566 | 0 | -$254,160.00 | $254,160.00 | 114,547 | $9,609.80 | 2752 | -$3.58 | -$410,141.80 |
| cap3 | $10,000 | $5,000 x 2 | 0 | 0 | -$32,040.00 | $32,040.00 | 33,607 | - | 284 | -$1.44 | -$48,443.70 |
| cap6 | $10,000 | $5,000 x 2 | 76 | 0 | -$55,530.00 | $55,530.00 | 55,910 | $9,686.24 | 545 | -$1.46 | -$81,458.55 |

## Cost cases for the best row

- **Best row by strict net cash:** **Two $5,000 slots, first 3 signals a day**.

| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 33,650 | 39 | 0 | -$37,170.00 | $37,170.00 | -1.0000 | $9,684.40 | 341 | - | -$0.72 | -$24,236.53 | -$5,130.00 |
| Fills as used (1x) | 33,607 | 0 | 0 | -$32,040.00 | $32,040.00 | -1.0000 | - | 284 | - | -$1.44 | -$48,443.70 | $0.00 |
| Fills twice cost (2x) | 33,627 | 0 | 0 | -$41,850.00 | $41,850.00 | -1.0000 | - | 393 | - | -$2.89 | -$97,040.05 | -$9,810.00 |

- Depth-excess entry and exit fills are scaled by 0.5x, 1.0x and 2.0x; the spread is unchanged and the whole 72-start simulation is rerun for each case. Fill drag is already inside net cash.
- Note: the best-net row (Two $5,000 slots, first 3 signals a day) has **0 contest passes and 0 paychecks**; it is only the least negative row because it takes far fewer trades and pays fewer fees. Half-cost fills let more challenges pass, which adds more fee-paying attempts and makes net slightly worse.

### Recommended two-slot row cost cases (context)

| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 196,368 | 456 | 59 | -$74,280.00 | $145,080.00 | -0.5120 | $9,660.76 | 1540 | -$0.57 | -$111,661.66 | $101,580.00 |
| Fills as used (1x) | 196,502 | 443 | 0 | -$175,860.00 | $175,860.00 | -1.0000 | $9,637.98 | 1882 | -$1.14 | -$223,697.47 | $0.00 |
| Fills twice cost (2x) | 196,441 | 357 | 0 | -$189,990.00 | $189,990.00 | -1.0000 | $9,660.46 | 2039 | -$2.28 | -$448,803.36 | -$14,130.00 |

## Audit checks

- Flags across all four rows: fees charged at funded open **0**; paychecks before target **0**; wrong paycheck amount **0**; cushion below start **0**; floor violations **0**. Open-mark deaths **5463**, realised floor deaths **0**.
- Lowest balance after a paycheck (as-used rows): **no paychecks in any as-used row**.

## Plain answer

- **Strict direct $10,000 rung, two $5,000 slots:** net cash **-$175,860.00**, paychecks **0**, contests passed **443**, fees **$175,860.00**, net per fee **$-1.0000**, worst funded mark **$9,637.98**, floor touches **1882**; first paycheck median/worst **-** days. The direct $10,000 rung **does not keep its money** on the strict engine.
- **One $10,000 slot:** net cash **-$254,160.00**, paychecks **0**, contests passed **566**, fees **$254,160.00**, net per fee **$-1.0000**, worst funded mark **$9,609.80**, floor touches **2752**; first paycheck median/worst **-** days.
- **Trade-count rows (two-slot):** first 3 signals a day net **-$32,040.00** (33,607 trades, 2.61/start-day, 0 paychecks, 0 passes, $32,040.00 fees, worst funded mark -, 284 floor touches, first paycheck - days); first 6 signals a day net **-$55,530.00** (55,910 trades, 4.35/start-day, 0 paychecks, 76 passes, $55,530.00 fees, worst funded mark $9,686.24, 545 floor touches, first paycheck - days).
- **Fill cost cases for the best row (Two $5,000 slots, first 3 signals a day):** half cost **-$37,170.00** (-$5,130.00 vs as used), as used **-$32,040.00**, twice cost **-$41,850.00** (-$9,810.00 vs as used). Fill drag per trade **-$0.72 / -$1.44 / -$2.89**, total **-$24,236.53 / -$48,443.70 / -$97,040.05**.
- **Recommended two-slot row cost cases (context):** half cost **-$74,280.00** ($101,580.00 vs as used), as used **-$175,860.00**, twice cost **-$189,990.00** (-$14,130.00 vs as used); paychecks **59 / 0 / 0**.
- **Answer:** the direct $10,000 rung **does not keep its money** on the strict engine. Two-slot as used is **-$175,860.00**; fill cost moves it only between **-$74,280.00** (half) and **-$189,990.00** (twice).
- **Old-engine issues:** the old engine used a trade's full-life future worst low at entry and did not mark open equity bar by bar; it also filled 635 gap-up resistance/John Wick entries below the entry bar low. No earlier number from the old engine is to be trusted again.

## Limits

- The $10,000 rung is run direct from day one as requested: every start pays the $90 challenge fee from day one and there is no $1,000 climb. Prior old-engine ladder numbers are not trusted and are not directly comparable.
- Daily-cap rows keep only the first N combo signals per UTC day by signal minute; ties use setup priority a>b>c>e, push time, signal number, entry minute, coin rank.
- Entry bar low is not used in open marks; marks start on the bar after entry, matching the tested exit scan rule. Open-mark equity counts only negative low marks, not gains at the low. A slot freed by an exit on a bar cannot take a new entry on that same bar.
- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_10k_strict_audit_rambo.json`, `sequence_10k_strict_audit_2026_12_23.py`, this report.
