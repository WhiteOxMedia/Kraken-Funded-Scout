# The contest starts at the push — sweep results

Written 2026-12-14. `sandbox/pushsim.py` (new engine), data from `chal.py`.
Live Scout, H's config and its state files were not touched. Backfill still
running (cursor at 9 Sep). Nothing committed.

**`sandbox/sweep.py` and `sweep_f1*.json` are superseded and must not be quoted.**
They used the old accounting, where the trade was counted from the spike entry
and a set-up that never pushed could still cost money. Every number in this file
uses the push-entry rule below.

## 0. The rule, and the proof that the engine follows it

The push is a real event with its own price. The engine builds it in this order:

1. A set-up opens on the **spike fill** (0.5% thrust bar, pullback to its
   midpoint within two bars). That position is a signal. Its profit is never
   charged to the contest balance.
2. The **push price** = spike fill x (1 + push figure / stake + cost).
3. The push fires when a bar trades at or above that price. **owner buys at
   the push price.** That is the contest entry.
4. Loss cap, arming goal, trail, clock and balance are all measured from that
   price.
5. **No push, no trade**: no win, no loss, no fee. Counted as "never pushed" and
   shown on every row below.

**Proof on one trade, every bar printed** (`python sandbox/pushsim.py --prove`):

```
spike fill      0.215100 at 2026-09-21 08:39
push level      0.215272  = spike x (1 + 0.1/1000 + 0.0007)
contest entry   0.215315  = push level x (1 + slip 0.0002)
exit            0.217729 at 2026-09-21 08:44  (trail, armed True)

engine net      +10.5122
hand arithmetic +10.5122  = (exit/entry - 1) x 1000 - 1000 x cost
difference      0.000022
PROOF OK
```

Two modelling choices I had to make, both visible above:
- the push price is the **level**, not the bar close. The phone fires at the
  level, so owner's fill is the level. A bar that spikes through it is not
  used to buy him in higher.
- a signal stays in the queue for `clock` minutes or until it is down the loss
  cap from the **spike** fill, whichever comes first. That only decides how long
  a dead signal blocks the next one. It never charges money.

Every row below is after slip: 0.02% worse on entry and exit, doubled in an hour
whose turnover is below that coin's median, plus 0.07% cost. Book $1,000, gate
off, 184 tries on the four tapes (70 August minutes, 50 September minutes,
6 December minutes, 58 five-minute weeks and months).

## 1. Loss cap before the arming goal

| cap | PASS | FAIL | UNFIN | rate | win% | trades | net | net/trade | worst | DD | run | med days | set-ups | never pushed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **-$5.00** | 25 | 34 | 125 | **25 of 184** | 58.4 | 6,515 | +3,827.91 | +0.59 | -6.94 | 106.11 | 8 | 2.5 | 17,724 | 3,241 |
| -$1.50 | 33 | 14 | 137 | **33 of 184** | 45.7 | 8,228 | +6,830.29 | +0.83 | -3.50 | 73.41 | 19 | 2.6 | 19,572 | 5,038 |
| -$3.00 | 33 | 18 | 133 | **33 of 184** | 54.4 | 7,492 | +6,226.62 | +0.83 | -4.98 | 104.15 | 16 | 2.5 | 18,677 | 4,106 |

Per tape at -$3.00: August 0/70, **September 10/50**, December 0/6,
**5m 23/58**. At -$5.00: September 6/50, 5m 19/58. Tighter wins on both tapes
that can resolve. owner's -$5.00 costs 8 passes out of 184 and a third of the
net. But the tighter cap doubles the longest losing run (8 -> 19): small losses
cluster.

## 2. Arming goal x tight trail after it

| goal | tight trail | PASS | rate | win% | net/trade | worst | DD | set-ups | never pushed |
|---|---|---|---|---|---|---|---|---|---|
| **+$2.00** | **0.15%** | 25 | **25 of 184** | 58.4 | +0.59 | -6.94 | 106.11 | 17,724 | 3,241 |
| +$2.00 | 0.30% | 21 | 21 of 184 | 48.6 | +0.48 | -6.98 | 91.57 | 17,344 | 3,156 |
| +$2.00 | 0.50% | 16 | 16 of 184 | 37.0 | +0.25 | -6.93 | 135.90 | 16,617 | 2,982 |
| +$4.50 | 0.15% | 23 | 23 of 184 | 44.8 | +0.59 | -6.99 | 114.78 | 17,374 | 3,180 |
| +$4.50 | 0.30% | 17 | 17 of 184 | 45.5 | +0.56 | -6.99 | 106.65 | 17,085 | 3,097 |
| +$4.50 | 0.50% | 15 | 15 of 184 | 39.6 | +0.34 | -6.99 | 127.17 | 16,428 | 2,954 |
| +$8.00 | 0.15% | 23 | 23 of 184 | 39.3 | +0.60 | -6.99 | 128.54 | 16,969 | 3,093 |
| +$8.00 | 0.30% | 20 | 20 of 184 | 39.7 | +0.53 | -7.01 | 118.00 | 16,807 | 3,033 |
| +$8.00 | 0.50% | 15 | 15 of 184 | 39.6 | +0.34 | -6.99 | 127.17 | 16,418 | 2,952 |

**The tight trail matters more than the goal.** 0.15% beats 0.50% by 9 passes
at every goal. The goal barely moves the pass count (25 / 23 / 23 at 0.15%):
arming late does not protect more winners, it just leaves money on the table.

## 3. Wide trail before arming

| wide trail | PASS | win% | net/trade | trades | never pushed |
|---|---|---|---|---|---|
| 0.50% | 25 | 58.4 | +0.59 | 6,515 | 3,241 |
| 0.75% | 26 | 62.7 | +0.64 | 6,775 | 3,228 |
| 1.00% | 26 | 62.8 | +0.62 | 6,933 | 3,224 |
| **none (cap alone)** | 26 | 62.8 | +0.62 | 6,933 | 3,224 |

**1.00% and "none" are identical to the cent.** Above 0.75% the wide trail never
binds, because the loss cap is always tighter. The wide trail is not a knob; the
loss cap is the real exit before arming. Set the wide trail to none and save a
parameter.

## 4. Push figure

| push | PASS | win% | trades | net/trade | med days | set-ups | never pushed |
|---|---|---|---|---|---|---|---|
| $0.10 | 25 | 58.4 | 6,515 | +0.59 | 2.5 | 17,724 | 3,241 (18%) |
| **$0.25** | 29 | 59.7 | 6,128 | +0.72 | 2.2 | 17,778 | 3,560 (20%) |
| $0.50 | 25 | 59.2 | 6,714 | +0.67 | 2.4 | 17,821 | 3,939 (22%) |

Per tape: $0.25 is September 10/50 and 5m 19/58; $0.50 is September 10/50 and
5m 15/58. **$0.25 is the only push that helps both tapes.** The win rate does
not move (58.4 -> 59.7 -> 59.2): a higher push buys a slightly better price and
loses a slightly better trade, and the two cancel.

## 5. Entry timing — wait one or two bars to confirm

| push timing | PASS | FAIL | UNFIN | win% | net/trade | set-ups | never pushed |
|---|---|---|---|---|---|---|---|
| **at once** | 25 | 34 | 125 | 58.4 | +0.59 | 17,724 | 3,241 (18%) |
| after 1 bar | **0** | 50 | 134 | 56.3 | +0.03 | 19,339 | 10,961 (57%) |
| after 2 bars | 3 | 33 | 148 | 57.4 | +0.10 | 18,407 | 10,861 (59%) |

Waiting one bar makes **57% of set-ups never push** and takes the pass count to
**0 of 184**. The win rate barely moves (58.4 -> 56.3). Plain answer: waiting
does not lift the win rate, it only loses the good entries. The move is usually
over by the next bar.

## 6. Thrust size and clock (at the settings of section 1)

| thrust | clock | PASS | win% | trades | net/trade | set-ups | never pushed |
|---|---|---|---|---|---|---|---|
| 0.5% | 30 | 26 | 57.9 | 6,654 | +0.61 | 17,908 | 3,353 |
| 0.5% | 60 | 25 | 58.4 | 6,397 | +0.59 | 17,756 | 3,259 |
| **0.5%** | **120** | 25 | 58.4 | 6,515 | +0.59 | 17,724 | 3,241 |
| 1.0% | 30 | 11 | 54.5 | 2,395 | +1.27 | 5,150 | 899 |
| 1.0% | 120 | 12 | 55.0 | 2,388 | +1.30 | 5,149 | 891 |
| 1.5% | 30 | 10 | 55.0 | 933 | +2.34 | 1,629 | 191 |
| 1.5% | 120 | 10 | 55.3 | 936 | +2.34 | 1,629 | 187 |

**Clock: dead.** 30, 60 and 120 minutes differ by 1 pass. Drop it.

## 7. Combinations of the winners

| combination | PASS | FAIL | UNFIN | win% | trades | net/trade | worst | DD | run | set-ups | never pushed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cap3.0 push.25 | **36** | 16 | 132 | 56.1 | 7,309 | +0.94 | -4.99 | 109.58 | 16 | 18,783 | 4,538 |
| cap3.0 push.25 goal4.5 | **37** | 26 | 121 | 46.7 | 6,481 | +1.02 | -5.01 | 106.31 | 18 | 18,235 | 4,424 |
| cap1.5 push.25 | 28 | 16 | 140 | 45.7 | 7,747 | +0.80 | -3.51 | 73.13 | 19 | 19,755 | 5,543 |
| cap1.5 push.25 goal4.5 | 33 | 24 | 127 | 38.0 | 7,073 | +0.91 | -3.51 | 88.69 | 19 | 19,409 | 5,459 |
| cap1.5 push.50 | 27 | 17 | 140 | 45.6 | 7,618 | +0.78 | -3.50 | 73.98 | 13 | 20,061 | 6,257 |
| cap2.5 push.25 | 32 | 25 | 127 | 51.4 | 7,483 | +0.74 | -4.51 | 92.62 | 16 | 19,119 | 4,874 |
| cap3.5 push.25 | 26 | 29 | 129 | 57.4 | 6,906 | +0.77 | -5.50 | 126.54 | 16 | 18,423 | 4,224 |
| cap3.0 push.50 | 34 | 20 | 130 | 55.5 | 7,219 | +0.87 | -5.00 | 76.93 | 9 | 18,954 | 5,069 |
| cap3.0 push.25 clock30 | 33 | 19 | 133 | 55.3 | 6,971 | +0.94 | -5.00 | 109.58 | 16 | 18,889 | 4,604 |
| cap3.0 push.25 tight.30 | 30 | 33 | 121 | 46.6 | 6,347 | +0.80 | -5.01 | 134.00 | 19 | 18,445 | 4,450 |
| cap3.0 push.25 wide0.75 | 36 | 16 | 132 | 56.1 | 7,309 | +0.94 | -4.99 | 109.58 | 16 | 18,783 | 4,538 |
| cap1.5 push.25 thrust1.0 | 16 | 6 | 162 | 40.8 | 2,609 | +1.53 | -3.51 | 60.72 | 15 | 5,276 | 1,201 |

## 8. The fill bound — read this before believing any pass count

The engine prices a stop at the stop level. The pessimistic bound prices it at
`min(stop, close)`, which is what you get if the minute that touched your stop
kept going. On the best combinations:

| combination | PASS (stop at level) | PASS (stop at close) | worst trade (bound) |
|---|---|---|---|
| cap1.5 push.25 | 28 of 184 | **0 of 184** | -$27.25 |
| cap3.0 push.25 | 36 of 184 | **0 of 184** | -$28.46 |
| cap1.5 push.25 goal4.5 | 33 of 184 | **2 of 184** | -$27.28 |
| cap1.5 push.25 thrust1.0 | 16 of 184 | **0 of 184** | -$27.10 |

The gap is the whole answer. Some minutes on these tapes move 2–3% inside the
bar, and a $3 stop cannot hold in them. A pass count of 36 and a pass count of 0
describe the same trades under two fill rules. The truth for a limit-stop book is
closer to the top row than the bottom, but I cannot tell you where, and I will
not call 36 of 184 proven while the same data gives 0 under a bound that is only
one assumption away.

## 9. owner's two beliefs, with the count

**"More trades do not help."** No — on the pass count they help.
At $0.5% thrust: 6,515 trades, **25 of 184**. At 1.0%: 2,388 trades, **12 of
184**. At 1.5%: 936 trades, **10 of 184**. Cutting 86% of the trades cuts the
passes by 60%. What is true is that each trade is worth more: +$0.59 per trade at
0.5% thrust, +$2.34 at 1.5%. Big moves pay better per trade and come too rarely
to fill the 12% target inside a month. Both things are true at once.

**"A better exit and a later push should lift the win rate."** Half yes.
Better exit: win rate **58.4% at a 0.15% trail, 48.6% at 0.30%, 37.0% at 0.50%**.
That is a 21-point lift and it is the strongest single effect in the sweep.
Later push: **58.4% at $0.10, 59.7% at $0.25, 59.2% at $0.50** — flat. A later
push buys a better price and a worse trade, and they cancel. Waiting a bar to
confirm: **56.3% and 0 of 184 passes** — it does not lift the win rate, it
deletes the entry.

## 10. The best combination across all tapes

| Setting | Value |
|---|---|
| Contest entry | at the push price, push $0.25 |
| Loss cap before arming | **-$3.00** |
| Arming goal | **+$2.00** |
| Trail after arming | **0.15%** under the high, never below the push price |
| Wide trail before arming | none (the loss cap alone) |
| Clock | 120 minutes |
| Thrust | 0.5% |
| Book | $1,000, one trade at a time, gate off |

Measured, after slip, on 184 tries:

**36 of 184 tries pass (19.6%).** A further 16 fail and 132 are unfinished at
the end of their horizon. Of the 52 tries that resolved, 36 passed (69%). Win
rate 56.1% of 7,309 trades. Net +$6,853.32, +$0.94 a trade. Worst trade -$4.99.
Worst try drawdown $109.58. Longest losing run 16. Median pass took 2.5 days.
**4,538 of 18,783 set-ups (24%) never pushed and were not traded.**

Per tape: **August minutes 0 of 70**, **September minutes 14 of 50**,
**December minutes 0 of 6**, **5m June-November 22 of 58**.

The near-tie, and I am not going to pick between them: goal +$4.50 with the same
settings gives **37 of 184**, win rate 46.7%, +$1.02 a trade, and a longer
losing run (18). One try apart is noise.

**Confidence: low.** Four reasons, in order of weight:
1. The same trades give 0 of 184 under the pessimistic fill (§8). The result
   rides on stops filling at their level.
2. **August fails at 0 of 70 and December at 0 of 6.** Two tapes say yes, one
   tape says no, one tape is too short to speak. This is not a result that
   repeats on every tape.
3. 36–37 of 184 sits exactly on one try in five, not above it. The 5m tape is
   the optimistic one (futures prices, trail seen once per 5 minutes), and it
   supplies 22 of the 36.
4. Tries overlap in time, so 36 of 184 is not a 20% chance of passing.

**The ceiling, plainly: about one try in five.** No combination in the 44 tested
settings beat 37 of 184. Tighter caps, an earlier arm, a later push, a 0.15%
trail and a 0.5% thrust all moved it inside a band of 15 to 37. Nothing here
makes the 12% target reachable before the 3% floor more than about once in five,
and under a harsh fill it is never reachable.

## 11. What is missing

- October and November real minutes. Backfill is at 9 September, about three
  hours of tape to 1 October at the measured rate. The
  September-October tape is the only minute tape where this works (14 of 50), so
  October is the test that decides whether this is real.
- A fill model better than the two bounds. Bar data cannot say where inside a
  minute a stop filled, and that is the single largest unknown here.
- A gate. Every row above is gate off. H's depth line cannot be priced on two of
  the four tapes, so it was held out.
