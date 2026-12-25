"""Backfill 1-minute bars for the newly added live USD coins from Kraken OHLC.

Reads the new pair list (pairs40.json minus the 43 pairs collected before
2026-12-22) and inserts only NEW rows into the shared sandbox 1m store
(kraken_scout/ohlcv_cache.db, table ohlcv1m) with INSERT OR IGNORE. Existing
history is never updated, edited or deleted.

Kraken's public OHLC endpoint returns up to 720 recent 1-minute bars plus the
current one (about 12 hours); `since` cannot reach older bars. This script
asks for interval=1 with no `since` and stores everything Kraken gives.

Usage:
    python backfill_new_usd_coins_1m_2026_12_22.py
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = Path(r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
PAIRS_JSON = HERE / "pairs40.json"
LOGDIR = HERE / "logs"
LOGDIR.mkdir(exist_ok=True)
LOG = LOGDIR / "backfill_new_usd_coins_1m_2026_12_22.log"
RESULT = LOGDIR / "backfill_new_usd_coins_1m_2026_12_22_result.json"
API = "https://api.kraken.com/0/public/OHLC"
ASSET_PAIRS = "https://api.kraken.com/0/public/AssetPairs"

# The 43 pairs the live collector held before 2026-12-22.
OLD_43 = {
    "BONKUSD", "PUMPUSD", "PENGUUSD", "ALGOUSD", "XPLUSD", "XRPUSD",
    "XLMUSD", "ADAUSD", "ENAUSD", "ARBUSD", "HBARUSD", "TRXUSD", "SUIUSD",
    "POLUSD", "GRASSUSD", "CRVUSD", "FARTCOINUSD", "SEIUSD", "OPUSD",
    "PYTHUSD", "NEARUSD", "JUPUSD", "MOODENGUSD", "ONDOUSD", "WLDUSD",
    "DOTUSD", "FILUSD", "WIFUSD", "LINKUSD", "ICPUSD", "TIAUSD", "SOLUSD",
    "RENDERUSD", "UNIUSD", "LDOUSD", "APTUSD", "HYPEUSD", "AVAXUSD",
    "LTCUSD", "ATOMUSD", "TRUMPUSD", "ETCUSD", "SUSD",
}

RATE_MIN_S = 0.22
WORKERS = 4
_PACE_LOCK = threading.Lock()
_NEXT_CALL = 0.0


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg: str) -> None:
    line = f"{now_iso()} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _pace() -> None:
    global _NEXT_CALL
    with _PACE_LOCK:
        now = time.time()
        slot = max(now, _NEXT_CALL)
        _NEXT_CALL = slot + RATE_MIN_S
    delay = slot - now
    if delay > 0:
        time.sleep(delay)


def get_json(url: str, tries: int = 5) -> dict:
    last = None
    for attempt in range(tries):
        _pace()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "scout-backfill/1m"})
            with urllib.request.urlopen(req, timeout=30) as r:
                doc = json.loads(r.read().decode())
            if doc.get("error"):
                raise RuntimeError(str(doc["error"]))
            return doc
        except Exception as exc:  # noqa: BLE001
            last = exc
            msg = str(exc).lower()
            wait = 2.0 * (attempt + 1)
            if "rate limit" in msg or "429" in msg or "throttl" in msg:
                wait += 6.0 * (attempt + 1)
            log(f"  retry in {wait:.0f}s: {exc}")
            time.sleep(wait)
    raise RuntimeError(f"gave up: {last}")


def wire_map() -> dict[str, str]:
    """stored pair -> Kraken wire/alt pair name from AssetPairs."""
    doc = get_json(ASSET_PAIRS)
    out = {}
    for key, info in doc["result"].items():
        ws = info.get("wsname") or ""
        if not ws.endswith("/USD"):
            continue
        base = ws.split("/")[0]
        stored = "BTCUSD" if base == "XBT" else base + "USD"
        alt = info.get("altname") or key
        out[stored] = alt
    return out


def fetch_bars(wire: str) -> tuple[list, str | None]:
    """One OHLC interval=1 call (latest 720 + current)."""
    url = f"{API}?pair={wire}&interval=1"
    doc = get_json(url)
    res = doc.get("result") or {}
    keys = [k for k in res if k != "last"]
    if not keys:
        return [], "empty result"
    rows = []
    for x in res[keys[0]]:
        try:
            ts = int(x[0])
            if ts <= 0:
                continue  # placeholder bar for a pair with no trades yet
            rows.append((ts, float(x[1]), float(x[2]), float(x[3]),
                         float(x[4]), float(x[6]) if len(x) > 6 else 0.0))
        except (TypeError, ValueError, IndexError):
            continue
    return rows, None


def insert_rows(con: sqlite3.Connection, pair: str, rows: list) -> int:
    vals = [(pair, b[0], b[1], b[2], b[3], b[4], b[5]) for b in rows]
    for attempt in range(6):
        try:
            before = con.total_changes
            con.executemany("insert or ignore into ohlcv1m values (?,?,?,?,?,?,?)", vals)
            con.commit()
            return con.total_changes - before
        except sqlite3.OperationalError as exc:
            try:
                con.rollback()
            except Exception:
                pass
            msg = str(exc).lower()
            if attempt == 5 or not ("locked" in msg or "busy" in msg):
                raise
            time.sleep(2.0 * (attempt + 1))
    return 0


def iso(ts) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def main() -> None:
    pairs = json.loads(PAIRS_JSON.read_text(encoding="utf-8"))
    new_pairs = sorted(p for p in pairs if p not in OLD_43)
    log(f"backfill start: {len(new_pairs)} new pairs (of {len(pairs)} live pairs); db={DB}")
    wires = wire_map()
    missing_wire = [p for p in new_pairs if p not in wires]
    if missing_wire:
        log(f"no wire name for {len(missing_wire)} pairs: {missing_wire[:20]}")

    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    results: dict[str, dict] = {}
    t0 = time.time()
    done = 0
    fetch_failed = 0

    def work(pair: str):
        wire = wires.get(pair, pair)
        try:
            rows, err = fetch_bars(wire)
            return pair, wire, rows, err
        except Exception as exc:  # noqa: BLE001
            return pair, wire, None, str(exc)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = {pool.submit(work, p): p for p in new_pairs}
        for fut in as_completed(futs):
            pair, wire, rows, err = fut.result()
            done += 1
            if rows is None:
                fetch_failed += 1
                results[pair] = {"wire": wire, "error": err, "rows_added": 0,
                                 "rows_total": None, "start_utc": None, "end_utc": None}
                log(f"  {pair:<13} FAILED ({err})")
            else:
                added = insert_rows(con, pair, rows)
                rng = con.execute(
                    "select count(*), min(ts), max(ts) from ohlcv1m where pair=?",
                    (pair,)).fetchone()
                results[pair] = {
                    "wire": wire,
                    "rows_from_kraken": len(rows),
                    "rows_added": added,
                    "rows_total": rng[0],
                    "start_utc": iso(rng[1]),
                    "end_utc": iso(rng[2]),
                    "error": err,
                }
                log(f"  {pair:<13} wire={wire:<12} kraken={len(rows):<4} added={added:<4} "
                    f"total={rng[0]:<6} range={iso(rng[1])} .. {iso(rng[2])}")
            if done % 25 == 0 or done == len(new_pairs):
                log(f"progress {done}/{len(new_pairs)} pairs | fetched_failed={fetch_failed} "
                    f"elapsed={time.time()-t0:.0f}s")

    con.close()
    ok = [p for p, r in results.items() if r.get("rows_total")]
    empty = [p for p, r in results.items() if not r.get("error") and not r.get("rows_from_kraken")]
    doc = {
        "generated_at": now_iso(),
        "db": str(DB),
        "source": "Kraken public OHLC interval=1 (latest 720 committed bars + current, ~12h)",
        "new_pair_count": len(new_pairs),
        "rows_added_total": sum(r.get("rows_added") or 0 for r in results.values()),
        "pairs_with_rows": len(ok),
        "pairs_fetch_failed": [p for p, r in results.items() if r.get("error")],
        "pairs_empty_ohlc": sorted(empty),
        "pairs": results,
    }
    RESULT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    log(f"backfill done: pairs={len(new_pairs)} with_rows={len(ok)} "
        f"fetch_failed={len(doc['pairs_fetch_failed'])} empty={len(empty)} "
        f"rows_added={doc['rows_added_total']} elapsed={time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
