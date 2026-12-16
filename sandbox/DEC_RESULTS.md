# December minutes, slip, half stake, and a correction to the earlier numbers

Written 2026-12-14 01:25 UTC. `sandbox/sim.py`, `sandbox/sim5.py`.
Nothing live was touched. Backfill still running (pid 22012).

## 0. Correction first: a bug in the simulator inflated every earlier number

Until this run, the engine dropped a trade that never gained $0.10 at the
120-minute clock. It booked nothing. With a stop, the stop usually got there
first; with **no stop** (trail-only, no floor), the loser simply disappeared at
zero cost. That is why trail-only showed a 76% win rate and +$396.96.

**Fixed.** A set-up that never pushes now stays in, and the stop, the trail or
the clock ends it at the real price. Both files are changed, and every number
below is after the fix. The old figures in `SIM_RESULTS.md` and
`SIM5_RESULTS.md` are wrong and are marked so.

What changed, on the same data:

| Run | Before the fix | After the fix |
|---|---|---|
| 1m W0+W1, trail-only, $1,000 | +$396.96, 121 trades ($3.28) | **+$9.32, 159 trades ($0.06)** |
| 1m W1 alone, trail-only | +$339.67, 105 trades | **-$32.55, 140 trades** |
| 5m Jun-Nov, trail-only, flat $1,000 | +$5,916, 1,661 trades ($3.56) | **+$1,886.97, 2,844 trades ($0.66)** |

The "$3.50 a trade on every bar length" was the bug, not the edge.

## 1. December on the real minute tape

Tape: `ohlcv_cache.db` -> `ohlcv1m`, 43 pairs, 11 Dec 00:07 to 14 Dec 00:30 UTC.
That is three full days (Dec 11, 12, 13). **Weak data label: 94,329 of 168,151
bars carry zero volume and are dropped, so the engine sees 43% of the minutes.**
Only bars with volume > 0 are used, as everywhere else.

Across the 43 pairs and 3 days: 72,425 usable bars, **132 bars rose >=0.5% in one
minute**, and **44 of them** pulled back to the midpoint within two bars. That is
the whole set-up count. December is quiet: the largest one-minute rise on XRP is
0.46%, so XRP never qualifies at all.

| Stake | Gate (H's line) | Slip | Trades | Net | Net per trade | Worst | Drawdown | Loss run | Low balance |
|---|---|---|---|---|---|---|---|---|---|
| $1,000 | on | none | 3 | -3.12 | -1.04 | -2.43 | 4.13 | 2 | 996.88 |
| $1,000 | off | none | 27 | +63.79 | **+2.36** | -3.70 | 12.14 | 2 | 998.86 |
| $1,000 | off | 0.02% | 27 | +53.74 | **+1.99** | -3.90 | 13.58 | 2 | 998.46 |
| $500 | on | none | 9 | +4.31 | +0.48 | -1.85 | 0.57 | 2 | 999.43 |
| $500 | on | 0.02% | 9 | +2.60 | +0.29 | -1.95 | 0.77 | 2 | 999.23 |

Every trade is a half-chapter: tune half 11-12 Dec, unseen half 12-14 Dec. Both
halves are small (1-2 trades with the gate on), so neither can carry a view.

**Against $3.50 a trade:** it does not hold. Ungated and with no slip it is
$2.36, a miss of $1.14. With slip it is $1.99, a miss of $1.51. With H's gate on
there are 3 trades, which says nothing about the exit and everything about the
gate: **at $1,000 in December, H's own depth line blocks 24 of 27 set-ups.**

## 2. Why our December and the live book's December are not the same test

| | Our run | Live book (`contest_trades.jsonl`) |
|---|---|---|
| Dates | 11-14 Dec (3 days, the only minute tape) | 1-13 Dec (13 trading days) |
| Coins | the 43 pairs that have a December minute tape | 59 pairs, all of Scout's contest feed |
| Set-up | H's 0.5% thrust, rebuilt here | whatever the live scanner fired |
| Entries | entry at the push bar's close | real fills, real timing |
| Gate | H's depth line, 5% x 0.5 of the thin hour | Scout's own sizing |
| Exit | trail only (b0) | H's live exit |
| Result | 27 trades, +$63.79 ungated / 3 trades, -$3.12 gated | 644 trades, -$7.16, 31.8% wins |

**They are not the same trade set and must never be added together.** The live
book trades 24 times more often because it spans 10 more days and 16 more pairs
and uses its own scanner. Ours has 27 trades in 3 days, which is 9 a day on 43
pairs; theirs is 50 a day on 59 pairs. The only fair statement is that both are
roughly flat in December.

## 3. Slip: 0.02% worse on entry, 0.02% worse on exit, doubled in thin hours

Thin hour = that coin-hour's turnover below its own median, the same test as the
thin-spread stress. At $1,000 that is $0.40 a trade of new cost on top of the
0.07% already charged.

| Tape | Exit | No slip | With slip | Change | Survives? |
|---|---|---|---|---|---|
| 5m Jun-Nov, $1,000 | trail only | +$0.66/trade | **+$0.27/trade** | -59% | yes, thin |
| 5m Jun-Nov, $1,000 | H's exit | -$0.24/trade | -$0.64/trade | worse | no |
| 1m W0+W1, $1,000 | trail only | +$0.06/trade | **-$0.30/trade** | -600% | **no** |
| 1m W0+W1, $1,000 | H's exit | -$0.43/trade | -$0.74/trade | worse | no |
| 1m Dec, ungated, $1,000 | trail only | +$2.36/trade | +$1.99/trade | -16% | yes, 27 trades |

**Plainly: after slip, trail-only does not survive on the minute tapes. It turns
from +$9.32 to -$48.12 on W0+W1, and from +$63.79 to +$53.74 in December. It
survives on the 5m tape only because that tape hands it 2,844 trades and only
September carries the month-by-month picture: June +445, July -14, August +32,
September +351, October -33, November -8.** Three of six months go negative once
slip is charged. The edge after slip is 0.27% of stake per trade on the 5m tape
and negative on the minute tapes.

## 4. Half stake: $500 on a $1,000 book

| Tape | Slip | Net | Net per trade | Low balance | Above $970? |
|---|---|---|---|---|---|
| 5m Jun-Nov | none | +$943.53 | +$0.33 | $999.12 | yes |
| 5m Jun-Nov | 0.02% | +$386.42 | +$0.14 | $998.92 | yes |
| 1m W0+W1 | none | +$19.07 | +$0.10 | $992.44 | yes |
| 1m W0+W1 | 0.02% | -$15.35 | -$0.08 | **$980.14** | yes, by $10 |
| 1m Dec, gate on | 0.02% | +$2.60 | +$0.29 | $999.23 | yes |
| 5m, H's exit | 0.02% | -$1,010.97 | -$0.32 | **-$10.97** | **no, account gone** |

At $500 the account stays above $970 on every trail-only run, with the tightest
margin $10 on the minute windows. H's own exit at $500 goes to zero.

The reason half stake helps twice: it halves each loss, and it doubles the coins
that pass H's depth line. At $1,000 the gate blocks 24 of December's 27 set-ups;
at $500 it blocks 18.

## 5. When October exists, and the one pending test

Backfill position at 01:15 UTC: cursor at 25 Aug 12:54, 1,720 calls, 0.78
calls/s. Measured rate over the last 36 minutes: **6.9 tape-days an hour**.

| Tape reaches | When (UTC) | When (local, UTC-6) |
|---|---|---|
| 1 October | about 06:40 today | about 00:40 today |
| 1 November | about 11:10 today | about 05:10 today |
| 13 December | about 17:20 today | about 11:20 today |

The pending test, unchanged: **October's real minutes must show trail-only above
+$1.00 net per trade after slip.** If they do, that is the version for owner.
If they do not, the exit is a quiet-market artifact and H keeps its own exit.

## 6. What this tape can and cannot prove

- Cannot: reproduce the live scanner's trades, see a gap, or price a stop better
  than "fills at the stop level".
- Cannot: test thin hours on the 5m tape (its volume is an hourly figure cut in
  twelve) or on December's minutes (56% of bars have no volume).
- Can: compare two exits on identical entries, over three tapes and seven
  calendar months, with the same code and the same cost model.
- Still missing: October and November real minutes; a slippage model that grows
  with order size; depth history before 13 August.

Every earlier "believable" claim is withdrawn. The best exit is still trail-only,
and its confidence is now **low**.
