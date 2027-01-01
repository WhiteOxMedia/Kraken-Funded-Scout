"""Tests for the 2026-12-20 plate wiring dials and racer items 4-5.

Run with the venv python from the scout folder:
    .venv/Scripts/python.exe test_plate_wiring.py
No real phone push is sent. All runtime stores are isolated in a temp dir.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


_TMP_DIR = tempfile.TemporaryDirectory(prefix="plate_wiring_test_")
TD = Path(_TMP_DIR.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(TD)
os.environ["SCOUT_PUSH_SENT_FILE"] = str(TD / "push_sent.json")
os.environ["SCOUT_RACER_LOG_FILE"] = str(TD / "racer_live.log")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(TD / "contest_watch.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(TD / "trade_ids.json")
os.environ["SCOUT_POPUPS_FILE"] = str(TD / "popups.jsonl")
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(TD / "push_results.jsonl")
os.environ["SCOUT_NOTICES_FILE"] = str(TD / "scout_notices.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(TD / "scout_trade_ledger.jsonl")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(TD / "q.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(TD / "pending.json")
_ca_src = BASE / "contest_account.json"
if _ca_src.exists():
    shutil.copy2(_ca_src, TD / "contest_account.json")
else:
    (TD / "contest_account.json").write_text(json.dumps({
        "tier": 1000, "contest_size": 1000, "current_balance": 1000,
        "contest_id": "test-contest", "applied_closes": 0,
        "start_balance": 1000, "started_at": "2026-12-20T00:00:00-07:00",
    }), encoding="utf-8")
(TD / "contest_trades.jsonl").write_text("", encoding="utf-8")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(TD / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(TD / "contest_trades.jsonl")
os.environ["SCOUT_PUSH_DRY_RUN"] = "1"

_rules_off = TD / "rules_console_state.json"
_rules_off.write_text('{"rule1_cushion_on": false, "rule2_coast_on": false, "rule3_breakeven_on": false, "rule4_streak_on": false, "rule5_filter_on": false, "rule6_one_open_on": false}', encoding="utf-8")
os.environ["SCOUT_CONSOLE_STATE"] = str(_rules_off)
os.environ["SCOUT_RULES6_JOURNAL"] = str(TD / "rules6_journal.jsonl")
os.environ["SCOUT_RULES6_STATE"] = str(TD / "rules6_state.json")
os.environ["SCOUT_RACER_STATE_FILE"] = str(TD / "racer_state.json")

import plate_wiring as pw
import racer_live as rl

# ── 1. dials default OFF, env override, dial file, rollback ─────────────
# Point every dial at a missing temp file so the test is independent of
# live dial files that are switched ON in the repo.
for _name in pw.DIALS:
    os.environ.pop(_name.upper(), None)
    os.environ[_name.upper() + "_DIAL_FILE"] = str(TD / ("missing_" + _name + ".json"))
check("all 18 dials exist and default OFF when no file/env is set",
      len(pw.DIALS) == 18 and all(pw.dial_on(n) is False for n in pw.DIALS),
      pw.dial_states())
os.environ["STALLED_EXIT_WIRED"] = "1"
check("env override turns a dial ON only on exactly '1'",
      pw.dial_on("stalled_exit_wired") is True)
os.environ["STALLED_EXIT_WIRED"] = "0"
check("setting the dial to 0 turns it OFF (rollback, no restart)",
      pw.dial_on("stalled_exit_wired") is False)
os.environ.pop("STALLED_EXIT_WIRED", None)
with tempfile.TemporaryDirectory() as td:
    dpath = Path(td) / "gate_quality_wired.dial.json"
    dpath.write_text('{"wired": "1"}', encoding="utf-8")
    os.environ["GATE_QUALITY_WIRED_DIAL_FILE"] = str(dpath)
    on = pw.dial_on("gate_quality_wired")
    dpath.write_text('{"wired": "0"}', encoding="utf-8")
    off = pw.dial_on("gate_quality_wired")
    os.environ.pop("GATE_QUALITY_WIRED_DIAL_FILE", None)
check("dial file is read live each call (1 -> ON, 0 -> OFF)", on and not off)
check("unknown dial name is always OFF", pw.dial_on("nope_wired") is False)

# ── 2. ITEM 4: stalled exit tighten ─────────────────────────────────────
SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 0.1, "goal": None, "stop": 0.05, "trail": None,
    "hold": 720, "partial": "half1", "ladder": "3step",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}


def _pos(entry=100.0, entry_ts=1800000000):
    return {
        "pair": "SOLUSD", "coin": "SOL", "entry_ts": int(entry_ts),
        "entry_price": float(entry), "signal_ts": int(entry_ts),
        "signal_px": 99.0, "strength": 0.03, "notional": 1000.0,
        "risk_usd": 50.0, "balance_at_entry": 1000.0,
        "remaining_frac": 1.0, "steps_done": [], "exit_legs": [],
        "trade_id": f"BUY:SOL-{int(entry_ts)}",
        "plan": rl.plan_steps(SETTING), "opened_at": rl._now_iso(entry_ts),
        "buy_push_queued": True, "buy_reason": "test",
        "tier_key": "1k", "slot_usd": 1000.0,
        "steps_done": [],
    }


os.environ.pop("STALLED_EXIT_WIRED", None)
st_off = {"open": [_pos()], "push_queue": []}
ts4h = 1800000000 + 240 * 60
bar_stall = (ts4h, 100.0, 100.3, 100.2, 100.3, 1.0)
rl._advance_open(st_off, SETTING, {"SOLUSD": bar_stall}, ts4h, ts4h)
p_off = st_off["open"][0]
check("stalled exit dial OFF: no stop move, no stall flag",
      "stop_px" not in p_off and not p_off.get("stall_tightened"),
      (p_off.get("stop_px"), p_off.get("stall_tightened")))

os.environ["STALLED_EXIT_WIRED"] = "1"
st_on = {"open": [_pos()], "push_queue": []}
rl._advance_open(st_on, SETTING, {"SOLUSD": bar_stall}, ts4h, ts4h)
p_on = st_on["open"][0]
want_stop = round(100.0 * (1.0 + 2.0 * rl.ROUND_TRIP_COST_PCT / 100.0), 8)
check("stalled exit dial ON at 4h with <0.4% favorable move moves stop to entry + 2x cost",
      p_on.get("stall_tightened") is True
      and abs(float(p_on.get("stop_px") or 0.0) - want_stop) < 1e-9
      and p_on.get("stop_px") > 100.0 * (1.0 - 0.05),
      (p_on.get("stop_px"), want_stop))
# one tightening per trade, never widen
bar_later = (ts4h + 60, 100.3, 100.9, 100.2, 100.8, 1.0)
rl._advance_open(st_on, SETTING, {"SOLUSD": bar_later}, ts4h + 60, ts4h + 60)
p_later = st_on["open"][0]
check("stall tighten is capped at one per trade and never widens the stop",
      abs(float(p_later.get("stop_px") or 0.0) - want_stop) < 1e-9,
      p_later.get("stop_px"))
# a bar with a favorable move >= 0.4% at 4h does NOT tighten
st_fav = {"open": [_pos()], "push_queue": []}
bar_fav = (ts4h, 100.0, 100.6, 100.2, 100.5, 1.0)
rl._advance_open(st_fav, SETTING, {"SOLUSD": bar_fav}, ts4h, ts4h)
check("favorable move >= 0.4% at 4h leaves the stop alone",
      not st_fav["open"][0].get("stall_tightened"),
      st_fav["open"][0].get("stop_px"))
# stop trigger uses the moved stop and words the push honestly
st_hit = {"open": [_pos()], "push_queue": []}
rl._advance_open(st_hit, SETTING, {"SOLUSD": bar_stall}, ts4h, ts4h)
bar_hit = (ts4h + 60, 100.3, 100.35, 99.9, 100.0, 1.0)
rl._advance_open(st_hit, SETTING, {"SOLUSD": bar_hit}, ts4h + 60, ts4h + 60)
qtexts = [it.get("text") or "" for it in (st_hit.get("push_queue") or [])]
check("moved stop triggers a close push that states entry + 0.16%",
      not st_hit.get("open")
      and any("STOP HIT (entry +0.16%)" in t for t in qtexts),
      qtexts[:1])
os.environ.pop("STALLED_EXIT_WIRED", None)

# ── 3. ITEM 5: tide state -> entry bar and size ─────────────────────────
check("tide dial OFF: _tide_unfavorable is False even if state is OUT",
      rl._tide_unfavorable() is False)


def _open_with_tide(state_out, dial):
    os.environ.pop("TIDE_STATE_WIRED", None)
    if dial:
        os.environ["TIDE_STATE_WIRED"] = "1"
    saved = rl._tide_state_now
    rl._tide_state_now = lambda: state_out
    try:
        # The previous case leaves its temp watch row open; clear it so this
        # case tests tide sizing on a clean book (the hard death-line watch
        # veto correctly counts real open exposure).
        (TD / "contest_watch.json").write_text("{}", encoding="utf-8")
        state = {"open": [], "plan_announced": True}
        pending = {"pair": "SOLUSD", "signal_ts": 1800000000,
                   "signal_px": 99.0, "strength": 0.03,
                   "trigger_px": 100.0}
        bar = (1800000060, 100.0, 100.1, 99.9, 100.0, 1.0)
        cfg = {"tiers": {"1k": {"start": 1000, "slot_usd": 1000,
                                "slots": 1, "push_usd": 0.1,
                                "depth_usd": 5000}}}
        tier = cfg["tiers"]["1k"]
        account = {"tier": 1000, "current_balance": 1000.0}
        ok = rl._open_position(state, pending, bar, cfg, SETTING, "1k",
                               tier, account, {}, float(1800000060))
        return ok, (state["open"][0] if state["open"] else {})
    finally:
        rl._tide_state_now = saved
        os.environ.pop("TIDE_STATE_WIRED", None)


_tier_eff = rl._saved_tier_shape(
    "1k", {"start": 1000, "slot_usd": 1000, "slots": 1, "risk_value": 0.05},
    balance=1000.0)
_exp_notional = rl._risk_values(SETTING, _tier_eff, 1000.0)[1]
_ok_off, _p_off = _open_with_tide("OUT", dial=False)
_ok_on, _p_on = _open_with_tide("OUT", dial=True)
_ok_norm, _p_norm = _open_with_tide("FLAT", dial=True)
check("tide dial OFF: OUT tide leaves size unchanged",
      _ok_off and abs(float(_p_off.get("notional") or 0) - _exp_notional) < 1e-6,
      _p_off.get("notional"))
check("tide dial ON: OUT tide sets size multiplier 0.5 (in 0.5-1.0)",
      _ok_on and 0.5 <= float(_p_on.get("tide_size_mult") or 0) <= 1.0
      and abs(float(_p_on.get("notional") or 0) - _exp_notional * 0.5) < 1e-6
      and _p_on.get("tide_state") == "OUT",
      (_p_on.get("notional"), _p_on.get("tide_size_mult")))
check("tide dial ON: normal FLAT tide keeps size 1.0",
      _ok_norm and abs(float(_p_norm.get("notional") or 0) - _exp_notional) < 1e-6
      and float(_p_norm.get("tide_size_mult") or 0) == 1.0,
      _p_norm.get("notional"))
check("tide dial ON with no fresh state fails closed (normal size)",
      _open_with_tide(None, dial=True)[1].get("tide_size_mult") == 1.0)
src = (BASE / "racer_live.py").read_text(encoding="utf-8")
check("racer raises the entry bar one step when the tide is unfavorable",
      "mv_eff = (mv + TIDE_BAR_STEP) if tide_unfav else mv" in src
      and "if strength < mv_eff:" in src
      and "TIDE_BAR_STEP = 0.005" in src)

# ── 4. rule suspend file (owner 2026-12-20: suspend rule 71) ───────────
_rl_hash = rl._setting_hash(SETTING)
_keep_susp_env = os.environ.get("SCOUT_RACER_SUSPEND_FILE")
with tempfile.TemporaryDirectory() as _td:
    _sp = Path(_td) / "racer_suspend.json"
    os.environ["SCOUT_RACER_SUSPEND_FILE"] = str(_sp)
    check("no suspend file: rule is not suspended",
          rl._suspend_state(_rl_hash) is None)
    _sp.write_text(json.dumps({"suspended": False, "rule": 71}), encoding="utf-8")
    check("suspended false: rule is not suspended",
          rl._suspend_state(_rl_hash) is None)
    _sp.write_text(json.dumps({"suspended": True, "rule": 71,
                               "setting_sha256": _rl_hash,
                               "by": "anthony", "reason": "test"}), encoding="utf-8")
    _doc = rl._suspend_state(_rl_hash)
    check("suspend file with matching hash suspends that rule",
          isinstance(_doc, dict) and _doc.get("rule") == 71
          and _doc.get("by") == "anthony")
    check("suspend file for another rule hash does not suspend this rule",
          rl._suspend_state("0" * 64) is None)
    _sp.write_text(json.dumps({"suspended": True}), encoding="utf-8")
    check("suspend file without hash suspends the active rule",
          rl._suspend_state(_rl_hash) is not None)
    _sp.write_text("{not json", encoding="utf-8")
    check("unreadable suspend file fails closed (stays suspended)",
          (rl._suspend_state(_rl_hash) or {}).get("by") == "fail-closed")
if _keep_susp_env is None:
    os.environ.pop("SCOUT_RACER_SUSPEND_FILE", None)
else:
    os.environ["SCOUT_RACER_SUSPEND_FILE"] = _keep_susp_env
_src = (BASE / "racer_live.py").read_text(encoding="utf-8")
check("racer_live gates new signals and pending triggers when suspended",
      "if susp is not None or sit_out:" in _src
      and "state[\"pending_signals\"] = []" in _src
      and "state[\"suspended\"] =" in _src)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
