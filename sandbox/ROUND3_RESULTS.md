# Round 3 — is the one positive row a real edge, or a fluke?

Row under test: ladder goal +$2, trail 0.3%, hard cap 4%, 168h time stop, on the
5-minute continuation push entry. 117 trades, mean +$1.16, both halves positive.
Tape: 13 coins, 21 Sep–30 Nov 2026. Fee: Kraken Funded, 0.08% round trip ($0.80
per $1,000). Prints only, push accounting, no commits, live Scout untouched.
Code: `sandbox/round3.py`; logs `sandbox/logs/r3.log`.

**Verdict up front: the row does not hold up. It is a calendar-alignment
artifact, not an edge.**

## 1. Plateau test — 240 rows around the row

goal +$1.50/1.75/2.00/2.25/2.50 × trail 0.2/0.3/0.4/0.5% × cap 3.5/4.0/4.5/5.0%
× time stop 120/168/240h, all at Funded cost.

| time stop | entries | rows | positive mean | pass both halves + no top coin |
|---|---|---|---|---|
| 120h | 169 | 80 | **0** | 0 |
| **168h** | **117** | **80** | **80** | **72** |
| 240h | 78 | 80 | **0** | 0 |

- **80 of 240 rows are positive — and every one of them is at the 168h stop.**
  At T=168h the goal/trail/cap neighbourhood is a flat block (all 80 rows
  positive, means +$0.63 to +$1.39), and 72 of them also pass both halves and
  the drop-top-coin test.
- At 120h and 240h **not one row of 80 is positive**, and those 240h rows also
  have fewer than 100 trades (78 entries).
- So the ridge in goal, trail and cap is real, but the **time stop knob is a
  cliff, not a plateau**. Why: 168h is exactly one week from the tape start (21
  Sep 2026 is a Monday), so every re-entry lands just after Monday 00:00 UTC.
  Shifting the stop to 120h or 240h moves the entry grid to other hours and
  weekdays, and the edge disappears.

## 2. Month test — fails

Two ways to read "each month on its own":

**(a) The row's actual 117 trades, split by the month they entered:**

| month | trades | mean | total |
|---|---|---|---|
| Sep (21–30) | 26 | -1.05 | -27.18 |
| Oct | 52 | +2.04 | +106.13 |
| Nov | 39 | +1.44 | +56.30 |

Positive in 2 of 3 months; September negative. The tape has three months, not
four.

**(b) The rule re-run independently on each month (fresh weekly slots from the
1st):**

| month | trades | mean | total | win% |
|---|---|---|---|---|
| Sep 21–30 | 13 | +2.15 | +27.98 | 100.0 |
| Oct | 52 | **-11.38** | **-591.69** | 65.4 |
| Nov | 52 | +1.39 | +72.48 | 96.2 |

Positive in 2 of 3. **When October is run on its own from 1 October, the month
that made +$106 in the row becomes −$592** — because 1 October is a Thursday,
so the weekly entries move by three days and pick different trades. Same rule,
same month, different slot anchor, opposite result.

**(c) Four equal periods of 17.5 days, each run on its own:** 21 Sep **-1.05**,
8 Oct **-7.11**, 26 Oct **+0.70**, 12 Nov **-11.07** → positive in 1 of 4.
Fails the "3 of 4" test.

Every sub-period has 13–52 trades, under 100, so all of these are direction
only.

## 3. Coin test — passes

| row | trd | mean | median | win% | h1 | h2 | ex-top | top | share |
|---|---|---|---|---|---|---|---|---|---|
| all 13 coins | 117 | +1.16 | +2.09 | 95.7 | +0.79 | +1.61 | +0.97 | ZECUSD | 22% |
| **drop NEAR+HYPE** | **99** | **+2.39** | +2.14 | 99.0 | +2.32 | +2.49 | +2.30 | ZECUSD | 13% |
| drop ZECUSD | 108 | +0.97 | +2.08 | 95.4 | +0.66 | +1.36 | +0.77 | AVAXUSD | 27% |

Dropping NEARUSD and HYPEUSD lifts the mean to +$2.39 (99 trades — under 100, so
direction only). **Dropping each of the 13 coins in turn: positive in 13 of 13**
(worst drop AVAXUSD +$0.99, best drop NEARUSD +$1.97). **The edge is not carried
by one coin.**

## 4. The three big cap losses

| coin | entry (UTC) | entry px | exit (UTC) | exit px | move at exit | slip through -4% | fee | net | high before exit | hold |
|---|---|---|---|---|---|---|---|---|---|---|
| NEARUSD | 28 Sep 00:01 | 5.4125 | 28 Sep 04:01 | 5.1940 | **-4.037%** | **$0.37** | $0.80 | **-41.17** | +0.10% | 4h |
| HYPEUSD | 28 Sep 00:20 | 91.86 | 28 Sep 14:26 | 88.16 | **-4.028%** | **$0.28** | $0.80 | **-41.08** | +0.24% | 14h |
| NEARUSD | 2 Nov 01:37 | 4.3429 | 2 Nov 06:29 | 4.1690 | **-4.004%** | **$0.04** | $0.80 | **-40.84** | +0.02% | 5h |

The cap is a price level, not a guaranteed fill: the order fills at the first
print at or below −4%, which printed 0.004% to 0.037% through the level. That
slip is $0.04 to $0.37, plus the $0.80 round-trip fee. So −$40.80 to −$41.17. All
three trades never got near the +$2 goal (high +0.02% to +0.24%) and were still
4 to 14 hours from the cap being their only exit.

## 5. Sizing at a 1% per-trade risk cap (size 25% of the book)

Mean per $1,000 of notional is +$1.156, worst trade −$41.17.

| tier | book | notional | mean/trade | worst single trade | risk/trade | floor ($30/$300/$750/$3,000) allows |
|---|---|---|---|---|---|---|
| $1,000 | $1,000 | $250 | **+$0.29** | **-$10.29** | $10 | 3 at once |
| $10,000 | $10,000 | $2,500 | **+$2.89** | **-$102.92** | $100 | 3 at once |
| $25,000 | $25,000 | $6,250 | **+$7.22** | **-$257.31** | $250 | 3 at once |
| $100,000 | $100,000 | $25,000 | **+$28.90** | **-$1,029.23** | $1,000 | 3 at once |

The worst trade is slightly more than 1% of the book because of the slip through
the cap (1.03% instead of 1.00%).

## 6. Contest simulation — real rules, one pass through the tape

Start at the contest size; pass at +12%, fail at −3% from the starting balance,
checked at closed trades; no time limit; entry fee $20/$90/$250/$1,000; 1% risk
per trade (25% size); trades in time order, pushes only, at most 1 / 3 / 5 / 8
open at once.

| tier | slots | trades | /week | contests | pass | fail (floor) | unfinished | final book | worst low | days to target |
|---|---|---|---|---|---|---|---|---|---|---|
| all four | 1 | 29 | 2.9 | 1 | 0 | 0 | 1 | +0.56% | -0.85% | not reached |
| all four | 3 | 66 | 6.6 | 1 | 0 | 0 | 1 | +0.49% | -1.55% | not reached |
| all four | 5 | 93 | 9.3 | 1 | 0 | 0 | 1 | +2.09% | -1.21% | not reached |
| all four | 8 | 111 | 11.1 | 1 | 0 | 0 | 1 | +3.05% | -0.92% | not reached |

- **The tape is 70 days. Only one contest fits.** At every tier and every slot
  count the contest ends the tape **unfinished**: the best is +3.05% with 8
  trades open, against a +12% target.
- **The floor is never touched** (lowest book −1.55% with 3 open; the fail line
  is −3.00%).
- **Pass rate: not measurable on this tape** — 0 passes, 0 failures, 1 unfinished
  per tier. At the observed pace (mean +0.029% per trade at 25% size): 8 slots
  11.1 trades a week → about **260 days** to +12%; 5 slots 313 days; 3 slots 440
  days; 1 slot about 1,000 days. All tiers are the same in percent; only dollars
  differ, and the entry fee is $20/$90/$250/$1,000.
- The 80% profit split applies to funded-stage profits only (Kraken: the
  challenge phase pays nothing), so it does not change the contest arithmetic
  above.

## Does the row hold up as a real edge? **No.**

The flat block in goal/trail/cap at the 168h stop is real, and no single coin
carries it. But the stop knob is a cliff: 0 of 160 rows positive at 120h and
240h, and re-running the same rule on October from 1 October (a Thursday)
turns +$106 into −$592. The result exists only while entries keep landing just
after Monday 00:00 UTC each week. That is a calendar alignment, not a pattern in
the price. A 117-trade, five-losser result that turns off when the weekly grid
moves three days is exactly the fluke owner was worried about.

**The one setting I would put on paper:** none for real money. As a forward
**paper** test only, and only to watch it fail out of sample: the same ladder
(goal +$2, trail 0.3%, cap 4%, 168h), 1% risk cap (25% size), 8 trades open at
once — with a second paper copy whose entries are shifted one day off the Monday
grid, to confirm the alignment dependence before any dollar is risked.

**Tier that passes fastest: none passes on this tape** (all four are identical
in percent and end unfinished at +3.05% at best). By the rule's own pace all
four would take the same ~260 days at 8 slots; the $100,000 tier carries the
largest dollars and the same percentage.
