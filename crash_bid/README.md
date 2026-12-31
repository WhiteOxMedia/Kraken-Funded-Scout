# Crash bid (paper only)

This is a paper strategy. It uses public Kraken 1-minute prices only. It
sends no orders, no phone pushes, and changes no live setting.

## What the strategy does

1. Each minute, while flat on a coin, place a paper buy limit bid at **X%**
   below the last 1-minute close. The bid moves with the close.
2. A buy fills only if the next minute trades at least one tick through the
   bid. Buy at the bid, or at the open if the open is lower.
3. When the buy fills, place a sell limit at a fixed target above the entry.
4. If the target is not hit by the time limit, sell at the close of the
   minute **hold** minutes after entry.
5. There is **no stop**. A losing trade exits only on the time limit or the
   target.

## Best row

Best row in the grid: **X = 3.0%**, **target = 2.0%**, **hold = 480 minutes**,
one position at a time. See row 1 of `passive_bid_grid_results.csv`.

## Files

- `passive_bid_paper.py` - backtest and grid code. Reads the price tape and
  runs the rule.
- `passive_bid_watcher.py` - paper watcher. Follows public 1-minute prices
  and records resting bids, fills and exits in a local ledger. No live
  orders, no pushes.
- `passive_bid_grid_results.csv` - the grid results, sorted by rank.
- `passive_bid_grid_results.json` - the same grid results with metadata.
  This is the **one-year 1-minute grid**: 13 coins, 2026-01-01 to
  2026-12-31 (about 364 days and 524,338 coin-minutes). Grid: X in
  {1.0, 1.5, 2.0, 2.5, 3.0}%, target in {1.0, 1.5, 2.0, 2.5, 3.0}%, hold in
  {60, 120, 240, 480} min. Two versions: one position, and three slots.
  Fees are shown at 0.80% (bot) and 0.40% (contest) round trip on a $100
  ticket.

Copied from the Rainforest `kraken_xrp_trading_bot` repo without edits.
