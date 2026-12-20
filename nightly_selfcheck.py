"""nightly_selfcheck.py — one small PASS or FAIL file once a day (Dec 14; current stack Dec 15).

Checks the pieces that are live now:
  1. every enabled job in ops/scout_jobs.json has a fresh heartbeat;
  2. each enabled job's error log is empty, or a line in ops/err_notes.txt explains it;
  3. the data stores open and pass a quick check;
  4. the Overwatch controller state says it is alive;
  5. free disk space on the Scout drive;
  6. the 1-minute collector's gap for the last day, per coin.

Books A-H are live again after the 2026-12-17 merge restore; the enabled-job heartbeat check above covers their runner and heartbeats.

The result goes to logs/nightly_selfcheck.txt. The first line is PASS or FAIL.
A FAIL sends one "Scout Down" line. A PASS after a FAIL sends one "Scout Back"
line. Other days send nothing. The push helper is disabled while pushes are off.

Usage:
    python nightly_selfcheck.py
    python nightly_selfcheck.py --no-push
    python nightly_selfcheck.py --min-free-gb 5 --max-gap-min 15
"""
import argparse
import json
import re
import shutil
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "logs" / "nightly_selfcheck.txt"
ERR_NOTES = ROOT / "ops" / "err_notes.txt"
CONFIG = ROOT / "ops" / "scout_jobs.json"
CONTROLLER = Path(r"C:\Users\birds\Workspace\scout_sandbox") / "overwatch_state.json"


def _age_min(path: Path) -> float:
    try:
        return (time.time() - path.stat().st_mtime) / 60.0
    except OSError:
        return 1e9


def load_jobs() -> dict:
    """The enabled jobs from the one shared job table."""
    doc = json.loads(CONFIG.read_text(encoding="utf-8"))
    return {name: job for name, job in (doc.get("jobs") or {}).items()
            if job.get("enabled", True)}


def db_open(path: Path):
    try:
        con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=15)
        row = con.execute("PRAGMA quick_check(1)").fetchone()
        con.close()
        if not row or str(row[0]).lower() != "ok":
            return False, str(row[0] if row else "no answer")
        return True, "ok"
    except Exception as exc:
        return False, str(exc)


def err_explained(tail: str) -> str | None:
    """The reason from ops/err_notes.txt, or None."""
    try:
        lines = ERR_NOTES.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        needle, reason = line.split("|", 1)
        if needle.strip() and needle.strip() in tail:
            return reason.strip()
    return None


def stderr_problem_lines(text: str) -> list[str]:
    """Real error lines from a job's stderr; normal INFO/DEBUG lines ignored."""
    out = []
    for raw in str(text or "").replace("\x00", "").splitlines():
        line = raw.strip()
        if not line:
            continue
        # Only hard failures count: WARNING lines (advisories, held-back pushes,
        # timing notices) are normal scanner log content, not nightly failures.
        is_problem = bool(re.search(
            r"(^|\s)\[?(ERROR|CRITICAL)\]?[:\s]|"
            r"Traceback \(most recent call last\)|"
            r"^\s*(?:[A-Za-z_][\w.]*(?:Error|Exception))\s*:",
            line))
        if not is_problem:
            continue
        out.append(raw)
    return out


def read_err_tail(path: Path, max_bytes: int = 40000) -> str:
    """Last bytes of a stderr log, starting on a complete line boundary."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                data = fh.read()
                nl = data.find(b"\n")
                if nl >= 0:
                    data = data[nl + 1:]
            else:
                data = fh.read()
        return data.decode("utf-8", errors="replace")
    except OSError:
        return ""


def collector_gap(db: Path, coins: list, max_gap: int, min_cov: float):
    """Per coin: (name, coverage, largest gap in minutes, ok)."""
    end = int(time.time() // 60 * 60)
    start = end - 86400
    out = []
    try:
        con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=15)
    except Exception:
        return [(c, 0.0, 99999, False) for c in coins]
    try:
        for pair in coins:
            first = con.execute("select min(ts) from ohlcv1m where pair=?",
                                (pair,)).fetchone()[0]
            if first is None:
                out.append((pair, 0.0, 99999, False))
                continue
            lo = max(start, int(first))
            rows = [r[0] for r in con.execute(
                "select ts from ohlcv1m where pair=? and ts>=? and ts<=? order by ts",
                (pair, lo, end))]
            expected = int((end - lo) // 60) + 1
            if not rows:
                out.append((pair, 0.0, 99999, False))
                continue
            gaps = [int((rows[i] - rows[i - 1]) // 60) - 1
                    for i in range(1, len(rows))]
            lead = int((rows[0] - lo) // 60)
            trail = int((end - rows[-1]) // 60)
            biggest = max([lead, trail] + gaps)
            cov = len(rows) / expected if expected else 0.0
            out.append((pair, cov, biggest,
                        cov >= min_cov and biggest <= max_gap))
    finally:
        con.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--min-free-gb", type=float, default=5.0)
    ap.add_argument("--max-gap-min", type=int, default=15)
    ap.add_argument("--min-coverage", type=float, default=0.95)
    a = ap.parse_args()

    prev = ""
    try:
        prev = OUT.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        pass

    failures = []
    lines = []

    # 1. Enabled jobs: heartbeat.
    try:
        jobs = load_jobs()
    except Exception as exc:
        jobs = {}
        failures.append(f"job table unreadable: {exc}")
        lines.append(f"jobs: FAIL job table unreadable: {exc}")
    bad = []
    for name, job in jobs.items():
        cwd = Path(job["cwd"])
        hb = cwd / job["heartbeat"]
        age = _age_min(hb)
        limit = float(job.get("stuck_s", 120)) / 60.0
        if age > limit:
            bad.append(f"{name} heartbeat {age:.0f}m old")
    if bad:
        failures.extend(bad)
        lines.append("jobs: FAIL " + "; ".join(bad))
    elif jobs:
        lines.append(f"jobs: ok ({len(jobs)} enabled, heartbeats fresh)")
    else:
        lines.append("jobs: FAIL no enabled jobs")

    # 2. Enabled jobs: error logs. Normal INFO/DEBUG stderr lines are not errors.
    bad = []
    info_only = []
    for name, job in jobs.items():
        cwd = Path(job["cwd"])
        err = cwd / (job.get("err") or str(job["log"]).replace(".log", ".err"))
        try:
            size = err.stat().st_size
        except OSError:
            size = 0
        if not size or _age_min(err) > 1440:
            continue
        tail = read_err_tail(err)
        problems = stderr_problem_lines(tail)
        if not problems:
            info_only.append(f"{name} {err.name}")
            continue
        problem_tail = "\n".join(problems)
        why = err_explained(problem_tail) or err_explained(tail)
        if why:
            lines.append(f"errors: ok ({name} explained: {why})")
        else:
            bad.append(f"{name} {err.name} {size} bytes ({len(problems)} error lines)")
    if bad:
        failures.extend(bad)
        lines.append("errors: FAIL " + "; ".join(bad))
    elif info_only:
        lines.append("errors: ok (normal INFO/DEBUG stderr ignored: "
                     + ", ".join(info_only) + ")")
    elif not any(line.startswith("errors:") for line in lines):
        lines.append("errors: ok (enabled job logs empty)")

    # 3. Data stores.
    dbs = [ROOT / "ohlcv_cache.db", ROOT / "signals.db", ROOT / "scout_local.db"]
    bad = []
    for db in dbs:
        ok, why = db_open(db)
        if not ok:
            bad.append(f"{db.name}: {why}")
    if bad:
        failures.extend(bad)
        lines.append("databases: FAIL " + "; ".join(bad))
    else:
        lines.append(f"databases: ok ({len(dbs)} opened, quick check ok)")

    # 4. Controller state.
    try:
        st = json.loads(CONTROLLER.read_text(encoding="utf-8"))
        if not st.get("alive") or not st.get("pid"):
            raise ValueError("state does not say alive")
        lines.append(f"controller: ok (pid {st.get('pid')}, cycle {st.get('cycle')})")
    except Exception as exc:
        failures.append(f"controller state: {exc}")
        lines.append(f"controller: FAIL {exc}")

    # 5. Free disk.
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    if free_gb < a.min_free_gb:
        failures.append(f"disk {free_gb:.1f} GB free")
        lines.append(f"disk: FAIL {free_gb:.1f} GB free, under {a.min_free_gb:.0f} GB")
    else:
        lines.append(f"disk: ok ({free_gb:.1f} GB free)")

    # 6. Collector gap for the last day.
    try:
        import collect_1m as c1
        import collect_new_coins as cnc
        pairs = list(c1.DEFAULT_PAIRS)
        try:
            doc = json.loads((ROOT / "pairs40.json").read_text(encoding="utf-8"))
            if isinstance(doc, list) and len(doc) >= 30:
                pairs = [str(p) for p in doc]
        except (OSError, ValueError):
            pass
        pairs = list(dict.fromkeys(pairs + list(cnc.COINS)))
        gaps = collector_gap(ROOT / "ohlcv_cache.db", pairs,
                             a.max_gap_min, a.min_coverage)
        bad = [g for g in gaps if not g[3]]
        detail = "; ".join(f"{p} {c*100:.1f}% gap {m}m" for p, c, m, _ in gaps)
        if bad:
            failures.extend(f"collector {p} {c*100:.1f}% gap {m}m"
                            for p, c, m, _ in bad)
            lines.append("collector: FAIL " + detail)
        else:
            lines.append("collector: ok " + detail)
    except Exception as exc:
        failures.append(f"collector check: {exc}")
        lines.append(f"collector: FAIL {exc}")

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    head = ("FAIL " if failures else "PASS ") + stamp
    text = head + "\n" + "\n".join(lines) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(OUT)
    print(text, end="")

    if not a.no_push:
        try:
            from watchdog_jobs import push
            if failures:
                push("Scout self-check FAIL: " + "; ".join(failures)[:300],
                     "Scout Down")
            elif prev.startswith("FAIL"):
                push("Scout Back: self-check", "Scout Back")
        except Exception as exc:
            print(f"push skipped: {exc}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
