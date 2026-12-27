"""Backfill 1-minute bars for the 41 contest coins not in the whole-year tape.

Window: 2026-08-13 00:00 UTC -> now (last closed minute at run end).
Contest work only. Writes ONLY new files in this folder (never touches
race_bars_back.npz, race_bars.npz, sandbox.db or kraken_scout/ohlcv_cache.db):
  sandbox_contest_1m_backfill_2026_12_25.db  work bars, 10 columns
  contest_bars_2026_08_13_now.npz            dense 1m tape
  contest_tape_2026_08_13_now.json           meta + per-coin coverage and gaps
  contest_gap_2026_08_13_report.json         full per-coin gap report
  logs/backfill_contest_1m_2026_12_25.log

Source: https://api.kraken.com/0/public/Trades. One request per page of 1000
prints. Per-coin time segments are fetched in parallel by worker threads; a
single writer thread stores minute bars. Dense minute grid, missing quiet
minutes carry the prior close with volume 0 and OK=False. OK=True marks a bar
built from real Kraken prints. DOGE/USD is stored as XDGUSD (Kraken wire name).
"""
from __future__ import annotations

import argparse
import json
import queue
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOGDIR = ROOT / "logs"
LOGDIR.mkdir(exist_ok=True)
LOG = LOGDIR / "backfill_contest_1m_2026_12_25.log"
DB = ROOT / "sandbox_contest_1m_backfill_2026_12_25.db"
TAPE = ROOT / "contest_bars_2026_08_13_now.npz"
META = ROOT / "contest_tape_2026_08_13_now.json"
REPORT = ROOT / "contest_gap_2026_08_13_report.json"
OLD_TAPE = ROOT / "race_bars_back.npz"

API = "https://api.kraken.com/0/public/Trades"
START = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp())
RATE_S = 0.05
WORKERS = 24

# 41 contest coins outside the 13-coin whole-year tape; stored pair -> wire pair
COINS = [
    ("LINKUSD", "LINKUSD"), ("BCHUSD", "BCHUSD"), ("XDGUSD", "XDGUSD"),
    ("ARBUSD", "ARBUSD"), ("AAVEUSD", "AAVEUSD"), ("BNBUSD", "BNBUSD"),
    ("CRVUSD", "CRVUSD"), ("DOTUSD", "DOTUSD"), ("FILUSD", "FILUSD"),
    ("GRASSUSD", "GRASSUSD"), ("HBARUSD", "HBARUSD"), ("INJUSD", "INJUSD"),
    ("KAITOUSD", "KAITOUSD"), ("LDOUSD", "LDOUSD"), ("LTCUSD", "LTCUSD"),
    ("MOODENGUSD", "MOODENGUSD"), ("PNUTUSD", "PNUTUSD"), ("SUSD", "SUSD"),
    ("TRUMPUSD", "TRUMPUSD"), ("WLDUSD", "WLDUSD"), ("ALGOUSD", "ALGOUSD"),
    ("APTUSD", "APTUSD"), ("ATOMUSD", "ATOMUSD"), ("ETCUSD", "ETCUSD"),
    ("JTOUSD", "JTOUSD"), ("JUPUSD", "JUPUSD"), ("ONDOUSD", "ONDOUSD"),
    ("OPUSD", "OPUSD"), ("POLUSD", "POLUSD"), ("POPCATUSD", "POPCATUSD"),
    ("RENDERUSD", "RENDERUSD"), ("STXUSD", "STXUSD"), ("TIAUSD", "TIAUSD"),
    ("WIFUSD", "WIFUSD"), ("AIXBTUSD", "AIXBTUSD"), ("ASTERUSD", "ASTERUSD"),
    ("FARTCOINUSD", "FARTCOINUSD"), ("PENGUUSD", "PENGUUSD"),
    ("PUMPUSD", "PUMPUSD"), ("VIRTUALUSD", "VIRTUALUSD"), ("XPLUSD", "XPLUSD"),
]

# segments per coin (4 default; more for the heavier old coins)
SEGMENTS = {
    "LINKUSD": 8, "BCHUSD": 6, "XDGUSD": 6, "ARBUSD": 6, "AAVEUSD": 4,
    "BNBUSD": 4, "CRVUSD": 4, "DOTUSD": 6, "FILUSD": 4, "HBARUSD": 6,
    "LTCUSD": 8, "ALGOUSD": 4, "APTUSD": 4, "ATOMUSD": 4, "JUPUSD": 4,
    "ONDOUSD": 4, "POLUSD": 4, "RENDERUSD": 4, "TIAUSD": 4, "WIFUSD": 4,
    "FARTCOINUSD": 4, "PENGUUSD": 4, "PUMPUSD": 4, "XPLUSD": 4,
}

# Recoverable symbol-mapping fix (2026-12-25): Kraken's AssetPairs maps the
# stored name ETCUSD to canonical public key XETCZUSD (altname ETCUSD).
# Requesting the canonical key avoids relying on the API resolving an altname;
# rows are still stored under the contest's canonical stored name ETCUSD.
# SUSD is S/USD (wsname S/USD), not a stablecoin pair; it maps to wire SUSD.
WIRE_OVERRIDES = {
    "ETCUSD": "XETCZUSD",
}


def resolved_wire(pair, wire):
    """Stored contest pair -> Kraken public API wire/key name."""
    if wire in WIRE_OVERRIDES:
        return WIRE_OVERRIDES[wire]
    return WIRE_OVERRIDES.get(pair, wire)


SCHEMA = """
CREATE TABLE IF NOT EXISTS ohlcv1m (
    pair TEXT NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    trade_count INTEGER NOT NULL,
    buy_volume REAL NOT NULL,
    sell_volume REAL NOT NULL,
    PRIMARY KEY (pair, ts)
);
CREATE TABLE IF NOT EXISTS cursor (
    pair TEXT PRIMARY KEY,
    calls INTEGER NOT NULL DEFAULT 0,
    bars INTEGER NOT NULL DEFAULT 0,
    updated TEXT
);
CREATE TABLE IF NOT EXISTS reject (
    pair TEXT, reason TEXT, detail TEXT, at TEXT
);
"""

UPSERT = (
    "INSERT INTO ohlcv1m(pair,ts,open,high,low,close,volume,trade_count,"
    "buy_volume,sell_volume) VALUES (?,?,?,?,?,?,?,?,?,?) "
    "ON CONFLICT(pair,ts) DO UPDATE SET "
    "high=max(high,excluded.high), low=min(low,excluded.low), "
    "close=excluded.close, volume=volume+excluded.volume, "
    "trade_count=trade_count+excluded.trade_count, "
    "buy_volume=buy_volume+excluded.buy_volume, "
    "sell_volume=sell_volume+excluded.sell_volume"
)


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime(
        "%Y-%m-%d %H:%M")


def iso_s(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(
        timespec="seconds")


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def get_json(url, tries=8):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "scout-sandbox/gap-1m"})
            with urllib.request.urlopen(req, timeout=30) as r:
                doc = json.loads(r.read().decode("utf-8"))
            if doc.get("error"):
                raise RuntimeError(str(doc["error"]))
            return doc, None
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(min(30.0, 2.0 * (attempt + 1)))
    return None, str(last)


def aggregate(trades, seg_start_ns, seg_end_ns, last_id):
    """Page trades -> minute buckets. Returns (buckets, new_last_id, passed_end)."""
    buckets = {}
    max_id = last_id
    passed_end = False
    for t in trades:
        try:
            px = float(t[0]); vol = float(t[1]); ts = float(t[2])
            side = str(t[3]); tid = int(t[6])
        except (TypeError, ValueError, IndexError):
            continue
        if px <= 0 or vol < 0 or ts <= 0:
            continue
        tns = int(round(ts * 1e9))
        if tns >= seg_end_ns:
            passed_end = True
            continue
        if tns < seg_start_ns:
            continue
        if last_id is not None and tid <= last_id:
            continue
        if max_id is None or tid > max_id:
            max_id = tid
        minute = int(ts // 60) * 60
        b = buckets.get(minute)
        if b is None:
            buckets[minute] = [px, px, px, px, vol, 1,
                               vol if side == "b" else 0.0,
                               vol if side == "s" else 0.0]
        else:
            if px > b[1]:
                b[1] = px
            if px < b[2]:
                b[2] = px
            b[3] = px
            b[4] += vol
            b[5] += 1
            if side == "b":
                b[6] += vol
            elif side == "s":
                b[7] += vol
    return buckets, max_id, passed_end


def fetch_segment(job, outq, stats, stop):
    pair, wire, seg_start_ns, seg_end_ns, seg_id = job
    cur = seg_start_ns
    last_id = None
    calls = 0
    while cur < seg_end_ns and not stop.is_set():
        url = f"{API}?pair={wire}&since={cur}&count=1000"
        doc, err = get_json(url)
        if doc is None:
            outq.put(("fail", pair, seg_id, f"{url}: {err}"))
            return
        calls += 1
        res = doc.get("result") or {}
        key = next((k for k in res if k != "last"), None)
        trades = (res.get(key) if key else None) or []
        stats["calls"] += 1
        if not trades:
            nxt = int(res.get("last") or cur)
            if nxt <= cur:
                nxt = cur + 3600 * 1_000_000_000
            cur = min(nxt, seg_end_ns)
            time.sleep(RATE_S)
            continue
        stats["trades"] += len(trades)
        buckets, last_id, passed_end = aggregate(
            trades, seg_start_ns, seg_end_ns, last_id)
        rows = []
        for ts, b in buckets.items():
            if min(b[0], b[1], b[2], b[3]) <= 0 or b[1] < b[2]:
                stats["bad"] += 1
                continue
            rows.append((pair, ts, b[0], b[1], b[2], b[3], b[4], b[5],
                         b[6], b[7]))
        if rows:
            stats["bars"] += len(rows)
            outq.put(("bars", pair, rows))
        if passed_end:
            break
        nxt = int(res.get("last") or 0)
        if nxt <= cur:
            nxt = int(round(float(trades[-1][2]) * 1e9)) + 1
        cur = nxt
        time.sleep(RATE_S)
    outq.put(("segdone", pair, seg_id, calls))


def writer_loop(db_path, q, stats):
    con = sqlite3.connect(db_path, timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    pending = 0
    while True:
        item = q.get()
        if item is None:
            break
        kind = item[0]
        if kind == "bars":
            _, pair, rows = item
            con.executemany(UPSERT, rows)
            pending += len(rows)
            if pending >= 2000:
                con.commit()
                pending = 0
        elif kind == "fail":
            stats["fails"] += 1
            log(f"FAIL {item[1]} seg {item[2]}: {item[3]}")
    con.commit()
    con.close()


def worker_loop(jobs, outq, stats, stop):
    while not stop.is_set():
        try:
            job = jobs.get_nowait()
        except queue.Empty:
            return
        try:
            fetch_segment(job, outq, stats, stop)
        except Exception as exc:  # noqa: BLE001
            outq.put(("fail", job[0], job[4], repr(exc)))


def run_fetch(db_path, jobs, workers, rate_global):
    global RATE_S
    RATE_S = rate_global
    con = sqlite3.connect(db_path, timeout=60)
    con.executescript(SCHEMA)
    con.commit()
    con.close()
    q = queue.Queue()
    stats = {"calls": 0, "trades": 0, "bars": 0, "bad": 0, "fails": 0}
    stop = threading.Event()
    wt = threading.Thread(target=writer_loop, args=(db_path, q, stats),
                          daemon=True)
    wt.start()
    jobq = queue.Queue()
    for job in jobs:
        jobq.put(job)
    threads = [threading.Thread(target=worker_loop,
                                args=(jobq, q, stats, stop), daemon=True)
               for _ in range(min(workers, len(jobs)))]
    t0 = time.time()
    for t in threads:
        t.start()
    last_log = 0.0
    while any(t.is_alive() for t in threads):
        time.sleep(0.5)
        now = time.time()
        if now - last_log >= 20:
            last_log = now
            rate = stats["calls"] / max(1e-9, now - t0)
            log(f"calls={stats['calls']} trades={stats['trades']} "
                f"bars={stats['bars']} rate={rate:.1f}/s elapsed={now-t0:.0f}s")
    for t in threads:
        t.join()
    q.put(None)
    wt.join()
    return stats, time.time() - t0


def make_jobs(end_ns, seg_mult=1):
    jobs = []
    for pair, wire in COINS:
        wire = resolved_wire(pair, wire)
        nseg = SEGMENTS.get(pair, 4) * seg_mult
        span = end_ns - START * 1_000_000_000
        base = START * 1_000_000_000
        for k in range(nseg):
            a = base + (span * k) // nseg
            b = base + (span * (k + 1)) // nseg
            # minute-aligned boundaries so no minute is split across segments
            a = (a // 60_000_000_000) * 60_000_000_000
            b = (b // 60_000_000_000) * 60_000_000_000
            if k == 0:
                a = base
            if k == nseg - 1:
                b = end_ns
            if b > a:
                jobs.append((pair, wire, a, b, k))
    return jobs


def gap_stretches(ok):
    """Return list of (start_index, end_index_exclusive) for False runs."""
    import numpy as np
    miss = ~ok
    if not miss.any():
        return []
    d = np.diff(np.concatenate(([0], miss.astype(np.int8), [0])))
    starts = np.where(d == 1)[0]
    ends = np.where(d == -1)[0]
    return list(zip(starts.tolist(), ends.tolist()))


def build_tape(db_path, end_ns):
    import numpy as np
    end_s = end_ns // 1_000_000_000
    T = (end_s - START) // 60
    out = {}
    coverage = {}
    gaps_full = {}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    for pair, _ in COINS:
        rows = con.execute(
            "SELECT ts, open, high, low, close, volume, trade_count, "
            "buy_volume, sell_volume FROM ohlcv1m WHERE pair=? AND ts>=? "
            "AND ts<? ORDER BY ts", (pair, START, end_s)).fetchall()
        a = np.array(rows, dtype=np.float64)
        idx = ((a[:, 0].astype(np.int64) - START) // 60).astype(np.int64)
        keep = (idx >= 0) & (idx < T)
        a, idx = a[keep], idx[keep]
        o = np.full(T, np.nan); h = np.full(T, np.nan)
        l = np.full(T, np.nan); c = np.full(T, np.nan)
        v = np.zeros(T); n = np.zeros(T); bv = np.zeros(T); sv = np.zeros(T)
        o[idx] = a[:, 1]; h[idx] = a[:, 2]; l[idx] = a[:, 3]
        c[idx] = a[:, 4]; v[idx] = a[:, 5]; n[idx] = a[:, 6]
        bv[idx] = a[:, 7]; sv[idx] = a[:, 8]
        valid = ~np.isnan(c)
        if not valid.any():
            raise RuntimeError(f"{pair}: no bars in new window")
        last = np.where(valid, np.arange(T), 0)
        np.maximum.accumulate(last, out=last)
        first_valid = int(np.argmax(valid))
        for arr in (o, h, l, c):
            filled = arr[last].copy()
            if first_valid > 0:
                filled[:first_valid] = arr[first_valid]
            arr[:] = filled
        c[valid] = a[:, 4]
        out[f"{pair}_O"] = o.astype(np.float32)
        out[f"{pair}_H"] = h.astype(np.float32)
        out[f"{pair}_L"] = l.astype(np.float32)
        out[f"{pair}_C"] = c.astype(np.float32)
        out[f"{pair}_V"] = v.astype(np.float32)
        out[f"{pair}_N"] = n.astype(np.float32)
        out[f"{pair}_BV"] = bv.astype(np.float32)
        out[f"{pair}_SV"] = sv.astype(np.float32)
        out[f"{pair}_OK"] = valid
        gaps = gap_stretches(valid)
        gap_list = [
            dict(start_utc=iso_s(START + s * 60),
                 end_utc=iso_s(START + (e - 1) * 60),
                 minutes=int(e - s)) for s, e in gaps]
        # hours with zero real bars (clock-aligned 60-minute blocks)
        zero_hours = []
        for hi in range(0, T, 60):
            if not valid[hi:hi + 60].any():
                h0 = START + hi * 60
                h1 = START + (min(hi + 60, T) - 1) * 60
                zero_hours.append(dict(start_utc=iso_s(h0), end_utc=iso_s(h1))) 
        longest = max(gap_list, key=lambda g: g["minutes"]) if gap_list else None
        big = [g for g in gap_list if g["minutes"] >= 60]
        five = [g for g in gap_list if g["minutes"] >= 5]
        first_i = int(np.argmax(valid))
        last_i = int(T - 1 - np.argmax(valid[::-1]))
        coverage[pair] = dict(
            first_utc=iso_s(START + first_i * 60),
            last_utc=iso_s(START + last_i * 60),
            first_ts=START + first_i * 60,
            last_ts=START + last_i * 60,
            bars=int(valid.sum()),
            expected_minutes=int(T),
            missing_minutes=int(T - int(valid.sum())),
            gap_count=len(gap_list),
            gaps_ge_5m=len(five),
            gaps_ge_60m=len(big),
            longest_gap=longest,
            zero_bar_hours=len(zero_hours),
            zero_bar_hour_list=zero_hours,
            gaps_ge_60m_list=big,
            dense_zero_missing_minutes=True,
        )
        gaps_full[pair] = dict(
            gaps_ge_5m=five,
            zero_bar_hours=zero_hours,
        )
    overlap = None
    con.close()
    np.savez(TAPE, **out)
    meta = dict(
        file=TAPE.name,
        source="Kraken public Trades (https://api.kraken.com/0/public/Trades)",
        method="1m bars rebuilt from prints; missing minutes flat-filled with prior close, volume 0",
        t0=START,
        t0_iso=iso_s(START),
        end=end_s,
        end_iso=iso_s(end_s),
        last_bar_utc=iso_s(end_s - 60),
        minutes=int(T),
        coins=[p for p, _ in COINS],
        coin_count=len(COINS),
        gaps_file=REPORT.name,
        work_db=DB.name,
        gap_after_old_tape="2026-09-20 23:59 UTC (day 262)",
        overlap_day_check=overlap,
        coverage=coverage,
    )
    META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    report = dict(
        window_start_utc=iso_s(START),
        window_end_exclusive_utc=iso_s(end_s),
        last_bar_utc=iso_s(end_s - 60),
        source=meta["source"],
        files=dict(tape=TAPE.name, work_db=DB.name, meta=META.name,
                   gaps=REPORT.name),
        per_coin=coverage,
        gaps=gaps_full,
        overlap_day_check=overlap,
    )
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=WORKERS)
    ap.add_argument("--rate", type=float, default=RATE_S)
    ap.add_argument("--reset", action="store_true",
                    help="delete the new work DB before starting")
    a = ap.parse_args()
    if a.reset and DB.exists():
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(DB) + suffix)
            if p.exists():
                p.unlink()
    if not DB.exists():
        con = sqlite3.connect(DB, timeout=60)
        con.executescript(SCHEMA)
        con.commit()
        con.close()
    log(f"start: {len(COINS)} contest coins, source=Trades, start={iso(START)}")
    main_end_ns = (int(time.time()) // 60) * 60 * 1_000_000_000
    log(f"main window end (exclusive) = {iso(main_end_ns // 1_000_000_000)}")
    stats, dt = run_fetch(DB, make_jobs(main_end_ns), a.workers, a.rate)
    log(f"main fetch done: calls={stats['calls']} trades={stats['trades']} "
        f"bars_written={stats['bars']} fails={stats['fails']} in {dt:.0f}s")
    # tail pass: cover minutes that closed while the main fetch ran
    tail_end_ns = (int(time.time()) // 60) * 60 * 1_000_000_000
    if tail_end_ns > main_end_ns:
        log(f"tail pass: {iso(main_end_ns // 1_000_000_000)} -> "
            f"{iso(tail_end_ns // 1_000_000_000)}")
        j2 = []
        for pair, wire in COINS:
            j2.append((pair, wire, main_end_ns, tail_end_ns, 0))
        stats2, dt2 = run_fetch(DB, j2, min(6, a.workers), a.rate)
        log(f"tail pass done: calls={stats2['calls']} trades={stats2['trades']} "
            f"bars_written={stats2['bars']} fails={stats2['fails']} in {dt2:.0f}s")
        if stats2["fails"]:
            log("tail pass had failures; keeping main end (tail can be re-run)")
        else:
            main_end_ns = tail_end_ns
    end_ns = main_end_ns
    log(f"building dense tape to {iso(end_ns // 1_000_000_000)} ...")
    meta = build_tape(DB, end_ns)
    log(f"wrote {TAPE.name} ({TAPE.stat().st_size/1e6:.1f} MB), "
        f"{meta['minutes']} minutes, {len(COINS)} coins")
    for pair in [p for p, _ in COINS]:
        c = meta["coverage"][pair]
        log(f"{pair:<8} bars={c['bars']:>7} first={c['first_utc'][:16]} "
            f"last={c['last_utc'][:16]} gaps={c['gap_count']} "
            f"zero_hours={c['zero_bar_hours']}")
    log("done")


if __name__ == "__main__":
    main()
