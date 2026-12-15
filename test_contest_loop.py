"""Pins for the unattended day loop: idempotence, persisted streak, hard risk."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

import contest_account as ca
import contest_loop as cl
import contest_replay as cr


def _tape(days, rets, stop=2.5):
    out = []
    for i, vals in enumerate(rets):
        d = (date(2026, 11, 1) + timedelta(days=i)).isoformat()
        out.append({"date": d, "fills": [
            cl._fill(d, j, f"T{j}/USD", ret, stop, "test", "test")
            for j, ret in enumerate(vals)]})
    return out


def test_hard_death_sizing_cannot_cross_the_line():
    """The sizing expression itself is the block, not an after-the-fact check."""
    start = 10_000.0
    death = start * 0.97
    for bal in (9_700.01, 9_710.0, 9_850.0, 10_000.0, 12_000.0):
        for stop in (0.5, 2.5, 10.0, 100.0):
            spend = ca.hard_death_entry_usd(bal, start, stop, size_frac=1.0)
            loss_pct = min(100.0, max(stop, 0.5) + ca.COST_ROUNDTRIP_PCT)
            worst = spend * loss_pct / 100.0
            assert spend <= bal
            assert worst <= (bal - death) * ca.RISK_PER_TRADE_FRAC + 1e-9


def test_hard_death_sizing_is_exactly_zero_at_the_line():
    assert ca.hard_death_entry_usd(9_700.0, 10_000.0, 2.5, 1.0) == 0.0
    assert ca.hard_death_entry_usd(9_500.0, 10_000.0, 100.0, 1.0) == 0.0


def test_hard_sizing_is_zero_at_or_below_the_safety_floor():
    floor = 10_000.0 * cl.SAFETY_BUFFER_FRAC / 100.0
    assert floor == 250.0
    for bal in (9_700.0, 9_749.99, 9_750.0):
        assert ca.hard_death_entry_usd(
            bal, 10_000.0, 2.5, 1.0, min_buffer_usd=floor) == 0.0
    assert ca.hard_death_entry_usd(
        9_950.01, 10_000.0, 2.5, 1.0, min_buffer_usd=floor) > 0.0
    assert ca.hard_death_entry_usd(
        10_000.0, 10_000.0, 2.5, 1.0, halted=True) == 0.0


def test_no_daily_budget_still_keeps_the_death_line(tmp_path):
    """A loss deluge is not stopped by a daily budget; it still cannot die."""
    tape = _tape(["losses"], [[-3.0] * 80])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape[0]["date"])
    day = loop.run(tape)[0]
    assert day["balance"] > 9_700.0
    assert day["death_margin_usd"] >= 145.0
    assert all(s.get("why") not in ("day loss budget", "budget cap")
               for s in day["risk_skips"])
    assert loop.report()["breaches"] == []


def test_grade_and_streak_survive_restart_without_duplicate_closes(tmp_path):
    tape = _tape(["up", "up", "up"], [[2.0], [2.0], [2.0]])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape[0]["date"])
    loop.run(tape)
    rep = loop.report()
    assert rep["green_days"] == 3
    assert rep["current_streak"] == 3
    assert rep["max_streak"] == 3
    closes = len(loop.state["closes"])
    day_rows = [dict(d) for d in loop.state["days"]]

    # A new process object re-reads the same state and replays the same tape.
    again = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    again.run(tape)
    assert len(again.state["closes"]) == closes
    assert again.state["days"] == day_rows

    # Even a changed tape cannot re-grade or re-apply a saved date.
    changed = _tape(["up", "up", "up"], [[2.0], [50.0], [2.0]])
    again.run(changed)
    assert len(again.state["closes"]) == closes
    assert again.state["days"] == day_rows


def test_halted_day_has_zero_fills_and_halt_survives_restart(tmp_path):
    """A multi-day streak, a floor crossing, and a sticky HALTED day."""
    tape = _tape(
        ["up1", "up2", "up3", "loss", "halted", "still-halted"],
        [[2.0], [2.0], [2.0], [-3.0] * 80, [2.0], [2.0]])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape[0]["date"])
    loop.run(tape[:4])
    assert loop.state["days"][2]["streak_days"] == 3
    assert loop.state["halted"] is True
    assert loop.state["halted_at"] == tape[3]["date"]

    before_closes = len(loop.state["closes"])
    # A fresh process reads the halt and the saved multi-day history.
    again = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    again.run(tape)
    rep = again.report()
    assert len(again.state["closes"]) == before_closes
    assert again.state["days"][2]["streak_days"] == 3
    assert rep["halted"] is True
    assert rep["halted_days"] == 2
    assert rep["halted_fills"] == 0
    for day in rep["days"][-2:]:
        assert day["status"] == "HALTED"
        assert day["fills"] == 0
        assert day["closed"] == 0

    # Even a profitable tape cannot resume risk after a restart.
    day7 = (date(2026, 11, 1) + timedelta(days=6)).isoformat()
    again.run([{"date": day7, "fills": [
        cl._fill(day7, 0, "AFTER/USD", 50.0, 2.5, "test", "test")]}])
    assert again.state["halted"] is True
    assert len(again.state["closes"]) == before_closes


def test_every_graded_day_matches_the_two_condition_rule(tmp_path):
    tape = _tape(["up", "down", "up"],
                 [[2.0], [-2.0], [1.5]])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape[0]["date"])
    loop.run(tape)
    rep = loop.report()
    assert rep["grade_mismatches"] == []
    for day in rep["days"]:
        if day["prior_close_balance"] is None or not day["fills"]:
            continue
        expected = day["balance"] > day["prior_close_balance"]
        assert bool(day["green"]) is bool(expected)


def test_under_floor_day_is_halted_with_zero_fills(tmp_path):
    """The day starts below the floor: no fill may be booked."""
    tape = _tape(["under-floor"], [[2.0]])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape[0]["date"])
    loop.state["current_balance"] = 9_799.99
    loop._persist()
    day = loop.run(tape)[0]
    assert day["status"] == "HALTED"
    assert day["fills"] == 0
    assert day["closed"] == 0
    assert day["halted"] is True
    rep = loop.report()
    assert rep["halted_days"] == 1
    assert rep["halted_fills"] == 0


def _go_big_tape(day, rets, supported=True):
    return {"date": day, "fills": [
        {**cl._fill(day, j, f"GB{j}/USD", ret, 2.5, "test", "go-big"),
         "go_big": True, "go_big_supported": supported}
        for j, ret in enumerate(rets)]}


def test_go_big_puts_the_whole_balance_in_and_takes_five_percent(tmp_path):
    """A fresh qualified call risks the account and books the 5% take."""
    tape = _go_big_tape("2026-11-01", [5.0, 5.0])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape["date"])
    day = loop.run([tape])[0]
    assert day["fills"] == 2
    assert [c["spend"] for c in day["closes"]] == [10_000.0, 10_500.0]
    assert [c["pnl_net"] for c in day["closes"]] == [500.0, 500.0]
    assert all(c["take_usd"] == 500.0 and c["stop_usd"] == 100.0
               for c in day["closes"])
    assert all(c["exit_kind"] == "take" for c in day["closes"])
    rep = loop.report()
    assert rep["go_big_fills"] == 2
    assert rep["go_big_takes"] == 2
    assert rep["go_big_stops"] == 0
    assert rep["go_big_pnl_net"] == 1_000.0
    assert day["balance"] == 11_000.0


def test_go_big_hard_one_percent_stop_caps_every_loss(tmp_path):
    tape = _go_big_tape("2026-11-01", [-5.0])
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape["date"])
    day = loop.run([tape])[0]
    assert [c["pnl_net"] for c in day["closes"]] == [-100.0]
    assert day["closes"][0]["exit_kind"] == "stop"
    assert day["balance"] == 9_900.0
    assert day["death_margin_usd"] == 200.0
    assert loop.report()["go_big_stops"] == 1


def test_go_big_stop_label_uses_replay_cause_not_rounded_pnl(tmp_path):
    """A -$99.999 stop rounded to -$100 must not be reported as momentum."""
    day_s = "2026-11-01"
    fill = {**cl._fill(day_s, 0, "GB/USD", -0.999999, 2.5,
                       "test", "go-big"),
            "go_big": True, "replay_exit_kind": "stop"}
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, day_s)
    day = loop.run([{"date": day_s, "fills": [fill]}])[0]
    close = day["closes"][0]
    assert close["pnl_net"] == -100.0
    assert close["exit_kind"] == "stop"
    rep = loop.report()
    assert rep["go_big_stops"] == 1
    assert rep["go_big_momentum_exits"] == 0


def test_go_big_replay_stops_on_the_entry_bar_not_at_the_next_open():
    """The stop is live immediately; a stop inside the entry bar is -$100."""
    start = 1_790_000_000
    rows = []
    for i in range(40):
        if i < 30:
            o = h = l = c = 100.0
        elif i == 30:
            o, h, l, c = 100.0, 101.2, 99.9, 101.0
        elif i == 31:
            o, h, l, c = 101.0, 101.0, 100.0, 100.5
        else:
            o = h = l = c = 100.5
        rows.append([start + i * 300, o, h, l, c, 500.0])
    doc = {"source": "unit-test", "pairs": {"BTC": rows}}
    rep = cr.replay(doc, min_buffer_usd=0.0)
    assert rep["entries"] == 1
    trade = rep["trades"][0]
    assert trade["kind"] == "stop"
    assert abs(trade["pnl"] + 100.0) < 0.05   # capped at the 1% net stop
    assert rep["stop_gaps"] == 0
    assert rep["stop_breaches"] == 0
    live = cr.replay(doc, min_buffer_usd=250.0)
    assert live["budget_breaches"] == 0
    assert live["death_line_breaches"] == 0


def test_replay_live_limits_are_just_the_line_and_buffer():
    _death, buffer = cr._live_limits(10_000.0, 10_000.0, 250.0)
    assert buffer == 300.0
    _death, buffer = cr._live_limits(9_970.0, 10_000.0, 250.0)
    assert buffer == 270.0
    _death, buffer = cr._live_limits(9_950.0, 10_000.0, 250.0)
    assert buffer == 250.0


def test_go_big_refuses_without_coin_rotation_support(tmp_path):
    tape = _go_big_tape("2026-11-01", [1.0], supported=False)
    loop = cl.ContestLoop(tmp_path / "state.json", tmp_path / "report.json")
    loop.reset(10_000.0, tape["date"])
    day = loop.run([tape])[0]
    assert day["fills"] == 0
    assert day["balance"] == 10_000.0
    assert day["risk_skips"][0]["why"] == "death cap"


def test_go_big_support_reads_tide_carry_and_conviction():
    ok, why = ca.go_big_supported(
        action="buy", tide_state="RISING", carry_usd=12_000.0,
        balance=10_000.0, conviction=91.0)
    assert ok, why
    # FLAT is eligible only with real breadth at/above the 50% floor; the
    # RISING-only bar left GO BIG almost never firing on the real tape.
    assert ca.go_big_supported(
        action="buy", tide_state="FLAT", tide_pct=50.0,
        carry_usd=12_000.0, balance=10_000.0, conviction=91.0)[0] is True
    for kwargs in (
            {"tide_state": "FLAT"},
            {"tide_state": "FLAT", "tide_pct": 49.9},
            {"tide_state": "OUT", "tide_pct": 80.0},
            {"carry_usd": 5_000.0},
            {"carry_usd": None},
            {"conviction": 70.0},
            {"action": "sell"},
            {"slot_open": True}):
        args = {"action": "buy", "tide_state": "RISING",
                "carry_usd": 12_000.0, "balance": 10_000.0,
                "conviction": 91.0, **kwargs}
        assert ca.go_big_supported(**args)[0] is False, kwargs


def test_go_big_never_opens_a_second_all_in_until_the_first_is_sold():
    """The account cannot be all-in twice: the open slot is a refusal."""
    ok, why = ca.go_big_supported(
        action="buy", tide_state="RISING", carry_usd=12_000.0,
        balance=10_000.0, conviction=91.0, slot_open=True)
    assert ok is False
    assert "already open" in why
    assert ca.go_big_plan(10_000.0, 10_000.0,
                          supported=ok)["spend_usd"] == 0.0


def test_go_big_row_uses_the_thirty_dollar_stop_not_half_buffer():
    import background_scanner as bs
    row = {"entry": 100.0, "size": 10_000.0,
           "go_big": True, "hard_stop_usd": 30.0}
    hit, why = bs._hard_stop_breached(row, 99.50)   # -$50, past the $30 stop
    assert hit is True
    assert "GO BIG" in why
    assert bs._hard_stop_breached(row, 99.80)[0] is False   # -$20, inside it


def test_go_big_plan_needs_room_for_the_net_one_percent_stop():
    good = ca.go_big_plan(10_000.0, 10_000.0, supported=True)
    assert good["ok"] and good["spend_usd"] == 10_000.0
    assert good["take_usd"] == 500.0 and good["stop_usd"] == 100.0
    # A $100 net stop plus fees needs $108 of room above the death line.
    assert ca.go_big_plan(9_705.0, 10_000.0, supported=True)["ok"] is False
    assert ca.go_big_plan(9_730.0, 10_000.0, supported=True)["ok"] is False
    assert ca.go_big_plan(9_807.0, 10_000.0, supported=True)["ok"] is False
    assert ca.go_big_plan(9_808.0, 10_000.0, supported=True)["ok"] is True
    assert ca.go_big_plan(10_000.0, 10_000.0, supported=True,
                          stopped=True)["ok"] is False
    assert ca.go_big_plan(10_000.0, 10_000.0, supported=False)["ok"] is False
