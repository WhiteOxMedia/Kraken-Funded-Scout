# Phase 1 sequence tests S3 and S4 (back tape)

- Created: 2026-12-18T21:52:09.951848+00:00
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71, locked=True), raw entry timing.
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. S8 shuffled control and live forward proof are still required. No promotion.

## S3 — Which same-bar exit order is honest and best after fees?

| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | Half 2 % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Stop+goal ties |
|---|---|---|---|---|---|---|---|---|---|---|---|
| stop_first | 1k | 5591 | 82.24 | -0.0277 | -0.0977 (3063) | 0.0571 (2528) | 1/4 | False | 2718/19842 | 898.4 | 0 |
| stop_first | 10k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 2153/12021 | 9344.97 | 0 |
| stop_first | 25k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 1014/4671 | 23909.37 | 0 |
| stop_first | 100k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 120/697 | 96689.28 | 0 |
| goal_first | 1k | 5591 | 82.24 | -0.0277 | -0.0977 (3063) | 0.0571 (2528) | 1/4 | False | 2718/19842 | 898.4 | 0 |
| goal_first | 10k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 2153/12021 | 9344.97 | 0 |
| goal_first | 25k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 1014/4671 | 23909.37 | 0 |
| goal_first | 100k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 120/697 | 96689.28 | 0 |
| trail_first | 1k | 5591 | 82.24 | -0.0277 | -0.0977 (3063) | 0.0571 (2528) | 1/4 | False | 2718/19842 | 898.4 | 0 |
| trail_first | 10k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 2153/12021 | 9344.97 | 0 |
| trail_first | 25k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 1014/4671 | 23909.37 | 0 |
| trail_first | 100k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 120/697 | 96689.28 | 0 |
| time_first | 1k | 5591 | 82.24 | -0.0277 | -0.0977 (3063) | 0.0571 (2528) | 1/4 | False | 2718/19842 | 898.4 | 0 |
| time_first | 10k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 2153/12021 | 9344.97 | 0 |
| time_first | 25k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 1014/4671 | 23909.37 | 0 |
| time_first | 100k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 120/697 | 96689.28 | 0 |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) |
|---|---|---|---|
| stop_first | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0677 |
| goal_first | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0677 |
| trail_first | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0677 |
| time_first | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0677 |

Honesty and ranking:
- stop_first: honest_under_1m_bars=True; stop wins same-bar ties (conservative, honest under 1m bars).
- goal_first: honest_under_1m_bars=True; goal wins same-bar ties (optimistic when a bar touches goal and stop). stop+goal same-bar ties=0.
- trail_first: honest_under_1m_bars=True; trail wins same-bar ties, then stop, then goal. trail is off in the fixed rule, so trail_first equals stop_first.
- time_first: honest_under_1m_bars=False; hold-end close wins ties on the final hold bar. ties at hold-end bar=3 (stop=2, goal=1).
- Best by tier-1k mean net: time_first (-0.0277%, exact -0.027708%).
- Difference vs stop_first at tier 1k (percentage points, 6 dp): stop_first=0.0, goal_first=0.0, trail_first=0.0, time_first=4e-06.

## S4 — Does delay from push to paper buy lose the edge?

| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | Half 2 % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Stop+goal ties |
|---|---|---|---|---|---|---|---|---|---|---|---|
| push_fill_now | 1k | 5591 | 82.24 | -0.0277 | -0.0977 (3063) | 0.0571 (2528) | 1/4 | False | 2718/19842 | 898.4 | 0 |
| push_fill_now | 10k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 2153/12021 | 9344.97 | 0 |
| push_fill_now | 25k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 1014/4671 | 23909.37 | 0 |
| push_fill_now | 100k | 5623 | 82.29 | -0.0227 | -0.0937 (3080) | 0.0632 (2543) | 1/4 | False | 120/697 | 96689.28 | 0 |
| same_bar_close | 1k | 5591 | 81.42 | -0.0651 | -0.1438 (3063) | 0.0303 (2528) | 1/4 | False | 2112/20852 | 909.13 | 0 |
| same_bar_close | 10k | 5623 | 81.54 | -0.0557 | -0.1308 (3080) | 0.0351 (2543) | 1/4 | False | 1765/15208 | 9366.68 | 0 |
| same_bar_close | 25k | 5623 | 81.54 | -0.0557 | -0.1308 (3080) | 0.0351 (2543) | 1/4 | False | 856/5694 | 23944.47 | 0 |
| same_bar_close | 100k | 5623 | 81.54 | -0.0557 | -0.1308 (3080) | 0.0351 (2543) | 1/4 | False | 76/793 | 96730.3 | 0 |
| next_bar_open | 1k | 5591 | 81.49 | -0.0634 | -0.1218 (3063) | 0.0074 (2528) | 1/4 | False | 2480/23216 | 904.7 | 0 |
| next_bar_open | 10k | 5623 | 81.63 | -0.0547 | -0.1076 (3080) | 0.0093 (2543) | 1/4 | False | 1896/13304 | 9365.9 | 0 |
| next_bar_open | 25k | 5623 | 81.63 | -0.0547 | -0.1076 (3080) | 0.0093 (2543) | 1/4 | False | 817/4100 | 23946.81 | 0 |
| next_bar_open | 100k | 5623 | 81.63 | -0.0547 | -0.1076 (3080) | 0.0093 (2543) | 1/4 | False | 75/749 | 96719.22 | 0 |
| plus_60s | 1k | 5591 | 81.85 | -0.0453 | -0.1322 (3063) | 0.06 (2528) | 1/4 | False | 1743/17071 | 902.91 | 0 |
| plus_60s | 10k | 5623 | 82.13 | -0.031 | -0.1133 (3080) | 0.0686 (2543) | 1/4 | False | 1629/9819 | 9358.88 | 0 |
| plus_60s | 25k | 5623 | 82.13 | -0.031 | -0.1133 (3080) | 0.0686 (2543) | 1/4 | False | 994/5365 | 23975.22 | 0 |
| plus_60s | 100k | 5623 | 82.13 | -0.031 | -0.1133 (3080) | 0.0686 (2543) | 1/4 | False | 101/797 | 96736.76 | 0 |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) |
|---|---|---|---|
| push_fill_now | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0677 |
| same_bar_close | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.1051 |
| next_bar_open | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.1034 |
| plus_60s | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0853 |

Delta in mean net % vs current push fill (tier 1k):
- same_bar_close: -0.037367 (trades delta 0).
- next_bar_open: -0.035673 (trades delta 0).
- plus_60s: -0.017618 (trades delta 0).

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after S8 shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill; goal_first and trail_first assume a favorable tie when a tie exists.
