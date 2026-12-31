"""The live death-line WATCH guard.

This module owns the early-warning WATCH only.  It is separate from the real
Kraken contest death line that ends a contest and resets the sim in
``contest_account``.

The two thresholds are deliberately not derived from one constant:

* DEATH-LINE WATCH = the early-warning threshold used by the live monitor
  and the hard BUY veto ($970 on a $1,000 plan).
* REAL KRAKEN DEATH LINE = the fixed platform floor that ends a contest
  (``contest_account.kraken_death_line``; $970 on a $1,000 plan because
  Kraken's published max loss is 3% of the start).  The sim reset/log path
  reads only the real floor.

The watch uses **mark-to-market equity** = realized account balance plus
unrealized P&L on tracked contest positions.  It does not just read the
realized ledger, because an open position can drag equity below the watch
while the ledger still shows the previous balance.

When the watch trips:
* open exposure gets a GET OUT warning / flatten call once, and
* new entries are blocked while equity is at/below the watch or would
  immediately re-trigger it (hard BUY veto).

Hard stops remain live and are owned by the scanner/racer exit paths.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

# THE DEATH-LINE WATCH — its own constant (do not share with the real floor).
DEATH_LINE_WATCH_PCT = 3.0
STAYING_RISK_PCT = 2.5   # adverse move priced across the open book
SCHEMA = 1


def death_line_watch(start_balance: float) -> float:
    """Early-warning watch threshold for a contest start ($970 on $1,000)."""
    start = float(start_balance or 0.0)
    return round(start * (1.0 - DEATH_LINE_WATCH_PCT / 100.0), 2)


def _account_start(acct: Mapping[str, Any] | None) -> float:
    """Contest start for the live watch, with safe read-only fallbacks."""
    a = acct or {}
    for key in ("start_balance", "contest_size"):
        try:
            v = float(a.get(key) or 0.0)
        except (TypeError, ValueError):
            v = 0.0
        if v > 0:
            return v
    try:
        tier = int(a.get("tier") or 0)
        import contest_account as _ca
        if tier in _ca.TIERS:
            return float(_ca.TIERS[tier]["start"])
    except Exception:
        pass
    # Last resort for callers/tests that pass a bare balance snapshot: the
    # watch is measured from the balance they gave, never from $0.
    try:
        return float(a.get("current_balance") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def real_death_line(account: Mapping[str, Any] | None = None,
                    start_balance: float | None = None) -> float:
    """The real Kraken contest death line (the floor that ends a contest).

    Reads the one owner in ``contest_account`` when available.  Falls back to
    the fixed -3% platform rule only if the account module cannot be read
    (tests/tools); this is never the watch constant.
    """
    acct = account or {}
    if start_balance is None:
        start_balance = _account_start(acct)
    try:
        import contest_account as _ca
        line = float(_ca.kraken_death_line(dict(acct) if acct else None))
        if line > 0:
            return round(line, 2)
    except Exception:
        pass
    return round(float(start_balance or 0.0) * 0.97, 2)


def lines(start_balance: float,
          band_pct: float | None = None) -> tuple[float, float]:
    """Legacy helper: (real_death_line, death_line_watch)."""
    start = float(start_balance or 0.0)
    return (real_death_line({"start_balance": start}, start),
            death_line_watch(start))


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
    band_pct: float | None = None,
) -> dict:
    """Return the live death-line WATCH verdict for one snapshot.

    ``equity`` = realized account balance + unrealized P&L on tracked rows.
    A tracked row without a usable mark is not assumed flat: the verdict says
    ``marks_ok=False`` and the row still gets a flatten call so an operator can
    act.  ``watch_tripped`` is true when equity is at/below the watch
    threshold; ``real_breached`` is true only at/below the real death line.
    """
    acct = account or {}
    start = _account_start(acct)
    balance = float(acct.get("current_balance") or 0.0)
    marks = marks or {}
    watch_line = death_line_watch(start)
    real_line = real_death_line(acct, start)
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
    watch_tripped = bool(start > 0 and equity <= watch_line)
    real_breached = bool(start > 0 and equity <= real_line)

    # What the open book can still lose if it is held through a normal adverse
    # move.  This is the exit monitor's arithmetic and also the entry veto's
    # projection: a new entry must not be able to re-trigger the watch.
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

    exit_warning = bool(start > 0 and marks_ok and (
        equity <= watch_line or projected_equity <= watch_line))
    # Missing marks never silently block a healthy entry: the watch uses the
    # available marks + realized balance, while risk_if_held still prices the
    # open rows.  A missing/zero account start still fails closed.
    entry_blocked = bool((start <= 0) or exit_warning)
    new_risk_allowed = not entry_blocked

    if not start:
        why = "account start balance is missing — the death-line watch cannot establish a threshold"
    elif real_breached:
        why = (f"equity ${equity:,.2f} is at/below the real death line "
               f"${real_line:,.2f} (watch threshold ${watch_line:,.2f})")
    elif not marks_ok:
        why = (f"mark-to-market equity unavailable for {', '.join(missing)}; "
               f"the death-line watch threshold is ${watch_line:,.2f}")
    elif watch_tripped:
        why = (f"equity ${equity:,.2f} is at/below the death-line watch "
               f"${watch_line:,.2f} (real death line ${real_line:,.2f})")
    else:
        why = (f"equity ${equity:,.2f} is ${equity - watch_line:,.2f} above "
               f"the death-line watch ${watch_line:,.2f} "
               f"(real death line ${real_line:,.2f})")

    if real_breached:
        exit_reason = (f"equity ${equity:,.2f} has reached the real death line "
                       f"${real_line:,.2f} — get out now")
    elif exit_warning and equity <= watch_line:
        exit_reason = (f"equity ${equity:,.2f} is at/below the death-line watch "
                       f"${watch_line:,.2f} — get out now "
                       f"(real death line ${real_line:,.2f})")
    elif exit_warning:
        exit_reason = (
            f"holding the open book through a {STAYING_RISK_PCT:g}% adverse "
            f"move projects ${projected_equity:,.2f}, at/below the death-line "
            f"watch ${watch_line:,.2f} — get out now "
            f"(real death line ${real_line:,.2f})")
    else:
        exit_reason = ""

    return {
        "schema": SCHEMA,
        "start_balance": round(start, 2),
        "balance": round(balance, 2),
        "unrealized_pnl": round(unrealized, 2),
        "equity": equity,
        # Separated names: the watch threshold is NOT the real death line.
        "watch_threshold": watch_line,
        "death_line_watch": watch_line,
        "real_death_line": real_line,
        # Legacy/readout aliases kept for old callers; never the watch source.
        "halt_line": watch_line,
        "death_line": real_line,
        "watch_tripped": watch_tripped,
        "halted": watch_tripped,
        "real_breached": real_breached,
        "breached": real_breached,
        "close_only": False,
        "entry_blocked": entry_blocked,
        "new_risk_allowed": new_risk_allowed,
        "risk_if_held_usd": risk_if_held,
        "projected_equity_after_stress": projected_equity,
        "headroom_to_watch_usd": round(equity - watch_line, 2),
        "headroom_to_real_death_usd": round(equity - real_line, 2),
        # Legacy aliases kept for old tests/readouts.
        "headroom_to_halt_usd": round(equity - watch_line, 2),
        "headroom_to_death_usd": round(equity - real_line, 2),
        "exit_warning": exit_warning,
        "exit_urgency": "GET OUT NOW" if exit_warning else "",
        "exit_reason": exit_reason,
        "marks_ok": marks_ok,
        "missing_marks": missing,
        "why": why,
        "flatten_calls": flatten,
    }


def entry_veto(
    account: Mapping[str, Any] | None,
    watch: Mapping[str, Any] | None = None,
    marks: Mapping[str, float] | None = None,
    *,
    extra_size_usd: float = 0.0,
    extra_risk_pct: float = STAYING_RISK_PCT,
) -> dict:
    """HARD BUY VETO for the death-line watch.

    Blocks a new contest entry when:
    1. equity is at/below the death-line watch threshold, or
    2. the open book is already warning / a normal adverse move on the open
       book plus the proposed new size would immediately re-trigger the
       watch, or
    3. the watch read cannot establish equity safely (fail closed).

    Returns the assess() dict plus ``blocked``, ``reason``, ``extra_risk_usd``
    and ``projected_with_new_equity``.  The caller logs the skip with equity,
    threshold and reason.
    """
    verdict = assess(account, watch, marks)
    try:
        extra = max(0.0, float(extra_size_usd or 0.0))
    except (TypeError, ValueError):
        extra = 0.0
    extra_risk = round(extra * float(extra_risk_pct) / 100.0, 2)
    base_projected = float(verdict.get("projected_equity_after_stress")
                           if verdict.get("projected_equity_after_stress") is not None
                           else verdict.get("equity") or 0.0)
    projected_with_new = round(base_projected - extra_risk, 2)
    watch_line = float(verdict.get("watch_threshold") or 0.0)
    equity = float(verdict.get("equity") or 0.0)
    blocked = False
    reason = ""
    if float(verdict.get("start_balance") or 0.0) <= 0:
        blocked = True
        reason = "death_line_watch_start_missing"
    elif equity <= watch_line:
        blocked = True
        reason = "equity_at_or_below_death_line_watch"
    elif verdict.get("exit_warning") or projected_with_new <= watch_line:
        blocked = True
        reason = "entry_would_retrigger_death_line_watch"
    out = dict(verdict)
    out.update({
        "blocked": blocked,
        "reason": reason,
        "extra_risk_usd": extra_risk,
        "projected_with_new_equity": projected_with_new,
    })
    return out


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
            # Cancel a tracked exchange-held stop before a flatten sell. Only
            # post-deploy positions have a record; pre-deploy rows are untouched.
            try:
                import exchange_stop_backup as _xstop
                _xstop.cancel_for_position(kraken, pair, reason="death_line_flatten")
            except Exception:
                pass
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
            try:
                import exchange_stop_backup as _xstop
                _xstop.cancel_for_position(kraken, pair, reason="death_line_flatten")
            except Exception:
                pass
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
