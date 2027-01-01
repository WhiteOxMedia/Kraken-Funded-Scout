"""Focused checks for the approved rank 1 live contest rule (Dec 24, 2026)."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

import config
import racer_live as rl


ROOT = Path(__file__).resolve().parent
_RULES6_OFF = {
    "rule1_cushion_on": False, "rule2_coast_on": False,
    "rule3_breakeven_on": False, "rule4_streak_on": False,
    "rule5_filter_on": False, "rule6_one_open_on": False,
}


def _isolate_rules6(base: Path | None = None) -> None:
    """Keep these rank-1 baseline checks independent of the live 6 rules
    and the live BTC / coin-matrix / account state (clean clones lack them)."""
    d = base or Path(tempfile.mkdtemp(prefix="rank1_rules6_"))
    p = d / "console_state.json"
    p.write_text(json.dumps(_RULES6_OFF), encoding="utf-8")
    os.environ["SCOUT_CONSOLE_STATE"] = str(p)
    os.environ["SCOUT_RULES6_JOURNAL"] = str(d / "contest_rules6_journal.jsonl")
    os.environ["SCOUT_RULES6_STATE"] = str(d / "contest_rules6_state.json")


@pytest.fixture(autouse=True)
def _rules6_off(monkeypatch, tmp_path):
    p = tmp_path / "console_state.json"
    p.write_text(json.dumps(_RULES6_OFF), encoding="utf-8")
    monkeypatch.setenv("SCOUT_CONSOLE_STATE", str(p))
    monkeypatch.setenv("SCOUT_RULES6_JOURNAL", str(tmp_path / "contest_rules6_journal.jsonl"))
    monkeypatch.setenv("SCOUT_RULES6_STATE", str(tmp_path / "contest_rules6_state.json"))


def _cfg():
    return json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))


def test_config_matches_approved_rank1():
    live = _cfg()
    s = live["active_setting"]
    assert s["family"] == "thrust"
    assert s["params"]["mins"] == 24
    assert s["params"]["mv"] == 0.02601
    f = s["filters"]
    assert f["avg_1h"] == "above"
    assert f["trend_5m"] == "down"
    assert f["spread_cap_pct"] == 2.5
    assert f["cooldown_min"] == 14
    assert f["hour_len"] == 24
    assert s["goal"] == 0.03022
    assert s["stop"] == 0.02671
    assert s["hold"] == 1127
    assert s["partial"] == "none"
    assert s["ladder"] == "none"
    assert live["live_rule_lock"]["setting_sha256"] == rl._setting_hash(s)
    # 54 contest pairs from config.py, with Kraken's XDGUSD symbol for DOGE.
    assert len(rl.COINS) == 54
    assert len(rl.COINS) == len(config.TradingConfig().trading_pairs)
    assert all("/" not in c for c in rl.COINS)
    expected = {p.replace("/", "").upper() for p in config.TradingConfig().trading_pairs}
    expected = {"XDGUSD" if x == "DOGEUSD" else x for x in expected}
    assert set(rl.COINS) == expected
    assert "XDGUSD" in rl.COINS and "DOGEUSD" not in rl.COINS
    assert rl._pair_db("DOGE/USD") == "XDGUSD"
    assert rl._coin_short("XDGUSD") == "DOGE"
    assert rl._pair_display("XDGUSD") == "DOGE/USD"
    assert rl._spread_pct({"DOGE": {"avg_pct": 0.25}}, "XDGUSD") == 0.25


def test_open_trade_keeps_old_setting():
    state_p = ROOT / "racer_live_state.json"
    acct_p = ROOT / "contest_account.json"
    if not state_p.is_file() or not acct_p.is_file():
        return  # live runtime state is not committed in a clean clone
    state = json.loads(state_p.read_text(encoding="utf-8"))
    for pos in state.get("open") or []:
        snap = pos.get("setting") or {}
        assert snap.get("goal") == 0.02
        assert snap.get("stop") == 0.015
        assert snap.get("hold") == 180
    acct = json.loads(acct_p.read_text(encoding="utf-8"))
    rows = acct.get("racer_open_trades") or {}
    if isinstance(rows, dict):
        rows = [dict(v, _key=k) for k, v in rows.items() if isinstance(v, dict)]
    if rows:
        assert any((p.get("_key") or p.get("trade_id") or p.get("tradeId"))
                   == "BUY:NEAR-1798150620" for p in rows)
        for p in rows:
            if (p.get("_key") or p.get("trade_id") or p.get("tradeId")) == "BUY:NEAR-1798150620":
                snap = p.get("setting") or {}
                assert (snap.get("goal"), snap.get("stop"), snap.get("hold")) == (
                    0.02, 0.015, 180)
                assert p.get("goal_pct") == 2.0


def test_push_text_carries_exact_levels():
    s = _cfg()["active_setting"]
    tier = _cfg()["tiers"]["25k"]
    text = rl.format_buy_push(
        "NEAR/USD", 2.0, 295.25, 14.76, 25000.0, "25k", tier, s,
        "test", full_plan=True)
    assert "goal +3.022%" in text, text
    assert "Stop: -2.671%" in text, text
    assert "Hold limit: 1127 min" in text, text
    assert "+2.601% move over 24 min" in text, text
    assert "price above 1h avg" in text, text
    assert "5m trend down" in text, text
    assert "spread <= 2.5%" in text, text
    assert "cooldown 14m" in text, text
    assert "54 contest coins" in text, text
    # Old open trade keeps its own old push levels.
    old = {"family": "thrust", "params": {"mins": 24, "mv": 0.025},
           "goal": 0.02, "stop": 0.015, "hold": 180, "risk_value": 0.05}
    old_txt = rl.format_buy_push(
        "NEAR/USD", 2.2355, 295.25, 14.76, 25000.0, "25k", tier, old,
        "open trade", full_plan=True)
    assert "goal +2%" in old_txt
    assert "Stop: -1.5%" in old_txt
    assert "Hold limit: 180 min" in old_txt


def _db():
    d = tempfile.mkdtemp(prefix="rank1_")
    p = Path(d) / "t.sqlite"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE ohlcv1m (pair TEXT, ts INTEGER, open REAL, "
                "high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY (pair, ts))")
    return con


def _add_minutes(con, pair, start, end, price_fn):
    rows = []
    for ts in range(start, end + 1, 60):
        px = float(price_fn(ts))
        rows.append((pair, ts, px, px, px, px, 100.0))
    con.executemany(
        "INSERT OR REPLACE INTO ohlcv1m VALUES (?,?,?,?,?,?,?)", rows)


def _signal(con, pair, ts_b, filters, spreads, mins=24):
    row = con.execute(
        "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair=? AND ts=?", (pair, ts_b)).fetchone()
    return rl.signal_strength(con, pair, ts_b, row, mins,
                              filters=filters, spreads=spreads)


def test_filters_and_cooldown_semantics():
    con = _db()
    pair = "AKEUSD"  # not a contest pair; synthetic test only
    ts_b = 1_800_000_000 // 60 * 60
    start = ts_b - 24 * 60
    # Previous 24m-ago close = 100.0 (missing bar at exact t-24 is not needed
    # because nearest at or before is within an hour).  Price rises to 103.0
    # at t-5, then dips to 102.8 at t (5m down), above the 1h average.
    def px(ts):
        if ts == ts_b - 24 * 60:
            return 100.0
        if ts == ts_b - 5 * 60:
            return 103.0
        if ts == ts_b:
            return 102.8
        if ts < ts_b - 24 * 60:
            return 99.0
        return 100.5
    _add_minutes(con, pair, start - 3600, ts_b, px)
    s = _cfg()["active_setting"]
    f = s["filters"]
    spreads = {"AKE": {"avg_pct": 0.5}}
    sig = _signal(con, pair, ts_b, f, spreads)
    assert sig is not None and sig["px"] == 102.8
    assert sig["strength"] > 0.02601

    # spread cap fails at 2.51%
    assert _signal(con, pair, ts_b, f, {"AKE": {"avg_pct": 2.51}}) is None
    assert _signal(con, pair, ts_b, f, {"AKE": {"avg_pct": 2.5}}) is not None

    # 5m trend down fails if t close is above t-5 close.
    _add_minutes(con, pair, ts_b - 5 * 60, ts_b - 5 * 60, lambda _t: 101.0)
    assert _signal(con, pair, ts_b, f, spreads) is None
    # price below 1h average fails: make earlier bars expensive but keep 24m
    # momentum positive by lowering t-24 to 100 and raising earlier to 200.
    def px_high_avg(ts):
        if ts == ts_b - 24 * 60:
            return 100.0
        if ts == ts_b - 5 * 60:
            return 103.0
        if ts == ts_b:
            return 102.8
        return 200.0
    _add_minutes(con, pair, start - 3600, ts_b, px_high_avg)
    assert _signal(con, pair, ts_b, f, spreads) is None

    # cooldown: 13m since last entry fails, 14m passes.
    state = {"coin_last_entry": {pair: ts_b - 13 * 60}}
    assert not rl._cooldown_ok(state, pair, ts_b, s)
    state = {"coin_last_entry": {pair: ts_b - 14 * 60}}
    assert rl._cooldown_ok(state, pair, ts_b, s)

    # Old unfiltered rule still requires a green bar and uses no cooldown.
    assert rl._cooldown_ok({"coin_last_entry": {pair: ts_b}}, pair, ts_b,
                           {"params": {"mins": 24, "mv": 0.025}}) is True

    # Rule text for filtered rule.
    assert "2.601%" in rl._entry_rule_text(s)
    assert "54 contest coins" in rl._entry_rule_text(s)


def test_filtered_rule_enters_at_signal_close():
    from pathlib import Path as _P
    s = _cfg()["active_setting"]
    # Verify entry_at_close path uses signal_px, not a trigger buffer, and
    # that the position snapshot is the new rule.
    tier = {"start": 25000, "slot_usd": 5000, "slots": 1, "unit": 1}
    account = {"current_balance": 25000}
    state = {"open": [], "coin_last_entry": {}}
    pending = {
        "pair": "AKEUSD", "signal_ts": 1_800_000_000,
        "signal_px": 102.8, "strength": 0.028,
        "trigger_px": 102.8, "expires_ts": 1_800_000_000,
        "entry_at_close": True,
    }
    bar = (1_800_000_000, 103.5, 104.0, 102.5, 102.8, 100.0)
    import contest_account as ca
    import background_scanner as bs
    orig_entry = ca.record_racer_entry
    orig_t_open, orig_w_open = bs.racer_trade_open, bs.racer_watch_open
    called = {}

    def rec_entry(**kw):
        called["entry"] = (kw["entry"], kw["goal_pct"], kw["setting"].get("goal"))
        return {"entry": kw["entry"], "size": kw["size"]}

    def t_open(*a, **kw):
        called["trade_open"] = a

    def w_open(pair, entry, notional, goal_pct, hold, tid, **kw):
        called["watch_open"] = (entry, goal_pct, hold, tid)

    ca.record_racer_entry = rec_entry
    bs.racer_trade_open = t_open
    bs.racer_watch_open = w_open
    try:
        ok = rl._open_position(state, pending, bar, {}, s, "25k", tier,
                               account, {"AKE": {"avg_pct": 0.5}},
                               1_800_000_060)
    finally:
        ca.record_racer_entry = orig_entry
        bs.racer_trade_open = orig_t_open
        bs.racer_watch_open = orig_w_open
    assert ok
    assert called["entry"] == (102.8, 3.022, 0.03022)
    # The tier's saved slot count is the open-position limit (Jan 1 2027):
    # $25k has two $6,000 slots, and a third position is refused.
    assert rl._open_position(
        state, pending, (1_800_000_060, 102.8, 103.0, 102.0, 102.9, 100.0),
        {}, s, "25k", tier, account,
        {"AKE": {"avg_pct": 0.5}}, 1_800_000_120)
    assert len(state["open"]) == 2
    assert not rl._open_position(
        state, pending, (1_800_000_060, 102.8, 103.0, 102.0, 102.9, 100.0),
        {}, s, "25k", tier, account,
        {"AKE": {"avg_pct": 0.5}}, 1_800_000_180)
    assert len(state["open"]) == 2
    assert called["watch_open"][1] == 0.03022 * 100.0
    assert called["watch_open"][2] == 1127
    assert state["coin_last_entry"]["AKEUSD"] == 1_800_000_000
    pos = state["open"][0]
    assert pos["entry_price"] == 102.8
    assert pos["setting"] == s


def test_one_k_entry_follows_the_saved_slot_shape():
    cfg = _cfg()
    s = cfg["active_setting"]
    tier = cfg["tiers"]["1k"]
    assert tier.get("size_frac") == 0.0, tier
    # $1k approved saved shape: one $700 slot below $1,070; two $500 slots
    # from $1,070.
    for bal, want in ((1000.0, 700.0), (1031.5, 700.0), (1069.0, 700.0),
                      (1070.0, 500.0), (1120.0, 500.0)):
        t_eff = rl._saved_tier_shape("1k", tier, balance=bal)
        _, notional, _ = rl._risk_values(s, t_eff, bal)
        assert abs(notional - want) < 1e-9, (bal, notional, want)
    for key in ("10k", "25k", "100k"):
        t = cfg["tiers"][key]
        assert not t.get("size_frac"), t
        _, notional, _ = rl._risk_values(s, t, float(t["start"]))
        assert abs(notional - float(t["slot_usd"])) < 1e-9, (key, notional)
    # New entry through _open_position uses the saved $1k slot size ($700
    # below the $1,070 switch).
    import contest_account as ca
    import background_scanner as bs
    state = {"open": [], "coin_last_entry": {}}
    pending = {
        "pair": "AKEUSD", "signal_ts": 1_800_000_000,
        "signal_px": 102.8, "strength": 0.028,
        "trigger_px": 102.8, "expires_ts": 1_800_000_000,
        "entry_at_close": True,
    }
    bar = (1_800_000_000, 103.5, 104.0, 102.5, 102.8, 100.0)
    orig_entry = ca.record_racer_entry
    orig_t_open, orig_w_open = bs.racer_trade_open, bs.racer_watch_open
    orig_veto = bs.death_line_watch_veto
    called = {}

    def rec_entry(**kw):
        called["size"] = kw["size"]
        return {"entry": kw["entry"], "size": kw["size"]}

    ca.record_racer_entry = rec_entry
    bs.racer_trade_open = lambda *a, **kw: None
    bs.racer_watch_open = lambda *a, **kw: None
    bs.death_line_watch_veto = lambda *a, **kw: {"blocked": False}
    try:
        ok = rl._open_position(
            state, pending, bar, {}, s, "1k", tier,
            {"current_balance": 1031.5}, {"AKE": {"avg_pct": 0.5}},
            1_800_000_060)
    finally:
        ca.record_racer_entry = orig_entry
        bs.racer_trade_open = orig_t_open
        bs.racer_watch_open = orig_w_open
        bs.death_line_watch_veto = orig_veto
    assert ok and state["open"], state
    pos = state["open"][0]
    assert abs(float(pos["notional"]) - 700.0) < 1e-9, pos["notional"]
    assert abs(float(called["size"]) - 700.0) < 1e-9, called
    assert float(pos.get("size_frac") or 0.0) == 0.0, pos.get("size_frac")
    # The slot cap stays on after a champion size multiplier.
    import overwatch_optimizer as ow
    state2 = {"open": [], "coin_last_entry": {}}
    pending2 = dict(pending, champion={"source": "BOUNCE", "pair": "AKE/USD",
                                       "confidence": 90.0})
    old_mult = ow.size_multiplier
    ow.size_multiplier = lambda: 1.5
    ca.record_racer_entry = rec_entry
    bs.racer_trade_open = lambda *a, **kw: None
    bs.racer_watch_open = lambda *a, **kw: None
    bs.death_line_watch_veto = lambda *a, **kw: {"blocked": False}
    try:
        ok2 = rl._open_position(
            state2, pending2, bar, {}, s, "1k", tier,
            {"current_balance": 1031.5}, {"AKE": {"avg_pct": 0.5}},
            1_800_000_060)
    finally:
        ow.size_multiplier = old_mult
        ca.record_racer_entry = orig_entry
        bs.racer_trade_open = orig_t_open
        bs.racer_watch_open = orig_w_open
        bs.death_line_watch_veto = orig_veto
    assert ok2 and state2["open"], state2
    pos2 = state2["open"][0]
    assert abs(float(pos2["notional"]) - 700.0) < 1e-9, pos2["notional"]
    assert float(pos2["notional"]) <= 700.0 + 1e-9


def main():
    _isolate_rules6()
    test_config_matches_approved_rank1()
    test_open_trade_keeps_old_setting()
    test_push_text_carries_exact_levels()
    test_filters_and_cooldown_semantics()
    test_filtered_rule_enters_at_signal_close()
    test_one_k_entry_follows_the_saved_slot_shape()
    print("PASS rank1 live rule tests")


if __name__ == "__main__":
    main()
