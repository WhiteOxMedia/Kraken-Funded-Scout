# Funded $100,000 10-slot paper book (2026-12-23)

- Book key: `watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180`
- Plan: Kraken Funded $100,000 from day one, 10 slots of $10,000 on 13 coins
- Coins (13): XRPUSD, SOLUSD, HYPEUSD, SUIUSD, AVAXUSD, UNIUSD, ADAUSD, NEARUSD, TAOUSD, TRXUSD, BTCUSD, ETHUSD, ZECUSD
- Entry: +2.5% close move over 24 minutes; signal on a closed 1m bar; enter at the next 1m bar open
- Exit: goal +5.0%, stop -1.0%, hold 180 minutes (stop first on a same-bar tie)
- Re-arm: next bar open after close, only if the +2.5%/24m signal is still on
- Funded rule: principal $100,000; payout target $124,000 (+24%); paycheck $12,000 (12%); cushion $12,000 (12%); loss line $97,000 ($3,000 under start); $1,000 fee only when a challenge is lost and restarted
- Start: newest closed 1m bar 2026-12-23T07:09:00+00:00 (ts 1798009740), started 2026-12-23T07:10:34+00:00; forward only; no old tape seed
- First recorded state: balance $100,000.00, challenge #1, 10 free slots, 0 open, 0 closed trades, 0 paychecks, $0 fees
- Flags: paper_only true, sent false, phone_push false, live_config_changed false on every row
- Runner: `watch_list_funded100k_forward.py --loop --interval 15` (pid 42372)
- Files: `paper_forward_watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_state.json`, `paper_forward_watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_tally.json`, `paper_forward_watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_events.jsonl`, `watch_list_funded100k_forward_pass_rule_2026_12_23.md`

No live rule, contest, bot, console, Rainforest job or phone push path was changed.
