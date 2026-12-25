# AVAXUSD dip — goal 12% vs goal 5% on the freshest 39 days (Rocky)

- Created: 2026-12-23T00:56:24.313444+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed. No book started.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (the push price), one position, full $1,000 order, stop 2%, hold 90 minutes, stop wins same-minute ties. The goal is the only setting that changes: 5% (the current h90 rule), 12% (the candidate from `ad2789b`), and 3% (one new variant, section 3).
- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days); holdout days 92..122 are masked to NaN/invalid before any use and are never read. Unseen = days 224..262 (2026-08-13..2026-09-20, 39 days), loaded again as its own slice, the same slice the earlier h90 forward check (`ed15a81`) used.
- Start sets: fresh $1,000 on every 5th day. Tuned = days 0..220, 45 starts. Unseen = slice days 0..35, 8 starts. A 39-day slice is shorter than the 70-90 day median pass time, so no unseen start can reach $1,120; use unseen as a net, drawdown and exit check.
- Contest path: target $1,120 (+12%), floor $970 (-3%), pass = target before a floor touch. Floor is checked on the marked book at entry and on the realised balance after each close; target is checked on the realised balance after a close.
- Cost: Funded real fee model (`sandbox/fees.py`): 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission. Same as the exit study (`ad2789b`).

## 1. Both tapes in one table

| Tape | Goal | Passes | Median days | Net $ | Trades | Worst balance $ | Floor touches | Exits |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Tuned 224 days (days 0..223) | 5% | 31/45 | 76.25 | +$309.28 | 32 | 996.80 | 1 | stop 5 / goal 3 / time 24 |
| Tuned 224 days (days 0..223) | 12% | 31/45 | 46.25 | +$334.29 | 32 | 996.80 | 1 | stop 5 / time 27 |
| Tuned 224 days (days 0..223) | 3% | 31/45 | 88.73 | +$274.05 | 32 | 996.80 | 1 | stop 5 / goal 8 / time 19 |
| Unseen 39 days (days 224..262) | 5% | 0/8 | - | +$56.53 | 8 | 992.76 | 0 | stop 2 / time 6 |
| Unseen 39 days (days 224..262) | 12% | 0/8 | - | +$56.53 | 8 | 992.76 | 0 | stop 2 / time 6 |
| Unseen 39 days (days 224..262) | 3% | 0/8 | - | +$92.29 | 9 | 992.76 | 0 | stop 2 / goal 4 / time 3 |

- Net $ is the full-tape walk from $1,000 on day 0 of that tape (one position, no target or floor stop): the sum of trade PnL after cost. Worst balance is the lowest marked balance of that walk. Passes, median days and floor touches come from the start-set judge for that tape; median days is the median only over passes, so it is `-` when no start passes.
- Tuned goal 5% and goal 12% rows match the exit study (`ad2789b`). Unseen goal 5% matches the earlier h90 unseen row (`ed15a81`: net $56.53, 4/8 wins).

## 2. Judge

- **No: goal 12% does not hold on days 224 to 262. Its gain comes only from the tuned days. On unseen days goal 12% and goal 5% give the exact same 8 trades and the same net +$56.53, worst balance $992.76, 0 floor touches, 0/8 passes, exits stop 2 / time 6, because no unseen trade reached even +5%.**
- On unseen days the top trade closed at +4.71% after 90 minutes; the top bar high was +4.88%. Goal 12% and goal 5% match on every unseen trade (same entry, exit, outcome and net). Goal 12% shows +$0.00 vs goal 5% on unseen days and +$25.01 on tuned days.

## 3. One new variant: goal 3% (one setting changed)

- **What changed and why:** Change the goal from 12% to 3%. The stop (2%) and the hold (90 minutes) stay, and trailing, the ladder and longer holds are not retested, so the goal is the only setting that can move these two tapes. On the unseen slice the goal never fired at 5% or 12%: the top trade closed at +4.71% after 90 minutes and the top high was +4.88%. A 3% goal is under the high of the 4 unseen trades that reached 3% or more, so it tests whether taking profit at a level this slice reaches beats letting the trade run to 90 minutes.
- **Tuned 224 days (45 starts):** 31/45 passes, median 88.73 days, net +$274.05 vs +$309.28 (-$35.23), 32 trades, worst balance $996.80, 1 floor touch, exits stop 5 / goal 8 / time 19.
- **Unseen 39 days (8 starts):** 0/8 passes, median days -, net +$92.29 vs +$56.53 (+$35.76), 9 trades, worst balance $992.76, 0 floor touch, exits stop 2 / goal 4 / time 3.
- **Verdict:** Mixed, do not keep. On unseen days goal 3% makes +$92.29 vs +$56.53 for goal 5% (+$35.76) on 9 trades vs 8, still 0/8 passes and 0 floor touches, exits stop 2 / goal 4 / time 3. But on the tuned 224 days it makes +$274.05 vs +$309.28 (-$35.23) with the same 31/45 passes and 1 floor touch, and passes later (median 88.73 vs 76.25 days). The unseen gain ($35.76 on 39 days, 9 trades) is about the size of the tuned loss ($35.23 on 224 days, 32 trades), so it does not carry the rule. Goal 12% stays the candidate; no goal change is proven on fresh days.

## 4. Detail

### Tuned 224 days (days 0..223)

- `goal_5` — passes 31/45, median days 76.25, net +$309.28, trades 32, worst balance $996.80, floor touches 1, min worst balance across starts $962.53, fees $25.60, win rate 68.8%, avg win $19.48, biggest win $49.20. Exits: stop 5 / goal 3 / time 24.
- `goal_12` — passes 31/45, median days 46.25, net +$334.29, trades 32, worst balance $996.80, floor touches 1, min worst balance across starts $962.53, fees $25.60, win rate 68.8%, avg win $20.62, biggest win $85.76. Exits: stop 5 / time 27.
- `goal_3` — passes 31/45, median days 88.73, net +$274.05, trades 32, worst balance $996.80, floor touches 1, min worst balance across starts $962.53, fees $25.60, win rate 68.8%, avg win $17.88, biggest win $29.20. Exits: stop 5 / goal 8 / time 19.

### Unseen 39 days (days 224..262)

- `goal_5` — passes 0/8, median days -, net +$56.53, trades 8, worst balance $992.76, floor touches 0, min worst balance across starts $974.26, fees $6.40, win rate 50.0%, avg win $27.10, biggest win $47.08. Exits: stop 2 / time 6.
- `goal_12` — passes 0/8, median days -, net +$56.53, trades 8, worst balance $992.76, floor touches 0, min worst balance across starts $974.26, fees $6.40, win rate 50.0%, avg win $27.10, biggest win $47.08. Exits: stop 2 / time 6.
- `goal_3` — passes 0/8, median days -, net +$92.29, trades 9, worst balance $992.76, floor touches 0, min worst balance across starts $982.15, fees $7.20, win rate 66.7%, avg win $22.54, biggest win $29.20. Exits: stop 2 / goal 4 / time 3.

### Unseen trades (days 224..262, slice dates)

Goal 5% and goal 12% have the same 8 trades:

| # | Entry (UTC) | Exit (UTC) | Outcome | Net % | Max high % in hold | PnL $ |
|---:|---|---|---|---:|---:|---:|
| 1 | 2026-08-21T09:11:00Z | 2026-08-21T10:41:00Z | time | 1.61 | 2.17 | +16.11 |
| 2 | 2026-08-22T05:13:00Z | 2026-08-22T06:43:00Z | time | 2.39 | 3.83 | +23.92 |
| 3 | 2026-09-15T18:52:00Z | 2026-09-15T20:22:00Z | time | -0.13 | 1.35 | -1.35 |
| 4 | 2026-09-19T12:35:00Z | 2026-09-19T14:05:00Z | time | 2.13 | 3.24 | +21.31 |
| 5 | 2026-09-20T01:02:00Z | 2026-09-20T01:04:00Z | stop | -2.08 | -1.30 | -20.80 |
| 6 | 2026-09-20T01:19:00Z | 2026-09-20T01:46:00Z | stop | -2.08 | 0.05 | -20.80 |
| 7 | 2026-09-20T12:36:00Z | 2026-09-20T14:06:00Z | time | 4.71 | 4.88 | +47.08 |
| 8 | 2026-09-20T16:28:00Z | 2026-09-20T17:58:00Z | time | -0.89 | 3.21 | -8.93 |

Goal 3% (new variant) has 9 trades:

| # | Entry (UTC) | Exit (UTC) | Outcome | Net % | Max high % in hold | PnL $ |
|---:|---|---|---|---:|---:|---:|
| 1 | 2026-08-21T09:11:00Z | 2026-08-21T10:41:00Z | time | 1.61 | 2.17 | +16.11 |
| 2 | 2026-08-22T05:13:00Z | 2026-08-22T05:15:00Z | goal | 2.92 | 3.83 | +29.20 |
| 3 | 2026-08-22T05:18:00Z | 2026-08-22T06:48:00Z | time | 0.23 | 1.46 | +2.33 |
| 4 | 2026-09-15T18:52:00Z | 2026-09-15T20:22:00Z | time | -0.13 | 1.35 | -1.35 |
| 5 | 2026-09-19T12:35:00Z | 2026-09-19T13:36:00Z | goal | 2.92 | 3.24 | +29.20 |
| 6 | 2026-09-20T01:02:00Z | 2026-09-20T01:04:00Z | stop | -2.08 | -1.30 | -20.80 |
| 7 | 2026-09-20T01:19:00Z | 2026-09-20T01:46:00Z | stop | -2.08 | 0.05 | -20.80 |
| 8 | 2026-09-20T12:36:00Z | 2026-09-20T13:23:00Z | goal | 2.92 | 4.88 | +29.20 |
| 9 | 2026-09-20T16:28:00Z | 2026-09-20T16:42:00Z | goal | 2.92 | 3.21 | +29.20 |

## 5. Limits

- The unseen slice is 39 days and allows 8 starts (slice days 0..35 every 5). It is shorter than the 70-90 day median pass time, so no unseen start can reach $1,120 and every unseen row is 0/8 passes. Read unseen as a net, drawdown and exit check.
- The unseen slice holds 12 raw signals and 8-10 trades. One trade moves the unseen net by $20-$50, so the unseen numbers are small-sample.
- Days 224..262 are not fresh to the project: they were scored once in the exit sweep (ed15a81, h90 unseen row +$56.53, 4/8 wins) and once in the size study (b6bef5b). The goal 5% row here matches that earlier h90 unseen row. Goal 12% was chosen on the tuned days, so its unseen row is a true first look, but the tuned tape still drives the pick.
- Days 224..262 are not part of the tuned tape and were never used to choose the entry, stop or hold. Holdout days 92..122 stay masked in the tuned tape and no trade touches them.
- The new variant goal 3% was picked from a short goal scan (appendix: goals 2.5% to 12% on both tapes) because 3% gave the best unseen net. It was chosen with the unseen slice visible, so its unseen gain is in-sample and must not be trusted. Its tuned loss is the cleaner number.
- One position, strict: a new signal is skipped while a trade is open, and also when its entry bar is the same 1m bar the last trade closed on. The exit happens inside that bar, after its open, so a new entry at that bar's open cannot happen. The earlier exit studies (ed15a81, b6bef5b, ad2789b) let a new entry use the exit bar. On the goal 5% and goal 12% rows of both tapes this never happens, so those rows match earlier results. In the whole goal scan it happens once: unseen goal 3%, where the extra entry is a -$20.80 stop. The loose rule gives +$71.49 on 10 trades; the strict rule gives +$92.29 on 9 trades.
- Cost: sandbox/fees.py Funded path, 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission, same as ad2789b.
- 1m OHLC bars cannot show the order inside a minute. The 2% stop wins a same-minute tie with the goal; a time exit sells at the last hold bar's close. Max high % is the highest bar high in the hold window, a guide to what the trade touched, not a fill.
- Simulation only on 1m bars. No live rule, book, bot, console, active_setting or phone push change. The live book stays on goal 5% / stop 2% / hold 90m until fresh bars prove a change.

## 6. Appendix — short goal scan (used only to choose the one new variant)

| Goal % | Tuned passes /45 | Tuned net $ | Tuned exits | Unseen passes /8 | Unseen net $ | Unseen trades | Unseen exits |
|---:|---:|---:|---|---:|---:|---:|---|
| 2.5 | 30/45 | +$239.92 | stop 5 / goal 11 / time 16 | 0/8 | +$51.49 | 10 | stop 3 / goal 4 / time 3 |
| 3 | 31/45 | +$274.05 | stop 5 / goal 8 / time 19 | 0/8 | +$92.29 | 9 | stop 2 / goal 4 / time 3 |
| 3.5 | 31/45 | +$279.05 | stop 5 / goal 6 / time 21 | 0/8 | +$53.94 | 8 | stop 2 / goal 2 / time 4 |
| 4 | 31/45 | +$288.86 | stop 5 / goal 5 / time 22 | 0/8 | +$48.66 | 8 | stop 2 / goal 1 / time 5 |
| 4.5 | 31/45 | +$293.52 | stop 5 / goal 4 / time 23 | 0/8 | +$53.66 | 8 | stop 2 / goal 1 / time 5 |
| 5 | 31/45 | +$309.28 | stop 5 / goal 3 / time 24 | 0/8 | +$56.53 | 8 | stop 2 / time 6 |
| 6 | 31/45 | +$307.72 | stop 5 / goal 1 / time 26 | 0/8 | +$56.53 | 8 | stop 2 / time 6 |
| 8 | 31/45 | +$327.72 | stop 5 / goal 1 / time 26 | 0/8 | +$56.53 | 8 | stop 2 / time 6 |
| 12 | 31/45 | +$334.29 | stop 5 / time 27 | 0/8 | +$56.53 | 8 | stop 2 / time 6 |

- The scan is not a set of new rules. It shows what the two tapes can and cannot see: every goal from 5% to 12% is identical on the unseen slice (no trade reached 5%), and only goals below 5% change unseen results. On tuned days no goal beats 12%. Goal 3% was the best unseen row (+$92.29), but it loses $35.23 on tuned days and was chosen with unseen days visible.

Files: `sweep_out/sequence_avaxdip_goal_forward_rocky.json`, `sequence_avaxdip_goal_forward_2026_12_23.py`, this report.
