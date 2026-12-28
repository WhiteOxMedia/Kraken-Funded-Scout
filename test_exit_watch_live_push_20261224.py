"""test_exit_watch_live_push_20261224.py — every open live push is exit-watched.

Dec 24 bug: the exit watch only tracked rows on contest_watch.json; ZEC/USD
was null (tombstoned), so the live ZEC push never got its hold end, stop or
goal checked. Now every open live buy push in scout_trade_ledger.jsonl is
adopted by the exit watch, whatever its coin, with the push's own hold, stop
and goal. A push row with no hold field takes its hold from its own text
("get out by HH:MM") or its stored hold minutes; with neither it logs plainly
and still tracks the trade. Exit pushes still go only when that trade's own
buy push was sent.

No real phone push is sent. All runtime stores are in a temp folder.
Run: python test_exit_watch_live_push_20261224.py
"""
from __future__ import annotations

import inspect
import json
import logging
import os
import tempfile
import time
import types
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TD = Path(tempfile.mkdtemp(prefix="exit_watch_live_push_"))
for _k, _f in (("SCOUT_RUNTIME_DIR", ""),
               ("SCOUT_PUSH_RESULTS_FILE", "push_results.jsonl"),
               ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
               ("SCOUT_TRADE_OPEN_FILE", "trade_ids.json"),
               ("SCOUT_PENDING_BUYS_FILE", "pending.json"),
               ("SCOUT_NOTICES_FILE", "notices.jsonl"),
               ("SCOUT_POPUPS_FILE", "popups.jsonl"),
               ("SCOUT_TRADE_LEDGER_FILE", "scout_trade_ledger.jsonl"),
               ("SCOUT_CONTEST_WATCH_FILE", "contest_watch.json"),
               ("SCOUT_CONTEST_ACCOUNT_FILE", "contest_account.json"),
               ("SCOUT_CONTEST_TRADES_FILE", "contest_trades.jsonl"),
               ("SCOUT_PUSH_QUALIFICATIONS_FILE", "qualifications.jsonl")):
    os.environ[_k] = str(TD / _f) if _f else str(TD)
os.environ["SCOUT_CONTEST_ACCOUNT_JSON"] = str(TD / "contest_account.json")

import contest_account as ca
import background_scanner as b
import meta_layers as ml
import scout_trade_ledger as ld
import strategy
import tri_watch

MST = ld.MST
CONTESTS_ID = "2026-12-24T00:00:00.000000-07:00"
WATCH_FILE = Path(os.environ["SCOUT_CONTEST_WATCH_FILE"])
LEDGER_FILE = Path(os.environ["SCOUT_TRADE_LEDGER_FILE"])
TRADES_FILE = Path(os.environ["SCOUT_CONTEST_TRADES_FILE"])
RESULTS_FILE = Path(os.environ["SCOUT_PUSH_RESULTS_FILE"])
ACCOUNT_FILE = Path(os.environ["SCOUT_CONTEST_ACCOUNT_FILE"])
CFG = types.SimpleNamespace(challenge_balance=1000.0, candle_interval=60,
                            lookback_candles=200)
FAILS = []
CALLS = []
PUSHES = []
PUSH_TEXTS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


class Resp:
    status = 200

    def read(self):
        return b'{"id":"test"}'

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_urlopen(req, timeout=None):
    CALLS.append(req)
    return Resp()


b.PUSH_RESULTS_FILE = str(RESULTS_FILE)
b.PUSH_SENT_FILE = str(TD / "push_sent.json")
b.TRADE_OPEN_FILE = str(TD / "trade_ids.json")
b._PENDING_BUY_STATE_FILE = str(TD / "pending.json")
b.POPUPS_FILE = str(TD / "popups.jsonl")
b.CONTEST_WATCH_JSON = str(WATCH_FILE)
b.CONTEST_TRADES_FILE = str(TRADES_FILE)
b.POPUPS_JSONL = str(TD / "popups.jsonl")
ca.STATE_FILE = ACCOUNT_FILE
ca.TRADES_FILE = TRADES_FILE
ca.STATE_LOCK_FILE = ACCOUNT_FILE.with_suffix(".json.lock")
ml.ROOT = TD
ml.STATE_FILE = TD / "meta_layers_state.json"
urllib.request.urlopen = fake_urlopen
b._push_topic = lambda: "test-topic"
b._charter_push = lambda event: False
b._popup_box = lambda *a, **k: None
b.popup_journal = lambda *a, **k: None
b.quiet_notice = lambda *a, **k: None
b._voice_enabled = lambda: False
b._fleet_tide = lambda max_age_s=300: (55.0, "FLAT")
b._tf.auto_refresh = lambda: None
b._tf.clear_exit_pending = lambda w: False
b._tf.exit_timing_check = lambda *a, **k: {
    "allow": True, "detail": "test", "pending_changed": False}
b._exx.exit_verdict = lambda *a, **k: ("exit", "test")
tri_watch.exit_state = lambda pair, gf=None: {"force_exit": False,
                                              "exit_mod": 0.0}
strategy.evaluate_strategy = lambda df, cfg: types.SimpleNamespace(
    action="hold", confidence=0, reasons=[])

LOG_MSGS = []


class CapLog(logging.Handler):
    def emit(self, record):
        try:
            LOG_MSGS.append(record.getMessage())
        except Exception:
            pass


_CAP = CapLog()
b.logger.addHandler(_CAP)
try:
    b.logger.setLevel(logging.INFO)
except Exception:
    pass


def fake_speak(text, rate=2, push_text=None, voice="", push_title=None,
               signal_side=None, trade_key=None):
    PUSH_TEXTS.append({"text": text, "push_text": push_text,
                       "signal_side": signal_side, "trade_key": trade_key})
    if push_text:
        res = b._push_to_phone_sided(
            push_text, signal_side=signal_side, title=push_title,
            trade_key=trade_key)
        PUSHES.append(res)


b._speak_server = fake_speak


class FakeEx:
    def __init__(self, prices):
        self.prices = prices

    def fetch_ticker(self, pair):
        if pair not in self.prices:
            raise RuntimeError(f"no test ticker for {pair}")
        return {"last": float(self.prices[pair])}

    def fetch_ohlcv(self, pair, timeframe="1h", limit=200):
        # Distinct timestamps: a duplicate index turns df.loc[_idx, ...] into
        # a Series and the trend sell bar cannot be read.
        return [[i * 3_600_000, 100.0, 100.0, 100.0, 100.0, 1.0]
                for i in range(60)]


def account_doc(balance=1000.0):
    return {
        "tier": 1000, "contest_size": 1000.0,
        "current_balance": float(balance),
        "updated_at": "2026-12-24T12:00:00-07:00",
        "contest_id": CONTESTS_ID,
        "applied_trades": {}, "applied_pnl_total": 0.0,
        "applied_closes": 0, "contest_high": float(balance),
        "contest_high_at": "2026-12-24T12:00:00-07:00",
    }


def reset(watch_doc=None):
    CALLS.clear()
    PUSHES.clear()
    PUSH_TEXTS.clear()
    LOG_MSGS.clear()
    for p in (WATCH_FILE, LEDGER_FILE, TRADES_FILE, RESULTS_FILE,
              Path(b.PUSH_SENT_FILE), Path(b.TRADE_OPEN_FILE),
              Path(b._PENDING_BUY_STATE_FILE), Path(b.POPUPS_FILE),
              Path(os.environ["SCOUT_NOTICES_FILE"]),
              Path(os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"]),
              Path(b.TRADE_OPEN_FILE + ".lock"),
              Path(str(LEDGER_FILE) + ".lock")):
        p.unlink(missing_ok=True)
    WATCH_FILE.write_text(json.dumps(watch_doc or {}, indent=1), encoding="utf-8")
    TRADES_FILE.write_text("", encoding="utf-8")
    RESULTS_FILE.write_text("", encoding="utf-8")
    ACCOUNT_FILE.write_text(json.dumps(account_doc(), indent=1), encoding="utf-8")
    b._push_state["text"] = ""
    b._push_state["ts"] = 0.0
    b._PUSH_PAIR_STATE.clear()
    b._PUSH_SENT.clear()
    b._PUSH_SENT_LOADED["done"] = True
    b._TRADE_OPEN.clear()
    b._TRADE_OPEN_LOADED["done"] = True
    b._PENDING_BUY_POPUPS.clear()
    b._push_retry_q.clear()
    b._last_exit_voice.clear()
    b._giveback_level.clear()
    b._loss_level.clear()
    b._plan_drift_state.clear()
    b._LAST_TRADE_KEY["k"] = None


def add_buy(coin, entry, size, added, goal=0.008, stop=0.05, hold=720,
            delivery="sent", rule_detail=None, include_hold=True,
            trade_id=None):
    setting = {"name": "Scout Racer", "active_setting": {
        "goal": goal, "stop": stop,
    }}
    if include_hold:
        setting["active_setting"]["hold"] = hold
    tid = trade_id or f"BUY:{coin}-{int(added.timestamp())}"
    details = (rule_detail if rule_detail is not None
               else f"Buy {coin} Now\nwhy: TEST live push")
    return ld.record_push(
        side="buy", pair=f"{coin}/USD", ts=added.timestamp(),
        time_iso=added.isoformat(), price=entry, price_source="test",
        size_usd=size,
        rule="TEST live push", rule_detail=details, kind="entry",
        trade_id=tid, trade_key=tid, setting=setting,
        context={"tier": 1000, "contest_id": CONTESTS_ID,
                 "attempt_id": CONTESTS_ID,
                 "attempt_started_at": CONTESTS_ID,
                 "opening_balance": 1000.0,
                 "tier_start_balance": 1000.0},
        delivery=delivery, dry_run=False, ledger_file=str(LEDGER_FILE))


def add_closed_exit(coin, trade_id, entry, exit_price, added):
    return ld.record_push(
        side="exit", pair=f"{coin}/USD", ts=added.timestamp() + 60,
        time_iso=(added + timedelta(seconds=60)).isoformat(),
        price=exit_price, price_source="test", rule="TEST closed",
        rule_detail="SELL TEST", kind="exit", trade_id=trade_id,
        trade_key=f"{trade_id}|exit", setting={"active_setting": {}},
        context={"tier": 1000, "contest_id": CONTESTS_ID,
                 "attempt_id": CONTESTS_ID,
                 "attempt_started_at": CONTESTS_ID,
                 "opening_balance": 1000.0,
                 "tier_start_balance": 1000.0},
        delivery="sent", dry_run=False, ledger_file=str(LEDGER_FILE))


def ledger_rows():
    p = LEDGER_FILE
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()
            if x.strip()]


def result_rows():
    if not RESULTS_FILE.exists():
        return []
    return [json.loads(x) for x in RESULTS_FILE.read_text(encoding="utf-8")
            .splitlines() if x.strip()]


def trade_rows():
    return [json.loads(x) for x in TRADES_FILE.read_text(encoding="utf-8")
            .splitlines() if x.strip()]


def raw_watch():
    return json.loads(WATCH_FILE.read_text(encoding="utf-8"))


def age_watch_row(pair: str, minutes_old: float):
    """Move an already-adopted watch row's entry time back in the test."""
    doc = raw_watch()
    row = doc.get(pair)
    assert isinstance(row, dict), doc.get(pair)
    added = (datetime.now(MST) - timedelta(minutes=minutes_old)).isoformat()
    row["added"] = added
    row["opened_ts"] = added
    WATCH_FILE.write_text(json.dumps(doc, indent=1), encoding="utf-8")


def run_light(prices):
    b.contest_light(FakeEx(prices), CFG)


def test_hold_end_not_on_watch():
    print("== 1. coin not on watch list, hold end passed -> TIME EXPIRED exit + push ==")
    reset({"ADA/USD": None, "SOL/USD": None})
    # Adopt fresh (1 hour old, hold 720m), then let the hold end pass.
    added = datetime.now(MST) - timedelta(hours=1)
    buy = add_buy("ADA", 100.0, 500.0, added)
    run_light({"ADA/USD": 100.20})   # adopt fresh, inside levels -> no exit yet
    age_watch_row("ADA/USD", 13 * 60)
    run_light({"ADA/USD": 100.20})   # inside goal +0.8% and stop -5%, hold now due
    rows = ledger_rows()
    ex = [r for r in rows if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("1.1 exit row written in the push ledger",
          len(ex) == 1, rows[-2:])
    check("1.2 exit row cause is TIME EXPIRED (kind exit-time)",
          bool(ex) and ex[0].get("kind") == "exit-time"
          and "TIME EXPIRED" in str(ex[0].get("rule_detail") or ""),
          ex[-1] if ex else "")
    res = result_rows()
    sent = [r for r in res if r.get("ok") and r.get("kind") == "exit-time"]
    check("1.3 exit push sent with the TIME EXPIRED cause",
          len(sent) == 1 and "TIME EXPIRED" in str(sent[0].get("text") or "")
          and "GET OUT NOW" in str(sent[0].get("text") or ""),
          res[-2:])
    tr = [r for r in trade_rows() if r.get("pair") == "ADA/USD"]
    check("1.4 auto-close trade row written for the coin",
          len(tr) == 1 and "TIME EXPIRED" in str(tr[0].get("exit_reason") or ""),
          tr)
    check("1.5 watch row removed after the close (tombstone)",
          raw_watch().get("ADA/USD") is None, raw_watch().get("ADA/USD"))


def test_goal_stay_close():
    print("== 2. goal reached -> GOAL HIT (Stay Close): hold push, no sell ==")
    reset({"LTC/USD": None})
    added = datetime.now(MST) - timedelta(hours=1)
    buy = add_buy("LTC", 100.0, 500.0, added)
    run_light({"LTC/USD": 100.90})
    ex = [r for r in ledger_rows() if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("2.1 goal hit writes NO exit row in the push ledger", not ex, ex)
    sent = [r for r in result_rows()
            if r.get("ok") and r.get("kind") == "goal-stay-close"]
    txt = str(sent[0].get("text") or "") if sent else ""
    check("2.2 one GOAL HIT (Stay Close) hold push sent", len(sent) == 1,
          result_rows())
    check("2.3 hold push text: coin, percent, goal reached, holds, Get Out Now",
          "GOAL HIT (Stay Close) — LTC" in txt and "+0.9%" in txt
          and "goal reached" in txt and "Scout holds" in txt
          and "Get Out Now" in txt and "SELL" not in txt.upper(), txt)
    other = [r for r in result_rows() if r.get("ok")
             and r.get("kind") != "goal-stay-close"]
    check("2.4 no sell or other push sent on goal hit", not other,
          result_rows())
    wrow = raw_watch().get("LTC/USD")
    check("2.5 row stays watched and is marked stay_close",
          isinstance(wrow, dict) and wrow.get("stay_close") is True
          and wrow.get("source") == "live_push"
          and wrow.get("trade_id") == buy["trade_id"], wrow)
    acc = json.loads(ACCOUNT_FILE.read_text(encoding="utf-8"))
    check("2.6 contest book stays open (no close row, balance unchanged)",
          not trade_rows() and not (acc.get("applied_closes") or 0)
          and float(acc["current_balance"]) == 1000.0,
          (trade_rows(), acc.get("applied_closes")))
    # A second cycle at the same price: one push only, still holding.
    before_n = len(result_rows())
    run_light({"LTC/USD": 100.90})
    ex2 = [r for r in ledger_rows() if r.get("side") == "exit"]
    check("2.7 second cycle sends no second hold push and no sell",
          len(result_rows()) == before_n and not ex2, result_rows())
    check("2.8 still watched/stay_close after second cycle",
          (raw_watch().get("LTC/USD") or {}).get("stay_close") is True
          and not trade_rows(), raw_watch().get("LTC/USD"))
    # Stop stays live during stay-close: a stop is still an exit.
    run_light({"LTC/USD": 94.50})
    ex3 = [r for r in ledger_rows() if r.get("side") == "exit"
           and r.get("trade_id") == buy["trade_id"]]
    check("2.9 stop still exits the stay-close trade",
          len(ex3) == 1 and "STOPPED OUT" in str(ex3[0].get("rule_detail") or ""),
          ex3)
    stop_push = [r for r in result_rows() if r.get("ok")
                 and "STOPPED OUT" in str(r.get("text") or "").upper()
                 and "SELL LTC" in str(r.get("text") or "").upper()]
    check("2.10 stop push names SELL LTC", len(stop_push) == 1,
          result_rows()[-2:])
    close_rows = trade_rows()
    check("2.11 contest book closes only on that real exit",
          len(close_rows) == 1 and close_rows[0].get("pair") == "LTC/USD",
          close_rows)


def test_trend_turn_after_goal():
    print("== 2b. trend turns after goal -> GET OUT NOW sell ==")
    reset({"LTC/USD": None})
    added = datetime.now(MST) - timedelta(hours=1)
    buy = add_buy("LTC", 100.0, 500.0, added)
    run_light({"LTC/USD": 100.90})
    check("2b.0 setup: row is stay_close after the goal hit",
          (raw_watch().get("LTC/USD") or {}).get("stay_close") is True,
          raw_watch().get("LTC/USD"))
    old_eval = strategy.evaluate_strategy
    old_gap = b.TREND_EXIT_CONFIRM_MIN_GAP_S
    strategy.evaluate_strategy = lambda df, cfg: types.SimpleNamespace(
        action="sell", confidence=80, reasons=["test trend turn"])
    try:
        # First confirming pass: no exit yet, count + first pass stored on row.
        run_light({"LTC/USD": 100.80})
        wrow1 = raw_watch().get("LTC/USD") or {}
        ex0 = [r for r in ledger_rows() if r.get("side") == "exit"
               and r.get("trade_id") == buy["trade_id"]]
        check("2b.0a first trend pass does NOT exit (2-check confirmation)",
              not ex0 and wrow1.get("trend_confirm_count") == 1
              and bool(wrow1.get("trend_confirm_first_ts")), (ex0, wrow1))
        sent0 = [r for r in result_rows()
                 if r.get("ok") and r.get("kind") == "exit-trend"]
        check("2b.0b first trend pass sends NO GET OUT push", not sent0, sent0)
        # Second confirming pass (as after a restart: row came from disk).
        b.TREND_EXIT_CONFIRM_MIN_GAP_S = 0.0
        run_light({"LTC/USD": 100.80})
    finally:
        strategy.evaluate_strategy = old_eval
        b.TREND_EXIT_CONFIRM_MIN_GAP_S = old_gap
    ex = [r for r in ledger_rows() if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("2b.1 second trend pass writes the exit row (TREND BROKE)",
          len(ex) == 1 and ex[0].get("kind") == "exit-trend"
          and "TREND BROKE" in str(ex[0].get("rule_detail") or ""), ex)
    sent = [r for r in result_rows()
            if r.get("ok") and r.get("kind") == "exit-trend"]
    stxt = str(sent[0].get("text") or "").upper() if sent else ""
    check("2b.2 GET OUT NOW sell push sent on the second trend pass",
          len(sent) == 1 and "SELL LTC" in stxt and "TREND BROKE" in stxt,
          result_rows()[-2:])
    rows = trade_rows()
    check("2b.3 contest book closes on the trend exit",
          len(rows) == 1 and rows[0].get("pair") == "LTC/USD", rows)
    check("2b.4 watch row removed after the real exit",
          raw_watch().get("LTC/USD") is None, raw_watch().get("LTC/USD"))


def test_stop_not_on_watch():
    print("== 3. coin not on watch list, stop hit -> STOPPED OUT exit + push ==")
    reset({"DOT/USD": None})
    added = datetime.now(MST) - timedelta(hours=1)
    buy = add_buy("DOT", 100.0, 500.0, added)
    run_light({"DOT/USD": 94.50})   # -5.5%, past the push's own -5% stop
    ex = [r for r in ledger_rows() if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("3.1 exit row written with STOPPED OUT cause",
          len(ex) == 1 and "STOPPED OUT" in str(ex[0].get("rule_detail") or "")
          and "the push's own -5% stop" in str(ex[0].get("rule_detail") or ""),
          ex[-1] if ex else "")
    sent = [r for r in result_rows() if r.get("ok")]
    check("3.2 stop exit push sent with STOPPED OUT",
          len(sent) == 1 and "STOPPED OUT" in str(sent[0].get("text") or "")
          and "SELL DOT" in str(sent[0].get("text") or "").upper(),
          result_rows()[-2:])


def test_inside_levels_no_exit():
    print("== 4. coin not on watch list, inside levels -> no exit ==")
    reset({"UNI/USD": None})
    added = datetime.now(MST) - timedelta(hours=1)
    buy = add_buy("UNI", 100.0, 500.0, added)
    run_light({"UNI/USD": 100.20})
    ex = [r for r in ledger_rows() if r.get("side") == "exit"]
    check("4.1 no exit row written inside levels", not ex, ex)
    check("4.2 no exit push sent inside levels",
          not [r for r in result_rows() if r.get("ok")], result_rows())
    wrow = raw_watch().get("UNI/USD")
    check("4.3 coin is now watched from the live push row",
          isinstance(wrow, dict) and wrow.get("source") == "live_push"
          and abs(float(wrow.get("window_min") or 0) - 720.0) < 1e-6
          and abs(float(wrow.get("goal_pct") or 0) - 0.8) < 1e-6
          and abs(float(wrow.get("stop_pct") or 0) - 5.0) < 1e-6,
          wrow)
    check("4.4 watch row keeps the trade id for its exit push gate",
          isinstance(wrow, dict) and wrow.get("trade_id") == buy["trade_id"],
          wrow)


def test_hold_from_text_or_stored_or_missing():
    print("== 5. hold from text, stored minutes, or neither (logged, still tracked) ==")
    # 5a. text-only hold ("get out by HH:MM"), no stored hold field.
    reset({"LTC/USD": None})
    now = datetime.now(MST)
    added = now - timedelta(hours=1)
    out_clock = (added + timedelta(minutes=720)).strftime("%H:%M")
    add_buy("LTC", 100.0, 500.0, added, include_hold=False,
            rule_detail=f"Buy LTC Now\nout 100.80 · stop 95.00\n"
                        f"get out by {out_clock}")
    run_light({"LTC/USD": 100.10})   # adopt fresh at 60m of the 720m plan
    age_watch_row("LTC/USD", 13 * 60)
    run_light({"LTC/USD": 100.10})   # hold end now due
    ex = [r for r in ledger_rows() if r.get("side") == "exit"]
    check("5.1 text 'get out by HH:MM' gives the hold length and TIME EXPIRED fires",
          len(ex) == 1 and ex[0].get("kind") == "exit-time"
          and "of a 720-minute plan" in str(ex[0].get("rule_detail") or ""),
          ex[-1] if ex else "")

    # 5b. stored hold minutes with no text clock (covered in case 1; assert here).
    reset({"ADA/USD": None})
    added = now - timedelta(hours=1)
    add_buy("ADA", 100.0, 500.0, added, include_hold=True, hold=720,
            rule_detail="Buy ADA Now\nwhy: TEST stored hold")
    run_light({"ADA/USD": 100.10})   # adopt fresh
    age_watch_row("ADA/USD", 13 * 60)
    run_light({"ADA/USD": 100.10})
    ex = [r for r in ledger_rows() if r.get("side") == "exit"]
    check("5.2 stored hold minutes gives 720 min and TIME EXPIRED fires",
          len(ex) == 1 and "of a 720-minute plan" in str(ex[0].get("rule_detail") or ""),
          ex[-1] if ex else "")

    # 5c. neither text clock nor stored hold: log plainly, still track.
    reset({"UNI/USD": None})
    added = now - timedelta(hours=1)
    buy = add_buy("UNI", 100.0, 500.0, added, include_hold=False,
                  rule_detail="Buy UNI Now\nwhy: TEST no hold anywhere")
    run_light({"UNI/USD": 100.10})
    wrow = raw_watch().get("UNI/USD")
    check("5.3 row with no hold length is still tracked",
          isinstance(wrow, dict) and wrow.get("source") == "live_push"
          and float(wrow.get("window_min") or 0) == 0.0
          and wrow.get("trade_id") == buy["trade_id"], wrow)
    check("5.4 missing hold length is logged plainly",
          any("no hold length in its text or stored hold minutes" in m
              for m in LOG_MSGS),
          [m for m in LOG_MSGS if "LIVE PUSH WATCH" in m])
    ex = [r for r in ledger_rows() if r.get("side") == "exit"]
    check("5.5 no hold end fires when no hold length exists", not ex, ex)


def test_exit_push_only_after_its_own_buy_sent():
    print("== 6. existing rule kept: exit push only if that trade's own buy sent ==")
    reset({"ETC/USD": None})
    now = datetime.now(MST)
    # A different sent buy/exit on the same coin must not unlock this trade.
    added_a = now - timedelta(hours=20)
    tid_a = f"BUY:ETC-{int(added_a.timestamp())}"
    add_buy("ETC", 100.0, 500.0, added_a, trade_id=tid_a, delivery="sent")
    add_closed_exit("ETC", tid_a, 100.0, 101.0, added_a)
    # The open trade's buy push did NOT send.
    added_b = now - timedelta(hours=1)
    buy_b = add_buy("ETC", 100.0, 500.0, added_b, delivery="failed")
    run_light({"ETC/USD": 100.10})   # adopt fresh (not stale_adopt)
    age_watch_row("ETC/USD", 13 * 60)
    run_light({"ETC/USD": 100.10})   # hold end now due
    # The watch still closes the trade and records the exit text.
    tr = [r for r in trade_rows() if r.get("pair") == "ETC/USD"]
    check("6.1 watch still closes the trade (exit row in contest trades)",
          len(tr) == 1 and "TIME EXPIRED" in str(tr[0].get("exit_reason") or ""),
          tr)
    held = [r for r in result_rows()
            if r.get("phone_skipped") == "no_buy_push"
            and r.get("trade_key", "").startswith(buy_b["trade_id"])]
    check("6.2 exit push held back: no_buy_push for this trade",
          len(held) == 1 and held[0].get("sent") is False, result_rows()[-2:])
    ex_led = [r for r in ledger_rows() if r.get("side") == "exit"
              and r.get("trade_id") == buy_b["trade_id"]]
    check("6.3 held-back exit is not written as a sent ledger exit row",
          not ex_led, ex_led)
    check("6.4 no phone push sent for the held-back exit",
          len(CALLS) == 0, len(CALLS))
    # A second cycle must not re-adopt the same open ledger buy and close it
    # again: the contest_trades close row is the receipt.
    PUSHES.clear()
    PUSH_TEXTS.clear()
    run_light({"ETC/USD": 100.10})
    tr2 = [r for r in trade_rows() if r.get("pair") == "ETC/USD"]
    check("6.5 closed trade is not re-adopted on the next cycle",
          len(tr2) == 1 and not PUSHES and len(CALLS) == 0,
          (len(tr2), len(PUSHES), len(CALLS)))


def test_stale_adoption_record_only():
    print("== 7. stale adopted push (30 hours old, past hold) -> record only, 0 phone calls ==")
    reset({"ADA/USD": None, "SOL/USD": None})
    now = datetime.now(MST)
    added = now - timedelta(hours=30)
    buy = add_buy("ADA", 100.0, 500.0, added, hold=720)
    run_light({"ADA/USD": 100.10})
    ex = [r for r in ledger_rows() if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("7.1 exit row written in the ledger (record only)",
          len(ex) == 1 and ex[0].get("delivery") == "record_only", ex)
    check("7.2 exit row cause is TIME EXPIRED (kind exit-time)",
          bool(ex) and ex[0].get("kind") == "exit-time"
          and "TIME EXPIRED" in str(ex[0].get("rule_detail") or ""), ex)
    check("7.3 exit row records phone_skipped stale_adopt",
          bool(ex) and ex[0].get("phone_skipped") == "stale_adopt", ex)
    age = float(ex[0].get("buy_push_age_min")) if ex and ex[0].get("buy_push_age_min") is not None else -1
    check("7.4 exit row records buy-push age in minutes (~1800)",
          1799.0 <= age <= 1801.0, ex[0].get("buy_push_age_min") if ex else None)
    res = [r for r in result_rows() if r.get("phone_skipped") == "stale_adopt"]
    check("7.5 push result records phone_skipped stale_adopt and not sent",
          len(res) == 1 and res[0].get("sent") is False,
          result_rows()[-2:])
    check("7.6 0 phone calls made", len(CALLS) == 0, len(CALLS))
    tr = [r for r in trade_rows() if r.get("pair") == "ADA/USD"]
    check("7.7 auto-close row records cause, age and stale_adopt",
          len(tr) == 1 and "TIME EXPIRED" in str(tr[0].get("exit_reason") or "")
          and tr[0].get("phone_skipped") == "stale_adopt"
          and tr[0].get("buy_push_age_min") is not None, tr)
    run_light({"ADA/USD": 100.10})
    ex2 = [r for r in ledger_rows() if r.get("side") == "exit"]
    check("7.8 stale close is not repeated on the next cycle",
          len(ex2) == 1 and len(trade_rows()) == 1 and len(CALLS) == 0,
          (len(ex2), len(trade_rows()), len(CALLS)))

    print("== 8. fresh trade (2 hours old), hold end passes -> still pushes its exit ==")
    reset({"XRP/USD": None})
    added = now - timedelta(hours=2)
    buy = add_buy("XRP", 100.0, 500.0, added, hold=180)
    run_light({"XRP/USD": 100.10})   # adopt fresh (120m < 180m hold)
    wrow = raw_watch().get("XRP/USD")
    check("8.1 fresh 2-hour-old push is tracked, not marked stale",
          isinstance(wrow, dict) and wrow.get("source") == "live_push"
          and not wrow.get("record_only") and not wrow.get("phone_skipped"), wrow)
    check("8.2 fresh adoption makes no exit row yet",
          not [r for r in ledger_rows() if r.get("side") == "exit"])
    age_watch_row("XRP/USD", 4 * 60)
    run_light({"XRP/USD": 100.10})   # hold end now passes
    ex = [r for r in ledger_rows() if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("8.3 fresh trade hold end still pushes its exit",
          len(ex) == 1 and ex[0].get("delivery") == "sent"
          and ex[0].get("kind") == "exit-time", ex)
    check("8.4 fresh exit sent to phone and not marked stale_adopt",
          len(CALLS) == 1 and len(PUSHES) == 1
          and all(r.get("phone_skipped") != "stale_adopt" for r in result_rows()),
          (len(CALLS), result_rows()[-2:]))
    age = float(ex[0].get("buy_push_age_min")) if ex and ex[0].get("buy_push_age_min") is not None else -1
    check("8.5 fresh exit row records buy-push age in minutes (~120)",
          119.0 <= age <= 123.0, ex[0].get("buy_push_age_min") if ex else None)

    print("== 9. stale trade with no hold field -> stays off the phone ==")
    reset({"AVAX/USD": None})
    added = now - timedelta(hours=30)
    buy = add_buy("AVAX", 100.0, 500.0, added, include_hold=False,
                  rule_detail="Buy AVAX Now\nwhy: TEST stale no hold")
    run_light({"AVAX/USD": 100.10})
    ex = [r for r in ledger_rows() if r.get("side") == "exit"
          and r.get("trade_id") == buy["trade_id"]]
    check("9.1 stale no-hold exit row written record only",
          len(ex) == 1 and ex[0].get("delivery") == "record_only"
          and "STALE ADOPT" in str(ex[0].get("rule_detail") or ""), ex)
    check("9.2 stale no-hold exit row records stale_adopt and age",
          bool(ex) and ex[0].get("phone_skipped") == "stale_adopt"
          and ex[0].get("buy_push_age_min") is not None, ex)
    check("9.3 stale no-hold trade makes 0 phone calls",
          len(CALLS) == 0, len(CALLS))
    check("9.4 stale no-hold trade auto-closed in the record",
          len([r for r in trade_rows() if r.get("pair") == "AVAX/USD"]) == 1,
          trade_rows())


def main():
    check("0.1 scanner _speak_server carries trade_key to the push path",
          "trade_key" in inspect.signature(b._speak_server).parameters
          and "trade_key=trade_key" in inspect.getsource(b._speak_server),
          "")
    test_hold_end_not_on_watch()
    test_goal_stay_close()
    test_trend_turn_after_goal()
    test_stop_not_on_watch()
    test_inside_levels_no_exit()
    test_hold_from_text_or_stored_or_missing()
    test_exit_push_only_after_its_own_buy_sent()
    test_stale_adoption_record_only()
    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
