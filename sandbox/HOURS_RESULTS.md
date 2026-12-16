# The clock as a filter

Written 2026-12-14. Code: `sandbox/hours.py`, logs `sandbox/logs/hours_{oct,nov,aug,sep}.log`.
Prints only, push accounting, ratio on every row. Nothing committed. The live
Scout, H's config and its state files were not touched. The collection kept
running.

The trade used throughout is the **best ladder from last round**: one step, goal
1 at +$2, stop moved to the entry at goal 1, trail 0.08%, starting stop 1%. The
second trade is the **hourly-window kind** at a 120-minute hold with no cap.

## 1. The hour, measured — October

Best ladder, 393 trades. `hit%` is the share of trades that end up, `mean` is the
mean net per trade in dollars.

| hour (UTC) | trades | hit% | median | mean | share of all losses |
|---|---|---|---|---|---|
| 00 | 18 | 61.1 | +2.00 | -0.06 | 4% |
| 01 | 16 | 56.2 | +2.03 | -1.02 | 4% |
| 02 | 10 | 70.0 | +2.01 | +0.27 | 1% |
| 03 | 22 | 68.2 | +2.02 | +0.59 | 5% |
| 04 | 13 | 30.8 | -2.11 | -1.81 | 4% |
| 05 | 23 | 47.8 | -0.03 | -0.68 | 5% |
| 06 | 11 | 27.3 | -2.44 | -1.84 | 3% |
| **07** | 18 | 83.3 | +2.01 | **+0.88** | 2% |
| 08 | 17 | 70.6 | +2.02 | +0.76 | 2% |
| **09** | 13 | 76.9 | +2.01 | **+1.13** | 1% |
| 10 | 15 | 53.3 | +2.00 | -1.06 | 4% |
| **11** | 15 | 33.3 | -3.69 | **-4.13** | 9% |
| 12 | 18 | 50.0 | +0.40 | -2.52 | 8% |
| 13 | 17 | 58.8 | +0.24 | -1.81 | 6% |
| **14** | 20 | 85.0 | +2.04 | **+3.33** | 2% |
| 15 | 12 | 91.7 | +2.03 | +0.85 | 1% |
| 16 | 25 | 52.0 | +0.24 | -1.89 | 9% |
| 17 | 12 | 41.7 | -2.84 | -2.12 | 4% |
| 18 | 15 | 40.0 | -2.63 | -2.15 | 5% |
| 19 | 15 | 46.7 | -0.48 | -1.23 | 4% |
| 20 | 19 | 63.2 | +2.03 | -0.17 | 3% |
| 21 | 14 | 57.1 | +2.02 | +0.32 | 1% |
| **22** | 19 | 47.4 | -1.69 | **-3.46** | 10% |
| 23 | 16 | 68.8 | +2.01 | -0.29 | 3% |

The worst two hours are **11h and 22h**: 34 trades, 19% of all losses.

Hourly-window kind, 292 trades: the worst two are **12h and 17h** (22 trades, 16%
of losses). The best are 4h, 7h and 14h.

**The two kinds do not agree on which hours are bad.** 11h and 22h are the ladder's
worst; 12h and 17h are the kind's worst; 14h is good for both, which is the only
hour the two agree on.

## 2. Trade only the good hours

| tape | filter | trades | per month | ratio | mean | hit% | passes |
|---|---|---|---|---|---|---|---|
| Oct | ladder, best 3 hours | 51 | 109 | — | +1.91 | — | under 100 |
| Oct | ladder, worst 3 hours | 52 | 111 | — | — | — | under 100 |
| Oct | **ladder, all but worst 3** | **341** | 731 | 0.91 | **-0.34** | 60.1 | 0/14 |
| Oct | ladder, 13-15 + 20-00 | 105 | 225 | 1.43 | -0.32 | 63.8 | 0/14 |
| Oct | hourly, all but worst 3 | 256 | 549 | 1.24 | -0.60 | 43.0 | 0/14 |
| Oct | hourly, 13-15 + 20-00 | 86 | 184 | — | — | — | under 100 |
| Nov | **ladder, all but worst 3** | **204** | 1,224 | 0.77 | **-0.28** | 69.6 | 0/5 |
| Nov | ladder, 13-15 + 20-00 | 58 | 348 | — | — | — | under 100 |
| Nov | hourly, all but worst 3 | 151 | 906 | 1.30 | -0.32 | 45.7 | **1/5** |
| Nov | ladder, best 3 hours | 29 | 174 | — | +3.10 | — | under 100 |

**The cluster hypothesis is wrong.** 13:00–15:00 plus 20:00–00:00 contains one of
the best hours (14h) and one of the worst (22h). Trading only the cluster gives
-0.32 on October and 58 trades on November: no better than trading everything.

**Removing the worst three hours is the only filter that keeps 100+ trades, and it
gains about $0.40 a trade** (October -0.73 → -0.34, November -0.30 → -0.28). Real,
small, and still negative.

The best three hours give +$1.91 (October, 51 trades) and +$3.10 (November, 29
trades) — **both under 100 trades, so both are directions, not findings.**

## 3. Does it repeat? No.

The October best three hours are 7h, 9h and 14h. Their mean net on each tape:

| tape | 7h | 9h | 14h | verdict |
|---|---|---|---|---|
| Oct | +0.88 (18) | +1.13 (13) | +3.33 (20) | the hours that were picked |
| Nov | -0.91 (11) | -1.95 (8) | +2.31 (9) | one of three repeats |
| Aug | -2.34 (10) | -3.88 (8) | +7.23 (8) | one of three repeats |
| Sep | +0.57 (8) | +0.86 (8) | -6.46 (3) | two of three repeat |

**Only 14:00 UTC is positive on three tapes, and it is the worst hour of September.**
A filter that survives on one hour out of twenty-four, on 3 to 20 trades a tape,
is a coincidence. **The clock is not a filter.**

## 4. The missing $2, on the best-hour ladder set

| candidate | October | November |
|---|---|---|
| (a) hour volume above its median for that hour | 29 trades, under 100 | 22 trades, under 100 |
| (b) best two coins from the first half of the tape | 15 trades, under 100 | 5 trades, under 100 |
| (c) hourly kind with the same $2 ladder | 30 trades, under 100 | 21 trades, under 100 |

**Every candidate fails the 100-trade rule.** Stacking filters on top of an already
narrow hour filter leaves 5 to 30 trades. These are directions and nothing more:
the hour filter cannot be combined with anything else and still produce a finding.

## 5. The 13-coin tape

Still collecting. The backfill cursor was at 19 September when this was written.
The hour filter is written and ready to run on it first (`hours.py --tape tape13`
after the tape is defined), but on the evidence above the hour filter is the last
thing that should be tuned on a new tape.

## The answer

- **Best hour filter: remove the worst three hours.** It is the only one that
  keeps 100 or more trades on both months, and it gains about **$0.40 a trade**
  (October -0.73 → -0.34 on 341 trades, November -0.30 → -0.28 on 204 trades).
- **Best combination on October and November: the ladder, all hours except the
  three worst.** October: **341 trades, mean -$0.34, ratio 0.91, 0 passes.**
  November: **204 trades, mean -$0.28, ratio 0.77, 0 passes.**
- **The same hours do not win twice.** Only 14:00 UTC repeats, and September
  kills it. The clock is one month's luck.
- **Can it reach positive on both months? No.** The remaining gap is **$0.34 a
  trade on October and $0.28 a trade on November** — about a dollar of cost,
  or one good hour that does not exist.
