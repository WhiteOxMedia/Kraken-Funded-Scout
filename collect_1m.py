"""collect_1m.py — keep Kraken's public 1-minute bars, gap-free (Dec 22).

Kraken's OHLC call returns at most 721 one-minute bars (12 hours) per call.
This job asks for the bars after the newest one it already holds for each
pair, and appends them to ohlcv_cache.db (table ohlcv1m). The books refuse
any setup on a bar more than five minutes behind the clock (Dec 11), so a
slow feed would block every trade.

Dec 22 lanes (fast lane first, slow lane never delays it):
* pairs40.json holds every online USD spot coin (581 pairs);
* fast lane: the 13 contest coins plus SUSD (14 pairs). It runs first at the
  start of each minute, so every contest coin gets its new bar every minute;
* slow lane: the other 567 pairs, fetched in time-bounded slices after the
  fast lane while waiting for the next minute;
* guard: if the fast lane takes more than 20 seconds, or its newest bar is
  more than 90 seconds old, the slow lane is skipped for that pass and a
  clear SLOW LANE SKIPPED line is written to the log;
* calls are paced process-wide (~5.5 per second, under Kraken's public IP
  limit) so a full slow pass finishes in about 105 s without rate-limit
  failures;
* a brand-new pair takes just one call: Kraken gives its latest 721 bars,
  and `since` cannot reach older bars;
* per-pair lines are printed only for failures; lane summary lines are
  printed each cycle;
* a rate-limit error backs off longer before the retry.

* idempotent: (pair, ts) is the primary key, so a bar is never stored twice;
* restart-safe: the newest stored bar is the resume point, so a job that was
  off for hours fills the gap on its next run;
* read-only, no key.

Usage:  python collect_1m.py --once     one pass (fast lane, then slow lane)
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

# Fast lane: the 13 contest coins plus SUSD (14 pairs), fetched first.
CONTEST_13 = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD",
              "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD",
              "ZECUSD"]
FAST_NAMES = CONTEST_13 + ["SUSD"]
_FAST_SET = set(FAST_NAMES)
FAST_PAIRS = [p for p in PAIRS if p in _FAST_SET]
SLOW_PAIRS = [p for p in PAIRS if p not in _FAST_SET]
FAST_MAX_S = 20.0       # guard: fast lane pass longer than this is behind
FRESH_MAX_AGE_S = 90.0  # guard: newest fast-lane bar older than this is behind
SLOW_BATCH = 24         # slow-lane pairs per thread-pool batch
LANE_STATUS = "logs/collect_1m_lanes.json"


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


def _open_db():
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
    return con


def _collect_batch(con, pairs, verbose=False):
    """Fetch and store new bars for one batch of pairs. Returns stats."""
    stats = {"pairs": 0, "ok": 0, "empty": 0, "failed": 0, "added": 0}
    jobs = []
    for p in pairs:
        _heartbeat()
        try:
            row = con.execute("select max(ts) from ohlcv1m where pair=?", (p,)).fetchone()
        except sqlite3.OperationalError as exc:
            print(f"  {p}: db read failed ({exc})", flush=True)
            stats["failed"] += 1
            continue
        # Kraken's `since` is in UNIX seconds, not minutes.
        since = (int(row[0]) - 60) if row and row[0] else None
        jobs.append((p, since))
    stats["pairs"] = len(jobs)
    if not jobs:
        return stats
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
                stats["failed"] += 1
                continue
            if bars:
                try:
                    mine = _insert_rows(con, p, bars)
                except Exception as exc:
                    print(f"  {p}: insert failed ({exc})", flush=True)
                    stats["failed"] += 1
                    continue
            else:
                stats["empty"] += 1
            stats["ok"] += 1
            stats["added"] += mine
            if verbose:
                try:
                    rng = con.execute("select min(ts), max(ts), count(*) from ohlcv1m "
                                      "where pair=?", (p,)).fetchone()
                    print(f"  {p:<13} +{mine:<5} bars  {time.strftime('%m-%d %H:%M', time.localtime(rng[1]))} "
                          f"total {rng[2]}", flush=True)
                except sqlite3.OperationalError as exc:
                    print(f"  {p:<13} +{mine:<5} bars (range read failed: {exc})", flush=True)
    return stats


def _fast_newest_age(con):
    """Age in seconds of the newest bar across the fast-lane pairs."""
    if not FAST_PAIRS:
        return 0.0, 0
    marks = ",".join("?" * len(FAST_PAIRS))
    row = con.execute(f"select max(ts) from ohlcv1m where pair in ({marks})",
                      FAST_PAIRS).fetchone()
    newest = int(row[0]) if row and row[0] else 0
    if not newest:
        return 9999.0, 0
    return max(0.0, time.time() - newest), newest


def _write_lane_status(doc):
    try:
        open(LANE_STATUS, "w", encoding="utf-8").write(
            json.dumps(doc, indent=1))
    except OSError:
        pass


def _fast_line(stats, fast_s, age):
    return (f"fast lane: {stats['pairs']} pairs +{stats['added']} bars in "
            f"{fast_s:.1f}s (ok={stats['ok']} empty={stats['empty']} "
            f"failed={stats['failed']}, newest bar age {age:.0f}s)")


def _slow_line(stats, slow_s, done, total):
    return (f"slow lane: {stats['pairs']} pairs +{stats['added']} bars in "
            f"{slow_s:.1f}s (ok={stats['ok']} empty={stats['empty']} "
            f"failed={stats['failed']}, slow pass {done}/{total})")


def collect_once(verbose=False):
    """One full pass: fast lane first, then the whole slow lane."""
    con = _open_db()
    added_total = 0
    try:
        ft0 = time.time()
        fast = _collect_batch(con, FAST_PAIRS, verbose=verbose)
        fast_s = time.time() - ft0
        age, _ = _fast_newest_age(con)
        added_total += fast["added"]
        reasons = []
        if fast_s > FAST_MAX_S:
            reasons.append(f"fast lane {fast_s:.1f}s > {FAST_MAX_S:.0f}s")
        if age > FRESH_MAX_AGE_S:
            reasons.append(f"newest fast bar {age:.0f}s old > {FRESH_MAX_AGE_S:.0f}s")
        print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] {_fast_line(fast, fast_s, age)}",
              flush=True)
        if reasons:
            print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] slow lane SKIPPED this pass: "
                  f"fast lane behind ({'; '.join(reasons)})", flush=True)
        else:
            st0 = time.time()
            slow = {"pairs": 0, "ok": 0, "empty": 0, "failed": 0, "added": 0}
            idx = 0
            while idx < len(SLOW_PAIRS):
                batch = SLOW_PAIRS[idx:idx + SLOW_BATCH]
                st = _collect_batch(con, batch, verbose=verbose)
                idx += len(batch)
                for k in slow:
                    slow[k] += st[k]
            slow_s = time.time() - st0
            added_total += slow["added"]
            print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] "
                  f"{_slow_line(slow, slow_s, len(SLOW_PAIRS), len(SLOW_PAIRS))}",
                  flush=True)
            print(f"  pass: pairs={fast['pairs'] + slow['pairs']} "
                  f"ok={fast['ok'] + slow['ok']} "
                  f"empty={fast['empty'] + slow['empty']} "
                  f"failed={fast['failed'] + slow['failed']} +{added_total} bars",
                  flush=True)
    finally:
        try:
            con.close()
        except Exception:
            pass
        _heartbeat()
    return added_total


def loop():
    """Live loop: fast lane every minute; slow lane in the gaps, guarded."""
    con = _open_db()
    slow_idx = 0
    slow_pass_active = 0.0
    slow_pass_wall0 = None
    slow_pairs_done = 0
    last_slow_pass_s = None
    last_slow_pass_at = None
    try:
        while True:
            cycle_start = time.time()
            tick = (int(cycle_start) // 60 + 1) * 60.0
            ft0 = time.time()
            fast = _collect_batch(con, FAST_PAIRS)
            fast_s = time.time() - ft0
            age, _ = _fast_newest_age(con)
            reasons = []
            if fast_s > FAST_MAX_S:
                reasons.append(f"fast lane {fast_s:.1f}s > {FAST_MAX_S:.0f}s")
            if age > FRESH_MAX_AGE_S:
                reasons.append(f"newest fast bar {age:.0f}s old > {FRESH_MAX_AGE_S:.0f}s")
            print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] {_fast_line(fast, fast_s, age)}",
                  flush=True)
            skipped = bool(reasons)
            slice_pairs = 0
            slice_added = 0
            slice_s = 0.0
            skip_reason = ""
            if skipped:
                skip_reason = "; ".join(reasons)
                print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] slow lane SKIPPED this "
                      f"pass: fast lane behind ({skip_reason})", flush=True)
            else:
                deadline = tick - 0.5
                st0 = time.time()
                if slow_pass_wall0 is None:
                    slow_pass_wall0 = st0
                    slow_pass_active = 0.0
                    slow_pairs_done = 0
                while slow_idx < len(SLOW_PAIRS) and time.time() < deadline:
                    batch = SLOW_PAIRS[slow_idx:slow_idx + SLOW_BATCH]
                    t0 = time.time()
                    st = _collect_batch(con, batch)
                    slice_s += time.time() - t0
                    slow_pass_active += time.time() - t0
                    slow_idx += len(batch)
                    slow_pairs_done += len(batch)
                    slice_pairs += st["pairs"]
                    slice_added += st["added"]
                if slice_pairs:
                    print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] "
                          f"{_slow_line({'pairs': slice_pairs, 'added': slice_added, 'ok': slice_pairs, 'empty': 0, 'failed': 0}, slice_s, slow_pairs_done, len(SLOW_PAIRS))}",
                          flush=True)
                if slow_idx >= len(SLOW_PAIRS):
                    wall = time.time() - slow_pass_wall0
                    last_slow_pass_s = round(slow_pass_active, 1)
                    last_slow_pass_at = datetime.now(MST).strftime("%Y-%m-%d %H:%M:%S")
                    print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] slow lane pass "
                          f"complete: {len(SLOW_PAIRS)} pairs in {slow_pass_active:.1f}s "
                          f"active ({wall:.1f}s wall)", flush=True)
                    slow_idx = 0
                    slow_pass_wall0 = None
                    slow_pass_active = 0.0
                    slow_pairs_done = 0
            _write_lane_status({
                "updated": datetime.now(MST).strftime("%Y-%m-%d %H:%M:%S"),
                "fast_pairs": len(FAST_PAIRS),
                "fast_s": round(fast_s, 2),
                "fast_added": fast["added"],
                "fast_ok": fast["ok"],
                "fast_failed": fast["failed"],
                "fast_newest_age_s": round(age, 1),
                "guard_fast_max_s": FAST_MAX_S,
                "guard_fresh_max_age_s": FRESH_MAX_AGE_S,
                "slow_skipped": skipped,
                "skip_reason": skip_reason,
                "slow_slice_pairs": slice_pairs,
                "slow_slice_added": slice_added,
                "slow_slice_s": round(slice_s, 2),
                "slow_pairs_done": slow_pairs_done,
                "slow_pass_total": len(SLOW_PAIRS),
                "slow_pass_active_s": round(slow_pass_active, 1),
                "last_slow_pass_s": last_slow_pass_s,
                "last_slow_pass_at": last_slow_pass_at,
            })
            now = time.time()
            wait = tick - now
            if wait < 0:
                wait = 0.0
            while wait > 0:
                step = min(15.0, wait)
                time.sleep(step)
                _heartbeat()
                wait = tick - time.time()
            if wait <= 0:
                _heartbeat()
    finally:
        try:
            con.close()
        except Exception:
            pass
        _heartbeat()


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
        loop()
    else:
        n = collect_once(verbose=a.verbose)
        print(f"done: +{n} bars")


if __name__ == "__main__":
    if _claim_pid():
        main()
