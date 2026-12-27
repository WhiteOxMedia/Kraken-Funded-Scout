# Anthony's fast rule as a contest sleeve, best-3 basket, and AVAX mix (Rambo)

- Created: 2026-12-23T01:21:26+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed. The $10,000 tier was not touched; the old AVAX chain was not re-run.
- Fast rule: buy on a **+2.5% move over 24 minutes**; watch row at signal close; enter at the **$0.10 push price**; **goal +1.50%**, **stop -1.25%**, **hold 180 minutes**. Full $1,000 slot, one position. Own coin spread from `spread_table.json`.
- Live AVAX dip sleeve: 15m drop 2.5%, 0.625% turn up, $0.10 push, goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990, half $500 at $990 or below.
- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before floor. Main 45 starts every 5th day; unseen 39-day slice loaded alone (8 starts); all-263 uses the continuous tape.

## 1. Fast rule alone — each of the 13 contest coins (main 45 starts)

| Coin | Spread | Trades | Passes/45 | Median days | Main net $ | Floor touches | Unseen net $ | Unseen trades | Unseen 8-start passes/floor | Unseen worst $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| ADAUSD | 0.0578% | 91 | 0/45 | - | $35.47 | 14 | $-95.55 | 27 | 0/8 / 6 | $902.99 |
| AVAXUSD | 0.0348% | 59 | 9/45 | 66.46 | $191.98 | 3 | $53.93 | 33 | 2/8 / 2 | $935.97 |
| BTCUSD | 0.0002% | 13 | 0/45 | - | $9.05 | 4 | $-0.09 | 5 | 0/8 / 0 | $979.62 |
| ETHUSD | 0.0064% | 62 | 5/45 | 108.03 | $215.00 | 7 | $101.14 | 22 | 2/8 / 0 | $1,000.00 |
| HYPEUSD | 0.0226% | 210 | 0/45 | - | $0.82 | 32 | $25.74 | 29 | 0/8 / 1 | $993.28 |
| NEARUSD | 0.0382% | 264 | 1/45 | 3.08 | $-54.39 | 34 | $122.92 | 110 | 2/8 / 6 | $968.93 |
| SOLUSD | 0.0140% | 60 | 1/45 | 46.47 | $45.05 | 7 | $33.40 | 20 | 0/8 / 1 | $999.49 |
| SUIUSD | 0.0208% | 143 | 17/45 | 44.69 | $285.33 | 14 | $24.80 | 37 | 0/8 / 7 | $952.21 |
| TAOUSD | 0.0592% | 223 | 3/45 | 8.77 | $7.17 | 31 | $16.68 | 23 | 0/8 / 3 | $986.18 |
| TRXUSD | 0.0109% | 1 | 0/45 | - | $-0.33 | 0 | $0.00 | 0 | 0/8 / 0 | $1,000.00 |
| UNIUSD | 0.0548% | 112 | 0/45 | - | $-147.68 | 40 | $147.89 | 87 | 4/8 / 4 | $955.66 |
| XRPUSD | 0.0073% | 70 | 0/45 | - | $-134.19 | 12 | $74.44 | 41 | 2/8 / 3 | $990.37 |
| ZECUSD | 0.0599% | 668 | 15/45 | 11.90 | $929.74 | 22 | $130.34 | 138 | 2/8 / 3 | $996.96 |

- Main 45 starts use days 0..223 (2026-01-01..2026-08-12), fresh start every 5th day. Unseen half is days 224..262 (2026-08-13..2026-09-20) loaded alone; 8 starts every 5th day. Main net/trades are the full main-tape no-swap sequence from day 0.

### Best 3 fast coins

- **SUIUSD, ZECUSD, AVAXUSD** — ranked by main 45-start passes, then faster median days, then main net, fewer floor touches, unseen net, funded13 order.

## 2. Best-3 fast basket and mixed AVAX+fast sleeve

| Run | Main passes/45 | Main median days | Main floors | Main net $ | Main trades | Unseen 8-start passes/floor | Unseen net $ | Unseen trades | Unseen worst $ |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| Fast rule, best 3 (SUIUSD, ZECUSD, AVAXUSD) | 14/45 | 13.58 | 24 | $1,298.52 | 680 | 5/8 / 3 | $347.02 | 174 | $984.11 |
| Live AVAX dip + fast best 3 (SUIUSD, ZECUSD, AVAXUSD) | 16/45 | 13.58 | 22 | $1,504.01 | 690 | 5/8 / 3 | $417.83 | 163 | $984.11 |
| Live AVAX dip rule, cushion slot | 31/45 | 46.25 | 1 | $345.89 | 33 | 0/8 / 0 | $100.04 | 6 | $992.77 |

- **Same-moment tie rule:** Earliest push time takes the slot. Exact same push time: live AVAX dip takes the slot first; among fast coins, best-3 rank order decides. On the full tape, exact same-timestamp pairs between live AVAX dip and fast candidates: **0** across 0 shared timestamp(s).
- Mixed sizing: live AVAX dip uses the cushion slot; fast rule uses the full $1,000 slot.

## 3. All 263 start days, full net/trades, and fresh-attempt pace

| Run | Passes/263 | Pass % | Median days | Worst days | Floor touches | Full net $ | Full trades | Chain attempts | Chain passes | Chain pass share | Fee/pass at $20 | Passes/month |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Live AVAX dip rule, cushion slot | 171/263 | 65.02% | 56.25 | 123.15 | 5 | $445.93 | 39 | 4 | 3 | 75.00% | $26.67 | 0.35 |
| Fast rule, best 3 (SUIUSD, ZECUSD, AVAXUSD) | 135/263 | 51.33% | 14.68 | 42.64 | 128 | $1,645.54 | 854 | 34 | 16 | 47.06% | $42.50 | 1.85 |
| Live AVAX dip + fast best 3 (SUIUSD, ZECUSD, AVAXUSD) | 147/263 | 55.89% | 15.01 | 42.64 | 116 | $1,921.84 | 853 | 49 | 21 | 42.86% | $46.67 | 2.43 |
| ADAUSD | 0/263 | 0.00% | - | - | 240 | $-60.08 | 118 | 2 | 0 | 0.00% | - | 0.00 |
| AVAXUSD | 94/263 | 35.74% | 92.02 | 225.02 | 46 | $245.91 | 92 | 4 | 2 | 50.00% | $40.00 | 0.23 |
| BTCUSD | 0/263 | 0.00% | - | - | 116 | $8.96 | 18 | 1 | 0 | 0.00% | - | 0.00 |
| ETHUSD | 198/263 | 75.29% | 92.38 | 174.64 | 33 | $316.14 | 84 | 8 | 3 | 37.50% | $53.33 | 0.35 |
| HYPEUSD | 3/263 | 1.14% | 70.81 | 71.81 | 167 | $26.56 | 239 | 7 | 1 | 14.29% | $140.00 | 0.12 |
| NEARUSD | 38/263 | 14.45% | 58.01 | 90.63 | 225 | $68.54 | 374 | 19 | 4 | 21.05% | $95.00 | 0.46 |
| SOLUSD | 28/263 | 10.65% | 182.38 | 199.63 | 40 | $78.45 | 80 | 5 | 1 | 20.00% | $100.00 | 0.12 |
| SUIUSD | 90/263 | 34.22% | 42.19 | 91.66 | 147 | $310.14 | 180 | 4 | 2 | 50.00% | $40.00 | 0.23 |
| TAOUSD | 19/263 | 7.22% | 7.77 | 69.19 | 162 | $23.85 | 246 | 13 | 2 | 15.38% | $130.00 | 0.23 |
| TRXUSD | 0/263 | 0.00% | - | - | 0 | $-0.33 | 1 | 1 | 0 | 0.00% | - | 0.00 |
| UNIUSD | 16/263 | 6.08% | 9.64 | 25.71 | 244 | $0.21 | 199 | 13 | 2 | 15.38% | $130.00 | 0.23 |
| XRPUSD | 174/263 | 66.16% | 88.71 | 197.21 | 68 | $-59.75 | 111 | 8 | 1 | 12.50% | $160.00 | 0.12 |
| ZECUSD | 120/263 | 45.63% | 14.54 | 44.32 | 126 | $1,060.08 | 806 | 48 | 15 | 31.25% | $64.00 | 1.74 |

- All-263 judge: fresh $1,000 start on every tape day 0..262 (2026-01-01..2026-09-20). Overlapping starts are a path judge, not independent attempts. Full net/trades are the full-tape no-swap sequence from day 0. Chain pace uses fresh attempts over the chronological trades, same accounting as `88cb6d8` (every started attempt counts, including the final unfinished tail).
- Fee per pass = $20 x chain attempts / chain passes. Baseline comparator: live AVAX chain from `88cb6d8` was 4 attempts, 3 passes, **$26.67/pass, 0.35 passes/month**; the old AVAX chain was not re-run.
- Chain failures: best-3 fast 17 floor fails + 1 unfinished out of 34 attempts (fail rate 52.94%); mixed 27 floor fails + 1 unfinished out of 49 attempts (fail rate 57.14%).

## 4. Plain verdict

- **Speed vs 0.35/month:** fast rule alone on its best single coin (ZECUSD) is **1.74 passes/month** (15 passes in 48 attempts, fee $64.00/pass); best-3 fast pace is **1.85 passes/month** (16 passes in 34 attempts, fee $42.50/pass); mixed AVAX+fast pace is **2.43 passes/month** (21 passes in 49 attempts, fee $46.67/pass); live AVAX alone pace is **0.35 passes/month** (3 passes in 4 attempts, fee $26.67/pass).
- **Coin selectivity:** fast rule alone is only clearly faster than 0.35/month on ZECUSD (1.74/month); NEARUSD is 0.46/month and ETHUSD is 0.35/month. SUIUSD and AVAXUSD are 0.23/month, and ADAUSD, BTCUSD, HYPEUSD, SOLUSD, TAOUSD, TRXUSD, UNIUSD and XRPUSD are at or below 0.23/month. The best-3 basket is carried by ZEC and SUI.
- **Unseen days:** best-3 fast unseen net $347.02 on 174 trades, 8-start 5/8 with 3 floors, worst $984.11. Mixed unseen net $417.83 on 163 trades, 8-start 5/8 with 3 floors, worst $984.11. It holds up on unseen net and passes, but 3 of 8 unseen starts hit the floor and main 45-start floors are 24 (best 3) and 22 (mixed) against 1 for AVAX alone.
- **Plain answer:** yes, the fast rule passes contests faster than 0.35/month on this tape, both alone on its best coins and in the mixed sleeve. It is much riskier: fail rate is over half, floors are frequent, and only the 39-day unseen slice is the forward check. Speed yes; safe no. Mixed is the faster paper version, but this is not a live change.

## 5. Winning paper version and plain rules

- **Winner by the speed target: mixed live AVAX dip + fast rule on SUIUSD, ZECUSD, AVAXUSD.** It gives 2.43 passes/month, 21 passes in 49 attempts, fee $46.67/pass, 263-start passes 147/263, unseen 5/8 with 3 floors. It beats best-3 fast alone on passes and net, at a slightly higher fee per pass.
- **Sleeve 1 — live AVAX dip:** Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +12%, stop -2%, hold 90 minutes; use half the $1,000 slot at $990 or below, full slot above $990.
- **Sleeve 2 — fast rule:** Buy SUIUSD, ZECUSD or AVAXUSD on a +2.5% move over 24 minutes, enter at the $0.10 push price; goal +1.50%, stop -1.25%, hold 180 minutes; full $1,000 slot.
- **Slot rule:** one position only; earliest push takes the slot; on an exact same-moment tie live AVAX dip takes the slot first; among fast coins SUIUSD, then ZECUSD, then AVAXUSD.

## 6. Controls and limits

- All 13 contest coins from sandbox/funded13.py PAIRS: ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD.
- Fast rule: close[t]/close[t-24] - 1 >= +2.5%; watch row at signal close; own coin spread from spread_table.json; wait up to 180m for row net >= $0.10; enter at push price; goal +1.50%, stop -1.25%, stop first on same-bar tie, hold 180m. No BTC gate added because the request states the rule without it.
- Single-coin runs are one coin, full $1,000 slot, one position, no swap. Best-3 and mixed runs use one position at a time; earliest push time takes the slot. Exact same-time tie: live AVAX dip first, then fast best-3 rank order.
- Live AVAX dip sleeve: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, push $0.10, wait 90m, goal +12%, stop -2%, hold 90m; cushion slot full $1,000 above $990 and half $500 at $990 or below. Fast sleeve uses full $1,000 slot.
- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970), floor checked on worst open mark and realised close; pass = target before floor. Main 45 starts every 5th day (days 0..220 of 224); unseen slice is 39 days loaded alone with 8 starts; all-263 uses continuous 2026-01-01..2026-09-20 from every start day.
- Fresh-attempt chain pace uses the same accounting as 88cb6d8: start fresh $1,000, take next chronological trades until target or floor, restart with next trade; every attempt started counts, including the final unfinished tail. Passes/month = passes x 30.4375 / 263; fee/pass = $20 x attempts / passes. The old AVAX chain was not re-run; its 0.35/month and $26.67 are the comparator from 88cb6d8.
- Unseen slice is short (39 days, 8 starts); 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. All runs use the paper scout spread cost, not the bot's separate 0.80%/side Kraken fee.

Files: `sweep_out/sequence_fast_sleeve_contest_rambo.json`, `sequence_fast_sleeve_contest_2026_12_23.py`, this report.
