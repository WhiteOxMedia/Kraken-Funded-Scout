"""Precompute change-of-character veto intervals (global tape + 20 bootstrap paths).

Uses the fast Node scanner (veto_signal.js); exact same logic as the Python
reference veto_signal.detect_veto_intervals.  Output veto_events.npz with int32
[path, coin_ci, start, end) half-open local-bar intervals.  Temporary binary
exports are written to the system temp folder and removed.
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
    ap.add_argument('--out', default=os.path.join(HERE, 'veto_events.npz'))
    args = ap.parse_args()
    paths = [int(x) for x in args.paths.split(',') if x.strip()]
    t0 = time.time()
    z, meta = tw._load_cache()
    O = np.ascontiguousarray(z['O'], dtype=np.float64)
    H = np.ascontiguousarray(z['H'], dtype=np.float64)
    L = np.ascontiguousarray(z['L'], dtype=np.float64)
    C = np.ascontiguousarray(z['C'], dtype=np.float64)
    ncoin, N0 = C.shape
    T = int(tw.T)
    allowed = int(137 * 1440 + CAP * T - N0)
    tmp = tempfile.mkdtemp(prefix='veto_freeze5_')
    try:
        tdir = os.path.join(tmp, 'tape'); mdir = os.path.join(tmp, 'maps')
        os.makedirs(tdir); os.makedirs(mdir)
        for name, arr in (('O', O), ('H', H), ('L', L), ('C', C)):
            arr.tofile(os.path.join(tdir, name + '.bin'))
        with open(os.path.join(tdir, 'N0.txt'), 'w') as fh:
            fh.write(str(N0))
        with open(os.path.join(tdir, 'ncoin.txt'), 'w') as fh:
            fh.write(str(ncoin))
        for p in paths:
            if p < 0:
                continue
            m = path_idx_map(p, allowed)
            m.tofile(os.path.join(mdir, f'map_{p}.bin'))
        out_bin = os.path.join(tmp, 'intervals.bin')
        log_path = os.path.join(HERE, 'build_veto_node.log')
        print(f'exported tape {O.nbytes/1e6:.0f}MB tmp={tmp} paths={paths} allowed={allowed} elapsed={time.time()-t0:.1f}', flush=True)
        with open(log_path, 'w', encoding='utf-8') as log:
            proc = subprocess.run(
                ['node', os.path.join(HERE, 'veto_signal.js'),
                 tdir, mdir, out_bin, ','.join(str(p) for p in paths)],
                stdout=log, stderr=log)
        if proc.returncode != 0:
            print(open(log_path, encoding='utf-8').read()[-4000:])
            raise SystemExit(proc.returncode)
        raw = np.fromfile(out_bin, dtype=np.int32)
        rec = raw.reshape(-1, 4)
        out = {
            'path': rec[:, 0].astype(np.int16),
            'coin_ci': rec[:, 1].astype(np.int16),
            'start': rec[:, 2].astype(np.int32),
            'end': rec[:, 3].astype(np.int32),
        }
        np.savez_compressed(args.out, **out)
        n = len(out['path'])
        meta_out = {
            'file': args.out, 'paths': paths, 'intervals': int(n),
            'global_intervals': int((out['path'] == -1).sum()),
            'path_intervals': int((out['path'] >= 0).sum()),
            'coins': int(ncoin), 'N0': int(N0), 'T': T, 'CAP': CAP,
            'allowed': allowed, 'seconds': round(time.time() - t0, 1),
            'definition': 'confirmed 2-bar swing lows; last higher low 240 bars; '
                          'close below HL then later red close confirms; veto from '
                          'next bar until new HL after confirm and close above last '
                          'confirmed swing high; half-open [start,end) local bars',
            'node_log': log_path,
        }
        with open(os.path.splitext(args.out)[0] + '.json', 'w', encoding='utf-8') as fh:
            json.dump(meta_out, fh, indent=2)
        print('SAVED', args.out, json.dumps(meta_out), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
