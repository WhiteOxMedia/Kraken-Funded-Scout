# Pair correlation and lead/lag report (front tape days 0-91 only)

Data: `race_bars.npz`, 13 coins, 1-minute bars. Days 92-122 were not read by the
pair table script. Learned = days 0-61, tune = days 62-91. Returns are 1-minute
returns on minutes where both coins traded. Full 78 pairs x 24 UTC hours are in
`pair_table.json`; scoring outputs are in `pair_contest_front_all.json`,
`pair_back_NEAR_SUI.json`, `pair_back_BTC_SUI.json`, `pair_decision_report.json`.

## Pair table (move-together / move-opposite)

All 78 pairs had positive overall correlation in both windows. No pair moved
opposite more often than together. Weakest learned pair: TRX|ZEC +0.111
(together 54.64%, opposite 45.36%); weakest tune pair: TAO|TRX +0.027
(together 55.38%, opposite 44.62%). Some individual UTC hours went negative
(2 of 1,872 learned pair-hours; 42 of 1,872 tune pair-hours), mostly TRX pairs.

Top learned pairs (corr, together %, opposite %, hour-corr range):
- BTC|ETH +0.805, 79.54 / 20.46, 0.730..0.873
- ETH|SOL +0.746, 78.73 / 21.27, 0.628..0.827
- BTC|SOL +0.720, 77.62 / 22.38, 0.588..0.804
- SOL|XRP +0.701, 77.61 / 22.39, 0.616..0.766
- ETH|XRP +0.668, 75.07 / 24.93, 0.541..0.773
- ADA|SOL +0.655, 70.86 / 29.14, 0.518..0.885
- ADA|XRP +0.647, 70.63 / 29.37, 0.546..0.813
- BTC|XRP +0.646, 74.27 / 25.73, 0.576..0.737
- SOL|SUI +0.638, 73.10 / 26.90, 0.514..0.772
- ADA|SUI +0.632, 70.68 / 29.32, 0.540..0.744
- NEAR|SUI +0.407, 64.81 / 35.19, 0.310..0.538

Top tune pairs:
- BTC|ETH +0.858, 82.39 / 17.61, 0.824..0.887
- ETH|SOL +0.838, 82.69 / 17.31, 0.768..0.882
- BTC|SOL +0.818, 81.23 / 18.77, 0.724..0.867
- SOL|XRP +0.795, 79.37 / 20.63, 0.709..0.860
- ETH|XRP +0.781, 76.66 / 23.34, 0.694..0.859
- BTC|XRP +0.760, 75.78 / 24.22, 0.678..0.842
- ADA|SUI +0.755, 74.67 / 25.33, 0.588..0.854
- SOL|SUI +0.746, 76.20 / 23.80, 0.635..0.814
- SUI|XRP +0.719, 74.00 / 26.00, 0.599..0.782
- ETH|SUI +0.718, 73.80 / 26.20, 0.564..0.806
- NEAR|SUI +0.671, 73.36 / 26.64, 0.481..0.746

Largest learned hour range: AVAX|UNI 0.260..0.834. Correlation is time-of-day
dependent; for example BTC|ETH is 0.730 at hour 20 and 0.873 at hour 18 in
learned, and ETH|SOL is 0.628 at hour 4 and 0.827 at hour 12.

## Lead/lag (1-minute tape resolution)

Cross-correlation peak over +/-15 minutes, using the active thrust watch
(24m +2.5%, C>O). Follow stats use entry at the measured lag and 30-minute
follow from that entry close.

- Learned: 76 of 78 pairs peak at lag 0 (simultaneous, under 60s). Only
  ZEC->TRX (lag 1m, n=513, hit 54.58%, avg +0.0197%) and HYPE->TRX (lag 1m,
  n=87, hit 48.28%, avg +0.0294%) show a 1-minute lag.
- Tune: 76 of 78 simultaneous. Lag>0 cells are weak/unstable: UNI->TRX lag 6m
  (n=75, hit 54.67%, avg +0.6587%) and TRX->TAO lag 14m (n=36, hit 38.89%,
  avg -0.5113%).
- All allowed: 77 of 78 simultaneous; only ZEC->TRX lag 1m (n=644, hit 56.06%,
  avg +0.1403%).
- Top learned follow pairs (leader->follower, lag, hit, avg size, n):
  ETH->HYPE 0m 86.67% +1.296% n=60; ETH->UNI 0m 76.67% +0.784% n=60;
  ETH->ZEC 0m 73.33% +0.249% n=60; HYPE->UNI 0m 72.41% +0.492% n=87;
  HYPE->SUI 0m 71.26% +0.824% n=87; HYPE->NEAR 0m 70.11% +0.546% n=87;
  ETH->XRP 0m 66.67% +0.735% n=60; ETH->NEAR 0m 66.67% +0.686% n=60;
  HYPE->SOL 0m 66.67% +0.141% n=87; HYPE->TAO 0m 63.22% +0.625% n=87.
- Selected NEAR->SUI: learned lag 0m, hit 50.67%, avg +0.1285%, n=669;
  tune lag 0m, hit 54.25%, avg +0.2326%, n=153.

## Pair rule 1k contest result

Rule: when leader A makes the watched move, enter follower B at the measured
lag; same 1k exits/risk/gate as active setting (goal 0.5%, stop 0.75%, hold
180m, half1, 3step, last_shot, btc_trend, push $0.10). Best pair on learned
only: NEAR->SUI (lag 0m, relation +1, 24m/2.5% watch). 76 pairs were scored on
the front; learned had only two pair rules with any closed wins: NEAR->SUI
2 wins/0 losses and NEAR->XRP 1 win/1 loss.

- Learned 0-61: 2 wins, 0 losses, 2 closed attempts, 79 trades, 86.08% trade
  win rate, worst 991.39; unfinished 25 trades, balance 1032.04.
- Tune 62-91: 0 wins, 0 losses, 0 closed attempts, 9 trades (4W/5L, 44.44%),
  balance 987.10, worst 972.20.
- Own gate `pair_corr` (trailing 60m relation*corr >= min_corr): min_corr
  0.20/0.30/0.40 gave 0 closed wins in both windows; learned unfinished
  balances 1062.72 / 1049.71 / 1021.20; tune 9 trades, balance 994.90.
- Back tape unseen (1 Jan-12 Aug, 224 starts): 31 wins, 46 failed paths,
  77 paths (40.26% path win rate), 3,226 closed-path trades at 72.35% trade
  win rate; 195 unfinished starts with 10,989 trades at 71.02% win rate.
  Total trades 14,215, combined trade win rate 71.32%. Below the 75% 1k
  promotion bar; not promoted.

## Bitcoin-only comparison

- Same follower, Bitcoin-only trigger: BTC->SUI learned 0 wins/0 attempts
  (1 unfinished trade, balance 1004.78); tune no entries; back unseen 0
  wins/0 paths, 82 unfinished starts, 516 trades at 71.90% trade win rate.
  NEAR->SUI back trade win rate 72.35% (+0.35pp) and tune negative; more
  triggers/trades, no reliable edge above Bitcoin-moved.
- Literal Bitcoin-only on BTC itself: learned 0 wins/0 attempts (4 trades,
  balance 1007.84); tune no entries; back 0 wins/9 failed paths, 63 closed
  trades at 14.29% win rate, 2,166 unfinished trades at 90.77% win rate.
- Active setting back comparison: 57 wins/916 paths, 6.22% path win rate,
  36,396 trades at 68.44% trade win rate (also below 75%).

Decision: pair rule dropped from Scout decision making; no active config
change, no gate added to Overwatch, no promotion. Pair table and simulator
support remain as offline tools.

## Coin history / pattern tools

- Coin history: exists. Live `kraken_scout/coin_history.py` (capacity /
  fillability history, `coin_history.json`, `new_coin_history.json`); sandbox
  copy `sandbox/coin_history.py` + `coin_history.json`. Not wired into the
  racer/Overwatch decision path.
- Per-coin timing history: exists and wired: `sandbox/racer_coin_timing.json`,
  `sandbox/race_coin_timing_report.py`, `racer_learn.apply_coin_timing`,
  `race_grid_core.load_coin_timing`.
- Pattern recognition: exists. Live `kraken_scout/patterns.py` (double
  bottom/top, head & shoulders, support/resistance, candlesticks, trend,
  `detect_all_patterns`). Not wired into the racer/Overwatch decision path.
- Pair correlation table, hourly breakdown, lead/lag, pair-follow family and
  pair_corr gate: did not exist; built now.
