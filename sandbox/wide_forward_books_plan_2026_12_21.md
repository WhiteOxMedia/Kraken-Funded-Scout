# Wide hunt forward books plan

Generated: 2026-12-21T20:21:14+00:00

Survivors: 7

| key | coin | family | push | window | trail | conf | thin | tune net (n) | test net (n) | shuffle max | stage |
|---|---|---|---:|---|---|---|---:|---:|---:|---:|---|
| `wide_avax_hump_p010_w90_rule_c40` | AVAXUSD | hump | $0.10 | 90m | rule | 40% | no | $6.62 (4) | $69.54 (12) | $41.00 | 4_confidence |
| `wide_btc_hump_p100_wconsole_rule_cnone` | BTCUSD | hump | $1.00 | console | rule | off | no | $61.44 (33) | $113.81 (21) | $111.27 | 1_push |
| `wide_eth_dip_p025_w90_none_cnone` | ETHUSD | dip | $0.25 | 90m | none | off | no | $202.11 (78) | $255.86 (71) | $213.85 | 3_trail |
| `wide_hbar_dip_p050_w90_none_cnone` | HBARUSD | dip | $0.50 | 90m | none | off | no | $165.05 (79) | $100.38 (35) | $34.94 | 3_trail |
| `wide_pump_dip_p100_w60_none_c40` | PUMPUSD | dip | $1.00 | 60m | none | 40% | no | $87.06 (13) | $8.47 (10) | $-2.03 | 4_confidence |
| `wide_sol_dip_p100_w120_rule_cnone` | SOLUSD | dip | $1.00 | 120m | rule | off | no | $295.75 (83) | $245.65 (73) | $222.41 | 3_trail |
| `wide_uni_hump_p100_w180_rule_c30` | UNIUSD | hump | $1.00 | 180m | rule | 30% | no | $28.18 (13) | $115.17 (29) | $71.35 | 4_confidence |

Forward process uses the same watch-list runner with a separate PID, tally, log and pass-rule file. It does not touch the eight family books or the three earlier watch-path books. Paper only: sent=false, phone_push=false.

Pass rule: after at least 20 closed trades, both halves of closed trades must pay, and net per closed trade must beat the backtest 20-shuffle test maximum per trade. Three consecutive losing trades -> watch_list only, size_enabled=false.
