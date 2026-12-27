# 538-coin Trades backfill shards (2026-12-23)

Do not stop or change Rainforest pid 27580. It keeps its existing file.

## Split

Source: 538 new pairs (`pairs40.json` minus `OLD_43`), taken from
`progress_new_coins_2026_12_22.json` at `2026-12-23T13:24:45+00:00`.
Removed: 12 fully done pairs and `DOLOUSD` (Rainforest active).
Remaining: 525 pairs, 54,256.5 pair-days. Shards are contiguous in Rainforest
pair order starting after `DOLOUSD`, split by remaining pair-days.

| Shard | List file | Pairs | Pair-days | Output DB | Tag | Est. hours |
|---|---|---:|---:|---|---|---:|
| Rainforest | `rainforest_shard.txt` | 176 | 18,125.4 (33.41%) | `sandbox/sandbox_new_coins_2026_12_22.db` | `new_coins_2026_12_22` | ~4.4 |
| Rocky | `rocky_shard.txt` | 171 | 18,015.6 (33.20%) | `sandbox/sandbox_new_coins_2026_12_23_rocky.db` | `new_coins_2026_12_23_rocky` | ~4.7 |
| Rambo | `rambo_shard.txt` | 178 | 18,115.4 (33.39%) | `sandbox/sandbox_new_coins_2026_12_23_rambo.db` | `new_coins_2026_12_23_rambo` | ~8.7 |

Estimated hours use each coin's measured API calls per day and the current
0.77 calls/sec rate. Pair-days are near equal; Rambo has more high-volume coins.
Rainforest's shard is the next 176 coins after `DOLOUSD`: `DOSUSD` to `PAXGUSD`.
Rocky: `PEAQUSD` to `WINGSUSD`. Rambo: `WINUSD` to `DOGUSD`.
Done pairs and `DOLOUSD` stay in Rainforest's existing output DB.

## Commands (Git Bash, from the Kraken-Funded-Scout repo root)

Rocky:

```bash
/c/Python314/python.exe -X utf8 sandbox/backfill_1m.py --new-coins --pairs $(cat sandbox/new_coins_shards_2026_12_23/rocky_shard.txt) --tag new_coins_2026_12_23_rocky
```

Rambo:

```bash
/c/Python314/python.exe -X utf8 sandbox/backfill_1m.py --new-coins --pairs $(cat sandbox/new_coins_shards_2026_12_23/rambo_shard.txt) --tag new_coins_2026_12_23_rambo
```

Rainforest: no new command. Existing pid 27580 keeps its own file.

All three use the same `sandbox/backfill_1m.py`, the same `cursor`/`reject`/`ohlcv1m`
schema, and the same 10-column `ohlcv1m` table as Rainforest.

**No worker may write to Rainforest's file `sandbox/sandbox_new_coins_2026_12_22.db`
or its tag `new_coins_2026_12_22`.** Rocky and Rambo must use only their own
list and their own `--tag`; their lock, log, heartbeat and progress files are
separate.

## Merge when all three shards are done

Wait until every pair in each shard has `cursor.done=1` in its output DB and
the Rocky/Rambo locks are gone. Then check and merge:

```bash
/c/Python314/python.exe -X utf8 sandbox/merge_new_coins_shards_2026_12_23.py --check
/c/Python314/python.exe -X utf8 sandbox/merge_new_coins_shards_2026_12_23.py
```

The merge reads `rainforest_shard.txt` + the 12 done pairs + `DOLOUSD` from
Rainforest's DB, `rocky_shard.txt` from Rocky's DB, and `rambo_shard.txt` from
Rambo's DB. It backs up live `kraken_scout/ohlcv_cache.db`, copies only the 7
live columns with `INSERT OR IGNORE`, and checks the result. It does not touch
the old 43 pairs.

Schema: no change needed. The source DBs have 10 columns in `ohlcv1m`; the live
`ohlcv_cache.db` keeps its 7 columns (`pair, ts, open, high, low, close, volume`).
The merge copies those 7 columns only. The old automatic merge job is not
changed; it still watches Rainforest's original 538/538 gate.
