"""Wipe sandbox bars from a UTC date onward and reset the cursors there.

Use when a day is known bad (double-counted pages, or bars from a version with
a bug). Re-running the backfill then refills the range exactly once.

Usage: python sandbox/repair_from.py 2026-08-14 [--dry]
"""
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
START_NS = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp() * 1_000_000_000)


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    dry = "--dry" in sys.argv
    cut = int(datetime.strptime(sys.argv[1], "%Y-%m-%d")
              .replace(tzinfo=timezone.utc).timestamp())
    con = sqlite3.connect(SB)
    n = con.execute("SELECT count(*) FROM ohlcv1m WHERE ts>=?", (cut,)).fetchone()[0]
    print(f"bars from {sys.argv[1]}: {n}")
    if dry:
        con.close()
        return
    con.execute("DELETE FROM ohlcv1m WHERE ts>=?", (cut,))
    # a cursor that points past the cut must go back; one that stops before it stays
    rows = con.execute("SELECT pair, next_since_ns, calls FROM cursor").fetchall()
    for pair, ns, calls in rows:
        if ns > cut * 1_000_000_000:
            covered = (cut * 1_000_000_000 - START_NS) / 86_400_000_000_000
            keep = max(0, int(round(covered * (calls / max(1e-9, (ns - START_NS) / 86_400_000_000_000)))))
            con.execute("UPDATE cursor SET next_since_ns=?, last_trade_id=NULL, done=0 "
                        "WHERE pair=?", (cut * 1_000_000_000, pair))
            print(f"  {pair}: cursor reset to {sys.argv[1]}, calls -> {keep}")
    con.commit()
    left = con.execute("SELECT count(*), min(ts), max(ts) FROM ohlcv1m").fetchone()
    con.close()
    print(f"kept {left[0]} bars, max ts {datetime.fromtimestamp(left[2], timezone.utc):%Y-%m-%d %H:%M}"
          if left[0] else "kept no bars")


if __name__ == "__main__":
    main()
