"""Backfill SUSD and AIXBTUSD 1m + 5m bars into ohlcv_cache.db from Oct 13 2026.

Source: Kraken public Trades endpoint (no key).  Wire pairs:
  SUSD      -> SUSD
  AIXBTUSD  -> AIXBTUSD

The shared cache stores dense bars: minutes without prints carry the prior
close with volume 0 (same convention as the existing 5m table).  Rows already
present in ohlcv1m (for example the live AIXBTUSD 1m feeder) are kept with
INSERT OR IGNORE.  5m bars for Oct 13 onward are rebuilt from the dense 1m
bars and written with INSERT OR REPLACE.

Usage:
  python backfill_susd_aixbt_1m5m_2026_12_21.py
"""
from __future__ import annotations

import json
import sqlite3
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = Path(r"C:/Users/birds/Workspace/kraken_scout/ohlcv_cache.db")
LOGDIR = HERE / "logs"
LOGDIR.mkdir(exist_ok=True)
LOG = LOGDIR / "backfill_susd_aixbt_1m5m_2026_12_21.log"
STATE = LOGDIR / "backfill_susd_aixbt_1m5m_2026_12_21_state.json"
PROGRESS = HERE / "backfill_susd_aixbt_1m5m_2026_12_21_progress.json"
API = "https://api.kraken.com/0/public/Trades"
START_TS = int(datetime(2026, 10, 13, tzinfo=timezone.utc).timestamp())  # 1791849600
START_NS = START_TS * 1_000_000_000
PAIRS = [("SUSD", "SUSD"), ("AIXBTUSD", "AIXBTUSD")]
RATE_S = 1.0


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg: str) -> None:
    line = f"{now_iso()} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, doc) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    tmp.replace(path)


def get_json(url: str, tries: int = 6) -> dict:
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "scout-backfill/1m5m"})
            with urllib.request.urlopen(req, timeout=30) as r:
                doc = json.loads(r.read().decode())
            if doc.get("error"):
                raise RuntimeError(str(doc["error"]))
            return doc
        except Exception as exc:  # noqa: BLE001
            last = exc
            wait = 5 * (attempt + 1)
            log(f"  retry in {wait}s: {exc}")
            time.sleep(wait)
            time.sleep(RATE_S)
    raise RuntimeError(f"gave up: {last}")


def merge_trades(trades: list, buckets: dict, last_id: int | None, end_ts: int):
    """Merge one Trades page into minute buckets.  Returns (last_id, newest_ts)."""
    newest = None
    for t in trades:
        try:
            px = float(t[0]); vol = float(t[1]); ts = float(t[2])
            side = str(t[3]); tid = int(t[6])
        except (TypeError, ValueError, IndexError):
            continue
        if last_id is not None and tid <= last_id:
            continue
        if px <= 0 or vol < 0 or ts <= 0:
            continue
        if newest is None or ts > newest:
            newest = ts
        last_id = tid if last_id is None or tid > last_id else last_id
        minute = int(ts // 60) * 60
        if minute < START_TS or minute > end_ts:
            continue
        b = buckets.get(minute)
        if b is None:
            buckets[minute] = {
                "open": px, "high": px, "low": px, "close": px,
                "volume": vol, "n": 1,
                "buy": vol if side == "b" else 0.0,
                "sell": vol if side == "s" else 0.0,
            }
        else:
            b["high"] = max(b["high"], px)
            b["low"] = min(b["low"], px)
            b["close"] = px
            b["volume"] += vol
            b["n"] += 1
            if side == "b":
                b["buy"] += vol
            elif side == "s":
                b["sell"] += vol
    return last_id, newest


def fetch_pair(con: sqlite3.Connection, pair: str, wire: str, end_ts: int,
               state: dict, prog: dict):
    st = state.setdefault(pair, {"since_ns": START_NS, "last_id": None, "done": False,
                                 "calls": 0})
    if st.get("done"):
        return {}
    buckets: dict[int, dict] = {}
    since = int(st.get("since_ns") or START_NS)
    last_id = st.get("last_id")
    calls = 0
    t0 = time.time()
    log(f"start {pair} wire={wire} since={datetime.fromtimestamp(since/1e9, timezone.utc):%Y-%m-%d %H:%M} end={datetime.fromtimestamp(end_ts, timezone.utc):%Y-%m-%d %H:%M}Z")
    while True:
        url = f"{API}?pair={wire}&since={since}&count=1000"
        doc = get_json(url)
        res = doc.get("result") or {}
        key = next((k for k in res if k != "last"), None)
        trades = res.get(key) if key else []
        calls += 1
        st["calls"] = int(st.get("calls") or 0) + 1
        if not trades:
            st["done"] = True
            break
        last_id, newest = merge_trades(trades, buckets, last_id, end_ts)
        next_ns = int(res.get("last") or since)
        if next_ns <= since:
            # cursor did not move: use newest trade time + 1 ns
            if newest is None:
                st["done"] = True
                break
            next_ns = int(newest * 1e9) + 1
        since = next_ns
        st["since_ns"] = since
        st["last_id"] = last_id
        newest_minute = int(newest // 60) * 60 if newest else None
        if len(trades) < 1000 or (newest_minute is not None and newest_minute > end_ts):
            st["done"] = True
        if calls % 20 == 0 or st["done"]:
            elapsed = max(1e-9, time.time() - t0)
            rate = calls / elapsed
            _write_json(STATE, state)
            prog[pair] = {
                "calls": st["calls"], "since_iso": datetime.fromtimestamp(since/1e9, timezone.utc).isoformat(timespec="seconds"),
                "minutes": len(buckets), "done": bool(st.get("done")),
                "rate_calls_s": round(rate, 2),
            }
            prog["updated"] = now_iso()
            _write_json(PROGRESS, prog)
            last_iso = datetime.fromtimestamp((newest or 0), timezone.utc).strftime("%Y-%m-%d %H:%M") if newest else "-"
            log(f"  {pair} calls={st['calls']} minute-bars={len(buckets)} cursor={datetime.fromtimestamp(since/1e9, timezone.utc):%Y-%m-%d %H:%M}Z last_trade={last_iso} rate={rate:.2f}/s")
        if st.get("done"):
            break
        time.sleep(RATE_S)
    _write_json(STATE, state)
    return buckets


def store_pair(con: sqlite3.Connection, pair: str, buckets: dict, end_ts: int) -> dict:
    # Prior close for dense fill: latest stored 1m bar before Oct 13, else 5m.
    prev = con.execute(
        "select close from ohlcv1m where pair=? and ts<? order by ts desc limit 1",
        (pair, START_TS)).fetchone()
    if not prev or not prev[0] or float(prev[0]) <= 0:
        prev = con.execute(
            "select close from ohlcv5m where pair=? and ts<? order by ts desc limit 1",
            (pair, START_TS)).fetchone()
    if not prev or not prev[0] or float(prev[0]) <= 0:
        if not buckets:
            raise RuntimeError(f"{pair}: no prior close and no trades")
        first_ts = min(buckets)
        prev_close = float(buckets[first_ts]["open"])
    else:
        prev_close = float(prev[0])

    dense = []
    flat = 0
    for ts in range(START_TS, end_ts + 1, 60):
        b = buckets.get(ts)
        if b is not None and b["high"] >= b["low"] and b["close"] > 0 and b["open"] > 0:
            dense.append((ts, b["open"], b["high"], b["low"], b["close"],
                          b["volume"], b["n"], b["buy"], b["sell"]))
            prev_close = b["close"]
        else:
            dense.append((ts, prev_close, prev_close, prev_close, prev_close,
                          0.0, 0, 0.0, 0.0))
            flat += 1

    rows1 = [(pair, ts, o, h, l, c, v) for ts, o, h, l, c, v, _n, _bv, _sv in dense]
    rows5 = []
    by_ts = {r[0]: r for r in dense}
    max_bucket = ((end_ts - 240) // 300) * 300
    for b in range(START_TS, max_bucket + 1, 300):
        m = [by_ts.get(b + i * 60) for i in range(5)]
        if any(x is None for x in m):
            continue
        o = m[0][1]; h = max(x[2] for x in m); l = min(x[3] for x in m)
        c = m[-1][4]; vol = sum(x[5] for x in m)
        rows5.append((pair, b, o, h, l, c, vol))

    def write(sql, rows, label):
        for i in range(0, len(rows), 5000):
            chunk = rows[i:i + 5000]
            for attempt in range(6):
                try:
                    con.executemany(sql, chunk)
                    con.commit()
                    break
                except sqlite3.OperationalError as exc:
                    try:
                        con.rollback()
                    except Exception:
                        pass
                    if attempt == 5 or not ("locked" in str(exc).lower() or "busy" in str(exc).lower()):
                        raise
                    time.sleep(2.0 * (attempt + 1))
            log(f"  {pair} {label} {min(i + 5000, len(rows))}/{len(rows)}")

    write("insert or ignore into ohlcv1m(pair,ts,open,high,low,close,volume) values (?,?,?,?,?,?,?)",
          rows1, "1m")
    write("insert or replace into ohlcv5m(pair,ts,open,high,low,close,volume) values (?,?,?,?,?,?,?)",
          rows5, "5m")
    r1 = con.execute("select count(*),min(ts),max(ts) from ohlcv1m where pair=? and ts>=? and ts<=?",
                     (pair, START_TS, end_ts)).fetchone()
    r5 = con.execute("select count(*),min(ts),max(ts) from ohlcv5m where pair=? and ts>=? and ts<=?",
                     (pair, START_TS, max_bucket)).fetchone()
    return {
        "pair": pair, "end_ts": end_ts, "dense_minutes": len(rows1),
        "trade_minutes": len(buckets), "flat_minutes": flat,
        "1m_rows_in_db_range": r1[0], "1m_min_ts": r1[1], "1m_max_ts": r1[2],
        "5m_rows": len(rows5), "5m_rows_in_db_range": r5[0],
        "5m_min_ts": r5[1], "5m_max_ts": r5[2],
        "1m_min_iso": datetime.fromtimestamp(r1[1], timezone.utc).isoformat(timespec="seconds") if r1[1] else None,
        "1m_max_iso": datetime.fromtimestamp(r1[2], timezone.utc).isoformat(timespec="seconds") if r1[2] else None,
        "5m_min_iso": datetime.fromtimestamp(r5[1], timezone.utc).isoformat(timespec="seconds") if r5[1] else None,
        "5m_max_iso": datetime.fromtimestamp(r5[2], timezone.utc).isoformat(timespec="seconds") if r5[2] else None,
    }


def main():
    end_ts = (int(time.time()) - 60) // 60 * 60
    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    state = _read_json(STATE, {})
    prog = _read_json(PROGRESS, {})
    results = {}
    log(f"backfill start pairs={[p for p,_ in PAIRS]} start={datetime.fromtimestamp(START_TS, timezone.utc).isoformat()} end={datetime.fromtimestamp(end_ts, timezone.utc).isoformat()} db={DB}")
    for pair, wire in PAIRS:
        buckets = fetch_pair(con, pair, wire, end_ts, state, prog)
        if not buckets:
            log(f"{pair}: no buckets returned")
            results[pair] = {"error": "no buckets"}
            continue
        res = store_pair(con, pair, buckets, end_ts)
        results[pair] = res
        log(f"stored {pair}: {json.dumps(res)}")
    doc = {"generated_at": now_iso(), "db": str(DB), "start": "2026-10-13T00:00:00+00:00",
           "end": datetime.fromtimestamp(end_ts, timezone.utc).isoformat(timespec="seconds"),
           "pairs": results, "state": state}
    _write_json(PROGRESS, doc)
    con.close()
    log("backfill done: " + json.dumps(results))


if __name__ == "__main__":
    main()
