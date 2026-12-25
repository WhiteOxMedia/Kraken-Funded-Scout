# AVAXUSD dip — maker orders at the push price on the 90-minute rule (Rocky)

- Created: 2026-12-21T22:18:08.151410+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, one position, $1,000 order, goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties. Market entry at the next 1m open is the baseline. Holdout days 92-122 are never read.
- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC, 39 days), loaded as its own slice. Unseen is a net check: the 8-start judge on 39 days cannot reach the median pass time, so all unseen rows pass 0/8.
- 45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. The judge runs on all fills of the raw signal stream, re-picked per start day.
- Entry rules. Market baseline buys at the open of the bar after the trigger close. The push price is the trigger close (the turn-up bar close). A resting buy limit at the push price is placed when that bar closes and stays live for the next 1, 2, 5 or 10 one-minute bars. It fills if a bar low trades at or below the push price. The fill is booked at the push price even if the bar opens below it (conservative). Exits scan from the bar after the fill bar. No fill in the window = miss, and the signal is skipped. A new signal cancels an older unfilled order. A signal that arrives while a filled trade is open is skipped.
- Exit rules. Market exits: goal, stop and the 90-minute time exit all at market. Goal limit exit: a resting sell limit at +5% (maker when it fills); the stop and the 90-minute time exit stay at market. The goal limit is booked as filled when a bar high reaches +5%.
- Fee picture (real Kraken fees as given for this test): **maker 0.40% a side (0.0040), taker 0.80% a side (0.0080)**. I used exactly these numbers because the request gives them; the project has no maker/taker fee table, and I did not check them against Kraken's public fee page. The entry side is maker for a limit fill and taker for a market fill. The exit side is maker only for a goal fill under the goal limit exit; stop and time exits and all market exits are taker. Both sides are booked as a percent of the $1,000 order (entry notional), the same way the contest cost is.
- Contest picture: **0.08% round trip (0.0008), booked as 0.04% a side**, the same cost as every earlier test in this study. The two tables use the same fills, misses, exits and prices. Only the fee differs. Do not mix the two tables.

## 1. Fee table — real Kraken fee picture (maker 0.40% a side, taker 0.80% a side)

| Entry | Exit | Fills | Misses | Win % | Net $ (tuned) | 45-start passes | Median days | Floor touches | Unseen net $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Market at next open (baseline) | Market exits (goal/stop/time) | 33 | 0 | 33.3 | -192.03 | 0/45 | - | 34 | -65.07 |
| Market at next open (baseline) | Goal limit exit (stop/time market) | 33 | 0 | 33.3 | -180.03 | 0/45 | - | 34 | -65.07 |
| Limit at push, wait 1m | Market exits (goal/stop/time) | 30 | 8 | 40.0 | -91.20 | 0/45 | - | 19 | -99.57 |
| Limit at push, wait 1m | Goal limit exit (stop/time market) | 30 | 8 | 40.0 | -79.20 | 7/45 | 50.31 | 18 | -99.57 |
| Limit at push, wait 2m | Market exits (goal/stop/time) | 33 | 4 | 36.4 | -135.51 | 0/45 | - | 26 | -61.57 |
| Limit at push, wait 2m | Goal limit exit (stop/time market) | 33 | 4 | 36.4 | -123.51 | 7/45 | 50.31 | 25 | -57.57 |
| Limit at push, wait 5m | Market exits (goal/stop/time) | 35 | 2 | 40.0 | -117.59 | 0/45 | - | 26 | -61.57 |
| Limit at push, wait 5m | Goal limit exit (stop/time market) | 35 | 2 | 40.0 | -105.59 | 7/45 | 50.31 | 25 | -57.57 |
| Limit at push, wait 10m | Market exits (goal/stop/time) | 35 | 2 | 40.0 | -117.59 | 0/45 | - | 26 | -54.96 |
| Limit at push, wait 10m | Goal limit exit (stop/time market) | 35 | 2 | 40.0 | -105.59 | 7/45 | 50.31 | 25 | -50.96 |

- Net $ is on filled trades only, in the day-0 $1,000 walk ($1,000 order). Win % counts filled trades with net > 0 after the fee. Misses count signals whose limit did not fill in the window while the book was flat. Skipped signals (position open) and the limit mechanics are in the JSON.

## 2. Contest table — contest cost picture (0.08% round trip, 0.04% a side)

| Entry | Exit | Fills | Misses | Win % | Net $ (tuned) | 45-start passes | Median days | Floor touches | Unseen net $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Market at next open (baseline) | Market exits (goal/stop/time) | 33 | 0 | 69.7 | 309.57 | 31/45 | 76.25 | 1 | 56.53 |
| Market at next open (baseline) | Goal limit exit (stop/time market) | 33 | 0 | 69.7 | 309.57 | 31/45 | 76.25 | 1 | 56.53 |
| Limit at push, wait 1m | Market exits (goal/stop/time) | 30 | 8 | 66.7 | 244.80 | 28/45 | 68.75 | 4 | -43.57 |
| Limit at push, wait 1m | Goal limit exit (stop/time market) | 30 | 8 | 66.7 | 244.80 | 28/45 | 68.75 | 4 | -43.57 |
| Limit at push, wait 2m | Market exits (goal/stop/time) | 33 | 4 | 66.7 | 234.09 | 21/45 | 51.25 | 11 | 5.63 |
| Limit at push, wait 2m | Goal limit exit (stop/time market) | 33 | 4 | 66.7 | 234.09 | 21/45 | 51.25 | 11 | 5.63 |
| Limit at push, wait 5m | Market exits (goal/stop/time) | 35 | 2 | 68.6 | 274.41 | 28/45 | 68.75 | 4 | 5.63 |
| Limit at push, wait 5m | Goal limit exit (stop/time market) | 35 | 2 | 68.6 | 274.41 | 28/45 | 68.75 | 4 | 5.63 |
| Limit at push, wait 10m | Market exits (goal/stop/time) | 35 | 2 | 68.6 | 274.41 | 28/45 | 68.75 | 4 | 23.44 |
| Limit at push, wait 10m | Goal limit exit (stop/time market) | 35 | 2 | 68.6 | 274.41 | 28/45 | 68.75 | 4 | 23.44 |

- Same fills, misses and exits as table 1; only the cost is the contest 0.08% round trip. The market / market row matches the 90-minute exit row of the exit sweep: $309.57 tuned, 31/45 passes, unseen $56.53.

## 3. Missed entries: what market would have done

| Entry | Fills | Misses | Skipped (in position) | Fill rate | Missed at market, fee $ (market exits) | Missed winners/losers | Missed at market, fee $ (goal limit exit) | Missed at market, contest $ (market exits) |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| Market at next open (baseline) | 33 | 0 | 15 | 100.0% | 0.00 | 0/0 | 0.00 | 0.00 |
| Limit at push, wait 1m | 30 | 8 | 10 | 79.0% | -62.81 | 2/6 | -62.81 | 58.79 |
| Limit at push, wait 2m | 33 | 4 | 11 | 89.2% | 1.57 | 2/2 | 1.57 | 62.37 |
| Limit at push, wait 5m | 35 | 2 | 11 | 94.6% | -6.17 | 0/2 | -6.17 | 24.23 |
| Limit at push, wait 10m | 35 | 2 | 11 | 94.6% | -6.17 | 0/2 | -6.17 | 24.23 |

- Missed market $ is the sum of each missed signal bought at the next 1m open and run with the same exit rule and fee picture ($1,000 order). Positive = the missed entries would have made money, so the miss cost the rule that amount. Negative = the miss avoided a loss.
- Limit at push, wait 1m: 30 fills, 8 misses, 10 skipped; 30 filled on the first bar, 17 bars opened below the push, mean wait 1.00 bars; fill bars whose low also traded to -2%: 1; fill bars whose high also reached +5%: 0.
- Limit at push, wait 2m: 33 fills, 4 misses, 11 skipped; 30 filled on the first bar, 18 bars opened below the push, mean wait 1.09 bars; fill bars whose low also traded to -2%: 1; fill bars whose high also reached +5%: 0.
- Limit at push, wait 5m: 35 fills, 2 misses, 11 skipped; 30 filled on the first bar, 18 bars opened below the push, mean wait 1.23 bars; fill bars whose low also traded to -2%: 1; fill bars whose high also reached +5%: 0.
- Limit at push, wait 10m: 35 fills, 2 misses, 11 skipped; 30 filled on the first bar, 18 bars opened below the push, mean wait 1.23 bars; fill bars whose low also traded to -2%: 1; fill bars whose high also reached +5%: 0.

## 4. Does the maker fee saving beat the cost of missed entries and missed goals? (real Kraken fee)

- Baseline at real fees (market entry, market exits: taker 0.80% + 0.80% = 1.60% round trip): 33 trades, net $-192.03, win rate 33.3%, 0/45 passes, 34 floor touches, unseen $-65.07. Fee paid $528.00.

| Entry | Exit | Fills | Goal exits | Maker-side fee saved vs baseline $ | Stop/time exits: taker fee above maker $ | Missed entries at market, fee $ | Net $ (fee) | vs baseline $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Market at next open (baseline) | Market exits (goal/stop/time) | 33 | 3 | 0.00 | - | 0.00 | -192.03 | +0.00 |
| Market at next open (baseline) | Goal limit exit (stop/time market) | 33 | 3 | 12.00 | 120.00 | 0.00 | -180.03 | +12.00 |
| Limit at push, wait 1m | Market exits (goal/stop/time) | 30 | 3 | 120.00 | - | -62.81 | -91.20 | +100.83 |
| Limit at push, wait 1m | Goal limit exit (stop/time market) | 30 | 3 | 132.00 | 108.00 | -62.81 | -79.20 | +112.83 |
| Limit at push, wait 2m | Market exits (goal/stop/time) | 33 | 3 | 132.00 | - | 1.57 | -135.51 | +56.52 |
| Limit at push, wait 2m | Goal limit exit (stop/time market) | 33 | 3 | 144.00 | 120.00 | 1.57 | -123.51 | +68.52 |
| Limit at push, wait 5m | Market exits (goal/stop/time) | 35 | 3 | 140.00 | - | -6.17 | -117.59 | +74.44 |
| Limit at push, wait 5m | Goal limit exit (stop/time market) | 35 | 3 | 152.00 | 128.00 | -6.17 | -105.59 | +86.44 |
| Limit at push, wait 10m | Market exits (goal/stop/time) | 35 | 3 | 140.00 | - | -6.17 | -117.59 | +74.44 |
| Limit at push, wait 10m | Goal limit exit (stop/time market) | 35 | 3 | 152.00 | 128.00 | -6.17 | -105.59 | +86.44 |

- Maker-side fee saved vs baseline = entry saving of $4.00 per filled trade when the entry is a limit (0.80% taker to 0.40% maker on $1,000) plus $4.00 per goal exit when the exit is the goal limit. Stop/time exits: taker fee above maker = $4.00 per stop/time exit that the goal limit exit still pays at the 0.80% taker rate (the exit fee it cannot save when the goal is missed). This column is shown only for goal limit exit rows.

**Verdict at the real Kraken fee: no.** With maker 0.40% / taker 0.80% a side, every row of table 1 loses money on the tuned tape and on the unseen days. Baseline (market in, market out: taker 0.80% + 0.80% = 1.60% round trip): 33 trades (25 time, 5 stop, 3 goal), fees $528.00, net -$192.03, win rate 33.3%, 0/45 passes, floor touches 34, unseen -$65.07. Best fee row: Limit at push, wait 1m + Goal limit exit (stop/time market): 30 fills, 8 misses, net -$79.20, 7/45 passes, floor touches 18, unseen -$99.57 (5 fills, 5 misses). That is +$112.83 against the baseline, and still a loss on both tapes. Maker saving on those fills: $132.00 of fee ($4.00 x 30 limit entries = $120.00, plus $4.00 x 3 goal exits = $12.00). The same 30 signals bought and exited at market would net -$175.12 at the fee, so the maker orders add +$95.92 on those signals; fill price and exit timing take back $36.08 (17 of 30 fills came on bars that opened below the push and are booked at the push price). Missing goals: only 3 of 30 exits reached +5% for the maker sell; the other 27 exits (21 time, 6 stop) still pay the 0.80% taker fee, leaving $108.00 of exit-fee saving unclaimed. Missing entries: the 8 missed signals would have netted -$62.81 at market with the fee (market exits; 2 winners, 6 losers) and +$58.79 under the contest cost. Across the four waits the missed entries cost $1.57 at most (wait 2m) and saved up to $62.81 (wait 1m) at the real fee, so missed entries are not what sinks the fee rows; the 0.80% taker fee on the non-goal exits is. Plain answer: the maker fee saving does not beat the fee load; no maker row makes money at the real Kraken fee.

Missed signals at market (fee picture, market exits):
- Limit at push, wait 1m: 8 misses, market fee net $-62.81 (2026-01-19 time -3.98; 2026-01-30 time +4.45; 2026-02-01 time +3.29; 2026-02-05 time -8.83; 2026-02-05 time -4.02; 2026-02-06 stop -36.00; 2026-06-19 time -2.19; 2026-08-06 time -15.53).
- Limit at push, wait 2m: 4 misses, market fee net $1.57 (2026-01-19 time -3.98; 2026-01-30 time +4.45; 2026-02-01 time +3.29; 2026-06-19 time -2.19).
- Limit at push, wait 5m: 2 misses, market fee net $-6.17 (2026-01-19 time -3.98; 2026-06-19 time -2.19).
- Limit at push, wait 10m: 2 misses, market fee net $-6.17 (2026-01-19 time -3.98; 2026-06-19 time -2.19).

## 5. Winner in each picture and the unseen check

- **Fee picture winner** (45-start passes, then net): Limit at push, wait 1m + Goal limit exit (stop/time market). Tuned: 30 fills, 8 misses, net $-79.20, win 40.0%, 7/45 passes, median 50.31 days, floor touches 18, worst balance $832.16. Unseen: 5 trades (5 fills, 5 misses), net $-99.57, win 20.0%, worst balance $898.98, 8-start judge 0/8 passes, floor touches 8, min worst balance $966.35.
- **Contest picture winner** (45-start passes, then net): Market at next open (baseline) + Market exits (goal/stop/time). Tuned: 33 fills, 0 misses, net $309.57, win 69.7%, 31/45 passes, median 76.25 days, floor touches 1, worst balance $996.80. Unseen: 8 trades (8 fills, 0 misses), net $56.53, win 50.0%, worst balance $992.76, 8-start judge 0/8 passes, floor touches 0, min worst balance $974.26.

- The fee winner is the least-bad row: it loses money on the tuned tape and on the unseen days, so the fee ranking does not show a working edge.

**One-line verdict:** At maker 0.40% / taker 0.80% a side, maker orders at the push price do not save the rule: every fee row loses money on both tapes (best -$79.20 with limit wait 1m + goal limit exit vs -$192.03 for plain market in and out), because only 3 exits reach the +5% goal for the maker sell and the other 27 pay the 0.80% taker fee. On the contest cost (0.08% round trip), plain market entry + market exit stays the best row (31/45 passes, $309.57 tuned, $56.53 unseen); the limit-at-push rows do worse (best limit row $274.41, 28/45 passes, floor touches 4, unseen $23.44 at wait 10m and $5.63 at wait 5m).

## Limits

- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.
- 1m OHLC bars cannot show the order inside a minute. A limit fill is booked at the push price even when the bar opens below it (conservative: 17-18 fills per limit row came on bars that opened below the push, so a real fill at the open would be a little better). A goal limit fill is booked when the bar high reaches +5%; a real queue could miss that fill, which would hurt the goal limit rows. Exits scan from the bar after the entry bar, the same convention as the base rule. One fill bar in each limit row also traded to the -2% stop inside the entry minute; the stop is not counted inside the fill bar.
- Fees are flat per-side percents on the $1,000 order, as given for this test. They are not checked against Kraken's current fee schedule, and no spread or market depth is modelled.
- The 48 tuned signals give 30-33 filled trades; single trades move the results. The fee picture is negative on every row, so the ranking there shows the least-bad row, not a working edge.
- Unseen slice is 39 days (12 raw signals, 8-10 trades). A single trade moves the unseen net a lot.

Files: `sweep_out/sequence_avaxdip_maker_rocky.json`, `sequence_avaxdip_maker_2026_12_21.py`, this report.
