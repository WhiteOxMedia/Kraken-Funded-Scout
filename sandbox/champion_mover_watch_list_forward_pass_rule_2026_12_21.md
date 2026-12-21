# Watch-list forward paper books — pass rule written before first trade

Written: 2026-12-21T22:03:18+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Forward pass rule (same for all books)

A book **passes only if all three are true**:

1. It has at least **20 closed trades**.
2. **Both halves pay**: split the closed trades at floor(n/2). Net PnL of the first half must be > 0 and net PnL of the second half must be > 0.
3. **It beats its shuffle**: the book's net PnL per closed trade must be greater than the 20-shuffle test maximum per trade from its own backtest variant.

A book that closes **3 losing trades in a row** goes to **watch-list only, no size** (`watch_only=true`, `size_enabled=false`). Later signals are watched but no position is opened until the book is manually reset.

The shuffle benchmark is scaled per trade so the 20-trade forward floor is compared with the shuffle on the same unit: backtest 20-shuffle test maximum divided by the backtest test trade count.

## Books and pre-written benchmarks

| Book key | Coin | Push | Window | Trail | Confidence floor | Thin | Shuffle max (backtest) | Backtest test trades | Shuffle benchmark per trade |
|---|---|---:|---:|---|---:|---|---:|---:|---:|
| `champ_xrp_up_3pct_0p5pct_racer_exits` | XRPUSD | $0.10 | console rotation | none | off | no | $54.66 | 95 | $0.5754 |
| `champ_v2_ldo_dip_1pct_0p5pct_cd240_g3_s1p5_h120_half_trail` | LDOUSD | $0.10 | console rotation | half at goal, trail 1.5% | off | no | $71.30 | 235 | $0.3034 |
| `champ_v2_trump_up_1pct_1pct_cd240_g8_s2p5_h240_half_trail` | TRUMPUSD | $0.10 | console rotation | half at goal, trail 2.5% | off | no | $69.52 | 83 | $0.8376 |

## Start

Each book gets a fresh $1,000 start balance. Champion mover books use 0.08% contest round-trip cost; exits and stops are the selected survivor setting (racer active exits, fixed goal/stop/hold, or variant 2 half at goal plus trail on the rest). Variant 2 books also use the selected per-coin cooldown. Position size is 5% risk notional capped at $1,000.
Runner loop and heartbeat are 15 seconds, the same as the eight running family books. This runner uses its own PID, state, event, tally, heartbeat, and log files; the eight running books are not touched.

The console does not read these paper books. Live score is in each `paper_forward_<key>_tally.json` and the combined `champion_mover_watch_list_paper_books_tally.json`.

## Drop note (2026-12-21)

- ETC champion book dropped: passes by $3.16 (noise). Kept books: XRP, LDO, TRUMP. Archived files are in `dropped_champion_books_2026_12_21/`.
