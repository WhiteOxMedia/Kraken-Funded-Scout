# Black Diamond big-goal crash-bid rows on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Tape: 1m tape; 54 contest coins; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip; hold cap 480m.
- Entries per start day = total entries / 2,760 path-starts. Turns = closed trades (round trips). Win rate = wins / all closed trades. Worst path = minimum per-start minimum/balance in metric files.

## Working definitions

- **tape**: 1m tape, 54 contest coins; 20 paths x 138 starts = 2,760 path-starts
- **entry**: crash-bid entry unchanged: bid = prior close*(1-5%) rounded to the coin tick, limit fill on the bar low crossing, honest bar-volume depth fill, depth gate 5% of thin hourly turnover x 0.5, no stop, hold 480m
- **exit**: goal = +8%, +12% or +20% from fill; no stop; at 480m close at bar close; goal and time exits use the 0.40% round-trip fee; $10k floor $9,700; $25k floor $24,250
- **sizes**: $10k rows: 1 slot of $3,000, no tide arm. $25k rows: 2 slots of $3,000, tide table 2 RISING / 1 FLAT / 1 OUT (arm T, same table as freeze-5 live shapes); 4% bid row uses the same shape except bid 4%.
- **pass_days**: Pass days are the calendar days from contest start to pass recorded in per_tier_paths pass_days_all. Inside 7 days means pass_days <=7.0; inside 14 days means pass_days <=14.0. Counts are passing path-starts among all 2,760 path-starts.
- **time_cap**: Share of closed trades that end at the 480m cap = exits_time / all closed trades. Goal exits include target exits plus target marks (marks when the account hits the pass target while trades are open).

## Results

| Row | Passes / 2,760 | Floor hits | Entries / start day | Mean days to pass | Median days to pass | Pass <=7d (passing paths) | Pass <=14d (passing paths) | Win rate | Mean win $ | Mean loss $ | Worst path $ | Time-cap exits share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $10k, 1 slot $3,000, bid 5%, goal 8%, hold 480m | 1793 (64.96%) | 967 | 25.50 (70370 total) | 243.49 | 257.19 | 0 (0.00% of passes) | 0 (0.00% of passes) | 44.60% | +$166.93 | -$63.92 | 8,719.09 | 86.30% (60732 / 70370) |
| $10k, 1 slot $3,000, bid 5%, goal 12%, hold 480m | 1777 (64.38%) | 983 | 24.95 (68851 total) | 236.49 | 227.55 | 0 (0.00% of passes) | 0 (0.00% of passes) | 44.93% | +$171.26 | -$65.68 | 8,719.09 | 94.63% (65156 / 68851) |
| $10k, 1 slot $3,000, bid 5%, goal 20%, hold 480m | 1777 (64.38%) | 983 | 24.85 (68585 total) | 237.65 | 233.71 | 0 (0.00% of passes) | 0 (0.00% of passes) | 45.15% | +$169.95 | -$65.34 | 8,719.09 | 95.67% (65612 / 68585) |
| $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 8%, hold 480m | 1606 (58.19%) | 819 | 69.30 (191278 total) | 345.08 | 379.55 | 0 (0.00% of passes) | 0 (0.00% of passes) | 44.50% | +$139.24 | -$60.02 | 23,378.45 | 89.26% (170734 / 191272) |
| $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 12%, hold 480m | 1606 (58.19%) | 892 | 64.09 (176894 total) | 339.74 | 379.55 | 0 (0.00% of passes) | 0 (0.00% of passes) | 44.25% | +$143.90 | -$60.26 | 23,358.49 | 96.56% (170796 / 176888) |
| $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 20%, hold 480m | 1606 (58.19%) | 965 | 61.47 (169670 total) | 340.90 | 379.55 | 0 (0.00% of passes) | 0 (0.00% of passes) | 43.96% | +$147.47 | -$61.34 | 23,651.14 | 97.61% (165609 / 169665) |
| $25k tide 2/1/1, 2 slots $3,000, bid 4%, goal 12%, hold 480m | 2048 (74.20%) | 661 | 60.40 (166716 total) | 366.66 | 388.46 | 0 (0.00% of passes) | 0 (0.00% of passes) | 49.39% | +$153.65 | -$75.08 | 23,486.65 | 95.96% (159979 / 166714) |

## Exit mix and filters

| Row | Goal exits | Target marks | Time-cap exits | Contest floor exits | Time-cap share | Goal share | Tide bids R/F/O | Tide entries R/F/O | Entries slot 0 / 1 | Total net $ |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---:|
| $10k, 1 slot $3,000, bid 5%, goal 8%, hold 480m | 7871 | 800 | 60732 | 967 | 86.30% | 12.32% | 0/0/0 | 0/0/0 | 70370/0 | $2,747,092.39 |
| $10k, 1 slot $3,000, bid 5%, goal 12%, hold 480m | 1951 | 761 | 65156 | 983 | 94.63% | 3.94% | 0/0/0 | 0/0/0 | 68851/0 | $2,808,238.17 |
| $10k, 1 slot $3,000, bid 5%, goal 20%, hold 480m | 1146 | 844 | 65612 | 983 | 95.67% | 2.90% | 0/0/0 | 0/0/0 | 68585/0 | $2,804,260.94 |
| $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 8%, hold 480m | 19003 | 398 | 170734 | 1137 | 89.26% | 10.14% | 13665385/17057692/40280199 | 70676/29554/91048 | 162016/29262 | $5,481,294.92 |
| $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 12%, hold 480m | 4445 | 313 | 170796 | 1334 | 96.56% | 2.69% | 12636019/16654715/41467835 | 64541/27102/85251 | 150299/26595 | $5,321,704.17 |
| $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 20%, hold 480m | 2259 | 317 | 165609 | 1480 | 97.61% | 1.52% | 12200367/15832750/39875925 | 62084/25660/81926 | 143747/25923 | $5,167,682.80 |
| $25k tide 2/1/1, 2 slots $3,000, bid 4%, goal 12%, hold 480m | 5010 | 842 | 159979 | 883 | 95.96% | 3.51% | 13170449/15366629/39783101 | 63196/19655/83865 | 144647/22069 | $6,318,615.19 |

## Plain answer

- **Can any row pass in seven days?** No. Every row has zero passing path-starts at 7 days or less.
- **Inside 14 days:** No row has a passing path-start at 14 days or less.
- **Floor-hit cost by row:**
  - $10k, 1 slot $3,000, bid 5%, goal 8%, hold 480m: 1793 passes and 967 floor hits; 86.30% of closed trades ended at the 480m cap.
  - $10k, 1 slot $3,000, bid 5%, goal 12%, hold 480m: 1777 passes and 983 floor hits; 94.63% of closed trades ended at the 480m cap.
  - $10k, 1 slot $3,000, bid 5%, goal 20%, hold 480m: 1777 passes and 983 floor hits; 95.67% of closed trades ended at the 480m cap.
  - $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 8%, hold 480m: 1606 passes and 819 floor hits; 89.26% of closed trades ended at the 480m cap.
  - $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 12%, hold 480m: 1606 passes and 892 floor hits; 96.56% of closed trades ended at the 480m cap.
  - $25k tide 2/1/1, 2 slots $3,000, bid 5%, goal 20%, hold 480m: 1606 passes and 965 floor hits; 97.61% of closed trades ended at the 480m cap.
  - $25k tide 2/1/1, 2 slots $3,000, bid 4%, goal 12%, hold 480m: 2048 passes and 661 floor hits; 95.96% of closed trades ended at the 480m cap.
- **Best row in this set:** $25k tide 2/1/1, 2 slots $3,000, bid 4%, goal 12%, hold 480m has the most passes (2048) and the fewest floor hits (661); total net $6,318,615.19. Time-cap share ranges from 86.30% to 97.61% of closed trades.
- **No row is a live change.** All rows stay as paper records.

## Raw records vs metric files

- bd_10k_g8: files 2898 (138 det + 2760 boot); errors 0; entries 70370 vs raw 70370 match=True; closes 70370 vs raw 70370 match=True; net cents 274709239 vs raw 274709239 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- bd_10k_g12: files 2898 (138 det + 2760 boot); errors 0; entries 68851 vs raw 68851 match=True; closes 68851 vs raw 68851 match=True; net cents 280823817 vs raw 280823817 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- bd_10k_g20: files 2898 (138 det + 2760 boot); errors 0; entries 68585 vs raw 68585 match=True; closes 68585 vs raw 68585 match=True; net cents 280426094 vs raw 280426094 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- bd_25k_tide_g8: files 2898 (138 det + 2760 boot); errors 0; entries 191278 vs raw 191278 match=True; closes 191272 vs raw 191272 match=True; net cents 548129492 vs raw 548129492 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- bd_25k_tide_g12: files 2898 (138 det + 2760 boot); errors 0; entries 176894 vs raw 176894 match=True; closes 176888 vs raw 176888 match=True; net cents 532170417 vs raw 532170417 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- bd_25k_tide_g20: files 2898 (138 det + 2760 boot); errors 0; entries 169670 vs raw 169670 match=True; closes 169665 vs raw 169665 match=True; net cents 516768280 vs raw 516768280 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.
- bd_25k_tide_g12_x4: files 2898 (138 det + 2760 boot); errors 0; entries 166716 vs raw 166716 match=True; closes 166714 vs raw 166714 match=True; net cents 631861519 vs raw 631861519 match=True; wins match=True; losses match=True; win_cents match=True; loss_cents match=True; win+loss=net match=True; counts match=True.

