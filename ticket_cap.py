"""Read-only real spot wallet snapshot and the contest ticket cap.

The console writes real_wallet_snapshot.json from the read-only Kraken spot
panel.  Missing/stale snapshots raise a loud alert but never cap a contest
ticket.  Contest tickets are capped only by the contest balance and the tier
slot (apply_ticket_cap).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SNAPSHOT_FILE = ROOT / "real_wallet_snapshot.json"
DEFAULT_MAX_AGE_S = 24 * 3600.0


def snapshot_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    explicit = os.environ.get("SCOUT_REAL_WALLET_FILE")
    return Path(explicit) if explicit else SNAPSHOT_FILE


def write_real_wallet_snapshot(total, cash=0.0, holdings=None, source="console",
                               path=None, now=None) -> dict:
    """Persist the latest real spot wallet total atomically."""
    p = snapshot_path(path)
    ts = time.time() if now is None else float(now)
    doc = {
        "total": round(max(0.0, float(total or 0.0)), 2),
        "cash": round(max(0.0, float(cash or 0.0)), 2),
        "holdings": len(holdings or {}),
        "source": str(source),
        "ts": ts,
        "updated_at": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
    }
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass
    return doc


def read_real_wallet_cap(path=None, max_age_s=DEFAULT_MAX_AGE_S, now=None) -> dict:
    """Return {ok, total, age_s, reason, source} from the wallet snapshot."""
    p = snapshot_path(path)
    now_ts = time.time() if now is None else float(now)
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError:
        return {"ok": False, "total": 0.0, "age_s": None,
                "reason": f"missing {p.name}", "source": str(p)}
    if not raw.strip():
        return {"ok": False, "total": 0.0, "age_s": None,
                "reason": f"empty {p.name}", "source": str(p)}
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        return {"ok": False, "total": 0.0, "age_s": None,
                "reason": f"unreadable {p.name}: {exc}", "source": str(p)}
    if not isinstance(doc, dict):
        return {"ok": False, "total": 0.0, "age_s": None,
                "reason": f"unreadable {p.name}", "source": str(p)}
    try:
        total = float(doc.get("total"))
    except (TypeError, ValueError):
        return {"ok": False, "total": 0.0, "age_s": None,
                "reason": f"no total in {p.name}", "source": str(p)}
    try:
        ts = float(doc.get("ts"))
    except (TypeError, ValueError):
        return {"ok": False, "total": 0.0, "age_s": None,
                "reason": f"no timestamp in {p.name}", "source": str(p)}
    age = max(0.0, now_ts - ts)
    if total <= 0:
        return {"ok": False, "total": 0.0, "age_s": round(age, 1),
                "reason": f"wallet total is ${total:.2f}", "source": str(p)}
    if age > float(max_age_s):
        return {"ok": False, "total": total, "age_s": round(age, 1),
                "reason": f"wallet snapshot stale {age:.0f}s > {float(max_age_s):.0f}s",
                "source": str(p)}
    return {"ok": True, "total": total, "age_s": round(age, 1),
            "reason": "", "source": str(p)}


def apply_ticket_cap(proposed_usd, contest_balance, slot_usd=None) -> float:
    """Contest ticket cap: contest balance and tier slot only.

    The real spot wallet is read-only and must never cap a contest ticket.
    """
    try:
        proposed = max(0.0, float(proposed_usd or 0.0))
    except (TypeError, ValueError):
        proposed = 0.0
    try:
        cap = max(0.0, float(contest_balance or 0.0))
    except (TypeError, ValueError):
        cap = 0.0
    if slot_usd is not None:
        try:
            cap = min(cap, max(0.0, float(slot_usd or 0.0)))
        except (TypeError, ValueError):
            cap = 0.0
    return min(proposed, cap)
