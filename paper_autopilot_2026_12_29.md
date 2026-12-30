# Paper auto-pilot-in-the-sim study (2026-12-29) - PAPER ONLY

No live change. No restart. No phone pushes. Little Brother untouched. Every record has `paper:true`, `sent:false`, `phone_push:false`.

## Plain English summary
- Fixed baselines from the prior paper study: current stack (rules 1,2,3,4,6 ON, rule 5 OFF, cushion 20%) **8128.03 days**; all rules off **3425.85 days**; cushion 40% **7655.04 days**.
- Auto-pilot **cautious**: median path **20749.52 days** to first funded $100k paycheck (p10 17492.72, p90 20831.80; median came from path 2); pooled ladder 19445.68 days; adds 12621.49 days vs fixed current stack; pooled net $28553.10; failing rungs pooled: 100k.
  - Tuner activity: 373886 checkpoints, 208654 switches; field changes {'cushion': 2074, 'rule1': 2885, 'rule2': 696, 'rule3': 63366, 'rule4': 0, 'rule5_btc': 139633}; risky/fragile settings used: rule1_off, cushion_50, btc_block_1p0, btc_block_1p5, btc_block_4h.
- Auto-pilot **free_rein**: median path **15942.37 days** to first funded $100k paycheck (p10 13686.83, p90 16264.51; median came from path 1); pooled ladder 14851.56 days; adds 7814.34 days vs fixed current stack; pooled net $18165.47; failing rungs pooled: 100k.
  - Tuner activity: 375569 checkpoints, 262766 switches; field changes {'cushion': 79, 'rule1': 5803, 'rule2': 876, 'rule3': 136187, 'rule4': 0, 'rule5_btc': 194733}; risky/fragile settings used: rule1_off, cushion_50, btc_block_1p0, btc_block_1p5, btc_block_4h.
- Auto-pilot **locked_floor**: median path **18002.51 days** to first funded $100k paycheck (p10 15129.70, p90 19881.08; median came from path 3); pooled ladder 17752.92 days; adds 9874.48 days vs fixed current stack; pooled net $30990.21; failing rungs pooled: 100k.
  - Tuner activity: 325328 checkpoints, 171083 switches; field changes {'cushion': 91, 'rule1': 6408, 'rule2': 932, 'rule3': 0, 'rule4': 0, 'rule5_btc': 168375}; risky/fragile settings used: rule1_off, cushion_50, btc_block_1p0, btc_block_1p5, btc_block_4h.

### Which changes helped and which cost days (from fixed prior study and observed tuner use)
- cushion_30: fixed-study days 7724.07 (saves 403.96 days vs current stack).
- cushion_40: fixed-study days 7655.04 (saves 472.99 days vs current stack).
- cushion_50: fixed-study days 7679.88 (saves 448.15 days vs current stack); FAILS rung(s) 1k (fragile on break-even).
- rule2_off: fixed-study days 7917.74 (saves 210.29 days vs current stack).
- rule3_off: fixed-study days 5857.23 (saves 2270.80 days vs current stack).
- rule1_off: fixed-study days 7650.85 (saves 477.18 days vs current stack); FAILS rung(s) 1k (fragile on break-even).
- rule4_off: fixed-study days 5621.99 (saves 2506.04 days vs current stack); FAILS rung(s) 1k (fragile on break-even).
- btc_block_1p0: fixed-study days 12085.15 (adds 3957.12 days vs current stack); FAILS rung(s) 10k,100k (fragile on break-even).
- btc_block_1p5: fixed-study days 10229.81 (adds 2101.78 days vs current stack); FAILS rung(s) 10k,100k (fragile on break-even).
- btc_block_4h: fixed-study days 653960.24 (adds 645832.21 days vs current stack); FAILS rung(s) 100k (fragile on break-even).
- btc_halve_1p0: fixed-study days 10178.50 (adds 2050.47 days vs current stack); FAILS rung(s) 1k,10k,100k (fragile on break-even).

### What a live auto-pilot should be allowed to change and what it should never change
- **Allow (only these):** rule 1 cushion risk between 20%, 30% and 40% (fixed 30% saves 403.96 days, 40% saves 472.99 days and both clear every break-even rung); optionally rule 2 (fixed off saves 210.29 days and clears every rung, but 1k pass drops from 38.84% to 29.09%); keep rule 5 BTC modes OFF. One field at a time with a clear-margin gate, or a locked-floor bounded grid, is the safe pattern.
- **Never allow:** turning rule 1 OFF (fails 1k break-even at 15.22% vs 17.35% needed), turning rule 4 OFF (fails 1k badly: 5.76% pass and floor survival collapses; it adds 2,506.04 days elsewhere but breaks the 1k rung), cushion 50% (fails 1k at 17.07% vs 17.35%), any 5b BTC filter/halve variant (block 1h -1.0% and -1.5% fail 10k/100k, 4h EMA trend reaches 653,960 days and fails 100k; halve fails 1k/10k/100k), or the 5a coin filter (fails 1k/100k). Never let free rein stack several of these at once. Rule 6 has no effect in this single-slot engine.
- **Rule 3 (break-even stop):** fixed off saves 2,270.80 days and clears every rung in the paper test, but it is stop handling protection; keep it protected unless Anthony explicitly accepts the trade-off. The locked-floor version protects rules 3 and 4 by construction.

## Setup and method
- Start every run on the current live stack: rules 1, 2, 3, 4, 6 ON; rule 5 OFF; cushion 20%.
- Same engine and cost model as `paper_rules_tune_2026_12_29`: one whole $5,000 slot cash-capped, contest no entry fees, measured per-coin round-trip cost (mean 0.3385%) charged half on entry and half on exit, goal +5.0%, stop -2.90%, hold 240m, bank at goal, 138 daily starts per tier, all 54 pairs, 8x bootstrap cap.
- Break-even pass rates: 1k 17.35%, 10k 18.77%, 25k 19.07%, 100k 29.72%.
- Tuner grid: cushion 20/30/40/50%; each of rules 1,2,3,4 on/off; rule 5 BTC modes off, block 1h < -1.0%, block 1h < -1.5%, 4h EMA20<EMA50 trend, halve size on 1h < -1.0%; rule 6 ON. Grid size 320 (locked floor 80).
- Checkpoints: every 200 resolved paper picks on that tier (checkpoint minute = resolution minute + 1; all picks resolved strictly before that minute; ties at the same resolution minute included) and a new contest attempt (reset) starts on the current stack.
- Paper picks and causal scoring: every scanner signal on the tier tape is paper-graded at the signal price: goal +5.0%, stop -2.90%, hold 240m, stop checked before goal on the same bar, fill min/max(open, threshold), round-trip fee charged half entry/half exit (2*half_fee); rule-3 variant graded separately (trigger high>=entry*1.025, stop becomes entry*1.0034 from next bar); pick available to tuner only at max(default resolution, rule3 resolution), strictly before checkpoint minute.
- Tuner scoring: recent last-200 resolved picks strictly before checkpoint; candidate score = intended dollar size at current balance under candidate rules 1/2 and cushion x sum of net pick returns with candidate rule3 outcome and rule5 BTC block/halve applied.
- Cautious gate: must beat current score by max(10% of |current score|, 0.2% of current intended size); one field change only.
- Paths: 5 independent seeded paths per version; 4 bootstrap runs per unresolved attempt per path (20 total per unresolved attempt); sha256('2026-12-29|tier|start_day|run_idx|autopilot|path')[:16]. Deterministic original-tape + real-extension phase is identical across paths; paths differ only in random 5-day block bootstrap draws of unresolved attempts.

## Days to first funded $100k paycheck by path (spread)
| Version | Path | Ladder days to first funded $100k | Net $ | Failing rungs | All rungs clear |
|---|---:|---:|---:|---|---|
| cautious | 0 | 19761.35 | 26979.92 | 100k | False |
| cautious | 1 | 20803.00 | 25575.36 | 100k | False |
| cautious | 2 | 20749.52 | 33662.40 | 100k | False |
| cautious | 3 | 20851.01 | 32058.96 | 100k | False |
| cautious | 4 | 15980.29 | 25909.16 | 100k | False |
| free_rein | 0 | 16164.18 | 21099.57 | 100k | False |
| free_rein | 1 | 15942.37 | 16742.91 | 100k | False |
| free_rein | 2 | 14579.45 | 19334.86 | 100k | False |
| free_rein | 3 | 16331.40 | 19945.97 | 100k | False |
| free_rein | 4 | 13091.76 | 14722.38 | 100k | False |
| locked_floor | 0 | 20191.97 | 37548.89 | 100k | False |
| locked_floor | 1 | 14674.35 | 27562.45 | 100k | False |
| locked_floor | 2 | 19414.74 | 31302.87 | 100k | False |
| locked_floor | 3 | 18002.51 | 34117.31 | 100k | False |
| locked_floor | 4 | 15812.73 | 26513.90 | 100k | False |

| Version | Median days | P10 days | P90 days | Min | Max | Median from path | Pooled ladder days | Pooled net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cautious | 20749.52 | 17492.72 | 20831.80 | 15980.29 | 20851.01 | 2 | 19445.68 | 28553.10 |
| free_rein | 15942.37 | 13686.83 | 16264.51 | 13091.76 | 16331.40 | 1 | 14851.56 | 18165.47 |
| locked_floor | 18002.51 | 15129.70 | 19881.08 | 14674.35 | 20191.97 | 3 | 17752.92 | 30990.21 |

How the paths differ: All 5 paths share the identical deterministic original-tape + real-extension phase. Paths differ only in the seeded 5-day block bootstrap continuation of unresolved attempts: each path p uses seed sha256('2026-12-29|tier|start_day|run_idx|autopilot|p')[:16] with 4 runs per unresolved attempt per path, so the draws of 5-day blocks differ by path.

## Per version and per tier (pooled across 5 paths x 4 runs = 20 continuations per unresolved)
| Version | Tier | Pass % | Margin over BE pt | Floor survival % | Floor hit % | Cap unres % | Cap flag >1% | Median days to pass | Days on rung | Days to first funded $100k | Net $ | Clears BE |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| cautious | 1k | 20.80 | +3.45 | 20.80 | 79.20 | 0.00 | no | 15.58 | 224.20 | 19445.68 | 28553.10 | True |
| cautious | 10k | 29.31 | +10.54 | 29.31 | 70.69 | 0.00 | no | 55.76 | 849.80 | 19445.68 | 28553.10 | True |
| cautious | 25k | 32.14 | +13.07 | 32.14 | 67.86 | 0.00 | no | 84.76 | 1028.06 | 19445.68 | 28553.10 | True |
| cautious | 100k | 11.49 | -18.23 | 23.55 | 76.45 | 12.07 | YES | 458.76 | 17343.62 | 19445.68 | 28553.10 | False |
| free_rein | 1k | 31.30 | +13.96 | 31.30 | 68.70 | 0.00 | no | 20.85 | 204.10 | 14851.56 | 18165.47 | True |
| free_rein | 10k | 33.41 | +14.64 | 33.41 | 66.59 | 0.00 | no | 49.79 | 687.41 | 14851.56 | 18165.47 | True |
| free_rein | 25k | 40.76 | +21.69 | 40.76 | 59.24 | 0.00 | no | 91.76 | 898.07 | 14851.56 | 18165.47 | True |
| free_rein | 100k | 15.43 | -14.28 | 27.32 | 72.68 | 11.88 | YES | 463.26 | 13061.98 | 14851.56 | 18165.47 | False |
| locked_floor | 1k | 31.45 | +14.10 | 31.45 | 68.55 | 0.00 | no | 17.36 | 176.49 | 17752.92 | 30990.21 | True |
| locked_floor | 10k | 27.46 | +8.70 | 27.46 | 72.54 | 0.00 | no | 58.89 | 945.18 | 17752.92 | 30990.21 | True |
| locked_floor | 25k | 33.33 | +14.26 | 33.33 | 66.67 | 0.00 | no | 95.54 | 1105.07 | 17752.92 | 30990.21 | True |
| locked_floor | 100k | 10.76 | -18.95 | 18.08 | 81.92 | 7.32 | YES | 384.46 | 15526.18 | 17752.92 | 30990.21 | False |

## Comparison against fixed settings
| Setup | Days to first funded $100k | Net $ | Failing rungs | Notes |
|---|---:|---:|---|---|
| fixed current_stack | 8128.03 | 4458.95 | none | prior fixed study |
| fixed baseline_all_off | 3425.85 | -3459.66 | none | prior fixed study |
| fixed cushion_40 | 7655.04 | 3995.20 | none | prior fixed study |
| autopilot cautious (median path) | 20749.52 | 26979.92 | 100k | p10-p90 17492.72-20831.80, median path 2 |
| autopilot cautious (pooled ladder) | 19445.68 | 28553.10 | 100k | saves -11317.65 days vs fixed current stack |
| autopilot free_rein (median path) | 15942.37 | 19334.86 | 100k | p10-p90 13686.83-16264.51, median path 1 |
| autopilot free_rein (pooled ladder) | 14851.56 | 18165.47 | 100k | saves -6723.53 days vs fixed current stack |
| autopilot locked_floor (median path) | 18002.51 | 31302.87 | 100k | p10-p90 15129.70-19881.08, median path 3 |
| autopilot locked_floor (pooled ladder) | 17752.92 | 30990.21 | 100k | saves -9624.89 days vs fixed current stack |

## Tuner activity and settings actually used
| Version | Checkpoints | Switches | Field changes (cushion/rule1/rule2/rule3/rule4/rule5_btc) | % time rule1 off | % time rule2 off | % time rule3 off | % time rule4 off | % time cushion 50 | % time BTC filters/halve | Slow/fragile settings used |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| cautious | 373886 | 208654 | 2074/2885/696/63366/0/139633 | 2.00 | 0.42 | 53.51 | 0.00 | 0.65 | 73.02 | rule1_off, cushion_50, btc_block_1p0, btc_block_1p5, btc_block_4h |
| free_rein | 375569 | 262766 | 79/5803/876/136187/0/194733 | 9.13 | 0.67 | 57.56 | 0.00 | 0.03 | 72.28 | rule1_off, cushion_50, btc_block_1p0, btc_block_1p5, btc_block_4h |
| locked_floor | 325328 | 171083 | 91/6408/932/0/0/168375 | 9.05 | 0.96 | 0.00 | 0.00 | 0.05 | 73.67 | rule1_off, cushion_50, btc_block_1p0, btc_block_1p5, btc_block_4h |

Cushion/time shares in detail (percent of tuner checkpoints):
- cautious: cushion 20/30/40/50 = 96.11/1.95/1.30/0.65%; BTC off/1p0/1p5/4h/halve = 26.98/13.42/1.33/58.27/0.00%; change detail {'chg_rule1_on_to_off': 2420, 'chg_rule2_on_to_off': 673, 'chg_rule3_on_to_off': 32325, 'chg_btc_off_to_block_1p0': 3002, 'chg_rule3_off_to_on': 31041, 'chg_btc_block_1p0_to_block_4h': 17715, 'chg_btc_block_4h_to_off': 43562, 'chg_btc_off_to_block_4h': 45297, 'chg_btc_block_4h_to_block_1p0': 19492, 'chg_rule1_off_to_on': 465, 'chg_btc_block_4h_to_block_1p5': 1936, 'chg_btc_block_1p5_to_block_4h': 1872, 'chg_cushion_20_to_40': 427, 'chg_btc_block_1p0_to_off': 6083, 'chg_rule2_off_to_on': 23, 'chg_btc_block_1p5_to_off': 262, 'chg_cushion_20_to_30': 476, 'chg_cushion_20_to_50': 313, 'chg_cushion_50_to_20': 240, 'chg_cushion_30_to_20': 280, 'chg_cushion_40_to_20': 294, 'chg_cushion_30_to_50': 18, 'chg_cushion_30_to_40': 16, 'chg_cushion_40_to_50': 10, 'chg_btc_off_to_block_1p5': 279, 'chg_btc_block_1p0_to_block_1p5': 63, 'chg_btc_block_1p5_to_block_1p0': 70}.
- free_rein: cushion 20/30/40/50 = 99.97/0.00/0.00/0.03%; BTC off/1p0/1p5/4h/halve = 27.72/19.37/3.52/49.39/0.00%; change detail {'chg_rule1_on_to_off': 3905, 'chg_rule3_on_to_off': 69448, 'chg_cushion_20_to_50': 77, 'chg_rule1_off_to_on': 1898, 'chg_rule2_on_to_off': 838, 'chg_cushion_50_to_20': 2, 'chg_rule3_off_to_on': 66739, 'chg_btc_off_to_block_1p0': 11395, 'chg_btc_block_1p0_to_off': 16589, 'chg_btc_off_to_block_1p5': 2037, 'chg_btc_off_to_block_4h': 50056, 'chg_btc_block_4h_to_block_1p0': 28624, 'chg_btc_block_4h_to_off': 46311, 'chg_btc_block_1p0_to_block_4h': 26701, 'chg_btc_block_1p0_to_block_1p5': 1597, 'chg_btc_block_4h_to_block_1p5': 3998, 'chg_rule2_off_to_on': 38, 'chg_btc_block_1p5_to_off': 2033, 'chg_btc_block_1p5_to_block_1p0': 3017, 'chg_btc_block_1p5_to_block_4h': 2375}.
- locked_floor: cushion 20/30/40/50 = 99.95/0.00/0.00/0.05%; BTC off/1p0/1p5/4h/halve = 26.33/18.89/3.63/51.15/0.00%; change detail {'chg_rule1_on_to_off': 4192, 'chg_cushion_20_to_50': 87, 'chg_rule1_off_to_on': 2216, 'chg_rule2_on_to_off': 863, 'chg_btc_off_to_block_1p0': 9370, 'chg_btc_block_1p0_to_off': 12903, 'chg_btc_block_1p0_to_block_4h': 23373, 'chg_btc_block_4h_to_off': 41092, 'chg_btc_off_to_block_1p5': 1673, 'chg_btc_off_to_block_4h': 43437, 'chg_btc_block_4h_to_block_1p0': 24098, 'chg_cushion_50_to_20': 4, 'chg_btc_block_1p0_to_block_1p5': 1248, 'chg_rule2_off_to_on': 69, 'chg_btc_block_4h_to_block_1p5': 4250, 'chg_btc_block_1p5_to_off': 1769, 'chg_btc_block_1p5_to_block_1p0': 2379, 'chg_btc_block_1p5_to_block_4h': 2783}.

## Cap-unresolved flags (anything over 1%)
- cautious tier 100k scope single_path path 0: cap-unresolved 9.60% (flagged).
- cautious tier 100k scope single_path path 1: cap-unresolved 11.41% (flagged).
- cautious tier 100k scope single_path path 2: cap-unresolved 13.04% (flagged).
- cautious tier 100k scope single_path path 3: cap-unresolved 15.22% (flagged).
- cautious tier 100k scope single_path path 4: cap-unresolved 11.05% (flagged).
- cautious tier 100k scope pooled path None: cap-unresolved 12.07% (flagged).
- free_rein tier 100k scope single_path path 0: cap-unresolved 11.23% (flagged).
- free_rein tier 100k scope single_path path 1: cap-unresolved 11.41% (flagged).
- free_rein tier 100k scope single_path path 2: cap-unresolved 12.32% (flagged).
- free_rein tier 100k scope single_path path 3: cap-unresolved 14.67% (flagged).
- free_rein tier 100k scope single_path path 4: cap-unresolved 9.78% (flagged).
- free_rein tier 100k scope pooled path None: cap-unresolved 11.88% (flagged).
- locked_floor tier 100k scope single_path path 0: cap-unresolved 6.34% (flagged).
- locked_floor tier 100k scope single_path path 1: cap-unresolved 7.79% (flagged).
- locked_floor tier 100k scope single_path path 2: cap-unresolved 7.43% (flagged).
- locked_floor tier 100k scope single_path path 3: cap-unresolved 7.79% (flagged).
- locked_floor tier 100k scope single_path path 4: cap-unresolved 7.25% (flagged).
- locked_floor tier 100k scope pooled path None: cap-unresolved 7.32% (flagged).

## Fixed prior-study change effects (for attribution)
| Change | Fixed days | Days saved vs current | Failing rungs | Clears BE |
|---|---:|---:|---|---|
| rule1_off | 7650.85 | 477.18 | 1k | False |
| rule2_off | 7917.74 | 210.29 | none | True |
| rule3_off | 5857.23 | 2270.80 | none | True |
| rule4_off | 5621.99 | 2506.04 | 1k | False |
| cushion_30 | 7724.07 | 403.96 | none | True |
| cushion_40 | 7655.04 | 472.99 | none | True |
| cushion_50 | 7679.88 | 448.15 | 1k | False |
| btc_block_1p0 | 12085.15 | -3957.12 | 10k,100k | False |
| btc_block_1p5 | 10229.81 | -2101.78 | 10k,100k | False |
| btc_block_4h | 653960.24 | -645832.21 | 100k | False |
| btc_halve_1p0 | 10178.50 | -2050.47 | 1k,10k,100k | False |

## Checks and partial-work note
- Complete: True; deterministic starts 138/138; bootstrap tasks 20220/20220.
- Complete cells: 12/12; incomplete cells: 0.
- Paper-only: no live orders, no phone pushes, no live settings changed by this study; all records paper:true, sent:false, phone_push:false.

