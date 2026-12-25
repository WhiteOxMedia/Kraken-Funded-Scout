# Pattern detector and coin-history report (2026-12-15)
Front tape scoring used only days 0-61 (learned) and days 62-91 (tune). Days 92-122 were not read. Back-tape scoring used the strict unseen window 1 Jan-12 Aug 2026 (224 days); the 39-day overlap was excluded.
Decision: **kept nothing**. All 22 pattern and coin-history candidates failed the front both-halves bar; the best front candidate also failed the 1k back-tape bar. No active config or Overwatch rule changed. Everything tested is recorded in `FAILED_IDEAS.md`.
## Wiring
- Live `kraken_scout/patterns.py` (`detect_all_patterns`) scanned on 15-minute bars, sampled hourly, lookback 50 bars, 4-hour forward horizon. Pattern episodes keep start time, end time, duration, pattern type, direction and confidence. File: `race_pattern_scan.py`; front/back caches `pattern_front.*`, `pattern_back.*`.
- Live `kraken_scout/coin_history.py` loaded read-only. Rolling prior-data features: 1h/4h/24h own move, usual 1h/4h move size, spread, hour bias and hour-up rate, rolling capacity USD and capacity days. `capacity_usd`, `response_gate` and `load` are used; thresholds learned on days 0-61 only. File: `race_history_features.py`; caches `history_cache_front/back.npz`.
- Simulator: standalone families `pattern_setup` and `history_setup` in `race_grid.signals_for`; gates `pattern_bearish_veto`, `pattern_bullish_required`, `history_hour_veto`, `history_hour_up_veto`, `history_spread_veto`, `history_usual_low_veto`, `history_move_veto`, `history_capacity_veto`, `history_combo_veto` in `race_grid_core._gate_ok`. Scorer: `race_feature_contest.py`.

## Pattern hit rates (15m bars, 4h forward, signed by pattern direction)
`avg` is the average move after in the pattern's predicted direction. For bearish patterns a negative avg means price rose (the pattern was wrong). Neutral patterns use raw forward return. Duration is the average episode length in minutes. Directions: bullish = double_bottom, inverse_head_and_shoulders, hammer, bullish_engulfing, morning_star, uptrend, at_support, overall_bias_bullish; bearish = double_top, head_and_shoulders, shooting_star, bearish_engulfing, evening_star, downtrend, at_resistance, overall_bias_bearish; neutral = doji, sideways.

| Pattern | Direction | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg | Avg duration |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| overall_bias_bullish | bullish | 3577 | 0.512 | +0.111% | 1750 | 0.44 | -0.1441% | 115m |
| overall_bias_bearish | bearish | 3556 | 0.475 | -0.152% | 1781 | 0.5182 | 0.1072% | 114m |
| at_resistance | bearish | 2353 | 0.487 | -0.133% | 1085 | 0.553 | 0.1383% | 238m |
| at_support | bullish | 2305 | 0.536 | +0.166% | 1122 | 0.451 | -0.1028% | 251m |
| inverse_head_and_shoulders | bullish | 1867 | 0.519 | +0.104% | 908 | 0.457 | -0.0787% | 145m |
| head_and_shoulders | bearish | 1811 | 0.486 | -0.169% | 853 | 0.5147 | 0.1927% | 146m |
| doji | neutral | 1604 | 0.501 | +0.053% | 754 | 0.4788 | -0.1045% | 66m |
| sideways | neutral | 1394 | 0.519 | +0.208% | 604 | 0.4785 | -0.113% | 660m |
| bearish_engulfing | bearish | 1110 | 0.498 | +0.009% | 596 | 0.5168 | 0.0858% | 64m |
| bullish_engulfing | bullish | 1054 | 0.517 | +0.237% | 551 | 0.4537 | -0.1107% | 63m |
| double_top | bearish | 993 | 0.465 | -0.267% | 337 | 0.5312 | 0.1154% | 1049m |
| double_bottom | bullish | 913 | 0.510 | +0.172% | 398 | 0.4698 | 0.0256% | 1144m |
| evening_star | bearish | 848 | 0.462 | -0.188% | 339 | 0.5929 | 0.1896% | 63m |
| shooting_star | bearish | 763 | 0.477 | -0.095% | 423 | 0.5272 | 0.1303% | 63m |
| uptrend | bullish | 726 | 0.499 | +0.229% | 242 | 0.4752 | 0.0518% | 196m |
| hammer | bullish | 723 | 0.545 | +0.206% | 328 | 0.4238 | -0.3429% | 63m |
| morning_star | bullish | 720 | 0.511 | +0.184% | 374 | 0.4251 | -0.142% | 63m |
| downtrend | bearish | 681 | 0.461 | -0.153% | 369 | 0.4472 | 0.0435% | 175m |

Coin-level pattern examples where learned looked best or the sign flipped (full 466-row coin table: `pattern_hit_rows.csv`; full JSON: `pattern_hit_table.json`):

| Pattern | Coin | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg |
|---|---|---:|---:|---:|---:|---:|---:|
| evening_star | SUI | 78 | 0.397 | -0.362% | 29 | 0.690 | +0.316% |
| hammer | NEAR | 53 | 0.472 | +0.222% | 22 | 0.182 | -1.856% |
| shooting_star | BTC | 54 | 0.389 | -0.205% | 29 | 0.621 | +0.094% |
| evening_star | ETH | 57 | 0.386 | -0.213% | 23 | 0.609 | +0.083% |
| hammer | HYPE | 54 | 0.556 | +0.366% | 27 | 0.333 | -0.560% |
| double_top | SOL | 63 | 0.397 | -0.176% | 21 | 0.619 | +0.397% |
| downtrend | ADA | 64 | 0.531 | +0.231% | 29 | 0.310 | -0.005% |
| sideways | AVAX | 114 | 0.561 | +0.303% | 51 | 0.353 | -0.003% |
| evening_star | HYPE | 68 | 0.485 | -0.191% | 26 | 0.692 | +0.314% |
| bearish_engulfing | XRP | 77 | 0.455 | -0.008% | 44 | 0.659 | +0.327% |
| sideways | SUI | 138 | 0.616 | +0.515% | 51 | 0.412 | -0.160% |
| evening_star | AVAX | 68 | 0.500 | -0.037% | 27 | 0.704 | +0.396% |
| sideways | SOL | 77 | 0.584 | +0.170% | 31 | 0.387 | -0.246% |
| bullish_engulfing | HYPE | 78 | 0.538 | +0.320% | 38 | 0.342 | +0.065% |
| morning_star | TAO | 52 | 0.481 | +0.226% | 28 | 0.286 | -0.342% |
| hammer | AVAX | 60 | 0.550 | +0.075% | 25 | 0.360 | -0.404% |
| evening_star | NEAR | 66 | 0.439 | -0.630% | 26 | 0.615 | -0.124% |
| hammer | ETH | 62 | 0.613 | +0.132% | 27 | 0.444 | -0.379% |
| overall_bias_bullish | TAO | 255 | 0.533 | +0.198% | 124 | 0.371 | -0.293% |
| evening_star | UNI | 64 | 0.453 | -0.468% | 26 | 0.615 | +0.098% |
| doji | BTC | 129 | 0.535 | +0.018% | 67 | 0.373 | -0.235% |
| morning_star | ETH | 55 | 0.545 | +0.102% | 26 | 0.385 | -0.269% |
| double_bottom | AVAX | 82 | 0.585 | +0.265% | 40 | 0.425 | -0.158% |
| bullish_engulfing | UNI | 84 | 0.631 | +0.774% | 34 | 0.471 | -0.005% |
| at_support | BTC | 124 | 0.540 | -0.015% | 71 | 0.380 | -0.232% |

## Coin-history feature hit rates (prior data only)
Direction is long (forward 4h return > 0). Features are defined from completed prior days only. Full 299-row per-coin table: `history_hit_rows.csv`; full JSON: `history_hit_table.json`.

| Feature | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg |
|---|---:|---:|---:|---:|---:|---:|
| capacity_pass_1000 | 14667 | 0.485 | +0.033% | 7136 | 0.4833 | -0.0497% |
| hour_bias_pos | 11411 | 0.514 | +0.113% | 5311 | 0.4683 | -0.1057% |
| hour_up_high | 11251 | 0.513 | +0.126% | 5025 | 0.4641 | -0.105% |
| spread_low | 10166 | 0.491 | +0.033% | 5005 | 0.4809 | -0.0305% |
| own_move_4h_up | 9814 | 0.509 | +0.176% | 4315 | 0.444 | -0.174% |
| own_move_1h_up | 9580 | 0.513 | +0.147% | 4428 | 0.4444 | -0.0997% |
| usual_size_high | 9460 | 0.481 | +0.011% | 4352 | 0.477 | -0.0827% |
| usual_size_low | 9431 | 0.496 | +0.074% | 4946 | 0.4909 | -0.0059% |
| own_move_4h_down | 9077 | 0.466 | -0.103% | 4983 | 0.5194 | 0.0726% |
| spread_high | 8725 | 0.486 | +0.052% | 4293 | 0.4885 | -0.055% |
| hour_bias_neg | 7515 | 0.470 | -0.184% | 3997 | 0.5432 | 0.139% |
| hour_up_low | 7385 | 0.534 | +0.169% | 4283 | 0.4618 | -0.1375% |
| capacity_fail_1000 | 3967 | 0.495 | +0.062% | 2162 | 0.488 | -0.0157% |
| combo_long | 949 | 0.509 | +0.170% | 321 | 0.4922 | -0.0172% |

Per-coin history examples (n>=100 in learned, largest coin-level learned hit rate and spread):

| Feature | Coin | Learned n | Learned hit | Learned avg | Tune n | Tune hit | Tune avg |
|---|---|---:|---:|---:|---:|---:|---:|
| own_move_4h_up | ETHUSD | 795 | 0.536 | +0.105% | 338 | 0.4556 | -0.0902% |
| own_move_4h_up | ADAUSD | 730 | 0.482 | +0.112% | 327 | 0.4343 | -0.2682% |
| usual_size_low | SUIUSD | 299 | 0.565 | +0.348% | 279 | 0.4624 | -0.0907% |
| usual_size_low | AVAXUSD | 829 | 0.469 | -0.025% | 199 | 0.4623 | 0.073% |
| spread_low | TRXUSD | 1454 | 0.516 | +0.036% | 716 | 0.5154 | 0.0527% |
| spread_low | BTCUSD | 1456 | 0.479 | +0.018% | 716 | 0.4888 | 0.0024% |
| hour_bias_pos | BTCUSD | 930 | 0.542 | +0.071% | 426 | 0.4554 | -0.0827% |
| hour_bias_pos | TRXUSD | 711 | 0.470 | -0.015% | 277 | 0.491 | -0.0202% |
| hour_up_low | ETHUSD | 553 | 0.575 | +0.119% | 275 | 0.4873 | -0.1299% |
| hour_up_low | UNIUSD | 503 | 0.491 | +0.160% | 371 | 0.4852 | -0.0672% |
| capacity_pass_1000 | NEARUSD | 955 | 0.505 | +0.107% | 716 | 0.4916 | -0.1209% |
| capacity_pass_1000 | SUIUSD | 1216 | 0.467 | +0.004% | 716 | 0.4553 | -0.1201% |
| combo_long | SOLUSD | 161 | 0.553 | +0.296% | 57 | 0.5439 | -0.2166% |
| combo_long | HYPEUSD | 153 | 0.458 | +0.174% | 50 | 0.5 | 0.3684% |

## Front contest score (wins/attempts; learned days 0-61 | tune days 62-91)
All candidates scored with the active exits, risk and coin rule. No candidate reached +12% in tune at any of the four tiers; no candidate reached +12% at 100k in either half.

| Candidate | Kind | 1k L / T | 10k L / T | 25k L / T | 100k L / T | Front pass |
|---|---|---|---|---|---|---|
| pattern_reversal | pattern_standalone | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_candles | pattern_standalone | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_trend | pattern_standalone | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_support | pattern_standalone | 1/1 | 0/1 | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_overall_bias | pattern_standalone | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_all_bullish | pattern_standalone | 0/0 | 0/1 | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_high_conf60 | pattern_standalone | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_move | history_standalone | 0/1 | 0/0 | 0/2 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_size | history_standalone | 0/1 | 0/0 | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_hour | history_standalone | 1/10 | 0/1 | 0/2 | 0/3 | 0/1 | 0/0 | 0/0 | 0/0 | False |
| history_spread | history_standalone | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_capacity | history_standalone | 0/0 | 0/1 | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_combo | history_standalone | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_bearish_veto | pattern_veto | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| pattern_bullish_required | pattern_veto | 0/3 | 0/1 | 1/5 | 0/1 | 1/3 | 0/0 | 0/0 | 0/0 | False |
| history_hour_veto | history_veto | 0/0 | 0/2 | 0/4 | 0/1 | 1/2 | 0/0 | 0/0 | 0/0 | False |
| history_hour_up_veto | history_veto | 1/7 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_spread_veto | history_veto | 1/4 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_usual_low_veto | history_veto | 0/6 | 0/2 | 1/8 | 0/2 | 1/7 | 0/0 | 0/0 | 0/0 | False |
| history_move_veto | history_veto | 1/4 | 0/1 | 1/2 | 0/0 | 1/6 | 0/0 | 0/0 | 0/0 | False |
| history_capacity_veto | history_veto | 0/5 | 0/2 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |
| history_combo_veto | history_veto | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | False |

## Back-tape strict unseen test (224 days, 1 Jan-12 Aug)
| Candidate | Tier | Wins | Paths | Path WR | Trades | Trade WR | Unfinished trade WR |
|---|---|---:|---:|---:|---:|---:|---:|
| history_move_veto | 1k | 145 | 1768 | 0.0820 | 42850 | 0.6243 | 0.4870 |
| history_move_veto | 10k | 194 | 1691 | 0.1147 | 59421 | 0.7880 | 0.8132 |
| history_move_veto | 25k | 145 | 278 | 0.5216 | 43597 | 0.8740 | 0.8495 |
| history_move_veto | 100k | 0 | 0 | 0.0000 | 0 | 0.0000 | 0.8644 |
| history_hour | 1k | 5 | 1937 | 0.0026 | 89571 | 0.6104 | 0.6074 |
| history_hour | 10k | 0 | 1685 | 0.0000 | 108558 | 0.6627 | 0.5812 |
| history_hour | 25k | 0 | 606 | 0.0000 | 99096 | 0.6932 | 0.5484 |
| history_hour | 100k | 0 | 34 | 0.0000 | 20099 | 0.6805 | 0.6715 |
| pattern_support | 1k | 0 | 295 | 0.0000 | 10779 | 0.5941 | 0.7226 |
| pattern_support | 10k | 0 | 141 | 0.0000 | 10650 | 0.6784 | 0.7378 |
| pattern_support | 25k | 0 | 25 | 0.0000 | 1371 | 0.6681 | 0.7232 |
| pattern_support | 100k | 0 | 0 | 0.0000 | 0 | 0.0000 | 0.7203 |
| pattern_bullish_required | 1k | 153 | 1517 | 0.1009 | 46765 | 0.6457 | 0.8006 |
| pattern_bullish_required | 10k | 178 | 1835 | 0.0970 | 71229 | 0.8019 | 0.8236 |
| pattern_bullish_required | 25k | 196 | 404 | 0.4851 | 63996 | 0.8786 | 0.8346 |
| pattern_bullish_required | 100k | 0 | 0 | 0.0000 | 0 | 0.0000 | 0.8651 |

Pass bar: front wins > 0 in both learned and tune at 1k; back unseen path win rate > 0.50 and trade win rate > 0.75. All candidates failed front; the best front candidate (`history_move_veto`) also failed back 1k (62.43% trade WR, 8.20% path WR).
