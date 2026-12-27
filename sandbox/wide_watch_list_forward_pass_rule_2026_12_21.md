# Watch-list forward paper books — pass rule written before first trade

Written: 2026-12-21T20:22:19+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Forward pass rule (same for all seven books)

A book **passes only if all three are true**:

1. It has at least **20 closed trades**.
2. **Both halves pay**: split the closed trades at floor(n/2). Net PnL of the first half must be > 0 and net PnL of the second half must be > 0.
3. **It beats its shuffle**: the book's net PnL per closed trade must be greater than the 20-shuffle test maximum per trade from its own backtest variant.

A book that closes **3 losing trades in a row** goes to **watch-list only, no size** (`watch_only=true`, `size_enabled=false`). Later signals are watched but no position is opened until the book is manually reset.

The shuffle benchmark is scaled per trade so the 20-trade forward floor is compared with the shuffle on the same unit: backtest 20-shuffle test maximum divided by the backtest test trade count.

## Books and pre-written benchmarks

| Book key | Coin | Push | Window | Trail | Confidence floor | Thin | Shuffle max (backtest) | Backtest test trades | Shuffle benchmark per trade |
|---|---|---:|---:|---|---:|---|---:|---:|---:|
| `wide_avax_hump_p010_w90_rule_c40` | AVAXUSD | $0.10 | 90m | rule 0.5% | 40% | no | $41.00 | 12 | $3.4167 |
| `wide_btc_hump_p100_wconsole_rule_cnone` | BTCUSD | $1.00 | console rotation | rule 0.5% | off | no | $111.27 | 21 | $5.2986 |
| `wide_eth_dip_p025_w90_none_cnone` | ETHUSD | $0.25 | 90m | none | off | no | $213.85 | 71 | $3.0120 |
| `wide_hbar_dip_p050_w90_none_cnone` | HBARUSD | $0.50 | 90m | none | off | no | $34.94 | 35 | $0.9983 |
| `wide_pump_dip_p100_w60_none_c40` | PUMPUSD | $1.00 | 60m | none | 40% | no | $-2.03 | 10 | $-0.2030 |
| `wide_sol_dip_p100_w120_rule_cnone` | SOLUSD | $1.00 | 120m | rule 2% | off | no | $222.41 | 73 | $3.0467 |
| `wide_uni_hump_p100_w180_rule_c30` | UNIUSD | $1.00 | 180m | rule 0.5% | 30% | no | $71.35 | 29 | $2.4603 |

## Start

Each book gets a fresh $1,000 start balance. Trades use the fixed goal exit at 5% risk notional (`min($1000, $50 / stop_fraction)`) and the live contest pair spread cost.
Runner loop and heartbeat are 15 seconds, the same as the eight running family books. This runner uses its own PID, state, event, tally, heartbeat, and log files; the eight running books are not touched.

The console does not read these paper books. Live score is in each `paper_forward_<key>_tally.json` and the combined `wide_watch_list_paper_books_tally.json`.
