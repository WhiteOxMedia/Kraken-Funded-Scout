# How often does a fresh $1,000 reach +12% before -3%?

> **North star (2026-12-25).** This contest pass is a prerequisite step, not
> the goal. The goal is recurring funded-account paychecks after passing:
> consecutive funded wins (2+), survival of the fixed 0.97 × P funded floor,
> and keeping the initial drawdown buffer by skipping the 1st funded paycheck
> (Policy B, ~1.24 × P after the first win). Funded win target = +24% of P;
> paycheck = 12% gross / 9.6% net. Rank on chronological forward paths only,
> never reshuffled Monte Carlo.

Written 2026-12-14. `sandbox/chal.py` (new), `sandbox/sim.py`, `sandbox/sim5.py`.
Nothing live was touched. Backfill kept running. Nothing committed.

This is owner's question in counts: *"how many times does it reach +12%
without ever reaching the -3% from the start?"* That is the Kraken Funded
challenge shape: $1,000 book, pass at $1,120, fail at $970.

## 0. One try, written down exactly

- **Book:** a fresh $1,000.00. No earlier trades. No trade borrowed from
  another run, another tape or the live book.
- **Start:** one stated minute (1m tapes) or one stated bar (5m tape). Nothing
  before the start counts.
- **Rules:** one exit rule and one gate, fixed for the whole try.
- **End:** at once, at the first **closed** trade whose balance is
  - **>= $1,120.00 -> PASS**
  - **<= $970.00 -> FAIL**
  - or at the end of the try's horizon if neither has happened ->
    **UNFINISHED**, reported with its balance at that moment.
- **Equity:** the balance is read at every closed trade. An open position that
  is under water is not read. So a try can dip below $970 inside a trade and
  still be counted as alive. The worst single closed trade per rule is in the
  tables; at $1,000 stake it reached -$32 on the September minutes, which is
  more than the whole 3% floor. One trade can end a try.
- **No averaging:** each try is one path. Tries overlap in time on purpose;
  overlapping tries are not independent draws, so read the counts, not a
  "probability".

Tape and start choices:

| Tape | Tries | One try per |
|---|---|---|
| 1m Aug 13-31 | 70 | day (starts 00:00, 12:00 UTC) and rolling 3-day block (block start, +24 h) |
| 1m Sep 21-Oct 5 | 50 | same |
| 1m Dec 11-14 | 6 | same (only one 3-day block fits) |
| 5m Jun 1-Nov 13 | 58 | week (Mon 00:00, Thu 00:00) and month (1st, 16th) |

184 tries per rule. Cost is the same 0.07% round trip as every earlier run.
Slip is 0.02% worse on entry and exit, doubled in an hour whose turnover is
below that coin's median.

**The gate needs depth history, and depth history starts 21 Sep.** So the gate
is printed `n/a` on the August minute tape (0 of 19 days covered) and it can
only bite on 52 of the 5m tape's 165 days. Gate-on rows on the 5m tape are
mostly gate-off rows in disguise. That is not hidden in the tables below.

## 1. Tape: 1-minute August (13-31 Aug, 19 days, 13 coins, 70 tries)

| rule | gate | tries | PASS | FAIL | UNFIN | pass rate | med days in PASS | med trades in PASS |
|---|---|---|---|---|---|---|---|---|
| H | off | 70 | 0 | 4 | 66 | **0 of 70** | - | - |
| trail only | off | 70 | 0 | 5 | 65 | **0 of 70** | - | - |
| trail only $500 | off | 70 | 0 | 0 | 70 | **0 of 70** | - | - |
| H + slip | off | 70 | 0 | 9 | 61 | **0 of 70** | - | - |
| trail only + slip | off | 70 | 0 | 14 | 56 | **0 of 70** | - | - |
| trail only $500 + slip | off | 70 | 0 | 2 | 68 | **0 of 70** | - | - |
| any rule | **on** | - | - | - | - | **n/a, no depth before 21 Sep** | - | - |

Best balance reached in any August try: **$1,048.80** with H's exit. Nobody got
near $1,120 in 24 hours or 72 hours on 13 coins.

## 2. Tape: 1-minute September (21 Sep - 5 Oct, 14 days, 40 coins, 50 tries)

| rule | gate | tries | PASS | FAIL | UNFIN | pass rate | med days in PASS | med trades in PASS |
|---|---|---|---|---|---|---|---|---|
| H | on | 50 | 0 | 9 | 41 | **0 of 50** | - | - |
| H | off | 50 | 0 | 13 | 37 | **0 of 50** | - | - |
| trail only | on | 50 | 1 | 0 | 49 | **1 of 50** | 1.5 | 68 |
| trail only | off | 50 | 13 | 3 | 34 | **13 of 50** | 1.9 | 84 |
| trail only $500 | on | 50 | 0 | 0 | 50 | **0 of 50** | - | - |
| trail only $500 | off | 50 | 2 | 0 | 48 | **2 of 50** | 2.9 | 138 |
| H + slip | on | 50 | 0 | 17 | 33 | **0 of 50** | - | - |
| H + slip | off | 50 | 0 | 28 | 22 | **0 of 50** | - | - |
| trail only + slip | on | 50 | 0 | 9 | 41 | **0 of 50** | - | - |
| trail only + slip | off | 50 | 4 | 15 | 31 | **4 of 50** | 1.7 | 84 |
| trail only $500 + slip | on | 50 | 0 | 0 | 50 | **0 of 50** | - | - |
| trail only $500 + slip | off | 50 | 0 | 2 | 48 | **0 of 50** | - | - |

This is the best minute tape by far, and the gate is the reason the count
collapses: with H's depth line on, 1 of 50 trail-only tries passes and it is
the only one that resolves at all. With the gate off, 13 of 50 pass and 3 fail.

## 3. Tape: 1-minute December (11-14 Dec, 3 days, 43 coins, 6 tries)

| rule | gate | tries | PASS | FAIL | UNFIN | pass rate | med days in PASS | med trades in PASS |
|---|---|---|---|---|---|---|---|---|
| H | on | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| H | off | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| trail only | on | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| trail only | off | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| trail only $500 | on | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| trail only $500 | off | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| H + slip | off | 6 | 0 | 1 | 5 | **0 of 6** | - | - |
| trail + slip | off | 6 | 0 | 0 | 6 | **0 of 6** | - | - |
| trail $500 + slip | off | 6 | 0 | 0 | 6 | **0 of 6** | - | - |

Best balance reached: **$1,050.53** (trail only, gate off). With the gate on,
December fires **no trade at all** in a 24-hour or 72-hour try: 87 of 107
coin-days are under H's depth line at $1,000.

**This tape cannot answer the question.** Three days, 6 tries, one 3-day block.
A 12% move inside three days is a completely different test from 12% inside a
month: it needs a burst, not an edge. Do not quote any December pass rate.

## 4. Tape: 5-minute June - November (1 Jun - 13 Nov, 165 days, 30 coins, 58 tries)

| rule | gate | tries | PASS | FAIL | UNFIN | pass rate | med days in PASS | med trades in PASS |
|---|---|---|---|---|---|---|---|---|
| H | on | 58 | 0 | 49 | 9 | **0 of 58** | - | - |
| H | off | 58 | 0 | 46 | 12 | **0 of 58** | - | - |
| trail only | on | 58 | 22 | 19 | 17 | **22 of 58** | 2.2 | 87 |
| trail only | off | 58 | 25 | 18 | 15 | **25 of 58** | 2.2 | 81 |
| trail only $500 | on | 58 | 16 | 6 | 36 | **16 of 58** | 3.8 | 146 |
| trail only $500 | off | 58 | 17 | 5 | 36 | **17 of 58** | 3.7 | 140 |
| H + slip | on | 58 | 0 | 54 | 4 | **0 of 58** | - | - |
| H + slip | off | 58 | 0 | 56 | 2 | **0 of 58** | - | - |
| trail only + slip | on | 58 | 18 | 28 | 12 | **18 of 58** | 2.4 | 95 |
| trail only + slip | off | 58 | 18 | 30 | 10 | **18 of 58** | 2.4 | 92 |
| trail only $500 + slip | on | 58 | 10 | 17 | 31 | **10 of 58** | 3.6 | 143 |
| trail only $500 + slip | off | 58 | 10 | 18 | 30 | **10 of 58** | 3.6 | 143 |

The gate changes almost nothing here because 113 of the 165 days have no depth
history. Read the gate-off rows and treat the gate-on rows as the same test
with a partially applied filter.

**H's exit passed 0 of 184 tries on every tape.** It fails 46 of 58 on this
tape: a $1.50 stop turns a 12% run into a long line of small losses. Trail-only
is the only rule that ever passes, and it passes on this tape more than
anywhere else.

## 5. Does $500 a trade pass more often than $1,000? No. It fails less often.

| Tape | trail $1,000 | trail $500 | slip: $1,000 | slip: $500 |
|---|---|---|---|---|
| 1m Aug | 0 of 70 | 0 of 70 | 0 of 70 | 0 of 70 |
| 1m Sep | **13 of 50** | 2 of 50 | **4 of 50** | 0 of 50 |
| 1m Dec | 0 of 6 | 0 of 6 | 0 of 6 | 0 of 6 |
| 5m Jun-Nov | **25 of 58** | 17 of 58 | **18 of 58** | 10 of 58 |
| **all tapes** | **38 of 184** | 19 of 184 | **22 of 184** | 10 of 184 |

Fewer tries pass at $500 on every tape. Half size does not win.

What half size does: it stops losing. On the 5m tape with the gate off, trail
only at $1,000 resolves 43 times (25 pass, 18 fail); at $500 it resolves 22
times (17 pass, 5 fail). The pass share of resolved tries goes from **58% to
77%**. With slip it is 18 of 48 (37%) and 10 of 28 (36%) - no gain at all, just
fewer resolutions.

So the answer to "does smaller size win by reaching the target slowly, or by
never touching the floor" is: **by never touching the floor, and it usually
does not arrive at all.** The same tape with the same rule:

| | $1,000 | $500 |
|---|---|---|
| median days inside a PASS | 2.2 | 3.7 |
| median trades inside a PASS | 81 | 140 |
| tries that never resolved (UNFINISHED) | 15 of 58 | 36 of 58 |

At $500 the clock, not the floor, ends 62% of tries. That is not a pass.

## 6. Which tape is too small or too short to answer honestly

- **December minutes: cannot answer.** 3 days, 6 tries, 4 usable days of
  horizon. 12% in three days is a different test from 12% in a month. It needs
  burst luck; a month needs a repeatable edge. Report December as "no answer".
- **August minutes: weak.** 19 days, 13 coins, no depth history, so no gate
  test, and 0 passes from 70 tries. It says the quiet list of 13 coins cannot
  make 12% in a day or three days near 13 August. It does not say trail-only
  fails in general.
- **September minutes: the honest minute tape.** 14 days, 40 coins, depth on 13
  of 14 days, 50 tries. 13 of 50 pass without slip, 4 of 50 with slip.
- **5m tape: the largest, and the most optimistic.** It is the only tape with
  enough trades to resolve most tries, and it has three faults that all favour
  a pass: prices are perpetual-swap prices, not spot; a trail touch is only
  seen once per 5 minutes and is priced at the trail level; and the volume
  figure is an hourly number cut into twelve, so the thin-hour slip cannot be
  applied. Its 25 of 58 is an upper bound, not a centre.
- **Never merged.** 1m and 5m counts stay in separate tables. Nothing here
  borrows a live-book trade.

## 7. The one sentence

**H's exit passed 0 of 184 tries, trail-only at $1,000 passed 38 of 184 (25 of
58 on the 5m Jun-Nov tape, 13 of 50 on the Sep 21-Oct 5 minute tape), and
trail-only at $500 passed 19 of 184 and never once passed with slip; after slip
the best count for any rule is 22 of 184, so the challenge is passed before the
floor roughly one time in five at best, and one time in eight with the slip we
believe.**

## 8. What is still missing

- October and November real minutes. Backfill cursor is at 6 Sep. When it
  reaches 1 October, rerun this file unfixed: the September tape is the only
  minute tape with a real gate, and October is the month that decides.
- An equity path inside a trade. Right now a try can sit under $970 inside a
  trade and survive.
- A gate that works before 21 Sep. Without depth history, "gate on" is a word,
  not a test, on the August minutes and on Jun-Aug of the 5m tape.
