# Own-rule sweep for the 7 coins that borrow the AVAX rule — XRP, SOL, BTC, SUI, UNI, NEAR, TRX (Rocky)

- Created: 2026-12-23T01:51:28+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. No paper book started.
- Each coin got its own sweep of entry and exit settings. No AVAX setting was copied across.
- Tapes: main slice days 0..223 (224 days); unseen slice days 224..262 (39 days) loaded alone. Main starts: 45 fresh starts every 5th day. Unseen starts: 8.
- Entry: 1m dip. Close is X% below the close W minutes before; track the low; turn up P = K x X from the low makes a watch row at that close. Enter when the row shows the push figure U on a $1,000 row (within the hold cap H minutes); no push = no trade. Real watch-row path, one position, no swap.
- Exit: goal G%, stop S%, stop first on a same-bar tie, else the close at the hold cap H. Bar gaps are skipped; the timeout uses the last valid bar in the window.
- Fill and cost: full $1,000 slot. The coin's own round-trip spread from `spread_table.json` and the coin's own depth from the tape volume (`<COIN>_V`): qty above the entry bar volume fills at that bar's high; qty above the exit bar volume fills at that bar's low.
- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the worst open mark and on the realised close; pass = target before any floor touch. Full $1,000 slot on every trade.
- Unseen check: full walk of the 39-day unseen slice with the same rules (start $1,000, target $1,120, floor $970, own spread and depth).
- Counting setting: main trades >= 10, main net > $0, unseen net > $0. THIN row: main trades < 10 or unseen trades < 5; thin rows are marked and kept out of the verdict. A coin has a working rule only if its best counting setting passes at least 1 of 45 main starts.
- Grid per coin: dip window 10m, 15m, 20m, 30m; dip size 1.5%, 2%, 2.5%, 3%; pullback share of the dip 0.1, 0.2, 0.3, 0.4; push $0.10, $0.25, $0.50, $1.00; goal 3%, 5%, 8%; stop 1.5%, 2%, 3%; hold 60m, 90m, 120m, 240m. 9216 settings per coin. Pullback P = K x X, so no AVAX setting (W15, dip 2.5%, pullback 0.625%, push $0.10, goal 5%, stop 2%, hold 90m) is in the grid.

## 1. Result per coin

| Coin | Working rule? | Best setting (W, dip, pullback, push, goal, stop, hold) | Main passes | Median days | Floor touches | Main net $ | Main trades | Unseen net $ | Unseen trades | Counting / thin / tested |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| XRPUSD | YES | W 30m, dip 2.5%, pullback 0.75%, push $0.50, goal 5%, stop 3%, hold 240m | 19/45 | 70.75 | 12 | $53.61 | 37 | $40.12 | 20 | 1660 / 240 / 9216 |
| SOLUSD | YES | W 30m, dip 3%, pullback 0.3%, push $0.10, goal 3%, stop 1.5%, hold 90m | 22/45 | 75.93 | 9 | $216.86 | 41 | $31.12 | 5 | 2924 / 3908 / 9216 |
| BTCUSD | YES | W 15m, dip 1.5%, pullback 0.3%, push $0.10, goal 3%, stop 2%, hold 90m | 18/45 | 93.11 | 8 | $156.59 | 55 | $6.25 | 5 | 564 / 7056 / 9216 |
| SUIUSD | YES | W 30m, dip 3%, pullback 0.6%, push $0.10, goal 3%, stop 3%, hold 240m | 26/45 | 58.75 | 9 | $262.78 | 54 | $100.03 | 16 | 6485 / 0 / 9216 |
| UNIUSD | YES | W 30m, dip 3%, pullback 0.9%, push $0.25, goal 3%, stop 2%, hold 240m | 32/45 | 59.71 | 9 | $284.83 | 44 | $136.52 | 18 | 5556 / 0 / 9216 |
| NEARUSD | YES | W 15m, dip 3%, pullback 1.2%, push $1.00, goal 3%, stop 1.5%, hold 90m | 30/45 | 75.37 | 1 | $273.35 | 47 | $61.65 | 18 | 7749 / 0 / 9216 |
| TRXUSD | NO | nothing works | - | - | - | - | max 7 | - | - | 0 / 9216 / 9216 |

- Counting / thin / tested = settings that count / settings marked thin / settings tested for that coin. Settings that are neither counting nor thin (tested - counting - thin) have enough trades but lose money in main or in the unseen slice.
- Coins with a working rule (6): XRPUSD, SOLUSD, BTCUSD, SUIUSD, UNIUSD, NEARUSD.
- Coins with nothing (1): TRXUSD.
- Best coin of the seven by main passes then net: **UNIUSD** — 32/45 passes, median 59.71 days, 9 floor touches, net $284.83 on 44 trades; unseen net $136.52 on 18 trades (3/8 unseen starts).

## 2. Plain rule per coin (when to buy, goal, stop, hold)

- **XRPUSD:** Buy XRPUSD when the 1m close is 2.5% below the close 30 minutes before and then turns up 0.75% from the low; enter when the watch row shows +$0.50 profit (up to 240 minutes after the turn up); goal +5%, stop -3%, hold 240 minutes. Record: passes 19/45, median 70.75 days, floor touches 12, net $53.61 on 37 trades (stop 10 / goal 4 / time 23), depth drag mean -0.0029%/trade (entry excess median 0%, exit excess median 0%); unseen net $40.12 on 20 trades.
- **SOLUSD:** Buy SOLUSD when the 1m close is 3% below the close 30 minutes before and then turns up 0.3% from the low; enter when the watch row shows +$0.10 profit (up to 90 minutes after the turn up); goal +3%, stop -1.5%, hold 90 minutes. Record: passes 22/45, median 75.93 days, floor touches 9, net $216.86 on 41 trades (stop 15 / goal 13 / time 13), depth drag mean -0.0018%/trade (entry excess median 0%, exit excess median 0%); unseen net $31.12 on 5 trades — THIN UNSEEN CHECK.
- **BTCUSD:** Buy BTCUSD when the 1m close is 1.5% below the close 15 minutes before and then turns up 0.3% from the low; enter when the watch row shows +$0.10 profit (up to 90 minutes after the turn up); goal +3%, stop -2%, hold 90 minutes. Record: passes 18/45, median 93.11 days, floor touches 8, net $156.59 on 55 trades (stop 6 / goal 5 / time 44), depth drag mean +0.0000%/trade (entry excess median 0%, exit excess median 0%); unseen net $6.25 on 5 trades — THIN UNSEEN CHECK.
- **SUIUSD:** Buy SUIUSD when the 1m close is 3% below the close 30 minutes before and then turns up 0.6% from the low; enter when the watch row shows +$0.10 profit (up to 240 minutes after the turn up); goal +3%, stop -3%, hold 240 minutes. Record: passes 26/45, median 58.75 days, floor touches 9, net $262.78 on 54 trades (stop 13 / goal 19 / time 22), depth drag mean -0.0069%/trade (entry excess median 0%, exit excess median 0%); unseen net $100.03 on 16 trades.
- **UNIUSD:** Buy UNIUSD when the 1m close is 3% below the close 30 minutes before and then turns up 0.9% from the low; enter when the watch row shows +$0.25 profit (up to 240 minutes after the turn up); goal +3%, stop -2%, hold 240 minutes. Record: passes 32/45, median 59.71 days, floor touches 9, net $284.83 on 44 trades (stop 15 / goal 18 / time 11), depth drag mean -0.0556%/trade (entry excess median 0%, exit excess median 0%); unseen net $136.52 on 18 trades.
- **NEARUSD:** Buy NEARUSD when the 1m close is 3% below the close 15 minutes before and then turns up 1.2% from the low; enter when the watch row shows +$1.00 profit (up to 90 minutes after the turn up); goal +3%, stop -1.5%, hold 90 minutes. Record: passes 30/45, median 75.37 days, floor touches 1, net $273.35 on 47 trades (stop 19 / goal 17 / time 11), depth drag mean -0.0423%/trade (entry excess median 0%, exit excess median 0%); unseen net $61.65 on 18 trades.
- **TRXUSD:** nothing works on the contest path under the cut. Most dip rows in any setting 9, most main trades 7; the coin cannot be tested on the cut.

## 3. Thin coins and bar gaps

| Coin | Bars valid (main) | Bars valid (unseen) | Longest gap, main (bars) | Both ends valid 15m apart | Max raw dip rows | Max pushed rows | Max main trades | Thin settings | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| XRPUSD | 98.7% | 99.5% | 20 | 97.5% | 565 | 557 | 226 | 240 | this coin has its own working rule |
| SOLUSD | 99.3% | 99.7% | 20 | 98.6% | 784 | 761 | 299 | 3908 | this coin has its own working rule |
| BTCUSD | 99.9% | 100.0% | 20 | 99.9% | 238 | 236 | 95 | 7056 | this coin has its own working rule |
| SUIUSD | 66.1% | 77.2% | 24 | 46.4% | 1130 | 1103 | 443 | 0 | this coin has its own working rule |
| UNIUSD | 37.6% | 72.4% | 67 | 17.5% | 729 | 688 | 311 | 0 | this coin has its own working rule |
| NEARUSD | 45.7% | 71.5% | 46 | 25.4% | 1505 | 1469 | 605 | 0 | this coin has its own working rule |
| TRXUSD | 71.7% | 78.1% | 21 | 52.6% | 9 | 9 | 7 | 9216 | nothing works |

- **BTCUSD gaps:** main slice 99.9% of bars valid, 104 gap runs, longest 20 bars; unseen slice 100.0% valid. Both ends of a 15-minute window are valid 99.9% of the time. Most dip rows 238, most pushed rows 236, most main trades in any setting 95. Result: this coin has its own working rule.
- **TRXUSD gaps:** main slice 71.7% of bars valid, 60500 gap runs, longest 21 bars; unseen slice 78.1% valid. Both ends of a 15-minute window are valid 52.6% of the time. Most dip rows 9, most pushed rows 9, most main trades in any setting 7. Result: nothing works.
- **BTCUSD gaps do not block a test.** 99.9% of BTCUSD bars are valid; the gaps are 104 short runs of 1 minute bars (longest 20 bars). The thin BTCUSD row in the timing tally came from the shared rule's 0.625% pullback, which almost never fires on BTCUSD, not from gaps. With a wider pullback grid BTCUSD gives 55 main trades.
- **TRXUSD gaps make it untestable on this cut.** 28.3% of TRXUSD bars are missing (60,500 short gap runs), both ends of a 15-minute window are valid only 52.6% of the time, and the whole grid finds at most 9 dip rows and 7 main trades in 224 days. Under the 10-trade cut nothing counts, so no rule is forced on TRXUSD.
- **Thin unseen check:** SOLUSD (5 unseen trades), BTCUSD (5 unseen trades). These pass the stated rule (5 or more unseen trades, unseen net > 0) but the unseen proof is thin; treat the rule as a paper candidate.

## 4. Controls and limits

- Raw dip rows for every (window, dip size, pullback share) and both slices match `S.gen_signals` count in the script (checked for all coins).
- Main slice days 0..223 (same as the 5-coin sweep 3055ca5); unseen slice days 224..262 is 39 days and allows 8 starts. A positive unseen net with few unseen trades is a thin check (marked).
- Depth fill uses 1m bar volume as the size available at the touch price; the part of the order above bar volume fills at the bar high (entry) or bar low (exit). 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.
- 9216 settings per coin is a large grid. A pass count of 1-2 of 45 starts can be luck; read passes, median days and unseen net together.
- Grid edge: all six winning settings sit on the edge of the grid (window 30m, dip 3%, hold 240m, stop 1.5% or 3%). A wider grid (window 45-60m, dip 4%+, hold 360m) may give a better setting. Treat these as first-pass paper candidates, not final rules.
- The main slice days 0..223 is the tuned tape; the sweep picks the best of 9216 settings on that tape, so main passes and main net are in-sample. Only the 39-day unseen slice (and its 8 starts) is out-of-sample, and it is short.
- No live rule, paper book, bot, console, Rainforest job or phone push changed. Working rules are paper candidates only.

## 5. Files touched

- `sandbox/coin_timing_tally.json` — added an `own_rule` block per coin and `has_own_rule`; all tally numbers unchanged; top-level `own_rule_sweep` block added.
- `sandbox/coin_prediction_models.json` — added one model entry per coin to `models[coin]` (status `paper_rule_candidate` for a working rule, `no_working_rule` for nothing), the same `own_rule` block in `timing_tally.coins[coin]`, and `timing_tally_own_rule_sweep`. No existing model, rule or key changed.
- `sequence_2026_12_21/sweep_out/sequence_missing7_own_rule_sweep_rocky.json` — full result JSON.
- `sequence_2026_12_21/SEQUENCE_MISSING7_OWN_RULE_SWEEP_ROCKY_REPORT.md` — this report.
- `sequence_2026_12_21/sequence_missing7_own_rule_sweep_2026_12_23.py` — script.

Files: `sweep_out/sequence_missing7_own_rule_sweep_rocky.json`, `sequence_missing7_own_rule_sweep_2026_12_23.py`, this report, `sandbox/coin_timing_tally.json`, `sandbox/coin_prediction_models.json`.
