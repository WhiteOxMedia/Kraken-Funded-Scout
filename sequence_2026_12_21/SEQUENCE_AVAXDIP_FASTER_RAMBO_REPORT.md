# AVAXUSD dip — faster setting sweep on the 45-start judge

- Created: 2026-12-21T20:28:45.220401+00:00
- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.
- Judge: same start-day test, 45 starts (every 5th day, 2026-01-01..2026-08-09), $1,000 start, 5% risk with $1,000 slot cap (order $1,000; two-slot legs $500), target $1,120, floor $970, floor checked on worst open mark and realised close, cost 0.08% round trip, one position at a time unless marked 2pos.
- Trail: active only after the trade high reaches +2%; then trailing stop at peak high minus the trail width. Stop wins same-bar ties over goal; goal wins ties over trail.

## Key results

- Old baseline: median 75.3097 days, best 21.0257, worst 130.3097, floor touches 2/45, passes 25/45, avg trade size $1,000.00, worst balance $957.53.
- Chosen new setting: **G8 S2.5 trail_off X2.5 P0.25 1pos** — median 23.5535 days, best 6.0535, worst 115.3333, floor touches 2/45, passes 8/45, avg trade size $1,000.00, worst balance $957.53.
- Winner rule: fastest median days with floor touches <= old baseline (2/45).
- Fastest median overall (not allowed: floors rose): G5 S2.5 trail_off X2.0 P0.20 1pos — median 16.0257 days, floor touches 17/45, passes 3/45.
- Fewest floor touches overall: G5 S2.5 trail_off X2.5 P0.25 2pos_half — floors 0/45, median 137.2201 days, passes 8/45.
- Faster: Not a bigger bet: average trade size is the same ($1,000.00 vs $1,000.00), floor touches 2 vs 2, worst balance $957.53 vs $957.53. But it is not a broad gain: passes fall from 25/45 to 8/45, so the faster median is over fewer, luckier passes.

## Two slots versus one slot (baseline exits)

| Mode | Median days | Best days | Worst days | Floor touches /45 | Passes /45 | Avg trade size $ | Worst balance $ |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 position ($1,000) | 75.3097 | 21.0257 | 130.3097 | 2 | 25 | 1,000.00 | 957.53 |
| 2 positions ($500 each) | 137.2201 | 125.8479 | 154.1292 | 0 | 8 | 500.00 | 976.10 |
- Two slots do not reach the target sooner: median 137.2201 vs 75.3097 days; floor touches 0 vs 2.

## Full setting table

| Setting | Median days | Best days | Worst days | Floor touches /45 | Passes /45 |
|---|---:|---:|---:|---:|---:|
| G5 S2.5 trail_off X2.5 P0.25 1pos | 75.31 | 21.03 | 130.31 | 2 | 25 |
| G3 S1.5 trail_off X2.5 P0.25 1pos | 82.81 | 25.61 | 156.22 | 5 | 26 |
| G3 S1.5 trail0.5_after2 X2.5 P0.25 1pos | 157.80 | 145.30 | 170.30 | 5 | 6 |
| G3 S1.5 trail1.0_after2 X2.5 P0.25 1pos | 87.80 | 35.30 | 169.83 | 6 | 22 |
| G3 S1.5 trail1.5_after2 X2.5 P0.25 1pos | - | - | - | 6 | 0 |
| G3 S2.5 trail_off X2.5 P0.25 1pos | 119.91 | 104.91 | 129.91 | 2 | 7 |
| G3 S2.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 129.11 | 154.11 | 2 | 7 |
| G3 S2.5 trail1.0_after2 X2.5 P0.25 1pos | 105.30 | 45.30 | 154.12 | 2 | 25 |
| G3 S2.5 trail1.5_after2 X2.5 P0.25 1pos | 140.31 | 131.22 | 155.31 | 2 | 7 |
| G3 S3.5 trail_off X2.5 P0.25 1pos | 139.12 | 125.31 | 154.12 | 2 | 7 |
| G3 S3.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 130.31 | 154.11 | 2 | 7 |
| G3 S3.5 trail1.0_after2 X2.5 P0.25 1pos | 139.47 | 115.30 | 154.12 | 2 | 8 |
| G3 S3.5 trail1.5_after2 X2.5 P0.25 1pos | 157.33 | 144.83 | 169.83 | 2 | 6 |
| G4 S1.5 trail_off X2.5 P0.25 1pos | 81.21 | 20.31 | 155.84 | 5 | 26 |
| G4 S1.5 trail0.5_after2 X2.5 P0.25 1pos | 157.80 | 145.30 | 170.30 | 5 | 6 |
| G4 S1.5 trail1.0_after2 X2.5 P0.25 1pos | 80.30 | 45.30 | 170.30 | 6 | 15 |
| G4 S1.5 trail1.5_after2 X2.5 P0.25 1pos | - | - | - | 8 | 0 |
| G4 S2.5 trail_off X2.5 P0.25 1pos | 97.81 | 65.04 | 130.31 | 2 | 20 |
| G4 S2.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 129.11 | 154.11 | 2 | 7 |
| G4 S2.5 trail1.0_after2 X2.5 P0.25 1pos | 127.22 | 90.30 | 154.13 | 2 | 16 |
| G4 S2.5 trail1.5_after2 X2.5 P0.25 1pos | 139.13 | 115.30 | 154.13 | 3 | 7 |
| G4 S3.5 trail_off X2.5 P0.25 1pos | 129.13 | 122.03 | 137.03 | 2 | 7 |
| G4 S3.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 130.31 | 154.11 | 2 | 7 |
| G4 S3.5 trail1.0_after2 X2.5 P0.25 1pos | 135.31 | 115.30 | 154.13 | 2 | 11 |
| G4 S3.5 trail1.5_after2 X2.5 P0.25 1pos | 142.81 | 130.31 | 155.31 | 3 | 6 |
| G5 S1.5 trail_off X2.5 P0.25 1pos | 82.81 | 20.31 | 155.85 | 5 | 26 |
| G5 S1.5 trail0.5_after2 X2.5 P0.25 1pos | 157.80 | 145.30 | 170.30 | 5 | 6 |
| G5 S1.5 trail1.0_after2 X2.5 P0.25 1pos | 80.30 | 45.30 | 170.30 | 6 | 15 |
| G5 S1.5 trail1.5_after2 X2.5 P0.25 1pos | - | - | - | 8 | 0 |
| G5 S2.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 129.11 | 154.11 | 2 | 7 |
| G5 S2.5 trail1.0_after2 X2.5 P0.25 1pos | 127.22 | 90.30 | 154.13 | 2 | 16 |
| G5 S2.5 trail1.5_after2 X2.5 P0.25 1pos | 141.63 | 129.13 | 154.13 | 3 | 6 |
| G5 S3.5 trail_off X2.5 P0.25 1pos | 118.47 | 112.03 | 129.91 | 2 | 8 |
| G5 S3.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 130.31 | 154.11 | 2 | 7 |
| G5 S3.5 trail1.0_after2 X2.5 P0.25 1pos | 135.31 | 115.30 | 154.13 | 2 | 11 |
| G5 S3.5 trail1.5_after2 X2.5 P0.25 1pos | 141.63 | 129.13 | 154.13 | 3 | 6 |
| G6 S1.5 trail_off X2.5 P0.25 1pos | 82.83 | 20.33 | 155.31 | 5 | 26 |
| G6 S1.5 trail0.5_after2 X2.5 P0.25 1pos | 157.80 | 145.30 | 170.30 | 5 | 6 |
| G6 S1.5 trail1.0_after2 X2.5 P0.25 1pos | 80.30 | 45.30 | 170.30 | 6 | 15 |
| G6 S1.5 trail1.5_after2 X2.5 P0.25 1pos | 162.80 | 155.30 | 170.30 | 8 | 4 |
| G6 S2.5 trail_off X2.5 P0.25 1pos | 28.53 | 11.03 | 115.33 | 2 | 8 |
| G6 S2.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 129.11 | 154.11 | 2 | 7 |
| G6 S2.5 trail1.0_after2 X2.5 P0.25 1pos | 127.22 | 90.30 | 154.13 | 2 | 16 |
| G6 S2.5 trail1.5_after2 X2.5 P0.25 1pos | 141.63 | 129.13 | 154.13 | 3 | 6 |
| G6 S3.5 trail_off X2.5 P0.25 1pos | 80.04 | 65.04 | 124.13 | 2 | 7 |
| G6 S3.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 130.31 | 154.11 | 2 | 7 |
| G6 S3.5 trail1.0_after2 X2.5 P0.25 1pos | 135.31 | 115.30 | 154.13 | 2 | 11 |
| G6 S3.5 trail1.5_after2 X2.5 P0.25 1pos | 141.63 | 129.13 | 154.13 | 3 | 6 |
| G8 S1.5 trail_off X2.5 P0.25 1pos | 62.83 | 20.33 | 134.13 | 5 | 26 |
| G8 S1.5 trail0.5_after2 X2.5 P0.25 1pos | 157.80 | 145.30 | 170.30 | 5 | 6 |
| G8 S1.5 trail1.0_after2 X2.5 P0.25 1pos | 80.30 | 45.30 | 170.30 | 6 | 15 |
| G8 S1.5 trail1.5_after2 X2.5 P0.25 1pos | 162.80 | 155.30 | 170.30 | 8 | 4 |
| G8 S2.5 trail_off X2.5 P0.25 1pos ** | 23.55 | 6.05 | 115.33 | 2 | 8 |
| G8 S2.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 129.11 | 154.11 | 2 | 7 |
| G8 S2.5 trail1.0_after2 X2.5 P0.25 1pos | 127.22 | 90.30 | 154.13 | 2 | 16 |
| G8 S2.5 trail1.5_after2 X2.5 P0.25 1pos | 141.63 | 129.13 | 154.13 | 3 | 6 |
| G8 S3.5 trail_off X2.5 P0.25 1pos | 26.05 | 11.05 | 107.03 | 2 | 7 |
| G8 S3.5 trail0.5_after2 X2.5 P0.25 1pos | 139.83 | 130.31 | 154.11 | 2 | 7 |
| G8 S3.5 trail1.0_after2 X2.5 P0.25 1pos | 135.31 | 115.30 | 154.13 | 2 | 11 |
| G8 S3.5 trail1.5_after2 X2.5 P0.25 1pos | 141.63 | 129.13 | 154.13 | 3 | 6 |
| G5 S2.5 trail_off X2.0 P0.20 1pos | 16.03 | 11.03 | 88.80 | 17 | 3 |
| G5 S2.5 trail_off X2.0 P0.30 1pos | 21.03 | 7.32 | 36.03 | 10 | 7 |
| G5 S2.5 trail_off X2.5 P0.20 1pos | 92.81 | 35.31 | 154.13 | 5 | 24 |
| G5 S2.5 trail_off X2.5 P0.30 1pos | 100.18 | 21.03 | 124.13 | 1 | 14 |
| G5 S2.5 trail_off X3.0 P0.20 1pos | - | - | - | 1 | 0 |
| G5 S2.5 trail_off X3.0 P0.30 1pos | - | - | - | 8 | 0 |
| G5 S2.5 trail_off X2.5 P0.25 2pos_half | 137.22 | 125.85 | 154.13 | 0 | 8 |
