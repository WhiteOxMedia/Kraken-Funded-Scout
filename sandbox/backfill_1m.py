"""Backfill Kraken 1-minute bars from the public Trades tape (no key).

Writes only into sandbox/sandbox.db. Never touches the live Scout tables.

Why Trades and not OHLC: Kraken's /0/public/OHLC returns at most 720 bars for
any interval, and `since` cannot reach older bars. So 1-minute bars for four
months do not exist at that endpoint. /0/public/Trades serves prints back to
2026-08-13, so bars are rebuilt from prints.

Rules kept:
  * resumable: a cursor row per pair (next_since_ns, last_trade_id) is committed
    with the bars of every page, so a killed run continues where it stopped;
  * rate limited: one request per second, with backoff on the API rate message;
  * validated: each minute must be minute-aligned, open/high/low/close positive,
    high >= low, and close and open inside the bar; bad trades are counted and
    dropped;
  * trade_count is stored, so density is a fact, not a guess.

Usage:
    python sandbox/backfill_1m.py --calls 300        run a chunk of N calls
    python sandbox/backfill_1m.py --status           coverage so far
    python sandbox/backfill_1m.py --pairs XRPUSD     limit pairs
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "sandbox.db"
LOGDIR = ROOT / "logs"
LOGDIR.mkdir(exist_ok=True)
HB = LOGDIR / "backfill.hb"       # the down alert reads this age
LOGFILE = LOGDIR / "backfill.log"
PROGRESS_FILE = ROOT / "progress.json"
LOCKFILE = LOGDIR / "backfill.lock"

API = "https://api.kraken.com/0/public/Trades"
START_NS = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp() * 1_000_000_000)
DAY_NS = 86_400_000_000_000
RATE_S = 1.0          # seconds between calls: 60/min, well inside public limits

# stored pair -> wire pair (Kraken calls bitcoin XBT)
REQUIRED = [
    ("XRPUSD", "XRPUSD"), ("SOLUSD", "SOLUSD"), ("HYPEUSD", "HYPEUSD"),
    ("SUIUSD", "SUIUSD"), ("AVAXUSD", "AVAXUSD"), ("UNIUSD", "UNIUSD"),
    ("ADAUSD", "ADAUSD"), ("NEARUSD", "NEARUSD"), ("TAOUSD", "TAOUSD"),
    ("TRXUSD", "TRXUSD"), ("BTCUSD", "XBTUSD"), ("ETHUSD", "ETHUSD"),
    ("ZECUSD", "ZECUSD"),
]
EXTRA_WIRE = ["BONKUSD", "PUMPUSD", "PENGUUSD", "ALGOUSD", "XPLUSD", "XLMUSD",
              "ENAUSD", "ARBUSD", "HBARUSD", "POLUSD", "GRASSUSD", "CRVUSD",
              "FARTCOINUSD", "SEIUSD", "OPUSD", "PYTHUSD", "JUPUSD", "MOODENGUSD",
              "ONDOUSD", "WLDUSD", "DOTUSD", "FILUSD", "WIFUSD", "LINKUSD",
              "ICPUSD", "TIAUSD", "RENDERUSD", "LDOUSD", "APTUSD", "LTCUSD",
              "ATOMUSD"]

# The 43 pairs collected before 2026-12-22 (used by --new-coins).
OLD_43 = {
    "BONKUSD", "PUMPUSD", "PENGUUSD", "ALGOUSD", "XPLUSD", "XRPUSD",
    "XLMUSD", "ADAUSD", "ENAUSD", "ARBUSD", "HBARUSD", "TRXUSD", "SUIUSD",
    "POLUSD", "GRASSUSD", "CRVUSD", "FARTCOINUSD", "SEIUSD", "OPUSD",
    "PYTHUSD", "NEARUSD", "JUPUSD", "MOODENGUSD", "ONDOUSD", "WLDUSD",
    "DOTUSD", "FILUSD", "WIFUSD", "LINKUSD", "ICPUSD", "TIAUSD", "SOLUSD",
    "RENDERUSD", "UNIUSD", "LDOUSD", "APTUSD", "HYPEUSD", "AVAXUSD",
    "LTCUSD", "ATOMUSD", "TRUMPUSD", "ETCUSD", "SUSD",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS ohlcv1m (
    pair TEXT NOT NULL,
    ts INTEGER NOT NULL,              -- minute start, unix seconds (UTC)
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,             -- coins
    trade_count INTEGER NOT NULL,
    buy_volume REAL NOT NULL,
    sell_volume REAL NOT NULL,
    PRIMARY KEY (pair, ts)
);
CREATE TABLE IF NOT EXISTS cursor (
    pair TEXT PRIMARY KEY,
    next_since_ns INTEGER NOT NULL,
    last_trade_id INTEGER,
    calls INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0,
    updated TEXT
);
CREATE TABLE IF NOT EXISTS reject (
    pair TEXT, reason TEXT, detail TEXT, at TEXT
);
"""


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOGFILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    try:
        HB.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    return con


_rate_until = 0.0


def get_json(url: str, tries: int = 6) -> dict:
    global _rate_until
    last = None
    for attempt in range(tries):
        wait = _rate_until - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "scout-sandbox/1m"})
            with urllib.request.urlopen(req, timeout=30) as r:
                doc = json.loads(r.read().decode())
            _rate_until = time.time() + RATE_S
            if doc.get("error"):
                raise RuntimeError(str(doc["error"]))
            return doc
        except Exception as exc:  # noqa: BLE001
            last = exc
            back = 10 * (attempt + 1)
            log(f"  retry in {back}s: {exc}")
            _rate_until = time.time() + back
    raise RuntimeError(f"gave up: {last}")


def cursor(con, pair: str) -> tuple[int, int | None, int, int]:
    row = con.execute("SELECT next_since_ns, last_trade_id, calls, done FROM cursor "
                      "WHERE pair=?", (pair,)).fetchone()
    if row:
        return row[0], row[1], row[2], row[3]
    con.execute("INSERT INTO cursor(pair, next_since_ns, last_trade_id, calls, done, updated)"
                " VALUES (?,?,?,0,0,?)", (pair, START_NS, None,
                                          datetime.now(timezone.utc).isoformat()))
    con.commit()
    return START_NS, None, 0, 0


def aggregate(trades: list, last_id: int | None):
    """Trades -> minute buckets. Returns (buckets, new_last_id, rejected)."""
    buckets: dict[int, dict] = {}
    rejected = []
    newest_id = last_id
    for t in trades:
        try:
            px = float(t[0]); vol = float(t[1]); ts = float(t[2])
            side = str(t[3]); tid = int(t[6])
        except (TypeError, ValueError, IndexError):
            rejected.append(("shape", str(t)[:120]))
            continue
        if last_id is not None and tid <= last_id:
            continue                      # page boundary duplicate
        if px <= 0 or vol < 0 or ts <= 0:
            rejected.append(("value", f"px={px} vol={vol} ts={ts}"))
            continue
        if newest_id is None or tid > newest_id:
            newest_id = tid
        minute = int(ts // 60) * 60
        b = buckets.get(minute)
        if b is None:
            buckets[minute] = {"open": px, "high": px, "low": px, "close": px,
                               "vol": vol, "n": 1,
                               "buy": vol if side == "b" else 0.0,
                               "sell": vol if side == "s" else 0.0}
        else:
            b["high"] = max(b["high"], px)
            b["low"] = min(b["low"], px)
            b["close"] = px
            b["vol"] += vol
            b["n"] += 1
            if side == "b":
                b["buy"] += vol
            elif side == "s":
                b["sell"] += vol
    return buckets, newest_id, rejected


def valid_bar(ts: int, o: float, h: float, l: float, c: float) -> bool:
    if ts % 60:
        return False
    if min(o, h, l, c) <= 0:
        return False
    if h < l:
        return False
    if not (l <= c <= h) or not (l <= o <= h):
        return False
    return True


def store(con, pair: str, buckets: dict) -> tuple[int, int]:
    kept = bad = 0
    rows = []
    for ts, b in sorted(buckets.items()):
        if not valid_bar(ts, b["open"], b["high"], b["low"], b["close"]):
            bad += 1
            continue
        rows.append((pair, ts, b["open"], b["high"], b["low"], b["close"],
                     b["vol"], b["n"], b["buy"], b["sell"]))
        kept += 1
    con.executemany(
        "INSERT INTO ohlcv1m(pair,ts,open,high,low,close,volume,trade_count,buy_volume,sell_volume)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(pair,ts) DO UPDATE SET"
        " high=max(high,excluded.high), low=min(low,excluded.low),"
        " close=excluded.close, volume=volume+excluded.volume,"
        " trade_count=trade_count+excluded.trade_count,"
        " buy_volume=buy_volume+excluded.buy_volume,"
        " sell_volume=sell_volume+excluded.sell_volume", rows)
    return kept, bad


def run(pairs: list, max_calls: int | None, days: int | None) -> None:
    con = connect()
    log(f"run start: {len(pairs)} pairs")
    t0 = time.time()
    calls = 0
    rows_added = 0
    guard = 0
    now_ns = int(time.time() * 1e9)
    # work in day slabs across all pairs so every coin gains coverage together
    while True:
        slab_start = None
        progressed = False
        for pair, wire in pairs:
            start, last_id, pcalls, done = cursor(con, pair)
            if done:
                continue
            if start >= now_ns:
                con.execute("UPDATE cursor SET done=1, updated=? WHERE pair=?",
                            (datetime.now(timezone.utc).isoformat(), pair))
                con.commit()
                continue
            day_end = min(((start // DAY_NS) + 1) * DAY_NS, now_ns)
            slab_start = start
            while start < day_end:
                if max_calls is not None and calls >= max_calls:
                    con.close()
                    log(f"chunk stop: calls={calls} rows={rows_added} "
                        f"elapsed={time.time()-t0:.0f}s")
                    return
                try:
                    doc = get_json(f"{API}?pair={wire}&since={start}&count=1000")
                except Exception as exc:  # noqa: BLE001
                    log(f"{pair}: {exc}")
                    break
                res = doc["result"]
                key = next((k for k in res if k != "last"), None)
                if key is None:
                    break
                trades = res[key]
                calls += 1
                next_ns = int(res.get("last") or start)
                if not trades:
                    # no prints in this slice: jump to the API cursor
                    if next_ns <= start:
                        next_ns = day_end
                    con.execute("UPDATE cursor SET next_since_ns=?, updated=? WHERE pair=?",
                                (next_ns, datetime.now(timezone.utc).isoformat(), pair))
                    con.commit()
                    start = next_ns
                    continue
                buckets, last_id, rejected = aggregate(trades, last_id)
                kept, bad = store(con, pair, buckets)
                rows_added += kept
                if rejected:
                    con.executemany("INSERT INTO reject VALUES (?,?,?,?)",
                                    [(pair, r[0], r[1],
                                      datetime.now(timezone.utc).isoformat()) for r in rejected[:20]])
                if bad:
                    con.executemany("INSERT INTO reject VALUES (?,?,?,?)",
                                    [(pair, "bar", "invalid ohlc", 
                                      datetime.now(timezone.utc).isoformat())] * bad)
                if next_ns <= start:
                    next_ns = int(max(t[2] for t in trades) * 1e9) + 1
                con.execute("UPDATE cursor SET next_since_ns=?, last_trade_id=?, calls=calls+1,"
                            " updated=? WHERE pair=?",
                            (next_ns, last_id,
                             datetime.now(timezone.utc).isoformat(), pair))
                con.commit()
                progressed = True
                start = next_ns
                if calls % 20 == 0:
                    rate = calls / max(1e-9, time.time() - t0)
                    d = datetime.fromtimestamp(start / 1e9, timezone.utc)
                    log(f"{calls:5d} calls | {pair:<9} at {d:%m-%d %H:%M} | "
                        f"{rows_added} bars | {rate:.2f} calls/s")
                    write_progress(con, pairs, calls, rows_added, t0, rate)
            if days is not None and slab_start is not None:
                pass
        if not progressed:
            break
        if days is not None:
            days -= 1
            if days <= 0:
                break
        guard += 1
        if guard > 400:
            break
    for pair, _ in pairs:
        st = con.execute("SELECT next_since_ns, last_trade_id, calls, done FROM cursor "
                         "WHERE pair=?", (pair,)).fetchone()
        if st and st[0] >= now_ns:
            con.execute("UPDATE cursor SET done=1 WHERE pair=?", (pair,))
    con.commit()
    con.close()
    log(f"run stop: calls={calls} rows={rows_added} elapsed={time.time()-t0:.0f}s")


def write_progress(con, pairs, calls, rows_added, t0, rate) -> None:
    """Progress + ETA from the measured calls per day of tape."""
    now_ns = int(time.time() * 1e9)
    total_days = (now_ns - START_NS) / DAY_NS
    sum_covered = 0.0
    sum_calls = 0.0
    done_pairs = 0
    per = {}
    oldest_cursor = None
    newest_cursor = None
    for pair, _ in pairs:
        row = con.execute("SELECT next_since_ns, calls, done FROM cursor WHERE pair=?",
                          (pair,)).fetchone()
        if not row:
            continue
        covered = max(0.0, (row[0] - START_NS) / DAY_NS)
        covered = min(covered, total_days)
        cpd = (row[1] / covered) if covered > 0.5 else None
        per[pair] = {"covered_days": round(covered, 2), "calls": row[1],
                     "done": row[2],
                     "calls_per_day": round(cpd, 1) if cpd else None}
        sum_covered += covered
        sum_calls += row[1]
        if row[2]:
            done_pairs += 1
        if oldest_cursor is None or row[0] < oldest_cursor:
            oldest_cursor = row[0]
        if newest_cursor is None or row[0] > newest_cursor:
            newest_cursor = row[0]
    pair_days_total = len(pairs) * total_days
    pair_days_left = max(0.0, pair_days_total - sum_covered)
    if sum_covered >= 1.0 and sum_calls > 0:
        calls_per_day = sum_calls / sum_covered
        need = calls_per_day * pair_days_left
    else:
        calls_per_day = None
        need = 0.0
    doc = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "calls": calls, "bars": rows_added,
        "calls_per_second": round(rate, 2),
        "days_of_tape": round(total_days, 1),
        "tape_start_utc": datetime.fromtimestamp(START_NS / 1e9, timezone.utc).isoformat(),
        "pair_days_total": round(pair_days_total, 1),
        "pair_days_covered": round(sum_covered, 1),
        "pairs_done": done_pairs,
        "pairs_total": len(pairs),
        "oldest_cursor_utc": datetime.fromtimestamp(oldest_cursor / 1e9, timezone.utc).isoformat() if oldest_cursor else None,
        "newest_cursor_utc": datetime.fromtimestamp(newest_cursor / 1e9, timezone.utc).isoformat() if newest_cursor else None,
        "calls_per_day_measured": round(calls_per_day, 1) if calls_per_day else None,
        "estimated_calls_left": int(need),
        "estimated_seconds_left": int(need / rate) if rate else None,
        "pairs": per,
    }
    PROGRESS_FILE.write_text(json.dumps(doc, indent=1))


def status(pairs: list) -> None:
    con = connect()
    print(f"{'pair':<10}{'bars':>7}{'first (UTC)':>18}{'last (UTC)':>18}"
          f"{'days':>6}{'dens%':>7}{'calls':>7}{'done':>6}")
    print("-" * 79)
    for pair, _ in pairs:
        r = con.execute("SELECT count(*), min(ts), max(ts) FROM ohlcv1m WHERE pair=?",
                        (pair,)).fetchone()
        c = con.execute("SELECT calls, done FROM cursor WHERE pair=?", (pair,)).fetchone()
        if not r[0]:
            print(f"{pair:<10}{0:>7}{'-':>18}{'-':>18}{'-':>6}{'-':>7}"
                  f"{(c[0] if c else 0):>7}{(c[1] if c else 0):>6}")
            continue
        span_min = max(1, (r[2] - r[1]) // 60 + 1)
        dens = r[0] / span_min * 100
        f = datetime.fromtimestamp(r[1], timezone.utc)
        l = datetime.fromtimestamp(r[2], timezone.utc)
        cov_days = max(0.0, (con.execute("SELECT next_since_ns FROM cursor WHERE pair=?",
                                         (pair,)).fetchone()[0] - START_NS) / DAY_NS)
        cpd = (c[0] / cov_days) if (c and cov_days > 0.5) else 0
        print(f"{pair:<10}{r[0]:>7}{f:%Y-%m-%d %H:%M}  {l:%Y-%m-%d %H:%M}"
              f"{span_min/1440:>6.1f}{dens:>7.1f}{(c[0] if c else 0):>7}"
              f"{(c[1] if c else 0):>6}")
    con.close()


def claim_lock(force: bool = False) -> bool:
    """One writer only. Two writers double every page into the bar volume."""
    import os
    lock = LOCKFILE
    if lock.exists() and not force:
        try:
            pid = int(lock.read_text().strip())
            os.kill(pid, 0)
            log(f"another backfill is running (pid {pid}); this one exits")
            return False
        except Exception:  # noqa: BLE001
            pass
    lock.write_text(str(os.getpid()))
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", type=int, default=None, help="stop after N API calls")
    ap.add_argument("--days", type=int, default=None, help="stop after N day slabs")
    ap.add_argument("--pairs", nargs="*", default=None)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--with-extras", action="store_true")
    ap.add_argument("--new-coins", action="store_true",
                    help="pairs added on 2026-12-22 only (pairs40.json minus OLD_43)")
    ap.add_argument("--tag", default=None,
                    help="use new files with this tag (dB, log, progress, lock, heartbeat)")
    ap.add_argument("--force", action="store_true", help="run even if the lock looks held")
    a = ap.parse_args()
    global DB, HB, LOGFILE, PROGRESS_FILE, LOCKFILE
    if a.tag:
        tag = re.sub(r"[^A-Za-z0-9_.-]", "_", a.tag)
        DB = ROOT / f"sandbox_{tag}.db"
        HB = LOGDIR / f"backfill_{tag}.hb"
        LOGFILE = LOGDIR / f"backfill_{tag}.log"
        PROGRESS_FILE = ROOT / f"progress_{tag}.json"
        LOCKFILE = LOGDIR / f"backfill_{tag}.lock"
        LOGDIR.mkdir(exist_ok=True)
    pairs = list(REQUIRED)
    if a.new_coins:
        all_pairs = json.loads((ROOT / "pairs40.json").read_text(encoding="utf-8"))
        pairs = [(p, p) for p in all_pairs if p not in OLD_43]
    if a.with_extras:
        have = {p for p, _ in pairs}
        pairs += [(w, w) for w in EXTRA_WIRE if w not in have]
    if a.pairs:
        want = {p.upper() for p in a.pairs}
        pairs = [p for p in pairs if p[0] in want or p[1] in want]
    if a.status:
        status(pairs)
        return
    if not claim_lock(a.force):
        return
    try:
        run(pairs, a.calls, a.days)
    finally:
        try:
            LOCKFILE.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
