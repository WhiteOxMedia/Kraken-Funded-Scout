"""Shared chosen-champion file: scanner writes it, racer reads it.

The scanner's momentum/bounce champion head-to-head writes the winner here.
The racer keeps its own thrust signals and adds this champion as another
entry reason, weighted by the Overwatch tuner's size multiplier.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHAMPION_TTL_S = 3600          # the chosen champion is fresh for 1 hour
DEFAULT_SIZE_MULT = 1.0
# Champion split dials per tier (mirrored from twin variant E). wait_min is
# the minutes after the champion write to allow an entry (also the expiry
# window); step_pct is the minimum rise above the write price to trigger.
CHAMPION_SPLIT_DIALS = {
    "1k": {"wait_min": 15, "step_pct": 0.50},
    "10k": {"wait_min": 20, "step_pct": 0.50},
    "25k": {"wait_min": 20, "step_pct": 0.50},
    "100k": {"wait_min": 30, "step_pct": 0.50},
}


def dial_for_tier(tier_key) -> dict:
    key = str(tier_key or "1k").lower().replace("$", "").replace(",", "")
    return dict(CHAMPION_SPLIT_DIALS.get(key) or CHAMPION_SPLIT_DIALS["1k"])


def path() -> Path:
    explicit = os.environ.get("SCOUT_CHAMPION_FILE")
    if explicit:
        return Path(explicit)
    runtime = os.environ.get("SCOUT_RUNTIME_DIR")
    if runtime:
        return Path(runtime) / "champion_state.json"
    return ROOT / "champion_state.json"


def save_champion(pair, signal, *, source="MOMENTUM", reason="",
                  now=None, path_override=None, size_mult=None,
                  expires_ts=None, tier_key=None, dials=None) -> dict:
    """Write the chosen champion atomically. Fail-soft for callers."""
    if not pair or signal is None:
        raise ValueError("champion needs pair and signal")
    ts = now or datetime.now(timezone.utc)
    if isinstance(ts, (int, float)):
        ts = datetime.fromtimestamp(float(ts), tz=timezone.utc)
    elif isinstance(ts, str):
        ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    doc = {
        "schema": 1,
        "pair": str(pair),
        "action": str(getattr(signal, "action", "buy") or "buy").lower(),
        "confidence": float(getattr(signal, "confidence", 0.0) or 0.0),
        "price": getattr(signal, "price", None),
        "entry_price": getattr(signal, "entry_price", None),
        "stop_loss": getattr(signal, "stop_loss", None),
        "take_profit": getattr(signal, "take_profit", None),
        "risk_reward": getattr(signal, "risk_reward", None),
        "regime": getattr(signal, "regime", None),
        "reasons": list(getattr(signal, "reasons", []) or [])[:5],
        "source": str(source or "MOMENTUM").upper(),
        "cvc_reason": str(reason or ""),
        "ts": ts.astimezone(timezone.utc).isoformat(),
        "size_mult": float(size_mult if size_mult is not None else DEFAULT_SIZE_MULT),
        "expires_ts": (float(expires_ts) if expires_ts is not None else
                       ts.timestamp() + CHAMPION_TTL_S),
        "tier_key": (str(tier_key) if tier_key is not None else None),
        "dials": (dict(dials) if isinstance(dials, dict) else
                  (dial_for_tier(tier_key) if tier_key is not None else None)),
    }
    if size_mult is None:
        try:
            import overwatch_optimizer as _ow_sm
            doc["size_mult"] = float(_ow_sm.size_multiplier() or 1.0)
        except Exception:
            doc["size_mult"] = float(DEFAULT_SIZE_MULT)
    target = Path(path_override) if path_override else path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, target)
    return doc


def load_champion(now=None, ttl_s=CHAMPION_TTL_S, path_override=None):
    """Return the fresh chosen buy champion, or None (fail-closed)."""
    target = Path(path_override) if path_override else path()
    try:
        doc = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            return None
        if str(doc.get("action") or "").lower() != "buy":
            return None
        if not doc.get("pair"):
            return None
    except Exception:
        return None
    now_ts = (now if isinstance(now, (int, float)) else
              now.timestamp() if isinstance(now, datetime) else
              datetime.now(timezone.utc).timestamp())
    exp = doc.get("expires_ts")
    if exp is not None:
        try:
            if now_ts > float(exp):
                return None
        except (TypeError, ValueError):
            return None
    try:
        stamp = datetime.fromisoformat(str(doc.get("ts") or "").replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if now_ts - stamp.timestamp() > float(ttl_s):
            return None
        if stamp.timestamp() - now_ts > 300.0:   # allow small clock skew
            return None
    except Exception:
        return None
    return doc
