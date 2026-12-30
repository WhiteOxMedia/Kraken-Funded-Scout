"""Shard runner for paper_twin_2026_12_29.py.

A shard writes only its named --out-json file. It reads the same tape and
check file on every computer and refuses to run when the twin check failed.

Example:
  python paper_twin_2026_12_29_shard_runner.py --run \
      --tiers 1k,10k --paths 0,1,2,3,4 --max-mult 8 \
      --out-json paper_twin_2026_12_29_shard_rainforest.json

Merge shards and write the Markdown report:
  python paper_twin_2026_12_29_shard_runner.py --merge shard_a.json shard_b.json \
      --out-json paper_twin_2026_12_29.json \
      --report paper_twin_2026_12_29.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Spawned workers inherit sys.path. Keep this folder first so a worker imports
# this twin, not an older copy in the live folder.
_HERE = str(Path(__file__).resolve().parent)
if _HERE in sys.path:
    sys.path.remove(_HERE)
sys.path.insert(0, _HERE)

from paper_twin_2026_12_29 import ALL_PATHS, TIERS, run_full, merge_shards


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--merge", nargs="+", default=None)
    ap.add_argument("--tiers", default=None, help="comma list, e.g. 1k,10k")
    ap.add_argument("--paths", default=None,
                    help="comma list of seeds, e.g. 0,1,2,3,4 (default all 20)")
    ap.add_argument("--max-mult", type=int, default=2)
    ap.add_argument("--cushion-frac", type=float, default=None)
    ap.add_argument("--proven-picks-only", action="store_true")
    ap.add_argument("--compare-json", default=None)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    try:
        if args.merge:
            merge_shards(args.merge, args.out_json, report_path=args.report,
                         compare_json=args.compare_json)
        elif args.run:
            tiers = [x.strip() for x in args.tiers.split(",")] if args.tiers else list(TIERS)
            paths = [int(x.strip()) for x in args.paths.split(",")] if args.paths else list(ALL_PATHS)
            run_full(tiers=tiers, paths=paths, out_json=Path(args.out_json),
                     max_mult=args.max_mult, write_report=False,
                     cushion_frac=args.cushion_frac,
                     proven_picks_only=args.proven_picks_only)
        else:
            ap.error("use --run or --merge")
    except RuntimeError as e:
        print("REFUSED:", e, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
