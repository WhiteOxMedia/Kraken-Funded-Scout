# AVAXUSD dip — walk-forward check: two-slot idea and depth-line change on the $1,000 contest path (Rocky)

- Created: 2026-12-23T00:32:36.362251+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed. No book started.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (push price), goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties, 0.08% round trip contest cost.
- Scout path: the turn-up close adds the watch row at the watch price; the move is the next 1m open; the push/entry is at that open (the push price), same as the AVAX watch-list path.
- Contest path: fresh $1,000 at each unseen block start; target $1,120 (+12%); floor $970 (-3%); pass = target before any floor touch. Floor is checked on the marked book at each entry (each open position at its worst mark from that bar to its exit) and on the realised balance after each close; target is checked on the realised balance after each close.

## 0. Tape size and split

- Tape: `race_bars_back.npz`, 378,720 one-minute bars = 263 days. Day 0 is 2026-01-01 UTC. Last bar day is day 262 (2026-09-20), last bar 2026-09-20T23:59:00Z; the tape ends at 2026-09-21T00:00:00Z.
- Holdout days 92..122 are masked to NaN/invalid before any use and are never read.
- Days 224..262 were the unseen half of the last study (b6bef5b). They are not loaded and not scored again.
- Split: an expanding train window, then an unseen block scored once each, moving forward through the tape. A train window is history only: nothing is fitted or picked on it (the rule and variant settings come from earlier studies). Every unseen day is in exactly one block.

| Fold | Train window (days) | Train days | Unseen block | Block days | Raw AVAX signals |
|---|---|---:|---|---:|---:|
| 1 | 2026-01-01..2026-01-18 (18 d) | 18 | days 18..47 (2026-01-19..2026-02-17) | 30 | 24 |
| 2 | 2026-01-01..2026-02-17 (48 d) | 48 | days 48..91 (2026-02-18..2026-04-02) | 44 | 4 |
| 3 | 2026-01-01..2026-04-02 (92 d) | 92 | days 123..175 (2026-05-04..2026-06-25) | 53 | 16 |
| 4 | 2026-01-01..2026-04-02 (92 d); 2026-05-04..2026-06-25 (53 d) | 145 | days 176..223 (2026-06-26..2026-08-12) | 48 | 3 |

- Unseen blocks total: 175 days, 47 raw AVAX signals.
- Block sizes in plain words: Fold 1 block is 30 days, fold 2 is 44 days, fold 3 is 53 days, fold 4 is 48 days (about one to two months each). Fold 1 starts on day 18 because days 0..17 cover the 15-minute dip window and the 7-day rotation lookback. Fold 2 stops at day 91 because day 92 starts the holdout. Fold 3 starts at day 123 (first day after the holdout). Fold 4 stops at day 223 so that days 224..262 (scored last time) are not scored again.
- Train note: The train window is history only: nothing is fitted or picked on it. The rule and the variant settings come from earlier studies. There are no AVAX dip signals on days 0..17, so the first train window holds no trades. Later train windows repeat days already scored in earlier blocks; no train day is scored.

## 1. New variant: why before the run

- The sizing study (b6bef5b) showed the 15-minute depth line at $5,000 (race_grid.TIERS['1k']['depth']) caused 10 of the 12 slices below $1,000 and the -$13.20 net cost, while the rotation thin hour ($5,000 top slot) cut only 2 signals. So one setting changes: the depth line goes from $5,000 to $2,500 (the middle rotation slot in rotation.py). One position, total cap $1,000, rotation line $5,000, spread factor 1.0 for AVAX.

## 2. Variants

- `base_1000_1pos`: Base control: 1 position, full $1,000.
- `fixed_500_2pos`: Two slots at $500 each (2 x $500, cap $1,000).
- `market_size_1pos_5k`: Market size, 1 position, depth line $5,000.
- `market_size_2pos_5k`: Market size, up to 2 positions, depth line $5,000.
- `market_size_1pos_depth2500`: NEW: Market size, 1 position, depth line $2,500.

## 3. Unseen half: results on the four walk-forward blocks (each day scored once)

| Variant | Blocks passed | Days to pass (median) | Net $ (contest) | Trades | Floor touches | Worst balance $ | Open net $ | Open trades | Orders below $1,000 | Max open notional $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Base control: 1 position, full $1,000 | 1/4 | 33.25 | +$250.22 | 27 | 0 | 971.96 | +$309.28 | 32 | 0 | 1,000 |
| Two slots at $500 each (2 x $500, cap $1,000) | 1/4 | 47.31 | +$194.25 | 40 | 0 | 985.98 | +$190.60 | 42 | 40 | 1,000 |
| Market size, 1 position, depth line $5,000 | 1/4 | 33.25 | +$237.02 | 27 | 0 | 973.23 | +$296.07 | 32 | 7 | 1,000 |
| Market size, up to 2 positions, depth line $5,000 | 1/4 | 33.25 | +$234.89 | 28 | 0 | 973.23 | +$293.95 | 33 | 8 | 1,000 |
| NEW: Market size, 1 position, depth line $2,500 | 1/4 | 33.25 | +$251.65 | 27 | 0 | 973.23 | +$310.71 | 32 | 3 | 1,000 |

- Net $ (contest) is the sum over the four blocks of (block final balance - $1,000) on the contest walk (a pass or floor touch stops that block's walk). Open net $ is the same fresh $1,000 per block and the same trades with no target/floor stop, so the raw net and trade count show next to the contest result.
- All rows use real AVAXUSD tape bars (per-coin row: AVAXUSD only, no shuffle or synthetic tape).
- The whole scored set is the unseen half. The train windows hold no signals of their own (the first AVAX dip signal is on day 18, inside block 1), and later train windows only repeat days already scored in earlier blocks.

## 4. Per-block rows (each block scored once, fresh $1,000)

| Variant | Fold | Block days | Raw signals | Pass | Days to pass | Final $ (contest) | Net $ (contest) | Trades | Worst balance $ | Open net $ | Open trades |
|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Base control: 1 position, full $1,000 | 1 | 18..47 (30 d) | 24 | fail | - | 1,107.02 | +$107.02 | 14 | 996.80 | +$107.02 | 14 |
| Base control: 1 position, full $1,000 | 2 | 48..91 (44 d) | 4 | fail | - | 992.61 | -$7.39 | 3 | 971.96 | -$7.39 | 3 |
| Base control: 1 position, full $1,000 | 3 | 123..175 (53 d) | 16 | PASS | 33.25 | 1,144.54 | +$144.54 | 7 | 996.22 | +$203.60 | 12 |
| Base control: 1 position, full $1,000 | 4 | 176..223 (48 d) | 3 | fail | - | 1,006.05 | +$6.05 | 3 | 994.81 | +$6.05 | 3 |
| Two slots at $500 each (2 x $500, cap $1,000) | 1 | 18..47 (30 d) | 24 | fail | - | 1,063.41 | +$63.41 | 20 | 992.05 | +$63.41 | 20 |
| Two slots at $500 each (2 x $500, cap $1,000) | 2 | 48..91 (44 d) | 4 | fail | - | 998.63 | -$1.37 | 4 | 985.98 | -$1.37 | 4 |
| Two slots at $500 each (2 x $500, cap $1,000) | 3 | 123..175 (53 d) | 16 | PASS | 47.31 | 1,129.18 | +$129.18 | 13 | 998.11 | +$125.52 | 15 |
| Two slots at $500 each (2 x $500, cap $1,000) | 4 | 176..223 (48 d) | 3 | fail | - | 1,003.03 | +$3.03 | 3 | 997.40 | +$3.03 | 3 |
| Market size, 1 position, depth line $5,000 | 1 | 18..47 (30 d) | 24 | fail | - | 1,097.80 | +$97.80 | 14 | 996.80 | +$97.80 | 14 |
| Market size, 1 position, depth line $5,000 | 2 | 48..91 (44 d) | 4 | fail | - | 993.88 | -$6.12 | 3 | 973.23 | -$6.12 | 3 |
| Market size, 1 position, depth line $5,000 | 3 | 123..175 (53 d) | 16 | PASS | 33.25 | 1,139.04 | +$139.04 | 7 | 996.22 | +$198.09 | 12 |
| Market size, 1 position, depth line $5,000 | 4 | 176..223 (48 d) | 3 | fail | - | 1,006.30 | +$6.30 | 3 | 998.54 | +$6.30 | 3 |
| Market size, up to 2 positions, depth line $5,000 | 1 | 18..47 (30 d) | 24 | fail | - | 1,097.80 | +$97.80 | 14 | 996.80 | +$97.80 | 14 |
| Market size, up to 2 positions, depth line $5,000 | 2 | 48..91 (44 d) | 4 | fail | - | 993.88 | -$6.12 | 3 | 973.23 | -$6.12 | 3 |
| Market size, up to 2 positions, depth line $5,000 | 3 | 123..175 (53 d) | 16 | PASS | 33.25 | 1,136.91 | +$136.91 | 8 | 996.22 | +$195.97 | 13 |
| Market size, up to 2 positions, depth line $5,000 | 4 | 176..223 (48 d) | 3 | fail | - | 1,006.30 | +$6.30 | 3 | 998.54 | +$6.30 | 3 |
| NEW: Market size, 1 position, depth line $2,500 | 1 | 18..47 (30 d) | 24 | fail | - | 1,107.02 | +$107.02 | 14 | 996.80 | +$107.02 | 14 |
| NEW: Market size, 1 position, depth line $2,500 | 2 | 48..91 (44 d) | 4 | fail | - | 993.88 | -$6.12 | 3 | 973.23 | -$6.12 | 3 |
| NEW: Market size, 1 position, depth line $2,500 | 3 | 123..175 (53 d) | 16 | PASS | 33.25 | 1,144.54 | +$144.54 | 7 | 996.22 | +$203.60 | 12 |
| NEW: Market size, 1 position, depth line $2,500 | 4 | 176..223 (48 d) | 3 | fail | - | 1,006.21 | +$6.21 | 3 | 998.54 | +$6.21 | 3 |

## 5. Verdicts (against the full $1,000 control)

- `base_1000_1pos` — **control**. 1/4 blocks pass (33.25 days), net +$250.22 on 27 trades, worst $971.96; open walk +$309.28 on 32 trades.
- `fixed_500_2pos` — **worse**. Same 1/4 block pass but it took 47.31 days against 33.25 for the control. Net +$194.25 against +$250.22 (-$55.97), open walk +$190.60 against +$309.28 (-$118.68) on 40 trades against 27. Halving the slot still halves the money.
- `market_size_1pos_5k` — **worse**. Same 1/4 block pass at 33.25 days, net +$237.02 against +$250.22 (-$13.20); open walk +$296.07 against +$309.28 (-$13.21). The $5,000 depth line still costs money on these blocks.
- `market_size_2pos_5k` — **worse**. Same 1/4 block pass at 33.25 days, net +$234.89 against +$250.22 (-$15.33); open walk +$293.95 against +$309.28 (-$15.33) on 28 trades. The second market-size slot adds one trade and no gain.
- `market_size_1pos_depth2500` — **still unproven**. Same 1/4 block pass at 33.25 days, net +$251.65 against +$250.22 (+$1.43); open walk +$310.71 against +$309.28 (+$1.43) on 27 trades. It removes the $5,000 depth-line loss (+$14.63 against market size at $5,000) but it does not beat the full $1,000 control.

- Keep: the full $1,000 control (`base_1000_1pos`).

## 6. Slices moved by the depth line ($5,000 -> $2,500)

| Signal # | Entry date | avg15 $ | Thin hour $ | Slice at $5,000 | Slice at $2,500 |
|---:|---|---:|---:|---:|---:|
| 4 | 2026-01-30 | 4,227.77 | 7,918.51 | 845 | 1,000 |
| 9 | 2026-01-31 | 4,151.50 | 7,918.51 | 830 | 1,000 |
| 11 | 2026-02-01 | 3,333.39 | 10,269.89 | 666 | 1,000 |
| 18 | 2026-02-05 | 2,804.67 | 14,210.07 | 560 | 1,000 |
| 19 | 2026-02-05 | 2,428.83 | 14,210.07 | 485 | 971 |
| 33 | 2026-06-05 | 3,719.46 | 7,500.16 | 743 | 1,000 |
| 34 | 2026-06-06 | 4,490.20 | 7,500.16 | 898 | 1,000 |
| 35 | 2026-06-06 | 3,169.63 | 7,500.16 | 633 | 1,000 |
| 36 | 2026-06-06 | 4,228.87 | 7,500.16 | 845 | 1,000 |
| 45 | 2026-08-06 | 1,295.01 | 6,785.86 | 259 | 518 |

## 7. Reference (scored once in the last study; not scored again here)

| Variant | Tuned days 0..223: passes/45 | Median days | Net $ | Trades | Unseen days 224..262: net $ | Trades |
|---|---:|---:|---:|---:|---:|---:|
| Base control: 1 position, full $1,000 | 31/45 | 76.25 | +$309.57 | 33 | +$56.53 | 8 |
| Two positions at $500 each | 27/45 | 100.31 | +$190.75 | 43 | +$28.12 | 11 |
| Market size, 1 position, cap $1,000 | 31/45 | 76.25 | +$296.37 | 33 | +$56.53 | 8 |
| Market size, up to 2 positions, total cap $1,000 | 31/45 | 76.25 | +$294.25 | 34 | +$56.53 | 8 |

## 8. Controls and limits

- Each unseen day is in exactly one block; holdout days 92..122 are masked and never read; days 224..262 are not loaded. No entry or exit touches the holdout or days 224+ (checked in the script).
- Max open notional stays at or under $1,000 in every variant and block (checked in the script). Both two-slot variants therefore stay inside the $1,000 contest slot; the 1k tier itself lists 1 slot (`race_grid.TIERS['1k']['n_slots'] = 1`), so the two-slot rows are an off-config test you asked for.
- Limit 1: the sizing study (b6bef5b) read days 0..223 as its tuned half. These blocks come from those days, so they are not fresh data that no study has seen. Each block is scored once and no day is scored twice, but the rule and the two settings were chosen with this tape visible. The truly untouched 39 days (224..262) were scored once in the last study and are not scored again here.
- Limit 2: four blocks give four fresh $1,000 contest starts per variant, so the pass count is coarse (1/4 for the control and for most variants). The net, trade count and per-block rows carry the comparison. 47 raw signals across 175 unseen days.
- Limit 3: the depth line of $2,500 is the middle rotation slot in `rotation.py`; the $1,000 tier's own depth gate is $5,000 (`race_grid.TIERS['1k']['depth']`, `racer_config.json`). It is one Scout number, not a new tuned value.
- Limit 4: the rotation thin hour is built from the tape's own 1m bars (close x volume hourly sums) with the same formula as `sandbox/rotation.py`. The live `rotation.csv` covers 2026-09-21..2026-12-13 only, after this tape. AVAX spread in `spread_table.json` is one fixed number (updated 2026-11-15), so the spread factor is 1.0 on every entry day.
- Limit 5: simulation on 1m bars only. No live rule, book, bot, console or `active_setting` change. No phone push.

Files: `sweep_out/sequence_avaxdip_walkforward_rocky.json`, `sequence_avaxdip_walkforward_2026_12_23.py`, this report.
