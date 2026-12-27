# Strict audit of the recommended $10,000 rung (Rambo)

- Created: 2026-12-23T06:38:32+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Plain record:** On the strict engine the $10,000 rung loses money. The old $130,380 was a bug number from the old engine. **No earlier number from the old engine is to be trusted again.** This report uses the strict engine.
- **Why the old engine was wrong:** it used a trade's full-life future worst low at entry, did not mark open equity bar by bar, and filled gap-up entries below the entry bar low.
- **Rule:** combo row 1 (keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m), shared exit goal +1.5%, stop -1.0%, hold 180m; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order as prior report).
- **Money model:** direct $10,000 rung from day one, no $1,000 climb. Every challenge start pays the $90 fee. Challenge passes at +12% ($11,200) before the -$300 floor ($9,700); a passed contest rolls into funded with no extra fee. Funded starts fresh at $10,000, loss line $9,700 ($300 under start), compounds to +24% ($12,400), takes the 12% paycheck ($1,200), keeps 12% cushion ($11,200), repeats. A failed challenge or funded loss line pays the $90 fee for the next challenge. Full gross paycheck counted as cash; no 80/20 split.
- **Rows:** (1) two $5,000 slots on the $10,000 rung, top two strongest signals on different coins when both free and strongest new signal when one is open (same coin allowed), no daily cap; (2) one $10,000 slot, same everything; (3) row 1 with at most the first 3 executed entries per UTC day per start account (skipped signals while both slots are busy do not use a tap); (4) row 1 with at most the first 6 executed entries per UTC day per start account (same tap rule).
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
| Two $5,000 slots, first 3 signals a day | 37,985 | 2.95 | 24 | 0 | -$35,370.00 | $35,370.00 | -1.0000 | $9,688.63 | 321 | - (n=0) |
| Two $5,000 slots, first 6 signals a day | 74,239 | 5.77 | 89 | 39 | -$180.00 | $46,980.00 | -0.0038 | $9,664.03 | 450 | 203.42 / 299.52 (n=39) |

- Worst funded mark is the lowest marked funded equity after the strict per-bar low marks. First paycheck days are from the start day to the first paycheck, over starts that got one.

## Per-tier detail

| Row | Tier | Order/slots | Contest passes | Paychecks | Net cash $ | Fees $ | Trades | Worst funded mark $ | Floor touches | Fill drag $/trade | Fill drag total $ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| two_slot | $10,000 | $5,000 x 2 | 443 | 0 | -$175,860.00 | $175,860.00 | 196,502 | $9,637.98 | 1882 | -$1.14 | -$223,697.47 |
| one_slot | $10,000 | $10,000 x 1 | 566 | 0 | -$254,160.00 | $254,160.00 | 114,547 | $9,609.80 | 2752 | -$3.58 | -$410,141.80 |
| cap3 | $10,000 | $5,000 x 2 | 24 | 0 | -$35,370.00 | $35,370.00 | 37,985 | $9,688.63 | 321 | -$1.49 | -$56,490.60 |
| cap6 | $10,000 | $5,000 x 2 | 89 | 39 | -$180.00 | $46,980.00 | 74,239 | $9,664.03 | 450 | -$1.38 | -$102,319.91 |

## Cost cases for the best row

- **Best row by strict net cash:** **Two $5,000 slots, first 6 signals a day**.

| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 74,240 | 87 | 38 | $7,980.00 | $37,620.00 | 0.2121 | $9,650.24 | 346 | 193.16 / 286.02 | -$0.69 | -$51,156.31 | $8,160.00 |
| Fills as used (1x) | 74,239 | 89 | 39 | -$180.00 | $46,980.00 | -0.0038 | $9,664.03 | 450 | 203.42 / 299.52 | -$1.38 | -$102,319.91 | $0.00 |
| Fills twice cost (2x) | 74,241 | 113 | 0 | -$68,130.00 | $68,130.00 | -1.0000 | $9,652.36 | 685 | - | -$2.76 | -$204,736.46 | -$67,950.00 |

- Depth-excess entry and exit fills are scaled by 0.5x, 1.0x and 2.0x; the spread is unchanged and the whole 72-start simulation is rerun for each case. Fill drag is already inside net cash.
- Note: the best-net row (Two $5,000 slots, first 6 signals a day) has **89 contest passes and 39 paychecks**; it is near breakeven (**-$180.00**) because fewer trades cut fee bleed. Half-cost fills give **$7,980.00** (38 paychecks); twice-cost fills give **-$68,130.00** (0 paychecks).

### Recommended two-slot row cost cases (context)

| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fills half cost (0.5x) | 196,368 | 456 | 59 | -$74,280.00 | $145,080.00 | -0.5120 | $9,660.76 | 1540 | -$0.57 | -$111,661.66 | $101,580.00 |
| Fills as used (1x) | 196,502 | 443 | 0 | -$175,860.00 | $175,860.00 | -1.0000 | $9,637.98 | 1882 | -$1.14 | -$223,697.47 | $0.00 |
| Fills twice cost (2x) | 196,441 | 357 | 0 | -$189,990.00 | $189,990.00 | -1.0000 | $9,660.46 | 2039 | -$2.28 | -$448,803.36 | -$14,130.00 |

## Audit checks

- Flags across all four rows: fees charged at funded open **0**; paychecks before target **0**; wrong paycheck amount **0**; cushion below start **0**; floor violations **0**. Open-mark deaths **5405**, realised floor deaths **0**.
- Lowest balance after a paycheck (as-used rows): **$11,210.04**.

## Plain answer

- **Strict direct $10,000 rung, two $5,000 slots:** net cash **-$175,860.00**, paychecks **0**, contests passed **443**, fees **$175,860.00**, net per fee **$-1.0000**, worst funded mark **$9,637.98**, floor touches **1882**; first paycheck median/worst **-** days. The direct $10,000 rung **does not keep its money** on the strict engine.
- **One $10,000 slot:** net cash **-$254,160.00**, paychecks **0**, contests passed **566**, fees **$254,160.00**, net per fee **$-1.0000**, worst funded mark **$9,609.80**, floor touches **2752**; first paycheck median/worst **-** days.
- **Trade-count rows (two-slot):** first 3 signals a day net **-$35,370.00** (37,985 trades, 2.95/start-day, 0 paychecks, 24 passes, $35,370.00 fees, worst funded mark $9,688.63, 321 floor touches, first paycheck - days); first 6 signals a day net **-$180.00** (74,239 trades, 5.77/start-day, 39 paychecks, 89 passes, $46,980.00 fees, worst funded mark $9,664.03, 450 floor touches, first paycheck 203.42 / 299.52 days).
- **Fill cost cases for the best row (Two $5,000 slots, first 6 signals a day):** half cost **$7,980.00** ($8,160.00 vs as used), as used **-$180.00**, twice cost **-$68,130.00** (-$67,950.00 vs as used). Fill drag per trade **-$0.69 / -$1.38 / -$2.76**, total **-$51,156.31 / -$102,319.91 / -$204,736.46**.
- **Recommended two-slot row cost cases (context):** half cost **-$74,280.00** ($101,580.00 vs as used), as used **-$175,860.00**, twice cost **-$189,990.00** (-$14,130.00 vs as used); paychecks **59 / 0 / 0**.
- **Answer:** the direct $10,000 rung **does not keep its money** on the strict engine. Two-slot as used is **-$175,860.00**; fill cost moves it only between **-$74,280.00** (half) and **-$189,990.00** (twice).
- **Old-engine issues:** the old engine used a trade's full-life future worst low at entry and did not mark open equity bar by bar; it also filled 635 gap-up resistance/John Wick entries below the entry bar low. No earlier number from the old engine is to be trusted again.

## Limits

- The $10,000 rung is run direct from day one as requested: every start pays the $90 challenge fee from day one and there is no $1,000 climb. Prior old-engine ladder numbers are not trusted and are not directly comparable.
- Daily-cap rows count executed entries (trades opened) per start account per UTC day, matching the prior daily-cap report: take the first N executed entries of that UTC day; signals skipped while both slots are busy do not use a tap; after N no new trade opens until the next UTC day.
- Entry bar low is not used in open marks; marks start on the bar after entry, matching the tested exit scan rule. Open-mark equity counts only negative low marks, not gains at the low. A slot freed by an exit on a bar cannot take a new entry on that same bar.
- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_10k_strict_audit_rambo.json`, `sequence_10k_strict_audit_2026_12_23.py`, this report.
