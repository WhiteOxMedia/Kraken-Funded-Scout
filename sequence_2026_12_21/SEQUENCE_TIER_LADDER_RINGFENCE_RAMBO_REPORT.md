# Ring-fence climb tests on combo row 1 — ZEC/BTC/UNI whole year (Rambo)

- Created: 2026-12-23T05:49:25+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.
- **Rule and money model:** same combo row 1 (keeper fast, resistance flip 15m, John Wick 5m with daily 50-day filter, Initial Balance 1m; shared exit +1.5%/-1.0%/180m) and same tier money model as the prior ladder rounds. Three coins ZECUSD, BTCUSD, UNIUSD; whole year 2026-01-01..2026-12-23; all 72 start days; real spread and 1m depth at each order size. Full gross paycheck counted as cash; no 80/20 split stated in the request.
- **Rows:** 1 ring-fence $1,000 at $10,000 from the first $10,000 paycheck, then climb directly to the $100,000 challenge (skip $25,000); leftover $200 pays at most one restart, and a $100,000 loss ends the attempt. 2 ring-fence $1,000 at $25,000 from the first $25,000 paycheck, then climb to $100,000; a loss ends the attempt. 3 row 2 but ring-fence $2,000: first $1,000 pays the first $100,000 challenge, second $1,000 is one retry after the first $100,000 contest fail or funded loss. 4 row 1 but start the $100,000 challenge only when the rolling last 20 contests at $10,000 include at least 4 passes; ring-fence is still set at the first $10,000 paycheck; while waiting, only one $10,000 restart may be paid from that paycheck's leftover ($200), then a further loss stalls the start. 5 baseline: stay at $10,000 and never climb, exactly as row 1 of the last fixes run.
- **Ring-fence:** ring-fenced money is removed from cash and cannot be spent on restarts; the $100,000 challenge fee is paid from the fence and charged at the $100,000 rung. Normal 1x cash climb applies before the ring-fence rung and is blocked at the ring-fence rung until the fence triggers. At $100,000 all rows use one full $100,000 order.
- **Floor touches:** contest floor fails plus funded loss-line touches summed over all rungs and all 72 starts; starts with at least one floor touch is also shown.

## Baseline check

- Row 5 matches the prior stay-at-$10,000 baseline: net $130,380.00, paychecks 405, fees $137,460.00; prior: net $130,380.00, paychecks 405, fees $137,460.00. OK.

## $100,000 reach and floor touches

| Row | $25k reached | $100k reached | $100k paycheck starts | Days day one -> first $100k paycheck median | worst | Floor touches | Starts with floor touch |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1) Ring-fence at $10,000, climb to $100,000 | 0/72 | 42/72 | 0/72 | - | - | 1390 | 70/72 |
| 2) Ring-fence at $25,000, climb to $100,000 | 40/72 | 36/72 | 0/72 | - | - | 2625 | 70/72 |
| 3) Row 2 + $2,000 fence for one $100,000 retry | 40/72 | 36/72 | 0/72 | - | - | 2661 | 70/72 |
| 4) Row 1 + 4/20 $10,000 contest-pass gate | 0/72 | 22/72 | 0/72 | - | - | 1407 | 70/72 |
| 5) Baseline: stay at $10,000, never climb | 0/72 | 0/72 | 0/72 | - | - | 2091 | 70/72 |

## Paychecks and net cash at each rung, fees, net per fee dollar

| Row | $1k paychecks / net $ | $10k paychecks / net $ | $25k paychecks / net $ | $100k paychecks / net $ | Total fees $ | Net cash $ | Net per fee $ |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1) Ring-fence at $10,000, climb to $100,000 | 202 / $6,660.00 | 42 / -$2,610.00 | 0 / $0.00 | 0 / -$42,000.00 | $112,590.00 | -$37,950.00 | -0.3371 |
| 2) Ring-fence at $25,000, climb to $100,000 | 202 / $6,660.00 | 80 / $24,180.00 | 36 / -$160,000.00 | 0 / -$36,000.00 | $393,400.00 | -$165,160.00 | -0.4198 |
| 3) Row 2 + $2,000 fence for one $100,000 retry | 202 / $6,660.00 | 80 / $24,180.00 | 36 / -$160,000.00 | 0 / -$72,000.00 | $429,400.00 | -$201,160.00 | -0.4685 |
| 4) Row 1 + 4/20 $10,000 contest-pass gate | 202 / $6,660.00 | 70 / $29,280.00 | 0 / $0.00 | 0 / -$22,000.00 | $94,300.00 | $13,940.00 | 0.1478 |
| 5) Baseline: stay at $10,000, never climb | 202 / $6,660.00 | 203 / $123,720.00 | 0 / $0.00 | 0 / $0.00 | $137,460.00 | $130,380.00 | 0.9485 |

## Per-tier detail for all rows

| Row | Tier | Starts reached | First paycheck starts | Paychecks | Paycheck $ | Fees $ | Net cash $ | Floor touches | Mean drag % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| r1 | $1,000 | 72/72 | 68 | 202 | $24,240.00 | $17,580.00 | $6,660.00 | 807 | -0.0115 |
| r1 | $10,000 | 48/72 | 42 | 42 | $50,400.00 | $53,010.00 | -$2,610.00 | 541 | -0.0389 |
| r1 | $100,000 | 42/72 | 0 | 0 | $0.00 | $42,000.00 | -$42,000.00 | 42 | -0.1082 |
| r2 | $1,000 | 72/72 | 68 | 202 | $24,240.00 | $17,580.00 | $6,660.00 | 807 | -0.0115 |
| r2 | $10,000 | 48/72 | 42 | 80 | $96,000.00 | $71,820.00 | $24,180.00 | 750 | -0.0417 |
| r2 | $25,000 | 40/72 | 36 | 36 | $108,000.00 | $268,000.00 | -$160,000.00 | 1032 | -0.0621 |
| r2 | $100,000 | 36/72 | 0 | 0 | $0.00 | $36,000.00 | -$36,000.00 | 36 | -0.0414 |
| r3 | $1,000 | 72/72 | 68 | 202 | $24,240.00 | $17,580.00 | $6,660.00 | 807 | -0.0115 |
| r3 | $10,000 | 48/72 | 42 | 80 | $96,000.00 | $71,820.00 | $24,180.00 | 750 | -0.0417 |
| r3 | $25,000 | 40/72 | 36 | 36 | $108,000.00 | $268,000.00 | -$160,000.00 | 1032 | -0.0621 |
| r3 | $100,000 | 36/72 | 0 | 0 | $0.00 | $72,000.00 | -$72,000.00 | 72 | -0.0511 |
| r4 | $1,000 | 72/72 | 68 | 202 | $24,240.00 | $17,580.00 | $6,660.00 | 807 | -0.0115 |
| r4 | $10,000 | 48/72 | 42 | 70 | $84,000.00 | $54,720.00 | $29,280.00 | 578 | -0.0379 |
| r4 | $100,000 | 22/72 | 0 | 0 | $0.00 | $22,000.00 | -$22,000.00 | 22 | -0.101 |
| r5 | $1,000 | 72/72 | 68 | 202 | $24,240.00 | $17,580.00 | $6,660.00 | 807 | -0.0115 |
| r5 | $10,000 | 48/72 | 42 | 203 | $243,600.00 | $119,880.00 | $123,720.00 | 1284 | -0.0378 |

## Plain answer

- **Does any ring-fence row get a $100,000 paycheck?** **No.** 0/72 starts got one in rows 1-4.
- **Starts that reached the $100,000 challenge:** r1 42/72, r2 36/72, r3 36/72, r4 22/72, r5 0/72.
- **Best row for net cash:** **row r5: 5) Baseline: stay at $10,000, never climb** with **$130,380.00** net cash, 405 paychecks, $137,460.00 fees, 0.9485 net per fee dollar.
- **Against staying at $10,000:** baseline row 5 made **$130,380.00**. No ring-fence row beats the baseline.
  - 1) Ring-fence at $10,000, climb to $100,000: net -$37,950.00, fees $112,590.00, ratio -0.3371, reach100 42/72, pay100 0/72, floors 1390.
  - 2) Ring-fence at $25,000, climb to $100,000: net -$165,160.00, fees $393,400.00, ratio -0.4198, reach100 36/72, pay100 0/72, floors 2625.
  - 3) Row 2 + $2,000 fence for one $100,000 retry: net -$201,160.00, fees $429,400.00, ratio -0.4685, reach100 36/72, pay100 0/72, floors 2661.
  - 4) Row 1 + 4/20 $10,000 contest-pass gate: net $13,940.00, fees $94,300.00, ratio 0.1478, reach100 22/72, pay100 0/72, floors 1407.
  - 5) Baseline: stay at $10,000, never climb: net $130,380.00, fees $137,460.00, ratio 0.9485, reach100 0/72, pay100 0/72, floors 2091.

## Limits

- The ring-fence rows jump directly from the ring-fence rung to the $100,000 challenge; rows 1 and 4 skip $25,000, rows 2 and 3 climb through $25,000 first. At $100,000 a loss ends the attempt unless row 3's $1,000 retry reserve is left.
- Row 4 gate uses the rolling last up-to-20 $10,000 contests (passes >= 4), checked at the ring-fence paycheck and after every $10,000 contest result; no separate calendar-week boundary is applied.
- Ring-fence money is protected from restart fees. Restart fees at lower tiers are paid from unprotected cash and cash may go negative. Full gross paycheck counted as cash.
- Depth fills are 1m bar volume at the tier order size; excess fills at entry bar high (buy) / exit bar low (sell); own spread.

Files: `sweep_out/sequence_tier_ladder_ringfence_rambo.json`, `sequence_tier_ladder_ringfence_2026_12_23.py`, this report.
