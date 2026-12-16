# Kraken Scout data inventory — 2026-12-14 00:20 UTC

Read-only look at every stored price and trade source. Nothing in the live Scout
was stopped, restarted or edited. All times UTC.

## A hard limit found before the backfill

Kraken `/0/public/OHLC` keeps only **720 bars per interval**, and `since` cannot
reach older bars. Probed today:

| interval | first bar served | bars |
|---|---|---|
| 1 minute | 2026-12-13 12:07 | 721 |
| 5 minutes | 2026-12-11 12:05 | 721 |
| 15 minutes | 2026-12-06 12:00 | 721 |
| 60 minutes | 2026-11-14 00:00 | 721 |
| 240 minutes | 2026-08-16 00:00 | 721 |

So **1-minute bars for four months do not exist at the OHLC endpoint**. The only
Kraken public source that reaches 2026-08-13 is `/0/public/Trades` (probed: XRP,
BTC and ZEC all return prints from 2026-08-13 00:00). The backfill rebuilds
1-minute bars from that tape. No key used, no order sent.

## Sources

| # | Source | File | Holds | Real range | Rows | Density |
|---|---|---|---|---|---|---|
| 1 | Scout 1-minute table | `~/Workspace/kraken_scout/ohlcv_cache.db` → `ohlcv1m` | 1m OHLCV, 43 pairs | Sep 3 06:00 – Sep 30 23:59 (40 pairs); Dec 11 11:41 – now (40 pairs); Dec 13 11:27 – now (BTC, ETH, ZEC) | 1,284,095 | Sep: 100% of bars carry trade volume, 99% of minutes present. Dec: 52–97% real, rest is flat filler. **Oct and Nov: 0 rows** |
| 2 | Scout hourly table | same DB → `ohlcv` | 1h OHLCV, 207 pairs | Sep 20 23:00 – Dec 13 23:00 | 262,199 (2,017 per pair) | 100% of hours present; 99.2–100% carry real volume for the 13 coins; 7.2% of all rows are zero-volume hours (quiet coins) |
| 3 | Signal database | `~/Workspace/kraken_scout/signals.db` → `signals` | signal rows with price, entry, stop, target | Aug 18 09:32 – Dec 13 15:29 | 19,131 | event rows, no volume — not a tape |
| 4 | Local database | `~/Workspace/kraken_scout/scout_local.db` → `scout_tournament_winners` | scan winners with prices | Oct 31 14:37 – Dec 13 23:50 | 52,633 | event rows, no volume. `scout_challenge_trades` is empty (0) |
| 5 | Contest trade log | `~/Workspace/kraken_scout/contest_trades.jsonl` | round trips: entry, exit, size, pnl, setup | Sep 3 07:28 – Dec 13 16:55 | 3,687 | 59 pairs; discrete trades, not continuous |
| 6 | Paper books | `paper_a/c/d/h.jsonl`, `paper_push.jsonl` | book events, seeds, pushes | Dec 11 09:57 – Dec 13 16:18 | 47 / 23 / 43 / 8 / 129 | events only; state files not read |
| 7 | New collector | `collect_new_coins.py` → `ohlcv1m` | 1m bars for BTC, ETH, ZEC | Dec 13 11:27 – now | 762–769 each | 100% of minutes; 81–100% carry real volume |
| 8 | Print tapes (workspace `scout/feeds`) | `orderflow_SOLUSD_history.jsonl` | SOL prints | **Jul 15 01:54 – Oct 24 23:13** | 3,017,956 | 99.5% of minutes, 20.6 prints/min (478 MB) |
| 9 | | `orderflow_XBTUSD_deep_c0.jsonl` | BTC prints | Oct 24 23:38 – Nov 7 22:10 | 1,882,131 | 99.7%, 93.8/min (287 MB) |
| 10 | | `orderflow_{SOL,ETH}USD_deep_c0.jsonl` | SOL, ETH prints | Oct 24 23:1x – Nov 7 22:10 | 530,145 / 594,891 | 99.7% |
| 11 | | `orderflow_*_trades.jsonl` (6 coins) | ADA, ARB, ETH, OP, SOL, XBT prints | Nov 7 22:10 – Nov 11 22:26 | 2,577 – 608,004 | 78–100% (OP 16.8% only) |
| 12 | | `orderflow_ADAUSD_older/deep`, `ARB`, `OP` | prints | Oct 24 22:45 – Nov 7 22:09 | 14,339 – 117,192 | ADA 80%, ARB 39%, OP 22% of minutes |
| 13 | Live tape | `scout/feeds/live/tape_*.jsonl` | 6 coins, live prints | Nov 11 22:21 – Nov 14 13:18 | 2,881 – 511,761 | XBT/ETH/SOL 100%, ADA 89%, ARB 53%, OP 30% |
| 14 | Stored marks | `scout/feeds/kraken_*_ohlc60/240.jsonl` | 6 coins, price marks only | 240m: Jul 15 – Nov 11; 60m: Oct 12 – Nov 11 | 2,880 each | **price only, no volume** — cannot price turnover |

Only six coins (ADA, ARB, ETH, OP, SOL, XBT) have print files. XRP, HYPE, SUI,
AVAX, UNI, NEAR, TAO, TRX and ZEC have **no prints** anywhere on disk.

## Month by month, for the 13 requested coins

| Month | Scout 1m | Scout hourly | Prints on disk | Sandbox 1m |
|---|---|---|---|---|
| Aug 13–31 | none | none (starts Sep 20) | SOL from Jul 15; BTC/others none until Oct 24 | filling now |
| Sep 1–30 | dense, 40 pairs, 100% real | from Sep 20 23:00 | SOL only | filling now |
| Oct 1–31 | **none** | 100% of hours | 6 coins from Oct 24 | filling now |
| Nov 1–30 | **none** | 100% of hours | 6 coins to Nov 11, tape to Nov 14 | filling now |
| Dec 1–14 | from Dec 11 (40 pairs), Dec 13 (BTC/ETH/ZEC) | to Dec 13 23:00 | none | filling now |

Thin or missing: **all of August, all of October and all of November at 1-minute
resolution**, nine of the 13 coins at print level, and any turnover history
before Sep 20 except from the seven days of SOL history that reach July.

## Backfill (Part 2), running

Table `sandbox/sandbox.db` → `ohlcv1m`: pair, minute, OHLC, volume, trade count,
buy volume, sell volume. Bars are built from prints, so a stored minute always
had a real trade. Cursor table `cursor` makes it resumable; `reject` table holds
anything that failed validation (currently 0 rows).

- 13 pairs requested: XRP, SOL, HYPE, SUI, AVAX, UNI, ADA, NEAR, TAO, TRX, BTC,
  ETH, ZEC, from 2026-08-13 00:00.
- One request per second (~0.78 calls/s measured), backoff on rate messages.
- Bars stored by day slab across all coins, so coverage grows together.

**First chunk (checked):** Aug 13 complete for all 13 coins — 12,918 bars,
13,329 prints in the first sample day for BTC, 1,413 bars for XRP, 653 for SUI.

**Validation:** daily volume from the sandbox bars equals Kraken's own 1-day
OHLC to 0.0000% for all 13 coins on Aug 13 and Aug 14. Bad bars: 0.

An earlier run had two writers and doubled Aug 14. That day was deleted, the
cursors reset, a single-instance lock added, and the refill now matches Kraken
again. Measurement, not luck.

**Estimate for the rest:** the tape is 123 days deep and the cost differs by coin
(BTC 50–56 calls/day, SOL 22–30, XRP 18–28, ZEC ~5). The first three days of tape
cost 180 calls, which projects to roughly 20,000 calls for all 123 days. At the
measured 0.78 calls/s that is **about 8 hours**; early per-coin rates put the
range at 7–12 hours until they settle. It runs detached (pid in
`sandbox/logs/backfill.pid`) and continues from its cursor if stopped.

Check it with `python sandbox/backfill_1m.py --status`; the live estimate is in
`sandbox/progress.json`.

Next parts (depth history, windows, report) wait until the data is in.
