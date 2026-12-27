# Phase 1 sequence tests S5 (back tape)

- Created: 2026-12-21T18:52:32.671580+00:00
- Spec: `sequence_S5_back.json`
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71 locked=False).
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Shuffle control: 20 runs; permute whole UTC day blocks inside tune half and test half, stitch at previous close, compare test-half mean net % to the shuffle max.
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. No promotion.

## S5 — Floor and fee reserve check before pick vs after pick: fewer broken floors, fewer fee-negative trades?

| Variant | Tier | Trades | Win % | Mean net % | Tune half % (n) | Test half % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle max test % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| reserve_before_pick | 1k | 0 | 0.0 | 0.0 | 0.0 (0) | 0.0 (0) | 0/4 | False | 0/0 | 1000.0 | 0.0 | False |
| reserve_before_pick | 10k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1948/12127 | 9365.51 | None | None |
| reserve_before_pick | 25k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1004/4317 | 23949.81 | None | None |
| reserve_before_pick | 100k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 105/633 | 96725.13 | None | None |
| reserve_after_pick | 1k | 5320 | 81.97 | -0.0409 | -0.1028 (2915) | 0.0342 (2405) | 1/4 | False | 2391/20484 | 900.16 | 0.1291 | False |
| reserve_after_pick | 10k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1948/12127 | 9365.51 | None | None |
| reserve_after_pick | 25k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1004/4317 | 23949.81 | None | None |
| reserve_after_pick | 100k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 105/633 | 96725.13 | None | None |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle runs | Real test half % | Shuffle max % | Beats shuffle |
|---|---|---|---|---:|---|---|---|
| reserve_before_pick | False | 1k.half1_trades<10, 1k.half1_mean_net_pct<=0, 1k.half2_trades<10, 1k.half2_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | 0.0 | 20 | 0.0 | 0.0 | False |
| reserve_after_pick | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0809 | 20 | 0.0342 | 0.1291 | False |

- reserve_before_pick: tune half 0 trades 0.0%, test half 0 trades 0.0%, beats shuffle=False; metrics={"cushion_usd": 30.0, "fee_ok": true, "fee_usd": 0.8, "floor_ok": false, "gated_entries": 5320, "reserve_check_pass": false, "worst_loss_usd": 50.0}.
- reserve_after_pick: tune half 2915 trades -0.1028%, test half 2405 trades 0.0342%, beats shuffle=False; metrics={"check_timing": "after pick (contest floor and fee exit)", "gated_entries": 0, "reserve_check_pass": null}.
- Best by test-half mean net: reserve_after_pick.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after S8 shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
