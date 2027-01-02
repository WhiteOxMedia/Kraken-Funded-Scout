# All-in crash-bid guard tests on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Base: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 240m, no stop, loss guard, $25k tier, floor $24,250, one slot of $25,000 all in; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Working definitions

- **base**: 54 contest pairs, tide table 2 RISING / 1 FLAT / 1 OUT, bid 3.0%, goal 2%, hold 240m, no stop, loss guard (2 losing trades in one UTC tape day then no entries until next day), $25k tier, floor $24,250, one slot of $25,000 all in, depth gate on, bar-volume fills, rotation off, 0.40% round-trip fee, 20 paths x 138 starts = 2,760 path-starts.
- **day_distribution**: Counts are from the existing all-in row per_tier_paths pass_days_all and loss_days_all arrays (no rerun): number of the 2,760 path-starts that passed by each day limit, and number that hit the floor by each day limit.
- **stop_bid_row**: Row 2 changes exits only: it adds a stop exit at 1% below the bid price (limit_px * 0.99). If the bar low touches that level on any bar after the entry bar, the position closes at min(bar open, stop level). The existing goal 2% target, hold 240m cap and floor exits are unchanged; loss guard stays on.
- **coin_loss_skip_row**: Row 1 adds: if a coin closes a losing trade on a UTC tape day, new bids on that same coin are skipped for the rest of that UTC day. Other coins can still bid.
- **loss_guard_day**: UTC tape day = global tape minute // 1440; the day boundary is the global tape day, matching the 1,440-minute day blocks.

## Existing all-in row: day distribution (no rerun)

| Measure | Count of 2,760 starts |
|---|---:|
| Passed inside 7 days | 140 |
| Passed inside 14 days | 280 |
| Passed inside 30 days | 600 |
| Passed inside 60 days | 1202 |
| Passed inside 120 days | 1826 |
| Hit the floor inside 7 days | 163 |
| Hit the floor inside 14 days | 233 |

Source counts: 1826 pass days, 900 floor days, 34 unresolved days (sum 2760).

## Results

| Row | Passes / 2,760 | Floor hits | Unresolved | Mean days | Median days | Win rate | Mean win $ | Mean loss $ | Worst path $ | Pass <=7d | Pass <=14d | Pass <=30d | Floor hits <=7d |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All-in reference ($25,000 one slot, hold 240, loss guard) | 1826 (66.16%) | 900 | 34 | 46.06 | 45.98 | 33.96% | +$219.19 | -$170.14 | 24,215.76 | 140 | 280 | 600 | 163 |
| 1. Coin-day loss skip (+ hold 240, loss guard) | 1826 (66.16%) | 898 | 36 | 46.06 | 45.98 | 33.93% | +$216.03 | -$166.88 | 24,215.76 | 140 | 280 | 600 | 163 |
| 2. Exit at 1% loss to bid price (+ hold 240, loss guard) | 213 (7.72%) | 2337 | 210 | 165.55 | 147.00 | 30.42% | +$112.83 | -$133.11 | 24,176.55 | 0 | 0 | 0 | 163 |
| 3. Hold 120 (+ loss guard) | 1830 (66.30%) | 772 | 158 | 46.06 | 45.98 | 20.32% | +$265.18 | -$99.43 | 24,162.60 | 140 | 280 | 600 | 163 |
| 4. Goal 3% (+ hold 240, loss guard) | 1606 (58.19%) | 1120 | 34 | 40.59 | 40.47 | 31.61% | +$273.31 | -$189.48 | 24,215.76 | 140 | 280 | 600 | 303 |

## Extra detail and validation

| Row | Fills / start | Avg gap (min) | Stop-bid exits | Floor exits | Coin-day skips | Total net $ | Validation |
|---|---:|---:|---:|---:|---:|---:|---|
| All-in reference ($25,000 one slot, hold 240, loss guard) | 1.93 | 87999.35 | 0 | 691 | 0 | -$202,220.99 | OK |
| 1. Coin-day loss skip (+ hold 240, loss guard) | 1.96 | 92470.43 | 0 | 689 | 1398 | -$200,439.31 | OK |
| 2. Exit at 1% loss to bid price (+ hold 240, loss guard) | 6.62 | 103139.23 | 5492 | 2128 | 0 | -$1,064,851.00 | OK |
| 3. Hold 120 (+ loss guard) | 2.54 | 100322.94 | 0 | 563 | 0 | -$177,750.97 | OK |
| 4. Goal 3% (+ hold 240, loss guard) | 1.61 | 95024.08 | 0 | 702 | 0 | -$191,905.78 | OK |

## Plain answer

- **Can any row keep more than 75% passes while giving a real number of seven-day passes?** No. The highest pass rate among the new rows is 3. Hold 120 (+ loss guard) at 66.30% (1830 passes), with 140 seven-day passes. The all-in reference has 66.16% passes and 140 seven-day passes. No row reaches 75% passes.
- **All-in reference ($25,000 one slot, hold 240, loss guard):** 1826 passes (66.16%), 900 floor hits, 34 unresolved, mean 46.06 days, median 45.98 days, win rate 33.96%, mean win +$219.19, mean loss -$170.14, worst path 24,215.76, passes <=7d 140, <=14d 280, <=30d 600, floor hits <=7d 163.
- **1. Coin-day loss skip (+ hold 240, loss guard):** 1826 passes (66.16%), 898 floor hits, 36 unresolved, mean 46.06 days, median 45.98 days, win rate 33.93%, mean win +$216.03, mean loss -$166.88, worst path 24,215.76, passes <=7d 140, <=14d 280, <=30d 600, floor hits <=7d 163.
- **2. Exit at 1% loss to bid price (+ hold 240, loss guard):** 213 passes (7.72%), 2337 floor hits, 210 unresolved, mean 165.55 days, median 147.00 days, win rate 30.42%, mean win +$112.83, mean loss -$133.11, worst path 24,176.55, passes <=7d 0, <=14d 0, <=30d 0, floor hits <=7d 163.
- **3. Hold 120 (+ loss guard):** 1830 passes (66.30%), 772 floor hits, 158 unresolved, mean 46.06 days, median 45.98 days, win rate 20.32%, mean win +$265.18, mean loss -$99.43, worst path 24,162.60, passes <=7d 140, <=14d 280, <=30d 600, floor hits <=7d 163.
- **4. Goal 3% (+ hold 240, loss guard):** 1606 passes (58.19%), 1120 floor hits, 34 unresolved, mean 40.59 days, median 40.47 days, win rate 31.61%, mean win +$273.31, mean loss -$189.48, worst path 24,215.76, passes <=7d 140, <=14d 280, <=30d 600, floor hits <=7d 303.

## Validation

Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and fill-gap count (entries minus one per path).

- **All-in reference ($25,000 one slot, hold 240, loss guard):** all checks pass; metric files 858, errors 0, entries 5335, turns 5335, net cents -20222099, fill gaps 4499.
- **1. Coin-day loss skip (+ hold 240, loss guard):** all checks pass; metric files 858, errors 0, entries 5423, turns 5423, net cents -20043931, fill gaps 4587.
- **2. Exit at 1% loss to bid price (+ hold 240, loss guard):** all checks pass; metric files 2678, errors 0, entries 18267, turns 18267, net cents -106485100, fill gaps 15611.
- **3. Hold 120 (+ loss guard):** all checks pass; metric files 858, errors 0, entries 7017, turns 7017, net cents -17775097, fill gaps 6181.
- **4. Goal 3% (+ hold 240, loss guard):** all checks pass; metric files 858, errors 0, entries 4442, turns 4442, net cents -19190578, fill gaps 3606.
