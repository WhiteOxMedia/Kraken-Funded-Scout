# WIFUSD seventh paper book

- Book: `family_rel5_wifusd` (`family_rel5_wifusd_funded`)
- Coin: WIFUSD, relative 5
- Setting: 1h rise-dip-rise hump 2.3%; stop under dip low; goal 3%; trail 2.0%; stop dip low
- Size: $1,000, funded-only 0.04% per side
- Flags: paper_only true, sent false, phone_push false, live_config_changed false
- Source: new_coins_gate_fix_2026_12_21.json; funded tune +87.30 (13 trades), test +221.11 (12 trades), shuffle max 191.93, repeat true

The runner reads this book from `BOOKS` in `family_rel_paper_books.py` and writes the WIFUSD state, events, tally, and heartbeat in the same loop as the other six.
