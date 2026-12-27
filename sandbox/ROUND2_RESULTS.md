# Round 2 — the 13-coin tape, true Funded cost, the MEAN is the bar

Written 2026-12-15. Tape: 13 coins, 21 Sep–30 Nov 2026 (all 13 cursors done).
Fee: Kraken Funded, 0.04% spread a side = **0.08% round trip, $0.80 per $1,000**
(slip stress $1.20). Prints only, push accounting, push level never contains the
fee, one trade at a time per coin. Code: `sandbox/round2.py` (parts 1, 2, 5),
`round2_tiers.py`, `round2_bench.py`, `round2_best.py`. Logs `sandbox/logs/r2_*.log`.
No commits, no branches, live Scout untouched. Exits were checked against a plain
loop on real prints: 408 of 408 agree.

**The bar this round is the MEAN net per trade, not the median.** A rule counts
only if mean > 0 with 100+ trades, both halves positive and not one coin.

## 1. Cutting the left tail — 1,710 rows searched

Grid: ladder (goal $2/$4/$6, trail width 0.08/0.3/0.5%, hard cap 3/4/5/6/8%) and
exit sweep (target 3.0/3.5/4.0/4.5%, trail start +1/+2/+3%, width 0.5/1/1.5/2%,
cap 3/4/5/6/8%) × time stop 12/24/36/48/72/168h, entry = 5-minute continuation on
the push. Fill at the print that goes through the stop (not the stop level).

| rows | count |
|---|---|
| all rows | 1,710 |
| mean > 0 | **27** (all ladder, all 168h time stop) |
| mean > 0, 100+ trades, h1 > 0, h2 > 0, mean without the top coin > 0 | **18** |
| exit-sweep rows with mean > 0 | **0** |
| rows with mean > 0 at time stop 12/24/36/48/72h | **0** |

Top rows (mean $ per $1,000 trade; worst 10 = sum of the 10 worst trades):

| rule | T | trd | mean | median | win% | ratio | h1 | h2 | ex-top | worst | worst 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **goal $2, trail 0.3%, cap 4%** | **168h** | **117** | **+1.16** | +2.09 | 95.7 | 0.83 | +0.79 | +1.61 | +0.97 | -41.17 | -127.73 |
| goal $2, trail 0.3%, cap 5% | 168h | 117 | +0.90 | +2.09 | 95.7 | 0.66 | +0.49 | +1.42 | +0.70 | -50.88 | -157.20 |
| goal $2, trail 0.3%, cap 3% | 168h | 117 | +0.84 | +2.09 | 94.0 | 1.09 | +1.10 | +0.52 | +0.64 | -32.05 | -162.83 |
| goal $4, trail 0.08%, cap 4% | 168h | 117 | +0.78 | +4.05 | 91.5 | 0.82 | +0.85 | +0.70 | +0.42 | -42.49 | -354.76 |
| goal $2, trail 0.3%, cap 8% | 168h | 117 | +0.69 | +2.09 | 95.7 | 2.57 | +0.58 | +0.84 | +0.47 | -83.28 | -182.11 |
| goal $2, trail 0.3%, cap 6% | 168h | 117 | +0.63 | +2.09 | 95.7 | 0.55 | +0.16 | +1.23 | +0.41 | -62.36 | -188.72 |
| best exit-sweep row (tgt 3.0%, start 1%, w 0.5%, cap 5%) | 168h | 117 | **-2.23** | +6.03 | 80.3 | 0.66 | -2.01 | -2.52 | -3.24 | -51.10 | -509.42 |

Trail widths 0.08 / 0.3 / 0.5% give the same row to the cent at a $2 goal: a
multiplicative width is a fraction of a cent move at that size.

**The best row in detail (goal $2, trail 0.3%, cap 4%, 168h, 117 trades):**

- mean **+$1.16**, median +$2.09, win rate **95.7%** (112 wins, 5 losses),
  total **+$135.24** over 62 days on a $1,000 book
- worst 10 trades: **-41.17, -41.08, -40.84, -7.27, -0.92, +0.48, +0.55, +0.80,
  +0.81, +0.90**
- best 10 winners sum +$50.92 = **38% of the total net** — the money is *not* in
  a few big winners; it is 112 small wins of about $2 against 3 cap losses of $41
- the 3 cap losses are all on 28 Sep (NEARUSD, HYPEUSD) and 2 Nov (NEARUSD)
- per coin: 11 coins net positive (+$15 to +$30); **NEARUSD -$77.00 and HYPEUSD
  -$24.79 on 9 trades each**
- top coin ZECUSD is 22% of the net; without it the mean is still +$0.97

**Per-trade risk cap (size = min(1, risk budget / cap)). A linear stake
multiplier, so the sign never changes; the dollars scale:**

| risk budget | size | risk/trade on $1k | mean/trade | worst trade | floor $30 allows |
|---|---|---|---|---|---|
| 0.5% | 12% | $5 | +$0.14 | -$5.15 | 6 at once |
| 1.0% | 25% | $10 | +$0.29 | -$10.29 | 3 at once |
| 2.0% | 50% | $20 | +$0.58 | -$20.58 | 1.5 |
| full 1x | 100% | $40 | +$1.16 | -$41.17 | **0.75 — not one** |

## 2. Per coin, walk forward — needs your own tape

Each coin, first half of its own tape (21 Sep–25 Oct) only: search ladder goal
$1/2/4/6, trail width 0.08/0.3/0.5/1/2%, cap 3/4/5/6/8%, time stop 12–168h by
mean, minimum 30 first-half trades. Then run that one setting on the second half
(25 Oct–30 Nov), untouched.

| coin | fitted setting | n1 | mean1 | n2 | mean2 | sign repeats | n all | keep |
|---|---|---|---|---|---|---|---|---|
| XRPUSD | goal $2, w 1.0%, cap 4%, 24h | 34 | +0.12 | 34 | -0.70 | no | 68 | no |
| SOLUSD | goal $2, w 0.08%, cap 4%, 24h | 34 | +0.51 | 34 | +0.37 | **yes** | 68 | no |
| HYPEUSD | goal $2, w 0.08%, cap 5%, 12h | 67 | -0.43 | 68 | -2.40 | no | 135 | no |
| SUIUSD | goal $1, w 0.08%, cap 5%, 24h | 34 | +1.13 | 34 | -1.29 | no | 68 | no |
| AVAXUSD | goal $2, w 0.08%, cap 3%, 24h | 34 | +1.79 | 34 | -4.62 | no | 68 | no |
| UNIUSD | goal $1, w 0.08%, cap 3%, 24h | 34 | +0.39 | 34 | -1.47 | no | 68 | no |
| ADAUSD | goal $6, w 2.0%, cap 5%, 24h | 34 | +1.67 | 34 | -5.03 | no | 68 | no |
| NEARUSD | goal $6, w 2.0%, cap 5%, 24h | 34 | +1.39 | 34 | -1.69 | no | 68 | no |
| TAOUSD | goal $2, w 0.08%, cap 6%, 12h | 68 | +0.81 | 68 | -3.06 | no | 136 | no |
| TRXUSD | goal $1, w 2.0%, cap 3%, 24h | 32 | -0.57 | 33 | -2.68 | no | 65 | no |
| BTCUSD | goal $6, w 0.3%, cap 3%, 24h | 34 | +0.56 | 34 | -7.00 | no | 68 | no |
| ETHUSD | goal $1, w 0.08%, cap 3%, 12h | 67 | +0.28 | 67 | -1.56 | no | 134 | no |
| ZECUSD | goal $6, w 0.08%, cap 5%, 24h | 34 | +2.69 | 34 | -12.93 | no | 68 | no |

**11 of 13 coins were positive in the first half. 1 of 13 repeated (SOLUSD, and
on only 68 trades). 0 of 13 coins qualify for their own setting (repeat + 100+
trades on that coin's full tape).** The per-coin fit is overfitting: the best
first-half setting flips sign on the untouched second half almost every time.

## 3. The portfolio

**Empty.** No coin kept its sign with 100+ trades, so there is no set of coins to
run as one account: total net, win rate and drawdown are not defined for a
portfolio of zero coins. The single best all-coin rule from part 1 is the only
positive-mean rule to carry forward.

## 4. All four tiers

The spread is a percent and every rule is a percent, so a positive mean% is the
same at every tier; only the dollars and the time change. Rule: goal $2, trail
0.3%, cap 4%, 168h (mean +$1.16 per $1,000 at full stake; +$0.29 at 1% risk
sizing).

**At full 1x stake — every tier fails the 3% floor on the first stop:**

| tier | book | risk/trade | trades the 3% floor allows at once | 12% target | trades to pass | verdict |
|---|---|---|---|---|---|---|
| $1,000 | $1,000 | $40 (4%) | 0.75 | $120 | 104 | **fails: one stop > floor** |
| $10,000 | $10,000 | $400 (4%) | 0.75 | $1,200 | 1,039 | **fails: one stop > floor** |
| $25,000 | $25,000 | $1,000 (4%) | 0.75 | $3,000 | 2,596 | **fails: one stop > floor** |
| $100,000 | $100,000 | $4,000 (4%) | 0.75 | $12,000 | 10,382 | **fails: one stop > floor** |

A 4% stop is larger than the 3% floor, so full stake can never be used.

**With a 1% per-trade risk cap (size 25% of the book) — the same at every tier:**

| tier | risk/trade | risk as % | floor allows at once | mean/trade | 12% target | trades to pass | challenge fee |
|---|---|---|---|---|---|---|---|
| $1,000 | $10 | 1% | 3 | +$0.29 | $120 | 416 | $20 |
| $10,000 | $100 | 1% | 3 | +$2.90 | $1,200 | 416 | $90 |
| $25,000 | $250 | 1% | 3 | +$7.25 | $3,000 | 416 | $250 |
| $100,000 | $1,000 | 1% | 3 | +$29.00 | $12,000 | 416 | $1,000 |

At the observed pace (117 trades in 62 days, about 1.9 a day) 416 trades is about
**220 days, roughly 7 months**. Funded has no time limit, so that is allowed, but
it is slow and it leans on the mean holding.

## 5. "Right time per coin" — the usual-shape filter

For each coin, learned on the first half only: the median fall before entry (price
below its prior 60-minute high) and the median 60-minute range. Then take only
entries where both are inside that coin's own middle half (25th–75th percentile),
and run the best ladder exit.

| time stop | all entries | mean | usual shape only | mean |
|---|---|---|---|---|
| 12h | 1,748 trades | -1.90 | 585 trades | **-2.30** |
| 24h | 886 trades | -1.39 | 296 trades | **-1.73** |

The usual-shape filter is worse at both horizons (it beats all-entries on 4 of 13
coins at 12h, 7 of 13 at 24h — a coin flip). **No support for "each coin has its
own right time".**

## 6. Is the +$1.16 real? The benchmark

Same 168h slots, same ladder exit (goal $2, trail 0.3%, cap 4%), but **entry at
the first print of the slot, no signal, no push**: 117 trades, mean **+$0.27**,
win 93.2%, total +$31. Buy and hold the same slots for 168h with no exit: mean
**-$40.57**, only 19.7% up (the tape fell on average).

So the exit ladder does most of the work (93% small wins in a choppy market), the
push entry adds **+$0.89** a trade, and the whole thing is the profile owner
said he did not want: **many small wins, three $41 losses**. Not big winners.

## The answer

- **Best row with a positive mean: the 168-hour ladder, goal +$2, trail width
  0.3%, hard cap 4%, 117 trades, mean +$1.16, median +$2.09, win 95.7%, ratio
  0.83, first half +$0.79, second half +$1.61, +$0.97 without the top coin.**
- **Tier table: the same rule either works at all four tiers or at none.** At
  full stake none works (one 4% stop breaches the 3% floor). With a 1% risk cap it
  is identical at $1k/$10k/$25k/$100k: 3 trades at once allowed by the floor,
  +$0.29 per $1k of book a trade, 416 trades to the 12% target (about 7 months).
- **Does any rule make money on average now: yes, one does** — the 168-hour
  ladder with a 4% cap — but it is fragile: 117 trades, five losers, two coins
  net negative, the per-coin walk-forward fails, and the closest single change to
  making it safer is the **per-trade risk cap** (size to 1% of the book, so one
  stop costs $10, not $41).
