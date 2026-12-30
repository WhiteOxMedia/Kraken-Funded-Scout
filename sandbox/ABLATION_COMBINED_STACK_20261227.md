# Combined winning stack ablation — 2026-12-27 (PAPER ONLY)

Stack: advisory survival guard (10% min size, 0.9% peak drawdown, 4h pause, 0.5x probe after), overnight no-buy 20:00–24:00 Denver ON, unfilled pick expiry 6h, racer cooldown 60 min, exit-check wait OFF (0), worth floor OFF. Scanner pushes tested at 0%, 0.05%, 0.10%. Same tape, Policy A, $1k/$10k/$25k ranked, $100k INSUFFICIENT_SAMPLE, starts67/starts134.

All-as-live baseline is shown beside each stack row. H1/H2 are the rank inside that half (1 = best by `funded_score`) among baseline + stack rows.

## scanner path

| Grid | Variant | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Max DD | Trades/start | Rank | H1 | H2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| starts67 | `baseline_live` | 73/201 | 36.3% | $-21,432 | 28 | 0 | 12/73 | 83.6% | 14.8% | 37.3 | 4 | 4 ($-11,760) | 4 ($-9,672) |
| starts67 | `stack_push_0` | 94/201 | 46.8% | $1,608 | 46 | 0 | 27/94 | 71.3% | 13.8% | 44.3 | 2 | 2 ($11,280) | 3 ($-9,672) |
| starts67 | `stack_push_0.05` | 85/201 | 42.3% | $21,768 | 55 | 0 | 5/85 | 94.1% | 14.8% | 43.4 | 1 | 1 ($31,440) | 1 ($-9,672) |
| starts67 | `stack_push_0.1` | 80/201 | 39.8% | $-7,032 | 43 | 0 | 15/80 | 81.2% | 14.8% | 39.2 | 3 | 3 ($2,640) | 2 ($-9,672) |
| starts134 | `baseline_live` | 144/402 | 35.8% | $-42,960 | 55 | 0 | 19/144 | 86.8% | 14.8% | 36.4 | 4 | 4 ($-23,424) | 4 ($-19,536) |
| starts134 | `stack_push_0` | 187/402 | 46.5% | $3,600 | 93 | 0 | 50/187 | 73.3% | 13.8% | 43.9 | 2 | 2 ($23,136) | 3 ($-19,536) |
| starts134 | `stack_push_0.05` | 169/402 | 42.0% | $43,920 | 111 | 0 | 8/169 | 95.3% | 14.8% | 42.6 | 1 | 1 ($63,456) | 1 ($-19,536) |
| starts134 | `stack_push_0.1` | 160/402 | 39.8% | $-11,280 | 88 | 0 | 25/160 | 84.4% | 14.8% | 38.7 | 3 | 3 ($8,256) | 2 ($-19,536) |

## racer path

| Grid | Variant | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Max DD | Trades/start | Rank | H1 | H2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| starts67 | `baseline_live` | 68/201 | 33.8% | $-23,160 | 10 | 5 | 46/68 | 32.4% | 21.3% | 39.1 | 2 | 2 ($-12,240) | 1 ($-10,920) |
| starts67 | `stack_racer_cd60` | 63/201 | 31.3% | $-22,104 | 12 | 2 | 35/63 | 44.4% | 19.6% | 42.5 | 1 | 1 ($-10,704) | 2 ($-11,400) |
| starts134 | `baseline_live` | 124/402 | 30.9% | $-46,800 | 15 | 7 | 86/124 | 30.6% | 21.3% | 35.9 | 2 | 2 ($-24,480) | 1 ($-22,320) |
| starts134 | `stack_racer_cd60` | 114/402 | 28.4% | $-45,552 | 19 | 3 | 61/114 | 46.5% | 19.6% | 40.5 | 1 | 1 ($-22,656) | 2 ($-22,896) |

