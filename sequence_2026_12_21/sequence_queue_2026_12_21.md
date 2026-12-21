# Phase 1 sequence work queue — 6 open tests

As of 2026-12-21T18:24:47+00:00. Paper only. No live change. sent:false, phone_push:false, paper_only:true.

Rainforest coordinates and reviews. Rocky and Rambo own all six test builds and runs. Rainforest takes no new simulation share.

## Run on a fresh computer

Everything a worker needs is on branch `sandbox-results` of `WhiteOxMedia/Kraken-Funded-Scout` in folder `sequence_2026_12_21/`.

1. Pull the branch to a work folder on your computer:

   ```
   git clone --branch sandbox-results https://github.com/WhiteOxMedia/Kraken-Funded-Scout.git scout_queue
   cd scout_queue/sequence_2026_12_21
   ```

   If you already have the clone, pull the branch from the work folder:

   ```
   git pull origin sandbox-results
   ```

2. Install the two packages once if they are missing:

   ```
   python -m pip install numpy pandas
   ```

3. Claim your tests (run from the work folder above, or from any folder with the full path to this script). The script finds its own folder, so the claim file lands in `sequence_claims/<TEST>.json` next to it. `--where` records the machine name in the claim file; if omitted, the host name is recorded.

   - **Rocky:** `python -X utf8 sequence_queue_2026_12_21.py --claim Rocky --where Rocky`
   - **Rambo:** `python -X utf8 sequence_queue_2026_12_21.py --claim Rambo --where Rambo`

4. Run each claimed test. Write the result to `sweep_out/sequence_<TEST>_back_result.json` and the short report to `<TEST>_REPORT.md`:

   ```
   python -X utf8 race_sequence_tests.py --spec sweep_specs/sequence_<TEST>_back.json --result sweep_out/sequence_<TEST>_back_result.json --report <TEST>_REPORT.md --workers 4
   ```

   Replace `<TEST>` with your test id (S1, S2, S8 for Rocky; S5, S6, S7 for Rambo). If the runner does not support that test id yet, add its runner support in `race_sequence_tests.py` first, then run the command.

5. Commit and push your claim, runner change, result, and report:

   ```
   git add sequence_claims sweep_out sweep_specs race_sequence_tests.py *_REPORT.md
   git commit -m "Sequence <TEST>: claim, result, report"
   git push origin sandbox-results
   ```

## Worker commands and result files

| Worker | Exact claim command | Tests | Result files |
|---|---|---|---|
| **Rocky** | `python -X utf8 sequence_queue_2026_12_21.py --claim Rocky --where Rocky` | S1, S2, S8 | `sweep_out/sequence_S1_back_result.json`, `sweep_out/sequence_S2_back_result.json`, `sweep_out/sequence_S8_back_result.json` |
| **Rambo** | `python -X utf8 sequence_queue_2026_12_21.py --claim Rambo --where Rambo` | S5, S6, S7 | `sweep_out/sequence_S5_back_result.json`, `sweep_out/sequence_S6_back_result.json`, `sweep_out/sequence_S7_back_result.json` |

Reports: `S1_REPORT.md`, `S2_REPORT.md`, `S5_REPORT.md`, `S6_REPORT.md`, `S7_REPORT.md`, `S8_REPORT.md`.

## Tape input each task reads

All six tasks read the same strict unseen back tape: `race_bars_back.npz` (224 days, 2026-01-01..2026-08-12, 13 coins: ADAUSD, AVAXUSD, BTCUSD, ETHUSD, HYPEUSD, NEARUSD, SOLUSD, SUIUSD, TAOUSD, TRXUSD, UNIUSD, XRPUSD, ZECUSD), with meta `race_tape_back.json` and fixed rule `racer_config.json` active_setting. The tape file is a compressed npz in this folder (76.55 MB, same data as the 162.5 MB uncompressed tape). Never read holdout days 92-122.

| Test | Worker | Tape file | Meta | Window | Days |
|---|---|---|---|---|---:|
| S1 | Rocky | `race_bars_back.npz` | `race_tape_back.json` | 2026-01-01..2026-08-12 | 224 |
| S2 | Rocky | `race_bars_back.npz` | `race_tape_back.json` | 2026-01-01..2026-08-12 | 224 |
| S5 | Rambo | `race_bars_back.npz` | `race_tape_back.json` | 2026-01-01..2026-08-12 | 224 |
| S6 | Rambo | `race_bars_back.npz` | `race_tape_back.json` | 2026-01-01..2026-08-12 | 224 |
| S7 | Rambo | `race_bars_back.npz` | `race_tape_back.json` | 2026-01-01..2026-08-12 | 224 |
| S8 | Rocky | `race_bars_back.npz` | `race_tape_back.json` | 2026-01-01..2026-08-12 | 224 |

## Shared queue

| # | Test | Variation | Question | Owner | Status | Claimed by | Claimed where | Depends on | Result file |
|---:|---|---|---|---|---|---|---|---|---|
| 1 | S1 | Gate before pick vs pick before gate | Same entries? Less work? | Rocky | open | - | - | - | `sweep_out/sequence_S1_back_result.json` |
| 2 | S2 | Coin memory before pick vs after pick | Avoid bad coins or cut winners? | Rocky | open | - | - | - | `sweep_out/sequence_S2_back_result.json` |
| 3 | S5 | Floor and fee reserve check before pick vs after pick | Fewer broken floors, fewer fee-negative trades? | Rambo | open | - | - | - | `sweep_out/sequence_S5_back_result.json` |
| 4 | S6 | Overwatch tune cadence: each trade, daily, weekly | Better forward numbers without overfit? | Rambo | open | - | - | - | `sweep_out/sequence_S6_back_result.json` |
| 5 | S7 | Push chain order: generate, validate, deliver, ledger write, console | No orphan push, no ledger gap? | Rambo | open | - | - | - | `sweep_out/sequence_S7_back_result.json` |
| 6 | S8 | Shuffled control for the best sequence | Is the gain real or luck? | Rocky | open | - | - | best of S1,S2,S5,S6,S7 | `sweep_out/sequence_S8_back_result.json` |

## Shared test bar

- Tape: `race_bars_back.npz` strict unseen 2026-01-01..2026-08-12 (224 days). Never read holdout days 92-122.
- One fixed rule per test; only the order or timing changes.
- Fee-first law: 0.08% round trip on the Scout Funded path, 0.12% stress. All four tiers checked; 100k must trade and be positive.
- A change is promoted only after the fee-first bar, shuffled control (S8), and live forward proof. Rule 71 stays locked.
- Paper only. No live config, live books, phone, Scout Pro, Kraken bot or live console change.

## Ownership

- **Rocky:** S1, S2, S8
- **Rambo:** S5, S6, S7
- **Rainforest:** review and merge only

## Files in this folder

- `sequence_queue_2026_12_21.py` (queue and claim tool)
- `sequence_queue_2026_12_21.json`
- `sequence_queue_2026_12_21.md` (this file)
- `race_sequence_tests.py` (sequence runner)
- `race_grid.py`, `race_grid_core.py`, `racer_learn.py` (runner helpers)
- `racer_config.json` (fixed rule active_setting)
- `race_bars_back.npz` (back tape), `race_tape_back.json` (tape meta)
- `spread_table.json`, `racer_coin_timing.json` (runner inputs)
- `sweep_specs/sequence_<TEST>_back.json` (one spec per test)
- `test_sequence_runner.py` (runner checks)
- `sequence_claims/<TEST>.json` (claim file per test)
- `sweep_out/sequence_<TEST>_back_result.json` (result per test)
