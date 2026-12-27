"""test_overwatch_percoin_20261227.py — shadow per-coin split dial + cooldown.

Checks the rules Anthony asked for before anything goes live:
  * a coin does not move off 0.05% (or 60 min) below 5 judged picks/trades;
  * the hard clamps: push 0.03-0.08%, cooldown 30-120 min;
  * shadow is the default and nothing is applied to live execution;
  * fallback to 0.05% and 60 min with no history;
  * stop-outs/choppy coins stretch cooldown to 90-120 min, clean goal
    hitters tighten to 30-45 min;
  * the coin's own history comes from the existing per-coin matrix
    (timing_tally popup_to_push + coin_history.overwatch + closed trades);
  * the scanner, console, Overwatch and timing_live wire it SHADOW only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import coin_history as ch
import overwatch_percoin as op
import overwatch_timing as ot


def _clean(**kw):
    base = {"judged": 10, "trades": 10, "wins": 10, "stops": 0,
            "outcomes": ["goal"] * 9 + ["win"], "pushed": 10, "unfilled": 0,
            "unfilled_share": 0.0, "late_entries": 0, "late_exits": 0}
    base.update(kw)
    return base


# ── 1. the 5-pick minimum and the anchor fallbacks ────────────────────────
def test_below_five_judged_samples_stays_on_anchor():
    for n in (0, 1, 4):
        s = op.suggest("PNUT/USD", {
            "judged": n, "pushed": n, "unfilled": 0,
            "outcomes": ["stop"] * n, "stops": n, "late_exits": n,
        }, regime="RISK_OFF")
        assert s["push_move_pct"] == op.PUSH_ANCHOR_PCT
        assert s["cooldown_min"] == op.COOLDOWN_ANCHOR_MIN
        assert s["neutral"] is True
        assert s["samples"] == n
        assert "needs 5" in s["push_reason"]
        assert "needs 5" in s["cooldown_reason"]


def test_five_judged_samples_is_enough_to_move():
    bad = {"judged": 5, "trades": 5, "wins": 0, "stops": 4,
           "outcomes": ["stop", "stop", "stop", "stop", "loss"],
           "pushed": 4, "unfilled": 1, "unfilled_share": 0.2,
           "late_entries": 0, "late_exits": 3}
    s = op.suggest("PNUT/USD", bad, regime="RISK_OFF")
    assert s["samples"] == 5
    assert s["push_move_pct"] > op.PUSH_ANCHOR_PCT
    assert op.COOLDOWN_STRETCH_LO <= s["cooldown_min"] <= op.COOLDOWN_MAX_MIN


def test_no_history_falls_back_to_anchor_and_anchor_cooldown():
    for stats in ({}, None, {"coin": "NEW"}):
        s = op.suggest("NEW/USD", stats)
        assert s["push_move_pct"] == 0.05
        assert s["cooldown_min"] == 60
        assert s["neutral"] is True
        assert s["push_clamped"] is False and s["cooldown_clamped"] is False


# ── 2. the hard clamps ─────────────────────────────────────────────────────
def test_extreme_history_cannot_leave_the_push_and_cooldown_clamps():
    hot = {"judged": 20, "trades": 20, "wins": 0, "stops": 20,
           "outcomes": ["stop"] * 20, "pushed": 10,
           "unfilled": 10, "unfilled_share": 1.0, "late_entries": 0,
           "late_exits": 20}
    s_hot = op.suggest("HOT/USD", hot, regime="RISK_OFF")
    assert s_hot["push_move_pct"] == pytest.approx(op.PUSH_MAX_PCT)
    assert op.PUSH_MIN_PCT <= s_hot["push_move_pct"] <= op.PUSH_MAX_PCT
    assert s_hot["push_clamped"] is True
    assert op.COOLDOWN_MIN_MIN <= s_hot["cooldown_min"] <= op.COOLDOWN_MAX_MIN
    assert s_hot["cooldown_min"] >= op.COOLDOWN_STRETCH_LO

    cool = _clean(judged=20, trades=20, wins=20, outcomes=["goal"] * 20,
                  pushed=20, unfilled=0, unfilled_share=0.0,
                  late_entries=20, late_exits=0)
    s_cool = op.suggest("COOL/USD", cool, regime="TREND_UP")
    assert s_cool["push_move_pct"] == pytest.approx(op.PUSH_MIN_PCT)
    assert op.PUSH_MIN_PCT <= s_cool["push_move_pct"] <= op.PUSH_MAX_PCT
    assert s_cool["push_clamped"] is True
    assert s_cool["push_move_pct"] < 0.15 and s_cool["push_move_pct"] < 0.25
    assert op.COOLDOWN_MIN_MIN <= s_cool["cooldown_min"] <= op.COOLDOWN_TIGHTEN_HI


def test_push_never_above_008_or_below_003_across_regimes():
    histories = [
        {"judged": 8, "trades": 8, "wins": 0, "stops": 8,
         "outcomes": ["stop"] * 8, "pushed": 0, "unfilled": 8,
         "unfilled_share": 1.0, "late_exits": 8},
        {"judged": 8, "trades": 8, "wins": 8, "stops": 0,
         "outcomes": ["goal"] * 8, "pushed": 8, "unfilled": 0,
         "unfilled_share": 0.0, "late_entries": 8},
        {"judged": 8, "trades": 8, "wins": 4, "stops": 2,
         "outcomes": ["goal", "stop", "win", "loss"] * 2, "pushed": 6,
         "unfilled": 2, "unfilled_share": 0.25},
    ]
    for h in histories:
        for regime in ("TREND_UP", "CHOP_RANGE", "HIGH_VOL", "RISK_OFF",
                       "UNKNOWN", None):
            s = op.suggest("X/USD", h, regime=regime)
            assert op.PUSH_MIN_PCT <= s["push_move_pct"] <= op.PUSH_MAX_PCT
            assert op.COOLDOWN_MIN_MIN <= s["cooldown_min"] <= op.COOLDOWN_MAX_MIN


def test_popup_to_push_gap_nudges_the_dial():
    base = {"judged": 10, "trades": 10, "wins": 5, "stops": 2,
            "outcomes": ["goal", "stop", "win", "loss", "win"] * 2,
            "pushed": 10, "unfilled": 0, "unfilled_share": 0.5}
    fast = op.suggest("F/USD", dict(base, gap_s_median=30.0))
    slow = op.suggest("S/USD", dict(base, gap_s_median=900.0))
    assert slow["push_move_pct"] < fast["push_move_pct"]
    assert op.PUSH_MIN_PCT <= slow["push_move_pct"] <= op.PUSH_MAX_PCT
    assert "gap median" in fast["push_reason"]


def test_regime_nudges_push_not_cooldown():
    neutral = {"judged": 10, "trades": 10, "wins": 5, "stops": 2,
               "outcomes": ["goal", "stop", "win", "loss", "win"] * 2,
               "pushed": 10, "unfilled": 0, "unfilled_share": 0.5}
    up = op.suggest("BTC/USD", neutral, regime="TREND_UP")
    chop = op.suggest("BTC/USD", neutral, regime="CHOP_RANGE")
    risk = op.suggest("BTC/USD", neutral, regime="RISK_OFF")
    assert up["push_move_pct"] < chop["push_move_pct"] < risk["push_move_pct"]
    assert up["cooldown_min"] == chop["cooldown_min"] == risk["cooldown_min"]


# ── 3. per-coin cooldown stretch / tighten ────────────────────────────────
def test_stop_out_stretches_cooldown_to_90_120():
    s = op.suggest("PNUT/USD", {
        "judged": 6, "trades": 6, "wins": 2, "stops": 3,
        "outcomes": ["goal", "win", "stop", "win", "loss", "stop"],
        "pushed": 6, "unfilled": 0, "unfilled_share": 0.0,
    })
    assert op.COOLDOWN_STRETCH_LO <= s["cooldown_min"] <= op.COOLDOWN_MAX_MIN
    assert s["cooldown_neutral"] is False


def test_clean_goal_hitters_tighten_cooldown_to_30_45():
    s = op.suggest("BTC/USD", _clean(judged=9, trades=9, wins=8, stops=1,
                                     outcomes=["goal"] * 8 + ["win"],
                                     pushed=9, unfilled=0,
                                     unfilled_share=0.0))
    assert op.COOLDOWN_MIN_MIN <= s["cooldown_min"] <= op.COOLDOWN_TIGHTEN_HI
    assert s["cooldown_neutral"] is False


# ── 4. shadow-only default ────────────────────────────────────────────────
def test_shadow_is_default_and_live_execution_is_unchanged():
    assert op.shadow_default() is True
    assert op.SHADOW_ONLY is True
    s = op.suggest("BTC/USD", _clean(), regime="TREND_UP",
                   live_push_move_pct=0.25, live_cooldown_min=14)
    assert s["shadow"] is True and s["applied"] is False
    assert s["mode"] == "shadow" and s["shadow_only"] is True
    assert s["push_move_pct"] == s["shadow_push_move_pct"] < 0.25
    assert s["effective_push_move_pct"] == 0.25
    assert s["effective_cooldown_min"] == 14
    # Even asking for shadow=False cannot apply while SHADOW_ONLY is True.
    forced = op.suggest("BTC/USD", _clean(), shadow=False)
    assert forced["shadow"] is True and forced["applied"] is False
    assert forced["effective_push_move_pct"] == op.PUSH_ANCHOR_PCT
    assert forced["effective_cooldown_min"] == op.COOLDOWN_ANCHOR_MIN


def test_shadow_note_writes_suggestions_without_applying(tmp_path):
    p = tmp_path / "scout_overwatch_percoin_state.json"
    s = op.suggest("PNUT/USD", _clean(judged=5, trades=5, wins=0, stops=4,
                                      outcomes=["stop"] * 5),
                   regime="RISK_OFF", live_push_move_pct=0.25,
                   live_cooldown_min=60)
    rec = op.note("PNUT/USD", s, path=p)
    doc = json.loads(p.read_text(encoding="utf-8"))
    row = doc["by_coin"]["PNUT"]
    assert doc["mode"] == "shadow" and doc["shadow_only"] is True
    assert row["applied"] is False and row["shadow"] is True
    assert row["push_move_pct"] == s["push_move_pct"]
    assert row["cooldown_min"] == s["cooldown_min"]
    assert row["effective_push_move_pct"] == 0.25
    assert rec["recorded_ts"]


# ── 5. the existing per-coin matrix feeds the dial ────────────────────────
def test_stats_for_coin_reads_popup_to_push_history_and_closed_trades():
    tally = {
        "by_coin": {"PNUT": {
            "trades": 6, "late_entries": {"count": 2},
            "late_exits": {"count": 3}, "popup_to_push": {
                "pushed": 4, "unfilled": 3, "unfilled_share": 0.43,
                "gap_s_median": 120.0}}},
        "popup_to_push_by_coin": {}, "pick_timing_by_coin": {},
    }
    table = {"coins": {"PNUT": {
        "capacity_usd": 900.0,
        "overwatch": {"judged_picks": 7, "trades": 7, "wins": 3,
                      "stops": 3, "outcomes": ["win", "stop", "win", "loss",
                                               "win", "stop", "loss"]}}}}
    closed = [
        {"pair": "PNUT/USD", "net_pct": 1.2, "reason": "trail"},
        {"pair": "PNUT/USD", "net_pct": -2.0, "reason": "stop"},
    ]
    st = op.stats_for_coin("PNUT/USD", tally=tally,
                           coin_history_table=table, closed_trades=closed,
                           regime="CHOP_RANGE")
    assert st["coin"] == "PNUT"
    assert st["judged"] >= 7
    assert st["late_entries"] == 2 and st["late_exits"] == 3
    assert st["gap_s_median"] == 120.0
    assert st["unfilled"] == 3 and st["pushed"] == 4
    sug = op.suggest("PNUT/USD", st, regime="CHOP_RANGE")
    assert op.PUSH_MIN_PCT <= sug["push_move_pct"] <= op.PUSH_MAX_PCT
    assert op.COOLDOWN_MIN_MIN <= sug["cooldown_min"] <= op.COOLDOWN_MAX_MIN
    # capacity fields are not part of the dial stats
    assert "capacity_usd" not in st


def test_coin_history_folds_overwatch_stats_without_touching_capacity(tmp_path):
    p = str(tmp_path / "coin_history.json")
    ch.observe({"PNUT/USD": {"median_bar_usd": 100_000.0, "bars": 200}},
               day="2026-12-27", path=p)
    ow = ch.observe_overwatch("PNUT/USD", {
        "judged_picks": 7, "trades": 7, "wins": 4, "stops": 2,
        "outcomes": ["win", "stop", "win", "win", "stop", "win", "win"],
        "pushed": 5, "unfilled": 2, "unfilled_share": 0.286,
        "late_entries": 1, "late_exits": 1, "regime": "CHOP_RANGE",
    }, path=p)
    assert ow["judged_picks"] == 7
    rec = ch.coin("PNUT", ch.load(p))
    assert rec["capacity_usd"] == pytest.approx(1_000.0)
    assert rec["overwatch"]["wins"] == 4
    assert ch.overwatch_stats("PNUT/USD", ch.load(p))["stops"] == 2


# ── 6. Overwatch + scanner + console + timing_live wiring is shadow-only ──
def test_overwatch_timing_exposes_percoin_dial_in_shadow():
    assert ot.percoin_shadow_mode() is True
    d = ot.percoin_dial("NEW/USD", stats={"coin": "NEW"},
                        live_push_move_pct=0.25, live_cooldown_min=60)
    assert d["push_move_pct"] == 0.05 and d["cooldown_min"] == 60
    assert d["shadow"] is True and d["applied"] is False
    assert d["effective_push_move_pct"] == 0.25
    ctx = ot.death_context({"start_balance": 10000.0,
                            "current_balance": 9981.95855906339})
    v = ot.shadow_verdict({}, ctx)
    assert v["percoin_split"]["mode"] == "shadow"
    assert v["percoin_split"]["push_anchor_pct"] == 0.05
    assert v["percoin_split"]["push_clamp_pct"] == [0.03, 0.08]
    assert v["percoin_split"]["cooldown_anchor_min"] == 60
    assert v["percoin_split"]["cooldown_clamp_min"] == [30, 120]


def test_timing_live_logs_shadow_suggestion_without_applying(tmp_path, monkeypatch):
    import timing_live as tl
    monkeypatch.setenv("SCOUT_OVERWATCH_PERCOIN_STATE",
                       str(tmp_path / "shadow_state.json"))
    monkeypatch.setattr(tl, "STATE", str(tmp_path / "timing_live_state.json"))
    closed = [{"pair": "PNUT/USD", "net_pct": -2.0, "reason": "stop"}
              for _ in range(5)]
    rec = tl._log_percoin_shadow("PNUT/USD", {"closed": closed}, "close")
    assert rec is not None
    assert rec["shadow"] is True and rec["applied"] is False
    assert rec["effective_push_move_pct"] == 0.05
    assert rec["effective_cooldown_min"] == 60
    assert rec["cooldown_min"] >= op.COOLDOWN_STRETCH_LO
    doc = json.loads((tmp_path / "shadow_state.json").read_text(encoding="utf-8"))
    assert doc["mode"] == "shadow"
    assert doc["by_coin"]["PNUT"]["applied"] is False
    assert doc["by_coin"]["PNUT"]["cooldown_min"] == rec["cooldown_min"]


def test_scanner_console_and_timing_live_wire_shadow_only():
    bsrc = (ROOT / "background_scanner.py").read_text(encoding="utf-8")
    hold_src = bsrc[bsrc.index("def _hold_buy_popup"):
                    bsrc.index("def _scout_pro_profit_stamp")]
    assert "OVERWATCH_PERCOIN_SHADOW = True" in bsrc
    assert "_overwatch_percoin_note(pair)" in hold_src
    assert "import overwatch_percoin as _op" in bsrc
    # live push still comes from the existing pick timing plan, not percoin
    assert "pend" not in bsrc[bsrc.index("def _overwatch_percoin_note"):
                             bsrc.index("def _show_deferred_pick_popup")]
    app_src = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "Overwatch per-coin split + cooldown (SHADOW" in app_src
    assert "scout_overwatch_percoin_state.json" in app_src
    tl_src = (ROOT / "timing_live.py").read_text(encoding="utf-8")
    assert "import overwatch_percoin as op" in tl_src
    assert "def _log_percoin_shadow" in tl_src
    ot_src = (ROOT / "overwatch_timing.py").read_text(encoding="utf-8")
    assert "def percoin_dial" in ot_src
    assert "import overwatch_percoin as op" in ot_src
