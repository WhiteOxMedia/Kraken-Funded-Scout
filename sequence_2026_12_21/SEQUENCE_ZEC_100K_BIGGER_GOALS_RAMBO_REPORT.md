# ZEC keeper at $100,000: bigger goals, trailing exit, and bigger slots (Rambo)

- Created: 2026-12-23T03:25:51+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **Entry:** ZEC alone, +2.5% close move over 24 minutes, watch row at signal close, $0.10 push on a $1,000 row, wait 180 minutes, ZEC own round-trip spread. Paper only.
- **Exits tested at $100k (20 slots of $5,000):** goals 3%, 5%, 8% and 12%, each with stop 1.0% and hold 180 minutes; plus trailing 2% from the high (no fixed goal, same stop 1.0% and hold 180 minutes). In the trailing version the running high includes the current bar high; if stop and trailing trigger in the same bar, stop is used.
- **Money model (corrected basis):** one challenge/funded account per tier. Challenge starts fresh at $100,000; fee **$1,000**; pass at +12% (**$112,000**) before -3% floor (**$97,000**), checked on worst open mark and closed balance. Funded starts fresh at $100,000; principal $100,000; loss line $97,000; payout trigger $124,000; paycheck fixed at 12% of principal (**$12,000**), leaves 12% cushion; repeat while alive. He keeps 80%; 24h settlement; pending at tape end counted as taken.
- **Slots:** $5,000 slots confirmed, one push per slot. Multi-slot rules: one slot per trade; unused slots stay in cash and are never added to an open trade; earliest push first, exact tie lower signal_no; exits free slots before entries on the same bar. Open-mark floor marks each open slot at that bar's low against its depth-adjusted entry fill less spread; when a phase ends at a bar, other open slots close at that bar's close with depth fills.
- **Trust rule fixed before the run:** TESTABLE only if at least **80%** of executed entry bars and **80%** of executed exit bars fill the whole order from bar volume with no excess, AND mean depth drag is no worse than **-0.05% per trade**. Otherwise marked **UNTESTED**.
- Whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**; old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).

## 1. Step 1 results: $100,000 tier, 20 slots of $5,000

| Version | Status | Slots | Slot $ | Challenges | Passes | Funded accounts | Funded days each | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 20x$5,000 — goal 3%, stop 1.0%, hold 180m | TESTABLE | 20 | 5,000 | 3 | 1 | 1 | 259.16 | 259.16 | 1 | $12,000.00 | $9,600.00 | $3,000.00 | $6,600.00 | 0.086 |
| 20x$5,000 — goal 5%, stop 1.0%, hold 180m | TESTABLE | 20 | 5,000 | 4 | 1 | 1 | 281.19 | 281.19 | 2 | $24,000.00 | $19,200.00 | $4,000.00 | $15,200.00 | 0.171 |
| 20x$5,000 — goal 8%, stop 1.0%, hold 180m | TESTABLE | 20 | 5,000 | 11 | 4 | 4 | 14.32, 64.84, 5.80, 13.22 | 64.84 | 0 | $0.00 | $0.00 | $11,000.00 | -$11,000.00 | 0.000 |
| 20x$5,000 — goal 12%, stop 1.0%, hold 180m | UNTESTED | 20 | 5,000 | 13 | 5 | 5 | 15.76, 58.69, 7.42, 13.21, 0.13 | 58.69 | 0 | $0.00 | $0.00 | $13,000.00 | -$13,000.00 | 0.000 |
| 20x$5,000 — trailing 2% from high, stop 1.0%, hold 180m | TESTABLE | 20 | 5,000 | 4 | 1 | 1 | 280.30 | 280.30 | 0 | $0.00 | $0.00 | $4,000.00 | -$4,000.00 | 0.000 |

- **Prior 1.5% baseline (same 20 x $5,000, from the previous run):** TESTABLE, 3 challenges, 1 passes, 0 paychecks, net -$3,000.00.

- **Best Step 1 exit by the fixed choice rule (most paychecks, then net, then faster median pass):** **20x$5,000 — goal 5%, stop 1.0%, hold 180m**.

## 2. Step 2 results: $100,000 tier, fewer bigger slots, best Step 1 exit

| Version | Status | Slots | Slot $ | Challenges | Passes | Funded accounts | Funded days each | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 10x$10,000 — goal 5%, stop 1.0%, hold 180m | UNTESTED | 10 | 10,000 | 7 | 2 | 2 | 14.28, 259.16 | 259.16 | 3 | $36,000.00 | $28,800.00 | $7,000.00 | $21,800.00 | 0.257 |
| 4x$25,000 — goal 5%, stop 1.0%, hold 180m | UNTESTED | 4 | 25,000 | 27 | 9 | 9 | 0.12, 6.55, 58.44, 0.43, 5.17, 12.56, 23.64, 23.41, 0.16 | 58.44 | 1 | $12,000.00 | $9,600.00 | $27,000.00 | -$17,400.00 | 0.086 |

## 3. Pass speed: median and worst days to pass a challenge

| Version | Status | Passed challenges | Median days to pass | Worst days to pass | Fastest days to pass |
|---|---|---:|---:|---:|---:|
| 20x$5,000 — goal 3%, stop 1.0%, hold 180m | TESTABLE | 1 | 63.06 | 63.06 | 63.06 |
| 20x$5,000 — goal 5%, stop 1.0%, hold 180m | TESTABLE | 1 | 38.12 | 38.12 | 38.12 |
| 20x$5,000 — goal 8%, stop 1.0%, hold 180m | TESTABLE | 4 | 47.53 | 77.81 | 7.16 |
| 20x$5,000 — goal 12%, stop 1.0%, hold 180m | UNTESTED | 5 | 22.18 | 77.82 | 6.13 |
| 20x$5,000 — trailing 2% from high, stop 1.0%, hold 180m | TESTABLE | 1 | 39.90 | 39.90 | 39.90 |
| 10x$10,000 — goal 5%, stop 1.0%, hold 180m | UNTESTED | 2 | 18.17 | 28.27 | 8.08 |
| 4x$25,000 — goal 5%, stop 1.0%, hold 180m | UNTESTED | 9 | 6.00 | 57.17 | 0.49 |

## 4. Depth and trust at $5,000, $10,000 and $25,000 slots

| Version | Slot $ | Executed trades | Clean entry % | Clean exit % | Median entry excess | Median exit excess | Mean drag % | Worst drag % | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 20x$5,000 — goal 3%, stop 1.0%, hold 180m | 5,000 | 4422 | 89.1% | 87.4% | 0.0% | 0.0% | -0.024% | -3.929% | **TESTABLE** |
| 20x$5,000 — goal 5%, stop 1.0%, hold 180m | 5,000 | 4315 | 89.0% | 83.2% | 0.0% | 0.0% | -0.015% | -3.587% | **TESTABLE** |
| 20x$5,000 — goal 8%, stop 1.0%, hold 180m | 5,000 | 4131 | 88.8% | 80.2% | 0.0% | 0.0% | -0.033% | -4.985% | **TESTABLE** |
| 20x$5,000 — goal 12%, stop 1.0%, hold 180m | 5,000 | 3979 | 88.5% | 78.4% | 0.0% | 0.0% | -0.046% | -10.159% | **UNTESTED** |
| 20x$5,000 — trailing 2% from high, stop 1.0%, hold 180m | 5,000 | 4256 | 89.0% | 87.2% | 0.0% | 0.0% | -0.016% | -0.663% | **TESTABLE** |
| 10x$10,000 — goal 5%, stop 1.0%, hold 180m | 10,000 | 3390 | 81.7% | 75.2% | 0.0% | 0.0% | -0.028% | -4.478% | **UNTESTED** |
| 4x$25,000 — goal 5%, stop 1.0%, hold 180m | 25,000 | 1947 | 65.1% | 58.9% | 0.0% | 0.0% | -0.063% | -5.421% | **UNTESTED** |

- **$5,000 slots:** some are UNTESTED — see the table above for each goal's executed-trade clean share and drag.
- **10,000 slots:** UNTESTED. 81.7% clean entry, 75.2% clean exit, mean drag -0.028%/trade. The tape does not fill this slot cleanly enough to trust.
- **25,000 slots:** UNTESTED. 65.1% clean entry, 58.9% clean exit, mean drag -0.063%/trade. The tape does not fill this slot cleanly enough to trust.

## 5. Four quarter totals

- Quarter net = kept 80% from paychecks requested in that quarter minus tier fee for challenges started in that quarter. Untested versions are shown for the record only.

**20x$5,000 — goal 3%, stop 1.0%, hold 180m (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 3 | 1 | 0 | 0.000 | $0.00 | $0.00 | $3,000.00 | -$3,000.00 |
| Q2 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q3 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q4 2026 | 0 | 0 | 1 | 0.366 | $12,000.00 | $9,600.00 | $0.00 | $9,600.00 |
| **Four-quarter total** | **3** | **1** | **1** | **0.086** | **$12,000.00** | **$9,600.00** | **$3,000.00** | **$6,600.00** |

**20x$5,000 — goal 5%, stop 1.0%, hold 180m (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 4 | 1 | 0 | 0.000 | $0.00 | $0.00 | $4,000.00 | -$4,000.00 |
| Q2 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q3 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q4 2026 | 0 | 0 | 2 | 0.733 | $24,000.00 | $19,200.00 | $0.00 | $19,200.00 |
| **Four-quarter total** | **4** | **1** | **2** | **0.171** | **$24,000.00** | **$19,200.00** | **$4,000.00** | **$15,200.00** |

**20x$5,000 — goal 8%, stop 1.0%, hold 180m (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 7 | 2 | 0 | 0.000 | $0.00 | $0.00 | $7,000.00 | -$7,000.00 |
| Q2 2026 | 1 | 1 | 0 | 0.000 | $0.00 | $0.00 | $1,000.00 | -$1,000.00 |
| Q3 2026 | 2 | 1 | 0 | 0.000 | $0.00 | $0.00 | $2,000.00 | -$2,000.00 |
| Q4 2026 | 1 | 0 | 0 | 0.000 | $0.00 | $0.00 | $1,000.00 | -$1,000.00 |
| **Four-quarter total** | **11** | **4** | **0** | **0.000** | **$0.00** | **$0.00** | **$11,000.00** | **-$11,000.00** |

**20x$5,000 — goal 12%, stop 1.0%, hold 180m (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 7 | 2 | 0 | 0.000 | $0.00 | $0.00 | $7,000.00 | -$7,000.00 |
| Q2 2026 | 3 | 1 | 0 | 0.000 | $0.00 | $0.00 | $3,000.00 | -$3,000.00 |
| Q3 2026 | 2 | 1 | 0 | 0.000 | $0.00 | $0.00 | $2,000.00 | -$2,000.00 |
| Q4 2026 | 1 | 1 | 0 | 0.000 | $0.00 | $0.00 | $1,000.00 | -$1,000.00 |
| **Four-quarter total** | **13** | **5** | **0** | **0.000** | **$0.00** | **$0.00** | **$13,000.00** | **-$13,000.00** |

**20x$5,000 — trailing 2% from high, stop 1.0%, hold 180m (TESTABLE)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 4 | 1 | 0 | 0.000 | $0.00 | $0.00 | $4,000.00 | -$4,000.00 |
| Q2 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q3 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q4 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| **Four-quarter total** | **4** | **1** | **0** | **0.000** | **$0.00** | **$0.00** | **$4,000.00** | **-$4,000.00** |

**10x$10,000 — goal 5%, stop 1.0%, hold 180m (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 7 | 2 | 0 | 0.000 | $0.00 | $0.00 | $7,000.00 | -$7,000.00 |
| Q2 2026 | 0 | 0 | 0 | 0.000 | $0.00 | $0.00 | $0.00 | $0.00 |
| Q3 2026 | 0 | 0 | 1 | 0.331 | $12,000.00 | $9,600.00 | $0.00 | $9,600.00 |
| Q4 2026 | 0 | 0 | 2 | 0.733 | $24,000.00 | $19,200.00 | $0.00 | $19,200.00 |
| **Four-quarter total** | **7** | **2** | **3** | **0.257** | **$36,000.00** | **$28,800.00** | **$7,000.00** | **$21,800.00** |

**4x$25,000 — goal 5%, stop 1.0%, hold 180m (UNTESTED)**

| Quarter | Challenges started | Passes | Paychecks | Paychecks/month | Withdrawn $ | Kept 80% $ | Fees $ | Net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 2026 | 13 | 3 | 0 | 0.000 | $0.00 | $0.00 | $13,000.00 | -$13,000.00 |
| Q2 2026 | 8 | 3 | 0 | 0.000 | $0.00 | $0.00 | $8,000.00 | -$8,000.00 |
| Q3 2026 | 2 | 1 | 0 | 0.000 | $0.00 | $0.00 | $2,000.00 | -$2,000.00 |
| Q4 2026 | 4 | 2 | 1 | 0.366 | $12,000.00 | $9,600.00 | $4,000.00 | $5,600.00 |
| **Four-quarter total** | **27** | **9** | **1** | **0.086** | **$12,000.00** | **$9,600.00** | **$27,000.00** | **-$17,400.00** |

## 6. Best combination at $100,000

- **Most paychecks:** **10x$10,000 — goal 5%, stop 1.0%, hold 180m** — 3 paycheck(s), 0.257/month, net $21,800.00, fees $7,000.00.
- **Fill trust for that combination:** **UNTESTED**. Clean entry 81.7%, clean exit 75.2%, mean drag -0.028%/trade.
- **Best TESTABLE combination by paychecks:** **20x$5,000 — goal 5%, stop 1.0%, hold 180m** — 2 paycheck(s), net $15,200.00, median pass 38.12 days.

## 7. What under 6 weeks would take (arithmetic)

- Challenge target at $100,000: **+$12,000**. Six weeks = **42 days**. That needs **$12,000 / 42 = $285.71** net profit per day.
- Best combo observed trade pace: **3390 trades / 356.0625 days = 9.52 trades/day** (all slots, all phases). At that pace, 42 days gives about **400 trades**.
- To make $12,000 in 42 days at that pace, each trade must net about **$30.01** after spread, which is **0.30%** of the $10,000 slot.
- At the best goal of **5.00%**, one winning $10,000 trade makes **$500.00** gross (about **$494.01** after spread). With no losses, $12,000 needs **24 winning trades** gross, or **25 net**.
- With **10 slots**, that is **2.4 wins per slot** (gross) over 42 days, before counting losing trades and time out of the market.
- **Best TESTABLE version arithmetic (20x$5,000 — goal 5%, stop 1.0%, hold 180m):** 4315 trades / 356.0625 days = **12.12 trades/day**; at that pace, each trade must net **$23.58** (**0.47%** of the $5,000 slot).
- At **5.00%** goal, one winning $5,000 trade makes **$250.00** gross (about **$247.01** after spread); $12,000 needs **48 winning trades** gross, or **49 net**, about **2.4 wins per slot** with 20 slots.

## 8. Result and what is needed from Anthony

- **Result:** best by paychecks is **10x$10,000 — goal 5%, stop 1.0%, hold 180m** with **3 paycheck(s)**, 7 challenges, 2 passes, median pass **18.17 days**, worst pass **28.27 days**, net **$21,800.00**; fill status **UNTESTED**.
- **Best trusted (TESTABLE) result:** **20x$5,000 — goal 5%, stop 1.0%, hold 180m**, 2 paycheck(s), net $15,200.00, median pass 38.12 days, worst pass 38.12 days.
- **Need from Anthony:** confirm whether to accept the best-paycheck combination even when its slot size fails the clean-fill trust rule; confirm whether the trailing version should keep the -1.0% stop (this run kept it). No new tests beyond this run; no live change was made.

## 9. Controls and limits

- Tape: whole 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Entry: ZEC keeper +2.5%/24m, $0.10 push on a $1,000 row, wait 180m, goal/stop/hold as listed per version; ZEC own round-trip spread; paper only.
- Exit tests: fixed goals 3%, 5%, 8%, 12% with stop 1.0% and hold 180m; trailing 2% from high with no fixed goal, same stop 1.0% and hold 180m. Stop first on a same-bar tie; trailing running high includes current bar high.
- Slots: $100k account; 20 x $5,000 in Step 1; 10 x $10,000 and 4 x $25,000 in Step 2 with the best Step 1 exit. One slot per trade; unused slots stay in cash; never enlarge a trade to fill idle slots.
- Tie for next slot: earliest push timestamp; exact tie lower signal_no; exits free slots before entries on the same bar.
- Money: challenge +12% before -3% floor, fee $1,000; funded starts at $100,000, principal $100,000, loss line $97,000, payout trigger $124,000, paycheck fixed $12,000, cushion 12%; he keeps 80%; pending at tape end counted as taken.
- Depth fills: order qty above 1m bar volume fills at entry bar high / exit bar low; trust rule fixed before run: >=80% clean entry bars, >=80% clean exit bars, mean drag >= -0.05%/trade, else UNTESTED.
- Step 1 best is chosen by most paychecks, then net after fees, then faster median pass.
- Untested versions show mechanical numbers only; they are not a forecast and not a reason to run them.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_zec_100k_bigger_goals_rambo.json`, `sequence_zec_100k_bigger_goals_2026_12_23.py`, this report.
