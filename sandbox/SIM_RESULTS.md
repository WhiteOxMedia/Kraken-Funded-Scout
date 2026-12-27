# Trail-only, tested and put under a floor

> **WRONG - superseded 2026-12-14 01:25 UTC.** The engine dropped any trade that
> never gained $0.10 at the clock, for free, which inflated every trail-only
> number here (worst case b0 W1: +$339.67 was really -$32.55 once fixed).
> Correct numbers: `sandbox/DEC_RESULTS.md`. Kept only as a record of the floor
> test.

Written 2026-12-14 00:52 UTC. Replaces the earlier single-window note.
`sandbox/sim.py` trades the sandbox's own minute bars; no trade is borrowed.

Rules kept from Book H (read from `paper_books.py`, never imported): a 0.5%
thrust, a pullback to the bar midpoint, entry at the push bar's close, the $0.10
push (a set-up that stops before it is dropped, not booked), the 0.30% trail, the
first-bar quick fail, the 120-minute clock, H's depth line, a flat 0.07% round
trip, one position at a time.

Fill caution kept: **a stop fills at the stop level, not at a gapped open.** This
flatters every stop. It is the main reason the numbers below are too good.

## Where the tape is

| Window | Minute tape | Can test exits? |
|---|---|---|
| W0 | Aug 13 - Aug 20, 13 coins (`sandbox.db`) | yes, 7 days |
| W1 | Sep 21 - Sep 30, 9 coins (Scout 1m table) | yes, 10 days |
| W2-W5 | none until the backfill arrives | **no** |
| W6 | Dec 11 - Dec 13 | no: no set-up fired, 0 trades |

So two windows, not six. W2-W5 are untested and every table below says so.

## 1. The disaster floor: what it costs, what it saves

13 coins, trail 0.30% under the high, one continuous balance.

| Exit | Floor | W1 net | W1 worst trade | W0 net | W0 worst trade | Continuous |
|---|---|---|---|---|---|---|
| b0 | none | **+339.67** | -3.79 | +57.29 | -2.13 | **+396.96** |
| b1 | 1% below entry | -67.16 | -11.56 | +44.18 | -10.83 | -22.98 |
| b2 | 2% below entry | -49.66 | -22.82 | +57.29 | -2.13 | +7.63 |
| b3 | 3% below entry | +172.39 | -35.82 | +57.29 | -2.13 | +229.68 |

**The floor costs money and saves nothing.** The reason is arithmetic: a 1-3%
floor is 3-10 times wider than the 0.30% trail, so it never catches a trade the
trail would have missed. It only replaces the tight trail on the first bar after
the push, which lets that bar's dip run: worst trade goes from -$3.79 to -$11.56,
-$22.82 and -$35.82 as the floor widens.

The trail-only exit already has a stop. It is the trail, 0.30% under the high,
and it caps a normal trade at about -$3. What it does not cap is a gap: a bar
that jumps past the trail is still priced at the trail here. A 1-3% floor below
entry would not cap that either.

## 2. Every exit variant, every window with a tape, one balance

13 coins, one continuous balance from $1,000, never reset.

| Exit | W0 net / n | W1 net / n | Continuous net | Trades | Worst | Drawdown | Loss run |
|---|---|---|---|---|---|---|---|
| a. H as it stands | -11.00 / 21 | -51.71 / 144 | -62.71 | 165 | -1.50 | 85.73 | 17 |
| aq. a without first-minute exit | -11.00 / 21 | -51.71 / 144 | -62.71 | 165 | -1.50 | 85.73 | 17 |
| b0. trail only, no floor | +57.29 / 16 | **+339.67 / 105** | **+396.96** | 121 | -3.79 | 7.06 | 3 |
| b1. trail + 1% floor | +44.18 / 18 | -67.16 / 133 | -22.98 | 151 | -11.56 | 112.94 | 7 |
| b2. trail + 2% floor | +57.29 / 16 | -49.66 / 119 | +7.63 | 135 | -22.82 | 134.03 | 4 |
| b3. trail + 3% floor | +57.29 / 16 | +172.39 / 109 | +229.68 | 125 | -35.82 | 41.65 | 3 |
| c. wide stop, goal | +0.64 / 21 | -118.20 / 145 | -117.56 | 166 | -2.12 | 131.51 | 14 |
| d. goal only, no trail | -17.72 / 22 | -126.78 / 145 | -144.50 | 167 | -1.50 | 147.50 | 12 |
| e. fast exit | +33.49 / 15 | -182.65 / 135 | -149.16 | 150 | -6.98 | 182.65 | 79 |
| f. goal or clock | +20.29 / 14 | +147.25 / 94 | +167.54 | 108 | -48.31 | 66.14 | 2 |

Halves, W1: a tune -43.17 / 103, unseen -8.54 / 41. b0 tune **+272.38 / 69**,
unseen **+67.29 / 36**. b3 tune +116.02 / 74, unseen +56.37 / 35.
Halves, W0: every variant has 2 trades on the tune half and 12-20 on the unseen
half. The tune half of W0 cannot support a view.

## 3. owner's bar, applied

I need **30 trades per half** to call something a check, and **100 per half** to
call it believable. One window with a thin half is not enough.

| Variant | Positive on both halves? | Trades per half | Passes |
|---|---|---|---|
| b0 | W1 yes; W0 unseen yes, tune no (+9.28 on 2) | 69 / 36, and 2 / 14 | check only |
| b3 | W1 yes; W0 unseen yes, tune no | 74 / 35, and 2 / 14 | check only |
| f | W1 yes; W0 unseen yes, tune no | 65 / 29, and 2 / 12 | check only |
| a, aq, b1, b2, c, d, e | no | - | fail |

**Nothing is believable yet.** b0 is the only variant that is positive on both
halves of a window with a usable count (W1: 69 and 36), and it also passes W0's
unseen half. That is one and a half windows, not six.

Also: +$339.67 on $1,000 in 10 days is +34%. I do not believe that as a live
result. It is what the fill rule and the free failed set-ups produce. Treat the
size of the number, not its sign, with suspicion.

## 4. The four questions

**Does trail-only keep its edge when it has to trade every window?** On the two
windows with tape, yes: +$57.29 and +$339.67, against -$11.00 and -$51.71 for
H's stop. On the four windows without tape, unknown. The edge is smaller on W0
(August, a calm week) and large on W1 (September, a moving month).

**Better exit, or more time in the market?** Better exit. On W1 the trail-only
exit made **fewer** trades than H (105 against 144) and held each one **5 times
longer** (12.5 minutes against 1.7). Total time in market: 1,311 minutes against
243. It is not doing more; it is letting the winners run and cutting the losers
at 0.30% instead of holding them to -$1.50.

**Does the first-minute exit help anywhere?** No. On this tape it never fires:
a and aq are identical to the cent in both windows (165 trades, -$62.71). H's own
bounded rule hands every failing first bar to the stop, and the stop sits only
0.08% under entry, so the quick fail is bypassed almost every time. It cannot
help, and it cannot hurt. The place it should help is a gap, which this
simulator does not model.

**What does trail-only do in a thin market?** Charging 3x the round trip (0.21%)
in any hour whose turnover is below the coin's median hour, W1 falls from
+$339.67 to **+$305.62** (104 trades, both halves still positive: +247.28 and
+$58.34) and the continuous run falls from +$396.96 to +$362.91. The wider spread
costs about **$34, or 10% of the profit**. W0 is unchanged: it has no thin-hour
data for the gate. The floor variants suffer more: b3 falls 40%, from +172.39 to
+103.88. Note one oddity that comes from H's own formula: a wider spread tightens
H's net stop, so a improved from -$51.71 to -$22.87 under the stress. That is an
artifact of pricing the stop as a net figure, not a virtue.

## 5. Verdict

No variant clears the bar on the full range, because the full range does not
exist yet: October and November minutes are not on disk, and December produced no
set-ups. b0 (trail only) is the best candidate: positive on both halves of W1
with 69 and 36 trades, positive on W0's unseen half, and it survives a 3x spread.

The next thing to try is not another exit. It is the same exit on the October and
November minutes, where the market thinned by half. If the trail-only edge
survives a month of thin tape, it is real. If it turns negative in October, the
edge was September's volatility, not the exit.

## Reproduce

```
<PYTHON_DIR>\python.exe sandbox\sim.py --window all --coins all --continuous
<PYTHON_DIR>\python.exe sandbox\sim.py --window all --coins all --variants a,b0,b3 --stress
<PYTHON_DIR>\python.exe sandbox\sim.py --window W1
```
