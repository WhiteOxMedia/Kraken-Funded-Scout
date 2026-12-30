# Twin 1k short proof (path 7)

Short proof only: 1k tier, path/seed 7, max_mult 1, 13 start days
[39, 60, 80, 100, 110, 120, 126, 128, 130, 132, 134, 136, 137],
proven picks only. This is not a full 138-start tier run.

## Seed indexing proof
Seed 7 ran with its own boot cache path. Start day 137 was unresolved, so it
created 1 bootstrap task and 1 bootstrap result. The run exited 0 in 9.0 s.

## Mode timings (minutes for path 7)
| Mode | Wall seconds | Wall minutes | Path boot seconds | Entries | Push | Racer | Champion | Champion trades | Champion win rate | Passes | Floor hits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 32.5 | 0.54 | 0.13 | 195 | 92 | 56 | 47 | 47 | 36.17% | 3 | 10 |
| B | 21.0 | 0.35 | 1.31 | 155 | 60 | 64 | 31 | 31 | 70.97% | 4 | 9 |
| C | 48.4 | 0.81 | 5.39 | 215 | 107 | 57 | 51 | 51 | 45.10% | 4 | 9 |
| D | 48.5 | 0.81 | 5.29 | 228 | 105 | 59 | 64 | 64 | 39.06% | 4 | 9 |
| E | 33.4 | 0.56 | 0.00 | 158 | 93 | 57 | 8 | 8 | 37.50% | 2 | 11 |

## Variant E effect on 1k
Variant E changed the champion result on this sample:
- Champion entries: 47 (A) to 8 (E).
- Champion win rate: 36.17% (A) to 37.50% (E).
- Champion split armed 48, expired 854, no-trade 854.
- Champion score feedback picks 1,307.

The per-tier dials are: 1k wait 15 min, step 0.5%; 10k wait 20 min, step 0.5%;
25k wait 20 min, step 0.5%; 100k wait 30 min, step 0.5%.
