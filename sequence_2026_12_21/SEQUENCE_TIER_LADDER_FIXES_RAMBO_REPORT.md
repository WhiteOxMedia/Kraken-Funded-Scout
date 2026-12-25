# Climb fixes for the combo row 1 tier ladder — ZEC/BTC/UNI whole year (Rambo)

- Created: 2026-12-23T05:39:27+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.
- **Rule:** same combo row 1 and money model as the prior tier ladder round. Entries: a keeper fast (+2.5%/24m, $0.10 push), b resistance flip 15m, c John Wick 5m with daily 50-day filter, e Initial Balance 1m. Shared exit: goal +1.5%, stop -1.0%, hold 180m. One portfolio on ZECUSD, BTCUSD and UNIUSD (top three of the four named coins by row 1 passes then net); real spread and 1m depth at each order size. Whole year 2026-01-01..2026-12-23, all 72 start days.
- **Money model:** same tiers: $1k stake $1,000 fee $20 paycheck $120; $10k stake $10,000 fee $90 paycheck $1,200; $25k stake $25,000 fee $250 paycheck $3,000; $100k stake $100,000 fee $1,000 paycheck $12,000. Contest +12% before 3% floor (worst open mark and close); funded starts fresh at the stake, loss line 3% under principal, +24% trigger, withdraw 12% of principal as a paycheck, keep 12% cushion, repeat; loss ends account and restart pays fee. Cash = gross paychecks minus fees paid; initial -$20; restarts can make cash negative; climb when cash covers the required multiple of the next fee and the next tier has a trade at or after the exit minute. Full gross paycheck counted as cash; no 80/20 split stated in the request.
- **Rows:** 1 stay at $10,000 (normal 1x climb to $10,000, then never climb); 2 climb at 3x next fee; 3 climb at 5x next fee; 4 at $25,000 use 5 slots of $5,000 instead of one $25,000 order and climb at 3x; 5 at $25,000 use 3 slots of $5,000 and climb at 3x; 6 row 4 plus skip a contest restart for 7 days after each failed contest (funded losses restart immediately).
- **Multi-slot rows 4-6 at $25,000:** up to 5 (or 3) positions at once, each a $5,000 order; a slot frees at its trade exit; a signal while all slots are busy is skipped. Floor/target checked on realised balance at exits and worst open marks at entries. If an account passes, climbs or hits its loss line while other slots are open, those open trades are closed with the account at that minute and not counted. At $100,000 all rows use one $100,000 order, same as the original ladder.
- **Depth drag** below is the mean depth drag % over every executed trade in the row across all 72 starts, at the order size of the tier where it traded ($5,000 orders at $25,000 for rows 4-6).

## Internal check against the prior ladder

- Re-running the original ladder settings (1x climb, one $25,000 order, no cooldown) gives paychecks 354, fees $357,400.00, net -$21,160.00, $25,000 reached 40/72, $100,000 reached 0/72. Prior run: paychecks 354, fees $357,400.00, net -$21,160.00, $25,000 reached 40/72, $100,000 reached 0/72. Match: OK.

## Reach and days to first paycheck at each rung

| Row | $25k reached | $100k reached | First paycheck $1k: starts, median (worst) days | First paycheck $10k: starts, median (worst) days | First paycheck $25k: starts, median (worst) days | First paycheck $100k: starts, median (worst) days |
|---|---:|---:|---|---|---|---|
| 1) Stay at $10,000, never climb (baseline) | 0/72 | 0/72 | 68/72, 52.65 (118.63) | 42/72, 108.19 (260.16) | 0/72, - (-) | 0/72, - (-) |
| 2) Climb only when cash covers next fee 3x | 19/72 | 0/72 | 68/72, 52.65 (118.63) | 40/72, 180.06 (339.61) | 19/72, 256.64 (301.64) | 0/72, - (-) |
| 3) Climb only when cash covers next fee 5x | 13/72 | 0/72 | 68/72, 52.65 (118.63) | 38/72, 204.88 (339.61) | 11/72, 266.64 (291.64) | 0/72, - (-) |
| 4) $25,000: 5 slots of $5,000 + 3x climb | 19/72 | 0/72 | 68/72, 52.65 (118.63) | 40/72, 180.06 (339.61) | 0/72, - (-) | 0/72, - (-) |
| 5) $25,000: 3 slots of $5,000 + 3x climb | 19/72 | 0/72 | 68/72, 52.65 (118.63) | 40/72, 180.06 (339.61) | 0/72, - (-) | 0/72, - (-) |
| 6) Row 4 + 7-day skip after failed contest | 2/72 | 2/72 | 56/72, 82.33 (141.61) | 2/72, 80.84 (85.84) | 2/72, 261.79 (266.79) | 0/72, - (-) |

## Paychecks, fees, net cash, net per fee dollar, depth drag

| Row | Total paychecks | Paycheck $ | Fees $ | Net cash $ | Net per fee $ | Depth drag mean % | Executed trades | Day-0 paychecks | Day-0 fees $ | Day-0 net cash $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) Stay at $10,000, never climb (baseline) | 405 | $267,840.00 | $137,460.00 | $130,380.00 | 0.9485 | -0.0252 | 118254 | 12 | $1,530.00 | $5,310.00 |
| 2) Climb only when cash covers next fee 3x | 396 | $246,600.00 | $243,160.00 | $3,440.00 | 0.0141 | -0.0257 | 118033 | 11 | $3,330.00 | $150.00 |
| 3) Climb only when cash covers next fee 5x | 438 | $194,760.00 | $179,450.00 | $15,310.00 | 0.0853 | -0.0217 | 118286 | 12 | $3,240.00 | $360.00 |
| 4) $25,000: 5 slots of $5,000 + 3x climb | 358 | $132,600.00 | $127,660.00 | $4,940.00 | 0.0387 | -0.0213 | 149890 | 11 | $3,330.00 | $150.00 |
| 5) $25,000: 3 slots of $5,000 + 3x climb | 358 | $132,600.00 | $115,160.00 | $17,440.00 | 0.1514 | -0.0212 | 139269 | 11 | $3,330.00 | $150.00 |
| 6) Row 4 + 7-day skip after failed contest | 219 | $34,200.00 | $62,170.00 | -$27,970.00 | -0.4499 | -0.0156 | 78250 | 6 | $1,070.00 | -$350.00 |

## Per-tier detail for the best row and the $25,000 order sizes

| Row | Tier | Order/slots | Starts reached | First paycheck starts | Paychecks | Fees $ | Net cash $ | Mean drag % |
|---|---|---|---:|---:|---:|---:|---:|---:|
| r1 | $1,000 | $1,000 x 1 | 72/72 | 68 | 202 | $17,580.00 | $6,660.00 | -0.0113 |
| r1 | $10,000 | $10,000 x 1 | 48/72 | 42 | 203 | $119,880.00 | $123,720.00 | -0.037 |
| r2 | $1,000 | $1,000 x 1 | 72/72 | 68 | 275 | $18,840.00 | $14,160.00 | -0.0113 |
| r2 | $10,000 | $10,000 x 1 | 43/72 | 40 | 83 | $85,320.00 | $14,280.00 | -0.0371 |
| r2 | $25,000 | $25,000 x 1 | 19/72 | 19 | 38 | $139,000.00 | -$25,000.00 | -0.0595 |
| r3 | $1,000 | $1,000 x 1 | 72/72 | 68 | 343 | $19,740.00 | $21,420.00 | -0.0113 |
| r3 | $10,000 | $10,000 x 1 | 38/72 | 38 | 73 | $78,210.00 | $9,390.00 | -0.0354 |
| r3 | $25,000 | $25,000 x 1 | 13/72 | 11 | 22 | $81,500.00 | -$15,500.00 | -0.059 |
| r4 | $1,000 | $1,000 x 1 | 72/72 | 68 | 275 | $18,840.00 | $14,160.00 | -0.0113 |
| r4 | $10,000 | $10,000 x 1 | 43/72 | 40 | 83 | $85,320.00 | $14,280.00 | -0.0371 |
| r4 | $25,000 | $5,000 x 5 | 19/72 | 0 | 0 | $23,500.00 | -$23,500.00 | -0.0238 |
| r5 | $1,000 | $1,000 x 1 | 72/72 | 68 | 275 | $18,840.00 | $14,160.00 | -0.0113 |
| r5 | $10,000 | $10,000 x 1 | 43/72 | 40 | 83 | $85,320.00 | $14,280.00 | -0.0371 |
| r5 | $25,000 | $5,000 x 3 | 19/72 | 0 | 0 | $11,000.00 | -$11,000.00 | -0.0241 |
| r6 | $1,000 | $1,000 x 1 | 72/72 | 56 | 215 | $13,540.00 | $12,260.00 | -0.0093 |
| r6 | $10,000 | $10,000 x 1 | 41/72 | 2 | 2 | $41,130.00 | -$38,730.00 | -0.0398 |
| r6 | $25,000 | $5,000 x 5 | 2/72 | 2 | 2 | $1,500.00 | $4,500.00 | -0.0271 |
| r6 | $100,000 | $100,000 x 1 | 2/72 | 0 | 0 | $6,000.00 | -$6,000.00 | -0.0988 |

## Comparison with banking the $10,000 tier ($24,180)

- Prior $10,000 tier net across 72 starts: **$24,180.00**.
- Row 1 baseline (climb to $10,000, stay there all year): **$130,380.00**, difference from prior $10,000 tier: **$106,200.00**.
- Best row (1) Stay at $10,000, never climb (baseline)): **$130,380.00**, difference from prior $10,000 tier: **$106,200.00**.

## Plain answer

- **Best row for net cash in a year:** **row r1: 1) Stay at $10,000, never climb (baseline)** with **$130,380.00** net cash across 72 starts, 405 paychecks ($267,840.00), $137,460.00 fees, **0.9485 net per fee dollar**; $25,000 reached by 0/72, first $25,000 paycheck 0/72.
- **Best actual climb rule (rows 2-6):** **row r5: 5) $25,000: 3 slots of $5,000 + 3x climb**, net **$17,440.00** across 72 starts (358 paychecks, $115,160.00 fees, 0.1514 net per fee dollar); $25,000 reached 19/72, first $25,000 paycheck 0/72, $100,000 reached 0/72. No climb rule beats the row 1 stay-at-$10,000 baseline ($130,380.00), and none beats the prior $10,000 tier net of $24,180.00 except the baseline itself.
- **Does any row reach a $100,000 paycheck?** **No.** $100,000 reached counts: r1 0/72, r2 0/72, r3 0/72, r4 0/72, r5 0/72, r6 2/72.
- **Against banking the $10,000 tier:** the prior $10,000 tier made $24,180.00; row 1 baseline (stay at $10,000) made $130,380.00; the best row made $130,380.00.
- Row beats/loses breakdown:
  - 1) Stay at $10,000, never climb (baseline): net $130,380.00, ratio 0.9485, $25k reached 0/72, $100k reached 0/72, drag -0.0252%.
  - 2) Climb only when cash covers next fee 3x: net $3,440.00, ratio 0.0141, $25k reached 19/72, $100k reached 0/72, drag -0.0257%.
  - 3) Climb only when cash covers next fee 5x: net $15,310.00, ratio 0.0853, $25k reached 13/72, $100k reached 0/72, drag -0.0217%.
  - 4) $25,000: 5 slots of $5,000 + 3x climb: net $4,940.00, ratio 0.0387, $25k reached 19/72, $100k reached 0/72, drag -0.0213%.
  - 5) $25,000: 3 slots of $5,000 + 3x climb: net $17,440.00, ratio 0.1514, $25k reached 19/72, $100k reached 0/72, drag -0.0212%.
  - 6) Row 4 + 7-day skip after failed contest: net -$27,970.00, ratio -0.4499, $25k reached 2/72, $100k reached 2/72, drag -0.0156%.

## Limits

- Multi-slot account transitions close/drop other open slots at the pass/climb/loss minute; their later PnL is not counted. This is simple and slightly favours outcomes at transitions.
- Cooldown in row 6 applies to failed contests (challenge floor touch), not funded account loss; funded loss restarts the next contest immediately at the same tier.
- Fees are paid in cash even when cash is negative; climb needs cash on hand >= multiple of next fee. Full gross paycheck counted as cash.
- Trades whose entry minute is before the new account start are skipped; same-minute re-entry allowed when slots are free.

Files: `sweep_out/sequence_tier_ladder_fixes_rambo.json`, `sequence_tier_ladder_fixes_2026_12_23.py`, this report.
