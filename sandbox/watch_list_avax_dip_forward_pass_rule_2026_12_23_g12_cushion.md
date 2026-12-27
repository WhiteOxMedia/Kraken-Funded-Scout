# AVAX dip paper-forward pass rule (watch-list path, goal 12 + cushion)

Written: 2026-12-23T01:55:20+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Previous books kept as records (not deleted, not run)

- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90` (goal 5%, hold 90m, 0 trades).
- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60` (goal 5%, hold 60m, 0 trades).

- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion`
- Tally file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion_tally.json`
- State file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion_state.json`
- Events file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion_events.jsonl`
- Pause note: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion_PAUSE_NOTE.md`

## Rule (from the forecast sheet)

- Pair: AVAX/USD (AVAXUSD) on Kraken 1m bars.  One position only.
- Entry: close <= close 15 minutes ago * 0.975 (2.5% drop). Track the lowest 1m close; turn up when a close >= low * 1.00625 (0.625% pullback). Push/entry at the open of the next 1m bar; that next open is the push price.
- Exit: goal +12% (+ entry * 1.12), stop -2% (entry * 0.98), hold 90 minutes (scan bars 1..90 after entry; stop first on a same-minute tie; timeout at the close of the 90th bar).
- Size: one position, cushion slot: full $1,000 slot while balance > $990; half $500 slot at $990 or below (floor is $970).
- Cost: 0.08% round trip, charged once on exit.

## Red flags (pause book, write a note, no push)

- 3 losing trades in a row.
- $50 drop from peak equity (marked or realised).
- More than 8 trades in a seven-day window (a 9th entry is blocked).

A pause is not auto-cleared.  The open position, if any, keeps its own goal/stop/hold exit; no new pushes or entries are made while paused.

## Expected comparison (263-start-day tests 2026-12-23)

- Goal 12% + cushion: 171/263 passes, median 56.25 days, mean net $120.01, 5 floor touches.
- Goal 12% full slot: 170/263 passes, median 55.75 days, mean net $119.52, 6 floor touches.
- Old goal 5% record: 170/263 passes, median 75.26 days, mean net $118.00, 6 floor touches.
- Old forecast sheet: about 1.03 trades a week, 69.7% wins, average win $16.29, average loss $10.66.
