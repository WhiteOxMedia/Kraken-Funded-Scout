# Crash-bid depth ladder on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Tape: 1m tape; all 54 contest pairs covered on the twin dates; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Working definitions

- **tape**: 1m tape, 54 contest coins; all 54 pairs covered on the twin dates; 20 paths x 138 starts = 2,760 path-starts.
- **entry**: Crash-bid entry same as fast $25k row: bid = prior close*(1-bid%) rounded to the coin tick, limit fill on the bar low crossing, honest bar-volume depth fill, depth gate 5% of thin hourly turnover x 0.5, no stop, tide table 2 RISING / 1 FLAT / 1 OUT, 2 slots of $3,000, hold 480m, 0.40% round-trip fee, $25k floor $24,250.
- **bid**: Only the bid depth changes across the four depth rows: 3.5%, 3.0%, 2.5% and 2.0%, all at goal 4%. The reference row uses bid 5.0%, goal 4% from the prior more-fills batch (same runner and 54-pair scope). The goal comparison row uses bid 3.0%, goal 2%.
- **fills_per_start**: Total entries / 2,760 path-starts (same convention as the prior fast-row and more-fills reports).
- **gap**: Average wall-clock gap between consecutive fills in the same contest: sum of minute differences between entry bars / count of such gaps; two fills at the same minute add a 0-minute gap. Fills per day = 1440 / average gap minutes.
- **pass_days**: Pass days are calendar days from contest start to pass in per_tier_paths pass_days_all. <=60d / <=90d count passing path-starts among all 2,760 path-starts.
- **hold_cap**: Share of closed trades that end at the hold cap = exits_time / all closed trades. Goal exits include target exits plus target marks.

## Results

| Row | Passes / 2,760 | Floor hits | Unresolved | Fills / start | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=60d | Pass <=90d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 54 pairs, bid 5.0%, goal 4% (reference 5% row) | 2752 (99.71%) | 8 | 0 | 100.43 (277195 total) | 6942.56 | 552.81 | 501.42 | 0 (0.00% of passes) | 0 (0.00% of passes) | 53.53% | +$83.94 | -$42.72 | 24,250.00 | 63.27% (175389 / 277195) |
| 54 pairs, bid 3.5%, goal 4% | 2316 (83.91%) | 444 | 0 | 63.97 (176545 total) | 5198.54 | 325.54 | 348.17 | 9 (0.39% of passes) | 43 (1.86% of passes) | 56.88% | +$112.56 | -$52.75 | 23,294.84 | 67.12% (118504 / 176545) |
| 54 pairs, bid 3.0%, goal 4% | 1916 (69.42%) | 811 | 33 | 100.39 (277080 total) | 4055.33 | 428.83 | 389.58 | 0 (0.00% of passes) | 46 (2.40% of passes) | 55.55% | +$101.05 | -$80.79 | 22,431.93 | 65.15% (180526 / 277078) |
| 54 pairs, bid 2.5%, goal 4% | 1477 (53.51%) | 1283 | 0 | 64.52 (178086 total) | 3335.72 | 270.61 | 264.81 | 0 (0.00% of passes) | 42 (2.84% of passes) | 60.18% | +$111.73 | -$119.88 | 22,732.77 | 64.02% (114006 / 178086) |
| 54 pairs, bid 2.0%, goal 4% | 838 (30.36%) | 1922 | 0 | 43.41 (119808 total) | 2475.88 | 193.43 | 207.05 | 4 (0.48% of passes) | 61 (7.28% of passes) | 55.30% | +$115.69 | -$128.24 | 22,533.02 | 61.61% (73812 / 119808) |
| 54 pairs, bid 3.0%, goal 2% (goal comparison) | 2546 (92.25%) | 214 | 0 | 140.08 (386626 total) | 3631.72 | 446.14 | 409.66 | 0 (0.00% of passes) | 0 (0.00% of passes) | 68.55% | +$49.45 | -$56.04 | 24,250.00 | 37.29% (144172 / 386626) |

## Fill rate, exits and net

| Row | Bid | Goal | Fills / start | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Goal exits | Target marks | Contest floor exits | Hold-cap share | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 54 pairs, bid 5.0%, goal 4% (reference 5% row) | 5.00% | 4.00% | 100.43 | 0.21 | 6942.56 | 175389 | 99767 | 2023 | 16 | 63.27% | $6,952,518.96 |
| 54 pairs, bid 3.5%, goal 4% | 3.50% | 4.00% | 63.97 | 0.28 | 5198.54 | 118504 | 55793 | 1662 | 586 | 67.12% | $7,288,471.87 |
| 54 pairs, bid 3.0%, goal 4% | 3.00% | 4.00% | 100.39 | 0.36 | 4055.33 | 180526 | 94825 | 917 | 810 | 65.15% | $5,603,189.59 |
| 54 pairs, bid 2.5%, goal 4% | 2.50% | 4.00% | 64.52 | 0.43 | 3335.72 | 114006 | 61888 | 666 | 1526 | 64.02% | $3,471,253.87 |
| 54 pairs, bid 2.0%, goal 4% | 2.00% | 4.00% | 43.41 | 0.58 | 2475.88 | 73812 | 43662 | 313 | 2021 | 61.61% | $798,064.02 |
| 54 pairs, bid 3.0%, goal 2% (goal comparison) | 3.00% | 2.00% | 140.08 | 0.40 | 3631.72 | 144172 | 240690 | 1716 | 48 | 37.29% | $6,292,759.37 |

## Plain answer

- **Reference 5% row (54 pairs, goal 4%, hold 480m):** 2752 passes, 8 floor hits, 100.43 fills per start, average gap 6942.56 minutes = 0.21 fills per day, mean days to pass 552.81 and median 501.42.
- **Bid 3.50%, goal 4%:** 2316 passes, 444 floor hits (436 more floor hits than 5%), 63.97 fills per start, average gap 5198.54 minutes = 0.28 fills per day, mean days to pass 325.54.
- **Bid 3.00%, goal 4%:** 1916 passes, 811 floor hits (803 more floor hits than 5%), 33 unresolved at tape end, 100.39 fills per start, average gap 4055.33 minutes = 0.36 fills per day, mean days to pass 428.83.
- **Bid 2.50%, goal 4%:** 1477 passes, 1283 floor hits (1275 more floor hits than 5%), 64.52 fills per start, average gap 3335.72 minutes = 0.43 fills per day, mean days to pass 270.61.
- **Bid 2.00%, goal 4%:** 838 passes, 1922 floor hits (1914 more floor hits than 5%), 43.41 fills per start, average gap 2475.88 minutes = 0.58 fills per day, mean days to pass 193.43.
- **Bid 3.0%, goal 2% comparison:** 2546 passes, 214 floor hits, 140.08 fills per start, average gap 3631.72 minutes = 0.40 fills per day, mean days to pass 446.14.
- **Which bid depth gives the most fills per day without raising floor hits?** None of the tested depths keeps floor hits at or below the 5% row's 8. Bid 2.00% has the highest fill rate (0.58 fills/day) but has 1922 floor hits (1914 more than 5%). The smallest floor increase is bid 3.50% with 444 floor hits (436 more than 5%) and 0.28 fills/day.
- **Does any depth pass faster than the 5% row at 552.81 mean days?** Yes: bid 3.50% (325.54 mean days), bid 3.00% (428.83 mean days), bid 2.50% (270.61 mean days), bid 2.00% (193.43 mean days). All of these faster means come with far more floor hits than the 5% row.
- **No row is a live change.** All rows stay as paper records.

## Raw records vs metric files

- dl_54_x5_g4: files 2898; errors 0; entries 277195 vs raw 277195 match=True; closes 277195 vs raw 277195 match=True; net cents 695251896 vs raw 695251896 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- dl_54_x35_g4: files 2898; errors 0; entries 176545 vs raw 176545 match=True; closes 176545 vs raw 176545 match=True; net cents 728847187 vs raw 728847187 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- dl_54_x30_g4: files 2698; errors 0; entries 277080 vs raw 277080 match=True; closes 277078 vs raw 277078 match=True; net cents 560318959 vs raw 560318959 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- dl_54_x25_g4: files 2898; errors 0; entries 178086 vs raw 178086 match=True; closes 178086 vs raw 178086 match=True; net cents 347125387 vs raw 347125387 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- dl_54_x20_g4: files 2898; errors 0; entries 119808 vs raw 119808 match=True; closes 119808 vs raw 119808 match=True; net cents 79806402 vs raw 79806402 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.
- dl_54_x30_g2: files 2698; errors 0; entries 386626 vs raw 386626 match=True; closes 386626 vs raw 386626 match=True; net cents 629275937 vs raw 629275937 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True; gap_count match=True.

