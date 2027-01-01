"""Two-slot open limit (Jan 1 2027, Anthony's Stay Twins change).

The open-position limit is the tier's saved slot count:
  $1k  -> balance switch: one $700 slot below ~$1,070; two $500 slots from it
  $10k -> 2 slots -> two $5,000 positions at once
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


def test_live_racer_10k_opens_two_5k_slots_and_1k_opens_one(monkeypatch):
    s = _cfg()["active_setting"]
    ts_bar = 1_800_000_000
    spreads = {"BTC": {"avg_pct": 0.5}, "ETH": {"avg_pct": 0.5}}

    # $10k saved shape: two $5,000 slots.
    t10 = _tier("10k")
    assert ts.slot_shape_for_tier("10k")["slots"] == 2
    assert t10["slots"] == 2 and t10["slot_usd"] == 5000.0

    _patch_live(monkeypatch, 10000.0)
    st = {"open": [], "coin_last_entry": {}}
    acc = {"current_balance": 10000.0}
    ok1 = rl._open_position(st, _pending("BTCUSD", ts_bar), _bar(ts_bar), {},
                            s, "10k", t10, acc, spreads, ts_bar + 60)
    assert ok1 and len(st["open"]) == 1
    ok2 = rl._open_position(st, _pending("ETHUSD", ts_bar), _bar(ts_bar), {},
                            s, "10k", t10, acc, spreads, ts_bar + 60)
    assert ok2, "the second $5,000 slot must open while the first is open"
    assert len(st["open"]) == 2
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [5000.0, 5000.0]
    assert all(float(p["slot_usd"]) == 5000.0 for p in st["open"])
    # A third position is refused (limit is the tier slot count).
    assert not rl._open_position(
        st, _pending("SOLUSD", ts_bar), _bar(ts_bar), {}, s, "10k", t10,
        acc, {"SOL": {"avg_pct": 0.5}}, ts_bar + 60)
    assert len(st["open"]) == 2

    # $1k below the switch balance: one $700 position at a time.
    t1 = _tier("1k")
    assert t1["slots"] == 1 and t1["slot_usd"] == 700.0
    _patch_live(monkeypatch, 1000.0)
    st1 = {"open": [], "coin_last_entry": {}}
    acc1 = {"tier": 1000, "current_balance": 1000.0}
    assert rl._open_position(st1, _pending("BTCUSD", ts_bar), _bar(ts_bar), {},
                             s, "1k", t1, acc1, spreads, ts_bar + 60)
    assert not rl._open_position(
        st1, _pending("ETHUSD", ts_bar), _bar(ts_bar), {}, s, "1k", t1,
        acc1, spreads, ts_bar + 60)
    assert len(st1["open"]) == 1
    assert round(float(st1["open"][0]["notional"]), 2) == 700.0


def test_rule6_limit_is_the_tier_slot_count(monkeypatch):
    import contest_account as ca

    cs_path = Path(__import__("os").environ["SCOUT_CONSOLE_STATE"])
    cs = dict(_RULES6_OFF)
    cs["rule6_one_open_on"] = True
    cs_path.write_text(json.dumps(cs), encoding="utf-8")

    # $10k -> limit 2; $1k -> limit 1.
    monkeypatch.setattr(ca, "load_state", lambda: {"tier": 10000})
    assert ts.slot_shape_for_tier("10k")["slots"] == 2
    assert r6.current_open_limit() == 2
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


def test_console_rule6_label_reads_the_tier_slot_limit():
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "_r6_lim = (int(_ts_r6lbl.slot_shape_for_tier(_r6_tkey)" in src
    assert "Max {_r6_lim} open trade" in src
    assert "slot_shape_for_tier(" in (ROOT / "racer_live.py").read_text(encoding="utf-8")
    assert "max_open=int(slots)" in (ROOT / "racer_live.py").read_text(encoding="utf-8")


def _twin_env(monkeypatch, balance, tier_key, slots):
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
    for ci in (0, 1):
        O[ci, 0], H[ci, 0], L[ci, 0], C[ci, 0], V[ci, 0] = 100, 101, 99, 100, 1000
        # j=1: low 98.5 crosses the -1% stop; both slots close on the same bar.
        O[ci, 1], H[ci, 1], L[ci, 1], C[ci, 1], V[ci, 1] = 100, 100.2, 98.5, 98.8, 1000
        for j in range(2, nbars):
            O[ci, j], H[ci, j], L[ci, j], C[ci, j], V[ci, j] = 98.8, 99.0, 98.0, 98.8, 1000
    tier = rl._saved_tier_shape(tier_key, cfg["tiers"][tier_key],
                                balance=float(balance))
    assert int(tier["slots"]) == slots
    meta = {
        "rl": rl_mod, "bs": bs, "r6": r6_mod,
        "cfg": cfg, "sett": setting,
        "profiles": {"CHOP_RANGE": setting},
        "regime_by_g": {0: "CHOP_RANGE", 1: "CHOP_RANGE"},
        "events_by_t": {0: [(0, 0.03, 100.0, 0), (1, 0.03, 100.0, 0)]},
        "racer_by_t": {}, "no_racer_entries": True,
        "champion_path_enabled": False, "champion_active_by_g": {},
        "tier_key": tier_key, "tier": tier,
        "P": float(balance), "target": float(balance) * 1.12,
        "floor": float(balance) * 0.97,
        "half": {tw.COINS[0]: 0.0016925, tw.COINS[1]: 0.0016925},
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


def test_twin_10k_opens_two_5k_slots_and_closes_both_same_bar(monkeypatch):
    tw, st, tier, _setting = _twin_env(monkeypatch, 10000.0, "10k", 2)
    counters = {}
    ts_base = 1_800_000_000
    entered = tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert entered
    assert len(st["open"]) == 2, "twin must hold two positions at once at $10k"
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [5000.0, 5000.0]
    assert all(float(p["slot_usd"]) == 5000.0 for p in st["open"])
    assert counters.get("entries") == 2
    assert counters.get("entries_push") == 2
    # Both positions are live in state and each is capped at one $5,000 slot.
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
        {"pair": "BTC/USD", "entry_price": 100.0, "notional": 5000.0}, 99.0)
    assert abs(float(st["_cash"]) - (10000.0 + 2.0 * loss_one)) < 1e-6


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
