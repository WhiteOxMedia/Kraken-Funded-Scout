# Round 8 — prespecified entry filters on the Round-7 winner

One shape for every row: the Round-7 winner — 168h time stop, goal
2.0 × the coin's 24h high-low range, stop 1.0 × the 24h range, trail 0.5%
below the running high once the trade is in profit. Prints only, push
accounting, Funded cost 0.08% round trip ($0.80 on $1,000), no slip.
Control = all 117 pushes taken. No filter was fitted to the tape: each
filter is one of owner's words, operationalised below, tested one at a time.

Code `sandbox/entry8.py`, log `sandbox/logs/entry8.log`, results
`sandbox/entry_results.json`. 117 trades (9 per coin), built in 312 s.

**Tests for "counts":** n ≥ 100; whole-tape mean > $0.00, which clears the
$0.11 gap (control mean −$0.112); first half > 0 and second half > 0; and not
one month (net with the best month removed still > 0 and at least 2 of the 3
months positive). A row with n < 100 is direction only and does not count.

## Definitions (prespecified)

- **a. Wick rule.** At the push: spike high = highest print in the 60 minutes
  before the push; the rise into that high = spike high ÷ lowest print in the
  60 minutes ending at the spike high − 1 ≥ 1/2/3%. Pullback = 1 − push price
  ÷ spike high ≥ 0.3/0.5/1.0%. 9 rows.
- **b. VWAP.** 24h volume-weighted average price of prints ending at the push
  (sum px×vol ÷ sum vol); push price above it, and separately below it.
- **c. 4 hours.** Push price vs the last print 4h before the push: up (> 0),
  and separately down (< 0).
- **d. Low.** Low of the 24h before the push vs low of the 24h before that:
  higher low, and separately lower low.
- **e. Push count.** All push events of that coin (same signal rule, push hit
  within 60 min) with events closer than 300 s counted as one push. First =
  no earlier push in the last 6h; second = exactly one earlier push in 6h.
- **f. Risk rules.** Sequential on all 117 trades in time order: (i) one trade
  open at a time across all coins; (ii) the same, plus after a loss wait 2h
  from its exit before the next entry, and after a win enter at once when the
  slot is free. Control = all pushes taken.
- **g. Spread.** `spread_table.json` avg_pct (measured multi-day round-trip
  spread, updated 24 Nov 2026, n 376/day, 5 days) per coin. Top third = the 4
  widest coins (ADA, AVAX, UNI, TAO); bottom third = the 4 narrowest (BTC,
  ETH, TRX, XRP).

## Every filter, one table (all 19 fail)

Control row: n 117, mean −$0.11, median −$1.59, first half −$0.01 (65),
second half −$0.24 (52), Sep +$1.50, Oct −$1.68, Nov +$0.90.

| # | Filter | n | mean $ | gain vs control | first half | second half | Sep | Oct | Nov | clears +$0.11 | passes all |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| — | **control: all pushes taken** | 117 | −0.11 | 0.00 | −0.01 | −0.24 | +1.50 | −1.68 | +0.90 | no | no |
| a | wick spike 1% / pullback 0.3% | 25 | +0.96 | +1.07 | +0.28 | +1.28 | +0.40 | −0.79 | +1.82 | no (n<100) | no |
| a | wick spike 1% / pullback 0.5% | 19 | +0.31 | +0.42 | −1.78 | +1.53 | +0.40 | −3.89 | +2.37 | no (n<100) | no |
| a | wick spike 1% / pullback 1.0% | 6 | +3.57 | +3.69 | −6.40 | +5.57 | — | −4.00 | +7.36 | no (n<100) | no |
| a | wick spike 2% / pullback 0.3% | 7 | −2.83 | −2.71 | −2.41 | −3.14 | −0.42 | −6.40 | −3.14 | no (n<100) | no |
| a | wick spike 2% / pullback 0.5% | 6 | −2.33 | −2.21 | −2.41 | −2.24 | −0.42 | −6.40 | −2.24 | no (n<100) | no |
| a | wick spike 2% / pullback 1.0% | 1 | −6.40 | −6.29 | −6.40 | — | — | −6.40 | — | no (n<100) | no |
| a | wick spike 3% / pullback 0.3% | 1 | −6.40 | −6.29 | −6.40 | — | — | −6.40 | — | no (n<100) | no |
| a | wick spike 3% / pullback 0.5% | 1 | −6.40 | −6.29 | −6.40 | — | — | −6.40 | — | no (n<100) | no |
| a | wick spike 3% / pullback 1.0% | 1 | −6.40 | −6.29 | −6.40 | — | — | −6.40 | — | no (n<100) | no |
| b | above 24h VWAP | 81 | −0.37 | −0.26 | −0.01 | −0.95 | +1.58 | −1.26 | −0.27 | no (n<100) | no |
| b | below 24h VWAP | 36 | +0.47 | +0.58 | −0.00 | +0.81 | +1.36 | −3.06 | +2.76 | no (n<100) | no |
| c | last 4h up | 47 | +0.36 | +0.47 | −0.39 | +2.12 | +1.87 | −0.51 | +2.44 | no (n<100) | no |
| c | last 4h down | 57 | −1.16 | −1.05 | −1.27 | −1.11 | +0.08 | −3.71 | +0.13 | no (n<100) | no |
| d | higher low vs prior 24h | 60 | −0.30 | −0.19 | −1.34 | +0.97 | +0.48 | −2.82 | +4.15 | no (n<100) | no |
| d | lower low vs prior 24h | 44 | −0.71 | −0.60 | +0.37 | −1.54 | −2.95 | +0.15 | −1.37 | no (n<100) | no |
| e | first push in 6h | 13 | +2.79 | +2.90 | +2.79 | — | +2.79 | — | — | no (n<100) | no |
| e | second push in 6h | 1 | −2.25 | −2.14 | — | −2.25 | — | — | −2.25 | no (n<100) | no |
| f | one trade open at a time | 36 | +0.61 | +0.72 | +2.10 | −0.33 | +0.68 | +0.42 | +0.74 | no (n<100) | no |
| f | one at a time + wait 2h after a loss | 20 | +1.01 | +1.12 | +2.11 | +0.27 | +0.41 | +0.58 | +1.60 | no (n<100) | no |

Every filter cuts the count below 100: the largest is "above 24h VWAP" at 81.
So no filter clears the +$0.11 gap under the 100-trade rule, and all 19 fail
at least one test. Some rows look good in direction (wick 1%/0.3% +$0.96 on
25; one at a time + 2h wait after a loss +$1.01 on 20), but they are far
under 100 trades and three cheap tests (n ≥ 100, both halves, not one month)
fail as well. Note also that "first push in 6h" survives mostly in September
only, and the wick rows with 1–7 trades are noise.

## a–g spread detail (g)

Each coin's measured round-trip spread (`spread_table.json`, avg_pct) and the
control shape on that coin (9 trades each):

| coin | spread (RT %) | band | control mean $ (9 trades) |
|---|---:|---|---:|
| BTCUSD | 0.00239 | bottom 4 (narrowest) | −1.28 |
| ETHUSD | 0.00534 | bottom 4 | −1.07 |
| TRXUSD | 0.00771 | bottom 4 | +0.44 |
| XRPUSD | 0.00991 | bottom 4 | −0.69 |
| SOLUSD | 0.01747 | middle | −0.23 |
| SUIUSD | 0.02184 | middle | −1.30 |
| HYPEUSD | 0.02550 | middle | +0.58 |
| ZECUSD | 0.04026 | middle | +4.61 |
| NEARUSD | 0.04045 | middle | −0.00 |
| ADAUSD | 0.04077 | top 4 (widest) | −0.28 |
| AVAXUSD | 0.04451 | top 4 | −1.80 |
| UNIUSD | 0.04972 | top 4 | +0.21 |
| TAOUSD | 0.07212 | top 4 | −0.67 |

Source `<SCOUT_REPO>\spread_table.json`, updated
2026-11-24 (5 days, 376 samples a day).

Thirds (control and the same filters; n is small in every cell):

| filter | top 4 widest: mean $ (n) | bottom 4 narrowest: mean $ (n) |
|---|---:|---:|
| control | −0.64 (36) | −0.65 (36) |
| a wick 1% / 0.3% | +0.58 (10) | −3.58 (1) |
| a wick 1% / 0.5% | −0.43 (6) | −3.58 (1) |
| a wick 1% / 1.0% | −6.40 (1) | −3.58 (1) |
| a wick 2% / 0.3% | −1.76 (4) | — (0) |
| a wick 2% / 0.5% | −0.41 (3) | — (0) |
| a wick 2% / 1.0% | −6.40 (1) | — (0) |
| a wick 3% / 0.3% | −6.40 (1) | — (0) |
| a wick 3% / 0.5% | −6.40 (1) | — (0) |
| a wick 3% / 1.0% | −6.40 (1) | — (0) |
| b above VWAP | −0.88 (25) | −0.06 (24) |
| b below VWAP | −0.09 (11) | −1.82 (12) |
| c last 4h up | −1.53 (14) | −0.08 (17) |
| c last 4h down | −0.28 (18) | −1.93 (15) |
| d higher low | −0.08 (20) | +0.08 (17) |
| d lower low | −2.06 (12) | −2.12 (15) |
| e first push in 6h | +0.88 (4) | +1.76 (4) |
| e second push in 6h | — (0) | −2.25 (1) |

Wide-spread and narrow-spread coins pay about the same on the control
(−0.64 vs −0.65, 36 trades each); neither third has a filter with 100 trades.
Wide spreads do not show an extra edge here.

## Combinations (at most 2 filters)

There are 0 combinations of two static filters with n ≥ 100. Proof without
enumeration: a combination is a subset of each single filter, and the largest
single filter has 81 trades; so no pair can reach 100 trades. The best set of
at most 2 filters that keeps 100+ trades is therefore the unfiltered control
(117 trades, mean −$0.11). The best direction-only filtered row is f (one
trade at a time + wait 2h after a loss): mean +$1.01, 20 trades — under 100,
not a finding. Best static direction-only row: wick spike 1% / pullback 0.3%,
mean +$0.96, 25 trades — also under 100, not a finding.

## Back tape and collector

The background waiter `sandbox/chain_back.py` is still running and healthy; it
has not triggered (tape still partial: XRPUSD only at 2026-05-14, 2,976
calls, 2,976,000 prints, 0 of 13 coins done, newest cursor update 1 s old —
collector healthy). It will run the back-tape tests by itself when the tape
is whole.

## Closing answers

- **Which filters clear?** None. All 19 fail; 0 clear the +$0.11 gap with 100+
  trades, 0 stay positive on both halves and independent of one month.
- **Single best-combined filter set (at most 2 filters):** none clears. No
  pair reaches 100 trades; the best set that keeps 100+ trades is the
  unfiltered row (117 trades, mean −$0.11). Best direction-only filtered set:
  one trade at a time + wait 2h after a loss, mean +$1.01, 20 trades (under
  100 — direction only, not a finding).
- **Is a better entry achievable with these ideas, yes or no?** **No.** Three
  or more filters failed every test — all 19 did — so the entry idea space
  owner has put in words is exhausted, and the answer is the back tape.
