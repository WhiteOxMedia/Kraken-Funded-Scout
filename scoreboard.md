> Note (2027-01-01): twin rows started before `--freeze-live-dir` read the live folder (`racer_config.json`, `console_state.json`) while running, so live bot activity can disturb their numbers. Rows started after it record which folder they read in their run JSON (`freeze_live_dir`: `copied_at_utc`, `source_path`, `copy_path`).

# Twin scoreboard

| arm | exit mode | entry | tier | learners | learners_close_runs | contests | passes | pass rate % | median days to pass | net $/trade | total net $ | floor hits | worst trade $ | commit | date |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| market | A | push | 1k | on | 429 | 13 | 0 | 0.0000 | MISSING | -0.4472 | -191.86 | 1 | -113.24 | c4aff5d | 2026-12-31 21:40 UTC |
| combo | A | push | 1k | on | 302 | 13 | 0 | 0.0000 | MISSING | +0.4444 | +134.22 | 3 | -125.80 | c4aff5d | 2026-12-31 21:40 UTC |
| two-slot-baseline | A | push | 10k | on | 427 | 13 | 0 | 0.0000 | MISSING | -5.6419 | -2409.08 | 4 | -1178.89 | e5c939c | 2027-01-01 21:25 UTC |
| two-slot-guard | A | push | 10k | on | 410 | 13 | 0 | 0.0000 | MISSING | -6.0358 | -2474.69 | 4 | -1178.24 | e5c939c | 2027-01-01 21:27 UTC |
