# ZEC keeper big tiers: one giant slot vs several $5,000 slots (Rambo)

- Created: 2026-12-23T03:20:57+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Rule:** frozen ZEC keeper: +2.5% close move over 24 minutes, watch row at signal close, $0.10 push on a $1,000 row, wait 180 minutes, goal +1.50%, stop -1.00%, hold 180 minutes, ZEC own round-trip spread. Paper only.
- **Money model (corrected basis):** one challenge/funded account per tier. Challenge starts fresh at tier size T; fee $250 at $25k, $1,000 at $100k; pass at +12% (1.12T) before -3% floor (0.97T), checked on worst open mark and closed balance. Funded starts fresh at T; principal T; loss line 0.97T; payout trigger 1.24T; paycheck fixed at 12% of principal ($3,000 at $25k, $12,000 at $100k), leaves 12% cushion above T, repeat while alive. He keeps 80%; withdrawal settles 24h later; pending at tape end counted as taken.
- **Slot sizing:** one full tier stake as one position for the full-slot versions; $5,000 per trade for the multi-slot versions (5 slots at $25k, 20 slots at $100k). Up to N trades can be open at once.
- **Tie for the next slot:** earliest push timestamp first; on an exact same-time tie, lower signal_no (the earlier signal) first; exits free slots before entries on the same bar.
- **Fewer trades open than slots:** one $5,000 slot per trade and no more; unused slots stay in cash and are never added to an open trade.
- **Open-mark floor:** each open slot is marked at that bar's low against its depth-adjusted entry fill less spread. If a phase ends at a bar, any other open slots are closed at that bar's close with depth fills.
- **Trust rule fixed before the run:** TESTABLE only if at least **80%** of executed entry bars and **80%** of executed exit bars fill the whole order from bar volume with no excess, AND mean depth drag is no worse than **-0.05% per trade**. Otherwise marked **UNTESTED**.
- Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).

## 1. Whole-stretch results, four versions

| Version | Status | Slots | Challenges | Passes | Funded accounts | Funded days each | Longest funded days | Fees $ | Net $ | Paychecks | Withdrawn $ | Kept 80% $ | Paychecks/month |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| $25,000 tier — one full $25,000 slot | UNTESTED | 1 | 22 | 4 | 4 | 1.73, 65.95, 0.01, 200.36 | 200.36 | $5,500.00 | $13,700.00 | 8 | $24,000.00 | $19,200.00 | 0.684 |
| $25,000 tier — 5 slots of $5,000 | TESTABLE | 5 | 11 | 4 | 4 | 0.02, 1.17, 169.42, 19.49 | 169.42 | $2,750.00 | -$350.00 | 1 | $3,000.00 | $2,400.00 | 0.086 |
| $100,000 tier — one full $100,000 slot | UNTESTED | 1 | 78 | 8 | 8 | 6.01, 0.00, 0.40, 0.71, 9.04, 19.41, 1.52, 0.18 | 19.41 | $78,000.00 | -$68,400.00 | 1 | $12,000.00 | $9,600.00 | 0.086 |
| $100,000 tier — 20 slots of $5,000 | TESTABLE | 20 | 3 | 1 | 1 | 11.08 | 11.08 | $3,000.00 | -$3,000.00 | 0 | $0.00 | $0.00 | 0.000 |

- **Net per fee dollar** = net after all challenge fees divided by total fees paid. Negative means fees were bigger than kept paychecks.

## 2. Depth and trust: $5,000 slots vs full-size slots

| Version | Order per trade $ | Executed trades | Clean entry % | Clean exit % | Median entry excess | Median exit excess | Mean drag % | Worst drag % | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| $25,000 tier — one full $25,000 slot | 25,000 | 1236 | 73.8% | 72.0% | 0.0% | 0.0% | -0.063% | -1.265% | **UNTESTED** |
| $25,000 tier — 5 slots of $5,000 | 5,000 | 3314 | 90.5% | 91.0% | 0.0% | 0.0% | -0.016% | -2.024% | **TESTABLE** |
| $100,000 tier — one full $100,000 slot | 100,000 | 1236 | 40.8% | 43.0% | 29.3% | 26.3% | -0.228% | -2.192% | **UNTESTED** |
| $100,000 tier — 20 slots of $5,000 | 5,000 | 4446 | 89.1% | 90.9% | 0.0% | 0.0% | -0.016% | -1.971% | **TESTABLE** |

**Same-candidate depth control (all 4,446 keeper signals at one order size):**

| Order size $ | Trades | Clean entry % | Clean exit % | Mean drag % | Worst drag % | Trust |
|---:|---:|---:|---:|---:|---:|---|
| 5,000 | 4446 | 89.1% | 90.8% | -0.013% | -1.122% | **TESTABLE** |
| 25,000 | 4446 | 64.2% | 69.8% | -0.065% | -1.297% | **UNTESTED** |
| 100,000 | 4446 | 28.9% | 40.1% | -0.215% | -2.192% | **UNTESTED** |

- **$25,000 tier — one full $25,000 slot: UNTESTED.** 73.8% clean entry, 72.0% clean exit, mean drag -0.063%/trade, worst -1.265%. Do not trust the money numbers at this slot on this tape.
- **$25,000 tier — 5 slots of $5,000: TESTABLE.** 90.5% clean entry, 91.0% clean exit, mean drag -0.016%/trade, worst -2.024%. It clears the trust rule.
- **$100,000 tier — one full $100,000 slot: UNTESTED.** 40.8% clean entry, 43.0% clean exit, mean drag -0.228%/trade, worst -2.192%. Do not trust the money numbers at this slot on this tape.
- **$100,000 tier — 20 slots of $5,000: TESTABLE.** 89.1% clean entry, 90.9% clean exit, mean drag -0.016%/trade, worst -1.971%. It clears the trust rule.

## 3. Four-quarter totals, four versions

- Quarter net = kept 80% from paychecks requested in that quarter minus tier fee for challenges started in that quarter. Untested versions are shown for the record only.

**$25,000 tier — one full $25,000 slot (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 20 | 2 | 0 | 0.000 | $0.00 | $0.00 | $5,000.00 | -$5,000.00 |
| Q2 2026 | 2 | 2 | 2 | 0.669 | $6,000.00 | $4,800.00 | $500.00 | $4,300.00 |
| Q3 2026 | 0 | 0 | 2 | 0.662 | $6,000.00 | $4,800.00 | $0.00 | $4,800.00 |
| Q4 2026 | 0 | 0 | 4 | 1.466 | $12,000.00 | $9,600.00 | $0.00 | $9,600.00 |
| **Four-quarter total** | **22** | **4** | **8** | **0.684** | **$24,000.00** | **$19,200.00** | **$5,500.00** | **$13,700.00** |

**$25,000 tier — 5 slots of $5,000 (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 5 | 1 | 0 | 0.000 | $0.00 | $0.00 | $1,250.00 | -$1,250.00 |
| Q2 2026 | 5 | 2 | 0 | 0.000 | $0.00 | $0.00 | $1,250.00 | -$1,250.00 |
| Q3 2026 | 0 | 0 | 1 | 0.331 | $3,000.00 | $2,400.00 | $0.00 | $2,400.00 |
| Q4 2026 | 1 | 1 | 0 | 0.000 | $0.00 | $0.00 | $250.00 | -$250.00 |
| **Four-quarter total** | **11** | **4** | **1** | **0.086** | **$3,000.00** | **$2,400.00** | **$2,750.00** | **-$350.00** |

**$100,000 tier — one full $100,000 slot (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 24 | 1 | 0 | 0.000 | $0.00 | $0.00 | $24,000.00 | -$24,000.00 |
| Q2 2026 | 39 | 3 | 0 | 0.000 | $0.00 | $0.00 | $39,000.00 | -$39,000.00 |
| Q3 2026 | 4 | 2 | 0 | 0.000 | $0.00 | $0.00 | $4,000.00 | -$4,000.00 |
| Q4 2026 | 11 | 2 | 1 | 0.366 | $12,000.00 | $9,600.00 | $11,000.00 | -$1,400.00 |
| **Four-quarter total** | **78** | **8** | **1** | **0.086** | **$12,000.00** | **$9,600.00** | **$78,000.00** | **-$68,400.00** |

**$100,000 tier — 20 slots of $5,000 (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 2 | 1 | 0 | 0.000 | $0.00 | $0.00 | $2,000.00 | -$2,000.00 |
| Q2 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q3 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q4 2026 | 1 | 0 | 0 | 0.000 | $0.00 | $0.00 | $1,000.00 | -$1,000.00 |
| **Four-quarter total** | **3** | **1** | **0** | **0.000** | **$0.00** | **$0.00** | **$3,000.00** | **-$3,000.00** |

## 4. Do more $5,000 slots make $25k and $100k testable and profitable?

- **$25,000 tier — one full $25,000 slot:** UNTESTED on this tape. Depth: UNTESTED. Result: 8 paycheck(s), 0.684/month, net $13,700.00 on $5,500.00 fees.
- **$25,000 tier — 5 slots of $5,000:** TESTABLE but not profitable on this tape. Depth: TESTABLE. Result: 1 paycheck(s), 0.086/month, net -$350.00 on $2,750.00 fees.
- **$100,000 tier — one full $100,000 slot:** UNTESTED on this tape. Depth: UNTESTED. Result: 1 paycheck(s), 0.086/month, net -$68,400.00 on $78,000.00 fees.
- **$100,000 tier — 20 slots of $5,000:** TESTABLE but not profitable on this tape. Depth: TESTABLE. Result: 0 paycheck(s), 0.000/month, net -$3,000.00 on $3,000.00 fees.

- **$25,000 tier plain answer:** 5 slots of $5,000 is **TESTABLE but not profitable on this tape**, where one full $25,000 slot is **UNTESTED on this tape**.
- **$100,000 tier plain answer:** 20 slots of $5,000 is **TESTABLE but not profitable on this tape**, where one full $100,000 slot is **UNTESTED on this tape**.

## 5. Fastest-passing $100,000 version and the 6-week question

- **Fastest-passing $100k version:** $100,000 tier — one full $100,000 slot (by median days to pass a challenge among passed challenges).
- **Passed challenges:** 8 of 78 challenges; median **11.81 days**, worst (longest) **48.12 days**, fastest 0.05 days.
- **Under 6 weeks (42 days):** reachable for the typical passing challenge (median 11.81 days), but not reliable for every pass (worst 48.12 days is over 42).

## 6. Result and what is needed from Anthony

- **Result:** $100k 20 x $5,000: TESTABLE but not profitable on this tape; $25k 5 x $5,000: TESTABLE but not profitable on this tape. Small slots fix the depth/fill problem if they clear the trust rule, but profitability depends on the net numbers above. No live change was made.
- **Need from Anthony:** confirm whether to keep $5,000 slots at $25k/$100k and how push size should scale per slot (this run kept the keeper entry / prior tier push convention; push scaling is still open). Confirm whether the 6-week pass pace target is hard or soft if the worst pass is over 42 days. No new tests unless he asks.

## 7. Controls and limits

- Tape: whole 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Rule: ZEC keeper +2.5%/24m, $0.10 push on a $1,000 row, wait 180m, goal +1.50%, stop -1.00%, hold 180m; goal/stop/hold unchanged; ZEC own spread; paper only.
- Multi-slot: 5 x $5,000 at $25k, 20 x $5,000 at $100k; one position per slot; unused slots stay in cash; never enlarge a trade to fill idle slots.
- Tie for next slot: earliest push timestamp; exact tie by lower signal_no; exits free slots before entries on the same bar.
- Money: challenge +12% before -3% floor, fee $250 / $1,000; funded starts at tier stake, principal = tier stake, loss line 3% under, payout trigger +24% of principal, paycheck fixed 12% of tier principal, cushion 12%; he keeps 80%; pending at tape end counted as taken.
- Depth fills: order qty above 1m bar volume fills at entry bar high / exit bar low; trust rule fixed before run: >=80% clean entry bars, >=80% clean exit bars, mean drag >= -0.05%/trade, else UNTESTED.
- Full-slot rows reuse the prior single-position tier chain and match that report; multi-slot rows use the event scheduler described above.
- Untested versions show mechanical numbers only; they are not a forecast and not a reason to run them.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_zec_multislot_25k_100k_rambo.json`, `sequence_zec_multislot_25k_100k_2026_12_23.py`, this report.
