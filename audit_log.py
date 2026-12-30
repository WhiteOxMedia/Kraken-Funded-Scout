"""Structured audit logging for the Scout agent (spec: Audit Requirements).

Every detected/rejected/approved opportunity, user-approved entry, exit
recommendation, regime classification, evidence score calculation and risk
calculation is recorded as one JSON line in ``audit_log.jsonl`` (configurable
path). Records are append-only and self-contained so a later review can
reconstruct the full decision trail without re-running the scanner.

No order placement happens here; this module only writes records.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(HERE, "audit_log.jsonl")


def _path(path: str | None = None) -> str:
    return path or DEFAULT_PATH


def _now() -> float:
    return time.time()


def record(event: str, *, strategy: str = "", regime: str = "",
          instrument: str = "", timeframe: str = "",
          evidence_score: Any = None, risk: Any = None,
          decision: str = "", reason: str = "",
          extra: dict | None = None, path: str | None = None,
          ts: float | None = None) -> dict:
    """Append one structured audit record. Returns the record written.

    Never raises into a caller: a broken filesystem must not disable the
    scanner. On failure the record is still returned (with an ``error`` key)
    so callers can log it.
    """
    rec = {
        "ts": float(ts if ts is not None else _now()),
        "event": str(event or ""),
        "strategy": str(strategy or ""),
        "regime": str(regime or ""),
        "instrument": str(instrument or ""),
        "timeframe": str(timeframe or ""),
        "evidence_score": evidence_score,
        "risk": risk,
        "decision": str(decision or ""),
        "reason": str(reason or ""),
    }
    if extra and isinstance(extra, dict):
        rec["extra"] = extra
    out_path = _path(path)
    try:
        with open(out_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
    except OSError as exc:
        rec["error"] = str(exc)
    return rec


def read_records(path: str | None = None, limit: int | None = None) -> list[dict]:
    """Read audit records (newest last). Best-effort; returns [] on failure."""
    out: list[dict] = []
    try:
        with open(_path(path), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        return out
    if limit is not None and limit > 0:
        out = out[-limit:]
    return out


__all__ = ["record", "read_records", "DEFAULT_PATH"]
