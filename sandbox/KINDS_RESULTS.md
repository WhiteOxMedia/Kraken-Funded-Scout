# Four kinds of trade, time-boxed, no price stop

Written 2026-12-14. Code: `sandbox/kinds.py`, log `sandbox/logs/kinds.log`.
Prints only. owner's accounting: the push must fire, or there is no trade. The
ratio (median run ÷ median loss) is on every row. Nothing committed. The live
Scout, H's config and its state files were not touched. The collection kept
running.

The rule for this round: **no result counts on fewer than 100 trades, and none
counts on one coin.** Rows below the bar are marked as direction, not finding.

## The push gate

Every kind signals on a print. A trade exists only if price then rises the push
amount ($0.25 on $1,000 plus cost) above that print within 60 minutes. Of the
moments where a trade could actually be taken:

| tape | kind | signals | moments tested | pushed | never pushed | push rate |
|---|---|---|---|---|---|---|
| SOL Aug | cont5 | 29,403 | 451 | 186 | 265 | 41% |
| SOL Aug | range30 | 15,677 | 275 | 151 | 124 | 55% |
| SOL Aug | hourly | 5,024 | 218 | 151 | 67 | 69% |
| SOL Aug | trend | 3,072 | 381 | 163 | 218 | 43% |
| Oct 3 coins | cont5 | 146,374 | 2,994 | 401 | 2,593 | 13% |
| Oct 3 coins | hourly | 26,140 | 1,453 | 292 | 1,161 | 20% |

**The push is not the filter; time is.** Almost every signal eventually pushes.
What limits trades is that one trade is open at a time, so a 120-minute hold
allows only about 150 trades in nineteen days on one coin.

## 1. The time-boxed continuation

Entry on the push print after a five-minute high break. No price stop.

| hold | trd | ratio | win% | net | worst | drawdown |
|---|---|---|---|---|---|---|
| 15 min | 721 | 2.30 | 30.7 | -1.04 | -65.79 | 750 |
| 30 min | 511 | 2.81 | 36.6 | -0.85 | -62.99 | 437 |
| 60 min | 319 | 3.88 | 40.8 | -0.52 | -59.23 | 268 |
| **120 min** | **186** | **4.59** | **51.1** | **+0.49** | -34.20 | 123 |

Longer is better on every measure. Twelve minutes of holding does not pay for
0.22% of cost; two hours does.

**The disaster cap, reported separately as risk control:**

| hold | cap | trd | ratio | win% | net | worst | drawdown | capped out |
|---|---|---|---|---|---|---|---|---|
| 120 | none | 186 | 4.59 | 51.1 | +0.49 | -34.20 | 123 | 0% |
| 120 | -$15 | 192 | 4.64 | 48.4 | +0.32 | -16.60 | 106 | 12% |
| 120 | -$25 | 186 | 4.57 | 50.5 | +0.48 | -26.59 | 109 | 2% |

The cap does its job: the worst trade falls from -$34 to -$17 and the drawdown
falls by a sixth. It costs $0.17 a trade. **It does not make the rule profitable
or safe** — a drawdown of $106 against a $30 floor still ends the challenge.

## 2. All four kinds, 120-minute hold, no cap

| tape | kind | trd | ratio | win% | net | worst | drawdown |
|---|---|---|---|---|---|---|---|
| SOL Aug (1 coin) | cont5 | 186 | 4.59 | 51.1 | **+0.49** | -34.20 | 123 |
| SOL Aug | range30 | 151 | 4.61 | 45.7 | **+0.81** | -31.99 | 88 |
| SOL Aug | hourly | 151 | 4.04 | 45.7 | **+0.95** | -27.66 | 68 |
| SOL Aug | trend | 163 | **4.95** | 47.9 | **+0.29** | -35.72 | 104 |
| SOL Sep (1 coin) | cont5 | 147 | 4.21 | 39.5 | -1.25 | -25.65 | 237 |
| SOL Sep | range30 | 118 | **5.45** | 43.2 | -1.23 | -28.25 | 185 |
| Oct 3 coins | cont5 | **401** | 3.40 | 31.7 | -1.94 | -52.58 | 778 |
| Oct 3 coins | range30 | 307 | 3.53 | 33.9 | -1.75 | -52.08 | 548 |
| Oct 3 coins | hourly | 292 | 3.41 | 39.4 | -1.27 | -43.85 | 371 |
| Oct 3 coins | trend | 327 | 3.62 | 37.0 | -1.94 | -49.80 | 634 |
| Nov 6 coins | cont5 | 228 | **4.95** | 38.6 | -2.41 | -48.43 | 550 |
| Nov 6 coins | range30 | 187 | 4.11 | 40.1 | -1.79 | -54.66 | 362 |
| Nov 6 coins | hourly | 161 | 4.88 | 43.1 | -1.46 | -51.80 | 239 |
| Nov 6 coins | trend | 188 | 4.57 | 36.2 | -2.47 | -44.82 | 470 |

**The ratio passes everywhere — 3.4 to 5.5 — and the money is positive only on
August.** That is a new and important fact: the ratio is built from medians, and
here the median trade wins while the mean loses. The damage is a fat **left** tail:
single trades of -$48 to -$66. This family does not need a few big wins; it is
being destroyed by a few big losses, which is exactly what a time exit leaves open.

Every drawdown here is between $68 and $778 on a $1,000 book whose floor is
-$30. **No row in this table could have been traded through the challenge.**

## 3. Set-ups per month, all coins on the tape

| tape | cont5 | range30 | hourly | trend |
|---|---|---|---|---|
| SOL Aug | 46,426 | 24,753 | 7,933 | 4,851 |
| Oct 3 coins | 313,659 | 126,276 | 56,014 | 14,846 |

## 4. The control

The 0.5% pullback-limit at 50% depth, structural stop, same stake:

| tape | trd | ratio | win% | net |
|---|---|---|---|---|
| SOL Aug | 20 | 2.07 | 50.0 | +1.08 |
| Oct 3 coins | 10 | 0.22 | 0.0 | -2.33 |
| Nov 6 coins | 17 | 0.31 | 23.5 | -1.01 |

**This is a direction, not a finding.** It has 20 trades at best, and the round's
rule forbids calling it good. It was the only row that ever cleared 2.0, and it
does so on one coin with twenty trades.

## 5. The 13-coin tape

Still not in. The backfill cursor was at 15 September and moves about seven tape
days an hour, so it reaches 1 October in roughly **two hours**. The pull then
takes about **two and a half hours**. The tape should be complete in **four to
five hours**.

First run on it: the trend pullback and the five-minute continuation at a
120-minute hold, no cap, then the same with the -$15 cap, then the 0.5%
pullback-limit control. `sandbox/tape13.py` already carries the control; the two
branch rows are a small edit to it when the prints land.

## The answer

**Which of the four kinds has the best ratio over 100 trades or more?** The
**trend pullback** — price above its 60-minute average, a 0.2% dip, entry on the
first print back above the average: **ratio 4.95 on 163 trades (August), 3.62 on
327 trades (October), 4.57 on 188 trades (November).** It is the most consistent
ratio of the four on a real sample.

**Its net per trade on the widest tape: -$1.94** (October, three coins, 14 days,
327 trades). The best net on that tape is the hourly momentum row at **-$1.27**.

**Is any of this tradeable yet? No.** The time-boxed kinds give a good ratio and
lose money on every tape but one, because the exit that fixes the stop problem
leaves the loss tail wide open.
