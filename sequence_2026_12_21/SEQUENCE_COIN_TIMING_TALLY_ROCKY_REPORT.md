# 13-coin late/early entry and exit tally (Rocky)

- Created: 2026-12-23T01:19:15.622827+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. No book started.
- Rule family: 1m dip (AVAX-style): 15-minute drop of 2.5%, turn up from the coin's own low by its own pullback percent, entry at the next 1m open (the push price), one position, full $1,000 order, stop wins same-minute ties. Goal, stop, hold and pullback are the coin's own settings (section 2).
- Tally method (same as the AVAX timing study `98338ef`): 1m bar closes, 5-minute window for the early/late tag, flat 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission. The AVAX row repeats `98338ef` exactly.
- Tape: days 0..223 (2026-01-01..2026-08-12, 224 days) of `race_bars_back.npz`. Holdout days 92..122 are masked to NaN/invalid for every coin before any use and are never read. Days 224..262 are not loaded.
- Net $ = sum of trade P&L on the full $1,000 order at flat 0.08% round trip. Net $ own spread = the same with the coin's own round-trip spread from `spread_table.json`.
- Thin rule: fewer than 10 trades, or fewer than 5 winners, or fewer than 5 losers. Thin coins are marked and not read for the shift scan.

## 1. What early and late mean (same as the AVAX tally)

- **Entry late**: the cheapest price in the 5 minutes before and after the entry (entry price included) came **before** the entry. We bought after the low; an earlier buyer paid less.
- **Entry early**: the cheapest price in that window came **after** the entry. We bought before the price stopped falling; a later buyer paid less.
- **Entry on time**: the entry price itself was the cheapest in the window.
- **Exit late**: the highest price in the 5 minutes around the exit (exit fill included) came **before** the exit. We sold after the top; an earlier seller got more.
- **Exit early**: the highest price in that window came **after** the exit. We sold before the top; a later seller got more.
- **Exit on time**: the exit fill was the highest price in the window.
- **Minutes** = distance from the fill to the best price. **Percent** = how much cheaper the best buy was than the entry fill (entry), or how much higher the best sell was than the exit fill (exit).

## 2. Coin settings and where they came from

| Coin | Pullback | Goal | Stop | Hold | Push (ref) | Own rule? | Settings source |
|---|---:|---:|---:|---:|---:|---|---|
| XRPUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| SOLUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| ETHUSD | 1% | 8% | 2% | 90m | $0.10 | yes | own-rule sweep 3055ca5 winner: goal 8%, stop 2%, hold 90m, pullback 1.000%, push $0.10 |
| BTCUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| ADAUSD | 0.625% | 3% | 1.5% | 90m | $1.00 | yes | own-rule sweep 3055ca5 winner: goal 3%, stop 1.5%, hold 90m, pullback 0.625%, push $1.00 (also d400b0b, 873d242) |
| HYPEUSD | 0.5% | 5% | 3% | 120m | $0.10 | yes | own-rule sweep 3055ca5 winner: goal 5%, stop 3%, hold 120m, pullback 0.500%, push $0.10 |
| SUIUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| AVAXUSD | 0.625% | 5% | 2% | 90m | $0.10 | yes | live h90 paper book watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90; frozen rule 98338ef / ad2789b control |
| UNIUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| NEARUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| TAOUSD | 0.625% | 8% | 2% | 60m | $0.10 | yes | own-rule sweep 3055ca5 winner: goal 8%, stop 2%, hold 60m, pullback 0.625%, push $0.10 |
| TRXUSD | 0.625% | 5% | 2% | 90m | $0.10 | no | shared AVAX dip rule from the multi-coin watch-list pool (ad1da35 / c4e10e4): goal 5%, stop 2%, hold 90m, pullback 0.625%; no own-rule setting yet |
| ZECUSD | 0.25% | 8% | 2% | 90m | $1.00 | yes | own-rule sweep 3055ca5 winner: goal 8%, stop 2%, hold 90m, pullback 0.250%, push $1.00 (also d400b0b, 873d242) |

- **Headers:** pullback = turn up from the coin's own dip low; goal and stop = percent of the entry price; hold = minutes; push = the coin's watch-row push figure for reference.
- **Where the sources live:** own-rule settings for HYPE, ADA, ZEC, TAO and ETH come from the per-coin own-rule sweep `3055ca5` (`SEQUENCE_COIN_OWN_RULE_SWEEP_RAMBO_REPORT.md`, JSON `sweep_out/sequence_coin_own_rule_sweep_rambo.json`); ADA and ZEC also ran in the combined book `d400b0b`/`873d242`. AVAX comes from the live h90 paper book key `watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90` and the frozen rule `98338ef`/`ad2789b`. XRP, SOL, BTC, SUI, UNI, NEAR and TRX have no own-rule setting (the sweep covered 5 coins only); they use the shared AVAX dip rule from the multi-coin watch-list pool `ad1da35` / `c4e10e4` (pullback 0.625%, goal 5%, stop 2%, hold 90m, push $0.10).
- The push figure is for reference only. This tally enters at the next 1m open after the turn-up bar (the `98338ef` method), not on the watch-row push path, so the push figure and the wait-for-push are not used here.

## 3. Per-coin tally, losers and winners side by side

| Coin | Trades | Winners | Losers | Net $ | Net $ own spread | Entry late W/L | Entry early W/L | Entry on time W/L | Exit late W/L | Exit early W/L | Exit on time W/L | Thin |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| XRPUSD | 18 | 8 | 10 | -$20.67 | -$7.59 | 7 / 5 | 1 / 5 | 0 / 0 | 2 / 7 | 5 / 3 | 1 / 0 | no |
| SOLUSD | 26 | 13 | 13 | +$73.55 | +$90.71 | 11 / 7 | 2 / 6 | 0 / 0 | 6 / 8 | 5 / 5 | 2 / 0 | no |
| ETHUSD | 20 | 13 | 7 | +$222.65 | +$237.37 | 12 / 6 | 1 / 1 | 0 / 0 | 11 / 4 | 0 / 3 | 2 / 0 | no |
| BTCUSD | 7 | 5 | 2 | +$41.05 | +$46.63 | 5 / 2 | 0 / 0 | 0 / 0 | 2 / 2 | 2 / 0 | 1 / 0 | THIN |
| ADAUSD | 31 | 14 | 17 | +$74.27 | +$81.14 | 14 / 12 | 0 / 5 | 0 / 0 | 6 / 14 | 8 / 3 | 0 / 0 | no |
| HYPEUSD | 51 | 27 | 24 | +$279.28 | +$308.55 | 21 / 16 | 6 / 8 | 0 / 0 | 7 / 16 | 16 / 8 | 4 / 0 | no |
| SUIUSD | 50 | 26 | 24 | -$34.40 | -$4.80 | 23 / 19 | 3 / 5 | 0 / 0 | 14 / 16 | 11 / 7 | 1 / 1 | no |
| AVAXUSD | 32 | 22 | 10 | +$309.28 | +$323.72 | 20 / 4 | 2 / 5 | 0 / 1 | 12 / 7 | 7 / 3 | 3 / 0 | no |
| UNIUSD | 61 | 29 | 32 | +$27.98 | +$43.39 | 25 / 14 | 4 / 18 | 0 / 0 | 11 / 24 | 12 / 6 | 6 / 2 | no |
| NEARUSD | 90 | 43 | 47 | +$63.88 | +$101.45 | 40 / 32 | 3 / 15 | 0 / 0 | 11 / 33 | 26 / 13 | 6 / 1 | no |
| TAOUSD | 77 | 38 | 39 | +$136.38 | +$152.36 | 35 / 29 | 3 / 10 | 0 / 0 | 10 / 33 | 22 / 5 | 6 / 1 | no |
| TRXUSD | 1 | 0 | 1 | -$0.78 | -$0.09 | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 1 | 0 / 0 | 0 / 0 | THIN |
| ZECUSD | 182 | 80 | 102 | +$406.11 | +$442.79 | 62 / 50 | 17 / 52 | 1 / 0 | 29 / 83 | 33 / 18 | 18 / 1 | no |

- W/L = winners / losers. Entry and exit counts use the 5-minute window (section 1).
- AVAX repeats the `98338ef` tally exactly: 32 trades, 22 winners, 10 losers, +$309.28, entry winners 20 late / 2 early / 0 on time, entry losers 4 / 5 / 1, exit winners 12 / 7 / 3, exit losers 7 / 3 / 0, exits stop 5 / goal 3 / time 24.
- Strongest readable coin by net $: **ZECUSD** (+$406.11). Weakest readable coin by net $: **SUIUSD** (-$34.40).

## 4. Full counts with minutes and percent (winners and losers)

Each late/early cell shows the count and, in brackets, the mean distance in minutes and the mean percent better than the fill. On time shows the count only.

| Coin | Group | n | Entry late | Entry early | Entry on time | Exit late | Exit early | Exit on time |
|---|---|---:|---|---|---:|---|---|---:|
| XRPUSD | Losers | 10 | 5 (2.4m, 1.86%) | 5 (3.0m, 1.77%) | 0 | 7 (4.3m, 1.49%) | 3 (3.0m, 2.07%) | 0 |
| XRPUSD | Winners | 8 | 7 (3.0m, 1.23%) | 1 (4.0m, 1.30%) | 0 | 2 (5.0m, 0.17%) | 5 (2.8m, 0.42%) | 1 |
| SOLUSD | Losers | 13 | 7 (3.9m, 0.80%) | 6 (3.8m, 2.23%) | 0 | 8 (4.2m, 1.74%) | 5 (4.2m, 0.21%) | 0 |
| SOLUSD | Winners | 13 | 11 (2.7m, 1.43%) | 2 (3.0m, 1.02%) | 0 | 6 (3.3m, 0.27%) | 5 (3.2m, 0.68%) | 2 |
| ETHUSD | Losers | 7 | 6 (3.7m, 1.17%) | 1 (5.0m, 1.77%) | 0 | 4 (4.0m, 0.85%) | 3 (4.0m, 1.28%) | 0 |
| ETHUSD | Winners | 13 | 12 (3.9m, 1.22%) | 1 (4.0m, 1.27%) | 0 | 11 (4.1m, 0.24%) | 0 | 2 |
| BTCUSD | Losers | 2 | 2 (2.0m, 1.54%) | 0 | 0 | 2 (4.5m, 0.72%) | 0 | 0 |
| BTCUSD | Winners | 5 | 5 (3.6m, 0.60%) | 0 | 0 | 2 (2.5m, 0.38%) | 2 (3.5m, 0.37%) | 1 |
| ADAUSD | Losers | 17 | 12 (3.3m, 0.89%) | 5 (4.2m, 2.15%) | 0 | 14 (3.9m, 0.93%) | 3 (2.7m, 0.98%) | 0 |
| ADAUSD | Winners | 14 | 14 (3.0m, 1.17%) | 0 | 0 | 6 (3.8m, 0.34%) | 8 (3.6m, 0.54%) | 0 |
| HYPEUSD | Losers | 24 | 16 (3.3m, 0.73%) | 8 (3.2m, 1.43%) | 0 | 16 (3.8m, 1.33%) | 8 (2.9m, 0.57%) | 0 |
| HYPEUSD | Winners | 27 | 21 (2.8m, 0.88%) | 6 (1.7m, 0.80%) | 0 | 7 (3.4m, 0.30%) | 16 (2.6m, 0.35%) | 4 |
| SUIUSD | Losers | 24 | 19 (3.0m, 0.86%) | 5 (3.2m, 1.99%) | 0 | 16 (3.6m, 1.22%) | 7 (3.3m, 0.76%) | 1 |
| SUIUSD | Winners | 26 | 23 (2.6m, 1.23%) | 3 (2.7m, 0.89%) | 0 | 14 (2.9m, 0.22%) | 11 (3.5m, 0.47%) | 1 |
| AVAXUSD | Losers | 10 | 4 (4.0m, 0.91%) | 5 (3.2m, 1.82%) | 1 | 7 (3.9m, 1.31%) | 3 (3.7m, 0.23%) | 0 |
| AVAXUSD | Winners | 22 | 20 (3.0m, 1.23%) | 2 (3.0m, 0.96%) | 0 | 12 (3.3m, 0.22%) | 7 (3.6m, 0.46%) | 3 |
| UNIUSD | Losers | 32 | 14 (3.5m, 1.22%) | 18 (3.0m, 1.84%) | 0 | 24 (3.4m, 1.33%) | 6 (3.0m, 1.76%) | 2 |
| UNIUSD | Winners | 29 | 25 (2.9m, 1.16%) | 4 (2.8m, 0.73%) | 0 | 11 (3.6m, 0.48%) | 12 (3.3m, 0.54%) | 6 |
| NEARUSD | Losers | 47 | 32 (3.4m, 0.99%) | 15 (3.7m, 1.57%) | 0 | 33 (3.6m, 1.30%) | 13 (3.7m, 0.88%) | 1 |
| NEARUSD | Winners | 43 | 40 (3.5m, 1.09%) | 3 (3.0m, 1.02%) | 0 | 11 (2.6m, 0.36%) | 26 (3.6m, 0.70%) | 6 |
| TAOUSD | Losers | 39 | 29 (3.1m, 0.89%) | 10 (4.0m, 1.39%) | 0 | 33 (4.2m, 1.19%) | 5 (3.8m, 0.54%) | 1 |
| TAOUSD | Winners | 38 | 35 (3.2m, 1.07%) | 3 (4.0m, 0.75%) | 0 | 10 (3.1m, 0.47%) | 22 (3.5m, 0.45%) | 6 |
| TRXUSD | Losers | 1 | 1 (2.0m, 1.06%) | 0 | 0 | 1 (3.0m, 0.35%) | 0 | 0 |
| TRXUSD | Winners | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ZECUSD | Losers | 102 | 50 (2.5m, 1.07%) | 52 (3.5m, 1.90%) | 0 | 83 (4.1m, 1.88%) | 18 (3.2m, 1.66%) | 1 |
| ZECUSD | Winners | 80 | 62 (2.3m, 0.90%) | 17 (3.1m, 0.83%) | 1 | 29 (3.0m, 0.36%) | 33 (3.7m, 1.16%) | 18 |

## 5. Timing shift scan — would any shift pay on both winners and losers?

- **Test:** for each readable coin, four waits (enter 1, 3, 5, 10 minutes after the turn-up bar) and eight exit shifts (sell 10, 5, 3, 1 minutes earlier; 1, 3, 5, 10 minutes later). Gain is dollars per trade on the $1,000 order vs the actual fill or exit, using the close of the bar at that offset: a wait buys at that later close instead of the entry price; a sell shift sells at that close with the same entry and the same 0.08% round trip. Positive = the shift adds money.
- **Mark rule (set before reading):** a coin is **marked** when a shift's mean gain is at least +$0.25 per $1,000 trade for winners **and** for losers (at least 5 trades in each group). A **near-miss** is a shift that is positive for both groups but below that bar.
- **Result:** **No coin is marked: no coin shows a timing shift that pays on both winners and losers at $0.25 or more per $1,000 trade.** The largest weakest-group gain is XRPUSD sell 1 minute later (winners +$0.15, losers +$0.27 per trade). The largest loser lift without a winner loss is wait 1 more minute after the turn up on ETHUSD (losers +$2.29, winners +$0.03 per trade, 20 trades). In every readable coin, waiting after the turn up helps losers and hurts winners, and selling earlier helps losers and hurts winners.

| Coin | Readable? | Best shift (by weakest group) | Winners $/trade | Losers $/trade | Weakest $/trade | Mark |
|---|---|---|---:|---:|---:|---|
| XRPUSD | yes | sell 1 minute later | +0.15 | +0.27 | +0.15 | near_miss |
| SOLUSD | yes | sell 1 minute earlier | -0.05 | +0.35 | -0.05 | no |
| ETHUSD | yes | wait 1 more minute after the turn up | +0.03 | +2.29 | +0.03 | near_miss |
| BTCUSD | no (thin) | - | - | - | - | thin |
| ADAUSD | yes | sell 10 minutes later | +0.12 | +0.01 | +0.01 | near_miss |
| HYPEUSD | yes | sell 1 minute later | +0.00 | +0.18 | +0.00 | no |
| SUIUSD | yes | sell 1 minute earlier | -0.05 | +0.33 | -0.05 | no |
| AVAXUSD | yes | sell 3 minutes later | -0.06 | -0.06 | -0.06 | no |
| UNIUSD | yes | sell 3 minutes earlier | -0.07 | +0.67 | -0.07 | no |
| NEARUSD | yes | sell 3 minutes later | +0.09 | +0.04 | +0.04 | near_miss |
| TAOUSD | yes | sell 5 minutes later | +0.02 | +0.01 | +0.01 | near_miss |
| TRXUSD | no (thin) | - | - | - | - | thin |
| ZECUSD | yes | sell 5 minutes later | +0.04 | +0.06 | +0.04 | near_miss |

- **What the scan shows:** in every readable coin, waiting after the turn up helps losers (the price keeps falling after entry on losing trades) and hurts winners (the price keeps rising after entry on winning trades). Selling earlier helps losers (the top is before the exit on most losing trades) and hurts winners. The full 12-shift table for every coin is in the JSON.
- **Near-misses (positive for both groups, below the $0.25 bar):** XRPUSD sell 1 minute later (winners +0.15, losers +0.27); NEARUSD sell 3 minutes later (winners +0.09, losers +0.04); ZECUSD sell 5 minutes later (winners +0.04, losers +0.06); ETHUSD wait 1 more minute after the turn up (winners +0.03, losers +2.29); ADAUSD sell 10 minutes later (winners +0.12, losers +0.01); TAOUSD sell 5 minutes later (winners +0.02, losers +0.01).
- No rule was changed. No coin is marked.

## 6. Thin coins

- **BTCUSD — THIN**: trades 7, winners 5, losers 2, net +$41.05. Reason: trades 7 < 10, losers 2 < 5.
- **TRXUSD — THIN**: trades 1, winners 0, losers 1, net -$0.78. Reason: trades 1 < 10, winners 0 < 5, losers 1 < 5.
- The other 11 coins are readable (at least 10 trades and at least 5 in each group). BTCUSD has only 7 signals on the masked tape and TRXUSD 1, because of 1m bar gaps.

## 7. Files saved for the Scout and Overwatch

- `sandbox/coin_timing_tally.json` — the per-coin tally file (all 13 coins: settings, source, counts, minutes, percent, thin mark, shift mark). The Scout console reads per-coin model data from `sandbox/coin_prediction_models.json`, so this file sits beside it.
- `sandbox/coin_prediction_models.json` — added a top-level `timing_tally` block (compact per-coin summary, same numbers), plus `timing_tally_file` and `timing_tally_updated_at`. No existing key or model was changed (checked in the script).
- `sequence_2026_12_21/sweep_out/sequence_coin_timing_tally_rocky.json` — full study JSON (per-trade rows, all shifts, all coins).
- `sequence_2026_12_21/SEQUENCE_COIN_TIMING_TALLY_ROCKY_REPORT.md` — this report.
- `sequence_2026_12_21/sequence_coin_timing_tally_2026_12_23.py` — script.

## 8. Limits

- Tally method matches the AVAX tally (98338ef): entry at the next 1m open after the turn-up bar, 1m closes, 5-minute window for the early/late tag, flat 0.04% a side (0.08% round trip), no commission. The AVAX row therefore repeats 98338ef exactly (32 trades, 22 winners, 10 losers, +$309.28). The own-spread net column uses each coin's round-trip spread from spread_table.json; it changes net dollars and can flip a near-zero trade between winner and loser.
- Holdout days 92..122 are masked to NaN/invalid for every coin, as in 98338ef. Masking breaks the dip state machine differently per coin, so signal counts differ from the unmasked multi-coin pool report (ad1da35). Days 224..262 are not loaded.
- Entry is the next 1m open, not the watch-row push path. Each coin's push figure (section 2) is for reference only and its paper book's watch-row trade count differs from this tally.
- Six coins use their own setting: five from the per-coin own-rule sweep 3055ca5 (ETH, ADA, HYPE, TAO, ZEC) and AVAX from the live h90 paper book. The other seven (XRP, SOL, BTC, SUI, UNI, NEAR, TRX) have no own-rule setting yet; they use the shared AVAX dip rule from the multi-coin watch-list pool (ad1da35/c4e10e4). Their rows say how the shared rule behaves on those coins, not a tuned rule.
- Thin coins are marked and not read for the shift scan: BTCUSD (7 trades, 2 losers) and TRXUSD (1 trade, 1 loser). 1m bar gaps (BTCUSD has 7 signals on the masked tape, TRXUSD 1) cause this.
- The shift scan is a what-if measurement with look-ahead (it uses prices after the entry or exit) and is in-sample on the same 224-day tape used for every coin. It is a screen for candidates, not a rule test; the $0.25-per-trade bar is a reading aid, not a proven cost threshold.
- All coins are one coin at a time, no swap, one position, full $1,000 order, stop wins minus same-minute ties. 1m OHLC bars cannot show the order inside a minute; the timing marks are accurate to about one minute.
- Tuned tape only (days 0..223): the tally shows the past record of each coin's rule, not a forward test. No live rule, book, bot, console, Rainforest job or phone push changed.

Files: `sweep_out/sequence_coin_timing_tally_rocky.json`, `sequence_coin_timing_tally_2026_12_23.py`, this report, `sandbox/coin_timing_tally.json`, `sandbox/coin_prediction_models.json`.
