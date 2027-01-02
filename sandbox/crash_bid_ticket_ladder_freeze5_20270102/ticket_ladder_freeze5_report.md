# Crash-bid ticket ladder on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Base: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 240m, no stop, loss guard, $25k tier, floor $24,250, one slot; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Working definitions

- **base**: 54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, goal 2%, hold 240m, no stop, loss guard (2 losing trades in one UTC tape day then no entries until next day), $25k tier, floor $24,250, one slot, depth gate on, bar-volume fills, rotation off, 0.40% round-trip fee, 20 paths x 138 starts = 2,760 path-starts.
- **rows**: Only the ticket changes: $3,000 (reference from PR #66 combined row), $6,000, $9,000, $12,500 and $25,000 all in one position at a time. The $3,000 reference is the copied PR #66 g2_combined row; the other rows use the same runner, config block (floor $24,250) and one slot.
- **pass_days**: Pass days are calendar days from contest start to pass in per_tier_paths pass_days_all. Earliest pass = minimum pass day across all passing path-starts.
- **loss_guard_day**: UTC tape day = global tape minute // 1440; the day boundary is the global tape day, matching the 1,440-minute day blocks.

## Results

| Row | Ticket | Passes / 2,760 | Floor hits | Unresolved | Mean days to pass | Median days to pass | Win rate | Mean win $ | Mean loss $ | Worst path $ | Earliest pass (days) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $3,000 reference (PR #66 combined) | $3,000 | 2760 (100.00%) | 0 | 0 | 345.27 | 345.14 | 71.40% | +$49.67 | -$38.56 | 24,737.08 | 209.07 |
| $6,000 | $6,000 | 2552 (92.46%) | 208 | 0 | 243.41 | 234.36 | 68.07% | +$99.43 | -$66.56 | 24,250.00 | 129.00 |
| $9,000 | $9,000 | 2477 (89.75%) | 283 | 0 | 201.82 | 190.40 | 66.55% | +$145.42 | -$102.29 | 24,250.00 | 104.10 |
| $12,500 | $12,500 | 1041 (37.72%) | 1719 | 0 | 337.34 | 328.70 | 52.04% | +$186.67 | -$184.85 | 24,220.30 | 138.18 |
| $25,000 (all in, one position) | $25,000 | 1826 (66.16%) | 900 | 34 | 46.06 | 45.98 | 33.96% | +$219.19 | -$170.14 | 24,215.76 | 0.97 |

## Extra detail and validation

| Row | Fills / start | Avg gap (min) | Hold-cap exits | Floor exits | Total net $ | Validation |
|---|---:|---:|---:|---:|---:|---|
| $3,000 reference (PR #66 combined) | 97.31 | 4114.20 | 99076 | 0 | $6,562,351.14 | OK |
| $6,000 | 43.83 | 5495.02 | 46219 | 18 | $5,615,599.83 | OK |
| $9,000 | 27.57 | 6490.18 | 30235 | 93 | $4,759,470.50 | OK |
| $12,500 | 22.72 | 9018.74 | 34521 | 1073 | $533,510.11 | OK |
| $25,000 (all in, one position) | 1.93 | 87999.35 | 3832 | 691 | -$202,220.99 | OK |

## Plain answer

- **How far the ticket can go before floor hits start:** floor hits start at $6,000 with 208 floor hits; up to $3,000 has 0 floor hits.
- **Fastest mean days with at least 90% passes:** $6,000 with 2552 passes (92.46%), 208 floor hits, mean 243.41 days and median 234.36 days.
- **$3,000:** 2760 passes, 0 floor hits, 0 unresolved, mean 345.27 days, median 345.14 days, win rate 71.40%, mean win +$49.67, mean loss -$38.56, worst path 24,737.08, earliest pass 209.07 days.
- **$6,000:** 2552 passes, 208 floor hits, 0 unresolved, mean 243.41 days, median 234.36 days, win rate 68.07%, mean win +$99.43, mean loss -$66.56, worst path 24,250.00, earliest pass 129.00 days.
- **$9,000:** 2477 passes, 283 floor hits, 0 unresolved, mean 201.82 days, median 190.40 days, win rate 66.55%, mean win +$145.42, mean loss -$102.29, worst path 24,250.00, earliest pass 104.10 days.
- **$12,500:** 1041 passes, 1719 floor hits, 0 unresolved, mean 337.34 days, median 328.70 days, win rate 52.04%, mean win +$186.67, mean loss -$184.85, worst path 24,220.30, earliest pass 138.18 days.
- **$25,000:** 1826 passes, 900 floor hits, 34 unresolved, mean 46.06 days, median 45.98 days, win rate 33.96%, mean win +$219.19, mean loss -$170.14, worst path 24,215.76, earliest pass 0.97 days.

## Validation

Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path).

- **$3,000 reference (PR #66 combined):** all checks pass; metric files 2898, errors 0, entries 268562, turns 268562, net cents 656235114, fill gaps 265672.
- **$6,000:** all checks pass; metric files 2698, errors 0, entries 120960, turns 120960, net cents 561559983, fill gaps 118270.
- **$9,000:** all checks pass; metric files 2698, errors 0, entries 76083, turns 76083, net cents 475947050, fill gaps 73393.
- **$12,500:** all checks pass; metric files 2218, errors 0, entries 62700, turns 62700, net cents 53351011, fill gaps 60490.
- **$25,000 (all in, one position):** all checks pass; metric files 858, errors 0, entries 5335, turns 5335, net cents -20222099, fill gaps 4499.
