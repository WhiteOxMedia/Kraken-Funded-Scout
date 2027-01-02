# Crash-bid floor control on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Base: 54 contest pairs, tide 2/1/1, bid 3.5%, goal 4%, hold 480m, no stop, $25k tier, floor $24,250; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Working definitions

- **base**: 54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.5%, goal 4%, hold 480m, no stop, $25k tier, floor $24,250, depth gate on, bar-volume fills, rotation off, 0.40% round-trip fee, 20 paths x 138 starts = 2,760 path-starts.
- **rows**: Each single-change row changes one thing from the base reference: (1) two slots of $1,500 instead of two of $3,000; (2) one slot of $3,000 instead of two; (3) loss guard: after 2 losing closed trades inside one UTC tape day, no new entries until the next UTC day; (4) bid only while the twin 1h trend tide is RISING, no entries in FLAT or OUT. Row 5 combines the two single changes with the largest floor-hit cuts: rising-only tide and two $1,500 slots.
- **fills_per_start**: Total entries / 2,760 path-starts.
- **gap**: Average wall-clock gap between consecutive fills in the same contest: sum of minute differences between entry bars / count of such gaps; two fills at the same minute add a 0-minute gap.
- **pass_days**: Pass days are calendar days from contest start to pass in per_tier_paths pass_days_all. <=60d / <=90d count passing path-starts among all 2,760 path-starts.
- **hold_cap**: Share of closed trades that end at the hold cap = exits_time / all closed trades. Goal exits include target exits plus target marks.
- **loss_guard_day**: UTC tape day = global tape minute // 1440; the day boundary is the global tape day, matching the 1,440-minute day blocks.

## Results

| Row | Passes / 2,760 | Floor hits | Unresolved | Fills / start | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=60d | Pass <=90d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Base reference (2x$3,000) | 2316 (83.91%) | 444 | 0 | 63.97 (176545 total) | 5198.54 | 325.54 | 348.17 | 9 (0.39% of passes) | 43 (1.86% of passes) | 56.88% | +$112.56 | -$52.75 | 23,294.84 | 67.12% (118504 / 176545) |
| 1. Ticket 2 slots of $1,500 | 1867 (67.64%) | 366 | 527 | 195.79 (540384 total) | 4453.98 | 648.03 | 701.52 | 0 (0.00% of passes) | 0 (0.00% of passes) | 53.34% | +$54.25 | -$37.52 | 22,690.95 | 67.98% (367322 / 540360) |
| 2. One slot of $3,000 | 2391 (86.63%) | 369 | 0 | 65.18 (179892 total) | 5950.77 | 362.95 | 398.01 | 12 (0.50% of passes) | 43 (1.80% of passes) | 56.95% | +$113.75 | -$52.97 | 23,199.56 | 68.23% (122735 / 179892) |
| 3. Loss guard (2 losses/day, next UTC day) | 2316 (83.91%) | 444 | 0 | 64.45 (177893 total) | 5311.87 | 333.60 | 363.38 | 9 (0.39% of passes) | 43 (1.86% of passes) | 56.31% | +$113.64 | -$52.44 | 23,294.84 | 66.96% (119111 / 177893) |
| 4. Bid only while 1h tide RISING | 2109 (76.41%) | 108 | 543 | 76.46 (211031 total) | 13639.84 | 753.47 | 779.62 | 0 (0.00% of passes) | 0 (0.00% of passes) | 61.44% | +$77.91 | -$34.01 | 21,354.11 | 60.65% (127988 / 211015) |
| 5. Combined: rising-only + 2x$1,500 | 246 (8.91%) | 0 | 2514 | 124.86 (344608 total) | 11555.01 | 1015.46 | 1028.27 | 0 (0.00% of passes) | 0 (0.00% of passes) | 58.88% | +$40.49 | -$19.29 | 23,131.13 | 61.13% (210611 / 344535) |

## Fill rate, exits, floor cuts and validation

| Row | Fills / start | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Floor exits | Floor hits change vs base | Total net $ | Validation |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Base reference (2x$3,000) | 63.97 | 0.28 | 5198.54 | 118504 | 586 | base | $7,288,471.87 | OK |
| 1. Ticket 2 slots of $1,500 | 195.79 | 0.32 | 4453.98 | 367322 | 584 | -78 (-17.6%) | $6,176,634.23 | OK |
| 2. One slot of $3,000 | 65.18 | 0.24 | 5950.77 | 122735 | 369 | -75 (-16.9%) | $7,549,902.24 | OK |
| 3. Loss guard (2 losses/day, next UTC day) | 64.45 | 0.27 | 5311.87 | 119111 | 586 | +0 (+0.0%) | $7,306,958.19 | OK |
| 4. Bid only while 1h tide RISING | 76.46 | 0.11 | 13639.84 | 127988 | 216 | -336 (-75.7%) | $7,334,555.05 | OK |
| 5. Combined: rising-only + 2x$1,500 | 124.86 | 0.12 | 11555.01 | 210611 | 0 | -444 (-100.0%) | $5,480,603.59 | OK |

## Plain answer

- **Base reference (2 slots x $3,000, bid 3.5%, goal 4%, hold 480m):** 2316 passes, 444 floor hits, 0 unresolved, 63.97 fills per start, average gap 5198.54 minutes, mean days to pass 325.54 and median 348.17.
- **1. Ticket 2 slots of $1,500:** 1867 passes, 366 floor hits (-78 vs base), 195.79 fills per start, average gap 4453.98 minutes, mean days to pass 648.03.
- **2. One slot of $3,000:** 2391 passes, 369 floor hits (-75 vs base), 65.18 fills per start, average gap 5950.77 minutes, mean days to pass 362.95.
- **3. Loss guard (2 losses/day, next UTC day):** 2316 passes, 444 floor hits (+0 vs base), 64.45 fills per start, average gap 5311.87 minutes, mean days to pass 333.60.
- **4. Bid only while 1h tide RISING:** 2109 passes, 108 floor hits (-336 vs base), 76.46 fills per start, average gap 13639.84 minutes, mean days to pass 753.47.
- **Single change that cuts floor hits most while keeping pass speed under 400 mean days:** 2. One slot of $3,000 with 369 floor hits (cut of 75 vs base) and mean days to pass 362.95.
- Other single changes under 400 mean days: 3. Loss guard (2 losses/day, next UTC day) (444 floors, 333.60 mean days).
- Single changes at or above 400 mean days: 1. Ticket 2 slots of $1,500 (648.03 mean days, 366 floors), 4. Bid only while 1h tide RISING (753.47 mean days, 108 floors).
- **Best two combined (5. Combined: rising-only + 2x$1,500):** 246 passes, 0 floor hits (-444 vs base), 2514 unresolved, 124.86 fills per start, average gap 11555.01 minutes, mean days to pass 1015.46 and median 1028.27, win rate 58.88%, mean win +$40.49, mean loss -$19.29, worst path 23,131.13, hold-cap share 61.13%, passes <=60d 0 and <=90d 0.

## Validation

Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path). Rising-only rows also check zero FLAT/OUT entries.

- **Base reference (2x$3,000):** all checks pass; metric files 2898, errors 0, entries 176545, turns 176545, net cents 728847187, fill gaps 173655.
- **1. Ticket 2 slots of $1,500:** all checks pass; metric files 2898, errors 0, entries 540384, turns 540360, net cents 617663423, fill gaps 537494.
- **2. One slot of $3,000:** all checks pass; metric files 2898, errors 0, entries 179892, turns 179892, net cents 754990224, fill gaps 177002.
- **3. Loss guard (2 losses/day, next UTC day):** all checks pass; metric files 2898, errors 0, entries 177893, turns 177893, net cents 730695819, fill gaps 175003.
- **4. Bid only while 1h tide RISING:** all checks pass; metric files 2898, errors 0, entries 211031, turns 211015, net cents 733455505, fill gaps 208141.
- **5. Combined: rising-only + 2x$1,500:** all checks pass; metric files 2898, errors 0, entries 344608, turns 344535, net cents 548060359, fill gaps 341718.
