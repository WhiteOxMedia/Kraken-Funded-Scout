"""collect_1m.py — keep Kraken's public 1-minute bars, gap-free (Dec 11).

Kraken's OHLC call returns at most 721 one-minute bars (12 hours) per call.
This job asks for the bars after the newest one it already holds for each
pair, and appends them to ohlcv_cache.db (table ohlcv1m). It runs in a loop:
the books refuse any setup on a bar more than five minutes behind the clock
(Dec 11), so a slow feed would block every trade.

Dec 19 fix (one slow coin must not hold the rest):
* the resume point was in minutes, but Kraken's `since` is in seconds, so
  every pair refetched all 721 bars and paged 8 times per pass (~4.5 min);
  `since` is now in seconds and the page loop stops after the new bars;
* pairs are fetched in a small thread pool. A slow coin delays only itself;
  bars are still inserted in this process on one SQLite connection;
* the loop rests 60 s, not 120 s, and beats while it rests.

Dec 22 change (all USD pairs, not 40):
* pairs40.json now holds every online USD spot coin (581 pairs, up from 43);
* calls are paced process-wide (~5.5 per second, under Kraken's public IP
  limit) so a full pass over all pairs finishes in about 105 s without
  rate-limit failures; a short rest follows each pass, so every coin gets
  its new bars about every 2 minutes and gaps are filled by the resume point;
* a brand-new pair takes just one call: Kraken gives its latest 721 bars,
  and `since` cannot reach older bars;
* per-pair lines are printed only for failures; a one-line pass summary is
  printed each cycle;
* a rate-limit error backs off longer before the retry.

* idempotent: (pair, ts) is the primary key, so a bar is never stored twice;
* restart-safe: the newest stored bar is the resume point, so a job that was
  off for hours fills the gap on its next run;
* read-only, no key.

Usage:  python collect_1m.py --once     one pass
        python collect_1m.py --loop     every minute (the live job)
"""
import argparse
import json
import sqlite3
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
DEFAULT_PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
                 "XPLUSD", "GRASSUSD", "NEARUSD"]


def _pairs():
    """The full live pair list when the study has written it (Dec 22)."""
    try:
        doc = json.loads(open("pairs40.json", encoding="utf-8").read())
        if isinstance(doc, list) and len(doc) >= 30:
            return [str(p) for p in doc]
    except Exception:
        pass
    return DEFAULT_PAIRS


PAIRS = _pairs()
BASE = "https://api.kraken.com/0/public/OHLC"
DB = "ohlcv_cache.db"
WORKERS = 6          # parallel fetches; one slow coin delays only itself
FETCH_TIMEOUT = 15   # seconds per HTTP call
LOOP_SLEEP_S = 30    # rest between passes (was 60)
RATE_MIN_S = 0.18    # min seconds between call starts (~5.5 calls/s)
_PACE_LOCK = threading.Lock()
_NEXT_CALL = 0.0


def _pace():
    """Reserve the next call slot so calls stay under Kraken's IP limit."""
    global _NEXT_CALL
    with _PACE_LOCK:
        now = time.time()
        slot = max(now, _NEXT_CALL)
        _NEXT_CALL = slot + RATE_MIN_S
    delay = slot - now
    if delay > 0:
        time.sleep(delay)


def fetch(pair, since=None, timeout=FETCH_TIMEOUT):
    _pace()
    url = f"{BASE}?pair={pair}&interval=1"
    if since:
        url += f"&since={int(since)}"
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout/1m"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        doc = json.loads(r.read().decode())
    if doc.get("error"):
        raise RuntimeError(doc["error"])
    res = doc["result"]
    key = next(k for k in res if k != "last")
    rows = []
    for x in res[key]:
        ts = int(x[0])
        if ts <= 0:
            continue  # placeholder bar for a pair with no trades yet
        rows.append((ts, float(x[1]), float(x[2]), float(x[3]), float(x[4]),
                     float(x[6]) if len(x) > 6 else 0.0))
    return rows


def _fetch_retry(pair, since=None, tries=3):
    """Retry a transient Kraken/network failure before skipping the pair."""
    last = None
    for attempt in range(tries):
        try:
            return fetch(pair, since)
        except Exception as exc:
            last = exc
            msg = str(exc).lower()
            if attempt + 1 < tries:
                wait = 2.0 * (attempt + 1)
                if "rate limit" in msg or "429" in msg or "throttl" in msg:
                    wait += 5.0 * (attempt + 1)
                time.sleep(wait)
    raise last


def _fetch_pair(pair, since):
    """Fetch all new bars for one pair (seconds resume point). No DB work."""
    if since is None:
        # Brand-new pair: Kraken returns its latest 721 bars in one call.
        return [b for b in _fetch_retry(pair, None)]
    out = []
    for _page in range(8):
        bars = _fetch_retry(pair, since)
        new = [b for b in bars if b[0] >= since]
        if not new:
            break
        out.extend(new)
        since = max(b[0] for b in new) + 60
        if len(bars) < 700:
            break
        time.sleep(0.6)
    return out


def _insert_rows(con, pair, rows):
    """Insert one batch, retrying a transient SQLite lock/busy error."""
    vals = [(pair, b[0], b[1], b[2], b[3], b[4], b[5]) for b in rows]
    for attempt in range(4):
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
            if attempt == 3 or not ("locked" in msg or "busy" in msg):
                raise
            time.sleep(1.0 * (attempt + 1))
    return 0


def _heartbeat():
    try:
        open("logs/collect_1m.hb", "w").write(str(time.time()))
    except OSError:
        pass


def collect_once(verbose=False):
    con = sqlite3.connect(DB, timeout=30)
    try:
        con.execute("PRAGMA busy_timeout=30000")
        con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
                    "open real, high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        con.commit()
    except Exception:
        con.close()
        raise
    added_total = 0
    ok = failed = empty = 0
    try:
        jobs = []
        for p in PAIRS:
            _heartbeat()
            try:
                row = con.execute("select max(ts) from ohlcv1m where pair=?", (p,)).fetchone()
            except sqlite3.OperationalError as exc:
                print(f"  {p}: db read failed ({exc})", flush=True)
                failed += 1
                continue
            # Kraken's `since` is in UNIX seconds, not minutes.
            since = (int(row[0]) - 60) if row and row[0] else None
            jobs.append((p, since))

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futs = {pool.submit(_fetch_pair, p, since): p for p, since in jobs}
            for fut in as_completed(futs):
                p = futs[fut]
                _heartbeat()
                mine = 0
                try:
                    bars = fut.result()
                except Exception as exc:
                    print(f"  {p}: fetch failed ({exc})", flush=True)
                    failed += 1
                    continue
                if bars:
                    try:
                        mine = _insert_rows(con, p, bars)
                    except Exception as exc:
                        print(f"  {p}: insert failed ({exc})", flush=True)
                        failed += 1
                        continue
                else:
                    empty += 1
                ok += 1
                added_total += mine
                if verbose:
                    try:
                        rng = con.execute("select min(ts), max(ts), count(*) from ohlcv1m "
                                          "where pair=?", (p,)).fetchone()
                        print(f"  {p:<13} +{mine:<5} bars  {time.strftime('%m-%d %H:%M', time.localtime(rng[1]))} "
                              f"total {rng[2]}", flush=True)
                    except sqlite3.OperationalError as exc:
                        print(f"  {p:<13} +{mine:<5} bars (range read failed: {exc})", flush=True)
        print(f"  pass: pairs={len(jobs)} ok={ok} empty={empty} failed={failed} +{added_total} bars", flush=True)
    finally:
        try:
            con.close()
        except Exception:
            pass
        _heartbeat()
    return added_total


# ── SINGLE INSTANCE (Dec 11) ─────────────────────────────────────────
# Two collectors write the same rows and fight over the database. The
# watchdog and a hand start could both launch one; the second must exit.
PIDFILE = "collect_1m.pid"


def _claim_pid() -> bool:
    import os
    try:
        old = int(open(PIDFILE).read().strip())
        if old and old != os.getpid():
            out = os.popen(f'tasklist /FI "PID eq {old}" /NH').read().lower()
            # Only a live PYTHON on that pid is a collector; a recycled pid on
            # another program must not block this collector forever.
            if str(old) in out and "python" in out:
                print(f"A collector is already running (pid {old})")
                return False
    except Exception:
        pass
    try:
        open(PIDFILE, "w").write(str(os.getpid()))
    except OSError:
        pass
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    if a.loop:
        while True:
            started = time.time()
            try:
                n = collect_once(verbose=a.verbose)
                print(f"[{datetime.now(MST):%Y-%m-%d %H:%M}] +{n} bars in "
                      f"{time.time() - started:.1f}s", flush=True)
            except Exception as exc:
                print(f"[{datetime.now(MST):%Y-%m-%d %H:%M}] collector error: {exc}",
                      flush=True)
                _heartbeat()
            # Beat while waiting, in 15 s slices. A three-minute heartbeat rule
            # must not see a healthy collector that is only resting as stuck.
            slices = max(1, LOOP_SLEEP_S // 15)
            for _ in range(slices):
                time.sleep(LOOP_SLEEP_S / slices)
                _heartbeat()
    else:
        n = collect_once(verbose=a.verbose)
        print(f"done: +{n} bars")


if __name__ == "__main__":
    if _claim_pid():
        main()
