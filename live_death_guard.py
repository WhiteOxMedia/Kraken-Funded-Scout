"""The live contest death-floor guard.

This is the guard used by the running phone console, not the paper lane.  It
deliberately uses **mark-to-market equity** for tracked contest positions, not
just the realized balance in ``contest_account.json``: an open position can
lose enough to touch the platform line while the realized ledger still shows
the previous balance.

The line is the same platform rule the scanner already uses:

    death line = start_balance * 0.97
    halt line  = start_balance * 0.985   # $150 above the line on a $10k tier

The guard is **watch-only for entries**.  It never vetoes a BUY signal: the
scanner keeps firing popups, and sizing is the only thing the floor touches.
What the floor does own is the exit:

* at or below the halt line, ``exit_warning`` is true and ``exit_urgency`` is
  ``GET OUT NOW`` -- the scanner turns that into the normal popup -> push ->
  auto-close path,
* before the halt line, a projected 2.5% adverse move across the open book is
  priced too: if holding through it would put equity at/below the halt band
  (or the death line), the same GET OUT warning fires,
* every tracked row gets an exact flatten call (pair, size, base volume),
* missing marks are named instead of assuming the position is flat; they do
  not invent an exit from an unknown price.

The module only produces decisions and order instructions.  It never places an
order by itself; the caller decides whether to execute the flatten calls.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

DEATH_PCT = 3.0
HALT_BAND_PCT = 1.5
STAYING_RISK_PCT = 2.5   # adverse move priced across the open book
SCHEMA = 1


def lines(start_balance: float, band_pct: float = HALT_BAND_PCT) -> tuple[float, float]:
    start = float(start_balance or 0.0)
    death = round(start * (1.0 - DEATH_PCT / 100.0), 2)
    halt = round(start * (1.0 - (DEATH_PCT - float(band_pct)) / 100.0), 2)
    return death, halt


def _rows(watch: Mapping[str, Any] | None) -> list[tuple[str, dict]]:
    out = []
    for pair, row in (watch or {}).items():
        if isinstance(row, dict):
            out.append((str(pair), row))
    return out


def assess(
    account: Mapping[str, Any] | None,
    watch: Mapping[str, Any] | None = None,
    marks: Mapping[str, float] | None = None,
    *,
    band_pct: float = HALT_BAND_PCT,
) -> dict:
    """Return the live floor verdict for one account/watch/mark snapshot.

    ``equity`` = realized account balance + unrealized P&L on tracked rows.
    A tracked row without a usable mark is not assumed flat: the verdict says
    ``marks_ok=False`` and the row still gets a flatten call so an operator can
    act.  ``exit_warning`` is the GET OUT call; entries are never blocked.
    """
    acct = account or {}
    start = float(acct.get("start_balance")
                  or acct.get("contest_size") or 0.0)
    balance = float(acct.get("current_balance") or 0.0)
    marks = marks or {}
    death, halt = lines(start, band_pct)
    rows = _rows(watch)

    unrealized = 0.0
    missing: list[str] = []
    flatten: list[dict] = []
    for pair, row in rows:
        try:
            entry = float(row.get("entry") or 0.0)
            size = float(row.get("size") or 0.0)
        except (TypeError, ValueError):
            missing.append(pair)
            continue
        if entry <= 0 or size <= 0:
            missing.append(pair)
            continue
        volume = size / entry
        try:
            mark = float(marks[pair])
            if mark <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            missing.append(pair)
            flatten.append({"pair": pair, "entry": entry, "size": size,
                            "mark": None, "volume": volume, "reason": "mark missing",
                            "key": f"{pair}|{row.get('added') or ''}|{entry:g}|{size:g}"})
            continue
        pnl = (mark / entry - 1.0) * size
        unrealized += pnl
        flatten.append({"pair": pair, "entry": entry, "size": size,
                        "mark": round(mark, 8), "volume": round(volume, 12),
                        "unrealized_pnl": round(pnl, 2),
                        "key": f"{pair}|{row.get('added') or ''}|{entry:g}|{size:g}"})

    equity = round(balance + unrealized, 2)
    marks_ok = not missing
    halted = bool((start <= 0) or (equity <= halt) or not marks_ok)
    breached = bool((start > 0) and (equity <= death))
    # What the open book can still lose if it is held through a normal adverse
    # move.  This is the exit monitor's arithmetic: entries may land, but the
    # book is not allowed to sit still while that projection crosses the line.
    risk_if_held = 0.0
    for _pair, _row in rows:
        try:
            _size = float(_row.get("size") or 0.0)
        except (TypeError, ValueError):
            continue
        if _size > 0:
            risk_if_held += _size * STAYING_RISK_PCT / 100.0
    risk_if_held = round(risk_if_held, 2)
    projected_equity = round(equity - risk_if_held, 2)
    # The halt line is the risk boundary, not just the death line: if one
    # normal adverse move would put the book at/below the halt band, staying
    # in is already too risky.  The death line is the harder outcome and gets
    # its own sentence below.
    exit_warning = bool(start > 0 and marks_ok and (
        equity <= halt or projected_equity <= halt))
    if not start:
        why = "account start balance is missing — guard cannot establish a line"
    elif breached:
        why = (f"equity ${equity:,.2f} is at/below the ${death:,.2f} death line")
    elif halted and missing:
        why = (f"mark-to-market equity unavailable for {', '.join(missing)}; "
               f"the halt line is ${halt:,.2f}")
    elif halted:
        why = (f"equity ${equity:,.2f} is at/below the ${halt:,.2f} halt line "
               f"({band_pct:g}% above the ${death:,.2f} death line)")
    else:
        why = f"equity ${equity:,.2f} is ${equity - halt:,.2f} above the halt line"
    if breached:
        exit_reason = (f"equity ${equity:,.2f} has reached the ${death:,.2f} "
                       f"death line — get out now")
    elif exit_warning and equity <= halt:
        exit_reason = (f"equity ${equity:,.2f} is at/below the ${halt:,.2f} "
                       f"halt line — get out before the ${death:,.2f} death line")
    elif exit_warning and projected_equity <= death:
        exit_reason = (
            f"holding the open book through a {STAYING_RISK_PCT:g}% adverse "
            f"move projects ${projected_equity:,.2f}, at/below the "
            f"${death:,.2f} death line — get out now")
    elif exit_warning:
        exit_reason = (
            f"holding the open book through a {STAYING_RISK_PCT:g}% adverse "
            f"move projects ${projected_equity:,.2f}, at/below the "
            f"${halt:,.2f} halt line — get out before the "
            f"${death:,.2f} death line")
    else:
        exit_reason = ""

    return {
        "schema": SCHEMA,
        "start_balance": round(start, 2),
        "balance": round(balance, 2),
        "unrealized_pnl": round(unrealized, 2),
        "equity": equity,
        "death_line": death,
        "halt_line": halt,
        "halted": halted,
        # The floor no longer blocks entries.  `halted` remains a state flag for
        # the exit monitor and the flatten list; these two fields keep callers
        # from reviving the old close-only veto.
        "close_only": False,
        "entry_blocked": False,
        "breached": breached,
        "new_risk_allowed": True,
        "risk_if_held_usd": risk_if_held,
        "projected_equity_after_stress": projected_equity,
        "headroom_to_death_usd": round(equity - death, 2),
        "headroom_to_halt_usd": round(equity - halt, 2),
        "exit_warning": exit_warning,
        "exit_urgency": "GET OUT NOW" if exit_warning else "",
        "exit_reason": exit_reason,
        "marks_ok": marks_ok,
        "missing_marks": missing,
        "why": why,
        "flatten_calls": flatten,
    }


def persist(path: str | os.PathLike[str], verdict: Mapping[str, Any]) -> None:
    """Atomically write the live floor state for the console/scanner."""
    target = Path(path)
    tmp = target.with_suffix(target.suffix + f".tmp.{os.getpid()}")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(dict(verdict), indent=2), encoding="utf-8")
    os.replace(tmp, target)


def load(path: str | os.PathLike[str]) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def execute_flatten(kraken: Any, calls: list[dict]) -> dict:
    """Execute exact market-sell flatten calls through an order-capable client.

    No order is attempted when the client has no ``place_market_sell`` (the
    no-credentials console fallback).  An exception on one row is reported and
    does not silently erase the other rows.
    """
    sell = getattr(kraken, "place_market_sell", None)
    if not callable(sell):
        return {"ok": False, "sold": [], "errors": [{
            "reason": "no order-capable Kraken client; manual flatten required"}]}
    sold = []
    errors = []
    for call in calls or []:
        pair = str(call.get("pair") or "")
        volume = float(call.get("volume") or 0.0)
        if not pair or volume <= 0:
            errors.append({"pair": pair, "reason": "invalid pair/volume"})
            continue
        try:
            order = sell(pair, volume)
            sold.append({"pair": pair, "volume": volume, "order": order})
        except Exception as exc:
            errors.append({"pair": pair, "reason": str(exc)})
    return {"ok": bool(sold) and not errors, "sold": sold, "errors": errors}


def auto_flatten(kraken: Any, verdict: Mapping[str, Any],
                 state_path: str | os.PathLike[str]) -> dict:
    """One-shot auto-flatten for a halted live book.

    The order attempt is recorded before the API call.  A retry on the next
    Streamlit rerun therefore cannot sell the same row twice; an error is
    surfaced to the operator instead of silently retrying a possibly-filled
    market order.  Without an order-capable client this returns blocked and
    the console keeps the manual flatten panel visible.
    """
    calls = list(verdict.get("flatten_calls") or [])
    if not calls:
        return {"ok": True, "sold": [], "skipped": [], "errors": []}
    sell = getattr(kraken, "place_market_sell", None)
    if not callable(sell):
        return {"ok": False, "sold": [], "skipped": [],
                "errors": [{"reason": "no order-capable Kraken client; manual flatten required"}]}

    path = Path(state_path)
    state = load(path)
    attempted = dict(state.get("attempted") or {})
    sold, skipped, errors = [], [], []
    for call in calls:
        key = str(call.get("key") or "")
        if not key:
            key = f"{call.get('pair')}|{call.get('entry')}|{call.get('size')}"
        if key in attempted:
            skipped.append({"pair": call.get("pair"), "key": key,
                            "prior": attempted[key]})
            continue
        pair = str(call.get("pair") or "")
        volume = float(call.get("volume") or 0.0)
        attempted[key] = {"pair": pair, "volume": volume, "status": "attempting"}
        try:
            order = sell(pair, volume)
            attempted[key] = {"pair": pair, "volume": volume,
                              "status": "sent", "order": order}
            sold.append({"pair": pair, "volume": volume,
                         "key": key, "order": order})
        except Exception as exc:
            attempted[key] = {"pair": pair, "volume": volume,
                              "status": "error", "error": str(exc)}
            errors.append({"pair": pair, "key": key, "reason": str(exc)})
    state.update({"schema": SCHEMA, "attempted": attempted,
                  "equity": verdict.get("equity"),
                  "halted": True, "updated_at": datetime.now().astimezone().isoformat()})
    try:
        persist(path, state)
    except Exception as exc:
        errors.append({"reason": f"flatten state write failed: {exc}"})
    return {"ok": not errors and (bool(sold) or bool(skipped) or not calls),
            "sold": sold, "skipped": skipped, "errors": errors}
