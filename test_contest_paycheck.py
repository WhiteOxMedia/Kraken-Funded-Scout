"""THE CONTEST STANDING + PAYCHECK, end to end on the live code paths.

The failure this file exists to catch: the scout grading itself per window
(`window_start * 1.12` / `* 0.97`) or letting the death line ratchet with the
balance, and a paycheck prompt that fires below the line, every cycle, or more
than once per contest.

Drives `background_scanner.contest_paycheck_check` / `contest_standing_text`
and `contest_account.standing` / `reanchor_after_win` for real, with the
account state and the marker file sandboxed in a tmp dir.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

import background_scanner as bs
import contest_account as ca
import contest_watchdog as cw

LIVE_BAL = 9903.91
PUSHES: list[str] = []
RECORD: dict = {}


@pytest.fixture(autouse=True)
def _no_real_push(monkeypatch):
    """No test may dial the real ntfy topic: record the alerts instead."""
    PUSHES.clear()
    RECORD.setdefault("real_send", bs._send_ntfy)
    monkeypatch.setattr(cw, "report_win", lambda **k: {"lessons": [],
                                                       "mistakes": [],
                                                       "playbook": {}})
    monkeypatch.setattr(
        bs, "_send_ntfy",
        lambda text, prio, attempt, tag=None, attach_path=None, title=None:
        PUSHES.append(text))


@pytest.fixture
def env(tmp_path, monkeypatch):
    state = {"tier": 10000, "start_balance": 10000.0,
             "contest_size": 10000.0,
             "current_balance": LIVE_BAL, "contest_id": "live-c1",
             "updated_at": "2026-11-11T00:00:00"}
    sf = tmp_path / "contest_account.json"
    sf.write_text(json.dumps(state), encoding="utf-8")
    hist = tmp_path / "contest_history.jsonl"
    monkeypatch.setattr(ca, "STATE_FILE", sf)
    monkeypatch.setattr(ca, "CONTEST_HISTORY_FILE", hist)

    class _Lk:
        def __enter__(self):
            class _H:
                held = True
            self._h = _H()
            return self._h

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ca, "_StateLock", lambda: _Lk())
    monkeypatch.setattr(ca, "_write_state",
                        lambda s: sf.write_text(json.dumps(s), encoding="utf-8"))
    monkeypatch.setattr(bs, "CONTEST_PAYCHECK_STATE",
                        str(tmp_path / "contest_paycheck_state.json"))
    return sf


def _state(sf: Path) -> dict:
    return json.loads(sf.read_text(encoding="utf-8"))


def test_standing_is_anchored_to_the_contest_start(env):
    st = ca.standing(_state(env))
    assert st["contest_size"] == 10000.0
    assert st["win_line"] == 11200.0          # +12% of the CONTEST start
    assert st["death_line"] == 9700.0         # -3% of the same start
    assert st["current_balance"] == LIVE_BAL
    assert st["won"] is False
    assert st["to_go_usd"] == pytest.approx(1296.09, abs=0.01)
    # $9,903.91 is BELOW the $10,000 start: progress is negative, and the
    # standing must say so rather than clamping to zero
    assert st["progress_pct"] < 0 and st["percent_to_win"] < 0


def test_death_line_does_not_ratchet_with_profit(env):
    s = _state(env)
    for bal in (9700.0, 10300.0, 11199.0, 12000.0):
        s["current_balance"] = bal
        assert ca.standing(s)["death_line"] == 9700.0
        assert ca.standing(s)["win_line"] == 11200.0


def test_live_balance_logs_not_won_and_prompts_nothing(env, caplog):
    caplog.set_level(logging.INFO)
    line = bs.contest_standing_text(_state(env))
    assert "start $10,000.00" in line
    assert "win $11,200.00 (+12%)" in line
    assert "death $9,700.00 (-3%, anchored)" in line
    assert "now $9,903.91" in line
    assert "NOT WON" in line
    assert "PAYCHECK" not in caplog.text
    assert bs.contest_paycheck_check(_state(env))["prompted"] is False
    assert "PAYCHECK" not in caplog.text
    assert PUSHES == []


def test_below_the_line_is_silent(env, caplog):
    caplog.set_level(logging.INFO)
    s = _state(env)
    for bal in (9903.91, 10500.0, 11199.99):
        s["current_balance"] = bal
        assert bs.contest_paycheck_check(s)["prompted"] is False
    assert "PAYCHECK" not in caplog.text
    assert PUSHES == []


def test_crossing_logs_exactly_one_prompt_and_reanchors(env, caplog):
    caplog.set_level(logging.INFO)
    s = _state(env)
    s["current_balance"] = 11200.00
    r = bs.contest_paycheck_check(s)
    assert r["prompted"] is True
    assert caplog.text.count("PAYCHECK: CONTEST WON") == 1
    assert len(PUSHES) == 1                     # the alert actually went out
    assert "TAKE A PAYCHECK" in PUSHES[0]
    assert "11,200.00" in PUSHES[0]
    assert "12,544.00" in PUSHES[0]             # new win line in the alert
    assert "RE-ANCHORED" in caplog.text
    assert "new win $12,544.00" in caplog.text      # +12% of the NEW baseline
    assert "new death $10,864.00" in caplog.text    # -3% of the NEW baseline
    after = _state(env)
    assert after["contest_size"] == 11200.00
    assert after["contest_id"] != "live-c1"
    hist = ca.CONTEST_HISTORY_FILE.read_text(encoding="utf-8").strip().splitlines()
    assert len(hist) == 1
    rec = json.loads(hist[0])
    assert rec["result"] == "won" and rec["final_balance"] == 11200.0
    # the standing AFTER the re-anchor is the new contest, below its own line
    line = bs.contest_standing_text(after)
    assert "start $11,200.00" in line and "win $12,544.00" in line
    # AFTER the re-anchor the standing is the NEW contest and must not claim
    # the win it just took; the standing names the new open window.
    assert "NOT WON" in line and "CONTEST WON" not in line
    assert "to go" in line


def test_one_prompt_per_contest_not_per_cycle(env, caplog):
    caplog.set_level(logging.INFO)
    s = _state(env)
    s["current_balance"] = 11200.00
    bs.contest_paycheck_check(s)
    # every following cycle: the carried state is below the NEW win line
    after = _state(env)
    for bal in (11200.0, 11500.0, 12000.0, 12543.99):
        after["current_balance"] = bal
        assert bs.contest_paycheck_check(after)["prompted"] is False
    assert caplog.text.count("PAYCHECK: CONTEST WON") == 1
    assert len(PUSHES) == 1


def test_marker_blocks_a_duplicate_even_if_reanchor_is_a_noop(env, caplog,
                                                             monkeypatch):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(ca, "reanchor_after_win", lambda s=None: dict(s or {}))
    s = _state(env)
    s["current_balance"] = 11200.00
    first = bs.contest_paycheck_check(s)
    second = bs.contest_paycheck_check(s)
    assert first["prompted"] is True
    assert second["prompted"] is False and second.get("duplicate") is True
    assert caplog.text.count("PAYCHECK: CONTEST WON") == 1
    assert len(PUSHES) == 1


def test_the_next_contest_can_win_again(env, caplog):
    caplog.set_level(logging.INFO)
    s = _state(env)
    s["current_balance"] = 11200.00
    bs.contest_paycheck_check(s)
    after = _state(env)
    after["current_balance"] = 12544.00          # +12% of 11,200
    r = bs.contest_paycheck_check(after)
    assert r["prompted"] is True
    assert caplog.text.count("PAYCHECK: CONTEST WON") == 2
    final = _state(env)
    assert final["contest_size"] == 12544.00
    assert ca.standing(final)["win_line"] == round(12544.0 * 1.12, 2)
    assert ca.standing(final)["death_line"] == round(12544.0 * 0.97, 2)


def test_reanchor_refuses_below_the_win_line(env):
    s = _state(env)
    with pytest.raises(ValueError):
        ca.reanchor_after_win(s)
    assert _state(env)["contest_size"] == 10000.0


# ── THE PUSH IS BEST-EFFORT, AND THE PAYCHECK IS NOT (Nov 11) ──────────
# The original defect: the paycheck went through _push_to_phone, whose
# classifier forwards only BUY / GET OUT text, so the alert was dropped
# before ntfy ever saw it. These pin the direct route and the guarantees
# that must hold whether or not the phone pipe is alive.

def test_paycheck_uses_the_high_priority_ntfy_route(env, monkeypatch):
    calls = []
    monkeypatch.setattr(
        bs, "_send_ntfy",
        lambda text, prio, attempt, tag=None, attach_path=None, title=None:
        calls.append((prio, attempt, tag, title)))
    s = _state(env)
    s["current_balance"] = 11200.00
    assert bs.contest_paycheck_check(s)["prompted"] is True
    assert calls == [("high", "paycheck", "moneybag",
                      "Kraken Scout - CONTEST WON - take a paycheck")]
    # the wording that the BUY/GET OUT classifier would have dropped
    assert not bs._PUSH_SELL_RE.search("contests won take a paycheck")
    assert not bs._PUSH_BUY_RE.search("contests won take a paycheck")


def test_prompt_reanchor_and_marker_survive_a_raising_push(env, caplog,
                                                           monkeypatch):
    caplog.set_level(logging.INFO)

    def _boom(*a, **k):
        raise RuntimeError("ntfy unreachable")

    monkeypatch.setattr(bs, "_send_ntfy", _boom)
    s = _state(env)
    s["current_balance"] = 11200.00
    r = bs.contest_paycheck_check(s)
    assert r["prompted"] is True                 # the prompt stands
    assert "paycheck phone alert failed" in caplog.text
    after = _state(env)
    assert after["contest_size"] == 11200.00    # the re-anchor landed
    marker = json.loads(Path(bs.CONTEST_PAYCHECK_STATE).read_text(encoding="utf-8"))
    assert marker["contest_id"] == "live-c1"     # the dedupe marker landed


def test_prompt_survives_a_refused_push(env, monkeypatch):
    monkeypatch.setattr(bs, "_send_ntfy", lambda *a, **k: False)
    s = _state(env)
    s["current_balance"] = 11200.00
    assert bs.contest_paycheck_check(s)["prompted"] is True
    assert _state(env)["contest_size"] == 11200.00
    marker = json.loads(Path(bs.CONTEST_PAYCHECK_STATE).read_text(encoding="utf-8"))
    assert marker["contest_id"] == "live-c1"


def test_missing_topic_is_loud_at_startup_and_still_prompts(env, caplog,
                                                            monkeypatch):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(bs, "_push_topic", lambda: None)
    monkeypatch.setattr(bs, "_push_no_topic_warned", {"done": False})
    info = bs._push_channel_boot()
    assert info["ok"] is False
    assert "PHONE PUSH DISABLED" in caplog.text
    # exactly once per process, not on every cycle
    caplog.clear()
    bs._push_channel_boot()
    assert "PHONE PUSH DISABLED" not in caplog.text
    # and a crossing still prompts through the REAL sender with no topic
    monkeypatch.setattr(bs, "_send_ntfy", RECORD["real_send"])
    caplog.clear()
    s = _state(env)
    s["current_balance"] = 11200.00
    assert bs.contest_paycheck_check(s)["prompted"] is True
    assert "phone push skipped" in caplog.text
    assert _state(env)["contest_size"] == 11200.00


def test_prompt_survives_a_watchdog_failure(env, caplog, monkeypatch):
    caplog.set_level(logging.INFO)

    def _boom(**k):
        raise RuntimeError("watchdog down")

    monkeypatch.setattr(cw, "report_win", _boom)
    s = _state(env)
    s["current_balance"] = 11200.00
    assert bs.contest_paycheck_check(s)["prompted"] is True
    assert "watchdog contest report failed" in caplog.text
    assert _state(env)["contest_size"] == 11200.00      # re-anchor landed
    assert Path(bs.CONTEST_PAYCHECK_STATE).exists()      # marker landed
