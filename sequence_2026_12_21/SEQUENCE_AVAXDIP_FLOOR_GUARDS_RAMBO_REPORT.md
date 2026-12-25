# AVAX floor starts and two guards: 1.5% stop vs 60m cool-down (Rambo)

- Created: 2026-12-23T01:02:31+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- Base frozen rule: 15-minute drop 2.5%, 1m close turns up 0.625% from the low, AVAX spread 0.0348%, push $0.10, wait cap 90m, enter at push price; goal +5%, stop -2%, hold 90m; full $1,000 slot, one position, no swap.
- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch. All 263 start days on the continuous tape (2026-01-01..2026-09-20).
- Unseen half: old 39-day unseen slice loaded alone (2026-08-13..2026-09-20); reports unseen net/trades/worst, usual 8 sample starts, and all 39 unseen start days.

## 1. The 6 floor-touch starts (control, goal +5%, stop -2%)

### Start 2026-02-02 (day 32) — FAIL_floor — floor {'at': 'open_mark', 'entry_day': 36, 'entry_minute': 51857, 'worst_mark_usd': 962.9911, 'balance_before': 1010.2344}

- Trades inside this start: 6; final net $10.23; worst balance $962.99.
- Trade 1: entry 2026-02-02 at $9.67; exit 2026-02-02 at $9.86 after 90m; outcome time; worst net -1.5268%; low after entry -1.492%; max up after entry 3.2629%; net 1.8843%; PnL $18.84; balance before $1,000.00, worst mark $984.73.
- Trade 2: entry 2026-02-05 at $8.96; exit 2026-02-05 at $8.78 after 7m; stop at -2% (stop price $8.78); low after entry -2.567%; max up after entry 0.3348%; net -2.0349%; PnL $-20.35; balance before $1,018.84, worst mark $992.82.
- Trade 3: entry 2026-02-05 at $8.82; exit 2026-02-05 at $9.05 after 90m; outcome time; worst net -1.6663%; low after entry -1.6314%; max up after entry 2.675%; net 2.5269%; PnL $25.27; balance before $998.49, worst mark $981.83.
- Trade 4: entry 2026-02-05 at $8.47; exit 2026-02-05 at $8.30 after 14m; stop at -2% (stop price $8.30); low after entry -2.051%; max up after entry 1.0173%; net -2.0349%; PnL $-20.35; balance before $1,023.76, worst mark $1,002.90.
- Trade 5: entry 2026-02-05 at $8.37; exit 2026-02-05 at $8.43 after 90m; outcome time; worst net -1.588%; low after entry -1.5532%; max up after entry 2.1505%; net 0.682%; PnL $6.82; balance before $1,003.41, worst mark $987.53.
- Trade 6: entry 2026-02-06 at $7.89; exit 2026-02-06 at $7.73 after 2m; stop at -2% (stop price $7.73); low after entry -4.6895%; max up after entry 0.1267%; net -2.0349%; PnL $-20.35; balance before $1,010.23, worst mark $962.99.

### Start 2026-02-03 (day 33) — FAIL_floor — floor {'at': 'open_mark', 'entry_day': 35, 'entry_minute': 51325, 'worst_mark_usd': 962.9889, 'balance_before': 979.6515}

- Trades inside this start: 2; final net $-20.35; worst balance $962.99.
- Trade 1: entry 2026-02-05 at $8.96; exit 2026-02-05 at $8.78 after 7m; stop at -2% (stop price $8.78); low after entry -2.567%; max up after entry 0.3348%; net -2.0349%; PnL $-20.35; balance before $1,000.00, worst mark $973.98.
- Trade 2: entry 2026-02-05 at $8.82; exit 2026-02-05 at $9.05 after 90m; outcome time; worst net -1.6663%; low after entry -1.6314%; max up after entry 2.675%; net 2.5269%; PnL $25.27; balance before $979.65, worst mark $962.99.

### Start 2026-02-04 (day 34) — FAIL_floor — floor {'at': 'open_mark', 'entry_day': 35, 'entry_minute': 51325, 'worst_mark_usd': 962.9889, 'balance_before': 979.6515}

- Trades inside this start: 2; final net $-20.35; worst balance $962.99.
- Trade 1: entry 2026-02-05 at $8.96; exit 2026-02-05 at $8.78 after 7m; stop at -2% (stop price $8.78); low after entry -2.567%; max up after entry 0.3348%; net -2.0349%; PnL $-20.35; balance before $1,000.00, worst mark $973.98.
- Trade 2: entry 2026-02-05 at $8.82; exit 2026-02-05 at $9.05 after 90m; outcome time; worst net -1.6663%; low after entry -1.6314%; max up after entry 2.675%; net 2.5269%; PnL $25.27; balance before $979.65, worst mark $962.99.

### Start 2026-02-05 (day 35) — FAIL_floor — floor {'at': 'open_mark', 'entry_day': 35, 'entry_minute': 51325, 'worst_mark_usd': 962.9889, 'balance_before': 979.6515}

- Trades inside this start: 2; final net $-20.35; worst balance $962.99.
- Trade 1: entry 2026-02-05 at $8.96; exit 2026-02-05 at $8.78 after 7m; stop at -2% (stop price $8.78); low after entry -2.567%; max up after entry 0.3348%; net -2.0349%; PnL $-20.35; balance before $1,000.00, worst mark $973.98.
- Trade 2: entry 2026-02-05 at $8.82; exit 2026-02-05 at $9.05 after 90m; outcome time; worst net -1.6663%; low after entry -1.6314%; max up after entry 2.675%; net 2.5269%; PnL $25.27; balance before $979.65, worst mark $962.99.

### Start 2026-02-06 (day 36) — FAIL_floor — floor {'at': 'open_mark', 'entry_day': 36, 'entry_minute': 51857, 'worst_mark_usd': 952.7567, 'balance_before': 1000.0}

- Trades inside this start: 1; final net $0.00; worst balance $952.76.
- Trade 1: entry 2026-02-06 at $7.89; exit 2026-02-06 at $7.73 after 2m; stop at -2% (stop price $7.73); low after entry -4.6895%; max up after entry 0.1267%; net -2.0349%; PnL $-20.35; balance before $1,000.00, worst mark $952.76.

### Start 2026-06-06 (day 156) — FAIL_floor — floor {'at': 'open_mark', 'entry_day': 156, 'entry_minute': 224916, 'worst_mark_usd': 969.4398, 'balance_before': 979.6515}

- Trades inside this start: 2; final net $-20.35; worst balance $969.44.
- Trade 1: entry 2026-06-06 at $6.40; exit 2026-06-06 at $6.28 after 12m; stop at -2% (stop price $6.28); low after entry -2.1685%; max up after entry -0.1385%; net -2.0349%; PnL $-20.35; balance before $1,000.00, worst mark $977.97.
- Trade 2: entry 2026-06-06 at $6.29; exit 2026-06-06 at $6.60 after 84m; outcome goal; worst net -1.0212%; low after entry -0.9863%; max up after entry 5.0748%; net 4.9652%; PnL $49.65; balance before $979.65, worst mark $969.44.

- **What the 5 February starts shared (2026-02-02, 2026-02-03, 2026-02-04, 2026-02-05, 2026-02-06):** all five hold at least one -2% stop in the Feb 5-6 fall. The Feb 3, 4 and 5 starts run the same two Feb 5 trades: a stop at 8.9600 -> 8.7808 in 7 minutes (-2.03%, low -2.57%), then a second trade that dipped 1.63% (worst net -1.67%) and touched the floor at the open mark before closing at +2.53% time. The Feb 2 start had 6 trades and touched the floor on the Feb 6 gap stop at 7.8900 -> 7.7322 in 2 minutes (low -4.69%). The Feb 6 start touched the floor at once on that same gap stop.
- **The June start (2026-06-06):** first trade 6.4039 -> 6.2758 stop in 12 minutes (-2.03%, low -2.17%); second trade 6.2860 dipped only 0.99% (worst net -1.02%) and touched the floor at 969.44 on the open mark, then recovered to +4.97% goal. The prior stop left a thin cushion, so a small dip crossed 970 without another 2% stop.
- **Overlap:** these 6 starts are not 6 separate episodes: Feb 3, 4 and 5 share the same two Feb 5 trades. There are 4 distinct floor trade paths: Feb 2, Feb 3-5, Feb 6 and Jun 6.

## 2. Why each guard might help (said before running)

- **Guard A (stop -1.5% instead of -2%):** a tighter stop cuts a bad trade sooner, so a single losing trade takes less of the account toward the $970 floor.
- **Guard B (60-minute cool-down after a stop or losing exit):** after a loss the next AVAX dip may come while the market is still falling; waiting 60 minutes skips that second hit.

## 3. Results — all 263 start days

| Variant | Passes /263 | Pass % | Median days | Worst days | Floor touches | Full-tape net $ | Mean net/start $ | Full-tape trades | Median trades/start | Goal/stop/time outcomes | Unseen net $ | Unseen trades | Unseen 8-start passes/floor | Unseen all-39 passes/floor | Unseen worst $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---|---:|
| Control: frozen rule (stop -2%) | 170/263 | 64.64% | 75.26 | 137.05 | 6 | $428.95 | $118.00 | 39 | 9.0 | {'time': 31, 'stop': 5, 'goal': 3} | $100.04 | 6 | 0/8 / 0 | 0/39 / 0 | $992.77 |
| Guard A: tighter stop -1.5% | 122/263 | 46.39% | 61.75 | 102.25 | 54 | $348.85 | $92.42 | 43 | 9.0 | {'time': 28, 'stop': 12, 'goal': 3} | $100.04 | 6 | 0/8 / 0 | 0/39 / 0 | $992.77 |
| Guard B: 60m cool-down after a losing exit | 158/263 | 60.08% | 81.81 | 170.31 | 18 | $278.55 | $120.77 | 34 | 9.0 | {'time': 28, 'stop': 5, 'goal': 1} | $100.04 | 6 | 0/8 / 0 | 0/39 / 0 | $992.77 |

- Control matches f467c7a: 170/263 passes, 64.64%, median 75.26 days, worst 137.05, 6 floors, full net $428.95 on 39 trades, mean net $118.00.

## 4. Verdict on each guard

- **Guard A: tighter stop -1.5%:** WORSE. Passes 122/263 (46.39%, -48 starts vs control); median days 61.75; worst days 102.25; floor touches 54; full net $348.85 (-80.10 vs control); mean net $92.42 (-25.58); full trades 43; outcomes {'time': 28, 'stop': 12, 'goal': 3}; unseen $100.04 on 6 trades, 8-start 0/8 with 0 floors.
- **Guard B: 60m cool-down after a losing exit:** WORSE. Passes 158/263 (60.08%, -12 starts vs control); median days 81.81; worst days 170.31; floor touches 18; full net $278.55 (-150.40 vs control); mean net $120.77 (+2.78); full trades 34; outcomes {'time': 28, 'stop': 5, 'goal': 1}; unseen $100.04 on 6 trades, 8-start 0/8 with 0 floors.

- **No guard wins:** neither lifts the pass share without cutting net. Keep the frozen rule (goal +5%, stop -2%, hold 90m).

## 5. Controls and limits

- AVAXUSD only; real watch-row path; own spread 0.0348%; full $1,000 slot; one position; no swap.
- Frozen entry: 15m drop 2.5%, pullback 0.625%, push $0.10, wait cap 90m. Base exit goal +5%, stop -2%, hold 90m.
- Guard A changes one thing: stop -1.5% instead of -2%. Guard B changes one thing: no new AVAX trade for 60 minutes after a stop or a losing exit (net <= 0).
- All 263 start days on the continuous tape (2026-01-01..2026-09-20), same as f467c7a. Start uses rows added at or after its start minute; tape end before target/floor = FAIL_no_target.
- Contest path: start $1,000, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch.
- Unseen half is the old 39-day unseen slice loaded alone (2026-08-13..2026-09-20): full-tape unseen net/trades/worst and the usual 8 sample starts, plus all 39 unseen start days. Unseen 8-sample starts are short.

Files: `sweep_out/sequence_avaxdip_floor_guards_rambo.json`, `sequence_avaxdip_floor_guards_2026_12_23.py`, this report.
