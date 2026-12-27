# Scout-own-path harness — eight validated rules — paper only

Run: 2026-12-21T18:11:07+00:00. Paper only. No live config, rule 71, or live bot file change. sent:false, phone_push:false, live_change:false.

## 1. Harness change and path proof

- Reads live `contest_watch.json` and console state read-only (never writes them); uses a sandbox watch book.
- Adds each signal row like the console green-light auto-watch (entry=signal price, contest size, goal, window, source=green_light).
- On every 5m bar prices the row with Scout's own PnL formula `contest_account.pnl_net_usd` / `spread_table.roundtrip_pct(pair)`.
- Waits for the row's real net PnL to reach the scanner's `push_rule.push_usd(tier)` figure; enters at that push time and push price.
- No push inside the rule's hold cap = no trade (counted as NO PUSH).
- Fixed exit: rule goal / rule trail / rule own stop / hold cap; cost = pair's measured round-trip spread.
- Ladder exit: sell half at +1% (racer half1), trail the rest with the rule's own trail (none for ONDO), rule own stop, same hold cap, 5% risk size ($50 risk on $1,000, capped at $1,000 notional).

### Version check (current files on disk, hashes before and after)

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
| `contest_account.json` | `3699c6eb32eb96909e2d93f8fbad0e5069f351969b6c44054a9410461bad07d4` | 2026-12-21T18:07:38+00:00 (CHANGED) |
| `contest_watch.json` | `eb268251aa3a9bad438fb92ae7ac4ede395ec2e10a465e830ca00b6bdd53c396` | 2026-12-21T18:09:25+00:00 (CHANGED) |
| `spread_table.json` | `aeb0c83806ab78390f395ce00004a93314b716ddb26386ab6382c5f8e01a554d` | 2026-12-21T13:44:29+00:00 (same) |

- Code/config files changed during run: none.
- Live state files updated by Scout during run (harness is read-only; no writes): contest_account.json, contest_watch.json.
- Console state read: `{"climb_strictness": 1.0, "exit_checks": 4, "tier": "$5,000", "voice_volume": 100, "watch_on": true}`.
- Contest account: tier=1000, contest_size=$1000.00, balance=$998.13, scanner push figure=$0.10.
- Live `contest_watch.json`: 5 active rows, 53 tombstones (read-only schema/reference).
- Note: `console_state.json` tier label is `$5,000`, but scanner `_scout_push_usd()` reads `contest_account.json` tier=1000 → push `0.10`. The harness uses the scanner's live figure.

### Proof lines (one WATCH-LIST, MOVE, ENTRY set per trade)

Full proof log: `scout_path_proof_2026_12_21.log`. First lines per coin:

```
--- ETHUSD ---
WATCH-LIST ETHUSD 2026-01-02T13:00:00+00:00 | contest_watch.json[ETH/USD] row added: entry=3045.3799 size=$1000.00 goal=2% window=120m wait_cap=1440m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.0064% | bar_reads=2
MOVE       ETHUSD 2026-01-02T13:01:17+00:00 | live/push=3045.8793 move=0.0164% net=$0.10 >= push $0.10 | profit_ts=2026-01-02T13:01:17+00:00 profit_pnl_usd=$0.10 | bar_reads=2
ENTRY      ETHUSD 2026-01-02T13:01:17+00:00 | push_ts=2026-01-02T13:01:17+00:00 push_price=3045.8793 BUY NOW at push price | size=$1000.00 | rule=1h 1d up; dip 0.9%; first higher low; goal 2%; trail 2%; stop pullback low; hold 24h | bar_reads=2
... (166 trades, 0 no-push watch lines, 498 proof lines in full log)
--- SOLUSD ---
WATCH-LIST SOLUSD 2026-01-02T14:00:00+00:00 | contest_watch.json[SOL/USD] row added: entry=128.25999 size=$1000.00 goal=3% window=60m wait_cap=1440m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.0140% | bar_reads=2
MOVE       SOLUSD 2026-01-02T14:00:34+00:00 | live/push=128.29078 move=0.0240% net=$0.10 >= push $0.10 | profit_ts=2026-01-02T14:00:34+00:00 profit_pnl_usd=$0.10 | bar_reads=2
ENTRY      SOLUSD 2026-01-02T14:00:34+00:00 | push_ts=2026-01-02T14:00:34+00:00 push_price=128.29078 BUY NOW at push price | size=$1000.00 | rule=1h 1d up; dip 1%; first higher low; goal 3%; trail 2%; stop pullback low; hold 24h | bar_reads=2
... (179 trades, 3 no-push watch lines, 540 proof lines in full log)
--- UNIUSD ---
WATCH-LIST UNIUSD 2026-01-01T18:00:00+00:00 | contest_watch.json[UNI/USD] row added: entry=5.7639999 size=$1000.00 goal=2% window=60m wait_cap=720m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.0548% | bar_reads=2
MOVE       UNIUSD 2026-01-01T18:01:33+00:00 | live/push=5.7677321 move=0.0647% net=$0.10 >= push $0.10 | profit_ts=2026-01-01T18:01:33+00:00 profit_pnl_usd=$0.10 | bar_reads=2
ENTRY      UNIUSD 2026-01-01T18:01:33+00:00 | push_ts=2026-01-01T18:01:33+00:00 push_price=5.7677321 BUY NOW at push price | size=$1000.00 | rule=1h hump 0.9%; goal 2%; trail 0.5%; stop dip low; hold 12h | bar_reads=2
... (242 trades, 10 no-push watch lines, 736 proof lines in full log)
--- SUIUSD ---
WATCH-LIST SUIUSD 2026-01-05T23:00:00+00:00 | contest_watch.json[SUI/USD] row added: entry=1.9207 size=$1000.00 goal=3% window=180m wait_cap=720m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.0208% | bar_reads=3
MOVE       SUIUSD 2026-01-05T23:06:02+00:00 | live/push=1.9212915 move=0.0308% net=$0.10 >= push $0.10 | profit_ts=2026-01-05T23:06:02+00:00 profit_pnl_usd=$0.10 | bar_reads=3
ENTRY      SUIUSD 2026-01-05T23:06:02+00:00 | push_ts=2026-01-05T23:06:02+00:00 push_price=1.9212915 BUY NOW at push price | size=$1000.00 | rule=1h hump 2%; goal 3%; trail 0.5%; stop dip low; hold 12h | bar_reads=3
... (29 trades, 0 no-push watch lines, 87 proof lines in full log)
--- ONDOUSD ---
WATCH-LIST ONDOUSD 2026-05-18T19:10:00+00:00 | contest_watch.json[ONDO/USD] row added: entry=0.345754 size=$1000.00 goal=3% window=170m wait_cap=60m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.0066% | bar_reads=2
MOVE       ONDOUSD 2026-05-18T19:10:49+00:00 | live/push=0.34581122 move=0.0166% net=$0.10 >= push $0.10 | profit_ts=2026-05-18T19:10:49+00:00 profit_pnl_usd=$0.10 | bar_reads=2
ENTRY      ONDOUSD 2026-05-18T19:10:49+00:00 | push_ts=2026-05-18T19:10:49+00:00 push_price=0.34581122 BUY NOW at push price | size=$1000.00 | rule=5m spike 2%; pullback 0.8%; goal 3%; no trail; stop pullback low; hold 60m | bar_reads=2
... (37 trades, 0 no-push watch lines, 111 proof lines in full log)
--- LDOUSD ---
WATCH-LIST LDOUSD 2026-01-05T19:00:00+00:00 | contest_watch.json[LDO/USD] row added: entry=0.66087 size=$1000.00 goal=3% window=180m wait_cap=720m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.5458% | bar_reads=19
MOVE       LDOUSD 2026-01-05T20:28:23+00:00 | live/push=0.66454312 move=0.5558% net=$0.10 >= push $0.10 | profit_ts=2026-01-05T20:28:23+00:00 profit_pnl_usd=$0.10 | bar_reads=19
ENTRY      LDOUSD 2026-01-05T20:28:23+00:00 | push_ts=2026-01-05T20:28:23+00:00 push_price=0.66454312 BUY NOW at push price | size=$1000.00 | rule=1h hump 2%; goal 3%; trail 1%; stop dip low; hold 12h | bar_reads=19
... (39 trades, 3 no-push watch lines, 120 proof lines in full log)
--- WIFUSD ---
WATCH-LIST WIFUSD 2026-01-02T13:00:00+00:00 | contest_watch.json[WIF/USD] row added: entry=0.304278 size=$1000.00 goal=3% window=120m wait_cap=720m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=0.0762% | bar_reads=3
MOVE       WIFUSD 2026-01-02T13:06:09+00:00 | live/push=0.30454044 move=0.0862% net=$0.10 >= push $0.10 | profit_ts=2026-01-02T13:06:09+00:00 profit_pnl_usd=$0.10 | bar_reads=3
ENTRY      WIFUSD 2026-01-02T13:06:09+00:00 | push_ts=2026-01-02T13:06:09+00:00 push_price=0.30454044 BUY NOW at push price | size=$1000.00 | rule=1h hump 2.3%; goal 3%; trail 2%; stop dip low; hold 12h | bar_reads=3
... (25 trades, 0 no-push watch lines, 75 proof lines in full log)
--- AIXBTUSD ---
WATCH-LIST AIXBTUSD 2026-01-01T08:00:00+00:00 | contest_watch.json[AIXBT/USD] row added: entry=0.03549 size=$1000.00 goal=3% window=180m wait_cap=2880m source=green_light tombstone=True | console_state watch_on=True tier_label=$5,000 | contest_account tier=1000 push=$0.10 cost=2.1757% | bar_reads=8
MOVE       AIXBTUSD 2026-01-01T08:30:45+00:00 | live/push=0.036265723 move=2.1858% net=$0.10 >= push $0.10 | profit_ts=2026-01-01T08:30:45+00:00 profit_pnl_usd=$0.10 | bar_reads=8
ENTRY      AIXBTUSD 2026-01-01T08:30:45+00:00 | push_ts=2026-01-01T08:30:45+00:00 push_price=0.036265723 BUY NOW at push price | size=$1000.00 | rule=1h 4h up; dip 2%; first higher low; goal 3%; trail 3%; stop pullback low; hold 48h | bar_reads=8
... (67 trades, 23 no-push watch lines, 224 proof lines in full log)
```

## 2. Eight-coin watch-list path vs separate simulator

Old separate-simulator numbers use flat 0.04%/side. Same-cost control is the old simulator's trades re-priced with Scout's live pair spread; delta vs same-cost isolates the watch-list path.

Old published = separate-simulator numbers already on disk (flat 0.04%/side). Same-cost old = old simulator's own entries/exits re-priced with Scout's live pair spread; the delta vs same-cost isolates the watch-list path. Old recomputed is the old simulator re-run here on the same tape to verify the published tune/test numbers. The watch shuf max uses the fixed validated rule on the same 20 day-block shuffles (published group-A shuffle maxima came from a grid re-selection).

| Coin | Published old tune / test (n) | Published old shuf max | Old recomputed test | Watch tune / test (n) | Watch shuf max | Watch test - published old test | Same-cost old test | Watch test - same-cost old | No-push candidates |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ETHUSD | $92.98 / $265.79 (81) | $166.10 | $265.79 | $102.27 / $312.71 (81) | $227.93 | $46.92 | $325.41 | $-12.70 | 0 |
| SOLUSD | $156.40 / $189.90 (84) | $157.00 | $189.90 | $277.56 / $234.74 (83) | $374.70 | $44.84 | $245.34 | $-10.60 | 3 |
| UNIUSD | $119.73 / $194.43 (154) | $185.46 | $194.43 | $266.07 / $209.77 (151) | $260.65 | $15.34 | $233.31 | $-23.54 | 10 |
| SUIUSD | $11.47 / $76.44 (14) | $76.24 | $76.44 | $35.82 / $117.36 (14) | $132.54 | $40.92 | $84.73 | $32.63 | 0 |
| ONDOUSD | $144.44 / $55.61 (17) | $10.37 | $55.61 | $180.16 / $61.89 (17) | $16.45 | $6.28 | $68.10 | $-6.21 | 0 |
| LDOUSD | $69.70 / $166.59 (26) | $131.19 | $166.59 | $-34.35 / $65.60 (26) | $70.14 | $-100.99 | $45.48 | $20.12 | 3 |
| WIFUSD | $87.30 / $221.11 (12) | $191.93 | $221.11 | $115.69 / $199.47 (12) | $225.68 | $-21.64 | $221.56 | $-22.09 | 0 |
| AIXBTUSD | $26.71 / $277.80 (27) | $235.76 | $277.80 | $-941.74 / $-255.51 (20) | $-66.82 | $-533.31 | $-288.05 | $32.54 | 23 |

## 3. Fixed goal vs racer ladder (same entries, 5% risk size)

Test window 169 days = 5.55 30.4-day months. Both versions use the same watch-list entry and same 5% risk notional per trade; only the exit changes. Ladder = sell half at +1%, trail the rest with the rule's own trail.

| Coin | Fixed test net | Fixed net/mo | Fixed trades/mo | Ladder test net | Ladder net/mo | Ladder trades/mo | More net | Fewer trades |
|---|---:|---:|---:|---:|---:|---:|---|---|
| ETHUSD | $324.17 | $58.38 | 14.59 | $152.03 | $27.38 | 14.59 | fixed | same |
| SOLUSD | $242.00 | $43.59 | 14.95 | $169.13 | $30.46 | 14.95 | fixed | same |
| UNIUSD | $202.27 | $36.43 | 27.20 | $165.16 | $29.75 | 27.20 | fixed | same |
| SUIUSD | $117.36 | $21.14 | 2.52 | $93.12 | $16.77 | 2.52 | fixed | same |
| ONDOUSD | $56.80 | $10.23 | 3.06 | $46.54 | $8.38 | 3.06 | fixed | same |
| LDOUSD | $65.60 | $11.81 | 4.68 | $19.42 | $3.50 | 4.68 | fixed | same |
| WIFUSD | $184.25 | $33.18 | 2.16 | $114.09 | $20.55 | 2.16 | fixed | same |
| AIXBTUSD | $-213.17 | $-38.39 | 3.60 | $-212.80 | $-38.33 | 3.60 | ladder | same |

## 4. Books changed and coins not traded by the watch-list path

- Whole coins the watch-list path would not have traded at all: **none**.
- Coins with no test-window trades: **none**.
- No live/paper book settings were changed. Every book's measured result changed versus the published separate-simulator number (table 2). Repeat gate status (tune>0, test>0, test>=10, months>=need, test>shuffle max):

| Coin | Published old test -> watch test | Change | Repeat old -> watch | Watch no-push candidates |
|---|---:|---:|---|---:|
| ETHUSD | $265.79 -> $312.71 | $46.92 | yes -> yes | 0 |
| SOLUSD | $189.90 -> $234.74 | $44.84 | yes -> no (beats_shuffle) | 3 |
| UNIUSD | $194.43 -> $209.77 | $15.34 | yes -> no (beats_shuffle) | 10 |
| SUIUSD | $76.44 -> $117.36 | $40.92 | yes -> no (beats_shuffle) | 0 |
| ONDOUSD | $55.61 -> $61.89 | $6.28 | yes -> no (months_ok) | 0 |
| LDOUSD | $166.59 -> $65.60 | $-100.99 | yes -> no (tune_positive, months_ok, beats_shuffle) | 3 |
| WIFUSD | $221.11 -> $199.47 | $-21.64 | yes -> no (beats_shuffle) | 0 |
| AIXBTUSD | $277.80 -> $-255.51 | $-533.31 | yes -> no (tune_positive, test_positive, months_ok, beats_shuffle) | 23 |

- The watch-list path still traded all eight coins; the 39 no-push candidates are signals whose watch row never reached the tier push figure inside the rule hold cap.

## 5. Files

- `scout_path_harness_2026_12_21.py`
- `scout_path_harness_2026_12_21.json`
- `scout_path_harness_2026_12_21.md`
- `scout_path_proof_2026_12_21.log`
