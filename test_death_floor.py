"""Pins THE DEATH FLOOR: a deterministic halt, boundary included.

Baseline this answers: the guard-era tape still produced paths ending $1.30 and
$1.50 above the $9,700 death line. A floor must stop risk BEFORE that band, and
must not fire while the book is comfortably outside it.
"""
from __future__ import annotations

import json

import pytest

import death_floor as df


def _acct(bal, start=10000.0):
    return {"start_balance": start, "current_balance": bal}


def test_line_math_on_both_tiers():
    assert df.death_line(10000.0) == 9700.0
    assert df.halt_line(10000.0) == 9850.0
    assert df.death_line(1000.0) == 970.0
    assert df.halt_line(1000.0) == 985.0


def test_boundary_just_inside_the_band_halts():
    st = df.state(_acct(9849.99))
    assert st["halted"] is True
    assert st["headroom_to_halt_usd"] == pytest.approx(-0.01, abs=1e-9)
    assert "at/below the halt line" in st["why"]


def test_boundary_exactly_on_the_line_halts():
    assert df.state(_acct(9850.00))["halted"] is True


def test_boundary_just_outside_the_band_does_not_halt():
    st = df.state(_acct(9850.01))
    assert st["halted"] is False
    assert st["headroom_to_halt_usd"] == pytest.approx(0.01, abs=1e-9)


def test_a_healthy_book_is_never_halted():
    for bal in (10000.0, 10500.0, 11200.0):
        assert df.state(_acct(bal))["halted"] is False


def test_floor_proof_leaves_the_band_above_the_death_line():
    """f < 1, so one worst-sized loss from the floor cannot reach the line."""
    pr = df.floor_proof(10000.0, buffer_frac=df.RISK_FRAC)
    assert pr["halt_line"] == 9850.0 and pr["death_line"] == 9700.0
    assert pr["band_usd"] == 150.0
    assert pr["margin_usd"] == pytest.approx(150.0 * (1 - df.RISK_FRAC), abs=0.01)
    assert pr["safe"] is True


def test_the_tape_worst_is_measured_against_the_buffer_not_the_book(tmp_path):
    """The -$431.45 loss was 3.95% of the book but inside the buffer envelope."""
    ledger = tmp_path / "contest_trades.jsonl"
    ledger.write_text(json.dumps({"pnl_net": -431.45, "balance_after": 10481.55})
                      + "\n", encoding="utf-8")
    worst = df.tape_worst_buffer_frac(10000.0, path=ledger)
    assert 0.30 <= worst <= 0.40, worst
    pr = df.floor_proof(10000.0, path=ledger)
    assert pr["buffer_frac"] >= worst - 1e-9
    assert pr["margin_usd"] > 90.0, pr


def test_a_bigger_band_buys_more_margin():
    small = df.floor_proof(10000.0, band_pct=1.0, buffer_frac=0.356)
    big = df.floor_proof(10000.0, band_pct=2.0, buffer_frac=0.356)
    assert big["margin_usd"] > small["margin_usd"]
    assert small["margin_usd"] == pytest.approx(100.0 * (1 - 0.356), abs=0.05)


def test_a_tape_that_eats_most_of_the_buffer_shrinks_the_margin():
    assert df.floor_proof(10000.0, buffer_frac=0.90)["margin_usd"] == pytest.approx(15.0)
    assert df.floor_proof(10000.0, buffer_frac=0.999)["safe"] is True
    assert df.floor_proof(10000.0, buffer_frac=0.999)["margin_usd"] < 1.0


def test_flatten_calls_name_every_tracked_row():
    watch = {"TRX/USD": {"entry": 0.08, "size": 900.0}, "bad": "x"}
    calls = df.flatten_calls(watch)
    assert [c["pair"] for c in calls] == ["TRX/USD"]


# ── THE SCANNER ENFORCES IT (not only the harness) ────────────────────
def test_scanner_gate_refuses_at_the_death_line_watch():
    import background_scanner as bs

    st = bs.death_floor_gate({"start_balance": 10000.0,
                              "current_balance": 9700.0})
    assert st["watch_tripped"] is True
    assert st["halted"] is True
    assert st["watch_threshold"] == 9700.0
    assert st["real_death_line"] == 9700.0
    assert st["entry_blocked"] is True


def test_scanner_gate_allows_just_above_the_watch():
    import background_scanner as bs

    st = bs.death_floor_gate({"start_balance": 10000.0,
                              "current_balance": 9700.01})
    assert st["watch_tripped"] is False
    assert st["entry_blocked"] is False


def test_scanner_watch_line_is_a_hard_veto():
    import background_scanner as bs

    msg = bs.death_floor_refusal("TRX", {"start_balance": 10000.0,
                                         "current_balance": 9700.0})
    assert "DEATH-LINE WATCH" in msg and "TRX" in msg
    assert "VETOED" in msg
    assert "Entries stay open" not in msg


def test_the_watch_trips_at_the_watch_threshold_and_vetoes_entries():
    import live_death_guard as guard

    verdict = guard.assess(
        {"start_balance": 10000.0, "current_balance": 10000.0},
        {"XBT/USD": {"entry": 100.0, "size": 1000.0}},
        {"XBT/USD": 70.0},   # equity 9700, exactly the death-line watch
    )
    assert verdict["watch_tripped"] is True
    assert verdict["halted"] is True
    assert verdict["entry_blocked"] is True
    assert verdict["new_risk_allowed"] is False
    assert verdict["close_only"] is False
    assert verdict["exit_warning"] is True
    assert verdict["exit_urgency"] == "GET OUT NOW"
    assert "death line" in verdict["exit_reason"]
    assert verdict["watch_threshold"] == verdict["real_death_line"] == 9700.0


def test_the_floor_warns_get_out_when_holding_can_cross_the_line():
    import live_death_guard as guard

    # $9,860 equity with a $7,000 row: a 2.5% adverse move gives up $175 and
    # projects $9,685, below the $9,700 watch.  The watch must call GET OUT
    # before the actual trip, never allow a buy that re-triggers it.
    verdict = guard.assess(
        {"start_balance": 10000.0, "current_balance": 9860.0},
        {"XBT/USD": {"entry": 100.0, "size": 7000.0}},
        {"XBT/USD": 100.0},
    )
    assert verdict["halted"] is False
    assert verdict["exit_warning"] is True
    assert verdict["entry_blocked"] is True
    assert verdict["exit_urgency"] == "GET OUT NOW"
    assert verdict["projected_equity_after_stress"] == 9685.0
    assert "death-line watch" in verdict["exit_reason"]


def test_no_985_band_warning_remains():
    import live_death_guard as guard

    # $9,860 flat is $160 above the death-line watch; the old $9,850 halt
    # band is gone, so there is no GET OUT warning here.
    verdict = guard.assess(
        {"start_balance": 10000.0, "current_balance": 9860.0}, {}, {})
    assert verdict["halted"] is False
    assert verdict["watch_threshold"] == 9700.0
    assert verdict["exit_warning"] is False
    assert verdict["entry_blocked"] is False


def test_a_flat_clear_book_has_no_get_out_warning():
    import live_death_guard as guard

    verdict = guard.assess(
        {"start_balance": 10000.0, "current_balance": 10008.0}, {}, {})
    assert verdict["exit_warning"] is False
    assert verdict["exit_reason"] == ""


def test_scanner_refusal_is_none_just_outside_the_watch():
    import background_scanner as bs

    assert bs.death_floor_refusal("TRX", {"start_balance": 10000.0,
                                          "current_balance": 9700.01}) is None


def test_send_alert_hard_veto_runs_before_any_entry_route():
    """The live path itself: the hard BUY veto sits ahead of every route."""
    import inspect
    import background_scanner as bs

    src = inspect.getsource(bs)
    start = src.index("def send_alert(")
    rest = src[start + 10:]
    nxt = rest.find("\n    def ")
    body = rest[:nxt] if nxt > 0 else rest
    assert "death_line_watch_veto" in body
    assert "HARD BUY VETO" in body
    assert body.index("death_line_watch_veto") < body.index("auto_track_popup")
