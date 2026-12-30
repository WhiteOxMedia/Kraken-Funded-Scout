"""Build ohlcv_cache.db (table ohlcv1m) from the twin pack's 1m bars.

Input: paper_twin_2026_12_29_cache.npz (O,H,L,C,V; 54 coins x N0 minutes)
       paper_twin_2026_12_29_cache_meta.json (START_TS, N0, T)
Output: ohlcv_cache.db in the current folder or --out path.
This is a local substitute for the live DB.  It never writes the live folder.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

import numpy as np

SB = Path(__file__).resolve().parent
DEFAULT_NPZ = SB / "paper_twin_2026_12_29_cache.npz"
DEFAULT_META = SB / "paper_twin_2026_12_29_cache_meta.json"
COINS = [
    "BTCUSD", "ETHUSD", "LINKUSD", "BCHUSD", "XDGUSD", "ARBUSD", "AAVEUSD",
    "AVAXUSD", "BNBUSD", "CRVUSD", "DOTUSD", "FILUSD", "GRASSUSD", "ADAUSD",
    "HBARUSD", "INJUSD", "KAITOUSD", "LDOUSD", "LTCUSD", "MOODENGUSD",
    "NEARUSD", "PNUTUSD", "SOLUSD", "SUSD", "TRUMPUSD", "UNIUSD", "WLDUSD",
    "XRPUSD", "ALGOUSD", "APTUSD", "ATOMUSD", "ETCUSD", "JTOUSD", "JUPUSD",
    "ONDOUSD", "OPUSD", "POLUSD", "POPCATUSD", "RENDERUSD", "STXUSD",
    "SUIUSD", "TAOUSD", "TIAUSD", "TRXUSD", "WIFUSD", "AIXBTUSD",
    "ASTERUSD", "FARTCOINUSD", "HYPEUSD", "PENGUUSD", "PUMPUSD",
    "VIRTUALUSD", "XPLUSD", "ZECUSD",
]


def build(out_path: Path, npz_path: Path, meta_path: Path):
    t0 = time.time()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    start_ts = int(meta["START_TS"])
    n0 = int(meta["N0"])
    z = np.load(npz_path)
    O = z["O"]; H = z["H"]; L = z["L"]; C = z["C"]; V = z["V"]
    if O.shape != (len(COINS), n0):
        raise SystemExit(f"unexpected array shape {O.shape}, expected {(len(COINS), n0)}")
    if out_path.exists():
        out_path.unlink()
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()
    con = sqlite3.connect(str(tmp_path))
    try:
        con.execute("PRAGMA journal_mode=OFF")
        con.execute("PRAGMA synchronous=OFF")
        con.execute("PRAGMA temp_store=MEMORY")
        con.execute("PRAGMA cache_size=-200000")
        con.execute(
            "CREATE TABLE ohlcv1m (pair text, ts integer, open real, high real, "
            "low real, close real, volume real, primary key (pair, ts))"
        )
        for ci, pair in enumerate(COINS):
            o = O[ci].astype(np.float64); h = H[ci].astype(np.float64)
            l = L[ci].astype(np.float64); c = C[ci].astype(np.float64)
            v = V[ci].astype(np.float64)
            ts = start_ts + np.arange(n0, dtype=np.int64) * 60
            rows = ((pair, int(ts[i]), float(o[i]), float(h[i]), float(l[i]),
                     float(c[i]), float(v[i])) for i in range(n0))
            con.executemany(
                "INSERT INTO ohlcv1m (pair, ts, open, high, low, close, volume) "
                "VALUES (?,?,?,?,?,?,?)",
                rows,
            )
            if (ci + 1) % 10 == 0 or ci + 1 == len(COINS):
                print(f"  {ci + 1}/{len(COINS)} coins elapsed {time.time() - t0:.1f}s",
                      flush=True)
        con.commit()
        count = int(con.execute("SELECT COUNT(*) FROM ohlcv1m").fetchone()[0])
        pairs = int(con.execute(
            "SELECT COUNT(DISTINCT pair) FROM ohlcv1m").fetchone()[0])
    finally:
        con.close()
    if tmp_path.exists():
        tmp_path.replace(out_path)
    elapsed = time.time() - t0
    print(f"built {out_path} rows={count} pairs={pairs} expected={len(COINS) * n0} "
          f"elapsed={elapsed:.2f}s ({elapsed / 60.0:.2f} min)", flush=True)
    return {"rows": count, "pairs": pairs, "elapsed_sec": round(elapsed, 2),
            "out": str(out_path)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", default=str(DEFAULT_NPZ))
    ap.add_argument("--meta", default=str(DEFAULT_META))
    ap.add_argument("--out", default=str(Path.cwd() / "ohlcv_cache.db"))
    args = ap.parse_args()
    out = Path(args.out).resolve()
    live = Path(r"C:\Users\birds\Workspace\kraken_scout").resolve()
    if live in out.parents:
        raise SystemExit("refusing to write inside the live kraken_scout folder")
    build(out, Path(args.npz), Path(args.meta))


if __name__ == "__main__":
    main()
