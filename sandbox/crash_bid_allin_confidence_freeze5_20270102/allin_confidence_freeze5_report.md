# All-in crash-bid confidence score on twin-freeze-5 (paper only)

- Tag: `twin-freeze-5` (`e108158286a1815ccd29c72e1fe068e961a50405`); no port commit.
- Code path: `C:\scout_twin\tmp_pack\wt_twin_freeze_5\paper_twin_2026_12_29.py`; batch runner `runner_slots_depth.py`; no worktree file changed.
- Paper only: no live change by this job. `scoreboard.md` was not edited.
- Row: 54 contest pairs, tide 2/1/1, bid 3.0%, goal 2%, hold 240m, no stop, loss guard, $25k tier, floor $24,250, one slot of $25,000 all in; 20 paths x 138 starts = 2,760 path-starts; depth gate on; bar-volume fills; rotation off; 0.40% round trip.

## Confidence score method

The tagged twin strategy confidence: strategy.evaluate_strategy on the last 200 1h bars (forming hour included), TradingConfig candle_interval=60, lookback_candles=200, min_confidence=0; no new formula. Deterministic paths use original tape 1h history up to the bid minute; bootstrap paths use the bootstrap seed 1h window plus the bootstrap path mapped 1h bars, the same causal bars the twin TapeExchange uses. No score if fewer than 30 completed/forming 1h bars.

## Row control

- Entries: 5335; closed trades: 5335; passes: 1826 (66.16%); floor hits: 900; unresolved: 34.
- Passes <=7d: 140; <=14d: 280; <=30d: 600; floor hits <=7d: 163.
- Win rate: 33.96% (1812 wins / 3523 losses / 0 zero); mean win +219.19; mean loss -170.14; total net -202220.99.
- Trade records with a confidence score: 5335 / 5335 (missing 0).
- Matches PR #68 all-in reference row: YES.
- Raw-vs-metrics validation: ALL OK ({'errors': 0, 'entries_match': True, 'turns_match': True, 'net_match': True, 'wins_match': True, 'losses_match': True, 'win_cents_match': True, 'loss_cents_match': True, 'win_loss_sum_match': True, 'counts_match': True, 'trades_count_match': True, 'trades_net_match': True, 'trades_wins_match': True, 'trades_losses_match': True, 'all_ok': True}).

## Win rate and mean net by confidence bucket (5-point buckets)

Bucket table uses all closed trades recorded by the row metrics. Mean net is mean net USD per closed trade; win rate is wins / trades in the bucket.

| Score bucket | Trades | Wins | Losses | Win rate | Mean net $ | Total net $ |
|---|---:|---:|---:|---:|---:|---:|
| [0,5) | 4143 | 1391 | 2752 | 33.57% | -53.38 | -221157.08 |
| [5,10) | 0 | 0 | 0 | N/A | N/A | N/A |
| [10,15) | 34 | 0 | 34 | 0.00% | -54.90 | -1866.60 |
| [15,20) | 0 | 0 | 0 | N/A | N/A | N/A |
| [20,25) | 34 | 0 | 34 | 0.00% | -7.73 | -262.82 |
| [25,30) | 72 | 34 | 38 | 47.22% | -68.10 | -4902.90 |
| [30,35) | 194 | 167 | 27 | 86.08% | +513.24 | +99567.69 |
| [35,40) | 48 | 0 | 48 | 0.00% | -259.15 | -12439.20 |
| [40,45) | 94 | 0 | 94 | 0.00% | -195.41 | -18368.58 |
| [45,50) | 86 | 68 | 18 | 79.07% | -15.71 | -1351.40 |
| [50,55) | 58 | 0 | 58 | 0.00% | -198.15 | -11492.68 |
| [55,60) | 324 | 138 | 186 | 42.59% | -39.09 | -12663.60 |
| [60,65) | 48 | 0 | 48 | 0.00% | -73.88 | -3546.12 |
| [65,70) | 92 | 0 | 92 | 0.00% | -100.48 | -9243.90 |
| [70,75) | 94 | 0 | 94 | 0.00% | -53.57 | -5035.18 |
| [75,80) | 0 | 0 | 0 | N/A | N/A | N/A |
| [80,85) | 0 | 0 | 0 | N/A | N/A | N/A |
| [85,90) | 14 | 14 | 0 | 100.00% | +38.67 | +541.38 |
| [90,95) | 0 | 0 | 0 | N/A | N/A | N/A |
| [95,100] | 0 | 0 | 0 | N/A | N/A | N/A |

## First five trades: 2,760 starts split by mean score

- Total starts: 2760; starts with fewer than five trades: 472; starts with no score: 0.
- Median first-five mean score: 6.56. Exactly 1846 starts (66.88% of all starts) have mean score 6.56; the median split falls inside this tie.
- Equal-half split: sort all 2,760 starts by mean score of their first up to five bids; low half = first 1,380, high half = last 1,380. The tied starts at the median boundary are assigned by a stable hash of start id (outcome-neutral), so the halves are exactly equal without using pass/fail or start-day order.

| Half | Starts | Mean of start mean scores | Min mean | Max mean | Passes | Pass rate | 7-day passes | Starts <5 trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Low half | 1380 | 4.013 | 0.00 | 6.56 | 805 | 58.33% | 65 | 368 |
| High half | 1380 | 10.002 | 6.56 | 43.50 | 1021 | 73.99% | 75 | 104 |

Cut boundary: low max mean score 6.56; high min mean score 6.56; median tie count 1846 (low got 814 of the tie, high got 1032). Because all 140 seven-day passes lie inside the median tie, the seven-day count in each half is set by tie-breaking, not by score.

Score groups either side of the median tie (the informative cut):

| First-five mean score group | Starts | Mean score | Passes | Pass rate | 7-day passes | 7-day rate inside group |
|---|---:|---:|---:|---:|---:|---:|
| Below 6.56 | 566 | 0.351 | 0 | 0.00% | 0 | 0.00% |
| Equal 6.56 | 1846 | 6.560 | 1822 | 98.70% | 140 | 7.58% |
| Above 6.56 | 348 | 20.209 | 4 | 1.15% | 0 | 0.00% |

## Plain answer

- **Does the score sort winners from losers?** Not as a useful monotonic ranking. The zero-score bucket holds 4143 of 5335 trades (77.7%), with 33.57% wins and mean net -53.38. Trades with score > 0 are 1192 (22.3%), 35.32% wins, mean net +15.89 — slightly better, not a clean sort. Buckets go in both directions: [30,35) has 86.08% wins and mean net +513.24 on 194 trades, while score >=60 has 5.65% wins and mean net -69.69 on 248 trades; several middle/high buckets are 0% winners.
- **Does it predict a fast pass?** No. Every one of the 140 seven-day passes has first-five mean score exactly 6.56, the same score as 1706 other starts; the fast-pass rate inside that tie is 7.58% (140/1846), and 0 fast passes occur outside the tie. The exact 6.56 tie does flag passes (1822/1846 = 98.70% pass, versus 0/566 below and 4/348 above), but it cannot pick the first-week winners from the slow ones: all fast and slow deterministic target starts share the same 6.56 mean. Under the hash tie-break equal split, the low half has 805 passes (58.33%) and 65 seven-day passes, and the high half has 1021 passes (73.99%) and 75 seven-day passes.

## Validation

Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes/turns, net cents, wins, losses, win/loss cents, win+loss sum, win/loss/zero counts, and trade-record count/net/wins/losses. Row control metrics are also compared with the PR #68 all-in reference row.

