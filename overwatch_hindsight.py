"""ONE-LINE HINDSIGHT JOURNAL FOR OVERWATCH DECISIONS.

Every Overwatch change gets one JSON line here with its reason and the
live contest balance at the moment of the change. After a set time
(24 hours by default) a second line grades the change by what the number
did: right if the contest balance rose, wrong if it fell, flat if it did
not move. The journal only records and grades; it never changes a rule.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Env overrides keep the twin / paper runners inside their own folder;
# unset = the live files, unchanged.
LOG_PATH = Path(os.environ.get("SCOUT_HINDSIGHT_LOG")
                or (HERE / "overwatch_hindsight.jsonl"))
NUMBER_PATH = Path(os.environ.get("SCOUT_HINDSIGHT_NUMBER")
                   or os.environ.get("SCOUT_CONTEST_ACCOUNT_FILE")
                   or (HERE / "contest_account.json"))
STATE_PATH = Path(os.environ.get("SCOUT_HINDSIGHT_STATE")
                  or os.environ.get("SCOUT_OVERWATCH_STATE")
                  or (HERE / "overwatch_state.json"))
CURSOR_PATH = Path(os.environ.get("SCOUT_HINDSIGHT_CURSOR")
                   or (HERE / "overwatch_hindsight_cursor.json"))
GRADE_AFTER_HOURS = 24.0
NUMBER_NAME = "contest_balance_usd"


def _parse_dt(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _now_iso(now=None):
    dt = _parse_dt(now) if now is not None else datetime.now(timezone.utc)
    return dt.isoformat()


def _hs_path(env_name: str, default_name: str, explicit=None) -> Path:
    from live_state_guard import resolve_path
    return resolve_path(env_name, default_name, explicit=explicit)


def current_number(number_path=None):
    """Read the live contest balance (the number changes are judged on)."""
    try:
        target = (Path(number_path) if number_path else
                  _hs_path("SCOUT_HINDSIGHT_NUMBER",
                           "contest_account.json", NUMBER_PATH))
        doc = json.loads(target.read_text(encoding="utf-8"))
        value = doc.get("current_balance")
        return float(value) if value is not None else None
    except Exception:
        return None


def _read_rows(path):
    rows = []
    try:
        with Path(path).open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        pass
    return rows


@contextmanager
def _locked(log_path):
    lock = Path(str(log_path) + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = None
    deadline = time.time() + 3.0
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 30.0:
                    lock.unlink()
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                raise TimeoutError("hindsight log lock busy")
            time.sleep(0.05)
    try:
        yield
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                lock.unlink()
            except OSError:
                pass


def _append_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, default=str) + "\n")


def _fmt_change(ch):
    if not isinstance(ch, dict):
        return str(ch)[:100]
    field = ch.get("field") or "change"
    old = json.dumps(ch.get("from"), default=str)
    new = json.dumps(ch.get("to"), default=str)
    text = f"{field}: {old} -> {new}"
    return text if len(text) <= 140 else text[:137] + "..."


def _change_line(row):
    parts = [_fmt_change(ch) for ch in (row.get("changes") or [])]
    summary = "; ".join(parts)
    if len(summary) > 420:
        summary = summary[:417] + "..."
    number = row.get("number_before")
    money = (f" | contest balance ${number:.2f}"
             if isinstance(number, (int, float)) else "")
    reason = str(row.get("reason") or "")[:260]
    return (f"{row.get('at')} CHANGE {row.get('source')}: {reason}"
            + (f" [{summary}]" if summary else "") + money)


def _grade_line(row):
    verb = str(row.get("verdict") or "").upper()
    delta = float(row.get("delta_usd") or 0.0)
    hours = float(row.get("grade_after_hours") or GRADE_AFTER_HOURS)
    return (f"{row.get('at')} GRADE {row.get('source')}: {verb} — the number "
            f"moved ${delta:+.2f} in {hours:.0f}h "
            f"(before ${row.get('number_before'):.2f}, "
            f"after ${row.get('number_after'):.2f}) | {row.get('reason')}")


def record_change(*, source, reason, changes=None, at=None, number=None,
                  key=None, log_path=None, number_path=None,
                  grade_after_hours=None):
    """Write ONE change line with its reason and the balance before it."""
    path = (Path(log_path) if log_path else
            _hs_path("SCOUT_HINDSIGHT_LOG", "overwatch_hindsight.jsonl",
                     LOG_PATH))
    when = _parse_dt(at) if at is not None else datetime.now(timezone.utc)
    if when is None:
        when = datetime.now(timezone.utc)
    hours = float(GRADE_AFTER_HOURS if grade_after_hours is None
                  else grade_after_hours)
    if number is None:
        number = current_number(number_path)
    if key is None:
        key = uuid.uuid4().hex
    try:
        with _locked(path):
            existing = _read_rows(path)
            for row in existing:
                if (row.get("type") == "change"
                        and row.get("key") == str(key)):
                    return row.get("id")
            row_id = uuid.uuid4().hex[:12]
            row = {
                "type": "change",
                "id": row_id,
                "key": str(key),
                "at": when.isoformat(),
                "source": str(source or "overwatch"),
                "reason": str(reason or ""),
                "changes": list(changes or []),
                "number_name": NUMBER_NAME,
                "number_before": (round(float(number), 2)
                                  if number is not None else None),
                "grade_after_hours": hours,
            }
            row["line"] = _change_line(row)
            _append_rows(path, [row])
            return row_id
    except Exception:
        return None


def grade_due(*, now=None, log_path=None, number_path=None,
              grade_after_hours=None):
    """Grade due change lines from what the live contest balance did."""
    path = (Path(log_path) if log_path else
            _hs_path("SCOUT_HINDSIGHT_LOG", "overwatch_hindsight.jsonl",
                     LOG_PATH))
    now_dt = _parse_dt(now) if now is not None else datetime.now(timezone.utc)
    if now_dt is None:
        now_dt = datetime.now(timezone.utc)
    default_hours = float(GRADE_AFTER_HOURS if grade_after_hours is None
                          else grade_after_hours)
    graded = []
    try:
        with _locked(path):
            rows = _read_rows(path)
            graded_ids = {r.get("id") for r in rows
                          if r.get("type") == "grade"}
            pending = []
            for row in rows:
                if row.get("type") != "change":
                    continue
                if row.get("id") in graded_ids:
                    continue
                at_dt = _parse_dt(row.get("at"))
                if at_dt is None:
                    continue
                hours = float(row.get("grade_after_hours") or default_hours)
                age_h = (now_dt - at_dt).total_seconds() / 3600.0
                if age_h >= hours:
                    pending.append((row, at_dt, hours))
            if not pending:
                return []
            number_now = current_number(number_path)
            if number_now is None:
                return []
            after = round(float(number_now), 2)
            out = []
            for row, _at_dt, hours in pending:
                before = row.get("number_before")
                if before is None:
                    continue
                before = round(float(before), 2)
                delta = round(after - before, 2)
                if delta > 0:
                    verdict = "right"
                elif delta < 0:
                    verdict = "wrong"
                else:
                    verdict = "flat"
                rec = {
                    "type": "grade",
                    "id": row.get("id"),
                    "at": now_dt.isoformat(),
                    "change_at": row.get("at"),
                    "source": row.get("source"),
                    "reason": row.get("reason"),
                    "number_name": NUMBER_NAME,
                    "number_before": before,
                    "number_after": after,
                    "delta_usd": delta,
                    "grade_after_hours": hours,
                    "verdict": verdict,
                }
                rec["line"] = _grade_line(rec)
                out.append(rec)
            if out:
                _append_rows(path, out)
            graded = out
    except Exception:
        return []
    return graded


def _micro_changes(adj):
    try:
        new_conf = float(adj.get("confidence_bias_points") or 0.0)
        new_goal = float(adj.get("goal_bias_pct") or 0.0)
        new_size = float(adj.get("size_mult") or 1.0)
    except (TypeError, ValueError):
        return []
    prev_conf = round(new_conf - float(adj.get("confidence_delta") or 0.0), 3)
    prev_goal = round(new_goal - float(adj.get("goal_delta_pct") or 0.0), 4)
    prev_size = round(new_size - float(adj.get("size_delta") or 0.0), 4)
    return [
        {"field": "confidence_bias_points", "from": prev_conf,
         "to": round(new_conf, 3)},
        {"field": "goal_bias_pct", "from": prev_goal,
         "to": round(new_goal, 4)},
        {"field": "size_mult", "from": prev_size, "to": round(new_size, 4)},
    ]


def _write_cursor(path, iso):
    try:
        tmp = Path(str(path) + f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps({"micro_last_at": iso}, indent=1),
                       encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def sync_micro_adjustments(*, state_path=None, cursor_path=None,
                           log_path=None, number_path=None):
    """Record new micro-adjustments from overwatch_state.json, once each.

    On the first run the cursor is set to the newest existing adjustment,
    so older history already graded in overwatch_state.json is not
    re-recorded with a fresh balance.
    """
    state = (Path(state_path) if state_path else
             _hs_path("SCOUT_HINDSIGHT_STATE", "overwatch_state.json",
                      STATE_PATH))
    cursor = (Path(cursor_path) if cursor_path else
              _hs_path("SCOUT_HINDSIGHT_CURSOR",
                       "overwatch_hindsight_cursor.json", CURSOR_PATH))
    try:
        doc = json.loads(state.read_text(encoding="utf-8"))
        adjustments = doc.get("adjustments") or []
    except Exception:
        return []
    parsed = []
    for adj in adjustments:
        if not isinstance(adj, dict):
            continue
        dt = _parse_dt(adj.get("at"))
        if dt is not None:
            parsed.append((dt, adj))
    if not parsed:
        return []
    parsed.sort(key=lambda item: item[0])
    latest = parsed[-1][0]
    watermark = None
    try:
        cur = json.loads(cursor.read_text(encoding="utf-8"))
        watermark = _parse_dt(cur.get("micro_last_at"))
    except Exception:
        watermark = None
    if watermark is None:
        _write_cursor(cursor, latest.isoformat())
        return []
    recorded = []
    for dt, adj in parsed:
        if dt <= watermark:
            continue
        key = f"micro:{adj.get('at')}:{adj.get('close') or ''}"
        change_id = record_change(
            source="overwatch_micro_adjust",
            reason=adj.get("reason") or "micro adjustment",
            changes=_micro_changes(adj),
            at=dt,
            key=key,
            log_path=log_path,
            number_path=number_path,
        )
        if change_id is None:
            break
        recorded.append(change_id)
        watermark = dt
        _write_cursor(cursor, watermark.isoformat())
    return recorded


def main(argv=None):
    ap = argparse.ArgumentParser(description="Overwatch hindsight journal")
    ap.add_argument("--grade", action="store_true",
                    help="grade any changes older than 24 hours")
    ap.add_argument("--show", type=int, default=10,
                    help="show the last N lines")
    args = ap.parse_args(argv)
    if args.grade:
        for row in grade_due():
            print(row["line"])
    rows = _read_rows(LOG_PATH)
    for row in rows[-max(0, args.show):]:
        print(row.get("line") or json.dumps(row, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
