# AIXBTUSD eighth paper book

- Book: `family_rel2_aixbtusd` (`family_rel2_aixbtusd_funded`)
- Coin: AIXBTUSD, relative 2, hold 48h, trail 3%
- Setting: 1h 4h up; dip off prior hour high 2%; first higher low; stop under pullback low; goal 3%; trail 3.0%; stop pullback low
- Size: $1,000, funded-only 0.04% per side
- Flags: paper_only true, sent false, phone_push false, live_config_changed false
- Source: near_miss_push_2026_12_21.json; funded tune +26.71 (66 trades), test +277.80 (27 trades), shuffle max 235.76, repeat true

The runner reads this book from `BOOKS` in `family_rel_paper_books.py` and writes the AIXBTUSD state, events, tally, and heartbeat in the same loop as the other seven.
