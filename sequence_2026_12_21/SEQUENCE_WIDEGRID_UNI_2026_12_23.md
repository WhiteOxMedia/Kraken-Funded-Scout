# Wide-grid check for UNIUSD — one coin past the 9f7aa64 edge (Rocky)

- Created: 2026-12-23T02:10:26+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. No paper book started. The sandbox model files were not changed.
- Copy of `sequence_missing7_own_rule_sweep_2026_12_23.py`, run for UNIUSD only, with a wider grid. Same tape (main days 0..223, unseen days 224..262), same cut (main trades >= 10, main net > $0, unseen net > $0, unseen trades >= 5, thin rows out), same contest path ($1,000 start, target +12% = $1,120, floor -3% = $970, full $1,000 slot, floor on worst open mark and realised close), same own spread (0.0548% round trip) and own depth from the tape volume.
- Grid changes vs 9f7aa64: dip windows 10, 15, 20, 30, 45, 60 minutes; dip sizes 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0%; holds 60, 90, 120, 240, 360 minutes; push $0.10, $0.25, $0.50, $1.00, $2.50, $5.00; pullbacks 0.30, 0.60, 0.90, 1.20, 1.50, 2.00% (the old grid gave the pullback as a share of the dip; it is now an absolute turn-up percent so 1.50% and 2.00% can be tested); goal 3, 5, 8%; stop 1.5, 2, 3%.
- 68040 settings tested; 30528 count; 18375 marked thin.

## 1. Top 10 rows by rank (passes, then net)

| Rank | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes /45 | Median days | Net $ | Trades | Unseen net $ | Unseen trades | Floor touches | Edge? |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 20 | 2.5 | 2 | 2.50 | 8 | 3 | 60 | 33/45 | 51.76 | $337.21 | 40 | $151.31 | 17 | 1 | EDGE: pullback_pct at max 2, goal_pct at max 8, stop_pct at max 3, hold at min 60 |
| 2 | 10 | 1.5 | 2 | 2.50 | 8 | 3 | 60 | 33/45 | 56.03 | $314.73 | 75 | $14.89 | 52 | 5 | EDGE: W at min 10, dip_pct at min 1.5, pullback_pct at max 2, goal_pct at max 8, stop_pct at max 3, hold at min 60 |
| 3 | 20 | 2.5 | 2 | 2.50 | 5 | 3 | 60 | 33/45 | 81.68 | $303.64 | 40 | $125.79 | 18 | 1 | EDGE: pullback_pct at max 2, stop_pct at max 3, hold at min 60 |
| 4 | 20 | 2.5 | 2 | 2.50 | 8 | 1.5 | 60 | 33/45 | 81.68 | $297.78 | 41 | $128.41 | 17 | 1 | EDGE: pullback_pct at max 2, goal_pct at max 8, stop_pct at min 1.5, hold at min 60 |
| 5 | 20 | 2.5 | 2 | 2.50 | 8 | 2 | 60 | 33/45 | 81.68 | $277.42 | 41 | $155.28 | 17 | 1 | EDGE: pullback_pct at max 2, goal_pct at max 8, hold at min 60 |
| 6 | 30 | 2 | 2 | 2.50 | 8 | 3 | 60 | 33/45 | 56.68 | $272.60 | 72 | $88.86 | 48 | 5 | EDGE: pullback_pct at max 2, goal_pct at max 8, stop_pct at max 3, hold at min 60 |
| 7 | 20 | 2.5 | 2 | 2.50 | 3 | 3 | 60 | 33/45 | 81.75 | $257.78 | 40 | $87.79 | 18 | 1 | EDGE: pullback_pct at max 2, goal_pct at min 3, stop_pct at max 3, hold at min 60 |
| 8 | 30 | 2 | 2 | 2.50 | 3 | 3 | 60 | 33/45 | 57.09 | $246.73 | 73 | $18.06 | 49 | 5 | EDGE: pullback_pct at max 2, goal_pct at min 3, stop_pct at max 3, hold at min 60 |
| 9 | 10 | 1.5 | 1.5 | 2.50 | 8 | 3 | 60 | 32/45 | 37.59 | $528.26 | 76 | $3.11 | 58 | 2 | EDGE: W at min 10, dip_pct at min 1.5, goal_pct at max 8, stop_pct at max 3, hold at min 60 |
| 10 | 10 | 1.5 | 1.5 | 2.50 | 5 | 3 | 60 | 32/45 | 56.63 | $484.17 | 76 | $18.37 | 58 | 2 | EDGE: W at min 10, dip_pct at min 1.5, stop_pct at max 3, hold at min 60 |

- Edge = a value at the min or max of the new grid for its field. Off edge = every field inside the grid.

## 2. The two answers

- **Is the best row inside the grid?** **NO — still on the edge:** pullback_pct at max 2; goal_pct at max 8; stop_pct at max 3; hold at min 60.
- **Does it beat the current UNI rule?** **YES.** New best: W 20m, dip 2.5%, pullback 2%, push $2.50, goal 8%, stop 3%, hold 60m — 33/45 passes, median 51.76 days, floor touches 1, net $337.21 on 40 trades, unseen net $151.31 on 17 trades. Current rule on the same grid: W 30m, dip 3%, pullback 0.9%, push $0.25, goal 3%, stop 2%, hold 240m — 32/45 passes, median 59.71 days, floor touches 9, net $284.83 on 44 trades, unseen net $136.52 on 18 trades.
- Cross-check: the current rule is inside the new grid and repeats its 9f7aa64 record exactly (32/45 passes, median 59.71 days, 9 floor touches, $284.83 on 44 trades, unseen $136.52 on 18 trades).
- A rule that only exists at the edge is not proven: do not update the UNI model entry from this run.

## 3. Limits

- 68040 settings on the 224-day main slice for one coin: the top row is picked on that same tape (in-sample). The unseen check is the 39-day slice (days 224..262) with 8 starts; it is short.
- Depth fill uses 1m bar volume: the part of the order above bar volume fills at the bar high (entry) or bar low (exit). 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative.
- Thin rows (main trades < 10 or unseen trades < 5) stay out of the verdict, as before.
- Sandbox model and tally files were not changed; the UNI model entry still holds the 9f7aa64 rule.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## 4. Files

- `sequence_2026_12_21/sequence_widegrid_2026_12_23.py` — script (copy of the 7-coin sweep, UNIUSD only, wide grid).
- `sequence_2026_12_21/sweep_out/sequence_widegrid_uni_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_WIDEGRID_UNI_2026_12_23.md` — this report.
