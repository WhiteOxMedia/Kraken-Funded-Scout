# Scout funded summary — 2026-12-23 (Rambo)

Paper only. No live rule, book, bot, console, Rainforest job or phone push was touched. All money numbers below use the whole tape from 2026-01-01 to 2026-12-23 (356.0625 days), old tape joined to fresh from 2026-09-21, unless marked **old basis**.

## 1. The keeper rule

The keeper is **ZECUSD alone** with the fast rule:

- Buy when ZEC rises **+2.5% over 24 minutes**.
- Put the row on watch at the signal close. Enter when the row shows **+$0.10** profit (the push price), waiting up to 180 minutes.
- Exit at **goal +1.50%**, **stop -1.00%**, or **hold 180 minutes**.
- One position only, no swap. ZEC pays its own round-trip spread. Slot is one full $1,000 position at the $1,000 tier.

The three-coin fast rule (ZEC + SUI + NEAR, same entry and exit, earliest push takes the slot, tie order ZEC then SUI then NEAR) is the other tested version. It made less money than ZEC alone once the money model was corrected.

## 2. The money model (corrected $1,000 basis)

Anthony corrected the funded start. The model now is:

- Each challenge costs a fee and starts fresh at the tier size. At $1,000: **$20 fee**, start **$1,000**, **+12% target ($1,120)** before the **-3% floor ($970)**. The floor is checked on the worst open mark and on the closed balance. A failed challenge pays the fee again and starts again.
- When a challenge passes, the **funded account starts fresh at $1,000**. Principal is **$1,000**. The funded loss line is 3% under that, **$970**.
- The account compounds to **+24% of principal ($1,240)**. Then it pays one paycheck of **12% of principal ($120)**. The rest stays as **12% cushion** above principal. Repeat while the account lives.
- The trader keeps **80%** of each paycheck. The payout takes 24 hours to settle. Paychecks still pending at tape end are counted as taken.

The earlier reports used the pass balance as principal. Those numbers are replaced by the corrected numbers below.

## 3. The $1,000 tier numbers

**ZEC alone, keeper, corrected $1,000 basis:** 12 challenges, 3 passes, 3 funded accounts, **13 paychecks**, **1.111 paychecks/month**, withdrawn **$1,560**, kept 80% **$1,248**, fees **$240**, net after fees **$1,008**. Quarters: Q1 0 paychecks / -$220; Q2 5 / +$460; Q3 2 / +$192; Q4 6 / +$576.

**ZEC + SUI + NEAR, corrected $1,000 basis:** 23 challenges, 8 passes, 8 funded accounts, **10 paychecks**, **0.855 paychecks/month**, withdrawn **$1,200**, kept **$960**, fees **$460**, net **$500**. Quarters: Q1 0 / -$180; Q2 5 / +$360; Q3 3 / +$208; Q4 2 / +$112.

ZEC alone wins on pace, net and Q1. Q1 still has **0 paychecks** for every version tested. The Q1 problem stays open.

## 4. The $10,000 tier numbers

ZEC alone keeper at $10,000, full $10,000 slot, fee $90, funded start $10,000, loss line $9,700, payout trigger $12,400, paycheck $1,200:

- 23 challenges, 6 passes, 6 funded accounts.
- **10 paychecks**, **0.855 paychecks/month**.
- Withdrawn **$12,000**, kept 80% **$9,600**, fees **$2,070**, net **$7,530**.
- Net per dollar of fee: **$3.64**.
- Quarters: Q1 0 / -$1,530; Q2 4 / +$3,660; Q3 3 / +$2,880; Q4 3 / +$2,520.

Depth check on the tape's own volume: **86.8%** of entry bars and **85.3%** of exit bars filled the whole order with no excess. Mean depth drag was **-0.025%** per trade. It passes the fixed trust rule, so $10,000 is **testable**.

## 5. The $25,000 and $100,000 tape limits

Both bigger tiers were tested with one full tier-sized slot, their own fees and the same corrected money rules. The tape is too thin for those full-tier orders:

- **$25,000 tier, full $25,000 slot:** only **73.8%** of entry bars and **72.0%** of exit bars filled without excess. Mean depth drag **-0.063%** per trade. It fails the fixed trust rule: 80% clean entry, 80% clean exit, mean drag no worse than -0.05%. Mechanical numbers were 8 paychecks, 0.684/month, net $13,700 on $5,500 fees, but they are **UNTESTED** and not a forecast.
- **$100,000 tier, full $100,000 slot:** only **40.8%** of entry bars and **43.0%** of exit bars filled without excess. Mean depth drag **-0.228%** per trade. It is **UNTESTED**. Mechanical numbers were 1 paycheck, 0.086/month, net **-$68,400** on $78,000 fees. Do not use those numbers to move money.

Where trust stops: the tape supports the full-tier slot up to **$10,000**. It stops between **$10,000 and $25,000** for ZEC alone on 1-minute volume. Smaller slots at $25,000 and $100,000 might change that, but no smaller-slot run was done.

## 6. What was rejected, and why

- **Q1 quiet-tape filter (old basis):** skipped trades when the prior 24-hour zero-volume share was above 25%. It did not fix Q1 (0 paychecks, -$140), cut Q2 and Q4, and fell to 0.598 paychecks/month and $475.36 net. Rejected. The Q1 problem stays open.
- **Monthly top-3 coin rotation (old basis):** picked the 3 best coins each month. It made 5 paychecks, 0.427/month, net $138.63; Q1 and Q4 had 0 paychecks. All 13 coins made 0 Q1 paychecks in the per-coin map. Rejected.
- **Candidate entry +3.5% over 48 minutes, hold 120 minutes:** made 11 paychecks, 0.940/month, net $896. The current +2.5% over 24 minutes, hold 180 minutes made 13 paychecks, 1.111/month, net $1,008. The candidate lost on pace and net. Rejected; no more ZEC entry tests.
- **80% paycheck (B):** take 80% of the funded balance at the first payout. It leaves about $249, which is below the $970 loss line, so each funded account ends at its first paycheck. It made fewer paychecks per month (ZEC+SUI+NEAR 0.427; ZEC alone 0.342) even though each paycheck was much larger. Rejected as keeper and not modeled again unless Anthony says otherwise.
- **$25,000 and $100,000 full-tier slots:** marked untested because the tape depth fails the fixed trust rule, as shown above.

## 7. One table: tested versions, wins and losses side by side

| Version | Paychecks/month | Net after fees | Fees | Quarter result (paychecks / net) |
|---|---:|---:|---:|---|
| **ZEC alone, corrected $1k, paycheck A — KEEPER** | **1.111** | **$1,008.00** | $240.00 | Q1 0/-$220; Q2 5/+$460; Q3 2/+$192; Q4 6/+$576 |
| ZEC+SUI+NEAR, corrected $1k, paycheck A | 0.855 | $500.00 | $460.00 | Q1 0/-$180; Q2 5/+$360; Q3 3/+$208; Q4 2/+$112 |
| ZEC+SUI+NEAR, corrected $1k, paycheck B (80%) — rejected | 0.427 | $3,057.16 | $940.00 | Q1 0/-$180; Q2 3/+$2,078.41; Q3 1/+$560.85; Q4 1/+$597.91 |
| ZEC alone, corrected $1k, paycheck B (80%) — rejected | 0.342 | $2,413.66 | $780.00 | Q1 0/-$220; Q2 2/+$1,316.13; Q3 1/+$759.80; Q4 1/+$557.73 |
| ZEC candidate +3.5%/48m, hold 120m — rejected | 0.940 | $896.00 | $160.00 | Q1 0/-$140; Q2 5/+$480; Q3 1/+$96; Q4 5/+$460 |
| Q1 quiet filter (old basis) — rejected | 0.598 | $475.36 | $280.00 | Q1 0/-$140; Q2 2/+$115.78; Q3 2/+$175.63; Q4 3/+$323.96 |
| Monthly top-3 rotation (old basis) — rejected | 0.427 | $138.63 | $400.00 | Q1 0/-$120; Q2 3/+$222.96; Q3 2/+$215.67; Q4 0/-$180 |
| **$10k tier, ZEC alone, corrected basis — TESTABLE** | **0.855** | **$7,530.00** | $2,070.00 | Q1 0/-$1,530; Q2 4/+$3,660; Q3 3/+$2,880; Q4 3/+$2,520 |
| $25k tier, ZEC alone, corrected basis — UNTESTED | 0.684 | $13,700.00 | $5,500.00 | Q1 0/-$5,000; Q2 2/+$4,300; Q3 2/+$4,800; Q4 4/+$9,600 |
| $100k tier, ZEC alone, corrected basis — UNTESTED | 0.086 | -$68,400.00 | $78,000.00 | Q1 0/-$24,000; Q2 0/-$39,000; Q3 0/-$4,000; Q4 1/-$1,400 |

Notes: **old basis** rows used the earlier pass-balance principal; they are shown only as rejected versions. Quarter net = kept 80% from paychecks requested in that quarter minus fees for challenges started in that quarter. The $25k and $100k rows are mechanical outputs from the depth-fill run and are marked **UNTESTED** because the tape is too thin at those full-tier slots.

## 8. What is recording on paper now

The existing paper book is:

- Book key: `watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180`
- Rule: fast rule on ZECUSD, SUIUSD and NEARUSD (+2.5% over 24m, $0.10 push, goal +1.5%, stop -1.0%, hold 180m, full $1,000 slot, earliest push, tie order ZEC, SUI, NEAR).
- Files: `sandbox/fast_zec_sui_near_paper_book_2026_12_23.md`, `sandbox/fast_zec_sui_near_paper_book_2026_12_23.json`, and the `watch_list_fast_zec_sui_near_forward` paper-forward state, tally and events files.
- Flags: `paper_only: true`, `sent: false`, `phone_push: false`, `live_config_changed: false`. It records only; it does not send phone pushes.
- The book's expected line still shows the old pass-balance test (10 paychecks, $740.95 net). The corrected keeper is ZEC alone (13 paychecks, $1,008 net), but no change was made to the book or to any live rule tonight.

No new tests were started for this summary. Let the paper books record.

## 9. Open decisions for Anthony

- Smaller slots at $25,000 and $100,000: decide whether smaller than full-tier slots are allowed, or whether a deeper tape is needed before those tiers can be tested.
- Push scaling at bigger tiers: confirm whether the push stays at $0.10 per $1,000 of order (0.01% of order) or changes with tier size.
- Q1 2026 still has 0 paychecks under every tested version: the problem stays open; no further Q1 filter tests are planned.
- 80% paycheck question: B is out as keeper unless Anthony says otherwise; do not model it again unless he asks.
- Paper book vs keeper: decide whether the existing three-coin fast paper book should stay as is or later be changed to the ZEC-alone keeper on the corrected $1,000 basis. No change was made tonight.
