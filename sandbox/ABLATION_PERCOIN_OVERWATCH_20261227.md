# Per-coin Overwatch split dial + cooldown vs fixed 0.05% stack — 2026-12-27 (PAPER ONLY)

Same funded replay as `ed53bbb`: 1m tape, Policy A, tiers $1k/$10k/$25k ranked, $100k INSUFFICIENT_SAMPLE, starts67 and starts134, H1/H2 halves. The account-wide rules stay unchanged: advisory survival guard (10% min size, 0.9% peak drawdown, 4h pause, 0.5x probe), overnight no-buy 20:00-24:00 Denver ON, unfilled pick expiry 6h ON, exit-check wait OFF, worth floor OFF.

**A** = fixed winning stack from `ed53bbb` (scanner push 0.05%, racer cooldown 60m). **B** = per-coin Overwatch split push dial (anchor 0.05%, hard clamp 0.03–0.08%) + per-coin cooldown (anchor 60m, hard clamp 30–120m), using each coin's causal replay history and the tape-modeled Overwatch regime. Rank and H1/H2 rank compare A vs B inside each path/grid (1 = better by `funded_score`).

**VERDICT: per-coin does NOT beat the fixed 0.05% / 60m stack. Scanner net ties exactly; racer stays negative with fewer paychecks and no 2+ win streaks. Keep fixed 0.05% / 60m and keep per-coin in shadow.** Scanner path: per-coin B does NOT beat fixed 0.05% — net after fees, paychecks, passes and floor survival are identical on both grids (B only edges the post-payout buffer tie-break, trades/start differs slightly). Racer path: per-coin cooldown B has a smaller loss than fixed 60m A on both grids, but stays negative, pays fewer paychecks, and loses the 2+ win streaks. scanner starts67: A rank 2/2 (net $21,768, passes 85, pc 55, 2+ 0, survival 94.1%), B rank 1/2 (net $21,768, passes 85, pc 55, 2+ 0, survival 94.1%). scanner starts134: A rank 2/2 (net $43,920, passes 169, pc 111, 2+ 0, survival 95.3%), B rank 1/2 (net $43,920, passes 169, pc 111, 2+ 0, survival 95.3%). racer starts67: A rank 2/2 (net $-22,104, passes 63, pc 12, 2+ 2, survival 44.4%), B rank 1/2 (net $-21,720, passes 58, pc 7, 2+ 0, survival 46.6%). racer starts134: A rank 2/2 (net $-45,552, passes 114, pc 19, 2+ 3, survival 46.5%), B rank 1/2 (net $-44,592, passes 98, pc 11, 2+ 0, survival 50.0%).

## scanner path

| Grid | Variant | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Max DD | Trades/start | Rank | H1 | H2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| starts67 | `A_fixed` | 85/201 | 42.3% | $21,768 | 55 | 0 | 5/85 | 94.1% | 14.8% | 43.4 | 2/2 | 2 ($31,440) | 2 ($-9,672) |
| starts67 | `B_percoin` | 85/201 | 42.3% | $21,768 | 55 | 0 | 5/85 | 94.1% | 14.8% | 43.5 | 1/2 | 1 ($31,440) | 1 ($-9,672) |
| starts134 | `A_fixed` | 169/402 | 42.0% | $43,920 | 111 | 0 | 8/169 | 95.3% | 14.8% | 42.6 | 2/2 | 2 ($63,456) | 2 ($-19,536) |
| starts134 | `B_percoin` | 169/402 | 42.0% | $43,920 | 111 | 0 | 8/169 | 95.3% | 14.8% | 42.7 | 1/2 | 1 ($63,456) | 1 ($-19,536) |

## racer path

| Grid | Variant | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Max DD | Trades/start | Rank | H1 | H2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| starts67 | `A_fixed` | 63/201 | 31.3% | $-22,104 | 12 | 2 | 35/63 | 44.4% | 19.6% | 42.5 | 2/2 | 2 ($-10,704) | 2 ($-11,400) |
| starts67 | `B_percoin` | 58/201 | 28.9% | $-21,720 | 7 | 0 | 31/58 | 46.6% | 19.6% | 37.4 | 1/2 | 1 ($-10,320) | 1 ($-11,400) |
| starts134 | `A_fixed` | 114/402 | 28.4% | $-45,552 | 19 | 3 | 61/114 | 46.5% | 19.6% | 40.5 | 2/2 | 2 ($-22,656) | 1 ($-22,896) |
| starts134 | `B_percoin` | 98/402 | 24.4% | $-44,592 | 11 | 0 | 49/98 | 50.0% | 19.6% | 34.7 | 1/2 | 1 ($-21,600) | 2 ($-22,992) |

## Per-coin B dial usage (t1k+t10k+t25k combined)

| Path | Grid | Picks | Fills | Unfilled | Push moved off anchor | Push min/max | Push clamps lo/hi | Cooldown moved off 60 | CD min/max | CD clamps lo/hi | Samples >=5 | Out of clamp |
|---|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|---:|
| scanner | starts67 | 894 | 871 | 23 | 343 | 0.0315/0.0573 | 0/0 | 0 | None/None | 0/0 | 343 | 0 |
| scanner | starts134 | 894 | 871 | 23 | 343 | 0.0315/0.0573 | 0/0 | 0 | None/None | 0/0 | 343 | 0 |
| racer | starts67 | 0 | 2670 | 0 | 0 | None/None | 0/0 | 1494 | 42/120 | 0/0 | 1698 | 0 |
| racer | starts134 | 0 | 2670 | 0 | 0 | None/None | 0/0 | 1494 | 42/120 | 0/0 | 1698 | 0 |

Shadow default: `overwatch_percoin.SHADOW_ONLY = True`. No live setting, live state file, bot or scanner was changed or restarted.
