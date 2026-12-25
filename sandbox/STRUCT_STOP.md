# The structural stop

Written 2026-12-14. Code: `sandbox/structstop.py`, log `sandbox/logs/struct.log`.
Prints only. owner's accounting: the contest starts at the push. The ratio
(median run ÷ median loss) is on every row. Nothing committed. The live Scout, H's
config and its state files were not touched. The collection waiter kept running.

The stop is the coin's own tick plus its median print step under the low the
set-up was built on — 0.0017% to 0.099% of price, depending on the coin, not a
multiple of the noise.

| coin | tick | print step | structural stop |
|---|---|---|---|
| SOLUSD | 0.0100 | 0.0100 | 0.018–0.027% |
| XBTUSD | 0.1000 | 0.60–0.70 | 0.0009–0.0011% |
| ETHUSD | 0.0100 | 0.04–0.05 | 0.0021–0.0027% |
| ADAUSD | 0.0000 | 0.00 | 0.0017% |
| ARBUSD | 0.0001 | 0.00 | 0.0598% |
| OPUSD | 0.0001 | 0.00 | 0.0987% |

## 1. Structural stop against the noise stops

Depth 100% (the pullback low), target 50% of the calibration run, $1,000.

**0.2% spike**

| tape | stop | trd | loss $ | RATIO | win% | stop% | net |
|---|---|---|---|---|---|---|---|
| SOL Aug | structural | 242 | **2.37** | 0.82 | 38.8 | 61 | -0.54 |
| SOL Aug | 1.5x noise | 242 | 11.06 | 0.96 | 77.7 | 22 | -0.59 |
| SOL Aug | 2x noise | 242 | 14.02 | 0.91 | 85.5 | 14 | +0.06 |
| SOL Sep | structural | 124 | 2.35 | 0.44 | 29.0 | 71 | -1.00 |
| SOL Sep | 1.5x noise | 124 | 11.00 | 0.74 | 79.0 | 21 | -0.40 |
| Oct 3 coins | structural | 245 | 2.26 | 0.60 | 31.8 | 68 | -0.78 |
| Oct 3 coins | 2x noise | 245 | 12.46 | 0.54 | 72.7 | 22 | -1.33 |
| Nov 6 coins | structural | 201 | 2.38 | 0.51 | 31.3 | 69 | -1.09 |
| Nov 6 coins | 1.5x noise | 201 | 12.21 | 0.92 | 76.6 | 20 | -0.97 |

**0.5% spike**

| tape | stop | trd | loss $ | RATIO | win% | stop% | net |
|---|---|---|---|---|---|---|---|
| SOL Aug | structural | 20 | 2.32 | **1.72** | 45.0 | 55 | +0.73 |
| SOL Aug | 1.5x noise | 20 | 11.08 | 1.74 | 80.0 | 20 | +1.45 |
| SOL Aug | 2x noise | 20 | 13.87 | 1.53 | 90.0 | 10 | +2.74 |
| Oct 3 coins | structural | 11 | 2.32 | **0.73** | 9.1 | 91 | -1.81 |
| Oct 3 coins | 1.5x noise | 11 | 10.09 | 0.52 | 45.5 | 55 | -3.53 |
| Nov 6 coins | structural | 20 | 2.51 | 0.70 | 25.0 | 75 | -1.04 |
| Nov 6 coins | 1.5x noise | 20 | 12.36 | 0.55 | 55.0 | 45 | -3.60 |

**The structural stop cuts the median loss by a factor of five** ($12 to $2.3) and
**the ratio does not improve at the 0.2% spike — it gets worse.** The win rate
falls from 77–86% to 29–39%. A small loss with a 30% win rate is a smaller
version of the same coin flip.

At the 0.5% spike it is competitive (1.72 against 1.74 on August) and clearly
better than the noise stops on October and November — but it is still below 1.0
there, so it is a smaller loss, not a working rule.

## 2. Does the tight stop buy a bad win rate silently? Yes.

Share of structural stops that happen **before the price ever reaches +0.3%**:

| tape | 0.2% spike | 0.5% spike |
|---|---|---|
| SOL Aug | **96%** | 73% |
| SOL Sep | **95%** | — |
| Oct 3 coins | **98%** | 70% |
| Nov 6 coins | **99%** | 93% |

Share of pushes followed by a new low within one minute: **22–40%** at the 0.2%
spike, 15–45% at the 0.5% spike.

**The entry is too early.** At the 0.2% spike the stop is not protecting a trade;
it is inside the same noise pocket the entry sits in. Only about one stop in
twenty happens after the trade has earned anything. This is not a stop problem and
a wider stop does not cure it — the fix is a later entry, which is part 3.

## 3. The later limit

Limit at 25%, 50% and 75% of the way down the spike, structural stop under the
limit price. Fill rate is against all set-ups.

**0.2% spike**

| tape | depth | filled | fill rate | loss $ | RATIO | win% | stop% | net |
|---|---|---|---|---|---|---|---|---|
| SOL Aug | 25% | 227 | 92% | 2.31 | 0.60 | 34.4 | 66 | -0.71 |
| SOL Aug | 50% | 232 | 94% | 2.32 | 0.67 | 37.9 | 62 | -0.57 |
| SOL Aug | 75% | 239 | 97% | 2.36 | 0.77 | 38.1 | 62 | -0.57 |
| SOL Aug | 100% | 242 | 98% | 2.37 | 0.82 | 38.8 | 61 | -0.54 |
| Oct | 25% | 223 | 86% | 2.26 | 0.49 | 28.3 | 72 | -0.94 |
| Oct | 100% | 245 | 95% | 2.26 | 0.60 | 31.8 | 68 | -0.78 |
| Nov | 25% | 183 | 86% | 2.38 | 0.65 | 33.3 | 67 | -1.08 |
| Nov | 100% | 201 | 95% | 2.38 | 0.51 | 31.3 | 69 | -1.09 |

**0.5% spike**

| tape | depth | filled | fill rate | loss $ | RATIO | win% | stop% | net |
|---|---|---|---|---|---|---|---|---|
| SOL Aug | 25% | 20 | 95% | 2.37 | 0.97 | 35.0 | 65 | +0.01 |
| **SOL Aug** | **50%** | **20** | **95%** | **2.36** | **2.07** | **50.0** | **50** | **+1.08** |
| SOL Aug | 75% | 20 | 95% | 2.43 | 1.42 | 35.0 | 65 | 0.00 |
| SOL Aug | 100% | 20 | 95% | 2.32 | 1.72 | 45.0 | 55 | +0.73 |
| Oct | 25% | 10 | 91% | 2.31 | 0.12 | 10.0 | 90 | -1.62 |
| Oct | 50% | 10 | 91% | 2.31 | 0.22 | 0.0 | 100 | -2.33 |
| Nov | 25% | 15 | 75% | 2.27 | 0.31 | 20.0 | 80 | -1.13 |
| Nov | 50% | 17 | 85% | 2.52 | 0.31 | 23.5 | 76 | -1.01 |

**One row clears the 2.0 target: SOL August, 0.5% spike, 50% depth, ratio 2.07,
net +$1.08, 20 trades.** Every other depth on every other tape is below 1.0. The
fill rate barely moves with depth (86–98%), so the deeper limit buys a better
price almost free — but it does not buy a working trade.

## 4. One re-entry

| tape, spike, depth | first only | re-entry, no cooldown | re-entry, owner's rule |
|---|---|---|---|
| SOL Aug 0.2%, 100% | -0.54 (242) | -0.68 (455), re -0.83 | -0.60 (389), re -0.69 |
| SOL Aug 0.2%, 50% | -0.57 (232) | -0.82 (438), re -1.10 | -0.79 (365), re -1.18 |
| SOL Aug 0.5%, 50% | **+1.08** (20) | +0.17 (38), re -0.85 | **+0.78** (33), re +0.31 |
| SOL Aug 0.5%, 100% | +0.73 (20) | -0.39 (38), re -1.63 | -0.22 (35), re -1.48 |
| Oct 0.2%, 50% | -1.00 (226) | -0.92 (417), re -0.83 | -0.94 (322), re -0.78 |
| Nov 0.2%, 50% | -0.99 (187) | -1.04 (345), re -1.11 | -0.97 (273), re -0.94 |

**A second try at the same low does not pay. It doubles the loss.** The re-entry
trades lose between $0.69 and $1.63 on every row but one. **owner's two-hour wait
after a loss is better than no cooldown** — it keeps 15–40% of the re-entries out
and improves the number in almost every row — but both are worse than not
re-entering at all, except on the single August 0.5% row.

## 5. The long window, on the prints already collected

The full 13-coin tape is not in: the backfill cursor was at 15 September and the
gate is 1 October. But `prints.db` already holds **6 of the 13 coins inside the
21 Sep - 30 Nov window**, with uneven start dates (SOL from 21 Sep, BTC and ETH
from 24 Oct, ADA, ARB and OP from 7 Nov). `sandbox/tape13.py` ran on that. It is
**6 coins, not 13**, and it is not the tape that decides the family.

| row | trd | loss $ | RATIO | win% | net | passes |
|---|---|---|---|---|---|---|
| low, 0.5%, 2x noise, 70% target | 31 | 13.06 | 0.48 | 45.2 | -4.03 | 0 of 70 |
| low, 0.5%, 3x noise, 50% target | 31 | 17.73 | 0.41 | 61.3 | -4.14 | 0 of 70 |
| low, 0.5%, 2x noise, stall | 31 | 3.48 | **1.80** | 16.1 | -2.98 | 0 of 70 |
| **structural, 50% depth** | 27 | **2.34** | 0.33 | 14.8 | -1.50 | 0 of 70 |

Same story on a longer window: the structural stop gives the smallest loss and
**87% of its stops still fire before the trade gains 0.3%**. The stall exit keeps
the best ratio (1.80) and still loses money, because its win rate is 16%.

When the full tape lands, `python sandbox/tape13.py` reruns these four rows with
no change to the settings.

## The answer

- **Smallest honest median loss: $2.26** (October, structural stop, 0.2% spike),
  which is 0.23% of the stake. **The ratio it gives is 0.60** and the net is
  -$0.78 a trade: a small loss alone does not make a ratio.
- **Smallest loss that pairs with a ratio above 2.0: $2.36**, on SOL August at the
  0.5% spike and 50% depth. **Ratio 2.07, net +$1.08 a trade, 20 trades.**
- **Does the structural stop make this family tradeable? No.** It makes the loss
  five times smaller and the ratio does not improve at the 0.2% spike, because
  96–99% of the stops happen before the trade gains 0.3%. The entry, not the
  stop, is what fails.
