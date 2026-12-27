# Randomized contest edge search — expectancy first (2026-12-24)

Paper test only. Read-only on all live bot, Scout, contest, book, scanner, cache and DB files. No live rule, fee, book, scanner, cache, DB or push was changed. The only model write is the sandbox copy `sandbox/coin_prediction_models.json`.

## Search setup

- Random settings: **8000** (seed 20261224); one position at **$1,000**, long only; contest cost **0.08% round trip**, charged on every trade.
- Tapes: whole-year 13-coin Tape A and newest 15-coin Tape B, newest minute **2026-12-24 21:24 UTC**, each split at its midpoint into H1 and H2; every half starts fresh at $1,000.
- Ranked by **mean net per trade after cost** (pooled over all four half-runs). A setting is kept only when mean net per trade is positive in **A H1, A H2, B H1 and B H2**, and each unseen (second) half has at least **40 trades**.
- Entry types: momentum (close move threshold over 5/12/24/60/120m); spike dip (window high up by spike%, pullback from the high by pullback%, close turns up); wick retest (lower wick >= wick% in the lookback, later close retests 0-2% above that wick low and turns up).
- Filters: price above/below 1h and 4h average; 5m and 15m trend; UTC hour block; coin spread cap; same-coin cooldown 0-240m. Exits: goal 0.5-8%, stop 0.3-5%, hold 30-1440m. Stop fills at min(open, stop line), goal at max(open, goal line), stop wins a same-minute tie, hold at close; no fill below the bar open.

## Verdict

**6 settings passed all four halves with enough unseen-half trades.**

| Rank | Setting | Trades (A H1/H2 · B H1/H2) | Mean net/trade | Win rate after cost | Net $ | Worst loss | Worst run | Coins carrying the result |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 1 | momentum >= 2.42% over 24m; price above 1h avg, 5m trend down, hours 09-21 UTC (12h), spread <= 2.50%, cooldown 15m; goal +4.53%, stop -3.10%, hold 1440m | 133/128 · 31/44 | +0.4239% | 47.3% | $1,424.13 | $-58.27 | 7 | ZECUSD +842.36 (136), SUSD +253.35 (14), HYPEUSD +212.60 (35), AVAXUSD +186.73 (5) |
| 2 | spike dip: peak >= 1.85% over 12m, pullback >= 0.30%, turn up; price above 4h avg, 5m trend up, 15m trend up, hours 13-21 UTC (8h), spread <= 0.50%, cooldown 60m; goal +1.52%, stop -3.32%, hold 180m | 218/204 · 35/60 | +0.1639% | 66.7% | $847.44 | $-34.01 | 5 | HYPEUSD +365.92 (50), ZECUSD +293.78 (188), TAOUSD +148.01 (45), SUIUSD +91.68 (31) |
| 3 | momentum >= 1.88% over 60m; price above 1h avg, 5m trend down, 15m trend down, hours 16-04 UTC (12h), spread <= 0.03%, cooldown 30m; goal +6.32%, stop -2.78%, hold 90m | 152/109 · 12/42 | +0.1631% | 49.5% | $513.80 | $-29.47 | 8 | TRXUSD +192.30 (6), HYPEUSD +138.69 (131), SUIUSD +91.00 (85), SOLUSD +58.65 (28) |
| 4 | spike dip: peak >= 5.08% over 120m, pullback >= 0.53%, turn up; price above 1h avg, price above 4h avg, 15m trend down, hours 07-19 UTC (12h), spread <= 2.50%, cooldown 15m; goal +4.22%, stop -0.51%, hold 45m | 200/214 · 40/41 | +0.0569% | 27.7% | $281.64 | $-14.37 | 18 | NEARUSD +219.16 (103), HYPEUSD +215.62 (46), AVAXUSD +147.37 (20), ADAUSD +37.33 (16) |
| 5 | spike dip: peak >= 1.39% over 24m, pullback >= 1.06%, turn up; price above 1h avg, price above 4h avg, hours 13-21 UTC (8h), spread <= 0.20%, cooldown 30m; goal +2.02%, stop -0.47%, hold 90m | 331/345 · 54/82 | +0.0531% | 26.6% | $431.38 | $-20.52 | 18 | ZECUSD +293.26 (291), HYPEUSD +61.10 (73), ADAUSD +55.71 (36), SUIUSD +36.33 (42) |
| 6 | momentum >= 0.84% over 12m; price above 1h avg, 5m trend down, 15m trend up, hours 18-06 UTC (12h), spread <= 0.06%, cooldown 120m; goal +3.56%, stop -0.77%, hold 1440m | 496/462 · 91/107 | +0.0111% | 20.2% | $127.75 | $-12.21 | 33 | ZECUSD +385.79 (358), UNIUSD +183.45 (84), NEARUSD +153.05 (230), SOLUSD +92.08 (30) |

## Notes

- Each half starts at $1,000 with one position; net dollars are additive across the four half-runs.
- The live Scout matrix `scout_sandbox/coin_prediction_models.json` was not touched. Per-coin rows for all 6 winners were saved as `edge_only_note` under each coin in `sandbox/coin_prediction_models.json`.
- Closest settings are ordered by count of positive halves, then weakest half mean net.

Files: `contest_edge_random_search_2026_12_24.py`, `contest_edge_random_search_2026_12_24.json`, `CONTEST_EDGE_RANDOM_SEARCH_2026_12_24.md`.
