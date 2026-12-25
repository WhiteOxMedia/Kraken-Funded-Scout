# Phase 1 sequence tests S6 (back tape)

- Created: 2026-12-21T18:53:39.143321+00:00
- Spec: `sequence_S6_back.json`
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71 locked=False).
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Shuffle control: 20 runs; permute whole UTC day blocks inside tune half and test half, stitch at previous close, compare test-half mean net % to the shuffle max.
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. No promotion.

## S6 — Overwatch tune cadence: each trade, daily, weekly: better forward numbers without overfit?

| Variant | Tier | Trades | Win % | Mean net % | Tune half % (n) | Test half % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle max test % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| each_trade | 1k | 2342 | 82.45 | -0.0394 | -0.0866 (1367) | 0.0269 (975) | 1/4 | False | 1568/13481 | 920.99 | 0.1801 | False |
| each_trade | 10k | 2193 | 82.35 | -0.0255 | -0.0916 (1234) | 0.0597 (959) | 1/4 | False | 918/7265 | 9416.23 | None | None |
| each_trade | 25k | 2193 | 82.35 | -0.0255 | -0.0916 (1234) | 0.0597 (959) | 1/4 | False | 347/2828 | 23946.87 | None | None |
| each_trade | 100k | 2193 | 82.35 | -0.0255 | -0.0916 (1234) | 0.0597 (959) | 1/4 | False | 0/108 | 96747.73 | None | None |
| daily | 1k | 2318 | 82.7 | -0.0282 | -0.0741 (1355) | 0.0363 (963) | 1/4 | False | 1438/12175 | 922.69 | 0.1531 | False |
| daily | 10k | 2130 | 81.55 | -0.0712 | -0.175 (1190) | 0.0603 (940) | 1/4 | False | 983/8435 | 9416.23 | None | None |
| daily | 25k | 2130 | 81.55 | -0.0712 | -0.175 (1190) | 0.0603 (940) | 1/4 | False | 231/2460 | 23988.45 | None | None |
| daily | 100k | 2130 | 81.55 | -0.0712 | -0.175 (1190) | 0.0603 (940) | 1/4 | False | 0/207 | 96747.73 | None | None |
| weekly | 1k | 2329 | 82.74 | -0.0224 | -0.0512 (1365) | 0.0185 (964) | 2/4 | False | 1482/12635 | 922.69 | 0.1665 | False |
| weekly | 10k | 2172 | 81.35 | -0.083 | -0.1846 (1253) | 0.0555 (919) | 1/4 | False | 807/7482 | 9416.23 | None | None |
| weekly | 25k | 2172 | 81.35 | -0.083 | -0.1846 (1253) | 0.0555 (919) | 1/4 | False | 171/1918 | 23988.45 | None | None |
| weekly | 100k | 2172 | 81.35 | -0.083 | -0.1846 (1253) | 0.0555 (919) | 1/4 | False | 0/192 | 96744.48 | None | None |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle runs | Real test half % | Shuffle max % | Beats shuffle |
|---|---|---|---|---:|---|---|---|
| each_trade | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0794 | 20 | 0.0269 | 0.1801 | False |
| daily | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0682 | 20 | 0.0363 | 0.1531 | False |
| weekly | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0624 | 20 | 0.0185 | 0.1665 | False |

- each_trade: tune half 1367 trades -0.0866%, test half 975 trades 0.0269%, beats shuffle=False; metrics={"cadence": "each_trade", "dropped": 2978, "kept": 2342, "records": 5320}.
- daily: tune half 1355 trades -0.0741%, test half 963 trades 0.0363%, beats shuffle=False; metrics={"cadence": "daily", "dropped": 3002, "kept": 2318, "records": 5320}.
- weekly: tune half 1365 trades -0.0512%, test half 964 trades 0.0185%, beats shuffle=False; metrics={"cadence": "weekly", "dropped": 2991, "kept": 2329, "records": 5320}.
- Best by test-half mean net: daily.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after S8 shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
