# The left tail, and the ladder

Written 2026-12-14. Code: `sandbox/tail.py`, logs `sandbox/logs/tail_oct.log` and
`tail_nov.log`. Prints only, push accounting, ratio on every row. Nothing
committed. The live Scout, H's config and its state files were not touched. The
collection kept running.

Entries are the 120-minute continuation (five-minute high break, entry on the
push). **The entry list is the same for every ladder, so only the exit changes and
the comparison is clean.** The run is measured once per entry over the whole hold,
so the ratio stays comparable across ladders.

Only October (3 coins) and November (6 coins) appear here. August and SOL alone
are directions and are left out.

## 1. The tail as numbers

| measure | October (393 trades) | November (225 trades) |
|---|---|---|
| worse than -$5 | 85 (21.6%) | 66 (29.3%) |
| worse than -$10 | 34 (8.7%) | 33 (14.7%) |
| worse than -$20 | 9 (2.3%) | 12 (5.3%) |
| worse than -$40 | 2 (0.5%) | 2 (0.9%) |
| the worst 1% of trades | 3 trades, 10% of all losses | 2 trades, 8% of all losses |
| net of every trade | -596 | -506 |

**The worst five, October tape:**

| coin | time (UTC) | net |
|---|---|---|
| SOLUSD | 05 Nov 13:45 | -52.00 |
| SOLUSD | 29 Oct 22:31 | -48.27 |
| ETHUSD | 29 Oct 22:22 | -26.74 |
| SOLUSD | 28 Oct 23:57 | -24.54 |
| ETHUSD | 05 Nov 12:56 | -23.47 |

**The worst five, November tape:**

| coin | time (UTC) | net |
|---|---|---|
| ETHUSD | 08 Nov 20:31 | -47.88 |
| ARBUSD | 10 Nov 14:54 | -41.31 |
| ADAUSD | 08 Nov 20:30 | -36.24 |
| ARBUSD | 10 Nov 06:11 | -33.84 |
| SOLUSD | 10 Nov 14:36 | -33.29 |

They are not random: 20:30–00:00 UTC and 13:45–14:54 UTC. The first is the
European close, the second the United States open.

**What a cap on the net would do** — an estimate only, not a real stop:

| cap | October net | per trade | November net | per trade |
|---|---|---|---|---|
| -$5 | -78 | -0.20 | **+51** | **+0.23** |
| -$10 | -332 | -0.84 | -181 | -0.80 |
| -$20 | -516 | -1.31 | -365 | -1.62 |
| -$40 | -576 | -1.46 | -497 | -2.21 |

**Do not believe the +$0.23.** A cap on the net assumes the trade is worth its
best moment until it ends. A real stop ends the trade there: the price often
comes back, and the stop has already taken the loss. Part 3 measures the real one,
and the real 0.5% stop on November gives **-1.83 a trade**, not +0.23.

## 2. owner's ladder, searched fully

**1,024 ladders were run on each tape** (2,048 in total): 4 step counts × 4 goals
× 4 stop moves at goal 1 × 4 trails × 4 starting stops. All 1,024 produced 100 or
more trades, so all qualified.

**October — best twenty by mean, top of the table:**

| steps | goal 1 | move at goal 1 | trail | start stop | trd | ratio | mean | median | win% | worst | dd | passes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | +$2 | entry | 0.08% | 1% | 393 | 0.83 | **-0.73** | **+2.00** | 58.0 | -10.70 | 295 | **0** |
| 1 | +$2 | half | 0.08% | 1% | 393 | 0.83 | -0.73 | +2.00 | 58.0 | -10.70 | 295 | 0 |
| 1 | +$2 | quarter | 0.15% | 1% | 393 | 0.83 | -0.73 | +2.00 | 58.0 | -10.70 | 295 | 0 |
| 1 | +$2 | entry | 0.30% | 1% | 393 | 0.83 | -0.73 | +2.00 | 58.0 | -10.70 | 296 | 0 |
| 1 | +$2 | entry | 0.50% | 1% | 393 | 0.83 | -0.74 | +1.99 | 58.0 | -10.70 | 297 | 0 |
| 3 | +$2 | entry | 0.08% | 1% | 393 | 0.83 | -0.81 | +2.00 | 58.0 | -10.70 | 327 | 0 |

**November — best four:**

| steps | goal 1 | move at goal 1 | trail | start stop | trd | ratio | mean | median | win% | worst | dd | passes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | +$4 | entry | 0.08% | 1% | 225 | 0.77 | **-0.30** | **+1.48** | 56.0 | -10.70 | 127 | **0** |
| 4 | +$4 | half | 0.08% | 1% | 225 | 0.77 | -0.30 | +1.48 | 56.0 | -10.70 | 127 | 0 |
| 4 | +$4 | quarter | 0.08% | 1% | 225 | 0.77 | -0.30 | +1.48 | 56.0 | -10.70 | 127 | 0 |
| 4 | +$4 | unchanged | 0.08% | 1% | 225 | 0.77 | -0.30 | +1.48 | 56.0 | -10.70 | 127 | 0 |

**The ladder is a real improvement and it is not enough.** On October it lifts the
mean from -$1.94 to -$0.73 (+$1.21 a trade) and turns the median trade from a loss
into +$2.00. On November it lifts the mean from -$2.41 to -$0.30 (+$2.11 a trade)
and the median to +$1.48. **Every one of the 1,024 ladders is still negative on
both tapes.**

Two facts worth keeping: the **1% starting stop** is in every good row — a wider
start (2%, 3%) or the -$15 cap is never in the top twenty. And the stop move and
the trail **barely matter**: rows with all four moves and all four trails sit in
the top twenty with the same numbers. What matters is the goal being taken, not
how the stop then follows.

Passes are **0 on both tapes by arithmetic**: the drawdown is $127 to $295 on a
$1,000 book whose floor is -$30. The book reaches the floor long before any pass.

## 3. One hard cap, all four kinds, 120-minute hold

| tape | kind | 0.5% cap | 1.0% cap | 2.0% cap |
|---|---|---|---|---|
| October | five-minute break | -1.72 | -1.70 | -1.85 |
| October | 30-min range break | -1.56 | -1.79 | -1.55 |
| October | hourly window | **-1.28** | **-1.22** | **-1.23** |
| October | trend pullback | -1.83 | -1.81 | -1.71 |
| November | five-minute break | -1.83 | -1.67 | -1.92 |
| November | 30-min range break | -1.74 | -1.69 | -1.61 |
| November | hourly window | -1.44 | **-1.06** | **-1.23** |
| November | trend pullback | -1.68 | -2.03 | -2.39 |

All rows have 100 or more trades. The cap moves the mean by about **$0.20 a
trade** against no cap — a fifth of what the ladder gains. A cap that takes the
loss ends the trade; the ladder waits for a goal before it takes anything, and
that is the difference.

## 4. The winner, October and November only

**The ladder wins, and it wins on both tapes.** Best cap on October is -$1.22;
best ladder is -$0.73. Best cap on November is -$1.06; best ladder is -$0.30.

**But the best ladder is not the same ladder on the two tapes** — one step and a
+$2 goal on October, four steps and a +$4 goal on November. That is two settings
from 2,048, which is what a search over a thousand rows looks like when there is
no edge: the winner is the luckiest row, not a stable rule.

## 5. The one line

**The tail can be capped — the ladder recovers $1.21 to $2.11 a trade and makes
the median trade a winner — but it cannot recover the $2.00 to $2.50 the set-up
needs, so no row in this file makes money.**

## The answer

- **Best ladder:** one step, goal 1 at **+$2**, stop moved to **the entry** at
  goal 1, trail 0.08%, starting stop **1%**. October: **393 trades, median
  +$2.00, mean -$0.73, ratio 0.83, 0 passes.**
- Best on November: four steps, goal 1 at **+$4**, stop to the entry, trail
  0.08%, start 1% — **225 trades, median +$1.48, mean -$0.30, ratio 0.77,
  0 passes.**
- **No ladder and no cap reaches a positive mean on either tape.** The 13-coin
  tape is still the last chance, and it would need to move the mean by a dollar
  or more in the right direction to change this answer.
