# 100k rung cap extension under both contest rules - 2026-12-29 (PAPER ONLY)

Paper only. No live change. No rule change. Old files kept as records. Every data row has `paper:true`, `sent:false`, `phone_push:false`.

**VOID note:** Any ladder comparison built on the old 1k figure 49.28% is VOID because that figure used goal +5.0% / stop -2.6% / hold 240m, not the live rule. The live rule is autopilot setting `4ceb5811`: goal +3.022%, stop -2.671%, hold 1127 min, sizes 25%/50%/20%/5%. The prior `paper_extension_bootstrap_liverule_2026_12_29_report.md` and its ladder JSON carry the VOID marker.

**Method (unchanged from prior extension):** fixed real-bar snapshot to 2026-12-29 18:10 UTC (1,014 bars); 5 whole original days per block; 134 block starts; 20 runs per unfinished attempt; same seeds per tier/start/run; deterministic outcomes before bootstrap repeated in all 20 runs. Only the 100k cap is changed: try 8× tape first, then 12× tape from each attempt start for a rule only if its 8× cap-unresolved share is still 1% or more.

## 100k cap results by rule

| Rule | Cap | Attempt-runs | Pass share | Floor share | Cap-unresolved share | Median days to pass | Gap to 29.72% break-even (points) | Selected? |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| live | 8x | 2760 | 24.67% (681/2760) | 75.33% | 0.00% | 128.76 | -5.04 | YES |
| solved_slot | 8x | 2760 | 80.65% (2226/2760) | 18.62% | 0.72% | 281.73 | +50.94 | YES |

- **live selected cap:** 8x. Cap-unresolved 0.00% (under 1%).
- Validation of original tape at 100k (live) against prior run: True ([0, 2, 136] vs [0, 2, 136]).
- **solved_slot selected cap:** 8x. Cap-unresolved 0.72% (under 1%).
- Validation of original tape at 100k (solved_slot) against prior run: True ([0, 0, 138] vs [0, 0, 138]).

## Final ladders from $1k to funded $100k first check

Funded side kept: 1k 42%/2.90%; 10k 42%/2.90%; 25k 40%/2.90%; 100k 100%/2.90%. Only 100k numbers with cap-unresolved under 1% are used. 1k, 10k, 25k use the prior 4x extension numbers (cap-unresolved 0.00%). Formula as before: attempts = `1/(p × q1)`; days on rung = `dc/(p × q1) + c1/q1`; net external cash = fees − net check `N`; positive cash put in, negative cash received.

### Rule set: live

| Tier | Contest setting | p | dc days | Days on rung | Fees paid | Net external cash | Break-even | Clears? | Basis |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 1k | live: goal +3.022%, stop -2.671%, hold 1127m, 25% size, 1 slot(s), $5,000 cap | 29.09% | 60.00 | 542.17 | $166.43 | $70.43 | 17.35% | YES | measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%) |
| 10k | live: goal +3.022%, stop -2.671%, hold 1127m, 50% size, 2 slot(s), $5,000 cap | 23.59% | 12.62 | 310.74 | $1,504.46 | $544.46 | 18.77% | YES | measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%) |
| 25k | live: goal +3.022%, stop -2.671%, hold 1127m, 20% size, 5 slot(s), $5,000 cap | 15.00% | 40.29 | 1044.44 | $5,609.76 | $3,209.76 | 19.07% | NO | measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%) |
| 100k | live: goal +3.022%, stop -2.671%, hold 1127m, 5% size, 20 slot(s), $5,000 cap | 24.67% | 128.76 | 2368.92 | $17,477.97 | $7,877.97 | 29.72% | NO | measured extension at 8x cap (cap-unresolved 0.00%) |

| Path from $1k | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |
|---|---|---:|---:|---:|---:|---|
| to $10k challenge (next rung) | 1k | 542.17 | $166.43 | $96.00 | $70.43 | measured |
| to $25k challenge (next rung) | 1k+10k | 852.91 | $1,670.89 | $1,056.00 | $614.89 | measured |
| to $100k challenge (next rung) | 1k+10k+25k | 1897.35 | $7,280.65 | $3,456.00 | $3,824.65 | measured |
| to funded $100k first net check | 1k+10k+25k+100k | 4266.27 | $24,758.62 | $13,056.00 | $11,702.62 | measured |

**Bottleneck rung:** **100k** at 2368.92 days on the rung, contest pass 24.67%, net external cash $7,877.97.
**Clearance:** not every rung clears: 25k fails by 4.07 points; 100k fails by 5.04 points.

### Rule set: solved_slot

| Tier | Contest setting | p | dc days | Days on rung | Fees paid | Net external cash | Break-even | Clears? | Basis |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 1k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 20.65% | 1.47 | 60.09 | $234.46 | $138.46 | 17.35% | YES | measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%) |
| 10k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 51.30% | 19.44 | 249.16 | $691.67 | $-268.33 | 18.77% | YES | measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%) |
| 25k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 81.20% | 64.80 | 408.99 | $1,036.34 | $-1,363.66 | 19.07% | YES | measured extension at 4x cap (prior liverule run; cap-unresolved 0.00%) |
| 100k | solved slot: one whole $5,000 slot (cash-capped), goal +5.0%, stop 2.90%, hold 240m | 80.65% | 281.73 | 1624.94 | $5,347.03 | $-4,252.97 | 29.72% | YES | measured extension at 8x cap (cap-unresolved 0.72%) |

| Path from $1k | Rungs | Expected days | Fees paid | Checks received | Net external cash | Basis |
|---|---|---:|---:|---:|---:|---|
| to $10k challenge (next rung) | 1k | 60.09 | $234.46 | $96.00 | $138.46 | measured |
| to $25k challenge (next rung) | 1k+10k | 309.25 | $926.13 | $1,056.00 | $-129.87 | measured |
| to $100k challenge (next rung) | 1k+10k+25k | 718.24 | $1,962.47 | $3,456.00 | $-1,493.53 | measured |
| to funded $100k first net check | 1k+10k+25k+100k | 2343.18 | $7,309.50 | $13,056.00 | $-5,746.50 | measured |

**Bottleneck rung:** **100k** at 1624.94 days on the rung, contest pass 80.65%, net external cash $-4,252.97.
**Clearance:** every rung clears its own break-even.

## Headline per rule
- **live:** 100k at 8x cap: pass 24.67% (681/2760), floor 75.33%, cap-unresolved 0.00%, median 128.76 days, gap to 29.72% break-even -5.04 points; ladder to funded $100k first check 4266.27 days, net external cash $11,702.62, bottleneck 100k.
- **solved_slot:** 100k at 8x cap: pass 80.65% (2226/2760), floor 18.62%, cap-unresolved 0.72%, median 281.73 days, gap to 29.72% break-even +50.94 points; ladder to funded $100k first check 2343.18 days, net external cash $-5,746.50, bottleneck 100k.
