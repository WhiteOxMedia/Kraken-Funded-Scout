# Hot-coin filter test — unseen back tape

Written 2026-12-15T20:56:13.000246+00:00

- Window: back tape 2026-01-01..2026-08-12, 224 start days, days 92-122 not read.
- Rule: same exits, stops, costs and tiers as the active all-coin flow; only coin pushes filtered.
- Hot coin uses data known at the push bar only: closes up to bar t-1; win record uses trades closed at or before t-1.
- Contest rule: reach +12% before the balance touches -3%; days counted to +12%.

## Tier 1 ($1,000) unseen result vs all-coin baseline

| version | wins | paths | path WR | days best | days median | days mean | trade WR | kept entries | vs baseline |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **baseline_all** | 748 | 2960 | 0.2527 | 0.52 | 11.15 | 12.14 | 0.7074 | 8220/8220 | — |
| move_15_pos | 652 | 1983 | 0.3288 | 1.21 | 3.77 | 9.14 | 0.7157 | 6235/8220 | no |
| move_120_pos | 637 | 1792 | 0.3555 | 1.32 | 12.01 | 13.78 | 0.7270 | 6687/8220 | no |
| winrec_last10_50 | 632 | 2696 | 0.2344 | 1.75 | 10.60 | 10.30 | 0.7134 | 6056/8220 | no |
| move_60_pos | 627 | 2367 | 0.2649 | 1.32 | 14.04 | 14.37 | 0.7198 | 7334/8220 | no |
| top3_move_60 | 625 | 2690 | 0.2323 | 1.32 | 12.89 | 13.10 | 0.7003 | 5230/8220 | no |
| move_5_pos | 624 | 2069 | 0.3016 | 1.77 | 10.60 | 11.97 | 0.7124 | 5728/8220 | no |
| winrec_last5_50 | 605 | 1718 | 0.3522 | 0.82 | 15.30 | 15.72 | 0.7286 | 5025/8220 | no |
| winrec_30d_50 | 591 | 2468 | 0.2395 | 1.02 | 12.04 | 11.92 | 0.6988 | 7307/8220 | no |
| top3_move_30 | 577 | 2309 | 0.2499 | 1.32 | 14.06 | 15.59 | 0.7012 | 5138/8220 | no |
| winrec_last10_60 | 549 | 1897 | 0.2894 | 1.04 | 10.49 | 13.28 | 0.7121 | 4718/8220 | no |
| winrec_last3_50 | 544 | 1911 | 0.2847 | 1.05 | 13.36 | 12.43 | 0.7039 | 4832/8220 | no |
| winrec_14d_50 | 504 | 1853 | 0.2720 | 1.80 | 10.61 | 12.31 | 0.7164 | 6760/8220 | no |
| winrec_7d_50 | 494 | 1881 | 0.2626 | 0.53 | 6.37 | 11.18 | 0.7108 | 6537/8220 | no |
| move_30_pos | 482 | 2105 | 0.2290 | 0.92 | 8.21 | 12.51 | 0.7082 | 7270/8220 | no |
| move_240_pos | 468 | 2172 | 0.2155 | 1.32 | 7.08 | 12.11 | 0.6969 | 6180/8220 | no |
| winrec_last20_50 | 392 | 1835 | 0.2136 | 1.32 | 7.58 | 8.32 | 0.7117 | 6387/8220 | no |
| top5_move_30 | 373 | 2308 | 0.1616 | 1.32 | 12.03 | 14.06 | 0.6970 | 6010/8220 | no |
| spike_5m_1pct | 41 | 333 | 0.1231 | 49.98 | 53.50 | 60.84 | 0.6769 | 728/8220 | no |
| spike_1m_1pct | 3 | 239 | 0.0126 | 123.84 | 124.84 | 124.84 | 0.5926 | 77/8220 | no |
| spike_3m_1pct | 0 | 641 | 0.0000 | n/a | n/a | n/a | 0.5655 | 381/8220 | no |
| spike_5m_2pct | 0 | 248 | 0.0000 | n/a | n/a | n/a | 0.5673 | 113/8220 | no |
| spike_10m_2pct | 0 | 294 | 0.0000 | n/a | n/a | n/a | 0.5340 | 298/8220 | no |
| spike_15m_3pct | 0 | 449 | 0.0000 | n/a | n/a | n/a | 0.5790 | 149/8220 | no |

## Other tiers vs baseline

| version | 10k wins (base) | 25k wins (base) | 100k wins (base) | beats 1k | beats all 3 other tiers |
|---|---:|---:|---:|---|---|
| move_15_pos | 444 (597) | 124 (223) | 0 (0) | no | no |
| move_120_pos | 485 (597) | 318 (223) | 0 (0) | no | no |
| winrec_last10_50 | 425 (597) | 141 (223) | 0 (0) | no | no |
| move_60_pos | 612 (597) | 200 (223) | 0 (0) | no | no |
| top3_move_60 | 473 (597) | 201 (223) | 0 (0) | no | no |
| move_5_pos | 653 (597) | 214 (223) | 0 (0) | no | no |
| winrec_last5_50 | 594 (597) | 246 (223) | 0 (0) | no | no |
| winrec_30d_50 | 463 (597) | 180 (223) | 0 (0) | no | no |
| top3_move_30 | 542 (597) | 209 (223) | 0 (0) | no | no |
| winrec_last10_60 | 663 (597) | 236 (223) | 0 (0) | no | no |
| winrec_last3_50 | 579 (597) | 88 (223) | 0 (0) | no | no |
| winrec_14d_50 | 413 (597) | 195 (223) | 22 (0) | no | no |
| winrec_7d_50 | 437 (597) | 142 (223) | 0 (0) | no | no |
| move_30_pos | 599 (597) | 282 (223) | 0 (0) | no | no |
| move_240_pos | 558 (597) | 151 (223) | 0 (0) | no | no |
| winrec_last20_50 | 450 (597) | 152 (223) | 18 (0) | no | no |
| top5_move_30 | 406 (597) | 137 (223) | 0 (0) | no | no |
| spike_5m_1pct | 97 (597) | 0 (223) | 0 (0) | no | no |
| spike_1m_1pct | 0 (597) | 0 (223) | 0 (0) | no | no |
| spike_3m_1pct | 0 (597) | 0 (223) | 0 (0) | no | no |
| spike_5m_2pct | 0 (597) | 0 (223) | 0 (0) | no | no |
| spike_10m_2pct | 0 (597) | 0 (223) | 0 (0) | no | no |
| spike_15m_3pct | 0 (597) | 0 (223) | 0 (0) | no | no |

**Decision:** no hot-coin version beat the all-coin baseline on unseen days in tier 1 and the other tiers. The current flow stays active. Recorded in `FAILED_IDEAS.md`.
