"""GO BIG is the biggest ticket the coin's market takes, sized to the goal.

The rule this checks (user, Nov 19): not the balance, not a fixed fraction -
the size whose measured move earns the dollars still missing to the win line,
capped by the market's own capacity and by the death-line headroom, with an
explicit signal when the market cannot take what the goal needs.

These tests drive `go_big_week.biggest()` directly with a measured table, so
they are independent of the live coin_history.json file.
"""
from __future__ import annotations

import go_big_week as gw


def _table(**coins) -> dict:
    return {"participation": 0.04, "days_seen": 5, "coins": coins}


def _coin(cap_usd: float, move_pct: float | None, days: int = 5) -> dict:
    return {"days": days, "capacity_usd": float(cap_usd),
            "capacity_median_usd": float(cap_usd),
            "worst_move_pct": move_pct, "capacity_worst_usd": None}


def test_a_market_smaller_than_the_goal_is_named_over_capacity():
    """The order is the market's number, and the run says the goal is out of
    reach there - never a silent cap on an arbitrary figure."""
    t = _table(TINY=_coin(300.0, 5.0))
    r = gw.biggest("TINY/USD", 10_000.0, t, headroom_usd=500.0,
                   goal_usd=1_000.0)
    assert r["ok"] is True
    assert r["usd"] == 300.0                      # the whole market, nothing less
    assert r["limit"] == "capacity"
    assert r["capacity_usd"] == 300.0
    assert r["over_capacity"] is True
    assert r["goal_reachable"] is False
    # goal needs $1,000 / 5% = a $20,000 order; the market takes $300
    assert r["goal_size_usd"] == 20_000.0
    assert r["shortfall_usd"] == 19_700.0
    assert "cannot be reached" in r["why"]


def test_a_deep_market_is_sized_by_the_goal_not_by_the_balance():
    t = _table(DEEP=_coin(200_000.0, 10.0))
    r = gw.biggest("DEEP/USD", 10_000.0, t, headroom_usd=10_000.0,
                   goal_usd=500.0)
    assert r["ok"] is True
    assert r["limit"] == "goal"
    assert r["usd"] == 5_000.0                     # $500 at a 10% move
    assert r["goal_reachable"] is True
    assert r["over_capacity"] is False
    assert r["shortfall_usd"] == 0.0
    assert r["capped"] is True                     # under the $10,000 balance


def test_the_balance_binding_is_reported_apart_from_the_market():
    t = _table(DEEP=_coin(50_000.0, 5.0))
    r = gw.biggest("DEEP/USD", 10_000.0, t, headroom_usd=10_000.0,
                   goal_usd=1_000.0)
    assert r["limit"] == "balance"
    assert r["usd"] == 10_000.0
    assert r["over_balance"] is True
    assert r["over_capacity"] is False
    assert r["goal_reachable"] is False


def test_headroom_binds_below_the_goal_and_says_so():
    """Safety is allowed to shrink the order - but the goal gap is reported."""
    t = _table(DEEP=_coin(50_000.0, 5.0))
    r = gw.biggest("DEEP/USD", 10_000.0, t, headroom_usd=500.0,
                   goal_usd=1_000.0)
    assert r["limit"] == "headroom"
    assert r["usd"] == 5_000.0                     # half of $500 at a 5% move
    assert r["headroom_applied"] is True
    assert r["goal_reachable"] is False
    assert r["over_capacity"] is False             # the market was deep enough
    assert "the headroom limit allows" in r["why"]


def test_no_measured_move_refuses_instead_of_sizing_the_balance():
    """The old definition is gone: without a move there is no goal size."""
    t = _table(BLIND=_coin(50_000.0, None))
    r = gw.biggest("BLIND/USD", 10_000.0, t, headroom_usd=5_000.0,
                   goal_usd=1_000.0)
    assert r["ok"] is False
    assert r["usd"] == 0.0
    assert r["limit"] == "unmeasured move"
    assert "go big replaced" in r["why"]


def test_an_unmeasured_coin_is_refused_by_name():
    t = _table(**{})
    r = gw.biggest("GHOST/USD", 10_000.0, t, headroom_usd=5_000.0,
                   goal_usd=1_000.0)
    assert r["ok"] is False
    assert r["limit"] == "unmeasured"
    assert "nothing can be placed" in r["why"]


def test_a_book_below_the_order_floor_is_refused():
    t = _table(DUST=_coin(17.0, 5.0))
    r = gw.biggest("DUST/USD", 10_000.0, t, headroom_usd=5_000.0,
                   goal_usd=1_000.0)
    assert r["ok"] is False
    assert r["limit"] == "book floor"
    assert gw.GOBIG_MIN_ORDER_USD == 50.0


def test_a_met_goal_needs_no_order():
    t = _table(DEEP=_coin(50_000.0, 5.0))
    r = gw.biggest("DEEP/USD", 10_000.0, t, headroom_usd=5_000.0, goal_usd=0.0)
    assert r["ok"] is False
    assert r["limit"] == "goal met"


def test_the_goal_defaults_to_the_weekly_pace_when_not_given():
    t = _table(DEEP=_coin(1_000_000.0, 2.0))
    r = gw.biggest("DEEP/USD", 10_000.0, t, headroom_usd=100_000.0)
    assert r["ok"] is True
    assert r["goal_usd"] == round(10_000.0 * gw.GOBIG_GOAL_PCT / 100.0, 2)
    assert r["goal_size_usd"] == round(r["goal_usd"] / 0.02, 2)
