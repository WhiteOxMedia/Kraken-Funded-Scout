# Six parked ideas at $10,000, $25,000 and $100,000 (Rambo)

- Created: 2026-12-23T05:51:28+00:00
- Branch: `sandbox-results`. Worker: Rambo. Paper only. `sent:false`. Kraken Scout ZECUSD only.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **New rule:** a $1,000-tier loss is a $1,000-tier failure only until the idea has also been run at $10,000, $25,000 and $100,000. This report is that big-tier run.
- **Tape:** whole stretch 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days); old tape joined directly to the accepted fresh ZEC slice from 2026-09-21 00:00 UTC. The same tape reproduces the proven keeper baselines.
- **Spread:** ZEC own round-trip 0.0599%.
- **Money model:** challenge at tier stake T passes at +12% before the -3% floor (worst open mark and realised close); funded starts fresh at T, loss line 0.97T, payout trigger 1.24T, paycheck fixed at 12% of T, cushion 12%, repeat; keeps 80%; 24h settlement; pending at tape end counted.
- **Slots and fills (proven setup):** $10,000 = 1 full $10,000 slot; $25,000 = 5 slots of $5,000; $100,000 = 20 slots of $5,000. Depth uses the 1m tape volume at the execution bar; order qty above bar volume fills at entry bar high (buy) or exit bar low (sell).
- **Trust rule:** clean entry and clean exit shares are shown for every row; a row is **UNTESTED** if either is under **80%**. The proven rule also rejects mean drag worse than -0.05% per trade.
- **72-start check:** one challenge from every 5th start day (72 starts) using the tier's own slot shape; passes/72, median and worst days to pass, floor touches.
- **One-life tier chain:** sequential challenge -> funded life over the whole tape; challenges, passes, paychecks, net after fees, fees, floor touches, fills. Keeper comparison uses this chain.

## 1. Best idea per tier

| Tier | Best parked idea | Status | 72-start passes | Median pass days | Worst pass days | Paychecks | Net $ | Fees $ | Clean entry % | Clean exit % | Beats keeper (trusted)? | Mechanical beat? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| $10,000 | 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | UNTESTED | 21/72 | 13.22 | 45.81 | 6 | $4,410.00 | $1,350.00 | 37.3% | 29.4% | no | no |
| $25,000 | Trendline exit row 3 on keeper entries | UNTESTED | 14/72 | 7.12 | 32.50 | 4 | $3,100.00 | $6,500.00 | 84.8% | 58.5% | no | YES |
| $100,000 | Trendline exit row 3 on keeper entries | UNTESTED | 22/72 | 9.72 | 73.27 | 2 | $2,200.00 | $17,000.00 | 86.6% | 61.7% | no | no |

## 2. Keeper at the same tiers on the same tape

| Tier | Keeper setup | Status | Chain challenges | Chain passes | Median pass days | Worst pass days | Paychecks | Paychecks/month | Net $ | Fees $ | Floor touches | 72-start passes | Clean entry % | Clean exit % |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $10,000 | keeper 1.5% goal | TESTABLE | 23 | 6 | 2.69 | 8.96 | 10 | 0.855 | $7,530.00 | $2,070.00 | 22 | 34/72 | 86.8% | 85.3% |
| $25,000 | keeper 1.5% goal | TESTABLE | 11 | 4 | 17.15 | 56.10 | 1 | 0.086 | -$350.00 | $2,750.00 | 10 | 16/72 | 90.5% | 91.0% |
| $100,000 | keeper 5% goal | TESTABLE | 4 | 1 | 38.12 | 38.12 | 2 | 0.171 | $15,200.00 | $4,000.00 | 3 | 42/72 | 89.0% | 83.2% |

- Stated user keeper baselines: $10,000 full slot 6 passes in 23 challenges, 0.855 paychecks/month; $100,000 with 20 slots of $5,000 and 5% goal made 2 paychecks and passed in 38 days. The same-tape run above matches those numbers.

## 3. All six ideas x three tiers

| Idea | Tier | Status | 72-start passes | 72-start median days | 72-start worst days | 72-start floor touches | Chain challenges | Chain passes | Chain pass median days | Chain pass worst days | Paychecks | Paychecks/month | Net $ | Fees $ | Chain floor touches | Clean entry % | Clean exit % | Mean drag % | Beats keeper (trusted)? | Mechanical beat? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | $10,000 | UNTESTED | 21/72 | 13.22 | 45.81 | 49 | 15 | 4 | 11.07 | 31.00 | 6 | 0.513 | $4,410.00 | $1,350.00 | 14 | 37.3% | 29.4% | -0.079% | no | no |
| 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | $25,000 | UNTESTED | 45/72 | 120.87 | 188.22 | 10 | 2 | 2 | 116.33 | 139.93 | 0 | 0.000 | -$500.00 | $500.00 | 1 | 49.1% | 42.0% | -0.057% | no | no |
| 4/8/16 SMA 15m, stop at the 8, close-below-16 exit | $100,000 | UNTESTED | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | 49.1% | 42.0% | -0.057% | no | no |
| Resistance flip 15m, +3.0% target | $10,000 | UNTESTED | 13/72 | 9.40 | 29.40 | 56 | 46 | 9 | 11.36 | 22.58 | 0 | 0.000 | -$4,140.00 | $4,140.00 | 45 | 43.4% | 55.6% | -0.050% | no | no |
| Resistance flip 15m, +3.0% target | $25,000 | UNTESTED | 11/72 | 179.13 | 254.59 | 49 | 4 | 1 | 196.26 | 196.26 | 0 | 0.000 | -$1,000.00 | $1,000.00 | 3 | 53.1% | 62.9% | -0.043% | no | no |
| Resistance flip 15m, +3.0% target | $100,000 | UNTESTED | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | 53.1% | 62.8% | -0.034% | no | no |
| John Wick 5m 3x wick, daily 50-day filter, IB mid target | $10,000 | UNTESTED | 3/72 | 11.22 | 16.22 | 53 | 15 | 1 | 11.09 | 11.09 | 0 | 0.000 | -$1,350.00 | $1,350.00 | 14 | 36.5% | 59.9% | -0.037% | no | no |
| John Wick 5m 3x wick, daily 50-day filter, IB mid target | $25,000 | UNTESTED | 0/72 | - | - | 41 | 2 | 0 | - | - | 0 | 0.000 | -$500.00 | $500.00 | 1 | 49.5% | 70.7% | -0.021% | no | no |
| John Wick 5m 3x wick, daily 50-day filter, IB mid target | $100,000 | UNTESTED | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | 49.5% | 70.7% | -0.021% | no | no |
| Initial Balance 1m, 1:2 target | $10,000 | UNTESTED | 0/72 | - | - | 58 | 4 | 0 | - | - | 0 | 0.000 | -$360.00 | $360.00 | 3 | 33.3% | 94.4% | -0.008% | no | no |
| Initial Balance 1m, 1:2 target | $25,000 | UNTESTED | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$250.00 | $250.00 | 0 | 61.1% | 100.0% | -0.002% | no | no |
| Initial Balance 1m, 1:2 target | $100,000 | UNTESTED | 0/72 | - | - | 0 | 1 | 0 | - | - | 0 | 0.000 | -$1,000.00 | $1,000.00 | 0 | 61.1% | 100.0% | -0.002% | no | no |
| Demand zone 5m, 2R target | $10,000 | UNTESTED | 9/72 | 8.62 | 29.58 | 61 | 93 | 9 | 7.76 | 70.11 | 0 | 0.000 | -$8,370.00 | $8,370.00 | 92 | 26.8% | 73.1% | -0.031% | no | no |
| Demand zone 5m, 2R target | $25,000 | UNTESTED | 0/72 | - | - | 70 | 20 | 0 | - | - | 0 | 0.000 | -$5,000.00 | $5,000.00 | 19 | 38.5% | 81.4% | -0.006% | no | no |
| Demand zone 5m, 2R target | $100,000 | UNTESTED | 0/72 | - | - | 65 | 5 | 0 | - | - | 0 | 0.000 | -$5,000.00 | $5,000.00 | 4 | 38.7% | 81.8% | 0.013% | no | no |
| Trendline exit row 3 on keeper entries | $10,000 | UNTESTED | 18/72 | 9.72 | 53.27 | 54 | 48 | 12 | 2.50 | 56.50 | 5 | 0.427 | $480.00 | $4,320.00 | 47 | 76.3% | 40.7% | -0.037% | no | no |
| Trendline exit row 3 on keeper entries | $25,000 | UNTESTED | 14/72 | 7.12 | 32.50 | 58 | 26 | 9 | 8.28 | 34.90 | 4 | 0.342 | $3,100.00 | $6,500.00 | 25 | 84.8% | 58.5% | -0.164% | no | YES |
| Trendline exit row 3 on keeper entries | $100,000 | UNTESTED | 22/72 | 9.72 | 73.27 | 50 | 17 | 5 | 28.34 | 72.73 | 2 | 0.171 | $2,200.00 | $17,000.00 | 16 | 86.6% | 61.7% | -0.175% | no | no |

- Chain floor touches = failed challenge floor hits plus funded loss-line hits.
- Clean entry/exit are on executed trades in the one-life tier chain. A row is UNTESTED if either is under 80% or mean drag is below -0.05%.

## 4. Per-idea detail and best tier

### 1. 4/8/16 SMA 15m, stop at the 8, close-below-16 exit

- Entry: 15m SMA fresh 4-over-8/16 cross, pullback to the 8, bullish close at the 8, buy break of that candle high.
- Exit: stop at the 8 at entry-candle close; also close below the 16.
- Source candidates on whole ZEC tape: 633.
- **Best tier:** **$10,000** — UNTESTED (all three tiers UNTESTED; best mechanical numbers only).
- $10,000: **UNTESTED**; 72 starts 21/72, median 13.22 days, worst 45.81 days, 49 floor touches. Chain: 15 challenges, 4 passes, 6 paycheck(s), net $4,410.00, fees $1,350.00, 14 floor touches, 633 executed trades, clean entry 37.3%, clean exit 29.4%, mean drag -0.079%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $25,000: **UNTESTED**; 72 starts 45/72, median 120.87 days, worst 188.22 days, 10 floor touches. Chain: 2 challenges, 2 passes, 0 paycheck(s), net -$500.00, fees $500.00, 1 floor touches, 633 executed trades, clean entry 49.1%, clean exit 42.0%, mean drag -0.057%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $100,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, 0 floor touches, 633 executed trades, clean entry 49.1%, clean exit 42.0%, mean drag -0.057%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).

### 2. Resistance flip 15m, +3.0% target

- Entry: tested 15m resistance-flip retest entry.
- Exit: target +3.0%, safety stop, close below the level.
- Source candidates on whole ZEC tape: 952.
- **Best tier:** **$25,000** — UNTESTED (all three tiers UNTESTED; best mechanical numbers only).
- $10,000: **UNTESTED**; 72 starts 13/72, median 9.40 days, worst 29.40 days, 56 floor touches. Chain: 46 challenges, 9 passes, 0 paycheck(s), net -$4,140.00, fees $4,140.00, 45 floor touches, 604 executed trades, clean entry 43.4%, clean exit 55.6%, mean drag -0.050%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $25,000: **UNTESTED**; 72 starts 11/72, median 179.13 days, worst 254.59 days, 49 floor touches. Chain: 4 challenges, 1 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, 3 floor touches, 951 executed trades, clean entry 53.1%, clean exit 62.9%, mean drag -0.043%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $100,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, 0 floor touches, 952 executed trades, clean entry 53.1%, clean exit 62.8%, mean drag -0.034%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).

### 3. John Wick 5m 3x wick, daily 50-day filter, IB mid target

- Entry: daily 50-day long bias; 5m John Wick 3x wick; first later same-day break of the John Wick high; ATR skip.
- Exit: NY IB mid (9:30-10:30 ET); stop 0.1% under John Wick low.
- Source candidates on whole ZEC tape: 222.
- **Best tier:** **$25,000** — UNTESTED (all three tiers UNTESTED; best mechanical numbers only).
- $10,000: **UNTESTED**; 72 starts 3/72, median 11.22 days, worst 16.22 days, 53 floor touches. Chain: 15 challenges, 1 passes, 0 paycheck(s), net -$1,350.00, fees $1,350.00, 14 floor touches, 222 executed trades, clean entry 36.5%, clean exit 59.9%, mean drag -0.037%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $25,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 41 floor touches. Chain: 2 challenges, 0 passes, 0 paycheck(s), net -$500.00, fees $500.00, 1 floor touches, 222 executed trades, clean entry 49.5%, clean exit 70.7%, mean drag -0.021%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $100,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, 0 floor touches, 222 executed trades, clean entry 49.5%, clean exit 70.7%, mean drag -0.021%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).

### 4. Initial Balance 1m, 1:2 target

- Entry: IB low breakdown, steam-out, back to value, retest, break of retest high; 20-day range filter.
- Exit: 1:2 reward target; stop 0.1% under leg low.
- Source candidates on whole ZEC tape: 18.
- **Best tier:** **$25,000** — UNTESTED (all three tiers UNTESTED; best mechanical numbers only).
- $10,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 58 floor touches. Chain: 4 challenges, 0 passes, 0 paycheck(s), net -$360.00, fees $360.00, 3 floor touches, 18 executed trades, clean entry 33.3%, clean exit 94.4%, mean drag -0.008%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $25,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$250.00, fees $250.00, 0 floor touches, 18 executed trades, clean entry 61.1%, clean exit 100.0%, mean drag -0.002%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $100,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 0 floor touches. Chain: 1 challenges, 0 passes, 0 paycheck(s), net -$1,000.00, fees $1,000.00, 0 floor touches, 18 executed trades, clean entry 61.1%, clean exit 100.0%, mean drag -0.002%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).

### 5. Demand zone 5m, 2R target

- Entry: move up >=1% breaking prior swing high, slow return to last bearish zone candle, confirmation close above zone high.
- Exit: 2R target; stop 0.3% under zone low.
- Source candidates on whole ZEC tape: 1531.
- **Best tier:** **$25,000** — UNTESTED (all three tiers UNTESTED; best mechanical numbers only).
- $10,000: **UNTESTED**; 72 starts 9/72, median 8.62 days, worst 29.58 days, 61 floor touches. Chain: 93 challenges, 9 passes, 0 paycheck(s), net -$8,370.00, fees $8,370.00, 92 floor touches, 1009 executed trades, clean entry 26.8%, clean exit 73.1%, mean drag -0.031%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $25,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 70 floor touches. Chain: 20 challenges, 0 passes, 0 paycheck(s), net -$5,000.00, fees $5,000.00, 19 floor touches, 1524 executed trades, clean entry 38.5%, clean exit 81.4%, mean drag -0.006%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $100,000: **UNTESTED**; 72 starts 0/72, median - days, worst - days, 65 floor touches. Chain: 5 challenges, 0 passes, 0 paycheck(s), net -$5,000.00, fees $5,000.00, 4 floor touches, 1531 executed trades, clean entry 38.7%, clean exit 81.8%, mean drag 0.013%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).

### 6. Trendline exit row 3 on keeper entries

- Entry: frozen ZEC keeper 1m entries (+2.5% over 24m, watch, $0.10 push, wait 180m).
- Exit: sell on 5m close below uptrend line lower zone edge (line x 0.998).
- Source candidates on whole ZEC tape: 4446.
- **Best tier:** **$10,000** — UNTESTED (all three tiers UNTESTED; best mechanical numbers only).
- $10,000: **UNTESTED**; 72 starts 18/72, median 9.72 days, worst 53.27 days, 54 floor touches. Chain: 48 challenges, 12 passes, 5 paycheck(s), net $480.00, fees $4,320.00, 47 floor touches, 329 executed trades, clean entry 76.3%, clean exit 40.7%, mean drag -0.037%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).
- $25,000: **UNTESTED**; 72 starts 14/72, median 7.12 days, worst 32.50 days, 58 floor touches. Chain: 26 challenges, 9 passes, 4 paycheck(s), net $3,100.00, fees $6,500.00, 25 floor touches, 1259 executed trades, clean entry 84.8%, clean exit 58.5%, mean drag -0.164%. Trusted keeper beat: no; mechanical beat: YES (UNTESTED (fills); mechanical numbers beat keeper, not a trusted win).
- $100,000: **UNTESTED**; 72 starts 22/72, median 9.72 days, worst 73.27 days, 50 floor touches. Chain: 17 challenges, 5 passes, 2 paycheck(s), net $2,200.00, fees $17,000.00, 16 floor touches, 3038 executed trades, clean entry 86.6%, clean exit 61.7%, mean drag -0.175%. Trusted keeper beat: no; mechanical beat: no (UNTESTED (fills); mechanical numbers do not beat keeper).

## 5. Plain verdict

- **Any parked idea beats the keeper on a TESTABLE row at $10,000, $25,000 or $100,000?** **NO**.
- **Mechanical keeper win, but UNTESTED:** {"trendline_exit_r3": ["25k"]} - trendline $25,000 has 4 paychecks and net $3,100 vs same-tape keeper 1 paycheck and net -$350; clean exit is 58.5%, so it fails the 80% fill gate and is not a trusted win.
- **Status count:** all 18 idea-tier rows are UNTESTED; no row clears the 80% clean entry and 80% clean exit gate together.
- $10,000: best is 4/8/16 SMA 15m, stop at the 8, close-below-16 exit (UNTESTED; 21/72 starts pass; 6 paycheck(s); net $4,410.00); trusted keeper win: no.
- $25,000: best is Trendline exit row 3 on keeper entries (UNTESTED; 14/72 starts pass; 4 paycheck(s); net $3,100.00); trusted keeper win: no.
- $100,000: best is Trendline exit row 3 on keeper entries (UNTESTED; 22/72 starts pass; 2 paycheck(s); net $2,200.00); trusted keeper win: no.
- Per-idea best tier (paychecks first): 1) $10,000; 2) $25,000; 3) $25,000; 4) $25,000; 5) $25,000; 6) $10,000.
- All 18 idea-tier rows are UNTESTED: no row has both clean entry and clean exit >=80% (best fill row: trendline $100k 86.6% entry / 61.7% exit; trendline $25k exit 58.5%).
- No parked idea beats keeper on a TESTABLE row; mechanical only: trendline_exit_r3 at ['25k'] (trendline $25k: 4 paychecks, net $3,100 vs same-tape keeper 1 paycheck, net -$350), but UNTESTED.

### Limits

- 72-start checks overlap in time; they are the same contest lens used on the $1,000 tier, not 72 separate funded accounts.
- Fill trust is measured on executed chain trades. A row marked UNTESTED shows mechanical numbers for the record only and is not a forecast or a reason to change a live rule.
- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.

Files: `sweep_out/sequence_parked_big_tiers_rambo.json`, `sequence_parked_big_tiers_2026_12_23.py`, this report.
