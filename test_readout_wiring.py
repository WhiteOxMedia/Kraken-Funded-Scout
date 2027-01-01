"""Tests for the 2026-12-21 readout wiring, champion head-to-head and week fix.

Run with the venv python from the scout folder:
    .venv/Scripts/python.exe test_readout_wiring.py
No live phone push is sent. All runtime stores are isolated in a temp dir.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


_TMP = tempfile.TemporaryDirectory(prefix="readout_wiring_test_")
TD = Path(_TMP.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(TD)
os.environ["SCOUT_CHAMPION_FILE"] = str(TD / "champion_state.json")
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
(TD / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000, "current_balance": 1000,
    "contest_id": "2026-12-20T09:25:36-07:00", "applied_closes": 0,
    "start_balance": 1000, "started_at": "2026-12-20T09:25:36-07:00",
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
import readout_wiring as rw
import overwatch_optimizer as ow
import overwatch_gate_learning as gl
import champion_state as cs

NEW_DIALS = (
    "watchdog_lesson_wired", "setup_eta_wired", "rolling_eta_wired",
    "weekly_projection_wired", "mover_ledger_wired", "popup_history_wired",
    "suppression_strip_wired", "buried_popups_wired", "her_words_wired",
    "light_panel_wired", "bones_wired", "cache_strip_wired",
)

# ── 1. dials exist and live repo files are ON ───────────────────────────
for _k in list(os.environ):
    if _k.endswith("_WIRED"):
        os.environ.pop(_k, None)
check("all 12 new readout dials exist in plate_wiring",
      all(n in pw.DIALS for n in NEW_DIALS), pw.DIALS)
check("all 12 new dial files are ON in the repo",
      all(pw.dial_on(n) is True for n in NEW_DIALS),
      {n: pw.dial_on(n) for n in NEW_DIALS})
os.environ["WATCHDOG_LESSON_WIRED"] = "0"
check("new dial can roll back live with env=0",
      pw.dial_on("watchdog_lesson_wired") is False)
os.environ.pop("WATCHDOG_LESSON_WIRED", None)


def _tune(field, value, dial_on=True):
    dial_name = f"{field}_wired"
    input_key = "watchdog" if field == "watchdog_lesson" else field
    out = ow.apply_gate_learning_tune(
        0.0, 1.0, {input_key: value}, {dial_name: bool(dial_on)})
    return (out["confidence_bias_points"], out["size_mult"])


def _proof(name, field, a, b):
    out_a = _tune(field, a, True)
    out_b = _tune(field, b, True)
    out_off = _tune(field, b, False)
    check(f"{name}: A base -> B changed -> dial OFF base",
          out_a == (0.0, 1.0) and out_b != out_a and out_off == (0.0, 1.0),
          (out_a, out_b, out_off))


# ── 2. Group A: watchdog playbook, lessons, win rate ─────────────────────
_proof("watchdog repeated lesson + low win rate", "watchdog_lesson",
       {"available": True, "repeated_lesson_count": 2, "win_rate": 0.30},
       {"available": True, "repeated_lesson_count": 50, "win_rate": 0.30})
_one = _tune("watchdog_lesson",
             {"available": True, "repeated_lesson_count": 50, "win_rate": 0.30})
_two = _tune("watchdog_lesson",
             {"available": True, "repeated_lesson_count": 50, "win_rate": 0.80})
check("watchdog win rate feeds the same weight (low WR = full, high WR = half)",
      _one == (0.5, 0.9) and _two == (0.25, 0.95), (_one, _two))

# ── 3. Group B: setup ETA, rolling ETA, weekly projection, mover ledger ──
_proof("setup ETA", "setup_eta",
       {"available": True, "best_mean_net": 0.5, "label": "CHAMPION"},
       {"available": True, "best_mean_net": -0.5, "label": "CHAMPION"})
_proof("rolling ETA", "rolling_eta",
       {"available": True, "rate_per_day": 2.0},
       {"available": True, "rate_per_day": -1.0})
_proof("weekly projection", "weekly_projection",
       {"available": True, "recent20_mean": 0.5},
       {"available": True, "recent20_mean": -3.0})
_proof("mover ledger", "mover_ledger",
       {"available": True, "scout_net": 5.0, "closed": 3},
       {"available": True, "scout_net": -5.0, "closed": 3})

# ── 4. Group C: ledger-backed console fields ─────────────────────────────
_proof("popup history", "popup_history",
       {"available": True, "sell_rate": 0.10},
       {"available": True, "sell_rate": 0.80})
_proof("suppression strip", "suppression_strip",
       {"available": True, "suppression_rate": 0.20},
       {"available": True, "suppression_rate": 0.90})
_proof("buried popups", "buried_popups",
       {"available": True, "system_left": 0.2},
       {"available": True, "system_left": 10.0})
_proof("her words", "her_words",
       {"available": True, "urgent_rate": 0.05},
       {"available": True, "urgent_rate": 0.50})
_proof("light panel", "light_panel",
       {"available": True, "stale_count": 0},
       {"available": True, "stale_count": 3})
_proof("bones", "bones",
       {"available": True, "residual_abs": 0.0},
       {"available": True, "residual_abs": 5.0})

# cache strip: healthy hit rate A -> low hit rate B -> dial OFF back to base
_cache_a = {"available": True, "hits": 90, "requests": 100, "misses": 10,
            "hit_rate": 0.90, "timestamp": 1800000000.0}
_cache_b = {"available": True, "hits": 20, "requests": 100, "misses": 80,
            "hit_rate": 0.20, "timestamp": 1800000000.0}
_proof("cache strip", "cache_strip", _cache_a, _cache_b)
check("cache strip low hit rate tightens entry +0.5 pt and size x0.9",
      _tune("cache_strip", _cache_b) == (0.5, 0.9),
      _tune("cache_strip", _cache_b))

check("unreachable fields are named with the one number each needs",
      "jackpot" in rw.UNREACHABLE and "cache_strip" not in rw.UNREACHABLE
      and all("needs" in v for v in rw.UNREACHABLE.values()),
      rw.UNREACHABLE)

# ── 5. extractors read existing on-disk shapes (temp fixtures) ───────────
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    lpath = td / "learning.json"
    lpath.write_text(json.dumps({
        "mistakes": {"loss": 40, "stop": 3},
        "top_mistake": {"kind": "loss", "count": 40},
        "contexts": {
            "a": {"n": 100, "win_rate": 0.30},
            "b": {"n": 100, "win_rate": 0.50},
        },
    }), encoding="utf-8")
    wd = rw.watchdog_input(learning_path=lpath)
    check("watchdog extractor: repeated count 40, weighted win rate 0.40",
          wd["available"] and wd["repeated_lesson_count"] == 40
          and abs(wd["win_rate"] - 0.40) < 1e-9, wd)

    cs_path = td / "plate_cache_state.json"
    rw.write_cache_strip_state({
        "hits": 30, "requests": 100, "misses": 70,
        "hit_rate": 0.30, "timestamp": 1800000000.0,
        "updated_at": "2026-12-21T12:00:00+00:00",
    }, path=cs_path)
    csi = rw.cache_strip_input(now=1800000000.0, path=cs_path)
    check("cache strip extractor reads hits/requests/misses/timestamp",
          csi["available"] and csi["hits"] == 30 and csi["requests"] == 100
          and csi["misses"] == 70 and csi["hit_rate"] == 0.3
          and csi["low_hit_rate"] is True
          and csi["timestamp"] is not None and csi["age_s"] == 0.0,
          csi)

    rep = {"setup": {"family": [
        {"label": "CHAMPION", "n": 10, "mean_net": -0.4},
        {"label": "SCOUT MOVER", "n": 2, "mean_net": 0.3}],
        "route": [], "tide": []},
        "windows": [{"label": "CURRENT CONTEST", "n": 5, "rate_per_day": -2.5,
                     "eta_weeks": None, "net": -1.0, "edge": "NEGATIVE"}]}
    se = rw.setup_eta_input(report=rep)
    re_ = rw.rolling_eta_input(report=rep)
    check("setup ETA extractor picks the best setup mean (+0.3)",
          se["available"] and se["best_mean_net"] == 0.3
          and se["label"] == "SCOUT MOVER", se)
    check("rolling ETA extractor uses CURRENT CONTEST rate",
          re_["available"] and re_["rate_per_day"] == -2.5, re_)

    wp = td / "weekly.json"
    wp.write_text(json.dumps({"projection": {
        "recent20": {"mean": -3.1, "win_rate": 0.3},
        "weekly_supported": False}}), encoding="utf-8")
    wpi = rw.weekly_projection_input(path=wp)
    check("weekly projection extractor reads recent20 mean",
          wpi["available"] and wpi["recent20_mean"] == -3.1, wpi)

    ml = rw.mover_ledger_input(ledgers={
        "scout": {"closed": 4, "net": -2.5, "win_rate": 0.25, "mean": -0.6}})
    check("mover ledger extractor reads Scout contest net",
          ml["available"] and ml["scout_net"] == -2.5, ml)

    pop = td / "popups.jsonl"
    pop.write_text("\n".join(json.dumps(x) for x in [
        {"kind": "BUY", "title": "Buy A"},
        {"kind": "GET OUT", "title": "Sell B"},
        {"kind": "TEST", "title": "test"},
        {"kind": "BUY", "title": "Buy C"},
        {"kind": "GET OUT", "title": "Sell D"},
    ]), encoding="utf-8")
    phi = rw.popup_history_input(path=pop)
    check("popup history extractor: 2 sells / 4 real popups = 0.50",
          phi["available"] and phi["sell_rate"] == 0.5
          and phi["n"] == 4, phi)

    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    sp = td / "supp.jsonl"
    sp.write_text("\n".join(json.dumps({"ts": (now - timedelta(hours=1)).isoformat()})
                            for _ in range(9)) + "\n", encoding="utf-8")
    pp = td / "fired.jsonl"
    pp.write_text(json.dumps({"ts": (now - timedelta(hours=1)).isoformat(),
                              "kind": "BUY"}) + "\n", encoding="utf-8")
    ssi = rw.suppression_strip_input(now=now, suppressions_path=sp,
                                     popups_path=pp)
    check("suppression strip extractor: 9 / (9 + 1) = 0.90",
          ssi["available"] and ssi["suppression_rate"] == 0.9, ssi)

    dp = td / "discipline.json"
    dp.write_text(json.dumps({"history": [
        {"date": "2026-12-21", "rot": "04-08", "system_left": 26.46,
         "system_pairs": ["SOL/USD"], "system_duds": []}]}),
        encoding="utf-8")
    bpi = rw.buried_popups_input(path=dp)
    check("buried popups extractor reads system_left and payer count",
          bpi["available"] and bpi["system_left"] == 26.46
          and bpi["buried_payers"] == 1, bpi)

    vp = td / "voice.jsonl"
    vp.write_text("\n".join(json.dumps({"text": t}) for t in [
        "all good", "GET OUT NOW — Sell A", "all good",
        "STOPPED OUT", "all good", "all good"]) + "\n",
        encoding="utf-8")
    hwi = rw.her_words_input(path=vp)
    check("her words extractor: 2 urgent / 6 lines = 0.3333",
          hwi["available"] and hwi["urgent"] == 2
          and abs(hwi["urgent_rate"] - 2 / 6) < 1e-3, hwi)

    cw = td / "watch.json"
    cw.write_text(json.dumps({
        "A/USD": {"checked_ts": (now - timedelta(seconds=20)).timestamp()},
        "B/USD": {"checked_ts": (now - timedelta(seconds=400)).timestamp()},
        "C/USD": {"added": "2026-12-21T11:59:00+00:00"},
    }), encoding="utf-8")
    lpi = rw.light_panel_input(now=now, path=cw)
    check("light panel extractor counts silent/unchecked watchers (2)",
          lpi["available"] and lpi["stale_count"] == 2, lpi)

    bi = rw.bones_input(ledger={"residual": -2.25, "rows": 10})
    check("bones extractor reads absolute balance-vs-ledger residual",
          bi["available"] and bi["residual_abs"] == 2.25, bi)

# ── 6. local-week fix: trigger and gate learning share local ISO week ────
MST = ZoneInfo("America/Denver")
mismatch = datetime(2026, 12, 21, 0, 4, tzinfo=timezone.utc)  # Sun 17:04 MST
local_week = f"{mismatch.astimezone(MST).isocalendar().year}-W{mismatch.astimezone(MST).isocalendar().week:02d}"
utc_week = f"{mismatch.isocalendar().year}-W{mismatch.isocalendar().week:02d}"
trigger_week = gl.week_key(mismatch)
check("week fix: old UTC/local mismatch exists at 00:04 UTC Monday",
      utc_week == "2026-W52" and local_week == "2026-W51",
      (utc_week, local_week))
check("week fix: trigger and gate learning both use the local ISO week",
      trigger_week == local_week == gl._iso_week(mismatch),
      (trigger_week, gl._iso_week(mismatch)))
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    tel = td / "telemetry.jsonl"
    tel.write_text("", encoding="utf-8")
    state_p = td / "state.json"
    dec_p = td / "decisions.jsonl"
    rules_p = td / "rules.json"
    climb_p = td / "climb.json"
    out1 = gl.run_weekly(now=mismatch, force=False, telemetry_path=tel,
                         state_path=state_p, decisions_path=dec_p,
                         rules_path=rules_p, climb_rules_path=climb_p)
    out2 = gl.run_weekly(now=mismatch, force=False, telemetry_path=tel,
                         state_path=state_p, decisions_path=dec_p,
                         rules_path=rules_p, climb_rules_path=climb_p)
    check("week fix: weekly learning fires at 00:04 UTC with no skip",
          out1.get("skipped") is False and out1.get("last_run_week") == local_week,
          (out1.get("skipped"), out1.get("last_run_week")))
    check("week fix: second call in the same local week skips once",
          out2.get("skipped") is True, out2.get("skipped"))
    next_week = mismatch + timedelta(days=7)
    next_week_local = next_week.astimezone(MST)
    next_key = f"{next_week_local.isocalendar().year}-W{next_week_local.isocalendar().week:02d}"
    out3 = gl.run_weekly(now=next_week, force=False, telemetry_path=tel,
                         state_path=state_p, decisions_path=dec_p,
                         rules_path=rules_p, climb_rules_path=climb_p)
    check("week fix: next local week fires again with no skip",
          out3.get("skipped") is False
          and out3.get("last_run_week") == next_key,
          (out3.get("skipped"), out3.get("last_run_week"), next_key))
    # Restored telemetry: guard restores a truncated live copy, then the next
    # weekly run reads it and produces non-empty windows (no skip).
    import telemetry_guard as tg
    live = td / "telemetry_live.jsonl"
    backup = td / "telemetry_backup.jsonl"
    ev = {"event": "auto_adjust", "timestamp": "2026-12-15T00:00:00+00:00",
          "rotation_id": "2026-12-15-00-04", "B": 10, "P": 2,
          "per_gate": [{"gate": "climb-floor", "B_g": 10, "P_g": 2}]}
    backup.write_text(json.dumps(ev) + "\n", encoding="utf-8")
    live.write_text("", encoding="utf-8")
    restored = tg.ensure_live_telemetry(live_path=live, backup_path=backup)
    state_r = td / "restore_state.json"
    out4 = gl.run_weekly(now=datetime(2026, 12, 16, 12, 0, tzinfo=MST),
                         force=False, telemetry_path=live,
                         state_path=state_r, decisions_path=td / "restore_dec.jsonl",
                         rules_path=td / "restore_rules.json",
                         climb_rules_path=td / "restore_climb.json",
                         tape_eval=lambda p: {"passed": False,
                                              "reason": "proof test"})
    check("week fix: restored telemetry feeds the next gate-learning run",
          restored.get("action") == "restored"
          and out4.get("skipped") is False
          and int((out4.get("stats") or {}).get("windows") or 0) >= 1
          and int((out4.get("stats") or {}).get("burials") or 0) == 10,
          (restored.get("action"), out4.get("last_run_week"),
           (out4.get("stats") or {}).get("windows"),
           (out4.get("stats") or {}).get("burials")))
ow_src = (BASE / "overwatch_optimizer.py").read_text(encoding="utf-8")
check("week fix: optimizer trigger and init both call gl.week_key",
      "week = _week_gl.week_key(now)" in ow_src
      and "return _week_gl.week_key(s)" in ow_src)

# ── 7. champion head-to-head and racer champion entry reason ────────────
import background_scanner as bs
import scanner
from scanner import ScanResult
from strategy import Signal


def _sig(conf, action="buy", price=100.0):
    return Signal(action=action, confidence=conf, price=price,
                  entry_price=price * 1.001, stop_loss=price * 0.98,
                  take_profit=price * 1.03, risk_reward=2.5, regime="FLAT",
                  reasons=["test"])


mom = ScanResult(pair="SOL/USD", signal=_sig(90))
bnc = ScanResult(pair="TRX/USD", signal=_sig(92))
winner, why = bs.champion_vs_champion(mom, bnc)
check("champion head-to-head runs and names the winner",
      winner.pair == "TRX/USD" and "BOUNCE champion wins" in why, why)
scanner_src = (BASE / "background_scanner.py").read_text(encoding="utf-8")
check("bounce candidates keep losers already in the main universe",
      "cached_loser_pairs = list(dict.fromkeys(" in scanner_src
      and "if l[\"pair\"] not in all_pairs" not in scanner_src)

# The bounce tournament gets the live ccxt exchange, while scanner._evaluate_single
# expects the wrapper.  Prove the ccxt shape is adapted and matches run.
class _CcxtOnlyExchange:
    def fetch_ohlcv(self, symbol, timeframe="1h", since=None, limit=None, params=None):
        now_ms = 1800000000000
        return [[now_ms - (limit - 1 - i) * 3600000, 100.0 + i * 0.05,
                 100.1 + i * 0.05, 99.9 + i * 0.05, 100.0 + i * 0.05, 10.0]
                for i in range(limit or 200)]
    def fetch_ticker(self, symbol):
        return {"bid": 100.0, "ask": 100.1, "last": 100.05,
                "quoteVolume": 10_000_000, "high": 101.0, "low": 99.0}

fake_ex = _CcxtOnlyExchange()
fake_cfg = scanner.TradingConfig()
fake_cfg.deep_scan_enabled = False
_old_eval = scanner._evaluate_single

def _fake_eval(api, pair, cfg):
    bars = api.fetch_ohlcv(pair, 60, 200)
    return ScanResult(pair=pair, signal=_sig(80 if pair == "ALGO/USD" else 40,
                                             price=100.0))
scanner._evaluate_single = _fake_eval
try:
    bchamp, bhist = bs.bounce_tournament(
        fake_ex, fake_cfg, ["ALGO/USD", "ZEC/USD", "ETH/USD"])
finally:
    scanner._evaluate_single = _old_eval
check("bounce tournament adapts ccxt exchange and runs matches",
      bchamp is not None and bchamp.pair == "ALGO/USD"
      and len(bhist) >= 2 and bchamp.error is None,
      (getattr(bchamp, "pair", None), len(bhist)))
check("bounce tournament winner feeds Champion vs Champion",
      bchamp is not None
      and bs.champion_vs_champion(mom, bchamp)[0].pair == "SOL/USD",
      getattr(bchamp, "pair", None))

fake_sig = SimpleNamespace(
    action="buy", confidence=92.0, price=100.0, entry_price=100.1,
    stop_loss=98.0, take_profit=103.0, risk_reward=2.5, regime="FLAT",
    reasons=["champion test"])
cs.save_champion("TRX/USD", fake_sig, source="BOUNCE", reason="test",
                 now=datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc))
saved = cs.load_champion(now=datetime(2026, 12, 21, 12, 10,
                                      tzinfo=timezone.utc))
stale = cs.load_champion(now=datetime(2026, 12, 21, 14, 0,
                                      tzinfo=timezone.utc))
check("champion_state saves chosen champion and reads it fresh, not stale",
      saved and saved["pair"] == "TRX/USD" and saved["source"] == "BOUNCE"
      and stale is None, (saved and saved.get("pair"), stale))

import racer_live as rl
SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 0.1, "goal": None, "stop": 0.05, "trail": None,
    "hold": 720, "partial": "half1", "ladder": "3step",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}
TIER = {"start": 1000, "slot_usd": 1000, "slots": 1, "push_usd": 0.1,
        "depth_usd": 5000}
ACCOUNT = {"tier": 1000, "current_balance": 1010.0}
rl._tide_unfavorable = lambda: False
rl._record_contest_entry = lambda pos, setting: pos.update(
    contest_entry_recorded=True)
bs.racer_trade_open = lambda *a, **k: None
bs.racer_watch_open = lambda *a, **k: None
_old_mult = ow.size_multiplier
ow.size_multiplier = lambda: 0.8
try:
    pending = {
        "pair": "TRXUSD", "signal_ts": 1800000000, "signal_px": 99.0,
        "strength": 0.0, "trigger_px": 100.0,
        "champion": {"pair": "TRX/USD", "source": "BOUNCE",
                     "confidence": 92.0, "entry_price": 100.1},
        "champion_only": True,
    }
    state = {"open": [], "plan_announced": True}
    bar = (1800000060, 100.0, 100.5, 99.9, 100.2, 1.0)
    ok = rl._open_position(state, pending, bar, {}, SETTING, "1k", TIER,
                           ACCOUNT, {}, 1800000060.0)
    pos = state["open"][0] if state["open"] else {}
    _tier_eff = rl._saved_tier_shape("1k", TIER, balance=1010.0)
    base_notional = rl._risk_values(SETTING, _tier_eff, 1010.0)[1]
    check("racer opens the chosen champion as an extra entry reason",
          ok and "CHAMPION (BOUNCE) TRX/USD 92%" in pos.get("buy_reason", "")
          and pos.get("champion_reason", {}).get("pair") == "TRX/USD",
          pos.get("buy_reason"))
    check("tuner weighs the champion entry with size_multiplier",
          abs(float(pos.get("notional") or 0) - base_notional * 0.8) < 1e-6
          and float(pos.get("champion_size_mult") or 0) == 0.8,
          (pos.get("notional"), base_notional))
    # Own signal (no champion metadata) keeps its normal size and reason.
    own_state = {"open": [], "plan_announced": True}
    own_pending = {"pair": "SOLUSD", "signal_ts": 1800000000,
                   "signal_px": 99.0, "strength": 0.03,
                   "trigger_px": 100.0}
    rl._open_position(own_state, own_pending,
                      (1800000060, 100.0, 100.5, 99.9, 100.2, 1.0),
                      {}, SETTING, "1k", TIER, ACCOUNT, {}, 1800000060.0)
    own_pos = own_state["open"][0] if own_state["open"] else {}
    check("racer's own signal is not stopped or resized by the champion",
          abs(float(own_pos.get("notional") or 0) - base_notional) < 1e-6
          and "CHAMPION" not in own_pos.get("buy_reason", "")
          and not own_pos.get("champion_reason"),
          (own_pos.get("notional"), own_pos.get("buy_reason")))
finally:
    ow.size_multiplier = _old_mult

# scan_once reads the champion file and arms it even without its own signal.
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    cfg_p = td / "racer_config.json"
    cfg = json.loads((BASE / "racer_config.json").read_text(encoding="utf-8"))
    cfg["active_setting"] = SETTING
    cfg["tiers"]["1k"] = TIER
    cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
    st_p = td / "state.json"
    st0 = {"version": 1, "rule_hash": rl._setting_hash(SETTING),
           "plan_announced": False, "coin_cursor": {c: 0 for c in rl.COINS},
           "pending_signals": [], "open": [], "push_queue": []}
    st_p.write_text(json.dumps(st0), encoding="utf-8")
    db_p = td / "bars.db"
    con = sqlite3.connect(db_p)
    con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                "high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    T = 1800000000
    for ts_v in (T - 1440, T - 1260, T):
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("TRXUSD", ts_v, 100.0, 100.2, 99.8, 100.0, 10.0))
    con.commit()
    champ_file = td / "champ.json"
    cs.save_champion("TRX/USD", fake_sig, source="BOUNCE", reason="test",
                     now=T + 61, path_override=champ_file,
                     dials={"wait_min": 0, "step_pct": 0.0})
    old_champ_env = os.environ.get("SCOUT_CHAMPION_FILE")
    os.environ["SCOUT_CHAMPION_FILE"] = str(champ_file)
    old_mult2 = ow.size_multiplier
    ow.size_multiplier = lambda: 1.0
    try:
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                     now=T + 61, send_fn=None)
        mid = json.loads(st_p.read_text(encoding="utf-8"))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("TRXUSD", T + 60, 100.0, 101.0, 99.9, 100.5, 10.0))
        con.commit()
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                     now=T + 121, send_fn=None)
        fin = json.loads(st_p.read_text(encoding="utf-8"))
        check("scan_once arms the chosen champion as another entry reason",
              any(p.get("pair") == "TRXUSD" and p.get("champion")
                  for p in (mid.get("pending_signals") or [])),
              mid.get("pending_signals"))
        check("scan_once opens the champion with its reason recorded",
              bool(fin.get("open"))
              and "CHAMPION (BOUNCE) TRX/USD 92%" in
              fin["open"][0].get("buy_reason", ""),
              fin.get("open", [{}])[0].get("buy_reason"))
    finally:
        ow.size_multiplier = old_mult2
        con.close()
        if old_champ_env is None:
            os.environ.pop("SCOUT_CHAMPION_FILE", None)
        else:
            os.environ["SCOUT_CHAMPION_FILE"] = old_champ_env

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
