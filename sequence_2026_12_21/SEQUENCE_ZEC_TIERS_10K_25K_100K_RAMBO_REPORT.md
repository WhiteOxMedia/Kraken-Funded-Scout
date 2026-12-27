# ZEC alone keeper rule at $10k, $25k and $100k contest tiers, whole year (Rambo)

- Created: 2026-12-23T02:55:43+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or any tier was touched.
- **Rule:** frozen ZEC keeper entry: +2.5% close move over 24m, watch row at signal close, $0.10 push on a $1,000 row (kept as 0.01% of order: $1.00 at $10k, $2.50 at $25k, $10.00 at $100k), wait 180m, goal +1.50%, stop -1.00%, hold 180m. One position, no swap, ZEC own spread.
- **Money model:** challenge at tier stake T, +12% target before -3% floor (worst open mark and realised close), fee $90 / $250 / $1,000 at $10k / $25k / $100k. Funded starts at T; principal T; loss line 0.97T; payout trigger 1.24T; paycheck fixed at 12% of T ($1,200 / $3,000 / $12,000), leaves 12% cushion above T; repeat while alive. He keeps 80%; 24h settlement; pending at tape end counted as taken.
- **Slot used:** one full tier stake as one position (`$10k` slot at $10k, `$25k` at $25k, `$100k` at $100k). Why: the $1,000 keeper trades one full $1,000 slot on a $1,000 account (1x principal), so the same proportional sizing at a bigger tier is one full tier-sized slot. A smaller slot would hide whether the tape can fill the contest size.
- **Depth fills:** tape's own ZEC 1m volume on entry and exit bars. Order qty above bar volume fills at the entry bar high (buy) or exit bar low (sell); spread is ZEC own round-trip from `spread_table.json`.
- **Trust rule fixed before the run:** a tier is TESTABLE only if at least **80%** of executed entry bars and at least **80%** of executed exit bars fill the whole order from bar volume with no excess, AND mean depth drag is no worse than **-0.05% per trade**. Otherwise it is marked **UNTESTED**; its mechanical numbers are shown but not treated as a forecast or a reason to run it.
- Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).

## 1. Whole-stretch tier report

| Tier | Status | Challenges paid | Passes | Funded accounts | Funded days each | Longest funded days | Fees $ | Net $ | Net per fee $ | Paychecks | Withdrawn $ | Kept 80% $ | Paychecks/month |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| $10,000 tier | TESTABLE | 23 | 6 | 6 | 1.73, 72.47, 168.77, 0.01, 2.97, 19.48 | 168.77 | $2,070.00 | $7,530.00 | 3.64 | 10 | $12,000.00 | $9,600.00 | 0.855 |
| $25,000 tier | UNTESTED | 22 | 4 | 4 | 1.73, 65.95, 0.01, 200.36 | 200.36 | $5,500.00 | $13,700.00 | 2.49 | 8 | $24,000.00 | $19,200.00 | 0.684 |
| $100,000 tier | UNTESTED | 78 | 8 | 8 | 6.01, 0.00, 0.40, 0.71, 9.04, 19.41, 1.52, 0.18 | 19.41 | $78,000.00 | -$68,400.00 | -0.88 | 1 | $12,000.00 | $9,600.00 | 0.086 |

- **Net per fee dollar** = net after all challenge fees divided by total fees paid. Negative means fees were bigger than kept paychecks.

## 2. Depth and trust, tier by tier

| Tier | Slot $ | Executed trades | Entry excess trades | Exit excess trades | Clean entry % | Clean exit % | Median entry excess | Median exit excess | Mean drag % | Worst drag % | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| $10,000 tier | 10,000 | 1236 | 163 | 182 | 86.8% | 85.3% | 0.0% | 0.0% | -0.025% | -1.201% | **TESTABLE** |
| $25,000 tier | 25,000 | 1236 | 324 | 346 | 73.8% | 72.0% | 0.0% | 0.0% | -0.063% | -1.265% | **UNTESTED** |
| $100,000 tier | 100,000 | 1236 | 732 | 705 | 40.8% | 43.0% | 29.3% | 26.3% | -0.228% | -2.192% | **UNTESTED** |

- **$10,000 tier: TESTABLE.** 86.8% clean entry, 85.3% clean exit, mean drag -0.025% per trade, worst -1.201%. It clears the trust rule.
- **$25,000 tier: UNTESTED.** The tape is too thin for this full-tier slot: 73.8% clean entry, 72.0% clean exit, median entry excess 0.0%, median exit excess 0.0%, mean drag -0.063% per trade, worst -1.265%. Do not trust the money numbers at this slot on this tape.
- **$100,000 tier: UNTESTED.** The tape is too thin for this full-tier slot: 40.8% clean entry, 43.0% clean exit, median entry excess 29.3%, median exit excess 26.3%, mean drag -0.228% per trade, worst -2.192%. Do not trust the money numbers at this slot on this tape.

## 3. Four-quarter totals, tier by tier

- Quarter net = kept 80% from paychecks requested in that quarter minus tier fee for challenges started in that quarter. Untested tiers are shown for the record only.

**$10,000 tier (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 17 | 2 | 0 | 0.000 | $0.00 | $0.00 | $1,530.00 | -$1,530.00 |
| Q2 2026 | 2 | 1 | 4 | 1.338 | $4,800.00 | $3,840.00 | $180.00 | $3,660.00 |
| Q3 2026 | 0 | 0 | 3 | 0.993 | $3,600.00 | $2,880.00 | $0.00 | $2,880.00 |
| Q4 2026 | 4 | 3 | 3 | 1.099 | $3,600.00 | $2,880.00 | $360.00 | $2,520.00 |
| **Four-quarter total** | **23** | **6** | **10** | **0.855** | **$12,000.00** | **$9,600.00** | **$2,070.00** | **$7,530.00** |

**$25,000 tier (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 20 | 2 | 0 | 0.000 | $0.00 | $0.00 | $5,000.00 | -$5,000.00 |
| Q2 2026 | 2 | 2 | 2 | 0.669 | $6,000.00 | $4,800.00 | $500.00 | $4,300.00 |
| Q3 2026 | 0 | 0 | 2 | 0.662 | $6,000.00 | $4,800.00 | $0.00 | $4,800.00 |
| Q4 2026 | 0 | 0 | 4 | 1.466 | $12,000.00 | $9,600.00 | $0.00 | $9,600.00 |
| **Four-quarter total** | **22** | **4** | **8** | **0.684** | **$24,000.00** | **$19,200.00** | **$5,500.00** | **$13,700.00** |

**$100,000 tier (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 24 | 1 | 0 | 0.000 | $0.00 | $0.00 | $24,000.00 | -$24,000.00 |
| Q2 2026 | 39 | 3 | 0 | 0.000 | $0.00 | $0.00 | $39,000.00 | -$39,000.00 |
| Q3 2026 | 4 | 2 | 0 | 0.000 | $0.00 | $0.00 | $4,000.00 | -$4,000.00 |
| Q4 2026 | 11 | 2 | 1 | 0.366 | $12,000.00 | $9,600.00 | $11,000.00 | -$1,400.00 |
| **Four-quarter total** | **78** | **8** | **1** | **0.086** | **$12,000.00** | **$9,600.00** | **$78,000.00** | **-$68,400.00** |

## 4. Best net per fee dollar and first tier to run

- **Best net per dollar of fee among testable tiers:** **$10,000 tier**, net $7,530.00 on $2,070.00 fees = **3.64** net per fee dollar.
- **If Anthony could run only one tier first:** run **$10,000 tier**. It is the only testable larger tier that clears the depth rule; $25k and $100k are untested on this tape at their full-tier slots.

## 5. Where the tape stops being trustworthy

- **$10,000 tier:** trustworthy at this slot. Entry bars clean 86.8%, exit bars clean 85.3%, mean drag -0.025%/trade.
- **$25,000 tier:** NOT trustworthy at this slot. Entry bars clean 73.8%, exit bars clean 72.0%, mean drag -0.063%/trade.
- **$100,000 tier:** NOT trustworthy at this slot. Entry bars clean 40.8%, exit bars clean 43.0%, mean drag -0.228%/trade.
- **Line:** the tape supports the full-tier slot up to **$10k** under the fixed trust rule; it stops between $10k and $25k for ZEC alone on 1m volume. The $25k and $100k full-tier numbers are marked UNTESTED, not a forecast.

## 6. Result and Anthony

- **Result:** $10,000 tier is the only testable bigger tier and the best net per fee dollar at 3.64; it gives 10 paychecks, 0.855/month, net $7,530.00. $25k and $100k are marked UNTESTED because the tape depth is too thin at their full-tier slots.
- **Need from Anthony:** decide whether a smaller slot than the full tier is allowed at $25k/$100k, or whether a deeper tape is needed before those tiers can be tested. Also confirm the push figure at bigger tiers (this run kept the $0.10 per $1,000 = 0.01% of order scaling). No live change was made.

## 7. Controls and limits

- Tape: whole 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Rule: ZEC keeper entry +2.5%/24m, $0.10 push on a $1,000 row (kept as 0.01% of order at bigger tiers), wait 180m, goal +1.50%, stop -1.00%, hold 180m; goal/stop/hold unchanged; one position, no swap, own spread.
- Slot used: one full tier stake per position ($10k / $25k / $100k), because the $1,000 keeper trades one full $1,000 slot on a $1,000 account (1x principal).
- Money: challenge +12% before -3% floor, fee $90 / $250 / $1,000; funded starts at tier stake, principal = tier stake, loss line 3% under, payout trigger +24% of principal, paycheck fixed 12% of tier principal, cushion 12%; he keeps 80%; pending at tape end counted as taken.
- Depth fills: order qty above 1m bar volume fills at entry bar high / exit bar low; trust rule fixed before run: >=80% clean entry bars, >=80% clean exit bars, mean drag >= -0.05%/trade, else UNTESTED.
- Untested tiers show mechanical numbers only; they are not a forecast and not a reason to run them.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_zec_tiers_10k_25k_100k_rambo.json`, `sequence_zec_tiers_10k_25k_100k_2026_12_23.py`, this report.
