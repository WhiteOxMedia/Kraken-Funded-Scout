# Phase 1 sequence tests S7 (back tape)

- Created: 2026-12-21T18:55:11.265677+00:00
- Spec: `sequence_S7_back.json`
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71 locked=False).
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Shuffle control: 20 runs; permute whole UTC day blocks inside tune half and test half, stitch at previous close, compare test-half mean net % to the shuffle max.
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. No promotion.

## S7 — Push chain order: generate, validate, deliver, ledger write, console: no orphan push, no ledger gap?

| Variant | Tier | Trades | Win % | Mean net % | Tune half % (n) | Test half % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle max test % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current_order | 1k | 5320 | 81.97 | -0.0409 | -0.1028 (2915) | 0.0342 (2405) | 1/4 | False | 2391/20484 | 900.16 | 0.1155 | False |
| current_order | 10k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1948/12127 | 9365.51 | None | None |
| current_order | 25k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1004/4317 | 23949.81 | None | None |
| current_order | 100k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 105/633 | 96725.13 | None | None |
| deliver_before_validate | 1k | 6094 | 80.98 | -0.0919 | -0.1567 (3360) | -0.0123 (2734) | 1/4 | False | 2732/29800 | 901.6 | 0.0632 | False |
| deliver_before_validate | 10k | 6094 | 80.98 | -0.0919 | -0.1567 (3360) | -0.0123 (2734) | 1/4 | False | 1716/13948 | 9372.95 | None | None |
| deliver_before_validate | 25k | 6094 | 80.98 | -0.0919 | -0.1567 (3360) | -0.0123 (2734) | 1/4 | False | 788/6275 | 23867.07 | None | None |
| deliver_before_validate | 100k | 6094 | 80.98 | -0.0919 | -0.1567 (3360) | -0.0123 (2734) | 1/4 | False | 75/1076 | 96688.88 | None | None |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle runs | Real test half % | Shuffle max % | Beats shuffle |
|---|---|---|---|---:|---|---|---|
| current_order | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0809 | 20 | 0.0342 | 0.1155 | False |
| deliver_before_validate | False | 1k.half1_mean_net_pct<=0, 1k.half2_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.1319 | 20 | -0.0123 | 0.0632 | False |

- current_order: tune half 2915 trades -0.1028%, test half 2405 trades 0.0342%, beats shuffle=False; metrics={"chain_order": "current_order", "console_rows": 5320, "delivered": 5320, "generated": 6094, "ledger_gaps": 0, "ledger_rows": 5320, "orphan_pushes": 0, "validated": 5320}.
- deliver_before_validate: tune half 3360 trades -0.1567%, test half 2734 trades -0.0123%, beats shuffle=False; metrics={"chain_order": "deliver_before_validate", "console_rows": 5320, "delivered": 6094, "generated": 6094, "ledger_gaps": 0, "ledger_rows": 5320, "orphan_pushes": 774, "validated": 5320}.
- Best by test-half mean net: current_order.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after S8 shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
