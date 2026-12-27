import argparse
import json
import multiprocessing as mp
import time
from pathlib import Path

import race_grid as rg
from race_grid import TIERS, N_TIER_ROWS, N_ATTEMPTS, grid_size
import race_grid_core as core
from race_grid_core import sample_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=100)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--out", default="race_grid_results.jsonl")
    ap.add_argument("--days", type=int, default=123,
                    help="front-tape days to read; 92 keeps days 92-122 out")
    ap.add_argument("--row-index", type=int, default=None)
    ap.add_argument("--print-size", action="store_true")
    args = ap.parse_args()
    if args.print_size:
        print(json.dumps(grid_size(), indent=2))
        return
    if args.days != 123:
        # race_grid_core imported DAYS by value; set both copies before work.
        rg.DAYS = list(range(int(args.days)))
        rg.TRIES = rg.DAYS
        rg.N_ATTEMPTS = rg.N_TIER_ROWS * len(rg.DAYS)
        core.DAYS = list(range(int(args.days)))
        core.TRIES = core.DAYS
    rows = ([args.row_index] if args.row_index is not None
            else sample_rows(args.rows, args.seed, args.offset))
    print(f"full grid: {N_TIER_ROWS:,} tier rows, {N_ATTEMPTS:,} attempts; "
          f"running {len(rows)} strategy rows x 4 tiers = {len(rows)*4} tier rows "
          f"on {args.workers} workers", flush=True)
    tasks = [(r, args.out) for r in rows] if False else rows
    t0 = time.time(); n = 0; npass = 0
    out_path = Path(args.out)
    mode = "a" if args.offset > 0 else "w"
    with out_path.open(mode, encoding="utf-8") as f:
        if args.offset == 0 and args.row_index is None:
            meta = dict(type="meta", grid=grid_size(), seed=args.seed,
                        selected_rows=len(rows), workers=args.workers,
                        days=args.days, started=time.time())
            f.write(json.dumps(meta) + "\n")
        if args.workers <= 1 or len(rows) == 1:
            it = map(core._worker_task, rows)
            for res in it:
                f.write(json.dumps(res) + "\n"); f.flush(); n += 1
                if "tier_1k" in res:
                    pr = any(res[f"tier_{t}"]["pass_n"] > 0 for t in TIERS)
                    npass += int(pr)
                    if n % 10 == 0 or pr:
                        print(f"[{n}/{len(rows)}] {time.time()-t0:.1f}s "
                              f"{res.get('family')} {res.get('goal')} "
                              f"passes={[(t,res[f'tier_{t}']['pass_n']) for t in TIERS]}",
                              flush=True)
                else:
                    print(f"[{n}] ERROR {res.get('error')}", flush=True)
        else:
            with mp.Pool(args.workers) as pool:
                for res in pool.imap_unordered(core._worker_task, rows, chunksize=1):
                    f.write(json.dumps(res) + "\n"); f.flush(); n += 1
                    if "tier_1k" in res:
                        pr = any(res[f"tier_{t}"]["pass_n"] > 0 for t in TIERS)
                        npass += int(pr)
                        if n % 10 == 0 or pr:
                            print(f"[{n}/{len(rows)}] {time.time()-t0:.1f}s "
                                  f"{res.get('family')} {res.get('goal')} "
                                  f"passes={[(t,res[f'tier_{t}']['pass_n']) for t in TIERS]}",
                                  flush=True)
                    else:
                        print(f"[{n}] ERROR {res.get('error')}", flush=True)
    print(f"done {n} rows in {time.time()-t0:.1f}s; rows with any pass={npass}",
          flush=True)


if __name__ == "__main__":
    main()
