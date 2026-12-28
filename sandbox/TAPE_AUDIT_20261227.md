# Tape audit — 2026-12-27 (PAPER ONLY)

Read-only audit of the 1m replay tapes. No tape was overwritten.

## What was checked

- race_bars.npz (front 130d), race_bars_back.npz (263d), race_bars_gap_2026_09_20.npz (94d), race_bars_combined_2026_01_01_now.npz (357d), race_bars_holdout_2026_12_21.npz (6.93d).
- Dense key/length/schema checks, NaN/zero/negative prices, H>=L and O/C in [L,H], zero-volume OK bars, flat fills, longest gaps, overlap day 2026-09-20 old vs gap, combined vs holdout overlaps, pair mapping, Denver hours/DST, start horizons and H1/H2 market conditions.

## Tape integrity

- `race_bars.npz`: keys=117, minutes=[187200], avg OK=88.45%, OK_&_zeroV=30117, bad H/L=0, bad O/C range=0, NaN=0, nonpositive C=0
- `race_bars_back.npz`: keys=117, minutes=[378720], avg OK=75.23%, OK_&_zeroV=0, bad H/L=0, bad O/C range=0, NaN=0, nonpositive C=0
- `race_bars_gap_2026_09_20.npz`: keys=117, minutes=[135450], avg OK=88.93%, OK_&_zeroV=0, bad H/L=0, bad O/C range=0, NaN=0, nonpositive C=0
- `race_bars_combined_2026_01_01_now.npz`: keys=117, minutes=[512730], avg OK=78.8%, OK_&_zeroV=0, bad H/L=0, bad O/C range=0, NaN=0, nonpositive C=0
- `race_bars_holdout_2026_12_21.npz`: keys=117, minutes=[10002], avg OK=100.0%, OK_&_zeroV=67414, bad H/L=0, bad O/C range=0, NaN=0, nonpositive C=0

Tape defects found:
- `race_bars.npz` (old front 130d) marks 30,117 zero-volume flat-fill rows OK=True; it also differs from the prints tape on 0.4-4.9% of minutes (BTC max $544, ZEC max $19.5) because it was built from sandbox.db, not prints. It does NOT feed the funded replay/ablation (which uses race_bars_combined_2026_01_01_now.npz built from race_bars_back + gap).
- `race_bars_holdout_2026_12_21.npz` (snapshot ~6.93d, file grows live) marks every row OK=True (about 67,000 zero-volume rows are flat fills); real-print coverage is only 23-77%. Fresh holdout is not used in the combined stack and is too short to score (25 days short of 31).
- Fixed copies written (originals untouched): `race_bars_ok_fixed.npz` and `race_bars_holdout_2026_12_21_ok_fixed.npz` (OK = V>0).

## Replay window (2026-08-13 -> 2026-12-25, 193,866m; H1 ends 2026-10-19T07:33:00+00:00)

- H1 avg real-bar coverage 87.98%, H2 87.19%.
- H1 coin returns: avg 60.95%; positive coins: 12/13 (TRX -1.5%).
- H2 coin returns: avg -38.52%; negative coins: 13/13.
- Max real-bar gap in H1/H2 is 51-52 minutes (2026-10-30 02:22-03:13 UTC, every coin, Kraken outage); flat-filled at prior close, volume 0, OK=False, excluded from valid trigger/exit bars.

| Coin | H1 return | H2 return | H1 OK% | H2 OK% | H2 max gap |
|---|---:|---:|---:|---:|---:|
| ADAUSD | +21.4% | -42.8% | 84.5% | 81.3% | 51m |
| AVAXUSD | +55.3% | -41.3% | 70.8% | 67.1% | 52m |
| BTCUSD | +30.6% | -42.9% | 100.0% | 99.9% | 51m |
| ETHUSD | +29.5% | -37.5% | 99.8% | 99.9% | 51m |
| HYPEUSD | +42.8% | -16.1% | 91.8% | 92.9% | 51m |
| NEARUSD | +210.6% | -57.3% | 82.4% | 90.1% | 51m |
| SOLUSD | +40.0% | -44.2% | 99.8% | 99.9% | 51m |
| SUIUSD | +48.5% | -44.2% | 83.9% | 77.8% | 51m |
| TAOUSD | +37.5% | -40.7% | 82.7% | 76.7% | 51m |
| TRXUSD | -1.5% | -14.4% | 80.2% | 82.0% | 51m |
| UNIUSD | +108.5% | -42.3% | 76.5% | 71.7% | 52m |
| XRPUSD | +31.1% | -41.6% | 99.7% | 99.7% | 51m |
| ZECUSD | +138.0% | -35.4% | 91.6% | 94.5% | 51m |

## Old vs gap join (2026-09-20 overlap)

- Close/OHLC/OK match across the 1,440-minute overlap (max close diff 0.0; OK mismatches 0). Volume differs only at print boundaries (about 0.03-0.1% of the day, e.g. ADA 37.32M vs 37.27M); not a price defect.
- Timestamps are a continuous UTC minute grid; join is 2026-09-20 23:59 -> 2026-09-21 00:00 UTC.

## H1/H2 start-horizon imbalance (replay design, not tape data)

- starts67_H1: 34 starts, avg 101.6d left, min 68.6d, 0 starts with <30d.
- starts67_H2: 33 starts, avg 34.6d left, min 2.6d, 14 starts with <30d.
- starts134_H1: 68 starts, avg 101.1d left, min 67.6d, 0 starts with <30d.
- starts134_H2: 66 starts, avg 34.1d left, min 1.6d, 29 starts with <30d.

## Fresh holdout (only what it covers)

- Covers 10002 minutes = 6.95 days (2026-12-21T00:00:00+00:00 -> 2026-12-27T22:42:00+00:00); not 31 start days, so not scoreable (meta says 25 days remaining).
- Real prints (V>0) only 23.4%-77.2% of rows; its OK flag is True on 100% of rows — a real tape defect (collector used valid=~isnan(close), so flat-fill rows in the live cache are marked OK).
- Over its 6.93 days: 9 coins positive / 4 negative (BTC +6.9%, ZEC +20.5%, ADA -5.5%, NEAR -4.7%) — a short bounce, not a 31-day score.
- Overlap with combined tape on real bars: median abs close diff <0.1% (max 3.5% on one ZEC minute); no timezone/lag shift (lag 0 best).
- Fixed copy: `race_bars_holdout_2026_12_21_ok_fixed.npz` (OK = V>0; original untouched).

## Look-ahead / timezone / mapping

- No look-ahead in replay: signals use C[t] vs C[t-W]; entry at C[t]; exits/push fills start at t+1; first_hit excludes OK=False flat bars (tmin/tmax=inf). Same-close entry is an optimistic convention, identical in H1/H2.
- Denver no-buy 20:00-24:00 check: 0 mismatches vs ZoneInfo(America/Denver) over all 193866 minutes; DST 2026-11-01 handled.
- Pair mapping: combined 13-coin tape excludes DOGE/ETC; the 43-coin replay has XDGUSD (DOGE/USD -> XDGUSD correct) and no ETC; ETCUSD was excluded for 17.61% coverage, after mapping ETCUSD -> XETCZUSD in backfill_contest_1m_2026_12_25.py.

## Verdict

**The second-half loss is real market change, not a tape defect.**
H1 (Aug13-Oct19) was a broad bull (12/13 coins positive, TRX -1.5%; avg +61.0%, BTC +30.6%, ZEC +138.0%); H2 (Oct19-Dec23) was a broad bear (13/13 negative; avg -38.5%, BTC -42.9%). The combined replay tape has no missing/duplicated timestamps, no bad OHLC, no zero-volume OK bars, and flat fills are properly OK=False and excluded from fills. The H1/H2 split also gives H2 starts far fewer future days (avg 34.6 vs 101.6 for starts67; 14/33 H2 starts have <30d), which amplifies the negative H2 net after fees. The two OK-flag defects (race_bars.npz and fresh holdout) are fixed in copies but neither feeds the combined stack, so the fixed 0.05% stack numbers are unchanged.
