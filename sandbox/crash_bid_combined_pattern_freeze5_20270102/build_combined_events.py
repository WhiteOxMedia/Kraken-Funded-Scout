"""Precompute combined-rule events (all paths) plus resistance-veto events.

Runs combined_signal.js over the twin-freeze-5 tape: global path -1 and the same
20 bootstrap path maps used by the PR #61 pattern rows.  Writes:
  whale_events_combined.npz         row 1 and row 3 input
  whale_events_combined_resist.npz  row 2 input (resistance-rejection veto)
Each record: path, coin_ci, entry_j, entry_px, target_px (NaN), stop_px, block_lo.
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
DT = np.dtype([
    ('path', '<i4'), ('coin', '<i4'), ('entry_j', '<i4'), ('prio', '<i4'),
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


def save_events(rec, out_fn):
    order = np.lexsort((rec['coin'], rec['prio'], rec['entry_j'], rec['path']))
    r = rec[order]
    out = {
        'path': r['path'].astype(np.int16),
        'coin_ci': r['coin'].astype(np.int16),
        'entry_j': r['entry_j'].astype(np.int32),
        'entry_px': r['entry_px'].astype(np.float64),
        'target_px': r['target_px'].astype(np.float64),
        'stop_px': r['stop_px'].astype(np.float64),
        'block_lo': r['block_lo'].astype(np.float64),
    }
    np.savez_compressed(out_fn, **out)
    return out, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--paths', default=','.join(str(x) for x in [-1] + list(range(20))))
    ap.add_argument('--chunks', type=int, default=4)
    ap.add_argument('--out-dir', default=HERE)
    args = ap.parse_args()
    paths = [int(x) for x in args.paths.split(',') if x.strip()]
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
    tmp = tempfile.mkdtemp(prefix='combined_freeze5_')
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
        log_path = os.path.join(HERE, 'build_combined_node.log')
        print(f'exported tape tmp={tmp} paths={paths} chunks={args.chunks} allowed={allowed} elapsed={time.time()-t0:.1f}', flush=True)
        chunks = max(1, min(int(args.chunks), len(paths)))
        groups = [paths[i::chunks] for i in range(chunks)] if chunks > 1 else [paths]
        procs = []
        outs = []
        with open(log_path, 'w', encoding='utf-8') as log:
            for gi, grp in enumerate(groups):
                ob = os.path.join(tmp, f'events_{gi}.bin')
                obr = os.path.join(tmp, f'resist_{gi}.bin')
                outs.append((ob, obr))
                cmd = ['node', os.path.join(HERE, 'combined_signal.js'),
                       tdir, mdir, ob, obr, ','.join(str(p) for p in grp), str(gi)]
                procs.append(subprocess.Popen(cmd, stdout=log, stderr=log))
            rcs = [p.wait() for p in procs]
        if any(rc != 0 for rc in rcs):
            print(open(log_path, encoding='utf-8').read()[-6000:])
            raise SystemExit(1)
        ev_recs = [np.fromfile(ob, dtype=DT) for ob, _ in outs if os.path.exists(ob)]
        ab_recs = [np.fromfile(obr, dtype=DT) for _, obr in outs if os.path.exists(obr)]
        ev = np.concatenate(ev_recs) if ev_recs else np.zeros(0, dtype=DT)
        ab = np.concatenate(ab_recs) if ab_recs else np.zeros(0, dtype=DT)
        meta_out = {
            'paths': paths, 'coins': int(ncoin), 'N0': int(N0), 'T': T,
            'CAP': CAP, 'allowed': allowed,
            'combined_events': int(len(ev)),
            'combined_global_events': int((ev['path'] == -1).sum()),
            'combined_path_events': int((ev['path'] >= 0).sum()),
            'resist_events': int(len(ab)),
            'resist_removed': int(len(ev) - len(ab)),
            'resist_global_events': int((ab['path'] == -1).sum()),
            'resist_path_events': int((ab['path'] >= 0).sum()),
            'node_log': log_path,
        }
        for label, rec in (('combined', ev), ('combined_resist', ab)):
            fn = os.path.join(args.out_dir, f'whale_events_{label}.npz')
            out, _ = save_events(rec, fn)
            m = dict(meta_out)
            m['file'] = fn
            m['total_events'] = int(len(rec))
            m['global_events'] = int((rec['path'] == -1).sum())
            m['path_events'] = int((rec['path'] >= 0).sum())
            if label == 'combined':
                m['priority_counts'] = {
                    'volume': int((rec['prio'] == 1).sum()),
                    'sweep': int((rec['prio'] == 2).sum()),
                    'engulfing': int((rec['prio'] == 3).sum()),
                    'morning_star': int((rec['prio'] == 4).sum()),
                }
                m['unique_coin_minute_events'] = int(len(rec))
            m['seconds'] = round(time.time() - t0, 1)
            with open(os.path.join(args.out_dir, f'whale_events_{label}.json'), 'w', encoding='utf-8') as fh:
                json.dump(m, fh, indent=2)
            print('SAVED', fn, json.dumps(m), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
