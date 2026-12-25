# AVAXUSD dip — contest walk, trade shape, risk size, day spread

- Created: 2026-12-21T20:14:39.338621+00:00
- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.
- Tape: `race_bars_back.npz`, 224 days (2026-01-01..2026-08-12). Cost 0.08% round trip, charged once on exit. Same setup: AVAXUSD dip W15 X2.5% P0.25 G5% H60.
- Contest rule: one position at a time, signals in time order; notional = min(tier slot, risk% x balance / 2.5%); target +12% of tier start, floor -3%; floor checked on worst open mark and on realised close; a pass is target before any floor touch. 25k/100k keep the depth fill from the tier check (order qty vs bar AVAXUSD_V; excess at entry high / exit low).

## Contest walk per size (5% risk)

| Size | Start $ | Order rule | Pass | Days | Worst balance $ | Most trades in one day | Final balance $ |
|---|---:|---|---|---:|---:|---:|---:|
| 1k | 1,000 | $1,000 slot, plain fill | PASS | 36.03 | 991.28 | 3 | 1,122.43 |
| 10k | 10,000 | $5,000 slot, plain fill | PASS | 170.31 | 9,956.41 | 3 | 11,289.27 |
| 25k | 25,000 | $5,000 slot, depth fill | FAIL | - | 24,949.69 | 3 | 26,118.12 |
| 100k | 100,000 | $5,000 slot, depth fill | FAIL | - | 99,949.69 | 3 | 101,118.12 |

- 1k result: PASS. Days to pass: 36.0257. Worst balance on the way: $991.28. Most trades in one day: 3.
- 25k: FAIL (FAIL_no_target). Final balance $26,118.12; target $28,000; worst balance $24,949.69.
- 100k: FAIL (FAIL_no_target). Final balance $101,118.12; target $112,000; worst balance $99,949.69.

## Shuffle check (20 day-block shuffles, same rule and seeds)

| Size | Real pass | Real days | Shuffles pass / 20 | Shuffle best days | Shuffle median days | Shuffle worst balance $ |
|---|---|---:|---:|---:|---:|---:|
| 1k | PASS | 36.03 | 6/20 | 27.04 | 98.25 | 949.01 |
| 10k | PASS | 170.31 | 2/20 | 123.31 | 134.72 | 9,629.80 |
| 25k | FAIL | - | 0/20 | - | - | 24,581.60 |
| 100k | FAIL | - | 0/20 | - | - | 99,581.60 |

## Trade shape at $1k, 5% risk (path until pass)

- Trades: 14 (10 wins, 4 losses)
- Average win: $18.35 (1.84%)
- Average loss: -$15.28 (-1.53%)
- Biggest win: $49.20 (4.92%)
- Biggest loss: -$25.80 (-2.58%)
- Longest losing run: 1 trade(s)
- Worst drawdown from peak (marked): $48.78; realised: $26.88
- Full-tape comparison (all 33 non-overlapping setups at $1k): avg win $16.29, avg loss $-12.66, biggest win $49.20, biggest loss $-25.80, longest losing run 2, worst marked drawdown $48.78.

## Risk size at $1k

Primary = contest slot rule (notional capped at the $1,000 slot). Sensitivity = no slot cap (notional = risk% x balance / 2.5%).

| Risk % | Rule | Pass | Days | Worst balance $ | Final balance $ | Trades |
|---:|---|---|---:|---:|---:|---:|
| 2% | slot_cap | PASS | 137.03 | 992.98 | 1,124.84 | 20 |
| 5% | slot_cap | PASS | 36.03 | 991.28 | 1,122.43 | 14 |
| 10% | slot_cap | PASS | 36.03 | 991.28 | 1,122.43 | 14 |
| 5% | no_slot_cap | PASS | 32.01 | 982.30 | 1,151.43 | 8 |
| 10% | no_slot_cap | FAIL | 28.63 | 964.09 | 1,019.24 | 2 |

- Slot-cap rule: fastest to $1,120 is 5%/10% in 36.03 days. No risk size breaks the $970 floor under the slot-cap rule. Without the slot cap, 10% breaks $970 on trade 2 (worst $964.09); 5% then passes in 32.01 days and 2% in 137.03 days.

## Day spread at $1k, 5% risk

- Days with a trade (entry day): 8 (2026-01-19, 2026-01-29, 2026-01-30, 2026-01-31, 2026-02-01, 2026-02-02, 2026-02-05, 2026-02-06)
- Days with closed PnL: 7
- Total PnL: $122.43

| Rank | Date | Day | Daily net $ | Share of total % |
|---:|---|---:|---:|---:|
| 1 | 2026-02-02 | 32 | 42.61 | 34.8 |
| 2 | 2026-01-30 | 29 | 29.94 | 24.4 |
| 3 | 2026-01-31 | 30 | 25.38 | 20.7 |

- Top 3 days together: $97.93 (80.0% of total). Best day: 34.8% of total.
- Top 3 days = 80.0% of total; best day = 34.8% of total; top 3 days do most of the work; gains are concentrated.
