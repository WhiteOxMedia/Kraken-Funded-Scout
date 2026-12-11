"""THE CONTEST SELECTOR — a choice, saved, and never a reset on its own.

Dec 11, user rule: a new contest is created ONLY by an explicit user choice.
This module used to carry its own writer and its own `contest_id`, so the
console could reset the contest from a rerun (four ids in 18 minutes). Now:

* `select()` asks `contest_account.new_contest(..., reason="user")` — the ONE
  path that makes a contest — and only then saves the choice.
* `resume()` reads the saved choice at boot. It NEVER mints a contest. A
  missing or unreadable state keeps the current contest and logs one line.
* Every write of `contest_account.json` goes through
  `contest_account.write_state()`.

A missing or unreadable choice file never blanks the account: the current
contest stands, and one log line says so.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

MST = ZoneInfo("America/Denver")
HERE = Path(__file__).resolve().parent
FILE = HERE / "contest_selection.json"


def _paths(state_path=None, selection_path=None):
    return (Path(state_path) if state_path else HERE / "contest_account.json",
            Path(selection_path) if selection_path else FILE)


def _write_doc(doc: dict, path: Path) -> None:
    """Sandbox writer. The LIVE state file goes through contest_account."""
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, indent=1))
    Path(tmp).replace(path)


def load(path: Path | str | None = None) -> dict | None:
    """The saved choice, or None when it is missing or has no contest id."""
    try:
        doc = json.loads(Path(path or FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if isinstance(doc, dict) and doc.get("contest_id"):
        return doc
    return None


def choices() -> list[tuple[int, str]]:
    """The contests the Scout knows, as (tier, label)."""
    import contest_account as ca
    return [(int(t), ca.TIERS[int(t)]["label"]) for t in sorted(ca.TIERS)]


def select(tier: int, *, state_path=None, selection_path=None) -> dict:
    """Start the practice contest at `tier`'s size and save the choice.

    Only an explicit user pick calls this (the console's on_change). It makes
    the contest through the one owner, then writes the choice file.
    """
    import contest_account as ca
    tier = int(tier)
    if tier not in ca.TIERS:
        raise ValueError(f"unknown contest tier {tier!r}")
    state_file, sel_file = _paths(state_path, selection_path)
    start = float(ca.TIERS[tier]["start"])
    if state_path is None:
        state = ca.new_contest(tier, reason="user")
    else:
        # sandbox: build the same document without touching the live account
        now = datetime.now(MST).isoformat()
        state = {
            "tier": tier,
            "contest_size": start,
            "current_balance": start,
            "contest_high": start,
            "contest_high_at": now,
            "contest_id": now,
            "updated_at": now,
        }
        _write_doc(state, state_file)
    now = state["contest_id"]
    choice = {
        "chosen_at": now,
        "tier": tier,
        "contest_id": now,
        "contest_size": start,
        "current_balance": start,
        "contest_high": start,
        "contest_high_at": now,
        "ledger": ca.TRADES_FILE.name,
    }
    _write_doc(choice, sel_file)
    log.info("CONTEST SELECTED: %s — size $%.2f, id %s, ledger %s (saved to %s)",
             ca.TIERS[tier]["label"], start, now, choice["ledger"], sel_file.name)
    return state


def resume(*, state_path=None, selection_path=None) -> dict | None:
    """Read the saved choice at process start. Never makes a contest.

    Returns the state that now stands, or None when nothing was changed.
    """
    state_file, sel_file = _paths(state_path, selection_path)
    choice = load(sel_file)
    if choice is None:
        if sel_file.exists():
            log.warning("CONTEST SELECTION unreadable (%s) — keeping the current "
                        "contest, no reset", sel_file.name)
        return None
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError, TypeError):
        state = {}
    if not state:
        # A missing or unreadable state is NOT a reason to start a contest.
        log.warning("CONTEST STATE unreadable (%s) — keeping the current "
                    "contest, no reset and no new id", state_file.name)
        return None
    same = (state.get("contest_id") == choice.get("contest_id")
            and float(state.get("contest_size") or 0) == float(choice.get("contest_size") or 0)
            and float(state.get("current_balance") or 0) > 0)
    if same:
        return state
    # Same contest, damaged fields: copy the saved facts back. The contest id
    # comes from the choice — this never stamps a new one.
    restored = dict(state)
    for key in ("tier", "contest_id", "contest_size", "current_balance",
                "contest_high", "contest_high_at"):
        if choice.get(key) is not None:
            restored[key] = choice[key]
    if state_path is None:
        import contest_account as ca
        ca.write_state(restored, reason="resume")
    else:
        _write_doc(restored, state_file)
    log.info("CONTEST RESUMED: %s — id %s, size $%.2f, ledger %s (from %s)",
             choice.get("tier"), choice.get("contest_id"),
             float(choice.get("contest_size") or 0), choice.get("ledger"),
             sel_file.name)
    return restored
