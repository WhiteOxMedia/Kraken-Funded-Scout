"""Unit tests for the six live contest rules and every switch (Dec 29).

Run: python -X utf8 -m pytest test_contest_rules6.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import contest_rules6 as r6


@pytest.fixture()
def env(tmp_path, monkeypatch):
    console = tmp_path / "console_state.json"
    console.write_text(json.dumps({}), encoding="utf-8")
    journal = tmp_path / "contest_rules6_journal.jsonl"
    state = tmp_path / "contest_rules6_state.json"
    watch = tmp_path / "contest_watch.json"
    racer = tmp_path / "racer_live_state.json"
    db = tmp_path / "ohlcv_cache.db"
    monkeypatch.setenv("SCOUT_CONSOLE_STATE", str(console))
    monkeypatch.setenv("SCOUT_RULES6_JOURNAL", str(journal))
    monkeypatch.setenv("SCOUT_RULES6_STATE", str(state))
    monkeypatch.setenv("SCOUT_CONTEST_WATCH_FILE", str(watch))
    monkeypatch.setenv("SCOUT_RACER_STATE_FILE", str(racer))
    monkeypatch.setenv("SCOUT_DB_PATH", str(db))
    # Keep rule 5 deterministic: the live coin matrix and BTC cache are
    # isolated by default (a good coin, BTC trend up).
    import overwatch_percoin as _op
    monkeypatch.setattr(_op, "stats_for_coin",
                        lambda pair: {"coin": r6._coin_of(pair), "judged": 0,
                                      "wins": 0, "stops": 0, "outcomes": []})
    monkeypatch.setattr(r6, "btc_1h_trend_down",
                        lambda now=None: {"available": True, "down": False,
                                          "ema20": 2.0, "ema50": 1.0,
                                          "reason": "test"})

    def set_switches(**kw):
        doc = json.loads(console.read_text(encoding="utf-8"))
        doc.update(kw)
        console.write_text(json.dumps(doc), encoding="utf-8")

    return {"console": console, "journal": journal, "state": state,
            "watch": watch, "racer": racer, "db": db, "set": set_switches}


def journal_rows(env):
    p: Path = env["journal"]
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_default_switches_are_all_on_and_six_keys(env):
    sw = r6.switches()
    assert sw == {1: True, 2: True, 3: True, 4: True, 5: True, 6: True}
    st = r6.switch_status()
    assert len(st) == 6
    assert all(x["on"] for x in st)
    assert [x["key"] for x in st] == [
        "rule1_cushion_on", "rule2_coast_on", "rule3_breakeven_on",
        "rule4_streak_on", "rule5_filter_on", "rule6_one_open_on"]


def test_rule1_cushion_sizing_on_and_off(env):
    # equity 1000, floor 970 -> cushion 30, budget 6; stop 2.9% -> max 206.9
    d = r6.cushion_size(1000.0, 970.0, 0.029, 500.0)
    assert d["cushion"] == pytest.approx(30.0)
    assert d["risk_budget"] == pytest.approx(6.0)
    assert d["size"] == pytest.approx(6.0 / 0.029)
    assert d["action"] == "cut"
    # never raises a smaller existing cap
    assert r6.cushion_size(1000.0, 970.0, 0.029, 100.0)["size"] == pytest.approx(100.0)
    # at the floor -> zero size
    assert r6.cushion_size(970.0, 970.0, 0.029, 500.0)["size"] == 0.0

    out = r6.apply_entry_sizing(path="racer", pair="SOL/USD", trade_id="T1",
                                equity=1000.0, floor=970.0, target=1120.0,
                                goal_pct=5.0, stop_pct=2.9, size=500.0)
    assert out["size"] == pytest.approx(6.0 / 0.029)
    rows = [r for r in journal_rows(env) if r["rule"] == 1]
    assert rows and rows[0]["action"] == "size" and rows[0]["decision"] == "cut"
    assert rows[0]["inputs"]["cushion"] == pytest.approx(30.0)

    env["console"].write_text(json.dumps({"rule1_cushion_on": False}), encoding="utf-8")
    off = r6.apply_entry_sizing(path="racer", pair="SOL/USD", trade_id="T2",
                                equity=1000.0, floor=970.0, target=1120.0,
                                goal_pct=5.0, stop_pct=2.9, size=500.0)
    assert off["size"] == pytest.approx(500.0)
    assert off["rule1"] is None


def test_rule2_coast_to_finish_on_and_off(env):
    # 1080 * 1.05 = 1134 >= 1120 target: need 40 -> 40/0.05 = 800 max
    d = r6.coast_size(1080.0, 1120.0, 0.05, 1000.0)
    assert d["close_enough"] is True
    assert d["size"] == pytest.approx(800.0)
    assert d["action"] == "coast"
    # not close enough: unchanged
    assert r6.coast_size(1000.0, 1120.0, 0.05, 1000.0)["size"] == pytest.approx(1000.0)

    out = r6.apply_entry_sizing(path="scanner", pair="BTC/USD", trade_id="P1",
                                equity=1100.0, floor=1067.0, target=1120.0,
                                goal_pct=5.0, stop_pct=2.9, size=1000.0)
    # rule1: 0.20*(33)/0.029 = 227.6; rule2: 20/0.05 = 400 -> 227.6 kept
    assert out["size"] == pytest.approx(0.20 * 33.0 / 0.029)

    env["set"](rule2_coast_on=False, rule1_cushion_on=False)
    off = r6.apply_entry_sizing(path="scanner", pair="BTC/USD", trade_id="P2",
                                equity=1100.0, floor=1067.0, target=1120.0,
                                goal_pct=5.0, stop_pct=2.9, size=1000.0)
    assert off["size"] == pytest.approx(1000.0)
    assert off["rule2"] is None


def test_rule3_breakeven_stop_move_monotonic_and_switch(env):
    # below +2.5% -> no move
    assert r6.breakeven_stop_update(100.0, 102.49)["moved"] is False
    res = r6.breakeven_stop_update(100.0, 102.5, 97.1, path="scanner",
                                   pair="SOL/USD", trade_id="T3")
    assert res["moved"] is True
    assert res["stop_px"] == pytest.approx(100.34)
    # never lower an existing higher stop
    res2 = r6.breakeven_stop_update(100.0, 103.0, 101.0)
    assert res2["moved"] is False
    assert res2["action"] == "already_at_or_above"

    rows = [r for r in journal_rows(env) if r["rule"] == 3]
    assert len(rows) == 1
    assert rows[0]["inputs"]["new_stop_px"] == pytest.approx(100.34)
    assert rows[0]["inputs"]["trigger_pct"] == pytest.approx(2.5)

    env["set"](rule3_breakeven_on=False)
    w = {"entry": 100.0, "stop_pct": 2.9}
    out = r6.scanner_breakeven_update(w, pair="SOL/USD", entry=100.0,
                                      high=104.0, trade_id="T4")
    assert out["moved"] is False
    assert "be_stop_px" not in w


def test_rule4_losing_streak_pause_paper_track_resume_and_switch(env):
    # two stop exits in a row -> paused
    a = r6.record_exit(path="racer", pair="SOL/USD", closed_by="stop",
                       trade_id="T1", pnl_net=-5.0)
    assert a["paused"] is False and a["stop_streak"] == 1
    b = r6.record_exit(path="scanner", pair="ETH/USD",
                       reason="STOPPED OUT — down $5", trade_id="T2",
                       pnl_net=-4.0)
    assert b["paused"] is True and b["stop_streak"] == 2
    rows = [r for r in journal_rows(env) if r["rule"] == 4]
    assert any(r["decision"] == "pause_real_entries_paper_track_next_picks" for r in rows)

    # paused: real entry blocked, pick paper-tracked
    g = r6.entry_gate(path="racer", pair="SOL/USD", price=100.0,
                      goal_pct=5.0, stop_pct=2.9, hold_min=240.0,
                      trade_id="T3")
    assert g["allowed"] is False and g["rule"] == 4
    assert g["paper_tracked"] is True
    st = json.loads(env["state"].read_text(encoding="utf-8"))
    assert len([p for p in st["paper_picks"] if p["status"] == "open"]) == 1

    # paper pick below goal stays paused
    t1 = r6.tick_paper_picks({"SOL/USD": {"high": 104.0, "low": 99.0, "last": 103.0}},
                             now=st["paper_picks"][-1]["picked_ts"] + 60)
    assert t1["paused"] is True
    # paper pick hits goal -> resume real entries
    t2 = r6.tick_paper_picks({"SOL/USD": {"high": 105.0, "low": 100.0, "last": 105.0}},
                             now=st["paper_picks"][-1]["picked_ts"] + 120)
    assert t2["paused"] is False
    assert t2["stop_streak"] == 0
    g2 = r6.entry_gate(path="racer", pair="SOL/USD", price=100.0,
                       goal_pct=5.0, stop_pct=2.9, hold_min=240.0,
                       trade_id="T4")
    assert g2["allowed"] is True
    assert any(r["decision"] == "resume_real_entries_paper_hit_goal"
               for r in journal_rows(env) if r["rule"] == 4)

    # switch OFF: stops do not pause; entries are not blocked or paper-tracked
    env["state"].unlink()
    env["set"](rule4_streak_on=False)
    for i in range(2):
        r = r6.record_exit(path="racer", pair="ETH/USD", closed_by="stop",
                           trade_id=f"X{i}")
        assert r["paused"] is False and r["enabled"] is False
    g3 = r6.entry_gate(path="racer", pair="ETH/USD", price=100.0,
                       goal_pct=5.0, stop_pct=2.9, hold_min=240.0,
                       trade_id="T5")
    assert g3["allowed"] is True
    _st_off = json.loads(env["state"].read_text(encoding="utf-8"))
    assert _st_off["paused"] is False
    assert _st_off["paper_picks"] == []


def test_rule5_coin_matrix_and_btc_filter_and_switch(env, monkeypatch):
    # pure rule: 5+ judged, losses > wins -> poor
    assert r6.is_coin_poor({"judged": 4, "wins": 0, "stops": 4})["poor"] is False
    assert r6.is_coin_poor({"judged": 5, "wins": 1, "stops": 4})["poor"] is True
    assert r6.is_coin_poor({"judged": 5, "wins": 3, "stops": 2})["poor"] is False

    # poor coin blocks entry
    monkeypatch.setattr(r6, "coin_matrix_stats",
                        lambda pair: {"coin": "PNUT", "judged": 6, "wins": 1,
                                      "stops": 5, "outcomes": ["stop"] * 4 + ["win"]})
    g = r6.entry_gate(path="scanner", pair="PNUT/USD", price=1.0,
                      goal_pct=5.0, stop_pct=2.9, trade_id="P1")
    assert g["allowed"] is False and g["rule"] == 5
    rows = [r for r in journal_rows(env) if r["rule"] == 5]
    assert rows[-1]["decision"] == "skip_poor_coin"
    assert rows[-1]["inputs"]["judged"] == 6

    # good coin but BTC 1h down -> blocked
    monkeypatch.setattr(r6, "coin_matrix_stats",
                        lambda pair: {"coin": "SOL", "judged": 8,
                                      "wins": 5, "stops": 3,
                                      "outcomes": ["win"] * 5})
    monkeypatch.setattr(r6, "btc_1h_trend_down",
                        lambda now=None: {"available": True, "down": True,
                                          "ema20": 1.0, "ema50": 2.0,
                                          "reason": "EMA20 < EMA50"})
    g2 = r6.entry_gate(path="racer", pair="SOL/USD", price=100.0,
                       goal_pct=5.0, stop_pct=2.9, trade_id="P2")
    assert g2["allowed"] is False and g2["rule"] == 5
    assert any(r["decision"] == "skip_btc_1h_down"
               for r in journal_rows(env) if r["rule"] == 5)

    # switch OFF: both filters stand down
    env["set"](rule5_filter_on=False)
    g3 = r6.entry_gate(path="racer", pair="PNUT/USD", price=1.0,
                       goal_pct=5.0, stop_pct=2.9, trade_id="P3")
    assert g3["allowed"] is True

    # pure BTC trend helper
    up = [100.0 + i * 0.5 for i in range(60)]
    dn = [100.0 - i * 0.5 for i in range(60)]
    assert r6.btc_trend_from_hourly(up)["down"] is False
    assert r6.btc_trend_from_hourly(dn)["down"] is True
    assert r6.btc_trend_from_hourly(up[:10])["available"] is False


def test_rule6_one_open_across_scanner_and_racer_and_switch(env):
    # one racer open trade in racer_live_state.json
    env["racer"].write_text(json.dumps({"open": [
        {"trade_id": "BUY:SOL-1", "pair": "SOL/USD", "entry_ts": 1}]}),
        encoding="utf-8")
    # matching racer watch row is the same trade, not a second one
    env["watch"].write_text(json.dumps({"SOL/USD": {
        "entry": 100.0, "size": 50.0, "source": "racer",
        "racer_trade_id": "BUY:SOL-1"}}), encoding="utf-8")
    assert r6.open_trade_count() == 1
    g = r6.entry_gate(path="scanner", pair="ETH/USD", price=10.0,
                      goal_pct=5.0, stop_pct=2.9, trade_id="P1")
    assert g["allowed"] is False and g["rule"] == 6
    rows = [r for r in journal_rows(env) if r["rule"] == 6]
    assert rows[-1]["decision"] == "skip_one_open"
    assert rows[-1]["inputs"]["open_count"] == 1

    # a pending pick row does not count as an open trade
    env["racer"].write_text(json.dumps({"open": []}), encoding="utf-8")
    env["watch"].write_text(json.dumps({"ETH/USD": {
        "entry": 10.0, "size": 100.0, "pick_pending": True}}), encoding="utf-8")
    assert r6.open_trade_count() == 0
    assert r6.entry_gate(path="racer", pair="ETH/USD", price=10.0,
                         goal_pct=5.0, stop_pct=2.9,
                         trade_id="P2")["allowed"] is True

    # a pending BUY confirming its own push ignores its own watch row
    env["racer"].write_text(json.dumps({"open": []}), encoding="utf-8")
    env["watch"].write_text(json.dumps({"SOL/USD": {
        "entry": 100.0, "size": 50.0, "source": "scanner"}}),
        encoding="utf-8")
    assert r6.open_trade_count() == 1
    assert r6.open_trade_count(ignore_watch_pair="SOL/USD") == 0
    assert r6.entry_gate(path="scanner_push", pair="SOL/USD", price=100.0,
                         goal_pct=5.0, stop_pct=2.9, trade_id="P9",
                         ignore_watch_pair="SOL/USD")["allowed"] is True
    # but a real racer open on the same pair still counts
    env["racer"].write_text(json.dumps({"open": [
        {"trade_id": "BUY:SOL-3", "pair": "SOL/USD", "entry_ts": 3}]}),
        encoding="utf-8")
    assert r6.open_trade_count(ignore_watch_pair="SOL/USD") == 1

    # switch OFF: open trade no longer blocks
    env["racer"].write_text(json.dumps({"open": [
        {"trade_id": "BUY:SOL-2", "pair": "SOL/USD", "entry_ts": 2}]}),
        encoding="utf-8")
    env["set"](rule6_one_open_on=False)
    assert r6.entry_gate(path="racer", pair="ETH/USD", price=10.0,
                         goal_pct=5.0, stop_pct=2.9,
                         trade_id="P3")["allowed"] is True


def test_coin_matrix_stats_uses_live_stats_for_coin(env, monkeypatch):
    import overwatch_percoin as op
    monkeypatch.setattr(op, "stats_for_coin",
                        lambda pair: {"coin": "PNUT", "judged": 7,
                                      "wins": 2, "stops": 5,
                                      "outcomes": ["stop"] * 5 + ["win"] * 2})
    st = r6.coin_matrix_stats("PNUTUSD")
    assert st["judged"] == 7 and st["wins"] == 2
    v = r6.is_coin_poor(st)
    assert v["poor"] is True


def test_scanner_hard_stop_uses_break_even_stop_instantly(env):
    import background_scanner as bs
    w = {"entry": 100.0, "size": 1000.0, "be_stop_px": 100.34}
    hit, reason = bs._hard_stop_breached(w, 100.33)
    assert hit is True and "BREAK-EVEN STOP" in reason
    hit2, _ = bs._hard_stop_breached(w, 100.35)
    assert hit2 is False


def test_journal_rows_have_hindsight_fields(env):
    r6.apply_entry_sizing(path="scanner", pair="SOL/USD", trade_id="T9",
                          equity=1000.0, floor=970.0, target=1120.0,
                          goal_pct=5.0, stop_pct=2.9, size=500.0)
    rows = journal_rows(env)
    assert rows
    for r in rows:
        assert {"ts", "rule", "rule_name", "action", "path", "pair",
                "trade_id", "inputs", "decision"} <= set(r)
        assert isinstance(r["inputs"], dict) and len(r["inputs"]) > 0
