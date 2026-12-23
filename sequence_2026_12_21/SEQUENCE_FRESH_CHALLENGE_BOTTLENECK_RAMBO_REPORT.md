# Fresh-tape challenge bottleneck: 13 coins, AVAX dip, basket and money model (Rambo)

- Created: 2026-12-23T02:15:39+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier was changed. Old tape was not run.
- Fresh tape: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), **93.0625 days**. Start days: **93 full start days** (Sep 21 00:00 through Dec 22 00:00); a 94th start on Dec 23 has only 1.5 hours of bars. Source: `C:\Users\Rambo\Poly+Kalshi\polymarket-kalshi-weather-bot\scout_queue\sequence_2026_12_21\fresh_tape_build\race_bars_gap_2026_09_20.npz`.
- Fast rule: +2.5% close move over 24 minutes, watch row at signal close, $0.10 push, wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot. No BTC gate.
- Challenge chain: fresh $1,000; pass at +12% ($1,120), fail at $970 (worst open mark and realised close); next trade restarts a fresh challenge. Pass rate is passes / (passes + floor fails); unfinished tail is shown separately. Net is full fresh-tape no-swap PnL at $1,000 slot before challenge fees. Floor touches = floor fails.
- Money model on basket uses withdraw only at the end (best in `3b13946`): $20 per challenge start; pass opens funded at pass balance; funded loss line 3% under funded start; gross W leaves funded balance, he keeps 80%, fee counted, 24h settlement tracked.

## 1. Fast rule alone on each of 13 coins (fresh tape)

| Coin | Challenges run | Passes | Fails | Unfinished | Pass rate | Median pass days | Net $ | Trades | Floor touches | Basket? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ADAUSD | 4 | 1 | 2 | 1 | 33.33% | 49.53 | $26.76 | 41 | 2 | YES (1 pass) |
| AVAXUSD | 5 | 1 | 3 | 1 | 25.00% | 24.12 | $62.80 | 35 | 3 | YES (1 pass) |
| BTCUSD | 1 | 0 | 0 | 1 | 0.00% | - | $14.94 | 31 | 0 | no |
| ETHUSD | 3 | 1 | 1 | 1 | 50.00% | 73.89 | $140.74 | 30 | 1 | YES (1 pass) |
| HYPEUSD | 5 | 2 | 2 | 1 | 50.00% | 36.82 | $213.76 | 94 | 2 | YES |
| NEARUSD | 9 | 3 | 5 | 1 | 37.50% | 12.07 | $248.64 | 265 | 5 | YES |
| SOLUSD | 2 | 0 | 1 | 1 | 0.00% | - | $-20.32 | 35 | 1 | no |
| SUIUSD | 7 | 3 | 3 | 1 | 50.00% | 12.16 | $292.54 | 86 | 3 | YES |
| TAOUSD | 5 | 1 | 4 | 0 | 20.00% | 65.88 | $-10.06 | 72 | 4 | no |
| TRXUSD | 3 | 0 | 2 | 1 | 0.00% | - | $-43.71 | 34 | 2 | no |
| UNIUSD | 7 | 2 | 4 | 1 | 33.33% | 10.40 | $147.43 | 133 | 4 | YES |
| XRPUSD | 2 | 0 | 1 | 1 | 0.00% | - | $-22.34 | 32 | 1 | no |
| ZECUSD | 27 | 9 | 17 | 1 | 34.62% | 2.42 | $689.96 | 376 | 17 | YES |

## 2. AVAX dip rule alone on fresh tape (goal +12%, cushion slot)

| Rule | Challenges run | Passes | Fails | Unfinished | Pass rate | Median pass days | Net $ | Trades | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AVAX dip goal 12% cushion | 4 | 0 | 3 | 1 | 0.00% | - | $-34.14 | 24 | 3 |

## 3. Best fresh basket (coins with >=1 pass and positive net) chained as one trader

- **Basket coins (8):** ADAUSD, AVAXUSD, ETHUSD, HYPEUSD, NEARUSD, SUIUSD, UNIUSD, ZECUSD.
- **Excluded coins:** BTCUSD (passes 0, net $14.94; no pass); SOLUSD (passes 0, net $-20.32; no pass, net <= 0); TAOUSD (passes 1, net $-10.06; net <= 0); TRXUSD (passes 0, net $-43.71; no pass, net <= 0); XRPUSD (passes 0, net $-22.34; no pass, net <= 0).
- Slot rule: one position, earliest push takes the slot; exact tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD, then funded13 order.

| Basket | Challenges run | Passes | Fails | Unfinished | Pass rate | Median pass days | Full net $ | Full trades | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fresh basket | 34 | 9 | 24 | 1 | 27.27% | 1.66 | $508.28 | 572 | 24 |

## 4. Money model on the basket (withdraw only at the end)

- **Withdraw only at the end** is used because it won best in `3b13946` (most kept money and longest funded life on the old tape).
- Challenges paid **12**, challenges passed **5** (pass rate 41.67%), funded accounts opened **5**.
- Funded accounts ended by loss line: 4; alive at tape end: 1. Funded days each: [0.21, 1.97, 3.17, 31.62, 21.94].
- Total withdrawn **$179.13**, total kept 80% **$143.30**, fees paid **$240.00**, net **$-96.70**.
- Paychecks: **1** = **0.327/month** on 93.06 days (target one/month = 3.06 paychecks; gap 2.06). Pending 24h withdrawal at tape end: 1 request(s), gross $179.13, kept $143.30.

## 5. Plain verdict: which passed on fresh data

- **Fast-rule coins that passed at least one challenge:** ADAUSD (1/4), AVAXUSD (1/5), ETHUSD (1/3), HYPEUSD (2/5), NEARUSD (3/9), SUIUSD (3/7), TAOUSD (1/5), UNIUSD (2/7), ZECUSD (9/27).
- **Fast-rule coins that passed no challenge:** BTCUSD, SOLUSD, TRXUSD, XRPUSD.
- **Coins whose pass rests on one challenge:** ADAUSD (1 pass, net $26.76), AVAXUSD (1 pass, net $62.80), ETHUSD (1 pass, net $140.74), TAOUSD (1 pass, net $-10.06).
- **AVAX dip rule:** passed **0** of 4 challenges on fresh data; this does not pass fresh data.
- **Basket:** 9 pass(es) in 34 challenges; full net $508.28. This rests on a very small fresh sample.

## 6. Biggest remaining gap (basket money model)

- Paychecks **1** vs target **3.06** for one a month; gap **2.06 paychecks**.
- **Pass rate:** challenge-only basket 27.27% (9 passes in 33 completed runs; 24 floor fails, 1 unfinished); money-chain basket 41.67% (5 passes in 12 challenges). Needed pass rate at current 12 challenges with one-payout-per-5-passes yield: **127.40%** (impossible because it is above 100%); scaling the challenge-only rate alone by 3.06x would need **83.39%**.
- **Funded life:** mean funded life 11.78 days. Needed multiple **3.06x**, or mean **36.03** days; extra funded days needed 121.23.
- **Number of attempts:** at current yield, need **37 challenges paid** vs 12 now (**3.08x**); faster challenge alone would need cutting 121.23 days from only 34.14 challenge days, so not possible alone.
- **Biggest gap:** **funded life**. With withdraw only at the end, one sequential life gives at most one payout on one tape; more attempts or a higher pass rate cannot create a second payout on the same tape. The money gap inside the one payout is funded life: 4 of 5 funded accounts hit the loss line, mean funded life 11.78 days; it would need to be 3.06x longer (mean 36.03 days). Challenge pass rate is also low (27.27% challenge-only basket, 41.67% in the money chain). (required multipliers: pass rate 3.06x, funded life 3.06x, number of attempts 3.08x).
- **Structural note:** With withdraw only at the end, a funded account pays only if it is still alive at tape end. One sequential life gives at most one payout on one tape, so paychecks/month is capped at 1/tape_days*30.4375 = 0.327 on this fresh tape. So on this one fresh tape, withdraw only at the end caps payouts at 1. More attempts cannot make more than one only-at-end payout on one tape; funded life is the binding practical gap for money.

## 7. Controls and limits

- Fresh tape only: 2026-09-21 00:00 to 2026-12-23 01:30 UTC, 93.0625 days; old tape not run.
- Fast rule: +2.5%/24m close move, push $0.10 wait 180m, goal +1.50%, stop -1.00%, hold 180m, full $1,000 slot.
- AVAX dip: 15m drop 2.5%, 0.625% turn up, spread 0.0348%, push $0.10 wait 90m, goal +12%, stop -2%, hold 90m, cushion slot full $1,000 above $990 else half $500.
- Challenge path and funded money model exactly as in `3b13946`: $20 fee each challenge start; pass +12% ($1,120), fail $970; funded starts at pass balance; funded loss line 3% under funded start; 80% kept; withdraw only at end; 24h settlement.
- Basket frozen from fresh step 1 qualifying rule: every fast coin with >=1 challenge pass and positive full net; one position, earliest push wins, tie order SUIUSD, ZECUSD, AVAXUSD, HYPEUSD, ETHUSD then funded13 order.
- No live rule, book, bot, console, Rainforest job, phone push or $10,000 tier touched.

Files: `sweep_out/sequence_fresh_challenge_bottleneck_rambo.json`, `sequence_fresh_challenge_bottleneck_2026_12_23.py`, this report.
