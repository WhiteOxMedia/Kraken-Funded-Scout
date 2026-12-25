# The ratio: run against loss

Written 2026-12-14. Code: `sandbox/ratio.py`, raw rows in
`sandbox/ratio_results.json`. Prints only. owner's accounting: the contest
starts at the push, no push means no trade and no loss. Every tape is reported on
its own. Nothing committed. The live Scout, H's config and its state files were
not touched. The collection waiter kept running.

**Every row in this file carries the ratio next to win rate, net per trade and
pass count.**

Definitions:

- **run** — the highest price above the entry, before the stop or the clock. The
  target is not applied to this measure, so a target cannot cap it and make the
  ratio circular.
- **loss** — the median realised loss per losing trade, in dollars on the stake.
- **ratio** — median run in dollars ÷ median loss in dollars.
- **target** — a fixed share of the typical run measured on the **calibration
  tape** (SOL Aug: 0.665% at a 0.2% spike, 1.097% at 0.5%), then applied to
  every other tape. Never fitted to the tape it is tested on.
- **stop** — a multiple of that coin's own median fall below the entry in the
  hour after a push.
- **passes** — a try is one 24-hour window, flat stake, one trade at a time,
  book $1,000, pass at $1,120, fail at $970.

## 2. Each coin's own noise

| coin | tape | print step (spread proxy) | median fall below entry, 1h | stop 1.5× | stop 2× | stop 3× |
|---|---|---|---|---|---|---|
| XBTUSD | Oct | 0.0008% | 0.521% | 0.782% | 1.042% | 1.563% |
| ETHUSD | Oct | 0.0018% | 0.447% | 0.670% | 0.894% | 1.341% |
| SOLUSD | Oct | 0.0099% | 0.608% | 0.913% | 1.217% | 1.825% |
| XBTUSD | Nov | 0.0009% | 0.410% | 0.614% | 0.819% | 1.229% |
| ETHUSD | Nov | 0.0024% | 0.626% | 0.939% | 1.253% | 1.879% |
| SOLUSD | Nov | 0.0115% | 0.666% | 0.999% | 1.332% | 1.998% |
| ADAUSD | Nov | 0.0011% | 0.673% | 1.010% | 1.347% | 2.020% |
| ARBUSD | Nov | 0.0000% | 0.910% | 1.365% | 1.820% | 2.731% |
| OPUSD | Nov | 0.0000% | 1.047% | 1.571% | 2.094% | 3.141% |

**Caveat that matters:** the print tape holds trades, not quotes. The "spread
proxy" above is the median step between prints less than one second apart, which
is nearly zero. **The true spread is not in this data and was not measured.**
The usable number is the median fall below the entry, which is 0.41%–1.05%
depending on the coin. All stops below are multiples of that.

## 3. Target as a share of the measured run

Stop at 2× noise, stake $1,000, family b (limit at the pullback low).

| tape | spike | target 30% | RATIO | net | target 50% | RATIO | net | target 70% | RATIO | net | stall control RATIO / net |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SOL Aug | 0.2% | 0.199% | 0.96 | -0.67 | 0.332% | 0.96 | -0.19 | 0.465% | 0.96 | +0.34 | 4.26 / +0.71 (0.5%) |
| SOL Aug | 0.3% | 0.218% | 1.00 | -0.38 | 0.364% | 1.00 | +0.16 | 0.510% | 1.00 | +0.57 | — |
| **SOL Aug** | **0.5%** | 0.329% | 1.66 | +0.88 | 0.548% | **1.66** | **+1.99** | 0.768% | 1.66 | **+3.85** | 4.26 / +0.71 |
| Oct 3 coins | 0.2% | 0.199% | 0.59 | -0.84 | 0.332% | 0.59 | -1.22 | 0.465% | 0.59 | -1.48 | 2.37 / -4.07 |
| Oct 3 coins | 0.3% | 0.218% | 0.69 | -0.86 | 0.364% | 0.69 | -1.65 | 0.510% | 0.69 | -1.63 | — |
| Oct 3 coins | 0.5% | 0.329% | 0.62 | -1.24 | 0.548% | 0.46 | -2.85 | 0.768% | 0.46 | -3.46 | — |
| Nov 6 coins | 0.2% | 0.199% | 0.80 | -1.35 | 0.332% | 0.80 | -0.86 | 0.465% | 0.80 | -0.54 | 1.79 / -2.32 |
| Nov 6 coins | 0.3% | 0.218% | 0.49 | -2.20 | 0.364% | 0.49 | -1.72 | 0.510% | 0.66 | -1.38 | — |
| Nov 6 coins | 0.5% | 0.329% | 0.48 | -4.00 | 0.548% | 0.47 | -4.46 | 0.768% | 0.48 | -4.37 | — |

The target share barely moves the ratio, because the ratio is set by the run and
the loss, and the target only decides how much of the run is kept. On SOL Aug a
wider take always pays more (+0.34, +0.57, +1.99, +3.85 as the target rises),
which says the target is too small, not too large. On the other tapes it loses at
every size.

## 4. Stop multiple

0.5% spike, target 50%, stake $1,000.

| tape | 1.5× noise | RATIO | net | stop% | 2× noise | RATIO | net | stop% | 3× noise | RATIO | net | stop% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SOL Aug | 0.886% | **1.72** | +1.00 | 25 | 1.181% | 1.66 | +1.99 | 15 | 1.772% | 1.14 | **+3.23** | 5 |
| Oct 3 coins | — | 0.59 | -2.72 | 55 | — | 0.46 | -2.85 | 45 | — | 0.57 | -3.00 | 27 |
| Nov 6 coins | — | 0.61 | -2.82 | 45 | — | 0.47 | -4.46 | 45 | — | 0.33 | -5.21 | 25 |

**A wider stop raises the net and lowers the ratio.** At 3× noise the stop is
hit only 5% of the time and the net is best (+$3.23), but the ratio falls to 1.14
because the one loss that does happen is $18.60. The two measures point in
opposite directions; the ratio is the better guide, and at 1.5×–2× it still never
reaches 2.0 outside the single August tape.

## 5. Stake

0.5% spike, stop 2× noise, target 50%.

| tape | $250 net | $500 net | $1,000 net | RATIO at all three | passes |
|---|---|---|---|---|---|
| SOL Aug | +0.50 | +1.00 | +1.99 | **1.66 / 1.66 / 1.66** | 0 of 19 |
| Oct 3 coins | -0.71 | -1.43 | -2.85 | **0.46 / 0.46 / 0.46** | 0 of 14 |
| Nov 6 coins | -1.12 | -2.23 | -4.46 | **0.47 / 0.47 / 0.47** | 0 of 5 |

**The stakes changes nothing but the size.** The ratio is identical at all three
stakes and the net is exactly proportional. The pass count is zero at every stake
on every tape. A smaller stake does not rescue a losing rule, and here there is
no rule to rescue on two of three tapes.

Note also that **nothing passes a try anywhere in this file.** With +$2 a trade
and 20 trades in 19 days, the book moves about +$40, which is +4%, and a try needs
+12%. The old grid's passes came from 15,552 combinations on one tape, not from
edge.

## 6. owner's multiple, as a number

Family b, 0.2% spike, stop 2× noise, target 50% of run, filter: keep a set-up
only if its run was at least *m* × 0.11%.

| m | SOL Aug: set-ups / RATIO / net | Oct: set-ups / RATIO / net | Nov: set-ups / RATIO / net |
|---|---|---|---|
| 1× | 220 / 5.90 / -0.22 | 213 / 0.78 / +0.26 | 181 / 0.87 / +0.66 |
| 2× | 208 / 6.38 / +0.04 | 201 / 0.76 / +0.92 | 167 / 0.88 / +1.77 |
| 3× | 199 / 7.03 / +0.22 | 176 / 0.76 / +2.34 | 160 / inf / +2.42 |
| 4× | 192 / 7.43 / +0.33 | 158 / inf / +2.42 | 150 / inf / +2.42 |
| 5× | 185 / 7.33 / +0.33 | 139 / inf / +2.42 | 146 / inf / +2.42 |
| 6× | 176 / 7.64 / +0.42 | 123 / inf / +2.42 | 140 / inf / +2.42 |
| 8× | 149 / 8.34 / +0.53 | 99 / inf / +2.42 | 119 / inf / +2.42 |

**This sweep cannot pick a multiple, and I will not pretend it does.** The filter
uses the run, which is known only after the trade closes. At 4× and above it
removes **every losing trade** — that is why the ratio goes to infinity and the
net freezes at +$2.42. Those rows are not results; they are the definition of the
filter showing through.

The tradeable version of the same question is the spike size, because that is
known before entry. Room available, as a multiple of the 0.11% cost:

| spike | SOL Aug | Oct | Nov | set-ups per month |
|---|---|---|---|---|
| 0.2% | 11.1× | 6.0× | 10.3× | ~1,000 |
| 0.3% | 11.6× | 6.2× | 8.6× | ~300 |
| 0.5% | 19.2× | 5.5× | 6.1× | ~55 |
| 1.0% | — | — | — | ~4 |

**owner's five is met everywhere and at every size.** The market offers 5× to
19× the cost in room. Room is not what is missing. The ratio stays at 0.5–1.7
because the loss is of the same order as the room: a stop of 1–2% against a run
of 0.6–2.1%. The data does not pick five or any other multiple, because no
multiple of the cost fixes the loss.

## 1. Where the ratio ended

| tape | best row | RATIO | net | win% | stop% | passes |
|---|---|---|---|---|---|---|
| SOL Aug | 0.5% spike, stop 2× noise, **stall exit** | **4.26** | +0.71 | 45.0 | 10 | 0/19 |
| SOL Aug | 0.5% spike, stop 2× noise, target 70% | 1.66 | +3.85 | 85.0 | 15 | 0/19 |
| SOL Aug | 0.5% spike, stop 3× noise, target 50% | 1.14 | +3.23 | 95.0 | 5 | 0/19 |
| Oct 3 coins | 0.3% spike, stop 2× noise, target 30% | 0.69 | -0.86 | 82.8 | 17 | 0/14 |
| Nov 6 coins | 0.2% spike, stop 2× noise, target 30% | 0.80 | -1.35 | 83.6 | 14 | 0/5 |

The stall exit gives the highest ratio (4.26) because it almost never takes the
full stop: its median loss is $5.00 instead of $12.70. Its net is worse than the
70% target (+0.71 against +3.85). **A high ratio with a small loss and a small
net is not a better rule; both numbers must be read together.** On the widest
tape the best ratio is 0.69 and the net is negative.

## 7. The 13-coin tape

Not in yet. The waiter is live (`printcollect.py --wait`) and the backfill cursor
was at 15 Sep when this was written; the gate is 1 October. Three rows are queued
to run on it the moment it lands, all on SOL Aug:

1. 0.5% spike, stop 2× coin noise, target 70% of run — net +$3.85, ratio 1.66.
2. 0.5% spike, stop 3× coin noise, target 50% of run — net +$3.23, ratio 1.14.
3. 0.5% spike, stop 2× coin noise, stall exit — ratio 4.26, net +$0.71.

All three rest on **20 trades on one coin**. The tape is what decides whether they
are real.
