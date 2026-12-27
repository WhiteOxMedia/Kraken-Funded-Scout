# AVAX dip — head-to-head challenger on the $1,000 contest watch-list path (Rambo)

- Created: 2026-12-22T02:02:34.776289+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field or bot changed.
- Base rule: AVAX/USD 1m, 15-minute drop 2.5%, turn up 0.625% from the low, entry at next 1m open (push price), goal 5%, stop 2%, hold 90 minutes, one position, $1,000 order, 0.08% round trip cost.
- Tape: `race_bars_back.npz`. Main = 224 days (2026-01-01..2026-08-12). Unseen = 39 days (2026-08-13..2026-09-20), loaded as its own slice.
- Scout watch-list path: turn-up close adds the watch row; the push/entry is the next 1m open at the push price (same as `watch_list_avax_dip_forward.py`).
- Score used: the AVAX code has no single signal-score scalar. I used the existing `pullback_pct` field that `watch_list_avax_dip_forward.py` computes at the turn-up and stores on each open/trade row: the percent move up from the dip low at the signal close. Higher = stronger turn-up. The open position keeps the score of its entry signal; the challenger gets its own score. No new score formula was made.
- Swap rule: when a new signal's entry bar is before the open trade's exit bar, compare the two scores. If the challenger clears the margin, the old trade exits at the open of the challenger's entry bar (push time/price) and the challenger enters at that same open (push price). Otherwise the challenger is skipped. Each closed trade pays 0.08% round trip. All swaps are AVAX-to-AVAX rolls because the base rule is one coin.
- Margins: 0% means strictly higher score. 10%, 25% and 50% mean challenger score >= open score x (1 + margin).

## 1. Variant table — main tape (224 days)

Start judge: 45 starts, fresh $1,000 every 5th day (days 0..220), target $1,120 (+12%), floor $970 (-3%), pass = target before any floor touch. Net PnL is the full-tape walk from $1,000 day 0 at $1,000 order.

| Variant | Starts | Passes | Median days | Floor touches | Total swaps (45 runs) | Avg swaps/run | Main net PnL $ | Main trades | Main swaps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| No swap (control) | 45 | 31 | 76.25 | 1 | 0 | 0.000 | $309.57 | 33 | 0 |
| Swap if challenger score is higher (margin 0%) | 45 | 30 | 73.75 | 2 | 60 | 1.333 | $265.99 | 38 | 5 |
| Swap if challenger beats open score by 10% | 45 | 30 | 73.75 | 2 | 45 | 1.000 | $270.03 | 37 | 4 |
| Swap if challenger beats open score by 25% | 45 | 31 | 76.25 | 1 | 0 | 0.000 | $309.57 | 33 | 0 |
| Swap if challenger beats open score by 50% | 45 | 31 | 76.25 | 1 | 0 | 0.000 | $309.57 | 33 | 0 |

- Total swaps (45 runs) counts swaps across all 45 fresh-start runs; the same swap can appear in several overlapping starts. Main swaps is the single full-tape run from day 0.

## 2. Unseen 39 days (2026-08-13..2026-09-20)

The 39-day slice allows 8 starts (days 0..35 every 5). The slice is shorter than the 70-90 day median pass time, so the 8-start judge cannot produce a pass. Use the full-slice net, final balance, worst balance and swaps as the unseen check.

| Variant | Unseen net $ | Final $ | Worst $ | Trades | Swaps | 8-start passes | Floor touches | Median days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No swap (control) | $56.53 | $1,056.53 | $992.76 | 8 | 0 | 0/8 | 0 | - |
| Swap if challenger score is higher (margin 0%) | $56.53 | $1,056.53 | $992.76 | 8 | 0 | 0/8 | 0 | - |
| Swap if challenger beats open score by 10% | $56.53 | $1,056.53 | $992.76 | 8 | 0 | 0/8 | 0 | - |
| Swap if challenger beats open score by 25% | $56.53 | $1,056.53 | $992.76 | 8 | 0 | 0/8 | 0 | - |
| Swap if challenger beats open score by 50% | $56.53 | $1,056.53 | $992.76 | 8 | 0 | 0/8 | 0 | - |

## 3. Winner and unseen check

- **Winner: No swap (control)** (rank by 45-start passes, then main-tape net PnL, then fewer floor touches and swaps).
- Winner main tape: 31/45 passes, median 76.25 days, 1 floor touches, net $309.57, 0 swaps (avg 0.000 per run).
- Winner unseen: net $56.53, final $1,056.53, worst $992.76, 8 trades, 0 swaps; 8-start passes 0/8, floor touches 0.
- No-swap control unseen: net $56.53, final $1,056.53, worst $992.76, 8 trades, 0 swaps; 8-start passes 0/8, floor touches 0.
- Plain answer: **No swap (control) wins on the main-tape judge. On unseen days NO swap variant beats the no-swap control: every swap variant ties the control at unseen net $56.53 vs $56.53, final $1,056.53, worst $992.76, 8 trades, 0 swaps, 8-start passes 0/8 and 0 floor touches.**
- Margins 0% and 10% trigger swaps but lose to the control on the main tape: fewer 45-start passes (30 vs 31), more floor touches (2 vs 1), lower net PnL and more trades. Margins 25% and 50% never trigger a swap, so they equal the control. On unseen days every variant ties the control with 0 swaps.
- Variants with zero swaps on both tapes acted exactly like the no-swap control because no challenger cleared the margin.

## 4. Controls and limits

- No-swap control cross-check against Rocky's 90-minute baseline: main net $309.57 (expected $309.57), 45-start passes 31/45 (expected 31/45), median 76.25 (expected 76.25), floor touches 1 (expected 1), unseen net $56.53 (expected $56.53), unseen trades 8 (expected 8), unseen 8-start passes 0/8, floor touches 0.
- Raw signals: main 48; unseen 12. In the no-swap control, 15 of 48 main signals are skipped while a position is open.
- The base is single-coin AVAX, so a swap can only roll from AVAX to a newer AVAX signal; there is no second coin to rotate into on this tape. The swap exit is booked at the open of the challenger entry bar (same bar and price as the new entry).
- Pullback score is the existing turn-up % field; it is not the console `strategy.evaluate_strategy` confidence (that live file is not on this branch and the AVAX dip book does not call it).
- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. 39 unseen days is a small sample (12 raw signals).

Files: `sweep_out/sequence_avaxdip_headtohead_rambo.json`, `sequence_avaxdip_headtohead_2026_12_21.py`, this report.
