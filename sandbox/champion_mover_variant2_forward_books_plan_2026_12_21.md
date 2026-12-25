# Champion mover forward paper books — variant 2 update

Written: 2026-12-21T21:36:02+00:00. Paper only; sent:false; phone_push:false; no live rule change.

Kept: the full-window variant 1 XRP book (no change to its state or rules).
Dropped: SUSD and AIXBTUSD books (data ends 2026-10-12; see `champion_mover_dropped_books_2026_12_21.md`).
Added: three variant 2 survivors with 100% full-window 5m data:

| Book key | Coin | Entry | Cooldown | Exit | Tune | Test | Shuffle max |
|---|---|---|---:|---|---:|---:|---:|
| `champ_v2_ldo_dip_1pct_0p5pct_cd240_g3_s1p5_h120_half_trail` | LDOUSD | down 1% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | $533.14 (233) | $85.79 (235) | $71.30 |
| `champ_v2_trump_up_1pct_1pct_cd240_g8_s2p5_h240_half_trail` | TRUMPUSD | up 1% over 6h, then up 1% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | $338.22 (53) | $182.88 (83) | $69.52 |
| `champ_v2_etc_dip_1pct_1pct_cd60_g5_s1p5_h240_half_trail` | ETCUSD | down 1% over 6h, then down 1% in 5m | 60m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | $190.68 (43) | $27.79 (47) | $24.63 |

Runner: watch-list path, $1,000 fresh per book, 5% risk notional capped at $1,000, $0.10 push, console rotation window, 0.08% round-trip cost. Variant 2 exits sell half at the goal and trail the rest by the stop distance. Paper only; no live entries.
