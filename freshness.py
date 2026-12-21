"""Shared freshness and provenance checks for console numbers (Dec 15).

One rule for every file-backed number:
  - every source file has a maximum age in FILE_LIMITS;
  - past that limit the number is STALE, shows its age, and is not used;
  - every plate says whether its numbers are REAL (read by a process that can
    change a bar or trade) or DISPLAY ONLY (nothing reads them back).

Consumers import this module instead of each plate inventing its own age text.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent

# One shared table. Keys are file names (or relative paths under the repo).
# A missing/unknown file uses DEFAULT_LIMIT_S.
FILE_LIMITS = {
    "contest_account.json": 12 * 3600,
    "contest_trades.jsonl": 12 * 3600,
    "edge_registry.json": 14 * 86400,          # matches edge_live.FIT_MAX_AGE_DAYS
    "edge_forward_report.json": 14 * 86400,
    "_tidebarweekly.json": 2 * 86400,          # daily pass; 2 days is the stale line
    "_tidebarweekly.txt": 2 * 86400,
    "_flipgrade.txt": 8 * 86400,
    "_flipgrade.json": 8 * 86400,
    "discipline_state.json": 12 * 3600,
    "profit_guard_state.json": 6 * 3600,
    "popup_suppressions.jsonl": 12 * 3600,
    "artifacts/auto_adjust/telemetry.jsonl": 12 * 3600,
    "signals.db": 12 * 3600,
    "take_payouts.json": 48 * 3600,
    "console_state.json": 30 * 86400,
    "console_prefs.json": 30 * 86400,
    "contest_selection.json": 30 * 86400,
    "contest_watch.json": 12 * 3600,
    "voice_log.jsonl": 12 * 3600,
    "popups.jsonl": 24 * 3600,
    "signal_snapshots.jsonl": 30 * 86400,
}
DEFAULT_LIMIT_S = 12 * 3600
# Flip-grade evidence is graded in weekly buckets; older than two weeks is not
# current evidence even if the file was rewritten today.
FLIPGRADE_EVIDENCE_LIMIT_S = 14 * 86400

BADGE_STYLES = {
    "real": "color:#4be38a;border:1px solid #4be38a;padding:0 5px;"
            "border-radius:4px;font-weight:700;",
    "display": "color:#9aa7b8;border:1px solid #667085;padding:0 5px;"
               "border-radius:4px;font-weight:700;",
    "stale": "color:#ff6b5e;border:1px solid #ff6b5e;padding:0 5px;"
             "border-radius:4px;font-weight:700;",
}


def fmt_age(seconds: float | None) -> str:
    """Compact human age: 45s, 58m, 2.3h, 25.7d."""
    if seconds is None:
        return "unknown"
    s = max(0.0, float(seconds))
    if s < 90:
        return f"{s:.0f}s"
    if s < 90 * 60:
        return f"{s / 60:.0f}m"
    if s < 48 * 3600:
        return f"{s / 3600:.1f}h"
    return f"{s / 86400:.1f}d"


def parse_ts(value) -> float | None:
    """Epoch seconds from an ISO string or datetime; None when unreadable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        return float(value)
    else:
        try:
            dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return dt.timestamp()


def limit_for(path=None, name: str | None = None) -> float:
    key = name
    if key is None and path is not None:
        p = Path(path)
        key = p.name
        try:
            rel = p.resolve().relative_to(BASE).as_posix()
            if rel in FILE_LIMITS:
                key = rel
        except (ValueError, OSError):
            pass
    return float(FILE_LIMITS.get(key, DEFAULT_LIMIT_S))


def check(path=None, *, limit_s: float | None = None, stamp=None,
          now: float | None = None, name: str | None = None,
          limit_name: str | None = None) -> dict:
    """Check one source file (or its payload timestamp) against its limit.

    `stamp` pins the data time (for example account updated_at). When it is
    absent the file mtime is the age. Missing/unreadable files are stale.
    `limit_name` lets a caller reuse another registered limit (for example a
    sidecar's payload age uses the sidecar's file limit).
    """
    p = Path(path) if path is not None else None
    if limit_s is None:
        limit_s = limit_for(p, name=limit_name or name)
    now = time.time() if now is None else float(now)
    ts = parse_ts(stamp)
    missing = False
    if ts is None and p is not None:
        try:
            ts = p.stat().st_mtime
        except OSError:
            missing = True
    age_s = None if ts is None else max(0.0, now - ts)
    stale = bool(missing or age_s is None or age_s > float(limit_s))
    out = {
        "stale": stale,
        "missing": missing,
        "age_s": age_s,
        "age_txt": fmt_age(age_s),
        "limit_s": float(limit_s),
        "limit_txt": fmt_age(limit_s),
        "path": str(p) if p is not None else "",
    }
    out["badge"] = stale_badge(out) if stale else ""
    out["note"] = (
        f"STALE — missing source" if missing else
        (f"STALE — {out['age_txt']} old (limit {out['limit_txt']})" if stale
         else f"fresh — {out['age_txt']} old (limit {out['limit_txt']})")
    )
    return out


def check_account(acct: dict | None = None, path=None,
                  now: float | None = None) -> dict:
    """Freshness of contest_account.json from the Scout's scan stamp.

    updated_at moves only when a trade or balance changes, so it cannot
    measure whether the Scout is alive: a quiet Scout looked stale and hid
    the console numbers. The Scout stamps last_scan_at (and the file mtime)
    on every scan, even with no trade. Use that scan heartbeat instead;
    updated_at is never a stale trigger here, so no closed trade never hides
    the numbers.
    """
    import json
    p = Path(path) if path is not None else BASE / "contest_account.json"
    stamp = None
    if isinstance(acct, dict):
        stamp = acct.get("last_scan_at")
    if stamp is None and acct is None and p.exists():
        try:
            stamp = (json.loads(p.read_text(encoding="utf-8")) or {}).get("last_scan_at")
        except (OSError, ValueError, TypeError):
            stamp = None
    return check(p, stamp=stamp, now=now)


def check_edge(registry_path=None, forward_path=None, now: float | None = None) -> dict:
    """Registry fit age and forward-report age from the same shared limits."""
    reg = check(registry_path or BASE / "edge_registry.json",
                limit_name="edge_registry.json", now=now)
    fwd = check(forward_path or BASE / "edge_forward_report.json",
                limit_name="edge_forward_report.json", now=now)
    return {"registry": reg, "forward": fwd,
            "stale": bool(reg["stale"] or fwd["stale"]),
            "badge": stale_badge(reg if reg["stale"] else fwd)
            if (reg["stale"] or fwd["stale"]) else ""}


def check_tidebar(data: dict | None = None, path=None,
                  now: float | None = None) -> dict:
    """Tide-bar sidecar freshness from generated_ts, falling back to mtime."""
    stamp = (data or {}).get("generated_ts") if isinstance(data, dict) else None
    return check(path or BASE / "_tidebarweekly.json",
                 limit_name="_tidebarweekly.json", stamp=stamp, now=now)


def grade_span_end(span: str) -> float | None:
    """End timestamp of the newest ISO week in '2026-W37..2026-W38'."""
    import re
    weeks = re.findall(r"(\d{4})-W(\d{2})", str(span or ""))
    if not weeks:
        return None
    year, week = weeks[-1]
    try:
        d = datetime.fromisocalendar(int(year), int(week), 7)
        return d.replace(hour=23, minute=59, second=59,
                         tzinfo=timezone.utc).timestamp()
    except (ValueError, TypeError):
        return None


def check_flipgrade(span: str = "", path=None,
                    now: float | None = None) -> dict:
    """Flip-grade freshness: the newest graded week must be recent evidence."""
    end_ts = grade_span_end(span)
    if end_ts is None:
        # no parseable span: fall back to the file mtime
        return check(path or BASE / "_flipgrade.txt",
                     limit_name="_flipgrade.txt", now=now)
    return check(path or BASE / "_flipgrade.txt",
                 limit_s=FLIPGRADE_EVIDENCE_LIMIT_S, stamp=end_ts, now=now)


def badge(kind: str) -> str:
    """Visible source-authority badge: REAL, DISPLAY ONLY, or STALE."""
    k = {"real": "REAL", "display": "DISPLAY ONLY", "stale": "STALE"}.get(
        str(kind).lower(), str(kind).upper())
    style = BADGE_STYLES.get(str(kind).lower(), BADGE_STYLES["display"])
    return f"<span style='{style}'>{k}</span>"


def provenance(kind: str = "display", detail: str = "") -> str:
    """Plate-level source line: REAL or DISPLAY ONLY plus a short reason."""
    if str(kind).lower() == "real":
        txt = "REAL — read by a process that can change a bar or trade"
    else:
        txt = "DISPLAY ONLY — no process reads this plate back"
    if detail:
        txt += f" ({detail})"
    return f"{badge(kind)} <span class='dim' style='font-size:11px;'>{txt}</span>"


def stale_badge(st: dict) -> str:
    age = st.get("age_txt") or "unknown"
    limit = st.get("limit_txt") or "?"
    if st.get("missing"):
        return f"{badge('stale')} <span style='color:#ff6b5e;'>missing source</span>"
    return (f"{badge('stale')} <span style='color:#ff6b5e;'>STALE — {age} old "
            f"(limit {limit}); not used</span>")


def stale_line(subject: str, st: dict) -> str:
    """One line for a stale plate/row."""
    return f"{stale_badge(st)} <span class='dim'>{subject} is historical, not current evidence.</span>"


def value_or_stale(value_html: str, st: dict) -> str:
    """Replace a number when its source is stale; never display it as current."""
    return stale_badge(st) if st.get("stale") else value_html


def legend_html() -> str:
    """Page-wide source key: REAL vs DISPLAY ONLY vs STALE."""
    return (
        "<div style='font-family:Share Tech Mono,monospace;font-size:11px;"
        "color:#d8ccb4;line-height:1.5;margin:2px 0 6px 0;'>SOURCE KEY: "
        + badge("real") + " read by a process that can change a bar or trade · "
        + badge("display") + " shown for context only; nothing reads it back · "
        + badge("stale") + " past its file age limit; age shown and number "
        "not used.</div>")
