"""Read-only inventory of every stored price/trade source on this computer.

Opens the live Scout databases in SQLite read-only mode. Never writes to them.
Writes nothing here; prints a JSON summary to stdout (redirect it yourself).
"""
import json
import sqlite3
import sys
from pathlib import Path

LIVE = Path.home() / "Workspace" / "kraken_scout"
WORKSPACE = Path(r"<WORKSPACE>")

DBS = [
    ("live_ohlcv_cache", LIVE / "ohlcv_cache.db"),
    ("live_scout_local", LIVE / "scout_local.db"),
    ("live_signals", LIVE / "signals.db"),
    ("workspace_signals", WORKSPACE / "signals.db"),
    ("workspace_ohlcv_cache", WORKSPACE / "kraken_scout" / "ohlcv_cache.db"),
    ("deployctl", WORKSPACE / "deployctl.db"),
]


def connect_ro(path: Path) -> sqlite3.Connection:
    uri = f"file:{path.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    con.execute("PRAGMA query_only=1")
    return con


def table_info(con, table):
    cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()
    return [(c[1], c[2]) for c in cols]


def main():
    out = {}
    for name, path in DBS:
        entry = {"path": str(path), "exists": path.exists()}
        if not path.exists() or path.stat().st_size == 0:
            entry["note"] = "missing or zero bytes"
            out[name] = entry
            continue
        entry["bytes"] = path.stat().st_size
        try:
            con = connect_ro(path)
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            entry["tables"] = {}
            for t in tables:
                info = {"columns": table_info(con, t)}
                try:
                    info["rows"] = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                except Exception as exc:  # noqa: BLE001
                    info["rows"] = f"err: {exc}"
                entry["tables"][t] = info
            con.close()
        except Exception as exc:  # noqa: BLE001
            entry["error"] = str(exc)
        out[name] = entry
    json.dump(out, sys.stdout, indent=1, default=str)


if __name__ == "__main__":
    main()
