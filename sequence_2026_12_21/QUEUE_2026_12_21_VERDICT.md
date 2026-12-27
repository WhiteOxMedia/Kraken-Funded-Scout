# Queue 2026-12-21 verdict — Phase 1 sequence tests S1, S2, S5, S6, S7, S8

Date: 2026-12-21. Paper only. No live change.

Tape: `race_bars_back.npz` strict unseen window 2026-01-01..2026-08-12 (224 days, 13 coins). Holdout days 92-122 were never read.

Rule: one fixed rule per test. Only the order or timing changed. All six tests read the same tape and the same fixed `racer_config.json` active setting. Cost was 0.08% round trip charged once on exit (0.12% stress).

Bar: fee-first bar (both halves positive, at least 10 trades per half, at least 3 of 4 quarters positive at tier 1k, tier 100k trades and positive) plus the 20-run shuffled control in S8.

## What each test checked and the verdict

| Test | What it tested | Main numbers (tier 1k) | Verdict |
|---|---|---|---|
| S1 | Gate check before pick vs pick before gate. Does the order change entries or work? | Gate is `none`, so both variants made the same 5320 trades. Mean net -0.0409%; tune half -0.1028%; test half +0.0342%; 1/4 quarters positive. Shuffle max 0.0927% (gate first) and 0.1188% (pick first). Fee-first bar: fail. Beats shuffle: no. | **FAIL — dead.** Same entries and same numbers in both orders. No gain. |
| S2 | Coin memory before pick vs after pick. Does it avoid bad coins or cut winners? | `memory_before_pick`: 6332 trades, mean -0.0179%, tune -0.0346%, test +0.0024%, 2/4 quarters. `memory_after_pick`: 5320 trades, mean -0.0409%, tune -0.1028%, test +0.0342%, 1/4 quarters. Shuffle max 0.0774% and 0.0909%. Fee-first bar: fail for both. Beats shuffle: no. | **FAIL — dead.** Before-pick cut the tune loss but made the test half worse, and neither beats shuffle. |
| S5 | Floor and fee reserve check before pick vs after pick. Fewer broken floors, fewer fee-negative trades? | `reserve_before_pick`: 0 trades at 1k because the $30 cushion is below the $50 worst loss; 0/4 quarters. Other tiers matched the baseline. `reserve_after_pick`: baseline 5320 trades, mean -0.0409%, tune -0.1028%, test +0.0342%. Shuffle max 0.1291%. Fee-first bar: fail. Beats shuffle: no. | **FAIL — dead.** Before-pick blocks every 1k entry. After-pick changes nothing. |
| S6 | Overwatch tune cadence: each trade, daily, weekly. Better forward numbers without overfit? | `each_trade`: mean -0.0394%, tune -0.0866%, test +0.0269%, shuffle max 0.1801%. `daily`: mean -0.0282%, tune -0.0741%, test +0.0363%, shuffle max 0.1531%. `weekly`: mean -0.0224%, tune -0.0512%, test +0.0185%, 2/4 quarters, shuffle max 0.1665%. Fee-first bar: fail for all three. Beats shuffle: no. | **FAIL — dead.** Daily had the best test half, but the mean over the whole tape is negative and shuffle beats it. |
| S7 | Push chain order: current order vs deliver before validate. No orphan push, no ledger gap? | `current_order`: baseline 5320 trades, mean -0.0409%, test +0.0342%, 0 orphan pushes. `deliver_before_validate`: 6094 trades, mean -0.0919%, tune -0.1567%, test -0.0123%, 774 orphan pushes. Shuffle max 0.1155% and 0.0632%. Fee-first bar: fail. Beats shuffle: no. | **FAIL — dead.** Deliver-before-validate adds 774 orphan pushes and loses money in both halves. |
| S8 | Shuffled control for the best sequence. Is the gain real or luck? | S8 chose S6 `daily` as the best sequence. Rerun on branch head `ecd8fe8`. Real test half +0.0363% (963 trades) vs shuffle max 0.1845%. Tune half -0.0741% (1355 trades). Mean net -0.0282%. Fee-first bar: fail. Beats shuffle: no. | **FAIL — dead.** The best sequence's test-half gain is inside shuffle noise. It is luck, not edge. |

## Ranking used by S8 (tier 1k test-half mean net %)

| Rank | Test | Variant | Test half net % | Shuffle max % | Beats shuffle |
|---:|---|---|---:|---:|---|
| 1 | S8 | best_sequence (chose S6 daily) | 0.0363 | 0.1845 | False |
| 1 | S6 | daily | 0.0363 | 0.1531 | False |
| 3 | S7 | current_order | 0.0342 | 0.1155 | False |
| 3 | S5 | reserve_after_pick | 0.0342 | 0.1291 | False |
| 3 | S2 | memory_after_pick | 0.0342 | 0.0909 | False |
| 3 | S1 | pick_before_gate | 0.0342 | 0.1188 | False |
| 3 | S1 | gate_before_pick | 0.0342 | 0.0927 | False |
| 8 | S6 | each_trade | 0.0269 | 0.1801 | False |
| 9 | S6 | weekly | 0.0185 | 0.1665 | False |
| 10 | S2 | memory_before_pick | 0.0024 | 0.0774 | False |
| 11 | S5 | reserve_before_pick | 0.0000 | 0.0000 | False |
| 12 | S7 | deliver_before_validate | -0.0123 | 0.0632 | False |

Every variant fails the fee-first bar and none beats its 20-run shuffle.

## Dead list — do not retry on this tape

- **S1 gate before pick / pick before gate** — dead. Gate is off, so both orders give the same trades. Do not retest.
- **S2 coin memory before pick / after pick** — dead. Neither passes the bar or beats shuffle. Do not retest.
- **S5 floor and fee reserve check before pick / after pick** — dead. Before-pick blocks all 1k entries; after-pick is the baseline. Do not retest.
- **S6 tune cadence each trade / daily / weekly** — dead. Daily was the best test half, but it is inside shuffle noise and loses over the whole tape. Do not retest.
- **S7 deliver before validate / current order** — dead. Deliver-before-validate adds orphan pushes and loses. Do not retest.
- **S8 shuffled control for the best sequence** — dead. It confirms the best sequence's gain is luck. Do not retest.

## Is any variant worth one more try with a different setting?

No. No variant passed the fee-first bar, and none beat its shuffle control. The closest was S2 `memory_before_pick` (mean -0.0179%, 2/4 quarters positive, tune -0.0346%), but its test half was only +0.0024% against a shuffle max of 0.0774%, and its tier 100k mean was still negative. That is not enough to justify another try on this tape.

## Files

- Results: `sweep_out/sequence_{S1,S2,S5,S6,S7,S8}_back_result.json`
- Reports: `S1_REPORT.md` .. `S8_REPORT.md`, `S8_REPORT.md` rerun on `ecd8fe8`
- Queue: `sequence_queue_2026_12_21.json`, `sequence_queue_2026_12_21.md`
