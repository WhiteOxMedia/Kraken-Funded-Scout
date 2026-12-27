# Neighborhood search around the contest winner — 2026-12-24

Paper test only. Read-only on all live bot, Scout, contest, book, cache and DB files. No live rule, config, fee, scanner, cache, DB, racer or push was changed. The live coin matrix was not touched; only the sandbox copy `sandbox/coin_prediction_models.json` was seeded with edge-only notes.

## Search setup

- **6000** neighborhood settings (seed 2026122402), one position at a time, entry at signal minute close, long only, 0.08% round-trip cost.
- Momentum threshold 1.8%-4.5%, window 24m or 60m; price above 1-hour average required; spread <= 2.50%; 5-minute trend down or up; hours 09-21 UTC (09:00-20:59), 12-21 UTC (12:00-20:59), or all hours; cooldown 5-60m; goal +3.00% to +6.00%; stop -2.00% to -3.10%; hold 720-1800m.
- Contest shape: $1,000 start, pass +12% of start before -3% of start, no time limit. Contest starts every 5th day inside each tape half; days to pass is a speed score only. Position size = min(tier size, measured 5-minute depth), fixed per trade, no compounding. Floor checked on closed balance and worst open mark inside each trade.
- Both tapes and both halves: Tape A is the 13-coin whole-year tape; Tape B is the newest 15-coin tape from 2026-10-13; each split at midpoint into H1/H2 and each half starts fresh with cooldown reset.
- Keep conditions (all four required): (1) positive mean net per trade in all four halves; (2) at least 40 trades in both unseen second halves A H2 and B H2; (3) no single coin above 35% of the setting's total net dollars at $1,000; (4) at least one contest pass at every tier: $1,000, $10,000, $25,000, $100,000.
- Kept settings are ranked by pooled mean net per trade (the original search's edge metric); weakest-half mean net breaks ties. Tier checks were evaluated after the first three conditions.

## Data and validation

- Newest settled 1-minute minute: **2026-12-24 22:16 UTC**.
- Tape A: 2026-01-01 00:00 -> 2026-12-24 22:16 UTC, 357.93 days, 13 coins: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD. Half split minute 257708 (H1 36 starts/tier, H2 36 starts/tier).
- Tape B: 2026-10-13 00:00 -> 2026-12-24 22:16 UTC, 72.93 days, 15 coins: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD, SUSD, AIXBTUSD. Half split minute 52508 (H1 8 starts/tier, H2 8 starts/tier).
- Read-only sources: `scout_sandbox/race_bars_combined_2026_01_01_now.npz`, `kraken_scout/ohlcv_cache.db` ohlcv1m, `sandbox/sandbox_new_coins_2026_12_22.db`, `scout_sandbox/sandbox.db` depth_hourly, `sequence_2026_12_21/spread_table.json`.
- Engine check on the prior exact winner: 336 trades, mean net +0.42385% per trade, worst run 7; prior report had 336 trades, mean net +0.42385%, worst run 7.

## Filter counts

| Stage | Settings |
|---|---:|
| Generated | 6000 |
| Positive on all four halves | 428 |
| + at least 40 trades in A H2 and B H2 | 201 |
| + no single coin above 35% of net | 5 |
| + a pass at every tier ($1k-$100k) — **kept** | 5 |

## Top 10 kept settings

Only **5** settings passed all four conditions in this 6,000-setting search; all are listed below.

### Top 10 kept settings — exact rules and edge

| Rank | Exact setting | Trades A H1/H2 | Trades B H1/H2 | Mean net/trade | Weakest half | Worst run | Worst single loss | Coins positive/traded | Top coin share |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | momentum >= 2.601% over 24m; price above 1h avg, 5m trend down, all hours UTC, spread <= 2.50%, cooldown 14m; goal +3.022%, stop -2.671%, hold 1127m | 218/201 | 43/66 | +0.301% | +0.145% | 6 | $-58.27 | 12/14 | 29.9% (NEARUSD) |
| 2 | momentum >= 2.481% over 24m; price above 1h avg, 5m trend down, all hours UTC, spread <= 2.50%, cooldown 56m; goal +3.360%, stop -2.697%, hold 1301m | 218/209 | 40/64 | +0.242% | +0.207% | 10 | $-39.80 | 11/15 | 33.4% (HYPEUSD) |
| 3 | momentum >= 2.607% over 24m; price above 1h avg, 5m trend down, all hours UTC, spread <= 2.50%, cooldown 37m; goal +5.454%, stop -2.180%, hold 1010m | 194/181 | 33/52 | +0.228% | +0.069% | 15 | $-39.80 | 11/14 | 32.7% (ZECUSD) |
| 4 | momentum >= 2.706% over 24m; price above 1h avg, 5m trend down, all hours UTC, spread <= 2.50%, cooldown 42m; goal +3.071%, stop -2.633%, hold 754m | 186/182 | 36/57 | +0.223% | +0.134% | 7 | $-39.80 | 9/15 | 28.8% (TAOUSD) |
| 5 | momentum >= 2.017% over 24m; price above 1h avg, 5m trend down, 09-21 UTC (12h), spread <= 2.50%, cooldown 24m; goal +4.280%, stop -2.680%, hold 806m | 202/200 | 44/57 | +0.179% | +0.042% | 12 | $-32.45 | 9/14 | 34.7% (ZECUSD) |

### Top 10 kept settings — contest passes and days

| Rank | $1k passes/run | $10k passes/run | $25k passes/run | $100k passes/run | All tiers passes/run | Pass rate | Median days | Worst days |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 29/88 | 25/88 | 33/88 | 23/88 | 110/352 | 31.2% | 13.20 | 157.62 |
| 2 | 26/88 | 20/88 | 20/88 | 10/88 | 76/352 | 21.6% | 9.44 | 152.64 |
| 3 | 24/88 | 21/88 | 27/88 | 20/88 | 92/352 | 26.1% | 9.82 | 88.77 |
| 4 | 23/88 | 23/88 | 23/88 | 3/88 | 72/352 | 20.4% | 10.72 | 157.70 |
| 5 | 26/88 | 34/88 | 34/88 | 14/88 | 108/352 | 30.7% | 8.73 | 71.92 |

## Best kept setting — full test, no-ZEC test, controls

Best kept setting (rank 1): **momentum >= 2.601% over 24m; price above 1h avg, 5m trend down, all hours UTC, spread <= 2.50%, cooldown 14m; goal +3.022%, stop -2.671%, hold 1127m**

### Best kept with ZEC and without ZEC

| Version | Trades | Mean net/trade | Win rate | Worst loss run | Worst single loss | Coins positive/traded | Top coin share | Contests passed/run | Pass rate | Median days | Worst days | All 4 halves positive | All tiers have a pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Best kept (with ZECUSD) | 528 | +0.301% | 53.6% | 6 | $-58.27 | 12/14 | 29.9% (NEARUSD) | 110/352 | 31.2% | 13.20 | 157.62 | yes | yes |
| Best kept (no ZECUSD) | 384 | +0.337% | 54.7% | 6 | $-58.27 | 10/13 | 48.5% (NEARUSD) | 78/352 | 22.2% | 12.88 | 60.68 | yes | no |

- **With ZECUSD** coins (top 5 by net): NEARUSD $475.64 (123 trades, 29.9%), HYPEUSD $436.46 (49 trades, 27.5%), ZECUSD $358.14 (184 trades, 22.6%), TAOUSD $118.64 (37 trades, 7.5%), TRXUSD $117.68 (4 trades, 7.4%).
- **Without ZECUSD** coins (top 5 by net): NEARUSD $627.24 (132 trades, 48.5%), HYPEUSD $410.86 (52 trades, 31.8%), TAOUSD $160.70 (42 trades, 12.4%), TRXUSD $117.68 (4 trades, 9.1%), AIXBTUSD $87.19 (7 trades, 6.7%).

### Best kept — per-tier contest results

| Version | Tier | Passes/run | Pass rate | Median days to pass | Worst days to pass |
|---|---|---:|---:|---:|---:|
| With ZECUSD | $1,000 | 29/88 | 33.0% | 6.95 | 53.36 |
| With ZECUSD | $10,000 | 25/88 | 28.4% | 7.58 | 51.92 |
| With ZECUSD | $25,000 | 33/88 | 37.5% | 10.68 | 55.20 |
| With ZECUSD | $100,000 | 23/88 | 26.1% | 65.34 | 157.62 |
| Without ZECUSD | $1,000 | 29/88 | 33.0% | 9.08 | 22.68 |
| Without ZECUSD | $10,000 | 25/88 | 28.4% | 14.94 | 46.90 |
| Without ZECUSD | $25,000 | 24/88 | 27.3% | 17.40 | 60.68 |
| Without ZECUSD | $100,000 | 0/88 | 0.0% | - | - |

### Best kept — 200 shuffled-entry controls

For each tape half, keep one entry per real scheduled trade with the same coin; replace each real entry minute with a uniformly random valid bar minute in that tape half; sort and apply the same one-position, same-coin cooldown, exits and 0.08% round-trip cost. Repeat 200 times with independent seeds.

| Metric | Real best | Control min | Control median | Control mean | Control max | Beats real | Ties |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mean net per trade | +0.30078% | -0.53568% | -0.22417% | -0.21401% | +0.10865% | 0/200 (0.0%) | 0/200 |
| Pass rate, all tiers | 31.2% | 0.9% | 9.1% | 9.6% | 31.2% | 0/200 (0.0%) | 1/200 |
| Pass rate, $1,000 tier | 33.0% | 1.1% | 11.4% | 11.5% | 25.0% | 0/200 (0.0%) | 0/200 |
| Pass rate, $10,000 tier | 28.4% | 0.0% | 11.4% | 11.4% | 27.3% | 0/200 (0.0%) | 0/200 |
| Pass rate, $25,000 tier | 37.5% | 0.0% | 11.4% | 11.9% | 31.8% | 0/200 (0.0%) | 0/200 |
| Pass rate, $100,000 tier | 26.1% | 0.0% | 0.0% | 3.6% | 40.9% | 1/200 (0.5%) | 0/200 |

- Control trades per shuffle: mean 376.6, median 378.0, range 348-396 (real best 528).
- Control worst loss run: mean 9.2, median 9.0, max 21 (real best 6).
- Control positive on all four halves: 1/200 (real best: yes).
- Control pass days (all passed contests pooled): count 6770, median 16.72 days, worst 170.0 days.

## Coin matrix seed

- Seeded **5** kept settings into `sandbox/coin_prediction_models.json` as `edge_only_note` per-coin records with full settings; the live coin matrix was not touched.

## Plain verdict

- Kept settings: 5 of 6000 passed all four conditions (428 positive on all four halves; 201 also had >=40 trades on both unseen halves; 5 also had no coin above 35% of net; 5 also passed at every tier).
- Best kept setting: momentum >= 2.601% over 24m; price above 1h avg, 5m trend down, all hours UTC, spread <= 2.50%, cooldown 14m; goal +3.022%, stop -2.671%, hold 1127m. With ZEC: mean net +0.301%, pass rate 31.2% (110/352), worst loss run 6, 12 positive coins of 14 traded, largest coin NEARUSD at 29.9% of net.
- No-ZEC test on that setting: mean net +0.337%, pass rate 22.2% (78/352), median/worst days to pass 12.8781/60.6757, worst loss run 6, positive halves 4/4, all tiers pass no, 10 positive coins of 13 traded.
- Control: random entry times beat the best kept setting in 0/200 shuffles on mean net per trade and 0/200 on all-tier pass rate.
- Plain verdict: YES on the per-trade edge, NO on the full tier shape without ZEC. The best kept setting stays positive in all four halves without ZECUSD (+0.337% per trade, 22.2% pass rate, worst loss run 6), and the kept filter never let one coin exceed 35% of net. But without ZECUSD the $100,000 tier falls to 0/88 passes and NEARUSD rises to 48.5% of net, so ZECUSD is still needed for the full $1k-$100k tier shape.

Files: `contest_winner_neighborhood_search_2026_12_24.py`, `contest_winner_neighborhood_search_2026_12_24.json`, `CONTEST_WINNER_NEIGHBORHOOD_SEARCH_2026_12_24.md`.
