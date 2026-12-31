"""Tracking for exchange-held stop-market backup orders.

Only positions opened by a real order path AFTER deploy get a record here.
Pre-deploy positions have no record, so replace/cancel helpers never touch
them. Every placement, replace, cancel and observed fill is logged with a
UTC timestamp to the logger and to exchange_stop_events.jsonl.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("exchange_stop_backup")

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "exchange_stop_orders.json"
EVENTS_PATH = ROOT / "exchange_stop_events.jsonl"


def _state_path() -> Path:
    return Path(os.environ.get("SCOUT_EXCHANGE_STOPS_FILE") or STATE_PATH)


def _events_path() -> Path:
    return Path(os.environ.get("SCOUT_EXCHANGE_STOP_EVENTS") or EVENTS_PATH)


def _iso(now: float | None = None) -> str:
    ts = time.time() if now is None else float(now)
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _load() -> dict:
    try:
        doc = json.loads(_state_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(doc: dict) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


def log_event(event: str, *, now: float | None = None, **fields) -> dict:
    rec = {"event": str(event), "at": _iso(now), **fields}
    logger.info("EXCHANGE STOP %s at=%s %s", rec["event"].upper(), rec["at"],
                " ".join(f"{k}={v}" for k, v in fields.items()))
    try:
        p = _events_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
            fh.flush()
    except OSError as exc:
        logger.warning("exchange stop event log write failed: %s", exc)
    return rec


def _key(pair: str) -> str:
    return str(pair or "").strip().upper()


def get_record(pair: str, trade_id: str | None = None) -> dict | None:
    rec = _load().get(_key(pair))
    if not isinstance(rec, dict):
        return None
    if trade_id and str(rec.get("trade_id") or "") != str(trade_id):
        return None
    return rec


def place_for_new_position(kraken, pair: str, volume: float, stop_price: float,
                           trade_id: str, now: float | None = None) -> dict | None:
    """Place one full-size exchange stop for a newly opened real position."""
    pair_k = _key(pair)
    try:
        vol = float(volume)
        stop = float(stop_price)
    except (TypeError, ValueError):
        return None
    if not pair_k or vol <= 0 or stop <= 0:
        return None
    try:
        order = kraken.place_stop_market_sell(pair_k, vol, stop)
    except Exception as exc:
        logger.error("EXCHANGE STOP placement failed at=%s pair=%s trade_id=%s: %s",
                     _iso(now), pair_k, trade_id, exc)
        return None
    order_id = str((order or {}).get("id") or "")
    rec = {
        "pair": pair_k,
        "trade_id": str(trade_id or ""),
        "order_id": order_id,
        "volume": vol,
        "stop_price": stop,
        "status": str((order or {}).get("status") or "open"),
        "placed_at": _iso(now),
        "updated_at": _iso(now),
    }
    doc = _load()
    doc[pair_k] = rec
    _save(doc)
    log_event("place", now=now, pair=pair_k, trade_id=trade_id,
              order_id=order_id, volume=vol, stop_price=stop)
    return rec


def replace_for_position(kraken, pair: str, trade_id: str | None,
                         volume: float, stop_price: float,
                         now: float | None = None) -> dict | None:
    """Replace the tracked stop for an existing post-deploy position only."""
    rec = get_record(pair, trade_id=trade_id)
    if rec is None:
        return None  # pre-deploy or untracked: never touch it
    try:
        vol = float(volume)
        stop = float(stop_price)
    except (TypeError, ValueError):
        return rec
    old_stop = float(rec.get("stop_price") or 0.0)
    old_vol = float(rec.get("volume") or 0.0)
    if abs(stop - old_stop) <= 1e-12 and abs(vol - old_vol) <= 1e-12:
        return rec
    old_id = str(rec.get("order_id") or "")
    try:
        order = kraken.replace_stop_market_sell(old_id, rec["pair"], vol, stop)
    except Exception as exc:
        logger.error("EXCHANGE STOP replace failed at=%s pair=%s trade_id=%s: %s",
                     _iso(now), rec.get("pair"), trade_id, exc)
        return rec
    new_id = str((order or {}).get("id") or "")
    rec.update({
        "order_id": new_id,
        "volume": vol,
        "stop_price": stop,
        "status": str((order or {}).get("status") or "open"),
        "updated_at": _iso(now),
    })
    doc = _load()
    doc[_key(pair)] = rec
    _save(doc)
    log_event("replace", now=now, pair=_key(pair), trade_id=trade_id,
              old_order_id=old_id, new_order_id=new_id,
              old_stop_price=old_stop, stop_price=stop, volume=vol)
    return rec


def cancel_for_position(kraken, pair: str, trade_id: str | None = None,
                        now: float | None = None, reason: str = "exit") -> bool:
    """Cancel the tracked stop on a normal exit; untracked positions untouched."""
    rec = get_record(pair, trade_id=trade_id)
    if rec is None:
        return False
    old_id = str(rec.get("order_id") or "")
    try:
        kraken.cancel_stop_market_sell(old_id, rec["pair"])
    except Exception as exc:
        logger.error("EXCHANGE STOP cancel failed at=%s pair=%s order_id=%s: %s",
                     _iso(now), rec.get("pair"), old_id, exc)
        return False
    doc = _load()
    doc.pop(_key(pair), None)
    _save(doc)
    log_event("cancel", now=now, pair=_key(pair), trade_id=rec.get("trade_id"),
              order_id=old_id, reason=reason)
    return True


def check_stop_fill(kraken, pair: str, trade_id: str | None = None,
                    now: float | None = None) -> dict | None:
    """Fetch the tracked order and log a fill with its UTC timestamp."""
    rec = get_record(pair, trade_id=trade_id)
    if rec is None or not rec.get("order_id"):
        return rec
    try:
        order = kraken.fetch_order(rec["order_id"], rec["pair"])
    except Exception as exc:
        logger.debug("exchange stop fill check failed for %s: %s", pair, exc)
        return rec
    status = str((order or {}).get("status") or "").lower()
    filled = float((order or {}).get("filled") or 0.0)
    if status in ("closed", "filled") or (filled > 0 and filled >= float(rec.get("volume") or 0.0) - 1e-12):
        if rec.get("status") != "filled":
            rec["status"] = "filled"
            rec["filled_at"] = _iso(now)
            rec["fill_price"] = float((order or {}).get("average") or (order or {}).get("price") or 0.0)
            rec["updated_at"] = _iso(now)
            doc = _load()
            doc[_key(pair)] = rec
            _save(doc)
            log_event("fill", now=now, pair=_key(pair), trade_id=rec.get("trade_id"),
                      order_id=rec.get("order_id"), filled=filled,
                      fill_price=rec.get("fill_price"), status=status)
    return rec
