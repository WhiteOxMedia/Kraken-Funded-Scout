# Fast paper-forward pass rule (watch-list path, ZECUSD alone)

Written: 2026-12-23T02:53:15+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Book

- Book key: `watchpath_fast_zec_w24_x2p5_g1p5_s1_h180`
- Rail: ZECUSD (ZECUSD alone)
- Tally file: `paper_forward_watchpath_fast_zec_w24_x2p5_g1p5_s1_h180_tally.json`
- State file: `paper_forward_watchpath_fast_zec_w24_x2p5_g1p5_s1_h180_state.json`
- Events file: `paper_forward_watchpath_fast_zec_w24_x2p5_g1p5_s1_h180_events.jsonl`
- Runner: `watch_list_fast_zec_forward.py --loop`

## Rule (Anthony's fast rule)

- Entry signal: +2.5% close move over 24 minutes (close[t] >= close[t-24] * 1.025) on Kraken 1m bars.
- Watch row at the signal close. Wait up to 180 minutes for the watch net to reach +$0.10 (after the coin's own round-trip spread cost).
- Enter at the push price (bar open above the level, else the push level).
- Exit: goal +1.50% (+ entry * 1.015), stop -1.00% (entry * 0.99), hold 180 minutes (scan bars 1..180 after entry; stop first on a same-minute tie; timeout at the close of the 180th bar).
- Size: one position, full $1,000 slot.
- Slot rule: full $1,000 slot; one position; ZECUSD alone.
- Cost: own coin round-trip spread from `spread_table.json`, charged once on exit.

## Expected comparison (tests by Rambo, whole year 2026-01-01..2026-12-23)

- Corrected $1,000 funded principal; Anthony's real money rule.
- ZEC alone: 13 paychecks, 1.111 a month, net $1,008 after fees.
- Three-coin set: 10 paychecks, 0.855 a month, net $500.
- Candidate +3.5%/48m entry lost: 11 paychecks, 0.940 a month, net $896.
- This book keeps the entry that runs now (+2.5%/24m).

## Status

- Recording only: no phone push of any kind. `paper_only:true`, `sent:false`, `phone_push:false`, `live_config_changed:false`.
- No live rule, bot, collector, scanner or phone push path is changed.
