"""The gates that can block a champion, pinned to their real source.

kraken_scout/contest_account.py is the repo's encoding of the platform's rules
("The platform's ACTUAL rules (pulled from Kraken's Funded documentation ...)").
These tests hold the tournament to the rules the current chain_result actually
enforces (updated 2026-12-27).

* the contest constants exist with the values the tournament relies on;
* a qualified window requires profit, the noise margin, the death line,
  enough trades, the drawdown cap and the death-line headroom;
* the risk-gate constants carry the documented values;
* diagnostic fields (thin/screen/bootstrap) do not silently gate a window.
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path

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


def test_window_qualification_pins_the_real_gates():
    """`qualified` requires profit, margin, alive, trades, DD and headroom."""
    src = inspect.getsource(ep.chain_result)
    match = re.search(r"qualified = bool\(([^)]*)\)", src)
    assert match, "the qualified expression moved; update this pin"
    expr = match.group(1)
    for token in ("profitable", "clears_margin", 'not w["died"]',
                  "trades >= MIN_CHAIN_TRADES",
                  'w["max_dd_pct"] < PROMOTION_MAX_DD_PCT',
                  "headroom >= w[\"start\"] * MIN_DEATH_HEADROOM_FRAC"):
        assert token in expr, f"{token} must gate a window pass"
    for other in ("thin", "bootstrap", "screen"):
        assert other not in expr, f"{other} must not gate a window pass"


def test_risk_gate_constants_carry_documented_values():
    assert ep.MIN_CHAIN_TRADES == 10
    assert ep.PROMOTION_MAX_DD_PCT == 3.0
    assert ep.MIN_DEATH_HEADROOM_FRAC == 0.01
    assert ep.PROMOTION_MIN_WINDOW_PCT == 0.5
    assert ep.MAX_HOLD == 24 * 14
    src = inspect.getsource(ep.chain_result)
    assert "max DD <" in src and "no death" in src
