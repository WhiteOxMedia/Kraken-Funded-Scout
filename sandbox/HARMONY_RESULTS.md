# Round 5 — Harmony: find Book B, price the slip cushion, and the shape of a trade

Prints only. The live Scout, `prints.db` and the back collector are untouched.
Back collector left running (it writes only `sandbox/prints_back.db`).

## 1. Book result B recovered

Source: `kraken_scout/docs/SCOUT_2026-12-11.md` section 9 ("B, E AND F ON THE
SEPTEMBER TAPE"). The exact run is the 11 December `screen_september.py
--book B` replay; its state file survived at `%TEMP%/screen_september/
screen_B_state.json` and its record is copied to
`sandbox/book_b_original_record.json`. The configuration is `BOOKS["B"]` in
`kraken_scout/paper_books.py`:

| parameter | value |
|---|---|
| coins | the 40-pair book of `spreads.jsonl` at the time (the 12 trades were on ARB×2, MOODENG, OP, WIF, PYTH, ONDO, NEAR, FARTCOIN, LDO, GRASS, HBAR) |
| entry | 1-minute bar whose close is ≥ 2.00% above its open (thrust = 0.02), then a bar in the next 2 minutes whose low touches the thrust bar's midpoint (high+low)/2; buy at the next bar's open |
| push | buy push at +$0.10 net PnL (the $1,000 tier figure; close-based, once per trade); in that 11 Dec run the push was recorded but did not block a trade |
| target | +4.00% above the fill (fill exactly at the target price) |
| stop | −0.50% below the fill (fill exactly at the stop price); stop is tested before target in the same bar |
| trail | none |
| time stop | 120 minutes from the pullback bar (`push_at`) then exit at that bar's close |
| cooldown | 120 minutes after a loss only; none after a win |
| size | all-in, one position across all coins, $1,000 start, compounding |
| cost | the coin's real round-trip spread from `spreads.jsonl` (0.17–0.32% on most coins) |
| dates run | stored minute bars 1 Sep 00:00 – 1 Oct 00:00 UTC 2026; the replay itself ran 11 Dec 2026 15:08–15:25 Denver time |

Original result (the state file): **12 trades, net +$45.54**, ending balance
$1,045.55, peak balance $1,052.31, lowest balance $1,000.00 — the $970 floor
was never touched. 3 targets (+$37.92, +$37.07, +$38.96), 9 stops
(−$6.10 … −$9.38). 7 of the 12 trades reached the push; 5 did not.
This is exactly "Book result B: +$45 in twelve trades, no breach of the $970
floor".

## 2. Book B on the 13-coin print tape (21 Sep – 30 Nov 2026, Funded cost)

Engine: `sandbox/harmony.py` (`book_b_trades`), 1-minute bars rebuilt from the
prints, same rules as recovered above, one position across the 13 plan coins,
all-in, compounding, **push accounting: a set-up that never reaches the +$0.10
push is dropped and not booked** (as the task requires).

| cost | setups | dropped no push | skipped by 2h cooldown | trades | mean | median | first half | second half | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Funded 0.08% (no slip) | 14 | 2 | 7 | **5** | +$2.72 | −$5.88 | +$25.01 (1) | −$2.85 (4) | −$5.95 |
| Funded 0.08% + 0.02%/side slip (0.12%) | 14 | 2 | 7 | **5** | +$2.32 | −$6.27 | +$24.61 (1) | −$3.26 (4) | −$6.35 |

The five trades: NEARUSD 5 Oct 23:54 → clock +$25.01; TRXUSD 29 Oct stop
−$5.95; TRXUSD 30 Oct stop −$5.91; ZECUSD 14 Nov stop −$5.88; ZECUSD 22 Nov
clock +$6.32. No trade reached the 4% target (0 target, 3 stop, 2 clock). All
five reached the push.

**Under 100 trades → direction only.** The positive mean comes from one trade
(the NEARUSD clock win); the median is negative in both columns. Without the
push filter (the 11 Dec rule, where a non-pushed trade is still booked): 7
trades, mean +$0.27, median −$5.81, worst −$5.91. The sign does not change
between 0.08% and 0.12%: both means stay positive and both medians negative;
the cushion costs exactly $0.40 per trade.

## 3. Four settings, with and without the slip cushion (same tape, same cost model)

Halves are by entry time against the tape midpoint 25 Oct 12:00 UTC. "No slip"
is the Funded cost 0.08% round trip ($0.80); "with slip" adds 0.02% a side
(0.12%, $1.20 a trade). Signals, stops, targets and exits are identical in both
columns; only the cost line changes.

| setting | trades | mean no slip | mean with slip | median no slip | median with slip | h1 no slip | h2 no slip | worst no slip | worst with slip |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Book B, recovered (push accounting) | 5 | +$2.72 | +$2.32 | −$5.88 | −$6.27 | +$25.01 (1) | −$2.85 (4) | −$5.95 | −$6.35 |
| Ladder (goal +$2, trail 0.3%, cap 4%, 168h, push entry) | 117 | +$1.16 | +$0.76 | +$2.09 | +$1.69 | +$0.79 (65) | +$1.61 (52) | −$41.17 | −$41.57 |
| Round-4 rule (2 of 3 conditions, 12h exit, push entry) | 451 | +$2.84 | +$2.44 | +$2.12 | +$1.72 | +$5.80 (171) | +$1.04 (280) | −$51.92 | −$52.32 |
| Benchmark A (same ladder, slot entry, no signal/push) | 117 | +$0.27 | −$0.13 | +$2.01 | +$1.61 | +$2.15 (65) | −$2.09 (52) | −$42.02 | −$42.42 |

Notes: Book B has 5 trades (direction only). The ladder row reproduces Round 2
exactly (117 trades, mean +$1.16, h1 +$0.79, h2 +$1.61, worst −$41.17). The
Round-4 row's "both halves" use the tape midpoint; its untouched last 40%
(2 Nov onward) is 248 trades mean −$0.85 without slip and −$1.25 with slip
(Round 4). Benchmark A is included as the fourth row because the ladder needs
its null: on the same slots a random/no-signal entry made +$0.27 without slip
and −$0.13 with it.

**Is the slip cushion what is killing every row?** No. The cushion is worth
exactly $0.40 a trade at a $1,000 stake (0.04% of notional; one third of the
0.12% total). Removing it lifts every mean by $0.40 and every worst trade by
$0.40. It changes the sign of one row only — Benchmark A (−$0.13 → +$0.27) —
and does not rescue any row that fails:
- the ladder's mean is +$0.76 with the cushion and +$1.16 without; its failure
  in Round 3 was the calendar (a 168h stop starting on a Monday), not the slip;
- the Round-4 rule's untouched last 40% is negative with the cushion (−$1.25)
  and without it (−$0.85);
- Book B's positive means in both columns rest on 5 trades with a negative
  median in both.
So the slip cushion reduces the size of every positive number by $0.40 and
does not decide any verdict.

## 4. Back-tape run ready to fire in one command — and how far the data reaches

Kraken's `/0/public/Trades` was probed: XBTUSD returns prints from 2013-10-06,
ZECUSD from 2016-10-29, HYPEUSD from its listing 2026-01-28. The history is not
limited by Kraken. The second collector (`sandbox/printcollect_back.py`, started
15 Dec 2026, 1.4 s/call, 13 coins, window 1 Jan 00:00 – 21 Sep 00:00 UTC 2026)
writes only `sandbox/prints_back.db`. Current cursors (latest check): XRPUSD
2,009 calls, 2,009,000 prints stored, at 2026-03-21 14:15; the other 12 coins
not started; **0 of 13 done**. ETA about 40 hours from the start (front tape density 28,225 calls per 71
days → about 104,000 calls for 263 days × 1.4 s). It was left running.

Runner: `sandbox/harmony_back.py` (ready, not started on the partial tape).
It refuses to run unless `prints_back.db` has all 13 coins marked done and each
covers 1 Jan → 21 Sep 2026; tested now it prints "NOT READY" and exits 1.
When the tape lands, run from the project root:

```
python sandbox/harmony_back.py
```

It runs, for start dates 1 Jan, 2 Jan and 3 Jan 2026 (shifts 0, 1, 2 days so
a Monday grid cannot fake a result) to 21 Sep 2026, in time order:
Book B at 0.08% and 0.12%, the ladder at both costs, Benchmark A at both
costs, the round-4 rule at both costs, and it re-runs the Round-4
predictability table on the back tape (first-60% edges, last-40% untouched) —
the real out-of-sample test. It reads `prints_back.db` read-only and writes
`harmony_back_shift{0,1,2}.json` and `round4_table_back_s{0,1,2}.json`.

## 5. Shape: what does a trade need to make money at the Funded cost

Break-even win rate at Funded 0.08% round trip (win nets goal − 0.08%, loss
costs stop + 0.08%, no slip):

| goal ↓ / stop → | 2% | 3% | 4% | 5% |
|---|---:|---:|---:|---:|
| 1% | 69.3% | 77.0% | 81.6% | 84.7% |
| 2% | 52.0% | 61.6% | 68.0% | 72.6% |
| 3% | 41.6% | 51.3% | 58.3% | 63.5% |
| 4% | 34.7% | 44.0% | 51.0% | 56.4% |
| 5% | 29.7% | 38.5% | 45.3% | 50.8% |

What the push actually delivers: every 4 hours per coin a signal at the first
print on/after the grid, a push entry (first print ≥ signal × (1 + 0.025% +
0.07%) within 60 min; 4,269 pushes from 5,382 grids), then a first-touch race
on 1-minute bars from the next bar: goal (high ≥ goal) against stop (low ≤
stop), stop wins a tie in the same bar, unresolved exits at the 24h close;
0.08% round trip, no slip.

Delivered first-touch win rate (%):

| goal ↓ / stop → | 2% | 3% | 4% | 5% |
|---|---:|---:|---:|---:|
| 1% | 56.8% | 62.5% | 65.8% | 67.1% |
| 2% | 36.7% | 41.8% | 44.5% | 45.8% |
| 3% | 24.5% | 28.8% | 31.0% | 32.1% |
| 4% | 17.2% | 20.4% | 22.0% | 22.8% |
| 5% | 12.2% | 14.4% | 15.5% | 16.0% |

Mean net $ per push (0.08%, no slip):

| goal ↓ / stop → | 2% | 3% | 4% | 5% |
|---|---:|---:|---:|---:|
| 1% | −2.61 | −3.34 | −3.52 | −3.79 |
| 2% | −3.43 | −4.45 | −4.84 | −5.27 |
| 3% | −4.22 | −5.11 | −5.47 | −5.94 |
| 4% | −4.55 | −5.38 | −5.78 | −6.21 |
| 5% | −4.74 | −5.57 | −6.02 | −6.54 |

**The push delivers, at best, the 1% goal / 2% stop pair: 56.8% first-touch
wins against a 69.3% break-even (mean −$2.61 per push).** Every one of the 20
pairs is below its break-even win rate; the gap grows with the goal and the
stop (at 3%/4%: 31.0% delivered vs 58.3% needed; at 4%/5%: 22.8% vs 56.4%).
The shape of the push itself — a small rise then a symmetric fall — cannot pay
at the Funded cost: it gives a 1:2 win:loss at best while a 1% goal against a
2% stop needs about 69% wins, and it delivers about 57%. That answers the
question in the heading: no goal/stop pair from 1–5% against 2–5% breaks even
on the push.

## Closing answers

- **Recovered Book B parameters:** 2% 1-minute thrust, pullback to the thrust
  bar's midpoint within 2 bars, buy the next bar's open; target +4%, stop
  −0.5%, 120-minute clock, 120-minute cooldown after a loss, one position all
  in, $1,000 start, push at +$0.10 net, 40 coins with each coin's real spread,
  on 1 Sep–1 Oct 2026 minute bars (12 trades, +$45.54, lowest balance $1,000,
  $970 floor untouched). **On the 13-coin print tape at Funded cost with push
  accounting:** 5 trades (direction only, under 100), mean +$2.72, median
  −$5.88, first half +$25.01 (1 trade), second half −$2.85 (4), worst −$5.95
  at 0.08%; with the 0.12% slip: mean +$2.32, median −$6.27, worst −$6.35.
- **Is the slip cushion killing every row?** No — it costs exactly $0.40 a
  trade and changes the sign of only Benchmark A; all failures (ladder
  calendar, Round-4 out-of-sample, Book B's 5-trade sample) stay failures
  without it.
- **Break-even win rate table in one line:** goal 1%: 69.3/77.0/81.6/84.7%;
  2%: 52.0/61.6/68.0/72.6%; 3%: 41.6/51.3/58.3/63.5%; 4%: 34.7/44.0/51.0/56.4%;
  5%: 29.7/38.5/45.3/50.8% for stops 2/3/4/5% (Funded 0.08%), and the push
  delivers at best 56.8% at goal 1%/stop 2% versus 69.3% needed.
- **Exact command when the back tape lands:**
  `python sandbox/harmony_back.py` (from the project root, after
  `python sandbox/printcollect_back.py --status` shows 13 of 13 done).
