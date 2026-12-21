"""THE SURVIVAL VERDICT (user rule, Nov 19): the sim-contest is PASSED by
finishing a rolling 30-day window ABOVE the death line without touching it.

Graded here against explicit state dicts (no file IO):
  * contest_id stamps the window; window_end is exactly 30 days later
  * inside the window the result is ALIVE and passed_window is False
  * a window that closes above $9,700 is PASSED, even without the +12%
  * a balance at/below $9,700 is DEAD, never PASSED
  * the +12% touch still wins (WON also satisfies the window gate)
  * a legacy state with no ISO stamp has no window and no false pass
Run: PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest -q \
        test_contest_survival.py
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

import contest_account as ca


def _state(days_ago: float, balance: float, peak: float | None = None,
           stamp: str | None = None) -> dict:
    started = datetime.now(ca.MST) - timedelta(days=days_ago)
    return {
        "tier": 10000,
        "start_balance": 10000.0,
        "current_balance": balance,
        "peak_balance": peak if peak is not None else max(balance, 10000.0),
        "contest_id": stamp if stamp is not None else started.isoformat(),
        "updated_at": started.isoformat(),
    }


def test_the_window_is_thirty_days_from_the_contest_stamp():
    st = ca.standing(_state(days_ago=5, balance=9982.77))
    assert st["window_days"] == 30
    started = datetime.fromisoformat(st["window_start"])
    ended = datetime.fromisoformat(st["window_end"])
    assert ended - started == timedelta(days=30)
    assert st["days_remaining"] == pytest.approx(25.0, abs=0.1)
    assert st["window_closed"] is False
    assert st["result"] == "ALIVE"
    assert st["passed_window"] is False
    assert st["survived"] is True


def test_a_window_closed_above_the_line_passes_without_the_win():
    st = ca.standing(_state(days_ago=31, balance=10050.0))
    assert st["window_closed"] is True
    assert st["result"] == "PASSED"
    assert st["passed_window"] is True
    assert st["won"] is False
    assert st["death_line"] == 9700.0


def test_touching_the_line_is_dead_and_never_a_pass():
    for bal in (9700.0, 9699.99):
        st = ca.standing(_state(days_ago=31, balance=bal))
        assert st["result"] == "DEAD"
        assert st["survived"] is False
        assert st["passed_window"] is False


def test_the_win_line_still_wins_the_window():
    st = ca.standing(_state(days_ago=3, balance=11250.0, peak=11250.0))
    assert st["result"] == "WON"
    assert st["passed_window"] is True


def test_a_legacy_state_without_a_stamp_has_no_window():
    st = ca.standing(_state(days_ago=3, balance=10050.0, stamp="live-c1"))
    assert st["window_start"] is None and st["window_end"] is None
    assert st["days_remaining"] is None
    assert st["window_closed"] is False
    assert st["result"] == "ALIVE"
    assert st["passed_window"] is False
