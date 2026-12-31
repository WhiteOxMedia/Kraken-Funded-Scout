"""Live settings proof (Dec 31 2026): all six rules ON + solved-slot sizing.

Reads the same files live and twin use. No live state is written.
Run: python -m pytest test_live_settings_20261231.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RULE_KEYS = (
    "rule1_cushion_on", "rule2_coast_on", "rule3_breakeven_on",
    "rule4_streak_on", "rule5_filter_on", "rule6_one_open_on",
)


def _cfg():
    return json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))


def test_all_six_rules_are_on_in_live_console_state():
    doc = json.loads((ROOT / "console_state.json").read_text(encoding="utf-8"))
    assert all(doc.get(k) is True for k in RULE_KEYS), {
        k: doc.get(k) for k in RULE_KEYS}
    import contest_rules6 as r6
    assert r6.switches() == {1: True, 2: True, 3: True, 4: True, 5: True, 6: True}


def test_rule3_breakeven_stop_is_on():
    import contest_rules6 as r6
    doc = json.loads((ROOT / "console_state.json").read_text(encoding="utf-8"))
    assert doc.get("rule3_breakeven_on") is True
    assert r6.switch_on(3) is True
    moved = r6.breakeven_stop_update(100.0, 102.5, 97.1)
    assert moved["moved"] is True and abs(moved["stop_px"] - 100.34) < 1e-9


def test_solved_slot_tier_config():
    cfg = _cfg()
    assert cfg["active_setting"].get("sizing_rule") == "solved_slot"
    for name in ("1k", "10k", "25k", "100k"):
        tier = cfg["tiers"][name]
        assert int(tier["slots"]) == 1, (name, tier)
        assert float(tier["slot_usd"]) == 5000.0, (name, tier)
        assert float(tier.get("size_frac") or 0.0) == 0.0, (name, tier)


def test_solved_slot_sizes_one_slot_cash_capped():
    cfg = _cfg()
    setting = cfg["active_setting"]
    import racer_live as rl
    import ticket_cap as tc
    expected = {"1k": 1000.0, "10k": 5000.0, "25k": 5000.0, "100k": 5000.0}
    for name, bal in (("1k", 1000.0), ("10k", 10000.0),
                      ("25k", 25000.0), ("100k", 100000.0)):
        tier = cfg["tiers"][name]
        _risk, notional, _stop = rl._risk_values(setting, tier, bal)
        got = tc.apply_ticket_cap(notional, bal, tier["slot_usd"])
        assert abs(got - expected[name]) < 1e-9, (name, got)
    # 1k at a lower balance is capped by cash, not by 25% of balance.
    tier = cfg["tiers"]["1k"]
    _risk, notional, _stop = rl._risk_values(setting, tier, 979.33)
    got = tc.apply_ticket_cap(notional, 979.33, tier["slot_usd"])
    assert abs(got - 979.33) < 1e-9


def test_solved_slot_removes_regime_slice_cap_but_keeps_funded():
    import market_regime as mr
    setting = _cfg()["active_setting"]
    for reg in mr.REGIMES:
        contest = mr.apply_regime_profile(setting, reg, phase="CONTEST")
        assert float(contest.get("size_frac_override") or 0.0) == 0.0, reg
        funded = mr.apply_regime_profile(setting, reg, phase="FUNDED")
        want = float(mr.REGIME_PROFILES[reg]["funded_slice"])
        assert abs(float(funded.get("size_frac_override") or 0.0) - want) < 1e-12, reg
    # Exit geometry in the active setting itself is unchanged.
    assert abs(float(setting["goal"]) - 0.03022) < 1e-12
    assert abs(float(setting["stop"]) - 0.02671) < 1e-12
    assert int(setting["hold"]) == 1127


def test_twin_loads_the_same_live_config():
    import paper_twin_2026_12_29 as pt
    cfg = _cfg()
    twin_cfg = pt.load_live_config()
    assert twin_cfg["active_setting"] == cfg["active_setting"]
    assert twin_cfg["tiers"] == cfg["tiers"]
