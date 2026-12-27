# Funded phase results — after the +12% contest pass

Written 2026-12-15T11:46:35.725996+00:00

Facts: contest ends at +12%; funded floor stays 3% under the tier start; 1x spot only; 80% profit split applies to funded profits. Risk is sized as a share of the room above the floor. This is a static-floor, no-leverage test.

## Tier $1k

- Rule: narrow_rise {'lr': 6, 'rise': 0.006, 'q': 0.1} goal=0.12 stop=0.0018 trail=0.02 hold=14400 gate=none (contest passes: 15 of 123 starts)

| risk share | mode | funded accounts | final grew | peak grew | reach 2x | 2x rate | median days to 2x | reach 3x | worst balance | floor hits | mean withdrawn | median peak x |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | ride | 15 | 0 | 15 | 0 | 0.0% | None | 0 | 970.15 | 0 | 0.00 | 1.037 |
| 5% | withdraw80 | 15 | 0 | 1 | 0 | 0.0% | None | 0 | 970.00 | 0 | 94.74 | 1.000 |
| 5% | withdraw100 | 15 | 0 | 0 | 0 | 0.0% | None | 0 | 970.00 | 0 | 102.07 | 1.000 |
| 10% | ride | 15 | 0 | 15 | 0 | 0.0% | None | 0 | 966.28 | 15 | 0.00 | 1.037 |
| 10% | withdraw80 | 15 | 0 | 1 | 0 | 0.0% | None | 0 | 970.00 | 0 | 91.60 | 1.000 |
| 10% | withdraw100 | 15 | 0 | 0 | 0 | 0.0% | None | 0 | 970.00 | 0 | 98.93 | 1.000 |
| 25% | ride | 15 | 0 | 15 | 0 | 0.0% | None | 0 | 966.04 | 15 | 0.00 | 1.037 |
| 25% | withdraw80 | 15 | 0 | 1 | 0 | 0.0% | None | 0 | 969.99 | 9 | 90.27 | 1.000 |
| 25% | withdraw100 | 15 | 0 | 0 | 0 | 0.0% | None | 0 | 969.90 | 13 | 98.39 | 1.000 |
| 50% | ride | 15 | 0 | 15 | 0 | 0.0% | None | 0 | 969.34 | 15 | 0.00 | 1.037 |
| 50% | withdraw80 | 15 | 0 | 1 | 0 | 0.0% | None | 0 | 967.31 | 15 | 87.70 | 1.000 |
| 50% | withdraw100 | 15 | 0 | 0 | 0 | 0.0% | None | 0 | 968.09 | 15 | 98.10 | 1.000 |

## Tier $10k

- Rule: narrow_rise {'lr': 6, 'rise': 0.006, 'q': 0.1} goal=0.12 stop=0.0018 trail=0.02 hold=14400 gate=none (contest passes: 23 of 123 starts)

| risk share | mode | funded accounts | final grew | peak grew | reach 2x | 2x rate | median days to 2x | reach 3x | worst balance | floor hits | mean withdrawn | median peak x |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | ride | 23 | 0 | 22 | 0 | 0.0% | None | 0 | 10116.45 | 0 | 0.00 | 1.015 |
| 5% | withdraw80 | 23 | 0 | 7 | 0 | 0.0% | None | 0 | 9700.00 | 0 | 1260.11 | 1.000 |
| 5% | withdraw100 | 23 | 0 | 0 | 0 | 0.0% | None | 0 | 9700.00 | 0 | 1406.84 | 1.000 |
| 10% | ride | 23 | 0 | 22 | 0 | 0.0% | None | 0 | 10116.45 | 0 | 0.00 | 1.015 |
| 10% | withdraw80 | 23 | 0 | 7 | 0 | 0.0% | None | 0 | 9700.00 | 1 | 1250.97 | 1.000 |
| 10% | withdraw100 | 23 | 0 | 0 | 0 | 0.0% | None | 0 | 9700.00 | 0 | 1398.36 | 1.000 |
| 25% | ride | 23 | 0 | 22 | 0 | 0.0% | None | 0 | 10116.45 | 0 | 0.00 | 1.015 |
| 25% | withdraw80 | 23 | 0 | 7 | 0 | 0.0% | None | 0 | 9694.12 | 23 | 1237.13 | 1.000 |
| 25% | withdraw100 | 23 | 0 | 0 | 0 | 0.0% | None | 0 | 9697.13 | 23 | 1392.32 | 1.000 |
| 50% | ride | 23 | 0 | 22 | 0 | 0.0% | None | 0 | 10116.45 | 0 | 0.00 | 1.015 |
| 50% | withdraw80 | 23 | 0 | 7 | 0 | 0.0% | None | 0 | 9676.82 | 23 | 1224.60 | 1.000 |
| 50% | withdraw100 | 23 | 0 | 0 | 0 | 0.0% | None | 0 | 9686.98 | 23 | 1390.37 | 1.000 |

## Tier $25k

- Rule: thrust {'mins': 25, 'mv': 0.025} goal=0.065 stop=0.004 trail=None hold=60 gate=vol_confirm (contest passes: 78 of 123 starts)

| risk share | mode | funded accounts | final grew | peak grew | reach 2x | 2x rate | median days to 2x | reach 3x | worst balance | floor hits | mean withdrawn | median peak x |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | ride | 78 | 52 | 77 | 0 | 0.0% | None | 0 | 25939.35 | 0 | 0.00 | 1.133 |
| 5% | withdraw80 | 78 | 0 | 14 | 0 | 0.0% | None | 0 | 24249.99 | 12 | 4382.45 | 1.000 |
| 5% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 24238.92 | 21 | 4173.98 | 1.000 |
| 10% | ride | 78 | 52 | 77 | 0 | 0.0% | None | 0 | 25939.35 | 0 | 0.00 | 1.133 |
| 10% | withdraw80 | 78 | 0 | 14 | 0 | 0.0% | None | 0 | 24237.59 | 78 | 4364.82 | 1.000 |
| 10% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 24216.56 | 78 | 4133.21 | 1.000 |
| 25% | ride | 78 | 52 | 77 | 0 | 0.0% | None | 0 | 25939.35 | 0 | 0.00 | 1.133 |
| 25% | withdraw80 | 78 | 0 | 14 | 0 | 0.0% | None | 0 | 24201.10 | 78 | 4265.28 | 1.000 |
| 25% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 24196.56 | 78 | 4084.38 | 1.000 |
| 50% | ride | 78 | 52 | 77 | 0 | 0.0% | None | 0 | 25939.35 | 0 | 0.00 | 1.133 |
| 50% | withdraw80 | 78 | 0 | 14 | 0 | 0.0% | None | 0 | 24201.10 | 78 | 4256.26 | 1.000 |
| 50% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 24180.58 | 78 | 4076.84 | 1.000 |

## Tier $100k

- Rule: thrust {'mins': 25, 'mv': 0.025} goal=0.065 stop=0.004 trail=None hold=60 gate=vol_confirm (contest passes: 78 of 123 starts)

| risk share | mode | funded accounts | final grew | peak grew | reach 2x | 2x rate | median days to 2x | reach 3x | worst balance | floor hits | mean withdrawn | median peak x |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5% | ride | 78 | 64 | 78 | 0 | 0.0% | None | 0 | 109334.44 | 0 | 0.00 | 1.072 |
| 5% | withdraw80 | 78 | 0 | 7 | 0 | 0.0% | None | 0 | 99557.97 | 0 | 13128.16 | 1.000 |
| 5% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 96977.89 | 7 | 15795.73 | 1.000 |
| 10% | ride | 78 | 64 | 78 | 0 | 0.0% | None | 0 | 109334.44 | 0 | 0.00 | 1.072 |
| 10% | withdraw80 | 78 | 0 | 7 | 0 | 0.0% | None | 0 | 99557.97 | 0 | 13128.16 | 1.000 |
| 10% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 96977.66 | 7 | 15795.73 | 1.000 |
| 25% | ride | 78 | 64 | 78 | 0 | 0.0% | None | 0 | 109334.44 | 0 | 0.00 | 1.072 |
| 25% | withdraw80 | 78 | 0 | 7 | 0 | 0.0% | None | 0 | 99557.97 | 0 | 13128.16 | 1.000 |
| 25% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 96977.66 | 7 | 15795.73 | 1.000 |
| 50% | ride | 78 | 64 | 78 | 0 | 0.0% | None | 0 | 109334.44 | 0 | 0.00 | 1.072 |
| 50% | withdraw80 | 78 | 0 | 7 | 0 | 0.0% | None | 0 | 99557.97 | 0 | 13128.16 | 1.000 |
| 50% | withdraw100 | 78 | 0 | 0 | 0 | 0.0% | None | 0 | 96977.66 | 7 | 15795.73 | 1.000 |
