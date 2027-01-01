"""Tier open limits and slot shapes (approved Jan 1 2027).

The open-position limit is the tier's saved slot count:
  $1k  -> balance switch: one $700 slot below $1,070; two $500 slots from it
  $10k -> one $5,000 slot (two-slot $10k test failed and stays out of live)
  $25k -> two $6,000 slots (combined cap $12,000)
  $100k -> eight $7,500 slots (combined cap $60,000)
The live racer and the paper twin use the same limit and the same rule 6
count.  Paper and tests only; no live file or process is touched here.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import config  # noqa: F401  (live config import order, same as rank1 tests)
import contest_rules6 as r6
import racer_live as rl
import tier_settings as ts

ROOT = Path(__file__).resolve().parent
_RULES6_OFF = {
    "rule1_cushion_on": False, "rule2_coast_on": False,
    "rule3_breakeven_on": False, "rule4_streak_on": False,
    "rule5_filter_on": False, "rule6_one_open_on": False,
}


def _cfg() -> dict:
    return json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _isolate_live(monkeypatch, tmp_path):
    p = tmp_path / "console_state.json"
    p.write_text(json.dumps(_RULES6_OFF), encoding="utf-8")
    monkeypatch.setenv("SCOUT_CONSOLE_STATE", str(p))
    monkeypatch.setenv("SCOUT_RULES6_JOURNAL", str(tmp_path / "rules6_journal.jsonl"))
    monkeypatch.setenv("SCOUT_RULES6_STATE", str(tmp_path / "rules6_state.json"))
    monkeypatch.setenv("SCOUT_RACER_STATE_FILE", str(tmp_path / "racer_state.json"))
    monkeypatch.setenv("SCOUT_CONTEST_WATCH_FILE", str(tmp_path / "contest_watch.json"))
    monkeypatch.setenv("SCOUT_TRADE_OPEN_FILE", str(tmp_path / "trade_open.json"))
    monkeypatch.setenv("SCOUT_PUSH_SENT_FILE", str(tmp_path / "push_sent.json"))


def _patch_live(monkeypatch, balance):
    import background_scanner as bs
    import contest_account as ca

    monkeypatch.setattr(rl, "_record_contest_entry", lambda *a, **k: None)
    monkeypatch.setattr(rl, "_record_contest_close", lambda *a, **k: None)
    monkeypatch.setattr(bs, "racer_trade_open", lambda *a, **k: None)
    monkeypatch.setattr(bs, "racer_watch_open", lambda *a, **k: None)
    monkeypatch.setattr(bs, "racer_watch_close", lambda *a, **k: None)
    monkeypatch.setattr(bs, "racer_watch_stay_close", lambda *a, **k: None)
    monkeypatch.setattr(bs, "_TRADE_OPEN", {})
    monkeypatch.setattr(bs, "death_line_watch_veto",
                        lambda *a, **k: {"blocked": False})
    acct = {"tier": int(balance), "contest_size": float(balance),
            "current_balance": float(balance),
            "floor": float(balance) * 0.97, "target": float(balance) * 1.12}
    monkeypatch.setattr(ca, "load_state", lambda: dict(acct))
    monkeypatch.setattr(ca, "death_line", lambda s=None: float(acct["floor"]))
    monkeypatch.setattr(ca, "win_line", lambda s=None: float(acct["target"]))


def _tier(key):
    cfg = _cfg()
    return rl._saved_tier_shape(key, cfg["tiers"][key])


def _pending(pair, ts_bar, px=100.0):
    return {"pair": pair, "signal_ts": ts_bar, "signal_px": px,
            "strength": 0.03, "trigger_px": px, "expires_ts": ts_bar,
            "entry_at_close": True}


def _bar(ts_bar, op=100.0, hi=101.0, lo=99.0, cl=100.0):
    return (ts_bar, op, hi, lo, cl, 1000.0)


def test_live_racer_25k_100k_10k_and_1k_shapes(monkeypatch):
    s = _cfg()["active_setting"]
    ts_bar = 1_800_000_000
    syms = ["BTC", "ETH", "SOL", "ADA", "XRP", "DOGE", "DOT", "LINK", "AVAX"]
    pairs = [x + "USD" for x in syms]
    spreads = {sym: {"avg_pct": 0.5} for sym in syms}

    # $25k: two $6,000 slots, combined cap $12,000.
    t25 = _tier("25k")
    sh25 = ts.slot_shape_for_tier("25k")
    assert sh25["slots"] == 2 and sh25["slot_usd"] == 6000.0
    assert sh25["money_cap_usd"] == 12000.0
    assert t25["slots"] == 2 and t25["slot_usd"] == 6000.0
    _patch_live(monkeypatch, 25000.0)
    st25 = {"open": [], "coin_last_entry": {}}
    acc25 = {"tier": 25000, "current_balance": 25000.0}
    for p in pairs[:2]:
        assert rl._open_position(st25, _pending(p, ts_bar), _bar(ts_bar), {},
                                 s, "25k", t25, acc25, spreads, ts_bar + 60), p
    assert len(st25["open"]) == 2
    assert [round(float(p["notional"]), 2) for p in st25["open"]] == [6000.0, 6000.0]
    assert all(float(p["slot_usd"]) == 6000.0 for p in st25["open"])
    assert not rl._open_position(st25, _pending(pairs[2], ts_bar), _bar(ts_bar), {},
                                s, "25k", t25, acc25, spreads, ts_bar + 60)
    assert len(st25["open"]) == 2

    # $100k: eight $7,500 slots, combined cap $60,000.
    t100 = _tier("100k")
    sh100 = ts.slot_shape_for_tier("100k")
    assert sh100["slots"] == 8 and sh100["slot_usd"] == 7500.0
    assert sh100["money_cap_usd"] == 60000.0
    assert t100["slots"] == 8 and t100["slot_usd"] == 7500.0
    _patch_live(monkeypatch, 100000.0)
    st100 = {"open": [], "coin_last_entry": {}}
    acc100 = {"tier": 100000, "current_balance": 100000.0}
    for p in pairs[:8]:
        assert rl._open_position(st100, _pending(p, ts_bar), _bar(ts_bar), {},
                                 s, "100k", t100, acc100, spreads, ts_bar + 60), p
    assert len(st100["open"]) == 8
    assert all(round(float(p["notional"]), 2) == 7500.0 for p in st100["open"])
    assert round(sum(float(p["notional"]) for p in st100["open"]), 2) == 60000.0
    assert not rl._open_position(st100, _pending(pairs[8], ts_bar), _bar(ts_bar), {},
                                s, "100k", t100, acc100, spreads, ts_bar + 60)
    assert len(st100["open"]) == 8

    # $10k: one $5,000 slot only.
    t10 = _tier("10k")
    sh10 = ts.slot_shape_for_tier("10k")
    assert sh10["slots"] == 1 and sh10["slot_usd"] == 5000.0
    assert sh10["money_cap_usd"] == 5000.0
    _patch_live(monkeypatch, 10000.0)
    st10 = {"open": [], "coin_last_entry": {}}
    acc10 = {"tier": 10000, "current_balance": 10000.0}
    assert rl._open_position(st10, _pending(pairs[0], ts_bar), _bar(ts_bar), {},
                             s, "10k", t10, acc10, spreads, ts_bar + 60)
    assert not rl._open_position(st10, _pending(pairs[1], ts_bar), _bar(ts_bar), {},
                                 s, "10k", t10, acc10, spreads, ts_bar + 60)
    assert len(st10["open"]) == 1
    assert round(float(st10["open"][0]["notional"]), 2) == 5000.0

    # $1k below the switch balance: one $700 position at a time.
    t1 = _tier("1k")
    assert t1["slots"] == 1 and t1["slot_usd"] == 700.0
    _patch_live(monkeypatch, 1000.0)
    st1 = {"open": [], "coin_last_entry": {}}
    acc1 = {"tier": 1000, "current_balance": 1000.0}
    assert rl._open_position(st1, _pending(pairs[0], ts_bar), _bar(ts_bar), {},
                             s, "1k", t1, acc1, spreads, ts_bar + 60)
    assert not rl._open_position(
        st1, _pending(pairs[1], ts_bar), _bar(ts_bar), {}, s, "1k", t1,
        acc1, spreads, ts_bar + 60)
    assert len(st1["open"]) == 1
    assert round(float(st1["open"][0]["notional"]), 2) == 700.0

    # $1k from the $1,070 switch balance: two $500 slots, both allowed.
    t1h = rl._saved_tier_shape("1k", _cfg()["tiers"]["1k"], balance=1070.0)
    assert t1h["slots"] == 2 and t1h["slot_usd"] == 500.0
    _patch_live(monkeypatch, 1070.0)
    st1h = {"open": [], "coin_last_entry": {}}
    acc1h = {"tier": 1000, "current_balance": 1070.0}
    assert rl._open_position(st1h, _pending(pairs[0], ts_bar), _bar(ts_bar), {},
                             s, "1k", t1h, acc1h, spreads, ts_bar + 60)
    assert rl._open_position(st1h, _pending(pairs[1], ts_bar), _bar(ts_bar), {},
                             s, "1k", t1h, acc1h, spreads, ts_bar + 60)
    assert len(st1h["open"]) == 2
    assert [round(float(p["notional"]), 2) for p in st1h["open"]] == [500.0, 500.0]
    assert not rl._open_position(st1h, _pending(pairs[2], ts_bar), _bar(ts_bar), {},
                                 s, "1k", t1h, acc1h, spreads, ts_bar + 60)
    assert len(st1h["open"]) == 2


def test_rule6_limit_is_the_tier_slot_count(monkeypatch):
    import contest_account as ca

    cs_path = Path(__import__("os").environ["SCOUT_CONSOLE_STATE"])
    cs = dict(_RULES6_OFF)
    cs["rule6_one_open_on"] = True
    cs_path.write_text(json.dumps(cs), encoding="utf-8")

    # $10k -> 1; $25k -> 2; $100k -> 8; $1k -> 1.
    monkeypatch.setattr(ca, "load_state", lambda: {"tier": 10000})
    assert ts.slot_shape_for_tier("10k")["slots"] == 1
    assert r6.current_open_limit() == 1
    monkeypatch.setattr(ca, "load_state", lambda: {"tier": 25000})
    assert ts.slot_shape_for_tier("25k")["slots"] == 2
    assert r6.current_open_limit() == 2
    monkeypatch.setattr(ca, "load_state", lambda: {"tier": 100000})
    assert ts.slot_shape_for_tier("100k")["slots"] == 8
    assert r6.current_open_limit() == 8
    monkeypatch.setattr(ca, "load_state", lambda: {"tier": 1000})
    assert r6.current_open_limit() == 1

    one = [{"trade_id": "A"}]
    two = [{"trade_id": "A"}, {"trade_id": "B"}]
    monkeypatch.setattr(r6, "open_trades", lambda **k: one)
    g = r6.entry_gate(path="racer", pair="BTC/USD", price=100.0,
                      goal_pct=3.0, stop_pct=2.0, max_open=1)
    assert not g["allowed"] and g["rule"] == 6
    assert g["reason"] == "rule 6: 1 open trade(s) across scanner+racer"
    g = r6.entry_gate(path="racer", pair="BTC/USD", price=100.0,
                      goal_pct=3.0, stop_pct=2.0, max_open=2)
    assert g["allowed"], "one open trade is below the two-slot limit"
    monkeypatch.setattr(r6, "open_trades", lambda **k: two)
    g = r6.entry_gate(path="racer", pair="BTC/USD", price=100.0,
                      goal_pct=3.0, stop_pct=2.0, max_open=2)
    assert not g["allowed"] and g["rule"] == 6
    assert "limit 2" in g["reason"]

    # Rule 6 switch still works after the change: OFF allows the entry.
    cs["rule6_one_open_on"] = False
    cs_path.write_text(json.dumps(cs), encoding="utf-8")
    g = r6.entry_gate(path="racer", pair="BTC/USD", price=100.0,
                      goal_pct=3.0, stop_pct=2.0, max_open=1)
    assert g["allowed"]


def test_live_open_limit_reads_the_tier_slot_shape():
    src = (ROOT / "racer_live.py").read_text(encoding="utf-8")
    assert "slot_shape_for_tier(" in src
    assert "max_open=int(slots)" in src


def _twin_env(monkeypatch, balance, tier_key, slots, ncoins_used=2,
              events_by_t=None):
    import numpy as np
    import paper_twin_2026_12_29 as tw
    import racer_live as rl_mod
    import background_scanner as bs
    import contest_rules6 as r6_mod

    cfg = _cfg()
    setting = dict(cfg["active_setting"])
    setting["stop"] = 0.01  # small stop: both slots close above the floor
    ncoins = len(tw.COINS)
    nbars = 6
    O = np.zeros((ncoins, nbars), dtype=np.float32)
    H = np.zeros((ncoins, nbars), dtype=np.float32)
    L = np.zeros((ncoins, nbars), dtype=np.float32)
    C = np.zeros((ncoins, nbars), dtype=np.float32)
    V = np.zeros((ncoins, nbars), dtype=np.float32)
    for ci in range(ncoins_used):
        O[ci, 0], H[ci, 0], L[ci, 0], C[ci, 0], V[ci, 0] = 100, 101, 99, 100, 1000
        # j=1: low 98.5 crosses the -1% stop; both slots close on the same bar.
        O[ci, 1], H[ci, 1], L[ci, 1], C[ci, 1], V[ci, 1] = 100, 100.2, 98.5, 98.8, 1000
        for j in range(2, nbars):
            O[ci, j], H[ci, j], L[ci, j], C[ci, j], V[ci, j] = 98.8, 99.0, 98.0, 98.8, 1000
    tier = rl._saved_tier_shape(tier_key, cfg["tiers"][tier_key],
                                balance=float(balance))
    assert int(tier["slots"]) == slots
    if events_by_t is None:
        events_by_t = {0: [(0, 0.03, 100.0, 0), (1, 0.03, 100.0, 0)]}
    meta = {
        "rl": rl_mod, "bs": bs, "r6": r6_mod,
        "cfg": cfg, "sett": setting,
        "profiles": {"CHOP_RANGE": setting},
        "regime_by_g": {0: "CHOP_RANGE", 1: "CHOP_RANGE"},
        "events_by_t": events_by_t,
        "racer_by_t": {}, "no_racer_entries": True,
        "champion_path_enabled": False, "champion_active_by_g": {},
        "tier_key": tier_key, "tier": tier,
        "P": float(balance), "target": float(balance) * 1.12,
        "floor": float(balance) * 0.97,
        "half": {tw.COINS[i]: 0.0016925 for i in range(ncoins_used)},
        "spreads": {}, "suspended": None, "proven_picks_only": False,
        "no_guard": True, "liq_mode": "", "liq_thresholds": {},
        "market_rules": False, "coin_models": {}, "learners_on": False,
        "tl": None, "entry_mode": "live", "exit_mode": "A",
        "open_limit": slots,
        "O": O, "H": H, "L": L, "C": C, "V": V,
    }
    monkeypatch.setattr(tw, "_META", meta)
    _patch_live(monkeypatch, balance)
    st = tw._init_racer_state()
    st["_cash"] = float(balance)
    st["_peak_balance"] = float(balance)
    st["_picks_track"] = {}
    return tw, st, tier, setting


def test_twin_25k_opens_two_6k_slots_and_closes_both_same_bar(monkeypatch):
    tw, st, tier, _setting = _twin_env(monkeypatch, 25000.0, "25k", 2)
    counters = {}
    ts_base = 1_800_000_000
    entered = tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert entered
    assert len(st["open"]) == 2, "twin must hold two positions at once at $25k"
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [6000.0, 6000.0]
    assert all(float(p["slot_usd"]) == 6000.0 for p in st["open"])
    assert counters.get("entries") == 2
    assert counters.get("entries_push") == 2
    # Both positions are live in state and each is capped at one $6,000 slot.
    pairs = sorted(p["pair"] for p in st["open"])
    assert pairs == ["BTCUSD", "ETHUSD"]

    import types
    res = tw._advance_bar_multi(st, 1, None, 0, ts_base, types.SimpleNamespace(), counters)
    assert res is None or res.get("outcome") in ("loss", "target")
    assert st["open"] == [], "both positions must close on the same bar"
    assert counters.get("trades") == 2
    assert counters.get("exits_stop") == 2
    assert counters.get("stops") == 2
    # Realized cash is the two modeled slot losses, not one.
    loss_one = tw._pos_pnl_dollars(
        {"pair": "BTC/USD", "entry_price": 100.0, "notional": 6000.0}, 99.0)
    assert abs(float(st["_cash"]) - (25000.0 + 2.0 * loss_one)) < 1e-6


def test_twin_10k_opens_only_one_5k_slot(monkeypatch):
    tw, st, tier, _setting = _twin_env(monkeypatch, 10000.0, "10k", 1)
    counters = {}
    ts_base = 1_800_000_000
    entered = tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert entered
    assert len(st["open"]) == 1, "$10k stays at one $5,000 slot"
    assert round(float(st["open"][0]["notional"]), 2) == 5000.0
    assert round(float(st["open"][0]["slot_usd"]), 2) == 5000.0
    assert counters.get("entries") == 1


def test_twin_100k_opens_eight_7_5k_slots(monkeypatch):
    events = {0: [(i, 0.03, 100.0, 0) for i in range(8)]}
    tw, st, tier, _setting = _twin_env(
        monkeypatch, 100000.0, "100k", 8, ncoins_used=8, events_by_t=events)
    counters = {}
    ts_base = 1_800_000_000
    entered = tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert entered
    assert len(st["open"]) == 8
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [7500.0] * 8
    assert sum(float(p["notional"]) for p in st["open"]) == 60000.0
    assert counters.get("entries") == 8


def test_twin_1k_opens_only_one_position(monkeypatch):
    tw, st, tier, _setting = _twin_env(monkeypatch, 1000.0, "1k", 1)
    counters = {}
    ts_base = 1_800_000_000
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1, "$1k keeps one position at a time"
    # A second attempt while the $1k position is open is refused.
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1
    import types
    res = tw._advance_bar_multi(st, 1, None, 0, ts_base, types.SimpleNamespace(), counters)
    assert st["open"] == []
    assert counters.get("trades") == 1
    assert counters.get("exits_stop") == 1


def test_twin_1k_switch_opens_two_500_slots_from_1070(monkeypatch):
    tw, st, tier, _setting = _twin_env(monkeypatch, 1070.0, "1k", 2)
    counters = {}
    ts_base = 1_800_000_000
    entered = tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert entered
    assert len(st["open"]) == 2, "twin $1k switch opens two $500 slots from $1,070"
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [500.0, 500.0]
    assert counters.get("entries") == 2
    import types
    res = tw._advance_bar_multi(st, 1, None, 0, ts_base, types.SimpleNamespace(), counters)
    assert res is None or res.get("outcome") in ("loss", "target")
    assert st["open"] == []
    assert counters.get("trades") == 2
