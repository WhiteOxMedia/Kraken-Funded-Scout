# Funded $100,000 10-slot paper-forward pass rule (watch-list path)

Written: 2026-12-23T07:10:34+00:00. Paper only; sent:false; phone_push:false; no live config change.

## Book

- Book key: `watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180`
- Model id: `funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_paper`
- Rail: XRPUSD, SOLUSD, HYPEUSD, SUIUSD, AVAXUSD, UNIUSD, ADAUSD, NEARUSD, TAOUSD, TRXUSD, BTCUSD, ETHUSD, ZECUSD (13 funded coins)
- Tally file: `paper_forward_watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_tally.json`
- State file: `paper_forward_watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_state.json`
- Events file: `paper_forward_watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180_events.jsonl`
- Runner: `watch_list_funded100k_forward.py --loop`
- Start: newest closed 1m bar on the live feed at first run; forward only; no old tape seed.

## Rule (surviving plan)

- Kraken Funded $100,000 from day one; principal $100,000.
- 10 slots of $10,000; one open trade per coin; at most 10 open trades.
- Entry signal: +2.5% close move over 24 minutes on 1m bars (close[t] >= close[t-24m] * 1.025), using closed bars only.
- Entry: the next 1m bar open for that coin after the signal bar close.
- Exit: goal +5.0% (entry x 1.05), stop -1.0% (entry x 0.99), hold 180 minutes (scan from the entry bar; stop first on a same-bar tie; timeout at the close of the 180th minute).
- Re-arm: after a slot's trade closes, the slot waits for the next bar open; it enters at that bar open only if the +2.5%/24m signal is still on at the last closed bar; else the slot becomes free.
- Cost: own coin round-trip spread from `spread_table.json`, charged once on exit.

## Funded rule

- Payout target: +24% of the $100,000 principal = $124,000.
- Paycheck: 12% of principal = $12,000 on each payout target hit.
- Cushion: keep 12% = $12,000; account continues at $112,000 after the paycheck.
- Loss line: $3,000 under the start = $97,000 (closed balance and worst open mark).
- Fee: $1,000 only when a challenge is lost and restarted at $100,000.

## Status

- Recording only: no phone push of any kind. `paper_only:true`, `sent:false`, `phone_push:false`, `live_config_changed:false` on every row.
- No live rule, bot, collector, scanner, console, Rainforest job or phone push path is changed.
