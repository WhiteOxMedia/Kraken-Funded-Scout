"""THE WICK RULE — behind a switch that is OFF by default (Dec 11).

Anthony's rule, as measured on four weeks of real 1-minute bars:

  entry:  a thrust of +0.5% or more inside one 1-minute bar, then buy the
          pullback into that bar's wick (its midpoint) within two minutes.
  exit:   +1.5% of the position, a stop of 0.3% of the position (the best
          one-position stop: $3 at $1,000, $15 per $5,000 slot), or the
          120-minute clock, whichever comes first.
  book:   ONE position at $1,000 — the whole $1,000, no split. At $10,000:
          two slots of $5,000, never more than two open, and a slot sells a
          holding to fund itself when cash is short.
  pushes: one press per event (entry, and the exit with its cause).

The record: 100% of 4 contests at $3 over four weeks, and 1 of 1 on the
held-back half. That is a SMALL SAMPLE — four contests — and it is not proof.

NOTHING CALLS THIS. `enabled()` is False unless `wick_rule.on` exists next to
this file. Do not turn it on without a second tape.
"""
from __future__ import annotations

from pathlib import Path

FILE = Path(__file__).with_name("wick_rule.on")

PARAMS = {
    "thrust_pct": 0.5,          # a 1-minute bar that moves this much
    "pullback": "bar midpoint within 2 minutes",
    "target_pct": 1.5,          # of the position
    "stop_pct": 0.3,            # of the position — the best one-position stop
    "clock_min": 120,
    "slots_1000": 1,            # one position, the whole $1,000
    "slots_10000": 2,           # two of $5,000, never more
    "push_per_event": True,
}


def enabled() -> bool:
    """OFF unless the operator creates wick_rule.on. Off is the default."""
    try:
        return FILE.exists()
    except OSError:
        return False


def params() -> dict:
    return dict(PARAMS)


def on_wick(entry_ctx: dict | None) -> dict | None:
    """The rule's answer for one entry attempt, or None when it is off.

    Never returns a live instruction while the switch is off: the scanner is
    unchanged until a second four-week tape agrees.
    """
    if not enabled():
        return None
    return {"rule": "wick", **PARAMS, "ctx": entry_ctx or {}}
