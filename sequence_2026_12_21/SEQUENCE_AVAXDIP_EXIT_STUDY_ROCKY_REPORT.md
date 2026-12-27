# AVAXUSD dip — exit variants on the $1,000 contest path (Rocky)

- Created: 2026-12-23T00:47:25.731294+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed. No book started.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (the push price), one position, full $1,000 order, stop wins same-bar ties.
- Contest path: fresh $1,000 every 5th day (days 0..220; 45 starts), target $1,120 (+12%), floor $970 (-3%), pass = target before any floor touch. Floor is checked on the marked book at entry (worst open mark) and on the realised balance after each close; target is checked on the realised balance after a close.
- Tape: days 0..223 (2026-01-01..2026-08-12, 224 days). Holdout days 92..122 are masked to NaN/invalid before any use and are never read. Days 224..262 are not loaded.
- Cost: the Funded real fee model (`sandbox/fees.py`): 0.04% a side, the spread built into the price, no commission. Plain exit: entry $0.40 + exit $0.40 = $0.80 on $1,000. Ladder: entry 0.04% on $1,000 + first sell 0.04% on its part + second sell 0.04% on the rest (half sale: $0.40 + $0.20 + $0.20 = $0.80). Both sells pay.

## 1. Variant table (tuned tape, 45-start judge)

| Variant | Passes /45 | Median days | Net $ | Trades | Worst balance $ | Floor touches | Outcomes (trades) |
|---|---:|---:|---:|---:|---:|---:|---|
| Control: goal 5%, stop 2%, hold 90m | 31/45 | 76.25 | +$309.28 | 32 | 996.80 | 1 | stop 5 / goal 3 / time 24 |
| Ladder: sell half at +5%, trail 2% on the rest, stop 2%, hold 90m | 31/45 | 56.25 | +$322.68 | 32 | 996.80 | 1 | stop 5 / time 24 / first goal + trail 1 / first goal + time 2 |
| Trailing only: trail 2.5% from the high, stop 2%, hold 90m | 31/45 | 56.25 | +$306.92 | 35 | 996.80 | 1 | stop 5 / time 24 / trail 6 |
| Longer hold: goal 5%, stop 2%, hold 240m | 22/45 | 56.34 | +$213.88 | 32 | 924.26 | 12 | stop 8 / goal 4 / time 20 |
| Longer hold: goal 5%, stop 2%, hold 360m | 23/45 | 70.03 | +$209.77 | 32 | 925.86 | 9 | stop 10 / goal 5 / time 17 |
| Bigger goal: goal 8%, stop 2%, hold 90m | 31/45 | 46.25 | +$327.72 | 32 | 996.80 | 1 | stop 5 / goal 1 / time 26 |
| Bigger goal: goal 12%, stop 2%, hold 90m | 31/45 | 46.25 | +$334.29 | 32 | 996.80 | 1 | stop 5 / time 27 |

- Net $ is the full 224-day tape walk from $1,000 on day 0 (one position, no target or floor stop): the sum of trade PnL after cost. Worst balance is the lowest marked balance of that walk. Floor touches and median days come from the 45-start judge.
- Outcomes: `stop` = the 2% stop closed the trade; `goal` = the fixed goal closed it; `time` = the hold cap closed it; `trail` = the trailing stop closed it; `first goal + trail/time/stop` = the ladder sold its first part at the first goal and the rest closed by the trail, the hold cap, or the 2% stop.
- Control note: ed15a81/b6bef5b control: 33 trades, +$309.57; it included one trade entered on holdout day 101 (+$0.30). Masked control: 32 trades, +$309.28; passes 31/45, median 76.25 days, worst $996.80 unchanged.

## 2. Per-variant detail

### `control` — Control: goal 5%, stop 2%, hold 90m

- Passes 31/45, median days 76.25, net +$309.28, trades 32, worst balance $996.80, floor touches 1, fees $25.60, win rate 68.8%, avg win $19.48, biggest win $49.20.
- Outcomes: stop 5 / goal 3 / time 24.
- Spec: goal 5%, stop 2%, hold 90 minutes.

### `ladder_half5_trail2` — Ladder: sell half at +5%, trail 2% on the rest, stop 2%, hold 90m

- Passes 31/45, median days 56.25, net +$322.68, trades 32, worst balance $996.80, floor touches 1, fees $25.60, win rate 68.8%, avg win $20.09, biggest win $67.48.
- Outcomes: stop 5 / time 24 / first goal + trail 1 / first goal + time 2.
- Spec: sell 50% at first goal +5%, trail 2% on the rest, stop 2%, hold 90 minutes.

### `trail_2_5` — Trailing only: trail 2.5% from the high, stop 2%, hold 90m

- Passes 31/45, median days 56.25, net +$306.92, trades 35, worst balance $996.80, floor touches 1, fees $28.00, win rate 62.9%, avg win $20.94, biggest win $85.76.
- Outcomes: stop 5 / time 24 / trail 6.
- Spec: trail 2.5% from the high, stop 2%, hold 90 minutes.

### `hold_240` — Longer hold: goal 5%, stop 2%, hold 240m

- Passes 22/45, median days 56.34, net +$213.88, trades 32, worst balance $924.26, floor touches 12, fees $25.60, win rate 59.4%, avg win $22.20, biggest win $49.20.
- Outcomes: stop 8 / goal 4 / time 20.
- Spec: goal 5%, stop 2%, hold 240 minutes.

### `hold_360` — Longer hold: goal 5%, stop 2%, hold 360m

- Passes 23/45, median days 70.03, net +$209.77, trades 32, worst balance $925.86, floor touches 9, fees $25.60, win rate 62.5%, avg win $21.45, biggest win $49.20.
- Outcomes: stop 10 / goal 5 / time 17.
- Spec: goal 5%, stop 2%, hold 360 minutes.

### `goal_8` — Bigger goal: goal 8%, stop 2%, hold 90m

- Passes 31/45, median days 46.25, net +$327.72, trades 32, worst balance $996.80, floor touches 1, fees $25.60, win rate 68.8%, avg win $20.32, biggest win $79.20.
- Outcomes: stop 5 / goal 1 / time 26.
- Spec: goal 8%, stop 2%, hold 90 minutes.

### `goal_12` — Bigger goal: goal 12%, stop 2%, hold 90m

- Passes 31/45, median days 46.25, net +$334.29, trades 32, worst balance $996.80, floor touches 1, fees $25.60, win rate 68.8%, avg win $20.62, biggest win $85.76.
- Outcomes: stop 5 / time 27.
- Spec: goal 12%, stop 2%, hold 90 minutes.

## 3. Verdicts (against the control)

- `control` — **control**. 31/45 passes, median 76.25 days, net +$309.28 on 32 trades, worst balance $996.80, 1 floor touch.
- `ladder_half5_trail2` — **better**. Same 31/45 passes, median 56.25 days vs 76.25; net +$322.68 vs +$309.28 (+$13.40); same worst balance $996.80 and 1 floor touch; same 32 trades. The three trades that reached +5% sold half there; the rest went to the 90-minute close on two (+8.66% and +5.47%) and trailed out at +3.55% on one.
- `trail_2_5` — **still unproven**. Same 31/45 passes, median 56.25 days vs 76.25, same worst balance $996.80 and 1 floor touch; net +$306.92 vs +$309.28 (-$2.36) on 35 trades vs 32. The trail exits early (6 trail exits) and lets three more signals in; the extra trades do not add money.
- `hold_240` — **worse**. Passes fall to 22/45 from 31/45; median 56.34 days; net +$213.88 vs +$309.28 (-$95.40); worst balance $924.26 vs $996.80; 12 floor touches vs 1. Stops rise to 8; the extra time lets losing trades hit the 2% stop.
- `hold_360` — **worse**. Passes fall to 23/45 from 31/45; median 70.03 days; net +$209.77 vs +$309.28 (-$99.51); worst balance $925.86 vs $996.80; 9 floor touches vs 1. Stops rise to 10; a longer hold does not pay.
- `goal_8` — **better**. Same 31/45 passes, median 46.25 days vs 76.25; net +$327.72 vs +$309.28 (+$18.44); same worst balance $996.80 and 1 floor touch; same 32 trades. One trade reached +8% instead of +5%; the other two +5% trades ran to the 90-minute close (+5.39% and +3.29% net).
- `goal_12` — **better**. Same 31/45 passes, median 46.25 days vs 76.25; net +$334.29 vs +$309.28 (+$25.01); same worst balance $996.80 and 1 floor touch; same 32 trades. No trade reached +12%; the three +5% goal trades ran to the 90-minute close (+8.58%, +5.39%, +3.29% net).

- **Keep: `goal_12` — goal 12%, stop 2%, hold 90 minutes.** When to sell: at +12% if the trade gets there, otherwise at the close of the 90th minute after entry. Goal 12%. Stop 2% below entry. Hold 90 minutes. In the 32 test trades no trade reached +12%, so in practice the rule was: let the trade run to the 90-minute close and sell then, unless the 2% stop fires first.

## 4. Appendix — explored ladder and trailing grid

Ladder grid: sell half at the first goal, trail the rest (stop 2%, hold 90m). Cell = passes/45, net $.

| First goal % | trail 1.0% | trail 1.5% | trail 2.0% | trail 2.5% |
|---:|---|---|---|---|
| 2 | 30/45, +$243.77 | 30/45, +$245.39 | 30/45, +$285.06 | 30/45, +$297.93 |
| 2.5 | 30/45, +$234.61 | 30/45, +$260.84 | 30/45, +$284.23 | 30/45, +$280.37 |
| 3 | 31/45, +$272.58 | 31/45, +$295.52 | 31/45, +$301.30 | 30/45, +$297.44 |
| 3.5 | 31/45, +$279.64 | 31/45, +$297.27 | 31/45, +$305.96 | 31/45, +$304.93 |
| 4 | 31/45, +$281.94 | 31/45, +$300.61 | 31/45, +$310.87 | 31/45, +$309.83 |
| 5 | 31/45, +$310.52 | 31/45, +$309.82 | 31/45, +$322.68 | 31/45, +$320.04 |

Trailing-only grid: no fixed goal, trail from the high, stop 2%, hold 90m.

| Trail % | Passes /45 | Median days | Net $ | Trades | Worst balance $ | Floor touches | Outcomes |
|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 0/45 | - | -$92.42 | 45 | 879.24 | 32 | time 7 / trail 38 |
| 1.5 | 0/45 | - | +$44.22 | 40 | 923.77 | 13 | time 11 / trail 29 |
| 2 | 23/45 | 75.31 | +$181.37 | 37 | 951.85 | 9 | stop 2 / time 20 / trail 15 |
| 2.5 | 31/45 | 56.25 | +$306.92 | 35 | 996.80 | 1 | stop 5 / time 24 / trail 6 |
| 3 | 30/45 | 73.75 | +$311.69 | 35 | 996.80 | 2 | stop 5 / time 26 / trail 4 |

- The 2.5% trail row is the main-table trailing pick; the other trail rows (and all ladder grid cells) are in `explored_grid` in the JSON.

## 5. Limits

- Holdout days 92..122 are masked to NaN/invalid and never read. The earlier exit sweep (ed15a81) and size study (b6bef5b) read the full 224-day slice: their 33-trade control included one trade entered on holdout day 101 (+$0.30, time exit, 2026-04-12). With the holdout masked the control is 32 trades and +$309.28; passes (31/45), median days (76.25) and worst balance ($996.80) are unchanged.
- No fresh unseen days: days 224..262 are not loaded. This is the same 224-day tape used before, so the exit rows are in-sample and need new bars or a fresh forward run before a live change.
- Cost: sandbox/fees.py Funded path, 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission. The ladder pays 0.04% on the entry (full $1,000) and 0.04% on each sell on its own notional ($0.40 + $0.20 + $0.20 for a half sale). Measured AVAX spread in spread_table.json is 0.03485% round trip, lower than the 0.08% Funded round trip; the standard 0.08% cost stays so every AVAX row is comparable with earlier results. Sensitivity at the measured 0.03485% round trip: control +$323.72, goal 8 +$342.17, goal 12 +$348.73, ladder +$337.13, trail 2.5% +$322.72, hold 240 +$228.33, hold 360 +$224.22; passes are unchanged (31/45 for the top rows, 22/45 and 23/45 for the long holds) and goal 12 stays first.
- 1m OHLC bars cannot show the order inside a minute. Ties and fills are conservative: the 2% stop wins a same-minute tie with the goal; the trail exits at min(close, trail level); a ladder first sell books the goal price on the first bar whose high reaches it; a same-minute stop and first goal counts as a stop on the full order; a time exit sells at the last hold bar's close.
- Goal 12% is never reached in the 32 trades (0 goal exits); on this tape it acts as no fixed goal inside 90 minutes.
- The ladder and trail picks come from a small grid on the same tape (appendix): half at 2.0-5.0% x trail 1.0-2.5% for the ladder; trail 1.0-3.0% for the trailing exit. Only the two picks are in the main table; all grid rows are in the JSON.
- Simulation only on 1m bars. No live rule, book, bot, console, active_setting or phone push change.

Files: `sweep_out/sequence_avaxdip_exit_study_rocky.json`, `sequence_avaxdip_exit_study_2026_12_23.py`, this report.
