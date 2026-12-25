# ZECUSD dip — full chain (Rambo)

- Created: 2026-12-21T21:00:59.364787+00:00
- Branch: `sandbox-results`. Paper only; no book started; no live file changed.
- Tape: `race_bars_back.npz`, 224 days (2026-01-01..2026-08-12), 1m bars. Main-tape halves: tune days 0-111, test days 112-223.
- Setup: ZECUSD dip W5 X3% (P=0.25*X=0.75%) goal 3% stop 3% hold 240 min, one position, 5% risk, cost 0.08% round trip, entry next 1m open.
- Main-tape fixed row: tune 1.025783% (14 trades), test 0.17162% (35 trades).

## 1. Contest walk per size

| Size | Start $ | Order rule | Pass | Days | Worst balance $ | Most trades in one day | Final balance $ |
|---|---:|---|---:|---:|---:|---:|---:|
| 1k | 1,000 | $1,000 slot, plain fill | PASS | 149.34 | 991.59 | 2 | 1,133.15 |
| 10k | 10,000 | $5,000 slot, plain fill | FAIL | - | 9,957.97 | 23 | 10,845.75 |
| 25k | 25,000 | $5,000 slot, depth fill | FAIL | - | 24,957.97 | 23 | 25,816.20 |
| 100k | 100,000 | $5,000 slot, depth fill | FAIL | - | 99,957.97 | 23 | 100,816.20 |

- 1k result: PASS; days 149.3417; worst $991.59; most trades in one day 2.
- Depth data: race_bars_back.npz ZECUSD_V/OK, Kraken prints_back.db; bars_ok=235701, median dollar volume=$1,175.00, p90=$22,755.72.

## 2. Start-day judge (45 starts, every 5th day)

- Passes: **2 / 45** (4.4%).
- Median days: **146.8417**; best 144.3417; worst 149.3417.
- Floor touches: 30; no target: 0; no trades: 13 (late starts had no signal); worst balance $938.32.
- Note: at $1,000 the floor buffer is $30; one 3% stop plus 0.08% cost loses about $30.80, so a start that loses its first trade can touch $970 at once.

## 3. Controls

- Real ZEC dip: **2 / 45** starts pass, median 146.8417 days, floor touches 30.
- Shuffled ZEC, 20 day-block shuffles, fixed rule: primary (real entry times, shuffled prices) 30/900 starts, mean 1.50/45, range 0..16/45; secondary (whole rule rerun) 44/900 starts, mean 2.20/45, range 0..11/45.
- Control reading: ZEC real 2/45 is not better than the shuffled ZEC max (primary 16/45, secondary 11/45), and AVAX/SOL pass 0/45. The start-day edge is not proven to belong to ZEC and is not generic across AVAX/SOL; the day-0 1k pass is fragile.

| Coin | Rule | Start passes /45 | Median days | Best days | Worst days | Floor touches | 1k contest | 1k days | 1k worst $ |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| AVAXUSD | ZEC dip W5 X3% G3% H240 | 0 / 45 | - | - | - | 8 | FAIL | 30.72 | 945.69 |
| SOLUSD | ZEC dip W5 X3% G3% H240 | 0 / 45 | - | - | - | 8 | FAIL | 30.72 | 954.69 |

## 4. Exit sweep on the 45 starts

| Setting | Median days | Best days | Worst days | Floor touches /45 | Passes /45 |
|---|---:|---:|---:|---:|---:|
| G3 S2 trail_off | 96.30 | 93.80 | 98.80 | 30 | 2 |
| G3 S2 trail1.0_after2 | 122.41 | 119.91 | 124.91 | 24 | 2 |
| G3 S3 trail_off | 146.84 | 144.34 | 149.34 | 30 | 2 |
| G3 S3 trail1.0_after2 | 146.80 | 144.30 | 149.30 | 12 | 2 |
| G4 S2 trail_off | 129.09 | 93.83 | 144.09 | 25 | 7 |
| G4 S2 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |
| G4 S3 trail_off | 96.33 | 93.83 | 98.83 | 30 | 2 |
| G4 S3 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 18 | 2 |
| G5 S2 trail_off | 105.05 | 31.02 | 134.18 | 24 | 8 |
| G5 S2 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |
| G5 S3 trail_off | 86.68 | 31.02 | 139.34 | 16 | 16 |
| G5 S3 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |
| G6 S2 trail_off | 71.34 | 30.88 | 88.84 | 24 | 8 |
| G6 S2 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |
| G6 S3 trail_off | 68.84 | 30.88 | 88.84 | 27 | 5 |
| G6 S3 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |
| G8 S2 trail_off | 23.53 | 6.03 | 63.84 | 24 | 8 |
| G8 S2 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |
| G8 S3 trail_off | 83.84 | 30.88 | 114.25 | 15 | 17 |
| G8 S3 trail1.0_after2 | 151.59 | 149.09 | 154.09 | 30 | 2 |

- Baseline: G3 S3 trail_off — median 146.8417 days, floor touches 30/45, passes 2/45.
- Chosen: **G8 S2 trail_off** — median 23.5271 days, floor touches 24/45, passes 8/45.
- Faster without more floor touches: True. Fastest row with floor touches <= baseline (30/45) is G8 S2 trail_off: median 23.5271 days vs 146.8417 baseline, floors 24 vs 30, passes 8/45 vs 2/45.

## 5. Trade shape at $1k

- Trades: 15 (11 wins, 4 losses)
- Average win: $18.84 (1.88%)
- Average loss: -$18.52 (-1.85%)
- Biggest win: $29.20 (2.92%)
- Biggest loss: -$30.80 (-3.08%)
- Longest losing run: 1
- Worst drawdown (marked): $62.20; realised: $32.40 (6.22% of $1,000 peak)

Files: `sweep_out/sequence_zecdip_full_rambo.json`, `sequence_zecdip_full_2026_12_21.py`, this report. No book started; no live file changed.
