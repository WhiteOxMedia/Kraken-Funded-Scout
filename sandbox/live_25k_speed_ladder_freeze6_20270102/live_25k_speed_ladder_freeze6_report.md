# Live $25k speed ladder on twin-freeze-6 (paper only)

Tag `twin-freeze-6` at commit `53a5cd4c` (worktree code = tag; no live file changed). Paper only; nothing sent to Rainforest or Rocky. Frozen tape and live folder `freeze_1_sb`.

Entry and all non-listed settings are exactly the live $25k block from the tagged `console_tier_settings.json`: crash-bid limit 4.0% under the prior 1-minute close while flat on the 54-coin contest tape, 2 saved slots, depth gate ON and bar-volume fills ON with no depth tuning, 0.40% round trip, no stop, tide slots RISING 2 / FLAT 1 / OUT 1 from `fleet_tide.compute_tide()` in the twin, rotation arm R off, coin matrix arm B off, floor $24,250. 20 paths x 138 starts = 2,760 path-starts.

Each row changes only the crash-bid ticket, the goal (+target_pct) and the hold; the matching sizing slot dollars follow the ticket. The 12 base rows are ticket $6,000 / $7,500 / $10,000 / $12,500 x goal +2% / +3% / +4% x hold 240 minutes. A 480-minute hold row is added only for each base row that beats the live shape on median days to pass (live shape median 547.69 days).

## Results table (sorted by median days to pass; rank only when floor hits are under 100)

| rank | ticket | goal % | hold min | passes / 2,760 | floor hits | median days to pass | earliest pass days | win rate % | net $/trade |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| not ranked | $12,500 | 3 | 240 | 596 (21.5942%) | 2164 | 234.47 | 109.10 | 39.44 | -19.80 |
| not ranked | $7,500 | 3 | 480 | 2071 (75.0362%) | 689 | 234.72 | 104.33 | 56.83 | +48.47 |
| not ranked | $12,500 | 2 | 480 | 99 (3.5870%) | 2661 | 236.27 | 194.05 | 41.86 | -57.61 |
| not ranked | $7,500 | 3 | 240 | 1961 (71.0507%) | 799 | 240.33 | 104.33 | 55.07 | +44.32 |
| not ranked | $12,500 | 2 | 240 | 80 (2.8986%) | 2680 | 242.77 | 203.27 | 38.35 | -60.84 |
| not ranked | $12,500 | 3 | 480 | 675 (24.4565%) | 2085 | 253.67 | 70.64 | 43.64 | -13.53 |
| not ranked | $7,500 | 2 | 480 | 1767 (64.0217%) | 993 | 270.27 | 128.27 | 60.16 | +30.75 |
| not ranked | $10,000 | 4 | 240 | 105 (3.8043%) | 2655 | 272.05 | 196.62 | 36.70 | -58.13 |
| not ranked | $10,000 | 2 | 240 | 243 (8.8043%) | 2517 | 273.27 | 185.07 | 43.69 | -35.27 |
| not ranked | $7,500 | 2 | 240 | 1792 (64.9275%) | 968 | 287.42 | 129.10 | 58.48 | +30.81 |
| not ranked | $6,000 | 3 | 480 | 2209 (80.0362%) | 551 | 292.00 | 146.18 | 57.36 | +42.45 |
| not ranked | $10,000 | 4 | 480 | 342 (12.3913%) | 2418 | 293.55 | 165.72 | 39.96 | -31.14 |
| not ranked | $7,500 | 4 | 480 | 1157 (41.9203%) | 1603 | 298.88 | 105.72 | 46.39 | +19.07 |
| not ranked | $10,000 | 3 | 480 | 1043 (37.7899%) | 1717 | 301.32 | 77.72 | 46.96 | +0.26 |
| not ranked | $6,000 | 3 | 240 | 2169 (78.5870%) | 591 | 303.86 | 154.18 | 55.72 | +40.88 |
| not ranked | $10,000 | 3 | 240 | 873 (31.6304%) | 1887 | 308.03 | 93.72 | 44.09 | -9.78 |
| not ranked | $7,500 | 4 | 240 | 747 (27.0652%) | 2013 | 344.57 | 150.86 | 43.93 | +12.08 |
| not ranked | $6,000 | 4 | 480 | 1254 (45.4348%) | 1506 | 362.47 | 193.62 | 46.55 | +22.32 |
| not ranked | $10,000 | 2 | 480 | 426 (15.4348%) | 2334 | 375.87 | 163.27 | 47.86 | -25.46 |
| not ranked | $6,000 | 2 | 480 | 2049 (74.2391%) | 711 | 378.31 | 173.27 | 61.75 | +30.42 |
| not ranked | $6,000 | 2 | 240 | 1965 (71.1957%) | 795 | 382.27 | 173.27 | 59.49 | +28.30 |
| not ranked | $6,000 | 4 | 240 | 743 (26.9203%) | 2017 | 409.33 | 206.05 | 44.28 | +11.27 |
| not ranked | $12,500 | 4 | 240 | 0 (0.0000%) | 2760 | N/A | N/A | 24.49 | -95.28 |

No row has floor hits under 100, so no row gets a rank under the floor-hits-under-100 rule. All rows are shown above sorted by median days to pass and marked "not ranked".

Live shape reference (PR #71): ticket $3,000, goal +2%, hold 240 min, 2752 / 2,760 passes, 8 floor hits, median 547.69 days to pass, earliest 358.67 days, win rate 63.36%, net per trade +$19.3448.

Base rows that beat the live shape on median days to pass: t10000_g2_h240, t10000_g3_h240, t10000_g4_h240, t12500_g2_h240, t12500_g3_h240, t6000_g2_h240, t6000_g3_h240, t6000_g4_h240, t7500_g2_h240, t7500_g3_h240, t7500_g4_h240.

## Details and validation

- `t12500_g3_h240`: entries 45640; closed 45640; wins 18001; total net $-903718.62; worst trade $-1622.74; max open 2/2; exits target 11145 / time 31776 / stop 0; partial fills 6706; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t7500_g3_h480`: entries 81575; closed 81575; wins 46357; total net $+3953623.65; worst trade $-999.51; max open 2/2; exits target 35135 / time 43933 / stop 0; partial fills 8046; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t12500_g2_h480`: entries 39450; closed 39450; wins 16513; total net $-2272768.16; worst trade $-1630.70; max open 2/2; exits target 11643 / time 24771 / stop 0; partial fills 5775; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t7500_g3_h240`: entries 79609; closed 79609; wins 43838; total net $+3527975.20; worst trade $-995.30; max open 2/2; exits target 32742 / time 44327 / stop 0; partial fills 8087; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t12500_g2_h240`: entries 38651; closed 38651; wins 14824; total net $-2351432.22; worst trade $-1591.80; max open 2/2; exits target 10277 / time 25293 / stop 0; partial fills 6012; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t12500_g3_h480`: entries 43702; closed 43702; wins 19072; total net $-591421.56; worst trade $-1648.29; max open 2/2; exits target 11477 / time 29387 / stop 0; partial fills 6524; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t7500_g2_h480`: entries 100711; closed 100711; wins 60588; total net $+3097105.49; worst trade $-1003.32; max open 2/2; exits target 51233 / time 47209 / stop 0; partial fills 9197; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t10000_g4_h240`: entries 29554; closed 29554; wins 10845; total net $-1718062.28; worst trade $-2046.72; max open 2/2; exits target 3575 / time 23067 / stop 0; partial fills 4290; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t10000_g2_h240`: entries 71217; closed 71217; wins 31114; total net $-2511586.45; worst trade $-1310.05; max open 2/2; exits target 23432 / time 43672 / stop 0; partial fills 9807; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t7500_g2_h240`: entries 103388; closed 103388; wins 60466; total net $+3185497.93; worst trade $-1002.00; max open 2/2; exits target 51352 / time 49902 / stop 0; partial fills 9387; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t6000_g3_h480`: entries 114139; closed 114139; wins 65466; total net $+4844821.68; worst trade $-800.01; max open 2/2; exits target 50008 / time 61758 / stop 0; partial fills 10719; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t10000_g4_h480`: entries 40365; closed 40365; wins 16131; total net $-1256794.80; worst trade $-2213.27; max open 2/2; exits target 7052 / time 30194 / stop 0; partial fills 5508; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t7500_g4_h480`: entries 78560; closed 78560; wins 36443; total net $+1498050.31; worst trade $-3369.01; max open 2/2; exits target 20379 / time 54723 / stop 0; partial fills 7808; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t10000_g3_h480`: entries 64748; closed 64748; wins 30403; total net $+16591.88; worst trade $-1317.37; max open 2/2; exits target 20538 / time 40576 / stop 0; partial fills 8946; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t6000_g3_h240`: entries 115164; closed 115164; wins 64171; total net $+4707785.55; worst trade $-795.37; max open 2/2; exits target 48236 / time 64425 / stop 0; partial fills 11017; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t10000_g3_h240`: entries 66268; closed 66268; wins 29217; total net $-647798.83; worst trade $-1312.44; max open 2/2; exits target 19628 / time 42742 / stop 0; partial fills 8998; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t7500_g4_h240`: entries 74484; closed 74484; wins 32723; total net $+899754.95; worst trade $-3359.03; max open 2/2; exits target 16124 / time 54845 / stop 0; partial fills 7436; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t6000_g4_h480`: entries 113078; closed 113078; wins 52639; total net $+2523477.05; worst trade $-2706.33; max open 2/2; exits target 30435 / time 79453 / stop 0; partial fills 10746; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t10000_g2_h480`: entries 70548; closed 70548; wins 33764; total net $-1795925.67; worst trade $-1339.10; max open 2/2; exits target 25822 / time 40839 / stop 0; partial fills 9487; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t6000_g2_h480`: entries 147396; closed 147396; wins 91015; total net $+4483284.30; worst trade $-796.98; max open 2/2; exits target 77186 / time 68274 / stop 0; partial fills 12639; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t6000_g2_h240`: entries 147109; closed 147109; wins 87514; total net $+4162748.34; worst trade $-799.48; max open 2/2; exits target 73995 / time 71147 / stop 0; partial fills 12965; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t6000_g4_h240`: entries 108493; closed 108493; wins 48045; total net $+1222484.85; worst trade $-2696.50; max open 2/2; exits target 24371 / time 80585 / stop 0; partial fills 10798; metric files 2698 (138 det + 2560 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.
- `t12500_g4_h240`: entries 14432; closed 14432; wins 3534; total net $-1375068.12; worst trade $-2559.12; max open 2/2; exits target 840 / time 11117 / stop 0; partial fills 2289; metric files 2218 (138 det + 2080 boot), errors 0; entries match=True, closes match=True, net match=True, outcome keys 2,760=True; validation OK=True.

Raw summary totals are compared with the sum of per-path metrics JSON files: entries, closes and net cents, plus 2,760 path-start outcomes.

## Rerun

```
python make_configs.py   # build the 12 hold-240 and 11 hold-480 configs
bash run_rows.sh base    # run the 12 hold-240 rows
bash run_rows.sh hold480 t6000:g2 t6000:g3 t6000:g4 t7500:g2 t7500:g3 t7500:g4 t10000:g2 t10000:g3 t10000:g4 t12500:g2 t12500:g3
python build_report.py
```
