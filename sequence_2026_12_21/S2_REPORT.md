# Phase 1 sequence tests S2 (back tape)

- Created: 2026-12-21T18:48:02.416825+00:00
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71, locked=False). S3/S4 use raw entry timing; S2 uses racer_coin_timing.json as the test input on purpose.
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. Shuffled control is required and checked here. No promotion without live forward proof.

## S2 — Does coin memory before the pick avoid bad coins or cut winners?

| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | Half 2 % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle mean net % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| memory_after_pick | 1k | 4276 | 81.57 | -0.0466 | -0.0651 (2343) | -0.0242 (1933) | 1/4 | False | 1931/17291 | 907.11 | 0.0849 | False |
| memory_after_pick | 10k | 4478 | 81.84 | -0.033 | -0.0605 (2455) | 0.0003 (2023) | 2/4 | False | 1646/11995 | 9418.05 | 0.0258 | False |
| memory_after_pick | 25k | 4478 | 81.84 | -0.033 | -0.0605 (2455) | 0.0003 (2023) | 2/4 | False | 647/4370 | 23947.26 | 0.0258 | False |
| memory_after_pick | 100k | 4478 | 81.84 | -0.033 | -0.0605 (2455) | 0.0003 (2023) | 2/4 | False | 74/642 | 96734.36 | 0.0258 | False |
| memory_before_pick | 1k | 6332 | 81.59 | -0.0179 | -0.0346 (3477) | 0.0024 (2855) | 2/4 | False | 1727/21877 | 909.23 | -0.0172 | False |
| memory_before_pick | 10k | 6546 | 81.78 | -0.0097 | -0.0153 (3605) | -0.0027 (2941) | 2/4 | False | 1443/13807 | 9291.13 | -0.0033 | False |
| memory_before_pick | 25k | 6546 | 81.78 | -0.0097 | -0.0153 (3605) | -0.0027 (2941) | 2/4 | False | 703/6654 | 23964.2 | -0.0033 | False |
| memory_before_pick | 100k | 6546 | 81.78 | -0.0097 | -0.0153 (3605) | -0.0027 (2941) | 2/4 | False | 200/1435 | 96747.39 | -0.0033 | False |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle check | Verdict |
|---|---|---|---|---|---|
| memory_after_pick | False | 1k.half1_mean_net_pct<=0, 1k.half2_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0866 | False | FAIL |
| memory_before_pick | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0579 | False | FAIL |

- memory_after_pick: raw pick first, coin memory entry hours veto it after the pick; pick stream=5320, entries after memory=4276.
  Raw entries blocked by coin memory hours: 1044 trades, win 83.62%, mean net -0.0175% (873 winners). Allowed: 4276 trades, win 81.57%, mean net -0.0466%.
- memory_before_pick: coin memory shapes signals, wait and entry hours before the pick; pick stream=6332, entries after memory=6332.
  Raw entries blocked by coin memory hours: 1044 trades, win 83.62%, mean net -0.0175% (873 winners). Allowed: 4276 trades, win 81.57%, mean net -0.0466%.
- Answer: memory before pick minus memory after pick = 0.028693 percentage points at tier 1k. Raw entries blocked by coin memory hours: 1044 trades, win 83.62%, mean net -0.0175% (873 winners). Allowed: 4276 trades, mean net -0.0466%. The block cuts some winners too.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after the fee-first bar, shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
- S8 ranks the best available S1/S2/S5/S6/S7 result in `sweep_out/` at run time. S5-S7 results from Rambo are used only if they are present.
