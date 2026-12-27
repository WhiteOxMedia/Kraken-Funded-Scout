# Coin speed table and groups (days 0-61 and 62-91 only; days 92-122 not read)

| Rank | Coin | Group | Typ 1m % | Typ 15m % | T1 min | T2 min | T3 min | Spikes/day | Retrace % | Spread bps | Signals | Fill % | Pay % | Speed |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | NEARUSD | fast | 0.100 | 0.401 | 11.0 | 32.0 | 68.0 | 6.543 | 51.8 | 4.04 | 819 | 94.5 | 58.1 | 0.0364 |
| 2 | UNIUSD | fast | 0.088 | 0.362 | 14.0 | 44.0 | 89.0 | 3.989 | 48.4 | 4.97 | 493 | 92.5 | 63.4 | 0.0259 |
| 3 | ZECUSD | fast | 0.083 | 0.314 | 13.0 | 41.5 | 91.0 | 4.663 | 46.0 | 4.03 | 644 | 93.8 | 58.3 | 0.0242 |
| 4 | SUIUSD | fast | 0.068 | 0.277 | 18.0 | 59.0 | 116.0 | 2.359 | 40.6 | 2.18 | 261 | 95.0 | 65.3 | 0.0154 |
| 5 | TAOUSD | fast | 0.072 | 0.288 | 19.0 | 65.0 | 140.0 | 2.065 | 39.8 | 7.21 | 194 | 94.8 | 62.5 | 0.0152 |
| 6 | ADAUSD | middle | 0.061 | 0.249 | 22.0 | 76.0 | 173.0 | 1.533 | 38.3 | 4.08 | 158 | 89.9 | 50.7 | 0.0113 |
| 7 | AVAXUSD | middle | 0.061 | 0.260 | 25.0 | 73.0 | 153.5 | 1.478 | 42.4 | 4.45 | 163 | 92.6 | 54.3 | 0.0104 |
| 8 | HYPEUSD | middle | 0.051 | 0.207 | 27.0 | 93.0 | 238.0 | 1.185 | 44.3 | 2.55 | 148 | 97.3 | 64.6 | 0.0077 |
| 9 | XRPUSD | middle | 0.039 | 0.155 | 24.0 | 77.0 | 159.5 | 1.130 | 45.0 | 0.99 | 162 | 93.8 | 50.0 | 0.0064 |
| 10 | TRXUSD | middle | 0.009 | 0.045 | 7.5 | 13.5 | 12.0 | 0.261 | 95.2 | 0.77 | 36 | 94.4 | 67.7 | 0.0060 |
| 11 | SOLUSD | slow | 0.038 | 0.145 | 38.0 | 149.0 | 326.0 | 0.500 | 35.6 | 1.75 | 88 | 89.8 | 54.4 | 0.0038 |
| 12 | ETHUSD | slow | 0.028 | 0.108 | 55.0 | 221.0 | 514.0 | 0.272 | 23.4 | 0.53 | 77 | 100.0 | 79.2 | 0.0020 |
| 13 | BTCUSD | slow | 0.020 | 0.081 | 94.0 | 458.0 | 752.0 | 0.109 | 23.9 | 0.24 | 15 | 100.0 | 53.3 | 0.0009 |

Groups by contiguous 1-D k-means on log speed index (typ 15m move / T1 minutes), each group >= 3 coins:
- fast: NEARUSD, UNIUSD, ZECUSD, SUIUSD, TAOUSD (speed above 0.0152)
- middle: ADAUSD, AVAXUSD, HYPEUSD, XRPUSD, TRXUSD (cut band 0.0113 to 0.0060)
- slow: SOLUSD, ETHUSD, BTCUSD (speed below 0.0038)
- fast/middle midpoint cut: 0.0132; middle/slow midpoint cut: 0.0049
