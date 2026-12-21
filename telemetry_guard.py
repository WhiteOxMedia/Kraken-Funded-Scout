"""LIVE TELEMETRY GUARD (auto_adjust telemetry.jsonl).

The auto-adjust journal at artifacts/auto_adjust/telemetry.jsonl is runtime
state: the boundary hook appends events, and gate learning reads them. It is
append-only by contract and must never be replaced by git or a test.

This guard keeps a complete copy under backups/live_telemetry_guard/ (ignored
by git) and restores the live file whenever it is missing, shortened, or no
longer a prefix-compatible superset of the guarded copy. On normal operation
it only syncs new complete lines into the backup.

Run manually:
    python telemetry_guard.py          # ensure/sync/restore and print status
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIVE_TELEMETRY = ROOT / "artifacts" / "auto_adjust" / "telemetry.jsonl"
GUARD_DIR = ROOT / "backups" / "live_telemetry_guard"
GUARD_COPY = GUARD_DIR / "telemetry.jsonl"
LOG = logging.getLogger("telemetry_guard")


def in_test_context() -> bool:
    """True when this process looks like a test drive (not the live stack)."""
    if os.environ.get("KRAKEN_TELEMETRY_TEST") == "1":
        return True
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    for arg in sys.argv[:2]:
        name = Path(str(arg)).name.lower()
        if name.startswith("test_") and name.endswith(".py"):
            return True
        if name.startswith("pytest"):
            return True
    return False


def _same_path(a, b) -> bool:
    try:
        return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(
            os.path.abspath(str(b)))
    except Exception:
        return False


def is_live_path(path) -> bool:
    return _same_path(path, LIVE_TELEMETRY)


def _read_complete_lines(path: Path) -> bytes:
    """Return bytes through the last complete newline (never a torn tail)."""
    try:
        data = path.read_bytes()
    except OSError:
        return b""
    if data and not data.endswith(b"\n"):
        cut = data.rfind(b"\n")
        return data[:cut + 1] if cut >= 0 else b""
    return data


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def _sync_backup(live_data: bytes, backup_path: Path) -> None:
    existing = b""
    try:
        existing = backup_path.read_bytes()
    except OSError:
        pass
    if existing != live_data:
        _atomic_write(backup_path, live_data)
    manifest = {
        "source": "artifacts/auto_adjust/telemetry.jsonl",
        "rows": live_data.count(b"\n"),
        "bytes": len(live_data),
        "sha256": hashlib.sha256(live_data).hexdigest(),
        "synced_at": datetime.now().astimezone().isoformat(),
    }
    try:
        _atomic_write(
            backup_path.with_name(backup_path.name + ".manifest.json"),
            (json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    except OSError:
        pass


def ensure_live_telemetry(live_path=None, backup_path=None) -> dict:
    """Ensure live telemetry is present/complete; restore from guard if not.

    Returns {action, rows, live, backup}. When explicit paths are passed, the
    guard runs against those paths (used by the guard drive's sandbox).
    """
    lp = Path(live_path) if live_path is not None else LIVE_TELEMETRY
    bp = Path(backup_path) if backup_path is not None else (
        GUARD_COPY if is_live_path(lp)
        else lp.with_name(lp.name + ".guard-backup.jsonl"))
    live_exists = lp.exists()
    live_data = _read_complete_lines(lp)
    backup_data = _read_complete_lines(bp) if bp.exists() else b""

    if backup_data:
        if not live_exists or not live_data.startswith(backup_data):
            _atomic_write(lp, backup_data)
            LOG.warning(
                "telemetry guard: restored %s from backup "
                "(live=%s bytes, backup=%s bytes, %s rows)",
                lp, len(live_data), len(backup_data),
                backup_data.count(b"\n"))
            return {"action": "restored", "rows": backup_data.count(b"\n"),
                    "live": str(lp), "backup": str(bp)}
        if len(live_data) > len(backup_data):
            _sync_backup(live_data, bp)
            return {"action": "synced", "rows": live_data.count(b"\n"),
                    "live": str(lp), "backup": str(bp)}
        if len(live_data) < len(backup_data):
            _atomic_write(lp, backup_data)
            LOG.warning("telemetry guard: restored truncated live file %s", lp)
            return {"action": "restored", "rows": backup_data.count(b"\n"),
                    "live": str(lp), "backup": str(bp)}
        return {"action": "ok", "rows": live_data.count(b"\n"),
                "live": str(lp), "backup": str(bp)}

    if live_exists and live_data:
        _sync_backup(live_data, bp)
        return {"action": "initialized", "rows": live_data.count(b"\n"),
                "live": str(lp), "backup": str(bp)}
    return {"action": "empty", "rows": 0, "live": str(lp),
            "backup": str(bp)}


def ensure_if_live(path=None) -> dict | None:
    """Guard only when the path resolves to the live telemetry file."""
    if path is None or is_live_path(path):
        return ensure_live_telemetry()
    return None


def sync_live_after_write(live_path=None) -> dict | None:
    """Mirror a completed live append into the guarded backup."""
    lp = Path(live_path) if live_path is not None else LIVE_TELEMETRY
    if not is_live_path(lp):
        return None
    data = _read_complete_lines(lp)
    if data:
        _sync_backup(data, GUARD_COPY)
    return {"action": "synced", "rows": data.count(b"\n"),
            "live": str(lp), "backup": str(GUARD_COPY)}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    result = ensure_live_telemetry()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
