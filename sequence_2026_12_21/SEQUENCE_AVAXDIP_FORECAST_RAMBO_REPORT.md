# AVAX dip forecast sheet for live forward test (Rambo)

- Created: 2026-12-21T21:23:57.047961+00:00
- Branch: `sandbox-results`. Paper only; no book started; no live file changed.
- Rule: AVAXUSD dip, stop 2.0%, full size, 5% risk, $1,000 slot cap, cost 0.08% round trip.

## 1. Plain-steps sheet (copy by hand on a phone)

- Pair: AVAX/USD on Kraken Funded. One position only.
- Entry condition: look back 15 minutes. Price must fall 2.5% or more from the close 15 minutes ago (close <= close 15m ago * 0.975).
- After that drop, track the lowest 1-minute close. Wait for the turn up: a 1-minute close at or above that low plus 0.625% (low * 1.00625).
- Entry price: buy at the open of the next 1-minute bar after the turn-up close. That next open is the push price used in these tests. If the next open is not available, skip.
- Take profit: sell at entry * 1.05 (+5%). Example: entry $10.00 -> goal $10.50.
- Stop loss: sell at entry * 0.98 (-2%). Example: entry $10.00 -> stop $9.80.
- Time exit: sell at the close of the 60th minute after entry if neither goal nor stop hit first.
- Size at $1,000 balance: order $1,000. Rule: order = min($1,000 slot, 5% * balance / 2% stop). At $1,000 balance that is $2,500 before the slot cap, so the order is $1,000. Never more than one position.
- Fee: 0.08% round trip is included in all results. Example on $1,000 order: goal +$49.20 after fee; stop -$20.80 after fee.
- Tie rule: if both stop and goal are in the same minute, the stop is used first. Skip any new signal while a trade is open.

## 2. Expected behaviour on the 224-day main tape

- Trades: 33 in 224 days; raw signals: 48.
- Average: 1.03 trades per week; 4.48 trades per month (30.44 days); 6.39 days between taken entries (one trade every 6.79 days including the two edges); all raw signals average 4.35 days apart.
- Longest gap between entries: 37.21 days; longest flat gap after an exit: 37.17 days.
- Days with a trade entry: 24 / 224 (10.7%).
- Win rate: 69.7% (23 wins, 10 losses).
- Average win: $16.29; average loss: -$10.66; biggest win: $49.20; biggest loss: -$20.80.
- Total net: $268.00 ($8.12 per trade) at $1,000 order; outcomes: {'time': 27, 'stop': 4, 'goal': 2}.
- Worst balance: $991.28; worst marked drawdown: $47.69; worst realised drawdown: $20.80; longest losing run: 2.

## 3. Red flags for the live forward test

- Trade count per week: worry above **8 trades in one week** (historical weekly mean 1.03, p95 5.00, max 8).
- Losing run: stop after **3 losses in a row** (historical longest 2).
- Drawdown: stop if equity falls **$50 from its peak** (historical worst marked $47.69, realised $20.80; 4.32% of peak).
- A flag is a signal to pause and review, not an automatic live order. No live file changed.

## 4. 39 unseen days rerun (2026-08-13..2026-09-20)

- Start $1,000; final **$1,038.00**; worst **$992.76**; trades **8** (6 wins, 2 losses); net $38.00 (3.80%).
- Floor touch: none; target touch: none; outcomes: {'time': 6, 'stop': 2}.

## 5. Month table on the main tape (at $1,000 order)

| Month | Trades | Wins | Losses | Net $ | Mean net % / trade |
|---|---:|---:|---:|---:|---:|
| 2026-01 (Jan) | 7 | 5 | 2 | 57.50 | 0.82 |
| 2026-02 (Feb) | 9 | 6 | 3 | 79.03 | 0.88 |
| 2026-03 (Mar) | 1 | 1 | 0 | 3.55 | 0.35 |
| 2026-04 (Apr) | 1 | 1 | 0 | 1.40 | 0.14 |
| 2026-05 (May) | 2 | 2 | 0 | 18.24 | 0.91 |
| 2026-06 (Jun) | 10 | 7 | 3 | 106.83 | 1.07 |
| 2026-07 (Jul) | 0 | 0 | 0 | 0.00 | 0.00 |
| 2026-08 (Aug) (1-12 only) | 3 | 1 | 2 | 1.45 | 0.05 |

Files: `sweep_out/sequence_avaxdip_forecast_rambo.json`, `sequence_avaxdip_forecast_2026_12_21.py`, this report.
