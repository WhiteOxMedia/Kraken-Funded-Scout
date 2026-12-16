# Learning cherry picker — unseen back tape

Written 2026-12-15T21:14:26.307133+00:00

- Window: strict unseen back tape 2026-01-01..2026-08-12, 224 start days, all four tiers; days 92-122 not read.
- Rule: reach +12% on $1,000 before balance touches -3% ($970); days counted to +12%.
- Picks use data known at the push bar only. The daily learner updates at UTC day starts from its own picked trades whose exit bar is strictly before the day start.
- Exit sets: `normal` = active Scout contest exits; `small` = bot small-balance exits (stop -3%, goal +4%, trail arm +1.5%, trail drop -1.2%, time stop 120 min); `higher_high_hold` = hold while each bar makes a higher high (hard stop -3%, active hold 180 min).
- Same costs, tiers, gates and push entries as the active flow; each version is compared with the all-coin baseline for its same exit set.

## Tier 1 ($1,000) unseen result and baselines

| version | exit set | tier-1 wins | paths | path WR | days best | days median | days mean | trade WR | kept entries | vs baseline | guard |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| **baseline_higher_high_hold (baseline)** | higher_high_hold | 268 | 1370 | 0.1956 | 0.49 | 25.70 | 26.93 | 0.4048 | 8220/8220 | — | — |
| **baseline_normal (baseline)** | normal | 748 | 2960 | 0.2527 | 0.52 | 11.15 | 12.14 | 0.7074 | 8220/8220 | — | — |
| **baseline_small (baseline)** | small | 1141 | 8814 | 0.1295 | 1.20 | 4.63 | 6.97 | 0.6211 | 8220/8220 | — | — |
| breakout_hold_higher_high_hold | higher_high_hold | 0 | 1 | 0.0000 | n/a | n/a | n/a | 0.3333 | 254/8220 | no | no |
| cherry_learn_move_normal | normal | 213 | 628 | 0.3392 | 19.63 | 36.63 | 36.10 | 0.7161 | 847/8220 | no | no |
| cherry_breakout_30_normal | normal | 207 | 470 | 0.4404 | 6.10 | 64.70 | 57.85 | 0.7358 | 490/8220 | no | no |
| cherry_breakout_60_normal | normal | 0 | 114 | 0.0000 | n/a | n/a | n/a | 0.6138 | 281/8220 | no | no |
| cherry_learn_move_small | small | 275 | 3865 | 0.0712 | 0.66 | 26.04 | 21.33 | 0.6340 | 822/8220 | no | no |
| cherry_breakout_60_small | small | 47 | 510 | 0.0922 | 50.98 | 65.36 | 62.99 | 0.5399 | 256/8220 | no | no |
| cherry_breakout_30_small | small | 4 | 1165 | 0.0034 | 28.28 | 29.78 | 29.78 | 0.5738 | 328/8220 | no | no |

## All tiers: wins and path WR vs same-exit baseline

| version | exit set | 1k wins / pwr | 10k wins / pwr | 25k wins / pwr | 100k wins / pwr | beats 1k | no collapse other tiers |
|---|---|---:|---:|---:|---:|---|---|
| **baseline_higher_high_hold (baseline)** | higher_high_hold | 268 / 0.1956 | 66 / 0.3474 | 42 / 1.0000 | 0 / 0.0000 | — | — |
| **baseline_normal (baseline)** | normal | 748 / 0.2527 | 597 / 0.2003 | 223 / 0.2134 | 0 / 0.0000 | — | — |
| **baseline_small (baseline)** | small | 1141 / 0.1295 | 529 / 0.1041 | 334 / 0.1464 | 1 / 0.0067 | — | — |
| breakout_hold_higher_high_hold | higher_high_hold | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| cherry_learn_move_normal | normal | 213 / 0.3392 | 36 / 0.0807 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| cherry_breakout_30_normal | normal | 207 / 0.4404 | 36 / 0.2222 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| cherry_breakout_60_normal | normal | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| cherry_learn_move_small | small | 275 / 0.0712 | 169 / 0.0943 | 44 / 0.1164 | 0 / 0.0000 | no | no |
| cherry_breakout_60_small | small | 47 / 0.0922 | 8 / 0.0134 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| cherry_breakout_30_small | small | 4 / 0.0034 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |

## Other tier detail

| version | exit set | 10k wins (paths) | 25k wins (paths) | 100k wins (paths) | 10k median days | 25k median days |
|---|---|---:|---:|---:|---:|---:|
| **baseline_higher_high_hold (baseline)** | higher_high_hold | 66 (190) | 42 (42) | 0 (0) | 62.73 | 135.72 |
| **baseline_normal (baseline)** | normal | 597 (2980) | 223 (1045) | 0 (95) | 12.95 | 34.66 |
| **baseline_small (baseline)** | small | 529 (5084) | 334 (2282) | 1 (149) | 4.01 | 17.26 |
| breakout_hold_higher_high_hold | higher_high_hold | 0 (0) | 0 (0) | 0 (0) | n/a | n/a |
| cherry_learn_move_normal | normal | 36 (446) | 0 (79) | 0 (0) | 31.35 | n/a |
| cherry_breakout_30_normal | normal | 36 (162) | 0 (56) | 0 (0) | 112.59 | n/a |
| cherry_breakout_60_normal | normal | 0 (105) | 0 (33) | 0 (0) | n/a | n/a |
| cherry_learn_move_small | small | 169 (1793) | 44 (378) | 0 (2) | 45.69 | 30.31 |
| cherry_breakout_60_small | small | 8 (597) | 0 (278) | 0 (0) | 67.48 | n/a |
| cherry_breakout_30_small | small | 0 (1500) | 0 (731) | 0 (156) | n/a | n/a |

## Learner state (tier 1)

| version | exit set | feature | step | picks kept | closed ledger trades | updates | coin drops | global drops | final global threshold |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **baseline_higher_high_hold** | higher_high_hold | all | — | 8220 | — | — | — | — | — |
| **baseline_normal** | normal | all | — | 8220 | — | — | — | — | — |
| **baseline_small** | small | all | — | 8220 | — | — | — | — | — |
| breakout_hold_higher_high_hold | higher_high_hold | breakout60 | 0.001 | 254 | 254 | 247 | 37 | 9 | 0.0005 |
| cherry_learn_move_normal | normal | move15 | 0.005 | 847 | 847 | 421 | 31 | 11 | 0.0125 |
| cherry_breakout_30_normal | normal | breakout30 | 0.001 | 490 | 489 | 376 | 14 | 1 | 0.0 |
| cherry_breakout_60_normal | normal | breakout60 | 0.001 | 281 | 281 | 272 | 4 | 3 | 0.0005 |
| cherry_learn_move_small | small | move15 | 0.005 | 822 | 822 | 357 | 48 | 11 | 0.0125 |
| cherry_breakout_60_small | small | breakout60 | 0.001 | 256 | 256 | 231 | 11 | 5 | 0.0005 |
| cherry_breakout_30_small | small | breakout30 | 0.001 | 328 | 327 | 278 | 28 | 7 | 0.0005 |

**Decision:** no cherry-picker version beat the same-exit all-coin baseline on unseen tier 1 and held the other tiers. The current all-coin flow stays active. Recorded in `FAILED_IDEAS.md`.
