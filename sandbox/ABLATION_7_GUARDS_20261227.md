# 7-guard leave-one-out ablation — 2026-12-27 (PAPER ONLY)

Built on `sandbox/replay_funded_tuned_policy_ab_2026_12_25.py`: same 1m tape (N=193866 minutes, 43 coins), same chronological starts (67 primary / 134 robustness), Policy A (12% gross / 9.6% net paycheck at each funded win), fixed 0.97*P floor, entry fee per start, depth cap. No live file or live state was changed.

**$100k tier: INSUFFICIENT_SAMPLE** — paper only, not ranked (baseline 67-start grid: 8/67 contest passes, $0 paychecks, net -$67,000 after $1,000/start fees, 1 floor-ended; see JSON `insufficient_sample: true`). Ranked tiers: $1k, $10k, $25k (3 × starts). Combined ranks use `funded_score.py`: net paychecks after fees → 2+ win streak accounts → floor survival → buffer kept.

**Sanity check of the engine:** with every switch neutral (push 0, no guard, no overnight rule, no exit wait, worth 0, no expiry) the replay reproduces the 2026-12-25 reference exactly: contest passes 36/47/48 and paychecks 41/49/37 on $1k/$10k/$25k, starts67. The negative baseline below comes from the live combination of push +0.25% and the advisory guard, not from the replay engine.

## Keep / Tune / Cut verdicts (one per rule)

| # | Rule | Verdict | Numbers behind it (3-tier sum, starts67 / starts134) |
|---|---|---|---|
| 1 | Survival guard (live = advisory 10% size, trip 0.9% / 4 losses, 4h pause, 0.5x probe) | **KEEP** | Baseline advisory: 28 / 55 paychecks, net -$21,432 / -$42,960, floor survival 83.6% / 86.8%, halves H1/H2 rank 10/6. Blocking current: same paychecks and net, passes 70 vs 73, halves 8/13. OFF / size-down-0.5x: net improves to -$19,704 / -$39,504 but paychecks fall 28→22 and second half collapses to rank 31/32. Higher trip (1.5/2/3%) or shorter pause cuts survival to 64.6–79.7% with no net gain. Keep the advisory version and current 0.9%/4h; do not switch to blocking and do not remove. |
| 2 | Overnight no-buy 20:00–24:00 America/Denver | **KEEP** | 20–24 (baseline): 28 / 55 paychecks, survival 83.6% / 86.8%, halves 10/6. OFF: 31 / 62 paychecks, net +$288 better, but survival drops to 67.0% / 69.5% and second-half rank falls to 22/23. 22–24 is the same as OFF on outcomes (survival 68.9% / 72.9%, H2 23). Keep 20–24. |
| 3 | Same-coin cooldown from last entry (racer path) | **TUNE** | Racer baseline 14 min: 10 / 15 paychecks, net -$23,160 / -$46,800, floor 46/68 (32.4% survival) / 86/124 (30.6%). 60 min: 12 / 19 paychecks, net -$22,104 / -$45,552, floor 35/63 (44.4%) / 61/114 (46.5%), ranks 1/1 on starts67 and 1/2 on starts134 (halves 1/3 and 1/2). 30 min also holds both halves (2/2) but net is slightly worse than baseline (-$23,352). 0 min is the worst (survival 7.7%, 3 paychecks). Tune to 60 min; test 30–60 before any live change. |
| 4 | Push only after +X% above pick (entry = push price/time; unfilled dropped) | **TUNE** | Live +0.25% baseline: 28 / 55 paychecks, net -$21,432 / -$42,960, 62 unfilled. +0.10%: 43 / 88 paychecks, net -$7,032 / -$11,280 (+$14,400 / +$31,680), passes 80/201, survival 81.2% / 84.4%, halves rank 2/1 and 2/1 (best robust). 0%: best net (+$1,608 / +$3,600) but second half rank 5 only. +0.50%: 24 / 47 paychecks, net -$21,816 / -$43,728, 124 unfilled (worst). Tune to +0.10%. |
| 5 | Exit check waits after buy (stops always live; bridge current delays trailing/strategy) | **CUT** | Baseline 0 wait: 28 / 55 paychecks, net -$21,432 / -$42,960, survival 83.6% / 86.8%, halves 10/6. 30 min bridge-current: 25 / 49 paychecks, net -$21,720 / -$43,536, floor 26/84 (69.0% survival; 69.3% on 134), halves 30/25. 15/30 min stops-live: 18/17 paychecks, net ≤ -$22,392, halves 31/27, 32/28. 15 min trailing-delayed has fewer floor ends (89.1% survival) but loses paychecks and halves 29/24. Cut the 30-minute wait (keep exits live from entry); the Part A flag stays at its current default until Anthony approves. |
| 6 | Worth floor base (0 / 0.10 / 0.25 / 0.40, auto-dial clamp 0.10–0.40, weakened-size resize) | **CUT** | All four bases give identical results: 28 / 55 paychecks, net -$21,432 / -$42,960, passes 73 / 144, survival 83.6% / 86.8%, same floor/buffer/dd, ranks 10–14 differ only by list order. On this tape every base entry already pays the pace bar and the live weakened-size cap is 1.0× base, so the guard never resizes. No measurable value; cut/simplify (no live effect expected). |
| 7 | Unfilled-pick expiry (1h / 3h / 6h live / 12h / none) | **KEEP** | 6h baseline: 28 / 55 paychecks, net -$21,432 / -$42,960, survival 83.6% / 86.8%, unfilled 62, halves 10/6. 1h: same paychecks/net, survival 85.1% / 87.1% (+1.5 pt / +0.3 pt), passes 74/147, unfilled 91, halves 16/3 (worse first half). 3h: same as baseline outcomes, unfilled 72, halves 15/11. 12h: survival 73.5% / 75.8%, halves 24/12. None: passes fall to 59/114, survival 78.0% / 79.8%, halves 21/23. Keep 6h; 1h is the only close alternate and is not robust in the first half. |

## Proposed changes for Anthony's approval (none applied live)

- Rule 4: lower the scanner push move from +0.25% to +0.10% (paper re-test first).
- Rule 3: raise the racer same-coin cooldown from 14 to 60 min (or 30; both hold halves).
- Rule 5: remove the 30-minute exit-check wait after a buy (hard stops already live; bridge trailing/strategy hold currently delays exits and is worst on survival).
- Rule 6: remove or set the worth floor base to 0 — no effect on these tiers.
- Rule 1: keep the advisory 10% wiring and 0.9%/4h trip; do not restore blocking.
- Rule 2: keep 20:00–24:00 Denver no-buy. Rule 7: keep 6h unfilled expiry.

## Model notes and limits

- survival guard drawdown modeled from balance peak (% of start); committed survival_guard.py uses (start-balance)/start
- advisory guard = 10% entry size while paused (live wiring); blocking = entry refused while paused; probe 0.5x after clock
- worth floor auto-dial factors neutral 1.0 on tape; effective=clamp(base,.10,.40), base 0=OFF; weakened resize capped 1.0x
- push fills on 1m high >= pick*(1+X%); fill=max(open, threshold); unfilled pick dropped at expiry
- exit wait delays goal/time; hard stop live unless trailing-delayed variant; bridge-current variant delays stop too
- racer path uses live racer active setting (thrust 24m +2.601%, 1h above, 5m down, sp<=2.5%, goal 3.022%, stop 2.671%, hold 1127, cd 14); partial/ladder are none in active setting
- Advisory guard is the committed live wiring; blocking is the old refusal. The committed `survival_guard.py` actually measures drawdown as `(contest_size - balance)/contest_size` (from contest START), not from the balance peak; this ablation uses the requested peak definition. A second run with the committed from-start definition is needed before live tuning.
- Worth-floor auto-dial pace/tide/buffer inputs are live console/account state, not on the replay tape; the ablation uses neutral 1.0 factors, so the effective floor is the base (clamped 0.10–0.40). This is why rule 6 shows no effect here.
- All variants use the same tape, same starts, same Policy A paycheck math and same depth cap. Halves are the first and second half of the tape by start time; `H1` / `H2` are the variant's rank inside that half (1 = best by `funded_score`).

## Full results — scanner-pick path

Columns: passes (`passes/starts`, pass rate), net = lifetime net paychecks after entry fees, pc = paychecks, 2+ = accounts with 2+ funded wins, floor ended / survival, buffer kept = min post-payout buffer (% of P), max DD (% of P), trades/start, unfilled picks (tape total), paused h/start (guard pause hours), rank, H1/H2 half ranks.

### Scanner path — 67 starts (every 2 days) (starts67)

| Rank | Variant | Rule | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Buffer kept | Max DD | Trades/start | Unfilled | Paused h/start | H1 | H2 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `push_0` | 4_push | 94/201 | 46.8% | $1,608 | 46 | 0 | 27/94 | 71.3% | 15.2% | 13.8% | 44.3 | 0 | 49.0 | 1 | 5 |
| 2 | `push_0.1` | 4_push | 80/201 | 39.8% | $-7,032 | 43 | 0 | 15/80 | 81.2% | 15.7% | 14.8% | 39.2 | 30 | 46.4 | 2 | 1 |
| 3 | `guard_off_guard` | 1_guard | 92/201 | 45.8% | $-19,704 | 22 | 0 | 28/92 | 69.6% | 15.0% | 12.8% | 29.0 | 62 | 0.0 | 3 | 31 |
| 4 | `guard_size_down_0.5x` | 1_guard | 92/201 | 45.8% | $-19,704 | 22 | 0 | 28/92 | 69.6% | 15.0% | 12.8% | 29.0 | 62 | 31.3 | 4 | 32 |
| 5 | `overnight_22-24` | 2_overnight | 90/201 | 44.8% | $-21,144 | 31 | 0 | 28/90 | 68.9% | 16.3% | 14.8% | 36.1 | 69 | 43.3 | 5 | 23 |
| 6 | `overnight_off` | 2_overnight | 97/201 | 48.3% | $-21,144 | 31 | 0 | 32/97 | 67.0% | 16.3% | 14.8% | 36.1 | 84 | 41.4 | 6 | 22 |
| 7 | `expiry_1h` | 7_expiry | 74/201 | 36.8% | $-21,432 | 28 | 0 | 11/74 | 85.1% | 15.4% | 14.8% | 38.9 | 91 | 46.6 | 16 | 3 |
| 8 | `guard_current_blocking` | 1_guard | 70/201 | 34.8% | $-21,432 | 28 | 0 | 11/70 | 84.3% | 15.4% | 14.8% | 32.1 | 62 | 42.1 | 8 | 13 |
| 9 | `guard_blocking_clear_recovery` | 1_guard | 70/201 | 34.8% | $-21,432 | 28 | 0 | 11/70 | 84.3% | 15.4% | 14.8% | 32.1 | 62 | 42.1 | 9 | 14 |
| 10 | `baseline_live` | baseline | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 15.4% | 14.8% | 37.3 | 62 | 44.6 | 10 | 6 |
| 11 | `guard_advisory_clear_recovery` | 1_guard | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 15.4% | 14.8% | 37.3 | 62 | 44.6 | 11 | 7 |
| 12 | `worth_0` | 6_worth_floor | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 15.4% | 14.8% | 37.3 | 62 | 44.6 | 12 | 8 |
| 13 | `worth_0.1` | 6_worth_floor | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 15.4% | 14.8% | 37.3 | 62 | 44.6 | 13 | 9 |
| 14 | `worth_0.4` | 6_worth_floor | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 15.4% | 14.8% | 37.3 | 62 | 44.6 | 14 | 10 |
| 15 | `expiry_3h` | 7_expiry | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 15.4% | 14.8% | 37.0 | 72 | 44.0 | 15 | 11 |
| 16 | `expiry_none` | 7_expiry | 59/201 | 29.4% | $-21,432 | 28 | 0 | 13/59 | 78.0% | 15.4% | 14.8% | 23.2 | 11 | 24.8 | 21 | 15 |
| 17 | `guard_advisory_pause1h` | 1_guard | 78/201 | 38.8% | $-21,432 | 28 | 0 | 18/78 | 76.9% | 15.4% | 14.8% | 35.2 | 62 | 12.4 | 18 | 17 |
| 18 | `guard_blocking_pause1h` | 1_guard | 78/201 | 38.8% | $-21,432 | 28 | 0 | 18/78 | 76.9% | 15.4% | 14.8% | 32.6 | 62 | 11.4 | 19 | 18 |
| 19 | `guard_advisory_pause2h` | 1_guard | 73/201 | 36.3% | $-21,432 | 28 | 0 | 17/73 | 76.7% | 15.4% | 14.8% | 34.8 | 62 | 23.2 | 17 | 20 |
| 20 | `guard_blocking_pause2h` | 1_guard | 71/201 | 35.3% | $-21,432 | 28 | 0 | 17/71 | 76.1% | 15.4% | 14.8% | 31.0 | 62 | 20.8 | 20 | 21 |
| 21 | `guard_advisory_trip1.5` | 1_guard | 75/201 | 37.3% | $-21,432 | 28 | 0 | 18/75 | 76.0% | 16.2% | 14.8% | 35.3 | 62 | 36.2 | 23 | 16 |
| 22 | `guard_blocking_trip1.5` | 1_guard | 70/201 | 34.8% | $-21,432 | 28 | 0 | 17/70 | 75.7% | 16.2% | 14.8% | 30.8 | 62 | 34.1 | 22 | 19 |
| 23 | `expiry_12h` | 7_expiry | 68/201 | 33.8% | $-21,432 | 28 | 0 | 18/68 | 73.5% | 15.4% | 14.8% | 36.0 | 46 | 45.9 | 24 | 12 |
| 24 | `guard_advisory_trip2.0` | 1_guard | 69/201 | 34.3% | $-21,432 | 28 | 0 | 23/69 | 66.7% | 16.2% | 14.8% | 30.4 | 62 | 28.7 | 27 | 2 |
| 25 | `guard_blocking_trip2.0` | 1_guard | 65/201 | 32.3% | $-21,432 | 28 | 0 | 23/65 | 64.6% | 16.2% | 14.8% | 27.1 | 62 | 27.4 | 28 | 4 |
| 26 | `exitwait_wait15_trailing_delayed` | 5_exit_wait | 55/201 | 27.4% | $-21,624 | 26 | 0 | 6/55 | 89.1% | 15.4% | 14.8% | 28.2 | 55 | 38.4 | 29 | 24 |
| 27 | `exitwait_wait30_trailing_delayed_bridge_current` | 5_exit_wait | 84/201 | 41.8% | $-21,720 | 25 | 0 | 26/84 | 69.0% | 15.4% | 14.8% | 33.7 | 58 | 44.5 | 30 | 25 |
| 28 | `push_0.5` | 4_push | 51/201 | 25.4% | $-21,816 | 24 | 0 | 4/51 | 92.2% | 15.2% | 14.8% | 34.0 | 124 | 43.5 | 7 | 26 |
| 29 | `guard_advisory_trip3.0` | 1_guard | 88/201 | 43.8% | $-22,104 | 21 | 0 | 26/88 | 70.5% | 16.0% | 12.6% | 31.5 | 62 | 21.0 | 25 | 29 |
| 30 | `guard_blocking_trip3.0` | 1_guard | 84/201 | 41.8% | $-22,104 | 21 | 0 | 26/84 | 69.0% | 16.0% | 12.6% | 29.0 | 62 | 19.5 | 26 | 30 |
| 31 | `exitwait_wait15_stops_live` | 5_exit_wait | 45/201 | 22.4% | $-22,392 | 18 | 0 | 0/45 | 100.0% | 15.4% | 14.8% | 32.3 | 56 | 44.6 | 31 | 27 |
| 32 | `exitwait_wait30_stops_live` | 5_exit_wait | 59/201 | 29.4% | $-22,488 | 17 | 0 | 22/59 | 62.7% | 15.4% | 14.8% | 37.6 | 61 | 49.8 | 32 | 28 |

### Scanner path — 134 starts (every day) (starts134)

| Rank | Variant | Rule | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Buffer kept | Max DD | Trades/start | Unfilled | Paused h/start | H1 | H2 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `push_0` | 4_push | 187/402 | 46.5% | $3,600 | 93 | 0 | 50/187 | 73.3% | 15.2% | 13.8% | 43.9 | 0 | 48.5 | 1 | 5 |
| 2 | `push_0.1` | 4_push | 160/402 | 39.8% | $-11,280 | 88 | 0 | 25/160 | 84.4% | 15.7% | 14.8% | 38.7 | 30 | 46.0 | 2 | 1 |
| 3 | `guard_off_guard` | 1_guard | 184/402 | 45.8% | $-39,504 | 43 | 0 | 57/184 | 69.0% | 15.0% | 12.8% | 28.4 | 62 | 0.0 | 3 | 31 |
| 4 | `guard_size_down_0.5x` | 1_guard | 184/402 | 45.8% | $-39,504 | 43 | 0 | 57/184 | 69.0% | 15.0% | 12.8% | 28.4 | 62 | 30.8 | 4 | 32 |
| 5 | `overnight_22-24` | 2_overnight | 177/402 | 44.0% | $-42,288 | 62 | 0 | 48/177 | 72.9% | 16.3% | 14.8% | 35.5 | 69 | 42.7 | 5 | 22 |
| 6 | `overnight_off` | 2_overnight | 197/402 | 49.0% | $-42,288 | 62 | 0 | 60/197 | 69.5% | 16.3% | 14.8% | 37.0 | 84 | 42.3 | 6 | 23 |
| 7 | `expiry_1h` | 7_expiry | 147/402 | 36.6% | $-42,960 | 55 | 0 | 19/147 | 87.1% | 15.4% | 14.8% | 38.0 | 91 | 45.5 | 16 | 4 |
| 8 | `guard_current_blocking` | 1_guard | 138/402 | 34.3% | $-42,960 | 55 | 0 | 18/138 | 87.0% | 15.4% | 14.8% | 31.1 | 62 | 41.0 | 8 | 13 |
| 9 | `guard_blocking_clear_recovery` | 1_guard | 138/402 | 34.3% | $-42,960 | 55 | 0 | 18/138 | 87.0% | 15.4% | 14.8% | 31.1 | 62 | 41.0 | 9 | 14 |
| 10 | `baseline_live` | baseline | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 15.4% | 14.8% | 36.4 | 62 | 43.6 | 10 | 6 |
| 11 | `guard_advisory_clear_recovery` | 1_guard | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 15.4% | 14.8% | 36.4 | 62 | 43.6 | 11 | 7 |
| 12 | `worth_0` | 6_worth_floor | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 15.4% | 14.8% | 36.4 | 62 | 43.6 | 12 | 8 |
| 13 | `worth_0.1` | 6_worth_floor | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 15.4% | 14.8% | 36.4 | 62 | 43.6 | 13 | 9 |
| 14 | `worth_0.4` | 6_worth_floor | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 15.4% | 14.8% | 36.4 | 62 | 43.6 | 14 | 10 |
| 15 | `expiry_3h` | 7_expiry | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 15.4% | 14.8% | 36.4 | 72 | 43.2 | 15 | 11 |
| 16 | `expiry_none` | 7_expiry | 114/402 | 28.4% | $-42,960 | 55 | 0 | 23/114 | 79.8% | 15.4% | 14.8% | 22.9 | 11 | 24.6 | 23 | 15 |
| 17 | `guard_advisory_trip1.5` | 1_guard | 148/402 | 36.8% | $-42,960 | 55 | 0 | 30/148 | 79.7% | 16.2% | 14.8% | 34.7 | 62 | 35.4 | 19 | 16 |
| 18 | `guard_blocking_trip1.5` | 1_guard | 138/402 | 34.3% | $-42,960 | 55 | 0 | 29/138 | 79.0% | 16.2% | 14.8% | 30.1 | 62 | 33.6 | 18 | 19 |
| 19 | `guard_advisory_pause2h` | 1_guard | 142/402 | 35.3% | $-42,960 | 55 | 0 | 30/142 | 78.9% | 15.4% | 14.8% | 34.9 | 62 | 23.5 | 17 | 20 |
| 20 | `guard_advisory_pause1h` | 1_guard | 155/402 | 38.6% | $-42,960 | 55 | 0 | 33/155 | 78.7% | 15.4% | 14.8% | 34.9 | 62 | 12.5 | 21 | 17 |
| 21 | `guard_blocking_pause1h` | 1_guard | 155/402 | 38.6% | $-42,960 | 55 | 0 | 33/155 | 78.7% | 15.4% | 14.8% | 32.4 | 62 | 11.5 | 22 | 18 |
| 22 | `guard_blocking_pause2h` | 1_guard | 139/402 | 34.6% | $-42,960 | 55 | 0 | 30/139 | 78.4% | 15.4% | 14.8% | 30.8 | 62 | 21.0 | 20 | 21 |
| 23 | `expiry_12h` | 7_expiry | 132/402 | 32.8% | $-42,960 | 55 | 0 | 32/132 | 75.8% | 15.4% | 14.8% | 35.1 | 46 | 45.0 | 24 | 12 |
| 24 | `guard_advisory_trip2.0` | 1_guard | 137/402 | 34.1% | $-42,960 | 55 | 0 | 43/137 | 68.6% | 16.2% | 14.8% | 29.7 | 62 | 28.0 | 27 | 2 |
| 25 | `guard_blocking_trip2.0` | 1_guard | 127/402 | 31.6% | $-42,960 | 55 | 0 | 44/127 | 65.4% | 16.2% | 14.8% | 26.3 | 62 | 26.6 | 28 | 3 |
| 26 | `exitwait_wait15_trailing_delayed` | 5_exit_wait | 108/402 | 26.9% | $-43,344 | 51 | 0 | 12/108 | 88.9% | 15.4% | 14.8% | 28.1 | 55 | 38.7 | 29 | 24 |
| 27 | `exitwait_wait30_trailing_delayed_bridge_current` | 5_exit_wait | 166/402 | 41.3% | $-43,536 | 49 | 0 | 51/166 | 69.3% | 15.4% | 14.8% | 33.0 | 58 | 43.9 | 30 | 25 |
| 28 | `push_0.5` | 4_push | 96/402 | 23.9% | $-43,728 | 47 | 0 | 7/96 | 92.7% | 15.2% | 14.8% | 33.5 | 124 | 43.1 | 7 | 26 |
| 29 | `guard_advisory_trip3.0` | 1_guard | 175/402 | 43.5% | $-44,304 | 41 | 0 | 52/175 | 70.3% | 16.0% | 12.6% | 30.8 | 62 | 20.5 | 26 | 29 |
| 30 | `guard_blocking_trip3.0` | 1_guard | 167/402 | 41.5% | $-44,304 | 41 | 0 | 51/167 | 69.5% | 16.0% | 12.6% | 28.6 | 62 | 19.2 | 25 | 30 |
| 31 | `exitwait_wait15_stops_live` | 5_exit_wait | 88/402 | 21.9% | $-44,976 | 34 | 0 | 2/88 | 97.7% | 15.4% | 14.8% | 31.5 | 56 | 43.6 | 31 | 27 |
| 32 | `exitwait_wait30_stops_live` | 5_exit_wait | 115/402 | 28.6% | $-45,168 | 32 | 0 | 43/115 | 62.6% | 15.4% | 14.8% | 36.6 | 61 | 48.8 | 32 | 28 |

## Full results — racer path

Racer path = live racer active setting on the same tape/starts: thrust 24m +2.601%, 1h above, 5m down, spread <=2.5%, goal +3.022%, stop -2.671%, hold 1127m, all hours, cooldown 14 (baseline). Partial/ladder are `none` in the active setting. Rules 2, 4, 6, 7 act on scanner picks only; rule 3 is tested by itself here. No survival guard is modeled on the racer path (racer does not call it).

### Racer path — 67 starts (starts67)

| Rank | Variant | Rule | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Buffer kept | Max DD | Trades/start | Unfilled | Paused h/start | H1 | H2 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `cooldown_60` | 3_cooldown | 63/201 | 31.3% | $-22,104 | 12 | 2 | 35/63 | 44.4% | 15.0% | 19.6% | 42.5 | 0 | 0.0 | 1 | 3 |
| 2 | `baseline_live` | baseline | 68/201 | 33.8% | $-23,160 | 10 | 5 | 46/68 | 32.4% | 15.1% | 21.3% | 39.1 | 0 | 0.0 | 3 | 1 |
| 3 | `cooldown_30` | 3_cooldown | 70/201 | 34.8% | $-23,352 | 8 | 1 | 38/70 | 45.7% | 15.5% | 29.2% | 43.9 | 0 | 0.0 | 2 | 2 |
| 4 | `cooldown_0` | 3_cooldown | 65/201 | 32.3% | $-23,832 | 3 | 0 | 60/65 | 7.7% | 17.5% | 20.4% | 34.9 | 0 | 0.0 | 4 | 4 |

### Racer path — 134 starts (starts134)

| Rank | Variant | Rule | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Buffer kept | Max DD | Trades/start | Unfilled | Paused h/start | H1 | H2 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `cooldown_60` | 3_cooldown | 114/402 | 28.4% | $-45,552 | 19 | 3 | 61/114 | 46.5% | 15.0% | 19.6% | 40.5 | 0 | 0.0 | 1 | 2 |
| 2 | `cooldown_30` | 3_cooldown | 125/402 | 31.1% | $-46,320 | 11 | 1 | 67/125 | 46.4% | 15.5% | 29.2% | 41.3 | 0 | 0.0 | 2 | 3 |
| 3 | `baseline_live` | baseline | 124/402 | 30.9% | $-46,800 | 15 | 7 | 86/124 | 30.6% | 15.1% | 21.3% | 35.9 | 0 | 0.0 | 3 | 1 |
| 4 | `cooldown_0` | 3_cooldown | 120/402 | 29.9% | $-47,760 | 5 | 0 | 112/120 | 6.7% | 15.7% | 20.4% | 32.2 | 0 | 0.0 | 4 | 4 |

## Per-tier detail

The JSON file (`sandbox/ablation_7_guards_20261227.json`) keeps every row: per tier ($1k/$10k/$25k/$100k), per grid, per half, with all metrics and the `funded_score` key. The $100k baseline row is marked `insufficient_sample: true`.

## Test status (same day)

- `python test_survival_guard.py` — PASS
- `python test_push_after_move_20261227.py` — 34 passed, 0 failed
- `python test_funded_system.py` — 76 passed, 0 failed
- CI: `test_onewriter.py` 17/0, `test_contestselect.py` 11/0, `test_ledgerowner.py` 6/0, `test_funded_system.py` 76/0
- `python test_part_a_fixes_20261227.py` — PASS (Part A tests)
