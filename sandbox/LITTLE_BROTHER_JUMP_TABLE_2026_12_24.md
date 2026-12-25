# Little brother live rule, exit check, and weekly jump table (2026-12-24)

Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache, DB or push was changed.

## Rules tested

- **Bot live rule:** entry +2.50% close move over 24 minutes, long only; strongest mover; completed 15-minute BTC close above a rising 20-period EMA; one position; 90-minute same-coin duplicate-buy cooldown.
- **Bot live exit:** goal +2.60% (fee-first at current balance), stop -1.25%, hold 180 minutes, stop first on a same-minute tie.
- **New contest exit at the same goal:** goal +2.60%, stop -1.50%, hold 180 minutes (same stop and hold as the new contest exit, goal lifted to the live +2.60%).
- **Earlier reference row:** goal +1.50%, stop -1.25%, hold 180 minutes.
- **Cost:** 0.80% each side (1.60% round trip) on every buy and sell.
- **Sizing:** start $381.25. Each buy spends 35% of current cash, with a $50 minimum ticket; one position at a time.
- **Fills:** honest 1-minute bar engine. Stop fills at min(bar open, stop line), goal fills at max(bar open, goal line), stop wins a same-minute tie, hold exits at the close of minute t+180 (or last close at tape end).
- **Watch list:** no stored historical Scout watch list exists; all coins with dense 1-minute history are eligible. Confirm this with Anthony if the live watch-list filter must be replayed.

## Data

- Newest minute: **2026-12-24 20:35 UTC**.
- Sources (read-only): `race_bars_combined_2026_01_01_now.npz` (13 whole-year coins), `ohlcv_cache.db` ohlcv1m (newest bars), `sandbox_new_coins_2026_12_22.db` (missing minutes only).
- **Primary Tape B (newest 15 coins):** 2026-10-13 00:00 -> 2026-12-24 20:35 UTC, 104916 minutes (72.86 days): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, SUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, AIXBTUSD, HYPEUSD, ZECUSD.
- **Cross-check Tape A (whole year 13 coins):** 2026-01-01 00:00 -> 2026-12-24 20:35 UTC, 515316 minutes (357.86 days): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD.
- **Coins left out of the 54 contest coins:** 39. Table at the end.

## A. Exit check at the real +2.60% goal

### Primary: newest 15-coin tape

104916 minutes, 15 coins. BTC gate open 10.9% of minutes; 529 coin-minute signals before slot allocation.

| Exit | Trades | Win rate after cost | Mean per trade after cost | Net $ over tape | Worst single loss | Worst run of losses | End balance from $381.25 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bot live: goal +2.60%, stop -1.25%, hold 180m | 30 | 30.0% | -1.428% (-$1.78/trade) | -$53.39 | -$3.79 | 10 | $327.86 |
| New contest exit at +2.60% goal: stop -1.50%, hold 180m | 30 | 33.3% | -1.431% (-$1.78/trade) | -$53.51 | -$4.12 | 10 | $327.74 |
| Earlier reference: goal +1.50%, stop -1.25%, hold 180m | 32 | 3.1% | -1.345% (-$1.67/trade) | -$53.55 | -$3.79 | 18 | $327.70 |

- Outcome counts — Bot live: goal +2.60%, stop -1.25%, hold 180m: {'stop': 16, 'goal': 9, 'time': 5}; New contest exit at +2.60% goal: stop -1.50%, hold 180m: {'stop': 15, 'goal': 10, 'time': 5}; Earlier reference: goal +1.50%, stop -1.25%, hold 180m: {'goal': 17, 'stop': 14, 'time': 1}.

### Cross-check: whole-year 13-coin tape

515316 minutes, 13 coins. BTC gate open 4.6% of minutes; 1034 coin-minute signals before slot allocation.

| Exit | Trades | Win rate after cost | Mean per trade after cost | Net $ over tape | Worst single loss | Worst run of losses | End balance from $381.25 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bot live: goal +2.60%, stop -1.25%, hold 180m | 44 | 27.3% | -1.652% (-$1.96/trade) | -$86.07 | -$3.89 | 6 | $295.18 |
| New contest exit at +2.60% goal: stop -1.50%, hold 180m | 43 | 27.9% | -1.679% (-$1.99/trade) | -$85.60 | -$4.10 | 6 | $295.65 |
| Earlier reference: goal +1.50%, stop -1.25%, hold 180m | 50 | 0.0% | -1.363% (-$1.62/trade) | -$81.25 | -$3.90 | 50 | $300.00 |

- Outcome counts — Bot live: goal +2.60%, stop -1.25%, hold 180m: {'time': 6, 'stop': 27, 'goal': 11}; New contest exit at +2.60% goal: stop -1.50%, hold 180m: {'time': 8, 'stop': 24, 'goal': 11}; Earlier reference: goal +1.50%, stop -1.25%, hold 180m: {'goal': 26, 'stop': 21, 'time': 3}.

## B. Per-coin weekly jump table

- **Week:** Monday 00:00 UTC through Sunday 23:59 UTC. Partial first and last weeks are included.
- **Biggest 24-hour move:** largest rolling 24-hour close return (1440 minutes) seen inside that coin's week; the drop is the most negative 24-hour return.
- **Jump:** a jump of 10% or 20% is the first minute a coin's close is up at least 10% or 20% over its trailing **4 hours (240 minutes)**. A new jump needs the 4-hour move to fall below **half** the threshold first (below 5% for a 10% jump, below 10% for a 20% jump), so one run is not counted several times while it hovers around the line. This is the 'few hours' run in Anthony's idea.
- **After cost:** every forward return subtracts 0.80% each side (same formula as the bot: net = gross - 1.60% - 0.80% x gross).
- **Early climb entry:** first minute in the 4 hours before the jump threshold where the bot's +2.50%/24m trigger is true (BTC gate not applied here, so every jump event can match). **After-run entry:** the jump threshold minute itself.
- **Lookahead note:** the early-climb comparison is an event study on events already known to reach the jump threshold. It uses future information and is not a causal live signal by itself. C uses only prior-week hot flags with no lookahead.

### Weekly rows — primary newest 15-coin tape (165 coin-weeks)

| Coin | Week start UTC | Biggest 24h up | Biggest 24h down | Jumps >=10% | Hours >=10% (UTC) | Jumps >=20% | Hours >=20% (UTC) |
|---|---|---:|---:|---:|---|---:|---|
| ADAUSD | 2026-10-12 | +5.80% | -7.95% | 0 | - | 0 | - |
| ADAUSD | 2026-10-19 | +5.14% | -8.20% | 0 | - | 0 | - |
| ADAUSD | 2026-10-26 | +6.59% | -10.86% | 0 | - | 0 | - |
| ADAUSD | 2026-11-02 | +8.17% | -10.41% | 0 | - | 0 | - |
| ADAUSD | 2026-11-09 | +7.83% | -14.77% | 0 | - | 0 | - |
| ADAUSD | 2026-11-16 | +6.60% | -10.36% | 0 | - | 0 | - |
| ADAUSD | 2026-11-23 | +9.72% | -7.94% | 0 | - | 0 | - |
| ADAUSD | 2026-11-30 | +12.76% | -21.21% | 0 | - | 0 | - |
| ADAUSD | 2026-12-07 | +8.06% | -5.95% | 0 | - | 0 | - |
| ADAUSD | 2026-12-14 | +11.79% | -7.32% | 0 | - | 0 | - |
| ADAUSD | 2026-12-21 | +7.80% | -7.48% | 0 | - | 0 | - |
| AIXBTUSD | 2026-10-12 | +6.68% | -9.65% | 0 | - | 0 | - |
| AIXBTUSD | 2026-10-19 | +8.15% | -7.57% | 0 | - | 0 | - |
| AIXBTUSD | 2026-10-26 | +11.13% | -17.26% | 0 | - | 0 | - |
| AIXBTUSD | 2026-11-02 | +7.93% | -13.13% | 0 | - | 0 | - |
| AIXBTUSD | 2026-11-09 | +8.47% | -15.79% | 0 | - | 0 | - |
| AIXBTUSD | 2026-11-16 | +17.56% | -12.78% | 3 | 13, 19, 21 | 0 | - |
| AIXBTUSD | 2026-11-23 | +19.76% | -6.75% | 1 | 0 | 1 | 0 |
| AIXBTUSD | 2026-11-30 | +18.27% | -24.11% | 1 | 16 | 0 | - |
| AIXBTUSD | 2026-12-07 | +5.96% | -6.33% | 0 | - | 0 | - |
| AIXBTUSD | 2026-12-14 | +14.09% | -5.69% | 0 | - | 0 | - |
| AIXBTUSD | 2026-12-21 | +13.54% | -9.49% | 0 | - | 0 | - |
| AVAXUSD | 2026-10-12 | +9.92% | -8.38% | 0 | - | 0 | - |
| AVAXUSD | 2026-10-19 | +4.27% | -9.01% | 0 | - | 0 | - |
| AVAXUSD | 2026-10-26 | +6.93% | -10.76% | 0 | - | 0 | - |
| AVAXUSD | 2026-11-02 | +6.29% | -9.12% | 0 | - | 0 | - |
| AVAXUSD | 2026-11-09 | +10.63% | -17.33% | 1 | 13 | 0 | - |
| AVAXUSD | 2026-11-16 | +7.01% | -12.49% | 0 | - | 0 | - |
| AVAXUSD | 2026-11-23 | +8.44% | -8.68% | 0 | - | 0 | - |
| AVAXUSD | 2026-11-30 | +12.89% | -20.21% | 0 | - | 0 | - |
| AVAXUSD | 2026-12-07 | +7.65% | -5.00% | 0 | - | 0 | - |
| AVAXUSD | 2026-12-14 | +11.04% | -6.15% | 0 | - | 0 | - |
| AVAXUSD | 2026-12-21 | +8.71% | -6.06% | 0 | - | 0 | - |
| BTCUSD | 2026-10-12 | +2.91% | -3.69% | 0 | - | 0 | - |
| BTCUSD | 2026-10-19 | +3.04% | -4.39% | 0 | - | 0 | - |
| BTCUSD | 2026-10-26 | +2.54% | -5.77% | 0 | - | 0 | - |
| BTCUSD | 2026-11-02 | +6.37% | -6.63% | 0 | - | 0 | - |
| BTCUSD | 2026-11-09 | +3.24% | -9.17% | 0 | - | 0 | - |
| BTCUSD | 2026-11-16 | +6.98% | -10.52% | 0 | - | 0 | - |
| BTCUSD | 2026-11-23 | +6.35% | -6.33% | 0 | - | 0 | - |
| BTCUSD | 2026-11-30 | +13.74% | -20.88% | 0 | - | 0 | - |
| BTCUSD | 2026-12-07 | +11.36% | -7.14% | 0 | - | 0 | - |
| BTCUSD | 2026-12-14 | +9.06% | -8.14% | 0 | - | 0 | - |
| BTCUSD | 2026-12-21 | +9.53% | -5.02% | 0 | - | 0 | - |
| ETHUSD | 2026-10-12 | +5.64% | -7.31% | 0 | - | 0 | - |
| ETHUSD | 2026-10-19 | +4.14% | -6.07% | 0 | - | 0 | - |
| ETHUSD | 2026-10-26 | +3.17% | -6.88% | 0 | - | 0 | - |
| ETHUSD | 2026-11-02 | +9.01% | -8.96% | 0 | - | 0 | - |
| ETHUSD | 2026-11-09 | +5.74% | -11.26% | 0 | - | 0 | - |
| ETHUSD | 2026-11-16 | +7.84% | -11.10% | 0 | - | 0 | - |
| ETHUSD | 2026-11-23 | +8.09% | -7.72% | 0 | - | 0 | - |
| ETHUSD | 2026-11-30 | +14.50% | -20.45% | 0 | - | 0 | - |
| ETHUSD | 2026-12-07 | +8.86% | -5.45% | 0 | - | 0 | - |
| ETHUSD | 2026-12-14 | +14.44% | -8.69% | 0 | - | 0 | - |
| ETHUSD | 2026-12-21 | +6.98% | -5.99% | 0 | - | 0 | - |
| HYPEUSD | 2026-10-12 | +4.57% | -5.35% | 0 | - | 0 | - |
| HYPEUSD | 2026-10-19 | +4.71% | -6.07% | 0 | - | 0 | - |
| HYPEUSD | 2026-10-26 | +21.08% | -7.17% | 1 | 11 | 0 | - |
| HYPEUSD | 2026-11-02 | +4.65% | -10.79% | 0 | - | 0 | - |
| HYPEUSD | 2026-11-09 | +12.00% | -16.83% | 0 | - | 0 | - |
| HYPEUSD | 2026-11-16 | +7.67% | -14.83% | 0 | - | 0 | - |
| HYPEUSD | 2026-11-23 | +11.31% | -10.41% | 0 | - | 0 | - |
| HYPEUSD | 2026-11-30 | +14.41% | -14.72% | 1 | 15 | 0 | - |
| HYPEUSD | 2026-12-07 | +10.58% | -9.73% | 0 | - | 0 | - |
| HYPEUSD | 2026-12-14 | +8.50% | -6.51% | 0 | - | 0 | - |
| HYPEUSD | 2026-12-21 | +7.42% | -5.53% | 0 | - | 0 | - |
| NEARUSD | 2026-10-12 | +17.22% | -10.59% | 1 | 15 | 0 | - |
| NEARUSD | 2026-10-19 | +12.96% | -11.79% | 0 | - | 0 | - |
| NEARUSD | 2026-10-26 | +10.89% | -16.76% | 0 | - | 0 | - |
| NEARUSD | 2026-11-02 | +10.83% | -12.12% | 0 | - | 0 | - |
| NEARUSD | 2026-11-09 | +10.20% | -17.56% | 0 | - | 0 | - |
| NEARUSD | 2026-11-16 | +12.18% | -15.60% | 0 | - | 0 | - |
| NEARUSD | 2026-11-23 | +12.86% | -11.59% | 1 | 20 | 0 | - |
| NEARUSD | 2026-11-30 | +18.92% | -23.99% | 1 | 14 | 0 | - |
| NEARUSD | 2026-12-07 | +8.58% | -9.78% | 0 | - | 0 | - |
| NEARUSD | 2026-12-14 | +11.42% | -11.59% | 0 | - | 0 | - |
| NEARUSD | 2026-12-21 | +8.63% | -9.78% | 1 | 21 | 0 | - |
| SOLUSD | 2026-10-12 | +5.18% | -6.15% | 0 | - | 0 | - |
| SOLUSD | 2026-10-19 | +4.22% | -5.45% | 0 | - | 0 | - |
| SOLUSD | 2026-10-26 | +3.88% | -9.22% | 0 | - | 0 | - |
| SOLUSD | 2026-11-02 | +7.10% | -7.76% | 0 | - | 0 | - |
| SOLUSD | 2026-11-09 | +5.66% | -12.73% | 0 | - | 0 | - |
| SOLUSD | 2026-11-16 | +6.51% | -10.49% | 0 | - | 0 | - |
| SOLUSD | 2026-11-23 | +11.60% | -10.51% | 0 | - | 0 | - |
| SOLUSD | 2026-11-30 | +16.38% | -21.23% | 0 | - | 0 | - |
| SOLUSD | 2026-12-07 | +8.27% | -7.40% | 0 | - | 0 | - |
| SOLUSD | 2026-12-14 | +10.33% | -6.05% | 0 | - | 0 | - |
| SOLUSD | 2026-12-21 | +7.76% | -6.21% | 0 | - | 0 | - |
| SUIUSD | 2026-10-12 | +8.72% | -8.64% | 0 | - | 0 | - |
| SUIUSD | 2026-10-19 | +5.56% | -7.72% | 0 | - | 0 | - |
| SUIUSD | 2026-10-26 | +9.17% | -11.79% | 0 | - | 0 | - |
| SUIUSD | 2026-11-02 | +8.31% | -11.19% | 0 | - | 0 | - |
| SUIUSD | 2026-11-09 | +8.52% | -14.41% | 0 | - | 0 | - |
| SUIUSD | 2026-11-16 | +7.67% | -15.37% | 0 | - | 0 | - |
| SUIUSD | 2026-11-23 | +11.57% | -11.75% | 0 | - | 0 | - |
| SUIUSD | 2026-11-30 | +15.06% | -20.80% | 0 | - | 0 | - |
| SUIUSD | 2026-12-07 | +6.92% | -6.62% | 0 | - | 0 | - |
| SUIUSD | 2026-12-14 | +12.96% | -8.30% | 0 | - | 0 | - |
| SUIUSD | 2026-12-21 | +6.57% | -6.78% | 0 | - | 0 | - |
| SUSD | 2026-10-12 | +42.33% | -23.47% | 3 | 4, 12, 19 | 2 | 4, 13 |
| SUSD | 2026-10-19 | +18.07% | -10.37% | 0 | - | 0 | - |
| SUSD | 2026-10-26 | +5.90% | -15.58% | 0 | - | 0 | - |
| SUSD | 2026-11-02 | +10.57% | -11.88% | 0 | - | 0 | - |
| SUSD | 2026-11-09 | +10.63% | -14.81% | 0 | - | 0 | - |
| SUSD | 2026-11-16 | +8.43% | -13.75% | 0 | - | 0 | - |
| SUSD | 2026-11-23 | +12.45% | -8.87% | 0 | - | 0 | - |
| SUSD | 2026-11-30 | +22.16% | -26.44% | 1 | 23 | 0 | - |
| SUSD | 2026-12-07 | +9.92% | -6.15% | 0 | - | 0 | - |
| SUSD | 2026-12-14 | +14.58% | -12.96% | 1 | 17 | 1 | 19 |
| SUSD | 2026-12-21 | +8.99% | -6.46% | 0 | - | 0 | - |
| TAOUSD | 2026-10-12 | +12.11% | -8.30% | 0 | - | 0 | - |
| TAOUSD | 2026-10-19 | +4.72% | -8.95% | 0 | - | 0 | - |
| TAOUSD | 2026-10-26 | +7.31% | -13.14% | 0 | - | 0 | - |
| TAOUSD | 2026-11-02 | +8.30% | -9.44% | 0 | - | 0 | - |
| TAOUSD | 2026-11-09 | +9.11% | -17.13% | 0 | - | 0 | - |
| TAOUSD | 2026-11-16 | +11.11% | -11.36% | 0 | - | 0 | - |
| TAOUSD | 2026-11-23 | +7.74% | -9.98% | 0 | - | 0 | - |
| TAOUSD | 2026-11-30 | +15.80% | -24.66% | 0 | - | 0 | - |
| TAOUSD | 2026-12-07 | +8.46% | -8.32% | 0 | - | 0 | - |
| TAOUSD | 2026-12-14 | +16.17% | -9.84% | 0 | - | 0 | - |
| TAOUSD | 2026-12-21 | +8.01% | -6.86% | 0 | - | 0 | - |
| TRXUSD | 2026-10-12 | +2.22% | -1.46% | 0 | - | 0 | - |
| TRXUSD | 2026-10-19 | +0.78% | -1.66% | 0 | - | 0 | - |
| TRXUSD | 2026-10-26 | +16.77% | -12.93% | 1 | 21 | 0 | - |
| TRXUSD | 2026-11-02 | +3.81% | -1.44% | 0 | - | 0 | - |
| TRXUSD | 2026-11-09 | +0.99% | -2.26% | 0 | - | 0 | - |
| TRXUSD | 2026-11-16 | +2.11% | -3.56% | 0 | - | 0 | - |
| TRXUSD | 2026-11-23 | +2.50% | -2.23% | 0 | - | 0 | - |
| TRXUSD | 2026-11-30 | +3.75% | -10.01% | 0 | - | 0 | - |
| TRXUSD | 2026-12-07 | +3.69% | -1.32% | 0 | - | 0 | - |
| TRXUSD | 2026-12-14 | +2.17% | -1.37% | 0 | - | 0 | - |
| TRXUSD | 2026-12-21 | +2.77% | -1.92% | 0 | - | 0 | - |
| UNIUSD | 2026-10-12 | +11.96% | -9.68% | 1 | 16 | 0 | - |
| UNIUSD | 2026-10-19 | +7.08% | -9.50% | 0 | - | 0 | - |
| UNIUSD | 2026-10-26 | +14.45% | -13.87% | 0 | - | 0 | - |
| UNIUSD | 2026-11-02 | +10.72% | -13.37% | 0 | - | 0 | - |
| UNIUSD | 2026-11-09 | +10.58% | -19.13% | 0 | - | 0 | - |
| UNIUSD | 2026-11-16 | +9.53% | -13.80% | 0 | - | 0 | - |
| UNIUSD | 2026-11-23 | +12.65% | -10.58% | 1 | 14 | 0 | - |
| UNIUSD | 2026-11-30 | +15.58% | -23.82% | 0 | - | 0 | - |
| UNIUSD | 2026-12-07 | +8.40% | -7.67% | 0 | - | 0 | - |
| UNIUSD | 2026-12-14 | +13.77% | -7.84% | 0 | - | 0 | - |
| UNIUSD | 2026-12-21 | +7.69% | -6.93% | 0 | - | 0 | - |
| XRPUSD | 2026-10-12 | +4.43% | -5.97% | 0 | - | 0 | - |
| XRPUSD | 2026-10-19 | +5.87% | -6.76% | 0 | - | 0 | - |
| XRPUSD | 2026-10-26 | +4.44% | -9.02% | 0 | - | 0 | - |
| XRPUSD | 2026-11-02 | +5.15% | -10.45% | 0 | - | 0 | - |
| XRPUSD | 2026-11-09 | +9.40% | -11.38% | 0 | - | 0 | - |
| XRPUSD | 2026-11-16 | +6.62% | -10.80% | 0 | - | 0 | - |
| XRPUSD | 2026-11-23 | +11.30% | -9.69% | 0 | - | 0 | - |
| XRPUSD | 2026-11-30 | +11.23% | -23.03% | 0 | - | 0 | - |
| XRPUSD | 2026-12-07 | +10.02% | -5.78% | 0 | - | 0 | - |
| XRPUSD | 2026-12-14 | +8.97% | -6.82% | 0 | - | 0 | - |
| XRPUSD | 2026-12-21 | +8.87% | -5.83% | 0 | - | 0 | - |
| ZECUSD | 2026-10-12 | +14.52% | -14.28% | 1 | 16 | 0 | - |
| ZECUSD | 2026-10-19 | +15.67% | -13.11% | 0 | - | 0 | - |
| ZECUSD | 2026-10-26 | +9.46% | -11.77% | 0 | - | 0 | - |
| ZECUSD | 2026-11-02 | +14.86% | -11.93% | 0 | - | 0 | - |
| ZECUSD | 2026-11-09 | +11.58% | -18.33% | 1 | 3 | 0 | - |
| ZECUSD | 2026-11-16 | +14.42% | -21.28% | 0 | - | 0 | - |
| ZECUSD | 2026-11-23 | +13.82% | -19.12% | 3 | 14, 18, 3 | 0 | - |
| ZECUSD | 2026-11-30 | +35.62% | -19.66% | 6 | 23, 14, 19, 22, 17, 20 | 1 | 14 |
| ZECUSD | 2026-12-07 | +9.82% | -14.55% | 0 | - | 0 | - |
| ZECUSD | 2026-12-14 | +12.50% | -15.55% | 0 | - | 0 | - |
| ZECUSD | 2026-12-21 | +35.40% | -13.22% | 1 | 20 | 1 | 20 |

### Jump summary by coin — Primary newest 15-coin tape

| Coin | Weeks | Biggest 24h up | Biggest 24h down | Total jumps >=10% | Total jumps >=20% | Hottest UTC hours (>=10%) |
|---|---:|---:|---:|---:|---:|---|
| BTCUSD | 11 | +13.74% | -20.88% | 0 | 0 | - |
| ETHUSD | 11 | +14.50% | -20.45% | 0 | 0 | - |
| AVAXUSD | 11 | +12.89% | -20.21% | 1 | 0 | 13:00 (1) |
| ADAUSD | 11 | +12.76% | -21.21% | 0 | 0 | - |
| NEARUSD | 11 | +18.92% | -23.99% | 4 | 0 | 15:00 (1), 20:00 (1), 14:00 (1), 21:00 (1) |
| SOLUSD | 11 | +16.38% | -21.23% | 0 | 0 | - |
| SUSD | 11 | +42.33% | -26.44% | 5 | 3 | 4:00 (1), 12:00 (1), 19:00 (1), 23:00 (1), 17:00 (1) |
| UNIUSD | 11 | +15.58% | -23.82% | 2 | 0 | 16:00 (1), 14:00 (1) |
| XRPUSD | 11 | +11.30% | -23.03% | 0 | 0 | - |
| SUIUSD | 11 | +15.06% | -20.80% | 0 | 0 | - |
| TAOUSD | 11 | +16.17% | -24.66% | 0 | 0 | - |
| TRXUSD | 11 | +16.77% | -12.93% | 1 | 0 | 21:00 (1) |
| AIXBTUSD | 11 | +19.76% | -24.11% | 5 | 1 | 13:00 (1), 19:00 (1), 21:00 (1), 0:00 (1), 16:00 (1) |
| HYPEUSD | 11 | +21.08% | -16.83% | 2 | 0 | 11:00 (1), 15:00 (1) |
| ZECUSD | 11 | +35.62% | -21.28% | 12 | 2 | 3:00 (2), 14:00 (2), 20:00 (2), 16:00 (1), 18:00 (1) |

### Jump summary by coin — Whole-year 13-coin cross-check

| Coin | Weeks | Biggest 24h up | Biggest 24h down | Total jumps >=10% | Total jumps >=20% | Hottest UTC hours (>=10%) |
|---|---:|---:|---:|---:|---:|---|
| BTCUSD | 52 | +15.38% | -20.88% | 0 | 0 | - |
| ETHUSD | 52 | +20.93% | -20.45% | 1 | 0 | 21:00 (1) |
| AVAXUSD | 52 | +30.56% | -21.65% | 6 | 0 | 23:00 (1), 0:00 (1), 14:00 (1), 16:00 (1), 7:00 (1) |
| ADAUSD | 52 | +24.49% | -21.77% | 5 | 0 | 4:00 (2), 23:00 (1), 16:00 (1), 15:00 (1) |
| NEARUSD | 52 | +35.15% | -26.53% | 22 | 0 | 16:00 (4), 14:00 (4), 20:00 (3), 15:00 (3), 3:00 (2) |
| SOLUSD | 52 | +27.81% | -26.34% | 1 | 0 | 4:00 (1) |
| UNIUSD | 52 | +38.72% | -24.27% | 13 | 1 | 14:00 (2), 16:00 (2), 15:00 (1), 0:00 (1), 12:00 (1) |
| XRPUSD | 52 | +30.83% | -25.79% | 5 | 0 | 4:00 (2), 1:00 (1), 15:00 (1), 16:00 (1) |
| SUIUSD | 52 | +32.46% | -26.37% | 8 | 1 | 4:00 (2), 16:00 (2), 20:00 (1), 23:00 (1), 11:00 (1) |
| TAOUSD | 52 | +32.69% | -24.66% | 11 | 0 | 17:00 (2), 22:00 (2), 8:00 (2), 5:00 (2), 4:00 (1) |
| TRXUSD | 52 | +16.77% | -12.93% | 1 | 0 | 21:00 (1) |
| HYPEUSD | 52 | +26.95% | -18.62% | 10 | 0 | 19:00 (2), 22:00 (1), 0:00 (1), 3:00 (1), 1:00 (1) |
| ZECUSD | 52 | +53.72% | -56.52% | 44 | 6 | 17:00 (5), 15:00 (4), 16:00 (4), 20:00 (4), 19:00 (3) |

### What happens after a jump is reached — Primary newest 15-coin tape

| Jump size | Events | Horizon | Up after cost | Mean after cost | Median after cost |
|---|---:|---|---:|---:|---:|
| >= 10% | 32 | 1h | 25.0% | -2.614% | -1.579% |
| >= 10% | 32 | 4h | 19.35% | -3.845% | -3.188% |
| >= 10% | 32 | 24h | 20.69% | -5.080% | -4.866% |
| >= 20% | 6 | 1h | 16.67% | -4.146% | -0.770% |
| >= 20% | 6 | 4h | 33.33% | -7.462% | -6.957% |
| >= 20% | 6 | 24h | 16.67% | -8.241% | -7.476% |

**Hours UTC where the next move beats cost (mean after cost > 0) and where it does not:**

- **10% jumps, 32 events:**
  - **Next 1h beats cost:** 11:00 n=1 mean +0.06% median +0.06% up 100%; 12:00 n=1 mean +7.67% median +7.67% up 100%; 15:00 n=2 mean +0.16% median +0.16% up 50%; 18:00 n=1 mean +0.14% median +0.14% up 100%; 20:00 n=3 mean +0.67% median -1.56% up 33%.
  - **Next 1h does not beat cost:** 0:00 n=1 mean -21.64% median -21.64% up 0%; 3:00 n=2 mean -2.23% median -2.23% up 0%; 4:00 n=1 mean -0.76% median -0.76% up 0%; 13:00 n=2 mean -7.34% median -7.34% up 0%; 14:00 n=4 mean -0.69% median -0.81% up 50%; 16:00 n=3 mean -1.09% median -1.60% up 33%; 17:00 n=2 mean -1.13% median -1.13% up 0%; 19:00 n=3 mean -8.02% median -5.91% up 0%; 21:00 n=3 mean -4.06% median -0.62% up 0%; 22:00 n=1 mean -2.09% median -2.09% up 0%; 23:00 n=2 mean -2.83% median -2.83% up 0%.
  - **Next 4h beats cost:** 11:00 n=1 mean +6.73% median +6.73% up 100%; 15:00 n=2 mean +0.88% median +0.88% up 50%; 20:00 n=3 mean +4.26% median +0.97% up 67%.
  - **Next 4h does not beat cost:** 0:00 n=1 mean -21.70% median -21.70% up 0%; 3:00 n=2 mean -4.01% median -4.01% up 0%; 4:00 n=1 mean -3.62% median -3.62% up 0%; 12:00 n=1 mean -11.17% median -11.17% up 0%; 13:00 n=2 mean -8.33% median -8.33% up 0%; 14:00 n=4 mean -3.66% median -5.44% up 25%; 16:00 n=2 mean -6.67% median -6.67% up 0%; 17:00 n=2 mean -2.01% median -2.01% up 0%; 18:00 n=1 mean -0.11% median -0.11% up 0%; 19:00 n=3 mean -7.00% median -7.41% up 33%; 21:00 n=3 mean -6.91% median -5.05% up 0%; 22:00 n=1 mean -3.29% median -3.29% up 0%; 23:00 n=2 mean -1.07% median -1.07% up 0%.
  - **Next 24h beats cost:** 11:00 n=1 mean +5.31% median +5.31% up 100%; 20:00 n=3 mean +1.29% median +0.50% up 67%; 23:00 n=2 mean +0.01% median +0.01% up 50%.
  - **Next 24h does not beat cost:** 0:00 n=1 mean -18.23% median -18.23% up 0%; 3:00 n=1 mean -4.87% median -4.87% up 0%; 4:00 n=1 mean -0.08% median -0.08% up 0%; 12:00 n=1 mean -13.75% median -13.75% up 0%; 13:00 n=2 mean -10.45% median -10.45% up 0%; 14:00 n=3 mean -3.27% median -3.08% up 33%; 15:00 n=2 mean -2.53% median -2.53% up 50%; 16:00 n=2 mean -8.30% median -8.30% up 0%; 17:00 n=2 mean -5.17% median -5.17% up 0%; 18:00 n=1 mean -6.34% median -6.34% up 0%; 19:00 n=3 mean -8.18% median -11.39% up 0%; 21:00 n=3 mean -7.86% median -9.86% up 0%; 22:00 n=1 mean -2.42% median -2.42% up 0%.
- **20% jumps, 6 events:**
  - **Next 1h beats cost:** 20:00 n=1 mean +4.73% median +4.73% up 100%.
  - **Next 1h does not beat cost:** 0:00 n=1 mean -21.64% median -21.64% up 0%; 4:00 n=1 mean -0.76% median -0.76% up 0%; 13:00 n=1 mean -0.01% median -0.01% up 0%; 14:00 n=1 mean -0.78% median -0.78% up 0%; 19:00 n=1 mean -6.42% median -6.42% up 0%.
  - **Next 4h beats cost:** 14:00 n=1 mean +4.35% median +4.35% up 100%; 20:00 n=1 mean +4.32% median +4.32% up 100%.
  - **Next 4h does not beat cost:** 0:00 n=1 mean -21.70% median -21.70% up 0%; 4:00 n=1 mean -3.62% median -3.62% up 0%; 13:00 n=1 mean -17.82% median -17.82% up 0%; 19:00 n=1 mean -10.29% median -10.29% up 0%.
  - **Next 24h beats cost:** 14:00 n=1 mean +3.82% median +3.82% up 100%.
  - **Next 24h does not beat cost:** 0:00 n=1 mean -18.23% median -18.23% up 0%; 4:00 n=1 mean -0.08% median -0.08% up 0%; 13:00 n=1 mean -19.99% median -19.99% up 0%; 19:00 n=1 mean -14.46% median -14.46% up 0%; 20:00 n=1 mean -0.49% median -0.49% up 0%.

### What happens after a jump is reached — Whole-year 13-coin cross-check

| Jump size | Events | Horizon | Up after cost | Mean after cost | Median after cost |
|---|---:|---|---:|---:|---:|
| >= 10% | 127 | 1h | 26.23% | -1.566% | -1.676% |
| >= 10% | 127 | 4h | 40.34% | -1.280% | -1.282% |
| >= 10% | 127 | 24h | 45.05% | -0.138% | -1.880% |
| >= 20% | 8 | 1h | 12.5% | -2.941% | -2.236% |
| >= 20% | 8 | 4h | 37.5% | -3.225% | -2.994% |
| >= 20% | 8 | 24h | 42.86% | -2.544% | -0.494% |

**Hours UTC where the next move beats cost (mean after cost > 0) and where it does not:**

- **10% jumps, 127 events:**
  - **Next 1h beats cost:** 12:00 n=1 mean +0.50% median +0.50% up 100%; 18:00 n=3 mean +0.47% median +0.14% up 67%; 20:00 n=7 mean +0.09% median -1.04% up 29%.
  - **Next 1h does not beat cost:** 0:00 n=3 mean -4.55% median -2.90% up 0%; 1:00 n=4 mean -2.71% median -3.31% up 0%; 3:00 n=6 mean -0.70% median -0.25% up 50%; 4:00 n=11 mean -0.14% median +0.59% up 73%; 5:00 n=2 mean -3.38% median -3.38% up 0%; 6:00 n=1 mean -1.66% median -1.66% up 0%; 7:00 n=3 mean -1.53% median -1.08% up 0%; 8:00 n=3 mean -2.03% median -2.11% up 33%; 9:00 n=3 mean -2.64% median -2.54% up 0%; 10:00 n=2 mean -6.97% median -6.97% up 0%; 11:00 n=4 mean -2.39% median -2.61% up 25%; 13:00 n=3 mean -1.35% median -2.02% up 33%; 14:00 n=10 mean -3.11% median -2.70% up 20%; 15:00 n=11 mean -0.72% median -1.48% up 27%; 16:00 n=16 mean -0.90% median -1.90% up 25%; 17:00 n=6 mean -2.85% median -2.13% up 17%; 19:00 n=7 mean -1.67% median -1.37% up 14%; 21:00 n=6 mean -1.12% median -1.51% up 17%; 22:00 n=6 mean -1.55% median -1.54% up 17%; 23:00 n=4 mean -2.65% median -2.50% up 0%.
  - **Next 4h beats cost:** 11:00 n=4 mean +1.17% median +1.21% up 50%; 12:00 n=1 mean +0.44% median +0.44% up 100%; 13:00 n=2 mean +0.52% median +0.52% up 50%; 17:00 n=6 mean +2.10% median +0.84% up 50%; 18:00 n=3 mean +1.19% median +0.92% up 67%; 20:00 n=8 mean +0.48% median -0.37% up 50%; 22:00 n=7 mean +2.40% median +1.62% up 86%.
  - **Next 4h does not beat cost:** 0:00 n=2 mean -3.42% median -3.42% up 0%; 1:00 n=4 mean -2.78% median -3.05% up 25%; 3:00 n=6 mean -0.90% median -0.74% up 50%; 4:00 n=12 mean -2.68% median -0.53% up 33%; 5:00 n=2 mean -7.56% median -7.56% up 0%; 6:00 n=1 mean -3.38% median -3.38% up 0%; 7:00 n=3 mean -1.01% median -0.23% up 33%; 8:00 n=3 mean -2.11% median -2.96% up 33%; 9:00 n=3 mean -1.49% median -1.28% up 33%; 10:00 n=2 mean -5.38% median -5.38% up 0%; 14:00 n=10 mean -4.78% median -4.25% up 30%; 15:00 n=10 mean -1.16% median -1.89% up 40%; 16:00 n=14 mean -1.46% median -3.22% up 29%; 19:00 n=8 mean -0.78% median +0.13% up 50%; 21:00 n=6 mean -1.27% median -1.56% up 50%; 23:00 n=2 mean -1.51% median -1.51% up 0%.
  - **Next 24h beats cost:** 0:00 n=3 mean +5.59% median +6.61% up 67%; 1:00 n=4 mean +1.62% median +3.56% up 50%; 4:00 n=10 mean +1.77% median +5.20% up 60%; 6:00 n=1 mean +5.28% median +5.28% up 100%; 7:00 n=2 mean +11.75% median +11.75% up 50%; 8:00 n=2 mean +1.86% median +1.86% up 50%; 10:00 n=2 mean +7.28% median +7.28% up 50%; 11:00 n=4 mean +4.60% median +4.38% up 75%; 12:00 n=1 mean +1.46% median +1.46% up 100%; 16:00 n=14 mean +1.74% median +1.07% up 57%; 20:00 n=8 mean +1.34% median +0.27% up 62%; 22:00 n=7 mean +1.15% median -0.63% up 43%.
  - **Next 24h does not beat cost:** 3:00 n=5 mean -0.93% median -2.70% up 40%; 5:00 n=2 mean -9.41% median -9.41% up 0%; 9:00 n=3 mean -2.53% median -3.74% up 33%; 13:00 n=2 mean -6.86% median -6.86% up 0%; 14:00 n=9 mean -4.50% median -3.08% up 44%; 15:00 n=8 mean -1.26% median -1.31% up 38%; 17:00 n=7 mean -0.57% median -1.96% up 43%; 18:00 n=2 mean -1.31% median -1.31% up 50%; 19:00 n=8 mean -3.23% median -4.40% up 25%; 21:00 n=4 mean -6.04% median -6.24% up 0%; 23:00 n=3 mean -4.75% median -3.84% up 0%.
- **20% jumps, 8 events:**
  - **Next 1h beats cost:** 20:00 n=1 mean +4.73% median +4.73% up 100%.
  - **Next 1h does not beat cost:** 11:00 n=1 mean -6.15% median -6.15% up 0%; 14:00 n=2 mean -6.89% median -6.89% up 0%; 18:00 n=1 mean -0.10% median -0.10% up 0%; 21:00 n=1 mean -3.69% median -3.69% up 0%; 22:00 n=1 mean -0.34% median -0.34% up 0%; 23:00 n=1 mean -4.20% median -4.20% up 0%.
  - **Next 4h beats cost:** 11:00 n=1 mean +1.20% median +1.20% up 100%; 20:00 n=1 mean +4.32% median +4.32% up 100%.
  - **Next 4h does not beat cost:** 14:00 n=2 mean -7.92% median -7.92% up 50%; 18:00 n=1 mean -4.88% median -4.88% up 0%; 21:00 n=1 mean -4.63% median -4.63% up 0%; 22:00 n=1 mean -3.29% median -3.29% up 0%; 23:00 n=1 mean -2.70% median -2.70% up 0%.
  - **Next 24h beats cost:** 11:00 n=1 mean +13.81% median +13.81% up 100%; 21:00 n=1 mean +4.36% median +4.36% up 100%.
  - **Next 24h does not beat cost:** 14:00 n=2 mean -9.67% median -9.67% up 50%; 18:00 n=1 mean -6.75% median -6.75% up 0%; 20:00 n=1 mean -0.49% median -0.49% up 0%; 22:00 n=1 mean -9.41% median -9.41% up 0%.

### Two entries on the same jump events — Primary newest 15-coin tape

- **>= 10% jumps:** 32 events; 30 have an early-climb +2.50%/24m entry.
  - After-run entry (jump minute): 1h: up 25.0%, mean -2.614%, median -1.579% (n=32); 4h: up 19.35%, mean -3.845%, median -3.188% (n=31); 24h: up 20.69%, mean -5.080%, median -4.866% (n=29).
  - Early-climb entry (only events with early entry): 1h: up 76.67%, mean +1.699%, median +1.908% (n=30); 4h: up 89.66%, mean +5.822%, median +5.588% (n=29); 24h: up 67.86%, mean +2.795%, median +2.429% (n=28).
  - Bot live exit (+2.60%/-1.25%/180m) on matched events: after-run n=30 win 36.67% mean -2.062% median -2.840%; early-climb n=30 win 63.33% mean -0.829% median +0.979%.
- **>= 20% jumps:** 6 events; 5 have an early-climb +2.50%/24m entry.
  - After-run entry (jump minute): 1h: up 16.67%, mean -4.146%, median -0.770% (n=6); 4h: up 33.33%, mean -7.462%, median -6.957% (n=6); 24h: up 16.67%, mean -8.241%, median -7.476% (n=6).
  - Early-climb entry (only events with early entry): 1h: up 100.0%, mean +5.915%, median +6.764% (n=5); 4h: up 100.0%, mean +15.453%, median +15.747% (n=5); 24h: up 80.0%, mean +7.759%, median +2.496% (n=5).
  - Bot live exit (+2.60%/-1.25%/180m) on matched events: after-run n=5 win 0.0% mean -2.965% median -2.840%; early-climb n=5 win 20.0% mean -2.143% median -2.840%.

### Two entries on the same jump events — Whole-year 13-coin cross-check

- **>= 10% jumps:** 127 events; 125 have an early-climb +2.50%/24m entry.
  - After-run entry (jump minute): 1h: up 26.23%, mean -1.566%, median -1.676% (n=122); 4h: up 40.34%, mean -1.280%, median -1.282% (n=119); 24h: up 45.05%, mean -0.138%, median -1.880% (n=111).
  - Early-climb entry (only events with early entry): 1h: up 65.83%, mean +1.097%, median +0.959% (n=120); 4h: up 86.32%, mean +4.309%, median +4.221% (n=117); 24h: up 71.17%, mean +5.798%, median +5.301% (n=111).
  - Bot live exit (+2.60%/-1.25%/180m) on matched events: after-run n=125 win 28.8% mean -1.736% median -2.840%; early-climb n=125 win 74.4% mean +0.037% median +0.979%.
- **>= 20% jumps:** 8 events; 8 have an early-climb +2.50%/24m entry.
  - After-run entry (jump minute): 1h: up 12.5%, mean -2.941%, median -2.236% (n=8); 4h: up 37.5%, mean -3.225%, median -2.994% (n=8); 24h: up 42.86%, mean -2.544%, median -0.494% (n=7).
  - Early-climb entry (only events with early entry): 1h: up 87.5%, mean +3.744%, median +4.079% (n=8); 4h: up 71.43%, mean +11.706%, median +14.751% (n=7); 24h: up 87.5%, mean +12.758%, median +13.542% (n=8).
  - Bot live exit (+2.60%/-1.25%/180m) on matched events: after-run n=8 win 0.0% mean -2.858% median -2.840%; early-climb n=8 win 62.5% mean -0.490% median +0.979%.

## C. Portfolio with the jump table

### Primary newest 15-coin tape

Full-tape bot live reference from section A: 30 trades, end $327.86. The table below trims the first partial week from both baseline and filtered rows so the prior-week flag is available for every week.
Evaluation window starts at 2026-10-19 00:00 UTC (first full Monday after tape start); hot sets use only the prior calendar week's jump table, so there is no lookahead. Same bot entry, exit, cost, ticket and one-position rule.

| Setting | Trades | Win rate after cost | Net $ | End balance | Worst day close (UTC) | Down days | Any day close below start? |
|---|---:|---:|---:|---:|---|---:|---|
| Baseline: bot live rule (all coins) | 17 | 23.5% | -$34.94 | $346.31 | 2026-10-20 -$8.63 (-2.29%) | 8 of 67 | yes |
| Hot: prior week had >=1 jump >=10% (4h) | 11 | 18.2% | -$24.75 | $356.50 | 2026-10-20 -$8.63 (-2.29%) | 5 of 67 | yes |
| Hot: prior week had >=1 jump >=20% (4h) | 0 | 0.0% | $0.00 | $381.25 | none | 0 of 67 | no |
| Hot: prior week biggest 24h move >=10% | 15 | 13.3% | -$37.30 | $343.95 | 2026-10-20 -$8.63 (-2.29%) | 8 of 67 | yes |
| Hot: prior week jump >=10% or 24h move >=10% | 15 | 13.3% | -$37.30 | $343.95 | 2026-10-20 -$8.63 (-2.29%) | 8 of 67 | yes |

### Whole-year 13-coin cross-check

Full-tape bot live reference from section A: 44 trades, end $295.18. The table below trims the first partial week from both baseline and filtered rows so the prior-week flag is available for every week.
Evaluation window starts at 2026-01-05 00:00 UTC (first full Monday after tape start); hot sets use only the prior calendar week's jump table, so there is no lookahead. Same bot entry, exit, cost, ticket and one-position rule.

| Setting | Trades | Win rate after cost | Net $ | End balance | Worst day close (UTC) | Down days | Any day close below start? |
|---|---:|---:|---:|---:|---|---:|---|
| Baseline: bot live rule (all coins) | 40 | 30.0% | -$75.68 | $305.57 | 2026-02-01 -$12.28 (-3.73%) | 14 of 354 | yes |
| Hot: prior week had >=1 jump >=10% (4h) | 13 | 46.1% | -$18.53 | $362.72 | 2026-02-02 -$8.17 (-2.19%) | 4 of 354 | yes |
| Hot: prior week had >=1 jump >=20% (4h) | 0 | 0.0% | $0.00 | $381.25 | none | 0 of 354 | no |
| Hot: prior week biggest 24h move >=10% | 26 | 30.8% | -$54.61 | $326.64 | 2026-02-02 -$17.57 (-5.08%) | 11 of 354 | yes |
| Hot: prior week jump >=10% or 24h move >=10% | 26 | 30.8% | -$54.61 | $326.64 | 2026-02-02 -$17.57 (-5.08%) | 11 of 354 | yes |

## D. Matrix wiring

No matrix fields were added. No jump-table portfolio setting paid: every variant with trades lost money, and the prior-week >=20% filter took zero trades (its hot weeks had no bot entry signals). Per instruction D is only done if a setting wins.

## Verdicts

- **A — does the new exit pay?** No: the new contest exit at the +2.60% goal does not pay after cost (mean -1.431% per trade, ending $327.74 from $381.25 vs $327.86 for the bot live exit and $327.70 for the +1.50% row); the live bot still loses too, so the goal is not the whole problem.

- **B — does the jump table pay?** No as a tradable weekly filter: the best hot-week variant with trades (Hot: prior week had >=1 jump >=10% (4h)) ends at $356.50 (net -$24.75) vs $346.31 (net -$34.94) for the unfiltered bot and still loses money; Hot: prior week had >=1 jump >=20% (4h) took zero trades. The after-run entry loses after cost at every 1/4/24h horizon on both tapes. The event study does show the early-climb entry positive after cost, but that selection already knows the coin reached the jump threshold (lookahead); the bot's live exit on those early entries was still negative on the newest tape and only +0.037% mean on the whole-year tape.

## What I need from Anthony

1. Confirm the jump definition: I used a +10% / +20% close gain over trailing **4 hours** as the 'few hours' jump, and the first minute the threshold is reached as the event. If you want another window (for example 1 hour, 6 hours or 24 hours), say the window.
2. Confirm whether the live watch-list filter should be replayed. There is no saved historical watch list, so every dense 1-minute coin is eligible in this test.
3. Confirm whether the hot flag should use the prior calendar week's jump count/size only, or a different rule (for example hottest hours or next-move positive only). I tested causal prior-week flags only.

## Coins left out

39 of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest (99% of minutes needed).

| Coin | Why left out |
|---|---|
| LINKUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 54361 bars since 2026-09-03 06:00 |
| BCHUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4614 bars since 2026-12-21 15:43; backfill 3726 bars 2026-08-13 00:01..2026-08-22 01:30 (sparse) |
| DOGEUSD | no 1m bars in the live cache; only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape |
| ARBUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 53712 bars since 2026-09-03 06:00 |
| AAVEUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4614 bars since 2026-12-21 15:43; backfill 3754 bars 2026-08-13 00:04..2026-08-21 02:33 (sparse) |
| BNBUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4614 bars since 2026-12-21 15:43; backfill 5473 bars 2026-08-13 00:00..2026-08-20 00:16 (sparse) |
| CRVUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 43169 bars since 2026-09-03 06:02 |
| DOTUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 56671 bars since 2026-09-03 06:00 |
| FILUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 40154 bars since 2026-09-03 06:03 |
| GRASSUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 27729 bars since 2026-09-03 06:17 |
| HBARUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 50069 bars since 2026-09-03 06:00 |
| INJUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4614 bars since 2026-12-21 15:44; backfill 122288 bars 2026-08-13 00:03..2026-12-24 16:50 (sparse) |
| KAITOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4614 bars since 2026-12-21 15:44; backfill 18779 bars 2026-08-13 00:00..2026-12-24 15:08 (sparse) |
| LDOUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 33112 bars since 2026-09-03 06:02 |
| LTCUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 59130 bars since 2026-09-03 06:00 |
| MOODENGUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 31677 bars since 2026-09-03 06:03 |
| PNUTUSD | live cache dense only 2.7 days (2026-12-22 04:12 -> newest); live cache 4598 bars since 2026-12-21 15:44; backfill 2977 bars 2026-08-13 00:27..2026-08-29 11:41 (sparse) |
| TRUMPUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4955 bars since 2026-12-21 10:03 |
| WLDUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 46885 bars since 2026-09-03 06:04 |
| ALGOUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 48189 bars since 2026-09-03 06:00 |
| APTUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 42999 bars since 2026-09-03 06:00 |
| ATOMUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 43299 bars since 2026-09-03 06:00 |
| ETCUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4954 bars since 2026-12-21 10:03 |
| JTOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4614 bars since 2026-12-21 15:44; backfill 64670 bars 2026-08-13 00:13..2026-12-24 17:35 (sparse) |
| JUPUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 42562 bars since 2026-09-03 06:00 |
| ONDOUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 52572 bars since 2026-09-03 06:00 |
| OPUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 39897 bars since 2026-09-03 06:02 |
| POLUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 41156 bars since 2026-09-03 06:00 |
| POPCATUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4614 bars since 2026-12-21 15:44; backfill 1997 bars 2026-08-13 00:04..2026-08-22 00:01 (sparse) |
| RENDERUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 44758 bars since 2026-09-03 06:06 |
| STXUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4614 bars since 2026-12-21 15:44; backfill 3684 bars 2026-08-13 00:00..2026-08-25 04:38 (sparse) |
| TIAUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 47994 bars since 2026-09-03 06:02 |
| WIFUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 43182 bars since 2026-09-03 06:06 |
| ASTERUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4614 bars since 2026-12-21 15:43; backfill 3355 bars 2026-08-13 00:05..2026-08-25 13:19 (sparse) |
| FARTCOINUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 44380 bars since 2026-09-03 06:00 |
| PENGUUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 49670 bars since 2026-09-03 06:00 |
| PUMPUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 48444 bars since 2026-09-03 06:00 |
| VIRTUALUSD | live cache dense only 3.2 days (2026-12-21 15:45 -> newest); live cache 4613 bars since 2026-12-21 15:45; backfill 1770 bars 2026-08-13 00:04..2026-08-21 07:47 (sparse) |
| XPLUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 42994 bars since 2026-09-03 06:00 |

Engine caveats: no stored historical watch list; flat-filled tape minutes are valid only where the source marks them; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the hold; an open trade at tape end is marked at last valid close; B early-climb entry applies only the +2.50%/24m trigger without the BTC gate, while C applies the full live bot rule.

