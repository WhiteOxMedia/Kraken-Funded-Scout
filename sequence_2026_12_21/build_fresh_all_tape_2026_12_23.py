"""Rebuild the 13-coin fresh 1m tape (2026-09-21 00:00 -> 2026-12-23 01:30 UTC).

Reuses the local ZEC and UNI fresh bars (same window and source) and fetches the
other 11 contest coins from Kraken public Trades with the committed backfill
method (sandbox/backfill_gap_1m_2026_12_23.py). Writes only new files in
fresh_tape_build_all/. Does not touch the old tape, sandbox files or any live job.
"""
from __future__ import annotations

import importlib.util
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTDIR = HERE / "fresh_tape_build_all"
OUTDIR.mkdir(exist_ok=True)

spec = importlib.util.spec_from_file_location(
    "backfill_gap", ROOT / "sandbox" / "backfill_gap_1m_2026_12_23.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

START = int(datetime(2026, 9, 21, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 12, 23, 1, 30, tzinfo=timezone.utc).timestamp())
DB = OUTDIR / "ohlcv1m_all_gap_2026_09_21.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(DB) + suffix)
    if p.exists():
        p.unlink()

ALL_COINS = [
    ("ADAUSD", "ADAUSD"), ("AVAXUSD", "AVAXUSD"), ("BTCUSD", "XBTUSD"),
    ("ETHUSD", "ETHUSD"), ("HYPEUSD", "HYPEUSD"), ("NEARUSD", "NEARUSD"),
    ("SOLUSD", "SOLUSD"), ("SUIUSD", "SUIUSD"), ("TAOUSD", "TAOUSD"),
    ("TRXUSD", "TRXUSD"), ("UNIUSD", "UNIUSD"), ("XRPUSD", "XRPUSD"),
    ("ZECUSD", "ZECUSD"),
]
REST = [c for c in ALL_COINS if c[0] not in ("UNIUSD", "ZECUSD")]

con = sqlite3.connect(DB, timeout=60)
con.executescript(B.SCHEMA)
for name in ("fresh_tape_build_zec/ohlcv1m_zec_gap_2026_09_21.db",
             "fresh_tape_build_uni/ohlcv1m_uni_gap_2026_09_21.db"):
    src = HERE / name
    con.execute("ATTACH DATABASE ? AS src", (str(src),))
    con.execute("INSERT OR IGNORE INTO ohlcv1m SELECT * FROM src.ohlcv1m WHERE ts>=? AND ts<?",
                (START, END))
    con.commit()
    con.execute("DETACH DATABASE src")
    print(f"copied bars from {src.name}", flush=True)
con.commit()
n_ze = con.execute("SELECT COUNT(*) FROM ohlcv1m WHERE pair IN ('ZECUSD','UNIUSD')").fetchone()[0]
con.close()
print(f"pre-seeded ZEC+UNI bars: {n_ze}", flush=True)

B.COINS = ALL_COINS
B.SEGMENTS = {"BTCUSD": 16, "ETHUSD": 10, "SOLUSD": 8, "XRPUSD": 8, "TAOUSD": 6,
              "HYPEUSD": 6, "ADAUSD": 6, "SUIUSD": 6, "NEARUSD": 5, "AVAXUSD": 4,
              "TRXUSD": 4, "UNIUSD": 4, "ZECUSD": 4}
B.START = START
B.DB = DB
B.TAPE = OUTDIR / "race_bars_gap_all_2026_09_21.npz"
B.META = OUTDIR / "race_tape_gap_all_2026_09_21.json"
B.REPORT = OUTDIR / "gap_all_2026_09_21_report.json"
B.LOG = OUTDIR / "build.log"
B.OLD_TAPE = OUTDIR / "no_old_tape_here.npz"

end_ns = END * 1_000_000_000
base = START * 1_000_000_000
span = end_ns - base
jobs = []
for pair, wire in REST:
    nseg = B.SEGMENTS[pair]
    for k in range(nseg):
        a = base + span * k // nseg
        b = base + span * (k + 1) // nseg
        a = (a // 60_000_000_000) * 60_000_000_000
        b = (b // 60_000_000_000) * 60_000_000_000
        if k == 0:
            a = base
        if k == nseg - 1:
            b = end_ns
        if b > a:
            jobs.append((pair, wire, a, b, k))

t0 = time.time()
print(f"fetching {len(REST)} coins with {len(jobs)} jobs, 16 workers", flush=True)
stats, dt = B.run_fetch(DB, jobs, 16, 0.05)
print("fetch", stats, f"{dt:.0f}s", flush=True)
assert stats["fails"] == 0, stats
meta = B.build_tape(DB, end_ns)
for c in meta["coins"]:
    cov = meta["coverage"][c]
    print(f"{c}: bars={cov['bars']} expected={cov['expected_minutes']} "
          f"longest_gap={cov['longest_gap']['minutes'] if cov['longest_gap'] else 0}m", flush=True)
print(f"tape {B.TAPE.name} bytes={B.TAPE.stat().st_size} minutes={meta['minutes']} "
      f"coins={meta['coin_count']} ({time.time()-t0:.0f}s total)", flush=True)
