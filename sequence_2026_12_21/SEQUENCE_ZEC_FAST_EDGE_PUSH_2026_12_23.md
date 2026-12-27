# ZECUSD fast-rule edge push: one last grid (Rocky)

- Created: 2026-12-23T02:41:30+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. No paper book started.
- Coin: ZECUSD only. Own spread 0.0599% round trip; own depth from the tape volume.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.
- Tape: the Kraken Trades rebuild of the 2026-09-21 00:00 to 2026-12-23 01:30 UTC window (`fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz`, same tape as `8f8a799` and `12e39e5`). **This rebuild is the accepted tape for now** (Anthony, 2026-12-23).
- Same split and engine as `12e39e5`: tune 2026-09-21 to 2026-11-15 (56 days, 12 start days, every 5th day); test 2026-11-16 to 2026-12-23 (37.06 days, 8 start days, every 5th day).

## Step 1 and 2 — the one edge grid on the tune half

- Grid, in the direction the edge points: move window 60m, 90m, 120m; move size 4%, 5%, 6%; hold 60m, 90m, 120m; push $0.05, $0.10; goal 1.5%, 2.5%; stop 1%, 1.5%. Wait cap = hold. 216 settings; nothing else about the rule changed.
- Tested 216. Cut: trades >= 10 and tune net > $0. Out: 12 under 10 trades, 72 net <= $0. Counting settings: 132. Max tune trades 99; max raw watch rows 1435.

| Rank | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Tune passes | Median days | Tune net $ | Trades | Floor touches |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 120 | 5 | 0.05 | 1.5 | 1.5 | 60 | 5/12 | 34.31 | $108.82 | 46 | 2 |
| 2 | 120 | 5 | 0.10 | 1.5 | 1.5 | 60 | 5/12 | 34.31 | $108.37 | 46 | 2 |
| 3 | 60 | 4 | 0.05 | 1.5 | 1.5 | 60 | 5/12 | 28.67 | $102.77 | 42 | 4 |
| 4 | 60 | 4 | 0.10 | 1.5 | 1.5 | 60 | 5/12 | 28.67 | $102.47 | 42 | 4 |
| 5 | 60 | 4 | 0.05 | 1.5 | 1.5 | 90 | 5/12 | 33.67 | $96.39 | 43 | 4 |
| 6 | 60 | 4 | 0.10 | 1.5 | 1.5 | 90 | 5/12 | 33.67 | $96.19 | 43 | 4 |
| 7 | 60 | 4 | 0.05 | 2.5 | 1.5 | 60 | 5/12 | 28.67 | $96.11 | 31 | 5 |
| 8 | 60 | 4 | 0.10 | 2.5 | 1.5 | 60 | 5/12 | 28.67 | $95.56 | 31 | 5 |
| 9 | 60 | 4 | 0.05 | 1.5 | 1.5 | 120 | 5/12 | 34.63 | $93.84 | 45 | 4 |
| 10 | 60 | 4 | 0.10 | 1.5 | 1.5 | 120 | 5/12 | 34.63 | $93.64 | 45 | 4 |

- **Best row of this grid:** move 5% over 120m, push $0.05, goal 1.5%, stop 1.5%, hold 60m — tune: 5/12 passes, median 34.31 days, floor touches 2, net $108.82 on 46 trades (stop 9 / goal 20 / time 17); depth drag mean -0.0017%/trade.
- Plain rule: Buy ZECUSD when the 1m close is +5% above the close 120 minutes before; watch row at the signal close; enter when the row shows +$0.05 profit (wait cap 60 minutes); goal +1.5%, stop -1.5%, hold 60 minutes.
- **Edge status in this grid:** window at max 120, hold at min 60, push_usd at min 0.05, goal_pct at min 1.5. On the three fields that moved (move window, move size, hold): still on the edge — window at max 120; hold at min 60.

## Step 3 — test half: three rules, same engine

| Rule | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| New grid best | 120 | 5 | 0.05 | 1.5 | 1.5 | 60 | 4/8 | 3.70 | $547.95 | 181 | 4 |
| Candidate (12e39e5): 3.5% over 48m | 48 | 3.5 | 0.10 | 1.5 | 1 | 120 | 7/8 | 6.86 | $653.59 | 234 | 1 |
| Current fast rule | 24 | 2.5 | 0.10 | 1.5 | 1 | 180 | 3/8 | 2.60 | $598.17 | 276 | 5 |

- Net $ and trades: full greedy walk of the test half from its day 0. Passes, median days, floor touches: one contest from each of the 8 test start days. Both earlier rules repeat their 12e39e5 numbers exactly.
- Tune half for context: candidate 6/12 passes, $178.52 on 62 trades; current fast rule 5/12 passes, $89.63 on 100 trades.

## Step 4 — verdict

- **No: nothing in this grid beats the candidate on unseen days. The 12e39e5 candidate stays, and widening stops here for good.** New grid best: 4/8 passes, $547.95 on 181 trades, 4 floor touches, median 3.70 days. Candidate: 7/8 passes, $653.59 on 234 trades, 1 floor touches, median 6.86 days. Current fast rule: 3/8 passes, $598.17 on 276 trades, 5 floor touches.

## Step 5 — model file

- Winner: candidate (12e39e5): move 3.5% over 48m, push $0.10, goal 1.5%, stop 1%, hold 120m. `sandbox/coin_prediction_models.json` was not changed; `models.ZECUSD` still holds the 12e39e5 candidate as `paper_rule_candidate`.
- No live rule, paper book, bot, console, Rainforest job or phone push changed; no paper book started.

## Limits

- The tune half is 56 days with 12 starts; 216 settings were tried on it, so the best tune row is in-sample. The test half is the only out-of-sample check: 37.06 days with 8 starts, and its last start has about 2 days to reach +12%.
- The tape is the Kraken Trades rebuild (accepted for now). It was not byte-compared with the Rainforest file.
- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are conservative.

## Files

- `sequence_2026_12_21/sequence_zec_fast_edge_push_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_zec_fast_edge_push_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ZEC_FAST_EDGE_PUSH_2026_12_23.md` — this report.
