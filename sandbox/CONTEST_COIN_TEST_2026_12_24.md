# Contest coin test — PENGU case and 5 rule rows (2026-12-24)

Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.

## Part 1 — PENGU/USD case

- Window: 2026-12-22 09:36 -> 2026-12-24 09:00 (America/Denver, UTC-7) = 2026-12-22 16:36 -> 2026-12-24 16:00 UTC. The user times are MST (UTC-7); the cache closes match the stated prices at those UTC times (first close 0.003045, last close 0.003454, window high 0.003489, low 0.003017).
- Data: kraken_scout/ohlcv_cache.db ohlcv1m PENGUUSD, read only, 2845 dense 1m bars, PENGU round-trip spread 0.1535%.

| Row | First entry (MST) | Entry $ | Exit (MST) | Exit $ | Exit cause | Result (gross / after spread) | $ on $1,000 | Trades in window | Window net $ |
|---|---|---:|---|---:|---|---:|---:|---:|---:|
| Current rule: entry +2.50%/24m, goal +1.50%, stop -1.25%, hold 180m | 13:41 | 0.003164 | 14:28 | 0.003211 | goal | +1.50% / +1.35% | +13.47 | 2 | -0.70 |
| Entry +1.50%/24m, same exit as row 1 | 13:28 | 0.003141 | 14:06 | 0.003189 | goal | +1.53% / +1.38% | +13.75 | 5 | +32.01 |
| Entry +1.50%/24m, exit as row 1 plus trend break | 13:28 | 0.003141 | 13:37 | 0.003127 | trend_break | -0.45% / -0.60% | -5.99 | 10 | +3.94 |
| Entry +1.50%/24m, trend break only, stop -1.25%, hold cap 12h | 13:28 | 0.003141 | 13:37 | 0.003127 | trend_break | -0.45% / -0.60% | -5.99 | 10 | +3.94 |
| Entry +2.00%/24m, same exit as row 1 | 13:28 | 0.003141 | 14:06 | 0.003189 | goal | +1.53% / +1.38% | +13.75 | 4 | -2.98 |

The engine has one slot and no cooldown, so it re-enters on the next 1-minute signal after an exit; the table shows the first trade for each row (entry, exit, result) and the whole window count and net in the last two columns. Every trade of every row is in the JSON (`pengu_case.rowN.trades`). Row 3 and row 4 are the same trade sequence in this window: no trade reached the +1.50% goal before a trend break, the stop, or the window end.

- PENGU is one of the 41 coins left out of the year test below: no whole-year 1m tape (live cache only, partial history).
- PENGU trend-line stats on the loaded slice: 109 %K cross-down through the descending line, 104 with %K below %D.

## Part 2 — 5 rows on the 54 contest coins, whole year, 72 starts

- Tape: 13 whole-year coins, 2026-01-01 00:00 to 2026-12-23 01:30 UTC (512730 minutes, 356.0625 days).
- Tested coins (13): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD.
- Left out for lack of whole-year 1m history (41): LINKUSD, BCHUSD, DOGEUSD, ARBUSD, AAVEUSD, BNBUSD, CRVUSD, DOTUSD, FILUSD, GRASSUSD, HBARUSD, INJUSD, KAITOUSD, LDOUSD, LTCUSD, MOODENGUSD, PNUTUSD, SUSD, TRUMPUSD, WLDUSD, ALGOUSD, APTUSD, ATOMUSD, ETCUSD, JTOUSD, JUPUSD, ONDOUSD, OPUSD, POLUSD, POPCATUSD, RENDERUSD, STXUSD, TIAUSD, WIFUSD, AIXBTUSD, ASTERUSD, FARTCOINUSD, PENGUUSD, PUMPUSD, VIRTUALUSD, XPLUSD.
- Contest: $1,000 start, goal +12% ($1,120), loss line $970 (-3%), full $1,000 slot, one position, no swap. 72 starts (every 5th day, day 0..355).
- Rules: entry is a 24-minute close move of at least the row's threshold, entered at the signal minute close. Exit row 1/2/5: stop -1.25%, goal +1.50%, hold 180m; stop wins a same-minute tie; 1m high/low taps; stop fills at min(open, stop), goal at max(open, goal).
- Row 3 adds the trend-break exit (same minute close) to the row 1 exit; whichever comes first. Row 4 is the trend-break exit only, stop -1.25%, no fixed goal, hold cap 720m.
- Trend break: Slow Stochastic 14/3/3 on 1m closes; slow %K crosses down through a descending trendline of its swing highs (2-bar fractal highs, last 10 swings, +/-2.0 %K touch, most touches wins) while below %D, OR a 1m close below the move's higher low (last confirmed swing low inside the 24m move, confirmed by entry; else the move's low).
- Fill drag: qty = $1,000 / entry price; excess over the entry 5m bar's volume fills at that bar's high; excess over the exit 5m bar's volume fills at its low. Own coin round-trip spread from `spread_table.json`.
- Pass metrics below use the spread-only net (same as the current-rule reports); the fill-drag-included passes are shown in the next column.

| Row | Passes /72 (spread only) | Passes /72 (with drag) | Median days to +12% | Worst days to pass | Runs hitting -3% | Win rate | Trades/day | Fill drag $/trade | Full-walk net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Current rule: entry +2.50%/24m, goal +1.50%, stop -1.25%, hold 180m | 9/72 | 9/72 | 9.66 | 50.88 | 63 | 44.2% | 5.06 | $0.01 | $-1,427.18 |
| Entry +1.50%/24m, same exit as row 1 | 7/72 | 7/72 | 1.82 | 5.88 | 65 | 44.1% | 10.50 | $0.02 | $-3,135.85 |
| Entry +1.50%/24m, exit as row 1 plus trend break | 4/72 | 4/72 | 3.70 | 7.95 | 67 | 40.9% | 17.64 | $0.01 | $-4,478.13 |
| Entry +1.50%/24m, trend break only, stop -1.25%, hold cap 12h | 10/72 | 10/72 | 2.18 | 8.72 | 62 | 37.5% | 12.88 | $0.00 | $-2,477.57 |
| Entry +2.00%/24m, same exit as row 1 | 8/72 | 8/72 | 5.95 | 17.22 | 63 | 43.9% | 7.42 | $0.01 | $-2,373.34 |

Outcome counts (spread-only walk):

| Row | Trades | stop | goal | time | trend_break | higher_low_close | open/other |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current rule: entry +2.50%/24m, goal +1.50%, stop -1.25%, hold 180m | 1801 | 979 | 787 | 35 | 0 | 0 | 0 |
| Entry +1.50%/24m, same exit as row 1 | 3739 | 1923 | 1525 | 291 | 0 | 0 | 0 |
| Entry +1.50%/24m, exit as row 1 plus trend break | 6281 | 1087 | 1127 | 134 | 2861 | 1072 | 0 |
| Entry +1.50%/24m, trend break only, stop -1.25%, hold cap 12h | 4588 | 853 | 0 | 68 | 2748 | 919 | 0 |
| Entry +2.00%/24m, same exit as row 1 | 2642 | 1412 | 1118 | 112 | 0 | 0 | 0 |

**Answer:** No clear beat: row 1 current rule passes 9/72; row 2 (+1.50% entry, same exit) 7/72; row 3 (+1.50% entry, fixed exit plus trend break) 4/72; row 4 (+1.50% entry, trend-break exit only) 10/72; row 5 (+2.00% entry) 8/72. With fill drag: 9/72, 7/72, 4/72, 10/72, 8/72. So the +1.50% entry with a trend-break exit does not clearly beat the current rule at passing contests (at most one extra start of 72).

### Coins left out

| Coin | Why |
|---|---|
| LINKUSD | live cache 2026-09-03..2026-12-24 (54131 bars, partial) |
| BCHUSD | Aug 13..2026-08-22 partial from Trades backfill (3726 bars); live cache 2026-12-21..2026-12-24 (4386 bars, partial) |
| DOGEUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume) |
| ARBUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume); live cache 2026-09-03..2026-12-24 (53484 bars, partial) |
| AAVEUSD | Aug 13..2026-08-21 partial from Trades backfill (3754 bars); live cache 2026-12-21..2026-12-24 (4386 bars, partial) |
| BNBUSD | Aug 13..2026-08-20 partial from Trades backfill (5473 bars); live cache 2026-12-21..2026-12-24 (4386 bars, partial) |
| CRVUSD | live cache 2026-09-03..2026-12-24 (42941 bars, partial) |
| DOTUSD | live cache 2026-09-03..2026-12-24 (56443 bars, partial) |
| FILUSD | live cache 2026-09-03..2026-12-24 (39926 bars, partial) |
| GRASSUSD | live cache 2026-09-03..2026-12-24 (27499 bars, partial) |
| HBARUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume); live cache 2026-09-03..2026-12-24 (49839 bars, partial) |
| INJUSD | Aug 13..2026-11-02 partial from Trades backfill (73272 bars); live cache 2026-12-21..2026-12-24 (4384 bars, partial) |
| KAITOUSD | Aug 13..2026-12-24 partial from Trades backfill (18779 bars); live cache 2026-12-21..2026-12-24 (4384 bars, partial) |
| LDOUSD | live cache 2026-09-03..2026-12-24 (32882 bars, partial) |
| LTCUSD | live cache 2026-09-03..2026-12-24 (58900 bars, partial) |
| MOODENGUSD | live cache 2026-09-03..2026-12-24 (31447 bars, partial) |
| PNUTUSD | Aug 13..2026-08-29 partial from Trades backfill (2977 bars); live cache 2026-12-21..2026-12-24 (4368 bars, partial) |
| SUSD | live cache 2026-10-13..2026-12-24 (104689 bars, partial) |
| TRUMPUSD | live cache 2026-12-21..2026-12-24 (4725 bars, partial) |
| WLDUSD | live cache 2026-09-03..2026-12-24 (46657 bars, partial) |
| ALGOUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume); live cache 2026-09-03..2026-12-24 (47961 bars, partial) |
| APTUSD | live cache 2026-09-03..2026-12-24 (42771 bars, partial) |
| ATOMUSD | live cache 2026-09-03..2026-12-24 (43071 bars, partial) |
| ETCUSD | live cache 2026-12-21..2026-12-24 (4726 bars, partial) |
| JTOUSD | Aug 13..2026-11-08 partial from Trades backfill (48932 bars); live cache 2026-12-21..2026-12-24 (4384 bars, partial) |
| JUPUSD | live cache 2026-09-03..2026-12-24 (42332 bars, partial) |
| ONDOUSD | live cache 2026-09-03..2026-12-24 (52342 bars, partial) |
| OPUSD | live cache 2026-09-03..2026-12-24 (39667 bars, partial) |
| POLUSD | live cache 2026-09-03..2026-12-24 (40926 bars, partial) |
| POPCATUSD | Aug 13..2026-08-22 partial from Trades backfill (1997 bars); live cache 2026-12-21..2026-12-24 (4384 bars, partial) |
| RENDERUSD | live cache 2026-09-03..2026-12-24 (44528 bars, partial) |
| STXUSD | Aug 13..2026-08-25 partial from Trades backfill (3684 bars); live cache 2026-12-21..2026-12-24 (4384 bars, partial) |
| TIAUSD | live cache 2026-09-03..2026-12-24 (47764 bars, partial) |
| WIFUSD | live cache 2026-09-03..2026-12-24 (42954 bars, partial) |
| AIXBTUSD | Aug 13..2026-12-01 partial from Trades backfill (3842 bars); live cache 2026-10-13..2026-12-24 (104689 bars, partial) |
| ASTERUSD | Aug 13..2026-08-25 partial from Trades backfill (3355 bars); live cache 2026-12-21..2026-12-24 (4386 bars, partial) |
| FARTCOINUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume); live cache 2026-09-03..2026-12-24 (44152 bars, partial) |
| PENGUUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume); live cache 2026-09-03..2026-12-24 (49440 bars, partial) |
| PUMPUSD | Jan 1..Aug 12 only (Kraken Futures cheap_bars_1m.npz, no volume); live cache 2026-09-03..2026-12-24 (48214 bars, partial) |
| VIRTUALUSD | Aug 13..2026-08-21 partial from Trades backfill (1770 bars); live cache 2026-12-21..2026-12-24 (4383 bars, partial) |
| XPLUSD | live cache 2026-09-03..2026-12-24 (42766 bars, partial) |

Notes:
- The live Scout cache `ohlcv_cache.db` has partial 1m rows for several of the left-out coins, but not a whole-year continuous tape; the whole-year 1m tape exists only for the 13 spread-tracked contest coins. Mixing partial windows would break the 72-start contest.
- Trend-break fills use the 1m close of the signal minute; the stop and goal use 1m high/low taps, with stop first on a same-minute tie.
- The engine has one slot and no cooldown, so a trade can re-enter on the next minute after an exit (row 3 trades 17.6 times a day).
- Trend-break caveat: in this implementation the %K-below-%D condition was true on about 96% of the %K trendline cross-downs (e.g. BTCUSD 22,393 of 23,190), so the trend-break exit behaves mostly like a fast %K trendline cross-down exit. A stricter reading of 'crossing below %D' (fresh cross on the same bar) would give fewer trend-break exits and results nearer to row 2.
- Fill drag is small: $1,000 entries usually happen on high-volume signal bars and fit inside the 5m bar's volume; total drag over the year is $14 (row 1) to $65 (row 3).
- Files: `contest_coin_test_2026_12_24.json`, `CONTEST_COIN_TEST_2026_12_24.md`, `contest_coin_test_2026_12_24.py`.
