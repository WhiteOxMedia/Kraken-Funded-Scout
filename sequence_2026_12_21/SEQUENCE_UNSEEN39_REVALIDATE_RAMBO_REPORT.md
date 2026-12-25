# Re-validate 39-day coin-best rows on the main tape (Rambo)

- Created: 2026-12-21T20:54:05.848038+00:00
- Branch: `sandbox-results`. Paper only; no book started; no live file changed.
- Source rows: 13 coin-best rows from the 39 unseen days (`sweep_out/sequence_unseen39_rambo.json`, 2026-08-13..2026-09-21).
- Main tape: `race_bars_back.npz` first 224 days 2026-01-01..2026-08-12; tune half days 0-111, test half days 112-223.
- Setting is fixed from the 39-day slice; it is not re-picked.
- Fixed-setting shuffle: 20 whole-day block shuffles inside each half, stitched at the previous close, same seeds as the first scan, same fixed setting on every shuffled tape.
- Pass rule: tune trades >= 10, tune net > 0, test trades >= 10, test net > 0, and test net > fixed-setting shuffle max. Net % is mean net per trade, same as the first scan.
- Floor walk: one position from $1,000; order = min($1,000, 5% * balance / stop); floor $970 checked on worst open mark and realised close; full 224 days walked.

## Re-validation table

| Coin | Pattern | Setting | Tune net % (trades) | Test net % (trades) | Shuffle max % | Pass/Fail | Reasons |
|---|---|---|---|---|---|---|---|
| ADAUSD | dip | W5 X3% G5% H60 | 1.1324 (5) | 0.0000 (0) | 0.0000 | FAIL | tune_trades<10, test_trades<10, test_net<=0, test_net<=shuffle_max |
| AVAXUSD | hump | W15 X1.5% G5% H240 | -0.2197 (114) | -0.0836 (61) | -0.0766 | FAIL | tune_net<=0, test_net<=0, test_net<=shuffle_max |
| BTCUSD | hump | W5 X1.5% G2% H60 | 0.2349 (13) | -0.2630 (3) | -0.2630 | FAIL | test_trades<10, test_net<=0, test_net<=shuffle_max |
| ETHUSD | hump | W15 X2.5% G5% H240 | -0.5508 (26) | -0.7338 (7) | -0.1100 | FAIL | test_trades<10, tune_net<=0, test_net<=0, test_net<=shuffle_max |
| HYPEUSD | dip | W5 X3% G5% H120 | -0.2743 (2) | -0.6967 (2) | -0.6967 | FAIL | tune_trades<10, test_trades<10, tune_net<=0, test_net<=0, test_net<=shuffle_max |
| NEARUSD | hump | W5 X3% G5% H240 | 1.7807 (6) | -0.7162 (9) | -0.6826 | FAIL | tune_trades<10, test_trades<10, test_net<=0, test_net<=shuffle_max |
| SOLUSD | hump | W5 X3% G2% H240 | 0.7145 (5) | -0.7100 (1) | 0.9085 | FAIL | tune_trades<10, test_trades<10, test_net<=0, test_net<=shuffle_max |
| SUIUSD | dip | W5 X3% G3% H240 | -0.2009 (7) | 1.2788 (4) | 1.7141 | FAIL | tune_trades<10, test_trades<10, tune_net<=0, test_net<=shuffle_max |
| TAOUSD | hump | W15 X3% G3% H120 | 0.3315 (38) | 0.8862 (15) | 0.8713 | PASS | - |
| TRXUSD | dip | W5 X1% G2% H120 | -0.1275 (1) | -0.3449 (6) | -0.1867 | FAIL | tune_trades<10, test_trades<10, tune_net<=0, test_net<=0, test_net<=shuffle_max |
| UNIUSD | dip | W5 X3% G5% H120 | -1.0873 (14) | 0.2011 (3) | 1.1061 | FAIL | test_trades<10, tune_net<=0, test_net<=shuffle_max |
| XRPUSD | hump | W15 X2.5% G5% H120 | -0.3198 (36) | 0.5606 (2) | 0.6133 | FAIL | test_trades<10, tune_net<=0, test_net<=shuffle_max |
| ZECUSD | dip | W5 X3% G3% H240 | 1.0258 (14) | 0.1716 (35) | 0.1453 | PASS | - |
| AVAXUSD (ref) | dip | W15 X2.5% G5% H60 | 0.7291 (29) | 1.1175 (19) | 0.8871 | PASS | - |

- 13-row survivors: **2 of 13**: TAOUSD, ZECUSD.
- Survivors that stay above $970 on the main-tape walk: ZECUSD.
- Survivors that breach $970 on the main-tape walk: TAOUSD (worst $933.51).
- Reference locked AVAX dip: **PASS** (tune 0.7291%/29 trades, test 1.1175%/19 trades, shuffle max 0.8871%; main walk final $1248.00, worst $991.28, floor safe).

## Floor flags on the 39 days and main tape

| Coin | Pattern | Setting | 39d worst $ | 39d floor safe | Main walk worst $ | Main walk final $ | Main floor safe | Main floor touch |
|---|---|---|---|---|---|---|---|---|
| AVAXUSD | hump | W15 X1.5% G5% H240 | 938.3877 | NO | 729.16 | 866.90 | NO | open_mark 2026-01-31 |
| SUIUSD | hump | W5 X3% G5% H120 | 956.4739 | NO | 914.40 | 1015.33 | NO | open_mark 2026-01-07 |
| UNIUSD | hump | W5 X3% G5% H240 | 946.1381 | NO | 940.45 | 962.70 | NO | open_mark 2026-02-11 |
| ZECUSD | hump | W15 X2.5% G5% H240 | 944.2645 | NO | 764.71 | 1432.38 | NO | open_mark 2026-01-08 |

- A coin that pays but dips under $970 is not useful for a contest.

## Per-coin prediction matrix decision

- Matrix entry = a coin with a fixed setting that PASSES re-validation on the main tape and stays above the $970 floor on the main-tape walk.
- Earned a matrix entry: ZECUSD, AVAXUSD.
- Passed re-validation but floor breach, so no matrix entry: TAOUSD (worst $933.51).
- Easy-days luck / no entry: ADAUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TRXUSD, UNIUSD, XRPUSD.
- Note: AVAXUSD enters through the locked AVAX dip reference even if its 39-day coin-best hump row fails.

## Plain limits

- These are fixed-setting tests on the main tape. No 39-day setting was re-picked.
- A row that fails here is not proven bad for all settings; this exact 39-day setting just did not survive re-validation.
- Simulation only; no live config, book or phone push changed.

Files: `sweep_out/sequence_unseen39_revalidate_rambo.json`, `sequence_unseen39_revalidate_2026_12_21.py`, this report.
