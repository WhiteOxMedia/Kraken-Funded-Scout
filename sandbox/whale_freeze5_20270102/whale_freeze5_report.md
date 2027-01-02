# Whale / order-block entry on frozen twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit; exact tag contains crash-bid and arm T tide code.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`. Rule implemented in batch copy `C:\scout_twin\scout_sandbox\fast_1k_ideas\crash_bid_whale_freeze5_20270102\runner_whale.py` and `whale_signal.py`; precomputed path events in `whale_events_*.npz`. No worktree file changed.
- Paper only: no push, no merge, no live change, no restart. `scoreboard.md` was not edited.
- Tape: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off.
- Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier crash-bid tables). Win = closed trade with net cents > 0; win rate = wins / all closed trades.

## Working definitions

- **push**: close[t] >= close[t-N]*(1+X/100), all bars t-N..t valid, new crossing at t (condition false at t-1). Start s=t-N; push high=max high[s..t]. Pairs: X=3% N=30; X=5% N=60.
- **order_block**: Last down candle (close<open) strictly before push start s, within 120 bars. Block low/high are that candle low/high.
- **setup**: After push, wait up to 480 minutes for a bar whose low<=block high and high>=block low (pullback into block). Rejection = a bar at/after pullback that touches the block (low<=block high) and closes above block low (close>block low).
- **last_swing_high**: Latest confirmed 2-bar swing high strictly below the push high, with centre before the first pullback bar. A 2-bar swing high is a valid bar whose high is strictly above the 2 bars before and the 2 bars after; it is confirmed 2 bars later. Search back up to 120 bars before push start; if none, skip setup.
- **entry**: First bar after rejection whose close is strictly above the last swing high; same bar can be rejection and entry. Fill at that bar close with the depth gate and bar-volume fill walk.
- **stop**: block low * (1 - 0.003), i.e. 0.3% just below block low; exit at min(open, stop) if the bar low reaches it.
- **unmitigated_level**: A push high not exceeded (high > level) by any later bar since that push. Goal at entry is the nearest active unmitigated level above entry close (the push own level if still active); if none exists, no price goal and the 480m cap applies.
- **goal_variant**: The fixed +2% row uses entry fill price * 1.02 instead of the unmitigated level; stop and 480m cap unchanged.
- **time_cap**: 480 minutes after entry for every trade when target/stop not hit; exit at close.
- **fill_fee**: Entry cost from the runner bar-volume depth walk from close toward bar high, limited by bar V; hourly depth cap same formula as crash-bid for all 54 coins; 0.40% round-trip contest fee on exit.

## Results

| Row | Turns | Entries / start day | Mean days to pass | Median days to pass | Passes / 2,760 | Floor hits | Worst trade $ | Win rate | Worst path $ | Wins | Losses | Zero-net | Mean win $ | Mean loss $ | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Push 3% in 30m, stop below block, goal unmitigated level | 10092 | 3.66 | 44.18 | 40.05 | 61 (2.21%) | 2699 | -$2,022.40 | 31.68% | 7,912.07 | 3197 | 6895 | 0 | +$102.35 | -$64.73 | -$119,121.42 |
| Push 5% in 60m, stop below block, goal unmitigated level | 7021 | 2.54 | 80.23 | 71.56 | 151 (5.47%) | 2609 | -$1,458.12 | 39.38% | 8,372.10 | 2765 | 4256 | 0 | +$192.32 | -$105.42 | $83,098.83 |
| Push 3% in 30m, stop below block, fixed +2% goal | 11267 | 4.08 | 38.36 | 42.05 | 26 (0.94%) | 2734 | -$1,296.59 | 44.35% | 8,857.58 | 4997 | 6270 | 0 | +$54.42 | -$59.90 | -$103,604.94 |
| Current live $10k crash-bid 5% bid, +4% goal, 480m hold | 77828 | 28.20 | 238.43 | 196.24 | 2736 (99.13%) | 24 | -$236.06 | 54.09% | 9,700.00 | 42097 | 35731 | 0 | +$83.36 | -$41.77 | $2,016,785.19 |

## Exit mix and target mix

| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Whale target level | Whale target fixed | Whale target cap | Depth skips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Push 3% in 30m, stop below block, goal unmitigated level | 1306 | 5571 | 2699 | 40 | 476 | 4379 | 0 | 5713 | 83320 |
| Push 5% in 60m, stop below block, goal unmitigated level | 805 | 2889 | 2667 | 122 | 538 | 2460 | 0 | 4561 | 74360 |
| Push 3% in 30m, stop below block, fixed +2% goal | 4915 | 5341 | 500 | 0 | 511 | 0 | 11267 | 0 | 95140 |
| Current live $10k crash-bid 5% bid, +4% goal, 480m hold | 27026 | 0 | 49249 | 1529 | 24 | 0 | 0 | 0 | 0 |

## Plain answer

- **Does the whale entry fire often enough to matter?** It fires, but far less often than crash-bid, so it is not often enough to matter as a replacement for crash-bid. The whale rows made 10,092, 7,021, and 11,267 entries, or 3.66, 2.54, and 4.08 entries per start-day (path-start) versus 77,828 entries and 28.20 per start-day for crash-bid. That is 13.0%, 9.0%, and 14.5% of crash-bid entries. There are enough trades to measure the rule (7,021 to 11,267 closed trades), but not enough activity to be a drop-in replacement.
- **Structure target vs fixed +2% (both on 3%/30m push):** pass count 61 structural vs 26 fixed; floor hits 2699 vs 2734; win rate 31.68% vs 44.35%; total net $-119,121.42 vs $-103,604.94; worst trade -2,022.40 vs -1,296.59. The structural goal did not help net or win rate: 5,713 of 10,092 entries (56.6%) had no active unmitigated level and depended on the 480m cap; the cap exits were 2,699.
- **Why the floors:** the 0.3%-below-block stop can be far below entry because the last down candle before the push can be an old, far-away bar. Worst trades were -2,022.40, -1,458.12, and -1,296.59 on a $3,000 ticket versus -236.06 for crash-bid. Stop exits were 5,571, 2,889, and 5,341. A single outsized stop loss can take a large part of the $300 floor cushion.
- **Push 3% in 30m, stop below block, goal unmitigated level vs crash-bid:** passes 61 vs 2736; floor hits 2699 vs 24; win rate 31.68% vs 54.09%; mean days to pass 44.18 vs 238.43; total net $-119,121.42 vs $2,016,785.19; worst trade -2,022.40 vs -236.06. Beats crash-bid on passes, floor hits and total net: NO. Higher win rate: NO.
- **Push 5% in 60m, stop below block, goal unmitigated level vs crash-bid:** passes 151 vs 2736; floor hits 2609 vs 24; win rate 39.38% vs 54.09%; mean days to pass 80.23 vs 238.43; total net $83,098.83 vs $2,016,785.19; worst trade -1,458.12 vs -236.06. Beats crash-bid on passes, floor hits and total net: NO. Higher win rate: NO.
- **Push 3% in 30m, stop below block, fixed +2% goal vs crash-bid:** passes 26 vs 2736; floor hits 2734 vs 24; win rate 44.35% vs 54.09%; mean days to pass 38.36 vs 238.43; total net $-103,604.94 vs $2,016,785.19; worst trade -1,296.59 vs -236.06. Beats crash-bid on passes, floor hits and total net: NO. Higher win rate: NO.
- **Verdict:** NO whale row beats the comparison crash-bid row. Crash-bid passes 2,736 of 2,760 starts with 24 floor hits; the best whale row (5%/60m) passes 151 with 2,609 floor hits. Only 5%/60m has positive total net (+$83,098.83), but it still loses 94.5% of starts to the floor and has a 39.38% win rate and -$1,458.12 worst trade.

## Needed from Anthony

- No live change was made; whale is paper-only and not recommended for live on these numbers.
- Decide whether to keep whale as a research side probe (5%/60m is the only positive-net row) or drop it. If continuing, define a risk guard for the block stop: require the order block to be close/recent, or cap stop distance (e.g. max % from entry) so one trade cannot lose $1,300-$2,000 on a $3,000 ticket.
- Confirm whether the 0.3% offset below block low is intended as the only stop rule or whether a maximum stop distance is allowed. Current exact rule produced the worst-trade and floor results above.

## Raw records vs metric files

- whale_10k_3_30_struct: files 558 (138 det + 420 boot); errors 0; entries 10092 vs raw 10092 match=True; closes 10092 vs raw 10092 match=True; net cents -11912142 vs raw -11912142 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- whale_10k_5_60_struct: files 718 (138 det + 580 boot); errors 0; entries 7021 vs raw 7021 match=True; closes 7021 vs raw 7021 match=True; net cents 8309883 vs raw 8309883 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- whale_10k_3_30_fixed2: files 558 (138 det + 420 boot); errors 0; entries 11267 vs raw 11267 match=True; closes 11267 vs raw 11267 match=True; net cents -10360494 vs raw -10360494 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- cmp_10k_crashbid_x5_g4_h480: files 2898 (138 det + 2760 boot); errors 0; entries 77828 vs raw 77828 match=True; closes 77828 vs raw 77828 match=True; net cents 201678519 vs raw 201678519 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.

