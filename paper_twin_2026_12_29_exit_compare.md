# Exit comparison A-E

Full 4-tier comparison numbers are still pending. Nothing here is a live change.

Code supports all five modes:

- `--exit-mode A`: live exit (goal +3.022%, stop -2.671%, hold 1127 min, sizes 25/50/20/5).
- `--exit-mode B`: sell half at +1%, trail second half 2% below running peak, stop -5%, hold 720 min.
- `--exit-mode C`: champion entries target +1.0%, stop -1.0%, hold 120 min; push and racer keep live exit.
- `--exit-mode D`: champion size 0.5x (own win rate <40%), 1.0x (40-60%), 1.5x (>=60%); live exit.
- `--exit-mode E`: champion split trigger on (wait_min and step_pct per tier); champion exit live; push and racer live exit.

The champion split dials are 1k 15 min / 0.5%, 10k 20 min / 0.5%, 25k 20 min / 0.5%, 100k 30 min / 0.5%.
A pick that does not rise by step_pct inside wait_min expires and is counted as no trade, not a loss.
Champion win rate per coin and per source feeds the champion score in variant E.

## Short 1k proof (path 7)

See `paper_twin_2026_12_29_proof_1k_p7.md`. All five modes ran on 1k, path 7,
13 start days, max_mult 1. On this short sample variant E changed champion entries
from 47 to 8 and champion win rate from 36.17% to 37.50%.

## Single-tier mode

Run one tier with its own out-json:

```
python paper_twin_2026_12_29.py --run --one-tier 1k --paths 0 --proven-picks-only --exit-mode A --out-json result_1k_A.json
```

## Local DB build

Build a local `ohlcv_cache.db` from the pack 1m bars:

```
python build_ohlcv_cache_from_twin.py --out ./ohlcv_cache.db
```

This writes 54 coins, 10,789,794 rows of table `ohlcv1m`. It took about 68 seconds
(1.13 minutes) on the build machine and never writes the live folder.
