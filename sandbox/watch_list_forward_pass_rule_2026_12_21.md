# Watch-list forward paper books — pass rule written before first trade

Written: 2026-12-21T19:01:15+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Forward pass rule (same for all three books)

A book **passes only if all three are true**:

1. It has at least **20 closed trades**.
2. **Both halves pay**: split the closed trades at floor(n/2). Net PnL of the first half must be > 0 and net PnL of the second half must be > 0.
3. **It beats its shuffle**: the book's net PnL per closed trade must be greater than the 20-shuffle test maximum per trade from its own backtest variant.

A book that closes **3 losing trades in a row** goes to **watch-list only, no size** (`watch_only=true`, `size_enabled=false`). Later signals are watched but no position is opened until the book is manually reset.

The shuffle benchmark is scaled per trade so the 20-trade forward floor is compared with the shuffle on the same unit: backtest 20-shuffle test maximum divided by the backtest test trade count.

## Books and pre-written benchmarks

| Book key | Coin | Push | Window | Trail | Confidence floor | Thin | Shuffle max (backtest) | Backtest test trades | Shuffle benchmark per trade |
|---|---|---:|---:|---|---:|---|---:|---:|---:|
| `watchpath_uni_p100_w180_c30` | UNIUSD | $1.00 | 180m | rule 0.5% | 30% | no | $107.76 | 29 | $3.7159 |
| `watchpath_ondo_p050_w60_c40` | ONDOUSD | $0.50 | 60m | rule (none) | 40% | YES | $15.73 | 1 | $15.7300 |
| `watchpath_sol_p100_w120_notrail` | SOLUSD | $1.00 | 120m | none | off | no | $187.57 | 73 | $2.5695 |

## Start

Each book gets a fresh $1,000 start balance. Trades use the fixed goal exit at 5% risk notional (`min($1000, $50 / stop_fraction)`) and the live contest pair spread cost.
Runner loop and heartbeat are 15 seconds, the same as the eight running family books. This runner uses its own PID, state, event, tally, heartbeat, and log files; the eight running books are not touched.

The console does not read these paper books. Live score is in each `paper_forward_<key>_tally.json` and the combined `watch_list_paper_books_tally.json`.
