"""Append-only JSONL log of guard/gate refusals.

One line per blocked buy, sell or exit. The line is written where the
guard/gate refuses the action, so the record cannot drift from the
decision. This module only records: it never judges, sizes, blocks or
allows anything. Write errors are swallowed so a guard path can never
break because the log is unavailable.

File location: the sandbox state folder (SCOUT_SANDBOX_DIR, then
SCOUT_SANDBOX, then scout_paths.sandbox_dir()), unless
SCOUT_GUARD_REFUSAL_LOG names an explicit file.

Rotation: daily at midnight UTC, keeping the 14 newest backups, named
guard_refusals.jsonl.YYYY-MM-DD (the same shape as the scanner log's
midnight rotation with backupCount=14).

Fields per line:
  time_utc  UTC ISO-8601 time, e.g. 2027-01-01T15:04:05Z
  coin      coin symbol (BTC) or pair reduced to its coin (BTC/USD -> BTC)
  action    buy, sell or exit
  guard     guard or gate name
  reason    plain-words reason
  values    dict of the values that made the decision
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

LOG_NAME = "guard_refusals.jsonl"
BACKUP_COUNT = 14
_TAIL_READ_BYTES = 8192


def _sandbox_dir() -> Path:
    env = (os.environ.get("SCOUT_SANDBOX_DIR")
           or os.environ.get("SCOUT_SANDBOX"))
    if env:
        return Path(env)
    try:
        import scout_paths
        return Path(scout_paths.sandbox_dir())
    except Exception:
        return Path(__file__).resolve().parent / "sandbox"


def log_path() -> Path:
    """The refusal log file. Tests and operators can override the path."""
    env = os.environ.get("SCOUT_GUARD_REFUSAL_LOG")
    if env:
        return Path(env)
    return _sandbox_dir() / LOG_NAME


def _as_utc(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _current_record_day(path: Path) -> str | None:
    """UTC day of the newest record in the log, or the file mtime day."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            fh.seek(max(0, size - _TAIL_READ_BYTES))
            tail = fh.read().decode("utf-8", "ignore")
        for line in reversed(tail.splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                day = str(rec.get("time_utc") or "")[:10]
                if len(day) == 10 and day[4] == "-" and day[7] == "-":
                    return day
            except Exception:
                continue
    except Exception:
        pass
    try:
        return datetime.fromtimestamp(path.stat().st_mtime,
                                      tz=timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return None


def _prune_backups(path: Path) -> None:
    prefix = path.name + "."
    backups = []
    try:
        for p in path.parent.glob(path.name + ".*"):
            suffix = p.name[len(prefix):]
            if len(suffix) == 10 and suffix[4] == "-" and suffix[7] == "-":
                backups.append(p)
    except Exception:
        return
    backups.sort(key=lambda p: p.name)
    for old in backups[:-BACKUP_COUNT]:
        try:
            old.unlink()
        except Exception:
            pass


def _rotate_if_needed(path: Path, now_utc: datetime) -> None:
    """Move yesterday's file aside once, keeping 14 daily backups."""
    try:
        if not path.exists() or path.stat().st_size <= 0:
            return
    except Exception:
        return
    today = now_utc.strftime("%Y-%m-%d")
    prev = _current_record_day(path)
    if not prev or prev >= today:
        return
    backup = path.with_name(f"{path.name}.{prev}")
    try:
        os.replace(path, backup)
    except Exception as exc:
        logger.debug("refusal log rotation failed: %s", exc)
        return
    _prune_backups(path)


def _norm_coin(coin) -> str:
    text = str(coin or "?").strip().upper()
    if "/" in text:
        text = text.split("/", 1)[0]
    return text or "?"


def _norm_action(action) -> str:
    text = str(action or "?").strip().lower()
    return text or "?"


def log_refusal(coin, action, guard, reason, values=None, *,
                now: datetime | None = None,
                path: Path | str | None = None) -> dict | None:
    """Append one refusal line. Returns the record, or None if not written.

    Never raises and never changes a decision.
    """
    try:
        now_utc = _as_utc(now)
        target = Path(path) if path is not None else log_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        _rotate_if_needed(target, now_utc)
        vals = dict(values) if isinstance(values, dict) else {}
        rec = {
            "time_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "coin": _norm_coin(coin),
            "action": _norm_action(action),
            "guard": str(guard or "?"),
            "reason": str(reason or "no reason recorded"),
            "values": vals,
        }
        line = json.dumps(rec, ensure_ascii=False, default=str,
                          separators=(",", ":"))
        fd = os.open(str(target), os.O_APPEND | os.O_CREAT | os.O_WRONLY,
                     0o644)
        try:
            os.write(fd, (line + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        return rec
    except Exception as exc:
        try:
            logger.debug("guard refusal log write skipped: %s", exc)
        except Exception:
            pass
        return None


def log_if_blocked(blocked, *, coin, action, guard, reason, values=None,
                   now: datetime | None = None,
                   path: Path | str | None = None) -> dict | None:
    """Write one line only when `blocked` is true; write nothing otherwise."""
    if not blocked:
        return None
    return log_refusal(coin, action, guard, reason, values,
                       now=now, path=path)
