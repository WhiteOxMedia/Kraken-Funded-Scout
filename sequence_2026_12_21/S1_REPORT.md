# Phase 1 sequence tests S1 (back tape)

- Created: 2026-12-21T18:46:31.603605+00:00
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71, locked=False). S3/S4 use raw entry timing; S2 uses racer_coin_timing.json as the test input on purpose.
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. Shuffled control is required and checked here. No promotion without live forward proof.

## S1 — Does a gate before the pick give the same entries with less work?

| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | Half 2 % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle mean net % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pick_before_gate | 1k | 5320 | 81.97 | -0.0409 | -0.1028 (2915) | 0.0342 (2405) | 1/4 | False | 2391/20484 | 900.16 | 0.0633 | False |
| pick_before_gate | 10k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1948/12127 | 9365.51 | 0.0756 | False |
| pick_before_gate | 25k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1004/4317 | 23949.81 | 0.0756 | False |
| pick_before_gate | 100k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 105/633 | 96725.13 | 0.0756 | False |
| gate_before_pick | 1k | 5320 | 81.97 | -0.0409 | -0.1028 (2915) | 0.0342 (2405) | 1/4 | False | 2391/20484 | 900.16 | 0.0633 | False |
| gate_before_pick | 10k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1948/12127 | 9365.51 | 0.0756 | False |
| gate_before_pick | 25k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 1004/4317 | 23949.81 | 0.0756 | False |
| gate_before_pick | 100k | 5570 | 82.19 | -0.0304 | -0.0986 (3050) | 0.0522 (2520) | 1/4 | False | 105/633 | 96725.13 | 0.0756 | False |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle check | Verdict |
|---|---|---|---|---|---|
| pick_before_gate | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0809 | False | FAIL |
| gate_before_pick | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0809 | False | FAIL |

- pick_before_gate: current: pick the next entry, then check the entry gate; stream before gate=5320, gate rejected=0, pick stream=5320.
- gate_before_pick: gate the entry stream first, then pick only gated entries; stream before gate=5320, gate rejected=0, pick stream=5320.
- Answer: Same entries and same net. With fixed gate 'none', gating before the pick rejects no entries and saves no pick work.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after the fee-first bar, shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
- S8 ranks the best available S1/S2/S5/S6/S7 result in `sweep_out/` at run time. S5-S7 results from Rambo are used only if they are present.
