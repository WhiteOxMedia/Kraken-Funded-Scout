# Run above the entry — the number that pays

Written 2026-12-14. Code: `sandbox/mfe.py`, results in `sandbox/mfe_results.json`.
Prints only. owner's accounting: the contest starts at the push, no push means
no trade and no loss. Every tape is reported on its own. Nothing committed. The
live Scout, H's config and its state files were not touched. The backfill ran
throughout (cursor 14 Sep when this was written).

## The correction first

`GRID_RESULTS.md` said the best combination made **+$1.61 a trade**. That number
is wrong and I withdraw it. The grid counted a trade's net only if the try had
not yet resolved, so every trade after a pass or a fail was dropped — the
measure truncated losses. Measured without that truncation, the same settings
(family b, spike 0.2%, push $0.25, stake $1,000, cap $5.00, goal never,
clock 240) make **-$0.46 a trade over 242 trades**. The pass count of 13 of 70
stands; the money number does not.

## What is measured now

For every set-up, from the push:

- **run** — the highest price above the entry, in percent, seen before the trade
  is closed by the cap or the clock. Nothing after the close counts.
- **plain exit** — cap $5.00, clock 240 minutes, no trail, no goal.
- **stall exit** — the same, plus leave when price falls 0.15% below the highest
  **close** of the move so far.
- **the bar** — 3 × (round trip + slip) = 3 × 0.11% = **0.33%**.

Each set-up is measured on its own: no queue, no cooldown, no shared balance, so
the numbers are per-trade and not per-book. 102 set-up/spike/tape rows.

## 1. Run distance, by set-up and spike

SOL prints, 13–31 Aug (1 coin, 19 days, 70 tries). `clear%` is the share of
set-ups whose run reaches 0.33%.

| set-up | spike | set-ups | run median | run p75 | clear% | net plain | net stall | win plain | win stall |
|---|---|---|---|---|---|---|---|---|---|
| s0 current | 0.2% | 246 | **0.221%** | 0.996% | 45.1 | -2.36 | -2.73 | 18.9 | 18.0 |
| s0 current | 0.3% | 87 | 0.208% | 0.665% | 43.7 | -3.80 | -3.04 | 12.6 | 19.5 |
| s0 current | 0.5% | 21 | 0.421% | 0.877% | 52.4 | -4.55 | -2.65 | 4.8 | 28.6 |
| **b limit** | 0.2% | 246 | **0.665%** | 1.748% | 63.2 | -0.46 | -0.58 | 27.3 | 34.3 |
| **b limit** | 0.3% | 87 | 0.728% | 1.352% | 67.9 | -1.78 | **+0.35** | 21.4 | 42.9 |
| **b limit** | 0.5% | 21 | **1.097%** | **3.238%** | 70.0 | **+0.19** | **+0.83** | 25.0 | 40.0 |
| c green bar | 0.2% | 246 | 0.550% | 1.364% | 60.4 | -1.40 | -1.21 | 23.3 | 27.8 |
| c green bar | 0.3% | 87 | 0.440% | 1.244% | 58.5 | -2.72 | -0.88 | 18.3 | 34.1 |
| c green bar | 0.5% | 21 | 0.219% | 0.792% | 40.0 | -5.01 | -2.93 | 5.0 | 25.0 |

Same shape on the other tapes. Family b's run median: 0.593% / 0.409% / 0.399%
at the 0.2% spike on October coin-tapes; family s0's is 0.186% / 0.149%.

**The entry distance is the run.** Family b's limit sits 0.118% below the spike
high and its run median is 0.665%. Family s0 sits 0.001% below the high and its
run median is 0.221% — exactly 3× less. So the old `dist` number and this one
say the same thing; the run is the tradeable version of it.

## 2. How many set-ups clear the bar

**44 of 102 rows** have a median run of 0.33% or more. But only **7 of 102** rows
have positive net per trade with the plain hold, and only **4 of 102** with the
stall exit.

The run is big enough. **The loss is the same size as the run.** One loss costs
0.66% of the stake (a $5.00 cap on $1,000 plus costs). The typical run for the
best set-up is 0.665%. So a single loss cancels the median entire win. That is
why the fat tail of the run distribution does not show up in the money: the
p75 of 1.748% is real, but at a 27% win rate most wins are far below it.

## 3. Spike size: the family owner believes in

Set-ups found per tape, all coins, at each spike (1-minute prints):

| spike | sol-aug | sol-sep | bcs-oct | bcs-nov | per month |
|---|---|---|---|---|---|
| 0.2% | 246 | 126 | 258 | 212 | ~1,000 |
| 0.3% | 87 | 23 | 91 | 72 | ~300 |
| 0.5% | 21 | 0 | 11 | 20 | ~55 |
| 1.0% | 2 | 0 | 0 | 2 | ~4 |
| **1.5%** | **0** | **0** | **0** | **0** | **0** |
| **2.0%** | **0** | **0** | **0** | **0** | **0** |
| **3.0%** | **0** | **0** | **0** | **0** | **0** |

The 1.5%, 2% and 3% spikes **do not occur at all** in 38 tape-days and 8 coin
tapes. There is no sample to measure, so there is nothing to test at those sizes
on 1-minute prints.

At 1.0% there are **4 set-ups in total**: 2 on SOL August, 2 on the November
tape. Their runs: 0.250%, 0.164%, 1.120% (SOL); 0.156%, 0.048%, 0.000%, 0.000%,
0.351%, 0.180% (November, per family). Every one is a sample of one trade. Net
per trade is **-$6.60 to -$7.20** except two single trades (+7.84 and -5.81).

## 4. Plain 240 minutes against the stall exit

Variants agree with the user's guess: the stall exit keeps more of the run.

| measure | plain 240 | stall 0.15% |
|---|---|---|
| rows where it pays more | 31 of 102 | **71 of 102** |
| rows with positive net/trade | 7 of 102 | 4 of 102 |
| best with 20+ trades | **+$0.19** (SOL b 0.5%) | **+$0.83** (SOL b 0.5%) |

The stall exit wins on average about **$0.60 a trade** and lifts the win rate
from 25.0% to 40.0% on the best row. It is the better exit of the two. It is
still not enough: its best result on 20+ trades is +$0.83 on one coin for
nineteen days, and it is negative on October (ETH b 0.2%, -$0.86 over 85 trades)
and on November (ETH b 0.2%, -$1.30 over 40 trades).

## 5. Best per tape, 20 trades or more

| tape | best plain | best stall |
|---|---|---|
| SOL Aug (19 d, 1 coin) | SOL b 0.5% **+0.19** (20 trd, run 1.097%) | SOL b 0.5% **+0.83** (20 trd) |
| SOL Sep (14 d, 1 coin) | SOL b 0.2% -2.64 (123 trd) | SOL b 0.3% -0.91 (23 trd) |
| Oct (14 d, 3 coins) | ETH b 0.3% **-0.33** (41 trd) | ETH b 0.2% -0.86 (85 trd) |
| Nov (4.2 d, 6 coins) | ADA b 0.2% -0.92 (38 trd) | ETH b 0.2% -1.30 (40 trd) |

## 6. The verdict

**The wick-scalp branch, as a 1%-or-larger spike, is dead on this market.**

The condition the user set is met: no set-up with a spike of 1% or more shows a
median run of 0.33% on a sample larger than one trade. But the reason is not
that the run is too small — it is that **the wick does not happen**. Four wick
set-ups in 38 tape-days, and zero at 1.5%, 2% and 3%. A rule cannot be validated
on four trades, and those four lose $6.60 to $7.20 each.

**What to test instead: capture, not the wick.** The run is already there at
0.2–0.5% spikes — median 0.4% to 1.1%, top quarter up to 3.2%. What is missing
is the ratio of the run to the loss:

> median run ÷ median loss. Today: 0.665% ÷ 0.66% = **1.0**. It must be **2.0**
> or more before any exit can pay.

So the next test is the loss size, not the entry: a stop sized to each coin's own
spread instead of a flat $5.00 on $1,000, and an exit that takes a fixed share of
the measured run. Test on the full 13-coin print tape, which is collecting now.
If the run-to-loss ratio cannot be pushed to 2.0 by a wider stop and fewer
trades, then no set-up in this family is worth trading and the next thing to
build is not a scalp at all.

## 7. Collection

`python sandbox/printcollect.py --wait` is running now. It checks the gate every
5 minutes and starts by itself when the backfill passes 1 October. Then it pulls
21 Sep – 30 Nov for the 13 coins: **~6,700 calls, about 2.5 hours** at 1.4 s per
call, writing only to `prints.db`, and it pauses if the backfill heartbeat goes
stale. I will report when the tape is in.
