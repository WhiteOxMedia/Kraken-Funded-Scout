# Fast paper-forward pass rule (watch-list path, ZEC/SUI/NEAR)

Written: 2026-12-23T02:39:45+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Book

- Book key: `watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180`
- Rail: ZECUSD, SUIUSD, NEARUSD (tie order ZECUSD, SUIUSD, NEARUSD)
- Tally file: `paper_forward_watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180_tally.json`
- State file: `paper_forward_watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180_state.json`
- Events file: `paper_forward_watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180_events.jsonl`
- Runner: `watch_list_fast_zec_sui_near_forward.py --loop`

## Rule (Anthony's fast rule)

- Entry signal: +2.5% close move over 24 minutes (close[t] >= close[t-24] * 1.025) on Kraken 1m bars.
- Watch row at the signal close. Wait up to 180 minutes for the watch net to reach +$0.10 (after the coin's own round-trip spread cost).
- Enter at the push price (bar open above the level, else the push level).
- Exit: goal +1.50% (+ entry * 1.015), stop -1.00% (entry * 0.99), hold 180 minutes (scan bars 1..180 after entry; stop first on a same-minute tie; timeout at the close of the 180th bar).
- Size: one position, full $1,000 slot.
- Slot rule: earliest push takes the slot. On an exact same-time tie, ZECUSD goes first, then SUIUSD, then NEARUSD.
- Cost: own coin round-trip spread from `spread_table.json`, charged once on exit.

## Expected comparison (tests by Rambo, 356 days 2026-01-01..2026-12-23)

- 10 paychecks.
- Net $740.95 after fees.
- Held in 3 of 4 quarters (Q1 2026 failed).

## Status

- Recording only: no phone push of any kind. `paper_only:true`, `sent:false`, `phone_push:false`, `live_config_changed:false`.
- No live rule, bot, collector, scanner or phone push path is changed.
