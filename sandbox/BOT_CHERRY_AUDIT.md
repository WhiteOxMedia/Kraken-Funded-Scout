# Bot + cherry-picker deep dissection (2026-12-16)

## 1. Data inventory

### Exists
- Live bot at `C:\Users\owner\Workspace\kraken_xrp_trading_bot`, PID 23804, heartbeat fresh (`status: trading`).
- `logs/bot.log` + daily rotations. Current log: ticks #46-#51 from 09:27 to 11:02 UTC, all `Action: none`, no open positions, no live cherry trade. Tick spacing is ~18m30s-18m45s, not 15m, because the 60s cherry tick takes ~15s extra.
- `cherry_picker_record.jsonl`: one row only, `day_close` 2026-12-15 balance $110.10. No pick/buy/sell rows before this work.
- `cherry_picker_state.json`: only `day_date`, `day_balance`, `day_ts`, `day_tz` before this work.
- Bot Postgres/Neon DB via `db.py` (read-only inventory via `sandbox/inspect_bot_db.py`):
  - `positions` 257 rows, all `is_open=false` (latest Nov 17)
  - `trades` 614 rows (last Dec 9 CAT sell)
  - `signals` 15,027 rows (last Nov 17)
  - `scout_signals` 511, `scout_challenge_trades` 3, `scout_tournament_winners` 50,332
  - no cherry-trade rows; `withdrawals` 0
- `bot_state`: `is_running=true`, stale legacy `in_position=true` with XMR `entry_price=362.73`, `entry_volume=0.48297`, last trade timestamp Nov 17; `total_pnl=722.02`, `total_trades=577`; `config_json={"safe_mode": false, "paper_mode": false}`.
- Live Kraken balance: $110.10 USD, no coin holdings.
- Live ledger fee evidence: last 10 fills Nov 15-Dec 9 have `fee/cost = 0.800%` per side (1.60% round trip). Earlier fills: Aug 0.499%, Sep 0.357%, Oct 0.468%, Nov 0.800%, Dec 0.800%.
- Scout files: `spread_table.json` (per-coin spread), `racer_config.json` live rule ID 71 untouched, lock hash unchanged.
- Earlier simulation artifacts in `sandbox/`: `CHERRY_PICKER_RESULTS.md`, `CHERRY_PICKER_V2_RESULTS.md`, `cherry_picker_results.jsonl`.

### Missing / wrong
- No saved script or output file on disk for the previously quoted bot medians `$83.89 at $100, $109.06 at $130`; only the numbers were supplied.
- Earlier cherry-picker experiments tested a DIFFERENT picker on the Scout push flow (4 contest tiers, `small` exits stop -3%, goal +4%, trail arm +1.5%, drop -1.2%, hold 120m, $100 min ticket). They did NOT test the live bot rule (+2.5%/24m, +1.50% goal, -1.25% stop, 180m, $50 min ticket).
- `cherry_picker.py` had NO learning: no memory, no outcome review, no score/rank beyond raw `move_pct`; `record_sell` wrote records that nothing read; no-candidate/BTC-gate-down scans were only debug-logged.
- `record_pick` omitted `anchor_ts`, `anchor_price`, `latest_ts`, `minutes`; `record_buy`/`record_sell` omitted several fields; no scan history.
- `gearbox.ROUND_TRIP_FEE_PCT = 0.08` was 20x too low vs actual 1.60% round trip; `small_balance.py` and `config.py` repeated 0.08; `_execute_sell` ignored the buy fee in realized PnL.
- BTC gate cache path uses completed 15m buckets; Kraken fallback includes the current in-progress 15m bar.
- `bot_state.in_position=true` is stale legacy state; no open position in `positions`.
- No `gearbox_state.json` or `small_balance_watch.json` exists.

## 2. Dissection (unseen back tape 2026-01-01..2026-08-12, 224 days, 13 coins)

Baseline: 4,386 signal minutes with BTC gate (completed 15m) and +2.5%/24m; actual 0.80%/side fee + spread; close-mode exits (live-like).

### Per coin, all signals, fixed $100 notional
| coin | signals | avg move | net win% | mean net | stop% | goal% | time% | avg hold | spread% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSD | 161 | 3.04 | 20.5 | -1.755% | 56.5 | 42.2 | 1.2 | 31.0m | 0.041 |
| AVAXUSD | 105 | 3.12 | 28.6 | -0.805% | 25.7 | 63.8 | 10.5 | 64.8m | 0.045 |
| BTCUSD | 0 | - | - | never reaches +2.5% with gate | | | | | 0.002 |
| ETHUSD | 84 | 3.79 | 36.9 | -1.125% | 31.0 | 50.0 | 19.0 | 64.5m | 0.005 |
| HYPEUSD | 444 | 3.51 | 17.8 | -1.763% | 58.8 | 41.2 | 0.0 | 32.4m | 0.026 |
| NEARUSD | 630 | 3.14 | 17.8 | -1.756% | 56.7 | 41.4 | 1.9 | 34.7m | 0.040 |
| SOLUSD | 33 | 3.38 | 3.0 | -2.328% | 57.6 | 9.1 | 33.3 | 109.3m | 0.018 |
| SUIUSD | 316 | 3.16 | 32.6 | -1.301% | 41.1 | 51.6 | 7.3 | 47.4m | 0.022 |
| TAOUSD | 591 | 3.27 | 19.5 | -1.584% | 49.2 | 47.4 | 3.4 | 41.8m | 0.072 |
| TRXUSD | 0 | - | - | never reaches +2.5% with gate | | | | | 0.008 |
| UNIUSD | 287 | 5.23 | 16.7 | -1.864% | 61.7 | 34.8 | 3.5 | 40.4m | 0.050 |
| XRPUSD | 56 | 3.35 | 16.1 | -2.036% | 66.1 | 28.6 | 5.4 | 35.2m | 0.010 |
| ZECUSD | 1679 | 3.73 | 29.4 | -1.568% | 53.6 | 44.5 | 1.9 | 29.0m | 0.040 |

All-signal mean net: -1.609%; median -2.889%. Every coin is negative after actual fees.

### Exit play-out (all signals)
- Goal: 1,930 (44.0%), avg gross +1.835%, avg net +0.179%, net win 54.6%, avg hold 33.0m.
- Stop: 2,316 (52.8%), avg gross -1.467%, avg net -3.095%, avg hold 30.3m.
- Time: 140 (3.2%), avg gross -0.028%, avg net -1.664%, hold 180m.
- MFE median 2.10%, mean 3.68%; P(MFE>=1.5%)=62.5%, P(MFE>=3%)=38.6%.
- MAE median -2.14%, mean -2.73%; P(MAE<=-1.25%)=69.0%.
- Close-mode goal exits overshoot to +1.835% gross on average, just enough to make those trades roughly break-even after fees; stops and time exits lose the full fee plus move. The rule's gross edge is only +0.03-0.04% per signal, roughly 40x smaller than the 1.60% round-trip fee.

### Move size, speed, volume, time of day
- Move size mean net: 2.5-3% -1.528%; 3-4% -1.659%; 4-5% -1.782%; 5-7% -1.443%; 7%+ -2.106%. All negative.
- Recent 5m speed buckets: mean net -1.54% to -1.67%; all negative.
- Volume ratio buckets: mean net -1.58% to -1.74%; all negative.
- Hour of day: every UTC hour has negative mean net; best hours 01 (-1.134%), 15 (-1.194%), 20 (-1.219%); worst 00 (-2.322%), 06 (-2.230%), 12 (-2.103%). Grouping hours 01,07,15,18,20 still -1.096% H1 / -1.323% H2.
- Candidate count: n_cand=1 -1.601% H1/-1.578% H2; n_cand>=2 -1.673%/-1.736%.
- Gate mode: completed -1.618%/-1.600%; in_progress -1.657%/-1.515%; gate off worse -1.739%/-1.616%.
- Require OK at t and t-24: -1.601%/-1.626%. Entry next open: -1.611%/-1.590%.

### Portfolio picks (one position, fixed $100 notional, actual fee, 224 days)
- 413 portfolio picks; net win 22.0%; total net -$643.19; mean -1.556%/trade.
- Picks by coin: ZEC 133 (32.2%, 27.8% win, -$213.91); NEAR 73 (17.7%, 12.3%, -$136.44); TAO 68 (16.5%, 26.5%, -$102.25); HYPE 45 (10.9%, 22.2%, -$70.77); UNI 28 (6.8%, 14.3%, -$25.87); SUI 24 (5.8%, 12.5%, -$44.05); ADA 14 (3.4%, 14.3%, -$21.11); AVAX 10 (2.4%, 30.0%, -$8.05); ETH 8 (1.9%, 37.5%, -$7.43); SOL 5, XRP 5; BTC 0, TRX 0.
- Compounding all-cash at real ticket sizes hits the $50 min ticket and stops: median to end of unseen window $49.69-$50.01 at $100, $49.99 at $110.10, $49.94-$49.96 at $130 (all below start). Means were only $56-$62.
- Fixed $50 ticket slows the bleed but still loses: 60-day horizon medians baseline $49.69/$49.73 at $100 and $49.78/$49.84 at $130. Splitting $100 into two tickets is blocked by the $50 min ticket; at $130 a second ticket leaves idle cash and still has negative per-trade expectancy.

### Ranking / scoring
- Live scan sorts by `(-move_pct, ACTIVE_COINS order)`. The pick is simply the largest raw 24m move; no use of outcomes, win rate, coin quality, spread, or speed. BTC/TRX never qualify; ZEC produces 38% of signals and 32% of picks.
- Alternative ranking by learned score (EWMA/shadow) produced no improvement (medians ~$49.5-$50.0 vs baseline $49.82/$49.64).
- Best loss-reducing filters still lose after fees on both halves (60-day starts, fixed horizon):
  - only AVAX+ETH+SUI: $80.90/$80.81 at $100, $105.17/$105.06 at $130 (both below start; front tape $68.20/$87.75 at $100, $88.66/$114.08 at $130).
  - only AVAX+ETH: $91.23/$94.82 at $100, $118.60/$123.27 at $130 (both below start; front tape $83.06/$90.25 at $100, $107.97/$117.33 at $130).
  - move>=5%: $81.73/$69.03 at $100, $106.25/$89.73 at $130; still below start.
  - hours 01,07,15,18,20: $66.36/$49.89 at $100, $86.27/$59.11 at $130; still below start.
  - spread<=0.03%: $57.41/$70.92 at $100, $74.63/$92.20 at $130; still below start.
- Exhaustive simple subset search found 0 groups with positive mean net on BOTH halves across coin×hour, coin×move, coin×r5, coin×volratio, hour×move, hour×r5, coin×spread.
- Exit grid (378 stop/goal/hold combinations, close mode): 0 combinations with positive mean net on both halves. Best min-half mean net was still about -1.45%. Even with ZERO fee (spread only), best min-half mean net was only +0.13% to +0.15%/trade. HL mode best was about -1.34%.

### Learning test (causal, only closed outcomes known before decisions; 60-day horizon, both halves)
At $100:
| variant | H1 median | H1 trades | H2 median | H2 trades |
|---|---:|---:|---:|---:|
| baseline | $49.82 | 3,666 | $49.64 | 3,832 |
| skip coin after loss (permanent) | $80.12 | 1,109 | $81.06 | 965 |
| circuit pause 1 loss 24h | $55.94 | 3,305 | $50.10 | 2,844 |
| circuit pause 2 losses 72h | $57.46 | 2,974 | $52.94 | 2,933 |
| EWMA skip / shadow EWMA / rank EWMA | ~$49.5-$50.0 | ~3,300-3,700 | ~$49.7-$50.0 | ~3,400-3,700 |

At $130: baseline $49.55/$49.51; skip-after-loss $104.15/$105.37; circuit 1-loss 24h $72.72/$63.90; circuit 2-loss 72h $74.70/$68.82. All below start. Front tape: baseline $49.67/$49.88; skip-after-loss $82.17/$80.41; circuit 1-loss 24h $54.65/$55.61; circuit 2-loss 72h $49.83/$52.65; all below start.

Conclusion: learning from outcomes can only slow or stop losses here; it does not create positive edge. Active skip/rank variants were NOT enabled live.

## 3. Changes made (one at a time) and measured effects

### Change 1 - fee accounting bug fix
Files: `gearbox.py`, `small_balance.py`, `config.py`, `cherry_picker.py`, `bot_engine.py`, tests.
- `gearbox.FEE_SIDE_PCT = 0.80`; `gearbox.ROUND_TRIP_FEE_PCT = 1.60` (was 0.08); `small_balance.ROUND_TRIP_FEE_PCT = 1.60`; `config.round_trip_fee_pct = 1.60`.
- `round_trip_net_result` now uses actual sell fee from the fill plus estimated buy fee at 0.80%/side, and records `buy_fee_usd` / `sell_fee_usd`.
- `_execute_sell` realized PnL now subtracts the estimated buy fee as well as the sell fee.
- Measured effect (accounting only, not a rule change): a +2.0% gross round trip on $99 now reports +$0.38 net instead of +$1.90, and round-trip cost $1.58 instead of $0.08. Reported live PnL no longer overstates wins ~5x. No entry/exit thresholds changed.

### Change 2 - cherry-picker logging + outcome learning gap fix (passive)
Files: `cherry_picker.py`, `bot_engine.py`, `test_cherry_picker.py`.
- Added `record_scan`: records candidate scans when any coin is >= +2.50% (even with BTC gate down) or when the BTC gate flips; includes gate reason/source, candidates with price/move/anchor/latest timestamps/minutes/source.
- `record_pick` now includes `anchor_price`, `anchor_ts`, `latest_ts`, `minutes`.
- `record_buy` now includes those plus `btc_gate_ok`, `source`.
- `record_sell` now includes `entry_price`, `entry_timestamp`, `hold_min`, fee split, net after cost, and `coin_learning` snapshot.
- Added `_update_learning_state`: persists per-coin and total stats in `cherry_picker_state.json` from BOTH wins and losses (trades, wins, losses, win rate, net PnL USD, sum/avg net %, EWMA net % alpha 0.3, win/loss streaks, last outcome/reason/time); dedupes sells by trade/order id.
- `_cherry_picker_entry` calls `record_scan` in a try/except so a logging failure can never block a trade.
- Measured effect: no change to live trades yet (passive; process still runs old code). Effect is that scans, full pick fields, full exit outcomes and win/loss learning state are now captured. Hermetic tests prove a win (SOL) and a loss (ADA) update totals to 2 trades, 1 win, 1 loss with separate coin stats.

### Not changed
- Live entry rule, exits, ranking, ticket sizing, cooldown, Scout rule/lock/push settings, Kraken keys. No live restart. Live record/state/log were only read, not modified.

## 4. Checks run
- `test_cherry_picker.py`: 22 passed, 0 failed.
- `test_gearbox_gaps.py`: 25 passed, 0 failed.
- `test_small_balance.py`: 23 passed, 0 failed.
- `test_fills.py`: 27 passed, 0 failed.
- Live files verified unchanged after edits: `cherry_picker_record.jsonl` still only the Dec 15 day_close; `cherry_picker_state.json` still only day fields; log tick #51 at 11:02 UTC, no open positions, no cherry trade.

## 5. What owner needs to decide
1. Restart bot PID 23804 to load the fee/logging/learning fixes; until restart it runs old code and records nothing new.
2. Decide whether to keep cherry entries enabled. Data proves the current rule has negative edge at 0.80%/side (goal 1.50% < 1.60% fee) and no tested change is positive on both halves. Options: pause cherry buys, reduce fee venue/order type, or accept slower bleed with a filter (e.g., AVAX+ETH only, still loses ~5-9% over 60 days, not profitable).
3. Confirm whether to clean the stale `bot_state.in_position=true` legacy row (no open position; balance $110.10).
4. If a lower fee tier or different execution cost becomes available, re-run the unseen tests before enabling any entry/exit change.
