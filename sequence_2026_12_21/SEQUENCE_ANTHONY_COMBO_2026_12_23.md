# Anthony's five entries combined: rows 1-5 on ZEC, best row on 13 coins (Rocky)

- Created: 2026-12-23T05:09:28+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before any floor touch; full $1,000 slot; coin's own spread and own depth (entry excess at entry bar high, exit excess at exit bar low).
- Fresh tape split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day. Tune/test daily 50-day bias and 20-day IB range use whole-tape history; signals and trades run on the slice.

## Choices made before the run

- Entry a_keeper_fast: +2.5% 1m close move over 24m; watch row at signal close; push $0.10 net above watch price after coin spread within 180m; buy at push price (gap open). Setup signal = signal bar; entry = push bar.
- Entry b_resistance_flip: 15m candles; swing high 2 before/2 after; 2+ touches within 0.2% in last 200 candles; level=mean touch; flip close >0.1% above level with prev close <= level; retest low within 0.1% above level and close > level; buy break of retest high (gap open); close below level before retest/entry voids. Setup signal = retest candle start; entry = first 1m bar in 15m break bucket reaching retest high.
- Entry c_john_wick: daily 50-day filter (completed UTC daily closes); 5m JW: body <=35% range, lower wick >=3x body, close below close 5 bars ago, low lowest of 5-candle stretch, close above low; arm; first later 5m bar same UTC day and NY date with high > JW high; buy JW high or gap open; close below JW low voids; expires at day change; no ATR skip because shared exit replaces tested target. Setup signal = JW candle start; entry = first 1m bar in 5m break bucket reaching JW high.
- Entry d_4_8_16: SMA 15m; fresh 4-over-8/16 cross; first pullback candle low <=8x1.001, close>open, close>=8 sets trigger at its high; later break of high; stop=16 at entry bar close; exit on close below current 16; stop first on tie; no goal/time cap. Used only in row 5 with its own exit.
- Entry e_initial_balance: 1m; IB 9:30-10:30 ET; skip day if IB width > 20-day avg UTC daily H-L range (whole-tape history); breakdown close < IB low after 10:30 ET; steam-out two candles no new low below leg low with one lower wick >=0.5x body (new low resets; failed pair voids day); back above IB low; retest low within 0.1% of IB low and close above it; buy break of retest high (gap open); close below IB low before retest/entry voids; one setup per ET day. Setup signal = retest candle start; entry = 1m break bar.
- Shared exit: goal +1.5%, stop -1.0%, hold 180 one-minute bars; exits scan next 180 1m bars after entry bar; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread/depth; entry excess at entry bar high, exit excess at exit bar low; positions with no valid exit window skipped.
- Sequencing: Rows 1-4 and single baselines: one position at a time, no swap; sort by entry minute, priority a,b,c,e, push timestamp, signal number; next entry must be at or after last exit minute (same-bar re-entry allowed as in the tested keeper path); start takes setups with setup signal minute >= start minute.
- Row 2 filter: At entry minute, last completed UTC daily close > 50-day simple average; fewer than 50 completed days -> skip.
- Rows 3 and 4 agreement: Uses setup signal minutes. Row 3: at least 2 distinct setups including own have setup signals in a 60-minute window containing own signal, all signals at or before entry minute. Row 4: all 4 shared setups a,b,c,e. No lookahead.
- Row 5: Row 1 plus 4/8/16 own trades running beside it; each sleeve one position at a time and own exit; each trade full $1,000 slot; overlap between sleeves allowed; net sum; worst checks realised balance plus sum of open worst marks (conservative); pass/floor at exits and entry marks.
- Split and best-row pick: ZEC tune 2026-09-21->2026-11-16 (56d, 12 starts); test 2026-11-16->2026-12-23 (37.0625d, 8 starts); whole year 2026-01-01->2026-12-23 (356.0625d, 72 starts). Daily/IB history from whole tape. Best row 1-5 picked on tune by passes, net, fewer floor touches, fewer trades (tie -> lower row); runs on all 13 coins whole year.
- Keeper: +2.5% 24m 1m close move, $0.10 push, wait 180m, goal +1.5%, stop -1.0%, hold 180m, own spread/depth, same starts.
- Days shown for passes are median days to pass over passing starts; '-' when no start passed. Trades by setup counts the closed trades selected in that row. Single a/b/c/e baselines use the shared exit; 4/8/16 alone uses its own exit.

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-16)

| Row | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Trades by setup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 Any setup (a, b, c, e) | 320 | 46.2% | +1.23 | -1.01 | 3/12 | 9.59 | $85.25 | $871.88 | 8 | keeper 98, resistance 94, johnwick 122, ib 6 |
| 2 Any setup + daily 50-day filter | 193 | 45.1% | +1.14 | -1.00 | 0/12 | - | -$65.92 | $842.15 | 7 | keeper 27, resistance 42, johnwick 122, ib 2 |
| 3 Two or more setups agree within 60m | 60 | 48.3% | +1.30 | -1.05 | 1/12 | 30.98 | $50.53 | $918.00 | 3 | keeper 24, resistance 20, johnwick 15, ib 1 |
| 4 All four setups agree within 60m | 0 | - | - | - | 0/12 | - | $0.00 | $1,000.00 | 0 | - |
| 5 Row 1 + 4/8/16 own trades beside it | 411 | 41.1% | +1.35 | -0.91 | 2/12 | 7.17 | $76.90 | $897.04 | 9 | keeper 98, resistance 94, johnwick 122, ib 6, four_eight_sixteen 91 |
| Keeper (1m fast rule) | 100 | 46.0% | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 | - |
| Base: a keeper fast alone | 100 | 46.0% | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 | keeper 100 |
| Base: b resistance flip alone | 112 | 50.0% | +1.16 | -0.99 | 4/12 | 26.92 | $96.31 | $959.12 | 5 | resistance 112 |
| Base: c John Wick alone | 131 | 46.6% | +1.12 | -0.97 | 0/12 | - | -$0.66 | $920.01 | 7 | johnwick 131 |
| Base: e Initial Balance alone | 6 | 83.3% | +1.44 | -1.06 | 0/12 | - | $61.41 | $995.90 | 0 | ib 6 |
| Base: d 4/8/16 alone (own exit) | 91 | 23.1% | +2.17 | -0.66 | 3/12 | 18.75 | -$8.35 | $979.62 | 8 | four_eight_sixteen 91 |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick the row)

| Row | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Trades by setup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 Any setup (a, b, c, e) | 349 | 50.4% | +1.40 | -1.04 | 5/8 | 4.93 | $656.87 | $851.27 | 3 | keeper 274, resistance 70, ib 5 |
| 2 Any setup + daily 50-day filter | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | - |
| 3 Two or more setups agree within 60m | 88 | 56.8% | +1.41 | -1.03 | 4/8 | 8.64 | $311.78 | $981.16 | 1 | keeper 74, resistance 13, ib 1 |
| 4 All four setups agree within 60m | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | - |
| 5 Row 1 + 4/8/16 own trades beside it | 414 | 46.6% | +1.39 | -0.99 | 3/8 | 6.88 | $503.66 | $846.98 | 5 | keeper 274, resistance 70, ib 5, four_eight_sixteen 65 |
| Keeper (1m fast rule) | 276 | 51.1% | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 | - |
| Base: a keeper fast alone | 276 | 51.1% | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 | keeper 276 |
| Base: b resistance flip alone | 79 | 46.8% | +1.26 | -0.98 | 1/8 | 13.86 | $56.79 | $933.46 | 3 | resistance 79 |
| Base: c John Wick alone | 0 | - | - | - | 0/8 | - | $0.00 | $1,000.00 | 0 | - |
| Base: e Initial Balance alone | 5 | 40.0% | +0.85 | -1.06 | 0/8 | - | -$14.77 | $977.17 | 0 | ib 5 |
| Base: d 4/8/16 alone (own exit) | 65 | 26.1% | +1.34 | -0.79 | 0/8 | - | -$153.21 | $838.95 | 5 | four_eight_sixteen 65 |

## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23)

| Row | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Trades by setup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 Any setup (a, b, c, e) | 2512 | 47.0% | +1.32 | -1.02 | 21/72 | 5.10 | $2,065.03 | $640.38 | 51 | keeper 1216, resistance 616, johnwick 666, ib 14 |
| 2 Any setup + daily 50-day filter | 1280 | 47.3% | +1.26 | -1.00 | 19/72 | 9.50 | $856.63 | $893.93 | 40 | keeper 362, resistance 247, johnwick 666, ib 5 |
| 3 Two or more setups agree within 60m | 456 | 50.0% | +1.36 | -1.03 | 31/72 | 30.63 | $752.36 | $939.80 | 38 | keeper 238, resistance 119, johnwick 93, ib 6 |
| 4 All four setups agree within 60m | 0 | - | - | - | 0/72 | - | $0.00 | $1,000.00 | 0 | - |
| 5 Row 1 + 4/8/16 own trades beside it | 3115 | 43.2% | +1.47 | -0.94 | 17/72 | 2.76 | $3,117.49 | $757.92 | 55 | keeper 1216, resistance 616, johnwick 666, ib 14, four_eight_sixteen 603 |
| Keeper (1m fast rule) | 1236 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | - |
| Base: a keeper fast alone | 1236 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | keeper 1236 |
| Base: b resistance flip alone | 738 | 45.9% | +1.23 | -0.96 | 20/72 | 25.15 | $314.17 | $822.46 | 47 | resistance 738 |
| Base: c John Wick alone | 726 | 45.5% | +1.18 | -0.99 | 9/72 | 25.39 | -$35.05 | $798.62 | 49 | johnwick 726 |
| Base: e Initial Balance alone | 18 | 61.1% | +1.33 | -1.06 | 0/72 | - | $72.45 | $988.04 | 2 | ib 18 |
| Base: d 4/8/16 alone (own exit) | 603 | 27.5% | +2.54 | -0.73 | 23/72 | 11.75 | $1,052.45 | $965.36 | 47 | four_eight_sixteen 603 |

## 4. Agreement and row 4 diagnostics

| Segment | Raw candidates a/b/c/e | Shared ready trades | Signal counts a/b/c/e | 2+ clusters | All-4 clusters | Row 3 eligible trades | Row 4 eligible trades | Row 3 trades | Row 4 trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| ZEC tune | 396/149/181/6 | 732 | 396/141/181/6 | 45 | 0 | 131 | 0 | 60 | 0 |
| ZEC test | 896/95/0/5 | 996 | 896/93/0/5 | 23 | 0 | 216 | 0 | 88 | 0 |
| ZEC whole | 4446/952/923/18 | 6339 | 4446/909/923/18 | 283 | 0 | 1207 | 0 | 456 | 0 |

- **Row 4 ever fires?** No. Row 4 trades: tune 0, test 0, whole 0. Eligible row 4 entry candidates before slot sequencing: tune 0, test 0, whole 0. All-4 signal clusters: tune 0, test 0, whole 0; across the 13-coin whole-year diagnostics: 0. The four shared-exit setups never agree within 60 minutes.

## 5. Best row on ZEC tune and all 13 coins whole year

- **Best row picked on the ZEC tune half:** row 1 — 1 Any setup (a, b, c, e).

| Coin | Row trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Trades by setup | Keeper passes | Keeper net $ | Keeper trades | Keeper floor | Beats keeper? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| ADAUSD | 1145 | 45.2% | +1.03 | -0.84 | 11/72 | 20.65 | $63.51 | $858.37 | 58 | keeper 161, resistance 625, johnwick 338, ib 21 | 11/72 | $24.44 | 165 | 55 | YES |
| AVAXUSD | 994 | 45.6% | +0.94 | -0.78 | 9/72 | 16.58 | $55.31 | $748.49 | 59 | keeper 127, resistance 559, johnwick 305, ib 3 | 49/72 | $304.65 | 131 | 7 | NO |
| BTCUSD | 1044 | 50.7% | +0.53 | -0.53 | 21/72 | 53.27 | $90.38 | $882.15 | 47 | keeper 50, resistance 446, johnwick 526, ib 22 | 0/72 | -$30.18 | 51 | 27 | YES |
| ETHUSD | 1178 | 48.7% | +0.75 | -0.63 | 19/72 | 17.37 | $508.76 | $925.20 | 50 | keeper 119, resistance 508, johnwick 527, ib 24 | 61/72 | $453.78 | 121 | 5 | NO |
| HYPEUSD | 1510 | 46.6% | +1.14 | -0.90 | 22/72 | 12.38 | $780.21 | $945.98 | 46 | keeper 334, resistance 548, johnwick 615, ib 13 | 31/72 | $273.13 | 340 | 36 | NO |
| NEARUSD | 1934 | 43.2% | +1.30 | -0.99 | 12/72 | 8.26 | -$74.98 | $630.62 | 59 | keeper 643, resistance 646, johnwick 633, ib 12 | 20/72 | $284.49 | 661 | 50 | NO |
| SOLUSD | 1158 | 47.1% | +0.78 | -0.70 | 8/72 | 14.21 | -$48.60 | $847.12 | 62 | keeper 123, resistance 562, johnwick 443, ib 30 | 6/72 | -$6.99 | 124 | 24 | YES |
| SUIUSD | 1317 | 45.3% | +1.10 | -0.88 | 24/72 | 15.30 | $245.42 | $828.21 | 47 | keeper 282, resistance 636, johnwick 384, ib 15 | 47/72 | $522.01 | 285 | 19 | NO |
| TAOUSD | 1513 | 43.7% | +1.17 | -0.96 | 11/72 | 7.63 | -$437.70 | $498.24 | 59 | keeper 327, resistance 697, johnwick 478, ib 11 | 9/72 | -$23.75 | 335 | 60 | YES |
| TRXUSD | 682 | 47.2% | +0.33 | -0.33 | 3/72 | 128.41 | -$151.78 | $840.63 | 58 | keeper 35, resistance 205, johnwick 430, ib 12 | 0/72 | -$44.89 | 35 | 61 | YES |
| UNIUSD | 1350 | 45.9% | +1.15 | -0.95 | 20/72 | 15.17 | $167.76 | $565.85 | 46 | keeper 337, resistance 679, johnwick 327, ib 7 | 3/72 | $61.93 | 343 | 63 | YES |
| XRPUSD | 1068 | 43.4% | +0.83 | -0.72 | 13/72 | 42.34 | -$487.72 | $477.08 | 58 | keeper 153, resistance 568, johnwick 314, ib 33 | 19/72 | -$115.74 | 154 | 27 | NO |
| ZECUSD | 2512 | 47.0% | +1.32 | -1.02 | 21/72 | 5.10 | $2,065.03 | $640.38 | 51 | keeper 1216, resistance 616, johnwick 666, ib 14 | 35/72 | $1,684.86 | 1236 | 37 | NO |

- Coins where row 1 beats its keeper on the rank key (passes, net, fewer floor touches, fewer trades): 6/13 (ADAUSD, BTCUSD, SOLUSD, TAOUSD, TRXUSD, UNIUSD).

## 6. Verdict

- **Which row wins:** by the pre-set tune rule, row 1 wins the ZEC tune half among rows 1-5 (3/12 passes, $85.25; row 5 2/12, $76.90; row 3 1/12; rows 2 and 4 zero). Row 1 also leads the rows on test (5/8, $656.87 vs row 3 4/8 and row 5 3/8). On the ZEC whole year no row dominates: row 3 has the most passes (31/72, $752.36), row 5 has the best net ($3,117.49 on 17/72), row 1 has 21/72 and $2,065.03. Keeper on the whole year: 35/72, $1,684.86.
- **Against the keeper on ZEC:** row 1 does not beat the keeper on tune (3/12 vs 5/12, $85.25 vs $89.63), beats it on test (5/8 vs 3/8, $656.87 vs $598.17, 3 vs 5 floor touches), and does not beat it on the whole year (21/72 vs 35/72, $2,065.03 vs $1,684.86; row 1 has higher net but 51 floor touches vs 37).
- **Does combining beat one setup alone?** Best single baseline on tune is a keeper fast alone (5/12, $89.63); row 1 does not beat it on tune. On test, row 1 beats best single a keeper fast alone (3/8, $598.17). On the whole year best single is a keeper fast alone (35/72, $1,684.86); row 1 does not beat it (21/72, $2,065.03). Row 5 has higher whole-year net ($3,117.49) but only 17/72 passes and 55 floor touches; row 3 gets 31/72 passes but $752.36 net. So combining does not beat the keeper alone on tune or whole, but row 1 beats it on the test half.
- **Row 1 vs row 5 (does 4/8/16 beside row 1 help?):** whole year row 1 21/72, $2,065.03, 2512 trades, 51 floor touches; row 5 17/72, $3,117.49, 3115 trades, 55 floor touches.
- **Rows on the ZEC whole year (passes, net):** row 1 21/72, $2,065.03; row 2 19/72, $856.63; row 3 31/72, $752.36; row 4 0/72, $0.00; row 5 17/72, $3,117.49.
- **Row 4 ever fires:** no.
- **Best row on 13 coins whole year:** row 1 beats its keeper on the pass-first rank on 6/13 coins (ADAUSD, BTCUSD, SOLUSD, TAOUSD, TRXUSD, UNIUSD). Only 3/13 improve both passes and net: ADAUSD, BTCUSD, UNIUSD. ADAUSD ties keeper passes (11/72) with higher net (+$63.51 vs +$24.44); BTCUSD and UNIUSD gain passes and net. SOLUSD, TAOUSD and TRXUSD gain passes but lose more money, so they are not real wins. ZECUSD, AVAXUSD, ETHUSD, HYPEUSD, NEARUSD, SUIUSD and XRPUSD do not beat their keeper.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Limits

- Entry triggers from the tested scripts are reused exactly; shared exit replaces each test's own exit on rows 1-4. Entry bar low is not used for stop/worst (same as keeper exit scan). Stops fill at the stop price, goals at the goal price; depth excess uses the bar high on entry and bar low on exit. Rows 1-4 and single baselines allow the next entry at or after the last exit minute (same-bar re-entry, as in the tested keeper path); single a alone reproduces the keeper exactly on all three ZEC segments.
- Agreement uses setup signal minutes (bar start times) and requires all signals at or before the entry minute; a setup signal may be older than 60 minutes as long as the agreeing set fits inside a 60-minute window containing the candidate's own signal. Row 3/4 windows are not required to be disjoint across candidates; slot sequencing selects the actual trades.
- Row 5 allows overlap between the row 1 sleeve and the 4/8/16 sleeve; worst balance sums open trades' worst marks, which is conservative when the worst marks do not occur at the same minute.
- Tune/test slices rebuild 1m/5m/15m bars from the slice only; daily 50-day bias and 20-day IB range use whole-tape history. Whole-year starts share overlapping days. Mean/median days only cover passing starts.
- The all-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).

## Files

- `sequence_2026_12_21/sequence_anthony_combo_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_combo_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_COMBO_2026_12_23.md` — this report.
