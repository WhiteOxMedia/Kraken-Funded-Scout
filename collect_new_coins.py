"""collect_new_coins.py — 1-minute bars for the three coins outside the 40.

Dec 13. BTC, ETH and ZEC clear both of H's lines at 5% depth (scan of the 54
coins with stored days), but the tape holds no 1-minute bars for them, so
September cannot say what they would do. This job starts collecting them now.

It is READ ONLY on the market and WRITE ONLY on three new pairs:
  * it places no order and needs no key;
  * it stores the bars in ohlcv_cache.db, table ohlcv1m, with the same seven
    columns the Scout already uses, so every tape tool reads them later with no
    new format;
  * it touches only the pairs in COINS. No book lists them, so no book can see
    them until Anthony says a book may;
  * it runs as its own job on its own one-minute timer, with its own pid file
    and its own heartbeat, so H's two-minute loop is not in this path.

Kraken names bitcoin XBT, so the wire pair and the stored pair differ.

Usage:
    python collect_new_coins.py --once     one pass
    python collect_new_coins.py --loop     every minute (the live job)
    python collect_new_coins.py --check    is the data sensible?
    python collect_new_coins.py --status   what is stored, per coin
"""
import argparse
import json
import sqlite3
import statistics
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "ohlcv_cache.db"
START_FILE = ROOT / "new_coin_history.json"
PIDFILE = ROOT / "collect_new_coins.pid"
HB = ROOT / "logs" / "collect_new_coins.hb"
LOG = ROOT / "logs" / "collect_new_coins.log"

# stored pair -> the pair name Kraken uses on the wire
COINS = {"BTCUSD": "XBTUSD", "ETHUSD": "ETHUSD", "ZECUSD": "ZECUSD"}
BASE = "https://api.kraken.com/0/public/OHLC"
TICKER = "https://api.kraken.com/0/public/Ticker"


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def fetch(wire):
    """Kraken's 1-minute bars, oldest first: (ts, open, high, low, close, vol)."""
    req = urllib.request.Request(
        f"{BASE}?pair={wire}&interval=1",
        headers={"User-Agent": "kraken-scout/new-coins"})
    with urllib.request.urlopen(req, timeout=25) as r:
        doc = json.loads(r.read().decode())
    if doc.get("error"):
        raise RuntimeError(doc["error"])
    res = doc["result"]
    key = next(k for k in res if k != "last")
    out = []
    for x in res[key]:
        try:
            ts, o, h, l, c = (int(x[0]), float(x[1]), float(x[2]), float(x[3]),
                              float(x[4]))
            v = float(x[6]) if len(x) > 6 else 0.0
        except (TypeError, ValueError, IndexError):
            continue
        # a bar must be sane before it goes into the shared tape
        if ts % 60 or min(o, h, l, c) <= 0 or h < l or not (l <= c <= h) \
                or not (l <= o <= h):
            continue
        out.append((ts, o, h, l, c, v))
    return out


def _connect():
    con = sqlite3.connect(DB, timeout=30)
    con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
                "open real, high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    return con


def _start_doc():
    try:
        return json.loads(START_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"note": "1-minute history for the three coins outside the 40. "
                        "A forward test can start at first_bar, not before.",
                "table": "ohlcv_cache.db / ohlcv1m",
                "coins": {}}


def once(verbose=True):
    con = _connect()
    doc = _start_doc()
    total = 0
    for pair, wire in COINS.items():
        try:
            bars = fetch(wire)
        except Exception as exc:
            log(f"{pair}: fetch failed ({exc})")
            continue
        before = con.total_changes
        con.executemany("insert or ignore into ohlcv1m values (?,?,?,?,?,?,?)",
                        [(pair, b[0], b[1], b[2], b[3], b[4], b[5])
                         for b in bars])
        con.commit()
        new = con.total_changes - before
        total += new
        if not bars:
            continue
        lo, hi = bars[0][0], bars[-1][0]
        rec = doc["coins"].setdefault(pair, {"wire": wire})
        rec["first_bar"] = min(int(rec.get("first_bar") or lo), lo)
        rec["last_bar"] = max(int(rec.get("last_bar") or hi), hi)
        rec.setdefault("started_at", datetime.now(
            timezone.utc).isoformat(timespec="seconds"))
        rec["rows"] = int(con.execute(
            "select count(*) from ohlcv1m where pair=?", (pair,)).fetchone()[0])
        rec["last_write_at"] = datetime.now(
            timezone.utc).isoformat(timespec="seconds")
        rec["usable_from"] = datetime.fromtimestamp(
            rec["first_bar"], timezone.utc).isoformat(timespec="minutes")
        if verbose:
            log(f"{pair}: {len(bars)} bars fetched, {new} new, "
                f"{rec['rows']} stored, newest "
                f"{datetime.fromtimestamp(hi, timezone.utc):%Y-%m-%d %H:%M}")
    con.close()
    START_FILE.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    try:
        HB.parent.mkdir(parents=True, exist_ok=True)
        HB.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass
    return total


def _ticker():
    url = f"{TICKER}?pair=" + ",".join(COINS.values())
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout"})
    with urllib.request.urlopen(req, timeout=25) as r:
        doc = json.loads(r.read().decode())
    want = {"XBTUSD": "BTCUSD", "XXBTZUSD": "BTCUSD", "ETHUSD": "ETHUSD",
            "XETHZUSD": "ETHUSD", "ZECUSD": "ZECUSD", "XZECZUSD": "ZECUSD"}
    out = {}
    for k, v in (doc.get("result") or {}).items():
        pair = want.get(k)
        if not pair:
            continue
        bid = float(v["b"][0])
        ask = float(v["a"][0])
        out[pair] = (ask - bid) / ((ask + bid) / 2.0) * 100.0
    return out


def check():
    con = _connect()
    try:
        rt = _ticker()
    except Exception as exc:
        log(f"ticker failed ({exc})")
        rt = {}
    doc = _start_doc()
    print(f"{'coin':<8}{'rows':>7}{'first bar (UTC)':>19}{'newest (UTC)':>18}"
          f"{'median bar $':>14}{'cap @1%':>12}{'cap @5%':>12}{'rt %':>9}"
          f"  note")
    print("-" * 108)
    for pair in COINS:
        rows = con.execute("select ts, close, volume from ohlcv1m where pair=? "
                           "order by ts", (pair,)).fetchall()
        if not rows:
            print(f"{pair:<8}{0:>7}{'-':>19}{'-':>18}{'-':>14}{'-':>12}"
                  f"{'-':>12}{'-':>9}  NO BARS")
            continue
        d = [c * v for _t, c, v in rows if v and c]
        med = statistics.median(d) if d else 0.0
        first = datetime.fromtimestamp(rows[0][0], timezone.utc)
        last = datetime.fromtimestamp(rows[-1][0], timezone.utc)
        span_min = max(1, (rows[-1][0] - rows[0][0]) // 60 + 1)
        note = "ok"
        if len(rows) < span_min * 0.9:
            note = f"thin: {len(rows)} rows over {span_min} minutes"
        print(f"{pair:<8}{len(rows):>7}{first:%Y-%m-%d %H:%M}    {last:%m-%d %H:%M}"
              f"      {med:>14,.0f}{med * 0.01:>12,.0f}{med * 0.05:>12,.0f}"
              f"{rt.get(pair, float('nan')):>9.4f}  {note}")
    print()
    stored = doc.get("coins") or {}
    for pair in COINS:
        rec = stored.get(pair) or {}
        if rec:
            print(f"{pair}: collection started {rec.get('started_at')}, "
                  f"usable from {rec.get('usable_from')}, "
                  f"{rec.get('rows')} rows")
    con.close()


def _claim_pid():
    try:
        import os
        old = int(PIDFILE.read_text().strip())
        if old and old != os.getpid():
            # Liveness via tasklist, NOT os.kill(pid, 0): on Windows
            # os.kill(pid, 0) is not a probe (it can kill the process).
            out = os.popen(f'tasklist /FI "PID eq {old}" /NH').read().lower()
            if str(old) in out and "python" in out:
                log(f"another collector is running (pid {old}); this one exits")
                return False
    except Exception:
        pass
    PIDFILE.write_text(str(__import__("os").getpid()))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.check or a.status:
        check()
        return
    if a.once:
        n = once()
        log(f"one pass done, {n} new rows")
        return
    if a.loop:
        if not _claim_pid():
            return
        log("collector started: " + ", ".join(f"{k} ({v})"
                                              for k, v in COINS.items()))
        while True:
            try:
                once()
            except Exception as exc:
                log(f"pass failed ({exc})")
            time.sleep(60)


if __name__ == "__main__":
    main()
