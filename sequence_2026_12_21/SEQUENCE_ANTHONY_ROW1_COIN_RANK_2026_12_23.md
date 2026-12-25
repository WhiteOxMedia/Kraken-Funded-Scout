# Anthony's row 1 ranked by coin, setup work and top-three shared basket (Rocky)

- Created: 2026-12-23T05:25:36+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No active rule changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before any floor touch; full $1,000 slot; coin's own spread and own depth (entry excess at entry bar high, exit excess at exit bar low).
- Whole year: 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day (0..355). Daily 50-day bias and 20-day IB range use whole-tape history.
- Passes by month counts passing start days in the UTC calendar month of the start day; cells show passes/starts for that month.

## Choices made before the run

- Row 1 entries: a keeper fast, b resistance flip 15m, c John Wick daily 50-day filter, e Initial Balance 1m; exact tested triggers.
- Shared exit: goal +1.5%, stop -1.0%, hold 180 one-minute bars; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread and depth.
- Sequencing: one position at a time, no swap; sort by entry minute, setup a,b,c,e, push timestamp, signal number, signal minute; next entry at or after last exit minute; start takes setup signal minute >= start minute.
- Ranking rule: passes first, then net; exact ties fewer floor touches, fewer trades, then coin code. Top three = first three.
- Keeper benchmark named by the user: Stated user benchmark: ZEC keeper 36/72, median 17.76 days, net +$939.22 (earlier POC/demand/trendline report). Combo keeper same ZEC tape: 35/72, median 17.59, +$1,684.86. Beat = more passes, or equal passes and higher net.
- Basket rule: Top three coins as ONE shared book, one $1,000 slot, same row 1 entry/exit/sequencing/tie rules, coin order = top-three rank order. Keeper on same basket = keeper fast entry with shared exit, same one shared slot and coin order. Same whole year and 72 starts.

## 1. Per-coin row 1 table: all 13 coins, whole year, 72 starts

Ranked by passes first, then net. The top three coins are the first three rows.

| Rank | Coin | Trades | Win rate | Passes | Median days | Net $ | Worst balance | Floor touches | Passes by month (Jan..Dec) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | SUIUSD | 1317 | 45.3% | 24/72 | 15.30 | $245.42 | $828.21 | 47 | Jan 0/7 Feb 3/5 Mar 3/6 Apr 3/6 May 2/7 Jun 0/6 Jul 3/6 Aug 3/6 Sep 2/6 Oct 1/6 Nov 4/6 Dec 0/5 |
| 2 | HYPEUSD | 1510 | 46.6% | 22/72 | 12.38 | $780.21 | $945.98 | 46 | Jan 6/7 Feb 0/5 Mar 0/6 Apr 0/6 May 1/7 Jun 1/6 Jul 2/6 Aug 2/6 Sep 3/6 Oct 4/6 Nov 3/6 Dec 0/5 |
| 3 | ZECUSD | 2512 | 47.0% | 21/72 | 5.10 | $2,065.03 | $640.38 | 51 | Jan 1/7 Feb 0/5 Mar 2/6 Apr 2/6 May 2/7 Jun 1/6 Jul 1/6 Aug 2/6 Sep 3/6 Oct 2/6 Nov 2/6 Dec 3/5 |
| 4 | BTCUSD | 1044 | 50.7% | 21/72 | 53.27 | $90.38 | $882.15 | 47 | Jan 0/7 Feb 1/5 Mar 5/6 Apr 3/6 May 0/7 Jun 2/6 Jul 6/6 Aug 2/6 Sep 2/6 Oct 0/6 Nov 0/6 Dec 0/5 |
| 5 | UNIUSD | 1350 | 45.9% | 20/72 | 15.17 | $167.76 | $565.85 | 46 | Jan 0/7 Feb 0/5 Mar 2/6 Apr 3/6 May 2/7 Jun 2/6 Jul 3/6 Aug 2/6 Sep 2/6 Oct 3/6 Nov 1/6 Dec 0/5 |
| 6 | ETHUSD | 1178 | 48.7% | 19/72 | 17.37 | $508.76 | $925.20 | 50 | Jan 0/7 Feb 3/5 Mar 1/6 Apr 2/6 May 0/7 Jun 0/6 Jul 3/6 Aug 4/6 Sep 0/6 Oct 1/6 Nov 4/6 Dec 1/5 |
| 7 | XRPUSD | 1068 | 43.4% | 13/72 | 42.34 | -$487.72 | $477.08 | 58 | Jan 0/7 Feb 0/5 Mar 2/6 Apr 4/6 May 5/7 Jun 0/6 Jul 0/6 Aug 2/6 Sep 0/6 Oct 0/6 Nov 0/6 Dec 0/5 |
| 8 | NEARUSD | 1934 | 43.2% | 12/72 | 8.26 | -$74.98 | $630.62 | 59 | Jan 0/7 Feb 0/5 Mar 0/6 Apr 0/6 May 3/7 Jun 1/6 Jul 2/6 Aug 4/6 Sep 1/6 Oct 0/6 Nov 0/6 Dec 1/5 |
| 9 | ADAUSD | 1145 | 45.2% | 11/72 | 20.65 | $63.51 | $858.37 | 58 | Jan 0/7 Feb 3/5 Mar 4/6 Apr 1/6 May 1/7 Jun 1/6 Jul 0/6 Aug 0/6 Sep 1/6 Oct 0/6 Nov 0/6 Dec 0/5 |
| 10 | TAOUSD | 1513 | 43.7% | 11/72 | 7.63 | -$437.70 | $498.24 | 59 | Jan 1/7 Feb 1/5 Mar 1/6 Apr 4/6 May 1/7 Jun 0/6 Jul 0/6 Aug 1/6 Sep 0/6 Oct 0/6 Nov 2/6 Dec 0/5 |
| 11 | AVAXUSD | 994 | 45.6% | 9/72 | 16.58 | $55.31 | $748.49 | 59 | Jan 0/7 Feb 4/5 Mar 1/6 Apr 0/6 May 0/7 Jun 0/6 Jul 0/6 Aug 0/6 Sep 3/6 Oct 1/6 Nov 0/6 Dec 0/5 |
| 12 | SOLUSD | 1158 | 47.1% | 8/72 | 14.21 | -$48.60 | $847.12 | 62 | Jan 0/7 Feb 2/5 Mar 2/6 Apr 0/6 May 0/7 Jun 1/6 Jul 0/6 Aug 1/6 Sep 0/6 Oct 0/6 Nov 2/6 Dec 0/5 |
| 13 | TRXUSD | 682 | 47.2% | 3/72 | 128.41 | -$151.78 | $840.63 | 58 | Jan 3/7 Feb 0/5 Mar 0/6 Apr 0/6 May 0/7 Jun 0/6 Jul 0/6 Aug 0/6 Sep 0/6 Oct 0/6 Nov 0/6 Dec 0/5 |

### Passes per month (passes/starts) matrix

| Coin | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SUIUSD | 0/7 | 3/5 | 3/6 | 3/6 | 2/7 | 0/6 | 3/6 | 3/6 | 2/6 | 1/6 | 4/6 | 0/5 | 24/72 |
| HYPEUSD | 6/7 | 0/5 | 0/6 | 0/6 | 1/7 | 1/6 | 2/6 | 2/6 | 3/6 | 4/6 | 3/6 | 0/5 | 22/72 |
| ZECUSD | 1/7 | 0/5 | 2/6 | 2/6 | 2/7 | 1/6 | 1/6 | 2/6 | 3/6 | 2/6 | 2/6 | 3/5 | 21/72 |
| BTCUSD | 0/7 | 1/5 | 5/6 | 3/6 | 0/7 | 2/6 | 6/6 | 2/6 | 2/6 | 0/6 | 0/6 | 0/5 | 21/72 |
| UNIUSD | 0/7 | 0/5 | 2/6 | 3/6 | 2/7 | 2/6 | 3/6 | 2/6 | 2/6 | 3/6 | 1/6 | 0/5 | 20/72 |
| ETHUSD | 0/7 | 3/5 | 1/6 | 2/6 | 0/7 | 0/6 | 3/6 | 4/6 | 0/6 | 1/6 | 4/6 | 1/5 | 19/72 |
| XRPUSD | 0/7 | 0/5 | 2/6 | 4/6 | 5/7 | 0/6 | 0/6 | 2/6 | 0/6 | 0/6 | 0/6 | 0/5 | 13/72 |
| NEARUSD | 0/7 | 0/5 | 0/6 | 0/6 | 3/7 | 1/6 | 2/6 | 4/6 | 1/6 | 0/6 | 0/6 | 1/5 | 12/72 |
| ADAUSD | 0/7 | 3/5 | 4/6 | 1/6 | 1/7 | 1/6 | 0/6 | 0/6 | 1/6 | 0/6 | 0/6 | 0/5 | 11/72 |
| TAOUSD | 1/7 | 1/5 | 1/6 | 4/6 | 1/7 | 0/6 | 0/6 | 1/6 | 0/6 | 0/6 | 2/6 | 0/5 | 11/72 |
| AVAXUSD | 0/7 | 4/5 | 1/6 | 0/6 | 0/7 | 0/6 | 0/6 | 0/6 | 3/6 | 1/6 | 0/6 | 0/5 | 9/72 |
| SOLUSD | 0/7 | 2/5 | 2/6 | 0/6 | 0/7 | 1/6 | 0/6 | 1/6 | 0/6 | 0/6 | 2/6 | 0/5 | 8/72 |
| TRXUSD | 3/7 | 0/5 | 0/6 | 0/6 | 0/7 | 0/6 | 0/6 | 0/6 | 0/6 | 0/6 | 0/6 | 0/5 | 3/72 |

## 2. Coins that beat the keeper's own numbers on ZEC

- Stated ZEC keeper benchmark: **36/72 passes, median 17.76 days, net $939.22** (1078 trades, 36 floor touches).
- Combo keeper on the same ZEC tape (prior combo test): 35/72 passes, median 17.59 days, net $1,684.86 (1236 trades, 37 floor touches).
- **Coins beating the stated ZEC keeper on the passes-first rank (more passes, or equal passes and higher net):** none.
- **Coins beating the combo keeper on the passes-first rank:** none.
- Closest on passes: SUIUSD 24/72 passes (short by 12), net $245.42.
- Coins beating the stated keeper's net alone (net > $939.22): ZECUSD.
- The stated ZEC keeper numbers come from the earlier POC/demand/trendline keeper report; the combo keeper on this same tape is shown beside it. No coin beats the stated 36/72 passes, so no coin beats the stated ZEC keeper on the passes-first rank.

## 3. Which setup did the work on each top-three coin

- Setup detail is on the full-tape row 1 sequence (start day 0): trades, win rate, and net for each of the four setups. A trade belongs to the setup whose entry fired it.

| Coin | Setup | Trades | Wins | Win rate | Net $ | Work? |
|---|---|---:|---:|---:|---:|---|
| SUIUSD | a keeper fast | 282 | 139 | 49.3% | $542.70 | YES |
| SUIUSD | b resistance flip | 636 | 280 | 44.0% | -$227.25 |  |
| SUIUSD | c John Wick | 384 | 174 | 45.3% | -$12.30 |  |
| SUIUSD | e Initial Balance | 15 | 4 | 26.7% | -$57.72 |  |
| HYPEUSD | a keeper fast | 334 | 149 | 44.6% | $285.13 |  |
| HYPEUSD | b resistance flip | 548 | 257 | 46.9% | $301.32 | YES |
| HYPEUSD | c John Wick | 615 | 295 | 48.0% | $270.48 |  |
| HYPEUSD | e Initial Balance | 13 | 3 | 23.1% | -$76.72 |  |
| ZECUSD | a keeper fast | 1216 | 584 | 48.0% | $1,703.52 | YES |
| ZECUSD | b resistance flip | 616 | 280 | 45.5% | $268.93 |  |
| ZECUSD | c John Wick | 666 | 307 | 46.1% | $27.74 |  |
| ZECUSD | e Initial Balance | 14 | 9 | 64.3% | $64.85 |  |

- **SUIUSD:** a keeper fast did the work by net: 282 trades, 49.3% win rate, $542.70 net.
- **HYPEUSD:** b resistance flip did the work by net: 548 trades, 46.9% win rate, $301.32 net.
- **ZECUSD:** a keeper fast did the work by net: 1216 trades, 48.0% win rate, $1,703.52 net.
- "Did the work" = highest net contribution among the four setups on that coin's full-tape row 1 sequence. All four setup rows are shown so the choice is visible.

## 4. Top-three combined basket, one shared slot, whole year

- Basket coins (rank order): **SUIUSD, HYPEUSD, ZECUSD**.
- One shared $1,000 slot across the three coins; one position at a time, no swap; same entry, shared exit, priority and tie rules as row 1; coin order = top-three rank order. Keeper on the same basket uses the keeper fast entry with the shared exit, same one shared slot and coin order.

| Book | Trades | Win rate | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|
| Row 1 top-three basket | 3348 | 46.8% | 25/72 | 5.64 | $1,971.05 | $794.02 | 47 |
| Keeper on same basket | 1381 | 47.1% | 33/72 | 11.90 | $1,798.64 | $843.95 | 39 |
| Stated ZEC keeper benchmark (reference) | 1078 | - | 36/72 | 17.76 | $939.22 | - | 36 |

- Basket by coin (trades): ZECUSD 1510, HYPEUSD 981, SUIUSD 857.
- Basket passes by month: Jan 1/7 Feb 1/5 Mar 0/6 Apr 4/6 May 3/7 Jun 1/6 Jul 3/6 Aug 2/6 Sep 4/6 Oct 2/6 Nov 3/6 Dec 1/5.
- **Basket vs keeper on the same basket:** passes 25/72 vs 33/72; median days 5.64 vs 11.90; net $1,971.05 vs $1,798.64; worst balance $794.02 vs $843.95; floor touches 47 vs 39.
- **Basket vs stated ZEC keeper benchmark:** passes 25/72 vs 36/72; net $1,971.05 vs $939.22; floor touches 47 vs 36.

## 5. Verdict

- **Top three coins:** 1) SUIUSD 24/72, $245.42; 2) HYPEUSD 22/72, $780.21; 3) ZECUSD 21/72, $2,065.03.
- **Beats the ZEC keeper's own numbers (36/72, 17.76 days, +$939.22)?** No coin beats the stated 36/72 passes. SUIUSD has the most passes (24/72, short by 12), and ZECUSD beats the $939.22 net alone. Against the combo keeper on the same ZEC tape (35/72), the answer is also no.
- **Setup work:** SUIUSD — a keeper fast 282 trades, 49.3% wins, $542.70; HYPEUSD — b resistance flip 548 trades, 46.9% wins, $301.32; ZECUSD — a keeper fast 1216 trades, 48.0% wins, $1,703.52.
- **Basket vs keeper:** row 1 top-three basket 25/72 passes, $1,971.05 net, 47 floor touches; keeper on the same basket 33/72, $1,798.64 net, 39 floor touches; stated ZEC keeper 36/72, $939.22, 36 floor touches.
- **Model notes:** each of the 13 coins has its own row 1 numbers appended under its coin in `sandbox/coin_prediction_models.json` as `edge_only_note` with `active_rule: false`; no active rule changed. ADAUSD and HYPEUSD had no model list before this run, so their lists were created.
- **Prior guard result recorded:** the coin-set floor guard did not beat the keeper on passes and floor touches together in any segment; the row 1 Set 1 (ADA/BTC/UNI) whole-year result (16/72, +$115.06, 54 floor touches vs keeper 3/72, -$11.74, 65 floor touches) is kept noted as the only set that beats the keeper on both on the whole year, and not as an active rule.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Limits

- Row 1 entries and shared exit are the exact tested rules; 4/8/16 is not in row 1 and is not used here. Entry bar low is not used for stop/worst (same as keeper exit scan). Stops fill at the stop price, goals at the goal price; depth excess uses bar high on entry and bar low on exit.
- One position at a time per coin; same-bar re-entry at the last exit minute is allowed, as in the tested keeper path. Setup priority a,b,c,e and push/signal tie order are the tested row 1 rules.
- Monthly passes use the UTC month of the start day, not the month the target was reached. Whole-year starts overlap in time. Median days cover passing starts only. Floor touches count starts that touch the floor. Basket uses one shared slot, so trades from different coins can block each other; this is not a sum of the three single-coin books.
- The all-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted tapes). Stated ZEC keeper numbers are from the earlier keeper report; combo keeper on this tape is shown beside them.

## Files

- `sequence_2026_12_21/sequence_anthony_row1_coin_rank_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_row1_coin_rank_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_ROW1_COIN_RANK_2026_12_23.md` — this report.
- `sandbox/coin_prediction_models.json` — edge-only notes for each of the 13 coins (`active_rule`: false).
