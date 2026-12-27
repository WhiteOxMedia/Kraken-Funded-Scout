# AVAX cushion guard and half-slot reference with goal +12% (Rambo)

- Created: 2026-12-23T01:06:05+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- Current rule: frozen AVAX buy (15m drop 2.5%, 0.625% turn up, $0.10 push), goal +12%, stop -2%, hold 90m, full $1,000 slot baseline. One position, no swap.
- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch. All 263 start days on the continuous tape (2026-01-01..2026-09-20).
- Old goal +5% is in the table only as the old record, not retested here. Unseen half is the old 39-day unseen slice loaded alone (2026-08-13..2026-09-20), with full-tape unseen net/trades/worst, 8 sample starts and all 39 unseen start days.

## 1. Why $990 (said before running)

- The floor is $970. A full $1,000 trade with a 2% stop plus spread loses about $20.35 (2.0349%). $990 is the round line about one full stop loss above the floor: at or below $990, one more full-size stop can take the account to the floor, so cut the slot to half ($500). Above $990, keep the full $1,000 slot.

## 2. Results — all 263 start days

| Version | Goal | Slot rule | Passes /263 | Pass % | Median days | Worst days | Floor touches | Full net $ | Mean net $ | Trades | Unseen net $ | Unseen trades | Unseen 8-start passes/floor | Unseen all-39 passes/floor | Unseen worst $ |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|
| Old record: goal +5% control (not rerun) | 5% | full $1,000 | 170/263 | 64.64% | 75.26 | 137.05 | 6 | $428.95 | $118.00 | 39 | $100.04 | 6 | 0/8 / 0 | 0/39 / 0 | $992.77 |
| Control: full $1,000 slot always | 12% | full $1,000 always | 170/263 | 64.64% | 55.75 | 123.15 | 6 | $445.93 | $119.52 | 39 | $100.04 | 6 | 0/8 / 0 | 0/39 / 0 | $992.77 |
| Cushion guard: half slot at $990 or below | 12% | $1,000 above $990; $500 at $990 or below | 171/263 | 65.02% | 56.25 | 123.15 | 5 | $445.93 | $120.01 | 39 | $100.04 | 6 | 0/8 / 0 | 0/39 / 0 | $992.77 |
| Half slot always ($500) - reference | 12% | $500 always | 156/263 | 59.32% | 138.32 | 196.28 | 0 | $222.96 | $94.95 | 39 | $50.02 | 6 | 0/8 / 0 | 0/39 / 0 | $996.38 |

- Control matches f467c7a goal +12%: 170/263 (64.64%), median 55.75 days, worst 123.15, 6 floors, full net $445.93 on 39 trades, mean net $119.52; unseen +$100.04 on 6 trades, 0/8, all-39 0/39.
- Half-slot reference is for comparison only; it is not a proposed guard.

## 3. Verdict

**Cushion guard: BETTER.**

- Passes 171/263 (65.02%, +1 starts vs control); median 56.25 days; worst 123.15; floor touches 5 (-1); full net $445.93 (+0.00); mean net $120.01 (+0.48); trades 39.
- Slot use on full tape: {'full': 39} trades by size; outcomes {'time': 34, 'stop': 5}.
- Unseen: $100.04 on 6 trades, 8-start 0/8 with 0 floors, all-39 0/39 with 0 floors, worst $992.77.
- **Confidence:** the full-tape start-0 path used {'full': 39} trades by size, so the full-tape net/trades/outcomes are identical to control; the change comes from 4 start path(s) after an earlier loss (see changed starts below). The +1 start / -1 floor edge is small and low-confidence, and the pass share is still only 65.02% (far from 75%).
- Changed starts control -> cushion:
  - 2026-02-03 (day 33): control {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 2, 'net_usd': -20.3485, 'worst_balance': 962.9889} -> cushion {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 4, 'net_usd': -28.0627, 'worst_balance': 963.9972}
  - 2026-02-04 (day 34): control {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 2, 'net_usd': -20.3485, 'worst_balance': 962.9889} -> cushion {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 4, 'net_usd': -28.0627, 'worst_balance': 963.9972}
  - 2026-02-05 (day 35): control {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 2, 'net_usd': -20.3485, 'worst_balance': 962.9889} -> cushion {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 4, 'net_usd': -28.0627, 'worst_balance': 963.9972}
  - 2026-06-06 (day 156): control {'pass': False, 'result': 'FAIL_floor', 'floor': True, 'trades': 2, 'net_usd': -20.3485, 'worst_balance': 969.4398} -> cushion {'pass': True, 'result': 'PASS', 'floor': False, 'trades': 13, 'net_usd': 129.4462, 'worst_balance': 974.5457}
- **Cushion rule:** Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +12%, stop -2%, hold 90 minutes. Use half the $1,000 slot when the balance is $990 or below; use the full $1,000 slot above $990.

## 4. Controls and limits

- AVAXUSD only; real watch-row path; own spread 0.0348%; one position; no swap. Current rule: frozen entry, goal +12%, stop -2%, hold 90m.
- Frozen entry: 15m drop 2.5%, pullback 0.625%, push $0.10, wait cap 90m. All 263 start days on the continuous tape (2026-01-01..2026-09-20).
- Cushion guard: full $1,000 slot while balance > $990; half slot ($500) when balance is $990 or below. Half-slot reference: $500 at all times. Control: full $1,000 at all times.
- Why $990: floor is $970; a full $1,000 stop at -2% plus spread loses about $20.35, so $990 is the round line about one full stop loss above the floor.
- Contest path: start $1,000, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Tape end before target/floor = FAIL_no_target.
- Old goal +5% row is prior record only (f467c7a / 876d76c), not rerun. Unseen half is the old 39-day slice loaded alone: full-tape unseen net/trades/worst, 8 sample starts and all 39 unseen start days.

Files: `sweep_out/sequence_avaxdip_cushion_guard_rambo.json`, `sequence_avaxdip_cushion_guard_2026_12_23.py`, this report.
