# Change-of-character veto and four pattern entries on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch files `runner_veto_pattern.py`, `veto_signal.py`, `veto_signal.js`, `pattern_signal.js`, `build_veto_events.py`, `build_pattern_events.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Tape: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off; hold cap 480m.
- Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier crash-bid tables); raw total entries also shown. Win = closed trade with net cents > 0; win rate = wins / all closed trades. Worst path = minimum per-start minimum/balance in metric files.

## Working definitions

- **veto**: Confirmed 2-bar swing low: valid bar p is a swing low when low[p] is strictly below lows of p-2,p-1,p+1,p+2; confirmed at p+2. Structure = latest confirmed swing low with pivot in the last 240 bars that is higher than the previous confirmed swing low. Change of character = a valid bar closes strictly below that higher low, then a later red bar (close < open) confirms it; a close back above the higher low before that red bar cancels the pending break. Veto is live for bars confirming_bar+1 through the rebuild bar inclusive: no crash-bid entry on any live bar. Rebuild = a new confirmed swing low (pivot centre after the confirming bar) higher than the previous swing low during the veto, followed by a valid close strictly above the latest confirmed 2-bar swing high (strictly above highs of q-2,q-1,q+1,q+2, confirmed at q+2). Intervals are half-open local-bar [start,end); global tape path -1 and same 20 bootstrap maps as prior work. Crash-bid veto row uses veto-only; no other filter changed.
- **sweep**: Two confirmed 2-bar swing lows within 0.2% of the lower low, pivot centres <=60 bars apart. Sweep bar S (after both confirmations) has low[S] below both lows and close[S] above the higher low. Last swing high before S = latest confirmed 2-bar swing high with pivot < S within 240 bars. Breakout T = first later valid close above that swing high within 480 bars; setup aborts if a low <= sweep low before breakout. Push high = max high from S through bar before entry. Entry on the first later bar B whose low touches that swing high (limit at the high; fill=min(open[B], swing high)), within 480 bars of T; setup aborts if B low <= sweep low. Stop = sweep_low*0.997 (then 2% stop cap). Target = push high if above entry, else 480m cap.
- **morning_star**: Bar i red with body >=0.5% of red close; bar i+1 body <=25% of red body; bar i+2 green and close above red midpoint (open+close)/2. Pattern low = min low(i,i+1,i+2); stop = pattern low*0.997 (then 2% stop cap). Pullback high = high[i+1]. Entry = green bar close above pullback high: bar i+2 if it qualifies, otherwise first later green bar closing above pullback high within 480 bars; setup aborts if a low <= pattern low before entry. Entry at that close; target 2R from fill and capped stop, else 480m cap.
- **engulfing**: Red bar t has low[t] within 0.5% (absolute difference / swing low <=0.5%) of a confirmed 2-bar swing low with pivot in the last 240 bars known by t. Next bar t+1 green, open_g <= close_red, close_g > open_red, green body > red body (body covering). Entry at green close. Stop = min(low red, low green)*0.997 (then 2% stop cap). Target = last confirmed 2-bar swing high known at entry (within 240 bars) if it is at least 1.5R above fill using capped stop; else 480m cap.
- **volume_reversal**: 1m tape rolled to non-overlapping 15m bars (15 minutes, UTC index blocks). Volume fallback = sum of tape USD turnover C*V; whale minute rollup files (whale_data/whale_minutes_*.jsonl) were searched and none existed for the tape dates, so fallback was used for every bar (builder supports rollup volume when present). Spike bar k: volume >=2x mean of prior 4 15m bars (prior 60m), and low[k] <= lows of prior 7 15m bars (lowest of last 8). Reversal at that low = hammer on bar k (lower wick >=2x body, body>0) OR morning star ending at bar k on 15m bars (red body >=0.5% of red close, small body <=25%, green close > red midpoint). Pattern low = low[k]; stop = pattern low*0.997 (then 2% stop cap). Entry = first later 15m close above its 9-bar simple moving average of 15m closes (MA includes entry bar), within 480m (32 bars); entry minute is the last minute of that 15m bar. Target 2R from fill and capped stop, else 480m cap.

## Priority 1: veto rows (crash-bid, $10k, 1 slot $3,000)

| Row | Turns | Entries total | Entries / start day | Passes / 2,760 | Floor hits | Mean days to pass | Median days to pass | Win rate | Worst trade $ | Worst path $ | Wins | Losses | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Priority 1: crash-bid 5% bid / +4% goal / 480m, change-of-character veto ON | 163166 | 163166 | 59.12 | 126 (4.57%) | 1479 | 893.08 | 893.08 | 42.93% | -$284.63 | 9,700.00 | 70055 | 93111 | $191,686.05 |
| Priority 1 comparison: same crash-bid 5% bid row, veto OFF (existing row) | 77828 | 77828 | 28.20 | 2736 (99.13%) | 24 | 238.43 | 196.24 | 54.09% | -$236.06 | 9,700.00 | 42097 | 35731 | $2,016,785.19 |
| Priority 1: crash-bid 4% bid / +4% goal / 480m, change-of-character veto ON | 68519 | 68520 | 24.83 | 0 (0.00%) | 2685 | N/A | N/A | 34.32% | -$284.63 | 7,314.54 | 23514 | 45005 | -$759,870.43 |

## Priority 2: pattern rows ($10k, 1 slot $3,000, 2% stop cap, veto OFF, 480m cap)

| Row | Turns | Entries total | Entries / start day | Passes / 2,760 | Floor hits | Mean days to pass | Median days to pass | Win rate | Worst trade $ | Worst path $ | Wins | Losses | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Priority 2: sweep (2 equal lows 0.2% / 60 bars, sweep + reclaim, breakout, pullback entry) | 6016 | 6016 | 2.18 | 0 (0.00%) | 2760 | N/A | N/A | 8.14% | -$79.16 | 9,679.84 | 490 | 5516 | -$65,196.18 |
| Priority 2: morning star (red >=0.5%, small body <=25%, green > red middle) | 22981 | 22981 | 8.33 | 6 (0.22%) | 2754 | 104.37 | 104.39 | 37.72% | -$527.42 | 9,557.92 | 8669 | 14312 | -$165,196.71 |
| Priority 2: engulfing near 240-bar swing low, small red then green cover | 7033 | 7033 | 2.55 | 0 (0.00%) | 2760 | N/A | N/A | 19.15% | -$1,212.31 | 8,579.36 | 1347 | 5686 | -$82,690.02 |
| Priority 2: volume reversal over 9 MA (15m volume >=2x prior 60m avg, hammer/morning star) | 15255 | 15255 | 5.53 | 18 (0.65%) | 2742 | 53.22 | 53.55 | 30.56% | -$1,237.56 | 8,493.61 | 4662 | 10593 | -$241,682.45 |

## Exit mix and filters

| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Target level | Target 2R | Target swing+15R | Target fixed | Target cap | Veto skips | Depth skips | Guard skips | Bad-stop skips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Priority 1: crash-bid 5% bid / +4% goal / 480m, change-of-character veto ON | 27601 | 0 | 134086 | 0 | 1479 | 0 | 0 | 0 | 0 | 0 | 2613900 | 236270 | 0 | 0 |
| Priority 1 comparison: same crash-bid 5% bid row, veto OFF (existing row) | 27026 | 0 | 49249 | 1529 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 88050 | 0 | 0 |
| Priority 1: crash-bid 4% bid / +4% goal / 480m, change-of-character veto ON | 5580 | 0 | 60254 | 0 | 2685 | 0 | 0 | 0 | 0 | 0 | 1417097 | 104418 | 0 | 0 |
| Priority 2: sweep (2 equal lows 0.2% / 60 bars, sweep + reclaim, breakout, pullback entry) | 4078 | 1610 | 95 | 0 | 233 | 5847 | 0 | 0 | 0 | 169 | 0 | 11151 | 0 | 0 |
| Priority 2: morning star (red >=0.5%, small body <=25%, green > red middle) | 8331 | 13619 | 517 | 2 | 512 | 0 | 22981 | 0 | 0 | 0 | 0 | 97708 | 0 | 0 |
| Priority 2: engulfing near 240-bar swing low, small red then green cover | 206 | 4957 | 1599 | 0 | 271 | 0 | 0 | 715 | 0 | 6318 | 0 | 12688 | 0 | 0 |
| Priority 2: volume reversal over 9 MA (15m volume >=2x prior 60m avg, hammer/morning star) | 3351 | 7878 | 3564 | 0 | 462 | 0 | 15255 | 0 | 0 | 0 | 0 | 101531 | 0 | 0 |

## Plain answer

- **Veto on vs off (crash-bid 5% bid, +4% goal, 480m):** veto ON has 126 passes and 1479 floor hits vs 2736 passes and 24 floor hits veto OFF; entries/start day 59.12 vs 28.20 (163166 vs 77828 total; 2613900 veto skips); mean days to pass 893.08 vs 238.43; win rate 42.93% vs 54.09%; worst path 9,700.00 vs 9,700.00; total net $191,686.05 vs $2,016,785.19.
- **Veto on with 4% bid vs 5% bid:** 4% bid veto ON has 0 passes and 2685 floor hits; entries/start day 24.83 (68520 total; 1417097 veto skips); mean days to pass N/A; win rate 34.32%; worst path 7,314.54; total net -$759,870.43. Compare veto OFF 5% row: passes 2736, floor hits 24, entries/start day 28.20, win rate 54.09%, total net $2,016,785.19.
- **Veto result:** Veto does not improve passes over veto OFF at 5% bid. The 4% bid with veto does not beat the 5% bid with veto on passes.

- **Pattern rows (all kept, including failures):**
  - Priority 2: sweep (2 equal lows 0.2% / 60 bars, sweep + reclaim, breakout, pullback entry): passes 0, floor hits 2760, entries/start day 2.18 (6016 total), mean days to pass N/A, win rate 8.14%, worst trade -$79.16, worst path 9,679.84, total net -$65,196.18.
  - Priority 2: morning star (red >=0.5%, small body <=25%, green > red middle): passes 6, floor hits 2754, entries/start day 8.33 (22981 total), mean days to pass 104.37, win rate 37.72%, worst trade -$527.42, worst path 9,557.92, total net -$165,196.71.
  - Priority 2: engulfing near 240-bar swing low, small red then green cover: passes 0, floor hits 2760, entries/start day 2.55 (7033 total), mean days to pass N/A, win rate 19.15%, worst trade -$1,212.31, worst path 8,579.36, total net -$82,690.02.
  - Priority 2: volume reversal over 9 MA (15m volume >=2x prior 60m avg, hammer/morning star): passes 18, floor hits 2742, entries/start day 5.53 (15255 total), mean days to pass 53.22, win rate 30.56%, worst trade -$1,237.56, worst path 8,493.61, total net -$241,682.45.
- **Best pattern row on passes:** Priority 2: volume reversal over 9 MA (15m volume >=2x prior 60m avg, hammer/morning star) with 18 passes, 2742 floor hits and -$241,682.45 total net. None of the pattern rows beats the live crash-bid comparison row on passes (2736 vs 18); paper only, no live change.

## Raw records vs metric files

- veto_cb_5pct_bid_g4_h480: files 2898 (138 det + 2760 boot); errors 0; entries 163166 vs raw 163166 match=True; closes 163166 vs raw 163166 match=True; net cents 19168605 vs raw 19168605 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- cmp_10k_crashbid_x5_g4_h480: files 2898 (138 det + 2760 boot); errors 0; entries 77828 vs raw 77828 match=True; closes 77828 vs raw 77828 match=True; net cents 201678519 vs raw 201678519 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- veto_cb_4pct_bid_g4_h480: files 2898 (138 det + 2760 boot); errors 0; entries 68520 vs raw 68520 match=True; closes 68519 vs raw 68519 match=True; net cents -75987043 vs raw -75987043 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_sweep: files 238 (138 det + 100 boot); errors 0; entries 6016 vs raw 6016 match=True; closes 6016 vs raw 6016 match=True; net cents -6519618 vs raw -6519618 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_morning_star: files 538 (138 det + 400 boot); errors 0; entries 22981 vs raw 22981 match=True; closes 22981 vs raw 22981 match=True; net cents -16519671 vs raw -16519671 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_engulfing: files 278 (138 det + 140 boot); errors 0; entries 7033 vs raw 7033 match=True; closes 7033 vs raw 7033 match=True; net cents -8269002 vs raw -8269002 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_volume_reversal: files 498 (138 det + 360 boot); errors 0; entries 15255 vs raw 15255 match=True; closes 15255 vs raw 15255 match=True; net cents -24168245 vs raw -24168245 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.

