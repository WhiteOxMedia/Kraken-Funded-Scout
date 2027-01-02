"""Precompute the four pattern entry event files (global tape + 20 paths).

Writes whale_events_sweep.npz, whale_events_morning_star.npz,
whale_events_engulfing.npz, whale_events_volume.npz in the format read by
runner_veto_pattern.py (same schema as previous whale event packs).
Volume fallback is tape USD turnover C*V; whale minute rollup files for the
tape dates were not present (checked whale_data/whale_minutes_*.jsonl and
WHALE_DATA_DIR); see report.
"""
import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import numpy as np

sys.path.insert(0, r'C:\scout_twin\tmp_pack\wt_twin_freeze_5')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paper_twin_2026_12_29 as tw

CAP = 8
PATTERNS = ['sweep', 'morning_star', 'engulfing', 'volume']
DT = np.dtype([
    ('path', '<i4'), ('coin', '<i4'), ('entry_j', '<i4'), ('rsv', '<i4'),
    ('entry_px', '<f8'), ('target_px', '<f8'), ('stop_px', '<f8'), ('block_lo', '<f8'),
])


def path_idx_map(pidx, allowed):
    seed = hashlib.sha256(f'2026-12-29|twinpath|{pidx}'.encode()).hexdigest()[:16]
    rng = random.Random(seed)
    days_needed = max(1, (int(allowed) + 1439) // 1440)
    nblocks = (days_needed + tw.BLOCK_DAYS - 1) // tw.BLOCK_DAYS
    days = np.empty(nblocks * tw.BLOCK_DAYS, dtype=np.int32)
    for k in range(nblocks):
        b = rng.randrange(tw.N_BLOCK_STARTS)
        days[k * tw.BLOCK_DAYS:(k + 1) * tw.BLOCK_DAYS] = np.arange(
            b, b + tw.BLOCK_DAYS, dtype=np.int32)
    days = days[:days_needed]
    idx_map = (days[:, None] * 1440
               + np.arange(1440, dtype=np.int32)[None, :]).ravel()[:allowed]
    return np.ascontiguousarray(idx_map, dtype=np.int32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--paths', default=','.join(str(x) for x in [-1] + list(range(20))))
    ap.add_argument('--patterns', default=','.join(PATTERNS))
    ap.add_argument('--out-dir', default=HERE)
    ap.add_argument('--chunks', type=int, default=1)
    args = ap.parse_args()
    paths = [int(x) for x in args.paths.split(',') if x.strip()]
    pats = [x.strip() for x in args.patterns.split(',') if x.strip()]
    t0 = time.time()
    z, meta = tw._load_cache()
    O = np.ascontiguousarray(z['O'], dtype=np.float64)
    H = np.ascontiguousarray(z['H'], dtype=np.float64)
    L = np.ascontiguousarray(z['L'], dtype=np.float64)
    C = np.ascontiguousarray(z['C'], dtype=np.float64)
    V = np.ascontiguousarray(z['V'], dtype=np.float64)
    ncoin, N0 = C.shape
    T = int(tw.T)
    allowed = int(137 * 1440 + CAP * T - N0)
    tmp = tempfile.mkdtemp(prefix='pat_freeze5_')
    try:
        tdir = os.path.join(tmp, 'tape'); mdir = os.path.join(tmp, 'maps')
        os.makedirs(tdir); os.makedirs(mdir)
        for name, arr in (('O', O), ('H', H), ('L', L), ('C', C), ('V', V)):
            arr.tofile(os.path.join(tdir, name + '.bin'))
        with open(os.path.join(tdir, 'N0.txt'), 'w') as fh:
            fh.write(str(N0))
        with open(os.path.join(tdir, 'ncoin.txt'), 'w') as fh:
            fh.write(str(ncoin))
        for p in paths:
            if p < 0:
                continue
            path_idx_map(p, allowed).tofile(os.path.join(mdir, f'map_{p}.bin'))
        log_path = os.path.join(HERE, 'build_patterns_node.log')
        print(f'exported tape tmp={tmp} paths={paths} patterns={pats} chunks={args.chunks} allowed={allowed} elapsed={time.time()-t0:.1f}', flush=True)
        chunks = max(1, min(int(args.chunks), len(paths)))
        groups = [paths[i::chunks] for i in range(chunks)] if chunks > 1 else [paths]
        procs = []
        bins = []
        with open(log_path, 'w', encoding='utf-8') as log:
            for gi, grp in enumerate(groups):
                ob = os.path.join(tmp, f'events_{gi}.bin')
                bins.append(ob)
                cmd = ['node', os.path.join(HERE, 'pattern_signal.js'),
                       tdir, mdir, ob, ','.join(pats), ','.join(str(p) for p in grp)]
                procs.append(subprocess.Popen(cmd, stdout=log, stderr=log))
            rcs = [p.wait() for p in procs]
        if any(rc != 0 for rc in rcs):
            print(open(log_path, encoding='utf-8').read()[-4000:])
            raise SystemExit(1)
        recs = [np.fromfile(ob, dtype=DT) for ob in bins if os.path.exists(ob)]
        rec = np.concatenate(recs) if recs else np.zeros(0, dtype=DT)
        for pi, pat in enumerate(pats):
            rr = rec[rec['rsv'] == pi + 1]
            order = np.lexsort((rr['coin'], rr['entry_j'], rr['path']))
            r = rr[order]
            out = {
                'path': r['path'].astype(np.int16),
                'coin_ci': r['coin'].astype(np.int16),
                'entry_j': r['entry_j'].astype(np.int32),
                'entry_px': r['entry_px'].astype(np.float64),
                'target_px': r['target_px'].astype(np.float64),
                'stop_px': r['stop_px'].astype(np.float64),
                'block_lo': r['block_lo'].astype(np.float64),
            }
            fn = os.path.join(args.out_dir, f'whale_events_{pat}.npz')
            np.savez_compressed(fn, **out)
            meta_out = {
                'key': pat, 'file': fn, 'paths': paths, 'total_events': int(len(r)),
                'global_events': int((out['path'] == -1).sum()),
                'path_events': int((out['path'] >= 0).sum()),
                'coins': int(ncoin), 'N0': int(N0), 'T': T, 'CAP': CAP,
                'allowed': allowed, 'seconds': round(time.time() - t0, 1),
                'volume_source': ('tape USD turnover C*V fallback; no whale minute rollup files for tape dates'),
                'node_log': log_path,
            }
            with open(os.path.join(args.out_dir, f'whale_events_{pat}.json'), 'w', encoding='utf-8') as fh:
                json.dump(meta_out, fh, indent=2)
            print('SAVED', fn, json.dumps(meta_out), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
