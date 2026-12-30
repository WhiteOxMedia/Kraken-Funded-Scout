"""THE SURVIVABILITY GUARD's execution checks (Nov 10).

What must be true, in the order the live system relies on it:
  1. a pause is ARMED by closed trades (streak) and blocks the NEXT entry;
  2. the block SURVIVES a restart (state is on disk, re-read by a new Guard);
  3. the cooldown RESET clears the block by itself and resumes at probe size,
     so the guard is a brake, never a latch;
  4. the first win restores full size;
  5. a drawdown trip fires on the booked balance from its BALANCE PEAK and its own cooldown;
  6. the live entry path actually calls the gate, and the two live booking
     paths actually call the recorder.

Run: python -X utf8 -m pytest test_survival_guard.py -q
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import survival_guard as sg
from config import TradingConfig

T0 = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)
START = 1000.0


@pytest.fixture()
def path(tmp_path):
    return tmp_path / "survival_guard_state.json"


@pytest.fixture(autouse=True)
def _isolated_owner_high(monkeypatch):
    """Do not read a live/ambient contest_account.json during guard tests."""
    monkeypatch.setattr(sg, "_owner_high", lambda: (0.0, None))


@pytest.fixture()
def cfg():
    return TradingConfig()


def _lose(g, n, balance, start=START, at=T0, step_min=60):
    for k in range(n):
        balance -= 4.0
        g.on_trade(-4.0, balance, start, now=at + timedelta(minutes=step_min * k))
    return balance


def test_streak_trips_and_blocks_next_entry(path, cfg):
    g = sg.load_guard(cfg=cfg, path=path)
    assert g.assess(START, START, now=T0)["blocked"] is False
    bal = _lose(g, cfg.survival_guard_loss_streak, START)
    gate = g.assess(bal, START, now=T0 + timedelta(minutes=10))
    assert gate["blocked"] is True
    assert "paused until" in gate["reason"]
    assert gate["pauses"] == 1


def test_block_survives_restart(path, cfg):
    g = sg.load_guard(cfg=cfg, path=path)
    bal = _lose(g, cfg.survival_guard_loss_streak, START)
    # a brand-new process reads the same file — it must NOT forget the pause
    fresh = sg.load_guard(cfg=cfg, path=path)
    gate = fresh.assess(bal, START, now=T0 + timedelta(minutes=5))
    assert gate["blocked"] is True, "a restart forgot an armed pause"
    assert json.loads(path.read_text())["paused_until"] is not None


def _after_pause(g, minutes=1):
    return datetime.fromisoformat(g.state["paused_until"]) + timedelta(minutes=minutes)


def test_cooldown_resets_to_probe_not_latch(path, cfg):
    g = sg.load_guard(cfg=cfg, path=path)
    bal = _lose(g, cfg.survival_guard_loss_streak, START)
    assert g.assess(bal, START, now=T0)["blocked"] is True
    gate = g.assess(bal, START, now=_after_pause(g))
    assert gate["blocked"] is False, "the guard latched shut instead of resetting"
    assert gate["size_multiplier"] == pytest.approx(cfg.survival_guard_probe_fraction)
    assert gate["loss_streak"] == 0


def test_first_win_restores_full_size(path, cfg):
    g = sg.load_guard(cfg=cfg, path=path)
    bal = _lose(g, cfg.survival_guard_loss_streak, START)
    after = _after_pause(g)
    assert g.assess(bal, START, now=after)["size_multiplier"] < 1.0
    g.on_trade(+5.0, bal + 5.0, START, now=after + timedelta(hours=1))
    gate = g.assess(bal + 5.0, START, now=after + timedelta(hours=2))
    assert gate["size_multiplier"] == pytest.approx(1.0)
    assert gate["probe"] is False


def test_drawdown_trip_uses_its_own_cooldown(path, cfg):
    g = sg.load_guard(cfg=cfg, path=path)
    dd_usd = START * cfg.survival_guard_dd_trip_pct / 100.0
    g.on_trade(-dd_usd, START - dd_usd, START, now=T0)
    gate = g.assess(START - dd_usd, START, now=T0 + timedelta(minutes=1))
    assert gate["blocked"] is True
    assert "drawdown" in g.state["pause_reason"]
    st = g.state
    until = datetime.fromisoformat(st["paused_until"])
    assert until == pytest.approx(T0 + timedelta(hours=cfg.survival_guard_dd_cooldown_hours),
                                  abs=timedelta(seconds=1))


def test_winning_trade_never_trips(path, cfg):
    g = sg.load_guard(cfg=cfg, path=path)
    for k in range(10):
        g.on_trade(+3.0, START + 3.0 * (k + 1), START, now=T0 + timedelta(minutes=k))
    gate = g.assess(START + 30.0, START, now=T0 + timedelta(minutes=30))
    assert gate["blocked"] is False
    assert g.state["pauses"] == 0


def test_live_path_is_wired():
    """The guard is only real if the live code calls it."""
    import inspect
    import background_scanner as bs
    import app
    bs_src = inspect.getsource(bs)
    app_src = inspect.getsource(app)
    assert "survival_guard.entry_gate" in bs_src, "entry gate is not on the live path"
    assert "survival_guard as _sgx" in bs_src and "record_close" in bs_src
    assert "survival_guard as _sg_s" in app_src and "record_close" in app_src


def test_cycle_evaluates_guard_every_loop():
    """The guard must be READ per cycle, not only when a signal fires.

    Nov 11: live consulted the guard only inside send_alert, so a pause on a
    quiet tape was evaluated zero times and could not be seen in the log.
    """
    import inspect
    import background_scanner as bs
    src = inspect.getsource(bs)
    assert "survival_guard as _sg_cycle" in src, "no per-cycle guard read"
    assert "SURVIVABILITY GUARD: PAUSED" in src, "a pause is not announced"
    assert "_guard_tag" in src, "the cycle log does not carry the guard state"
    assert 'Next check in 30s' in src and "_guard_tag)" in src, \
        "the guard tag never reaches the cycle line"


def test_live_entry_points_trip_on_a_streak(path, cfg):
    """record_close/entry_gate are the exact functions live calls."""
    bal = START
    for _ in range(cfg.survival_guard_loss_streak):
        bal -= 4.0
        sg.record_close(-4.0, bal, START, cfg=cfg, path=path, now=T0)
    gate = sg.entry_gate({"start_balance": START, "current_balance": bal},
                         cfg=cfg, path=path, now=T0 + timedelta(minutes=10))
    assert gate["blocked"] is True, "the live entry gate did not see the pause"
    assert gate["pauses"] >= 1
    assert json.loads(path.read_text())["paused_until"] is not None


def test_live_entry_points_trip_on_drawdown(path, cfg):
    dd = START * cfg.survival_guard_dd_trip_pct / 100.0
    sg.record_close(-dd, START - dd, START, cfg=cfg, path=path, now=T0)
    gate = sg.entry_gate({"start_balance": START, "current_balance": START - dd},
                         cfg=cfg, path=path, now=T0 + timedelta(minutes=1))
    assert gate["blocked"] is True, "a drawdown trip is invisible to the live gate"
    assert "drawdown" in gate["reason"]


def test_drawdown_from_peak_trips_after_a_win(path, cfg):
    """Dec 27 (Anthony): drawdown is measured from the balance PEAK.

    A win raises the peak; a give-back from that peak trips even while the
    balance is still above the contest start (the old from-start code saw 0%).
    """
    g = sg.load_guard(cfg=cfg, path=path)
    g.on_trade(+100.0, START + 100.0, START, now=T0)
    gate = g.assess(START + 100.0, START, now=T0 + timedelta(minutes=1))
    assert gate["blocked"] is False
    assert gate["peak_balance"] == pytest.approx(START + 100.0)
    # 0.9% of START below the peak = $9; balance 1100-9=1091 is still +9.1% over start
    dd_usd = START * cfg.survival_guard_dd_trip_pct / 100.0
    g.on_trade(-dd_usd, START + 100.0 - dd_usd, START, now=T0 + timedelta(minutes=2))
    gate = g.assess(START + 100.0 - dd_usd, START, now=T0 + timedelta(minutes=3))
    assert gate["blocked"] is True
    assert "drawdown" in gate["reason"]
    assert gate["drawdown_pct"] >= cfg.survival_guard_dd_trip_pct - 1e-6
