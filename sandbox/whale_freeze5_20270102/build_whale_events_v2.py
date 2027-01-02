"""Precompute events for whale guard/support variants and gap breakout variants.

Outputs whale_events_guard5_60.npz, whale_events_support5_60.npz and
whale_events_gap.npz for the original tape and 20 bootstrap paths, using the
same path day-block seed and mapping as build_whale_events.py.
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
from whale_signal import detect_entries, detect_support_entries, detect_gap_entries

KEYS = ['guard5_60', 'support5_60', 'gap']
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
    key, pidx = task
    O = _G['O']; H = _G['H']; L = _G['L']; C = _G['C']
    T = _G['T']; N0 = _G['N0']
    if pidx == -1:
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
        if key == 'guard5_60':
            evs = detect_entries(o, h, l, c, 5.0, 60, limit=allowed,
                                 block_lookback=60, swing_lookback=120,
                                 max_block_below_entry_pct=2.0)
        elif key == 'support5_60':
            evs = detect_support_entries(o, h, l, c, 5.0, 60, limit=allowed)
        else:
            evs = detect_gap_entries(o, h, l, c, range_min=30,
                                     range_lookback=120, limit=allowed)
        for e in evs:
            tp = e['target_px']
            rows.append((path_id, ci, e['entry_j'], e['entry_px'],
                         np.nan if tp is None else float(tp), e['stop_px'],
                         e['block_lo']))
    rows.sort(key=lambda r: (r[2], r[1]))
    arrs = {
        'path': np.array([r[0] for r in rows], dtype=np.int16),
        'coin_ci': np.array([r[1] for r in rows], dtype=np.int16),
        'entry_j': np.array([r[2] for r in rows], dtype=np.int32),
        'entry_px': np.array([r[3] for r in rows], dtype=np.float64),
        'target_px': np.array([r[4] for r in rows], dtype=np.float64),
        'stop_px': np.array([r[5] for r in rows], dtype=np.float64),
        'block_lo': np.array([r[6] for r in rows], dtype=np.float64),
    }
    return key, pidx, arrs


def main():
    t0 = time.time()
    tasks = [(k, p) for k in KEYS for p in [-1] + PATHS]
    by_key = {k: [] for k in KEYS}
    done = 0
    with mp.Pool(processes=6, initializer=_init) as pool:
        for key, pidx, arrs in pool.imap_unordered(_task, tasks, chunksize=1):
            by_key[key].append(arrs)
            done += 1
            print(f'done {done}/{len(tasks)} {key} path {pidx} rows={len(arrs["entry_j"])} elapsed={time.time()-t0:.1f}', flush=True)
    for key in KEYS:
        chunks = by_key[key]
        cat = {}
        for f in ('path', 'coin_ci', 'entry_j', 'entry_px', 'target_px', 'stop_px', 'block_lo'):
            cat[f] = np.concatenate([c[f] for c in chunks]) if chunks else np.zeros(0)
        order = np.lexsort((cat['coin_ci'], cat['entry_j'], cat['path']))
        for f in cat:
            cat[f] = cat[f][order]
        out = os.path.join(HERE, f'whale_events_{key}.npz')
        np.savez_compressed(out, **cat)
        meta = {
            'key': key, 'total_events': int(len(cat['entry_j'])),
            'global_events': int((cat['path'] == -1).sum()),
            'path_events': int((cat['path'] >= 0).sum()),
            'coins': len(tw.COINS), 'paths': len(PATHS),
            'path_master_allowed': int(137 * 1440 + CAP * tw.T - _G.get('N0', 199811)),
            'file': out,
        }
        with open(os.path.join(HERE, f'whale_events_{key}.json'), 'w', encoding='utf-8') as fh:
            json.dump(meta, fh, indent=2)
        print('SAVED', out, meta, flush=True)


if __name__ == '__main__':
    main()
