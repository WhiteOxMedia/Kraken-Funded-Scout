"""Tests for the paper self-improving action-plan loop (plan_loop)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plan_loop import config as C          # noqa: E402
from plan_loop import ladder, live_feed, real_balance, small_rules  # noqa: E402
from plan_loop import loop as LP          # noqa: E402
from plan_loop import walkforward as WF   # noqa: E402
from plan_loop.plans import (RULES, TIDES, build_catalog, make_plan,  # noqa: E402
                             to_watch_plan)
from plan_loop.sim import simulate        # noqa: E402
from plan_loop.tape import Tape, load_tape  # noqa: E402


@pytest.fixture(autouse=True)
def _offline_real_balance(monkeypatch):
    """Tests never read the real Kraken account; paper fallback unless overridden."""
    monkeypatch.setattr(LP, "read_kraken_usd",
                        lambda timeout=None: {"ok": False, "usd": None,
                                              "source": "kraken_readonly_usd",
                                              "error": "test: offline"})


def _tape(closes, pairs=None, spread=None, high_pad=0.001, low_pad=0.001):
    closes = [np.asarray(c, dtype=float) for c in closes]
    n = len(closes[0])
    pairs = pairs or [f"P{i}" for i in range(len(closes))]
    ts = np.arange(n, dtype=np.int64) * 300
    c = np.vstack(closes)
    o = c.copy()
    h = c * (1.0 + high_pad)
    l = c * (1.0 - low_pad)
    sp = np.zeros(len(closes)) if spread is None else np.asarray(spread, dtype=float)
    return Tape(pairs, ts, o, h, l, c, sp)


def _plan(sleeve=1000, alloc=0.9, fee=0.0, stop=50.0, hold=2, target=0.0,
          tide="none", entry_spec=None, plan_id=None, exit_type="target", fade_ma=None):
    return {
        "id": plan_id or f"{sleeve}-test",
        "sleeve": sleeve,
        "alloc_frac": alloc,
        "fee_side_pct": fee,
        "stop_pct": stop,
        "hold_bars": hold,
        "tide": tide,
        "entry": "mom",
        "entry_desc": "test",
        "entry_spec": entry_spec or {"type": "mom", "bars": 2, "min_pct": -100.0},
        "exit_type": exit_type,
        "target_pct": target,
        "fade_ma": fade_ma,
        "tide_desc": "test",
    }


def _eval(plan, passed=True, train=5.0, w1=2.0, w2=1.5, trades=12):
    def br(net, n):
        return {"net_pct": net, "n_trades": n, "wins": max(0, n // 2),
                "win_rate_pct": 50.0, "avg_trade_pct": net / max(n, 1),
                "max_dd_pct": 3.0, "ticket_blocks": 0, "final_balance": 1000.0}
    return {
        "plan": plan,
        "train": br(train, trades),
        "unseen1": br(w1, trades),
        "unseen2": br(w2, trades),
        "passed": passed,
        "gate_reasons": [] if passed else ["forced"],
        "expectation": {
            "avg_trade_pct": (w1 + w2) / (2 * trades),
            "per_window_net_pct": (w1 + w2) / 2.0,
            "unseen_trades": trades * 2,
            "train_net_pct": train,
            "unseen1_net_pct": w1,
            "unseen2_net_pct": w2,
        },
    }


def _tmp_paths(tmp_path):
    d = tmp_path / "paper_plan_loop"
    return {
        "dir": d,
        "state": d / "state.json",
        "settings": d / "settings.json",
        "changes": d / "changes.jsonl",
        "trades": d / "paper_trades.jsonl",
    }


# ── catalog ────────────────────────────────────────────────────────────────
def test_catalog_has_full_rules_for_every_sleeve():
    cat = build_catalog()
    assert len(cat) == len(C.SLEEVES) * len(RULES) * len(TIDES) * len(C.ALLOC_FRACS)
    for p in cat:
        for key in ("entry", "entry_spec", "exit_type", "target_pct", "stop_pct",
                    "hold_bars", "tide", "sleeve", "alloc_frac", "fee_side_pct"):
            assert key in p
        assert p["sleeve"] in C.SLEEVES
    assert {p["sleeve"] for p in cat} == {91, 250, 1000, 2500, 10000}
    assert len({p["id"] for p in cat}) == len(cat)


def test_catalog_has_no_one_minute_burst_rule():
    for p in build_catalog():
        spec = p["entry_spec"]
        bars = [v for k, v in spec.items() if k in ("bars", "ma_fast", "ma_slow",
                                                    "hold_ma", "trend_ma", "score_ma")]
        assert min(bars) >= 24          # at least 2 hours on 5m bars
        assert p["hold_bars"] >= 144    # at least 12 hours


def test_tape_is_the_pinned_aligned_5m_tape():
    from plan_loop import config as _C
    if not Path(_C.TAPE_PATH).is_file():
        pytest.skip("pinned 5m tape is not present (scratch/ is gitignored runtime data)")
    tape = load_tape()
    assert len(tape.pairs) == 29
    assert tape.n_bars == 52705
    assert "BTC" in tape.idx
    assert tape.spread_pct.min() >= 0.0 and tape.spread_pct.max() < 5.0


# ── simulator ──────────────────────────────────────────────────────────────
def test_ticket_floor_blocks_a_plan_below_50_dollars():
    tape = _tape([100 * (1.001 ** np.arange(40))])
    blocked = _plan(sleeve=91, alloc=0.50, plan_id="blocked")
    r = simulate(blocked, tape, 0, 40)
    assert r["n_trades"] == 0
    assert r["ticket_blocks"] > 0
    allowed = _plan(sleeve=91, alloc=0.90, plan_id="allowed")
    r2 = simulate(allowed, tape, 0, 40)
    assert r2["n_trades"] >= 1


def test_round_trip_costs_are_charged(monkeypatch):
    monkeypatch.setattr(C, "SLIP_PCT_PER_SIDE", 0.0)
    tape = _tape([np.full(30, 100.0)])
    p = _plan(sleeve=1000, alloc=0.9, fee=0.5, hold=3, plan_id="cost")
    r = simulate(p, tape, 0, 7)
    assert r["n_trades"] == 1
    t = r["trades"][0]
    expected = ((1 - 0.005) / (1 + 0.005) - 1.0) * 100.0
    assert t["net_pct"] == pytest.approx(expected, abs=0.01)
    assert r["net_pct"] < 0.0


def test_higher_fee_gives_worse_net(monkeypatch):
    monkeypatch.setattr(C, "SLIP_PCT_PER_SIDE", 0.0)
    tape = _tape([100 * (1.002 ** np.arange(60))])
    low = simulate(_plan(sleeve=10000, fee=0.10, hold=20, plan_id="lo"), tape, 0, 60)
    high = simulate(_plan(sleeve=10000, fee=0.80, hold=20, plan_id="hi"), tape, 0, 60)
    assert low["n_trades"] >= 1 and high["n_trades"] >= 1
    assert low["net_pct"] > high["net_pct"]


def test_stop_exits_and_books_a_loss():
    tape = _tape([100.0 * (0.99 ** np.arange(30))], high_pad=0.0, low_pad=0.0)
    p = _plan(sleeve=1000, alloc=0.9, fee=0.0, stop=2.0, hold=100, plan_id="stop")
    r = simulate(p, tape, 0, 30)
    assert r["n_trades"] >= 1
    assert r["trades"][0]["reason"] == "stop"
    assert r["trades"][0]["net_pct"] < 0.0


def test_tide_off_blocks_entries():
    tape = _tape([100 * (1.001 ** np.arange(40))], pairs=["BTC"])
    tape._tides["btc_ma288"] = np.zeros(40, dtype=bool)
    p = _plan(tide="btc_ma288", plan_id="tide")
    r = simulate(p, tape, 0, 40)
    assert r["n_trades"] == 0


def test_tide_flip_closes_the_position():
    tape = _tape([np.full(40, 100.0)], pairs=["BTC"])
    tide = np.ones(40, dtype=bool)
    tide[3:] = False          # signal at bar 1 -> entry bar 2; tide off at bar 3
    tape._tides["btc_ma288"] = tide
    p = _plan(tide="btc_ma288", hold=100, plan_id="tideflip")
    r = simulate(p, tape, 0, 40)
    assert r["n_trades"] >= 1
    assert r["trades"][0]["reason"] == "tide_off"


# ── walk-forward gate ──────────────────────────────────────────────────────
def _fake_sim_factory(results):
    def fake(plan, tape, a, b):
        key = plan.get("_key")
        return dict(results[key])
    return fake


def _sim_row(net, n):
    return {"net_pct": net, "n_trades": n, "wins": 0, "win_rate_pct": 0.0,
            "avg_trade_pct": net / max(n, 1), "max_dd_pct": 1.0,
            "ticket_blocks": 0, "final_balance": 1000.0}


def test_gate_needs_positive_net_and_enough_trades_on_both_unseen_windows(monkeypatch):
    monkeypatch.setattr(C, "BARS_PER_DAY", 1)
    monkeypatch.setattr(C, "TRAIN_WINDOW_DAYS", (0, 10))
    monkeypatch.setattr(C, "UNSEEN_WINDOWS_DAYS", ((10, 20), (20, 30)))
    monkeypatch.setattr(C, "MIN_TRADES_WINDOW", 3)
    monkeypatch.setattr(C, "MIN_TRADES_TOTAL", 6)
    monkeypatch.setattr(C, "MIN_TRAIN_TRADES", 3)

    class T:
        n_bars = 100

    calls = {"n": 0}
    def fake(plan, tape, a, b):
        calls["n"] += 1
        seq = plan["_seq"]
        return _sim_row(*seq[calls["n"] - 1])
    monkeypatch.setattr(WF, "simulate", fake)

    good = _plan(plan_id="good"); good["_seq"] = [(5.0, 8), (2.0, 4), (1.0, 4)]
    calls["n"] = 0
    ev = WF.evaluate_plan(good, T())
    assert ev["passed"] is True

    bad = _plan(plan_id="bad"); bad["_seq"] = [(5.0, 8), (2.0, 4), (-0.5, 4)]
    calls["n"] = 0
    ev = WF.evaluate_plan(bad, T())
    assert ev["passed"] is False
    assert any("unseen2" in r for r in ev["gate_reasons"])

    thin = _plan(plan_id="thin"); thin["_seq"] = [(5.0, 8), (2.0, 2), (1.0, 4)]
    calls["n"] = 0
    ev = WF.evaluate_plan(thin, T())
    assert ev["passed"] is False
    assert any("trades" in r for r in ev["gate_reasons"])


# ── loop: promote, settings, log, watch, demote ────────────────────────────
def test_live_mode_is_locked_without_flag(monkeypatch):
    monkeypatch.delenv(C.LIVE_FLAG_ENV, raising=False)
    with pytest.raises(RuntimeError):
        LP.paths("live")


def test_cycle_promotes_best_and_writes_paper_files(monkeypatch, tmp_path):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    a = _plan(sleeve=250, plan_id="A"); a["entry"] = "mom12h"
    b = _plan(sleeve=250, plan_id="B"); b["entry"] = "mom12h"
    results = [_eval(a, train=8.0, w1=2.5, w2=1.0),
               _eval(b, train=3.0, w1=1.0, w2=0.5)]
    monkeypatch.setattr(LP, "evaluate_catalog", lambda tape, cat, progress=None: results)
    out = LP.run_cycle("paper", tape=object(), catalog=[a, b])
    assert out["sleeves"][250]["champion"] == "A"
    st = json.loads(paths["state"].read_text(encoding="utf-8"))
    assert st["sleeves"]["250"]["champion"]["plan"]["id"] == "A"
    settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
    assert settings["mode"] == "paper"
    assert settings["sleeves"]["250"]["plan_id"] == "A"
    assert settings["sleeves"]["1000"] is None
    log = [json.loads(x) for x in paths["changes"].read_text(encoding="utf-8").splitlines()]
    assert len(log) == 1
    assert log[0]["action"] == "promote" and log[0]["plan_id"] == "A"
    assert log[0]["reason"]
    assert log[0]["numbers"]["unseen1_net_pct"] == 2.5
    assert log[0]["numbers"]["train_net_pct"] == 8.0
    # live settings path is never written by a paper cycle
    assert not (C.LIVE_SETTINGS).exists() or C.LIVE_SETTINGS.read_text(encoding="utf-8") != paths["settings"].read_text(encoding="utf-8")


def test_watch_demotes_below_expectation_and_promotes_next(monkeypatch, tmp_path):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    monkeypatch.setattr(LP, "bars_per_day", lambda tape_: 1)
    monkeypatch.setattr(C, "MIN_WATCH_TRADES", 1)

    # Falling paper window: any trade loses.
    closes = 100.0 * (0.985 ** np.arange(20))
    tape = _tape([closes])
    common = dict(entry_spec={"type": "mom", "bars": 2, "min_pct": -100.0},
                  tide="none", stop=50.0, hold=1, target=0.0,
                  exit_type="target", fade_ma=None, alloc=0.9,
                  fee=0.0, sleeve=250)
    a = _plan(plan_id="A", **common)
    b = _plan(plan_id="B", **common)
    ea = _eval(a, train=8.0, w1=2.5, w2=1.0, trades=10)
    eb = _eval(b, train=3.0, w1=1.0, w2=0.5, trades=10)
    eb["expectation"]["avg_trade_pct"] = -100.0    # B never falls below its "expectation"
    eb["expectation"]["per_window_net_pct"] = -100.0
    monkeypatch.setattr(LP, "evaluate_catalog", lambda tape_, cat, progress=None: [ea, eb])
    LP.run_cycle("paper", tape=object(), catalog=[a, b])
    before = [json.loads(x) for x in paths["changes"].read_text(encoding="utf-8").splitlines()]
    assert before[-1]["action"] == "promote" and before[-1]["plan_id"] == "A"

    w = LP.run_watch("paper", tape=tape)
    assert w["sleeves"][250]["final_plan_id"] == "B"
    st = json.loads(paths["state"].read_text(encoding="utf-8"))
    assert st["sleeves"]["250"]["champion"]["plan"]["id"] == "B"
    assert [d["plan_id"] for d in st["sleeves"]["250"]["demoted"]] == ["A"]
    log = [json.loads(x) for x in paths["changes"].read_text(encoding="utf-8").splitlines()]
    demote = [x for x in log if x["action"] == "demote"]
    promote_b = [x for x in log if x["action"] == "promote" and x["plan_id"] == "B"]
    assert len(demote) == 1 and demote[0]["plan_id"] == "A"
    assert demote[0]["reason"] and "paper_trades" in demote[0]["numbers"]
    assert demote[0]["numbers"]["paper_net_pct"] < demote[0]["numbers"]["expected_net_pct"]
    assert len(promote_b) == 1
    assert "after demotion of A" in promote_b[0]["reason"]
    assert promote_b[0]["numbers"]["unseen1_net_pct"] == 1.0
    settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
    assert settings["sleeves"]["250"]["plan_id"] == "B"
    assert paths["trades"].exists()

    # Re-testing must not promote the demoted plan A again.
    LP.run_cycle("paper", tape=object(), catalog=[a, b])
    st2 = json.loads(paths["state"].read_text(encoding="utf-8"))
    assert st2["sleeves"]["250"]["champion"]["plan"]["id"] == "B"


def test_live_flag_unlocks_live_mode_only_when_set(monkeypatch):
    monkeypatch.setenv(C.LIVE_FLAG_ENV, "1")
    p = LP.paths("live")
    assert p["settings"] == C.LIVE_SETTINGS
    assert p["settings"] != C.PAPER_SETTINGS


# ── growth ladder ──────────────────────────────────────────────────────────
def test_ladder_rungs_and_scout_tiers():
    st = LP._empty_state("paper")
    rungs = ladder.build_rungs(st)
    assert [r["id"] for r in rungs] == [
        "rung_50_150", "rung_150_500", "rung_500_1000",
        "scout_1k", "scout_10k", "scout_25k", "scout_100k"]
    assert [r["sleeve"] for r in rungs[:3]] == [91, 250, 1000]
    assert [r["status"] for r in rungs[:3]] == ["cash", "cash", "cash"]
    assert [r["plan_id"] for r in rungs[3:]] == [
        "scout-1k", "scout-10k", "scout-25k", "scout-100k"]
    assert all(r["status"] == "scout" for r in rungs[3:])
    # Scout's own live plan is read from racer_config.json (read only).
    assert rungs[3]["plan"]["family"] == "thrust"
    assert rungs[3]["plan"]["slots"] == 1
    assert rungs[4]["plan"]["slots"] == 2
    assert ladder.initial_rung_id(rungs, 91) == "rung_50_150"
    assert ladder.initial_rung_id(rungs, 149.0) == "rung_50_150"
    assert ladder.initial_rung_id(rungs, 150.0) == "rung_150_500"
    assert ladder.initial_rung_id(rungs, 500.0) == "rung_500_1000"
    assert ladder.initial_rung_id(rungs, 1000.0) == "scout_1k"
    assert ladder.initial_rung_id(rungs, 10000.0) == "scout_10k"


def test_ladder_buffer_prevents_flap():
    rungs = ladder.build_rungs(LP._empty_state("paper"))
    # Just below top*(1+5%): no move up.
    rid, steps = ladder.check_rung_change(rungs, "rung_50_150", 157.49)
    assert rid == "rung_50_150" and steps == []
    # At top*(1+5%) = 157.5: move up one rung.
    rid, steps = ladder.check_rung_change(rungs, "rung_50_150", 157.5)
    assert rid == "rung_150_500" and len(steps) == 1
    assert steps[0]["direction"] == "up" and steps[0]["boundary"] == 150.0
    assert steps[0]["need"] == 157.5
    # Back down to 152 (below the old top, above bottom*(1-5%)=142.5): stays.
    rid, steps = ladder.check_rung_change(rungs, "rung_150_500", 152.0)
    assert rid == "rung_150_500" and steps == []
    # Below bottom*(1-5%) = 142.5: down one rung.
    rid, steps = ladder.check_rung_change(rungs, "rung_150_500", 142.4)
    assert rid == "rung_50_150" and len(steps) == 1
    assert steps[0]["direction"] == "down" and steps[0]["boundary"] == 150.0
    assert steps[0]["need"] == 142.5
    # $500 and $1,000 boundaries use the same buffer.
    rid, steps = ladder.check_rung_change(rungs, "rung_500_1000", 1049.99)
    assert rid == "rung_500_1000" and steps == []
    rid, steps = ladder.check_rung_change(rungs, "rung_500_1000", 1050.0)
    assert rid == "scout_1k" and steps[0]["boundary"] == 1000.0
    # No big jumps: a large balance moves up one rung per step only.
    rid, steps = ladder.check_rung_change(rungs, "rung_50_150", 1000000.0,
                                          buffer_frac=0.05)
    assert rid == "scout_100k" and len(steps) == 6


def test_ladder_logs_rung_change_with_reason_and_numbers(tmp_path, monkeypatch):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    st = LP._empty_state("paper")
    st["ladder"]["rung"] = "rung_50_150"
    st["ladder"]["balance"] = 140.0
    st["sleeves"]["91"]["champion"] = {"plan": {"id": "P91", "entry": "dip"}}

    e = ladder.step_ladder(st, 160.0, "paper",
                           log_fn=lambda x: LP.append_change(x, "paper"))
    assert len(e) == 1 and e[0]["action"] == "rung_up"
    assert e[0]["from_rung"] == "rung_50_150" and e[0]["rung"] == "rung_150_500"
    assert e[0]["from_plan_id"] == "P91" and e[0]["plan_id"] is None
    log = [json.loads(x) for x in paths["changes"].read_text(encoding="utf-8").splitlines()]
    assert len(log) == 1 and log[0]["action"] == "rung_up"
    assert "crossed the $150 rung top" in log[0]["reason"]
    assert "5.0% buffer" in log[0]["reason"]
    nums = log[0]["numbers"]
    assert nums["realized_balance"] == 160.0 and nums["boundary"] == 150.0
    assert nums["need"] == 157.5 and nums["from_plan_id"] == "P91"
    assert nums["to_plan_id"] is None and nums["to_status"] == "cash"
    assert st["ladder"]["rung"] == "rung_150_500" and st["ladder"]["balance"] == 160.0

    # Inside the buffer band: no change, no new log line, base balance stays.
    e2 = ladder.step_ladder(st, 155.0, "paper",
                            log_fn=lambda x: LP.append_change(x, "paper"))
    assert e2 == [] and len(paths["changes"].read_text(encoding="utf-8").splitlines()) == 1
    assert st["ladder"]["balance"] == 160.0 and st["ladder"]["last_realized"] == 155.0

    # Drop below bottom*(1-5%) = 142.5: down one rung, logged with numbers.
    e3 = ladder.step_ladder(st, 140.0, "paper",
                            log_fn=lambda x: LP.append_change(x, "paper"))
    assert len(e3) == 1 and e3[0]["action"] == "rung_down"
    assert e3[0]["rung"] == "rung_50_150"
    assert "fell below the $150 rung bottom" in e3[0]["reason"]
    assert e3[0]["numbers"]["need"] == 142.5
    assert len(paths["changes"].read_text(encoding="utf-8").splitlines()) == 2


# ── small-account rules plug-in ───────────────────────────────────────────
def test_small_account_rule_plugin_file_and_validation(tmp_path):
    p = tmp_path / "small_account_rules.json"
    small_rules.ensure_plugin_file(p)
    assert json.loads(p.read_text(encoding="utf-8"))["rules"] == []
    assert small_rules.load_small_rules(p) == []
    zec = {"id": "91-zec-daily-dip", "sleeve": 91,
           "entry_spec": {"type": "dip", "ma_fast": 24, "ma_slow": 288, "dip_pct": 3.0},
           "exit_type": "target", "target_pct": 3.0, "stop_pct": 4.0,
           "hold_bars": 288, "tide": "none", "alloc_frac": 0.9,
           "desc": "ZEC daily 3% dip (paper test on Rocky)"}
    bad = [
        {"id": "", "sleeve": 91},
        {"id": "big", "sleeve": 1000, "entry_spec": {"type": "mom"}},
        {"id": "neg", "sleeve": 91, "entry_spec": {"type": "dip"},
         "stop_pct": -1, "hold_bars": 0, "tide": "nope"},
        {"id": "91-zec-daily-dip", "sleeve": 91, "entry_spec": {"type": "dip"},
         "stop_pct": 4.0, "hold_bars": 288, "target_pct": 3.0},  # duplicate id
    ]
    p.write_text(json.dumps({"rules": [zec] + bad}), encoding="utf-8")
    errs: list[str] = []
    rules = small_rules.load_small_rules(p, errors=errs)
    assert [r["id"] for r in rules] == ["91-zec-daily-dip"]
    assert rules[0]["sleeve"] == 91 and rules[0]["fee_side_pct"] == C.FEE_SIDE_PCT[91]
    assert rules[0]["source"] == "small_account_plugin"
    assert len(errs) == 4
    # Any tide in TIDES works, including the daily tide for small rules.
    zec["tide"] = "btc_daily_ma7"
    p.write_text(json.dumps({"rules": [zec]}), encoding="utf-8")
    assert small_rules.load_small_rules(p)[0]["tide"] == "btc_daily_ma7"
    p.write_text("{broken", encoding="utf-8")
    assert small_rules.load_small_rules(p) == []
    assert small_rules.load_small_rules(tmp_path / "missing.json") == []


def test_small_rule_can_pass_gate_and_get_promoted(tmp_path, monkeypatch):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    rule = small_rules.validate_small_rule({
        "id": "91-zec-daily-dip", "sleeve": 91,
        "entry_spec": {"type": "dip", "ma_fast": 24, "ma_slow": 288, "dip_pct": 3.0},
        "exit_type": "target", "target_pct": 3.0, "stop_pct": 4.0,
        "hold_bars": 288, "tide": "none", "alloc_frac": 0.9})
    assert rule is not None
    monkeypatch.setattr(LP.small_rules, "load_small_rules",
                        lambda errors=None: [rule])
    ev = _eval(rule, train=4.0, w1=2.0, w2=1.0, trades=8)
    monkeypatch.setattr(LP, "evaluate_catalog",
                        lambda tape_, cat, progress=None:
                        [ev for c in cat if c["id"] == rule["id"]])
    cyc = LP.run_cycle("paper", tape=object(), catalog=None)
    assert cyc["small_rules"] == 1
    st = LP.load_state("paper")
    assert st["sleeves"]["91"]["champion"]["plan"]["id"] == "91-zec-daily-dip"
    settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
    assert settings["sleeves"]["91"]["plan_id"] == "91-zec-daily-dip"
    assert settings["sleeves"]["91"]["rule"] == "dip"
    assert settings["sleeves"]["91"]["stop_pct"] == 4.0
    # Settings carry the ladder and the active rung's plan.
    assert settings["ladder"]["rung"] == "rung_50_150"
    assert len(settings["rungs"]) == 7
    assert settings["active_plan"]["rung"] == "rung_50_150"
    assert settings["active_plan"]["kind"] == "loop"
    assert settings["active_plan"]["plan_id"] == "91-zec-daily-dip"
    assert [r["status"] for r in settings["rungs"][3:]] == ["scout"] * 4


# ── live Kraken hourly + daily feed ───────────────────────────────────────
def _raw_market(days=40, coins=("BTC", "ETH", "ZEC"), fall=False):
    day = 86400
    end = 1766000000 // 3600 * 3600
    daily, hourly = {}, {}
    nh = 24 * (days - 7)
    for ci, c in enumerate(coins):
        d_rows = []
        for d in range(days):
            ts = end - (days - d) * day
            base = (120.0 - d) if (fall and c == "BTC") else ((100.0 + d) if c == "BTC" else 10.0 + ci)
            d_rows.append([ts, base, base * 1.001, base * 0.999, base])
        daily[c] = d_rows
        h_rows = []
        for k in range(nh):
            ts = end - (nh - k) * 3600
            px = (100.0 - 0.05 * k) if fall else (100.0 + 0.01 * k if c == "BTC" else 10.0 + ci + 0.001 * k)
            h_rows.append([ts, px, px * 1.0005, px * 0.9995, px])
        hourly[c] = h_rows
    return {"fetched_at": "2026-12-19T00:00:00+00:00", "source": "test",
            "hourly": hourly, "daily": daily, "errors": []}


def _hourly_tape(closes, step=3600):
    if len(closes) and np.isscalar(closes[0]):
        closes = [closes]
    closes = [np.asarray(c, dtype=float) for c in closes]
    n = len(closes[0])
    ts = np.arange(n, dtype=np.int64) * step + 1760000000
    c = np.vstack(closes)
    return Tape([f"H{i}" for i in range(len(closes))], ts, c.copy(),
                c * 1.001, c * 0.999, c, np.zeros(len(closes)))


def test_build_tapes_aligns_hourly_and_daily_and_daily_tide():
    raw = _raw_market()
    out = live_feed.build_tapes(raw)
    tape = out["hourly"]
    assert out["used_cache"] is False
    assert out["coins"] == ["BTC", "ETH", "ZEC"]
    assert tape.n_bars == 24 * 33
    assert int(tape.ts[1] - tape.ts[0]) == 3600
    assert out["daily_bars"] == 40
    assert out["daily_coins"] == ["BTC", "ETH", "ZEC"]

    # Daily tide uses the latest completed daily bar (causal).
    d_ts, d_pairs, d_c = tape.daily_bars()
    cs = d_c[d_pairs.index("BTC")]
    ma7 = np.array([np.mean(cs[i - 6:i + 1]) if i >= 6 else np.nan
                    for i in range(len(cs))])
    k = np.searchsorted(d_ts + 86400, tape.ts, side="right") - 1
    kk = np.clip(k, 0, len(cs) - 1)
    exp = (k >= 6) & (cs[kk] > ma7[kk])
    tide = tape.tide("btc_daily_ma7")
    assert tide.dtype == bool and len(tide) == tape.n_bars
    assert np.array_equal(tide, exp)
    assert bool(tide[-1]) is True          # rising daily BTC -> tide on

    # Falling daily BTC -> tide off at the end.
    out2 = live_feed.build_tapes(_raw_market(fall=True))
    tide2 = out2["hourly"].tide("btc_daily_ma7")
    assert bool(tide2[-1]) is False
    # The daily tide also works when built from the tape's own bars.
    tape_5m = _tape([[100.0 + 0.01 * i for i in range(20 * 288 * 12)]], pairs=["BTC"])
    tide3 = tape_5m.tide("btc_daily_ma7")
    assert len(tide3) == tape_5m.n_bars


def test_watch_plan_converts_5m_bars_to_hourly():
    plan = _plan(sleeve=1000, hold=288, tide="btc_ma288",
                 entry_spec={"type": "dip", "ma_fast": 24, "ma_slow": 2016,
                             "dip_pct": 3.0})
    hourly = _hourly_tape([100.0 + 0.01 * i for i in range(300)])
    wp = to_watch_plan(plan, hourly)
    assert wp["entry_spec"]["ma_fast"] == 2
    assert wp["entry_spec"]["ma_slow"] == 168
    assert wp["hold_bars"] == 24
    assert wp["tide"] == "btc_ma24"
    assert wp["watch_timeframe"] == "hourly"
    assert plan["entry_spec"]["ma_slow"] == 2016      # original untouched
    daily = dict(plan, tide="btc_daily_ma7")
    assert to_watch_plan(daily, hourly)["tide"] == "btc_daily_ma7"
    five = _tape([[100.0 + 0.01 * i for i in range(300)]])   # 5m bars: unchanged
    assert to_watch_plan(plan, five) == plan


def test_live_feed_fetch_cache_and_fallback(tmp_path, monkeypatch):
    raw = _raw_market()

    def fake_ohlc(coin, interval, timeout=15.0, now=None):
        if coin not in raw["hourly"]:
            raise RuntimeError("no pair")
        return raw["hourly" if interval == 60 else "daily"].get(coin, [])

    monkeypatch.setattr(live_feed, "fetch_ohlc", fake_ohlc)
    cache = tmp_path / "live_market.json"
    out = live_feed.load_live_market(coins=["BTC", "ETH", "ZEC", "BAD"],
                                     cache_path=cache, fetch=True)
    assert cache.exists() and out["used_cache"] is False
    assert out["hourly"].n_bars == 24 * 33 and out["daily_bars"] == 40
    assert any("BAD" in e for e in out["errors"])

    # Network failure: fall back to the last cache, flagged as cache.
    def broken(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(live_feed, "fetch_ohlc", broken)
    out2 = live_feed.load_live_market(coins=["BTC", "ETH", "ZEC"],
                                      cache_path=cache, fetch=True)
    assert out2["used_cache"] is True
    assert out2["hourly"].n_bars == out["hourly"].n_bars
    assert out2["fetched_at"] == out["fetched_at"]

    # No network and no cache: clear error, not a crash.
    with pytest.raises(RuntimeError):
        live_feed.load_live_market(coins=["BTC"], cache_path=tmp_path / "none.json",
                                   fetch=True)


def test_watch_runs_on_hourly_live_tape(tmp_path, monkeypatch):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    monkeypatch.setattr(C, "MIN_WATCH_TRADES", 1)
    # Falling hourly tape: momentum loses.
    n = 24 * 20
    closes = 100.0 * (0.997 ** np.arange(n))
    hourly = _hourly_tape([closes])
    plan = _plan(sleeve=250, hold=288,
                 entry_spec={"type": "mom", "bars": 24, "min_pct": -100.0})
    ev = _eval(plan, train=8.0, w1=2.5, w2=1.0, trades=10)
    monkeypatch.setattr(LP, "evaluate_catalog", lambda tape_, cat, progress=None: [ev])
    LP.run_cycle("paper", tape=object(), catalog=[plan])
    w = LP.run_watch("paper", tape=hourly, window_days=15)
    assert w["timeframe"] == "hourly"
    assert w["bars"] == 15 * 24
    assert w["sleeves"][250]["final_plan_id"] is None
    assert w["sleeves"][250]["trades"] >= 1
    demote = [c for c in w["changes"] if c["action"] == "demote"]
    assert len(demote) == 1 and demote[0]["plan_id"] == plan["id"]
    assert demote[0]["numbers"]["elapsed_hours"] > 0
    assert w["ladder"]["rung"] == "rung_50_150"


def test_ladder_rung_up_from_watch_realized_balance(tmp_path, monkeypatch):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    n = 24 * 20
    closes = 100.0 * (1.003 ** np.arange(n))     # rising market: long trades win
    hourly = _hourly_tape([closes])
    plan = _plan(sleeve=1000, alloc=0.9, hold=12, target=0.0, stop=50.0,
                 entry_spec={"type": "mom", "bars": 12, "min_pct": -100.0})
    st = LP._empty_state("paper")
    st["ladder"].update({"rung": "rung_500_1000", "balance": 900.0,
                          "last_realized": 900.0, "since": "2026-12-19T00:00:00+00:00"})
    champ = {"plan": plan,
             "expected": {"per_window_net_pct": 0.1, "avg_trade_pct": 0.01},
             "numbers": {}, "since": "2026-12-19T00:00:00+00:00"}
    st["sleeves"]["1000"]["champion"] = champ
    st["sleeves"]["1000"]["passing"] = [champ]
    LP.save_state(st, "paper")

    w = LP.run_watch("paper", tape=hourly, window_days=15)
    lad = w["ladder"]
    assert lad["base_balance"] == 900.0 and lad["sleeve"] == 1000
    assert lad["realized_balance"] > 1050.0
    assert lad["rung"] == "scout_1k" and lad["changes"] == 1
    up = [c for c in w["changes"] if c["action"] == "rung_up"]
    assert len(up) == 1
    assert up[0]["from_rung"] == "rung_500_1000" and up[0]["rung"] == "scout_1k"
    assert up[0]["plan_id"] == "scout-1k" and up[0]["numbers"]["to_status"] == "scout"
    assert up[0]["numbers"]["boundary"] == 1000.0 and up[0]["numbers"]["need"] == 1050.0
    assert "crossed the $1000 rung top" in up[0]["reason"]
    st2 = LP.load_state("paper")
    assert st2["ladder"]["rung"] == "scout_1k"
    settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
    assert settings["ladder"]["rung"] == "scout_1k"
    assert settings["active_plan"]["rung"] == "scout_1k"
    assert settings["active_plan"]["kind"] == "scout"
    assert settings["active_plan"]["plan_id"] == "scout-1k"
    assert settings["active_plan"]["family"] == "thrust"


# ── real read-only Kraken USD balance for the ladder ───────────────────────
def test_real_balance_read_is_readonly_and_returns_usd(monkeypatch):
    seen = {}

    class Resp:
        def __init__(self, doc):
            self.doc = doc

        def read(self):
            return json.dumps(self.doc).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["timeout"] = timeout
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        seen["body"] = req.data.decode()
        return Resp({"error": [], "result": {"ZUSD": "391.2091", "XXBT": "0.001"}})

    monkeypatch.setattr(real_balance, "_credentials", lambda service=None: ("k", "s"))
    monkeypatch.setattr(real_balance.urllib.request, "urlopen", fake_urlopen)
    out = real_balance.read_kraken_usd(timeout=5.0)
    assert out["ok"] is True and out["usd"] == 391.2091
    assert out["source"] == "kraken_readonly_usd"
    assert seen["url"] == real_balance.API_URL
    assert seen["url"].endswith("/0/private/Balance")
    assert "api-key" in seen["headers"] and "api-sign" in seen["headers"]
    assert "nonce=" in seen["body"]

    # Kraken error -> ok=False, no crash.
    monkeypatch.setattr(real_balance.urllib.request, "urlopen",
                        lambda req, timeout=None: Resp({"error": ["EAPI:Invalid key"],
                                                        "result": {}}))
    bad = real_balance.read_kraken_usd()
    assert bad["ok"] is False and bad["usd"] is None
    assert "Invalid key" in bad["error"]

    # Missing credentials -> ok=False, no crash.
    def no_creds(service=None):
        raise RuntimeError("no Kraken API credentials")

    monkeypatch.setattr(real_balance, "_credentials", no_creds)
    miss = real_balance.read_kraken_usd()
    assert miss["ok"] is False and miss["usd"] is None


def test_real_balance_sign_decodes_base64_secret():
    raw = b"0123456789abcdef0123456789abcdef"
    secret = base64.b64encode(raw).decode()
    body, sig = real_balance._sign("/0/private/Balance", {}, secret, "123")
    exp = base64.b64encode(hmac.new(
        raw, b"/0/private/Balance" + hashlib.sha256(b"123nonce=123").digest(),
        hashlib.sha512).digest()).decode()
    assert body == "nonce=123"
    assert sig == exp


def test_watch_moves_rung_with_real_kraken_usd_balance(tmp_path, monkeypatch):
    paths = _tmp_paths(tmp_path)
    monkeypatch.setattr(LP, "paths", lambda mode="paper": paths)
    n = 24 * 20
    hourly = _hourly_tape([100.0 + 0.01 * i for i in range(n)])
    st = LP._empty_state("paper")
    st["ladder"].update({"rung": "rung_50_150", "balance": 91.0,
                         "last_realized": 91.0,
                         "since": "2026-12-19T21:18:25+00:00"})
    LP.save_state(st, "paper")
    monkeypatch.setattr(LP, "read_kraken_usd",
                        lambda timeout=None: {"ok": True, "usd": 391.2091,
                                              "source": "kraken_readonly_usd",
                                              "read_at": "2026-12-19T23:50:00+00:00"})
    w = LP.run_watch("paper", tape=hourly, window_days=15)
    lad = w["ladder"]
    assert lad["source"] == "kraken_readonly_usd"
    assert lad["realized_balance"] == 391.2091
    assert lad["rung"] == "rung_150_500" and lad["changes"] == 1
    up = [c for c in w["changes"] if c["action"] == "rung_up"]
    assert len(up) == 1
    assert up[0]["from_rung"] == "rung_50_150" and up[0]["rung"] == "rung_150_500"
    assert up[0]["numbers"]["realized_balance"] == 391.21
    assert up[0]["numbers"]["boundary"] == 150.0
    assert up[0]["numbers"]["need"] == 157.5
    st2 = LP.load_state("paper")
    assert st2["ladder"]["rung"] == "rung_150_500"
    assert st2["ladder"]["balance"] == 391.2091
    settings = json.loads(paths["settings"].read_text(encoding="utf-8"))
    assert settings["ladder"]["rung"] == "rung_150_500"
    assert settings["ladder"]["balance"] == 391.2091
    assert settings["active_plan"]["rung"] == "rung_150_500"
    # Same balance again: inside the buffer band, no flap, no new change.
    w2 = LP.run_watch("paper", tape=hourly, window_days=15)
    assert w2["ladder"]["rung"] == "rung_150_500" and w2["ladder"]["changes"] == 0
    assert w2["ladder"]["source"] == "kraken_readonly_usd"
