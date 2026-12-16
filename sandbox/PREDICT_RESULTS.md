# Round 4 — what predicts a winning move on the tape?

Prints only. Funded cost 0.08% round trip minus 0.02% a side slip = 0.12%
subtracted from every up move. Tape: 13 plan coins, 21 Sep – 30 Nov 2026
(70 days). Split: first 60% = 21 Sep 00:00 → 2 Nov 00:00 UTC, last 40% =
2 Nov → 30 Nov. All bucket edges and the rule were built on the first 60%
only; the last 40% was never used to choose anything.

Script: `sandbox/round4.py` (`study`, `table`, `rule`). Outputs:
`round4_table.json`, `round4_rule.json`, logs `logs/r4_study2.log`,
`logs/r4_table.log`, `logs/r4_rule.log`.

## 1. Predictability table

Sample: first print at or after every 300 s UTC mark, per coin.
261,339 samples (20,150 per coin; 260,147 with a usable 24h forward).
Forward MFE and MAE measured over prints in (t, t+H] with the full horizon
inside the tape. Features known at the sample: returns over 5m/15m/1h/4h/24h,
distance from 24h high/low and 7-day high/low, 24h range ÷ price, UTC hour,
weekday, coin. Buckets: quintiles on first-60% quantiles for numeric features,
24 hours, 7 weekdays, 13 coins (94 buckets; every bucket has 100+ prints in
the whole tape and in the first 60%, so none is direction-only).

Ratio = (mean best up move − 0.12%) ÷ mean fall. Break-even is 1.00.

Overall, every sample:

| H | n | mean up net | mean fall | ratio |
|---|---:|---:|---:|---:|
| 1h | 261,183 | +0.45% | 0.59% | 0.750 |
| 4h | 260,715 | +1.03% | 1.27% | 0.811 |
| 12h | 259,469 | +1.86% | 2.36% | 0.791 |
| 24h | 257,619 | +2.62% | 3.49% | 0.751 |
| 48h | 253,914 | +3.60% | 5.14% | 0.701 |
| 168h | 235,286 | +5.37% | 10.39% | 0.517 |

Top 25 of the 564 bucket × horizon cells (all samples, n ≥ 100):

| H | bucket | n | up net | fall | ratio |
|---:|---|---:|---:|---:|---:|
| 12h | dow Tue | 37,353 | +2.05% | 1.94% | 1.058 |
| 4h | hour 04 | 10,867 | +0.97% | 0.93% | 1.044 |
| 12h | dow Sun | 35,421 | +1.81% | 1.74% | 1.040 |
| 4h | hour 10 | 10,887 | +1.28% | 1.24% | 1.033 |
| 24h | dow Tue | 37,353 | +3.02% | 2.95% | 1.021 |
| 24h | dow Sun | 33,571 | +2.69% | 2.67% | 1.008 |
| 168h | coin=TRXUSD | 18,113 | +2.92% | 2.91% | 1.003 |
| 4h | hour 06 | 10,877 | +0.97% | 0.97% | 1.000 |
| 4h | dow Sun | 36,667 | +0.96% | 0.97% | 0.993 |
| 4h | dow Tue | 37,353 | +1.14% | 1.15% | 0.989 |
| 4h | hour 09 | 10,889 | +1.04% | 1.06% | 0.984 |
| 12h | hour 03 | 10,853 | +2.16% | 2.20% | 0.982 |
| 12h | hour 02 | 10,809 | +1.95% | 2.02% | 0.967 |
| 4h | hour 08 | 10,883 | +0.99% | 1.02% | 0.966 |
| 1h | hour 04 | 10,867 | +0.43% | 0.45% | 0.959 |
| 4h | hour 07 | 10,873 | +0.96% | 1.01% | 0.954 |
| 48h | dow Mon | 37,383 | +4.20% | 4.42% | 0.951 |
| 4h | hour 05 | 10,876 | +0.95% | 1.00% | 0.950 |
| 12h | hour 04 | 10,867 | +2.24% | 2.36% | 0.948 |
| 4h | hour 03 | 10,853 | +0.92% | 1.02% | 0.935 |
| 1h | hour 10 | 10,887 | +0.40% | 0.43% | 0.930 |
| 4h | d7h q1 [-24.84,-11.44]% | 77,246 | +1.39% | 1.50% | 0.929 |
| 4h | coin=NEARUSD | 20,097 | +1.87% | 2.02% | 0.923 |
| 12h | d7h q1 [-24.84,-11.44]% | 77,043 | +2.49% | 2.70% | 0.920 |
| 12h | coin=NEARUSD | 20,001 | +3.32% | 3.62% | 0.919 |

Full table (all 94 buckets × 6 horizons): `sandbox/round4_table.json`.
Across the 564 cells with 100+ prints the best ratio anywhere on the whole
tape is 1.058. Nothing clears 1.00 by more than 6%. Stronger-looking first-60%
cells (e.g. dow Tue 12h = 1.460, TRX 168h = 1.331) do not survive the whole
tape: dow Tue 12h falls to 1.058 and TRX 168h to 1.003 when the last 40% is
included.

## 2. One rule from the top features (first 60% only → last 40% untouched)

Feature buckets were ranked using only the first 60% (564 cells, all n ≥ 100).
Highest ratio was at H = 12h:

| feature | bucket | first-60% n | up net | fall | ratio |
|---|---|---:|---:|---:|---:|
| day of week | dow Tue | 22,434 | +2.32% | 1.59% | 1.460 |
| dist. from 7d high | q1 (−24.84% … −11.44%) | 31,382 | +2.83% | 2.37% | 1.191 |
| hour of day UTC | hour 03 | 6,506 | +2.10% | 1.95% | 1.075 |

Rule: at a 5-min print where the conditions hold, arm a push entry
(print ≥ signal × (1 + 0.25/1000 + 0.0007)) valid 60 min; hold 12 hours, hard
cap 4%, exit at the print that goes through the cap or at the time exit; one
trade at a time per coin; net of Funded cost 0.08%.

- 3 of 3 conditions: 22 trades in first 60% (mean +$15.66) and 29 in last 40%
  (mean +$4.07) — both under 100 trades, direction only.
- 2 of 3 conditions (the one reported in `round4_rule.json`):
  - first 60% (built here): 203 trades, mean +$7.36, median +$8.38, win 64.0%, total +$1,493.
  - last 40% (untouched, in time order): 248 trades, mean −$0.85, median −$4.05, win 43.5%, total −$210.46, worst −$45.37.

The rule does not hold on the last 40%: the first-half mean of +$7.36 per
trade turns into −$0.85 per trade. Not tuned, not retried, closed.

## 3. Tape extension — how far back the data reaches

Probe of Kraken's public `/0/public/Trades` with `since` at various dates
(`count=5`):

| coin | earliest date returned |
|---|---|
| BTC (XBTUSD) | 2013-10-06 21:34 UTC (first trade returned from `since` 2013-01-01) |
| ZECUSD | 2016-10-29 00:11 UTC |
| HYPEUSD | 2026-01-28 15:09 UTC (listing) |
| XRPUSD / SOLUSD and others | trades returned from `since` 2024-01-01 and earlier |

The API reaches the listing date of each coin, so the 4-month limit of the
current tape is not a Kraken limit. The second collector covers the eight
months before the tape: **1 Jan 2026 00:00 → 21 Sep 2026 00:00 UTC**, same 13
coins, same `count=1000`, 1.4 s/call.

- Script: `sandbox/printcollect_back.py` (window constants `START`/`END`, own
  `pcursor`, writes only `sandbox/prints_back.db`; `prints.db` and the
  original collector are untouched).
- Log: `sandbox/logs/printcollect_back.log`. Started 15 Dec 2026.
- Cursors at the time of writing: XRPUSD at 2026-01-10 00:41, 262 calls,
  262,000 prints stored; the other 12 coins not started (the collector runs
  one coin to the end, then the next); 0 of 13 done.
- ETA: the 71-day tape needed 28,225 calls; the 263-day back window at the
  same density is about 100,000 calls × 1.4 s ≈ 39 hours (about 1.6 days).
  First prints arrive in `prints_back.db` from minute one.

## 4. What separates, and the answer

Nothing on this tape separates a winning move after the Funded cost. The best
of 564 bucket × horizon cells is +5.8% over break-even on the whole sample,
inside noise for n ≈ 37k overlapping prints, and the one rule built on the
first-half winners went negative out of sample. The reason I believe it is so:
over a 71-day sample the best up move and the fall are close to the same size
(overall ratio 0.75–0.81 at 1–12h, 0.52 at 168h) and the cost of 0.12% on a
~0.4–2% move is 10–30% of the move; a 3-month tape of 13 correlated coins has
too few independent moves for any feature to lift the ratio above 1 reliably,
and the apparent winners in the first half are drift of the period, not a
repeatable condition.

## Closing answers

- **Three features that separate best (first 60% → whole tape):** weekday =
  Tuesday at 12h (ratio 1.460 → 1.058); distance from the 7-day high in the bottom quintile (≤ −11.44%) at 12h (1.191 → 0.920); UTC hour = 03 at 12h
  (1.075 → 0.982). None stays above 1 on the whole tape except Tuesday 12h at
  1.058.
- **The one rule built from them:** at a 5-min print with ≥2 of {dow Tue, 7d
  high distance ≤ −11.44%, hour 03 UTC}, push entry within 60 min, 4% cap,
  12h time exit, one trade per coin at a time: first 60% 203 trades mean
  +$7.36; **last 40% untouched 248 trades mean −$0.85, median −$4.05, win
  43.5%, total −$210.46** — fails out of sample.
- **Is there anything on this tape that predicts a winning move at the Funded
  cost? No.**
