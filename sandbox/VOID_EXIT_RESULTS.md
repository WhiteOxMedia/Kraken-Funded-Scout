# The exit sweep on a 168-hour horizon — and why it cannot be judged yet

Written 2026-12-14. Code: `sandbox/exits.py`, logs `sandbox/logs/ex_oct.log`,
`ex_nov.log`. Prints only, push accounting. Nothing committed. The live Scout,
H's config and its state files were not touched.

## What was run

Entry: five-minute continuation, entry on the push, 8% disaster cap, one trade at
a time. Exits swept: targets 3.0 / 3.5 / 4.0 / 4.5% as a resting **maker** limit
(0.40%), trails that start at +1 / +2 / +3% with widths 0.5 / 1.0 / 1.5 / 2.0%
(taker), a half-sold partial at the target, and time stops at 48 / 72 / 168 hours.
**276 rows**, each priced twice: spot Tier 1 and Kraken+.

## The result, in one number

**October produced 3 entries. November produced 0.**

| tape | entries for a 168h hold |
|---|---|
| October, 3 coins, 14 days | **3** |
| November, 6 coins, 5 days | **0** — a 7-day window does not fit in a 5-day tape |

Sample rows from the 276 (all have 3 trades):

| target | trail | width | time | trd | hit% | median Tier 1 | median Kraken+ |
|---|---|---|---|---|---|---|---|
| 3.0% | 1% | 0.5% | 168 | 3 | **0** | -9.74 | **+5.86** |
| 3.0% | 1% | 1.0% | 168 | 3 | 0 | -14.74 | +0.86 |
| 3.0% | 1% | 2.0% | 168 | 3 | 0 | -26.14 | -10.54 |
| 4.5% | 3% | 2.0% | 168 | 3 | 0 | -56.81 | -41.21 |

- **rows with 100 or more trades: 0 of 276**
- rows with a positive median at spot Tier 1: **0 of 276**
- rows with a positive median at Kraken+: 16 of 276 — on 3 trades each

## Why the sample is this small, in arithmetic

A 168-hour hold allows **one trade per coin per week**, because only one position
can be open at a time.

- 14 days × 3 coins → at most 6 trades. Got 3 (some windows did not fit).
- 5 days × 6 coins → 0 trades, because 5 days is shorter than the hold.
- **100 trades on one coin → 700 days, about 23 months.**
- **100 trades on 13 coins → 54 days, about two months.**
- The 13-coin tape is 71 days (21 Sep – 30 Nov) → about **130 trades**. It can
  judge this rule. The October and November tapes cannot.

## The maker fill

Every target from 3.0% to 4.5% had a **0% hit rate** on the three October entries.
Not one target filled, so the 0.40% maker fee was never applied: every trade left
by trail or by the clock at the 0.80% taker rate. The maker pricing is correct in
the code and has **no effect on any row in this file**, because nothing reached a
target.

## The Kraken+ column

Kraken+ charges no fee and leaves only the spread, which the tape cannot measure;
it is charged as 0.02% a side, the same stand-in used for slippage. Under that
assumption 16 rows show a positive median, the best at +$5.86 a trade. **On three
trades that is noise, not a finding.** It is worth noting only because it is the
first positive figure this work has produced at a fee a real person can pay.

## The answer

- **Best exit combination on the three trades available:** target 3.0%, trail from
  +1% with a 0.5% width, 168-hour time stop. **Median net −$9.74 at spot Tier 1,
  +$5.86 at Kraken+.**
- **Trade count: 3.** To judge it needs **23 months on one coin or about two
  months on the 13 coins**.
- **Whether taking the run instead of handing it back turns the rule positive is
  not yet knowable.** The three trades lean that way and nothing more than lean.
  The 13-coin tape is the first tape long enough to answer it, and it lands in
  about two hours.
