# AVAXUSD dip — tier, entry-time, depth and quarter checks

- Created: 2026-12-21T20:04:26.151445+00:00
- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.
- Tape: `race_bars_back.npz`, 224 unseen days (2026-01-01..2026-08-12). Cost 0.08% round trip, charged once on exit. Tune half = first 112 days, test half = second 112 days. 20 day-block shuffles, same rule and seed base.
- Setup: AVAXUSD dip, W15 X2.5% P0.25 G5% H60 (stop 2.5%).

## Tier test

Order notional is one contest slot from `racer_config.json` / `race_grid.TIERS`: $5,000 at 10k, 25k and 100k. Fee is the Funded 0.08% round trip at every tier. 10k uses the plain fill (next 1m open). 25k and 100k use the depth fill: the part of the order up to the bar's volume fills at the normal price; the excess fills at the entry bar high / exit bar low.

| Tier | Order $ | Fill | Tune net % (n) | Test net % (n) | Shuffle max % | Result | Reasons |
|---|---:|---|---|---|---|---|---|
| 10k | 5,000 | plain_open_fill | 0.7291 (29) | 1.1175 (19) | 0.8871 | PASS | - |
| 25k | 5,000 | depth_fill | 0.6799 (29) | 1.0415 (19) | 0.8081 | PASS | - |
| 100k | 5,000 | depth_fill | 0.6799 (29) | 1.0415 (19) | 0.8081 | PASS | - |

Note: 25k and 100k share the same $5,000 slot order size in the contest config, so their depth result is the same.

## Volume and depth data used

- The saved tape does contain AVAX volume: AVAXUSD_V (base AVAX units per minute), AVAXUSD_BV, AVAXUSD_SV, AVAXUSD_N and OK. Used AVAXUSD_V and AVAXUSD_C from race_bars_back.npz. The sandbox depth files (race_depth.json, depth_summary.json, depth_monthly.csv) cover Sep-Dec 2026 and are outside this Jan-Aug tape window, so they were not used for fills.
- AVAX traded bars in the 224-day tape: 170,924; bars with nonzero volume: 170,924.
- Base volume per traded bar: median 13.290292, dollar volume (V x close): median $112.89, p90 $3747.08, p99 $39587.19.
- Share of traded bars with dollar volume >= $5,000: 8.0%; >= $25,000: 1.6%; >= $100,000: 0.3%.
- Sandbox cross-check (`sandbox/race_depth.json`, 2026-08-13..2026-12-31 (outside this tape window)): AVAX median minute $393.99, p10 $14.78, share of minutes >= $5,000 15.7%, >= $25,000 3.2%.

## Entry time: 5-minute bar vs 1-minute bar

| Variant | Tune net % (n) | Test net % (n) | Shuffle max % | Test > shuffle |
|---|---|---|---|---|
| 1-minute entry bar (current setup) | 0.7291 (29) | 1.1175 (19) | 0.8871 | yes |
| 5-minute entry bar (5m bars for signal, entry, exits) | 0.1937 (15) | 1.1144 (11) | 1.1144 | no |
| 5-minute delayed entry (1m signal and 1m exits, entry at next 5-minute bar open) | 0.8377 (29) | 1.5761 (19) | 1.2102 | yes |

- Best test net: 5m delayed (1.5761%).
- 1-minute entry test net 1.1175% vs its shuffle max 0.8871%: above its shuffle.

## Quarterly split — original setting (1k percent trade)

| Quarter | Days | Trades | Mean net % | Sum net % | Pays |
|---|---|---|---|---|---|
| Q1 | 0-55 | 25 | 0.7601 | 19.0034 | yes |
| Q2 | 56-111 | 4 | 0.5354 | 2.1416 | yes |
| Q3 | 112-167 | 9 | 1.4538 | 13.0839 | yes |
| Q4 | 168-223 | 10 | 0.8149 | 8.1493 | yes |

- Quarters that pay: 4 of 4. Fee-first 3-of-4 quarter rule: pass.

