# Anthony's row 1 on three coin sets, with one daily floor guard on the best set (Rocky)

- Created: 2026-12-23T05:17:23+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; pass = target before any floor touch; full $1,000 slot; coin's own spread and own depth (entry excess at entry bar high, exit excess at exit bar low).
- A coin set is ONE shared book across the coins in the set (one $1,000 slot; not separate per-coin books). The keeper on the same set uses the same shared-book sequencing and coin order.
- Segments: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day. Daily 50-day bias and 20-day IB range for tune/test use whole-tape history; signals and trades run on the slice.

## Choices made before the run

- Row 1 entries and shared exit: Entries a keeper fast, b resistance flip, c John Wick, e Initial Balance exactly as tested; shared exit goal +1.5%, stop -1.0%, hold 180 one-minute bars; exits scan next 180 1m bars after entry bar; stop first on tie; timeout at close of last valid bar; full $1,000 slot; own spread/depth; one position, no swap.
- Coin set book and tie order: A coin set is one shared book across all coins in the set (one $1,000 slot shared; not separate per-coin books). Sort by entry minute, set coin order, setup priority a,b,c,e, push timestamp, signal number, signal minute; next entry at or after last exit minute (same-bar re-entry allowed as keeper path). Keeper on the same set uses the same shared-book sequencing and coin order.
- Set 1: ADAUSD + BTCUSD + UNIUSD: ADAUSD, BTCUSD, UNIUSD.
- Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD: ADAUSD, BTCUSD, UNIUSD, ZECUSD.
- Set 3: all 13 coins: ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD.
- Segments: Tune 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56d, 12 starts 0..55); test 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625d, 8 starts 0..35); whole year 2026-01-01 00:00 -> 2026-12-23 01:30 UTC (356.0625d, 72 starts 0..355). Starts every 5th day. Daily 50-day bias and 20-day IB range for tune/test from whole tape; signals/trades on slice.
- Best set pick: Best set picked on the tune half by passes, net, fewer floor touches, fewer trades (tie -> lower set number).
- Floor guard: On best set row 1 only: UTC calendar days. At each UTC day start, day-start balance = realised balance at 00:00 UTC before that day's exits. Track lowest day equity from realised closes and open worst marks (same check as floor). Once day equity <= day_start x 0.985 (1.5% under day start), stop opening new trades for the rest of that UTC day. An open trade runs to its shared exit. Guard resets next UTC day. Keeper unguarded.
- Simultaneous beat rule: Strictly more passes AND strictly fewer floor touches than keeper on the same set and segment.
- Wins are net after spread and depth > 0; losses are net <= 0. Passes are out of the start days on that segment. Median days cover passing starts only. Floor touches count starts that touch the floor.

## 1. Set 1: ADAUSD + BTCUSD + UNIUSD

| Segment | Book | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tune | Row 1 (a,b,c,e) | 396 | 45.2% | +0.90 | -0.85 | 0/12 | - | -$241.53 | $680.77 | 8 |
| Tune | Keeper on same set | 88 | 42.0% | +1.42 | -1.06 | 1/12 | 1.95 | -$15.94 | $946.05 | 10 |
| Test | Row 1 (a,b,c,e) | 193 | 44.6% | +1.08 | -0.89 | 3/8 | 10.53 | -$23.20 | $874.90 | 4 |
| Test | Keeper on same set | 58 | 44.8% | +1.35 | -1.01 | 0/8 | - | $27.17 | $983.30 | 4 |
| Whole year | Row 1 (a,b,c,e) | 2138 | 46.7% | +0.91 | -0.79 | 16/72 | 10.04 | $115.06 | $680.64 | 54 |
| Whole year | Keeper on same set | 443 | 43.1% | +1.40 | -1.07 | 3/72 | 10.16 | -$11.74 | $809.74 | 65 |

## 2. Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD

| Segment | Book | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tune | Row 1 (a,b,c,e) | 500 | 47.4% | +0.99 | -0.90 | 1/12 | 9.30 | -$35.42 | $890.74 | 10 |
| Tune | Keeper on same set | 161 | 44.7% | +1.44 | -1.06 | 2/12 | 15.60 | $91.90 | $946.19 | 9 |
| Test | Row 1 (a,b,c,e) | 397 | 47.1% | +1.27 | -0.98 | 3/8 | 2.59 | $312.98 | $778.08 | 5 |
| Test | Keeper on same set | 249 | 47.0% | +1.43 | -1.05 | 3/8 | 7.59 | $287.32 | $892.53 | 5 |
| Whole year | Row 1 (a,b,c,e) | 3196 | 46.4% | +1.10 | -0.88 | 18/72 | 4.99 | $1,115.07 | $636.46 | 54 |
| Whole year | Keeper on same set | 1366 | 45.8% | +1.43 | -1.06 | 21/72 | 9.86 | $1,090.66 | $753.82 | 51 |

## 3. Set 3: all 13 coins

| Segment | Book | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tune | Row 1 (a,b,c,e) | 680 | 44.4% | +1.06 | -0.87 | 1/12 | 8.09 | -$72.82 | $795.40 | 10 |
| Tune | Keeper on same set | 345 | 43.8% | +1.45 | -1.04 | 5/12 | 7.10 | $161.43 | $732.61 | 6 |
| Test | Row 1 (a,b,c,e) | 467 | 41.8% | +1.22 | -0.94 | 1/8 | 2.89 | -$183.14 | $687.55 | 7 |
| Test | Keeper on same set | 252 | 41.7% | +1.43 | -1.04 | 4/8 | 6.90 | -$32.58 | $839.19 | 4 |
| Whole year | Row 1 (a,b,c,e) | 4099 | 45.9% | +1.04 | -0.84 | 16/72 | 5.47 | $970.05 | $893.26 | 56 |
| Whole year | Keeper on same set | 2142 | 44.6% | +1.44 | -1.05 | 21/72 | 7.88 | $1,358.10 | $906.83 | 51 |

## 4. Best set and floor guard

- **Best set picked on the tune half:** Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD.

| Segment | Book | Trades | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Guard blocked days / skipped entries |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Tune | Row 1, no guard | 500 | 47.4% | +0.99 | -0.90 | 1/12 | 9.30 | -$35.42 | $890.74 | 10 | - |
| Tune | Row 1 + guard | 309 | 48.9% | +0.94 | -0.89 | 2/12 | 37.12 | $12.19 | $943.83 | 7 | 33 / 907 |
| Tune | Keeper on same set | 161 | 44.7% | +1.44 | -1.06 | 2/12 | 15.60 | $91.90 | $946.19 | 9 | - |
| Test | Row 1, no guard | 397 | 47.1% | +1.27 | -0.98 | 3/8 | 2.59 | $312.98 | $778.08 | 5 | - |
| Test | Row 1 + guard | 152 | 40.8% | +1.01 | -0.92 | 0/8 | - | -$199.31 | $792.13 | 7 | 24 / 1199 |
| Test | Keeper on same set | 249 | 47.0% | +1.43 | -1.05 | 3/8 | 7.59 | $287.32 | $892.53 | 5 | - |
| Whole year | Row 1, no guard | 3196 | 46.4% | +1.10 | -0.88 | 18/72 | 4.99 | $1,115.07 | $636.46 | 54 | - |
| Whole year | Row 1 + guard | 2259 | 47.2% | +1.06 | -0.87 | 13/72 | 5.46 | $931.56 | $649.87 | 57 | 169 / 3943 |
| Whole year | Keeper on same set | 1366 | 45.8% | +1.43 | -1.06 | 21/72 | 9.86 | $1,090.66 | $753.82 | 51 | - |

## 5. Verdict

- **Best set:** Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD wins the tune pick among sets 1-3 by passes, net, fewer floor touches, fewer trades.
- **Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD — Tune:** row 1 1/12 passes, -$35.42 net, 10 floor touches; row 1 + guard 2/12 passes, $12.19 net, 7 floor touches; keeper 2/12 passes, $91.90 net, 9 floor touches.
- **Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD — Test:** row 1 3/8 passes, $312.98 net, 5 floor touches; row 1 + guard 0/8 passes, -$199.31 net, 7 floor touches; keeper 3/8 passes, $287.32 net, 5 floor touches.
- **Set 2: ADAUSD + BTCUSD + UNIUSD + ZECUSD — Whole year:** row 1 18/72 passes, $1,115.07 net, 54 floor touches; row 1 + guard 13/72 passes, $931.56 net, 57 floor touches; keeper 21/72 passes, $1,090.66 net, 51 floor touches.
- **Guard effect on the best set:** tune passes 1 -> 2, floor touches 10 -> 7; test passes 3 -> 0, floor touches 5 -> 7; whole passes 18 -> 13, floor touches 54 -> 57.
- **Does the best set + guard beat the keeper on passes AND floor touches at the same time?** No, not on any segment (tune, test or whole year). Per segment: tune: no (passes 2 vs 2, floors 7 vs 9); test: no (passes 0 vs 3, floors 7 vs 5); whole: no (passes 13 vs 21, floors 57 vs 51).
- **Any coin set, row 1 with no guard, beats the keeper on both passes and floors:** tune: none; test: none; whole: set 1.
- **Guard floor effect vs keeper:** guard has fewer floor touches than keeper on tune=yes, test=no, whole=no.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Limits

- Coin set trades use the exact tested entry triggers from the earlier row 1 test; shared exit replaces each entry's own exit. Entry bar low is not used for stop/worst (same as keeper exit scan). Stops fill at the stop price, goals at the goal price; depth excess uses bar high on entry and bar low on exit.
- One shared $1,000 slot per coin set; a trade arriving while a position is open is skipped, no swap. Same-bar re-entry at the last exit minute is allowed, as in the tested keeper path. Coin order decides exact same-minute ties.
- Floor guard uses UTC calendar days and day-start realised balance; open worst marks and realised closes can trigger the guard; open trades still run to their shared exit. Guard applies to the best set's row 1 book only, not the keeper.
- Tune/test slices rebuild 1m/5m/15m bars from the slice only; daily 50-day bias and 20-day IB range use whole-tape history. Whole-year starts share overlapping days. Mean/median days only cover passing starts. The all-coin fresh tape is a local Kraken Trades rebuild (same method as accepted tapes).

## Files

- `sequence_2026_12_21/sequence_anthony_row1_sets_guard_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_row1_sets_guard_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_ROW1_SETS_GUARD_2026_12_23.md` — this report.
