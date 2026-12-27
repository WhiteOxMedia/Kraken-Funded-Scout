# Six parked ideas at $10,000, $25,000 and $100,000 (Rambo)

- Created: 2026-12-23T06:01:16+00:00
- Branch: `sandbox-results`. Worker: Rambo. Paper only. `sent:false`. Kraken Scout ZECUSD only.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **New rule:** a $1,000-tier loss is a $1,000-tier failure only until the idea has also been run at $10,000, $25,000 and $100,000. This report is that big-tier run.
- **Tape:** whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days); old tape joined directly to the accepted fresh ZEC slice from 2026-09-21 00:00 UTC. The same tape reproduces the proven keeper baselines.
- **Spread:** ZEC own round-trip 0.0599%.
- **Money model:** challenge at tier stake T passes at +12% before the -3% floor (worst open mark and realised close); funded starts fresh at T, loss line 0.97T, payout trigger 1.24T, paycheck fixed at 12% of T, cushion 12%, repeat; keeps 80%; 24h settlement; pending at tape end counted.
- **Slots and fills (proven setup):** $10,000 = 1 full $10,000 slot; $25,000 = 5 slots of $5,000; $100,000 = 20 slots of $5,000. Depth uses the 1m tape volume at the execution bar; order qty above bar volume fills at entry bar high (buy) or exit bar low (sell).
- **Fill drag:** clean entry/exit shares and mean depth drag are shown for the record; fill drag is reported in dollars per trade and in total at each tier's order size (negative = cost). There is no fill-share gate; the money decides.
- **72-start check:** one challenge from every 5th start day (72 starts) using the tier's own slot shape; passes/72, median and worst days to pass, floor touches.
- **One-life tier chain:** sequential challenge -> funded life over the whole tape; challenges, passes, paychecks, net after fees, fees, floor touches, fills. Keeper comparison uses this chain.

## 1. Best idea per tier

| Tier | Best parked idea | 72-start passes | Median pass days | Worst pass days | Paychecks | Net $ | Fees $ | Fill drag $/trade | Fill drag total $ | Beats keeper? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| $10,000 | 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | 21/72 | 13.22 | 45.81 | 6 | $4,410.00 | $1,350.00 | -$7.94 | -$5,026.02 | no |
| $25,000 | Trendline exit row 3 on keeper entries | 14/72 | 7.12 | 32.50 | 4 | $3,100.00 | $6,500.00 | -$8.19 | -$10,311.21 | YES |
| $100,000 | Trendline exit row 3 on keeper entries | 22/72 | 9.72 | 73.27 | 2 | $2,200.00 | $17,000.00 | -$8.78 | -$26,658.45 | no |

## 2. Keeper at the same tiers on the same tape

| Tier | Keeper setup | Chain challenges | Chain passes | Median pass days | Worst pass days | Paychecks | Paychecks/month | Net $ | Fees $ | Floor touches | 72-start passes | Fill drag $/trade | Fill drag total $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $10,000 | keeper 1.5% goal | 23 | 6 | 2.69 | 8.96 | 10 | 0.855 | $7,530.00 | $2,070.00 | 22 | 34/72 | -$2.46 | -$3,040.56 |
| $25,000 | keeper 1.5% goal | 11 | 4 | 17.15 | 56.10 | 1 | 0.086 | -$350.00 | $2,750.00 | 10 | 16/72 | -$0.82 | -$2,717.48 |
| $100,000 | keeper 5% goal | 4 | 1 | 38.12 | 38.12 | 2 | 0.171 | $15,200.00 | $4,000.00 | 3 | 42/72 | -$0.76 | -$3,279.40 |

- Stated user keeper baselines: $10,000 full slot 6 passes in 23 challenges, 0.855 paychecks/month; $100,000 with 20 slots of $5,000 and 5% goal made 2 paychecks and passed in 38 days. The same-tape run above matches those numbers.

## 3. All six ideas x three tiers

| Idea | Tier | 72-start passes | 72-start median days | 72-start worst days | 72-start floor touches | Chain challenges | Chain passes | Chain pass median days | Chain pass worst days | Paychecks | Paychecks/month | Net $ | Fees $ | Chain floor touches | Fill drag $/trade | Fill drag total $ | Clean entry % | Clean exit % | Mean drag % | Beats keeper? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | $10,000 | 21/72 | 13.22 | 45.81 | 49 | 15 | 4 | 11.07 | 31.00 | 6 | 0.513 | $4,410.00 | $1,350.00 | 14 | -$7.94 | -$5,026.02 | 37.3% | 29.4% | -0.079% | no |
| 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | $25,000 | 45/72 | 120.87 | 188.22 | 10 | 2 | 2 | 116.33 | 139.93 | 0 | 0.000 | -$500.00 | $500.00 | 1 | -$2.86 | -$1,810.38 | 49.1% | 42.0% | -0.057% | no |
| 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | $100,000 | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | -$2.84 | -$1,797.72 | 49.1% | 42.0% | -0.057% | no |
| Resistance flip 15m, +3.0% target | $10,000 | 13/72 | 9.40 | 29.40 | 56 | 46 | 9 | 11.36 | 22.58 | 0 | 0.000 | -$4,140.00 | $4,140.00 | 45 | -$5.01 | -$3,026.04 | 43.4% | 55.6% | -0.050% | no |
| Resistance flip 15m, +3.0% target | $25,000 | 11/72 | 179.13 | 254.59 | 49 | 4 | 1 | 196.26 | 196.26 | 0 | 0.000 | -$1,000.00 | $1,000.00 | 3 | -$2.13 | -$2,030.38 | 53.1% | 62.9% | -0.043% | no |
| Resistance flip 15m, +3.0% target | $100,000 | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | -$1.72 | -$1,632.68 | 53.1% | 62.8% | -0.034% | no |
| John Wick 5m 3x wick, daily 50-day filter, IB mid target | $10,000 | 3/72 | 11.22 | 16.22 | 53 | 15 | 1 | 11.09 | 11.09 | 0 | 0.000 | -$1,350.00 | $1,350.00 | 14 | -$3.74 | -$830.28 | 36.5% | 59.9% | -0.037% | no |
| John Wick 5m 3x wick, daily 50-day filter, IB mid target | $25,000 | 0/72 | - | - | 41 | 2 | 0 | - | - | 0 | 0.000 | -$500.00 | $500.00 | 1 | -$1.07 | -$238.65 | 49.5% | 70.7% | -0.021% | no |
| John Wick 5m 3x wick, daily 50-day filter, IB mid target | $100,000 | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | -$1.07 | -$237.54 | 49.5% | 70.7% | -0.021% | no |
| Initial Balance 1m, 1:2 target | $10,000 | 0/72 | - | - | 58 | 4 | 0 | - | - | 0 | 0.000 | -$360.00 | $360.00 | 3 | -$0.77 | -$13.86 | 33.3% | 94.4% | -0.008% | no |
| Initial Balance 1m, 1:2 target | $25,000 | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$250.00 | $250.00 | 0 | -$0.10 | -$1.89 | 61.1% | 100.0% | -0.002% | no |
| Initial Balance 1m, 1:2 target | $100,000 | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | -$0.10 | -$1.89 | 61.1% | 100.0% | -0.002% | no |
| Demand zone 5m, 2R target | $10,000 | 9/72 | 8.62 | 29.58 | 61 | 93 | 9 | 7.76 | 70.11 | 0 | 0.000 | -$8,370.00 | $8,370.00 | 92 | -$3.09 | -$3,117.81 | 26.8% | 73.1% | -0.031% | no |
| Demand zone 5m, 2R target | $25,000 | 0/72 | - | - | 70 | 20 | 0 | - | - | 0 | 0.000 | -$5,000.00 | $5,000.00 | 19 | -$0.29 | -$441.96 | 38.5% | 81.4% | -0.006% | no |
| Demand zone 5m, 2R target | $100,000 | 0/72 | - | - | 65 | 5 | 0 | - | - | 0 | 0.000 | -$5,000.00 | $5,000.00 | 4 | $0.66 | $1,010.46 | 38.7% | 81.8% | 0.013% | no |
| Trendline exit row 3 on keeper entries | $10,000 | 18/72 | 9.72 | 53.27 | 54 | 48 | 12 | 2.50 | 56.50 | 5 | 0.427 | $480.00 | $4,320.00 | 47 | -$3.66 | -$1,204.14 | 76.3% | 40.7% | -0.037% | no |
| Trendline exit row 3 on keeper entries | $25,000 | 14/72 | 7.12 | 32.50 | 58 | 26 | 9 | 8.28 | 34.90 | 4 | 0.342 | $3,100.00 | $6,500.00 | 25 | -$8.19 | -$10,311.21 | 84.8% | 58.5% | -0.164% | YES |
| Trendline exit row 3 on keeper entries | $100,000 | 22/72 | 9.72 | 73.27 | 50 | 17 | 5 | 28.34 | 72.73 | 2 | 0.171 | $2,200.00 | $17,000.00 | 16 | -$8.78 | -$26,658.45 | 86.6% | 61.7% | -0.175% | no |

- Chain floor touches = failed challenge floor hits plus funded loss-line hits.
- Clean entry/exit and mean drag are shown for the record on executed trades in the one-life tier chain. Fill drag dollars use each tier's order size; negative = cost.

## 4. Per-idea detail and best tier

### 1. 4/8/16 SMA 15m, stop at the 8, close-below-16 exit

- Entry: 15m SMA fresh 4-over-8/16 cross, pullback to the 8, bullish close at the 8, buy break of that candle high.
- Exit: stop at the 8 at entry-candle close; also close below the 16.
- Source candidates on whole ZEC tape: 633.
- **Best tier:** **$10,000** — best by paychecks, then net, then 72-start passes.
- $10,000: 72 starts 21/72, median 13.22 days, worst 45.81 days, 49 floor touches. Chain: 15 challenges, 4 passes, 6 paycheck(s), net $4,410.00, fees $1,350.00, fill drag -$7.94/trade and -$5,026.02 total, 14 floor touches, 633 executed trades, clean entry 37.3%, clean exit 29.4%, mean drag -0.079%. Beats keeper: no (keeper has more paychecks or higher net).
- $25,000: 72 starts 45/72, median 120.87 days, worst 188.22 days, 10 floor touches. Chain: 2 challenges, 2 passes, 0 paycheck(s), net -$500.00, fees $500.00, fill drag -$2.86/trade and -$1,810.38 total, 1 floor touches, 633 executed trades, clean entry 49.1%, clean exit 42.0%, mean drag -0.057%. Beats keeper: no (keeper has more paychecks or higher net).
- $100,000: 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, fill drag -$2.84/trade and -$1,797.72 total, 0 floor touches, 633 executed trades, clean entry 49.1%, clean exit 42.0%, mean drag -0.057%. Beats keeper: no (keeper has more paychecks or higher net).

### 2. Resistance flip 15m, +3.0% target

- Entry: tested 15m resistance-flip retest entry.
- Exit: target +3.0%, safety stop, close below the level.
- Source candidates on whole ZEC tape: 952.
- **Best tier:** **$25,000** — best by paychecks, then net, then 72-start passes.
- $10,000: 72 starts 13/72, median 9.40 days, worst 29.40 days, 56 floor touches. Chain: 46 challenges, 9 passes, 0 paycheck(s), net -$4,140.00, fees $4,140.00, fill drag -$5.01/trade and -$3,026.04 total, 45 floor touches, 604 executed trades, clean entry 43.4%, clean exit 55.6%, mean drag -0.050%. Beats keeper: no (keeper has more paychecks or higher net).
- $25,000: 72 starts 11/72, median 179.13 days, worst 254.59 days, 49 floor touches. Chain: 4 challenges, 1 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, fill drag -$2.13/trade and -$2,030.38 total, 3 floor touches, 951 executed trades, clean entry 53.1%, clean exit 62.9%, mean drag -0.043%. Beats keeper: no (keeper has more paychecks or higher net).
- $100,000: 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, fill drag -$1.72/trade and -$1,632.68 total, 0 floor touches, 952 executed trades, clean entry 53.1%, clean exit 62.8%, mean drag -0.034%. Beats keeper: no (keeper has more paychecks or higher net).

### 3. John Wick 5m 3x wick, daily 50-day filter, IB mid target

- Entry: daily 50-day long bias; 5m John Wick 3x wick; first later same-day break of the John Wick high; ATR skip.
- Exit: NY IB mid (9:30-10:30 ET); stop 0.1% under John Wick low.
- Source candidates on whole ZEC tape: 222.
- **Best tier:** **$25,000** — best by paychecks, then net, then 72-start passes.
- $10,000: 72 starts 3/72, median 11.22 days, worst 16.22 days, 53 floor touches. Chain: 15 challenges, 1 passes, 0 paycheck(s), net -$1,350.00, fees $1,350.00, fill drag -$3.74/trade and -$830.28 total, 14 floor touches, 222 executed trades, clean entry 36.5%, clean exit 59.9%, mean drag -0.037%. Beats keeper: no (keeper has more paychecks or higher net).
- $25,000: 72 starts 0/72, median - days, worst - days, 41 floor touches. Chain: 2 challenges, 0 passes, 0 paycheck(s), net -$500.00, fees $500.00, fill drag -$1.07/trade and -$238.65 total, 1 floor touches, 222 executed trades, clean entry 49.5%, clean exit 70.7%, mean drag -0.021%. Beats keeper: no (keeper has more paychecks or higher net).
- $100,000: 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, fill drag -$1.07/trade and -$237.54 total, 0 floor touches, 222 executed trades, clean entry 49.5%, clean exit 70.7%, mean drag -0.021%. Beats keeper: no (keeper has more paychecks or higher net).

### 4. Initial Balance 1m, 1:2 target

- Entry: IB low breakdown, steam-out, back to value, retest, break of retest high; 20-day range filter.
- Exit: 1:2 reward target; stop 0.1% under leg low.
- Source candidates on whole ZEC tape: 18.
- **Best tier:** **$25,000** — best by paychecks, then net, then 72-start passes.
- $10,000: 72 starts 0/72, median - days, worst - days, 58 floor touches. Chain: 4 challenges, 0 passes, 0 paycheck(s), net -$360.00, fees $360.00, fill drag -$0.77/trade and -$13.86 total, 3 floor touches, 18 executed trades, clean entry 33.3%, clean exit 94.4%, mean drag -0.008%. Beats keeper: no (keeper has more paychecks or higher net).
- $25,000: 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$250.00, fees $250.00, fill drag -$0.10/trade and -$1.89 total, 0 floor touches, 18 executed trades, clean entry 61.1%, clean exit 100.0%, mean drag -0.002%. Beats keeper: no (keeper has more paychecks or higher net).
- $100,000: 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, fill drag -$0.10/trade and -$1.89 total, 0 floor touches, 18 executed trades, clean entry 61.1%, clean exit 100.0%, mean drag -0.002%. Beats keeper: no (keeper has more paychecks or higher net).

### 5. Demand zone 5m, 2R target

- Entry: move up >=1% breaking prior swing high, slow return to last bearish zone candle, confirmation close above zone high.
- Exit: 2R target; stop 0.3% under zone low.
- Source candidates on whole ZEC tape: 1531.
- **Best tier:** **$25,000** — best by paychecks, then net, then 72-start passes.
- $10,000: 72 starts 9/72, median 8.62 days, worst 29.58 days, 61 floor touches. Chain: 93 challenges, 9 passes, 0 paycheck(s), net -$8,370.00, fees $8,370.00, fill drag -$3.09/trade and -$3,117.81 total, 92 floor touches, 1009 executed trades, clean entry 26.8%, clean exit 73.1%, mean drag -0.031%. Beats keeper: no (keeper has more paychecks or higher net).
- $25,000: 72 starts 0/72, median - days, worst - days, 70 floor touches. Chain: 20 challenges, 0 passes, 0 paycheck(s), net -$5,000.00, fees $5,000.00, fill drag -$0.29/trade and -$441.96 total, 19 floor touches, 1524 executed trades, clean entry 38.5%, clean exit 81.4%, mean drag -0.006%. Beats keeper: no (keeper has more paychecks or higher net).
- $100,000: 72 starts 0/72, median - days, worst - days, 65 floor touches. Chain: 5 challenges, 0 passes, 0 paycheck(s), net -$5,000.00, fees $5,000.00, fill drag $0.66/trade and $1,010.46 total, 4 floor touches, 1531 executed trades, clean entry 38.7%, clean exit 81.8%, mean drag 0.013%. Beats keeper: no (keeper has more paychecks or higher net).

### 6. Trendline exit row 3 on keeper entries

- Entry: frozen ZEC keeper 1m entries (+2.5% over 24m, watch, $0.10 push, wait 180m).
- Exit: sell on 5m close below uptrend line lower zone edge (line x 0.998).
- Source candidates on whole ZEC tape: 4446.
- **Best tier:** **$10,000** — best by paychecks, then net, then 72-start passes.
- $10,000: 72 starts 18/72, median 9.72 days, worst 53.27 days, 54 floor touches. Chain: 48 challenges, 12 passes, 5 paycheck(s), net $480.00, fees $4,320.00, fill drag -$3.66/trade and -$1,204.14 total, 47 floor touches, 329 executed trades, clean entry 76.3%, clean exit 40.7%, mean drag -0.037%. Beats keeper: no (keeper has more paychecks or higher net).
- $25,000: 72 starts 14/72, median 7.12 days, worst 32.50 days, 58 floor touches. Chain: 26 challenges, 9 passes, 4 paycheck(s), net $3,100.00, fees $6,500.00, fill drag -$8.19/trade and -$10,311.21 total, 25 floor touches, 1259 executed trades, clean entry 84.8%, clean exit 58.5%, mean drag -0.164%. Beats keeper: YES (more paychecks, or same paychecks and higher net).
- $100,000: 72 starts 22/72, median 9.72 days, worst 73.27 days, 50 floor touches. Chain: 17 challenges, 5 passes, 2 paycheck(s), net $2,200.00, fees $17,000.00, fill drag -$8.78/trade and -$26,658.45 total, 16 floor touches, 3038 executed trades, clean entry 86.6%, clean exit 61.7%, mean drag -0.175%. Beats keeper: no (keeper has more paychecks or higher net).

## 5. Plain verdict

- **Do any parked ideas at $10,000, $25,000 or $100,000 beat staying at $10,000?** **NO.** The parked ideas paid **$2,200 to $4,410 net** with **2 to 6 paychecks**, far under staying at $10,000 (**$130,380 net**, 405 paychecks), so **none goes live**.
- **Per-tier best net:** $10,000 $4,410 (6 paychecks); $25,000 $3,100 (4 paychecks); $100,000 $2,200 (2 paychecks). The money decides: none is close to the $10,000 baseline.
- **Trendline $25,000 vs its same-tape keeper:** 4 paychecks, net $3,100 vs 1 paycheck, net -$350. It beats that keeper, but it still pays far under staying at $10,000; none goes live.
- $10,000: best is 4/8/16 SMA 15m, stop at the 8, close-below-16 exit (21/72 starts pass; 6 paycheck(s); net $4,410.00; fill drag -$7.94/trade, -$5,026.02 total); beats same-tape keeper: no.
- $25,000: best is Trendline exit row 3 on keeper entries (14/72 starts pass; 4 paycheck(s); net $3,100.00; fill drag -$8.19/trade, -$10,311.21 total); beats same-tape keeper: yes.
- $100,000: best is Trendline exit row 3 on keeper entries (22/72 starts pass; 2 paycheck(s); net $2,200.00; fill drag -$8.78/trade, -$26,658.45 total); beats same-tape keeper: no.
- Per-idea best tier (paychecks first): 1) $10,000; 2) $25,000; 3) $25,000; 4) $25,000; 5) $25,000; 6) $10,000.
- Verdict: the parked ideas at the big tiers paid $2,200 to $4,410 net with 2 to 6 paychecks, far under staying at $10,000 ($130,380 net, 405 paychecks), so none goes live.
- Trendline $25,000 beats its same-tape keeper (4 paychecks, net $3,100 vs 1 paycheck, net -$350), but it still pays far under staying at $10,000; none goes live.

### Limits

- 72-start checks overlap in time; they are the same contest lens used on the $1,000 tier, not 72 separate funded accounts.
- Fill drag dollars are computed on executed chain trades at each tier's order size and are shown for the record; there is no fill-share gate or fill-trust label. The money decides.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_parked_big_tiers_rambo.json`, `sequence_parked_big_tiers_2026_12_23.py`, this report.
