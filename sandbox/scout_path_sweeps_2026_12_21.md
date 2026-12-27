# Scout own-path one-variable sweeps — eight validated rules — paper only

Run: 2026-12-21T18:41:51+00:00. Paper only. No live config, rule 71, or live bot file change. sent:false, phone_push:false, live_change:false.

## Method

- Same Scout watch-list path: read live `contest_watch.json` / `console_state.json` / `contest_account.json` read-only; sandbox watch book in memory; add row like console green-light auto-watch; price on every 5m bar with `contest_account.pnl_net_usd` / `spread_table.roundtrip_pct(pair)`; enter at push time and push price.
- All jobs use the fixed goal exit at 5% risk notional (`min($1000, $50 / stop_fraction)`), rule own stop, same hold cap. The previous report showed the racer ladder loses to this on 7 of 8 coins.
- Watch rows now expire at their console window. Job 1 uses the console row's own rotation window (60–180m). Jobs 2–4 use the selected fixed window. No push inside the window = no trade.
- Push figures tested: $0.10, $0.25, $0.50, $1.00. Windows tested: 60m, 90m, 120m, 180m. Trails tested: rule own vs none. Confidence floors tested: 30%, 40%, 50%.
- Watch-list confidence: the eight rules carry no confidence score. At each rule signal bar, the harness computes the console's own `strategy.evaluate_strategy` confidence on the last 200 1h candles (console default timeframe). The saved tapes have no volume, so volume is neutral (1.0). The rule supplies the buy direction; the confidence floor decides whether the green light adds a watch row. 40% is the console default min confidence; 30% is looser and 50% is stricter.
- Tune/test windows: same as before (tune 2026-01-01..2026-06-30, test 2026-07-01..2026-12-16); 20 day-block shuffles per setting; each setting is chosen on the tune half only. Tune selection requires at least 10 tune trades when available; otherwise highest tune net with trades.
- Survivor rule: tune net > 0 AND test net > 0 AND test net > shuffle test max at that same setting. Both halves must pay and the test must beat its shuffle.

### Version check (files on disk, hashes before and after)

| File | SHA-256 | mtime UTC |
|---|---|---|
| `app.py` | `3b136e22a8b3d0816742bda7d387d992b02695c2d0b9fad06f507c2a055ac18c` | 2026-12-21T17:54:47+00:00 (same) |
| `background_scanner.py` | `7c3f20246e8f495564908be39ebd31aaf24803d37b383c84fb3451e6836de6a7` | 2026-12-21T16:52:57+00:00 (same) |
| `racer_live.py` | `84141744959cc20bee08586b479790e0ed4d5089289fe4e8d605365880b90504` | 2026-12-21T17:54:45+00:00 (same) |
| `push_rule.py` | `3cf507b54b2077dbc601940275d66b151e0095d8245a3d00ab3ba49583dabc79` | 2026-12-11T20:17:31+00:00 (same) |
| `contest_account.py` | `48af6607de4aaf04a044660f6ef74e4236965d322150839dce3d58ae64f1a058` | 2026-12-20T16:24:23+00:00 (same) |
| `spread_table.py` | `726cceef66d77c9f53551919e6f2817afac7391738dba96a0d4f6a925cd7601a` | 2026-11-20T11:34:53+00:00 (same) |
| `racer_config.json` | `b9b8a55f0c773e07dc9622c9b0a306abb0a18ac9d27e10005ab6a424963877e3` | 2026-12-21T16:33:15+00:00 (same) |
| `console_state.json` | `792e1741bbba32caf09f063c921671853934d4edda135a86dc65c6102d0432d1` | 2026-12-01T18:28:31+00:00 (same) |
| `contest_account.json` | `0a7eece3e6e46cd1e02f4c3d15ab02baf986ed15028cadfb4efaefff1149ddd2` | 2026-12-21T18:34:20+00:00 (CHANGED) |
| `contest_watch.json` | `1ac55ce6eaf7b817e33f83b11b53ef96ead05aa45e2a5b580bedb5dd2c8b35ea` | 2026-12-21T18:35:02+00:00 (CHANGED) |
| `spread_table.json` | `aeb0c83806ab78390f395ce00004a93314b716ddb26386ab6382c5f8e01a554d` | 2026-12-21T13:44:29+00:00 (same) |

- Code/config files changed during run: none.
- Live state files updated by Scout during run (harness is read-only): contest_account.json, contest_watch.json.

## 1. Push figure sweep (console rotation window)

One variable: push figure. Watch row uses console rotation window (60–180m).

| Coin | Push | Tune net (trades) | Test net (trades) | Test shuffle max | Survivor | Tune-selected |
|---|---|---:|---:|---:|---|---|
| ETHUSD | $0.10 | $141.85 (82) | $324.17 (81) | $242.13 | **yes** |  |
| ETHUSD | $0.25 | $147.24 (80) | $330.97 (79) | $222.65 | **yes** | **best** |
| ETHUSD | $0.50 | $73.85 (78) | $317.04 (76) | $234.91 | **yes** |  |
| ETHUSD | $1.00 | $87.76 (73) | $347.23 (70) | $264.39 | **yes** |  |
| SOLUSD | $0.10 | $278.85 (93) | $242.61 (79) | $366.94 | no |  |
| SOLUSD | $0.25 | $280.74 (92) | $229.05 (77) | $359.72 | no |  |
| SOLUSD | $0.50 | $272.12 (83) | $242.41 (75) | $354.93 | no |  |
| SOLUSD | $1.00 | $282.60 (80) | $210.41 (72) | $331.59 | no | **best** |
| UNIUSD | $0.10 | $255.87 (84) | $213.19 (143) | $228.88 | no |  |
| UNIUSD | $0.25 | $249.90 (84) | $228.51 (142) | $234.99 | no |  |
| UNIUSD | $0.50 | $216.04 (84) | $191.03 (141) | $243.81 | no |  |
| UNIUSD | $1.00 | $268.46 (80) | $160.63 (136) | $256.14 | no | **best** |
| SUIUSD | $0.10 | $36.53 (15) | $113.65 (13) | $128.83 | no |  |
| SUIUSD | $0.25 | $35.69 (15) | $112.48 (13) | $127.78 | no |  |
| SUIUSD | $0.50 | $41.16 (15) | $110.97 (13) | $126.02 | no |  |
| SUIUSD | $1.00 | $63.86 (14) | $131.80 (12) | $145.43 | no | **best** |
| ONDOUSD | $0.10 | $180.16 (20) | $56.80 (17) | $11.37 | **yes** |  |
| ONDOUSD | $0.25 | $177.91 (20) | $54.74 (17) | $24.80 | **yes** |  |
| ONDOUSD | $0.50 | $188.81 (20) | $51.30 (17) | $21.37 | **yes** | **best** |
| ONDOUSD | $1.00 | $162.86 (19) | $44.44 (17) | $14.51 | **yes** |  |
| LDOUSD | $0.10 | $1.00 (12) | $-26.68 (21) | $-10.25 | no | **best** |
| LDOUSD | $0.25 | $-0.57 (12) | $-29.36 (21) | $-12.48 | no |  |
| LDOUSD | $0.50 | $-3.18 (12) | $-33.83 (21) | $-9.24 | no |  |
| LDOUSD | $1.00 | $-15.09 (11) | $-36.99 (21) | $-5.35 | no |  |
| WIFUSD | $0.10 | $115.69 (13) | $181.73 (10) | $181.85 | no | **best** |
| WIFUSD | $0.25 | $114.96 (13) | $181.27 (10) | $181.47 | no |  |
| WIFUSD | $0.50 | $113.74 (13) | $180.49 (10) | $180.82 | no |  |
| WIFUSD | $1.00 | $90.27 (13) | $178.95 (10) | $179.54 | no |  |
| AIXBTUSD | $0.10 | $29.90 (14) | $-59.71 (2) | $19.59 | no | **best** |
| AIXBTUSD | $0.25 | $29.66 (14) | $-59.67 (2) | $19.50 | no |  |
| AIXBTUSD | $0.50 | $29.27 (14) | $-59.60 (2) | $19.34 | no |  |
| AIXBTUSD | $1.00 | $28.49 (14) | $-59.47 (2) | $10.79 | no |  |

- Failed coin that beats its shuffle at any push figure: none. WIFUSD at $0.10 missed by $0.12 ($181.73 vs $181.85).

## 2. Rotation window sweep (best push figure per coin)

One variable: watch window expiry. Push figure is each coin's tune-selected job-1 figure.

| Coin | Window | Tune net (trades) | Test net (trades) | Test shuffle max | Survivor | Tune-selected |
|---|---|---:|---:|---:|---|---|
| ETHUSD | 60m | $130.18 (78) | $325.85 (77) | $227.47 | **yes** |  |
| ETHUSD | 90m | $150.11 (79) | $345.79 (78) | $254.62 | **yes** | **best** |
| ETHUSD | 120m | $147.24 (80) | $322.56 (80) | $239.80 | **yes** |  |
| ETHUSD | 180m | $147.24 (80) | $322.56 (80) | $222.65 | **yes** |  |
| SOLUSD | 60m | $252.74 (79) | $262.60 (68) | $272.76 | no |  |
| SOLUSD | 90m | $271.51 (81) | $254.37 (69) | $311.28 | no |  |
| SOLUSD | 120m | $295.75 (83) | $245.65 (73) | $320.98 | no | **best** |
| SOLUSD | 180m | $287.80 (84) | $212.94 (75) | $309.86 | no |  |
| UNIUSD | 60m | $225.89 (73) | $134.76 (132) | $229.17 | no |  |
| UNIUSD | 90m | $258.76 (76) | $135.16 (136) | $262.52 | no |  |
| UNIUSD | 120m | $260.22 (78) | $135.16 (136) | $262.52 | no |  |
| UNIUSD | 180m | $293.49 (83) | $133.62 (141) | $267.64 | no | **best** |
| SUIUSD | 60m | $63.86 (14) | $131.80 (12) | $145.43 | no | **best** |
| SUIUSD | 90m | $63.86 (14) | $141.02 (13) | $154.64 | no |  |
| SUIUSD | 120m | $63.86 (14) | $141.02 (13) | $154.64 | no |  |
| SUIUSD | 180m | $63.86 (14) | $141.02 (13) | $154.64 | no |  |
| ONDOUSD | 60m | $188.81 (20) | $51.30 (17) | $21.37 | **yes** | **best** |
| ONDOUSD | 90m | $188.81 (20) | $51.30 (17) | $21.37 | **yes** |  |
| ONDOUSD | 120m | $188.81 (20) | $51.30 (17) | $21.37 | **yes** |  |
| ONDOUSD | 180m | $188.81 (20) | $51.30 (17) | $21.37 | **yes** |  |
| LDOUSD | 60m | $2.35 (9) | $-26.68 (21) | $-22.14 | no |  |
| LDOUSD | 90m | $1.00 (12) | $-2.13 (22) | $2.41 | no | **best** |
| LDOUSD | 120m | $1.00 (12) | $8.65 (23) | $13.19 | no |  |
| LDOUSD | 180m | $-39.11 (13) | $33.19 (24) | $37.73 | no |  |
| WIFUSD | 60m | $115.69 (13) | $181.73 (10) | $152.62 | **yes** | **best** |
| WIFUSD | 90m | $115.69 (13) | $181.73 (10) | $152.62 | **yes** |  |
| WIFUSD | 120m | $115.69 (13) | $210.97 (11) | $181.85 | **yes** |  |
| WIFUSD | 180m | $115.69 (13) | $210.97 (11) | $181.85 | **yes** |  |
| AIXBTUSD | 60m | $43.47 (6) | $-67.95 (1) | $15.04 | no |  |
| AIXBTUSD | 90m | $-11.01 (9) | $-103.96 (2) | $14.20 | no |  |
| AIXBTUSD | 120m | $3.93 (11) | $-103.96 (2) | $21.87 | no | **best** |
| AIXBTUSD | 180m | $-32.89 (16) | $-148.83 (6) | $34.92 | no |  |

## 3. Trail sweep (best push figure and window per coin)

One variable: rule's own trail vs no trail. Fixed goal, rule stop and hold cap unchanged.

| Coin | Trail | Tune net (trades) | Test net (trades) | Test shuffle max | Survivor | Tune-selected |
|---|---|---:|---:|---:|---|---|
| ETHUSD | rule | $150.11 (79) | $345.79 (78) | $254.62 | **yes** | **best** |
| ETHUSD | none | $150.11 (79) | $345.79 (78) | $254.62 | **yes** |  |
| SOLUSD | rule | $295.75 (83) | $245.65 (73) | $320.98 | no | **best** |
| SOLUSD | none | $274.87 (83) | $235.19 (73) | $187.57 | **yes** |  |
| UNIUSD | rule | $293.49 (83) | $133.62 (141) | $267.64 | no | **best** |
| UNIUSD | none | $116.80 (83) | $-18.48 (141) | $218.88 | no |  |
| SUIUSD | rule | $63.86 (14) | $131.80 (12) | $145.43 | no | **best** |
| SUIUSD | none | $-77.38 (14) | $141.96 (12) | $98.11 | no |  |
| ONDOUSD | rule | $188.81 (20) | $51.30 (17) | $21.37 | **yes** | **best** |
| ONDOUSD | none | $188.81 (20) | $51.30 (17) | $21.37 | **yes** |  |
| LDOUSD | rule | $1.00 (12) | $-2.13 (22) | $2.41 | no | **best** |
| LDOUSD | none | $-27.86 (12) | $59.13 (22) | $5.54 | no |  |
| WIFUSD | rule | $115.69 (13) | $181.73 (10) | $152.62 | **yes** |  |
| WIFUSD | none | $139.75 (13) | $202.34 (10) | $173.74 | **yes** | **best** |
| AIXBTUSD | rule | $3.93 (11) | $-103.96 (2) | $21.87 | no | **best** |
| AIXBTUSD | none | $3.93 (11) | $-103.96 (2) | $21.87 | no |  |

## 4. Watch-list confidence floor sweep (best prior knobs per coin)

One variable: console green-light confidence floor. 30% loose, 40% console default, 50% strict.

| Coin | Confidence floor | Tune net (trades) | Test net (trades) | Test shuffle max | Survivor | Tune-selected |
|---|---|---:|---:|---:|---|---|
| ETHUSD | 30% | $96.99 (20) | $20.74 (17) | $153.19 | no | **best** |
| ETHUSD | 40% | $39.74 (11) | $1.18 (13) | $127.07 | no |  |
| ETHUSD | 50% | $30.79 (4) | $17.48 (8) | $127.00 | no |  |
| SOLUSD | 30% | $-61.23 (25) | $118.06 (18) | $109.46 | no |  |
| SOLUSD | 40% | $-21.83 (18) | $66.24 (11) | $128.43 | no | **best** |
| SOLUSD | 50% | $-56.86 (12) | $84.69 (8) | $99.83 | no |  |
| UNIUSD | 30% | $28.18 (13) | $115.17 (29) | $107.76 | **yes** | **best** |
| UNIUSD | 40% | $22.97 (2) | $27.82 (8) | $76.39 | no |  |
| UNIUSD | 50% | $9.66 (1) | $5.73 (5) | $30.85 | no |  |
| SUIUSD | 30% | $0.00 (0) | $5.28 (1) | $12.89 | no | **best** |
| SUIUSD | 40% | $0.00 (0) | $0.00 (0) | $7.60 | no |  |
| SUIUSD | 50% | $0.00 (0) | $0.00 (0) | $7.60 | no |  |
| ONDOUSD | 30% | $10.86 (4) | $11.51 (2) | $13.91 | no |  |
| ONDOUSD | 40% | $26.98 (2) | $18.98 (1) | $15.73 | **yes** | **best** |
| ONDOUSD | 50% | $-2.96 (1) | $18.98 (1) | $18.98 | no |  |
| LDOUSD | 30% | $0.00 (0) | $-46.21 (2) | $-4.78 | no | **best** |
| LDOUSD | 40% | $0.00 (0) | $-4.78 (1) | $0.00 | no |  |
| LDOUSD | 50% | $0.00 (0) | $-4.78 (1) | $0.00 | no |  |
| WIFUSD | 30% | $0.00 (0) | $29.24 (1) | $46.53 | no | **best** |
| WIFUSD | 40% | $0.00 (0) | $0.00 (0) | $0.00 | no |  |
| WIFUSD | 50% | $0.00 (0) | $0.00 (0) | $0.00 | no |  |
| AIXBTUSD | 30% | $-70.97 (1) | $0.00 (0) | $15.91 | no | **best** |
| AIXBTUSD | 40% | $-70.97 (1) | $0.00 (0) | $8.24 | no |  |
| AIXBTUSD | 50% | $-70.97 (1) | $0.00 (0) | $8.24 | no |  |

- Confidence level readout: 30% is the only level with a broad survivor (UNIUSD); 40% leaves only the very thin ONDOUSD sample (2 tune and 1 test trade); 50% kills every coin (none). The strict levels mostly starve the books: SUI, LDO, WIF, and AIXBT get zero tune trades at 30% or fewer. 30% lets extra lower-confidence trades in: they hurt ETH and SOL but carry UNI past its shuffle.

## 5. Chosen settings per coin (selected on tune half)

| Coin | Push | Window | Trail | Conf floor | Tune net (n) | Test net (n) | Shuffle max | Months | Survivor |
|---|---:|---:|---|---:|---:|---:|---:|---|---|
| ETHUSD | $0.25 | 90m | rule | 30% | $96.99 (20) | $20.74 (17) | $153.19 | 7/7 | dies |
| SOLUSD | $1.00 | 120m | rule | 40% | $-21.83 (18) | $66.24 (11) | $128.43 | 4/7 | dies |
| UNIUSD | $1.00 | 180m | rule | 30% | $28.18 (13) | $115.17 (29) | $107.76 | 8/7 | **SURVIVES** |
| SUIUSD | $1.00 | 60m | rule | 30% | $0.00 (0) | $5.28 (1) | $12.89 | 1/7 | dies |
| ONDOUSD | $0.50 | 60m | rule | 40% | $26.98 (2) | $18.98 (1) | $15.73 | 2/5 | **SURVIVES** |
| LDOUSD | $0.10 | 90m | rule | 30% | $0.00 (0) | $-46.21 (2) | $-4.78 | 0/7 | dies |
| WIFUSD | $0.10 | 60m | none | 30% | $0.00 (0) | $29.24 (1) | $46.53 | 1/7 | dies |
| AIXBTUSD | $0.10 | 120m | rule | 30% | $-70.97 (1) | $0.00 (0) | $15.91 | 0/6 | dies |

## 6. Survivor list per tested setting

A coin is listed only when tune net > 0, test net > 0, and test net > its 20-shuffle test max at that same setting.

### Push figure

- **push_0.10**: ETHUSD ($0.10), ONDOUSD ($0.10)
- **push_0.25**: ETHUSD ($0.25), ONDOUSD ($0.25)
- **push_0.50**: ETHUSD ($0.50), ONDOUSD ($0.50)
- **push_1.00**: ETHUSD ($1.00), ONDOUSD ($1.00)

### Window

- **win_60**: ETHUSD (60m), ONDOUSD (60m), WIFUSD (60m)
- **win_90**: ETHUSD (90m), ONDOUSD (90m), WIFUSD (90m)
- **win_120**: ETHUSD (120m), ONDOUSD (120m), WIFUSD (120m)
- **win_180**: ETHUSD (180m), ONDOUSD (180m), WIFUSD (180m)

### Trail

- **trail_rule**: ETHUSD (rule), ONDOUSD (rule), WIFUSD (rule)
- **trail_none**: ETHUSD (none), SOLUSD (none), ONDOUSD (none), WIFUSD (none)

### Confidence floor

- **conf_30**: UNIUSD (30%)
- **conf_40**: ONDOUSD (40%)
- **conf_50**: none

## 7. Coins that died and why (tune-selected setting)

- **ETHUSD**: DIES at push $0.25, window 90m, trail rule, conf 30% — test did not beat shuffle ($20.74 <= $153.19). Tune $96.99 (20), test $20.74 (17), shuffle max $153.19.
- **SOLUSD**: DIES at push $1.00, window 120m, trail rule, conf 40% — tune did not pay ($-21.83, n=18); test did not beat shuffle ($66.24 <= $128.43). Tune $-21.83 (18), test $66.24 (11), shuffle max $128.43.
- **UNIUSD**: SURVIVES at push $1.00, window 180m, trail rule, conf 30% — tune $28.18 (13), test $115.17 (29) > shuffle $107.76.
- **SUIUSD**: DIES at push $1.00, window 60m, trail rule, conf 30% — tune did not pay ($0.00, n=0); test did not beat shuffle ($5.28 <= $12.89). Tune $0.00 (0), test $5.28 (1), shuffle max $12.89.
- **ONDOUSD**: SURVIVES at push $0.50, window 60m, trail rule, conf 40% — tune $26.98 (2), test $18.98 (1) > shuffle $15.73.
- **LDOUSD**: DIES at push $0.10, window 90m, trail rule, conf 30% — tune did not pay ($0.00, n=0); test did not pay ($-46.21, n=2); test did not beat shuffle ($-46.21 <= $-4.78). Tune $0.00 (0), test $-46.21 (2), shuffle max $-4.78.
- **WIFUSD**: DIES at push $0.10, window 60m, trail none, conf 30% — tune did not pay ($0.00, n=0); test did not beat shuffle ($29.24 <= $46.53). Tune $0.00 (0), test $29.24 (1), shuffle max $46.53.
- **AIXBTUSD**: DIES at push $0.10, window 120m, trail rule, conf 30% — tune did not pay ($-70.97, n=1); test did not pay ($0.00, n=0); test did not beat shuffle ($0.00 <= $15.91). Tune $-70.97 (1), test $0.00 (0), shuffle max $15.91.

## 8. Any-setting wins (does any tested value survive for a coin?)

| Coin | Any setting survivor? | Settings that survive |
|---|---|---|
| ETHUSD | yes | push=$0.10, push=$0.25, push=$0.50, push=$1.00, window=60m, window=90m, window=120m, window=180m, trail=rule, trail=none |
| SOLUSD | yes | trail=none |
| UNIUSD | yes | conf=30% |
| SUIUSD | no | — |
| ONDOUSD | yes | push=$0.10, push=$0.25, push=$0.50, push=$1.00, window=60m, window=90m, window=120m, window=180m, trail=rule, trail=none, conf=40% |
| LDOUSD | no | — |
| WIFUSD | yes | window=60m, window=90m, window=120m, window=180m, trail=rule, trail=none |
| AIXBTUSD | no | — |

## 9. Files

- `scout_path_sweeps_2026_12_21.py`
- `scout_path_sweeps_2026_12_21.json`
- `scout_path_sweeps_2026_12_21.md`
- `scout_path_sweeps_proof_2026_12_21.log`
