# Phase 1 sequence tests S8 (back tape)

- Created: 2026-12-21T18:49:57.115796+00:00
- Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days). Exits are clipped at the unseen end; holdout front days 92-122 are never read.
- Fixed rule: `racer_config.json` active_setting (rule 71, locked=False). S3/S4 use raw entry timing; S2 uses racer_coin_timing.json as the test input on purpose.
- Cost: flat 0.08% round trip on the Scout Funded path, charged once on exit (stress 0.12%).
- Fee-first bar: halves > 0 with >= 10 trades each and >= 3 of 4 quarters positive on tier 1k; all four tiers checked; tier 100k must trade and be positive. Shuffled control is required and checked here. No promotion without live forward proof.

## S8 — Is the gain of the best sequence real or luck?

| Variant | Tier | Trades | Win % | Mean net % | Half 1 % (n) | Half 2 % (n) | Q positive | Gate | Contest wins/paths | Contest worst $ | Shuffle mean net % | Beats shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| real | 1k | 6332 | 81.59 | -0.0179 | -0.0346 (3477) | 0.0024 (2855) | 2/4 | False | 1727/21877 | 909.23 | - | False |
| real | 10k | 6546 | 81.78 | -0.0097 | -0.0153 (3605) | -0.0027 (2941) | 2/4 | False | 1443/13807 | 9291.13 | - | - |
| real | 25k | 6546 | 81.78 | -0.0097 | -0.0153 (3605) | -0.0027 (2941) | 2/4 | False | 703/6654 | 23964.2 | - | - |
| real | 100k | 6546 | 81.78 | -0.0097 | -0.0153 (3605) | -0.0027 (2941) | 2/4 | False | 200/1435 | 96747.39 | - | - |
| shuffle_20261221 | 1k | 6332 | 82.69 | -0.0172 | -0.1025 (3477) | 0.0866 (2855) | 3/4 | False | 2645/16261 | 913.82 | - | - |
| shuffle_20261221 | 10k | 6546 | 83.13 | -0.0033 | -0.0288 (3605) | 0.028 (2941) | 3/4 | False | 2006/16170 | 9379.76 | - | - |
| shuffle_20261221 | 25k | 6546 | 83.13 | -0.0033 | -0.0288 (3605) | 0.028 (2941) | 3/4 | False | 1266/10118 | 23975.04 | - | - |
| shuffle_20261221 | 100k | 6546 | 83.13 | -0.0033 | -0.0288 (3605) | 0.028 (2941) | 3/4 | False | 403/2125 | 96721.51 | - | - |
| shuffle_20261222 | 1k | 6332 | 82.38 | -0.0442 | -0.0739 (3477) | -0.0081 (2855) | 2/4 | False | 2337/13821 | 913.48 | - | - |
| shuffle_20261222 | 10k | 6546 | 82.72 | -0.0121 | -0.0261 (3605) | 0.0051 (2941) | 2/4 | False | 2029/15734 | 9358.96 | - | - |
| shuffle_20261222 | 25k | 6546 | 82.72 | -0.0121 | -0.0261 (3605) | 0.0051 (2941) | 2/4 | False | 1285/9413 | 23949.45 | - | - |
| shuffle_20261222 | 100k | 6546 | 82.72 | -0.0121 | -0.0261 (3605) | 0.0051 (2941) | 2/4 | False | 256/2138 | 96708.15 | - | - |
| shuffle_20261223 | 1k | 6332 | 81.89 | -0.0464 | -0.1024 (3477) | 0.0217 (2855) | 3/4 | False | 2481/19467 | 917.96 | - | - |
| shuffle_20261223 | 10k | 6546 | 82.69 | -0.0268 | -0.0695 (3605) | 0.0255 (2941) | 2/4 | False | 1833/10638 | 9361.19 | - | - |
| shuffle_20261223 | 25k | 6546 | 82.69 | -0.0268 | -0.0695 (3605) | 0.0255 (2941) | 2/4 | False | 1067/8075 | 23967.37 | - | - |
| shuffle_20261223 | 100k | 6546 | 82.69 | -0.0268 | -0.0695 (3605) | 0.0255 (2941) | 2/4 | False | 390/2282 | 96713.73 | - | - |

| Variant | Fee-first bar | Failing cells | Stress mean % (1k) | Shuffle check | Verdict |
|---|---|---|---|---|---|
| real | False | 1k.half1_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0579 | False | FAIL |
| shuffle_20261221 | False | 1k.half1_mean_net_pct<=0, 100k.mean_net_pct<=0 | -0.0572 | None | control |
| shuffle_20261222 | False | 1k.half1_mean_net_pct<=0, 1k.half2_mean_net_pct<=0, 1k.quarters_positive<3, 100k.mean_net_pct<=0 | -0.0842 | None | control |
| shuffle_20261223 | False | 1k.half1_mean_net_pct<=0, 100k.mean_net_pct<=0 | -0.0864 | None | control |

- Chosen sequence: S2 memory_before_pick (best ranked: S2 memory_before_pick; replayable=True).
- Shuffle: same entry count per coin per UTC day, random minute inside that day, same exits, risk, gate and cost; seeds=[20261221, 20261222, 20261223].
- Tier 1k: real -0.017882% vs shuffle mean -0.035964% (min -0.04644%, max -0.017234%); beats mean=True, beats every shuffle=False.
- Tier 10k: real -0.009655% vs shuffle mean -0.014063% (min -0.026832%, max -0.003261%); beats mean=True, beats every shuffle=False.
- Tier 25k: real -0.009655% vs shuffle mean -0.014063% (min -0.026832%, max -0.003261%); beats mean=True, beats every shuffle=False.
- Tier 100k: real -0.009655% vs shuffle mean -0.014063% (min -0.026832%, max -0.003261%); beats mean=True, beats every shuffle=False.
- Beats its shuffle: False. Fee-first bar: False. Verdict: FAIL.
- This test did not beat its shuffle. It is a FAIL.

## Limits

- This is simulation only. No live rule, book, bot, console or `active_setting` changes.
- Rule 71 stays locked. A sequence change is promoted only after the fee-first bar, shuffled control and live forward proof.
- 1-minute OHLC bars cannot show the order inside a bar. stop_first is the conservative tie fill.
- S8 ranks the best available S1/S2/S5/S6/S7 result in `sweep_out/` at run time. S5-S7 results from Rambo are used only if they are present.
