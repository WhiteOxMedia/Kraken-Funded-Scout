# Contest ladder search — 2026-12-25

Paper test only. No live setting, config, cache, bot or book was changed.

Data: 43 usable contest coins; 2026-08-13 00:00 -> 2026-12-25 15:05 UTC (193,866 minutes). Cost 0.08% round trip, no commission. Honest 1-minute exits: stop fills min(open, stop line), goal fills max(open, goal line), stop wins a same-minute tie. One position at a time; notional min(tier size, median hourly turnover / 12).

Contest pass: +12% before -3% floor. Double pass: contest pass, then funded account reaches +24% of principal before -3% funded floor; net paycheck is 12% x 80% = 9.6% of principal.

## Search batches

| Batch | Settings | Seed | Starts | With double pass | Max passes | Max funded progress |
|---|---:|---:|---:|---:|---:|---:|
| b | 6011 | 2026122504 | 67 | 0 | 57 | 119.77% |
| c | 3000 | 2026122505 | 67 | 0 | 57 | 118.86% |
| grid | 2520 | 0 | 67 | 4 | 57 | 129.22% |
| probe3 | 1511 | 2026122501 | 67 | 0 | 49 | 109.74% |
| focus2:a | 1802 | 2026122502 | 134 (1k) / 67 | max double 35 (134) / 18 (67) | - | - |

Search batches total: 13042 $100k settings plus 1802 $1k nearby settings; final evaluated pool: 323 unique settings.

## Rankings by tier (67 starts every 2 days)

### $1,000

Settings with at least one double pass in the evaluated pool: **228**; best double-pass count: **18** (cand_248: 36/67 passes; mom>=3.19%/24m; 1h above 5m down 15m down allh sp<=0.5% cd20; goal +3.66%, stop -2.51%, hold 806m, hours all, cd 20m).

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | cand_244 — mom>=2.08%/12m; 1h above 15m down h12-21 sp<=1.0% cd10 | 46/67 | 47.71 | 0 | +4.09% | -2.60% | 720m | 12-21 | 10m |
| 2 | cand_245 — mom>=3.28%/24m; 1h above 15m down allh sp<=0.2% cd90 | 37/67 | 10.15 | 4 | +6.16% | -2.40% | 720m | all | 90m |
| 3 | cand_111 — mom>=1.85%/24m; 1h below 5m down h13-21 sp<=0.06% cd90 | 37/67 | 24.1 | 0 | +7.26% | -2.26% | 1440m | 13-21 | 90m |
| 4 | cand_246 — mom>=2.23%/12m; 1h above 5m down 15m up h18-06 sp<=0.2% cd120 | 36/67 | 19.51 | 0 | +2.72% | -1.93% | 360m | 18-06 | 120m |
| 5 | cand_248 — mom>=3.19%/24m; 1h above 5m down 15m down allh sp<=0.5% cd20 | 36/67 | 24.52 | 18 | +3.66% | -2.51% | 806m | all | 20m |
| 6 | cand_247 — mom>=3.39%/24m; 1h above 4h above 5m down 15m down h16-04 sp<=2.5% cd45 | 36/67 | 49.83 | 0 | +3.64% | -2.41% | 1440m | 16-04 | 45m |
| 7 | cand_249 — mom>=2.89%/24m; 1h above 5m down 15m down h16-04 sp<=2.5% cd30 | 34/67 | 25.69 | 0 | +5.58% | -1.60% | 1127m | 16-04 | 30m |
| 8 | cand_21 — mom>=1.74%/24m; 4h above 15m up h18-06 sp<=0.03% cd360 | 33/67 | 11.07 | 0 | +1.99% | -2.40% | 754m | 18-06 | 360m |
| 9 | cand_13 — mom>=3.72%/24m; 5m down 15m up allh sp<=0.5% cd20 | 32/67 | 9.26 | 9 | +5.70% | -3.16% | 45m | all | 20m |
| 10 | cand_250 — mom>=3.11%/12m; 1h above 4h above 5m down 15m up allh sp<=0.2% cd0 | 32/67 | 31.59 | 0 | +2.34% | -2.23% | 360m | all | 0m |
| 11 | cand_219 — spike>=2.56%/12m,pb>=1.04%; 4h above 5m up 15m up h16-04 sp<=0.5% cd5 | 31/67 | 17.98 | 17 | +1.68% | -1.98% | 120m | 16-04 | 5m |
| 12 | cand_251 — mom>=3.15%/24m; 1h above 5m down 15m down h16-04 sp<=2.5% cd90 | 31/67 | 44.19 | 0 | +3.03% | -2.14% | 480m | 16-04 | 90m |
| 13 | cand_258 — mom>=2.65%/24m; 1h above 5m down 15m down h09-21 sp<=2.5% cd30 | 30/67 | 26.52 | 0 | +3.89% | -1.97% | 806m | 09-21 | 30m |
| 14 | cand_255 — mom>=2.99%/24m; 1h above 4h above 5m down 15m down h16-04 sp<=2.5% cd20 | 30/67 | 28.09 | 0 | +4.92% | -2.22% | 1440m | 16-04 | 20m |
| 15 | cand_256 — mom>=2.62%/12m; 1h above 5m down h07-19 sp<=1.0% cd60 | 30/67 | 33.13 | 0 | +2.59% | -2.12% | 480m | 07-19 | 60m |

Other rows of interest:

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 130 | live_rank1 — mom>=2.60%/24m; 1h above 5m down allh sp<=2.5% cd14 | 18/67 | 3.8 | 5 | +3.02% | -2.67% | 1127m | all | 14m |
| 174 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h09-21 sp<=2.5% cd15 | 16/67 | 2.73 | 6 | +4.53% | -3.10% | 1440m | 09-21 | 15m |
| 21 | cand_254 — mom>=2.69%/24m; 1h above 4h above 5m down 15m down allh sp<=1.0% cd10 | 29/67 | 18.56 | 17 | +3.85% | -2.21% | 1440m | all | 10m |
| 41 | cand_15 — spike>=4.04%/60m,pb>=0.43%; 1h above 4h above 15m up h20-04 sp<=0.06% cd120 | 26/67 | 9.95 | 14 | +2.93% | -1.99% | 240m | 20-04 | 120m |
| 143 | cand_284 — mom>=3.18%/24m; 1h above 4h above 5m down 15m up h07-19 sp<=2.5% cd20 | 18/67 | 9.67 | 14 | +2.56% | -2.95% | 720m | 07-19 | 20m |

### $10,000

Settings with at least one double pass in the evaluated pool: **137**; best double-pass count: **37** (cand_131: 47/67 passes; mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20; goal +10.00%, stop -1.86%, hold 720m, hours 09-21, cd 20m).

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | cand_219 — spike>=2.56%/12m,pb>=1.04%; 4h above 5m up 15m up h16-04 sp<=0.5% cd5 | 63/67 | 44.07 | 4 | +1.68% | -1.98% | 120m | 16-04 | 5m |
| 2 | cand_164 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 50/67 | 18.24 | 5 | +10.00% | -1.06% | 360m | 09-21 | 20m |
| 3 | cand_169 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 50/67 | 19.22 | 7 | +10.00% | -1.46% | 360m | 09-21 | 20m |
| 4 | cand_255 — mom>=2.99%/24m; 1h above 4h above 5m down 15m down h16-04 sp<=2.5% cd20 | 50/67 | 62.86 | 0 | +4.92% | -2.22% | 1440m | 16-04 | 20m |
| 5 | cand_249 — mom>=2.89%/24m; 1h above 5m down 15m down h16-04 sp<=2.5% cd30 | 49/67 | 49.92 | 0 | +5.58% | -1.60% | 1127m | 16-04 | 30m |
| 6 | cand_172 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 48/67 | 17.86 | 0 | +10.00% | -1.46% | 1080m | 09-21 | 20m |
| 7 | cand_173 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 48/67 | 17.86 | 0 | +10.00% | -1.46% | 1440m | 09-21 | 20m |
| 8 | cand_170 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 48/67 | 18.24 | 5 | +10.00% | -1.46% | 480m | 09-21 | 20m |
| 9 | cand_165 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 48/67 | 18.24 | 2 | +10.00% | -1.06% | 480m | 09-21 | 20m |
| 10 | cand_166 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 48/67 | 18.24 | 2 | +10.00% | -1.06% | 720m | 09-21 | 20m |
| 11 | cand_158 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 47/67 | 21.81 | 4 | +9.00% | -1.86% | 720m | 09-21 | 20m |
| 12 | cand_131 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 47/67 | 22.61 | 37 | +10.00% | -1.86% | 720m | 09-21 | 20m |
| 13 | cand_171 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 44/67 | 17.46 | 2 | +10.00% | -1.46% | 720m | 09-21 | 20m |
| 14 | cand_167 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 44/67 | 17.72 | 1 | +10.00% | -1.06% | 1080m | 09-21 | 20m |
| 15 | cand_145 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 44/67 | 20.21 | 6 | +9.00% | -1.86% | 360m | 09-21 | 20m |

Other rows of interest:

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 133 | live_rank1 — mom>=2.60%/24m; 1h above 5m down allh sp<=2.5% cd14 | 23/67 | 8.57 | 0 | +3.02% | -2.67% | 1127m | all | 14m |
| 264 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h09-21 sp<=2.5% cd15 | 11/67 | 5.79 | 0 | +4.53% | -3.10% | 1440m | 09-21 | 15m |
| 25 | cand_175 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 41/67 | 26.59 | 36 | +10.00% | -1.86% | 120m | 09-21 | 20m |
| 52 | cand_11 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 35/67 | 36.59 | 31 | +10.00% | -2.65% | 45m | 09-21 | 20m |
| 35 | cand_143 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 39/67 | 14.79 | 24 | +2.46% | -4.25% | 240m | 18-06 | 10m |
| 41 | cand_149 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 39/67 | 22.61 | 23 | +10.00% | -1.86% | 240m | 09-21 | 20m |

### $25,000

Settings with at least one double pass in the evaluated pool: **125**; best double-pass count: **27** (cand_147: 48/67 passes; mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10; goal +2.14%, stop -4.25%, hold 720m, hours 18-06, cd 10m).

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | cand_219 — spike>=2.56%/12m,pb>=1.04%; 4h above 5m up 15m up h16-04 sp<=0.5% cd5 | 64/67 | 58.38 | 0 | +1.68% | -1.98% | 120m | 16-04 | 5m |
| 2 | cand_236 — spike>=3.92%/12m,pb>=1.09%; 1h above 4h above 5m up h19-07 sp<=2.5% cd15 | 58/67 | 50.83 | 0 | +6.56% | -1.09% | 1080m | 19-07 | 15m |
| 3 | cand_164 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 53/67 | 25.85 | 12 | +10.00% | -1.06% | 360m | 09-21 | 20m |
| 4 | cand_169 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 53/67 | 31.84 | 8 | +10.00% | -1.46% | 360m | 09-21 | 20m |
| 5 | cand_178 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 53/67 | 31.84 | 8 | +11.50% | -1.86% | 360m | 09-21 | 20m |
| 6 | cand_221 — spike>=3.77%/60m,pb>=0.52%; 1h above 4h above 15m up h20-04 sp<=0.2% cd60 | 53/67 | 31.86 | 5 | +4.10% | -1.94% | 360m | 20-04 | 60m |
| 7 | cand_149 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 53/67 | 38.61 | 16 | +10.00% | -1.86% | 240m | 09-21 | 20m |
| 8 | cand_175 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 53/67 | 58.61 | 19 | +10.00% | -1.86% | 120m | 09-21 | 20m |
| 9 | cand_165 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 52/67 | 30.43 | 12 | +10.00% | -1.06% | 480m | 09-21 | 20m |
| 10 | cand_131 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 52/67 | 36.82 | 10 | +10.00% | -1.86% | 720m | 09-21 | 20m |
| 11 | cand_166 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 51/67 | 27.03 | 12 | +10.00% | -1.06% | 720m | 09-21 | 20m |
| 12 | cand_130 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 51/67 | 36.61 | 14 | +10.00% | -1.86% | 480m | 09-21 | 20m |
| 13 | cand_129 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 50/67 | 29.43 | 8 | +10.00% | -1.86% | 360m | 09-21 | 20m |
| 14 | cand_170 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 50/67 | 35.81 | 11 | +10.00% | -1.46% | 480m | 09-21 | 20m |
| 15 | cand_168 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 49/67 | 20.61 | 0 | +10.00% | -1.06% | 1440m | 09-21 | 20m |

Other rows of interest:

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 119 | live_rank1 — mom>=2.60%/24m; 1h above 5m down allh sp<=2.5% cd14 | 27/67 | 32.44 | 0 | +3.02% | -2.67% | 1127m | all | 14m |
| 273 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h09-21 sp<=2.5% cd15 | 9/67 | 8.64 | 0 | +4.53% | -3.10% | 1440m | 09-21 | 15m |
| 20 | cand_147 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 48/67 | 18.01 | 27 | +2.14% | -4.25% | 720m | 18-06 | 10m |
| 31 | cand_143 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 42/67 | 20.0 | 27 | +2.46% | -4.25% | 240m | 18-06 | 10m |
| 21 | cand_146 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 47/67 | 18.16 | 24 | +2.14% | -4.25% | 480m | 18-06 | 10m |
| 26 | cand_70 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 44/67 | 17.88 | 22 | +2.14% | -5.00% | 720m | 18-06 | 10m |

### $100,000

Settings with at least one double pass in the evaluated pool: **4**; best double-pass count: **5** (cand_179: 36/67 passes; mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0; goal +12.00%, stop -4.48%, hold 1440m, hours 13-21, cd 0m).

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | cand_129 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -1.86% | 360m | 09-21 | 20m |
| 2 | cand_130 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -1.86% | 480m | 09-21 | 20m |
| 3 | cand_131 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -1.86% | 720m | 09-21 | 20m |
| 4 | cand_132 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -1.86% | 1080m | 09-21 | 20m |
| 5 | cand_133 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -1.86% | 1440m | 09-21 | 20m |
| 6 | cand_134 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -2.26% | 360m | 09-21 | 20m |
| 7 | cand_135 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -2.26% | 480m | 09-21 | 20m |
| 8 | cand_136 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -2.26% | 720m | 09-21 | 20m |
| 9 | cand_137 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -2.26% | 1440m | 09-21 | 20m |
| 10 | cand_138 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 58.9 | 0 | +10.00% | -2.65% | 1440m | 09-21 | 20m |
| 11 | cand_139 — mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0 | 57/67 | 63.84 | 0 | +7.50% | -3.17% | 480m | 13-21 | 0m |
| 12 | cand_11 — mom>=3.67%/24m; 5m down h09-21 sp<=2.5% cd20 | 57/67 | 63.87 | 0 | +10.00% | -2.65% | 45m | 09-21 | 20m |
| 13 | cand_140 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 57/67 | 65.92 | 0 | +2.14% | -6.00% | 1080m | 18-06 | 10m |
| 14 | cand_141 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 57/67 | 71.88 | 0 | +2.46% | -3.50% | 240m | 18-06 | 10m |
| 15 | cand_142 — mom>=3.10%/24m; 1h above 4h above 15m up h18-06 sp<=2.5% cd10 | 57/67 | 71.88 | 0 | +2.46% | -3.50% | 360m | 18-06 | 10m |

Other rows of interest:

| Rank | Setting | Passes / starts | Median days | Double passes | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 250 | live_rank1 — mom>=2.60%/24m; 1h above 5m down allh sp<=2.5% cd14 | 1/67 | 107.8 | 0 | +3.02% | -2.67% | 1127m | all | 14m |
| 195 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h09-21 sp<=2.5% cd15 | 15/67 | 101.74 | 0 | +4.53% | -3.10% | 1440m | 09-21 | 15m |
| 96 | cand_179 — mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0 | 36/67 | 34.69 | 5 | +12.00% | -4.48% | 1440m | 13-21 | 0m |
| 98 | cand_180 — mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0 | 36/67 | 38.58 | 5 | +11.50% | -4.48% | 1440m | 13-21 | 0m |
| 68 | cand_181 — mom>=1.94%/24m; 4h above 5m up 15m up allh sp<=1.0% cd30 | 48/67 | 39.96 | 4 | +9.47% | -4.36% | 480m | all | 30m |
| 106 | cand_182 — mom>=1.27%/24m; 15m down allh sp<=0.1% cd20 | 34/67 | 30.93 | 3 | +8.11% | -2.91% | 1440m | all | 20m |

## Focus 2 — $1,000 re-check with more starts (134 starts, every 1 day)

The window has 134 complete UTC days, so every-1-day starts give 134 starts (double the 67-start grid).

| Rank | Setting | Passes / 134 | Median days | Double passes | 67-start passes | 67-start doubles | Goal | Stop | Hold | Hours | Cooldown |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | cand_244 — mom>=2.08%/12m; 1h above 15m down h12-21 sp<=1.0% cd10 | 91/134 | 47.71 | 0 | 46/67 | 0 | +4.09% | -2.60% | 720m | 12-21 | 10m |
| 2 | cand_111 — mom>=1.85%/24m; 1h below 5m down h13-21 sp<=0.06% cd90 | 76/134 | 24.84 | 0 | 37/67 | 0 | +7.26% | -2.26% | 1440m | 13-21 | 90m |
| 3 | cand_245 — mom>=3.28%/24m; 1h above 15m down allh sp<=0.2% cd90 | 71/134 | 9.59 | 6 | 37/67 | 4 | +6.16% | -2.40% | 720m | all | 90m |
| 4 | cand_246 — mom>=2.23%/12m; 1h above 5m down 15m up h18-06 sp<=0.2% cd120 | 71/134 | 18.86 | 0 | 36/67 | 0 | +2.72% | -1.93% | 360m | 18-06 | 120m |
| 5 | cand_247 — mom>=3.39%/24m; 1h above 4h above 5m down 15m down h16-04 sp<=2.5% cd45 | 71/134 | 49.71 | 0 | 36/67 | 0 | +3.64% | -2.41% | 1440m | 16-04 | 45m |
| 6 | cand_248 — mom>=3.19%/24m; 1h above 5m down 15m down allh sp<=0.5% cd20 | 70/134 | 25.52 | 35 | 36/67 | 18 | +3.66% | -2.51% | 806m | all | 20m |
| 7 | cand_249 — mom>=2.89%/24m; 1h above 5m down 15m down h16-04 sp<=2.5% cd30 | 67/134 | 24.69 | 0 | 34/67 | 0 | +5.58% | -1.60% | 1127m | 16-04 | 30m |
| 8 | cand_21 — mom>=1.74%/24m; 4h above 15m up h18-06 sp<=0.03% cd360 | 66/134 | 11.16 | 0 | 33/67 | 0 | +1.99% | -2.40% | 754m | 18-06 | 360m |
| 9 | cand_250 — mom>=3.11%/12m; 1h above 4h above 5m down 15m up allh sp<=0.2% cd0 | 66/134 | 31.09 | 0 | 32/67 | 0 | +2.34% | -2.23% | 360m | all | 0m |
| 10 | cand_13 — mom>=3.72%/24m; 5m down 15m up allh sp<=0.5% cd20 | 61/134 | 9.88 | 19 | 32/67 | 9 | +5.70% | -3.16% | 45m | all | 20m |
| 11 | cand_219 — spike>=2.56%/12m,pb>=1.04%; 4h above 5m up 15m up h16-04 sp<=0.5% cd5 | 61/134 | 17.98 | 36 | 31/67 | 17 | +1.68% | -1.98% | 120m | 16-04 | 5m |
| 12 | cand_251 — mom>=3.15%/24m; 1h above 5m down 15m down h16-04 sp<=2.5% cd90 | 61/134 | 44.19 | 0 | 31/67 | 0 | +3.03% | -2.14% | 480m | 16-04 | 90m |
| 13 | cand_252 — mom>=2.40%/24m; 1h above 5m down 15m down h07-19 sp<=2.5% cd30 | 60/134 | 15.75 | 9 | 29/67 | 5 | +4.74% | -1.95% | 1800m | 07-19 | 30m |
| 14 | cand_253 — mom>=3.21%/24m; 1h above 4h above 15m down allh sp<=0.5% cd90 | 59/134 | 16.93 | 3 | 28/67 | 1 | +5.38% | -1.71% | 1440m | all | 90m |
| 15 | cand_254 — mom>=2.69%/24m; 1h above 4h above 5m down 15m down allh sp<=1.0% cd10 | 59/134 | 17.62 | 34 | 29/67 | 17 | +3.85% | -2.21% | 1440m | all | 10m |
| 16 | cand_255 — mom>=2.99%/24m; 1h above 4h above 5m down 15m down h16-04 sp<=2.5% cd20 | 59/134 | 27.78 | 0 | 30/67 | 0 | +4.92% | -2.22% | 1440m | 16-04 | 20m |
| 17 | cand_256 — mom>=2.62%/12m; 1h above 5m down h07-19 sp<=1.0% cd60 | 59/134 | 36.55 | 0 | 30/67 | 0 | +2.59% | -2.12% | 480m | 07-19 | 60m |
| 18 | cand_257 — mom>=1.83%/24m; 1h above 4h above 5m down 15m down h18-06 sp<=1.0% cd90 | 57/134 | 10.4 | 13 | 27/67 | 6 | +4.38% | -2.79% | 480m | 18-06 | 90m |
| 19 | cand_236 — spike>=3.92%/12m,pb>=1.09%; 1h above 4h above 5m up h19-07 sp<=2.5% cd15 | 57/134 | 18.88 | 4 | 29/67 | 2 | +6.56% | -1.09% | 1080m | 19-07 | 15m |
| 20 | cand_258 — mom>=2.65%/24m; 1h above 5m down 15m down h09-21 sp<=2.5% cd30 | 57/134 | 19.56 | 0 | 30/67 | 0 | +3.89% | -1.97% | 806m | 09-21 | 30m |
| 207 | live_rank1 — mom>=2.60%/24m; 1h above 5m down allh sp<=2.5% cd14 | 28/134 | 4.87 | 8 | 18/67 | 5 | +3.02% | -2.67% | 1127m | all | 14m |
| 238 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h09-21 sp<=2.5% cd15 | 25/134 | 3.11 | 10 | 16/67 | 6 | +4.53% | -3.10% | 1440m | 09-21 | 15m |

At 134 starts, the highest double-pass count in the evaluated pool is **36** (cand_219: 61/134 passes, median 17.98d, 36 double passes; spike>=2.56%/12m,pb>=1.04%; 4h above 5m up 15m up h16-04 sp<=0.5% cd5; goal +1.68%, stop -1.98%, hold 120m, hours 16-04, cd 5m). The race leader by passes is cand_244 (91/134, 0 double passes).

- 134-start rank for `live_rank1`: **207** — 28/134 passes, median 4.87d, 8 double passes.
- 67-start rank for `live_rank1`: **130** — 18/67 passes, median 3.8d, 5 double passes.
- 134-start rank for `edge_1334`: **238** — 25/134 passes, median 3.11d, 10 double passes.
- 67-start rank for `edge_1334`: **174** — 16/67 passes, median 2.73d, 6 double passes.

## $100,000 double-pass robustness on the wider 134-start grid

| Setting | 67 passes | 67 doubles | 67 median days | 134 passes | 134 doubles | 134 median days |
|---|---:|---:|---:|---:|---:|---:|
| cand_179 — mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0; goal +12.00%, stop -4.48%, hold 1440m, hours 13-21, cd 0m | 36/67 | 5 | 34.69 | 72/134 | 9 | 34.69 |
| cand_180 — mom>=4.97%/24m; 1h above h13-21 sp<=0.1% cd0; goal +11.50%, stop -4.48%, hold 1440m, hours 13-21, cd 0m | 36/67 | 5 | 38.58 | 72/134 | 9 | 39.08 |
| cand_181 — mom>=1.94%/24m; 4h above 5m up 15m up allh sp<=1.0% cd30; goal +9.47%, stop -4.36%, hold 480m, hours all, cd 30m | 48/67 | 4 | 39.96 | 94/134 | 7 | 38.99 |
| cand_182 — mom>=1.27%/24m; 15m down allh sp<=0.1% cd20; goal +8.11%, stop -2.91%, hold 1440m, hours all, cd 20m | 34/67 | 3 | 30.93 | 65/134 | 5 | 30.93 |

Final evaluated candidate pool: 323 unique settings. Full JSON: `contest_ladder_search_2026_12_25.json`.
