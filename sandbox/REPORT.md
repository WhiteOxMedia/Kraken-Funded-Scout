# Kraken Scout sandbox — status report

Written 2026-12-14 00:32 UTC. All times UTC, all money in USD.

Read-only on the live Scout. Pids 21592 and 21656 were not stopped, restarted or
edited. No state file, `push_rule.py`, `push_topic.txt`, Scout Pro or phone was
touched. Nothing is committed. Every new file is in `sandbox/`.

## 1. What data exists

| Source | File | Holds | Real range | Rows | Density |
|---|---|---|---|---|---|
| Scout 1-minute table | `~/Workspace/kraken_scout/ohlcv_cache.db` → `ohlcv1m` | 1m OHLCV, 43 pairs | Sep 3 – Sep 30 (40 pairs); Dec 11 – now (40); Dec 13 – now (BTC, ETH, ZEC) | 1,284,095 | Sep 100% of bars real, 99% of minutes; Dec 52–97% real; **Oct and Nov empty** |
| Scout hourly table | same DB → `ohlcv` | 1h OHLCV, 207 pairs | Sep 20 23:00 – Dec 13 23:00 | 262,199 | 100% of hours; 99–100% carry volume for the 13 coins |
| Signals | `signals.db` → `signals` | signal rows with prices | Aug 18 – Dec 13 | 19,131 | event rows, no volume |
| Local database | `scout_local.db` → `scout_tournament_winners` | scan winners with prices | Oct 31 – Dec 13 | 52,633 | event rows, no volume |
| Contest log | `contest_trades.jsonl` | 3,687 round trips with entry, exit, pnl | Sep 3 – Dec 13 | 3,687 | 59 pairs; the only trade-level record across all months |
| Paper books | `paper_a/c/d/h.jsonl`, `paper_push.jsonl` | events, seeds, pushes | Dec 11 – Dec 13 | 47/23/43/8/129 | events only |
| New collector | `collect_new_coins.py` → `ohlcv1m` | BTC, ETH, ZEC 1m | Dec 13 11:27 – now | 762–769 each | 100% of minutes |
| Print tapes | `scout/feeds/orderflow_*.jsonl`, `live/tape_*.jsonl` | 6 coins only | SOL from Jul 15; BTC from Oct 24; others Oct 24 – Nov 14 | 2,577 – 3,017,956 | 17–100% of minutes |

**Thin or missing:** August, October and November at 1-minute resolution; nine of
the 13 coins at print level; depth before Sep 20 except SOL. Kraken's OHLC keeps
only 720 bars per interval, so the 1-minute history is rebuilt from
`/0/public/Trades`.

## 2. Backfill status

`sandbox/sandbox.db` → `ohlcv1m`, 13 coins, 92,561 bars, 0 rejected, coverage
**Aug 13 00:00 – Aug 20 16:55** (7.7 days). 1,442 calls made in total. Rate 0.76
calls/s. Measured pace 94 calls per day of tape, so the remaining 116 days need
about 11,000 calls, roughly **4 hours**.

Validation: sandbox daily volume equals Kraken's 1-day OHLC to 0.0000% for all 13
coins on Aug 13 and Aug 14 (the doubled Aug 14 was found, deleted, refilled and
re-checked). Check with `python sandbox/backfill_1m.py --status`.

## 3. Depth history from the hourly table

Turnover per hour = volume in coins × that hour's close, empty hours dropped.
243,259 coin-hours in `depth_hourly`; all 207 coins in `depth_monthly.csv`.

Median hour / thin hour (10th percentile), thousands of dollars:

| Coin | Sep | Oct | Nov | Dec 1–13 |
|---|---|---|---|---|
| XRP | 1,244 / 143 | 494 / 74 | 450 / 54 | 541 / 83 |
| SOL | 822 / 73 | 455 / 66 | 393 / 52 | 697 / 133 |
| HYPE | 250 / 29 | 152 / 18 | 171 / 16 | 227 / 26 |
| SUI | 435 / 49 | 191 / 32 | 75 / 8 | 90 / 8 |
| AVAX | 168 / 12 | 57 / 8 | 41 / 3 | 25 / 3 |
| UNI | 118 / 14 | 54 / 7 | 41 / 3 | 28 / 4 |
| ADA | 129 / 19 | 86 / 13 | 74 / 9 | 62 / 10 |
| NEAR | 521 / 73 | 450 / 72 | 137 / 18 | 170 / 29 |
| TAO | 253 / 31 | 105 / 17 | 60 / 6 | 85 / 14 |
| TRX | 21 / 3 | 21 / 3 | 25 / 3 | 37 / 4 |
| BTC | 3,527 / 356 | 3,024 / 362 | 4,177 / 515 | 8,104 / 1,449 |
| ETH | 1,104 / 101 | 1,033 / 137 | 1,073 / 119 | 1,682 / 252 |
| ZEC | 654 / 66 | 430 / 47 | 506 / 60 | 541 / 68 |

Slot clearance on the thin hour, count of all 207 coins and of our 13:

| Slot | Sep | Oct | Nov | Dec |
|---|---|---|---|---|
| $1,000 (1× slot) | 65 (13/13) | 65 (13/13) | 38 (13/13) | 43 (13/13) |
| $2,500 (2.5×) | 45 (13/13) | 38 (13/13) | 27 (13/13) | 29 (13/13) |
| $5,000 (5×) | 31 (12/13) | 26 (12/13) | 17 (10/13) | 16 (10/13) |

TRX never clears $5,000. AVAX and UNI stop clearing it in November. November is
the thinnest month; December recovers a little.

## 4. Windows

5 full 15-day windows and one 9-day tail. Each splits 7.5 days tune / 7.5 days
unseen.

| Window | Dates | Days | Tune half | Unseen half | Hour coverage | Minute tape |
|---|---|---|---|---|---|---|
| W1 | Sep 21 – Oct 5 | 15 | Sep 21 – Sep 28 12:00 | Sep 28 12:00 – Oct 5 | 99.6% | Sep 21–30, 9 coins |
| W2 | Oct 6 – Oct 20 | 15 | Oct 6 – Oct 13 12:00 | Oct 13 12:00 – Oct 20 | 99.6% | none |
| W3 | Oct 21 – Nov 4 | 15 | Oct 21 – Oct 28 12:00 | Oct 28 12:00 – Nov 4 | 99.8% | none |
| W4 | Nov 5 – Nov 19 | 15 | Nov 5 – Nov 12 12:00 | Nov 12 12:00 – Nov 19 | 99.8% | none |
| W5 | Nov 20 – Dec 4 | 15 | Nov 20 – Nov 27 12:00 | Nov 27 12:00 – Dec 4 | 99.7% | none |
| W6 | Dec 5 – Dec 13 | 9 (tail) | Dec 5 – Dec 12 12:00 | Dec 12 12:00 – Dec 13 | 99.9% | Dec 12–13, 12 coins |

Trades in each window: W1 119, W2 1,622, W3 792, W4 133, W5 451, W6 524.

Regenerate with `python sandbox/windows.py`.

## 5. Safety note: the backfill and a reboot

The backfill runs detached (`Start-Process`, pid in `sandbox/logs/backfill.pid`).
It is **not** a service or a scheduled task, so **it does not survive a reboot**.
Sleep pauses it and it carries on when the machine wakes.

Restart it where it stopped, from
`<WORKSPACE>`:

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File sandbox\start_backfill.ps1
```

It reads its cursor per coin from `sandbox.db` and continues after the last
stored minute. A second copy exits at once because of the lock in
`sandbox/logs/backfill.lock`.

## 6. Rotation: are the coins a fixed list or a moving set?

A coin is **in** on a day when its thin hour (10th percentile of hourly turnover)
over the 7 days before that day clears the slot. The day itself is never used.
Per coin per day: `rotation.csv` (207 × 84 rows), summary `rotation.json`.

| Slot | Coins in on a typical day | Days the set changed | Coins swapped per day | Median stay | Always in | Never in | Sometimes in |
|---|---|---|---|---|---|---|---|
| $1,000 | 55 (28–93) | 80 of 82 | 5.3 | 8 days | 18 | 79 | 110 |
| $2,500 | 36 (18–81) | 75 of 82 | 4.7 | 6 days | 10 | 104 | 93 |
| $5,000 | 23 (13–67) | 73 of 82 | 3.6 | 4 days | 6 | 119 | 82 |

Plain answer: **the market rotates, but our 13 do not rotate much at $1,000.**
At $1,000 all 13 are in on 100% of days except AVAX (92%). At $5,000 only 6 are
always in, TRX is in 23% of days, AVAX 61% and UNI 57%.

A fixed list is the honest picture **for the 13 coins at the $1,000 slot**. A
rotating set is the honest picture for the wider 207 and for any slot of $2,500
or more. Fixing the 13 and rotating the rest is the accurate combination.

## 7. Coin history

`coin_history.json`. Round trip is the median cost of entry plus exit as a share
of notional. Per day is the book's own entries per active day.

| Coin | Days traded | Class | Round trip % | Trades | Per day | Signals/day | Thin Sep | Thin Nov | Thin trend | Book pnl |
|---|---|---|---|---|---|---|---|---|---|---|
| XRP | 85 | fading | 0.062 | 36 | 1.9 | 0.56 | 143k | 54k | −63% | −45 |
| SOL | 85 | steady | 0.001 | 33 | 2.2 | 0.38 | 73k | 52k | −29% | −8 |
| HYPE | 85 | fading | 0.001 | 70 | 2.5 | 0.60 | 29k | 16k | −43% | +11 |
| SUI | 85 | fading | 0.089 | 40 | 2.0 | 0.50 | 49k | 8k | −84% | −2 |
| AVAX | 85 | fading | 0.009 | 34 | 1.7 | 0.49 | 12k | 3k | −75% | −25 |
| UNI | 85 | fading | 0.011 | 75 | 3.6 | 0.61 | 14k | 3k | −76% | −21 |
| ADA | 85 | fading | 0.373 | 96 | 3.2 | 0.51 | 19k | 9k | −54% | −83 |
| NEAR | 85 | fading | 0.016 | 46 | 2.2 | 0.55 | 73k | 18k | −76% | +85 |
| TAO | 85 | fading | 0.000 | 50 | 2.0 | 0.54 | 31k | 6k | −80% | −45 |
| TRX | 85 | steady | 0.251 | 31 | 2.4 | 0.38 | 3k | 3k | −5% | −10 |
| BTC | 85 | rising | 0.000 | 38 | 2.0 | 0.46 | 356k | 515k | +45% | −128 |
| ETH | 85 | steady | 0.000 | 25 | 1.5 | 0.36 | 101k | 119k | +18% | −45 |
| ZEC | 85 | steady | 0.000 | 83 | 3.3 | 0.55 | 66k | 60k | −10% | 0 |

All 13 traded on all 85 days of stored depth. Across all 207 coins: 68 fading,
52 steady, 15 rising, 72 new or sparse (listed late or with holes).

Three best on the unseen halves (all trades, at least 5 unseen trades):
**LTC +$50 over 34**, **WIF +$46 over 44**, **XRP +$29 over 20**.
Three worst: **FARTCOIN −$404 over 70**, **S −$151 over 44**, **XPL −$125 over 73**.

The three best are small samples. FARTCOIN alone is 17% of the whole loss.

## 8. Liquidity gates re-priced per window

Each window's gate is the thin hour of the 14 days before it: never the window
itself. W1 has only 1 hour of prior depth, so no gate can be priced for it and
gated rules take no trades there.

| Window | Prior hours | Coins clearing $1,000 | $2,500 | $5,000 | Our 13 clearing $5,000 |
|---|---|---|---|---|---|
| W1 | 1 | 0 | 0 | 0 | none (no history) |
| W2 | 336 | 63 | 40 | 27 | 12 |
| W3 | 336 | 53 | 32 | 21 | 10 |
| W4 | 336 | 56 | 37 | 24 | 11 |
| W5 | 336 | 33 | 23 | 15 | 8 |
| W6 | 336 | 46 | 29 | 18 | 10 |

Effect against a fixed list, on one continuous run:

- Restricting the 40-coin book to the 13 takes the end balance from **$778 to $953**.
- Adding the 5× gate on top takes it to **$959**. The gate adds about **$6–21**;
  the coin restriction adds about **$175**.

So the gate is not the big lever. Coin choice is. Gating changes the result by
less than 5% of the loss it is meant to remove.

## 9. Running totals

Every run starts at $1,000 and carries the balance forward, window to window. No
reset. A trade's return is its `pnl_net` divided by the book's own equity before
that trade, compounded. pnl is the book's realized pnl — the rule only decides
which real round trips are allowed.

| Rule | W1 | W2 | W3 | W4 | W5 | W6 | End | Trades | Worst DD | Longest loss run |
|---|---|---|---|---|---|---|---|---|---|---|
| all trades | +13 | −82 | −91 | −53 | −6 | −3 | 778 | 3,641 | 250 | 49 |
| 13 coins | −3 | +7 | −23 | −27 | −1 | −1 | 953 | 643 | 54 | 14 |
| gate 1× | 0 | −59 | −42 | −45 | +1 | −2 | 853 | 2,082 | 152 | 31 |
| gate 2.5× | 0 | −17 | −31 | −38 | +0 | −1 | 913 | 1,243 | 92 | 18 |
| gate 5× | 0 | −6 | −20 | −34 | −2 | −1 | 938 | 757 | 65 | 18 |
| gate 1× + last window's winners | 0 | −42 | −9 | −6 | +0 | −1 | 941 | 696 | 71 | 21 |
| last window's winners | +13 | −43 | −24 | −14 | +2 | −2 | 932 | 1,259 | 95 | 39 |
| 13 coins + gate 2.5× | 0 | +7 | −23 | −27 | −1 | −1 | 955 | 615 | 54 | 14 |
| **13 coins + gate 5×** | 0 | **+8** | −20 | −28 | −1 | −1 | **959** | 537 | **51** | 14 |
| 13 coins + winners | 0 | +3 | −7 | −4 | +0 | −0 | 992 | 198 | 14 | 11 |

Two limits to read with these numbers:

- This is a **filter test on one book's realized trades**. A different coin set
  would have produced slightly different entries and exits; it is not a fresh
  simulation.
- The log mixes a $10,000 book and later a $1,000 one, with 12 balance jumps.
  Returns are chained across those jumps.

## 10. Which days are dense, and which results are weak

| Data behind a result | Windows |
|---|---|
| Minute tape for part of the window (stronger) | W1 (Sep 21–30, 9 coins), W6 (Dec 12–13, 12 coins) |
| Hourly only (weaker) | W2, W3, W4, W5 |

Every gate in section 8 is priced from **hourly** turnovers. Within-hour depth is
not measured anywhere yet. Treat W2–W5 results as hourly-precision estimates.
W1 cannot be gated at all.

## 11. The pattern, in plain words

**What repeats in every window.**

1. **Fewer, deeper coins lose less.** The 13-coin list beats the full 40-coin
   book in 5 of 6 windows. The one exception is W1, where the full book made +13
   and the 13 made −3.
2. **A higher gate loses less, inside the same universe.** From W2 to W4 the 5×
   gate is better than the 1× gate every time (−6 vs −59, −20 vs −42, −34 vs −45).
3. **The market thinned and stayed thin.** 10 of our 13 coins lost depth from
   September to November, nine of them by 29–84%. BTC (+45%) and ETH (+18%) are
   the only risers. Coins clearing $5,000 fell from 31 to 16.
4. **The book's exits are the loss engine, not the coin choice.** With no filter,
   3,641 trades turn $1,000 into $778. Any rule that cuts trades cuts the loss.

**What worked only once.**

1. The full 40-coin book making money in W1 (+13). That is the one window backed
   by the September minute tape.
2. The 13 coins + 5× gate making +8 in W2.
3. "Last window's winners" looking positive in W5 (+0) — 44 trades, noise.

**Does the same set-up win on consecutive windows?** No. The best rule changes
every window: W1 all trades, W2 the 13 coins plus the 5× gate, W3–W6 "last
window's winners" with only 8 to 66 trades. Nothing wins twice in a row.

**Is there one calibration positive in every window with a believable trade
count?** **No.** The best is **13 coins + 5× gate**: positive in 1 of 6 windows,
$1,000 → $959 over five gated windows, 537 trades, worst drawdown $51, longest
loss run 14. The "13 coins + winners" rule wins 2 of 6 but on 198 trades,
including a window with 8.

**What breaks it:** W3 and W4, Oct 21 – Nov 19. Every rule loses there, and those
are the two windows where depth fell hardest. No coin rule fixes a market that
turns over 5× less.

## 12. The best calibration I have

| Setting | Value |
|---|---|
| Universe | 13 coins: XRP, SOL, HYPE, SUI, AVAX, UNI, ADA, NEAR, TAO, TRX, BTC, ETH, ZEC |
| Gate | a coin may trade only if its thin hour (10th percentile of hourly turnover) over the 14 days before the window is at least 5× the slot = **$5,000 on a $1,000 book** |
| Rotation | re-price the gate weekly; drop a coin the day its trailing thin hour falls below $5,000 |
| Slot | $1,000 book, position notional no larger than the balance |
| Expect | about 107 trades per 15-day window, worst drawdown about $51, longest loss run about 14 |
| Measured | $1,000 → $959 over W2–W6 (five gated windows), 537 trades, 1 of 6 windows positive |

**Confidence: low.** The rule is consistent in direction (fewer, deeper coins;
higher gate) but it still loses money. It rests on one book's realized trades,
not on fresh simulated entries, and on hourly-only depth for four of six windows.
I would not size a real book on it yet.

## 13. What comes next

The backfill is at Aug 20. It needs about 1.3 hours to reach October 1, about 2.4
hours to reach November 1 and about 3.8 hours to finish December 13. After that the October and
November windows can be re-run on minute data, the gates can be priced on minutes
instead of hours, and this section can be replaced with a real calibration.

## 14. Fresh simulation: the exits on the minutes we have

Full detail in `sandbox/SIM_RESULTS.md`; code in `sandbox/sim.py`.

A fresh simulator now trades the sandbox minute bars with no borrowed trades. It
reproduces Book H's rules from `paper_books.py`: a 0.5% thrust, a pullback to the
bar midpoint, the $0.10 push, the -$1.50 net stop, the 0.30% trail, the first-bar
quick fail and the 120-minute clock.

Proof: on the September tape it makes 16 trades in 10 days (H's own lab: 26 in
15), worst trade -$1.50 (same), net +$16.70 (lab +$9.99). Trade rate and sign
agree; the win rate does not.

On H's five coins and the 10 days of September tape:

| Exit | Net | Trades | Worst | Drawdown | Unseen |
|---|---|---|---|---|---|
| a. H as it stands | +16.70 | 16 | -1.50 | 3.00 | +0.95 / 3 |
| b. no stop, trail only | **+134.51** | 33 | -0.79 | 1.98 | +5.66 / 5 |
| c. wide stop | +5.55 | 16 | -2.12 | 7.00 | -0.71 / 3 |
| d. goal, no trail | +4.05 | 16 | -1.50 | 3.00 | +0.60 / 3 |
| e. fast exit | -32.39 | 15 | -8.66 | 32.39 | -5.62 / 3 |
| f. goal or clock | +41.90 | 31 | -43.35 | 48.47 | -44.84 / 5 |

W6 has no trades: no 0.5% thrust set-up fired on the 3 days of December tape, so
it cannot test an exit. The unseen halves are 3 and 5 trades, which is a check,
not a validation. Stops fill at the stop level and failed set-ups cost nothing,
so every number is flattered.

Update (00:52 UTC): the trail-only idea was re-tested with disaster floors, a
continuous balance and a thin-spread stress. Full results in
`sandbox/SIM_RESULTS.md`. Headline: the floors cost money and save nothing,
because a 1-3% floor is wider than the 0.30% trail; trail-only with no floor is
+$396.96 continuous on 121 trades across W0 and W1, but only W1 passes the trade
count bar on both halves (69 and 36). Nothing is believable yet. H's config is
unchanged.

**Correction (01:25 UTC): the simulator dropped trades that never gained $0.10
at the clock, for free, which inflated every trail-only number below. Correct
figures are in `sandbox/DEC_RESULTS.md`. Trail-only is +$0.66 a trade on the 5m
tape (+$0.27 after slip), +$0.06 on the September/August minutes, and December's
minutes give 27 trades at +$2.36 ungated but only 3 trades at -$1.04 behind H's
depth gate.**

Update (01:20 UTC): a 5-minute tape covering 14 May - 13 Nov (30 coins, 183
days) was found and run. Separate report: `sandbox/SIM5_RESULTS.md`. It is a
different bar length and is never mixed with the minute results. Headline:
trail-only is positive in all six months, June to November, on a flat $1,000
stake (+$5,916 on 1,661 trades), and still positive with pessimistic fills
(+$3,380); H's own exit loses in every month (-$682). The edge shrinks as the
market thins (per trade $3.95 in June, $2.89 in November) but does not vanish.
The tape's volume column is a stand-in and its prices are futures-chart prices
that match spot to a median 0.01%.

<!-- gap: full-range re-run when the October and November minutes land -->
