"""$1k balance-switch slots, spread-clearing floor, and twin two-slot variant.

Task 1 (Anthony, Jan 1 2027):
  - $1k below the saved switch balance (default $1,070): one trade at a time,
    ticket about $700.
  - From the switch balance: two $500 slots, both able to be open at once,
    combined exposure capped at $1,000.
  - Never open a ticket under the spread-clearing floor at the pair's measured
    spread; keep the $50 order floor and the spread cap as they are.

Task 2 (twin study only, default off):
  - Second slot only on a different coin with its own entry signal.
  - Two opens at least 3 minutes apart.
  - Combined open exposure never above slots x slot size.
  - Diagnostic overlap counters and optional per-trade log (TWIN_TRADE_LOG).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import config  # noqa: F401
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
    monkeypatch.setenv("SCOUT_GUARD_REFUSAL_LOG", str(tmp_path / "guard_refusals.jsonl"))


def _patch_live(monkeypatch, balance, tier=1000):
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
    acct = {"tier": int(tier), "contest_size": float(balance),
            "current_balance": float(balance),
            "floor": float(balance) * 0.97, "target": float(balance) * 1.12}
    monkeypatch.setattr(ca, "load_state", lambda: dict(acct))
    monkeypatch.setattr(ca, "death_line", lambda s=None: float(acct["floor"]))
    monkeypatch.setattr(ca, "win_line", lambda s=None: float(acct["target"]))
    return acct


def _pending(pair, ts_bar, px=100.0):
    return {"pair": pair, "signal_ts": ts_bar, "signal_px": px,
            "strength": 0.03, "trigger_px": px, "expires_ts": ts_bar,
            "entry_at_close": True}


def _bar(ts_bar, op=100.0, hi=101.0, lo=99.0, cl=100.0):
    return (ts_bar, op, hi, lo, cl, 1000.0)


def _tier(key, balance=None):
    return rl._saved_tier_shape(key, _cfg()["tiers"][key], balance=balance)


# ── Task 1: $1k switch shape and spread-clearing floor ───────────────────
def test_1k_shape_switches_at_saved_1070_balance(tmp_path):
    low = ts.slot_shape_for_tier("1k", path=ROOT / "console_tier_settings.json",
                                 balance=1069.99)
    assert low["slots"] == 1 and low["slot_usd"] == 700.0
    assert low["money_cap_usd"] == 700.0
    assert low["slot_switch_balance_usd"] == 1070.0

    high = ts.slot_shape_for_tier("1k", path=ROOT / "console_tier_settings.json",
                                  balance=1070.0)
    assert high["slots"] == 2 and high["slot_usd"] == 500.0
    assert high["money_cap_usd"] == 1000.0
    assert high["high_slots"] == 2 and high["high_slot_usd"] == 500.0
    assert high["low_slots"] == 1 and high["low_slot_usd"] == 700.0

    # The saved block's one dial is the switch balance; changing only it moves
    # the switch and keeps the two ticket shapes fixed.
    store = json.loads((ROOT / "console_tier_settings.json").read_text(encoding="utf-8"))
    store["blocks"]["1k"]["sizing"]["slot_switch_balance_usd"] = 1100.0
    ts.save_store(store, path=tmp_path / "tiers.json")
    assert ts.one_k_shape(balance=1099.0,
                          path=tmp_path / "tiers.json")["slots"] == 1
    hi1100 = ts.one_k_shape(balance=1100.0, path=tmp_path / "tiers.json")
    assert hi1100["slots"] == 2 and hi1100["slot_usd"] == 500.0
    assert hi1100["low_slot_usd"] == 700.0

    # Live racer helper reads the same balance-dependent shape.
    assert _tier("1k", 1000.0)["slot_usd"] == 700.0
    assert _tier("1k", 1069.0)["slots"] == 1
    hi = _tier("1k", 1070.0)
    assert hi["slots"] == 2 and hi["slot_usd"] == 500.0
    assert hi["money_cap_usd"] == 1000.0


def test_spread_clearing_floor_uses_tape_spreads_and_keeps_50_floor():
    # Per-coin smallest ticket whose net goal profit covers the measured spread
    # and at least the 1k net figure ($0.10).  Data: tape cost table.
    tape = json.loads((ROOT / "paper_ladder_livematch_2026_12_29.json")
                      .read_text(encoding="utf-8"))
    rows = tape["exact_cost_table_used"]
    needs = []
    over_cap = []
    for row in rows:
        rt = float(row["total_roundtrip_pct"])
        fl, why = rl.spread_clearing_floor_usd(
            0.03022, rt, push_usd=0.10, spread_cap_pct=2.5,
            min_ticket_usd=50.0)
        if rt > 2.5:
            assert fl is None and "spread cap" in why
            over_cap.append((row["pair_in_sim"], rt))
            continue
        assert fl == 50.0, (row, fl, why)
        needs.append(0.10 / (0.03022 - rt / 100.0))
    assert len(rows) == 54 and needs
    # Every per-coin spread-clearing ticket at the tape is under the $50 floor.
    assert max(needs) < 50.0
    # Same result against the live measured spread table.
    table = json.loads((ROOT / "spread_table.json").read_text(encoding="utf-8"))
    for name, row in table["pairs"].items():
        rt = float(row.get("avg_pct") or 0.0)
        if rt > 2.5:
            continue
        fl, why = rl.spread_clearing_floor_usd(0.03022, rt, 0.10, 2.5, 50.0)
        assert fl == 50.0, (name, rt, fl, why)
    # A spread at/above the goal or over the cap clears no ticket.
    assert rl.spread_clearing_floor_usd(0.03022, 3.022, 0.10, 5.0, 50.0)[0] is None
    assert rl.spread_clearing_floor_usd(0.03022, 2.6, 0.10, 2.5, 50.0)[0] is None


def test_live_1k_below_switch_one_700_ticket_above_two_500_slots(monkeypatch):
    s = _cfg()["active_setting"]
    ts_bar = 1_800_000_000
    spreads = {"BTC": {"avg_pct": 0.5}, "ETH": {"avg_pct": 0.5},
               "SOL": {"avg_pct": 0.5}}

    # Below $1,070: one $700 ticket, second entry refused.
    _patch_live(monkeypatch, 1069.99, tier=1000)
    st = {"open": [], "coin_last_entry": {}}
    acc = {"tier": 1000, "current_balance": 1069.99}
    assert rl._open_position(st, _pending("BTCUSD", ts_bar), _bar(ts_bar), {},
                             s, "1k", _tier("1k", 1069.99), acc, spreads,
                             ts_bar + 60)
    assert len(st["open"]) == 1
    assert round(float(st["open"][0]["notional"]), 2) == 700.0
    assert not rl._open_position(
        st, _pending("ETHUSD", ts_bar), _bar(ts_bar), {}, s, "1k",
        _tier("1k", 1069.99), acc, spreads, ts_bar + 60)

    # From $1,070: two $500 slots both open at once; third would be capped.
    _patch_live(monkeypatch, 1070.0, tier=1000)
    st2 = {"open": [], "coin_last_entry": {}}
    acc2 = {"tier": 1000, "current_balance": 1070.0}
    assert rl._open_position(st2, _pending("BTCUSD", ts_bar), _bar(ts_bar), {},
                             s, "1k", _tier("1k", 1070.0), acc2, spreads,
                             ts_bar + 60)
    assert rl._open_position(st2, _pending("ETHUSD", ts_bar), _bar(ts_bar), {},
                             s, "1k", _tier("1k", 1070.0), acc2, spreads,
                             ts_bar + 60)
    assert len(st2["open"]) == 2
    assert [round(float(p["notional"]), 2) for p in st2["open"]] == [500.0, 500.0]
    assert sum(float(p["notional"]) for p in st2["open"]) <= 1000.0
    assert not rl._open_position(
        st2, _pending("SOLUSD", ts_bar), _bar(ts_bar), {}, s, "1k",
        _tier("1k", 1070.0), acc2, spreads, ts_bar + 60)


def test_live_refuses_ticket_under_spread_floor_and_over_spread_cap(monkeypatch):
    s = dict(_cfg()["active_setting"])
    ts_bar = 1_800_000_000
    # Tiny risk makes the proposed ticket $37.44, under the $50 floor.
    s["risk_value"] = 0.001
    _patch_live(monkeypatch, 1000.0, tier=1000)
    st = {"open": [], "coin_last_entry": {}}
    acc = {"tier": 1000, "current_balance": 1000.0}
    spreads = {"BTC": {"avg_pct": 0.08}}
    assert not rl._open_position(st, _pending("BTCUSD", ts_bar), _bar(ts_bar),
                                 {}, s, "1k", _tier("1k", 1000.0), acc,
                                 spreads, ts_bar + 60)
    assert st["open"] == []
    assert st.get("spread_floor_skips") == 1

    # Spread over the 2.5% cap also refuses even a full slot ticket.
    s2 = dict(_cfg()["active_setting"])
    st2 = {"open": [], "coin_last_entry": {}}
    assert not rl._open_position(st2, _pending("BTCUSD", ts_bar), _bar(ts_bar),
                                 {}, s2, "1k", _tier("1k", 1000.0), acc,
                                 {"BTC": {"avg_pct": 2.6}}, ts_bar + 60)
    assert st2["open"] == []
    assert st2.get("spread_floor_skips") == 1


def test_rule6_open_limit_switches_with_1k_balance(monkeypatch):
    import contest_account as ca
    cs_path = Path(__import__("os").environ["SCOUT_CONSOLE_STATE"])
    cs = dict(_RULES6_OFF)
    cs["rule6_one_open_on"] = True
    cs_path.write_text(json.dumps(cs), encoding="utf-8")

    monkeypatch.setattr(ca, "load_state",
                        lambda: {"tier": 1000, "current_balance": 1000.0})
    assert r6.current_open_limit() == 1
    monkeypatch.setattr(ca, "load_state",
                        lambda: {"tier": 1000, "current_balance": 1069.99})
    assert r6.current_open_limit() == 1
    monkeypatch.setattr(ca, "load_state",
                        lambda: {"tier": 1000, "current_balance": 1070.0})
    assert r6.current_open_limit() == 2


def test_twin_1k_uses_switch_balance_and_ticket_sizes(monkeypatch):
    import numpy as np
    import paper_twin_2026_12_29 as tw

    cfg = _cfg()
    setting = dict(cfg["active_setting"])
    setting["stop"] = 0.01

    def _env(balance, slots):
        ncoins = len(tw.COINS)
        nbars = 4
        O = np.zeros((ncoins, nbars), dtype=np.float32)
        H = np.zeros((ncoins, nbars), dtype=np.float32)
        L = np.zeros((ncoins, nbars), dtype=np.float32)
        C = np.zeros((ncoins, nbars), dtype=np.float32)
        V = np.zeros((ncoins, nbars), dtype=np.float32)
        for ci in (0, 1):
            for j in range(nbars):
                O[ci, j], H[ci, j], L[ci, j], C[ci, j], V[ci, j] = (
                    100, 100.2, 99.8, 100, 1000)
        tier = rl._saved_tier_shape("1k", cfg["tiers"]["1k"], balance=balance)
        assert int(tier["slots"]) == slots
        meta = {
            "rl": rl, "bs": __import__("background_scanner"),
            "r6": r6, "cfg": cfg, "sett": setting,
            "profiles": {"CHOP_RANGE": setting},
            "regime_by_g": {0: "CHOP_RANGE"},
            "events_by_t": {0: [(0, 0.03, 100.0, 0), (1, 0.03, 100.0, 0)]},
            "racer_by_t": {}, "no_racer_entries": True,
            "champion_path_enabled": False, "champion_active_by_g": {},
            "tier_key": "1k", "tier": tier,
            "P": float(balance), "target": float(balance) * 1.12,
            "floor": float(balance) * 0.97,
            "half": {tw.COINS[0]: 0.0016925, tw.COINS[1]: 0.0016925},
            "spreads": {}, "suspended": None, "proven_picks_only": False,
            "no_guard": True, "liq_mode": "", "liq_thresholds": {},
            "market_rules": False, "coin_models": {}, "learners_on": False,
            "tl": None, "entry_mode": "live", "exit_mode": "A",
            "open_limit": 2, "slot_guard": False,
            "O": O, "H": H, "L": L, "C": C, "V": V,
        }
        monkeypatch.setattr(tw, "_META", meta)
        _patch_live(monkeypatch, balance, tier=1000)
        st = tw._init_racer_state()
        st["_cash"] = float(balance)
        st["_peak_balance"] = float(balance)
        st["_picks_track"] = {}
        return tw, st

    tw, st = _env(1000.0, 1)
    counters = {}
    ts_base = 1_800_000_000
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1
    assert round(float(st["open"][0]["notional"]), 2) == 700.0
    assert round(float(st["open"][0]["slot_usd"]), 2) == 700.0
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1

    tw, st = _env(1070.0, 2)
    counters = {}
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 2
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [500.0, 500.0]
    assert all(round(float(p["slot_usd"]), 2) == 500.0 for p in st["open"])
    assert sum(float(p["notional"]) for p in st["open"]) == 1000.0


# ── Task 2: twin two-slot variant guard, diagnostics, exposure cap ───────
def _twin_env_events(monkeypatch, events_by_t, nbars=8, slot_guard=False,
                     balance=25000.0, drop_at=None, spread=None,
                     slot_gap_min=0):
    import numpy as np
    import background_scanner as bs
    import paper_twin_2026_12_29 as tw

    cfg = _cfg()
    setting = dict(cfg["active_setting"])
    setting["stop"] = 0.01
    ncoins = len(tw.COINS)
    O = np.full((ncoins, nbars), 100.0, dtype=np.float32)
    H = np.full((ncoins, nbars), 100.2, dtype=np.float32)
    L = np.full((ncoins, nbars), 99.8, dtype=np.float32)
    C = np.full((ncoins, nbars), 100.0, dtype=np.float32)
    V = np.full((ncoins, nbars), 1000.0, dtype=np.float32)
    if drop_at is not None:
        for ci in (0, 1, 2):
            O[ci, drop_at], H[ci, drop_at] = 100.0, 100.2
            L[ci, drop_at], C[ci, drop_at] = 98.5, 98.8
    tier = rl._saved_tier_shape("25k", cfg["tiers"]["25k"], balance=balance)
    assert tier["slots"] == 2 and tier["slot_usd"] == 6000.0
    half = {tw.COINS[i]: 0.0016925 for i in range(3)}
    meta = {
        "rl": rl, "bs": bs, "r6": r6, "cfg": cfg, "sett": setting,
        "profiles": {"CHOP_RANGE": setting},
        "regime_by_g": {0: "CHOP_RANGE"},
        "events_by_t": events_by_t,
        "racer_by_t": {}, "no_racer_entries": True,
        "champion_path_enabled": False, "champion_active_by_g": {},
        "tier_key": "25k", "tier": tier,
        "P": float(balance), "target": float(balance) * 1.12,
        "floor": float(balance) * 0.97,
        "half": half,
        "spreads": spread or {},
        "suspended": None, "proven_picks_only": False,
        "no_guard": True, "liq_mode": "", "liq_thresholds": {},
        "market_rules": False, "coin_models": {}, "learners_on": False,
        "tl": None, "entry_mode": "live", "exit_mode": "A",
        "open_limit": 2, "slot_guard": bool(slot_guard),
        "slot_gap_min": int(slot_gap_min),
        "O": O, "H": H, "L": L, "C": C, "V": V,
    }
    monkeypatch.setattr(tw, "_META", meta)
    _patch_live(monkeypatch, balance, tier=25000)
    st = tw._init_racer_state()
    st["_cash"] = float(balance)
    st["_peak_balance"] = float(balance)
    st["_picks_track"] = {}
    return tw, st


def test_twin_variant_blocks_same_minute_and_same_coin_then_opens_different_coin_3m_later(monkeypatch):
    # g0 BTC opens.  g1 ETH is under 3 minutes -> blocked.  g3 BTC is 3
    # minutes but the same coin -> blocked.  g4 SOL is 4 minutes and a
    # different coin -> second slot opens.
    events = {
        0: [(0, 0.03, 100.0, 0)],
        1: [(1, 0.03, 100.0, 0)],
        3: [(0, 0.03, 100.0, 0)],
        4: [(2, 0.03, 100.0, 0)],
    }
    tw, st = _twin_env_events(monkeypatch, events, slot_guard=True)
    counters = {}
    ts_base = 1_800_000_000
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1
    assert st["open"][0]["pair"] == tw.COINS[0]

    tw._step_flat_entries(st, None, 1, None, 0, ts_base, counters)
    assert len(st["open"]) == 1, "second open under 3 minutes must wait"
    assert counters.get("slot_guard_min_gap_skip", 0) >= 1

    tw._step_flat_entries(st, None, 3, None, 0, ts_base, counters)
    assert len(st["open"]) == 1, "second slot on the same coin is refused"
    assert counters.get("slot_guard_same_coin_skip", 0) >= 1

    tw._step_flat_entries(st, None, 4, None, 0, ts_base, counters)
    assert len(st["open"]) == 2
    assert sorted(p["pair"] for p in st["open"]) == sorted(
        [tw.COINS[0], tw.COINS[2]])
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [6000.0, 6000.0]
    assert sum(float(p["notional"]) for p in st["open"]) == 12000.0
    assert counters.get("overlap_opens") == 1
    assert counters.get("overlap_open_gap_s_sum") == 240
    assert counters.get("overlap_same_minute_opens", 0) == 0
    assert counters.get("overlap_same_coin_opens", 0) == 0
    assert counters.get("max_open_exposure_cents") == 1_200_000


def test_twin_diagnostics_flag_same_minute_overlap_and_variant_prevents_it(monkeypatch):
    events = {0: [(0, 0.03, 100.0, 0), (1, 0.03, 100.0, 0)]}
    ts_base = 1_800_000_000
    # Baseline: two different coins open on the same minute (old behaviour).
    tw, st = _twin_env_events(monkeypatch, events, slot_guard=False)
    counters = {}
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 2
    assert counters.get("overlap_same_minute_opens") == 1
    assert counters.get("overlap_open_gap_lt3m") == 1
    assert counters.get("overlap_opens") == 1
    assert counters.get("max_open_exposure_cents") == 1_200_000
    assert all(p.get("_was_same_minute_overlap") for p in st["open"])

    # Variant: the same input opens only the first slot.
    tw, st = _twin_env_events(monkeypatch, events, slot_guard=True)
    counters = {}
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1
    assert counters.get("slot_guard_min_gap_skip", 0) >= 1
    assert counters.get("overlap_same_minute_opens", 0) == 0


def test_twin_variant_overlap_diagnostics_and_trade_log(monkeypatch, tmp_path):
    events = {0: [(0, 0.03, 100.0, 0)], 4: [(2, 0.03, 100.0, 0)]}
    tw, st = _twin_env_events(monkeypatch, events, slot_guard=True, drop_at=5)
    log = tmp_path / "trades.jsonl"
    monkeypatch.setenv("TWIN_TRADE_LOG", str(log))
    counters = {}
    ts_base = 1_800_000_000
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    tw._step_flat_entries(st, None, 4, None, 0, ts_base, counters)
    assert len(st["open"]) == 2
    import types
    tw._advance_bar_multi(st, 5, None, 0, ts_base,
                          types.SimpleNamespace(), counters)
    assert st["open"] == []
    assert counters.get("trades") == 2
    assert counters.get("overlap_trades") == 2
    assert counters.get("overlap_losing_trades") == 2
    assert counters.get("solo_trades", 0) == 0
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x]
    assert len(lines) == 2
    assert all(r["was_overlapped"] and not r["same_minute_overlap"] for r in lines)
    assert sorted(r["pair"] for r in lines) == sorted(
        [tw.COINS[0], tw.COINS[2]])


def test_combined_exposure_cap_clips_second_ticket_never_more_than_slots_times_size(monkeypatch):
    s = _cfg()["active_setting"]
    ts_bar = 1_800_000_000
    _patch_live(monkeypatch, 25000.0, tier=25000)
    t25 = _tier("25k", 25000.0)
    assert t25["slots"] == 2 and t25["slot_usd"] == 6000.0
    assert t25["money_cap_usd"] == 12000.0
    st = {"open": [{"pair": "BTC/USD", "notional": 9000.0,
                    "entry_ts": ts_bar - 600}],
          "coin_last_entry": {}}
    acc = {"tier": 25000, "current_balance": 25000.0}
    spreads = {"ETH": {"avg_pct": 0.5}}
    assert rl._open_position(st, _pending("ETHUSD", ts_bar), _bar(ts_bar), {},
                             s, "25k", t25, acc, spreads, ts_bar + 60)
    assert len(st["open"]) == 2
    total = sum(float(p["notional"]) for p in st["open"])
    assert round(total, 2) == 12000.0
    assert round(float(st["open"][1]["notional"]), 2) == 3000.0


def test_variant_is_twin_only_flag_and_default_off():
    src = (ROOT / "paper_twin_2026_12_29.py").read_text(encoding="utf-8")
    assert "--slot-guard" in src
    assert "--slot-gap-min" in src and "--money-cap-usd" in src
    assert 'TWIN_SLOT_GUARD' in src and 'TWIN_SLOT_GAP_MIN' in src
    assert 'SCOUT_TIER_MONEY_CAP_USD' in src
    assert '"slot_guard": bool(_slot_guard)' in src
    assert 'if not _slot_guard' in src and '_slot_guard_ok' in src
    # Live open position has no same-coin/3-minute variant gate.
    live = (ROOT / "racer_live.py").read_text(encoding="utf-8")
    assert "slot_guard" not in live


def test_money_cap_override_10000_on_25k_clips_second_ticket_to_4000(monkeypatch):
    monkeypatch.setenv("SCOUT_TIER_MONEY_CAP_USD", "10000")
    t25 = _tier("25k", 25000.0)
    assert t25["slots"] == 2 and t25["slot_usd"] == 6000.0
    assert t25["money_cap_usd"] == 10000.0
    assert ts.slot_shape_for_tier("10k")["slots"] == 1
    # The settled 1k switch shape is not touched by the non-1k study dial.
    assert ts.one_k_shape(balance=1070.0)["money_cap_usd"] == 1000.0

    s = _cfg()["active_setting"]
    ts_bar = 1_800_000_000
    _patch_live(monkeypatch, 25000.0, tier=25000)
    st = {"open": [{"pair": "BTC/USD", "notional": 6000.0,
                    "entry_ts": ts_bar - 600}],
          "coin_last_entry": {}}
    acc = {"tier": 25000, "current_balance": 25000.0}
    spreads = {"ETH": {"avg_pct": 0.5}}
    assert rl._open_position(st, _pending("ETHUSD", ts_bar), _bar(ts_bar), {},
                             s, "25k", t25, acc, spreads, ts_bar + 60)
    assert len(st["open"]) == 2
    assert round(float(st["open"][1]["notional"]), 2) == 4000.0
    assert round(sum(float(p["notional"]) for p in st["open"]), 2) == 10000.0


def test_twin_slot_gap_60_blocks_until_60_minutes_then_opens(monkeypatch):
    events = {
        0: [(0, 0.03, 100.0, 0)],
        59: [(1, 0.03, 100.0, 0)],
        60: [(1, 0.03, 100.0, 0)],
    }
    tw, st = _twin_env_events(monkeypatch, events, nbars=61, slot_gap_min=60)
    counters = {}
    ts_base = 1_800_000_000
    tw._step_flat_entries(st, None, 0, None, 0, ts_base, counters)
    assert len(st["open"]) == 1
    tw._step_flat_entries(st, None, 59, None, 0, ts_base, counters)
    assert len(st["open"]) == 1
    assert counters.get("slot_gap_min_skip", 0) >= 1
    tw._step_flat_entries(st, None, 60, None, 0, ts_base, counters)
    assert len(st["open"]) == 2
    assert [round(float(p["notional"]), 2) for p in st["open"]] == [6000.0, 6000.0]
    assert counters.get("overlap_opens") == 1
    assert counters.get("overlap_open_gap_s_sum") == 3600
    assert counters.get("max_open_exposure_cents") == 1_200_000
