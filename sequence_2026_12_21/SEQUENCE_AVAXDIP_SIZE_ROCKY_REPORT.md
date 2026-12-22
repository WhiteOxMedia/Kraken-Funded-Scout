# AVAXUSD dip — market-driven position size on the $1,000 contest path (Rocky)

- Created: 2026-12-22T02:15:57.752047+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (push price), goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties, 0.08% round trip contest cost.
- Scout path: the turn-up close adds the watch row at the watch price; the move is the next 1m open; the push/entry is at that open (the push price), same as the AVAX watch-list path.
- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC, 39 days), loaded as its own slice. Holdout days 92-122 are never read.
- 45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts), target $1,120 (+12%), floor $970 (-3%), pass = target before any floor touch. Floor is checked on the marked book at each entry (each open position at its worst mark from that bar to its exit) and on the realised balance after each close; target is checked on the realised balance after each close.
- Variants: (1) base control, one position at a time, full $1,000 slot; (2) up to two positions at $500 each (total $1,000); (3) market size rule, one position, cap $1,000; (4) the same market size rule with up to two positions, total open notional capped at $1,000. The coin is AVAX only, so the second position takes the next AVAX signal while a position is open. A position that exits at or before a new entry minute closes first (same rule as the base walk).
- Market size rule. **Rotation score**: the Scout's rotation thin hour (`sandbox/rotation.py`): the 10th-percentile hourly dollar turnover over the 7 days before the entry day. rotation.py tests the coin against slots $1,000 / $2,500 / $5,000; the top slot $5,000 is the full-slice line: rotation factor = min(1, thin hour / $5,000). **Depth**: the Scout's `avg15` (`race_grid.py`): average dollar volume over the last 15 one-minute bars at the trigger bar (the last closed bar before the push). The $1,000 tier depth gate is $5,000 (`race_grid.TIERS['1k']['depth']`, `racer_config.json` 1k `depth_usd`): depth factor = min(1, avg15 / $5,000). **Spread**: the Scout's spread table (`sandbox/spread_table.json`, loaded by `race_grid.py`): AVAX round-trip spread 0.03485%. `race_grid` uses 0.08% round trip as the default cost when a coin has no table entry, so spread factor = min(1, 0.08% / coin spread) = 1.0000 for AVAX on every day (AVAX is under the default, so the spread factor never shrinks the slice here). Slice = floor($1,000 x rotation factor x depth factor x spread factor), minimum order $100. In variant 4 the new order is min(slice, $1,000 - open notional); room under the minimum order skips the signal.
- The 5% risk cap does not bind: 5% x balance / 2% stays above $1,000 at these balances, so the order is the slice.

## 1. Variant table (tuned tape, 224 days)

| Variant | Starts | Passes | Median days | Floor touches | Net PnL $ | Trades | Worst balance $ | Unseen net $ | Unseen trades | Unseen 8-start passes | Unseen floor touches | Unseen worst balance $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Base control: 1 position, full $1,000 | 45 | 31 | 76.25 | 1 | 309.57 | 33 | 996.80 | 56.53 | 8 | 0/8 | 0 | 992.76 |
| Two positions at $500 each | 45 | 27 | 100.31 | 1 | 190.75 | 43 | 992.05 | 28.12 | 11 | 0/8 | 0 | 996.38 |
| Market size, 1 position, cap $1,000 | 45 | 31 | 76.25 | 1 | 296.37 | 33 | 996.80 | 56.53 | 8 | 0/8 | 0 | 992.76 |
| Market size, up to 2 positions, total cap $1,000 | 45 | 31 | 76.25 | 1 | 294.25 | 34 | 996.80 | 56.53 | 8 | 0/8 | 0 | 992.76 |

- Net PnL is the full-tape walk from $1,000 on day 0 (sum of trade PnL after the 0.08% round trip cost). Worst balance is the lowest marked balance from that walk. Unseen is the 39-day slice loaded alone; its 8-start judge (days 0..35) cannot reach the median pass time in 39 days, so all unseen rows have 0 passes and the unseen net is the check.

## 2. Winner and unseen check

- **Winner**: Base control: 1 position, full $1,000 (rank by 45-start passes, then tuned net PnL, then lowest median days, then fewer floor touches). Tuned: 31/45 passes, median 76.25 days, floor touches 1, net +$309.57 on 33 trades, worst balance $996.80. Unseen: net +$56.53 on 8 trades, worst balance $992.76, 8-start passes 0/8, floor touches 0.
- Unseen days: the fixed $1,000 slot (base control) nets +$56.53 on 8 trades. Market size with 1 position nets +$56.53 on 8 trades. That ties the fixed $1,000 slot: on unseen days the market rule picked the full $1,000 on every taken trade (no unseen signal had a thin hour under $5,000 or a 15-minute depth under $5,000), so it does NOT beat the fixed $1,000 slot on unseen days. Market size with up to 2 positions nets +$56.53 on 8 trades against +$28.12 for two fixed $500 positions: it beats the fixed $500 rows by +$28.41. Unseen worst balance: base $992.76, market 1-position $992.76, market 2-position $992.76. Unseen 8-start passes are 0/8 for every row and unseen floor touches are 0 (base), 0 (market 1-position), 0 (market 2-position), 0 (fixed 2x$500).
- How often the market rule picked a size below $1,000: tuned day-0 walk, 1 position: 7 of 33 trades (21.2%), orders $259 to $1,000, median $1,000. Tuned, up to 2 positions: 8 of 34 trades (23.5%), median $1,000. Unseen, 1 position: 0 of 8 trades (0.0%), median $1,000. Across the tuned raw signals the slice is below $1,000 on 12 of 48; the rotation thin hour is under the $5,000 top slot on 2 signals, and the 15-minute depth is under the $5,000 tier gate on 10 signals.
- On the tuned tape the winner is Base control: 1 position, full $1,000: 31/45 passes, median 76.25 days, floor touches 1, net +$309.57. The market-size rows are not better than the fixed $1,000 slot on 45-start passes (31/45 vs 31/45 for 1 position; 31/45 vs 27/45 for 2 positions). The full ranking (45-start passes, then tuned net) is: Base control: 1 position, full $1,000 31/45 ($309.57), Market size, 1 position, cap $1,000 31/45 ($296.37), Market size, up to 2 positions, total cap $1,000 31/45 ($294.25), Two positions at $500 each 27/45 ($190.75).

## 3. Market size picks: how often below $1,000

| Run | Signals | Taken trades | Orders below $1,000 | Share below $1,000 | Min $ | Median $ | Max $ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tuned, day-0 walk, 1 position | 48 | 33 | 7 | 21.2% | 259.00 | 1,000.00 | 1,000.00 |
| Tuned, day-0 walk, 2 positions | 48 | 34 | 8 | 23.5% | 102.00 | 1,000.00 | 1,000.00 |
| Unseen, day-0 walk, 1 position | 12 | 8 | 0 | 0.0% | 1,000.00 | 1,000.00 | 1,000.00 |
| Unseen, day-0 walk, 2 positions | 12 | 8 | 0 | 0.0% | 1,000.00 | 1,000.00 | 1,000.00 |

- Share below $1,000 is out of taken trades. Raw signal count is every AVAX dip signal on the slice.
- Signals with a slice below $1,000 (tuned): #4 2026-01-30 slice $845 (thin hour $7,919, avg15 $4,228); #9 2026-01-31 slice $830 (thin hour $7,919, avg15 $4,152); #11 2026-02-01 slice $666 (thin hour $10,270, avg15 $3,333); #18 2026-02-05 slice $560 (thin hour $14,210, avg15 $2,805); #19 2026-02-05 slice $485 (thin hour $14,210, avg15 $2,429); #24 2026-02-23 slice $733 (thin hour $3,666, avg15 $6,374); #25 2026-02-28 slice $983 (thin hour $4,918, avg15 $33,974); #34 2026-06-05 slice $743 (thin hour $7,500, avg15 $3,719); #35 2026-06-06 slice $898 (thin hour $7,500, avg15 $4,490); #36 2026-06-06 slice $633 (thin hour $7,500, avg15 $3,170); #37 2026-06-06 slice $845 (thin hour $7,500, avg15 $4,229); #46 2026-08-06 slice $259 (thin hour $6,786, avg15 $1,295)

Per-signal scores (tuned, all 48 raw signals):

| # | Entry (UTC) | Thin hour $ | Rotation slot cleared $ | avg15 $ | Rotation factor | Depth factor | Spread factor | Market slice $ |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 2026-01-19T00:04:00Z | 15,624.50 | 5000 | 107,070.67 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 1 | 2026-01-19T00:18:00Z | 15,624.50 | 5000 | 51,731.50 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 2 | 2026-01-29T15:11:00Z | 9,086.80 | 5000 | 14,276.42 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 3 | 2026-01-30T01:45:00Z | 7,918.51 | 5000 | 9,439.84 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 4 | 2026-01-30T18:27:00Z | 7,918.51 | 5000 | 4,227.77 | 1.000 | 0.846 | 1.000 | 845.00 |
| 5 | 2026-01-31T14:34:00Z | 7,918.51 | 5000 | 12,893.94 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 6 | 2026-01-31T14:49:00Z | 7,918.51 | 5000 | 12,476.77 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 7 | 2026-01-31T17:14:00Z | 7,918.51 | 5000 | 18,052.61 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 8 | 2026-01-31T17:19:00Z | 7,918.51 | 5000 | 22,098.14 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 9 | 2026-01-31T17:37:00Z | 7,918.51 | 5000 | 4,151.50 | 1.000 | 0.830 | 1.000 | 830.00 |
| 10 | 2026-01-31T18:45:00Z | 7,918.51 | 5000 | 52,081.85 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 11 | 2026-02-01T23:13:00Z | 10,269.89 | 5000 | 3,333.39 | 1.000 | 0.667 | 1.000 | 666.00 |
| 12 | 2026-02-02T03:25:00Z | 10,789.58 | 5000 | 6,312.74 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 13 | 2026-02-05T15:16:00Z | 14,210.07 | 5000 | 26,877.62 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 14 | 2026-02-05T15:25:00Z | 14,210.07 | 5000 | 23,828.38 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 15 | 2026-02-05T15:40:00Z | 14,210.07 | 5000 | 22,163.35 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 16 | 2026-02-05T20:25:00Z | 14,210.07 | 5000 | 27,602.42 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 17 | 2026-02-05T20:38:00Z | 14,210.07 | 5000 | 32,563.82 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 18 | 2026-02-05T20:58:00Z | 14,210.07 | 5000 | 2,804.67 | 1.000 | 0.561 | 1.000 | 560.00 |
| 19 | 2026-02-05T21:22:00Z | 14,210.07 | 5000 | 2,428.83 | 1.000 | 0.486 | 1.000 | 485.00 |
| 20 | 2026-02-06T00:17:00Z | 16,698.00 | 5000 | 55,697.06 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 21 | 2026-02-06T00:22:00Z | 16,698.00 | 5000 | 67,225.30 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 22 | 2026-02-06T00:25:00Z | 16,698.00 | 5000 | 64,328.58 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 23 | 2026-02-06T00:28:00Z | 16,698.00 | 5000 | 51,325.97 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 24 | 2026-02-23T01:35:00Z | 3,665.64 | 2500 | 6,373.54 | 0.733 | 1.000 | 1.000 | 733.00 |
| 25 | 2026-02-28T06:42:00Z | 4,917.87 | 2500 | 33,974.06 | 0.984 | 1.000 | 1.000 | 983.00 |
| 26 | 2026-03-22T00:00:00Z | 5,582.95 | 5000 | 9,364.92 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 27 | 2026-03-22T00:07:00Z | 5,582.95 | 5000 | 10,939.06 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 28 | 2026-04-12T02:11:00Z | 10,152.74 | 5000 | 11,211.39 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 29 | 2026-05-10T20:52:00Z | 8,374.46 | 5000 | 6,246.09 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 30 | 2026-05-17T23:43:00Z | 10,142.40 | 5000 | 16,776.75 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 31 | 2026-06-04T02:06:00Z | 7,500.16 | 5000 | 14,270.18 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 32 | 2026-06-05T06:28:00Z | 7,500.16 | 5000 | 6,658.64 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 33 | 2026-06-05T19:11:00Z | 7,500.16 | 5000 | 6,177.90 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 34 | 2026-06-05T19:21:00Z | 7,500.16 | 5000 | 3,719.46 | 1.000 | 0.744 | 1.000 | 743.00 |
| 35 | 2026-06-06T04:16:00Z | 7,500.16 | 5000 | 4,490.20 | 1.000 | 0.898 | 1.000 | 898.00 |
| 36 | 2026-06-06T04:26:00Z | 7,500.16 | 5000 | 3,169.63 | 1.000 | 0.634 | 1.000 | 633.00 |
| 37 | 2026-06-06T04:36:00Z | 7,500.16 | 5000 | 4,228.87 | 1.000 | 0.846 | 1.000 | 845.00 |
| 38 | 2026-06-18T16:03:00Z | 13,187.15 | 5000 | 18,697.55 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 39 | 2026-06-19T18:45:00Z | 12,049.06 | 5000 | 17,867.16 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 40 | 2026-06-19T19:22:00Z | 12,049.06 | 5000 | 25,571.49 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 41 | 2026-06-19T19:26:00Z | 12,049.06 | 5000 | 14,971.84 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 42 | 2026-06-20T07:00:00Z | 13,077.16 | 5000 | 31,390.43 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 43 | 2026-06-25T13:50:00Z | 18,612.09 | 5000 | 11,350.57 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 44 | 2026-06-25T14:01:00Z | 18,612.09 | 5000 | 16,257.11 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 45 | 2026-08-01T18:59:00Z | 7,555.88 | 5000 | 16,416.76 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 46 | 2026-08-06T10:21:00Z | 6,785.86 | 5000 | 1,295.01 | 1.000 | 0.259 | 1.000 | 259.00 |
| 47 | 2026-08-11T15:10:00Z | 6,084.00 | 5000 | 28,157.08 | 1.000 | 1.000 | 1.000 | 1,000.00 |

Unseen signals (all 12 raw signals):

| # | Entry (UTC) | Thin hour $ | Rotation slot cleared $ | avg15 $ | Rotation factor | Depth factor | Spread factor | Market slice $ |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 2026-08-21T09:11:00Z | 7,259.71 | 5000 | 15,303.51 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 1 | 2026-08-21T09:28:00Z | 7,259.71 | 5000 | 5,209.85 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 2 | 2026-08-22T05:13:00Z | 7,490.53 | 5000 | 41,923.97 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 3 | 2026-08-22T05:15:00Z | 7,490.53 | 5000 | 45,614.08 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 4 | 2026-08-22T05:18:00Z | 7,490.53 | 5000 | 50,096.88 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 5 | 2026-08-22T05:25:00Z | 7,490.53 | 5000 | 51,508.50 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 6 | 2026-09-15T18:52:00Z | 10,896.87 | 5000 | 19,663.61 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 7 | 2026-09-19T12:35:00Z | 11,335.94 | 5000 | 10,764.46 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 8 | 2026-09-20T01:02:00Z | 13,341.73 | 5000 | 66,403.29 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 9 | 2026-09-20T01:19:00Z | 13,341.73 | 5000 | 104,299.13 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 10 | 2026-09-20T12:36:00Z | 13,341.73 | 5000 | 39,308.04 | 1.000 | 1.000 | 1.000 | 1,000.00 |
| 11 | 2026-09-20T16:28:00Z | 13,341.73 | 5000 | 71,951.40 | 1.000 | 1.000 | 1.000 | 1,000.00 |

## 4. Controls and limits

- Base control cross-check against Rocky's 90-minute exit row: tuned 33 trades, +$309.57, 69.7% wins, worst $996.80, 31/45 passes, median 76.25 days, 1 floor touch; unseen 8 trades, +$56.53, worst $992.76, 8-start passes 0/8, 0 floor touches. The base control matches all of these.
- Max open notional never went over $1,000 in any variant or start (checked in the JSON: `max_open_notional_usd`).
- The Scout's live rotation.csv covers 2026-09-21..2026-12-13 only, which is after this tape. I computed the same number (rotation.py's thin hour: 10th-percentile hourly dollar turnover over the trailing 7 days) from the tape's own 1m bars for the slice days that have 7 days before them. Volume x close is the same turnover definition as `sandbox/depth_hourly.py`.
- AVAX's spread in `spread_table.json` is one fixed number (updated 2026-11-15), so the spread factor is the same on every entry day for AVAX. It does not vary size here; the varying inputs are the rotation thin hour and the 15-minute depth.
- The 45-start judge allows up to 2 positions per start; with a $500 slot each closed trade makes about half the PnL of a $1,000 trade, so the same 224-day tape has fewer passes in the two-position variants. That is the size effect, not an exit change.
- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change. 39 unseen days is a small sample (12 raw signals).

Files: `sweep_out/sequence_avaxdip_size_rocky.json`, `sequence_avaxdip_size_2026_12_21.py`, this report.
