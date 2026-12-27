"""Merge the three 2026-12-23 new-coins Trades backfill shards into live ohlcv_cache.db.

Reads shard lists from sandbox/new_coins_shards_2026_12_23/ and merges:
  * Rainforest DB: rainforest_shard.txt + 12 already-done pairs + DOLOUSD
  * Rocky DB:      rocky_shard.txt
  * Rambo DB:      rambo_shard.txt

Same 7-column INSERT OR IGNORE rule as merge_new_coins_trades.py. No schema change.
Run with --check first; --check makes no writes. Without --check it backs up the
live cache, merges, verifies, and writes logs/merge_shards_2026_12_23_result.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARD_DIR = HERE / "new_coins_shards_2026_12_23"
DEFAULT_LIVE = HERE.parent.parent / "kraken_scout" / "ohlcv_cache.db"
CHUNK = 2000
TAGS = {
    "rainforest": "new_coins_2026_12_22",
    "rocky": "new_coins_2026_12_23_rocky",
    "rambo": "new_coins_2026_12_23_rambo",
}
OLD_43 = {
    "BONKUSD", "PUMPUSD", "PENGUUSD", "ALGOUSD", "XPLUSD", "XRPUSD",
    "XLMUSD", "ADAUSD", "ENAUSD", "ARBUSD", "HBARUSD", "TRXUSD", "SUIUSD",
    "POLUSD", "GRASSUSD", "CRVUSD", "FARTCOINUSD", "SEIUSD", "OPUSD",
    "PYTHUSD", "NEARUSD", "JUPUSD", "MOODENGUSD", "ONDOUSD", "WLDUSD",
    "DOTUSD", "FILUSD", "WIFUSD", "LINKUSD", "ICPUSD", "TIAUSD", "SOLUSD",
    "RENDERUSD", "UNIUSD", "LDOUSD", "APTUSD", "HYPEUSD", "AVAXUSD",
    "LTCUSD", "ATOMUSD", "TRUMPUSD", "ETCUSD", "SUSD",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_list(name: str) -> list[str]:
    path = SHARD_DIR / f"{name}_shard.txt"
    pairs = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not pairs or len(pairs) != len(set(pairs)):
        raise RuntimeError(f"bad shard list: {path}")
    return pairs


def db_for(tag: str) -> Path:
    return HERE / f"sandbox_{tag}.db"


def lock_for(tag: str) -> Path:
    return HERE / "logs" / f"backfill_{tag}.lock"


def lock_owner_alive(tag: str) -> int | None:
    lock = lock_for(tag)
    if not lock.exists():
        return None
    try:
        pid = int(lock.read_text(encoding="utf-8").strip())
    except Exception:
        return 0
    if pid <= 0:
        return 0
    try:
        os.kill(pid, 0)
        return pid
    except OSError:
        return None


def cursor_pairs(db: Path) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        return [r[0] for r in con.execute("SELECT pair FROM cursor ORDER BY pair")]
    finally:
        con.close()


def check_source(name: str, required: list[str], check_lock: bool) -> dict:
    tag = TAGS[name]
    db = db_for(tag)
    if not db.exists():
        return {"name": name, "ready": False, "reason": f"output DB missing: {db}",
                "pairs": len(required), "done": 0, "missing": len(required)}
    if check_lock:
        pid = lock_owner_alive(tag)
        if pid is not None:
            return {"name": name, "ready": False,
                    "reason": f"lock held (pid {pid}); worker still running",
                    "pairs": len(required), "done": 0, "missing": 0}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        rows = {}
        for i in range(0, len(required), 500):
            chunk = required[i:i + 500]
            q = ",".join("?" for _ in chunk)
            for pair, done in con.execute(
                    f"SELECT pair, done FROM cursor WHERE pair IN ({q})", chunk):
                rows[pair] = int(done or 0)
    finally:
        con.close()
    missing = [p for p in required if p not in rows]
    done = sum(1 for p in required if rows.get(p) == 1)
    ready = not missing and done == len(required)
    reason = "ready" if ready else f"pairs done {done}/{len(required)}" + (
        f", missing {len(missing)}" if missing else "")
    return {"name": name, "ready": ready, "reason": reason, "pairs": len(required),
            "done": done, "missing": len(missing), "db": str(db)}


def plan_sources() -> tuple[list[dict], list[str]]:
    manifest = json.loads((SHARD_DIR / "manifest.json").read_text(encoding="utf-8"))
    done = list(manifest["excluded"]["done_pairs"])
    active = list(manifest["excluded"]["active_pair"])
    rf = read_list("rainforest")
    rocky = read_list("rocky")
    rambo = read_list("rambo")
    sets = [set(rf), set(rocky), set(rambo)]
    if (sets[0] & sets[1]) or (sets[0] & sets[2]) or (sets[1] & sets[2]):
        raise RuntimeError("shard lists overlap")
    if set(done) & (sets[0] | sets[1] | sets[2]) or set(active) & (sets[0] | sets[1] | sets[2]):
        raise RuntimeError("done or active pair is inside a shard list")
    rf_all = rf + sorted(set(done) | set(active))
    problems = []
    cursors = cursor_pairs(db_for(TAGS["rainforest"])) if db_for(TAGS["rainforest"]).exists() else []
    if cursors and set(cursors) != (sets[0] | sets[1] | sets[2] | set(done) | set(active)):
        problems.append("Rainforest cursor pair set does not match 538 split")
    if len(rf_all) + len(rocky) + len(rambo) != 538:
        problems.append(f"split covers {len(rf_all) + len(rocky) + len(rambo)} pairs, not 538")
    sources = [
        {"name": "rainforest", "pairs": rf_all, "check_lock": False},
        {"name": "rocky", "pairs": rocky, "check_lock": True},
        {"name": "rambo", "pairs": rambo, "check_lock": True},
    ]
    return sources, problems


def backup_live(live_db: Path, backup_dir: Path, stamp: str) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    dst = backup_dir / f"ohlcv_cache_before_shards_merge_{stamp}.db"
    src = sqlite3.connect(str(live_db), timeout=60)
    out = sqlite3.connect(str(dst))
    try:
        src.backup(out)
        chk = out.execute("PRAGMA integrity_check").fetchone()[0]
        n_bak = out.execute("SELECT COUNT(*) FROM ohlcv1m").fetchone()[0]
        n_live = src.execute("SELECT COUNT(*) FROM ohlcv1m").fetchone()[0]
    finally:
        out.close()
        src.close()
    if chk != "ok":
        raise RuntimeError(f"backup integrity check failed: {chk}")
    if n_bak < n_live:
        raise RuntimeError(f"backup has fewer rows ({n_bak}) than live ({n_live})")
    return dst


def snapshot_old(con: sqlite3.Connection) -> dict:
    snap = {}
    for p in sorted(OLD_43):
        r = con.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM ohlcv1m WHERE pair=?", (p,)).fetchone()
        snap[p] = [int(r[0] or 0), r[1], r[2]]
    return snap


def retry(con: sqlite3.Connection, fn, tries: int = 8):
    for attempt in range(tries):
        try:
            return fn()
        except sqlite3.OperationalError as exc:
            try:
                con.rollback()
            except Exception:
                pass
            msg = str(exc).lower()
            if attempt == tries - 1 or not ("locked" in msg or "busy" in msg):
                raise
            time.sleep(min(15.0, 1.5 * (attempt + 1)))
    return None


def merge_source(live_db: Path, src_db: Path, pairs: list[str]) -> tuple[int, dict]:
    src = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True, timeout=60)
    dst = sqlite3.connect(str(live_db), timeout=60)
    dst.execute("PRAGMA busy_timeout=60000")
    dst.execute("PRAGMA synchronous=NORMAL")
    per = {}
    total_added = 0
    try:
        for pair in pairs:
            added = 0
            seen = 0
            last_ts = None
            while True:
                if last_ts is None:
                    rows = src.execute(
                        "SELECT pair, ts, open, high, low, close, volume FROM ohlcv1m "
                        "WHERE pair=? ORDER BY ts LIMIT ?", (pair, CHUNK)).fetchall()
                else:
                    rows = src.execute(
                        "SELECT pair, ts, open, high, low, close, volume FROM ohlcv1m "
                        "WHERE pair=? AND ts>? ORDER BY ts LIMIT ?",
                        (pair, last_ts, CHUNK)).fetchall()
                if not rows:
                    break
                seen += len(rows)
                last_ts = rows[-1][1]

                def put(vals=rows):
                    before = dst.total_changes
                    dst.executemany(
                        "INSERT OR IGNORE INTO ohlcv1m "
                        "(pair, ts, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)",
                        vals)
                    dst.commit()
                    return dst.total_changes - before

                added += int(retry(dst, put) or 0)
            per[pair] = {"source_rows": seen, "rows_added": added}
            total_added += added
    finally:
        dst.close()
        src.close()
    return total_added, per


def verify(live_db: Path, sources: list[dict], old_snap: dict, per_source: dict) -> tuple[bool, list[str], dict]:
    problems = []
    post = {}
    con = sqlite3.connect(f"file:{live_db}?mode=ro", uri=True, timeout=60)
    try:
        chk = con.execute("PRAGMA integrity_check").fetchone()[0]
        if chk != "ok":
            problems.append(f"integrity_check: {chk}")
        for p, (n0, lo0, hi0) in old_snap.items():
            r = con.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM ohlcv1m WHERE pair=?", (p,)).fetchone()
            now = [int(r[0] or 0), r[1], r[2]]
            if now[0] < n0:
                problems.append(f"old pair lost rows: {p} {n0} -> {now[0]}")
            if lo0 is not None and now[1] != lo0:
                problems.append(f"old pair first bar moved: {p} {lo0} -> {now[1]}")
        for src in sources:
            per = per_source.get(src["name"], {})
            for p in src["pairs"]:
                r = con.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM ohlcv1m WHERE pair=?", (p,)).fetchone()
                post[p] = [int(r[0] or 0), r[1], r[2]]
                seen = int((per.get(p) or {}).get("source_rows", 0))
                if post[p][0] < seen:
                    problems.append(f"row count short for {p}: {post[p][0]} < source {seen}")
                bad = con.execute(
                    "SELECT COUNT(*) FROM ohlcv1m WHERE pair=? AND "
                    "(ts % 60 != 0 OR high < low OR low > open OR low > close "
                    "OR high < open OR high < close OR open <= 0)", (p,)).fetchone()[0]
                if bad:
                    problems.append(f"{bad} bad bars for {p}")
        return (not problems), problems, post
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-db", default=str(DEFAULT_LIVE))
    ap.add_argument("--backup-dir", default=None)
    ap.add_argument("--check", action="store_true", help="read-only readiness check")
    a = ap.parse_args()
    live_db = Path(a.live_db)
    backup_dir = Path(a.backup_dir) if a.backup_dir else live_db.parent / "backups"
    sources, plan_problems = plan_sources()
    checks = []
    for src in sources:
        checks.append(check_source(src["name"], src["pairs"], src["check_lock"]))
    result = {"check": a.check, "at": now_iso(), "live_db": str(live_db),
              "sources": checks, "plan_problems": plan_problems}
    if a.check:
        print(json.dumps(result, indent=1))
        return 0 if (not plan_problems and all(c["ready"] for c in checks)) else 1
    if plan_problems or not all(c["ready"] for c in checks):
        print(json.dumps(result, indent=1))
        print("NOT READY: no backup or merge was done.")
        return 1
    if not live_db.exists():
        print(f"live DB missing: {live_db}")
        return 1
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak = backup_live(live_db, backup_dir, stamp)
    con = sqlite3.connect(f"file:{live_db}?mode=ro", uri=True, timeout=30)
    try:
        old_snap = snapshot_old(con)
    finally:
        con.close()
    total_added = 0
    per_source = {}
    for src in sources:
        added, per = merge_source(live_db, db_for(TAGS[src["name"]]), src["pairs"])
        per_source[src["name"]] = per
        total_added += added
    ok, problems, post = verify(live_db, sources, old_snap, per_source)
    result.update({
        "finished": now_iso(), "backup": str(bak), "status": "PASS" if ok else "FAIL",
        "rows_added": total_added, "problems": problems,
        "per_source": {k: {"pairs": len(v), "rows_added": sum(x["rows_added"] for x in v.values())}
                       for k, v in per_source.items()},
        "post_pairs": len(post),
    })
    out_dir = HERE / "logs"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "merge_shards_2026_12_23_result.json").write_text(
        json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
