"""Precompute whale entry events for the 54-coin 1m tape and the 20 bootstrap paths.

The path day blocks use the same seed and RNG draw order as paper_twin
worker_bootstrap for tag twin-freeze-5. Output is npz arrays keyed by path
(-1 = original global tape), coin index, and local/global entry minute.
"""
import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import time
import numpy as np

sys.path.insert(0, r'C:\scout_twin\tmp_pack\wt_twin_freeze_5')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paper_twin_2026_12_29 as tw
from whale_signal import detect_entries

CONFIGS = [('3_30', 3.0, 30), ('5_60', 5.0, 60)]
PATHS = list(range(20))
CAP = 8
_G = {}


def _init():
    z, meta = tw._load_cache()
    _G['O'] = z['O']; _G['H'] = z['H']; _G['L'] = z['L']; _G['C'] = z['C']
    _G['T'] = tw.T; _G['N0'] = z['C'].shape[1]


def _path_idx_map(pidx, allowed):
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


def _task(task):
    key, X, N, kind, pidx = task
    O = _G['O']; H = _G['H']; L = _G['L']; C = _G['C']
    T = _G['T']; N0 = _G['N0']
    if kind == 'global':
        allowed = N0
        idx_map = None
        path_id = -1
    else:
        allowed = 137 * 1440 + CAP * T - N0
        idx_map = _path_idx_map(pidx, allowed)
        path_id = pidx
    rows = []
    for ci in range(len(tw.COINS)):
        if idx_map is None:
            o = O[ci]; h = H[ci]; l = L[ci]; c = C[ci]
        else:
            o = O[ci, idx_map]; h = H[ci, idx_map]
            l = L[ci, idx_map]; c = C[ci, idx_map]
        evs = detect_entries(o, h, l, c, X, N, limit=allowed)
        for e in evs:
            tp = e['target_px']
            rows.append((
                path_id, ci, e['entry_j'], e['entry_px'],
                np.nan if tp is None else float(tp), e['stop_px'],
                e['block_lo'], e['block_hi'], e['push_high'], e['swing_hi'],
                e['push_t'], e['pullback_j'], e['reject_j'],
            ))
    return key, kind, int(pidx), rows


def main():
    t0 = time.time()
    tasks = []
    for key, X, N in CONFIGS:
        tasks.append((key, X, N, 'global', -1))
        for pidx in PATHS:
            tasks.append((key, X, N, 'path', pidx))
    by_key = {k: [] for k, _, _ in CONFIGS}
    done = 0
    with mp.Pool(processes=6, initializer=_init) as pool:
        for key, kind, pidx, rows in pool.imap_unordered(_task, tasks, chunksize=1):
            by_key[key].extend(rows)
            done += 1
            print(f'done {done}/{len(tasks)} {key} {kind} {pidx} rows={len(rows)} elapsed={time.time()-t0:.1f}', flush=True)
    for key, X, N in CONFIGS:
        rows = by_key[key]
        rows.sort(key=lambda r: (r[0], r[2], r[1]))
        arrs = {
            'path': np.array([r[0] for r in rows], dtype=np.int16),
            'coin_ci': np.array([r[1] for r in rows], dtype=np.int16),
            'entry_j': np.array([r[2] for r in rows], dtype=np.int32),
            'entry_px': np.array([r[3] for r in rows], dtype=np.float64),
            'target_px': np.array([r[4] for r in rows], dtype=np.float64),
            'stop_px': np.array([r[5] for r in rows], dtype=np.float64),
            'block_lo': np.array([r[6] for r in rows], dtype=np.float64),
            'block_hi': np.array([r[7] for r in rows], dtype=np.float64),
            'push_high': np.array([r[8] for r in rows], dtype=np.float64),
            'swing_hi': np.array([r[9] for r in rows], dtype=np.float64),
            'push_t': np.array([r[10] for r in rows], dtype=np.int32),
            'pullback_j': np.array([r[11] for r in rows], dtype=np.int32),
            'reject_j': np.array([r[12] for r in rows], dtype=np.int32),
        }
        out = os.path.join(HERE, f'whale_events_{key}.npz')
        np.savez_compressed(out, **arrs)
        meta = {
            'key': key, 'push_x_pct': X, 'push_n_min': N,
            'total_events': len(rows),
            'global_events': int((arrs['path'] == -1).sum()),
            'path_events': int((arrs['path'] >= 0).sum()),
            'coins': len(tw.COINS), 'paths': len(PATHS),
            'path_master_allowed': 137 * 1440 + CAP * tw.T - _G.get('N0', 199811),
            'file': out,
        }
        with open(os.path.join(HERE, f'whale_events_{key}.json'), 'w', encoding='utf-8') as fh:
            json.dump(meta, fh, indent=2)
        print('SAVED', out, meta, flush=True)


if __name__ == '__main__':
    main()
