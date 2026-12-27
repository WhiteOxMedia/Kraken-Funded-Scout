# AVAX dip rule on a multi-coin watch list — swap challenger vs no-swap control (Rambo)

- Created: 2026-12-23T00:27:44+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job or live data changed.
- Rule: 15-minute drop 2.5%, turn up 0.625% from the low, goal 5%, stop 2%, hold 90 minutes, one position, $1,000 order, stop first on ties. Cost: each coin's own round-trip spread from `spread_table.json` (not a flat 0.08%).
- Real Scout watch-list path: turn-up close adds a watch row at the signal close price; price the row with the real per-coin net; wait up to 90 minutes for net >= $0.10 (the 1k push figure); enter at the push price/time; exits scan the next 90 1m bars. No push in 90 minutes = no trade.
- Per-coin row score: each row's own existing `pullback_pct` (turn-up % from that coin's own dip low). No new score formula and no AVAX score copied to other coins. Higher = stronger turn-up. Live console `strategy.evaluate_strategy` is not on this branch.
- Swap rule: only a row from a different coin can challenge. If its row score clears the margin (0% = strictly higher; 10/25/50% = open score x (1+margin)), the old trade exits at the old coin's open on the challenger push bar and the challenger enters at its push price. Both coins pay their own spread cost. Same-coin signals while open are skipped.

## 1. Watch list and pool selection

| Coin | Main valid 1m % | Unseen valid 1m % | Main raw signals | Unseen raw signals | Spread RT % | Selected | Why |
|---|---:|---:|---:|---:|---:|---|---|
| ADAUSD | 76.6 | 81.2 | 41 | 14 | 0.0578 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| AVAXUSD | 53.0 | 61.2 | 48 | 12 | 0.0348 | YES | base rule coin; at least 5 raw signals in both slices (main valid bars below 60%) |
| BTCUSD | 99.9 | 100.0 | 7 | 0 | 0.0002 | no | unseen signals <5 |
| ETHUSD | 99.3 | 99.6 | 31 | 6 | 0.0064 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| HYPEUSD | 62.8 | 90.8 | 72 | 8 | 0.0226 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| NEARUSD | 45.7 | 71.5 | 122 | 44 | 0.0382 | no | main valid bars <60% |
| SOLUSD | 99.3 | 99.7 | 37 | 9 | 0.0140 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| SUIUSD | 66.1 | 77.2 | 64 | 24 | 0.0208 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| TAOUSD | 73.2 | 79.3 | 120 | 10 | 0.0592 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| TRXUSD | 71.7 | 78.1 | 1 | 1 | 0.0109 | no | main signals <5; unseen signals <5 |
| UNIUSD | 37.6 | 72.4 | 84 | 31 | 0.0548 | no | main valid bars <60% |
| XRPUSD | 98.7 | 99.5 | 28 | 20 | 0.0073 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |
| ZECUSD | 73.1 | 88.8 | 264 | 36 | 0.0599 | YES | >=60% valid 1m bars in both slices and >=5 raw signals in both |

- Pool (9 coins): ADAUSD, AVAXUSD, ETHUSD, HYPEUSD, SOLUSD, SUIUSD, TAOUSD, XRPUSD, ZECUSD.
- Why these coins: each has at least 60% valid 1m bars in both slices and at least 5 raw signals in both slices; AVAXUSD is added as the base rule coin because it has 48 main and 12 unseen raw signals even though its main valid-bar share is 53.0%. BTCUSD has 0 unseen signals; TRXUSD has 1 signal in each slice; NEARUSD and UNIUSD have under 50% valid bars in the main slice.

## 2. Variant table — main tape (224 days)

| Variant | Starts | Passes | Median days | Floor touches | Total swaps (45 runs) | Avg swaps/run | Main net PnL $ | Main trades | Main swaps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| No swap (control) | 45 | 2 | 31.39 | 33 | 0 | 0.000 | $-168.14 | 289 | 0 |
| Swap to a different coin if row score is higher (margin 0%) | 45 | 1 | 19.23 | 33 | 36 | 0.800 | $-238.37 | 345 | 52 |
| Swap if challenger row score beats open by 10% | 45 | 2 | 31.39 | 33 | 28 | 0.622 | $-166.12 | 332 | 39 |
| Swap if challenger row score beats open by 25% | 45 | 2 | 31.39 | 33 | 13 | 0.289 | $-292.23 | 316 | 21 |
| Swap if challenger row score beats open by 50% | 45 | 2 | 31.39 | 33 | 10 | 0.222 | $-262.24 | 313 | 15 |

- Total swaps (45 runs) counts swaps across all 45 fresh-start runs; one swap can recur in overlapping starts. Main swaps is the single full-tape run from day 0.

## 3. Unseen 39 days (2026-08-13..2026-09-20)

| Variant | Unseen net $ | Final $ | Worst $ | Trades | Swaps | 8-start passes | Floor touches | Median days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No swap (control) | $201.20 | $1,201.20 | $943.03 | 38 | 0 | 1/8 | 6 | 13.59 |
| Swap to a different coin if row score is higher (margin 0%) | $150.09 | $1,150.09 | $933.93 | 55 | 16 | 0/8 | 6 | - |
| Swap if challenger row score beats open by 10% | $143.90 | $1,143.90 | $930.88 | 52 | 13 | 0/8 | 6 | - |
| Swap if challenger row score beats open by 25% | $178.12 | $1,178.12 | $930.88 | 44 | 6 | 0/8 | 6 | - |
| Swap if challenger row score beats open by 50% | $125.81 | $1,125.81 | $930.88 | 44 | 3 | 1/8 | 6 | 13.59 |

- The 39-day unseen slice is shorter than the main-tape median pass time, so the 8-start judge has little room to pass; the unseen net/final/worst and swaps are the main unseen check.

## 4. Pool raw rows and watch path

| Coin | Main raw rows | Main pushed | Main no push | Main avg push minutes | Unseen raw rows | Unseen pushed | Unseen no push |
|---|---:|---:|---:|---:|---:|---:|---:|
| ADAUSD | 41 | 40 | 1 | 6.78 | 14 | 14 | 0 |
| AVAXUSD | 48 | 48 | 0 | 5.57 | 12 | 10 | 2 |
| ETHUSD | 31 | 31 | 0 | 3.67 | 6 | 6 | 0 |
| HYPEUSD | 72 | 70 | 2 | 2.32 | 8 | 8 | 0 |
| SOLUSD | 37 | 36 | 1 | 2.30 | 9 | 9 | 0 |
| SUIUSD | 64 | 62 | 2 | 3.37 | 24 | 23 | 1 |
| TAOUSD | 120 | 112 | 8 | 3.10 | 10 | 10 | 0 |
| XRPUSD | 28 | 28 | 0 | 2.41 | 20 | 20 | 0 |
| ZECUSD | 264 | 254 | 10 | 4.91 | 36 | 35 | 1 |

## 5. Swap pairs and examples

- main swap_0pct pairs: ADAUSD->AVAXUSD x3, ADAUSD->HYPEUSD x2, ADAUSD->SOLUSD x1, ADAUSD->SUIUSD x1, AVAXUSD->ADAUSD x1, AVAXUSD->TAOUSD x2, AVAXUSD->ZECUSD x2, ETHUSD->AVAXUSD x1, HYPEUSD->AVAXUSD x1, HYPEUSD->SOLUSD x1, HYPEUSD->SUIUSD x1, HYPEUSD->XRPUSD x1, HYPEUSD->ZECUSD x4, SOLUSD->XRPUSD x1, SOLUSD->ZECUSD x2, SUIUSD->HYPEUSD x2, SUIUSD->TAOUSD x1, SUIUSD->ZECUSD x4, TAOUSD->ADAUSD x1, TAOUSD->HYPEUSD x1, TAOUSD->SUIUSD x2, TAOUSD->XRPUSD x1, TAOUSD->ZECUSD x2, XRPUSD->ADAUSD x1, XRPUSD->HYPEUSD x1, XRPUSD->ZECUSD x1, ZECUSD->ADAUSD x2, ZECUSD->AVAXUSD x2, ZECUSD->HYPEUSD x3, ZECUSD->SUIUSD x3, ZECUSD->TAOUSD x1.
- unseen swap_0pct pairs: ADAUSD->SUIUSD x1, ADAUSD->XRPUSD x1, AVAXUSD->SUIUSD x2, AVAXUSD->XRPUSD x1, HYPEUSD->AVAXUSD x1, HYPEUSD->ZECUSD x1, SOLUSD->AVAXUSD x1, SUIUSD->TAOUSD x1, SUIUSD->XRPUSD x1, TAOUSD->SUIUSD x1, TAOUSD->ZECUSD x1, XRPUSD->TAOUSD x1, ZECUSD->ADAUSD x2, ZECUSD->SUIUSD x1.
- swap_0pct: main challenges 187, swaps 52, same-coin skipped 86; unseen challenges 52, swaps 16, same-coin skipped 9.
- swap_10pct: main challenges 194, swaps 39, same-coin skipped 87; unseen challenges 51, swaps 13, same-coin skipped 10.
- swap_25pct: main challenges 193, swaps 21, same-coin skipped 87; unseen challenges 66, swaps 6, same-coin skipped 12.
- swap_50pct: main challenges 195, swaps 15, same-coin skipped 90; unseen challenges 56, swaps 3, same-coin skipped 11.

| Trade | Coin | Entry date | Exit date | Outcome | Score % | Swap in | Swap out | From | To | Net $ |
|---:|---|---|---|---|---:|---|---|---|---|---:|
| 1 | XRPUSD | 2026-01-06 | 2026-01-06 | swap_exit | 0.6277 | False | True | - | ZECUSD | 3.54 |
| 2 | ZECUSD | 2026-01-06 | 2026-01-06 | time | 0.6553 | True | False | XRPUSD | - | 0.35 |
| 25 | TAOUSD | 2026-01-29 | 2026-01-29 | swap_exit | 0.6323 | False | True | - | SUIUSD | -1.51 |
| 26 | SUIUSD | 2026-01-29 | 2026-01-29 | swap_exit | 0.6857 | True | True | TAOUSD | HYPEUSD | 3.11 |
| 27 | HYPEUSD | 2026-01-29 | 2026-01-29 | stop | 1.2808 | True | False | SUIUSD | - | -20.23 |
| 28 | SOLUSD | 2026-01-30 | 2026-01-30 | swap_exit | 0.8956 | False | True | - | XRPUSD | -1.90 |
| 29 | XRPUSD | 2026-01-30 | 2026-01-30 | time | 0.8971 | True | False | SOLUSD | - | 7.75 |
| 32 | ETHUSD | 2026-01-31 | 2026-01-31 | swap_exit | 0.9507 | False | True | - | AVAXUSD | 5.70 |
| 33 | AVAXUSD | 2026-01-31 | 2026-01-31 | swap_exit | 1.1317 | True | True | ETHUSD | ADAUSD | -1.36 |
| 34 | ADAUSD | 2026-01-31 | 2026-01-31 | swap_exit | 1.1373 | True | True | AVAXUSD | AVAXUSD | 0.49 |
| 35 | AVAXUSD | 2026-01-31 | 2026-01-31 | stop | 1.3402 | True | False | ADAUSD | - | -20.35 |
| 40 | SUIUSD | 2026-02-02 | 2026-02-02 | swap_exit | 0.6917 | False | True | - | HYPEUSD | -9.02 |

## 6. Winner and verdict

**Main-tape rank winner: Swap if challenger row score beats open by 10%** (rank by main 45-start passes, then main net PnL, then fewer floor touches and swaps). Main: 2/45 passes, median 31.39 days, 33 floor touches, net $-166.12 on 332 trades, 39 swaps. Unseen: net $143.90, final $1,143.90, worst $930.88, 52 trades, 13 swaps, 8-start passes 0/8, floor touches 6. No swap variant beats the control on unseen net dollars. Every variant has unseen net no higher than the control.

**Verdict: the swap idea does NOT beat the no-swap control on this list; it is still unproven.** The best swap margin (10%) ties the control on main passes (2/45) and floor touches (33) and edges main net by $2.02 ($-166.12 vs $-168.14), with more trades and swaps. On unseen days the control nets $201.20 vs $143.90 for the best swap margin, and the control has the better worst balance ($943.03 vs $930.88). The 0%, 25% and 50% margins also do not beat the control on unseen days.

## 7. Controls and limits

- Pool watch-list control checks: no-swap control has 0 swaps on both full tapes and in all 45+8 start runs; every swap trade in a swap variant moves to or from a different coin.
- Signal cross-check: every coin's watch rows have the same raw signal bars as S.gen_signals (15m drop 2.5%, 0.625% turn-up).
- Per-coin round-trip spreads used (from `spread_table.json`): ADAUSD 0.0578%; AVAXUSD 0.0348%; ETHUSD 0.0064%; HYPEUSD 0.0226%; SOLUSD 0.0140%; SUIUSD 0.0208%; TAOUSD 0.0592%; XRPUSD 0.0073%; ZECUSD 0.0599%.
- Real per-coin rows: each row uses its own coin price, its own spread cost, its own dip low and its own pullback percent. No live console `strategy.evaluate_strategy` confidence file is on this branch.
- Watch path uses the live harness push figure $0.10 for the 1k tier and waits up to the 90-minute rule hold cap. No push inside 90 bars = no trade.
- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. The unseen slice is only 39 days and allows 8 starts.

Files: `sweep_out/sequence_avaxdip_multicoin_headtohead_rambo.json`, `sequence_avaxdip_multicoin_headtohead_2026_12_22.py`, this report.
