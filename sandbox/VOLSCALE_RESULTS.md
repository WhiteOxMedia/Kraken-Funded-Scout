# Round 7 — volatility-scaled shape: the same trade on a quiet coin and a wild one

Prints only, push accounting, Funded cost 0.08% round trip ($0.80 on
$1,000), no slip cushion. Entries: the ladder's push rule on the 13-coin
print tape (21 Sep – 30 Nov 2026): 5-minute rolling-high break signal, push
entry at signal × (1 + 0.25/1000 + 0.0007) within 60 minutes, one slot per
coin of length T hours. Exits fill at the print that goes through the level.
Halves = entry time against the tape midpoint 25 Oct 12:00 UTC.

Script `sandbox/volscale.py`, log `sandbox/logs/volscale.log`, full grid
`sandbox/volscale_results.json`, best-row trades
`sandbox/volscale_best_trades.json`.

**Shape (one rule, all 13 coins).** At each push, r24 = (24h high − 24h low
of prints ending at the push) ÷ push price. goal = goal_mult × r24, stop =
stop_mult × r24, trail = 0.5% or 1.0% below the running high (armed once the
trade is in profit, ratchet up only, never tighter than the initial stop),
time stop T hours. Grid: goal 0.5/1.0/1.5/2.0 × stop 0.5/1.0/1.5 × trail
0.5/1.0% × T 24/72/168h = **72 rows**. Push counts: 888 at T=24h, 298 at
T=72h, 117 at T=168h. This is a principled scaling, not a per-coin fit, so it
was run on the whole tape and is reported as such.

## 1. Top 10 rows (trail fixed percent)

| T | goal × r24 | stop × r24 | trail | n | mean $ | median $ | first half | second half | worst $ | coins (n each) | win % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 168h | 2.0 | 1.0 | 0.5% | 117 | **−0.11** | −1.59 | −0.01 (65) | −0.24 (52) | −7.72 | 9–9 | 39.3 |
| 168h | 2.0 | 1.5 | 0.5% | 117 | −0.11 | −1.59 | −0.01 (65) | −0.24 (52) | −7.72 | 9–9 | 39.3 |
| 168h | 1.5 | 1.0 | 0.5% | 117 | −0.21 | −1.59 | −0.18 (65) | −0.24 (52) | −7.72 | 9–9 | 39.3 |
| 168h | 1.5 | 1.5 | 0.5% | 117 | −0.21 | −1.59 | −0.18 (65) | −0.24 (52) | −7.72 | 9–9 | 39.3 |
| 168h | 1.0 | 1.0 | 0.5% | 117 | −0.25 | −1.59 | −0.35 (65) | −0.13 (52) | −7.72 | 9–9 | 39.3 |
| 168h | 1.0 | 1.5 | 0.5% | 117 | −0.25 | −1.59 | −0.35 (65) | −0.13 (52) | −7.72 | 9–9 | 39.3 |
| 168h | 2.0 | 0.5 | 0.5% | 117 | −0.25 | −1.59 | −0.03 (65) | −0.53 (52) | −19.14 | 9–9 | 38.5 |
| 168h | 0.5 | 1.0 | 0.5% | 117 | −0.29 | −1.42 | −0.29 (65) | −0.30 (52) | −7.72 | 9–9 | 37.6 |
| 168h | 0.5 | 1.5 | 0.5% | 117 | −0.29 | −1.42 | −0.29 (65) | −0.30 (52) | −7.72 | 9–9 | 37.6 |
| 168h | 1.5 | 0.5 | 0.5% | 117 | −0.32 | −1.59 | −0.15 (65) | −0.53 (52) | −19.14 | 9–9 | 39.3 |

**0 of the 72 rows has a positive mean** (the best is −$0.11; all 10 best are
168h with the 0.5% trail). Trade-count spread across coins: every row above
has exactly 9 trades per coin (9–9) because a 168h slot over 71 days gives 9
slots per coin; at 24h the spread is wider but those rows are worse.

Footnote (not the requested grid): scaling the trail by the range too
(trail 0.5/1.0 × r24) gives 2 positive-mean rows out of 72 (T=72h, goal 0.5×,
stop 1.5×, trail 0.5×r24: mean +$0.13, n 298, median −$4.46, first half
+$7.86, second half −$8.37, worst −$96.73; and stop 1.0×, mean +$0.10). Both
are first-half artifacts with a negative second half, a negative median and a
−$96.73 tail loss. They are named and not treated as a finding.

## 2. Gate of the best row (no row cleared, so this is a diagnostic)

Best row: T=168h, goal 2.0 × r24, stop 1.0 × r24, trail 0.5%. Every cell is
under 100 trades, so every cell is **direction only**:

| cell | n | mean $ | median $ | note |
|---|---:|---:|---:|---|
| coin XRPUSD | 9 | −0.69 | −0.75 | under 100: direction only |
| coin SOLUSD | 9 | −0.23 | −1.79 | under 100: direction only |
| coin HYPEUSD | 9 | +0.58 | −2.66 | under 100: direction only |
| coin SUIUSD | 9 | −1.30 | −2.37 | under 100: direction only |
| coin AVAXUSD | 9 | −1.80 | −4.16 | under 100: direction only |
| coin UNIUSD | 9 | +0.21 | −1.91 | under 100: direction only |
| coin ADAUSD | 9 | −0.28 | +0.34 | under 100: direction only |
| coin NEARUSD | 9 | −0.00 | −2.45 | under 100: direction only |
| coin TAOUSD | 9 | −0.67 | −1.05 | under 100: direction only |
| coin TRXUSD | 9 | +0.44 | −1.66 | under 100: direction only |
| coin BTCUSD | 9 | −1.28 | −1.27 | under 100: direction only |
| coin ETHUSD | 9 | −1.07 | −2.26 | under 100: direction only |
| coin ZECUSD | 9 | +4.61 | +3.71 | under 100: direction only |
| month 2026-09 (21–30 Sep) | 26 | +1.50 | +2.03 | under 100: direction only |
| month 2026-10 | 52 | −1.68 | −2.49 | under 100: direction only |
| month 2026-11 | 39 | +0.90 | −1.27 | under 100: direction only |
| half first (to 25 Oct 12:00) | 65 | −0.01 | −0.85 | under 100: direction only |
| half second (from 25 Oct 12:00) | 52 | −0.24 | −2.44 | under 100: direction only |

Coins positive: 4 of 13 (ZEC, HYPE, TRX, UNI); months positive: 2 of 3
(Sep, Nov); halves: 0 of 2. Nothing repeats and no cell reaches 100 trades.

## 3. The gap number for the best row

Mean −$0.112 per trade, win rate 39.3%, average win $5.17, average loss
−$3.54. **To turn it positive the entry must add +$0.11 per trade — 0.0112%
of price per trade — or lift the win rate by 1.3 points, from 39.3% to
40.6%, at the same average win and loss.** That is the whole gap: one tenth
of one percent of the stake per trade, or 13 wins per 1,000 trades.

## 4. Back tape chained — waiter running

The collector was left alone and is healthy (see 5). A background waiter
`sandbox/chain_back.py` is running (started 05:03 UTC 15 Dec 2026). It polls
`prints_back.db` `pcursor` every 60 s; it refuses to run until all 13 coins
show done = 1 and each covers 1 Jan – 21 Sep 2026. When the tape is whole it
runs, by itself: `sandbox/harmony_back.py` (Book B, ladder, benchmark, the
fixed Round-4 rule at 0.08% and 0.12%, and the Round-4 table, for start shifts
0, 1, 2 days), then the Round-7 volatility-scaled best row on
1 Jan – 21 Sep 2026 for start shifts 0, 1 and 2 days (via
`python sandbox/volscale.py back 0|1|2`).

Files the waiter will write:
- `sandbox/harmony_back_shift0.json`, `harmony_back_shift1.json`, `harmony_back_shift2.json`
- `sandbox/round4_table_back_s0.json`, `round4_table_back_s1.json`, `round4_table_back_s2.json`
- `sandbox/volscale_back_s0.json`, `volscale_back_s1.json`, `volscale_back_s2.json`
- `sandbox/logs/harmony_back.log`, `sandbox/logs/chain_back.log` (progress),
  `sandbox/logs/chain_back.hb` (heartbeat), `sandbox/logs/chain_back.done`
  (written when all runs finish), and `sandbox/logs/collector_alert.txt` only
  if the collector dies.

It has not run anything on the tape yet; its log shows
`waiting: ready=False done=0/13`.

## 5. Collector health check

`printcollect_back.py` is alive and fast: at 05:10 UTC 15 Dec 2026 it is at
XRPUSD 2,597 calls, 2,597,000 prints stored, cursor at 2026-04-23 06:09;
0 of 13 coins done; the newest `pcursor` update was under 1 second old at the
check (1.4 s/call, about 0.70 calls/s). The waiter keeps this health check
on: if the newest cursor update is more than 10 minutes old while not done it
writes `logs/collector_alert.txt` and logs a COLLECTOR ALERT line. **No alert
now; the collector is healthy.** Remaining run at the measured 0.70 calls/s
is about 40 hours.

## Closing answers

- **Best volatility-scaled row:** T=168h, goal 2.0 × the 24h range, stop 1.0 ×
  the 24h range, trail 0.5% — **mean −$0.11 per trade, 117 trades, first half
  −$0.01 (65 trades), second half −$0.24 (52 trades)**, median −$1.59, worst
  −$7.72, 9 trades per coin on every coin. No row of the 72 has a positive
  mean.
- **Gap number for the entry:** the entry must add **+$0.11 per trade
  (+0.0112% of price)** or **+1.3 points of win rate (39.3% → 40.6%)** to turn
  the best row positive.
- **At the Funded cost, is the only remaining hope a better entry, yes or no?
  Yes.** Every exit shape now tested — fixed goal/stop, inverted, trailing,
  and volatility-scaled — loses at the Funded cost with this push entry; only
  a more informative entry can close the $0.11-a-trade gap.
