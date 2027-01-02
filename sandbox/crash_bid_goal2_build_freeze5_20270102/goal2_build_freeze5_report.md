# Crash-bid goal-2 build on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Base: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 480m, no stop, $25k tier, floor $24,250; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Working definitions

- **base**: 54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, goal 2%, hold 480m, no stop, $25k tier, floor $24,250, depth gate on, bar-volume fills, rotation off, 0.40% round-trip fee, 20 paths x 138 starts = 2,760 path-starts.
- **rows**: Each single-change row changes one thing from the base reference: (1) one slot of $3,000 instead of two; (2) bid only while the twin 1h trend tide is RISING; (3) loss guard: after 2 losing closed trades inside one UTC tape day, no new entries until the next UTC day; (4) hold 240m instead of 480m. Row 5 combines the best three of four (one slot + loss guard + hold 240); rising-only was excluded because it gave 0 passes and 1,353 floor hits. Row 6 puts the best setting on the $100k tier with 8 slots of $7,500 as requested; that slot shape replaces the 25k one-slot rule, while the loss guard and hold 240 carry over.
- **fills_per_start**: Total entries / 2,760 path-starts.
- **gap**: Average wall-clock gap between consecutive fills in the same contest: sum of minute differences between entry bars / count of such gaps; two fills at the same minute add a 0-minute gap.
- **pass_days**: Pass days are calendar days from contest start to pass in per_tier_paths pass_days_all. <=90d / <=180d count passing path-starts among all 2,760 path-starts.
- **hold_cap**: Share of closed trades that end at the hold cap = exits_time / all closed trades. Goal exits include target exits plus target marks.
- **loss_guard_day**: UTC tape day = global tape minute // 1440; the day boundary is the global tape day, matching the 1,440-minute day blocks.
- **100k**: $100k tier: floor $97,000, 8 slots of $7,500, same bid 3.0% and goal 2%; other settings follow the best 25k setting.

## Results

| Row | Passes / 2,760 | Floor hits | Unresolved | Fills / start | Avg gap between fills (min) | Mean days to pass | Median days to pass | Pass <=90d | Pass <=180d | Win rate | Mean win $ | Mean loss $ | Worst path $ | Hold-cap exits share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Base reference (2x$3,000, hold 480) | 2546 (92.25%) | 214 | 0 | 140.08 (386626 total) | 3631.72 | 446.14 | 409.66 | 0 (0.00% of passes) | 0 (0.00% of passes) | 68.55% | +$49.45 | -$56.04 | 24,250.00 | 37.29% (144172 / 386626) |
| 1. One slot of $3,000 | 2760 (100.00%) | 0 | 0 | 108.89 (300542 total) | 4077.40 | 375.63 | 368.57 | 0 (0.00% of passes) | 0 (0.00% of passes) | 72.38% | +$50.37 | -$51.53 | 24,541.24 | 32.81% (98600 / 300542) |
| 2. RISING-only tide | 0 (0.00%) | 1353 | 1407 | 75.03 (207088 total) | 11184.62 | N/A | N/A | 0 (N/A% of passes) | 0 (N/A% of passes) | 62.36% | +$44.34 | -$67.09 | 19,590.14 | 46.80% (96909 / 207064) |
| 3. Loss guard (2 losses/day, next UTC day) | 2546 (92.25%) | 214 | 0 | 140.65 (388184 total) | 3737.01 | 458.75 | 429.60 | 0 (0.00% of passes) | 0 (0.00% of passes) | 68.86% | +$49.46 | -$57.40 | 24,250.00 | 37.15% (144194 / 388184) |
| 4. Hold 240 instead of 480 | 2552 (92.46%) | 208 | 0 | 115.92 (319929 total) | 3603.72 | 376.78 | 367.18 | 0 (0.00% of passes) | 0 (0.00% of passes) | 69.01% | +$48.16 | -$45.14 | 24,250.00 | 40.73% (130321 / 319929) |
| 5. Combined: one slot + loss guard + hold 240 | 2760 (100.00%) | 0 | 0 | 97.31 (268562 total) | 4114.20 | 345.27 | 345.14 | 0 (0.00% of passes) | 0 (0.00% of passes) | 71.40% | +$49.67 | -$38.56 | 24,737.08 | 36.89% (99076 / 268562) |
| 6. Best setting at $100k (8x$7,500; loss guard + hold 240) | 2073 (75.11%) | 687 | 0 | 194.97 (538113 total) | 2533.34 | 470.52 | 416.01 | 0 (0.00% of passes) | 0 (0.00% of passes) | 61.05% | +$126.84 | -$106.41 | 96,510.22 | 47.28% (254446 / 538113) |

## Fill rate, exits, floor cuts and validation

| Row | Fills / start | Fills / day (from gap) | Avg gap (min) | Hold-cap exits | Floor exits | Floor hits change vs base | Total net $ | Validation |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Base reference (2x$3,000, hold 480) | 140.08 | 0.40 | 3631.72 | 144172 | 48 | base | $6,292,759.37 | OK |
| 1. One slot of $3,000 | 108.89 | 0.35 | 4077.40 | 98600 | 0 | -214 (-100.0%) | $6,681,297.55 | OK |
| 2. RISING-only tide | 75.03 | 0.13 | 11184.62 | 96909 | 2326 | +1139 (+532.2%) | $496,177.95 | OK |
| 3. Loss guard (2 losses/day, next UTC day) | 140.65 | 0.39 | 3737.01 | 144194 | 48 | +0 (+0.0%) | $6,284,001.00 | OK |
| 4. Hold 240 instead of 480 | 115.92 | 0.40 | 3603.72 | 130321 | 36 | -6 (-2.8%) | $6,158,547.75 | OK |
| 5. Combined: one slot + loss guard + hold 240 | 97.31 | 0.35 | 4114.20 | 99076 | 0 | -214 (-100.0%) | $6,562,351.14 | OK |
| 6. Best setting at $100k (8x$7,500; loss guard + hold 240) | 194.97 | 0.57 | 2533.34 | 254446 | 2808 | +473 (+221.0%) | $19,371,658.46 | OK |

## Plain answer

- **Most passes inside 180 days with fewest floor hits:** no row gets any pass inside 90 or 180 days; every row has 0 passes <=90d and 0 passes <=180d. The row with the fewest floor hits is the combined row with 0 floor hits, and it also has the most passes overall (2,760 of 2,760, 100%) with mean 345.27 days and median 345.14 days; its earliest pass is 209.07 days. One slot alone also has 0 floor hits and 2,760 passes, but slower mean 375.63 days.
- **Base reference (3.0% bid, 2% goal, 2x$3,000, hold 480m):** 2546 passes, 214 floor hits, 0 unresolved, 140.08 fills per start, average gap 3631.72 minutes, mean days to pass 446.14 and median 409.66, passes <=90d 0 and <=180d 0.
- **1. One slot of $3,000:** 2760 passes, 0 floor hits (-214 vs base), 0 unresolved, 108.89 fills per start, average gap 4077.40 minutes, mean days 375.63, passes <=90d 0 and <=180d 0.
- **2. RISING-only tide:** 0 passes, 1353 floor hits (+1139 vs base), 1407 unresolved, 75.03 fills per start, average gap 11184.62 minutes, mean days N/A, passes <=90d 0 and <=180d 0.
- **3. Loss guard (2 losses/day, next UTC day):** 2546 passes, 214 floor hits (+0 vs base), 0 unresolved, 140.65 fills per start, average gap 3737.01 minutes, mean days 458.75, passes <=90d 0 and <=180d 0.
- **4. Hold 240 instead of 480:** 2552 passes, 208 floor hits (-6 vs base), 0 unresolved, 115.92 fills per start, average gap 3603.72 minutes, mean days 376.78, passes <=90d 0 and <=180d 0.
- **Combined row (5. Combined: one slot + loss guard + hold 240):** 2760 passes, 0 floor hits (-214 vs base), 0 unresolved, 97.31 fills per start, average gap 4114.20 minutes, mean days 345.27 and median 345.14, win rate 71.40%, mean win +$49.67, mean loss -$38.56, worst path 24,737.08, hold-cap share 36.89%, passes <=90d 0 and <=180d 0.
- **Best setting:** the combined row is the best setting: all 2,760 starts pass, 0 floor hits, 0 unresolved, fastest mean 345.27 days and median 345.14 days, earliest pass 209.07 days.
- **$100k row (6. Best setting at $100k (8x$7,500; loss guard + hold 240)):** 2073 passes, 687 floor hits, 0 unresolved, 194.97 fills per start, average gap 2533.34 minutes, mean days 470.52 and median 416.01, win rate 61.05%, mean win +$126.84, mean loss -$106.41, worst path 96,510.22, hold-cap share 47.28%, passes <=90d 0 and <=180d 0, earliest pass 197.36 days. At $100k with 8 slots of $7,500 floor hits are 687 and mean days are 470.52, slower and more floor hits than the $25k combined row.

## Validation

Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path). RISING-only rows also check zero FLAT/OUT entries.

- **Base reference (2x$3,000, hold 480):** all checks pass; metric files 2698, errors 0, entries 386626, turns 386626, net cents 629275937, fill gaps 383936.
- **1. One slot of $3,000:** all checks pass; metric files 2898, errors 0, entries 300542, turns 300542, net cents 668129755, fill gaps 297652.
- **2. RISING-only tide:** all checks pass; metric files 2698, errors 0, entries 207088, turns 207064, net cents 49617795, fill gaps 204398.
- **3. Loss guard (2 losses/day, next UTC day):** all checks pass; metric files 2698, errors 0, entries 388184, turns 388184, net cents 628400100, fill gaps 385494.
- **4. Hold 240 instead of 480:** all checks pass; metric files 2698, errors 0, entries 319929, turns 319929, net cents 615854775, fill gaps 317239.
- **5. Combined: one slot + loss guard + hold 240:** all checks pass; metric files 2898, errors 0, entries 268562, turns 268562, net cents 656235114, fill gaps 265672.
- **6. Best setting at $100k (8x$7,500; loss guard + hold 240):** all checks pass; metric files 2698, errors 0, entries 538113, turns 538113, net cents 1937165846, fill gaps 535423.
