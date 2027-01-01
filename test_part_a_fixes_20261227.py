"""Tests for the Part A fixes (2026-12-27): survival guard, guard log,
exit-check cooldown flag/timezone, racer cooldown log."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import survival_guard as sg

T0 = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
START = 1000.0


def _cfg(**kw):
    base = dict(survival_guard_enabled=True, survival_guard_loss_streak=4,
                survival_guard_cooldown_hours=4.0,
                survival_guard_dd_trip_pct=0.9,
                survival_guard_dd_cooldown_hours=4.0,
                survival_guard_probe_fraction=0.5)
    base.update(kw)
    return SimpleNamespace(**base)


def test_guard_pause_clears_on_clock_not_recovery(tmp_path):
    path = tmp_path / "guard.json"
    cfg = _cfg()
    g = sg.load_guard(cfg=cfg, path=path)
    dd = START * 0.9 / 100.0
    g.on_trade(-dd, START - dd, START, now=T0)
    assert g.assess(START - dd, START, now=T0 + timedelta(minutes=30))["blocked"] is True
    # recovery to the old peak does not clear the pause early
    assert g.assess(START, START, now=T0 + timedelta(hours=1))["blocked"] is True
    # the clock clears it and arms the probe
    gate = g.assess(START, START, now=T0 + timedelta(hours=4, seconds=1))
    assert gate["blocked"] is False
    assert gate["probe"] is True
    assert gate["size_multiplier"] == 0.5
    assert g.state["paused_until"] is None
    # no latch: a clear guard with a later new loss can trip again
    g.on_trade(-dd, START - dd, START, now=T0 + timedelta(hours=5))
    assert g.assess(START - dd, START, now=T0 + timedelta(hours=5, seconds=1))["blocked"] is True


def test_guard_resets_on_new_contest(tmp_path):
    path = tmp_path / "guard.json"
    g = sg.load_guard(cfg=_cfg(), path=path)
    g.on_trade(-9.0, START - 9.0, START, now=T0)
    assert g.assess(START - 9.0, START, now=T0 + timedelta(minutes=1))["blocked"] is True
    new = sg.reset_for_new_contest(10000.0, "contest-2", path=path, reason="new contest")
    assert new["paused_until"] is None and new["loss_streak"] == 0


def test_guard_cycle_log_says_advisory():
    src = Path("background_scanner.py").read_text(encoding="utf-8")
    assert "no fire may be raised" not in src
    assert "entry REFUSED: the guard drives the spend decision" in src.split(
        "SURVIVABILITY GUARD: PAUSED", 1)[1][:400]


def test_exit_cooldown_flag_default_and_aware_time():
    src = Path("background_scanner.py").read_text(encoding="utf-8")
    assert "EXIT_CHECK_COOLDOWN_SKIP_TRAILING = True" in src
    block = src.split("# COOLDOWN: Don't exit-check an asset", 1)[1][:1600]
    assert ".tzinfo" in block
    assert "fromisoformat(str(executed_at)" in block
    assert "_in_exit_cd = True" in block
    assert "if _in_exit_cd:" in src
    assert "trailing stop still checked" in block


def test_racer_cooldown_logs_skip():
    import racer_live as rl
    records = []

    class H(logging.Handler):
        def emit(self, rec):
            records.append(rec.getMessage())

    h = H()
    rl.logger.addHandler(h)
    old = rl.logger.level
    rl.logger.setLevel(logging.INFO)
    try:
        setting = {"filters": {"cooldown_min": 14}}
        state = {"coin_last_entry": {rl._pair_db("SOL/USD"): 1000000}}
        assert rl._cooldown_ok(state, "SOL/USD", 1000000 + 300, setting) is False
        assert any("racer cooldown skip" in m and "SOL" in m for m in records), records
        assert rl._cooldown_ok(state, "SOL/USD", 1000000 + 14 * 60, setting) is True
    finally:
        rl.logger.removeHandler(h)
        rl.logger.setLevel(old)


def main():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for fn in (test_guard_pause_clears_on_clock_not_recovery,
                   test_guard_resets_on_new_contest):
            fn(tmp)
    test_guard_cycle_log_says_advisory()
    test_exit_cooldown_flag_default_and_aware_time()
    test_racer_cooldown_logs_skip()
    print("PART A TESTS PASS")


if __name__ == "__main__":
    main()
