# Quarterly per-coin map and monthly top-3 rotation (Rambo)

- Created: 2026-12-23T02:37:12+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, loan data, bot, console, Rainforest job, phone push or $10,000 tier was touched.
- Whole stretch: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, **356.0625 days**, old 263-day tape joined directly to the fresh tape from 2026-09-21 00:00 (Sep20 overlap excluded). Same funded rule and money report as `2105bdb`.
- Frozen comparator: ZECUSD+SUIUSD+NEARUSD fast rule from `2105bdb`.
- Funded rule: $20 fee each challenge start; fresh $1,000; pass +12% ($1,120) before $970 floor; fail at $970 (worst open mark and realised close); pass opens funded at pass balance. Funded loss line 3% under pass balance. Funded payout: compound to +24% of principal, withdraw 12% as one paycheck, keep 12% cushion, repeat; gross leaves balance; he keeps 80%; 24h settlement tracked; pending at tape end counted as taken.

## Fresh rule choice per coin (fixed before whole-stretch runs)

- For each coin, compare its own dip rule (where one exists) with the fresh fast rule on fresh-tape full-walk net at the full $1,000 slot. Use the higher net. TRXUSD has no working own rule, so it uses fast. Rule choice uses fresh-tape data only.

| Coin | Chosen rule type | Rule | Fresh fast net $ | Fresh own net $ | Fresh chosen net $ | Whole candidates |
|---|---|---|---:|---:|---:|---:|
| XRPUSD | own | own dip: W30m, dip 2.5%, pullback 0.75%, push $0.50, goal +5%, stop -3%, hold 240m | $-22.34 | $19.37 | $19.37 | 138 |
| SOLUSD | own | own dip: W30m, dip 3%, pullback 0.3%, push $0.10, goal +3%, stop -1.5%, hold 90m | $-20.32 | $7.70 | $7.70 | 120 |
| HYPEUSD | own | own dip: W15m, dip 2.5%, pullback 0.5%, push $0.10, goal +5%, stop -3%, hold 120m | $213.76 | $248.14 | $248.14 | 110 |
| SUIUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $292.54 | $99.50 | $292.54 | 1251 |
| AVAXUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $62.80 | $-58.40 | $62.80 | 573 |
| UNIUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $147.43 | $42.04 | $147.43 | 1279 |
| ADAUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $26.76 | $3.85 | $26.76 | 811 |
| NEARUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $248.64 | $-40.00 | $248.64 | 2806 |
| TAOUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $-10.06 | $-16.35 | $-10.06 | 1350 |
| TRXUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $-43.71 | - | $-43.71 | 55 |
| BTCUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $14.94 | $-186.28 | $14.94 | 245 |
| ETHUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $140.74 | $6.10 | $140.74 | 658 |
| ZECUSD | fast | fast: +2.5%/24m, push $0.10, goal +1.50%, stop -1.00%, hold 180m | $689.96 | $-307.09 | $689.96 | 4446 |

## 1. Per-coin map by quarter (each coin alone, whole stretch)

- Each row is one continuous challenge-funded run for that one coin on the whole stretch. Quarter cells are **paychecks / net $** from that run.

| Coin | Rule | Whole paychecks | Whole net $ | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net |
|---|---|---:|---:|---|---|---|---|
| XRPUSD | own | 0 | $-120.00 | 0 / $-60.00 | 0 / $0.00 | 0 / $-60.00 | 0 / $0.00 |
| SOLUSD | own | 0 | $-40.00 | 0 / $-40.00 | 0 / $0.00 | 0 / $0.00 | 0 / $0.00 |
| HYPEUSD | own | 2 | $197.93 | 0 / $-20.00 | 0 / $0.00 | 0 / $0.00 | 2 / $217.93 |
| SUIUSD | fast | 2 | $155.76 | 0 / $-60.00 | 0 / $0.00 | 0 / $0.00 | 2 / $215.76 |
| AVAXUSD | fast | 0 | $-20.00 | 0 / $-20.00 | 0 / $0.00 | 0 / $0.00 | 0 / $0.00 |
| UNIUSD | fast | 0 | $-160.00 | 0 / $-100.00 | 0 / $-20.00 | 0 / $-40.00 | 0 / $0.00 |
| ADAUSD | fast | 0 | $-140.00 | 0 / $-40.00 | 0 / $0.00 | 0 / $-60.00 | 0 / $-40.00 |
| NEARUSD | fast | 1 | $-72.43 | 0 / $-80.00 | 0 / $-80.00 | 0 / $-20.00 | 1 / $107.57 |
| TAOUSD | fast | 0 | $-240.00 | 0 / $-100.00 | 0 / $-40.00 | 0 / $-100.00 | 0 / $0.00 |
| TRXUSD | fast | 0 | $-60.00 | 0 / $-20.00 | 0 / $0.00 | 0 / $0.00 | 0 / $-40.00 |
| BTCUSD | fast | 0 | $-60.00 | 0 / $-40.00 | 0 / $0.00 | 0 / $-20.00 | 0 / $0.00 |
| ETHUSD | fast | 1 | $87.98 | 0 / $-20.00 | 0 / $0.00 | 0 / $0.00 | 1 / $107.98 |
| ZECUSD | fast | 10 | $783.68 | 0 / $-220.00 | 4 / $412.82 | 3 / $326.66 | 3 / $264.20 |

- **Q1 cold-quarter read:** every one of the 13 coins made **0 paychecks and negative net in Q1 2026** on its own fresh rule. The best Q1 net was -$20.00 (HYPE, AVAX, ETH); the worst was -$220.00 (ZEC). No single coin fixed Q1 alone.

## 2. Rotation rule and monthly picks

- At each calendar month start, rank all 13 coins by raw full-$1,000 net from fully closed trades in the previous 30 days (43,200 minutes), using only entry and exit bars before the month start. Take up to 3 coins with positive trailing net; if fewer than 3 are positive, run fewer.
- January 2026 has no 30-day tape history before 2026-01-01, so it selects 0 coins. That is counted separately from later starts that have history but fewer than 3 positive coins.
- Months with fewer than 3 selected coins: **1 of 12** including January no-history; **0 of 11** usable starts after January.
- Selection count distribution: 3 coin(s): 11 month(s), 0 coin(s): 1 month(s).

| Month | History? | Positive 30d coins | Picks | Picks with trailing 30d net $ | Fewer than 3? |
|---|---:|---:|---|---|---|
| Jan 2026 | no | 0 | 0 | none | YES |
| Feb 2026 | yes | 7 | 3 | HYPEUSD ($135.07), TAOUSD ($66.96), ETHUSD ($17.47) | no |
| Mar 2026 | yes | 6 | 3 | HYPEUSD ($304.39), SOLUSD ($94.57), AVAXUSD ($68.03) | no |
| Apr 2026 | yes | 7 | 3 | ZECUSD ($116.48), AVAXUSD ($71.51), ETHUSD ($59.23) | no |
| May 2026 | yes | 4 | 3 | ZECUSD ($123.88), ETHUSD ($29.87), SUIUSD ($19.38) | no |
| Jun 2026 | yes | 5 | 3 | ZECUSD ($112.72), NEARUSD ($98.63), SUIUSD ($76.89) | no |
| Jul 2026 | yes | 9 | 3 | ZECUSD ($549.50), XRPUSD ($132.22), SOLUSD ($126.61) | no |
| Aug 2026 | yes | 5 | 3 | ZECUSD ($127.43), NEARUSD ($32.86), AVAXUSD ($14.65) | no |
| Sep 2026 | yes | 8 | 3 | HYPEUSD ($100.79), ETHUSD ($99.04), XRPUSD ($98.24) | no |
| Oct 2026 | yes | 9 | 3 | UNIUSD ($194.85), NEARUSD ($133.47), SUIUSD ($79.39) | no |
| Nov 2026 | yes | 7 | 3 | ZECUSD ($185.85), NEARUSD ($166.26), SUIUSD ($62.71) | no |
| Dec 2026 | yes | 10 | 3 | SUIUSD ($152.26), ADAUSD ($130.64), ETHUSD ($126.76) | no |

- **Coins rotation would pick today (trailing 30 days ending 2026-12-23 01:30 UTC):** ZECUSD ($639.78), HYPEUSD ($262.04), NEARUSD ($130.19). Positive coins in that 30-day window: 11. It re-picks at the start of each month.

## 3. Rotation vs frozen ZEC+SUI+NEAR money report

| Run | Challenges paid | Challenges passed | Funded accounts | Funded days each | Mean funded days | Longest funded days | Paychecks | Withdrawn $ | Kept 80% $ | Fees $ | Net $ | Paychecks/month |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frozen ZEC+SUI+NEAR | 17 | 6 | 6 | 1.73, 79.59, 111.00, 0.39, 75.32, 0.18 | 44.70 | 111.00 | 10 | $1,351.19 | $1,080.95 | $340.00 | $740.95 | 0.855 |
| Monthly top-3 rotation | 20 | 7 | 7 | 0.84, 0.08, 73.67, 124.47, 3.27, 0.02, 25.92 | 32.61 | 124.47 | 5 | $673.29 | $538.63 | $400.00 | $138.63 | 0.427 |

| Run | Q1 paychecks / net | Q2 paychecks / net | Q3 paychecks / net | Q4 paychecks / net |
|---|---|---|---|---|
| Frozen ZEC+SUI+NEAR | 0 / $-180.00 | 4 / $353.38 | 2 / $175.63 | 4 / $391.94 |
| Monthly top-3 rotation | 0 / $-120.00 | 3 / $222.96 | 2 / $215.67 | 0 / $-180.00 |

## 4. Plain verdict

- **Rotation:** **WORSE**. Pace 0.427/month vs frozen 0.855 (not better); Q1 0 paycheck(s), net $-120.00 vs frozen 0 paycheck(s), $-180.00 (not better); fees $400.00 vs $340.00; net $138.63 vs $740.95.
- **Would rotation lift Q1 and pace?** Q1: NO; pace: NO.
- **One I would keep:** **Frozen ZEC+SUI+NEAR**.
  - Rotation makes 5 paychecks and $138.63 net vs frozen 10 paychecks and $740.95.
  - Q1 still has 0 paychecks under both; keep frozen ZEC+SUI+NEAR.
- **Distance from one paycheck a month:** frozen has 10 paychecks vs target 11.70 (1.70 paychecks short, 0.145/month short of 1.000). Rotation has 5 vs target 11.70 (6.70 paychecks short, 0.573/month short of 1.000).
- **Rotation plain rule (if used on paper later):** At each month start, rank the 13 coins by raw net over the previous 30 days using only closed trades before the month starts; run up to 3 coins with the highest positive net, fewer if fewer are positive. Today it picks: ZECUSD ($639.78), HYPEUSD ($262.04), NEARUSD ($130.19). It re-picks monthly.

## 5. Funded account details (rotation)

- #1 2026-02-02..2026-02-03 0.84d loss_line trades=2 paychecks=0 withdrawn=$0.00 kept=$0.00
- #2 2026-02-05..2026-02-06 0.08d loss_line trades=2 paychecks=0 withdrawn=$0.00 kept=$0.00
- #3 2026-03-23..2026-06-05 73.67d loss_line trades=266 paychecks=2 withdrawn=$268.90 kept=$215.12
- #4 2026-06-05..2026-10-08 124.47d loss_line trades=312 paychecks=3 withdrawn=$404.39 kept=$323.51
- #5 2026-10-11..2026-10-15 3.27d loss_line trades=6 paychecks=0 withdrawn=$0.00 kept=$0.00
- #6 2026-11-06..2026-11-06 0.02d loss_line trades=4 paychecks=0 withdrawn=$0.00 kept=$0.00
- #7 2026-11-27..2026-12-23 25.92d tape_end trades=45 paychecks=0 withdrawn=$0.00 kept=$0.00

## 6. Controls and limits

- Whole stretch 2026-01-01..2026-12-23, 356.0625 days; old tape joined to fresh from 2026-09-21 00:00 UTC; Sep20 overlap excluded.
- Per-coin rule chosen from fresh-tape full-walk net only between own dip rule and fast rule; TRX has no own rule and uses fast.
- Rotation ranking uses only fully closed trades with entry and exit before each month start (previous 30 days). No look-ahead. Raw full-$1,000 net for ranking; no challenge fees in ranking.
- January 2026 has no prior 30-day history on the tape, so it selects 0 coins. Later months select up to top 3 positive-net coins; fewer if fewer are positive.
- Rotation trade entries only in the month a coin is selected; open trades may finish after month end. One position, earliest push, exact tie by fixed contest order.
- Funded principal is pass balance (~$1,120), not fixed $1,000; Anthony's principal question is still open and unchanged from prior runs.
- No live rule, book, loan data, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_rotation_quarter_map_rambo.json`, `sequence_rotation_quarter_map_2026_12_23.py`, this report.
