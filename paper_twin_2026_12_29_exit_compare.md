# Exit comparison A-D

Status: **pending**. No comparison numbers are claimed.

The racer-enabled twin is much slower than the old tape. The 1k tier alone took about 14 minutes
on path 0 with 12 workers. The four exit variants did not finish in the available run time.

The code supports all four modes:

- `--exit-mode A`: live exit (goal +3.022%, stop -2.671%, hold 1127 min, sizes 25/50/20/5).
- `--exit-mode B`: sell half at +1%, trail second half 2% below running peak, stop -5%, hold 720 min.
- `--exit-mode C`: champion entries target +1.0%, stop -1.0%, hold 120 min; push and racer keep live exit.
- `--exit-mode D`: champion size 0.5x (own win rate <40%), 1.0x (40-60%), 1.5x (>=60%); live exit.

Run the same command once per mode with the same tiers, paths, pick set and max multiplier.
