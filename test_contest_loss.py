"""Pins the LOSS side of the live contest (Dec 20).

The first live contest lost on the 1k tier and nothing recorded it: wins wrote
contest_history.jsonl, losses only set standing() to DEAD. These pin the fix:
  - a contest at/below the death line is DEAD
  - the loss is recorded once with its cause, the running win/loss tally is
    updated, and the next contest starts at the TIER's starting amount
  - the scanner's contest_loss_check runs the whole path once, alerts, and
    never restarts a contest twice from a stale caller
  - contest_watchdog.report_loss grades the cause (line crossing, largest
    loss, worst pair, duplicate closes) and persists its playbook
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import background_scanner as bs
import contest_account as ca
import contest_watchdog as cw

PUSHES: list = []


@pytest.fixture(autouse=True)
def _sandbox(tmp_path, monkeypatch):
    PUSHES.clear()
    monkeypatch.setattr(
        bs, "_send_ntfy",
        lambda *a, **k: PUSHES.append(a))
    monkeypatch.setattr(bs, "_arm_death_mandate", lambda s=None: None)
    monkeypatch.setattr(cw, "LOSS_REPORT_FILE",
                        tmp_path / "contest_loss_reports.jsonl")
    monkeypatch.setattr(cw, "LOSS_PLAYBOOK_FILE",
                        tmp_path / "contest_loss_playbook.json")
    try:
        import survival_guard as sg
        monkeypatch.setattr(sg, "reset_for_new_contest",
                            lambda *a, **k: None)
    except Exception:
        pass
    return tmp_path


@pytest.fixture
def env(_sandbox, monkeypatch):
    tmp = _sandbox
    sf = tmp / "contest_account.json"
    hist = tmp / "contest_history.jsonl"
    monkeypatch.setattr(ca, "STATE_FILE", sf)
    monkeypatch.setattr(ca, "STATE_LOCK_FILE", tmp / "contest_account.json.lock")
    monkeypatch.setattr(ca, "CONTEST_HISTORY_FILE", hist)
    monkeypatch.setattr(bs, "CONTEST_PAYCHECK_STATE",
                        str(tmp / "contest_paycheck_state.json"))
    monkeypatch.setattr(bs, "CONTEST_LOSS_STATE",
                        str(tmp / "contest_loss_state.json"))
    monkeypatch.setattr(bs, "CONTEST_TRADES_FILE",
                        str(tmp / "contest_trades.jsonl"))
    sf.write_text(json.dumps({
        "tier": 1000, "contest_size": 1000.0,
        "current_balance": 941.44, "contest_high": 1022.62,
        "contest_high_at": "2026-12-18T09:52:10-07:00",
        "contest_id": "2026-12-11T08:02:30.583799-07:00",
        "updated_at": "2026-12-20T08:56:20-07:00",
    }), encoding="utf-8")
    return sf


def _state(sf: Path) -> dict:
    return json.loads(sf.read_text(encoding="utf-8"))


def _write(sf: Path, **kw) -> dict:
    s = _state(sf)
    s.update(kw)
    sf.write_text(json.dumps(s), encoding="utf-8")
    return s


def _write_closes(env: Path, rows: list[dict]) -> None:
    with open(env.parent / "contest_trades.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def test_standing_is_dead_at_or_below_the_death_line(env):
    for bal in (970.0, 965.0, 941.44):
        st = ca.standing(_write(env, current_balance=bal))
        assert st["result"] == "DEAD"
        assert st["survived"] is False
        assert st["death_line"] == 970.0


def test_death_is_a_touch_not_only_the_spot_balance(env):
    _write(env, current_balance=990.0, contest_low=965.0)
    st = ca.standing()
    assert st["result"] == "DEAD" and st["dead_on_touch"] is True
    out = ca.score_loss_and_restart(cause="touched the line, then bounced")
    assert out["lost"]["result"] == "lost"
    assert out["new"]["current_balance"] == 1000.0


def test_loss_records_cause_tally_and_restarts_at_tier_start(env):
    out = ca.score_loss_and_restart(cause="ZEC full-size stop blew the line",
                                    detail={"days": 9.0, "fees_usd": 7.73})
    rows = [json.loads(x) for x in
            env.with_name("contest_history.jsonl").read_text(
                encoding="utf-8").splitlines() if x]
    assert len(rows) == 1
    rec = rows[0]
    assert rec["result"] == "lost"
    assert rec["cause"] == "ZEC full-size stop blew the line"
    assert rec["final_balance"] == 941.44
    assert rec["death_line"] == 970.0
    assert rec["contest_size"] == 1000.0
    assert rec["fees_usd"] == 7.73
    new = out["new"]
    assert new["tier"] == 1000
    assert new["current_balance"] == 1000.0
    assert new["contest_size"] == 1000.0
    assert new["contest_id"] != rec["contest_id"]
    cur = _state(env)
    assert cur["current_balance"] == 1000.0
    sel = json.loads(env.with_name("contest_selection.json").read_text(
        encoding="utf-8"))
    assert sel["contest_id"] == new["contest_id"]
    assert out["tally"]["wins"] == 0 and out["tally"]["losses"] == 1
    assert out["tally"]["last"]["result"] == "lost"
    tf = env.with_name("contest_tally.json")
    assert json.loads(tf.read_text(encoding="utf-8"))["losses"] == 1


@pytest.mark.parametrize("tier,start", [
    (1000, 1000.0), (10000, 10000.0), (25000, 25000.0), (100000, 100000.0)])
def test_each_tier_restarts_from_its_own_starting_point(env, tier, start):
    _write(env, tier=tier, contest_size=start,
           current_balance=start * 0.96, contest_high=start * 1.02)
    out = ca.score_loss_and_restart(cause="test")
    new = out["new"]
    assert new["tier"] == tier
    assert new["current_balance"] == start
    assert new["contest_size"] == start
    assert out["lost"]["tier"] == tier
    assert out["lost"]["death_line"] == round(start * 0.97, 2)


def test_score_loss_refuses_a_contest_above_the_line(env):
    _write(env, current_balance=990.0)
    with pytest.raises(ValueError):
        ca.score_loss_and_restart(cause="nope")
    assert not env.with_name("contest_history.jsonl").exists()
    assert _state(env)["current_balance"] == 990.0


def test_tally_counts_wins_and_losses_by_tier(env):
    hist = env.with_name("contest_history.jsonl")
    rows = [
        {"contest_id": "a", "tier": 1000, "result": "won",
         "final_balance": 1120.0, "contest_size": 1000.0},
        {"contest_id": "b", "tier": 1000, "result": "lost",
         "final_balance": 970.0, "contest_size": 1000.0},
        {"contest_id": "c", "tier": 10000, "result": "lost",
         "final_balance": 9650.0, "contest_size": 10000.0},
        {"contest_id": "d", "tier": 10000, "result": "won",
         "final_balance": 11200.0, "contest_size": 10000.0},
    ]
    hist.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                    encoding="utf-8")
    t = ca.tally()
    assert t["contests"] == 4 and t["wins"] == 2 and t["losses"] == 2
    assert t["win_rate"] == 50.0
    assert t["by_tier"]["1000"] == {"wins": 1, "losses": 1}
    assert t["by_tier"]["10000"] == {"wins": 1, "losses": 1}
    assert t["last_result"] == "won"
    assert t["streak"] == {"result": "won", "count": 1}


def test_loss_check_records_once_alerts_and_restarts(env, caplog):
    import logging
    caplog.set_level(logging.WARNING)
    closes = [
        {"sold_at": "2026-12-11T08:10:00-07:00", "pair": "JUP/USD",
         "entry": 1.0, "exit": 1.0, "size": 10.0, "pnl_net": 18.48,
         "balance_after": 1018.48, "closed_by": "getout", "setup": {}},
        {"sold_at": "2026-12-20T07:02:00-07:00", "pair": "ZEC/USD",
         "entry": 706.02, "exit": 687.76, "size": 1000.0, "pnl_net": -26.66,
         "balance_after": 991.82, "closed_by": "getout", "setup": {}},
        {"sold_at": "2026-12-20T08:46:00-07:00", "pair": "ZEC/USD",
         "entry": 706.02, "exit": 670.72, "size": 1000.0,
         "pnl_net": -50.4, "balance_after": 941.42,
         "closed_by": "racer_stop", "setup": None},
    ]
    _write_closes(env, closes)
    r = bs.contest_loss_check()
    assert r["recorded"] is True and r["lost"] is True
    assert "CONTEST LOST" in caplog.text
    assert "CONTEST RESTARTED AT TIER START" in caplog.text
    assert "ZEC/USD" in r["cause"]
    assert len(PUSHES) == 1
    hist = [json.loads(x) for x in
            env.with_name("contest_history.jsonl").read_text(
                encoding="utf-8").splitlines() if x]
    assert len(hist) == 1 and hist[0]["result"] == "lost"
    assert "ZEC/USD" in hist[0]["cause"]
    assert hist[0]["duplicate_closes"]
    assert _state(env)["current_balance"] == 1000.0
    # second call on the fresh contest does nothing and sends nothing
    r2 = bs.contest_loss_check()
    assert r2["recorded"] is False and r2["lost"] is False
    assert len(PUSHES) == 1
    assert len([json.loads(x) for x in
                env.with_name("contest_history.jsonl").read_text(
                    encoding="utf-8").splitlines() if x]) == 1


def test_loss_check_ignores_a_stale_caller_after_restart(env):
    old = _state(env)
    bs.contest_loss_check()
    after = _state(env)
    assert after["contest_id"] != old["contest_id"]
    again = bs.contest_loss_check(old)
    assert again.get("duplicate") is True
    assert _state(env)["contest_id"] == after["contest_id"]


def test_win_then_loss_tally_and_reanchor_keeps_history(env):
    _write(env, current_balance=1120.0)
    ca.reanchor_after_win()
    assert ca.tally()["wins"] == 1
    _write(env, current_balance=900.0)
    out = ca.score_loss_and_restart(cause="second contest fell")
    t = out["tally"]
    assert t["wins"] == 1 and t["losses"] == 1
    assert t["contests"] == 2
    assert t["last_result"] == "lost"
    assert t["by_tier"]["1000"] == {"wins": 1, "losses": 1}


def test_report_loss_grades_the_cause_and_playbook(tmp_path):
    t0 = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    lost = t0 + timedelta(days=9)
    rows = [
        {"sold_at": (t0 + timedelta(hours=1)).isoformat(),
         "pair": "JUP/USD", "entry": 1.0, "exit": 1.001, "size": 10.0,
         "pnl_net": 18.48, "pnl_gross": 18.49, "cost_rt": 0.01,
         "balance_after": 1018.48, "closed_by": "getout",
         "exit_reason": "TAKE IT", "held_min": "15",
         "setup": {"route": "champion", "tide": "FLAT"}},
        {"sold_at": (lost - timedelta(minutes=30)).isoformat(),
         "pair": "ZEC/USD", "entry": 706.02, "exit": 687.76, "size": 1000.0,
         "pnl_net": -26.66, "pnl_gross": -25.86, "cost_rt": 0.8,
         "balance_after": 991.82, "closed_by": "getout",
         "exit_reason": "STOPPED OUT", "held_min": "8",
         "setup": {}},
        {"sold_at": (lost - timedelta(hours=1)).isoformat(),
         "pair": "ZEC/USD", "entry": 706.02, "exit": 670.72, "size": 1000.0,
         "pnl_net": -50.4, "pnl_gross": -50.0, "cost_rt": 0.4,
         "balance_after": 941.42, "closed_by": "racer_stop",
         "exit_reason": "racer_live stop sell pushed; fill from push price",
         "held_min": "113", "setup": None},
    ]
    # chronological order for the crossing walk
    rows = [rows[0], rows[1], rows[2]]
    rp = tmp_path / "reports.jsonl"
    pp = tmp_path / "playbook.json"
    rec = cw.report_loss(
        contest_id=t0.isoformat(), tier=1000, start_balance=1000.0,
        final_balance=941.42, contest_high=1022.62, death_line=970.0,
        lost_at=lost.isoformat(), closes=rows,
        report_path=rp, playbook_path=pp)
    assert rec["result"] == "lost"
    assert rec["loss_pct"] == pytest.approx(-5.858, abs=0.01)
    assert rec["cause"]["crossed_by"]["pair"] == "ZEC/USD"
    assert rec["cause"]["crossed_by"]["closed_by"] == "racer_stop"
    assert rec["cause"]["largest_loss"]["pnl_net"] == -50.4
    assert rec["cause"]["duplicate_closes"][0]["pair"] == "ZEC/USD"
    assert rec["cause"]["duplicate_closes"][0]["closes"] == 2
    assert "POSSIBLE DOUBLE COUNT" in rec["cause"]["summary"]
    assert "ZEC/USD" in rec["cause"]["summary"]
    assert rec["fees_usd"] == pytest.approx(1.21)
    assert rec["lessons"] and rec["mistakes"]
    assert "contest" in cw.report_text(rec)
    assert "LOST" in cw.report_text(rec)
    assert rp.exists() and pp.exists()
    pb = json.loads(pp.read_text(encoding="utf-8"))
    assert pb["contests"] == 1
    assert pb["double_count_contests"] == 1
    assert pb["most_common_loss_pair"] == "ZEC/USD"
    assert cw.load_loss_reports(rp)[0]["result"] == "lost"


def test_scanner_calls_loss_check_every_cycle():
    src = Path(__file__).resolve().parent.joinpath("background_scanner.py").read_text(
        encoding="utf-8")
    assert src.count("contest_loss_check()") >= 2
