"""One canonical live trade feed for discipline and every live consumer.

The canonical ledger is live_trades.jsonl.  Live racer closes are mirrored
into it by racer_live._record_contest_close.  Legacy/other live closes in
contest_trades.jsonl are read into the same deduplicated view, so every
consumer (discipline, profit guard, optimizer, contest watchdog, weekly
projection, tide-bar weekly and the console) sees one set of live fills.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("live-trade-feed")
ROOT = Path(__file__).resolve().parent
CANONICAL_FILE = ROOT / "live_trades.jsonl"
CONTEST_FILE = ROOT / "contest_trades.jsonl"
RACER_STATE_FILE = ROOT / "racer_live_state.json"


def canonical_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    return Path(os.environ.get("SCOUT_LIVE_TRADES_FILE", str(CANONICAL_FILE)))


def contest_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    return Path(os.environ.get("SCOUT_CONTEST_TRADES_FILE", str(CONTEST_FILE)))


def racer_state_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    return Path(os.environ.get("SCOUT_RACER_STATE_FILE",
                               str(RACER_STATE_FILE)))


def _parse_ts(value):
    if not value:
        return None
    try:
        s = str(value).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return dt
    except Exception:
        return None


def _read_jsonl(path: Path) -> list[dict]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return []
    rows: list[dict] = []
    for ln in raw.splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except ValueError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def _num(value) -> str:
    try:
        return f"{float(value):.8f}"
    except (TypeError, ValueError):
        return str(value)


def fingerprint(row: dict) -> tuple:
    return (
        str(row.get("pair") or "").upper(),
        _num(row.get("entry_px") if row.get("entry_px") is not None
             else row.get("entry")),
        _num(row.get("exit_px") if row.get("exit_px") is not None
             else row.get("exit")),
        str(row.get("sold_at") or row.get("closed_at") or ""),
        _num(row.get("size_usd") if row.get("size_usd") is not None
             else row.get("notional")),
        _num(row.get("pnl_net") if row.get("pnl_net") is not None
             else row.get("net")),
    )


def _trade_id(row: dict) -> str:
    for k in ("trade_id", "racer_trade_id", "pos_id", "id"):
        v = row.get(k)
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def append_close(row: dict, pos: dict | None = None, trade_id: str = "",
                 source: str = "racer_live", path=None) -> tuple[bool, dict]:
    """Append one live close to the canonical ledger, deduped."""
    cpath = canonical_path(path)
    rec = dict(row or {})
    if rec.get("applied") is None:
        rec["applied"] = True
    if pos:
        for k, v in pos.items():
            if k not in rec and v is not None:
                rec[k] = v
    tid = str(trade_id or _trade_id(rec) or _trade_id(pos or {})).strip()
    if tid:
        rec["trade_id"] = tid
    rec["source"] = str(rec.get("source") or source)
    rec["canonical_at"] = datetime.now(tz=timezone.utc).isoformat()
    tid_existing = set()
    fps = set()
    for old in _read_jsonl(cpath):
        oid = _trade_id(old)
        if oid:
            tid_existing.add(oid)
        fps.add(fingerprint(old))
    if tid and tid in tid_existing:
        return False, rec
    if fingerprint(rec) in fps:
        return False, rec
    try:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        with cpath.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        return True, rec
    except OSError as exc:
        logger.error("canonical live trade feed write failed: %s", exc)
        return False, rec


def load_closes(path=None, include_contest: bool = True,
                applied_only: bool = False) -> list[dict]:
    """Union canonical + legacy live closes, deduplicated, oldest first.

    An explicit path reads just that JSONL file (test/tool helper).  Rows
    explicitly marked applied=false are duplicate reflections and are
    skipped unless applied_only is false and they carry a unique trade_id?
    They are skipped by default: one live close should count once.
    """
    if path is not None:
        raw = _read_jsonl(Path(path))
    else:
        raw = _read_jsonl(canonical_path())
        if include_contest:
            raw += _read_jsonl(contest_path())
    out: list[dict] = []
    seen_ids: set[str] = set()
    seen_fp: set[tuple] = set()
    for row in raw:
        if not isinstance(row, dict):
            continue
        if row.get("sold_at") is None and row.get("closed_at") is None:
            continue
        if applied_only and row.get("applied") is not True:
            continue
        if row.get("applied") is False:
            continue
        tid = _trade_id(row)
        fp = fingerprint(row)
        if (tid and tid in seen_ids) or fp in seen_fp:
            continue
        if tid:
            seen_ids.add(tid)
        seen_fp.add(fp)
        r = dict(row)
        r.setdefault("source", "racer_live" if tid and not
                     str(row.get("trade_id", "")).startswith("SCAN")
                     else "legacy")
        ts = _parse_ts(row.get("sold_at") or row.get("closed_at"))
        if ts is not None:
            r["_ts"] = ts
        out.append(r)

    def _sort_key(r):
        ts = r.get("_ts")
        return (ts.timestamp() if ts is not None else 0.0,
                str(r.get("trade_id") or ""))
    out.sort(key=_sort_key)
    return out


def open_positions(path=None) -> list[dict]:
    p = racer_state_path(path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows = doc.get("open") if isinstance(doc, dict) else None
    return [r for r in (rows or []) if isinstance(r, dict)]


def today_summary(date_str: str | None = None, now=None,
                  path=None) -> dict:
    """Today's closes from the one live feed (local date)."""
    now_dt = (datetime.fromtimestamp(time.time() if now is None else
                                     float(now)).astimezone())
    day = date_str or now_dt.strftime("%Y-%m-%d")
    rows = load_closes(path=path)
    today_rows = []
    for r in rows:
        ts = r.get("_ts")
        if ts is not None:
            if ts.astimezone().strftime("%Y-%m-%d") == day:
                today_rows.append(r)
    net = 0.0
    for r in today_rows:
        try:
            net += float(r.get("pnl_net") or 0.0)
        except (TypeError, ValueError):
            pass
    latest = today_rows[-1] if today_rows else None
    return {"date": day, "count": len(today_rows), "net": round(net, 2),
            "latest": latest}


def load_feed(path=None, now=None) -> dict:
    """The canonical live feed document (closes + open positions)."""
    closes = load_closes(path=path)
    now_dt = datetime.fromtimestamp(time.time() if now is None else
                                    float(now)).astimezone()
    return {
        "generated_at": now_dt.isoformat(),
        "canonical_file": str(canonical_path()),
        "contest_file": str(contest_path()),
        "closes": closes,
        "open": open_positions(),
        "today": today_summary(now=now, path=path),
        "count": len(closes),
    }
