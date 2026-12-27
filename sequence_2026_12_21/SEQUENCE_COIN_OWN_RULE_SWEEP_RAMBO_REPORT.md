# Per-coin own-rule small sweep — HYPE, ADA, ZEC, TAO, ETH (Rambo)

- Created: 2026-12-23T00:40:45+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache or phone push changed.
- Base pattern: 15-minute drop 2.5%, turn up from the low at the swept pullback; real Scout watch-row path: watch close -> row net >= push figure within the rule hold cap -> enter at push price; exits scan the next hold minutes (goal, stop, stop first on tie, timeout at close). One coin at a time, full $1,000 slot, one position, no swap.
- Each coin uses its own price, own spread from `spread_table.json`, own dip low and own pullback row. Contest path: $1,000 start, target +12%, floor -3%; pass = target before floor. Main 45 starts; unseen 39-day slice full walk and 8 starts.
- Sweep grid per coin: pullback 0.25%, 0.5%, 0.625%, 1%; push $0.10, $0.25, $0.50, $1.00; goal 3%, 5%, 8%; stop 1.5%, 2%, 3%; hold 60, 90, 120, 240 min. 576 settings per coin.
- Qualification: main trades >= 10, main net > $0, unseen net > $0. A coin has a working rule only if its best qualifying setting passes at least 1 of 45 main starts. Best rank: main passes, main net, fewer floor touches, unseen net, fewer main trades.

## 1. Best setting per coin

| Coin | Working rule? | Best setting (P, push, goal, stop, hold) | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen trades | Qualifying settings / tested | Verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| HYPEUSD | YES | P 0.500%, push $0.10, goal 5%, stop 3%, hold 120m | 6/45 | 18.28 | 29 | $284.90 | 51 | $114.58 | 4 | 516 / 576 | this coin has its own working rule |
| ADAUSD | YES | P 0.625%, push $1.00, goal 3%, stop 1.5%, hold 90m | 14/45 | 92.26 | 12 | $175.91 | 27 | $70.25 | 10 | 381 / 576 | this coin has its own working rule |
| ZECUSD | YES | P 0.250%, push $1.00, goal 8%, stop 2%, hold 90m | 13/45 | 30.13 | 22 | $393.57 | 188 | $154.02 | 28 | 240 / 576 | this coin has its own working rule |
| TAOUSD | YES | P 0.625%, push $0.10, goal 8%, stop 2%, hold 60m | 11/45 | 22.93 | 23 | $217.11 | 83 | $7.97 | 6 | 267 / 576 | this coin has its own working rule |
| ETHUSD | YES | P 1.000%, push $0.10, goal 8%, stop 2%, hold 90m | 7/45 | 18.85 | 1 | $234.56 | 20 | $2.26 | 3 | 486 / 576 | this coin has its own working rule |

## 2. Plain rule for any working coin

- **HYPEUSD:** Buy HYPEUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.500% from the low, then the watch row reaches a $0.10 profit; goal +5%, stop -3%, hold 120 minutes.
- **ADAUSD:** Buy ADAUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $1.00 profit; goal +3%, stop -1.5%, hold 90 minutes.
- **ZECUSD:** Buy ZECUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.250% from the low, then the watch row reaches a $1.00 profit; goal +8%, stop -2%, hold 90 minutes.
- **TAOUSD:** Buy TAOUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +8%, stop -2%, hold 60 minutes.
- **ETHUSD:** Buy ETHUSD after a 15-minute drop of 2.5% when the 1m close turns up 1.000% from the low, then the watch row reaches a $0.10 profit; goal +8%, stop -2%, hold 90 minutes.

## 3. Best coin

- **Best coin: ADAUSD** — this coin has its own working rule. Main: 14/45 passes, median 92.26 days, 12 floor touches, net $175.91 on 27 trades. Unseen: net $70.25 on 10 trades (8-start passes 0/8, floor touches 0).
- Working coins under the cut: HYPEUSD, ADAUSD, ZECUSD, TAOUSD, ETHUSD. Best by main passes then net: ADAUSD.

## 4. Controls and limits

- All runs are single-coin, no-swap, full $1,000 slot, one position; every trade coin matches the run's coin.
- Per-coin raw dip signal bars match S.gen_signals for every pullback and both slices (checked in script).
- Per-coin round-trip spread from spread_table.json: HYPEUSD 0.0226%; ADAUSD 0.0578%; ZECUSD 0.0599%; TAOUSD 0.0592%; ETHUSD 0.0064%.
- Real watch-row path: watch row at signal close -> wait up to the rule hold cap for row net >= push figure -> enter at push price -> exits scan the next hold bars.
- Qualification: main trades >= 10, main net > $0, unseen net > $0. Working rule also needs at least 1 of 45 main starts to pass the +12% / -3% contest path.
- Unseen slice is 39 days and allows 8 starts; it is a short check. 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.
- Sample note: HYPEUSD, TAOUSD and ETHUSD best settings have only 4, 6 and 3 unseen trades; their positive unseen net is a thin check. ADAUSD has 10 and ZECUSD has 28 unseen trades.

Files: `sweep_out/sequence_coin_own_rule_sweep_rambo.json`, `sequence_coin_own_rule_sweep_2026_12_23.py`, this report.
