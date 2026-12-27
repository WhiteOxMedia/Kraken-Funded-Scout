# Live feeds, SUSD/AIXBT backfill, ETC drop, and AVAX dip forward book (2026-12-21)

## 1. Feeds

- Live 1-minute collector `kraken_scout/collect_1m.py` (PID 31008, `collect_1m.pid`) now loads `kraken_scout/pairs40.json` with 42 pairs, including **TRUMPUSD** and **ETCUSD**.
  - Both new pairs fetched 721 bars on the first pass and continued updating:
    - TRUMPUSD 1m: 731 rows, 2026-12-21 10:03 UTC -> 22:13 UTC (and live).
    - ETCUSD 1m: 731 rows, 2026-12-21 10:03 UTC -> 22:13 UTC (and live).
- SUSD and AIXBTUSD 1m + 5m backfill from Kraken public Trades (`SUSD` is the wire pair; `SUSDUSD` is rejected by Kraken):
  - Range: 2026-10-13 00:00 UTC through 2026-12-21 22:02 UTC (latest closed 1m at run end).
  - SUSD: 100,683 1m rows; 20,136 5m rows (5m through 21:55 UTC). 18,923 minutes had prints; quiet minutes carry prior close with volume 0 (same convention as the existing 5m cache).
  - AIXBTUSD: 100,683 backfilled 1m rows; 20,136 5m rows. Existing live AIXBTUSD 1m rows were kept; the dedicated feeder (`feed_aixbtusd_1m_2026_12_21.py`, PID 22660) keeps updating 1m to 22:13 UTC and beyond.
  - Backfill script: `backfill_susd_aixbt_1m5m_2026_12_21.py`; progress/coverage: `backfill_susd_aixbt_1m5m_2026_12_21_progress.json`.
- Feed status per coin:
  - **TRUMPUSD**: live 1m feed now (main collector).
  - **ETCUSD**: live 1m feed now (main collector); its champion book is dropped.
  - **AIXBTUSD**: live 1m feed (existing dedicated feeder) plus 1m/5m backfill from Oct 13.
  - **AVAXUSD**: live 1m feed (main collector; used by the AVAX forward book).
  - **SUSD**: 1m/5m history backfilled from Oct 13 to now; **still waits for a live 1m feed** (not added to the main collector or a dedicated feeder).

## 2. ETC champion book dropped

- Reason: ETC champion mover variant 2 passes by $3.16 (treated as noise); Anthony asked to drop that book and keep LDO and TRUMP.
- Kept champion books: XRP, LDO, TRUMP (restarted PID 4444, loop 15s, 3 books in combined tally).
- Dropped key: `champ_v2_etc_dip_1pct_1pct_cd60_g5_s1p5_h240_half_trail`.
- Archived files in `dropped_champion_books_2026_12_21/`; note in `champion_mover_etc_dropped_2026_12_21.md`; no active ETC state/tally/events remain in the sandbox.

## 3. AVAX dip paper-forward book (watch-list path)

- Book key: **`watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60`**
- Start time: **2026-12-21T22:10:52+00:00** (start bar 2026-12-21 22:09 UTC, AVAX 5.741).
- Runner: `watch_list_avax_dip_forward.py --loop --interval 15` (PID 1160 in `avax_dip_watch_list.pid`).
- Paper only: `sent:false`, `phone_push:false`, `paper_only:true`, no live config or order change.
- Tally file: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60_tally.json`
- State/events: `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60_state.json`, `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60_events.jsonl`
- Pause note path (written only if a red flag fires): `paper_forward_watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h60_PAUSE_NOTE.md`
- Rule: AVAXUSD 1m, 15m drop 2.5% (`close <= close 15m ago * 0.975`), track lowest 1m close, turn up at `low * 1.00625` (0.625%), push/entry at next 1m open at the push price; goal +5%, stop -2%, hold 60m (scan bars 1..60 after entry; stop first on tie; timeout at 60th bar close); one position; order `min($1,000 slot, 5% * balance / 2% stop)` = full $1,000 at $1,000 balance; 0.08% round-trip cost charged once at exit.
- Per-trade record fields: push time/price, entry time/price, exit time/price, reason, net, balance after, plus signal/watch time and low, notional, fees, loss streak, paper/sent flags.
- Red flags: 3 losses in a row; $50 drop from peak equity (marked or realised); more than 8 trades in a 7-day window (a 9th entry blocked). A red flag pauses the book, writes a note, and makes no push/entry; the pause is not auto-cleared.
- Expected comparison (from forecast sheet): about 1.03 trades/week, 69.7% wins, average win $16.29, average loss -$10.66, median 70 days to +12% from $1,000.
- Console panel: `http://127.0.0.1:8765/` section **"AVAX dip paper-forward book (watch-list path)"**; machine-readable at `http://127.0.0.1:8765/state.json` key `avax_dip_forward`. It reads the tally file above and shows status, settings, balance, stats vs expected, red flags, open position, and every trade row (push/entry/exit, price, reason, net, balance after). Console restarted as a single listener (PID 25488 at check time).
