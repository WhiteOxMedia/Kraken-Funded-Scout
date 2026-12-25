# Line exit and giveback cap test — Scout live entry (2026-12-24)

Paper test only. Read-only data. No live rule, book, scanner, push, cache or DB was touched.

## What was tested

- Entry (same as the live rule): any contest coin on a +2.50% close move over 24 minutes, at the signal minute close. Long only.
- Target line: straight line through the last 2 or 3 confirmed swing highs (1m highs); extended forward to the current minute; sell limit at the line minus a margin (0.1%, 0.2%, 0.3%). Swing width tested two ways: 3 bars each side (micro swings) and 10 bars each side (21-minute swings).
- Floor line: same through the last 2 or 3 swing lows (1m lows). Exit at the close of the first 1m candle that closes below the projected line. Lines are redrawn when a new swing is confirmed. A swing at bar p with width w is confirmed at p+w, so the line at minute j uses only swings confirmed by minute j-1 (no lookahead).
- Giveback cap: exit when the open trade gives back a set share of the position from its running peak. Sweep $2 to $20 on a $1,000 position; the same share of size (0.2% to 2.0% of notional) is used at each tier. Running peak uses highs up to the prior minute; the breach is seen with the 1m low and filled at min(bar open, trigger).
- No fixed stop and no fixed hold limit in the line rules: the floor line replaces them. A trade with no line yet waits for one. An open trade at the end of the tape exits at the last valid close. If target and floor fire in the same minute, the floor close exit is assumed (worse fill).
- Honest engine: bar by bar, valid 1m bars only, no future lows. Cost 0.08% round trip (0.04% spread each side), no commission, on every trade.
- Tiers (one slot all-in): $1,000 / $10,000 / $25,000 / $100,000. Position size = min(tier size, coin measured depth); depth = median Kraken spot hourly turnover (depth_hourly, 2026-09-20 -> 2026-12-20) / 12.
- Contest: starts every 5th day at the tier size, passes at +12%, fails at -3% under the start, no time limit. Days to pass is a speed score only.
- Pass criterion for 'beats': percentage-point change in contest pass rate against the live rule (+2.00% goal, -1.50% stop, 180m hold) on the same tape, tier and depth cap.

## Data: newest 1-minute tape per coin (read only)

- Newest minute: **2026-12-24 19:12 UTC**. Sources: `race_bars_combined_2026_01_01_now.npz` (13 coins, 2026-01-01 -> 2026-12-23 01:30 UTC), `ohlcv_cache.db` ohlcv1m (newest bars), `sandbox_new_coins_2026_12_22.db` (new-coin backfill, fills only missing minutes).
- **Tape A (whole year)**: 2026-01-01 00:00 -> 2026-12-24 19:12 UTC, 515233 minutes (357.80 days), **13 coins**: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD. 72 contest starts.
- **Tape B (newest 15-coin tape)**: 2026-10-13 00:00 -> 2026-12-24 19:12 UTC, 104833 minutes (72.80 days), **15 coins**: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, SUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, AIXBTUSD, HYPEUSD, ZECUSD. 15 contest starts.
- Flat-filled minutes (no trades) still hold a flat bar at the prior close; they never trigger an entry, target, floor or giveback exit. Real-trade minute share is high for BTC, ETH, SOL, XRP (about 99%+), lower on the whole-year tape for UNI (about 52%), AVAX (about 60%), NEAR (about 61%).
- Coins left out: 39 of the 54 contest coins. Table at the end.

## Tape A — whole-year 13 coins, 2026-01-01 00:00 -> 2026-12-24 19:12 UTC

515233 minutes (357.80 days), 13 coins. Live rule: 16859 signal trades, 1474 scheduled. Best line setting on this tape: **swing width 3, 3 swings, 0.1% margin** (16859 signal trades).

### 1. Line target + floor exit grid (no giveback cap)

Passed contests out of the starts; full line-setting rows per tier:

| Line setting | Tier | Passed / run | Pass rate | Median / worst days | Worst loss | Trades/day | Net $ |
|---|---|---:|---:|---|---:|---:|---:|
| swing width 3, 2 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$57.13 | 19.19 | -$6,843.68 |
| swing width 3, 2 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$515.33 | 19.19 | -$59,413.91 |
| swing width 3, 2 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,288.31 | 19.19 | -$117,649.70 |
| swing width 3, 2 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,162.01 | 19.19 | -$178,852.05 |
| swing width 3, 2 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$57.13 | 19.61 | -$7,216.48 |
| swing width 3, 2 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$515.33 | 19.61 | -$62,905.27 |
| swing width 3, 2 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,288.31 | 19.61 | -$124,696.09 |
| swing width 3, 2 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,162.01 | 19.61 | -$189,557.43 |
| swing width 3, 2 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$57.13 | 20.12 | -$7,360.70 |
| swing width 3, 2 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$515.33 | 20.12 | -$64,212.35 |
| swing width 3, 2 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,288.31 | 20.12 | -$126,783.86 |
| swing width 3, 2 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,162.01 | 20.12 | -$192,328.02 |
| swing width 3, 3 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$46.84 | 19.17 | -$6,703.82 |
| swing width 3, 3 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$396.83 | 19.17 | -$58,032.51 |
| swing width 3, 3 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$992.07 | 19.17 | -$112,524.34 |
| swing width 3, 3 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,091.55 | 19.17 | -$164,104.18 |
| swing width 3, 3 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$46.84 | 19.71 | -$6,980.34 |
| swing width 3, 3 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$396.83 | 19.71 | -$60,474.92 |
| swing width 3, 3 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$992.07 | 19.71 | -$117,667.65 |
| swing width 3, 3 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,091.55 | 19.71 | -$172,077.55 |
| swing width 3, 3 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$46.84 | 20.21 | -$7,085.59 |
| swing width 3, 3 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$396.83 | 20.21 | -$61,361.58 |
| swing width 3, 3 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$992.07 | 20.21 | -$119,010.47 |
| swing width 3, 3 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,091.55 | 20.21 | -$174,603.48 |
| swing width 10, 2 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$92.71 | 19.09 | -$6,963.52 |
| swing width 10, 2 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$927.08 | 19.09 | -$60,109.76 |
| swing width 10, 2 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,957.02 | 19.09 | -$121,256.09 |
| swing width 10, 2 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$3,284.21 | 19.09 | -$187,898.04 |
| swing width 10, 2 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$92.71 | 19.24 | -$7,068.61 |
| swing width 10, 2 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$927.08 | 19.24 | -$61,192.59 |
| swing width 10, 2 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,957.02 | 19.24 | -$123,292.61 |
| swing width 10, 2 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$3,284.21 | 19.24 | -$189,894.09 |
| swing width 10, 2 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$89.24 | 19.40 | -$7,173.15 |
| swing width 10, 2 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$892.39 | 19.40 | -$62,105.36 |
| swing width 10, 2 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,957.02 | 19.40 | -$125,131.82 |
| swing width 10, 2 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$3,284.21 | 19.40 | -$192,720.49 |
| swing width 10, 3 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$107.79 | 20.58 | -$6,558.27 |
| swing width 10, 3 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,077.87 | 20.58 | -$57,834.10 |
| swing width 10, 3 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,403.23 | 20.58 | -$113,250.71 |
| swing width 10, 3 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$4,033.03 | 20.58 | -$175,937.23 |
| swing width 10, 3 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$107.79 | 20.88 | -$6,641.38 |
| swing width 10, 3 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,077.87 | 20.88 | -$58,617.43 |
| swing width 10, 3 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,403.23 | 20.88 | -$115,224.12 |
| swing width 10, 3 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$4,033.03 | 20.88 | -$179,297.44 |
| swing width 10, 3 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$107.79 | 21.04 | -$6,688.36 |
| swing width 10, 3 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$1,077.87 | 21.04 | -$58,497.97 |
| swing width 10, 3 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$2,403.23 | 21.04 | -$115,675.43 |
| swing width 10, 3 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 72 | 0.0% | - / - | -$4,033.03 | 21.04 | -$180,506.56 |

### 2. Comparison against the live rule

Live rule = goal +2.00%, stop -1.50%, hold 180m. Line row = best line setting on this tape, no giveback cap. Cap row = same line setting plus that tier's best giveback cap share.

| Tier | Setting | Contests run | Passed | Pass rate | Median days | Worst days | Worst loss | Trades/day | Net $ | pp vs live |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 72 | 21 | 29.2% | 9.77 | 40.81 | -$38.54 | 4.12 | -$1,225.39 | +0.0 |
| $1,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.1% margin), no cap | 72 | 0 | 0.0% | - | - | -$46.84 | 19.17 | -$6,703.82 | -29.2 |
| $1,000 · 1 slot all-in | Line + floor + giveback $16 on $1k | 72 | 0 | 0.0% | - | - | -$45.26 | 19.48 | -$6,959.89 | -29.2 |
| $10,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 72 | 24 | 33.3% | 10.61 | 50.64 | -$243.65 | 4.12 | -$8,470.50 | +0.0 |
| $10,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.1% margin), no cap | 72 | 0 | 0.0% | - | - | -$396.83 | 19.17 | -$58,032.51 | -33.3 |
| $10,000 · 1 slot all-in | Line + floor + giveback $20 on $1k | 72 | 0 | 0.0% | - | - | -$396.83 | 19.33 | -$59,576.90 | -33.3 |
| $25,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 72 | 25 | 34.7% | 10.88 | 50.80 | -$529.77 | 4.12 | -$20,502.72 | +0.0 |
| $25,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.1% margin), no cap | 72 | 0 | 0.0% | - | - | -$992.07 | 19.17 | -$112,524.34 | -34.7 |
| $25,000 · 1 slot all-in | Line + floor + giveback $20 on $1k | 72 | 0 | 0.0% | - | - | -$992.07 | 19.33 | -$115,692.58 | -34.7 |
| $100,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 72 | 11 | 15.3% | 49.98 | 64.81 | -$1,580.00 | 4.12 | -$27,605.69 | +0.0 |
| $100,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.1% margin), no cap | 72 | 0 | 0.0% | - | - | -$2,091.55 | 19.17 | -$164,104.18 | -15.3 |
| $100,000 · 1 slot all-in | Line + floor + giveback $16 on $1k | 72 | 0 | 0.0% | - | - | -$1,676.46 | 19.48 | -$168,633.48 | -15.3 |

Best of the new settings against the live rule:

- **$1,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 0.0% vs live 29.2% (-29.2 pp).
- **$10,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 0.0% vs live 33.3% (-33.3 pp).
- **$25,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 0.0% vs live 34.7% (-34.7 pp).
- **$100,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 0.0% vs live 15.3% (-15.3 pp).

### 3. Giveback cap sweep

Caps are shown in dollars on a $1,000 position; the same share of position size is used at each tier. Saved/lost dollars compare each no-cap scheduled trade with the same entry under the cap. Winners cut = contests that passed without the cap but fail with it.

#### $1,000 · 1 slot all-in — slots $1,000; cap $2..$20 on $1k = $2..$20 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $2 | 0 / 72 | 0.0% | 0 | 928 | $3,488.28 | $3,347.18 | -$8,268.73 | -$1,564.91 |
| $3 | 0.3% | $3 | 0 / 72 | 0.0% | 0 | 853 | $3,198.36 | $3,083.16 | -$8,073.65 | -$1,369.83 |
| $4 | 0.4% | $4 | 0 / 72 | 0.0% | 0 | 774 | $2,842.29 | $2,899.52 | -$7,955.30 | -$1,251.48 |
| $5 | 0.5% | $5 | 0 / 72 | 0.0% | 0 | 687 | $2,471.73 | $2,755.67 | -$7,895.74 | -$1,191.92 |
| $6 | 0.6% | $6 | 0 / 72 | 0.0% | 0 | 604 | $2,186.13 | $2,451.90 | -$7,646.45 | -$942.63 |
| $7 | 0.7% | $7 | 0 / 72 | 0.0% | 0 | 517 | $1,902.07 | $2,175.13 | -$7,488.93 | -$785.11 |
| $8 | 0.8% | $8 | 0 / 72 | 0.0% | 0 | 455 | $1,694.86 | $2,023.84 | -$7,281.17 | -$577.35 |
| $9 | 0.9% | $9 | 0 / 72 | 0.0% | 0 | 387 | $1,487.03 | $1,767.55 | -$7,211.70 | -$507.88 |
| $10 | 1.0% | $10 | 0 / 72 | 0.0% | 0 | 323 | $1,267.34 | $1,552.83 | -$7,106.09 | -$402.27 |
| $11 | 1.1% | $11 | 0 / 72 | 0.0% | 0 | 276 | $1,062.05 | $1,371.54 | -$7,064.55 | -$360.73 |
| $12 | 1.2% | $12 | 0 / 72 | 0.0% | 0 | 223 | $936.12 | $1,062.86 | -$6,983.77 | -$279.95 |
| $13 | 1.3% | $13 | 0 / 72 | 0.0% | 0 | 196 | $797.93 | $973.05 | -$6,965.61 | -$261.79 |
| $14 | 1.4% | $14 | 0 / 72 | 0.0% | 0 | 168 | $677.53 | $886.11 | -$6,998.71 | -$294.89 |
| $15 | 1.5% | $15 | 0 / 72 | 0.0% | 0 | 140 | $563.11 | $764.15 | -$6,992.71 | -$288.89 |
| $16 | 1.6% | $16 | 0 / 72 | 0.0% | 0 | 124 | $483.41 | $697.27 | -$6,959.89 | -$256.07 |
| $17 | 1.7% | $17 | 0 / 72 | 0.0% | 0 | 107 | $404.38 | $670.38 | -$6,974.72 | -$270.90 |
| $18 | 1.8% | $18 | 0 / 72 | 0.0% | 0 | 94 | $372.52 | $637.44 | -$6,989.46 | -$285.64 |
| $19 | 1.9% | $19 | 0 / 72 | 0.0% | 0 | 83 | $308.43 | $583.35 | -$6,996.37 | -$292.55 |
| $20 | 2.0% | $20 | 0 / 72 | 0.0% | 0 | 65 | $254.64 | $473.06 | -$6,968.50 | -$264.68 |

- Best cap at this tier (most contests passed, then net): **$16 on $1k** (1.6% of size, $16 at this tier): 0 contests passed, saved $483.41, lost $697.27.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $13 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

#### $10,000 · 1 slot all-in — slots $10,000; cap $2..$20 on $1k = $20..$200 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $20 | 0 / 72 | 0.0% | 0 | 928 | $31,153.05 | $30,666.31 | -$71,984.55 | -$13,952.04 |
| $3 | 0.3% | $30 | 0 / 72 | 0.0% | 0 | 853 | $28,583.48 | $28,283.28 | -$70,102.03 | -$12,069.52 |
| $4 | 0.4% | $40 | 0 / 72 | 0.0% | 0 | 774 | $25,421.66 | $26,530.91 | -$68,977.96 | -$10,945.45 |
| $5 | 0.5% | $50 | 0 / 72 | 0.0% | 0 | 687 | $22,117.43 | $25,105.13 | -$68,239.46 | -$10,206.95 |
| $6 | 0.6% | $60 | 0 / 72 | 0.0% | 0 | 604 | $19,447.70 | $22,269.62 | -$66,364.35 | -$8,331.84 |
| $7 | 0.7% | $70 | 0 / 72 | 0.0% | 0 | 517 | $16,922.06 | $19,754.24 | -$64,972.08 | -$6,939.57 |
| $8 | 0.8% | $80 | 0 / 72 | 0.0% | 0 | 455 | $15,107.40 | $18,208.88 | -$62,738.93 | -$4,706.42 |
| $9 | 0.9% | $90 | 0 / 72 | 0.0% | 0 | 387 | $13,186.92 | $15,919.80 | -$62,193.96 | -$4,161.45 |
| $10 | 1.0% | $100 | 0 / 72 | 0.0% | 0 | 323 | $11,248.53 | $13,938.48 | -$61,061.09 | -$3,028.58 |
| $11 | 1.1% | $110 | 0 / 72 | 0.0% | 0 | 276 | $9,406.56 | $12,229.66 | -$60,745.87 | -$2,713.36 |
| $12 | 1.2% | $120 | 0 / 72 | 0.0% | 0 | 223 | $8,322.08 | $9,561.33 | -$60,303.72 | -$2,271.21 |
| $13 | 1.3% | $130 | 0 / 72 | 0.0% | 0 | 196 | $7,081.19 | $8,725.37 | -$60,043.92 | -$2,011.41 |
| $14 | 1.4% | $140 | 0 / 72 | 0.0% | 0 | 168 | $5,976.19 | $8,029.27 | -$60,398.55 | -$2,366.04 |
| $15 | 1.5% | $150 | 0 / 72 | 0.0% | 0 | 140 | $4,933.94 | $6,841.98 | -$60,178.44 | -$2,145.93 |
| $16 | 1.6% | $160 | 0 / 72 | 0.0% | 0 | 124 | $4,230.63 | $6,179.52 | -$59,783.34 | -$1,750.83 |
| $17 | 1.7% | $170 | 0 / 72 | 0.0% | 0 | 107 | $3,530.24 | $5,875.64 | -$59,902.23 | -$1,869.72 |
| $18 | 1.8% | $180 | 0 / 72 | 0.0% | 0 | 94 | $3,250.83 | $5,479.87 | -$59,933.82 | -$1,901.31 |
| $19 | 1.9% | $190 | 0 / 72 | 0.0% | 0 | 83 | $2,648.14 | $4,900.02 | -$59,933.93 | -$1,901.42 |
| $20 | 2.0% | $200 | 0 / 72 | 0.0% | 0 | 65 | $2,168.61 | $3,868.36 | -$59,576.90 | -$1,544.39 |

- Best cap at this tier (most contests passed, then net): **$20 on $1k** (2.0% of size, $200 at this tier): 0 contests passed, saved $2,168.61, lost $3,868.36.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $13 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

#### $25,000 · 1 slot all-in — slots $25,000; cap $2..$20 on $1k = $50..$500 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $50 | 0 / 72 | 0.0% | 0 | 928 | $62,696.71 | $63,478.26 | -$143,047.93 | -$30,523.59 |
| $3 | 0.3% | $75 | 0 / 72 | 0.0% | 0 | 853 | $57,700.09 | $58,320.26 | -$138,528.31 | -$26,003.97 |
| $4 | 0.4% | $100 | 0 / 72 | 0.0% | 0 | 774 | $51,420.02 | $55,100.05 | -$136,342.60 | -$23,818.26 |
| $5 | 0.5% | $125 | 0 / 72 | 0.0% | 0 | 687 | $44,893.36 | $51,771.28 | -$134,516.60 | -$21,992.26 |
| $6 | 0.6% | $150 | 0 / 72 | 0.0% | 0 | 604 | $39,385.84 | $45,421.97 | -$131,190.43 | -$18,666.09 |
| $7 | 0.7% | $175 | 0 / 72 | 0.0% | 0 | 517 | $34,549.96 | $39,945.15 | -$128,187.19 | -$15,662.85 |
| $8 | 0.8% | $200 | 0 / 72 | 0.0% | 0 | 455 | $31,113.39 | $36,301.69 | -$122,757.90 | -$10,233.56 |
| $9 | 0.9% | $225 | 0 / 72 | 0.0% | 0 | 387 | $27,172.45 | $31,718.21 | -$121,732.60 | -$9,208.26 |
| $10 | 1.0% | $250 | 0 / 72 | 0.0% | 0 | 323 | $23,180.78 | $28,153.94 | -$119,605.67 | -$7,081.33 |
| $11 | 1.1% | $275 | 0 / 72 | 0.0% | 0 | 276 | $19,577.61 | $24,784.16 | -$118,490.90 | -$5,966.56 |
| $12 | 1.2% | $300 | 0 / 72 | 0.0% | 0 | 223 | $17,262.40 | $19,712.89 | -$117,860.30 | -$5,335.96 |
| $13 | 1.3% | $325 | 0 / 72 | 0.0% | 0 | 196 | $14,920.43 | $18,475.04 | -$116,990.88 | -$4,466.54 |
| $14 | 1.4% | $350 | 0 / 72 | 0.0% | 0 | 168 | $12,628.02 | $17,215.43 | -$117,609.90 | -$5,085.56 |
| $15 | 1.5% | $375 | 0 / 72 | 0.0% | 0 | 140 | $10,404.84 | $14,458.56 | -$116,885.25 | -$4,360.91 |
| $16 | 1.6% | $400 | 0 / 72 | 0.0% | 0 | 124 | $9,003.82 | $13,161.72 | -$116,114.67 | -$3,590.33 |
| $17 | 1.7% | $425 | 0 / 72 | 0.0% | 0 | 107 | $7,483.87 | $12,516.41 | -$116,461.11 | -$3,936.77 |
| $18 | 1.8% | $450 | 0 / 72 | 0.0% | 0 | 94 | $6,858.98 | $11,635.20 | -$116,657.05 | -$4,132.71 |
| $19 | 1.9% | $475 | 0 / 72 | 0.0% | 0 | 83 | $5,485.53 | $10,559.18 | -$116,548.01 | -$4,023.67 |
| $20 | 2.0% | $500 | 0 / 72 | 0.0% | 0 | 65 | $4,466.89 | $8,496.72 | -$115,692.58 | -$3,168.24 |

- Best cap at this tier (most contests passed, then net): **$20 on $1k** (2.0% of size, $500 at this tier): 0 contests passed, saved $4,466.89, lost $8,496.72.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $2 on $1k, $3 on $1k, $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $13 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

#### $100,000 · 1 slot all-in — slots $100,000; cap $2..$20 on $1k = $200..$2,000 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $200 | 0 / 72 | 0.0% | 0 | 928 | $96,784.33 | $104,268.21 | -$216,830.70 | -$52,726.52 |
| $3 | 0.3% | $300 | 0 / 72 | 0.0% | 0 | 853 | $89,154.33 | $93,168.19 | -$206,596.58 | -$42,492.40 |
| $4 | 0.4% | $400 | 0 / 72 | 0.0% | 0 | 774 | $79,073.52 | $88,211.40 | -$202,599.66 | -$38,495.48 |
| $5 | 0.5% | $500 | 0 / 72 | 0.0% | 0 | 687 | $69,044.26 | $81,670.59 | -$195,499.50 | -$31,395.32 |
| $6 | 0.6% | $600 | 0 / 72 | 0.0% | 0 | 604 | $61,141.79 | $70,117.91 | -$189,787.00 | -$25,682.82 |
| $7 | 0.7% | $700 | 0 / 72 | 0.0% | 0 | 517 | $53,669.69 | $59,201.38 | -$184,813.23 | -$20,709.05 |
| $8 | 0.8% | $800 | 0 / 72 | 0.0% | 0 | 455 | $48,931.96 | $53,544.55 | -$176,655.18 | -$12,551.00 |
| $9 | 0.9% | $900 | 0 / 72 | 0.0% | 0 | 387 | $42,584.27 | $47,501.96 | -$177,330.73 | -$13,226.55 |
| $10 | 1.0% | $1,000 | 0 / 72 | 0.0% | 0 | 323 | $35,878.08 | $43,159.03 | -$174,124.37 | -$10,020.19 |
| $11 | 1.1% | $1,100 | 0 / 72 | 0.0% | 0 | 276 | $30,268.62 | $37,675.13 | -$171,612.67 | -$7,508.49 |
| $12 | 1.2% | $1,200 | 0 / 72 | 0.0% | 0 | 223 | $26,358.73 | $30,258.93 | -$170,844.41 | -$6,740.23 |
| $13 | 1.3% | $1,300 | 0 / 72 | 0.0% | 0 | 196 | $23,114.77 | $28,014.30 | -$169,150.51 | -$5,046.33 |
| $14 | 1.4% | $1,400 | 0 / 72 | 0.0% | 0 | 168 | $19,548.83 | $26,442.73 | -$170,639.10 | -$6,534.92 |
| $15 | 1.5% | $1,500 | 0 / 72 | 0.0% | 0 | 140 | $16,123.51 | $22,689.24 | -$169,876.62 | -$5,772.44 |
| $16 | 1.6% | $1,600 | 0 / 72 | 0.0% | 0 | 124 | $14,054.59 | $19,541.60 | -$168,633.48 | -$4,529.30 |
| $17 | 1.7% | $1,700 | 0 / 72 | 0.0% | 0 | 107 | $11,629.26 | $17,984.71 | -$169,166.60 | -$5,062.42 |
| $18 | 1.8% | $1,800 | 0 / 72 | 0.0% | 0 | 94 | $10,563.97 | $16,869.97 | -$170,041.44 | -$5,937.26 |
| $19 | 1.9% | $1,900 | 0 / 72 | 0.0% | 0 | 83 | $8,233.80 | $15,319.93 | -$169,948.54 | -$5,844.36 |
| $20 | 2.0% | $2,000 | 0 / 72 | 0.0% | 0 | 65 | $6,707.03 | $12,643.83 | -$168,754.01 | -$4,649.83 |

- Best cap at this tier (most contests passed, then net): **$16 on $1k** (1.6% of size, $1,600 at this tier): 0 contests passed, saved $14,054.59, lost $19,541.60.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $2 on $1k, $3 on $1k, $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $13 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

## Tape B — newest 15-coin tape, 2026-10-13 00:00 -> 2026-12-24 19:12 UTC

104833 minutes (72.80 days), 15 coins. Live rule: 6123 signal trades, 363 scheduled. Best line setting on this tape: **swing width 3, 3 swings, 0.3% margin** (6123 signal trades).

### 1. Line target + floor exit grid (no giveback cap)

Passed contests out of the starts; full line-setting rows per tier:

| Line setting | Tier | Passed / run | Pass rate | Median / worst days | Worst loss | Trades/day | Net $ |
|---|---|---:|---:|---|---:|---:|---:|
| swing width 3, 2 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$43.41 | 29.33 | -$1,038.22 |
| swing width 3, 2 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$234.81 | 29.33 | -$8,024.83 |
| swing width 3, 2 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$587.03 | 29.33 | -$16,875.87 |
| swing width 3, 2 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,674.70 | 29.33 | -$32,634.40 |
| swing width 3, 2 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$43.41 | 29.81 | -$1,109.06 |
| swing width 3, 2 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$234.81 | 29.81 | -$8,748.80 |
| swing width 3, 2 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$587.03 | 29.81 | -$18,726.32 |
| swing width 3, 2 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,674.70 | 29.81 | -$35,353.55 |
| swing width 3, 2 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$43.41 | 30.81 | -$1,133.16 |
| swing width 3, 2 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$234.81 | 30.81 | -$8,853.37 |
| swing width 3, 2 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$587.03 | 30.81 | -$18,790.40 |
| swing width 3, 2 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,674.70 | 30.81 | -$34,763.56 |
| swing width 3, 3 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$45.26 | 29.08 | -$1,023.46 |
| swing width 3, 3 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$376.55 | 29.08 | -$8,055.45 |
| swing width 3, 3 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$941.38 | 29.08 | -$17,054.90 |
| swing width 3, 3 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$2,091.55 | 29.08 | -$30,053.58 |
| swing width 3, 3 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$45.26 | 29.90 | -$1,070.17 |
| swing width 3, 3 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$376.55 | 29.90 | -$8,396.86 |
| swing width 3, 3 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$941.38 | 29.90 | -$17,710.71 |
| swing width 3, 3 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$2,091.55 | 29.90 | -$30,830.78 |
| swing width 3, 3 swings, 0.3% margin | $1,000 · 1 slot all-in | 1 / 15 | 6.7% | 0.93 / 0.93 | -$45.26 | 30.73 | -$1,074.14 |
| swing width 3, 3 swings, 0.3% margin | $10,000 · 1 slot all-in | 1 / 15 | 6.7% | 2.41 / 2.41 | -$376.55 | 30.73 | -$8,318.07 |
| swing width 3, 3 swings, 0.3% margin | $25,000 · 1 slot all-in | 1 / 15 | 6.7% | 2.41 / 2.41 | -$941.38 | 30.73 | -$17,317.32 |
| swing width 3, 3 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$2,091.55 | 30.73 | -$30,590.23 |
| swing width 10, 2 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$44.55 | 31.03 | -$1,386.56 |
| swing width 10, 2 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$390.96 | 31.03 | -$10,682.22 |
| swing width 10, 2 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$977.39 | 31.03 | -$22,705.50 |
| swing width 10, 2 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,640.23 | 31.03 | -$39,656.46 |
| swing width 10, 2 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$37.55 | 31.43 | -$1,356.77 |
| swing width 10, 2 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$355.70 | 31.43 | -$10,610.38 |
| swing width 10, 2 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$889.24 | 31.43 | -$22,494.14 |
| swing width 10, 2 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,492.29 | 31.43 | -$39,075.22 |
| swing width 10, 2 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$37.55 | 31.63 | -$1,353.70 |
| swing width 10, 2 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$355.70 | 31.63 | -$10,584.10 |
| swing width 10, 2 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$889.24 | 31.63 | -$22,311.87 |
| swing width 10, 2 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,492.29 | 31.63 | -$37,987.23 |
| swing width 10, 3 swings, 0.1% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$73.00 | 33.03 | -$1,214.94 |
| swing width 10, 3 swings, 0.1% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$353.21 | 33.03 | -$9,365.10 |
| swing width 10, 3 swings, 0.1% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$564.81 | 33.03 | -$18,261.46 |
| swing width 10, 3 swings, 0.1% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,377.92 | 33.03 | -$33,325.33 |
| swing width 10, 3 swings, 0.2% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$73.11 | 33.38 | -$1,208.93 |
| swing width 10, 3 swings, 0.2% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$353.21 | 33.38 | -$9,299.50 |
| swing width 10, 3 swings, 0.2% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$564.81 | 33.38 | -$18,151.53 |
| swing width 10, 3 swings, 0.2% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,460.11 | 33.38 | -$33,145.26 |
| swing width 10, 3 swings, 0.3% margin | $1,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$73.11 | 33.85 | -$1,219.47 |
| swing width 10, 3 swings, 0.3% margin | $10,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$353.21 | 33.85 | -$9,434.47 |
| swing width 10, 3 swings, 0.3% margin | $25,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$564.81 | 33.85 | -$18,741.55 |
| swing width 10, 3 swings, 0.3% margin | $100,000 · 1 slot all-in | 0 / 15 | 0.0% | - / - | -$1,460.11 | 33.85 | -$34,322.38 |

### 2. Comparison against the live rule

Live rule = goal +2.00%, stop -1.50%, hold 180m. Line row = best line setting on this tape, no giveback cap. Cap row = same line setting plus that tier's best giveback cap share.

| Tier | Setting | Contests run | Passed | Pass rate | Median days | Worst days | Worst loss | Trades/day | Net $ | pp vs live |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 15 | 3 | 20.0% | 6.69 | 10.87 | -$38.54 | 4.99 | -$175.69 | +0.0 |
| $1,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.3% margin), no cap | 15 | 1 | 6.7% | 0.93 | 0.93 | -$45.26 | 30.73 | -$1,074.14 | -13.3 |
| $1,000 · 1 slot all-in | Line + floor + giveback $13 on $1k | 15 | 1 | 6.7% | 2.42 | 2.42 | -$45.26 | 32.18 | -$1,224.90 | -13.3 |
| $10,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 15 | 5 | 33.3% | 10.86 | 16.63 | -$211.91 | 4.99 | $267.66 | +0.0 |
| $10,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.3% margin), no cap | 15 | 1 | 6.7% | 2.41 | 2.41 | -$376.55 | 30.73 | -$8,318.07 | -26.7 |
| $10,000 · 1 slot all-in | Line + floor + giveback $20 on $1k | 15 | 1 | 6.7% | 2.42 | 2.42 | -$234.81 | 31.06 | -$8,890.16 | -26.7 |
| $25,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 15 | 3 | 20.0% | 6.79 | 10.86 | -$529.77 | 4.99 | $79.16 | +0.0 |
| $25,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.3% margin), no cap | 15 | 1 | 6.7% | 2.41 | 2.41 | -$941.38 | 30.73 | -$17,317.32 | -13.3 |
| $25,000 · 1 slot all-in | Line + floor + giveback $13 on $1k | 15 | 1 | 6.7% | 2.41 | 2.41 | -$587.03 | 32.18 | -$17,941.42 | -13.3 |
| $100,000 · 1 slot all-in | Live rule (goal +2.00%, stop -1.50%, hold 180m) | 15 | 0 | 0.0% | - | - | -$1,580.00 | 4.99 | -$4,338.66 | +0.0 |
| $100,000 · 1 slot all-in | Line target + floor (swing width 3, 3 swings, 0.3% margin), no cap | 15 | 0 | 0.0% | - | - | -$2,091.55 | 30.73 | -$30,590.23 | +0.0 |
| $100,000 · 1 slot all-in | Line + floor + giveback $13 on $1k | 15 | 0 | 0.0% | - | - | -$1,377.09 | 32.18 | -$29,330.81 | +0.0 |

Best of the new settings against the live rule:

- **$1,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 6.7% vs live 20.0% (-13.3 pp).
- **$10,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 6.7% vs live 33.3% (-26.7 pp).
- **$25,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit at 6.7% vs live 20.0% (-13.3 pp).
- **$100,000 · 1 slot all-in**: does not beat the live rule — best new setting is Line target + floor exit + giveback cap $13 on $1k at 0.0% vs live 0.0% (+0.0 pp).

### 3. Giveback cap sweep

Caps are shown in dollars on a $1,000 position; the same share of position size is used at each tier. Saved/lost dollars compare each no-cap scheduled trade with the same entry under the cap. Winners cut = contests that passed without the cap but fail with it.

#### $1,000 · 1 slot all-in — slots $1,000; cap $2..$20 on $1k = $2..$20 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $2 | 0 / 15 | 0.0% | 1 | 196 | $507.32 | $658.94 | -$1,606.94 | -$532.80 |
| $3 | 0.3% | $3 | 0 / 15 | 0.0% | 1 | 176 | $470.12 | $584.30 | -$1,549.39 | -$475.25 |
| $4 | 0.4% | $4 | 0 / 15 | 0.0% | 1 | 160 | $426.83 | $564.85 | -$1,511.59 | -$437.45 |
| $5 | 0.5% | $5 | 0 / 15 | 0.0% | 1 | 139 | $369.92 | $535.39 | -$1,525.23 | -$451.09 |
| $6 | 0.6% | $6 | 0 / 15 | 0.0% | 1 | 127 | $341.12 | $434.20 | -$1,361.61 | -$287.47 |
| $7 | 0.7% | $7 | 0 / 15 | 0.0% | 1 | 112 | $287.97 | $405.35 | -$1,374.88 | -$300.74 |
| $8 | 0.8% | $8 | 0 / 15 | 0.0% | 1 | 101 | $266.23 | $391.18 | -$1,379.66 | -$305.52 |
| $9 | 0.9% | $9 | 0 / 15 | 0.0% | 1 | 84 | $225.34 | $303.59 | -$1,373.11 | -$298.97 |
| $10 | 1.0% | $10 | 0 / 15 | 0.0% | 1 | 74 | $196.15 | $284.79 | -$1,352.69 | -$278.55 |
| $11 | 1.1% | $11 | 0 / 15 | 0.0% | 1 | 65 | $175.77 | $275.52 | -$1,260.73 | -$186.59 |
| $12 | 1.2% | $12 | 1 / 15 | 6.7% | 0 | 57 | $163.26 | $239.96 | -$1,225.79 | -$151.65 |
| $13 | 1.3% | $13 | 1 / 15 | 6.7% | 0 | 53 | $150.94 | $210.36 | -$1,224.90 | -$150.76 |
| $14 | 1.4% | $14 | 0 / 15 | 0.0% | 1 | 48 | $130.03 | $216.79 | -$1,280.06 | -$205.92 |
| $15 | 1.5% | $15 | 0 / 15 | 0.0% | 1 | 43 | $112.05 | $178.91 | -$1,247.11 | -$172.97 |
| $16 | 1.6% | $16 | 0 / 15 | 0.0% | 1 | 40 | $100.00 | $188.96 | -$1,243.62 | -$169.48 |
| $17 | 1.7% | $17 | 0 / 15 | 0.0% | 1 | 38 | $89.93 | $195.99 | -$1,259.35 | -$185.21 |
| $18 | 1.8% | $18 | 0 / 15 | 0.0% | 1 | 36 | $81.01 | $189.39 | -$1,256.05 | -$181.91 |
| $19 | 1.9% | $19 | 0 / 15 | 0.0% | 1 | 33 | $71.29 | $182.24 | -$1,254.57 | -$180.43 |
| $20 | 2.0% | $20 | 1 / 15 | 6.7% | 0 | 28 | $62.15 | $147.56 | -$1,236.83 | -$162.69 |

- Best cap at this tier (most contests passed, then net): **$13 on $1k** (1.3% of size, $13 at this tier): 1 contests passed, saved $150.94, lost $210.36.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $2 on $1k, $3 on $1k, $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $13 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

#### $10,000 · 1 slot all-in — slots $10,000; cap $2..$20 on $1k = $20..$200 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $20 | 0 / 15 | 0.0% | 1 | 196 | $4,190.14 | $5,828.30 | -$12,605.89 | -$4,287.82 |
| $3 | 0.3% | $30 | 0 / 15 | 0.0% | 1 | 176 | $3,863.89 | $5,095.86 | -$12,009.80 | -$3,691.73 |
| $4 | 0.4% | $40 | 0 / 15 | 0.0% | 1 | 160 | $3,495.12 | $4,916.43 | -$11,560.51 | -$3,242.44 |
| $5 | 0.5% | $50 | 0 / 15 | 0.0% | 1 | 139 | $3,025.62 | $4,624.07 | -$11,587.68 | -$3,269.61 |
| $6 | 0.6% | $60 | 0 / 15 | 0.0% | 1 | 127 | $2,801.90 | $3,599.82 | -$10,241.71 | -$1,923.64 |
| $7 | 0.7% | $70 | 0 / 15 | 0.0% | 1 | 112 | $2,305.77 | $3,291.62 | -$10,342.65 | -$2,024.58 |
| $8 | 0.8% | $80 | 0 / 15 | 0.0% | 1 | 101 | $2,124.40 | $3,177.85 | -$10,390.55 | -$2,072.48 |
| $9 | 0.9% | $90 | 0 / 15 | 0.0% | 1 | 84 | $1,763.30 | $2,285.70 | -$10,308.12 | -$1,990.05 |
| $10 | 1.0% | $100 | 0 / 15 | 0.0% | 1 | 74 | $1,509.72 | $2,115.55 | -$10,055.99 | -$1,737.92 |
| $11 | 1.1% | $110 | 0 / 15 | 0.0% | 1 | 65 | $1,340.27 | $2,062.52 | -$9,269.54 | -$951.47 |
| $12 | 1.2% | $120 | 1 / 15 | 6.7% | 0 | 57 | $1,249.32 | $1,772.37 | -$9,045.53 | -$727.46 |
| $13 | 1.3% | $130 | 1 / 15 | 6.7% | 0 | 53 | $1,155.63 | $1,455.02 | -$9,019.28 | -$701.21 |
| $14 | 1.4% | $140 | 0 / 15 | 0.0% | 1 | 48 | $984.79 | $1,524.53 | -$9,575.96 | -$1,257.89 |
| $15 | 1.5% | $150 | 0 / 15 | 0.0% | 1 | 43 | $832.05 | $1,143.87 | -$9,168.00 | -$849.93 |
| $16 | 1.6% | $160 | 0 / 15 | 0.0% | 1 | 40 | $732.50 | $1,227.69 | -$9,097.70 | -$779.63 |
| $17 | 1.7% | $170 | 0 / 15 | 0.0% | 1 | 38 | $653.30 | $1,281.37 | -$9,263.26 | -$945.19 |
| $18 | 1.8% | $180 | 0 / 15 | 0.0% | 1 | 36 | $576.37 | $1,198.66 | -$9,196.13 | -$878.06 |
| $19 | 1.9% | $190 | 0 / 15 | 0.0% | 1 | 33 | $492.75 | $1,135.46 | -$9,154.95 | -$836.88 |
| $20 | 2.0% | $200 | 1 / 15 | 6.7% | 0 | 28 | $423.40 | $775.33 | -$8,890.16 | -$572.09 |

- Best cap at this tier (most contests passed, then net): **$20 on $1k** (2.0% of size, $200 at this tier): 1 contests passed, saved $423.40, lost $775.33.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $2 on $1k, $3 on $1k, $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $13 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

#### $25,000 · 1 slot all-in — slots $25,000; cap $2..$20 on $1k = $50..$500 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $50 | 0 / 15 | 0.0% | 1 | 196 | $9,335.92 | $13,030.23 | -$26,315.23 | -$8,997.91 |
| $3 | 0.3% | $75 | 0 / 15 | 0.0% | 1 | 176 | $8,693.26 | $11,235.80 | -$25,091.59 | -$7,774.27 |
| $4 | 0.4% | $100 | 0 / 15 | 0.0% | 1 | 160 | $7,893.58 | $10,868.90 | -$23,988.01 | -$6,670.69 |
| $5 | 0.5% | $125 | 0 / 15 | 0.0% | 1 | 139 | $6,885.99 | $10,076.16 | -$23,855.32 | -$6,538.00 |
| $6 | 0.6% | $150 | 0 / 15 | 0.0% | 1 | 127 | $6,429.72 | $7,704.24 | -$21,106.35 | -$3,789.03 |
| $7 | 0.7% | $175 | 0 / 15 | 0.0% | 1 | 112 | $5,282.02 | $6,870.43 | -$21,070.61 | -$3,753.29 |
| $8 | 0.8% | $200 | 0 / 15 | 0.0% | 1 | 101 | $4,898.56 | $6,572.04 | -$21,072.77 | -$3,755.45 |
| $9 | 0.9% | $225 | 0 / 15 | 0.0% | 1 | 84 | $4,060.14 | $4,526.20 | -$20,916.00 | -$3,598.68 |
| $10 | 1.0% | $250 | 0 / 15 | 0.0% | 1 | 74 | $3,464.27 | $4,181.02 | -$20,494.00 | -$3,176.68 |
| $11 | 1.1% | $275 | 0 / 15 | 0.0% | 1 | 65 | $3,072.47 | $4,163.52 | -$18,684.25 | -$1,366.93 |
| $12 | 1.2% | $300 | 1 / 15 | 6.7% | 0 | 57 | $2,881.05 | $3,457.28 | -$18,165.39 | -$848.07 |
| $13 | 1.3% | $325 | 1 / 15 | 6.7% | 0 | 53 | $2,678.66 | $2,642.43 | -$17,941.42 | -$624.10 |
| $14 | 1.4% | $350 | 0 / 15 | 0.0% | 1 | 48 | $2,274.38 | $2,794.20 | -$19,452.29 | -$2,134.97 |
| $15 | 1.5% | $375 | 0 / 15 | 0.0% | 1 | 43 | $1,911.70 | $2,154.79 | -$18,695.75 | -$1,378.43 |
| $16 | 1.6% | $400 | 0 / 15 | 0.0% | 1 | 40 | $1,681.79 | $2,331.19 | -$18,574.16 | -$1,256.84 |
| $17 | 1.7% | $425 | 0 / 15 | 0.0% | 1 | 38 | $1,501.35 | $2,430.00 | -$18,949.98 | -$1,632.66 |
| $18 | 1.8% | $450 | 0 / 15 | 0.0% | 1 | 36 | $1,322.94 | $2,340.11 | -$18,825.84 | -$1,508.52 |
| $19 | 1.9% | $475 | 0 / 15 | 0.0% | 1 | 33 | $1,129.25 | $2,214.06 | -$18,797.86 | -$1,480.54 |
| $20 | 2.0% | $500 | 0 / 15 | 0.0% | 1 | 28 | $975.27 | $1,496.71 | -$18,228.09 | -$910.77 |

- Best cap at this tier (most contests passed, then net): **$13 on $1k** (1.3% of size, $325 at this tier): 1 contests passed, saved $2,678.66, lost $2,642.43.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $2 on $1k, $3 on $1k, $4 on $1k, $5 on $1k, $6 on $1k, $7 on $1k, $8 on $1k, $9 on $1k, $10 on $1k, $11 on $1k, $12 on $1k, $14 on $1k, $15 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

#### $100,000 · 1 slot all-in — slots $100,000; cap $2..$20 on $1k = $200..$2,000 at this tier

| Cap on $1k | Cap % of size | Cap $ at slot | Contests passed / run | Pass rate | Winners cut | Trades cut | $ saved | $ lost | Net $ | Net change $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $2 | 0.2% | $200 | 0 / 15 | 0.0% | 0 | 196 | $17,073.56 | $21,840.63 | -$45,185.93 | -$14,595.70 |
| $3 | 0.3% | $300 | 0 / 15 | 0.0% | 0 | 176 | $16,500.97 | $18,616.85 | -$42,081.20 | -$11,490.97 |
| $4 | 0.4% | $400 | 0 / 15 | 0.0% | 0 | 160 | $14,934.56 | $18,220.21 | -$40,861.75 | -$10,271.52 |
| $5 | 0.5% | $500 | 0 / 15 | 0.0% | 0 | 139 | $13,124.26 | $16,298.08 | -$38,978.31 | -$8,388.08 |
| $6 | 0.6% | $600 | 0 / 15 | 0.0% | 0 | 127 | $12,676.16 | $12,531.62 | -$35,438.38 | -$4,848.15 |
| $7 | 0.7% | $700 | 0 / 15 | 0.0% | 0 | 112 | $10,424.18 | $9,881.86 | -$34,715.54 | -$4,125.31 |
| $8 | 0.8% | $800 | 0 / 15 | 0.0% | 0 | 101 | $10,069.10 | $9,252.27 | -$34,684.65 | -$4,094.42 |
| $9 | 0.9% | $900 | 0 / 15 | 0.0% | 0 | 84 | $8,424.81 | $6,552.96 | -$34,727.58 | -$4,137.35 |
| $10 | 1.0% | $1,000 | 0 / 15 | 0.0% | 0 | 74 | $7,115.32 | $6,122.00 | -$33,944.36 | -$3,354.13 |
| $11 | 1.1% | $1,100 | 0 / 15 | 0.0% | 0 | 65 | $6,098.56 | $6,302.34 | -$30,438.01 | $152.22 |
| $12 | 1.2% | $1,200 | 0 / 15 | 0.0% | 0 | 57 | $5,277.01 | $5,131.81 | -$29,826.43 | $763.80 |
| $13 | 1.3% | $1,300 | 0 / 15 | 0.0% | 0 | 53 | $5,048.19 | $3,131.73 | -$29,330.81 | $1,259.42 |
| $14 | 1.4% | $1,400 | 0 / 15 | 0.0% | 0 | 48 | $4,039.74 | $3,378.47 | -$32,344.39 | -$1,754.16 |
| $15 | 1.5% | $1,500 | 0 / 15 | 0.0% | 0 | 43 | $3,348.83 | $2,725.55 | -$31,299.70 | -$709.47 |
| $16 | 1.6% | $1,600 | 0 / 15 | 0.0% | 0 | 40 | $2,865.89 | $3,027.82 | -$31,188.25 | -$598.02 |
| $17 | 1.7% | $1,700 | 0 / 15 | 0.0% | 0 | 38 | $2,535.25 | $2,975.79 | -$31,659.92 | -$1,069.69 |
| $18 | 1.8% | $1,800 | 0 / 15 | 0.0% | 0 | 36 | $2,192.32 | $2,953.72 | -$31,544.15 | -$953.92 |
| $19 | 1.9% | $1,900 | 0 / 15 | 0.0% | 0 | 33 | $1,791.22 | $2,895.49 | -$32,705.21 | -$2,114.98 |
| $20 | 2.0% | $2,000 | 0 / 15 | 0.0% | 0 | 28 | $1,569.41 | $1,957.61 | -$31,834.67 | -$1,244.44 |

- Best cap at this tier (most contests passed, then net): **$13 on $1k** (1.3% of size, $1,300 at this tier): 0 contests passed, saved $5,048.19, lost $3,131.73.
- Caps where the guard costs more than it saves (dollars lost > dollars saved): $2 on $1k, $3 on $1k, $4 on $1k, $5 on $1k, $11 on $1k, $16 on $1k, $17 on $1k, $18 on $1k, $19 on $1k, $20 on $1k.

## Coins left out

| Coin | Why |
|---|---|
| LINKUSD | live cache dense only 13.6 days (2026-12-11 04:17 -> newest); live cache 54277 bars since 2026-09-03 06:00 |
| BCHUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4530 bars since 2026-12-21 15:43; backfill 3726 bars 2026-08-13 00:01..2026-08-22 01:30 (sparse) |
| DOGEUSD | no 1m bars in the live cache; only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape |
| ARBUSD | live cache dense only 13.6 days (2026-12-11 04:07 -> newest); live cache 53628 bars since 2026-09-03 06:00 |
| AAVEUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4530 bars since 2026-12-21 15:43; backfill 3754 bars 2026-08-13 00:04..2026-08-21 02:33 (sparse) |
| BNBUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4530 bars since 2026-12-21 15:43; backfill 5473 bars 2026-08-13 00:00..2026-08-20 00:16 (sparse) |
| CRVUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 43085 bars since 2026-09-03 06:02 |
| DOTUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 56587 bars since 2026-09-03 06:00 |
| FILUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 40070 bars since 2026-09-03 06:03 |
| GRASSUSD | live cache dense only 13.6 days (2026-12-11 03:42 -> newest); live cache 27645 bars since 2026-09-03 06:17 |
| HBARUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 49984 bars since 2026-09-03 06:00 |
| INJUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4530 bars since 2026-12-21 15:44; backfill 122288 bars 2026-08-13 00:03..2026-12-24 16:50 (sparse) |
| KAITOUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4530 bars since 2026-12-21 15:44; backfill 18779 bars 2026-08-13 00:00..2026-12-24 15:08 (sparse) |
| LDOUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 33028 bars since 2026-09-03 06:02 |
| LTCUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 59046 bars since 2026-09-03 06:00 |
| MOODENGUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 31593 bars since 2026-09-03 06:03 |
| PNUTUSD | live cache dense only 2.6 days (2026-12-22 04:12 -> newest); live cache 4514 bars since 2026-12-21 15:44; backfill 2977 bars 2026-08-13 00:27..2026-08-29 11:41 (sparse) |
| TRUMPUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4871 bars since 2026-12-21 10:03 |
| WLDUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 46803 bars since 2026-09-03 06:04 |
| ALGOUSD | live cache dense only 13.6 days (2026-12-11 04:07 -> newest); live cache 48105 bars since 2026-09-03 06:00 |
| APTUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 42915 bars since 2026-09-03 06:00 |
| ATOMUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 43215 bars since 2026-09-03 06:00 |
| ETCUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4870 bars since 2026-12-21 10:03 |
| JTOUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4530 bars since 2026-12-21 15:44; backfill 64670 bars 2026-08-13 00:13..2026-12-24 17:35 (sparse) |
| JUPUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 42478 bars since 2026-09-03 06:00 |
| ONDOUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 52488 bars since 2026-09-03 06:00 |
| OPUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 39813 bars since 2026-09-03 06:02 |
| POLUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 41072 bars since 2026-09-03 06:00 |
| POPCATUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4530 bars since 2026-12-21 15:44; backfill 1997 bars 2026-08-13 00:04..2026-08-22 00:01 (sparse) |
| RENDERUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 44674 bars since 2026-09-03 06:06 |
| STXUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4530 bars since 2026-12-21 15:44; backfill 3684 bars 2026-08-13 00:00..2026-08-25 04:38 (sparse) |
| TIAUSD | live cache dense only 13.6 days (2026-12-11 04:17 -> newest); live cache 47910 bars since 2026-09-03 06:02 |
| WIFUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 43100 bars since 2026-09-03 06:06 |
| ASTERUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4530 bars since 2026-12-21 15:43; backfill 3355 bars 2026-08-13 00:05..2026-08-25 13:19 (sparse) |
| FARTCOINUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 44296 bars since 2026-09-03 06:00 |
| PENGUUSD | live cache dense only 13.6 days (2026-12-11 04:07 -> newest); live cache 49586 bars since 2026-09-03 06:00 |
| PUMPUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 48360 bars since 2026-09-03 06:00 |
| VIRTUALUSD | live cache dense only 3.1 days (2026-12-21 15:45 -> newest); live cache 4529 bars since 2026-12-21 15:45; backfill 1770 bars 2026-08-13 00:04..2026-08-21 07:47 (sparse) |
| XPLUSD | live cache dense only 13.6 days (2026-12-11 03:42 -> newest); live cache 42912 bars since 2026-09-03 06:00 |

## Overwatch wiring

- No setting beat the live rule on any tier of either tape. Per the instruction, no Overwatch dial was wired.

## Notes

- A coin counts for a tape when at least 99% of that tape's minutes have a 1m bar. Flat-filled minutes are not tradeable bars.
- Pivot rule: swing high if the 1m high equals the max of its w-bar-left window and is strictly greater than the w bars to its right (mirror for lows); all bars in the window must be valid. Lines use the last 2 or 3 confirmed pivots; no slope filter. Width w = 3 and w = 10 are both in the grid.
- Fast exits make the line rules trade often (about 19 trades/day on Tape A and 31 on Tape B, because a new entry signal can fire every minute while the +2.5% move holds). Each trade still pays the 0.08% round trip.
- A target limit that is already below the bar open fills at the bar open (better price, never worse than the open).
- The live rule row uses the same entry signals, the same 5-day start grid, the same depth cap and the same 0.08% cost, so rows compare like with like.
- Trades/day is scheduled trades divided by tape days. Net $ is the sum of every scheduled trade at the tier's post-depth-cap size.
- Each tape is reported on its own; the best line setting is the one with the most contests passed across the four tiers (ties broken by net). Tape B is shorter (72.80 days, 15 starts), so its pass rates are coarse.

## One sentence per tier: does any new setting beat the live rule?

- **$1,000 · 1 slot all-in**: NO — no new setting beats the live rule on either tape (Tape A: live 29.2%, best new 0.0% (-29.2 pp); Tape B: live 20.0%, best new 6.7% (-13.3 pp)).
- **$10,000 · 1 slot all-in**: NO — no new setting beats the live rule on either tape (Tape A: live 33.3%, best new 0.0% (-33.3 pp); Tape B: live 33.3%, best new 6.7% (-26.7 pp)).
- **$25,000 · 1 slot all-in**: NO — no new setting beats the live rule on either tape (Tape A: live 34.7%, best new 0.0% (-34.7 pp); Tape B: live 20.0%, best new 6.7% (-13.3 pp)).
- **$100,000 · 1 slot all-in**: NO — no new setting beats the live rule on either tape (Tape A: live 15.3%, best new 0.0% (-15.3 pp); Tape B: live 0.0%, best new 0.0% (+0.0 pp)).

Files: `contest_line_giveback_2026_12_24.py`, `contest_line_giveback_2026_12_24.json`, `CONTEST_LINE_GIVEBACK_2026_12_24.md`.
