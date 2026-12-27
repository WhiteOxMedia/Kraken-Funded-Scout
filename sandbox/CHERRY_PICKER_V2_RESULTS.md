# Blame-separated learning cherry picker v2 — unseen back tape

Written 2026-12-15T21:41:56.339470+00:00

- Window: strict unseen back tape 2026-01-01..2026-08-12, 224 start days, all four tiers; days 92-122 not read.
- Rule: reach +12% on $1,000 before balance touches -3% ($970); days counted to +12%.
- Pick label (exit-free): coin reaches +1% (primary), +2%, or +4% before touching -3% from the push price within 120 min.
- Exit label: capture = net return after spread cost / best gain in the same 120 min; exit right if capture >= 0.5, or if there was no after-cost gain to capture.
- Daily causal learner: RR trades keep their features and ease pick threshold; pick-wrong trades tighten threshold and can cooldown-drop a coin; RW trades never change pick features/threshold and only tune the exit candidate.
- Exit sets: `normal` = Scout active exits as base, candidates may tune goal/trail/hold/plan from RW only; `small` = bot small-balance exits (stop -3%, goal +4%, arm +1.5%, drop -1.2%, hold 120) as base, candidates tune arm/drop/hold from RW only.
- Costs: same per-coin spread cost as the active flow, charged once on exit; labels use net after the same cost.

## Tier 1 ($1,000) result vs same-exit all-coin baseline

| version | exit set | tier-1 wins | paths | path WR | days best | days median | days mean | trade WR | kept entries | vs baseline | guard |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| **baseline_normal_v2 (baseline)** | normal | 748 | 2959 | 0.2528 | 0.52 | 11.15 | 12.14 | 0.7075 | 6571/6571 | — | — |
| **baseline_small_v2 (baseline)** | small | 1141 | 8810 | 0.1295 | 1.20 | 4.63 | 6.97 | 0.6211 | 6571/6571 | — | — |
| blame_learn_move_normal | normal | 341 | 857 | 0.3979 | 1.34 | 42.37 | 37.65 | 0.5380 | 1514/6571 | no | no |
| blame_learn_move_small | small | 550 | 5802 | 0.0948 | 1.92 | 5.82 | 5.43 | 0.6831 | 1684/6571 | no | no |
| blame_breakout_30_normal | normal | 121 | 294 | 0.4116 | 27.40 | 62.15 | 60.65 | 0.5547 | 631/6571 | no | no |
| blame_breakout_60_normal | normal | 0 | 538 | 0.0000 | n/a | n/a | n/a | 0.2981 | 222/6571 | no | no |
| blame_breakout_30_small | small | 126 | 1888 | 0.0667 | 8.90 | 58.42 | 48.73 | 0.6326 | 556/6571 | no | no |
| blame_breakout_60_small | small | 0 | 421 | 0.0000 | n/a | n/a | n/a | 0.5771 | 207/6571 | no | no |

## Pick/exit bucket counts — tier 1, primary +1% target

| version | exit set | observed picks | RR | RW | WR | WW | low-sample buckets (<10) | mean capture |
|---|---|---:|---:|---:|---:|---:|---|---:|
| **baseline_normal_v2 (baseline)** | normal | 6571 | 120 | 3833 | 1109 | 1509 | none | -0.5869 |
| **baseline_small_v2 (baseline)** | small | 6571 | 1077 | 2876 | 432 | 2186 | none | -1.7146 |
| blame_learn_move_normal | normal | 1514 | 188 | 774 | 89 | 463 | none | -0.7068 |
| blame_learn_move_small | small | 1684 | 214 | 844 | 115 | 511 | none | -1.6189 |
| blame_breakout_30_normal | normal | 631 | 80 | 285 | 47 | 219 | none | -0.6769 |
| blame_breakout_60_normal | normal | 222 | 23 | 93 | 19 | 87 | none | -1.1140 |
| blame_breakout_30_small | small | 556 | 76 | 246 | 44 | 190 | none | -1.5678 |
| blame_breakout_60_small | small | 207 | 24 | 84 | 10 | 89 | none | -2.4415 |

## Pick target sensitivity — tier 1 buckets at +1% / +2% / +4%

| version | exit set | +1% RR/RW/WR/WW | +2% RR/RW/WR/WW | +4% RR/RW/WR/WW |
|---|---|---|---|---|
| **baseline_normal_v2 (baseline)** | normal | 120/3833/1109/1509 | 0/2287/1229/3055 | 0/839/1229/4503 |
| **baseline_small_v2 (baseline)** | small | 1077/2876/432/2186 | 784/1503/725/3559 | 257/582/1252/4480 |
| blame_learn_move_normal | normal | 188/774/89/463 | 59/504/218/733 | 5/241/272/996 |
| blame_learn_move_small | small | 214/844/115/511 | 137/491/192/864 | 23/223/306/1132 |
| blame_breakout_30_normal | normal | 80/285/47/219 | 32/175/95/329 | 2/59/125/445 |
| blame_breakout_60_normal | normal | 23/93/19/87 | 5/59/37/121 | 0/23/42/157 |
| blame_breakout_30_small | small | 76/246/44/190 | 50/137/70/299 | 11/43/109/393 |
| blame_breakout_60_small | small | 24/84/10/89 | 16/43/18/130 | 7/16/27/157 |

## Exit tuner and learner state (tier 1)

| version | exit set | exit selected | switches | RW tuned / candidate obs | mean capture by candidate | repeat picks | good features | drops coin/global | picks |
|---|---|---|---:|---|---|---:|---:|---|---:|
| blame_learn_move_normal | normal | normal_g1_t15 | 40 | 40 / {'normal_base': 40, 'normal_g1_t15': 40, 'normal_g2_t2': 40, 'normal_g3_t3_h240': 40} | normal_base:0.0752, normal_g1_t15:0.1358, normal_g2_t2:0.0693, normal_g3_t3_h240:-0.0056 | 1032 | 248 | 93/18 | 1514 |
| blame_learn_move_small | small | small_arm10_trail08 | 23 | 40 / {'small_base': 40, 'small_trail08': 40, 'small_arm10_trail08': 40, 'small_hold180': 40} | small_base:0.1818, small_trail08:0.1425, small_arm10_trail08:0.2426, small_hold180:0.0022 | 1281 | 254 | 103/36 | 1684 |
| blame_breakout_30_normal | normal | normal_g2_t2 | 28 | 40 / {'normal_base': 40, 'normal_g1_t15': 40, 'normal_g2_t2': 40, 'normal_g3_t3_h240': 40} | normal_base:-0.0232, normal_g1_t15:0.0808, normal_g2_t2:0.1465, normal_g3_t3_h240:-0.043 | 336 | 140 | 54/5 | 631 |
| blame_breakout_60_normal | normal | normal_g1_t15 | 15 | 40 / {'normal_base': 40, 'normal_g1_t15': 40, 'normal_g2_t2': 40, 'normal_g3_t3_h240': 40} | normal_base:0.0129, normal_g1_t15:0.1214, normal_g2_t2:0.0787, normal_g3_t3_h240:0.0044 | 80 | 46 | 23/2 | 222 |
| blame_breakout_30_small | small | small_arm10_trail08 | 15 | 40 / {'small_base': 40, 'small_trail08': 40, 'small_arm10_trail08': 40, 'small_hold180': 40} | small_base:0.0878, small_trail08:0.0962, small_arm10_trail08:0.2449, small_hold180:0.1602 | 294 | 136 | 42/8 | 556 |
| blame_breakout_60_small | small | small_arm10_trail08 | 5 | 40 / {'small_base': 40, 'small_trail08': 40, 'small_arm10_trail08': 40, 'small_hold180': 40} | small_base:0.1334, small_trail08:0.1617, small_arm10_trail08:0.2154, small_hold180:0.0773 | 81 | 48 | 24/6 | 207 |

## $100 real-size audit (bot min ticket $100, 99% spend, Kraken min order amounts)

| version | exit set | wins | paths | path WR | trades | unfinished starts | blocked by $100 ticket | min-order failures |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **baseline_normal_v2 (baseline)** | normal | 14 | 14 | 1.0000 | 1850 | 212 | 212 | 0 |
| **baseline_small_v2 (baseline)** | small | 23 | 60290 | 0.0004 | 1258 | 188 | 188 | 0 |
| blame_learn_move_normal | normal | 32 | 32 | 1.0000 | 1361 | 221 | 221 | 0 |
| blame_learn_move_small | small | 12 | 13731 | 0.0009 | 1256 | 194 | 194 | 0 |
| blame_breakout_30_normal | normal | 6 | 6 | 1.0000 | 1356 | 205 | 205 | 0 |
| blame_breakout_60_normal | normal | 0 | 0 | 0.0000 | 554 | 203 | 203 | 0 |
| blame_breakout_30_small | small | 4 | 3539 | 0.0011 | 1034 | 186 | 186 | 0 |
| blame_breakout_60_small | small | 0 | 918 | 0.0000 | 775 | 192 | 192 | 0 |

## All tiers: wins / path WR vs same-exit baseline

| version | exit set | 1k | 10k | 25k | 100k | beats 1k | no collapse other tiers |
|---|---|---:|---:|---:|---:|---|---|
| **baseline_normal_v2 (baseline)** | normal | 748 / 0.2528 | 596 / 0.2008 | 223 / 0.2134 | 0 / 0.0000 | — | — |
| **baseline_small_v2 (baseline)** | small | 1141 / 0.1295 | 529 / 0.1040 | 334 / 0.1462 | 1 / 0.0067 | — | — |
| blame_learn_move_normal | normal | 341 / 0.3979 | 309 / 0.3488 | 151 / 0.4092 | 0 / 0.0000 | no | no |
| blame_learn_move_small | small | 550 / 0.0948 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| blame_breakout_30_normal | normal | 121 / 0.4116 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| blame_breakout_60_normal | normal | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| blame_breakout_30_small | small | 126 / 0.0667 | 126 / 0.0953 | 0 / 0.0000 | 0 / 0.0000 | no | no |
| blame_breakout_60_small | small | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | 0 / 0.0000 | no | no |

## Gap checks

- Merged rows: 8 lines, 8 unique versions, duplicate rows = 0, missing = none.
- Older v1 merged file also cleaned from 16 lines to 10 unique rows; worker merge now replaces same-version rows.
- Look-ahead: features use prior bars only; pick/exit labels are folded only after the 120-min window and exit bar are strictly before the UTC day start; exit candidate outcomes must also be closed before that day; worst marks for positions still open at the cutoff are capped at the unseen end.
- Pick and exit are separated: RW trades never change pick threshold/memory; only pick-wrong tightens; only RR eases and stores features.
- Small buckets: exit tuning needs >=10 RW observations; coin drop needs >=5 pick outcomes; buckets <10 are flagged in the table.
- Cost: per-coin spread cost charged once on exit, same source in both exit sets and labels; no extra 0.52% fee added on top.
- Lockout: pick thresholds are bounded (5 steps coin, 3 steps global) and decay when no new picks/closed trades; good-feature lane can repeat RR features.
- $100: bot min ticket $100 and live Kraken min order amounts are applied; min-order failures and blocked-by-ticket counts are in the $100 table.

**Decision:** no v2 version beat its same-exit all-coin baseline on unseen tier 1 and held the other tiers. Current flow stays active. Recorded in `FAILED_IDEAS.md`.
