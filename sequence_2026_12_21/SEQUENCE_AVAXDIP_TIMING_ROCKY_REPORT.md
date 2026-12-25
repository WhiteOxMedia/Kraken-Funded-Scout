# AVAXUSD dip — entry and exit timing check on the frozen rule (Rocky)

- Created: 2026-12-23T01:04:59.309923+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed. No book started.
- Frozen rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (the push price), one position, full $1,000 order, goal +5%, stop -2%, hold 90 minutes, stop wins same-minute ties. This is the live h90 rule and the `ad2789b` control.
- Cost: Funded real fee model (`sandbox/fees.py`), 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission.
- Tapes and starts (same as `053e3a9`): tuned = days 0..223, holdout days 92..122 masked and never read, 45 starts; unseen = days 224..262 (39 days), 8 starts. The frozen rule has 32 trades on the tuned tape (22 winners, 10 losers, net +$309.28, 31/45 passes, median 76.25 days, worst balance $996.80, 1 floor touch, exits stop 5 / goal 3 / time 24) and 8 trades on the unseen slice (4 winners, 4 losers, net +$56.53, 0/8 passes, worst balance $992.76, 0 floor touches, exits stop 2 / time 6).

## 1. What early and late mean

- **Entry price** = open of the entry bar (the 1m bar of the fill). **Exit bar** = the 1m bar in which the exit happened (fill = stop level, goal level, or the close for a time exit).
- **Price k minutes after** = close of the 1m bar k minutes after the entry bar (or exit bar). **Price k minutes before** = close of the bar k minutes before it. The fill price is the 0-minute point.
- **Entry late**: the cheapest price in the 5 minutes before and after the entry (entry price included) came **before** the entry. We bought after the low was made; a buyer a few minutes earlier paid less.
- **Entry early**: the cheapest price in that window came **after** the entry. We bought before the price stopped falling; a later buyer paid less.
- **Entry on time**: the entry price itself was the cheapest in the window.
- **Exit late**: the highest price in the 5 minutes around the exit (exit fill included) came **before** the exit. We sold after the top; an earlier seller got more.
- **Exit early**: the highest price in that window came **after** the exit. We sold before the top; a later seller got more.
- **Exit on time**: the exit fill was the highest price in the window.
- **Minutes** = distance from the fill to the best price. **Percent** = how much cheaper the best buy price was than our entry fill (entry), or how much higher the best sell price was than our exit fill (exit).

## 2. Entry timing — price after and before the entry

Mean price change vs the entry fill, in percent. **After** = later price vs entry: negative means the price fell after we bought (a later buyer paid less); positive means it rose. **Before** = entry vs earlier price: positive means we paid more than a buyer k minutes earlier; negative means the price fell into our entry.

| Tape | Group | n | Before 1m | Before 3m | Before 5m | Before 10m | After 1m | After 3m | After 5m | After 10m |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tuned 224 days | losers | 10 | -0.05 | 0.42 | -0.42 | -1.16 | -0.20 | -0.64 | -0.67 | -0.59 |
| Tuned 224 days | winners | 22 | -0.04 | 0.75 | -0.31 | -1.21 | 0.16 | 0.16 | 0.28 | 0.49 |
| Tuned 224 days | all | 32 | -0.04 | 0.64 | -0.34 | -1.20 | 0.05 | -0.09 | -0.02 | 0.15 |
| Unseen 39 days | losers | 4 | 0.01 | 0.76 | 0.20 | -1.12 | -0.33 | -0.33 | -0.59 | -0.42 |
| Unseen 39 days | winners | 4 | 0.06 | 0.95 | -1.32 | -2.75 | 0.74 | 0.32 | 0.74 | 0.90 |
| Unseen 39 days | all | 8 | 0.03 | 0.85 | -0.56 | -1.93 | 0.20 | -0.00 | 0.08 | 0.24 |

## 3. Exit timing — sell 1, 3, 5 and 10 minutes earlier or later

Mean change in net dollars per trade on the $1,000 order vs the actual exit, after the real fee and spread (0.08% round trip). Negative = the trade would have done worse than the actual exit. `-` = the tape has no valid bar at that distance. This is a what-if measurement, not a rule.

| Tape | Group | n | -10m | -5m | -3m | -1m | +1m | +3m | +5m | +10m |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tuned 224 days | losers | 10 | 10.60 | 6.80 | 5.30 | 2.80 | -2.00 | -0.60 | 0.10 | 0.90 |
| Tuned 224 days | winners | 22 | -4.10 | -3.40 | -1.40 | -1.10 | -0.40 | -0.60 | -1.40 | -1.60 |
| Tuned 224 days | all | 32 | 0.50 | -0.20 | 0.70 | 0.10 | -0.90 | -0.60 | -1.00 | -0.80 |
| Unseen 39 days | losers | 4 | 13.70 | 8.10 | 8.50 | 0.90 | -1.60 | 0.30 | -2.70 | -3.90 |
| Unseen 39 days | winners | 4 | -7.50 | -2.30 | -0.20 | -1.40 | -0.10 | -1.90 | -1.40 | -3.70 |
| Unseen 39 days | all | 8 | 3.10 | 2.90 | 4.10 | -0.20 | -0.80 | -0.80 | -2.10 | -3.80 |

## 4. Early/late counts — losers and winners side by side

| Tape | Group | n | Entry late | Entry early | Entry on time | Exit late | Exit early | Exit on time |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Tuned 224 days | losers | 10 | 4 | 5 | 1 | 7 | 3 | 0 |
| Tuned 224 days | winners | 22 | 20 | 2 | 0 | 12 | 7 | 3 |
| Unseen 39 days | losers | 4 | 2 | 2 | 0 | 3 | 1 | 0 |
| Unseen 39 days | winners | 4 | 4 | 0 | 0 | 1 | 3 | 0 |

- Tuned 224 days losers: entry late 4 (best price avg 4.0 min away, 0.91% better); entry early 5 (best price avg 3.2 min away, 1.82% better); exit late 7 (best price avg 3.9 min away, 1.31% better); exit early 3 (best price avg 3.7 min away, 0.23% better).
- Tuned 224 days winners: entry late 20 (best price avg 3.0 min away, 1.23% better); entry early 2 (best price avg 3.0 min away, 0.96% better); exit late 12 (best price avg 3.3 min away, 0.22% better); exit early 7 (best price avg 3.6 min away, 0.46% better).
- Unseen 39 days losers: entry late 2 (best price avg 2.5 min away, 0.96% better); entry early 2 (best price avg 4.0 min away, 2.27% better); exit late 3 (best price avg 4.0 min away, 1.13% better); exit early 1 (best price avg 3.0 min away, 1.20% better).
- Unseen 39 days winners: entry late 4 (best price avg 3.8 min away, 1.53% better); exit late 1 (best price avg 5.0 min away, 0.31% better); exit early 3 (best price avg 2.7 min away, 0.25% better).

## 5. The one timing shift tested — wait 3 more minutes after the turn up

- **Question:** is there a timing shift that lifts the losing trades without hurting the winners? **No.** Every earlier sale and every wait helps losers and costs winners something (sections 2 and 3). Example: selling 3 minutes earlier would add $5.30 per losing trade but take $1.40 from each winning trade on the tuned tape.
- **Shift in plain words:** Wait 3 more minutes after the turn up: enter at the open of the bar 3 minutes after the signal bar (entry bar + 3 minutes). Goal 5%, stop 2% and hold 90 minutes stay; the stop and goal levels start from the new entry price.
- **Why this one:** The biggest gap in favour of losers is on entry: in the 3 minutes after entry the price fell 0.64% on losing trades on average and rose 0.16% on winning trades. So the one shift run is: Wait 3 more minutes after the turn up: enter at the open of the bar 3 minutes after the signal bar (entry bar + 3 minutes). Goal 5%, stop 2% and hold 90 minutes stay; the stop and goal levels start from the new entry price.
- **Numbers (control vs shift):**

| Tape | Rule | Passes | Median days | Net $ | Trades | Worst balance $ | Floor touches | Exits |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Tuned 224 days (days 0..223) | Frozen rule (control) | 31/45 | 76.25 | +$309.28 | 32 | 996.80 | 1 | stop 5 / goal 3 / time 24 |
| Tuned 224 days (days 0..223) | Shift: wait 3 more minutes after the turn up | 30/45 | 73.36 | +$242.55 | 32 | 989.65 | 4 | stop 7 / goal 2 / time 23 |
| Unseen 39 days (days 224..262) | Frozen rule (control) | 0/8 | - | +$56.53 | 8 | 992.76 | 0 | stop 2 / time 6 |
| Unseen 39 days (days 224..262) | Shift: wait 3 more minutes after the turn up | 0/8 | - | -$1.25 | 8 | 975.12 | 6 | stop 3 / time 5 |

- Net $ is the full-tape walk from $1,000 on day 0 of that tape (one position, no target or floor stop). Worst balance is the lowest marked balance of that walk. Passes, median days and floor touches come from the start-set judge for that tape; median days is the median over passes only, so it is `-` when no start passes.
- **Shift detail, tuned:** fees $25.60, win rate 68.8%, min worst balance across starts $962.53 (control: fees $25.60, win rate 68.8%, min worst balance $962.53).
- **Shift detail, unseen:** fees $6.40, win rate 50.0%, min worst balance across starts $963.31 (control: fees $6.40, win rate 50.0%, min worst balance $974.26).
- **Verdict: Worse. On the tuned 224 days the shift makes +$242.55 vs +$309.28 (-$66.73) with 30/45 passes vs 31/45, median 73.36 days vs 76.25, 32 trades, worst balance $989.65 vs $996.80, and 4 floor touches vs 1 (exits stop 7 / goal 2 / time 23 vs stop 5 / goal 3 / time 24). On unseen days 224..262 it makes -$1.25 vs +$56.53 (-$57.78) with 8 trades, worst balance $975.12 vs $992.76, and 6 floor touches vs 0 (exits stop 3 / time 5 vs stop 2 / time 6). Waiting does not lift the rule. Keep the frozen rule: enter at the next 1m open, goal 5%, stop 2%, hold 90 minutes.**

## 6. Per-trade detail — tuned 224 days (32 trades)

Entry/exit tags use the 5-minute window. "Min" and "%" show the best price's distance from the fill and how much better it was. `Sell -3m` / `Sell +3m` show the change in net $ vs the actual exit if the trade had sold 3 minutes earlier / later (real fee and spread).

| # | Entry (UTC) | Exit (UTC) | Exit type | Net $ | Net % | Entry tag (min, %) | Exit tag (min, %) | Sell -3m $ | Sell +3m $ |
|---:|---|---|---|---:|---:|---|---|---:|---:|
| 1 | 2026-01-19T00:04:00Z | 2026-01-19T01:34:00Z | time | +11.22 | +1.12% | late (-3m, 2.00%) | early (+2m, 0.16%) | -2.40 | 1.60 |
| 2 | 2026-01-29T15:11:00Z | 2026-01-29T16:41:00Z | time | -0.80 | -0.08% | early (+1m, 0.55%) | early (+5m, 0.09%) | -1.82 | -0.91 |
| 3 | 2026-01-30T01:45:00Z | 2026-01-30T03:15:00Z | time | +7.50 | +0.75% | late (-3m, 1.01%) | late (-5m, 0.18%) | 0.92 | -0.92 |
| 4 | 2026-01-30T18:27:00Z | 2026-01-30T19:57:00Z | time | +19.65 | +1.96% | late (-3m, 1.30%) | late (-1m, 0.27%) | 2.79 | -1.86 |
| 5 | 2026-01-31T14:34:00Z | 2026-01-31T16:04:00Z | time | +3.16 | +0.32% | late (-3m, 0.79%) | late (-3m, 0.20%) | 1.98 | -1.98 |
| 6 | 2026-01-31T17:14:00Z | 2026-01-31T18:37:00Z | stop | -20.80 | -2.08% | late (-3m, 1.93%) | late (-5m, 1.21%) | 8.82 | -5.41 |
| 7 | 2026-01-31T18:45:00Z | 2026-01-31T20:15:00Z | time | +19.01 | +1.90% | late (-2m, 4.07%) | late (-4m, 0.61%) | 2.09 | -1.04 |
| 8 | 2026-02-01T23:13:00Z | 2026-02-02T00:43:00Z | time | +18.49 | +1.85% | late (-3m, 1.52%) | late (-5m, 0.40%) | 2.03 | 2.03 |
| 9 | 2026-02-02T03:25:00Z | 2026-02-02T04:55:00Z | time | +19.90 | +1.99% | early (+5m, 0.72%) | late (-3m, 0.10%) | 1.03 | -4.14 |
| 10 | 2026-02-05T15:16:00Z | 2026-02-05T15:23:00Z | stop | -20.80 | -2.08% | early (+5m, 1.45%) | late (-4m, 1.93%) | 11.07 | 6.61 |
| 11 | 2026-02-05T15:25:00Z | 2026-02-05T16:55:00Z | time | +25.28 | +2.53% | late (-2m, 1.02%) | late (-1m, 0.11%) | -1.13 | -6.80 |
| 12 | 2026-02-05T20:25:00Z | 2026-02-05T21:55:00Z | time | -3.19 | -0.32% | on time (+0m, 0.00%) | early (+5m, 0.24%) | -4.77 | -4.77 |
| 13 | 2026-02-06T00:17:00Z | 2026-02-06T00:19:00Z | stop | -20.80 | -2.08% | early (+2m, 3.68%) | late (-2m, 2.04%) | 12.39 | 3.52 |
| 14 | 2026-02-06T00:22:00Z | 2026-02-06T00:37:00Z | goal | +49.20 | +4.92% | late (-2m, 1.81%) | early (+2m, 1.64%) | -7.36 | 10.72 |
| 15 | 2026-02-23T01:35:00Z | 2026-02-23T03:05:00Z | time | -4.35 | -0.43% | late (-5m, 0.59%) | early (+1m, 0.36%) | -1.18 | 3.55 |
| 16 | 2026-02-28T06:42:00Z | 2026-02-28T08:12:00Z | time | -6.59 | -0.66% | late (-4m, 0.70%) | late (-4m, 0.23%) | -1.16 | -2.32 |
| 17 | 2026-03-22T00:00:00Z | 2026-03-22T01:30:00Z | time | +3.55 | +0.35% | early (+1m, 1.20%) | on time (+0m, 0.00%) | -1.09 | 0.00 |
| 18 | 2026-05-10T20:52:00Z | 2026-05-10T22:22:00Z | time | +13.09 | +1.31% | late (-3m, 0.99%) | early (+5m, 0.29%) | -1.98 | 0.00 |
| 19 | 2026-05-17T23:43:00Z | 2026-05-18T01:13:00Z | time | +12.43 | +1.24% | late (-2m, 1.10%) | on time (+0m, 0.00%) | 0.00 | -2.21 |
| 20 | 2026-06-04T02:06:00Z | 2026-06-04T03:36:00Z | time | +44.95 | +4.50% | late (-2m, 1.57%) | early (+5m, 0.38%) | 2.61 | 2.61 |
| 21 | 2026-06-05T06:28:00Z | 2026-06-05T07:58:00Z | time | +21.81 | +2.18% | late (-5m, 1.00%) | early (+2m, 0.14%) | -0.14 | 1.12 |
| 22 | 2026-06-05T19:11:00Z | 2026-06-05T20:41:00Z | time | +23.86 | +2.39% | late (-4m, 0.96%) | late (-2m, 0.23%) | 1.79 | 2.24 |
| 23 | 2026-06-06T04:16:00Z | 2026-06-06T04:28:00Z | stop | -20.80 | -2.08% | early (+3m, 1.23%) | late (-3m, 1.61%) | 15.78 | -4.37 |
| 24 | 2026-06-06T04:36:00Z | 2026-06-06T06:00:00Z | goal | +49.20 | +4.92% | late (-3m, 0.72%) | early (+4m, 0.51%) | -7.68 | 3.61 |
| 25 | 2026-06-18T16:03:00Z | 2026-06-18T17:33:00Z | time | +4.15 | +0.41% | late (-5m, 0.57%) | late (-3m, 0.13%) | 1.28 | -0.80 |
| 26 | 2026-06-19T18:45:00Z | 2026-06-19T20:15:00Z | time | +13.01 | +1.30% | late (-2m, 0.74%) | late (-3m, 0.05%) | 0.52 | -9.32 |
| 27 | 2026-06-20T07:00:00Z | 2026-06-20T07:26:00Z | goal | +49.20 | +4.92% | late (-3m, 1.74%) | on time (+0m, 0.00%) | -25.21 | -3.13 |
| 28 | 2026-06-25T13:50:00Z | 2026-06-25T13:55:00Z | stop | -20.80 | -2.08% | early (+5m, 2.17%) | late (-5m, 2.11%) | 13.64 | -1.86 |
| 29 | 2026-06-25T14:01:00Z | 2026-06-25T15:31:00Z | time | +13.50 | +1.35% | late (-2m, 0.80%) | early (+5m, 0.13%) | -1.50 | 0.00 |
| 30 | 2026-08-01T18:59:00Z | 2026-08-01T20:29:00Z | time | +4.45 | +0.45% | late (-3m, 0.23%) | late (-5m, 0.29%) | 0.33 | -1.97 |
| 31 | 2026-08-06T10:21:00Z | 2026-08-06T11:51:00Z | time | -0.33 | -0.03% | late (-4m, 0.43%) | late (-4m, 0.03%) | 0.00 | -0.31 |
| 32 | 2026-08-11T15:10:00Z | 2026-08-11T16:40:00Z | time | +1.94 | +0.19% | late (-4m, 0.68%) | late (-5m, 0.03%) | 0.00 | -1.93 |

## 7. Limits

- All prices are 1m bar closes around the entry bar and the exit bar. The price k minutes after the entry bar is the close of the bar k minutes after it; k minutes before is the close of the bar k minutes before it. A 1m bar cannot show the order inside the minute, so the timing marks are accurate to about one minute.
- The early/late tag uses a 5-minute window before and after the entry or exit (the fill price is the 0-minute point). A different window (1 or 10 minutes) would move some trades between late, early and on time. The per-trade table shows the exact best price and its minute, so any other window can be read from the JSON.
- The sell-earlier / sell-later numbers are a what-if measurement, not a rule: they sell at the close of the bar k minutes before or after the exit bar, keep the same entry and the real 0.08% round-trip fee, and use prices after the exit (so they look ahead). They say what a timing change could be worth, not what a live rule would earn.
- Tuned losers: 10 trades out of 32. The averages per group move with one or two trades. The unseen slice has 8 trades (4 winners, 4 losers), so its timing lines are a small sample.
- The shift (wait 3 minutes) was chosen after looking at the same tuned tape, so it is in-sample. It replaces entry at the next 1m open with entry at the open 3 minutes after the signal bar and re-picks trades under the same one-position rule (no new entry on the close bar of the last trade). Signals and tapes are unchanged; holdout days 92..122 stay masked.
- The unseen slice (days 224..262) is 39 days and allows 8 starts; it is shorter than the 70-90 day median pass time, so all unseen rows are 0/8 passes. Read unseen as a net, drawdown and exit check.
- Cost: sandbox/fees.py Funded path, 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission.
- Simulation only on 1m bars. No live rule, book, bot, console, active_setting or phone push change. The live book stays on goal 5%, stop 2%, hold 90 minutes, entry at the next 1m open.

## Appendix — unseen trades (days 224..262, 8 trades)

| # | Entry (UTC) | Exit (UTC) | Exit type | Net $ | Entry tag (min, %) | Exit tag (min, %) |
|---:|---|---|---|---:|---|---|
| 1 | 2026-08-21T09:11:00Z | 2026-08-21T10:41:00Z | time | +16.11 | late (-3m, 0.68%) | early (+5m, 0.20%) |
| 2 | 2026-08-22T05:13:00Z | 2026-08-22T06:43:00Z | time | +23.92 | late (-2m, 3.70%) | early (+2m, 0.42%) |
| 3 | 2026-09-15T18:52:00Z | 2026-09-15T20:22:00Z | time | -1.35 | late (-3m, 0.92%) | late (-4m, 0.51%) |
| 4 | 2026-09-19T12:35:00Z | 2026-09-19T14:05:00Z | time | +21.31 | late (-5m, 0.54%) | late (-5m, 0.31%) |
| 5 | 2026-09-20T01:02:00Z | 2026-09-20T01:04:00Z | stop | -20.80 | early (+4m, 3.43%) | late (-3m, 2.25%) |
| 6 | 2026-09-20T01:19:00Z | 2026-09-20T01:46:00Z | stop | -20.80 | early (+4m, 1.11%) | late (-5m, 0.63%) |
| 7 | 2026-09-20T12:36:00Z | 2026-09-20T14:06:00Z | time | +47.08 | late (-5m, 1.19%) | early (+1m, 0.13%) |
| 8 | 2026-09-20T16:28:00Z | 2026-09-20T17:58:00Z | time | -8.93 | late (-2m, 0.99%) | early (+3m, 1.20%) |

Files: `sweep_out/sequence_avaxdip_timing_rocky.json`, `sequence_avaxdip_timing_2026_12_23.py`, this report.
