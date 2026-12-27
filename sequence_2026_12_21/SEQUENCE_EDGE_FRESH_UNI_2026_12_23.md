# UNIUSD edge push and fresh-tape proof (Rocky)

- Created: 2026-12-23T02:20:04+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. Sandbox model and tally files were not changed.
- Coin: UNIUSD only. Own spread 0.0548% round trip; own depth from tape volume.
- Contest path (same as before): $1,000 start, target +12% ($1,120), floor -3% ($970); floor on the worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.
- Cut (same as before): main trades >= 10, main net > $0, unseen net > $0; thin row = main trades < 10 or unseen trades < 5, kept out of the verdict. Rank: main passes, main net, fewer floor touches, unseen net, fewer main trades.

## Step 1 — push the pattern once more (old tape)

- Tape: `race_bars_back.npz`, main slice days 0..223 (45 starts every 5th day), unseen slice days 224..262 (8 starts).
- Grid: window 20, 30 min; dip 2.5, 3.0%; pullback 2.5, 3.0, 3.5, 4.0%; push $2.50; goal 8, 10, 12%; stop 3, 4, 5%; hold 45, 60 min. 288 settings.
- Tested 288; counting 201; thin 0; max main trades in any setting 45; max raw dip rows 62.

| Rank | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes /45 | Median days | Net $ | Trades | Unseen net $ | Unseen trades | Floor touches | Edge? |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 20 | 2.5 | 2.5 | 2.50 | 8 | 4 | 60 | 17/45 | 31.05 | $255.81 | 32 | $106.72 | 20 | 17 | EDGE: W at min 20, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, goal_pct at min 8, hold at max 60 |
| 2 | 20 | 2.5 | 2.5 | 2.50 | 8 | 5 | 60 | 17/45 | 31.05 | $255.81 | 32 | $106.72 | 20 | 17 | EDGE: W at min 20, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, goal_pct at min 8, stop_pct at max 5, hold at max 60 |
| 3 | 20 | 2.5 | 2.5 | 2.50 | 10 | 4 | 60 | 17/45 | 31.06 | $255.25 | 32 | $106.72 | 20 | 17 | EDGE: W at min 20, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, hold at max 60 |
| 4 | 20 | 2.5 | 2.5 | 2.50 | 10 | 5 | 60 | 17/45 | 31.06 | $255.25 | 32 | $106.72 | 20 | 17 | EDGE: W at min 20, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, stop_pct at max 5, hold at max 60 |
| 5 | 20 | 2.5 | 2.5 | 2.50 | 12 | 4 | 60 | 17/45 | 31.06 | $255.25 | 32 | $106.72 | 20 | 17 | EDGE: W at min 20, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, goal_pct at max 12, hold at max 60 |
| 6 | 20 | 2.5 | 2.5 | 2.50 | 12 | 5 | 60 | 17/45 | 31.06 | $255.25 | 32 | $106.72 | 20 | 17 | EDGE: W at min 20, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, goal_pct at max 12, stop_pct at max 5, hold at max 60 |
| 7 | 30 | 2.5 | 2.5 | 2.50 | 8 | 4 | 60 | 14/45 | 26.74 | $179.33 | 41 | $45.78 | 33 | 17 | EDGE: W at max 30, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, goal_pct at min 8, hold at max 60 |
| 8 | 30 | 2.5 | 2.5 | 2.50 | 8 | 5 | 60 | 14/45 | 26.74 | $179.33 | 41 | $45.78 | 33 | 17 | EDGE: W at max 30, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, goal_pct at min 8, stop_pct at max 5, hold at max 60 |
| 9 | 30 | 2.5 | 2.5 | 2.50 | 10 | 4 | 60 | 14/45 | 26.74 | $178.78 | 41 | $45.78 | 33 | 17 | EDGE: W at max 30, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, hold at max 60 |
| 10 | 30 | 2.5 | 2.5 | 2.50 | 10 | 5 | 60 | 14/45 | 26.74 | $178.78 | 41 | $45.78 | 33 | 17 | EDGE: W at max 30, dip_pct at min 2.5, pullback_pct at min 2.5, push_usd at min 2.5, push_usd at max 2.5, stop_pct at max 5, hold at max 60 |

- **Best row of Step 1:** W 20m, dip 2.5%, pullback 2.5%, push $2.50, goal 8%, stop 4%, hold 60m — 17/45 passes, median 31.05 days, floor touches 17, net $255.81 on 32 trades (stop 0 / goal 1 / time 31), unseen net $106.72 on 20 trades.
- **Edge:** this grid has only two window values (20, 30) and one push value ($2.50), so those fields always sit on a list end. On the four fields the pattern moved (pullback, goal, stop, hold): **STILL ON THE EDGE** — pullback_pct at min 2.5; goal_pct at min 8; hold at max 60. Stop widening.
- Compared with the 8420608 edges (pullback 2.0% max, goal 8% max, stop 3% max, hold 60m min): left pullback_pct, stop_pct; still at goal_pct, hold.
- Compare with the 8420608 best row (W 20m, dip 2.5%, pullback 2.0%, push $2.50, goal 8%, stop 3%, hold 60m: 33/45 passes, +$337.21 on 40 trades, unseen +$151.31 on 17 trades): this new grid does not contain pullback 2.0%, and its own best row is weaker (17/45, +$255.81). Pushing pullback up, goal up and hold down did not help. The best row sits at the low end of pullback and goal and the long end of hold: still on the edge, so no more widening.

## Step 2 — the fresh tape (2026-09-21 to 2026-12-23, never scored)

- Rainforest disk was not reachable from this machine. The fresh tape was rebuilt locally from Kraken public Trades with the committed backfill method (`sandbox/backfill_gap_1m_2026_12_23.py`), the same route the one-life report used. Source and window match the Rainforest gap tape `race_bars_gap_2026_09_20.npz` for UNIUSD: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), dense 1m grid, quiet minutes flat-filled with prior close, OK=False.
- Tape on disk: `sequence_2026_12_21/fresh_tape_build_uni/race_bars_gap_uni_2026_09_21.npz` — 134010 minutes = 93.0625 days; UNIUSD real bars 100393 (74.9% of minutes valid).
- **Start days: 19** (every 5th day: 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90).

| Rule | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches | Holds? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| current UNI rule (model entry, 9f7aa64) | 30 | 3 | 0.9 | 0.25 | 3 | 2 | 240 | 1/19 | 43.97 | $37.49 | 53 | 13 | YES |
| Step 1 winner | 20 | 2.5 | 2.5 | 2.50 | 8 | 4 | 60 | 0/19 | - | $-130.26 | 38 | 15 | NO |

- Net $ and trades: full greedy walk of the fresh slice from day 0 with the same rules (own spread and depth). Passes, median days and floor touches: one contest from each start day that exists on the tape.
- Outcome counts on the fresh slice: current UNI rule (model entry, 9f7aa64): stop 24, goal 15, time 14; Step 1 winner: stop 2, goal 0, time 36.
- **Current UNI rule on fresh data:** **HOLDS** (at least 1 pass and net > $0) — 1/19 passes, median 43.97 days, net $37.49 on 53 trades, floor touches 13. One pass in 19 starts and a small net: treat this as a weak hold only.
- **Step 1 winner on fresh data:** **DOES NOT HOLD** — 0/19 passes, median n/a (no passes), net $-130.26 on 38 trades, floor touches 15.

## Limits

- The fresh slice is 93.06 days with 19 starts every 5th day; the last start has only about 3 days to reach +12%. A pass count of 0 or 1 of 19 is a rough read, not a long proof.
- The fresh tape was rebuilt from Kraken Trades on this machine, not copied from Rainforest. The method and source are the same, but the two files were not byte-compared.
- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are conservative.
- Sandbox model and tally files were not changed; no live rule, book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_edge_fresh_uni_2026_12_23.py` — script (Step 1 grid + Step 2 fresh check).
- `sequence_2026_12_21/build_fresh_uni_tape_2026_12_23.py` — fresh UNIUSD tape rebuild from Kraken Trades.
- `sequence_2026_12_21/sweep_out/sequence_edge_fresh_uni_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_EDGE_FRESH_UNI_2026_12_23.md` — this report.
