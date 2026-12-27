# Print-level fills: what changes when a fill is a real print

Written 2026-12-14. New: `sandbox/prints.py` (print store), `sandbox/printsim.py`
(event engine). Live Scout, H's config and its state files were not touched.
The 1-minute backfill kept running (cursor 13 Sep at the end of this work).
Nothing committed.

## 1. What was done, and what it cost

The 1-minute backfill **does not keep prints**. `backfill_1m.py` aggregates each
page of Kraken trades into minute bars and drops the prints. So prints had to be
found or pulled again.

**Found on disk, free, no API calls:** `scout/feeds/orderflow_*.jsonl`, real
Kraken public trades already collected by the Scout.

| Coin | Prints stored | Window | Source |
|---|---|---|---|
| SOLUSD | 2,758,976 | 1 Aug – 11 Nov | `orderflow_SOLUSD_history.jsonl` + `_deep_c0` + `_trades` |
| XBTUSD | 2,437,380 | 24 Oct – 11 Nov | `orderflow_XBTUSD_deep_c0.jsonl` + `_trades` |
| ETHUSD | 799,370 | 24 Oct – 11 Nov | same |
| ADAUSD / ARBUSD / OPUSD | 31,456 / 11,933 / 2,577 | 7–11 Nov only | `_trades` |

**4,695,077 prints** after cleaning. The files carried **825,050 duplicate
timestamp-price groups** (1.35M duplicate rows, 22% of the store); a unique index
now blocks them. Stored in a separate `sandbox/prints.db`, so the running
backfill is never blocked by a write lock.

**Cost of widening further, before you spend it:** prints for the 13 sandbox
coins over the 15 days of 21 Sep – 5 Oct need about **1,400 API calls**, roughly
**40 minutes** at the measured 0.6 calls/s, and it competes with the running
backfill for the same public rate limit. The 40-coin feed has **no prints** —
it is bars only — so it cannot be widened this way. The 5-minute tape has **no
prints at all** (futures chart, volume is a stand-in), so it can only ever be a
bar cross-check, never a print test.

## 2. The proof: one trade, print by print

`python sandbox/printsim.py --prove`. Same set-up, same push level, both
engines, SOL, 21 Aug:

```
set-up bar     2026-08-21 00:21:47.000  price 88.378
push level     88.4064  (set-up + $0.10 + cost)
push print     2026-08-21 00:21:47.681  price 88.410
contest entry  88.3931  (= push print + slip 0.0002)
stop (cap)     87.8739  ($-5.00 from entry)
arming goal    88.6163  (+$2.00 from entry)

    n            time (UTC)        price        stop  armed  exit  clock  vs entry
97257   2026-08-21 00:23:59.143   88.640000   88.606890   yes                 0.30%
97258   2026-08-21 00:23:59.803   88.630000   88.606890   yes                 0.29%
97259   2026-08-21 00:24:01.814   88.620000   88.606890   yes                 0.27%
97260   2026-08-21 00:24:01.888   88.590000   88.606890   yes   HIT           0.24%

print engine    exit 88.590000 at print 97260 (stop) -> net +1.5116
hand arithmetic +1.5116
bar engine      exit 88.589169 -> net +2.1432
difference      -0.6316 on this trade
```

The trail had armed at +$2, the stop trailed to 88.6069, and print 97260 was the
first print through it. The print engine filled **at 88.5900**, which is 0.02%
below the stop — the print that broke the level, not the level.

**Where they differ, and which one I trust.** On this trade the bar engine's
exit price (88.589169) is a *level it computed*, and it sits 0.001% from a print
only by luck. The bar engine always books the level; on a gap it books a price
that never traded. The print engine books a price that did trade. **I trust the
print engine.** It is the only one of the two that cannot invent a fill.

## 3. Bars vs prints on identical set-ups

Settings: push $0.25, loss cap −$3.00, arming goal +$2.00, tight trail 0.15%,
no wide trail, clock 120, thrust 0.5%, $1,000 book, slip 0.02% each way.

| Tape | Engine | PASS | FAIL | UNFIN | win% | trades | net | net/trade | worst | DD | loss run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SOL Aug 13-31 (70 tries) | bars | 0 | 0 | 70 | 63.6 | 88 | +43.74 | **+0.50** | -4.61 | 9.21 | 2 |
| | **prints** | 0 | 0 | 70 | **35.7** | 112 | **-222.18** | **-1.98** | -5.22 | 13.87 | 3 |
| BTC/ETH/SOL Oct 24–Nov 7 (50) | bars | 0 | 0 | 50 | 26.8 | 41 | -129.06 | -3.15 | -4.80 | 9.39 | 2 |
| | **prints** | 0 | 0 | 50 | **0.0** | 57 | **-235.86** | **-4.14** | -4.98 | 14.43 | 3 |
| 6 coins Nov 7-11 (14) | bars | 0 | 0 | 14 | 58.3 | 36 | +58.19 | +1.62 | -4.63 | 7.91 | 1 |
| | **prints** | 0 | 0 | 14 | **44.4** | 36 | **-25.67** | **-0.71** | -5.45 | 10.53 | 2 |
| SOL Sep 21–Oct 5 (50) | both | 0 | 0 | 50 | - | 0 | 0.00 | - | - | - | - |

**Prints make the result worse on every tape, by $1.60 to $2.31 a trade**, and
the win rate falls 7 to 28 points. No challenge try passed on either engine here:
these are 1–3 coin tapes, and a 12% target needs many coins.

Two mechanics explain the whole gap, and both are structural:
1. **The entry is above the level.** The bar engine buys at the push level. The
   print engine buys at the print that reached it, which is already past it —
   on the proof trade, 88.410 against a level of 88.4064.
2. **The exit is below the stop.** Same on the way out: the print through the
   stop, not the stop. Both cost money in the same direction.

## 4. Loss cap sweep on print fills

Every row: 184 tries across four print tapes, 0 passes.

| loss cap | PASS | FAIL | UNFIN | win% Aug | win% Oct | win% Nov | trades | net | net/trade | worst | DD | loss run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| −$5.00 | **0** | 0 | 184 | 46.7 | 0.0 | 44.4 | 213 | -473.00 | **-2.22** | -7.87 | 18.09 | 3 |
| −$1.50 | **0** | 0 | 184 | 21.4 | 0.0 | 19.4 | 205 | -527.00 | **-2.57** | -5.45 | 15.91 | 4 |
| −$3.00 | **0** | 0 | 184 | 35.7 | 0.0 | 44.4 | 205 | -471.49 | **-2.30** | -5.45 | 15.91 | 3 |

Zero set-ups ever failed to push on the October and November print tapes; the
August tape had 8. That is the opposite of the bar tapes, where 18–24% never
pushed: with prints the push level is reached within a second of the set-up,
because the next print is already through it.

## 5. Be blunt about the ceiling

- **Print fills do not make it better. They make it worse**, by $1.60–$2.31 per
  trade, and they remove the win-rate edge the bar engine showed (63.6% → 35.7%
  on the August tape).
- The earlier "36 of 184, about one try in five" was a **bar-fill** number. On
  real prints the same rule passes **0 of 184**.
- The print sandbox is **3 coins for 14 days plus 6 coins for 4 days**. That is
  enough to measure a fill difference, which is what it was built for. It is
  **not** enough to calibrate an exit, and I will not present a print-fill pass
  count as a calibration. The honest label is: a 3-coin tape.
- What could still lift it, in the order I would try them: a different set-up
  (0.5% thrust alone has no edge once the entry is above the level), a longer
  hold that lets a winner run past the small stop, a smaller book, or picking
  coins by their own print density rather than by the scout's list. None of
  these is tested. Nothing in this file says they work.

## 6. The numbers that decide it

| Question | Number |
|---|---|
| Best setting on print fills | push $0.25, cap −$5.00, goal +$2.00, trail 0.15% — **least bad**, not good |
| Its challenge passes | **0 of 184 tries** |
| Its net per trade | **−$2.22** |
| Bars said | +$0.50 a trade on the same tape, same set-ups |
| **Do not fund this yet** | **net per trade on real prints is −$2.22; it must be above +$1.00 before the 12% target is reachable at all** |
