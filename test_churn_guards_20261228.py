"""Focused tests for the Dec 28 churn guards.

Covers:
  1. Pre-buy trend double-check (skipped_trend_broken: coin, margin, reason).
  2. 2-check trend-exit confirmation (persisted first pass, reset, restart,
     hard stops untouched).
  3. Same-coin anti-whipsaw guard (trend-only GET OUT after BUY, BUY after a
     trend-only GET OUT, hard stops bypass immediately).

No live files, live state or real phone pushes are touched.
Run: python test_churn_guards_20261228.py
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import time
import types
from datetime import datetime
from pathlib import Path

_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="churn_guards_test_")
_TD = Path(_TEST_RUNTIME.name)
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
               ("SCOUT_RACER_LOG_FILE", "racer_live.log"),
               ("SCOUT_RACER_SUSPEND_FILE", "racer_suspend.json"),
               ("SCOUT_PUSH_QUALIFICATIONS_FILE", "qualifications.jsonl")):
    os.environ[_k] = str(_TD / _f) if _f else str(_TD)
(_TD / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
    "contest_id": "test-contest",
}), encoding="utf-8")
(_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")
(_TD / "contest_watch.json").write_text("{}", encoding="utf-8")
(_TD / "push_sent.json").write_text("{}", encoding="utf-8")
(_TD / "trade_ids.json").write_text("{}", encoding="utf-8")

import background_scanner as b
import config as cfg_mod
import racer_live as rl
import strategy

FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


class Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, rec):
        self.lines.append(rec.getMessage())


class FakeEx:
    def __init__(self, bars=None):
        self.calls = []
        self.bars = bars or [[i * 3_600_000, 1.0, 1.01, 0.99, 1.0, 1000.0]
                             for i in range(60)]

    def fetch_ohlcv(self, pair, timeframe="1h", limit=200):
        self.calls.append((pair, timeframe, limit))
        return self.bars


def _iso(ts):
    return datetime.fromtimestamp(float(ts), b._now_mst().tzinfo).isoformat()


def _reset_state():
    b._PENDING_BUY_POPUPS.clear()
    b._PENDING_BUY_HISTORY.clear()
    b._PUSH_SENT.clear()
    b._PUSH_SENT_LOADED["done"] = False
    b._TRADE_OPEN.clear()
    b._TRADE_OPEN_LOADED["done"] = False
    b._PUSH_PAIR_STATE.clear()
    b._TRADE_OPEN_LOADED["done"] = True
    b._push_state["text"] = ""
    b._push_state["ts"] = 0.0
    for p in (_TD / "push_sent.json", _TD / "trade_ids.json"):
        p.write_text("{}", encoding="utf-8")
    (_TD / "contest_watch.json").write_text("{}", encoding="utf-8")
    (_TD / "push_results.jsonl").write_text("", encoding="utf-8")


def _with_strategy(sig, fn):
    old = strategy.evaluate_strategy
    strategy.evaluate_strategy = lambda df, cfg: sig
    try:
        return fn()
    finally:
        strategy.evaluate_strategy = old


def _sig(action="hold", confidence=70.0, reasons=None):
    return types.SimpleNamespace(action=action, confidence=confidence,
                                 reasons=reasons or ["test"])


def _pend(pair="WLD/USD", now=None):
    ts = float(now if now is not None else time.time())
    asset = pair.split("/")[0]
    w = {"pair": pair, "entry": 1.0, "added": _iso(ts), "size": 500.0,
         "last": 1.0, "high": 1.0}
    b._PENDING_BUY_POPUPS[pair] = {
        "pick_price": 1.0, "ref_price": 1.0, "epoch": ts, "armed_at": _iso(ts),
        "ts": _iso(ts), "popup_ts": _iso(ts), "popup_shown": True,
        "push_move_pct": 0.05, "max_pct": 0.10,
        "bridge_payload": {}, "size": 500.0,
    }
    return w


def _fake_buy_push_ok(text, **kw):
    ts = b._now_mst().isoformat()
    return {"ok": True, "confirmed": True, "push_ts": ts,
            "trade_key": "BUY:WLD-1", "delivery": "sent"}


def test_pre_buy_trend_gate():
    print("== 1. Pre-buy trend double-check ==")
    cfg = cfg_mod.TradingConfig()
    check("1.1 named setting pre_buy_trend_margin_pts default is 10.0",
          cfg.pre_buy_trend_margin_pts == 10.0
          and b.PRE_BUY_TREND_MARGIN_PTS == 10.0,
          cfg.pre_buy_trend_margin_pts)
    check("1.2 other churn settings have clear defaults",
          cfg.trend_exit_confirm_passes == 2
          and abs(cfg.trend_exit_confirm_min_gap_s - 45.0) < 1e-9
          and abs(cfg.anti_whipsaw_after_buy_s - 180.0) < 1e-9
          and abs(cfg.anti_whipsaw_same_cycle_s - 60.0) < 1e-9,
          (cfg.trend_exit_confirm_passes, cfg.trend_exit_confirm_min_gap_s,
           cfg.anti_whipsaw_after_buy_s, cfg.anti_whipsaw_same_cycle_s))

    ex = FakeEx()
    old_push = b._push_to_phone
    calls = []
    b._push_to_phone = lambda text, **kw: calls.append((text, kw)) or _fake_buy_push_ok(text, **kw)
    log = Cap()
    b.logger.addHandler(log)
    try:
        # 1a. Already broken: sell confidence 80 >= 50 bar.
        _reset_state()
        w = _pend()
        sig_broken = _sig("sell", 80.0, ["test bearish"])
        res = _with_strategy(sig_broken, lambda: b._fire_pending_buy(
            "WLD/USD", w, {}, live=1.01, exchange=ex, cfg=cfg))
        hist = b._PENDING_BUY_HISTORY[-1] if b._PENDING_BUY_HISTORY else {}
        line = next((x for x in log.lines if "skipped_trend_broken" in x), "")
        check("1.3 broken trend skips BUY push and returns skipped_trend_broken",
              res == "skipped_trend_broken" and not calls, (res, calls))
        check("1.4 skipped entry did NOT open (no entry/push_ts change)",
              "push_ts" not in w and float(w.get("entry")) == 1.0
              and "WLD/USD" not in b._PENDING_BUY_POPUPS, w)
        check("1.5 log says skipped_trend_broken with coin, margin, reason",
              "skipped_trend_broken" in line and "coin=WLD" in line
              and "margin=-30.0 pts" in line and "TREND BROKE" in line, line)
        check("1.6 history records skipped_trend_broken with coin/margin/reason",
              hist.get("delivery") == "skipped_trend_broken"
              and hist.get("coin") == "WLD"
              and hist.get("margin") == -30.0
              and "TREND BROKE" in str(hist.get("reason")), hist)

        # 1b. Near break: sell action but confidence 45, margin 5 <= 10.
        _reset_state()
        log.lines.clear()
        calls.clear()
        w = _pend()
        sig_near = _sig("sell", 45.0, ["test near bearish"])
        res = _with_strategy(sig_near, lambda: b._fire_pending_buy(
            "WLD/USD", w, {}, live=1.01, exchange=ex, cfg=cfg))
        line = next((x for x in log.lines if "skipped_trend_broken" in x), "")
        check("1.7 near trend break (sell 45, margin 5) skips push/entry",
              res == "skipped_trend_broken" and not calls and "push_ts" not in w,
              (res, calls))
        check("1.8 near-break log carries coin/margin/reason",
              "coin=WLD" in line and "margin=+5.0 pts" in line
              and "near trend break" in line, line)

        # 1c. Boundary: margin exactly 10 is still blocked; cfg override works.
        _reset_state()
        log.lines.clear()
        calls.clear()
        w = _pend()
        res = _with_strategy(_sig("sell", 40.0), lambda: b._fire_pending_buy(
            "WLD/USD", w, {}, live=1.01, exchange=ex, cfg=cfg))
        check("1.9 margin == 10.0 pts is blocked (full sell band)",
              res == "skipped_trend_broken" and not calls, res)
        _reset_state()
        log.lines.clear()
        calls.clear()
        w = _pend()
        cfg_small = types.SimpleNamespace(**{
            **cfg.__dict__, "pre_buy_trend_margin_pts": 5.0})
        res = _with_strategy(_sig("sell", 44.0), lambda: b._fire_pending_buy(
            "WLD/USD", w, {}, live=1.01, exchange=ex, cfg=cfg_small))
        check("1.10 cfg override margin 5 allows sell 44 (margin 6 > 5)",
              res == "pushed" and len(calls) == 1, (res, calls))

        # 1d. Healthy trend: BUY push fires and entry opens at push price.
        _reset_state()
        log.lines.clear()
        calls.clear()
        w = _pend()
        res = _with_strategy(_sig("hold", 75.0), lambda: b._fire_pending_buy(
            "WLD/USD", w, {}, live=1.01, exchange=ex, cfg=cfg))
        check("1.11 healthy trend allows the BUY push and opens entry",
              res == "pushed" and len(calls) == 1
              and abs(float(w.get("entry")) - 1.01) < 1e-9
              and bool(w.get("push_ts")) and w.get("added") == w.get("push_ts"),
              (res, calls, w))

        # 1e. Pending-pick path returns skipped_trend_broken and opens nothing.
        _reset_state()
        log.lines.clear()
        calls.clear()
        w = _pend()
        res = _with_strategy(_sig("sell", 80.0), lambda: b._pending_pick_tick(
            "WLD/USD", w, 1.01, exchange=ex, cfg=cfg))
        check("1.12 _pending_pick_tick returns skipped_trend_broken (no push/entry)",
              res == "skipped_trend_broken" and not calls
              and "push_ts" not in w and float(w.get("entry")) == 1.0, (res, w))
    finally:
        b._push_to_phone = old_push
        b.logger.removeHandler(log)


def test_two_check_confirm_helpers():
    print("== 2. Two-check trend confirmation (scanner/racer shared helper) ==")
    cfg = cfg_mod.TradingConfig()
    w = {"trade_id": "BUY:WLD-1000"}
    ch, ready = b._trend_confirm_update(
        w, True, 1000.0, reason="TREND BROKE — 80% bearish",
        trade_id="BUY:WLD-1000", cfg=cfg)
    check("2.1 first confirming pass stores count=1 and first pass time",
          ch and not ready and w.get("trend_confirm_count") == 1
          and w.get("trend_confirm_first_ts")
          and w.get("trend_confirm_first_epoch") == 1000.0
          and w.get("trend_confirm_reason").startswith("TREND BROKE"), w)
    ch, ready = b._trend_confirm_update(
        w, True, 1005.0, reason="TREND BROKE — 80% bearish",
        trade_id="BUY:WLD-1000", cfg=cfg)
    check("2.2 duplicate pass inside min gap does not count",
          not ch and not ready and w.get("trend_confirm_count") == 1, w)
    ch, ready = b._trend_confirm_update(
        w, True, 1060.0, reason="TREND BROKE — 80% bearish",
        trade_id="BUY:WLD-1000", cfg=cfg)
    check("2.3 second pass ~60s later confirms the trend exit",
          ch and ready and w.get("trend_confirm_count") == 2, w)
    first_ts = w.get("trend_confirm_first_ts")
    ch, ready = b._trend_confirm_update(
        w, False, 1120.0, trade_id="BUY:WLD-1000", cfg=cfg)
    left = [k for k in w if str(k).startswith("trend_confirm_")]
    check("2.4 a pass showing trend no longer broken resets the count",
          ch and not ready and not left, w)
    # Flicker: broken pass then healthy pass then broken pass -> count restarts 1
    b._trend_confirm_update(w, True, 1200.0, reason="TREND BROKE",
                            trade_id="BUY:WLD-1000", cfg=cfg)
    b._trend_confirm_update(w, False, 1260.0, trade_id="BUY:WLD-1000", cfg=cfg)
    ch, ready = b._trend_confirm_update(w, True, 1320.0, reason="TREND BROKE",
                                        trade_id="BUY:WLD-1000", cfg=cfg)
    check("2.5 single live-candle flicker cannot fire (count restarts at 1)",
          ch and not ready and w.get("trend_confirm_count") == 1, w)
    # Persistence through the watch file (restart does not lose first pass).
    _reset_state()
    w2 = {"trade_id": "BUY:WLD-2000", "entry": 1.0}
    b._trend_confirm_update(w2, True, 2000.0, reason="TREND BROKE",
                            trade_id="BUY:WLD-2000", cfg=cfg)
    b._save_contest_watch({"WLD/USD": w2})
    loaded = b._load_contest_watch().get("WLD/USD") or {}
    _saved_n = loaded.get("trend_confirm_count")
    _saved_first = loaded.get("trend_confirm_first_ts")
    ch, ready = b._trend_confirm_update(
        loaded, True, 2060.0, reason="TREND BROKE",
        trade_id="BUY:WLD-2000", cfg=cfg)
    check("2.6 restart keeps first pass from watch file and second fires",
          _saved_n == 1 and bool(_saved_first)
          and ch and ready and loaded.get("trend_confirm_count") == 2, loaded)

    # Scanner gate helper: confirm + anti-whipsaw window after confirmed BUY.
    _reset_state()
    base = 1_800_000_000.0
    w3 = {"trade_id": "BUY:WLD-3000", "push_ts": _iso(base)}
    tt = {"reason": "TREND BROKE — 80% bearish, past the 50% bar",
          "confidence": 80.0, "action": "sell"}
    d_ok = {"ok": True}
    r1 = b._scanner_trend_confirm(w3, "WLD/USD", tt, d_ok, cfg=cfg, now=base)
    r2 = b._scanner_trend_confirm(w3, "WLD/USD", tt, d_ok, cfg=cfg, now=base + 60.0)
    r3 = b._scanner_trend_confirm(w3, "WLD/USD", tt, d_ok, cfg=cfg, now=base + 181.0)
    check("2.7 scanner gate waits for 2 passes, then holds inside 180s BUY window",
          r1["action"] == "confirm" and r2["action"] == "hold"
          and r2["remaining_s"] == 120.0
          and r3["action"] == "exit", (r1, r2, r3))
    check("2.8 scanner gate leaves read failure unchanged (count kept)",
          b._scanner_trend_confirm(
              w3, "WLD/USD", None, {"ok": False, "error": "boom"},
              cfg=cfg, now=base + 240.0)["changed"] is False, w3)
    check("2.9 scanner gate resets on no-break pass",
          b._scanner_trend_confirm(
              w3, "WLD/USD", None, {"ok": True}, cfg=cfg,
              now=base + 300.0)["action"] == "reset"
          and "trend_confirm_count" not in w3, w3)
    check("2.10 config setting trend_exit_confirm_passes=2 and hard stops are "
          "not routed through the confirm helper in scanner/racer source",
          cfg.trend_exit_confirm_passes == 2
          and "trend_turn_exit(exchange, pair, live, cfg=cfg, diag=_tt_diag)"
          in open(b.__file__, encoding="utf-8").read()
          and "if rem > 1e-9 and lo <= stop_px:" in
          open(Path(b.__file__).with_name("racer_live.py"),
               encoding="utf-8").read())


def test_anti_whipsaw_push_path():
    print("== 3. Same-coin anti-whipsaw guard on the shared push path ==")
    _reset_state()
    old_send = b._send_ntfy
    old_topic = b._push_topic
    old_charter = b._charter_push
    old_journal = b.popup_journal
    sent = []
    b._push_topic = lambda: "test-topic"
    b._charter_push = lambda event: False
    b.popup_journal = lambda *a, **k: None
    b._send_ntfy = lambda text, prio, attempt, **kw: (sent.append(str(text)) or True)
    try:
        # Confirmed BUY push first (sets trade_ids.json pushed_at).
        r_buy = b._push_to_phone(
            "Buy WLD Now — $100\nwhy: test", pair="WLD/USD",
            signal_side="buy", keep_text=True)
        check("3.1 setup: confirmed BUY push goes out",
              bool(r_buy.get("confirmed")) and len(sent) == 1, r_buy)

        # Trend-only GET OUT inside 180s -> held back, no send, no close.
        sent.clear()
        r_trend = b._push_to_phone(
            "GET OUT NOW — Sell WLD!\nWHY: TREND BROKE — 80% bearish, past the 50% bar",
            pair="WLD/USD", signal_side="exit", keep_text=True)
        check("3.2 trend-only GET OUT inside 180s after BUY is held back",
              r_trend.get("skipped") == "anti_whipsaw" and not sent
              and "trend-only GET OUT" in str(r_trend.get("reason")), r_trend)

        # Hard stop inside the same 180s window -> immediate, zero delay.
        r_stop = b._push_to_phone(
            "GET OUT NOW — Sell WLD!\nWHY: STOPPED OUT — down $50 (the stop is -$50). The trade failed — get out, wait for the next one.",
            pair="WLD/USD", signal_side="exit", keep_text=True)
        check("3.3 hard stop inside 180s window goes out immediately",
              bool(r_stop.get("confirmed")) and len(sent) == 1
              and r_stop.get("kind") == "exit", r_stop)

        # After the window: trend-only GET OUT is allowed.
        _reset_state()
        b._send_ntfy = lambda text, prio, attempt, **kw: (sent.append(str(text)) or True)
        sent.clear()
        r_buy2 = b._push_to_phone(
            "Buy WLD Now — $100\nwhy: test", pair="WLD/USD",
            signal_side="buy", keep_text=True)
        old_iso = datetime.fromtimestamp(time.time() - 200.0).isoformat()
        b._trade_open_load()
        b._TRADE_OPEN["BUY:WLD"]["pushed_at"] = old_iso
        b._trade_open_save()
        r_trend2 = b._push_to_phone(
            "GET OUT NOW — Sell WLD!\nWHY: TREND BROKE — 80% bearish, past the 50% bar",
            pair="WLD/USD", signal_side="exit", keep_text=True)
        check("3.4 trend-only GET OUT is allowed after the 180s window",
              bool(r_trend2.get("confirmed")) and len(sent) == 2,
              (r_buy2, r_trend2, sent))

        # BUY push inside 60s after a trend-only GET OUT -> held back.
        _reset_state()
        sent.clear()
        now = time.time()
        key = "BUY:WLD-9000|exit-trend"
        b._PUSH_SENT[key] = now
        b._push_sent_save()
        r_after = b._push_to_phone(
            "Buy WLD Now — $100\nwhy: test", pair="WLD/USD",
            signal_side="buy", keep_text=True)
        check("3.5 BUY push right after a trend-only GET OUT is held back",
              r_after.get("skipped") == "anti_whipsaw" and not sent
              and "trend-only GET OUT push" in str(r_after.get("reason")),
              r_after)
        b._PUSH_SENT.clear()
        (_TD / "push_sent.json").write_text(
            json.dumps({key: now - 61.0}), encoding="utf-8")
        r_later = b._push_to_phone(
            "Buy WLD Now — $100\nwhy: test", pair="WLD/USD",
            signal_side="buy", keep_text=True)
        check("3.6 BUY push is allowed once the 60s same-cycle window passes",
              bool(r_later.get("confirmed")) and len(sent) == 1, r_later)
    finally:
        b._send_ntfy = old_send
        b._push_topic = old_topic
        b._charter_push = old_charter
        b.popup_journal = old_journal


def test_racer_confirm_and_hold_integration():
    print("== 4. Racer _advance_open uses 2-check confirm + anti-whipsaw ==")
    setting = {"goal": 0.02, "stop": 0.015, "hold": 180,
               "params": {"mins": 24, "mv": 0.025}, "plan": []}
    T = 1_800_000_000

    def _pos(trade_id, **extra):
        p = {"pair": "PENGU/USD", "entry_ts": T, "entry_price": 1.0,
             "notional": 1000.0, "remaining_frac": 1.0,
             "steps_done": [], "exit_legs": [],
             "trade_id": trade_id, "stay_close": True,
             "buy_push_queued": True, "last_bar_ts": T,
             "setting": dict(setting)}
        p.update(extra)
        return p

    def _bar(ts, px=1.005):
        return (ts, 1.0, 1.021, 0.999, px, 10.0)

    fx = FakeEx()
    _reset_state()
    pos = _pos(f"BUY:PENGU-{T}")
    state = {"open": [pos], "push_queue": [], "plan_announced": True}
    # Pass 1 broken -> stays open, count=1.
    _with_strategy(_sig("sell", 80.0), lambda: rl._advance_open(
        state, setting, {"PENGU/USD": _bar(T + 60)}, T + 60,
        T + 60 + 61, trend_exchange=fx))
    check("4.1 racer first TREND BROKE pass keeps position open (count=1)",
          len(state["open"]) == 1 and state["open"][0].get("trend_confirm_count") == 1
          and bool(state["open"][0].get("trend_confirm_first_ts"))
          and not state["open"][0].get("exit_legs")
          and not state["push_queue"], state)
    # Next pass healthy -> count reset.
    _with_strategy(_sig("hold", 60.0), lambda: rl._advance_open(
        state, setting, {"PENGU/USD": _bar(T + 120)}, T + 120,
        T + 120 + 61, trend_exchange=fx))
    p = state["open"][0]
    check("4.2 racer no-break pass resets the confirmation count",
          len(state["open"]) == 1
          and not any(str(k).startswith("trend_confirm_")
                      for k in p) and not state["push_queue"], p)
    # Broken again -> count restarts at 1, no exit.
    _with_strategy(_sig("sell", 80.0), lambda: rl._advance_open(
        state, setting, {"PENGU/USD": _bar(T + 180)}, T + 180,
        T + 180 + 61, trend_exchange=fx))
    p = state["open"][0]
    check("4.3 racer single flicker restarts count at 1, no exit",
          len(state["open"]) == 1 and p.get("trend_confirm_count") == 1
          and not state["push_queue"], p)
    # Confirmed (second pass) but confirmed BUY push inside 180s -> hold.
    _reset_state()
    now = T + 240 + 61
    tid = f"BUY:PENGU-{T}"
    p2 = _pos(tid, trend_confirm_count=1,
              trend_confirm_first_ts=rl._now_iso(now - 60),
              trend_confirm_first_epoch=now - 60,
              trend_confirm_last_epoch=now - 60,
              trend_confirm_reason="TREND BROKE", trend_confirm_trade=tid)
    b._TRADE_OPEN["BUY:PENGU"] = {"id": tid, "ts": T,
                                    "pushed": True,
                                    "pushed_id": tid,
                                    "pushed_at": rl._now_iso(now)}
    b._trade_open_save()
    state2 = {"open": [p2], "push_queue": [], "plan_announced": True}
    _with_strategy(_sig("sell", 80.0), lambda: rl._advance_open(
        state2, setting, {"PENGU/USD": _bar(T + 240)}, T + 240, now,
        trend_exchange=fx))
    check("4.4 racer confirmed trend exit holds inside 180s after BUY",
          len(state2["open"]) == 1 and not state2["open"][0].get("exit_legs")
          and not state2["push_queue"], (state2))


if __name__ == "__main__":
    test_pre_buy_trend_gate()
    test_two_check_confirm_helpers()
    test_anti_whipsaw_push_path()
    test_racer_confirm_and_hold_integration()
    if FAILS:
        print(f"RESULT: {len(FAILS)} FAILED -> {FAILS}")
        raise SystemExit(1)
    print("RESULT: ALL PASS")
