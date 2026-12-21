# Champion mover vs racer thrust — Scout watch-list path — paper only

Run: 2026-12-21T20:55:56+00:00. Paper only. No live config change. sent:false, phone_push:false, live_config_changed:false.

Contest coin list: **54** coins from `kraken_scout/config.py`.
**Coins tested: 42** — BTCUSD, ETHUSD, ARBUSD, AVAXUSD, CRVUSD, DOTUSD, FILUSD, GRASSUSD, ADAUSD, HBARUSD, KAITOUSD, LDOUSD, MOODENGUSD, NEARUSD, PNUTUSD, SOLUSD, SUSD, TRUMPUSD, UNIUSD, XRPUSD, ALGOUSD, APTUSD, ETCUSD, JTOUSD, JUPUSD, POLUSD, POPCATUSD, STXUSD, SUIUSD, TAOUSD, TIAUSD, TRXUSD, WIFUSD, AIXBTUSD, ASTERUSD, FARTCOINUSD, HYPEUSD, PENGUUSD, PUMPUSD, VIRTUALUSD, XPLUSD, ZECUSD

**Coins dropped for lack of enough 5m history: 12** — LINKUSD, BCHUSD, DOGEUSD, AAVEUSD, BNBUSD, INJUSD, LTCUSD, WLDUSD, ATOMUSD, ONDOUSD, OPUSD, RENDERUSD

Data rule: at least 60% of tune-half 5m bars (Jan 1-Jun 30) and at least 40% of test-half 5m bars (Jul 1-Dec 16). The 12 pinned-5m-only coins have no Jan-Apr and only half of May, so they are dropped.

## Dropped coins

| Coin | Source | Tune 5m bars | Tune % | Test 5m bars | Test % |
|---|---|---:|---:|---:|---:|
| LINKUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| BCHUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| DOGEUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| AAVEUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| BNBUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| INJUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| LTCUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| WLDUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| ATOMUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| ONDOUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| OPUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |
| RENDERUSD | pinned_5m_only | 13635 | 26.2% | 39934 | 82.0% |

## Data coverage of tested coins

| Coin | Source | Tune 5m bars (%) | Test 5m bars (%) |
|---|---|---:|---:|
| BTCUSD | race_tape | 52120 (100.0%) | 48659 (100.0%) |
| ETHUSD | race_tape | 52122 (100.0%) | 48659 (100.0%) |
| ARBUSD | cheap_tape+db_1m | 52128 (100.0%) (partial) | 22016 (45.2%) (partial) |
| AVAXUSD | race_tape | 49273 (94.5%) (partial) | 47373 (97.3%) (partial) |
| CRVUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| DOTUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| FILUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| GRASSUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| ADAUSD | race_tape | 51898 (99.6%) | 48506 (99.7%) |
| HBARUSD | cheap_tape+db_1m | 52128 (100.0%) (partial) | 21993 (45.2%) (partial) |
| KAITOUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| LDOUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| MOODENGUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| NEARUSD | race_tape | 45119 (86.6%) (partial) | 46826 (96.2%) (partial) |
| PNUTUSD | db_5m | 52128 (100.0%) (partial) | 45872 (94.2%) (partial) |
| SOLUSD | race_tape | 52121 (100.0%) | 48659 (100.0%) |
| SUSD | db_5m | 52128 (100.0%) (partial) | 29872 (61.4%) (partial) |
| TRUMPUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| UNIUSD | race_tape | 42057 (80.7%) (partial) | 46314 (95.2%) (partial) |
| XRPUSD | race_tape | 52122 (100.0%) | 48659 (100.0%) |
| ALGOUSD | cheap_tape+db_1m | 52128 (100.0%) (partial) | 21940 (45.1%) (partial) |
| APTUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| ETCUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| JTOUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| JUPUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| POLUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| POPCATUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| STXUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| SUIUSD | race_tape | 51086 (98.0%) (partial) | 47893 (98.4%) (partial) |
| TAOUSD | race_tape | 51755 (99.3%) | 48253 (99.1%) |
| TIAUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| TRXUSD | race_tape | 51859 (99.5%) | 48517 (99.7%) |
| WIFUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| AIXBTUSD | db_5m | 52128 (100.0%) (partial) | 29872 (61.4%) (partial) |
| ASTERUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| FARTCOINUSD | cheap_tape+db_1m | 52128 (100.0%) (partial) | 21615 (44.4%) (partial) |
| HYPEUSD | race_tape | 42881 (82.3%) (partial) | 48555 (99.8%) (partial) |
| PENGUUSD | cheap_tape+db_1m | 52128 (100.0%) (partial) | 22021 (45.2%) (partial) |
| PUMPUSD | cheap_tape+db_1m | 52128 (100.0%) (partial) | 21954 (45.1%) (partial) |
| VIRTUALUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| XPLUSD | db_5m | 52128 (100.0%) | 48672 (100.0%) |
| ZECUSD | race_tape | 51549 (98.9%) (partial) | 48181 (99.0%) (partial) |

## Method

- Push figure: live tier snapshot push $0.10, size $1,000; push threshold = watch entry * (1 + (push + size * cost_rt) / size) = watch entry * 1.0009.
- 5m entry signal at bar close; watch row added at signal close; push checked on next 5m bars inside the console rotation window (4h Denver blocks, 60-180m); enter at push price/time; cost 0.08% round trip; size $1,000.
- Champion up: close 6h return >= t6 and 5m close-to-close return >= t5. Champion dip: close 6h return <= -t6 and 5m close-to-close return <= -t5.
- Racer thrust on 5m tape: green 5m bar and close >= interpolated 24m-ago close * 1.025.
- Exits: racer active exits = goal 0.8%, stop 5%, hold 720m. Fixed = goal 2% or 3%, stop 1.5%, hold 60 or 120m. Stop checked before goal, then hold.
- Selection: per coin and family (up, dip, racer), pick best tune setting over thresholds x exits (tune trades >=10, fallback >=1), then report test against 20 day-block shuffles at the same setting.
- Survivor: tune net > 0, test net > 0, test net > 20-shuffle test max.

## Survivors (3)

| Coin | Family | Entry | Exit | Tune net (n) | Test net (n) | Shuffle max |
|---|---|---|---|---:|---:|---:|
| AIXBTUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $183.35 (391) | $124.71 (56) | $109.27 |
| SUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $131.88 (493) | $291.07 (155) | $250.16 |
| XRPUSD | up | up 3% over 6h, then up 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $165.94 (88) | $93.57 (95) | $54.66 |

## Exit comparison — pooled across all tested coins and all entry thresholds

| Exit | Tune trades | Tune net | Test trades | Test net | Tune-selected coin-families | Survivors |
|---|---:|---:|---:|---:|---:|---:|
| racer exits (goal 0.8%, stop 5%, hold 720m) | 290247 | $-238,548.19 | 223269 | $-140,347.79 | 28 | 1 |
| goal 2%, stop 1.5%, hold 60m | 429276 | $-111,173.36 | 332854 | $-123,851.44 | 20 | 0 |
| goal 2%, stop 1.5%, hold 120m | 357279 | $-81,254.36 | 274898 | $-100,016.98 | 13 | 0 |
| goal 3%, stop 1.5%, hold 60m | 412434 | $-62,123.44 | 320739 | $-106,733.03 | 27 | 1 |
| goal 3%, stop 1.5%, hold 120m | 331547 | $-35,088.94 | 255283 | $-73,246.81 | 38 | 1 |

The racer exits use the active racer plan: goal 0.8%, stop 5%, hold 720m. The fixed exits use stop 1.5% and hold 60 or 120m. All rows use the same watch-list entries, 0.08% round-trip contest cost, and $1,000 size.

## Setting table — tune-selected setting per coin and family

| Coin | Family | Entry | Exit | Tune net (n) | Test net (n) | Shuffle max | Result |
|---|---|---|---|---:|---:|---:|---|
| BTCUSD | up | up 3% over 6h, then up 0.05% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $143.49 (48) | $-78.62 (61) | $-56.03 | dies: test_not_positive, does_not_beat_shuffle |
| BTCUSD | dip | down 3% over 6h, then down 0.05% in 5m | goal 2%, stop 1.5%, hold 120m | $204.04 (74) | $66.26 (73) | $161.13 | dies: does_not_beat_shuffle |
| BTCUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $0.49 (5) | $-153.69 (10) | $-85.71 | dies: test_not_positive, does_not_beat_shuffle |
| ETHUSD | up | up 3% over 6h, then up 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $184.42 (72) | $-104.15 (48) | $-14.12 | dies: test_not_positive, does_not_beat_shuffle |
| ETHUSD | dip | down 2% over 6h, then down 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $17.78 (124) | $-174.35 (66) | $-70.73 | dies: test_not_positive, does_not_beat_shuffle |
| ETHUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $85.11 (19) | $95.68 (18) | $109.85 | dies: does_not_beat_shuffle |
| ARBUSD | up | up 2% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $10.39 (231) | $-107.50 (221) | $43.20 | dies: test_not_positive, does_not_beat_shuffle |
| ARBUSD | dip | down 2% over 6h, then down 0.05% in 5m | goal 2%, stop 1.5%, hold 120m | $501.65 (525) | $23.67 (277) | $104.65 | dies: does_not_beat_shuffle |
| ARBUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 120m | $-34.86 (27) | $168.23 (55) | $214.21 | dies: tune_not_positive, does_not_beat_shuffle |
| AVAXUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $52.55 (79) | $-85.81 (102) | $4.41 | dies: test_not_positive, does_not_beat_shuffle |
| AVAXUSD | dip | down 3% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $225.43 (140) | $36.00 (145) | $140.19 | dies: does_not_beat_shuffle |
| AVAXUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $50.45 (14) | $-76.68 (26) | $-69.04 | dies: test_not_positive, does_not_beat_shuffle |
| CRVUSD | up | up 3% over 6h, then up 0.25% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $-9.43 (234) | $-425.07 (304) | $-21.95 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| CRVUSD | dip | down 3% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $382.90 (242) | $-47.10 (234) | $65.98 | dies: test_not_positive, does_not_beat_shuffle |
| CRVUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $64.21 (27) | $125.99 (42) | $165.97 | dies: does_not_beat_shuffle |
| DOTUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 120m | $321.69 (167) | $-352.04 (200) | $-272.04 | dies: test_not_positive, does_not_beat_shuffle |
| DOTUSD | dip | down 3% over 6h, then down 0.25% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $155.95 (152) | $-457.40 (129) | $-245.67 | dies: test_not_positive, does_not_beat_shuffle |
| DOTUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-11.87 (27) | $-29.27 (25) | $-29.27 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| FILUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 60m | $142.24 (213) | $-151.72 (222) | $6.52 | dies: test_not_positive, does_not_beat_shuffle |
| FILUSD | dip | down 1% over 6h, then down 0.25% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $188.61 (441) | $-668.16 (419) | $-103.27 | dies: test_not_positive, does_not_beat_shuffle |
| FILUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $20.52 (46) | $70.28 (51) | $76.91 | dies: does_not_beat_shuffle |
| GRASSUSD | up | up 1% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $862.26 (972) | $292.84 (733) | $778.62 | dies: does_not_beat_shuffle |
| GRASSUSD | dip | down 2% over 6h, then down 0.05% in 5m | goal 3%, stop 1.5%, hold 60m | $1,124.94 (1095) | $528.80 (978) | $877.76 | dies: does_not_beat_shuffle |
| GRASSUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $161.37 (265) | $-262.40 (208) | $-100.54 | dies: test_not_positive, does_not_beat_shuffle |
| ADAUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 60m | $89.26 (168) | $-205.16 (225) | $-262.64 | dies: test_not_positive |
| ADAUSD | dip | down 3% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $8.99 (173) | $89.08 (159) | $272.04 | dies: does_not_beat_shuffle |
| ADAUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 120m | $-9.07 (23) | $-91.40 (27) | $-71.62 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| HBARUSD | up | up 2% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 60m | $9.59 (277) | $-133.19 (140) | $-34.17 | dies: test_not_positive, does_not_beat_shuffle |
| HBARUSD | dip | down 3% over 6h, then down 0.05% in 5m | goal 3%, stop 1.5%, hold 120m | $334.98 (142) | $-65.95 (32) | $-17.10 | dies: test_not_positive, does_not_beat_shuffle |
| HBARUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $121.26 (18) | $68.09 (13) | $68.09 | dies: does_not_beat_shuffle |
| KAITOUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 120m | $145.51 (243) | $-106.77 (306) | $-15.57 | dies: test_not_positive, does_not_beat_shuffle |
| KAITOUSD | dip | down 3% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $322.76 (257) | $-379.79 (405) | $-192.25 | dies: test_not_positive, does_not_beat_shuffle |
| KAITOUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-82.15 (65) | $-13.50 (82) | $15.13 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| LDOUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 60m | $-22.31 (189) | $-251.48 (254) | $-48.94 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| LDOUSD | dip | down 1% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $270.95 (360) | $201.90 (371) | $337.23 | dies: does_not_beat_shuffle |
| LDOUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $82.68 (55) | $-39.34 (47) | $18.66 | dies: test_not_positive, does_not_beat_shuffle |
| MOODENGUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 120m | $564.36 (338) | $-348.59 (218) | $-180.72 | dies: test_not_positive, does_not_beat_shuffle |
| MOODENGUSD | dip | down 3% over 6h, then down 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $466.77 (236) | $-65.09 (163) | $-11.00 | dies: test_not_positive, does_not_beat_shuffle |
| MOODENGUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $142.86 (102) | $-92.49 (66) | $-73.39 | dies: test_not_positive, does_not_beat_shuffle |
| NEARUSD | up | up 2% over 6h, then up 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $603.93 (402) | $-194.72 (501) | $-45.17 | dies: test_not_positive, does_not_beat_shuffle |
| NEARUSD | dip | down 1% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $641.35 (717) | $-188.28 (843) | $272.97 | dies: test_not_positive, does_not_beat_shuffle |
| NEARUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $249.17 (96) | $233.90 (112) | $243.53 | dies: does_not_beat_shuffle |
| PNUTUSD | up | up 1% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $294.24 (489) | $-449.91 (257) | $-241.09 | dies: test_not_positive, does_not_beat_shuffle |
| PNUTUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $430.80 (553) | $109.84 (290) | $326.11 | dies: does_not_beat_shuffle |
| PNUTUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-144.69 (96) | $-102.69 (16) | $-102.69 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| SOLUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 120m | $132.98 (115) | $-4.74 (93) | $10.47 | dies: test_not_positive, does_not_beat_shuffle |
| SOLUSD | dip | down 2% over 6h, then down 0.5% in 5m | goal 2%, stop 1.5%, hold 60m | $158.88 (189) | $-111.07 (138) | $-24.96 | dies: test_not_positive, does_not_beat_shuffle |
| SOLUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $44.65 (15) | $-70.81 (16) | $-3.39 | dies: test_not_positive, does_not_beat_shuffle |
| SUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 60m | $456.88 (326) | $117.97 (191) | $232.35 | dies: does_not_beat_shuffle |
| SUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $131.88 (493) | $291.07 (155) | $250.16 | **SURVIVES** |
| SUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $17.52 (69) | $-126.83 (41) | $-111.03 | dies: test_not_positive, does_not_beat_shuffle |
| TRUMPUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $-47.66 (208) | $-47.82 (322) | $122.42 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| TRUMPUSD | dip | down 2% over 6h, then down 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $96.46 (187) | $-528.91 (272) | $-277.71 | dies: test_not_positive, does_not_beat_shuffle |
| TRUMPUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $235.15 (56) | $674.30 (108) | $747.69 | dies: does_not_beat_shuffle |
| UNIUSD | up | up 2% over 6h, then up 0.05% in 5m | goal 3%, stop 1.5%, hold 60m | $310.23 (407) | $-155.69 (687) | $142.46 | dies: test_not_positive, does_not_beat_shuffle |
| UNIUSD | dip | down 2% over 6h, then down 0.05% in 5m | goal 3%, stop 1.5%, hold 60m | $390.00 (495) | $-258.24 (705) | $98.23 | dies: test_not_positive, does_not_beat_shuffle |
| UNIUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $108.24 (34) | $34.63 (59) | $72.46 | dies: does_not_beat_shuffle |
| XRPUSD | up | up 3% over 6h, then up 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $165.94 (88) | $93.57 (95) | $54.66 | **SURVIVES** |
| XRPUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $27.07 (86) | $59.87 (73) | $105.07 | dies: does_not_beat_shuffle |
| XRPUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $-24.84 (20) | $99.75 (23) | $107.84 | dies: tune_not_positive, does_not_beat_shuffle |
| ALGOUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 60m | $-129.83 (303) | $-122.21 (119) | $-36.22 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ALGOUSD | dip | down 1% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $281.12 (622) | $171.48 (201) | $227.36 | dies: does_not_beat_shuffle |
| ALGOUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $-2.66 (32) | $-98.22 (18) | $-47.42 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| APTUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $-53.94 (171) | $-100.70 (210) | $15.15 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| APTUSD | dip | down 1% over 6h, then down 0.5% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $189.18 (299) | $169.31 (290) | $460.25 | dies: does_not_beat_shuffle |
| APTUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $-41.99 (39) | $-59.98 (49) | $-50.94 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ETCUSD | up | up 2% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $90.70 (189) | $-169.43 (219) | $-96.75 | dies: test_not_positive, does_not_beat_shuffle |
| ETCUSD | dip | down 2% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $137.78 (153) | $-232.06 (154) | $-211.90 | dies: test_not_positive, does_not_beat_shuffle |
| ETCUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $87.15 (13) | $-11.73 (22) | $-4.53 | dies: test_not_positive, does_not_beat_shuffle |
| JTOUSD | up | up 1% over 6h, then up 0.05% in 5m | goal 3%, stop 1.5%, hold 60m | $1,119.27 (1479) | $-397.82 (1097) | $-207.93 | dies: test_not_positive, does_not_beat_shuffle |
| JTOUSD | dip | down 1% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $264.47 (718) | $-331.55 (561) | $-114.34 | dies: test_not_positive, does_not_beat_shuffle |
| JTOUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $107.76 (230) | $-128.04 (55) | $-93.04 | dies: test_not_positive, does_not_beat_shuffle |
| JUPUSD | up | up 2% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $275.70 (355) | $249.95 (305) | $468.28 | dies: does_not_beat_shuffle |
| JUPUSD | dip | down 1% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $236.09 (733) | $339.00 (740) | $431.76 | dies: does_not_beat_shuffle |
| JUPUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $87.63 (61) | $-48.73 (42) | $-3.37 | dies: test_not_positive, does_not_beat_shuffle |
| POLUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $138.98 (98) | $-50.99 (100) | $-14.79 | dies: test_not_positive, does_not_beat_shuffle |
| POLUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $330.12 (313) | $-104.15 (247) | $34.70 | dies: test_not_positive, does_not_beat_shuffle |
| POLUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $-120.90 (26) | $10.09 (30) | $43.51 | dies: tune_not_positive, does_not_beat_shuffle |
| POPCATUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 60m | $-93.20 (321) | $-100.52 (193) | $-5.76 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| POPCATUSD | dip | down 1% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $270.55 (891) | $79.71 (632) | $215.12 | dies: does_not_beat_shuffle |
| POPCATUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $-199.01 (72) | $-214.62 (47) | $-208.09 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| STXUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 120m | $414.26 (162) | $-55.01 (317) | $70.85 | dies: test_not_positive, does_not_beat_shuffle |
| STXUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $71.20 (385) | $-202.45 (457) | $-30.33 | dies: test_not_positive, does_not_beat_shuffle |
| STXUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $190.73 (56) | $-2.74 (81) | $-11.31 | dies: test_not_positive |
| SUIUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 2%, stop 1.5%, hold 120m | $11.27 (161) | $-168.69 (157) | $-76.80 | dies: test_not_positive, does_not_beat_shuffle |
| SUIUSD | dip | down 3% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 60m | $371.13 (283) | $94.76 (242) | $261.08 | dies: does_not_beat_shuffle |
| SUIUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-5.29 (44) | $6.44 (36) | $41.44 | dies: tune_not_positive, does_not_beat_shuffle |
| TAOUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 60m | $499.58 (436) | $-271.30 (253) | $-103.32 | dies: test_not_positive, does_not_beat_shuffle |
| TAOUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $571.73 (250) | $-36.96 (149) | $121.61 | dies: test_not_positive, does_not_beat_shuffle |
| TAOUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $208.06 (73) | $53.47 (31) | $67.87 | dies: does_not_beat_shuffle |
| TIAUSD | up | up 1% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $402.49 (464) | $-275.09 (470) | $94.18 | dies: test_not_positive, does_not_beat_shuffle |
| TIAUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $774.73 (526) | $-74.85 (510) | $-45.08 | dies: test_not_positive, does_not_beat_shuffle |
| TIAUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-57.65 (54) | $20.99 (68) | $116.83 | dies: tune_not_positive, does_not_beat_shuffle |
| TRXUSD | up | up 1% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 60m | $4.13 (24) | $-129.48 (22) | $-86.59 | dies: test_not_positive, does_not_beat_shuffle |
| TRXUSD | dip | down 1% over 6h, then down 0.5% in 5m | goal 2%, stop 1.5%, hold 60m | $-2.86 (10) | $-47.01 (27) | $-46.16 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| TRXUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $7.20 (1) | $-14.80 (6) | $-14.80 | dies: test_not_positive, does_not_beat_shuffle |
| WIFUSD | up | up 1% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 60m | $300.13 (934) | $-497.37 (781) | $-273.59 | dies: test_not_positive, does_not_beat_shuffle |
| WIFUSD | dip | down 2% over 6h, then down 0.05% in 5m | goal 2%, stop 1.5%, hold 120m | $342.82 (616) | $176.90 (490) | $236.42 | dies: does_not_beat_shuffle |
| WIFUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-29.37 (76) | $-37.76 (48) | $-2.76 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| AIXBTUSD | up | up 1% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $455.80 (785) | $-275.02 (231) | $-167.53 | dies: test_not_positive, does_not_beat_shuffle |
| AIXBTUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $183.35 (391) | $124.71 (56) | $109.27 | **SURVIVES** |
| AIXBTUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-24.49 (130) | $-0.57 (17) | $22.41 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ASTERUSD | up | up 3% over 6h, then up 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $-144.45 (131) | $-198.20 (81) | $-44.81 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ASTERUSD | dip | down 2% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $432.64 (286) | $129.77 (207) | $271.09 | dies: does_not_beat_shuffle |
| ASTERUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $-37.68 (35) | $41.88 (21) | $41.88 | dies: tune_not_positive, does_not_beat_shuffle |
| FARTCOINUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 2%, stop 1.5%, hold 120m | $-214.41 (590) | $-186.16 (183) | $-144.15 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| FARTCOINUSD | dip | down 3% over 6h, then down 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $734.84 (567) | $109.56 (126) | $223.21 | dies: does_not_beat_shuffle |
| FARTCOINUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | racer exits (goal 0.8%, stop 5%, hold 720m) | $62.53 (169) | $54.48 (30) | $63.56 | dies: does_not_beat_shuffle |
| HYPEUSD | up | up 1% over 6h, then up 0.05% in 5m | goal 2%, stop 1.5%, hold 120m | $209.44 (820) | $-444.50 (694) | $-137.02 | dies: test_not_positive, does_not_beat_shuffle |
| HYPEUSD | dip | down 1% over 6h, then down 0.05% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $734.79 (506) | $20.79 (414) | $148.53 | dies: does_not_beat_shuffle |
| HYPEUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $-16.89 (54) | $41.22 (29) | $67.39 | dies: tune_not_positive, does_not_beat_shuffle |
| PENGUUSD | up | up 1% over 6h, then up 0.05% in 5m | goal 3%, stop 1.5%, hold 60m | $330.19 (1220) | $-136.04 (462) | $-42.02 | dies: test_not_positive, does_not_beat_shuffle |
| PENGUUSD | dip | down 3% over 6h, then down 0.25% in 5m | racer exits (goal 0.8%, stop 5%, hold 720m) | $458.73 (292) | $38.70 (62) | $82.41 | dies: does_not_beat_shuffle |
| PENGUUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 120m | $-197.27 (78) | $-67.96 (18) | $-67.96 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| PUMPUSD | up | up 1% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $109.68 (825) | $-23.03 (451) | $108.68 | dies: test_not_positive, does_not_beat_shuffle |
| PUMPUSD | dip | down 2% over 6h, then down 0.05% in 5m | goal 3%, stop 1.5%, hold 120m | $254.77 (729) | $634.10 (304) | $803.81 | dies: does_not_beat_shuffle |
| PUMPUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $-158.92 (106) | $37.33 (64) | $72.57 | dies: tune_not_positive, does_not_beat_shuffle |
| VIRTUALUSD | up | up 2% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 120m | $44.55 (551) | $-300.55 (364) | $-116.10 | dies: test_not_positive, does_not_beat_shuffle |
| VIRTUALUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 60m | $213.26 (287) | $-115.27 (185) | $81.44 | dies: test_not_positive, does_not_beat_shuffle |
| VIRTUALUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 2%, stop 1.5%, hold 60m | $127.63 (104) | $-89.79 (41) | $-89.79 | dies: test_not_positive, does_not_beat_shuffle |
| XPLUSD | up | up 2% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 60m | $279.56 (913) | $-427.01 (624) | $-56.87 | dies: test_not_positive, does_not_beat_shuffle |
| XPLUSD | dip | down 1% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $561.61 (741) | $239.34 (559) | $626.37 | dies: does_not_beat_shuffle |
| XPLUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $-261.83 (180) | $-134.07 (94) | $-110.12 | dies: tune_not_positive, test_not_positive, does_not_beat_shuffle |
| ZECUSD | up | up 3% over 6h, then up 0.25% in 5m | goal 3%, stop 1.5%, hold 60m | $460.52 (590) | $-101.95 (528) | $167.67 | dies: test_not_positive, does_not_beat_shuffle |
| ZECUSD | dip | down 3% over 6h, then down 0.5% in 5m | goal 3%, stop 1.5%, hold 120m | $318.80 (428) | $-79.92 (336) | $52.86 | dies: test_not_positive, does_not_beat_shuffle |
| ZECUSD | racer | +2.5% over 24m with a green 5m bar (racer thrust entry) | goal 3%, stop 1.5%, hold 60m | $455.47 (160) | $124.72 (125) | $153.34 | dies: does_not_beat_shuffle |

## Threshold grid summary (pooled across tested coins, all exits)

This table shows whether 0.05% in 5m just fires on noise: trade counts and pooled test net over all tested coins and all 5 exits for each 6h/5m threshold.

| Family | 6h move | 5m move | Test trades (all exits) | Avg test net per coin ($) | Coins with any survivor at this threshold |
|---|---:|---:|---:|---:|---:|
| up | 1% | 0.05% | 148168 | -2263.84 | 0 |
| up | 1% | 0.25% | 118126 | -1924.97 | 0 |
| up | 1% | 0.5% | 71748 | -911.06 | 0 |
| up | 2% | 0.05% | 92781 | -1347.40 | 0 |
| up | 2% | 0.25% | 78528 | -1071.90 | 0 |
| up | 2% | 0.5% | 52837 | -712.75 | 0 |
| up | 3% | 0.05% | 59027 | -943.91 | 0 |
| up | 3% | 0.25% | 52023 | -822.30 | 0 |
| up | 3% | 0.5% | 37935 | -589.38 | 1 |
| dip | 1% | 0.05% | 154673 | -735.88 | 0 |
| dip | 1% | 0.25% | 118775 | -396.90 | 0 |
| dip | 1% | 0.5% | 65955 | -276.63 | 0 |
| dip | 2% | 0.05% | 91513 | -225.28 | 0 |
| dip | 2% | 0.25% | 75390 | -177.29 | 1 |
| dip | 2% | 0.5% | 47518 | -134.47 | 0 |
| dip | 3% | 0.05% | 53454 | -76.11 | 0 |
| dip | 3% | 0.25% | 46481 | -137.56 | 0 |
| dip | 3% | 0.5% | 32129 | -207.45 | 1 |

## Trades per month — survivors (test window Jul-Dec)

| Coin | Family | Jul | Aug | Sep | Oct | Nov | Dec | Test total |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| AIXBTUSD | dip | 11 | 23 | 21 | 1 | 0 | 0 | 56 |
| SUSD | dip | 38 | 42 | 73 | 2 | 0 | 0 | 155 |
| XRPUSD | up | 2 | 53 | 22 | 1 | 8 | 9 | 95 |

Tune-window monthly counts are in the JSON (`monthly` keys Jan-Jun are 0 in the test-only monthly map; tune trades are counted in the tune stats).

## Forward paper books started

- `champ_susd_dip_2pct_0p25pct_g3_s1p5_h120` — SUSD dip 2% / 0.25% / goal 3%, stop 1.5%, hold 120m; fixed stop at 1.5% below push entry; no trail; 5% risk size capped at $1,000 start stake.; tune $131.88 (493), test $291.07 (155), shuffle max $250.16
- `champ_xrp_up_3pct_0p5pct_racer_exits` — XRPUSD up 3% / 0.5% / racer exits: goal 0.8%, stop 5%, hold 720m; fixed stop at 5% below push entry; no trail; 5% risk size capped at $1,000 start stake.; tune $165.94 (88), test $93.57 (95), shuffle max $54.66
- `champ_aixbt_dip_3pct_0p5pct_g3_s1p5_h60` — AIXBTUSD dip 3% / 0.5% / goal 3%, stop 1.5%, hold 60m; fixed stop at 1.5% below push entry; no trail; 5% risk size capped at $1,000 start stake.; tune $183.35 (391), test $124.71 (56), shuffle max $109.27

## Limits

- 5m signal timing, push and exits are simulated on 5m bars. Exits use bar high/low; stop fills at min(open, stop) and goal at max(open, goal).
- Partial/ladder steps in racer active plan do not run before the 0.8% goal, so racer exits are modeled as goal 0.8%, stop 5%, hold 720m.
- 0.05% 5m threshold fires often; trade counts are much larger than 0.25/0.5%.
- Paper only; existing eight family books, three watch-path books, and seven wide books are not changed.

