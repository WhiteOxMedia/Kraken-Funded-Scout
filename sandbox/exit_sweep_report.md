# Exit sweep report

Versions scored: 149 from 11 shard files.

Rule: +12% on $1,000 before balance touches -3% ($970), strict unseen back tape (224 start days), all four tiers apart. Entry fixed: thrust, all coins, +2.50% over 24 min, gate btc_trend.

## Current exit
- `current_exit` [current] g=0.5% s=0.75% h=180m trail=None% parts=None steps=None
  - tier1: wins=748 paths=2959 pathWR=25.28% tradeWR=70.75% aboveCost=60.14% days(med)=11.15d floorHits=2211 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:748/2959 (25.3%) | 10k:596/2968 (20.1%) | 25k:223/1045 (21.3%) | 100k:0/95 (0.0%)
  - all four tiers win: False

## Best single sell (by tier-1 wins)
- `single_g8p00_s1p00_h60` [single] g=8.0% s=1.0% h=60m trail=None% parts=None steps=None
  - tier1: wins=1321 paths=5330 pathWR=24.78% tradeWR=44.06% aboveCost=37.77% days(med)=3.77d floorHits=4009 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:1321/5330 (24.8%) | 10k:652/2063 (31.6%) | 25k:378/781 (48.4%) | 100k:97/99 (98.0%)
  - all four tiers win: True

## Best single sell (by tier-1 path win rate)
- `single_g0p75_s0p28_h60` [single] g=0.75% s=0.28% h=60m trail=None% parts=None steps=None
  - tier1: wins=518 paths=635 pathWR=81.57% tradeWR=40.18% aboveCost=32.81% days(med)=27.12d floorHits=117 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:518/635 (81.6%) | 10k:310/377 (82.2%) | 25k:3/3 (100.0%) | 100k:0/0 (0.0%)
  - all four tiers win: False

## Best ladder (by tier-1 wins)
- `ladder_3step_30_30_30_10_g1p00_s0p75_h180_tr0p50` [ladder] g=1.0% s=0.75% h=180m trail=0.5% parts=[0.3, 0.3, 0.3] steps=[1.0, 2.0, 3.0]
  - tier1: wins=400 paths=4170 pathWR=9.59% tradeWR=47.47% aboveCost=43.51% days(med)=10.04d floorHits=3770 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:400/4170 (9.6%) | 10k:58/1294 (4.5%) | 25k:0/387 (0.0%) | 100k:0/19 (0.0%)
  - all four tiers win: False

## Best single sell (by tier-1 trade win rate)
- `single_g0p25_s1p00_h180` [single] g=0.25% s=1.0% h=180m trail=None% parts=None steps=None
  - tier1: wins=0 paths=3997 pathWR=0.00% tradeWR=79.26% aboveCost=76.23% days(med)=n/a floorHits=3997 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:0/3997 (0.0%) | 10k:0/2350 (0.0%) | 25k:0/729 (0.0%) | 100k:0/126 (0.0%)
  - all four tiers win: False

## Best ladder (by tier-1 path win rate)
- `ladder_2step_50_25_25_g2p00_s0p40_h180_tr0p50` [ladder] g=2.0% s=0.4% h=180m trail=0.5% parts=[0.5, 0.25] steps=[1.0, 2.0]
  - tier1: wins=156 paths=995 pathWR=15.68% tradeWR=22.75% aboveCost=19.71% days(med)=10.64d floorHits=839 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:156/995 (15.7%) | 10k:256/892 (28.7%) | 25k:24/187 (12.8%) | 100k:0/15 (0.0%)
  - all four tiers win: False

## Best ladder (by tier-1 trade win rate)
- `ladder_2step_50_25_25_g0p25_s0p75_h180_tr0p50` [ladder] g=0.25% s=0.75% h=180m trail=0.5% parts=[0.5, 0.25] steps=[1.0, 2.0]
  - tier1: wins=90 paths=2011 pathWR=4.48% tradeWR=62.92% aboveCost=62.14% days(med)=55.24d floorHits=1921 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:90/2011 (4.5%) | 10k:0/1139 (0.0%) | 25k:0/449 (0.0%) | 100k:0/35 (0.0%)
  - all four tiers win: False

Versions with wins in all four tiers: 24 / 149

Candidates beating current on BOTH tier-1 path WR and trade WR, with wins in all four tiers:
  NONE

## Top 20 versions by tier-1 wins
- `single_g8p00_s1p00_h60` [single] g=8.0% s=1.0% h=60m trail=None% parts=None steps=None
  - tier1: wins=1321 paths=5330 pathWR=24.78% tradeWR=44.06% aboveCost=37.77% days(med)=3.77d floorHits=4009 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:1321/5330 (24.8%) | 10k:652/2063 (31.6%) | 25k:378/781 (48.4%) | 100k:97/99 (98.0%)
  - all four tiers win: True
- `single_g3p00_s1p00_h60` [single] g=3.0% s=1.0% h=60m trail=None% parts=None steps=None
  - tier1: wins=1166 paths=3484 pathWR=33.47% tradeWR=44.63% aboveCost=38.65% days(med)=6.08d floorHits=2318 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:1166/3484 (33.5%) | 10k:566/1946 (29.1%) | 25k:309/548 (56.4%) | 100k:59/60 (98.3%)
  - all four tiers win: True
- `single_g8p00_s1p00_h180` [single] g=8.0% s=1.0% h=180m trail=None% parts=None steps=None
  - tier1: wins=1166 paths=4257 pathWR=27.39% tradeWR=30.47% aboveCost=26.92% days(med)=4.84d floorHits=3091 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:1166/4257 (27.4%) | 10k:609/3115 (19.6%) | 25k:303/1015 (29.8%) | 100k:71/138 (51.4%)
  - all four tiers win: True
- `single_g3p00_s1p00_h180` [single] g=3.0% s=1.0% h=180m trail=None% parts=None steps=None
  - tier1: wins=955 paths=3258 pathWR=29.31% tradeWR=35.92% aboveCost=30.50% days(med)=6.03d floorHits=2303 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:955/3258 (29.3%) | 10k:837/3353 (25.0%) | 25k:305/752 (40.6%) | 100k:45/80 (56.2%)
  - all four tiers win: True
- `single_g8p00_s0p55_h180` [single] g=8.0% s=0.55% h=180m trail=None% parts=None steps=None
  - tier1: wins=945 paths=3508 pathWR=26.94% tradeWR=20.44% aboveCost=16.92% days(med)=12.65d floorHits=2563 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:945/3508 (26.9%) | 10k:658/1563 (42.1%) | 25k:306/451 (67.8%) | 100k:63/68 (92.7%)
  - all four tiers win: True
- `single_g8p00_s0p75_h180` [single] g=8.0% s=0.75% h=180m trail=None% parts=None steps=None
  - tier1: wins=935 paths=3883 pathWR=24.08% tradeWR=25.33% aboveCost=21.82% days(med)=7.71d floorHits=2948 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:935/3883 (24.1%) | 10k:661/2152 (30.7%) | 25k:319/904 (35.3%) | 100k:97/106 (91.5%)
  - all four tiers win: True
- `single_g5p00_s1p00_h180` [single] g=5.0% s=1.0% h=180m trail=None% parts=None steps=None
  - tier1: wins=918 paths=5641 pathWR=16.27% tradeWR=30.81% aboveCost=27.42% days(med)=3.15d floorHits=4723 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:918/5641 (16.3%) | 10k:699/3519 (19.9%) | 25k:184/660 (27.9%) | 100k:56/184 (30.4%)
  - all four tiers win: True
- `single_g5p00_s1p00_h60` [single] g=5.0% s=1.0% h=60m trail=None% parts=None steps=None
  - tier1: wins=853 paths=3230 pathWR=26.41% tradeWR=42.98% aboveCost=37.94% days(med)=7.09d floorHits=2377 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:853/3230 (26.4%) | 10k:472/1610 (29.3%) | 25k:286/561 (51.0%) | 100k:59/59 (100.0%)
  - all four tiers win: True
- `single_g5p00_s0p55_h180` [single] g=5.0% s=0.55% h=180m trail=None% parts=None steps=None
  - tier1: wins=828 paths=3109 pathWR=26.63% tradeWR=21.35% aboveCost=17.38% days(med)=12.07d floorHits=2281 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:828/3109 (26.6%) | 10k:558/973 (57.4%) | 25k:309/561 (55.1%) | 100k:48/49 (98.0%)
  - all four tiers win: True
- `single_g1p50_s1p00_h180` [single] g=1.5% s=1.0% h=180m trail=None% parts=None steps=None
  - tier1: wins=812 paths=3100 pathWR=26.19% tradeWR=45.93% aboveCost=41.70% days(med)=8.89d floorHits=2288 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:812/3100 (26.2%) | 10k:412/1593 (25.9%) | 25k:311/683 (45.5%) | 100k:33/44 (75.0%)
  - all four tiers win: True
- `single_g3p00_s0p75_h180` [single] g=3.0% s=0.75% h=180m trail=None% parts=None steps=None
  - tier1: wins=781 paths=2980 pathWR=26.21% tradeWR=28.40% aboveCost=25.28% days(med)=5.14d floorHits=2199 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:781/2980 (26.2%) | 10k:585/1600 (36.6%) | 25k:255/604 (42.2%) | 100k:41/57 (71.9%)
  - all four tiers win: True
- `single_g8p00_s0p40_h180` [single] g=8.0% s=0.4% h=180m trail=None% parts=None steps=None
  - tier1: wins=776 paths=2177 pathWR=35.65% tradeWR=17.94% aboveCost=13.18% days(med)=11.69d floorHits=1401 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:776/2177 (35.6%) | 10k:637/1271 (50.1%) | 25k:164/270 (60.7%) | 100k:16/16 (100.0%)
  - all four tiers win: True
- `single_g2p00_s1p00_h180` [single] g=2.0% s=1.0% h=180m trail=None% parts=None steps=None
  - tier1: wins=771 paths=3695 pathWR=20.87% tradeWR=38.87% aboveCost=35.57% days(med)=4.67d floorHits=2924 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:771/3695 (20.9%) | 10k:515/1673 (30.8%) | 25k:152/496 (30.6%) | 100k:0/13 (0.0%)
  - all four tiers win: False
- `single_g3p00_s0p75_h60` [single] g=3.0% s=0.75% h=60m trail=None% parts=None steps=None
  - tier1: wins=763 paths=1699 pathWR=44.91% tradeWR=39.50% aboveCost=33.48% days(med)=12.08d floorHits=936 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:763/1699 (44.9%) | 10k:598/1697 (35.2%) | 25k:308/443 (69.5%) | 100k:19/25 (76.0%)
  - all four tiers win: True
- `current_exit` [current] g=0.5% s=0.75% h=180m trail=None% parts=None steps=None
  - tier1: wins=748 paths=2959 pathWR=25.28% tradeWR=70.75% aboveCost=60.14% days(med)=11.15d floorHits=2211 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:748/2959 (25.3%) | 10k:596/2968 (20.1%) | 25k:223/1045 (21.3%) | 100k:0/95 (0.0%)
  - all four tiers win: False
- `single_g8p00_s0p40_h60` [single] g=8.0% s=0.4% h=60m trail=None% parts=None steps=None
  - tier1: wins=729 paths=2430 pathWR=30.00% tradeWR=25.77% aboveCost=21.56% days(med)=11.56d floorHits=1701 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:729/2430 (30.0%) | 10k:414/818 (50.6%) | 25k:179/221 (81.0%) | 100k:0/0 (0.0%)
  - all four tiers win: False
- `single_g8p00_s0p28_h60` [single] g=8.0% s=0.28% h=60m trail=None% parts=None steps=None
  - tier1: wins=728 paths=1629 pathWR=44.69% tradeWR=20.74% aboveCost=17.24% days(med)=18.75d floorHits=901 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:728/1629 (44.7%) | 10k:367/713 (51.5%) | 25k:209/283 (73.9%) | 100k:0/0 (0.0%)
  - all four tiers win: False
- `single_g3p00_s0p55_h60` [single] g=3.0% s=0.55% h=60m trail=None% parts=None steps=None
  - tier1: wins=711 paths=1920 pathWR=37.03% tradeWR=32.89% aboveCost=27.47% days(med)=13.91d floorHits=1209 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:711/1920 (37.0%) | 10k:499/839 (59.5%) | 25k:267/473 (56.5%) | 100k:0/0 (0.0%)
  - all four tiers win: False
- `single_g8p00_s0p75_h60` [single] g=8.0% s=0.75% h=60m trail=None% parts=None steps=None
  - tier1: wins=709 paths=1963 pathWR=36.12% tradeWR=38.10% aboveCost=32.55% days(med)=8.75d floorHits=1254 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:709/1963 (36.1%) | 10k:644/1828 (35.2%) | 25k:279/425 (65.6%) | 100k:54/57 (94.7%)
  - all four tiers win: True
- `single_g8p00_s0p28_h180` [single] g=8.0% s=0.28% h=180m trail=None% parts=None steps=None
  - tier1: wins=694 paths=1347 pathWR=51.52% tradeWR=14.62% aboveCost=10.26% days(med)=25.59d floorHits=653 earlyStops=0
  - all tiers (wins/paths/pathWR): 1k:694/1347 (51.5%) | 10k:353/600 (58.8%) | 25k:212/272 (77.9%) | 100k:48/48 (100.0%)
  - all four tiers win: True

## Part-sell feasibility at $100
- min ticket: $100.0 (trade pct 99.0%), price source: race_bars_back.npz close at unseen day 224
- all 25% parts possible: True; all 40%: True; all 50%: True
  - ADA: min order 20.0 @ $0.182561 = $3.6512 (3.69% of $99.0 ticket) -> 25% part: True
  - AVAX: min order 0.5 @ $6.317 = $3.1585 (3.19% of $99.0 ticket) -> 25% part: True
  - BTC: min order 6e-05 @ $63412.0 = $3.8047 (3.84% of $99.0 ticket) -> 25% part: True
  - ETH: min order 0.002 @ $1878.319946 = $3.7566 (3.79% of $99.0 ticket) -> 25% part: True
  - HYPE: min order 0.06 @ $56.009998 = $3.3606 (3.39% of $99.0 ticket) -> 25% part: True
  - NEAR: min order 1.0 @ $1.6421 = $1.6421 (1.66% of $99.0 ticket) -> 25% part: True
  - SOL: min order 0.05 @ $75.559998 = $3.778 (3.82% of $99.0 ticket) -> 25% part: True
  - SUI: min order 5.0 @ $0.6812 = $3.406 (3.44% of $99.0 ticket) -> 25% part: True
  - TAO: min order 0.025 @ $199.838806 = $4.996 (5.05% of $99.0 ticket) -> 25% part: True
  - TRX: min order 16.0 @ $0.335888 = $5.3742 (5.43% of $99.0 ticket) -> 25% part: True
  - UNI: min order 0.7 @ $3.5751 = $2.5026 (2.53% of $99.0 ticket) -> 25% part: True
  - XRP: min order 4.0 @ $1.00461 = $4.0184 (4.06% of $99.0 ticket) -> 25% part: True
  - ZEC: min order 0.004 @ $490.049988 = $1.9602 (1.98% of $99.0 ticket) -> 25% part: True

