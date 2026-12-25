# Funded-stage tune with contest entry fixed — 2026-12-25

Paper test only. No live setting, config, cache, bot or book was changed.

Data: 43 usable coins; 2026-08-13 00:00 -> 2026-12-25 15:05 UTC. Cost 0.08% round trip, no commission. Honest 1-minute bars: stop fills min(open, stop), goal fills max(open, goal), stop wins a same-minute tie. One position at a time. Funded notional = min(slice x principal, median hourly turnover / 12). Starts: 67 per tier (every 2 days), plus 134-start check (every 1 day).

Contest stage stays fixed. Funded stage uses the same entry signal and static filters, with its own goal, stop, hold, hours, cooldown and slice. Funded floor is fixed at `0.97 * principal`. Policy a: at each +24% of principal funded win, pay 12% of principal gross (9.6% net to player), keep the buffer, and start the next win cycle from the post-paycheck balance. One funded win = one paycheck under policy a.

## Summary

| Tier | Contest rule | Settings tested | Best funded rule | Paychecks / start (67) | Back-to-back accounts (67) | Longest streak | Floor ended (67) | Current floor ended | Best floor ended |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| $1,000 | cand_248 | 14625 | `mom>=3.19%/24m; 1h above 5m down 15m down hall sp<=0.5% cd10; goal +6.75%, stop -2.70%, hold 45m, slice 100%` | 0.612 | 11 | 2 | 6/36 (16.7%) | 17/36 (47.2%) | 16.7% |
| $10,000 | cand_131 | 14425 | `mom>=3.67%/24m; 5m down h07-19 sp<=2.5% cd0; goal +10.40%, stop -1.93%, hold 720m, slice 90%` | 0.731 | 12 | 2 | 4/47 (8.5%) | 9/47 (19.1%) | 8.5% |
| $25,000 | cand_147 | 14455 | `mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd5; goal +2.56%, stop -3.26%, hold 720m, slice 85%` | 0.552 | 9 | 2 | 11/48 (22.9%) | 14/48 (29.2%) | 22.9% |
| $100,000 | cand_181 | 14500 | `mom>=1.94%/24m; 4h above 5m up 15m up hall sp<=1.0% cd0; goal +8.52%, stop -5.99%, hold 720m, slice 45%` | 0.134 | 0 | 1 | 34/48 (70.8%) | 37/48 (77.1%) | 70.8% |
| $100,000 | cand_179 | 14035 | `mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0; goal +7.20%, stop -6.71%, hold 720m, slice 40%` | 0.164 | 0 | 1 | 1/36 (2.8%) | 4/36 (11.1%) | 2.8% |

## Best versus current, per tier

### $1,000 — contest cand_248

`mom>=3.19%/24m; 1h above 5m down 15m down allh sp<=0.5% cd20; goal +3.66%, stop -2.51%, hold 806m, hours all, cd 20m`

| Rule | Goal | Stop | Hold | Hours | Cooldown | Slice | Paychecks / start | Paychecks | Net $ / start | Net $ total | Back-to-back accounts | Longest streak | Floor ended | Median days to first paycheck |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best ranked 67 | +6.75% | -2.70% | 45m | all | 10m | 100% | 0.612 | 41 | $58.75 | $3,936.00 | 11 | 2 | 6/36 (16.7%) | 33.72 |
| Current 67 | +3.66% | -2.51% | 806m | all | 20m | 100% | 0.269 | 18 | $25.79 | $1,728.00 | 0 | 1 | 17/36 (47.2%) | 35.83 |

- 134-start best ranked: 85/134 starts paid (0.634/start), back-to-back accounts 24, longest streak 2, floor ended 9/70 (12.9%), median days to first paycheck 34.72.
- 134-start current: 35/134 starts paid (0.261/start), back-to-back accounts 0, longest streak 1, floor ended 33/70 (47.1%), median days to first paycheck 36.45.

Top 10 funded settings at 67 starts:

| Rank | Goal | Stop | Hold | Hours | CD | Slice | Paychecks / start | Back-to-back accounts | Longest streak | Floor ended | Median days |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | +6.75% | -2.70% | 45m | all | 10m | 100% | 0.612 | 11 | 2 | 6/36 (16.7%) | 33.72 |
| 2 | +7.20% | -3.60% | 45m | all | 0m | 80% | 0.478 | 0 | 1 | 4/36 (11.1%) | 40.80 |
| 3 | +6.75% | -3.60% | 45m | all | 0m | 80% | 0.478 | 0 | 1 | 4/36 (11.1%) | 41.66 |
| 4 | +6.75% | -3.60% | 45m | all | 20m | 80% | 0.478 | 0 | 1 | 4/36 (11.1%) | 41.66 |
| 5 | +7.20% | -3.60% | 45m | all | 0m | 75% | 0.478 | 0 | 1 | 4/36 (11.1%) | 41.67 |
| 6 | +7.80% | -3.60% | 45m | all | 0m | 75% | 0.478 | 0 | 1 | 4/36 (11.1%) | 43.62 |
| 7 | +7.50% | -3.66% | 45m | all | 0m | 80% | 0.478 | 0 | 1 | 4/36 (11.1%) | 43.62 |
| 8 | +7.80% | -3.60% | 45m | all | 0m | 80% | 0.478 | 0 | 1 | 4/36 (11.1%) | 43.62 |
| 9 | +6.75% | -3.60% | 45m | all | 0m | 75% | 0.478 | 0 | 1 | 4/36 (11.1%) | 43.72 |
| 10 | +6.75% | -3.60% | 45m | all | 20m | 75% | 0.478 | 0 | 1 | 4/36 (11.1%) | 43.72 |

Lowest floor-ended rates among settings with at least one paycheck:

| Goal | Stop | Hold | Hours | CD | Slice | Floor ended | Paychecks / start |
|---:|---:|---:|---|---:|---:|---:|---:|
| +9.00% | -1.50% | 120m | 10-16 | 5m | 100% | 0/36 (0.0%) | 0.328 |
| +9.00% | -1.50% | 120m | 10-16 | 5m | 75% | 0/36 (0.0%) | 0.239 |
| +9.00% | -1.50% | 120m | 10-16 | 5m | 80% | 0/36 (0.0%) | 0.239 |
| +9.00% | -1.50% | 120m | 10-16 | 5m | 85% | 0/36 (0.0%) | 0.239 |
| +9.00% | -1.50% | 120m | 10-16 | 5m | 90% | 0/36 (0.0%) | 0.239 |

### $10,000 — contest cand_131

`mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20; goal +10.00%, stop -1.86%, hold 720m, hours 09-21, cd 20m`

| Rule | Goal | Stop | Hold | Hours | Cooldown | Slice | Paychecks / start | Paychecks | Net $ / start | Net $ total | Back-to-back accounts | Longest streak | Floor ended | Median days to first paycheck |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best ranked 67 | +10.40% | -1.93% | 720m | 07-19 | 0m | 90% | 0.731 | 49 | $702.09 | $47,040.00 | 12 | 2 | 4/47 (8.5%) | 62.90 |
| Current 67 | +10.00% | -1.86% | 720m | 09-21 | 20m | 100% | 0.642 | 43 | $616.12 | $41,280.00 | 6 | 2 | 9/47 (19.1%) | 62.90 |

- 134-start best ranked: 103/134 starts paid (0.769/start), back-to-back accounts 27, longest streak 2, floor ended 8/97 (8.2%), median days to first paycheck 63.40.
- 134-start current: 90/134 starts paid (0.672/start), back-to-back accounts 14, longest streak 2, floor ended 19/97 (19.6%), median days to first paycheck 63.40.

Top 10 funded settings at 67 starts:

| Rank | Goal | Stop | Hold | Hours | CD | Slice | Paychecks / start | Back-to-back accounts | Longest streak | Floor ended | Median days |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | +10.40% | -1.93% | 720m | 07-19 | 0m | 90% | 0.731 | 12 | 2 | 4/47 (8.5%) | 62.90 |
| 2 | +10.00% | -1.86% | 360m | 09-21 | 20m | 100% | 0.731 | 12 | 2 | 9/47 (19.1%) | 62.90 |
| 3 | +10.00% | -1.86% | 360m | 07-19 | 20m | 100% | 0.731 | 12 | 2 | 9/47 (19.1%) | 62.90 |
| 4 | +10.40% | -1.93% | 720m | 07-19 | 0m | 100% | 0.731 | 12 | 2 | 9/47 (19.1%) | 62.90 |
| 5 | +10.00% | -1.86% | 720m | 09-21 | 20m | 100% | 0.642 | 6 | 2 | 9/47 (19.1%) | 62.90 |
| 6 | +10.00% | -1.86% | 480m | 09-21 | 20m | 100% | 0.642 | 6 | 2 | 9/47 (19.1%) | 62.90 |
| 7 | +10.40% | -2.04% | 480m | 09-21 | 20m | 100% | 0.642 | 6 | 2 | 9/47 (19.1%) | 62.90 |
| 8 | +8.20% | -1.86% | 360m | 09-21 | 20m | 100% | 0.642 | 6 | 2 | 9/47 (19.1%) | 77.86 |
| 9 | +8.00% | -1.93% | 90m | 09-21 | 20m | 100% | 0.642 | 6 | 2 | 9/47 (19.1%) | 77.86 |
| 10 | +10.40% | -1.93% | 45m | 09-21 | 5m | 90% | 0.642 | 6 | 2 | 4/47 (8.5%) | 77.87 |

Lowest floor-ended rates among settings with at least one paycheck:

| Goal | Stop | Hold | Hours | CD | Slice | Floor ended | Paychecks / start |
|---:|---:|---:|---|---:|---:|---:|---:|
| +10.00% | -2.32% | 120m | 09-21 | 20m | 75% | 0/47 (0.0%) | 0.239 |
| +10.00% | -2.32% | 120m | 09-21 | 20m | 67% | 0/47 (0.0%) | 0.239 |
| +9.60% | -2.23% | 120m | 09-21 | 15m | 75% | 0/47 (0.0%) | 0.239 |
| +9.60% | -2.23% | 120m | 09-21 | 15m | 80% | 0/47 (0.0%) | 0.239 |
| +10.00% | -2.32% | 120m | 09-21 | 20m | 65% | 0/47 (0.0%) | 0.239 |

### $25,000 — contest cand_147

`mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10; goal +2.14%, stop -4.25%, hold 720m, hours 18-06, cd 10m`

| Rule | Goal | Stop | Hold | Hours | Cooldown | Slice | Paychecks / start | Paychecks | Net $ / start | Net $ total | Back-to-back accounts | Longest streak | Floor ended | Median days to first paycheck |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best ranked 67 | +2.56% | -3.26% | 720m | 18-06 | 5m | 85% | 0.552 | 37 | $1,325.37 | $88,800.00 | 9 | 2 | 11/48 (22.9%) | 86.83 |
| Floor cutter 67 | +2.22% | -4.42% | 720m | 18-06 | 0m | 65% | 0.537 | 36 | $1,289.55 | $86,400.00 | 5 | 2 | 2/48 (4.2%) | 87.92 |
| Current 67 | +2.14% | -4.25% | 720m | 18-06 | 10m | 100% | 0.552 | 37 | $1,325.37 | $88,800.00 | 10 | 2 | 14/48 (29.2%) | 85.91 |

- 134-start best ranked: 73/134 starts paid (0.545/start), back-to-back accounts 18, longest streak 2, floor ended 20/94 (21.3%), median days to first paycheck 85.80.
- 134-start floor cutter: 68/134 starts paid (0.507/start), back-to-back accounts 9, longest streak 2, floor ended 4/94 (4.3%), median days to first paycheck 85.93.
- 134-start current: 71/134 starts paid (0.530/start), back-to-back accounts 19, longest streak 2, floor ended 27/94 (28.7%), median days to first paycheck 85.41.

Top 10 funded settings at 67 starts:

| Rank | Goal | Stop | Hold | Hours | CD | Slice | Paychecks / start | Back-to-back accounts | Longest streak | Floor ended | Median days |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | +2.56% | -3.26% | 720m | 18-06 | 5m | 85% | 0.552 | 9 | 2 | 11/48 (22.9%) | 86.83 |
| 2 | +2.22% | -4.42% | 720m | 18-06 | 0m | 65% | 0.537 | 5 | 2 | 2/48 (4.2%) | 87.92 |
| 3 | +2.14% | -4.25% | 720m | 18-06 | 5m | 68% | 0.537 | 5 | 2 | 7/48 (14.6%) | 87.92 |
| 4 | +2.14% | -4.25% | 720m | 18-06 | 5m | 69% | 0.537 | 5 | 2 | 7/48 (14.6%) | 87.92 |
| 5 | +2.35% | -4.25% | 720m | 18-06 | 5m | 68% | 0.522 | 5 | 2 | 9/48 (18.8%) | 91.38 |
| 6 | +2.35% | -4.25% | 720m | 18-06 | 5m | 69% | 0.522 | 5 | 2 | 9/48 (18.8%) | 91.38 |
| 7 | +2.14% | -4.25% | 720m | 18-06 | 5m | 67% | 0.522 | 4 | 2 | 7/48 (14.6%) | 87.92 |
| 8 | +2.14% | -4.25% | 720m | 18-06 | 0m | 68% | 0.522 | 4 | 2 | 7/48 (14.6%) | 87.94 |
| 9 | +2.14% | -4.25% | 720m | 18-06 | 0m | 69% | 0.522 | 4 | 2 | 7/48 (14.6%) | 87.94 |
| 10 | +2.56% | -3.40% | 720m | 18-06 | 0m | 85% | 0.492 | 7 | 2 | 13/48 (27.1%) | 83.36 |

Lowest floor-ended rates among settings with at least one paycheck:

| Goal | Stop | Hold | Hours | CD | Slice | Floor ended | Paychecks / start |
|---:|---:|---:|---|---:|---:|---:|---:|
| +2.14% | -4.25% | 720m | 18-06 | 0m | 45% | 0/48 (0.0%) | 0.254 |
| +2.22% | -4.42% | 720m | 18-06 | 0m | 40% | 0/48 (0.0%) | 0.194 |
| +2.14% | -4.25% | 720m | 18-06 | 0m | 40% | 0/48 (0.0%) | 0.179 |
| +2.14% | -4.25% | 720m | 18-06 | 90m | 50% | 0/48 (0.0%) | 0.104 |
| +2.22% | -4.42% | 720m | 18-06 | 0m | 35% | 0/48 (0.0%) | 0.104 |

### $100,000 — contest cand_181

`mom>=1.94%/24m; 4h above 5m up 15m up allh sp<=1.0% cd30; goal +9.47%, stop -4.36%, hold 480m, hours all, cd 30m`

| Rule | Goal | Stop | Hold | Hours | Cooldown | Slice | Paychecks / start | Paychecks | Net $ / start | Net $ total | Back-to-back accounts | Longest streak | Floor ended | Median days to first paycheck |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best ranked 67 | +8.52% | -5.99% | 720m | all | 0m | 45% | 0.134 | 9 | $1,289.55 | $86,400.00 | 0 | 1 | 34/48 (70.8%) | 101.97 |
| Floor cutter 67 | +14.20% | -3.49% | 480m | all | 120m | 50% | 0.134 | 9 | $1,289.55 | $86,400.00 | 0 | 1 | 4/48 (8.3%) | 104.61 |
| Current 67 | +9.47% | -4.36% | 480m | all | 30m | 100% | 0.060 | 4 | $573.13 | $38,400.00 | 0 | 1 | 37/48 (77.1%) | 106.32 |

- 134-start best ranked: 17/134 starts paid (0.127/start), back-to-back accounts 0, longest streak 1, floor ended 69/94 (73.4%), median days to first paycheck 101.97.
- 134-start floor cutter: 19/134 starts paid (0.142/start), back-to-back accounts 0, longest streak 1, floor ended 5/94 (5.3%), median days to first paycheck 103.61.
- 134-start current: 7/134 starts paid (0.052/start), back-to-back accounts 0, longest streak 1, floor ended 74/94 (78.7%), median days to first paycheck 106.32.

Top 10 funded settings at 67 starts:

| Rank | Goal | Stop | Hold | Hours | CD | Slice | Paychecks / start | Back-to-back accounts | Longest streak | Floor ended | Median days |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | +8.52% | -5.99% | 720m | all | 0m | 45% | 0.134 | 0 | 1 | 34/48 (70.8%) | 101.97 |
| 2 | +14.20% | -3.49% | 480m | all | 120m | 50% | 0.134 | 0 | 1 | 4/48 (8.3%) | 104.61 |
| 3 | +14.20% | -3.49% | 480m | all | 120m | 45% | 0.134 | 0 | 1 | 4/48 (8.3%) | 104.61 |
| 4 | +14.20% | -3.49% | 480m | all | 120m | 67% | 0.119 | 0 | 1 | 5/48 (10.4%) | 102.61 |
| 5 | +14.20% | -3.49% | 480m | all | 120m | 55% | 0.119 | 0 | 1 | 5/48 (10.4%) | 102.61 |
| 6 | +14.20% | -3.49% | 480m | all | 120m | 60% | 0.119 | 0 | 1 | 5/48 (10.4%) | 102.61 |
| 7 | +14.20% | -3.49% | 480m | all | 120m | 65% | 0.119 | 0 | 1 | 5/48 (10.4%) | 102.61 |
| 8 | +9.09% | -5.99% | 720m | all | 90m | 45% | 0.104 | 0 | 1 | 3/48 (6.2%) | 104.47 |
| 9 | +14.20% | -3.49% | 480m | all | 120m | 40% | 0.104 | 0 | 1 | 4/48 (8.3%) | 106.61 |
| 10 | +14.20% | -3.49% | 480m | all | 60m | 40% | 0.104 | 0 | 1 | 6/48 (12.5%) | 106.61 |

Lowest floor-ended rates among settings with at least one paycheck:

| Goal | Stop | Hold | Hours | CD | Slice | Floor ended | Paychecks / start |
|---:|---:|---:|---|---:|---:|---:|---:|
| +7.27% | -3.49% | 720m | 09-13 | 0m | 50% | 0/48 (0.0%) | 0.075 |
| +7.27% | -3.49% | 720m | 09-13 | 0m | 67% | 0/48 (0.0%) | 0.075 |
| +7.27% | -3.49% | 720m | 09-13 | 0m | 75% | 0/48 (0.0%) | 0.075 |
| +7.27% | -3.49% | 720m | 09-13 | 0m | 100% | 0/48 (0.0%) | 0.075 |
| +7.27% | -3.49% | 720m | 09-13 | 0m | 45% | 0/48 (0.0%) | 0.075 |

### $100,000 — contest cand_179

`mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0; goal +12.00%, stop -4.48%, hold 1440m, hours 13-21, cd 0m`

| Rule | Goal | Stop | Hold | Hours | Cooldown | Slice | Paychecks / start | Paychecks | Net $ / start | Net $ total | Back-to-back accounts | Longest streak | Floor ended | Median days to first paycheck |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best ranked 67 | +7.20% | -6.71% | 720m | 13-21 | 0m | 40% | 0.164 | 11 | $1,576.12 | $105,600.00 | 0 | 1 | 1/36 (2.8%) | 121.91 |
| Current 67 | +12.00% | -4.48% | 1440m | 13-21 | 0m | 100% | 0.075 | 5 | $716.42 | $48,000.00 | 0 | 1 | 4/36 (11.1%) | 127.93 |

- 134-start best ranked: 22/134 starts paid (0.164/start), back-to-back accounts 0, longest streak 1, floor ended 2/72 (2.8%), median days to first paycheck 121.41.
- 134-start current: 9/134 starts paid (0.067/start), back-to-back accounts 0, longest streak 1, floor ended 8/72 (11.1%), median days to first paycheck 127.93.

Top 10 funded settings at 67 starts:

| Rank | Goal | Stop | Hold | Hours | CD | Slice | Paychecks / start | Back-to-back accounts | Longest streak | Floor ended | Median days |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | +7.20% | -6.71% | 720m | 13-21 | 0m | 40% | 0.164 | 0 | 1 | 1/36 (2.8%) | 121.91 |
| 2 | +9.60% | -4.92% | 1440m | 13-21 | 30m | 50% | 0.164 | 0 | 1 | 4/36 (11.1%) | 121.91 |
| 3 | +9.60% | -4.92% | 1440m | 13-21 | 30m | 45% | 0.164 | 0 | 1 | 4/36 (11.1%) | 121.91 |
| 4 | +9.60% | -4.92% | 1440m | 13-21 | 30m | 55% | 0.164 | 0 | 1 | 4/36 (11.1%) | 121.91 |
| 5 | +9.98% | -4.92% | 1080m | 13-21 | 30m | 50% | 0.164 | 0 | 1 | 6/36 (16.7%) | 121.92 |
| 6 | +9.98% | -4.92% | 1080m | 13-21 | 30m | 45% | 0.164 | 0 | 1 | 6/36 (16.7%) | 121.92 |
| 7 | +9.98% | -4.92% | 1080m | 13-21 | 30m | 55% | 0.164 | 0 | 1 | 6/36 (16.7%) | 121.92 |
| 8 | +12.48% | -4.03% | 1440m | 14-20 | 45m | 50% | 0.075 | 0 | 1 | 1/36 (2.8%) | 127.86 |
| 9 | +12.48% | -4.03% | 1440m | 14-20 | 45m | 67% | 0.075 | 0 | 1 | 1/36 (2.8%) | 127.86 |
| 10 | +12.48% | -3.20% | 1440m | 13-21 | 60m | 50% | 0.075 | 0 | 1 | 1/36 (2.8%) | 127.86 |

Lowest floor-ended rates among settings with at least one paycheck:

| Goal | Stop | Hold | Hours | CD | Slice | Floor ended | Paychecks / start |
|---:|---:|---:|---|---:|---:|---:|---:|
| +7.20% | -6.71% | 720m | 13-21 | 0m | 50% | 1/36 (2.8%) | 0.164 |
| +7.20% | -6.71% | 720m | 13-21 | 0m | 67% | 1/36 (2.8%) | 0.164 |
| +7.20% | -6.71% | 720m | 13-21 | 0m | 75% | 1/36 (2.8%) | 0.164 |
| +7.20% | -6.71% | 720m | 13-21 | 0m | 100% | 1/36 (2.8%) | 0.164 |
| +7.20% | -6.71% | 720m | 13-21 | 0m | 40% | 1/36 (2.8%) | 0.164 |

## Contract sizes for bigger stops

To keep a single stop at or under 3% of principal, funded notional must be at most `3% * principal / (stop + 0.08% round-trip cost)`. This ignores gap risk below the stop line; the honest engine fills `min(open, stop)` and can lose more on a gap.

Reference for a -4% stop: max safe slice = 73.5% with the 0.08% round-trip cost (or 75% before cost). Max notional: $1,000 tier $735 ($750 before cost); $10,000 tier $7,352 ($7,500); $25,000 tier $18,382 ($18,750); $100,000 tier $73,529 ($75,000).

| Tier | Rule | Principal | Stop | Max safe slice | Max safe notional | Chosen slice | Chosen max notional | Worst observed one-trade loss at chosen slice |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| $1,000 | Best ranked | $1,000 | -2.70% | 107.9% | $1,079 | 100% | $1,000 | 2.78% |
| $10,000 | Best ranked | $10,000 | -1.93% | 149.1% | $14,910 | 90% | $9,000 | 1.81% |
| $25,000 | Best ranked | $25,000 | -3.26% | 89.7% | $22,428 | 85% | $21,250 | 2.84% |
| $25,000 | Floor cutter | $25,000 | -4.42% | 66.7% | $16,666 | 65% | $16,250 | 2.96% |
| $100,000 | Best ranked | $100,000 | -5.99% | 49.4% | $49,398 | 45% | $45,000 | 2.55% |
| $100,000 | Floor cutter | $100,000 | -3.49% | 84.1% | $84,127 | 50% | $50,000 | 1.78% |
| $100,000 | Best ranked | $100,000 | -6.71% | 44.2% | $44,150 | 40% | $40,000 | 2.14% |

## Notes

- Ranking: paychecks per start, then number of funded accounts with a streak of two or more wins, then median days to first paycheck; lower floor-ended rate breaks exact ties, then longest streak and streak pairs. Only settings whose single stop plus round-trip cost is at most 3% of principal are eligible for the best pick; all tested settings are kept in the JSON with a `stop_risk_safe` flag.
- Floor cutter = lowest floor-ended rate among safe settings with at least 90% of the best-ranked paychecks. It is shown separately so the floor rate is treated as a first-class number.
- The current baseline is the contest exit/hours/cooldown with 100% slice, matching the previous calibration. Its per-trade stop risk is shown in its row; where it exceeds 3%, the current baseline itself can break the floor in one trade.
- Worst observed one-trade loss uses the honest stop fill min(open, stop); a gap below the stop can lose more than the nominal stop.
- Full settings list and top ranks are in the JSON. All tested settings were run on 67 starts; the best, current and top settings were run on 134 starts.

