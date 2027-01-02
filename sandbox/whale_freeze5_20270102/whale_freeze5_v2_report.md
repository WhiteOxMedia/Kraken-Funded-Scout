# Rounded whale / first-support / gap variants on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch implementation `runner_whale.py`, `whale_signal.py`, `build_whale_events_v2.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Tape: 1m tape for all 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; $10k tier, 1 slot of $3,000; 0.40% round trip; depth gate on; bar-volume fills; rotation off.
- Turns = closed trades (round trips). Entries per start day = total entries / 2,760 path-starts (same convention as earlier crash-bid tables). Win = closed trade with net cents > 0; win rate = wins / all closed trades.

## Working definitions

- **v1_v2_guard**: Push 5% in 60m (same detection as whale). Block = last down candle strictly before push start, now searched within 60 bars before push start; skip setup if block low < entry_price*(1-2%) (entry_price is signal close; runner also skips if block low < fill*(1-2%)). Stop = max(block low*0.997, fill*(1-cap)), cap 2.0% V1 / 1.5% V2.
- **v3_support**: Push 5% in 60m. Support candidates: range edge = highest high of 120 bars before push start; or last higher 2-bar swing low before push start (centres at least 3 bars before push start, searched back 240 bars, higher than prior swing low). Nearer to push-end close (higher candidate below push-end close) is first support. Entry = first bar after push whose low touches support and close is above support. Stop = max(support*0.997, fill*(1-1.5%)). Goal = push high if above fill, else 480m cap.
- **v4_v5_gap**: Range high X = highest high of prior 120 valid bars, and highest high of last 30 bars before break is strictly below X (price ranged under X for at least 30 minutes). Break bar closes above X and leaves a gap when its low > high of candle two bars before (gap low=h[t-2], gap top=l[t]). First later bar overlapping gap (low<=gap top and high>=gap low) enters at gap top or bar open if lower; if price trades fully below gap low first, setup dies. Stop = gap low*0.997. V4 goal = entry + 2*(entry-stop); V5 goal = fill*1.02. 480m cap.

## Results

| Row | Turns | Entries / start day | Mean days to pass | Median days to pass | Passes / 2,760 | Floor hits | Worst trade $ | Win rate | Worst path $ | Wins | Losses | Zero-net | Mean win $ | Mean loss $ | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V1: whale 5%/60m, block <=60 bars and <=2% below entry, stop cap 2% | 34705 | 12.57 | 154.57 | 158.55 | 943 (34.17%) | 1817 | -$1,377.03 | 37.12% | 8,381.52 | 12881 | 21824 | 0 | +$226.18 | -$88.32 | $985,867.50 |
| V2: same as V1, stop cap 1.5% | 37080 | 13.43 | 163.14 | 164.55 | 1046 (37.90%) | 1714 | -$1,377.03 | 37.09% | 8,383.87 | 13754 | 23326 | 0 | +$227.43 | -$86.11 | $1,119,501.13 |
| V3: whale 5%/60m first support, stop 1.5% or under support, goal push high | 78136 | 28.31 | 191.31 | 163.62 | 357 (12.93%) | 2403 | -$1,332.11 | 15.64% | 8,455.50 | 12222 | 65914 | 0 | +$144.98 | -$26.89 | -$360.30 |
| V4: gap breakout, stop under gap low, target 2x risk | 10530 | 3.82 | 10.05 | 10.05 | 1 (0.04%) | 2759 | -$149.59 | 32.55% | 9,668.00 | 3428 | 7102 | 0 | +$15.34 | -$19.94 | -$89,036.87 |
| V5: same gap breakout, fixed +2% goal | 9295 | 3.37 | 8.51 | 8.30 | 11 (0.40%) | 2749 | -$1,141.62 | 19.77% | 8,844.62 | 1838 | 7457 | 0 | +$51.23 | -$23.39 | -$80,285.79 |
| Comparison: current live $10k crash-bid 5% bid, +4% goal, 480m hold | 77828 | 28.20 | 238.43 | 196.24 | 2736 (99.13%) | 24 | -$236.06 | 54.09% | 9,700.00 | 42097 | 35731 | 0 | +$83.36 | -$41.77 | $2,016,785.19 |

## Exit mix and filters

| Row | Target exits | Stop exits | Time-cap exits | Target marks | Contest floor exits | Target level | Target fixed | Target cap | Depth skips | Guard skips | Bad-stop skips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V1: whale 5%/60m, block <=60 bars and <=2% below entry, stop cap 2% | 1978 | 16385 | 13720 | 805 | 1817 | 12482 | 0 | 22223 | 246208 | 0 | 0 |
| V2: same as V1, stop cap 1.5% | 2038 | 17770 | 14650 | 908 | 1714 | 13504 | 0 | 23576 | 260296 | 0 | 0 |
| V3: whale 5%/60m first support, stop 1.5% or under support, goal push high | 11472 | 63827 | 1812 | 351 | 674 | 74971 | 0 | 3165 | 645673 | 0 | 0 |
| V4: gap breakout, stop under gap low, target 2x risk | 3393 | 6456 | 354 | 0 | 327 | 10530 | 0 | 0 | 134403 | 0 | 0 |
| V5: same gap breakout, fixed +2% goal | 1497 | 6713 | 730 | 0 | 355 | 0 | 9295 | 0 | 113515 | 0 | 0 |
| Comparison: current live $10k crash-bid 5% bid, +4% goal, 480m hold | 27026 | 0 | 49249 | 1529 | 24 | 0 | 0 | 0 | 0 | 0 | 0 |

## Plain answer

- **Entries per start day and worst single trade for each variant:**
  - V1: whale 5%/60m, block <=60 bars and <=2% below entry, stop cap 2%: 12.57 entries per start day; worst single trade -$1,377.03.
  - V2: same as V1, stop cap 1.5%: 13.43 entries per start day; worst single trade -$1,377.03.
  - V3: whale 5%/60m first support, stop 1.5% or under support, goal push high: 28.31 entries per start day; worst single trade -$1,332.11.
  - V4: gap breakout, stop under gap low, target 2x risk: 3.82 entries per start day; worst single trade -$149.59.
  - V5: same gap breakout, fixed +2% goal: 3.37 entries per start day; worst single trade -$1,141.62.
- Comparison crash-bid row: 28.20 entries per start day; worst single trade -$236.06.

- **Against crash-bid:**
  - V1: whale 5%/60m, block <=60 bars and <=2% below entry, stop cap 2%: passes 943 vs 2736; floor hits 1817 vs 24; win rate 37.12% vs 54.09%; mean days to pass 154.57 vs 238.43; total net $985,867.50 vs $2,016,785.19. Beats crash-bid on passes/floors/net: NO; higher win rate: NO.
  - V2: same as V1, stop cap 1.5%: passes 1046 vs 2736; floor hits 1714 vs 24; win rate 37.09% vs 54.09%; mean days to pass 163.14 vs 238.43; total net $1,119,501.13 vs $2,016,785.19. Beats crash-bid on passes/floors/net: NO; higher win rate: NO.
  - V3: whale 5%/60m first support, stop 1.5% or under support, goal push high: passes 357 vs 2736; floor hits 2403 vs 24; win rate 15.64% vs 54.09%; mean days to pass 191.31 vs 238.43; total net -$360.30 vs $2,016,785.19. Beats crash-bid on passes/floors/net: NO; higher win rate: NO.
  - V4: gap breakout, stop under gap low, target 2x risk: passes 1 vs 2736; floor hits 2759 vs 24; win rate 32.55% vs 54.09%; mean days to pass 10.05 vs 238.43; total net -$89,036.87 vs $2,016,785.19. Beats crash-bid on passes/floors/net: NO; higher win rate: NO.
  - V5: same gap breakout, fixed +2% goal: passes 11 vs 2736; floor hits 2749 vs 24; win rate 19.77% vs 54.09%; mean days to pass 8.51 vs 238.43; total net -$80,285.79 vs $2,016,785.19. Beats crash-bid on passes/floors/net: NO; higher win rate: NO.
- **Best variant on passes:** V2: same as V1, stop cap 1.5% with 1046 passes, 1714 floor hits and $1,119,501.13 total net. None of the five variants is a live change; paper only.

## Raw records vs metric files

- whale_10k_5_60_guard_cap2: files 2898 (138 det + 2760 boot); errors 0; entries 34705 vs raw 34705 match=True; closes 34705 vs raw 34705 match=True; net cents 98586750 vs raw 98586750 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- whale_10k_5_60_guard_cap15: files 2898 (138 det + 2760 boot); errors 0; entries 37080 vs raw 37080 match=True; closes 37080 vs raw 37080 match=True; net cents 111950113 vs raw 111950113 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- whale_10k_5_60_support: files 1078 (138 det + 940 boot); errors 0; entries 78136 vs raw 78136 match=True; closes 78136 vs raw 78136 match=True; net cents -36030 vs raw -36030 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- whale_10k_gap_2r: files 338 (138 det + 200 boot); errors 0; entries 10530 vs raw 10530 match=True; closes 10530 vs raw 10530 match=True; net cents -8903687 vs raw -8903687 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- whale_10k_gap_fixed2: files 378 (138 det + 240 boot); errors 0; entries 9295 vs raw 9295 match=True; closes 9295 vs raw 9295 match=True; net cents -8028579 vs raw -8028579 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- cmp_10k_crashbid_x5_g4_h480: files 2898 (138 det + 2760 boot); errors 0; entries 77828 vs raw 77828 match=True; closes 77828 vs raw 77828 match=True; net cents 201678519 vs raw 201678519 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.

