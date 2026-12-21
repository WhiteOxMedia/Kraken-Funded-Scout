"""The gates that can block a champion, pinned to their real source.

kraken_scout/contest_account.py is the repo's encoding of the platform's rules
("The platform's ACTUAL rules (pulled from Kraken's Funded documentation ...)").
These tests hold the tournament to exactly those rules:

* the contest constants exist with the values the tournament relies on,
* a window pass is the contest pair and nothing else,
* every agent-authored rule is a diagnostic and is not in the pass expression,
* the mission order is windows -> death -> drawdown -> hit rate, and no
  ordering field can be satisfied by a missing (None) value.
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path

import edge_engine as ee
import edge_policy as ep

ROOT = Path(__file__).resolve().parent


def _raw(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _flat(path: str) -> str:
    return re.sub(r"\s+", " ", _raw(path))


def test_the_contest_constants_the_gates_cite_are_really_there():
    assert re.search(r"^MAX_LOSS_PCT = 3\.0", _raw("contest_account.py"), re.M)
    assert re.search(r"^PROFIT_TARGET_PCT = 12\.0",
                     _raw("contest_account.py"), re.M)
    contest = _flat("contest_account.py")
    assert "It never moves" in contest
    assert "at any time, with no deadline" in contest
    scanner = _flat("background_scanner.py")
    assert "pass = the balance reaches" in scanner
    assert "+12% of the contest's STARTING balance" in scanner


def test_a_window_pass_is_only_the_contest_pair():
    """`qualified` may depend on progress and the death line - nothing else."""
    src = inspect.getsource(ep.chain_result)
    match = re.search(r"qualified = bool\(([^)]*)\)", src)
    assert match, "the qualified expression moved; update this pin"
    expr = match.group(1)
    assert "profitable" in expr and 'not w["died"]' in expr
    for other in ("max_dd", "thin", "bootstrap", "headroom", "screen",
                  "MIN_CHAIN_TRADES", "trades"):
        assert other not in expr, f"{other} must not gate a window pass"


def test_provenance_lists_only_real_gates_and_keeps_ours_diagnostic():
    gates = ee.GATE_PROVENANCE
    assert len(gates) == 7
    assert {g["kind"] for g in gates} <= {"contest", "contest-instrument", "ours"}
    for gate in gates:
        assert gate["gate"] and gate["source"] and gate["in_code"]
        if gate["kind"] == "contest":
            assert "contest_account.py" in gate["source"]
        if gate["kind"] == "ours":
            assert gate["in_code"].startswith("diagnostic")


def _row(**over):
    """A mission block: 3 windows, alive, 1.0 timing, 0.5 hit rate."""
    m = {"windows_passed": 3, "died": False, "win_rate": 0.5,
         "thin_windows": 0, "max_drawdown_pct": 1.0, "worst_headroom_pct": 2.0,
         "timing": {"timing_score": 1.0}}
    for k, v in over.items():
        if k == "timing_score":
            m["timing"] = {"timing_score": v}
        else:
            m[k] = v
    return {"mission": m}


def test_timing_decides_between_two_champions_that_both_pass():
    """Buy-low/sell-high outranks hit rate, drawdown and headroom."""
    better_timed = _row(timing_score=1.6, win_rate=0.2, max_drawdown_pct=2.9,
                        worst_headroom_pct=0.2)
    smaller_dd = _row(timing_score=1.0, win_rate=0.9, max_drawdown_pct=0.1,
                      worst_headroom_pct=2.9)
    assert ee.registry_mission_key(better_timed) < ee.registry_mission_key(smaller_dd)
    # ...but the contest still comes first: 3 windows beat 2, alive beats dead
    assert ee.registry_mission_key(_row()) < ee.registry_mission_key(
        _row(windows_passed=2, timing_score=2.0))
    assert ee.registry_mission_key(_row()) < ee.registry_mission_key(
        _row(died=True, timing_score=2.0))


def test_drawdown_and_headroom_are_not_ordering_axes():
    a = _row(max_drawdown_pct=0.1, worst_headroom_pct=2.9)
    b = _row(max_drawdown_pct=2.9, worst_headroom_pct=0.1)
    assert ee.registry_mission_key(a) == ee.registry_mission_key(b)


def test_a_missing_ordering_field_never_wins_a_tie():
    clean = ee.registry_mission_key(_row(timing_score=1.0))
    zero = ee.registry_mission_key(_row(timing_score=0.0))
    missing = ee.registry_mission_key(_row(timing_score=None, died=None,
                                           win_rate=None))
    assert clean < zero < missing          # a real 0.0 stays 0.0, not "absent"
    assert zero[2] == 0.0
    assert missing[1] is True              # unknown death = died
    assert missing[2] == float("inf")      # unknown timing = worst
    assert ee.registry_mission_key(_row(windows_passed=None)) > clean


def test_the_registry_key_cannot_drift_from_the_mission_key():
    m = {"windows_passed": 3, "died": False, "max_drawdown_pct": 0.4,
         "win_rate": 0.55, "thin_windows": 1,
         "timing": {"timing_score": 0.62, "entry_from_low": 0.2,
                    "exit_from_high": 0.62}}
    order = ee._mission_order(m)
    assert ee.registry_mission_key({"mission": m}) == order
    assert ee.mission_key({"status": "promoted", "mission": m})[1:1 + len(order)] == order
