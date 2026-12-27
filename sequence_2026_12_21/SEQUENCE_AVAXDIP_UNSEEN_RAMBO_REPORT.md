# AVAXUSD dip unseen-day check (Rambo)

Date: 2026-12-21. Branch: `sandbox-results`. Paper only. No book started.
No live file changed.

Rule kept: old AVAXUSD dip setting only — W=15 min, X=2.5%, pullback P=0.25*X
= 0.625%, goal 5%, stop 2.5%, hold 60 min, no trail, one position. Cost 0.08%
round trip. Entry at next 1m open, plain fill. The faster G8 setting was not
used.

## 1. Price and data found on the branch outside the Jan–Aug tuned tape

The tuned tape was `sequence_2026_12_21/race_bars_back.npz`, first 224 days
(2026-01-01..2026-08-12), 13 coins.

| File on branch | Kind | Date range | Coins | Usable for the price contest? |
|---|---|---|---|---|
| `sequence_2026_12_21/race_bars_back.npz` | 1m OHLCV price tape | 2026-01-01..2026-09-21 (263 days) | 13: ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD | Yes. First 224 days are the tuned tape. Last **39 days, 2026-08-13..2026-09-21**, were never read in the tune or prior AVAX checks. Used here. |
| `sandbox/race_bars.npz` | Four-month 1m OHLCV cache (front tape) | Expected 2026-08-13..2026-12-14 (123 days) | Same 13 | **Not on branch.** `.gitignore` excludes `sandbox/race_bars.npz`. `sandbox/race_build.py` builds it from `sandbox/sandbox.db`, which is also untracked. |
| `sandbox/history_cache_front.npz` | 15m derived feature cache | Read 2026-08-13..2026-11-12 (92 days); full tape 123 days | Same 13 | No. Returns/bias/spread/capacity features only, no OHLC bars. |
| `sandbox/pattern_front.npz` | Derived pattern masks | 2026-08-13..2026-12-14 (123 days) | Same 13 | No. Boolean masks only, no prices. |
| `sandbox/race_depth.json` | Four-month depth/turnover summary | 2026-08-13..2026-12-14 (123 days) | Same 13 | No. Per-coin summary only, no price series. |
| `sandbox/depth_monthly.csv`, `sandbox/depth_summary.json` | Monthly turnover/depth summary | Months 2026-09..2026-12 | 207 pairs (AVAX included) | No. Monthly summary only, no 1m prices. |
| `sandbox/rotation.csv` | Daily liquidity flags | 2026-09-21..2026-12-13 (84 days) | 207 pairs | No. Thin-hour USD/slot flags only, no prices. |
| `sandbox/rambo_scout_records/signals.db.gz` | Signal event database | 2026-08-18..2026-12-15 | 223 pairs, 19,183 signal rows | No. Event rows with prices, not a continuous OHLCV tape. |

Repo reports also name external files not on this branch: `sandbox.db` (1m bars
for 13 coins from 2026-08-13), `ohlcv_cache.db` (1h bars, 207 pairs,
2026-09-20..2026-12-13) and `kraken_5m_long_183d.json` (5m bars, 30 coins,
2026-05-14..2026-11-13). None was read here.

**Newest raw 1m prices on the branch:** the 39 extra days in
`race_bars_back.npz`, 2026-08-13..2026-09-21, 13 coins. AVAX has 34,346 valid
1m bars in this slice. There is no separate tracked raw front price tape on the
branch.

## 2. Contest walk on the unseen 39 days

Start: $1,000 on 2026-08-13. Target $1,120. Floor $970. Risk 5% with $1,000
slot cap (order $1,000). Floor checked on worst open mark and realised close.

- Result: **FAIL_no_target**.
- Did it reach $1,120 before $970? **No.** It hit neither.
- Days to target: **none** (data ended after 39 days).
- Final balance: **$1,028.00**.
- Worst balance: **$992.76**.
- Trades executed: **8**.
- Floor touches: **0**.

## 3. Start-day test on the unseen 39 days

Same method: start $1,000 on every 5th day, days 0,5,...,35 (8 starts; the
slice has only 39 days, so 8 starts instead of 45).

- Pass: **0 of 8** (0.0%).
- Floor touches: **1** (start day 35 = 2026-09-17; floor hit after **3.525
  days**; worst balance $969.11).
- No target at end of data: **7**.
- No trades: **0**.
- Median/best/worst passing days: **none** (no passes).

For comparison, on the 224-day tuned tape the same rule passed 25 of 45 starts
(55.6%), median 75.31 days. The unseen slice is only 39 days, which is shorter
than that median. The 7 no-target starts simply ran out of tape; this short
check does not prove the edge is gone or present. It is still the newest unseen
raw price data on the branch.

## 4. Missing full four-month tape: exact fetch/store steps

To get and store the full front tape `sandbox/race_bars.npz` (123 days,
2026-08-13..2026-12-14, 13 coins):

```
python sandbox/backfill_1m.py --status
python sandbox/backfill_1m.py
python sandbox/race_build.py
git add -f sandbox/race_bars.npz
```

`backfill_1m.py` reads Kraken public Trades from 2026-08-13 for the 13 coins
into `sandbox/sandbox.db` and resumes from its cursor. `race_build.py` writes
`sandbox/race_bars.npz`. Because `.gitignore` excludes that file, use
`git add -f` or copy it to `sequence_2026_12_21/` before commit.

If the external copy `OneDrive\Documents\WindowsPowerShell\sandbox\sandbox.db`
is still present, copy it to `sandbox/sandbox.db` and run only
`python sandbox/race_build.py`.

## 5. Bottom line

- Data found: extra 39 days 2026-08-13..2026-09-21 in `race_bars_back.npz`
  (13 coins); depth and derived caches cover to 2026-12-14 but have no 1m
  prices; the front 1m tape `sandbox/race_bars.npz` is missing from the branch.
- Contest on unseen data: **fail, no target after 39 days** (final $1,028.00,
  worst $992.76, 8 trades, no floor touch).
- Start-day count: **0/8 pass**; 1 floor touch (2026-09-17, 3.525 days);
  7 no target at tape end.
