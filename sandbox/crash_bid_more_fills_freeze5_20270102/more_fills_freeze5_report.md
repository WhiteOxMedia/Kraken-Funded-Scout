# More fills from the same crash-bid entry on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Tape: 1m tape; all 54 contest pairs covered on the twin dates; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Working definitions

- **tape**: 1m tape, 54 contest coins; all 54 pairs covered on the twin dates; 20 paths x 138 starts = 2,760 path-starts.
- **entry**: Crash-bid entry same as fast $25k row: bid = prior close*(1-5%) rounded to the coin tick, limit fill on the bar low crossing, honest bar-volume depth fill, depth gate 5% of thin hourly turnover x 0.5, no stop, tide table 2 RISING / 1 FLAT / 1 OUT, 2 slots of $3,000, goal 4%, 0.40% round-trip fee, $25k floor $24,250.
- **coin_scope**: 13-row scope uses tw.CRASH_BID_COINS (13 fast-lane coins). 54-row scope uses tw.COINS (all 54 pairs). All 54 tape pairs have bars on the twin dates; no pair was dropped.
- **hold**: Hold cap is 480m on the baseline/54 scope comparison and 120m or 60m on the shorter-hold rows; exit at hold cap closes at the bar close.
- **fills_per_contest**: Total entries / 2,760 path-starts (entries from raw row, matching the previous fast-row convention).
- **gap**: Average wall-clock gap between consecutive fills in the same contest: sum of minute differences between entry bars / count of such gaps; two fills at the same minute add a 0-minute gap. Fills per day = 1440 / average gap minutes.
- **pass_days**: Pass days are calendar days from contest start to pass in per_tier_paths pass_days_all. <=30d / <=60d count passing path-starts among all 2,760 path-starts.
- **hold_cap**: Share of closed trades that end at the hold cap = exits_time / all closed trades. Goal exits include target exits plus target marks.

## Results

| Row | Passes / 2,760 | Floor hits | Fills / contest | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=30d | Pass <=60d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 fast-lane coins, hold 480m (baseline fast row) | 2752 (99.71%) | 8 | 115.66 (319234 total) | 7132.92 | 641.65 | 639.94 | 0 (0.00% of passes) | 0 (0.00% of passes) | 52.57% | +$81.17 | -$43.97 | 24,250.00 | 65.58% (209350 / 319234) |
| 54 contest pairs, hold 480m | 2752 (99.71%) | 8 | 100.43 (277195 total) | 6942.56 | 552.81 | 501.42 | 0 (0.00% of passes) | 0 (0.00% of passes) | 53.53% | +$83.94 | -$42.72 | 24,250.00 | 63.27% (175389 / 277195) |
| 13 fast-lane coins, hold 120m | 2736 (99.13%) | 24 | 104.49 (288404 total) | 7151.38 | 590.33 | 558.91 | 0 (0.00% of passes) | 0 (0.00% of passes) | 51.48% | +$73.86 | -$28.69 | 24,250.00 | 72.43% (208899 / 288404) |
| 13 fast-lane coins, hold 60m | 2746 (99.49%) | 14 | 132.48 (365641 total) | 7119.62 | 725.32 | 686.17 | 0 (0.00% of passes) | 0 (0.00% of passes) | 41.40% | +$75.99 | -$20.64 | 24,250.00 | 77.23% (282397 / 365641) |
| 54 contest pairs + best shorter hold 60m (combined) | 2746 (99.49%) | 14 | 117.05 (323046 total) | 6885.88 | 629.70 | 585.33 | 0 (0.00% of passes) | 0 (0.00% of passes) | 42.39% | +$79.42 | -$20.46 | 24,250.00 | 74.99% (242259 / 323046) |

## Fill rate, exits and net

| Row | Fills / contest | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Goal exits | Target marks | Contest floor exits | Hold-cap share | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 fast-lane coins, hold 480m (baseline fast row) | 115.66 | 0.20 | 7132.92 | 209350 | 107785 | 2083 | 16 | 65.58% | $6,964,732.88 |
| 54 contest pairs, hold 480m | 100.43 | 0.21 | 6942.56 | 175389 | 99767 | 2023 | 16 | 63.27% | $6,952,518.96 |
| 13 fast-lane coins, hold 120m | 104.49 | 0.20 | 7151.38 | 208899 | 77197 | 2260 | 48 | 72.43% | $6,951,733.14 |
| 13 fast-lane coins, hold 60m | 132.48 | 0.20 | 7119.62 | 282397 | 81917 | 1299 | 28 | 77.23% | $7,080,983.51 |
| 54 contest pairs + best shorter hold 60m (combined) | 117.05 | 0.21 | 6885.88 | 242259 | 79704 | 1055 | 28 | 74.99% | $7,068,096.95 |

## Plain answer

- **Does more coin coverage raise fills per day?** Only slightly. At hold 480m, 13 coins give 115.66 fills per contest (319234 fills), average gap 7132.92 min, and 0.20 fills per day. All 54 pairs give 100.43 fills per contest (277195 fills), average gap 6942.56 min, and 0.21 fills per day. Fills per contest fall, but fills per day rise 2.74% because contests finish sooner. Passes do not rise: 2752 vs 2752; floor hits do not rise: 8 vs 8.
- **Does a shorter hold raise fills per day?** Hold 120m gives 104.49 fills per contest, 0.20 fills per day (gap 7151.38 min), 2736 passes and 24 floor hits. Hold 60m gives 132.48 fills per contest, 0.20 fills per day (gap 7119.62 min), 2746 passes and 14 floor hits. Baseline hold 480m gives 115.66 fills per contest, 0.20 fills per day, 2752 passes and 8 floor hits. Hold 60m is the best shorter hold for fills, but its fill rate is only 0.19% above baseline, passes fall by 6, and floor hits rise by 6.
- **Combined best shorter hold (54 pairs, hold 60m):** 117.05 fills per contest (323046 fills), average gap 6885.88 min = 0.21 fills per day, 2746 passes and 14 floor hits. This is the highest fill rate in the set, but only 3.59% above the baseline fast row, and it has 6 more floor hits and 6 fewer passes.
- **Best row in this set by passes:** 13 fast-lane coins, hold 480m (baseline fast row) and 54 contest pairs, hold 480m each have 2752 passes and 8 floor hits. No row has any pass inside 30 or 60 days.
- **Plain answer:** More coin coverage raises fills per day only a little (0.20 to 0.21 fills/day) and does not change passes or floor hits. A shorter hold does not raise the fill rate; hold 120m lowers passes and raises floor hits, and hold 60m is nearly flat on fills/day but lowers passes by 6 and adds 6 floor hits. The combined 54-pair hold-60m row gives the best fill rate (0.21 fills/day, one fill every 4.78 days) but still does not raise passes: it trades 6 fewer passes for 6 more floor hits. The fill rate stays near one fill every 4.8 to 5.0 days in every row.
- **No row is a live change.** All rows stay as paper records.

## Raw records vs metric files

- mf_13_h480: files 2898; errors 0; entries 319234 vs raw 319234 match=True; closes 319234 vs raw 319234 match=True; net cents 696473288 vs raw 696473288 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- mf_54_h480: files 2898; errors 0; entries 277195 vs raw 277195 match=True; closes 277195 vs raw 277195 match=True; net cents 695251896 vs raw 695251896 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- mf_13_h120: files 2898; errors 0; entries 288404 vs raw 288404 match=True; closes 288404 vs raw 288404 match=True; net cents 695173314 vs raw 695173314 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- mf_13_h60: files 2898; errors 0; entries 365641 vs raw 365641 match=True; closes 365641 vs raw 365641 match=True; net cents 708098351 vs raw 708098351 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- mf_54_h60: files 2898; errors 0; entries 323046 vs raw 323046 match=True; closes 323046 vs raw 323046 match=True; net cents 706809695 vs raw 706809695 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.

