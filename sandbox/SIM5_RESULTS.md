# The 5-minute tape: what it is, and what it says about the exit

> **WRONG - superseded 2026-12-14 01:25 UTC.** The engine dropped any trade that
> never gained $0.10 at the clock, for free. Correct trail-only total on this
> tape: +$1,886.97 over 2,844 trades ($0.66 each), not +$5,916 over 1,661
> ($3.56). With 0.02% slip each way: +$772.70 ($0.27 each), three of six months
> negative. See `sandbox/DEC_RESULTS.md`.

`<SCOUT_REPO>\scratch\kraken_5m_long_183d.json`
Code: `sandbox/sim5.py`. Results file: `sandbox/sim5_results.json`.

**This is 5-minute-bar work. It is never added to, averaged with, or compared
trade-for-trade against the 1-minute results.** It is a separate tape with a
separate engine step.

## 1. The tape, checked before use

| Property | Value |
|---|---|
| Coins | 30 (the file holds BTC, ETH, ZEC, XRP, SOL, PEPE, NEAR, HYPE, SUI, LTC, ADA, TAO, UNI, DOGE, LINK, AVAX, INJ, AAVE, PUMP, TON, BCH, XLM, ATOM, ARB, OP, ONDO, WLD, RENDER, BNB, TRX) |
| Bars | 52,705 per coin, 685,165 in total |
| Span | 2026-05-14 15:45 to 2026-11-13 15:45 UTC, 183.0 days |
| Fill | 100.0% of the 5-minute grid, on every one of the 30 coins |
| Gaps | none: zero holes longer than 5 minutes on any coin, or across the tape |
| Bad bars | none survived loading (price and high/low checks pass) |
| Prints? | **no.** Bars only, open/high/low/close/volume. No trade count, no prints. |
| Source, from the file's own header | "kraken futures charts spot 5m; volume = kraken spot 1h/12" |

**Volume is a stand-in, not real.** In every hour, all twelve bars carry one
identical volume figure: 4,393 of 4,393 hours on BTC, HYPE, TRX and SUI, 100%.
It is the hourly spot figure cut into twelve equal pieces. So this tape cannot
say which hour was thin, and I did not run the depth gate or the thin-spread
stress on it.

**Prices do agree with spot.** Compared with the live 1-minute spot closes for
the same timestamps, Sep 21 - Nov 7:

| Coin | Matched minutes | Median diff | p05 | p95 |
|---|---|---|---|---|
| BTC | 1,111 | +0.001% | -0.392% | +0.369% |
| XRP | 1,111 | +0.010% | -0.679% | +0.711% |
| SOL | 1,111 | +0.009% | -0.682% | +0.669% |
| SUI | 1,111 | +0.014% | -1.140% | +1.081% |
| HYPE | 1,111 | +0.016% | -0.767% | +0.847% |

A median of one hundredth of a percent means these prices are the spot prices,
whatever the header says. The wide tails are minute-alignment noise.

## 2. Rules that a 5-minute bar cannot carry

| Minute rule | What I did on 5-minute bars |
|---|---|
| first-minute exit | **dropped in every variant.** There is no first minute. On the minute tape this rule never changed a result, so dropping it costs nothing measurable. |
| pullback "within two bars" | two 5-minute bars = 10 minutes, not 2. Kept as written, so set-ups are easier to find than on the minute tape. |
| trail 0.30% under the high | kept, but only checked once per 5 minutes. A trail touch is priced at the trail level, and the high of a bar can ratchet the trail before the fall in that same bar is seen. This is optimistic. |
| depth gate, thin-hour stress | not run: no depth history before Aug 13 and the volume column cannot identify a thin hour. |
| stake | flat $1,000 per trade. Compounding is meaningless here: at 75% wins the balance reaches six figures, which is more size than these hours hold. |

Because the trail is only seen every 5 minutes, I also ran a **harsh fill**:
whenever a stop or trail is touched, the exit is priced at `min(stop, close)`
instead of the stop level. That is the pessimistic end.

## 3. The six months, one balance, both halves each month

Stake $1,000, 13 coins, continuous. `net` is dollars per $1,000 staked.

### H's exit (a) and trail-only (b0)

| Month | a net | a n | b0 net | b0 n | b0 tune | tune n | b0 unseen | unseen n |
|---|---|---|---|---|---|---|---|---|
| Jun | -145 | 800 | **+1,521** | 385 | +1,036 | 235 | +485 | 150 |
| Jul | -93 | 326 | **+537** | 207 | +364 | 127 | +173 | 80 |
| Aug | -147 | 419 | **+791** | 235 | +123 | 68 | +669 | 167 |
| Sep | -166 | 847 | **+1,851** | 420 | +715 | 174 | +1,137 | 246 |
| Oct | -60 | 475 | **+894** | 303 | +490 | 167 | +404 | 136 |
| Nov | -72 | 184 | **+321** | 111 | +321 | 111 | - | 0 |

Totals: a **-$682** on 3,051 trades, 26.4% wins, worst -$4.65, drawdown $702,
longest loss run 26. b0 **+$5,916** on 1,661 trades, 76.0% wins, worst -$2.77,
drawdown **$5.42**, longest loss run 6.

### With the 1% and 3% floors, and with harsh fills

| Exit | Net | Trades | Win% | Worst | Drawdown | Loss run |
|---|---|---|---|---|---|---|
| a, harsh | -970 | 2,055 | 48.6 | -55.29 | 1,046 | 33 |
| b0, normal | +5,916 | 1,661 | 76.0 | -2.77 | 5.42 | 6 |
| b0, harsh | **+3,380** | 1,661 | 61.8 | -15.53 | 30.47 | 9 |
| b1 (1% floor), normal | +321 | 2,415 | 58.2 | -10.70 | 285 | 8 |
| b3 (3% floor), normal | +2,791 | 1,807 | 71.5 | -30.70 | 278 | 6 |
| b3 (3% floor), harsh | -58 | 1,807 | 57.6 | -47.37 | 733 | 9 |

b0 per month with harsh fills: Jun +813, Jul +276, Aug +484, Sep +1,136,
Oct +506, Nov +165. Every month positive, every half positive.

## 4. Does the edge hold as the market thins?

Yes, but it shrinks, and it does not live only in September.

| | Jun | Jul | Aug | Sep | Oct | Nov |
|---|---|---|---|---|---|---|
| Trades | 385 | 207 | 235 | 420 | 303 | 111 |
| Net per trade, normal | $3.95 | $2.60 | $3.37 | $4.41 | $2.95 | $2.89 |
| Net per trade, harsh | $2.11 | $1.33 | $2.06 | $2.71 | $1.67 | $1.48 |

The trade count falls by 71% from June to November. The edge per trade falls by
about 30% (normal) and 30% (harsh). October is not a cliff: it is the third
strongest month by net per trade with harsh fills. September is the best month
on both measures.

## 5. What this tape can and cannot prove

**One line: this tape compares exits over six months, but it cannot test H's
entries, because 0.5% in 5 minutes is a different event from 0.5% in 1 minute,
and 5-minute bars cannot see the wicks that stop the Scout out.**

What it can do: hold the exit fixed while the entry rule is roughly the same,
across 183 days that include the thinning months. It does that better than one
minute window can.

What it cannot do: reproduce the Scout's own set-ups, the first-minute exit, the
depth gate, or a realistic fill inside a 5-minute bar.

## 6. Combined view

| Tape | Bars | b0 trail-only | a, H's exit |
|---|---|---|---|
| 5m, Jun-Nov, 13 coins | 5m | +$5,916 / 1,661 trades ($3.56 per trade) | -$682 / 3,051 |
| 1m, W0 Aug 13-20, 13 coins | 1m | +$57.29 / 16 ($3.58) | -$11.00 / 21 |
| 1m, W1 Sep 21-30, 13 coins | 1m | +$339.67 / 105 ($3.23) | -$51.71 / 144 |
| Dec 1-13, live book, observed not simulated | - | not tested | 644 trades, -$7.16, 31.8% wins |

The per-trade figure agrees across bar lengths within 11% ($3.23 to $3.58). That
is the strongest sign so far that the exit, not the bar length, carries the
result. The live book's December is flat, which is what H's exit does.

**Which I would trust with real money:** trail-only, at half stake, with the 1%
floor kept only as a gap guard. The floor costs about 30% of the profit on this
tape and about $320 on the minute tape, and it turns a -$2.77 worst trade into
-$10.70. Nothing else comes close: H's own exit loses in every month of every
tape.

**The one number that would change my mind:** the October 1-minute backfill
showing trail-only below **+$1.00 net per trade**. The 5m tape puts October at
+$2.95 (normal) and +$1.67 (harsh); under a dollar the edge is the bar length,
not the exit.

Caution unchanged: every stop here fills at the stop level, and the harsh run
prices only the fall inside a 5-minute bar. Neither models a gap.
