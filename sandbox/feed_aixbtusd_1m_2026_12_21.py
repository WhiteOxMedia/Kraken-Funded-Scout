"""Feed recent AIXBTUSD 1-minute bars into the shared cache for book 8.

Reads Kraken's public spot OHLC endpoint (last 720 one-minute bars) and
upserts only pair AIXBTUSD into kraken_scout/ohlcv_cache.db ohlcv1m.
No live config, rule 71, or live bot file change.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = Path(r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
LOG_PATH = HERE / "logs" / "feed_aixbtusd_1m_2026_12_21.log"
URL = "https://api.kraken.com/0/public/OHLC?pair=AIXBTUSD&interval=1"


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def fetch_once():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", "replace")
    data = json.loads(raw)
    if data.get("error"):
        raise RuntimeError(f"kraken error: {data['error']}")
    result = data.get("result") or {}
    rows = result.get("AIXBTUSD")
    if rows is None:
        for k, v in result.items():
            if k != "last" and isinstance(v, list):
                rows = v
                break
    rows = rows or []
    parsed = []
    for r in rows:
        try:
            ts = int(r[0])
            o, h, l, c = (float(r[1]), float(r[2]), float(r[3]), float(r[4]))
            v = float(r[5]) if len(r) > 5 and r[5] not in (None, "") else 0.0
        except (TypeError, ValueError, IndexError):
            continue
        if not all(x > 0 for x in (o, h, l, c)) or h < l:
            continue
        parsed.append(("AIXBTUSD", ts, o, h, l, c, v))
    if not parsed:
        log("no AIXBTUSD rows returned")
        return 0, None
    con = sqlite3.connect(str(DB_PATH), timeout=30)
    con.execute("PRAGMA busy_timeout=10000")
    con.executemany(
        "insert or replace into ohlcv1m "
        "(pair, ts, open, high, low, close, volume) values (?,?,?,?,?,?,?)",
        parsed)
    con.commit()
    con.close()
    return len(parsed), max(r[1] for r in parsed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=60.0)
    args = ap.parse_args()
    log(f"start AIXBTUSD 1m feeder db={DB_PATH}")
    while True:
        try:
            n, latest = fetch_once()
            if latest is not None:
                iso = datetime.fromtimestamp(latest, timezone.utc).isoformat()
                log(f"upserted rows={n} latest={iso}")
        except Exception as exc:
            log(f"fetch error {type(exc).__name__}: {exc}")
        if args.once:
            break
        time.sleep(max(15.0, float(args.interval)))


if __name__ == "__main__":
    main()
