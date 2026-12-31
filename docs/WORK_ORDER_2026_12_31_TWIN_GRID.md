# Work order — 2026-12-31: Group 4 real-fill twin grid on Rambo and Rocky

Do not run this grid on Rainforest. Rainforest memory is reserved for the live loops.
Paper only. No live order, no phone push, no live rule change, no bot change.

## Branch and files

- Repo branch: `feat/real-fill-twin-group4-5` (PR #33).
- Base commit: `60c0b77` (Group 4). Pull the latest branch commit.
- Main file: `paper_twin_2026_12_29.py`.
- Helpers: `stop_fill_models.py`, `paper_twin_group45_report.py`.
- Report file: `GROUP4_5_REPORT.md`.

## What to run

Same seeds and paths as the existing twin report:

- Exit mode A, cushion 0.4, max mult 8.
- Tiers: 1k, 10k, 25k, 100k.
- Paths: 0,1,2,3,4,5,6.
- Starts: all 138 per path (966 start-path runs per tier).
- Do not set `TWIN_NO_BOOT`; keep the normal bootstrap stage.

Five variants:

| Variant name | Options |
|---|---|
| `baseline` | `--stop-model polled --no-drift-guard --no-exit-floor` |
| `exchange_only` | `--stop-model exchange --no-drift-guard --no-exit-floor` |
| `drift_only` | `--stop-model polled --no-exit-floor` |
| `floor_only` | `--stop-model polled --no-drift-guard` |
| `all_three` | `--stop-model exchange` |

## Split between workers

- **Rambo**: all five variants on tiers `1k` and `10k`.
- **Rocky**: all five variants on tiers `25k` and `100k`.
- If one worker finishes early, run any missing tier file. Skip a file that already exists and is complete.

## Output layout

Write one JSON per variant and tier to the shared sandbox folder:

`C:/Users/birds/Workspace/scout_sandbox/group4_5_runs/<variant>_<tier>.json`

Example commands (from the repo folder):

```bash
# Rambo: 1k then 10k for each variant
TWIN_WORKERS=12 python paper_twin_2026_12_29.py --run --tiers 1k --paths 0,1,2,3,4,5,6 --stop-model polled --no-drift-guard --no-exit-floor --out-json C:/Users/birds/Workspace/scout_sandbox/group4_5_runs/baseline_1k.json
TWIN_WORKERS=12 python paper_twin_2026_12_29.py --run --tiers 1k --paths 0,1,2,3,4,5,6 --stop-model exchange --no-drift-guard --no-exit-floor --out-json C:/Users/birds/Workspace/scout_sandbox/group4_5_runs/exchange_only_1k.json
TWIN_WORKERS=12 python paper_twin_2026_12_29.py --run --tiers 1k --paths 0,1,2,3,4,5,6 --stop-model polled --no-exit-floor --out-json C:/Users/birds/Workspace/scout_sandbox/group4_5_runs/drift_only_1k.json
TWIN_WORKERS=12 python paper_twin_2026_12_29.py --run --tiers 1k --paths 0,1,2,3,4,5,6 --stop-model polled --no-drift-guard --out-json C:/Users/birds/Workspace/scout_sandbox/group4_5_runs/floor_only_1k.json
TWIN_WORKERS=12 python paper_twin_2026_12_29.py --run --tiers 1k --paths 0,1,2,3,4,5,6 --stop-model exchange --out-json C:/Users/birds/Workspace/scout_sandbox/group4_5_runs/all_three_1k.json
# Repeat with --tiers 10k and _10k.json for Rambo.
# Rocky: same five commands with --tiers 25k then 100k and _25k.json / _100k.json.
```

Run one job at a time per worker. Remove `twin_caches_*` temp folders between jobs.

## Funded stage

Run only if time and memory allow. Use `--funded-run` with the matching variant options and save as `funded_<variant>_<tier>.json` in the same folder. If not run, the funded stage stays `MISSING` with reason `Rainforest memory`.

## Report

The report builder reads per-tier files named `<variant>_<tier>.json`:

```bash
python paper_twin_group45_report.py --runs-dir C:/Users/birds/Workspace/scout_sandbox/group4_5_runs --out GROUP4_5_REPORT.md
```

Do not estimate or invent numbers. Leave a row `MISSING` if its run did not complete.
