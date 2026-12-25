# Frozen AVAX rule from every start day + two exit goals (Rambo)

- Created: 2026-12-23T00:58:18+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.
- Frozen entry: 15-minute drop of 2.5%, 1m close turns up 0.625% from the low, watch row priced with AVAX spread 0.0348%, push figure $0.10 at $1,000, wait cap 90 minutes, enter at push price. Full $1,000 slot, one position, no swap.
- Fixed exit: stop -2%, hold 90 minutes (timeout at close). Only goal changes: current +5% vs alternative +12%.
- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch.
- **Start days used: 263** (every day on the continuous tape, 2026-01-01..2026-09-20). A start day uses rows added at or after its start minute; if the tape ends before target or floor, it is FAIL_no_target.

## 1. Full-tape results — both exits

| Exit | Starts | Passes | Pass % | Median days to pass | Worst days to pass | Best net $ | Worst net $ | Mean net $ | Floor touches | Full-tape trades | Median trades/start | Goal/stop/time outcomes | Full-tape net $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| Current exit: goal +5% | 263 | 170 | 64.64% | 75.26 | 137.05 | $162.68 | $-20.35 | $118.00 | 6 | 39 | 9.0 | {'time': 31, 'stop': 5, 'goal': 3} | $428.95 |
| Alt exit: goal +12% | 263 | 170 | 64.64% | 55.75 | 123.15 | $167.27 | $-20.35 | $119.52 | 6 | 39 | 9.0 | {'time': 34, 'stop': 5} | $445.93 |

- Result counts by exit: Current exit: goal +5% {'PASS': 170, 'FAIL_floor': 6, 'FAIL_no_target': 87}; Alt exit: goal +12% {'PASS': 170, 'FAIL_floor': 6, 'FAIL_no_target': 87}.

## 2. Spread by start month

### Current exit: goal +5%

| Start month | Starts | Passes | Pass % | Median days to pass | Worst days to pass | Best net $ | Worst net $ | Floor touches | Full-tape trades opened in month | Median trades/start |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-01 | 31 | 31 | 100.00% | 129.05 | 137.05 | $162.68 | $122.63 | 0 | 7 | 21.0 |
| 2026-02 | 28 | 23 | 82.14% | 109.25 | 123.15 | $141.56 | $-20.35 | 5 | 10 | 11.0 |
| 2026-03 | 31 | 31 | 100.00% | 82.25 | 97.25 | $149.30 | $144.19 | 0 | 1 | 9.0 |
| 2026-04 | 30 | 30 | 100.00% | 51.75 | 66.25 | $144.19 | $143.89 | 0 | 1 | 7.0 |
| 2026-05 | 31 | 31 | 100.00% | 26.73 | 36.25 | $143.89 | $121.24 | 0 | 2 | 6.0 |
| 2026-06 | 30 | 24 | 80.00% | 71.78 | 92.59 | $140.51 | $-20.35 | 1 | 9 | 9.0 |
| 2026-07 | 31 | 0 | 0.00% | - | - | $103.28 | $103.28 | 0 | 0 | 9.0 |
| 2026-08 | 31 | 0 | 0.00% | - | - | $103.28 | $59.57 | 0 | 5 | 6.0 |
| 2026-09 | 20 | 0 | 0.00% | - | - | $60.47 | $39.05 | 0 | 4 | 4.0 |

### Alt exit: goal +12%

| Start month | Starts | Passes | Pass % | Median days to pass | Worst days to pass | Best net $ | Worst net $ | Floor touches | Full-tape trades opened in month | Median trades/start |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-01 | 31 | 31 | 100.00% | 22.08 | 107.05 | $138.78 | $124.97 | 0 | 7 | 15.0 |
| 2026-02 | 28 | 23 | 82.14% | 109.25 | 123.15 | $154.83 | $-20.35 | 5 | 10 | 11.0 |
| 2026-03 | 31 | 31 | 100.00% | 82.25 | 97.25 | $154.02 | $148.91 | 0 | 1 | 9.0 |
| 2026-04 | 30 | 30 | 100.00% | 51.75 | 66.25 | $148.91 | $148.61 | 0 | 1 | 7.0 |
| 2026-05 | 31 | 31 | 100.00% | 21.25 | 36.25 | $148.61 | $123.10 | 0 | 2 | 6.0 |
| 2026-06 | 30 | 24 | 80.00% | 93.59 | 104.59 | $167.27 | $-20.35 | 1 | 9 | 9.0 |
| 2026-07 | 31 | 0 | 0.00% | - | - | $103.28 | $103.28 | 0 | 0 | 9.0 |
| 2026-08 | 31 | 0 | 0.00% | - | - | $103.28 | $59.57 | 0 | 5 | 6.0 |
| 2026-09 | 20 | 0 | 0.00% | - | - | $60.47 | $39.05 | 0 | 4 | 4.0 |

- **Month read:** pass rates are high for Jan-Jun starts except Feb 82.14% and Jun 80.00%; all 6 floor touches sit in 2026-02 5, 2026-06 1. The last months have 0 passes because the tape ends 2026-09-20: 2026-07 0/31 (0 trades opened), 2026-08 0/31 (5 trades opened), 2026-09 0/20 (4 trades opened). That is short remaining tape, not a losing stretch.
- Full-tape trades opened by entry month: 2026-01 7, 2026-02 10, 2026-03 1, 2026-04 1, 2026-05 2, 2026-06 9, 2026-07 0, 2026-08 5, 2026-09 4. Months with 1-2 entries (Mar, Apr, May) back 100% pass rates with very few trades.

## 3. Exit comparison (same 263-start set)

- **Passes:** goal +5% 170/263 (64.64%) vs goal +12% 170/263 (64.64%). Winner: tie.
- **Days:** median 75.26 vs 55.75; worst 137.05 vs 123.15. Winner: median goal12, worst goal12.
- **Net:** full-tape net $428.95 vs $445.93; mean net per start $118.00 vs $119.52; best $162.68 vs $167.27; worst $-20.35 vs $-20.35. Winner: mean net goal12, full-tape net goal12.
- **Floor touches:** 6 vs 6. Winner: tie.

**Winner overall: Alt exit: goal +12%** (judged on passes first, then floor touches, then mean net).

### Plain words

- **Winner (Alt exit: goal +12%):** buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +12%, stop -2%, hold 90 minutes.
- **Loser (Current exit: goal +5%):** same buy and same stop/hold; only goal is +5% instead of +12%.

## 4. Confidence and thin samples

- **Current exit: goal +5%:** full tape has 39 trades; outcomes {'time': 31, 'stop': 5, 'goal': 3}; 3 goal exits; median trades per start 9.0. Months with under 10 full-tape trades opened: 2026-01, 2026-03, 2026-04, 2026-05, 2026-06, 2026-07, 2026-08, 2026-09.
- **Alt exit: goal +12%:** full tape has 39 trades; outcomes {'time': 34, 'stop': 5}; 0 goal exits; median trades per start 9.0. Months with under 10 full-tape trades opened: 2026-01, 2026-03, 2026-04, 2026-05, 2026-06, 2026-07, 2026-08, 2026-09.
- **Overlap:** 263 start days overlap heavily; the same full-tape trades back many start days, so 170/263 is not 263 independent tests; the total evidence is 39 full-tape trades.
- **Goal hits:** +5% has 3 goal exits; +12% has 0 goal exits. The +12% single-trade goal was never hit in 39 trades; its full-tape net edge is $16.98, which rests on a few held winners.
- **Thin numbers:** best/worst net and worst days are single-start tails; floor touches rest on 6 starts (all in Feb/Jun); monthly 100% pass rates in Mar/Apr/May rest on 1/1/2 full-tape entries in those months. The full-tape trade count is the total evidence base for each exit, so treat the 64.64% pass rate and the +12% goal edge as low-to-moderate confidence.

## 5. Controls and limits

- AVAXUSD only; real Scout watch-row path; own spread 0.0348%; full $1,000 slot; one position; no swap.
- Frozen entry: 15m drop 2.5%, pullback 0.625%, push $0.10, wait cap 90m. Exit stop fixed -2%, hold 90m; only goal changes between +5% and +12%.
- Tape: continuous 263 days (2026-01-01..2026-09-20), all 263 start days. A start day uses only rows added at or after its start minute; if the tape ends before target or floor, it is FAIL_no_target.
- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch.
- No live rule, book, console field, bot, Rainforest job, cache, push or phone push was changed.
- Unseen note: the full tape includes both the old main stretch and the old 39-day unseen stretch. This run does not separate them; it reports every start day and the start-month spread.

Files: `sweep_out/sequence_avaxdip_every_start_rambo.json`, `sequence_avaxdip_every_start_2026_12_23.py`, this report.
