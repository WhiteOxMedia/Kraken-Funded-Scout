# 54-coin contest data and first per-tier test — 2026-12-25

Paper test only. Read-only on live Scout cache, config, racer config and books. No live rule changed.

## Part 1 — 54 contest coins: 1-minute bars

Test window: 2026-08-13 00:00 UTC -> 2026-12-25 14:58 UTC (193,859 minutes, 134.62 days). Bars are real-print 1m bars rebuilt from Kraken Trades (whole-year tape for 13 coins, today's contest backfill DB for 41 coins, live cache newest tail volume>0). Quiet minutes are flat-filled at the prior close and cannot trigger an exit.

Usable rule: >= 30% real-bar coverage, <= 1% zero-bar clock hours, longest real-bar gap <= 180 minutes.

**43 of 54 usable; 11 thin/no.**

| Coin | Bars | First date | Last date | Coverage % | Zero-bar hrs | Longest gap m | Usable |
|---|---:|---|---|---:|---:|---:|---|
| BTCUSD | 193,390 | 2026-08-13 | 2026-12-25 | 99.8 | 0 | 51 | yes |
| ETHUSD | 192,986 | 2026-08-13 | 2026-12-25 | 99.5 | 0 | 51 | yes |
| LINKUSD | 155,524 | 2026-08-13 | 2026-12-25 | 80.2 | 0 | 51 | yes |
| BCHUSD | 92,805 | 2026-08-13 | 2026-12-25 | 47.9 | 1 | 105 | yes |
| XDGUSD | 167,596 | 2026-08-13 | 2026-12-25 | 86.5 | 0 | 51 | yes |
| ARBUSD | 99,936 | 2026-08-13 | 2026-12-25 | 51.5 | 3 | 95 | yes |
| AAVEUSD | 118,254 | 2026-08-13 | 2026-12-25 | 61.0 | 0 | 53 | yes |
| AVAXUSD | 132,374 | 2026-08-13 | 2026-12-25 | 68.3 | 0 | 52 | yes |
| BNBUSD | 141,729 | 2026-08-13 | 2026-12-25 | 73.1 | 0 | 51 | yes |
| CRVUSD | 93,479 | 2026-08-13 | 2026-12-25 | 48.2 | 0 | 61 | yes |
| DOTUSD | 173,403 | 2026-08-13 | 2026-12-25 | 89.5 | 0 | 52 | yes |
| FILUSD | 75,905 | 2026-08-13 | 2026-12-25 | 39.1 | 3 | 113 | yes |
| GRASSUSD | 42,222 | 2026-08-13 | 2026-12-25 | 21.8 | 73 | 246 | no |
| ADAUSD | 159,263 | 2026-08-13 | 2026-12-25 | 82.2 | 0 | 51 | yes |
| HBARUSD | 146,660 | 2026-08-13 | 2026-12-25 | 75.7 | 0 | 51 | yes |
| INJUSD | 122,859 | 2026-08-13 | 2026-12-25 | 63.4 | 0 | 54 | yes |
| KAITOUSD | 18,803 | 2026-08-13 | 2026-12-25 | 9.7 | 369 | 600 | no |
| LDOUSD | 42,946 | 2026-08-13 | 2026-12-25 | 22.1 | 33 | 182 | no |
| LTCUSD | 189,137 | 2026-08-13 | 2026-12-25 | 97.6 | 0 | 51 | yes |
| MOODENGUSD | 35,524 | 2026-08-13 | 2026-12-25 | 18.3 | 112 | 322 | no |
| NEARUSD | 165,413 | 2026-08-13 | 2026-12-25 | 85.3 | 0 | 51 | yes |
| PNUTUSD | 23,213 | 2026-08-13 | 2026-12-25 | 12.0 | 241 | 481 | no |
| SOLUSD | 193,258 | 2026-08-13 | 2026-12-25 | 99.7 | 0 | 51 | yes |
| SUSD | 35,539 | 2026-08-13 | 2026-12-25 | 18.3 | 45 | 263 | no |
| TRUMPUSD | 114,581 | 2026-08-13 | 2026-12-25 | 59.1 | 1 | 84 | yes |
| UNIUSD | 141,950 | 2026-08-13 | 2026-12-25 | 73.2 | 0 | 52 | yes |
| WLDUSD | 110,329 | 2026-08-13 | 2026-12-25 | 56.9 | 0 | 51 | yes |
| XRPUSD | 192,744 | 2026-08-13 | 2026-12-25 | 99.4 | 0 | 51 | yes |
| ALGOUSD | 120,755 | 2026-08-13 | 2026-12-25 | 62.3 | 0 | 52 | yes |
| APTUSD | 68,326 | 2026-08-13 | 2026-12-25 | 35.2 | 4 | 115 | yes |
| ATOMUSD | 99,133 | 2026-08-13 | 2026-12-25 | 51.1 | 0 | 51 | yes |
| ETCUSD | 34,145 | 2026-08-13 | 2026-12-25 | 17.6 | 33 | 196 | no |
| JTOUSD | 65,053 | 2026-08-13 | 2026-12-25 | 33.6 | 6 | 126 | yes |
| JUPUSD | 82,106 | 2026-08-13 | 2026-12-25 | 42.4 | 0 | 112 | yes |
| ONDOUSD | 135,018 | 2026-08-13 | 2026-12-25 | 69.7 | 0 | 51 | yes |
| OPUSD | 65,911 | 2026-08-13 | 2026-12-25 | 34.0 | 17 | 259 | no |
| POLUSD | 95,265 | 2026-08-13 | 2026-12-25 | 49.1 | 0 | 53 | yes |
| POPCATUSD | 32,788 | 2026-08-13 | 2026-12-25 | 16.9 | 66 | 238 | no |
| RENDERUSD | 98,132 | 2026-08-13 | 2026-12-25 | 50.6 | 0 | 56 | yes |
| STXUSD | 70,349 | 2026-08-13 | 2026-12-25 | 36.3 | 15 | 167 | yes |
| SUIUSD | 155,180 | 2026-08-13 | 2026-12-25 | 80.0 | 0 | 51 | yes |
| TAOUSD | 153,161 | 2026-08-13 | 2026-12-25 | 79.0 | 0 | 51 | yes |
| TIAUSD | 115,164 | 2026-08-13 | 2026-12-25 | 59.4 | 0 | 72 | yes |
| TRXUSD | 155,729 | 2026-08-13 | 2026-12-25 | 80.3 | 0 | 54 | yes |
| WIFUSD | 76,484 | 2026-08-13 | 2026-12-25 | 39.5 | 1 | 101 | yes |
| AIXBTUSD | 4,377 | 2026-08-13 | 2026-12-25 | 2.3 | 1313 | 891 | no |
| ASTERUSD | 54,711 | 2026-08-13 | 2026-12-25 | 28.2 | 20 | 265 | no |
| FARTCOINUSD | 87,159 | 2026-08-13 | 2026-12-25 | 45.0 | 2 | 80 | yes |
| HYPEUSD | 177,852 | 2026-08-13 | 2026-12-25 | 91.7 | 0 | 51 | yes |
| PENGUUSD | 113,169 | 2026-08-13 | 2026-12-25 | 58.4 | 0 | 51 | yes |
| PUMPUSD | 117,021 | 2026-08-13 | 2026-12-25 | 60.4 | 0 | 52 | yes |
| VIRTUALUSD | 63,667 | 2026-08-13 | 2026-12-25 | 32.8 | 5 | 128 | yes |
| XPLUSD | 94,330 | 2026-08-13 | 2026-12-25 | 48.7 | 4 | 96 | yes |
| ZECUSD | 179,523 | 2026-08-13 | 2026-12-25 | 92.6 | 0 | 51 | yes |

Unusable coins and why:
- GRASSUSD: 42,222 real bars (21.8% coverage), 73 zero-bar hours, longest gap 246m.
- KAITOUSD: 18,803 real bars (9.7% coverage), 369 zero-bar hours, longest gap 600m.
- LDOUSD: 42,946 real bars (22.1% coverage), 33 zero-bar hours, longest gap 182m.
- MOODENGUSD: 35,524 real bars (18.3% coverage), 112 zero-bar hours, longest gap 322m.
- PNUTUSD: 23,213 real bars (12.0% coverage), 241 zero-bar hours, longest gap 481m.
- SUSD: 35,539 real bars (18.3% coverage), 45 zero-bar hours, longest gap 263m.
- ETCUSD: 34,145 real bars (17.6% coverage), 33 zero-bar hours, longest gap 196m.
- OPUSD: 65,911 real bars (34.0% coverage), 17 zero-bar hours, longest gap 259m.
- POPCATUSD: 32,788 real bars (16.9% coverage), 66 zero-bar hours, longest gap 238m.
- AIXBTUSD: 4,377 real bars (2.3% coverage), 1313 zero-bar hours, longest gap 891m.
- ASTERUSD: 54,711 real bars (28.2% coverage), 20 zero-bar hours, longest gap 265m.

## Merge check of the 2026-12-23 shards

- `merge_new_coins_shards_2026_12_23.py --check` was run; exit 1 (not ready), so no merge was done.
- Rainforest shard: `pairs done 29/189` (not ready).
- Rocky DB missing: `sandbox_new_coins_2026_12_23_rocky.db`; 171 pairs missing.
- Rambo DB missing: `sandbox_new_coins_2026_12_23_rambo.db`; 178 pairs missing.
- Source DBs kept. The contest backfill DB is separate and did not touch live cache or source shards.

## Part 2 — existing settings at four tiers (usable coins only)

- Coins tested: 43 usable; left out: GRASSUSD, KAITOUSD, LDOUSD, MOODENGUSD, PNUTUSD, SUSD, ETCUSD, OPUSD, POPCATUSD, AIXBTUSD, ASTERUSD.
- Contest starts every 2 days from day 0: 67 starts per tier per setting.
- Cost 0.08% round trip (4 bps each side), no commission. Honest 1m fills; stop fills min(open, stop line), goal max(open, goal line), stop wins same-minute tie.
- Contest: pass +12% before -3% floor; no time limit. Days is speed score only.
- Position: one position at a time; fixed notional = min(tier size, measured 5-minute depth = median hourly turnover / 12).
- Back-to-back double pass: contest pass then funded account reaches its +24% payout target ($1.24P) before -3% floor ($0.97P); net paycheck = 12% x 80% = 9.6% of principal.

### $1,000 — ranked by passes, median days to pass, double passes

| Rank | Setting | Passes / starts | Pass rate | Median days | Double passes | Median days to double | Net paycheck | Covers next fee | Mean net/trade |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | neigh_2638 — mom>=2.02%/24m; 1h above 5m down h9-21 sp<=2.5% cd24; g+4.28% s-2.68% h806 | 18/67 | 26.9% | 2.58 | 2 | 15.42 | $96.00 | yes | +0.008% |
| 2 | live_rank1 — mom>=2.60%/24m; 1h above 5m down sp<=2.5% cd14; g+3.02% s-2.67% h1127 | 18/67 | 26.9% | 3.80 | 5 | 8.60 | $96.00 | yes | +0.202% |
| 3 | neigh_5697 — mom>=2.71%/24m; 1h above 5m down sp<=2.5% cd42; g+3.07% s-2.63% h754 | 17/67 | 25.4% | 4.90 | 3 | 10.60 | $96.00 | yes | +0.170% |
| 4 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h9-21 sp<=2.5% cd15; g+4.53% s-3.10% h1440 | 16/67 | 23.9% | 2.73 | 6 | 10.44 | $96.00 | yes | +0.252% |
| 5 | edge_3367 — mom>=1.88%/60m; 1h above 5m down 15m down h16-4 sp<=0.03% cd30; g+6.32% s-2.78% h90 | 16/67 | 23.9% | 13.45 | 0 | - | $96.00 | yes | +0.041% |
| 6 | edge_1930 — spike>=1.39%/24m,pb>=1.06%; 1h above 4h above h13-21 sp<=0.2% cd30; g+2.02% s-0.47% h90 | 14/67 | 20.9% | 13.64 | 0 | - | $96.00 | yes | -0.026% |
| 7 | neigh_3810 — mom>=2.48%/24m; 1h above 5m down sp<=2.5% cd56; g+3.36% s-2.70% h1301 | 13/67 | 19.4% | 2.90 | 1 | 16.53 | $96.00 | yes | +0.119% |
| 8 | edge_868 — spike>=5.08%/120m,pb>=0.53%; 1h above 4h above 15m down h7-19 sp<=2.5% cd15; g+4.22% s-0.51% h45 | 11/67 | 16.4% | 6.60 | 0 | - | $96.00 | yes | -0.002% |
| 9 | neigh_2357 — mom>=2.61%/24m; 1h above 5m down sp<=2.5% cd37; g+5.45% s-2.18% h1010 | 10/67 | 14.9% | 1.74 | 2 | 7.61 | $96.00 | yes | +0.134% |
| 10 | edge_4854 — mom>=0.84%/12m; 1h above 5m down 15m up h18-6 sp<=0.06% cd120; g+3.56% s-0.77% h1440 | 9/67 | 13.4% | 4.36 | 0 | - | $96.00 | yes | -0.010% |
| 11 | edge_6772 — spike>=1.85%/12m,pb>=0.30%; 4h above 5m up 15m up h13-21 sp<=0.5% cd60; g+1.52% s-3.32% h180 | 5/67 | 7.5% | 4.59 | 0 | - | $96.00 | yes | -0.184% |

### $10,000 — ranked by passes, median days to pass, double passes

| Rank | Setting | Passes / starts | Pass rate | Median days | Double passes | Median days to double | Net paycheck | Covers next fee | Mean net/trade |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | live_rank1 — mom>=2.60%/24m; 1h above 5m down sp<=2.5% cd14; g+3.02% s-2.67% h1127 | 23/67 | 34.3% | 8.57 | 0 | - | $960.00 | yes | +0.202% |
| 2 | edge_868 — spike>=5.08%/120m,pb>=0.53%; 1h above 4h above 15m down h7-19 sp<=2.5% cd15; g+4.22% s-0.51% h45 | 22/67 | 32.8% | 46.62 | 0 | - | $960.00 | yes | -0.002% |
| 3 | edge_1930 — spike>=1.39%/24m,pb>=1.06%; 1h above 4h above h13-21 sp<=0.2% cd30; g+2.02% s-0.47% h90 | 21/67 | 31.3% | 25.64 | 0 | - | $960.00 | yes | -0.026% |
| 4 | neigh_5697 — mom>=2.71%/24m; 1h above 5m down sp<=2.5% cd42; g+3.07% s-2.63% h754 | 19/67 | 28.4% | 10.57 | 0 | - | $960.00 | yes | +0.170% |
| 5 | neigh_3810 — mom>=2.48%/24m; 1h above 5m down sp<=2.5% cd56; g+3.36% s-2.70% h1301 | 16/67 | 23.9% | 9.79 | 1 | 76.64 | $960.00 | yes | +0.119% |
| 6 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h9-21 sp<=2.5% cd15; g+4.53% s-3.10% h1440 | 11/67 | 16.4% | 5.79 | 0 | - | $960.00 | yes | +0.252% |
| 7 | edge_6772 — spike>=1.85%/12m,pb>=0.30%; 4h above 5m up 15m up h13-21 sp<=0.5% cd60; g+1.52% s-3.32% h180 | 8/67 | 11.9% | 13.59 | 0 | - | $960.00 | yes | -0.184% |
| 8 | edge_4854 — mom>=0.84%/12m; 1h above 5m down 15m up h18-6 sp<=0.06% cd120; g+3.56% s-0.77% h1440 | 6/67 | 9.0% | 6.51 | 0 | - | $960.00 | yes | -0.010% |
| 9 | neigh_2357 — mom>=2.61%/24m; 1h above 5m down sp<=2.5% cd37; g+5.45% s-2.18% h1010 | 6/67 | 9.0% | 9.61 | 0 | - | $960.00 | yes | +0.134% |
| 10 | neigh_2638 — mom>=2.02%/24m; 1h above 5m down h9-21 sp<=2.5% cd24; g+4.28% s-2.68% h806 | 5/67 | 7.5% | 8.62 | 0 | - | $960.00 | yes | +0.008% |
| 11 | edge_3367 — mom>=1.88%/60m; 1h above 5m down 15m down h16-4 sp<=0.03% cd30; g+6.32% s-2.78% h90 | 0/67 | 0.0% | - | 0 | - | $960.00 | yes | +0.041% |

### $25,000 — ranked by passes, median days to pass, double passes

| Rank | Setting | Passes / starts | Pass rate | Median days | Double passes | Median days to double | Net paycheck | Covers next fee | Mean net/trade |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | live_rank1 — mom>=2.60%/24m; 1h above 5m down sp<=2.5% cd14; g+3.02% s-2.67% h1127 | 27/67 | 40.3% | 32.44 | 0 | - | $2,400.00 | yes | +0.202% |
| 2 | edge_1930 — spike>=1.39%/24m,pb>=1.06%; 1h above 4h above h13-21 sp<=0.2% cd30; g+2.02% s-0.47% h90 | 25/67 | 37.3% | 37.61 | 0 | - | $2,400.00 | yes | -0.026% |
| 3 | neigh_3810 — mom>=2.48%/24m; 1h above 5m down sp<=2.5% cd56; g+3.36% s-2.70% h1301 | 16/67 | 23.9% | 11.11 | 0 | - | $2,400.00 | yes | +0.119% |
| 4 | neigh_5697 — mom>=2.71%/24m; 1h above 5m down sp<=2.5% cd42; g+3.07% s-2.63% h754 | 14/67 | 20.9% | 17.77 | 0 | - | $2,400.00 | yes | +0.170% |
| 5 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h9-21 sp<=2.5% cd15; g+4.53% s-3.10% h1440 | 9/67 | 13.4% | 8.64 | 0 | - | $2,400.00 | yes | +0.252% |
| 6 | edge_6772 — spike>=1.85%/12m,pb>=0.30%; 4h above 5m up 15m up h13-21 sp<=0.5% cd60; g+1.52% s-3.32% h180 | 9/67 | 13.4% | 19.70 | 0 | - | $2,400.00 | yes | -0.184% |
| 7 | edge_868 — spike>=5.08%/120m,pb>=0.53%; 1h above 4h above 15m down h7-19 sp<=2.5% cd15; g+4.22% s-0.51% h45 | 7/67 | 10.4% | 41.55 | 0 | - | $2,400.00 | yes | -0.002% |
| 8 | edge_4854 — mom>=0.84%/12m; 1h above 5m down 15m up h18-6 sp<=0.06% cd120; g+3.56% s-0.77% h1440 | 4/67 | 6.0% | 8.13 | 0 | - | $2,400.00 | yes | -0.010% |
| 9 | neigh_2638 — mom>=2.02%/24m; 1h above 5m down h9-21 sp<=2.5% cd24; g+4.28% s-2.68% h806 | 2/67 | 3.0% | 8.78 | 0 | - | $2,400.00 | yes | +0.008% |
| 10 | neigh_2357 — mom>=2.61%/24m; 1h above 5m down sp<=2.5% cd37; g+5.45% s-2.18% h1010 | 1/67 | 1.5% | 20.89 | 0 | - | $2,400.00 | yes | +0.134% |
| 11 | edge_3367 — mom>=1.88%/60m; 1h above 5m down 15m down h16-4 sp<=0.03% cd30; g+6.32% s-2.78% h90 | 0/67 | 0.0% | - | 0 | - | $2,400.00 | yes | +0.041% |

### $100,000 — ranked by passes, median days to pass, double passes

| Rank | Setting | Passes / starts | Pass rate | Median days | Double passes | Median days to double | Net paycheck | Covers next fee | Mean net/trade |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | edge_1334 — mom>=2.42%/24m; 1h above 5m down h9-21 sp<=2.5% cd15; g+4.53% s-3.10% h1440 | 15/67 | 22.4% | 101.74 | 0 | - | $9,600.00 | - | +0.252% |
| 2 | live_rank1 — mom>=2.60%/24m; 1h above 5m down sp<=2.5% cd14; g+3.02% s-2.67% h1127 | 1/67 | 1.5% | 107.80 | 0 | - | $9,600.00 | - | +0.202% |
| 3 | neigh_3810 — mom>=2.48%/24m; 1h above 5m down sp<=2.5% cd56; g+3.36% s-2.70% h1301 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | +0.119% |
| 4 | neigh_2357 — mom>=2.61%/24m; 1h above 5m down sp<=2.5% cd37; g+5.45% s-2.18% h1010 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | +0.134% |
| 5 | neigh_5697 — mom>=2.71%/24m; 1h above 5m down sp<=2.5% cd42; g+3.07% s-2.63% h754 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | +0.170% |
| 6 | neigh_2638 — mom>=2.02%/24m; 1h above 5m down h9-21 sp<=2.5% cd24; g+4.28% s-2.68% h806 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | +0.008% |
| 7 | edge_6772 — spike>=1.85%/12m,pb>=0.30%; 4h above 5m up 15m up h13-21 sp<=0.5% cd60; g+1.52% s-3.32% h180 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | -0.184% |
| 8 | edge_3367 — mom>=1.88%/60m; 1h above 5m down 15m down h16-4 sp<=0.03% cd30; g+6.32% s-2.78% h90 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | +0.041% |
| 9 | edge_868 — spike>=5.08%/120m,pb>=0.53%; 1h above 4h above 15m down h7-19 sp<=2.5% cd15; g+4.22% s-0.51% h45 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | -0.002% |
| 10 | edge_1930 — spike>=1.39%/24m,pb>=1.06%; 1h above 4h above h13-21 sp<=0.2% cd30; g+2.02% s-0.47% h90 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | -0.026% |
| 11 | edge_4854 — mom>=0.84%/12m; 1h above 5m down 15m up h18-6 sp<=0.06% cd120; g+3.56% s-0.77% h1440 | 0/67 | 0.0% | - | 0 | - | $9,600.00 | - | -0.010% |

## Live comparison

- $1,000: best on this test is neigh_2638 (18/67 vs live 18/67; median 2.58d vs 3.8d; doubles 2 vs 5). Live rule was NOT changed; any live switch would need a separate approval, especially if exits change.
- $10,000: live_rank1 is rank 1 (23/67 passes, median 8.57d, 0 double passes).
- $25,000: live_rank1 is rank 1 (27/67 passes, median 32.44d, 0 double passes).
- $100,000: best on this test is edge_1334 (15/67 vs live 1/67; median 101.74d vs 107.8d; doubles 0 vs 0). Live rule was NOT changed; any live switch would need a separate approval, especially if exits change.

## Files
- `CONTEST_54_COIN_AUDIT_2026_12_25.csv`, `contest_54_per_tier_2026_12_25.json`, `CONTEST_54_PER_TIER_2026_12_25.md`.
