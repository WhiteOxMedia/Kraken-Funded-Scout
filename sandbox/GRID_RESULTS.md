# Full grid on real prints — set-ups, exits, and the entry distance

Written 2026-12-14. New: `sandbox/grid.py`, `sandbox/grid_top.py`,
`sandbox/printcollect.py`. Judged on **prints only**, with owner's accounting:
the contest starts at the push, no push means no trade and no loss. Bars appear
nowhere in this file.

Live Scout, H's config and its state files were not touched. Nothing committed.
The 1-minute backfill kept running (cursor 13 Sep at the end of this work).

> **CORRECTION (see `RUN_DISTANCE.md`).** The net-per-trade figures below are
> withdrawn. The grid counted a trade only if its try had not yet resolved, so
> trades after a pass or a fail were dropped and losses were truncated. The
> pass counts stand. Measured honestly, the best combination makes **-$0.46 a
> trade**, not +$1.61.

## 1. The print pull is prepared and gated, not spent

`printcollect.py` pulls the 13 coins, 21 Sep – 30 Nov, into `prints.db`.

| Item | Number |
|---|---|
| Full window (71 days, 13 coins) | **~6,700 calls, ~2.5 hours** at 0.75 calls/s |
| First slice (21–30 Sep, the thinning month we lack) | **~1,200 calls, ~27 minutes** |
| Guard | refuses to start until the backfill cursor passes **1 Oct**; cursor is 13 Sep, so it has **not started** |
| Rate | 1.4 s per call, slower than the backfill's 1.0 s, so the backfill keeps priority |
| Pause | 60 s if the backfill heartbeat is older than 10 minutes |

It writes only to `prints.db`, never to `sandbox.db`.

## 2. The grid: 15,552 combinations

Cross product, wide first on the longest print tape (SOL prints, 13–31 Aug,
19 days, 1 coin, 70 tries):

| Knob | Values | Count |
|---|---|---|
| set-up family | s0, a, b, c | 4 |
| spike | 0.2%, 0.3%, 0.5%, 1.0% | 4 |
| push | $0.10, $0.25, $0.50 | 3 |
| stake | $1,000, $500 | 2 |
| loss cap | $1.50, $3.00, $5.00 | 3 |
| arming goal | +$2.00, +$4.50, never | 3 |
| trail after arming | 0.15%, 0.30%, 0.50% | 3 |
| clock | 30, 120, 240 min | 3 |
| wide trail | 0.50%, off | 2 |
| **total** | | **15,552** |

**141 of 15,552 combinations passed at least one try.** The best 100 by pass
count and the best 100 by net per trade were then replayed on the October and
November print tapes.

## 3. Top of the grid, by pass count (SOL prints, 13–31 Aug)

| family | spike | push | stake | cap | goal | trail | clock | PASS | trades | net/trade | win% | dist |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **b** | 0.2% | 0.25 | 1000 | 5.00 | never | any | 240 | **13 of 70** | 746 | **+1.61** | 36.5 | -0.118% |
| b | 0.2% | 0.10 | 1000 | 5.00 | never | any | 240 | 13 of 70 | 765 | +1.58 | 36.5 | -0.128% |
| **c** | 0.2% | 0.10 | 500 | 5.00 | never | any | 240 | **12 of 70** | 809 | **+1.29** | 53.4 | -0.107% |
| b | 0.2% | 0.25 | 500 | 5.00 | +4.00 | 0.50% | 240 | 10 of 70 | 1156 | +1.24 | 60.9 | -0.097% |

Top by **net per trade**: family c, spike 1.0%, 8 trades, +$6.86, 100% win.
**Ignore it** — 8 trades is not a result, and it produces 0 trades on October.

Note what the winners have in common: **goal never, cap $5.00, clock 240**.
That is the "longer hold past the small stop" lever, and it is worth more than
any trail setting in the grid.

## 4. The set-ups, with the distance that matters

SOL prints, best exit per family and spike. `dist` is the entry price against
the **spike high** — negative means the entry is below it.

| family | spike | set-ups | pushed | never pushed | push% | win% | net/trade | PASS | dist |
|---|---|---|---|---|---|---|---|---|---|
| s0 current | 0.2% | 246 | 242 | 4 | 98% | 22.4 | **-1.21** | 4 | **-0.001%** |
| s0 current | 0.5% | 21 | 21 | 0 | 100% | 61.4 | +0.04 | 0 | -0.129% |
| a low push | 0.3% | 87 | 87 | 0 | 100% | 60.5 | -0.57 | 0 | -0.042% |
| a low push | 0.5% | 21 | 21 | 0 | 100% | 61.9 | +0.10 | 0 | -0.151% |
| **b limit** | 0.2% | 246 | 242 | 4 | 98% | 36.5 | **+1.61** | 13 | -0.118% |
| b limit | 0.5% | 21 | 20 | 1 | 95% | 65.0 | +3.49 | 0 | -0.388% |
| **c green bar** | 0.2% | 246 | 227 | 19 | 92% | 53.4 | **+1.29** | 12 | -0.107% |
| c green bar | 0.3% | 87 | 82 | 5 | 94% | 44.9 | +0.10 | 0 | -0.190% |

**This is owner's point, measured.** The current rule at a 0.2% spike puts the
entry **0.001% below the spike high** — it buys at the top — and loses $1.21 a
trade with a 22% win rate. Move the entry **0.11% below the high** with a limit
at the pullback low and the same tape gives +$1.61 and a 36.5% win rate. The
distance from the spike high to the entry is worth about **$2.80 a trade**.

## 5. Does it survive another tape? No.

The winner above, replayed:

| Tape | PASS | trades | net/trade | win% | worst | drawdown | never pushed |
|---|---|---|---|---|---|---|---|
| SOL prints 13–31 Aug (70 tries) | **13 of 70** | 746 | **+1.61** | 36.5 | -5.29 | 96.4 | 4 |
| BTC/ETH/SOL prints 24 Oct–7 Nov (50) | 10 of 50 | 994 | **-0.32** | 33.8 | -7.35 | 100.6 | 13 |
| 6 coins prints 7–11 Nov (14) | 0 of 14 | 780 | **-1.30** | 23.8 | -12.34 | 120.1 | 11 |

Across **every** family-b combination replayed: **0 of 64 have positive net per
trade on October, 0 of 64 on November.** For family c the best on November is
**-$0.18**. The August number is one coin, nineteen days, and it does not repeat.

## 6. The two other levers

**Longer hold.** It works, and it is the biggest single lever in the grid: every
top row has the arming goal set to never, a $5.00 cap and a 240-minute clock.
It is worth about $1.00–2.00 a trade on the August tape. On October and November
it does not rescue the result (still negative), so it is necessary and not
sufficient.

**Coin by print density.** Not monotone, so the rule fails:

| coin | prints/min | set-ups | pushed | win% | net/trade | PASS | trades |
|---|---|---|---|---|---|---|---|
| XBTUSD | 71.8 | 49 | 46 | 37.2 | **-0.97** | 0 | 288 |
| ETHUSD | 27.7 | 90 | 85 | 41.8 | **+1.55** | 7 | 318 |
| SOLUSD | 21.0 | 119 | 114 | 24.7 | **-1.38** | 3 | 388 |

The most dense coin is the worst. The middle coin carries the result. Keeping
the top two by density gives **+$0.35** a trade against **-$0.32** for all three
— a small gain that comes from dropping the worst coin, not from density.

## 7. The answer

**Does any set-up and exit combination reach above +$1.00 net per trade on real
prints across tapes? No.**

- Best on one tape: family **b**, spike **0.2%**, limit at the pullback low,
  push **$0.25**, stake **$1,000**, cap **$5.00**, arming goal **never**,
  clock **240**. **13 of 70 tries, +$1.61 a trade, 36.5% win**, entry 0.118%
  below the spike high.
- The same settings on October: **10 of 50, -$0.32**. On November: **0 of 14,
  -$1.30**. That is the answer: +$1.61 is a one-tape number.

**The single most likely reason:** the trade still pays more in friction than
the move gives it. Entry sits 0.10–0.12% below the spike high, and the round trip
plus slip costs about 0.11%. The move and the cost are the same size, so the
result is decided by luck, tape by tape. No exit setting can fix that, which is
why 15,552 combinations produced 141 with a single pass and none that repeat.

**The next test, one number, to prove or kill it:** for every print tape, measure
the **median distance from the contest entry to the spike high**. If it is not at
least **twice the round-trip cost (about 0.22%)**, the set-up cannot pay and the
whole branch is dead. Today it is **0.10–0.12%**. Raising it means a smaller
spike, a deeper pullback, or a lower limit — and the grid already shows that a
0.3% spike with a limit entry cuts the set-up count from 246 to 87, so the trade
count falls with it. That trade-off is the next thing to measure, not another
trail width.
