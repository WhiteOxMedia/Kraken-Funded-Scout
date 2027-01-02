# Combined support-reversal rule on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch files `runner_combined.py`, `combined_signal.js`, `build_combined_events.py`; no worktree file changed.
- Paper only: no live change by this job. No setting change. Old scoreboard rows are not rewritten.
- Bed: same as PR #61 pattern rows: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off; hold cap 480m; $10k floor $9,700.
- Rows are combined events filtered to support, with the same runner fill and cost model as PR #61. Row 2 uses a resistance-rejection filtered event stream; row 3 uses the PR #61 CHoCH veto intervals on the same combined event stream.

## Combined rule definitions

- **Support:** Confirmed 2-bar swing low: low[p] strictly below lows of p-2,p-1,p+1,p+2, confirmed at p+2, pivot in the last 240 one-minute bars known at the signal bar; pattern low within 0.5% of the swing low level (abs(pattern_low - swing_low)/swing_low <= 0.005).
- **Signals:** One position per coin. Highest priority signal wins: volume reversal > sweep > engulfing > morning star. Same coin and same minute collapses to the highest priority signal; events are ordered by minute then priority so the one slot takes the higher priority.
  - volume_reversal_priority_1: PR #61 volume reversal: 15m bars, volume (tape C*V) >= 2x mean of prior 4 15m bars, low lowest of last 8 15m bars, hammer (lower wick >= 2x body, body>0) or 15m morning star at that low (this is the hammer over the 9-period moving average leg); pattern low = 15m bar low; support checked at the 15m bar close; entry at the first later 15m close above the 9-bar simple moving average of 15m closes within 480m; entry minute = last minute of that 15m bar; entry price = that 15m close.
  - sweep_priority_2: PR #61 sweep: two confirmed 2-bar swing lows within 0.2% of the lower low and pivot centres <= 60 bars apart; sweep bar S after both confirmations has low[S] below both lows and close[S] above the higher low; support checked at low[S]; entry at close[S]; pattern low = low[S]. No breakout or pullback wait in the combined rule.
  - engulfing_priority_3: PR #61 bullish engulfing: red bar t with low[t] at support (within 0.5% of confirmed swing low known by t in last 240 bars); next bar g green, open[g] <= close[t], close[g] > open[t], green body > red body; entry at close[g]; pattern low = min(low[t], low[g]).
  - morning_star_priority_4: PR #61 morning star: bar i red with body >= 0.5% of red close, bar i+1 body <= 25% of red body, bar j=i+2 green and close above red midpoint (open+close)/2; support checked at pattern low = min(low[i], low[i+1], low[j]); entry at close[j]. No pullback-high wait in the combined rule.
- **Stop:** Pattern low * 0.997, capped at 2% below fill (runner stop cap 2.0).
- **Goal:** 2R = fill + 2 * (fill - capped stop); else close at the 480-minute cap. Stop is checked before target inside a bar (same runner order as PR #61).
- **Fill and cost:** Same runner fill and cost model as PR #61 pattern rows: entry limit at signal candle close, honest bar-volume depth fill toward bar high, 0.40% round-trip contest fee, depth gate on.
- **Resistance-rejection veto (row 2):** Resistance level = confirmed 2-bar swing high (high[p] strictly above highs of p-2,p-1,p+1,p+2, confirmed p+2) with pivot in the last 240 one-minute bars known at bar t. Rejection bar t: bar low below the level, bar high within 0.5% of the level, body > 0 and upper wick (high - max(open,close)) >= 2x body. A rejection blocks buys on bars t through t+30 inclusive (30 minutes after the rejection bar) when the buy entry price is within 0.5% of that resistance level and the entry bar close is not above it. A buy at support (not within 0.5% of the rejected resistance) is still allowed; an entry bar close above the resistance level is allowed.
- **CHoCH veto (row 3):** PR #61 change-of-character intervals (veto_events.npz, same tape and 20 path maps, half-open local-bar [start,end)): confirmed 2-bar swing low; structure = latest confirmed swing low in last 240 bars higher than the previous one; a close below it then a later red close confirms the change of character; veto from the next bar until a new higher low and a close above the latest confirmed swing high; no entry on a live veto bar for all 54 coins.

## Results

| Row | Closed trades | Win rate | Passes / 2,760 | Deterministic day-file passes / 138 | Floor hits | Mean days to pass | Best days to pass | Median days to pass | Net per trade | Total net $ | Entries | Veto skips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Combined rule alone | 6508 | 34.07% | 0 (0.00%) | 0 / 138 | 2760 | N/A | N/A | N/A | -$9.86 | -$64,165.35 | 6508 | 0 |
| Combined rule + resistance-rejection veto | 6760 | 32.37% | 0 (0.00%) | 0 / 138 | 2760 | N/A | N/A | N/A | -$10.24 | -$69,189.91 | 6760 | 0 |
| Combined rule + CHoCH veto | 7389 | 33.96% | 0 (0.00%) | 0 / 138 | 2760 | N/A | N/A | N/A | -$9.78 | -$72,248.07 | 7389 | 95540 |
| PR #61 comparison: crash-bid 5% bid / +4% goal / 480m (no pattern) | 77828 | 54.09% | 2736 (99.13%) | 0 / 138 | 24 | 238.43 | 72.00 | 195.00 | +$25.91 | $2,016,785.19 | 77828 | 0 |
| PR #61 pattern row: sweep | 6016 | 8.14% | 0 (0.00%) | 0 / 138 | 2760 | N/A | N/A | N/A | -$10.84 | -$65,196.18 | 6016 | 0 |
| PR #61 pattern row: morning star | 22981 | 37.72% | 6 (0.22%) | 0 / 138 | 2754 | 104.37 | 101.83 | 104.39 | -$7.19 | -$165,196.71 | 22981 | 0 |
| PR #61 pattern row: engulfing | 7033 | 19.15% | 0 (0.00%) | 0 / 138 | 2760 | N/A | N/A | N/A | -$11.76 | -$82,690.02 | 7033 | 0 |
| PR #61 pattern row: volume reversal | 15255 | 30.56% | 18 (0.65%) | 0 / 138 | 2742 | 53.22 | 28.05 | 53.55 | -$15.84 | -$241,682.45 | 15255 | 0 |

Best days to pass = minimum days to pass across the passing path-starts. Passes / 2,760 = all path-starts that ended target (same convention as PR #61). Deterministic day-file passes / 138 = outcome target among the 138 day_*.json metric files (one deterministic run per start day); bootstrap paths add the rest. For the PR #61 crash-bid comparison the deterministic day files are all unresolved, so its passes show under / 2,760. Win rate = closed trades with net cents > 0 divided by all closed trades.

## Exit mix

| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Target 2R | Target level | Target swing+15R | Target fixed | Target cap | Depth skips | Bad-stop skips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Combined rule alone | 2174 | 3904 | 216 | 0 | 214 | 6508 | 0 | 0 | 0 | 0 | 18248 | 0 |
| Combined rule + resistance-rejection veto | 2147 | 4199 | 181 | 0 | 233 | 6760 | 0 | 0 | 0 | 0 | 29700 | 0 |
| Combined rule + CHoCH veto | 2492 | 4467 | 197 | 0 | 233 | 7389 | 0 | 0 | 0 | 0 | 17499 | 0 |
| PR #61 comparison: crash-bid 5% bid / +4% goal / 480m (no pattern) | 27026 | 0 | 49249 | 1529 | 24 | 0 | 0 | 0 | 0 | 0 | 88050 | 0 |
| PR #61 pattern row: sweep | 4078 | 1610 | 95 | 0 | 233 | 0 | 5847 | 0 | 0 | 169 | 11151 | 0 |
| PR #61 pattern row: morning star | 8331 | 13619 | 517 | 2 | 512 | 22981 | 0 | 0 | 0 | 0 | 97708 | 0 |
| PR #61 pattern row: engulfing | 206 | 4957 | 1599 | 0 | 271 | 0 | 0 | 715 | 0 | 6318 | 12688 | 0 |
| PR #61 pattern row: volume reversal | 3351 | 7878 | 3564 | 0 | 462 | 15255 | 0 | 0 | 0 | 0 | 101531 | 0 |

## Plain answer

- **Combined rule alone:** 6508 closed trades, win rate 34.07%, 0 passes / 2,760 (0.00%; 0/138 start days), 2760 floor hits, mean days to pass N/A, best days to pass N/A, net per trade -$9.86, total net -$64,165.35. Compare crash-bid 5% bid: 77828 closed trades, win rate 54.09%, 2736 passes, 24 floor hits, mean days to pass 238.43, net per trade +$25.91.
- **Combined + resistance-rejection veto:** 6760 closed trades, win rate 32.37%, 0 passes / 2,760 (0/138 start days), 2760 floor hits, mean days to pass N/A, best days to pass N/A, net per trade -$10.24, total net -$69,189.91. Vs alone: passes +0, floor hits +0, net per trade -$0.38.
- **Combined + CHoCH veto:** 7389 closed trades, win rate 33.96%, 0 passes / 2,760 (0/138 start days), 2760 floor hits, mean days to pass N/A, best days to pass N/A, net per trade -$9.78, total net -$72,248.07 (95540 veto skips). Vs alone: passes +0, floor hits +0, net per trade +$0.08.
- **Best combined row on passes:** Combined rule alone with 0 passes, 2760 floor hits, -$64,165.35 total net and -$9.86 net per trade.

## Raw records vs metric files

- combined_alone: files 218 (138 det + 80 boot); errors 0; entries 6508 vs raw 6508 match=True; closes 6508 vs raw 6508 match=True; net cents -6416535 vs raw -6416535 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- combined_resist: files 238 (138 det + 100 boot); errors 0; entries 6760 vs raw 6760 match=True; closes 6760 vs raw 6760 match=True; net cents -6918991 vs raw -6918991 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- combined_choch: files 238 (138 det + 100 boot); errors 0; entries 7389 vs raw 7389 match=True; closes 7389 vs raw 7389 match=True; net cents -7224807 vs raw -7224807 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- cmp_10k_crashbid_x5_g4_h480: files 2898 (138 det + 2760 boot); errors 0; entries 77828 vs raw 77828 match=True; closes 77828 vs raw 77828 match=True; net cents 201678519 vs raw 201678519 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_sweep: files 238 (138 det + 100 boot); errors 0; entries 6016 vs raw 6016 match=True; closes 6016 vs raw 6016 match=True; net cents -6519618 vs raw -6519618 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_morning_star: files 538 (138 det + 400 boot); errors 0; entries 22981 vs raw 22981 match=True; closes 22981 vs raw 22981 match=True; net cents -16519671 vs raw -16519671 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_engulfing: files 278 (138 det + 140 boot); errors 0; entries 7033 vs raw 7033 match=True; closes 7033 vs raw 7033 match=True; net cents -8269002 vs raw -8269002 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- pat_10k_volume_reversal: files 498 (138 det + 360 boot); errors 0; entries 15255 vs raw 15255 match=True; closes 15255 vs raw 15255 match=True; net cents -24168245 vs raw -24168245 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.

