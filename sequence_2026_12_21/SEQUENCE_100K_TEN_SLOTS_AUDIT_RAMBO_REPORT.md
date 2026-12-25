# Audit of row 4 — direct $100,000 rung, ten $10,000 slots (Rambo)

- Created: 2026-12-23T06:10:42+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.
- **Row audited:** row 4 of the direct $100,000 run: ZECUSD keeper entry, ten slots of $10,000, goal +5%, stop -1.0%, hold 180m, immediate re-arm while the keeper signal is on, direct $100,000 rung from day one, 72 start days whole year. Original claimed net **$873,000.00**, 123 paychecks, 67/72 starts, first paycheck median 136.61 days, fees $603,000.00, fill drag $274,981.70.

## 1. Look-ahead checks

- Base keeper entries: **4446** entries; signal bar before entry bar violations: **0**; push timestamp outside entry bar: **0**; entry price outside entry bar open/high range: **0**. The keeper signal uses the 1m close at bar i; the push scan starts at bar i+1 and buys at the push price inside the entry bar.
- Base trade exits rebuilt: **4446** trades; exit before entry bar + 1: **0**; exit beyond the 180-bar hold: **0**. Exit uses only bars after the entry bar through the exit bar; stop first on same-bar tie; timeout at the last valid bar close.
- Re-arm: signal is checked at the **exit bar close** only; entry is at the **next 1m bar open O[exit_bar+1]**, never at the exit bar close. Re-arm trades created: **22390**; rearm look-ahead violations: **0**.
- **Original engine issue found:** the original row 4 engine used each trade's full-life future worst low (`worst_usd`) at entry checks and did not mark open equity every bar between entries. That is both look-ahead in the floor check and a missing same-bar loss-line check. **No earlier number from the old engine is to be trusted again.** This audit replaces it with strict bar-by-bar marks and no future worst value.

## 2. Fee count

- Challenge fees paid: **$580,000.00** = **580** challenge starts x $1,000.
- Contests passed: **193**; contests failed on floor: **382**; funded accounts opened: **193**.
- Fees charged at funded account open: **0**. A passed contest rolls into funded with no extra fee. Funded loss lines: **126**; each new challenge pays the $1,000 fee again.

## 3. 3% loss line check

- Rule: account dies when marked equity is **$97,000 or less** ($3,000 under its $100,000 start). Every open slot is marked at the bar low on every bar after its entry bar through its exit bar (entry bar low excluded, same as the tested trade rule). On a breach the account dies on that bar before exits or entries on that bar; no trade runs past the line. Realised closes are checked too.
- Floor violations after the strict check: **0**. Floor touches (challenge floor + funded loss line): **508**.

## 4. Funded rule check

- Payout target +24% of $100,000 = **$124,000**; paycheck **$12,000**; cushion after paycheck **$112,000**. Paychecks recorded: **122**. Paychecks before target: **0**; wrong paycheck amount: **0**; cushion below $112,000: **0**; lowest balance after payout: **$112,188.03**.

## 5. Cost cases — fills as used, twice as costly, half as cheaply

| Case | Depth fill multiplier | Contests passed | Paychecks | Starts with paycheck | Net cash $ | Fees $ | Net per fee $ | Fill drag $/trade | Total fill drag $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fills half as costly | 0.5x | 189 | 130 | 67/72 | $1,021,000.00 | $539,000.00 | 1.8942 | -$0.99 | -$139,489.69 |
| fills as used | 1x | 193 | 122 | 67/72 | $884,000.00 | $580,000.00 | 1.5241 | -$1.98 | -$278,706.60 |
| fills twice as costly | 2x | 184 | 82 | 67/72 | $409,000.00 | $575,000.00 | 0.7113 | -$3.98 | -$561,557.54 |

| Case | Days to first paycheck median (worst) | Funded accounts / losses | Max funded balance seen $ | Worst funded mark $ | Worst funded realised balance $ | Starts with no paycheck | Starts lost a funded account before any paycheck |
|---|---:|---:|---:|---:|---:|---:|---:|
| fills half as costly | 116.61 (281.61) | 189 / 122 | $124,360.29 | $95,149.66 | $97,050.51 | 5/72 | 47/72 |
| fills as used | 131.61 (336.61) | 193 / 126 | $124,478.10 | $94,717.55 | $97,039.12 | 5/72 | 48/72 |
| fills twice as costly | 111.61 (261.61) | 184 / 119 | $124,486.81 | $95,336.58 | $97,070.40 | 5/72 | 43/72 |

- Depth excess fills (entry bar high excess and exit bar low excess) are scaled by 0.5x, 1.0x and 2.0x; the spread is unchanged and the whole 72-start account simulation is rerun for each case. Fill drag is reported in dollars per trade and in total; no clean-share gate is used.

## 6. Worst balance, longest first paycheck, and early losses (fills as used)

- **Worst funded balance:** lowest marked funded equity **$94,717.55** (on a death bar; the account died on that bar with no further trading); lowest realised funded balance **$97,039.12**. Highest funded balance seen: **$124,478.10** (median account peak **$104,516.21**).
- **Longest time from start to first paycheck:** median **131.61 days**, worst **336.61 days**.
- **Starts that lost a funded account before any paycheck** (some later got paid): **48/72**.
- **Starts that never got a paycheck:** **5/72**; all 5 passed at least one contest, all 5 had a funded loss line, and all 5 touched a floor. Starts that lost the account and never got a paycheck: **5/72**.

## 7. Verdict

- **Does the $873,000 survive the audit?** **No.** The strict chronological recomputation gives **$884,000.00** net cash against the original **$873,000.00** (difference **$11,000.00**), with **122** paychecks against 123 and **$580,000.00** fees against $603,000.00. The original engine's future-worst entry floor check and missing per-bar open mark failed the audit. The fee, payout and look-ahead checks of the audited rebuild otherwise pass (look-ahead violations 0, payout-before-target 0, cushion-below-$112k 0, floor violations 0).
- **Cost cases:** half-cost fills **$1,021,000.00** (130 paychecks), fills as used **$884,000.00** (122 paychecks), twice-costly fills **$409,000.00** (82 paychecks).

## Limits

- Entry bar low is not used in the loss-line mark; marks start on the bar after the entry bar, matching the tested exit scan rule. Re-arm enters at the next bar open.
- The direct rung starts with the $1,000 challenge from day one before the funded account, with no lower-rung climb; open trades still open when a phase ends are dropped with the account at that bar; their fill drag is counted because they executed.
- Cost cases scale only the depth-excess fill component (entry high / exit low excess); spread and the bar-price part of fills are unchanged.

Files: `sweep_out/sequence_100k_ten_slots_audit_rambo.json`, `sequence_100k_ten_slots_audit_2026_12_23.py`, this report.
