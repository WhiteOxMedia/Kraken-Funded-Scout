"""Rebuild the fresh ZECUSD 1m tape (2026-09-21 00:00 -> 2026-12-23 01:30 UTC) from Kraken Trades.

Rainforest disk was not reachable from this machine. Same source and method as the
committed sandbox/backfill_gap_1m_2026_12_23.py (Kraken public Trades, 1m bars, quiet
minutes flat-filled with the prior close, OK=False). Writes only new files in
fresh_tape_build_zec/. Does not touch the old tape, the sandbox files or any live job.
"""
from __future__ import annotations

import importlib.util
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTDIR = HERE / "fresh_tape_build_zec"
OUTDIR.mkdir(exist_ok=True)

spec = importlib.util.spec_from_file_location(
    "backfill_gap", ROOT / "sandbox" / "backfill_gap_1m_2026_12_23.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

START = int(datetime(2026, 9, 21, tzinfo=timezone.utc).timestamp())       # 1789948800
END = int(datetime(2026, 12, 23, 1, 30, tzinfo=timezone.utc).timestamp())  # 1797989400
B.COINS = [("ZECUSD", "ZECUSD")]
B.START = START
B.DB = OUTDIR / "ohlcv1m_zec_gap_2026_09_21.db"
B.TAPE = OUTDIR / "race_bars_gap_zec_2026_09_21.npz"
B.META = OUTDIR / "race_tape_gap_zec_2026_09_21.json"
B.REPORT = OUTDIR / "gap_zec_2026_09_21_report.json"
B.LOG = OUTDIR / "build.log"
B.OLD_TAPE = OUTDIR / "no_old_tape_here.npz"  # skip the overlap check
for suffix in ("", "-wal", "-shm"):
    p = Path(str(B.DB) + suffix)
    if p.exists():
        p.unlink()

NSEG = 8
base = START * 1_000_000_000
span = (END - START) * 1_000_000_000
jobs = []
for k in range(NSEG):
    a = (base + span * k // NSEG) // 60_000_000_000 * 60_000_000_000
    b = (base + span * (k + 1) // NSEG) // 60_000_000_000 * 60_000_000_000
    if k == 0:
        a = base
    if k == NSEG - 1:
        b = END * 1_000_000_000
    jobs.append(("ZECUSD", "ZECUSD", a, b, k))

t0 = time.time()
stats, dt = B.run_fetch(B.DB, jobs, 8, 0.05)
print("fetch", stats, f"{dt:.0f}s", flush=True)
assert stats["fails"] == 0, stats
meta = B.build_tape(B.DB, END * 1_000_000_000)
c = meta["coverage"]["ZECUSD"]
print(f"ZECUSD bars={c['bars']} expected={c['expected_minutes']} first={c['first_utc']} "
      f"last={c['last_utc']} longest_gap={c['longest_gap']}", flush=True)
print(f"tape {B.TAPE.name} bytes={B.TAPE.stat().st_size} minutes={meta['minutes']} "
      f"t0={meta['t0_iso']} end={meta['end_iso']} ({time.time()-t0:.0f}s total)", flush=True)
