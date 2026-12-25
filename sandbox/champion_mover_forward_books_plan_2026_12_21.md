# Champion mover forward paper books plan

Generated: 2026-12-21T21:02:20+00:00

Survivors: 3

| key | coin | family | entry | exit | tune net (n) | test net (n) | shuffle max | shuffle/test trade |
|---|---|---|---|---|---:|---:|---:|---:|
| `champ_susd_dip_2pct_0p25pct_g3_s1p5_h120` | SUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $131.88 (493) | $291.07 (155) | $250.16 | $1.6139 |
| `champ_xrp_up_3pct_0p5pct_racer_exits` | XRPUSD | up | up 3% over 6h, then up 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $165.94 (88) | $93.57 (95) | $54.66 | $0.5754 |
| `champ_aixbt_dip_3pct_0p5pct_g3_s1p5_h60` | AIXBTUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $183.35 (391) | $124.71 (56) | $109.27 | $1.9512 |

Forward process uses the existing watch-list runner with separate PID, tally, log and pass-rule file. It does not touch the eight family books, the three earlier watch-path books, or the seven wide books.

Entry uses the exact champion mover thresholds selected on the tune half. Fixed exits use the selected fixed stop and hold; XRP uses the racer active exits. Contest cost is 0.08% round trip for these books. Paper only: sent=false, phone_push=false.

Pass rule: after at least 20 closed trades, both halves of closed trades must pay, and net per closed trade must beat the backtest 20-shuffle test maximum per trade. Three consecutive losing trades -> watch_list only, size_enabled=false.
