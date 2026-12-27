# Phase 1 sequence tests S8 (back tape)

- Created: 2026-12-21T19:18:04.973610+00:00
- Spec: `sequence_S8_back.json`
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71 locked=False).
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Shuffle control: 20 runs; permute whole UTC day blocks inside tune half and test half, stitch at previous close, compare test-half mean net % to the shuffle max.
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. No promotion.

## S8 — Shuffled control for the best sequence: is the gain real or luck?

| Variant | Tier | Trades | Win % | Mean net % | Tune half % (n) | Test half % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle max test % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| best_sequence | 1k | 2318 | 82.7 | -0.0282 | -0.0741 (1355) | 0.0363 (963) | 1/4 | False | 1438/12175 | 922.69 | 0.1845 | False |
| best_sequence | 10k | 2130 | 81.55 | -0.0712 | -0.175 (1190) | 0.0603 (940) | 1/4 | False | 983/8435 | 9416.23 | None | None |
| best_sequence | 25k | 2130 | 81.55 | -0.0712 | -0.175 (1190) | 0.0603 (940) | 1/4 | False | 231/2460 | 23988.45 | None | None |
| best_sequence | 100k | 2130 | 81.55 | -0.0712 | -0.175 (1190) | 0.0603 (940) | 1/4 | False | 0/207 | 96747.73 | None | None |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle runs | Real test half % | Shuffle max % | Beats shuffle |
|---|---|---|---|---:|---|---|---|
| best_sequence | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0682 | 20 | 0.0363 | 0.1845 | False |

- best_sequence: tune half 1355 trades -0.0741%, test half 963 trades 0.0363%, beats shuffle=False; metrics={"cadence": "daily", "chosen_from": {"from_result": "sequence_S6_back_result.json", "test": "S6", "test_half_mean_net_pct": 0.0363, "variant": "daily"}, "dropped": 3002, "kept": 2318, "records": 5320}.
- Best by test-half mean net: best_sequence.
- Chosen sequence: {"from_result": "sequence_S6_back_result.json", "test": "S6", "test_half_mean_net_pct": 0.0363, "variant": "daily"}.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after S8 shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
