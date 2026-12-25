import argparse
import multiprocessing as mp
import sys


def _worker_task(args):
    row, outfile = args
    D = _init_worker()
    try:
        cfg = decode_row(row)
        res = eval_row(D, cfg)
        # keep worker memory bounded
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
        return res
    except Exception as e:
        import traceback
        return dict(row_index=int(row), error=f"{type(e).__name__}: {e}",
                    traceback=traceback.format_exc())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=100)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--out", default="race_grid_results.jsonl")
    ap.add_argument("--row-index", type=int, default=None)
    ap.add_argument("--print-size", action="store_true")
    args = ap.parse_args()
    if args.print_size:
        print(json.dumps(grid_size(), indent=2))
        return
    if args.row_index is not None:
        rows = [args.row_index]
    else:
        rows = sample_rows(args.rows, args.seed, args.offset)
    print(f"full grid: {N_TIER_ROWS:,} tier rows, {N_ATTEMPTS:,} attempts; "
          f"running {len(rows)} strategy rows x 4 tiers = {len(rows)*4} tier rows "
          f"on {args.workers} workers", flush=True)
    tasks = [(r, args.out) for r in rows]
    t0 = time.time(); n = 0; npass = 0
    out_path = Path(args.out)
    mode = "a" if args.offset > 0 else "w"
    with out_path.open(mode, encoding="utf-8") as f:
        # write metadata once
        if args.offset == 0 and args.row_index is None:
            meta = dict(type="meta", grid=grid_size(), seed=args.seed,
                        selected_rows=len(rows), workers=args.workers,
                        started=time.time())
            f.write(json.dumps(meta) + "\n")
        if args.workers <= 1 or len(tasks) == 1:
            it = map(_worker_task, tasks)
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
            with mp.Pool(args.workers) as pool:
                for res in pool.imap_unordered(_worker_task, tasks, chunksize=1):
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
    # race_grid_core needs the names from race_grid
    import race_grid
    globals().update({k: getattr(race_grid, k) for k in dir(race_grid)
                      if not k.startswith("__")})
    main()
