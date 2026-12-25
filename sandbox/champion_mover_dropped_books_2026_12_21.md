# Champion mover books dropped — data gap

Written: 2026-12-21T21:36:02+00:00. Paper only; no live config change.

## Dropped books

| Book key | Coin | Latest valid 5m bar | Test 5m coverage | Closed trades |
|---|---|---|---:|---:|
| `champ_susd_dip_2pct_0p25pct_g3_s1p5_h120` | SUSD | 2026-10-12T17:15:00+00:00 (both) | 61.4% | 0 |
| `champ_aixbt_dip_3pct_0p5pct_g3_s1p5_h60` | AIXBTUSD | 2026-10-12T17:15:00+00:00 (both) | 61.4% | 0 |

SUSD and AIXBTUSD have real 5m data through 2026-10-12 17:15 UTC, then a gap to 2026-12-16. Their 61.4% test coverage is below the full-window rule (>=90% real 5m bars in tune and test, last bar in Dec 16). Both books had 0 closed trades and $1,000 fresh balance, so dropping them loses no trades.

## What would refill them

1. Backfill **1m and 5m** bars for SUSD/USD and AIXBT/USD from 2026-10-13 to now, not just 5m.
2. Add both pairs to the live 1m collector so new bars keep arriving. The forward runner builds its 5m watch bars from the 1m cache; SUSD has 0 rows of 1m now, and AIXBT has only 969 recent 1m rows.
3. Rerun the variant 2 screen on the refilled full window. Restart the dropped books only if their rows still pass the tune/test/20-shuffle gates.

The dropped config and state/event/tally files are archived in `dropped_champion_books_2026_12_21/`. Variant 1 config backup: `champion_mover_forward_books_variant1_2026_12_21.json`.
