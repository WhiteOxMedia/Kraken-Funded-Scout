# Tier ladder speed on Anthony's combo row 1 — ZEC/BTC/UNI whole year (Rambo)

- Created: 2026-12-23T05:31:21+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched. Kraken Scout work only.
- **Rule:** combo row 1 exactly as tested in `sequence_anthony_combo_2026_12_23.py`: any of a keeper fast (+2.5%/24m, $0.10 push, buy push price), b resistance flip 15m, c John Wick 5m with the daily 50-day filter, e Initial Balance 1m. One shared exit: goal +1.5%, stop -1.0%, hold 180 minutes (1m bars). One position at a time; setup priority a,b,c,e; next entry at or after the last exit; starts take setups with setup signal at or after the start minute. Own spread and own 1m tape depth, with net/worst recomputed for each tier's order size.
- **Coins:** from the four named (ZEC, ADA, BTC, UNI), the pre-set pick by combo row 1 whole-year passes, then net, then fewer floor touches, then fewer trades gives **ZECUSD, BTCUSD, UNIUSD**; ADAUSD is fourth. The three trade as one portfolio, one position across all three. Same-minute ties: setup priority a,b,c,e, push timestamp, signal number, coin rank ZEC, BTC, UNI.
- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days); all 72 start days (every 5th day 0..355).
- **Money model per Anthony:** tiers $1k (stake $1,000, fee $20, paycheck $120), $10k (fee $90, paycheck $1,200), $25k (fee $250, paycheck $3,000), $100k (fee $1,000, paycheck $12,000). Start at $1,000 and pay the $20 fee once. Contest passes at +12% before the 3% loss line (0.97 x stake; worst open mark and realised close). Passed contest gives a funded account of the same size, fresh at the principal. Funded: loss line 3% under principal; compound to +24% of principal (1.24 x stake), withdraw 12% of principal as a paycheck, keep 12% as cushion, repeat; a funded loss ends the account and a restart needs the fee again. Cash = gross paychecks minus fees paid; initial cash -$20; restarts can push cash negative; climb happens right after a paycheck when cash on hand covers the next fee and the next tier has a trade at or after that exit. Lower account is left behind; losses at a higher tier restart a contest at that same tier. Full tier stake per position (1x principal). Full gross paycheck counted as cash; the request states paycheck $120 and does not state an 80/20 split. Paycheck available immediately (24h settlement tracked in JSON only).

## Combo row 1 on the four candidate coins (whole year, 72 starts, single coin as tested)

| Coin | Row 1 trades | Win rate | Passes | Median days | Net $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|
| ZECUSD | 2512 | 47.0% | 21/72 | 5.10 | $2,065.03 | 51 |
| ADAUSD | 1145 | 45.2% | 11/72 | 20.65 | $63.51 | 58 |
| BTCUSD | 1044 | 50.7% | 21/72 | 53.27 | $90.38 | 47 |
| UNIUSD | 1350 | 45.9% | 20/72 | 15.17 | $167.76 | 46 |

## 1-2. Tier start to contest pass and to first paycheck

| Tier | Starts reached | Contest pass starts | Days tier start -> pass median | worst | First-paycheck starts | Days tier start -> first paycheck median | worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| $1,000 | 72/72 | 72 | 10.90 | 51.73 | 68 | 52.65 | 118.63 |
| $10,000 | 48/72 | 47 | 7.81 | 40.89 | 42 | 31.01 | 94.65 |
| $25,000 | 40/72 | 37 | 6.29 | 33.48 | 36 | 79.84 | 86.13 |
| $100,000 | 0/72 | 0 | - | - | 0 | - | - |

## 3. Tier-1 paychecks needed to pay the $90 next fee

- Starts that climbed from $1,000 to $10,000: **48/72**.
- Tier-1 paychecks needed: values [1, 2, 3, 4, 5, 6, 7], median 2.00, min 1, max 7.
- Days from tier-1 start to paying the fee: median 63.58, worst 238.56.
- Days from day one to paying the fee: median 63.58, worst 238.56.

## 4. Whole climb: day one to first paycheck at each rung

| Rung first paycheck | Starts climbed to rung | Starts with first paycheck | Days from day one median | worst | min |
|---|---:|---:|---:|---:|---:|
| $1,000 | 72/72 | 68 | 52.65 | 118.63 | 0.87 |
| $10,000 | 48/72 | 42 | 108.19 | 260.16 | 60.87 |
| $25,000 | 40/72 | 36 | 249.14 | 336.64 | 156.64 |
| $100,000 | 0/72 | 0 | - | - | - |

## 5. Paychecks a month, net cash, fees paid at each rung

| Tier | Paychecks total (72 starts) | Paycheck $ total | Fees paid $ | Net cash $ (paychecks - fees) | Net per fee $ | Paychecks/month while at rung | Day-0 run: paychecks | Day-0 fees $ | Day-0 net cash $ | Day-0 paychecks/month over tape |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 | 202 | $24,240.00 | $17,580.00 | $6,660.00 | 0.38 | 1.01 | 7 | $720.00 | $120.00 | 0.60 |
| $10,000 | 80 | $96,000.00 | $71,820.00 | $24,180.00 | 0.34 | 0.76 | 1 | $270.00 | $930.00 | 0.09 |
| $25,000 | 72 | $216,000.00 | $268,000.00 | -$52,000.00 | -0.19 | 0.61 | 2 | $7,000.00 | -$1,000.00 | 0.17 |
| $100,000 | 0 | $0.00 | $0.00 | $0.00 | - | - | 0 | $0.00 | $0.00 | 0.00 |

## Depth by tier (all combo row 1 candidate trades on the three coins)

| Tier | Trades | Entry clean % | Exit clean % | Mean drag % | Median drag % | Worst drag % |
|---|---:|---:|---:|---:|---:|---:|
| $1,000 | 11028 | 82.93% | 86.50% | -0.0107 | 0.0000 | -0.7996 |
| $10,000 | 11028 | 59.84% | 65.74% | -0.0438 | -0.0000 | -1.6879 |
| $25,000 | 11028 | 44.68% | 51.41% | -0.0776 | -0.0175 | -1.7469 |
| $100,000 | 11028 | 21.45% | 28.82% | -0.1746 | -0.0946 | -2.4527 |

## Where the climb stalls

- Final tier reached counts across 72 starts: {'25k': 40, '10k': 8, '1k': 24}.
- End reason at final tier: {'tape_end': 72}.
- The climb stalls at the **$25,000 tier before the $100,000 rung**: 0/72 starts reached $100,000. At $25,000, 72 paychecks paid $216,000 while fees were $268,000 (net -$52,000; -0.19 per fee dollar), so cash never reaches the $1,000 fee for the $100,000 rung. Depth also worsens sharply above $10,000: clean entry bars fall from 82.93% at $1,000 to 59.84% at $10,000, 44.68% at $25,000 and 21.45% at $100,000; mean drag is -0.0107%, -0.0438%, -0.0776% and -0.1746% per trade.

## Plain answer

- **Fastest way to real money per fee dollar:** the **$1,000 tier**. Across 72 starts it made **$6,660.00 net cash** on 202 paychecks ($24,240.00) and $17,580.00 fees = **0.38 net per fee dollar**, the best of any rung. The $10,000 tier made more total net cash ($24,180.00) but at **0.34 net per fee dollar**, with a slower climb. The $25,000 tier lost money on fees (**-$52,000.00, -0.19 per fee dollar**).
- **Tier 1 ($1,000):** 72/72 starts reached the tier and passed a contest; 68/72 got a first paycheck. Median day-one to first $1,000 paycheck **52.65 days**, worst **118.63**; median tier start to contest pass 10.90 days, worst 51.73. Paychecks/month while at rung **1.01**; fees $17,580.00; net cash $6,660.00. Day-0 full-year run: 7 paychecks, $720.00 fees, $120.00 net, 0.60 paychecks/month over the tape.
- **Tier 1 to $10,000 fee:** 48/72 starts climbed. Tier-1 paychecks needed to cover the $90 fee: median **2.0**, range 1-7. Days to pay it: median **63.58**, worst **238.56**.
- **Tier $10,000:** 48/72 starts reached it; 42/72 got a first paycheck. Median day-one to first $10,000 paycheck **108.19 days**, worst **260.16**; median tier start to contest pass 7.81 days, worst 40.89. Paychecks/month while at rung **0.76**; total paychecks 80 ($96,000.00); fees $71,820.00; net cash $24,180.00.
- **Climb medians and worst:** day one to first paycheck at $1,000 **52.65d** (worst 118.63), at $10,000 **108.19d** (worst 260.16), at $25,000 **249.14d** (worst 336.64); $100,000 never reached. Starts with a first paycheck: $1,000 68/72, $10,000 42/72, $25,000 36/72, $100,000 0/72 (starts climbed: 72/48/40/0).
- **Tier $25,000 and stall:** 40/72 starts reached $25,000; 36/72 got a first paycheck at median **249.14 days** from day one (worst 336.64). Paychecks/month while at rung 0.61; total paychecks 72 ($216,000.00); fees $268,000.00; net cash **-$52,000.00**. The climb stalls at $25,000 before $100,000: 0/72 starts reached $100,000 because cash never covers the $1,000 fee after the $25,000 fees drain it, and depth drag is worse at these sizes.

Files: `sweep_out/sequence_tier_ladder_rambo.json`, `sequence_tier_ladder_2026_12_23.py`, this report.
