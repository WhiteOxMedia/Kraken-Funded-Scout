# AVAX dip paper-forward pass rule (watch-list path)

Updated: 2026-12-22 (Anthony-approved change: hold 90 minutes, book restarted at $1,000). Paper only; sent:false; phone_push:false; no live config change.

- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90`
- Tally file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90_tally.json`
- State file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90_state.json`
- Events file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90_events.jsonl`
- Pause note: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90_PAUSE_NOTE.md`

## Previous book (kept as its record, not deleted)

- Book key: `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60` (60-minute hold, started 2026-12-21T22:10:52+00:00, 0 trades).
- Its tally, state and events files are kept unchanged.

## Rule (from the forecast sheet, updated hold)

- Pair: AVAX/USD (AVAXUSD) on Kraken 1m bars.  One position only.
- Entry: close <= close 15 minutes ago * 0.975 (2.5% drop). Track the lowest 1m close; turn up when a close >= low * 1.00625 (0.625% pullback). Push/entry at the open of the next 1m bar; that next open is the push price.
- Exit: goal +5% (+ entry * 1.05), stop -2% (entry * 0.98), hold 90 minutes (scan bars 1..90 after entry; stop first on a same-minute tie; timeout at the close of the 90th bar).
- Size: one position, order = min($1,000 slot, 0.05 * balance / 0.02). At $1,000 balance the order is $1,000.
- Cost: 0.08% round trip, charged once on exit.

## Red flags (pause book, write a note, no push)

- 3 losing trades in a row.
- $50 drop from peak equity (marked or realised).
- More than 8 trades in a seven-day window (a 9th entry is blocked).

A pause is not auto-cleared.  The open position, if any, keeps its own goal/stop/hold exit; no new pushes or entries are made while paused.

## Expected comparison (forecast sheet, 224-day main tape)

- About 1.03 trades a week.
- 69.7% wins.
- Average win $16.29; average loss $10.66.
- Median 70 days to +12% from $1,000.
