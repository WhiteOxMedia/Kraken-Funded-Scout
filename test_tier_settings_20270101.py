"""Tests for per-tier saved console settings (Jan 1 2027).

Paper and temp files only.  No live console_state.json is read or written.
Run: python -X utf8 -m pytest test_tier_settings_20270101.py -q
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import tier_settings as ts

ROOT = Path(__file__).resolve().parent


def _racer_cfg():
    return {
        "tiers": {
            "1k": {"floor": 970, "slot_usd": 5000, "size_frac": 0.0},
            "10k": {"floor": 9700, "slot_usd": 5000, "size_frac": 0.0},
            "25k": {"floor": 24250, "slot_usd": 5000, "size_frac": 0.0},
            "100k": {"floor": 97000, "slot_usd": 5000, "size_frac": 0.0},
        },
        "active_setting": {
            "sizing_rule": "solved_slot",
            "family": "thrust",
            "goal": 0.03022,
            "stop": 0.02671,
            "hold": 1127,
            "partial": "none",
            "ladder": "none",
            "trail": None,
            "risk_mode": "percent",
            "risk_value": 0.05,
        },
    }


def _live_state():
    return {
        "tier": "$10,000",
        "watch_on": True,
        "climb_strictness": 1.0,
        "exit_checks": 4,
        "push_move_pct": 0.05,
        "worth_floor_frac": 0.0,
        "rule1_cushion_on": True,
        "rule2_coast_on": True,
        "rule3_breakeven_on": True,
        "rule4_streak_on": True,
        "rule5_filter_on": True,
        "rule6_one_open_on": True,
    }


def test_switching_tiers_keeps_each_tier_own_switches(tmp_path):
    path = tmp_path / "console_tier_settings.json"
    # Two tiers have their own saved switches; switching back and forth loads
    # the right switches and values each time.
    cfg = _racer_cfg()
    base = _live_state()
    one_k = ts.snapshot_live_values("1k", base, racer_config=cfg)
    one_k["rule1_cushion_on"] = False
    one_k["rule3_breakeven_on"] = False
    one_k["push_move_pct"] = 0.03
    one_k["worth_floor"] = 0.10
    one_k["set_at"] = "2027-01-01T15:00:00+00:00"

    ten_k = ts.snapshot_live_values("10k", base, racer_config=cfg)
    ten_k["rule2_coast_on"] = False
    ten_k["rule5_filter_on"] = False
    ten_k["push_move_pct"] = 0.05
    ten_k["worth_floor"] = 0.0
    ten_k["set_at"] = "2027-01-01T15:01:00+00:00"
    ts.save_store({"version": 1, "blocks": {"1k": one_k, "10k": ten_k}}, path)

    state = _live_state()
    state, blk1, created1 = ts.activate_tier(
        "1k", console_state=state, path=path, racer_config=cfg)
    assert created1 is False
    assert state["tier"] == "$1,000"
    assert state["rule1_cushion_on"] is False
    assert state["rule3_breakeven_on"] is False
    assert state["rule2_coast_on"] is True
    assert state["push_move_pct"] == 0.03
    assert state["worth_floor_frac"] == 0.10

    state, blk10, created10 = ts.activate_tier(
        "10k", console_state=state, path=path, racer_config=cfg)
    assert created10 is False
    assert state["tier"] == "$10,000"
    assert state["rule2_coast_on"] is False
    assert state["rule5_filter_on"] is False
    assert state["rule1_cushion_on"] is True
    assert state["rule3_breakeven_on"] is True
    assert state["push_move_pct"] == 0.05
    assert state["worth_floor_frac"] == 0.0

    state, blk1_again, created_back = ts.activate_tier(
        "1k", console_state=state, path=path, racer_config=cfg)
    assert created_back is False
    assert state["rule1_cushion_on"] is False
    assert state["rule3_breakeven_on"] is False
    assert state["push_move_pct"] == 0.03
    assert blk1_again["set_at"] == one_k["set_at"]
    assert blk10["set_at"] == ten_k["set_at"]


def test_fresh_tier_seeds_from_live_values_not_empty_defaults(tmp_path):
    path = tmp_path / "console_tier_settings.json"
    cfg = _racer_cfg()
    live = _live_state()
    live.update({
        "rule1_cushion_on": False,
        "rule4_streak_on": False,
        "rule6_one_open_on": False,
        "push_move_pct": 0.12,
        "worth_floor_frac": 0.40,
        "climb_strictness": 1.4,
        "exit_checks": 7,
    })
    state, block, created = ts.activate_tier(
        "1k", console_state=live, path=path, racer_config=cfg,
        now="2027-01-01T16:00:00+00:00")
    assert created is True
    assert path.exists()
    saved = ts.get_block("1k", path=path)
    assert saved["rule1_cushion_on"] is False
    assert saved["rule4_streak_on"] is False
    assert saved["rule6_one_open_on"] is False
    assert saved["rule2_coast_on"] is True
    assert saved["push_move_pct"] == 0.12
    assert saved["worth_floor"] == 0.40
    assert saved["floor"] == 970.0
    assert saved["sizing"]["climb_strictness"] == 1.4
    assert saved["sizing"]["rule"] == "solved_slot"
    assert saved["sizing"]["slots"] == 2
    assert saved["sizing"]["slot_usd"] == 500.0
    assert saved["sizing"]["money_cap_usd"] == 1000.0
    assert saved["sizing"]["slot_switch_balance_usd"] == 1070.0
    assert saved["exit_choice"]["mode"] == "A"
    assert saved["exit_choice"]["family"] == "thrust"
    assert saved["exit_choice"]["exit_checks"] == 7
    assert saved["set_at"] == "2027-01-01T16:00:00+00:00"
    # The fresh tier's live settings were loaded into console_state too.
    assert state["rule1_cushion_on"] is False
    assert state["push_move_pct"] == 0.12
    assert state["worth_floor_frac"] == 0.40
    assert state["climb_strictness"] == 1.4


def test_missing_10k_block_is_created_from_live_values(tmp_path):
    path = tmp_path / "console_tier_settings.json"
    cfg = _racer_cfg()
    live = _live_state()
    block, created = ts.ensure_block(
        "10k", console_state=live, path=path, racer_config=cfg,
        now="2027-01-01T16:05:00+00:00")
    assert created is True
    assert all(block[k] is True for k in ts.RULE_KEYS)
    assert block["push_move_pct"] == 0.05
    assert block["worth_floor"] == 0.0
    assert block["floor"] == 9700.0
    assert block["sizing"]["rule"] == "solved_slot"
    assert block["sizing"]["slots"] == 1
    assert block["sizing"]["slot_usd"] == 5000.0
    assert block["sizing"]["money_cap_usd"] == 5000.0
    assert block["exit_choice"]["mode"] == "A"
    assert ts.get_block("10k", path=path) == block


def test_tier_change_cannot_blank_another_tier(tmp_path):
    path = tmp_path / "console_tier_settings.json"
    cfg = _racer_cfg()
    live = _live_state()
    one_k = ts.snapshot_live_values("1k", live, racer_config=cfg)
    one_k["rule2_coast_on"] = False
    one_k["push_move_pct"] = 0.03
    one_k["set_at"] = "2027-01-01T15:00:00+00:00"
    hundred_k = ts.snapshot_live_values("100k", live, racer_config=cfg)
    hundred_k["rule5_filter_on"] = False
    hundred_k["worth_floor"] = 0.25
    hundred_k["set_at"] = "2027-01-01T15:02:00+00:00"
    ts.save_store({"version": 1, "blocks": {
        "1k": one_k, "100k": hundred_k}}, path)
    before = copy.deepcopy(ts.load_store(path)["blocks"])

    # A fresh 25k tier is added; the other tiers' blocks stay untouched.
    state, new_block, created = ts.activate_tier(
        "25k", console_state=live, path=path, racer_config=cfg,
        now="2027-01-01T16:10:00+00:00")
    assert created is True
    after = ts.load_store(path)["blocks"]
    assert set(after) == {"1k", "25k", "100k"}
    assert after["1k"] == before["1k"]
    assert after["100k"] == before["100k"]
    assert after["25k"] == new_block
    assert state["tier"] == "$25,000"

    # Loading an existing tier also leaves every other block byte-equal.
    ts.activate_tier("1k", console_state=state, path=path, racer_config=cfg)
    after2 = ts.load_store(path)["blocks"]
    assert after2["100k"] == before["100k"]
    assert after2["25k"] == new_block
    assert after2["1k"] == before["1k"]


def test_readout_shows_tier_and_last_set_time(tmp_path):
    block = ts.snapshot_live_values("10k", _live_state(),
                                    racer_config=_racer_cfg())
    block["set_at"] = "2027-01-01T15:48:52+00:00"
    line = ts.readout("10k", block)
    assert "$10,000" in line
    assert "2027-01-01T15:48:52+00:00" in line
    assert "last set" in line
    assert "not set yet" in ts.readout("1k", None)


def test_committed_10k_block_uses_current_live_values():
    path = ROOT / "console_tier_settings.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert set(doc["blocks"]) == set(ts.TIER_KEYS)
    block = doc["blocks"]["10k"]
    assert all(block[k] is True for k in ts.RULE_KEYS)
    assert block["sizing"]["rule"] == "solved_slot"
    assert block["sizing"]["slots"] == 1
    assert block["sizing"]["slot_count"] == 1
    assert block["sizing"]["slot_usd"] == 5000.0
    assert block["sizing"]["money_cap_usd"] == 5000.0
    assert block["exit_choice"]["mode"] == "A"
    assert block["exit_choice"]["family"] == "thrust"
    assert block["exit_choice"]["goal"] == 0.03022
    assert block["exit_choice"]["stop"] == 0.02671
    assert block["exit_choice"]["hold"] == 1127
    assert block["push_move_pct"] == 0.05
    assert block["worth_floor"] == 0.0
    assert block["floor"] == 9700.0
    assert block["set_at"]


def test_committed_25k_100k_and_1k_blocks_match_approved_rows():
    path = ROOT / "console_tier_settings.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["blocks"]["25k"]["sizing"]["slots"] == 2
    assert doc["blocks"]["25k"]["sizing"]["slot_count"] == 2
    assert doc["blocks"]["25k"]["sizing"]["slot_usd"] == 6000.0
    assert doc["blocks"]["25k"]["sizing"]["money_cap_usd"] == 12000.0
    assert doc["blocks"]["100k"]["sizing"]["slots"] == 8
    assert doc["blocks"]["100k"]["sizing"]["slot_count"] == 8
    assert doc["blocks"]["100k"]["sizing"]["slot_usd"] == 7500.0
    assert doc["blocks"]["100k"]["sizing"]["money_cap_usd"] == 60000.0
    # $1k stays as settled: one $700 below $1,070, two $500 from $1,070.
    s1 = doc["blocks"]["1k"]["sizing"]
    assert s1["slots"] == 2 and s1["slot_count"] == 2
    assert s1["slot_usd"] == 500.0 and s1["money_cap_usd"] == 1000.0
    assert s1["slot_switch_balance_usd"] == 1070.0
    low = ts.one_k_shape(balance=1069.99)
    high = ts.one_k_shape(balance=1070.0)
    assert low["slots"] == 1 and low["slot_usd"] == 700.0
    assert high["slots"] == 2 and high["slot_usd"] == 500.0
    # racer_config.json carries the same live slot shapes.
    rcfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    assert rcfg["tiers"]["10k"]["slots"] == 1
    assert rcfg["tiers"]["10k"]["slot_usd"] == 5000.0
    assert rcfg["tiers"]["25k"]["slots"] == 2
    assert rcfg["tiers"]["25k"]["slot_usd"] == 6000.0
    assert rcfg["tiers"]["100k"]["slots"] == 8
    assert rcfg["tiers"]["100k"]["slot_usd"] == 7500.0


def test_app_wires_tier_settings_and_readout():
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "_apply_saved_tier_settings(tier)" in src
    assert "_remember_current_tier_settings(_cs)" in src
    assert "ensure_block(" in src
    assert "st.sidebar.caption(_ts_ro.readout" in src
    assert "_contest_slot_size_usd" in src
    assert "_slot_usd = _contest_slot_size_usd(_ca_cap)" in src


def test_saved_shapes_match_approved_rows_and_seed_without_hand_edits(tmp_path):
    path = tmp_path / "console_tier_settings.json"
    expected = {
        "10k": (1, 5000.0, 5000.0),
        "25k": (2, 6000.0, 12000.0),
        "100k": (8, 7500.0, 60000.0),
    }
    for key, (slots, slot_usd, cap) in expected.items():
        shape = ts.slot_shape_for_tier(key, path=ROOT / "console_tier_settings.json")
        assert shape["slots"] == slots and shape["slot_count"] == slots
        assert shape["slot_usd"] == slot_usd
        assert shape["money_cap_usd"] == cap
    # A seeded block takes the approved shape even when live config says 1x5000.
    live = _live_state()
    cfg = _racer_cfg()
    for key, (slots, slot_usd, cap) in expected.items():
        cfg["tiers"][key]["slots"] = 1
        cfg["tiers"][key]["slot_usd"] = 5000
        block, _ = ts.ensure_block(key, console_state=live, path=path,
                                   racer_config=cfg)
        assert block["sizing"]["slots"] == slots
        assert block["sizing"]["slot_count"] == slots
        assert block["sizing"]["slot_usd"] == slot_usd
        assert block["sizing"]["money_cap_usd"] == cap


def test_twin_reads_saved_tier_shapes():
    import paper_twin_2026_12_29 as pt
    for key, start, slots, slot_usd, cap in (
        ("10k", 10000, 1, 5000.0, 5000.0),
        ("25k", 25000, 2, 6000.0, 12000.0),
        ("100k", 100000, 8, 7500.0, 60000.0),
    ):
        tier = {"start": start, "slots": 1, "slot_usd": 5000.0,
                "size_frac": 0.0}
        got = pt._apply_saved_tier_sizing(key, tier)
        assert got["slots"] == slots
        assert got["slot_usd"] == slot_usd
        assert got["money_cap_usd"] == cap
        assert got["start"] == start
    # $1k saved shape is the high branch (two $500 slots); the switch is
    # applied per balance in slot_shape_for_tier / racer_live._open_position.
    one_k = {"start": 1000, "slots": 1, "slot_usd": 5000.0,
             "size_frac": 0.0}
    got1 = pt._apply_saved_tier_sizing("1k", one_k)
    assert got1["slots"] == 2
    assert got1["slot_usd"] == 500.0
    assert got1["money_cap_usd"] == 1000.0
    assert got1["slot_switch_balance_usd"] == 1070.0


def test_update_block_from_state_updates_only_current_tier(tmp_path):
    path = tmp_path / "console_tier_settings.json"
    cfg = _racer_cfg()
    live = _live_state()
    one_k = ts.snapshot_live_values("1k", live, racer_config=cfg)
    one_k["rule1_cushion_on"] = False
    one_k["set_at"] = "2027-01-01T15:00:00+00:00"
    ten_k = ts.snapshot_live_values("10k", live, racer_config=cfg)
    ten_k["set_at"] = "2027-01-01T15:01:00+00:00"
    ts.save_store({"version": 1, "blocks": {"1k": one_k, "10k": ten_k}}, path)

    state = dict(live)
    state["tier"] = "$1,000"
    state["rule1_cushion_on"] = False
    state["rule2_coast_on"] = False
    state["push_move_pct"] = 0.02
    updated = ts.update_block_from_state("1k", state, path=path,
                                         now="2027-01-01T16:20:00+00:00")
    assert updated["rule2_coast_on"] is False
    assert updated["push_move_pct"] == 0.02
    assert updated["set_at"] == "2027-01-01T16:20:00+00:00"
    assert ts.get_block("10k", path=path) == ten_k


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
