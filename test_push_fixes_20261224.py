"""test_push_fixes_20261224.py — two live push-bug fixes (Dec 24 audit).

Bug 1: the phone push coin gate used a 13-coin list in scout_push.py.
       Now every contest-coin check uses ONE shared list built from the
       54-pair Kraken Funded contest list in config.TradingConfig.trading_pairs.
       PENGU/USD is a contest coin, so it may push. A coin outside the 54
       (PEPE/USD) still never pushes. The 13-coin fast lane in collect_1m.py
       stays as the scanning priority and is not the push gate.

Bug 2: an exit push could go out with no matching sent Buy push:
       an old record with no buy-push flag passed the gate, and the flag was
       reused per coin for 6 hours. Now an exit push needs a sent Buy push
       for that exact trade id. A trade with no sent buy push gets no exit
       push; the exit is recorded with phone_skipped = "no_buy_push".

No real phone push is sent. All runtime stores are in a temp folder.
Run: python test_push_fixes_20261224.py
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TD = Path(tempfile.mkdtemp(prefix="push_fixes_"))
for _k, _f in (("SCOUT_RUNTIME_DIR", ""),
               ("SCOUT_PUSH_RESULTS_FILE", "push_results.jsonl"),
               ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
               ("SCOUT_TRADE_OPEN_FILE", "trade_ids.json"),
               ("SCOUT_PENDING_BUYS_FILE", "pending.json"),
               ("SCOUT_NOTICES_FILE", "notices.jsonl"),
               ("SCOUT_POPUPS_FILE", "popups.jsonl"),
               ("SCOUT_TRADE_LEDGER_FILE", "ledger.jsonl")):
    os.environ[_k] = str(TD / _f) if _f else str(TD)

import background_scanner as b
import scout_push as sp
from config import TradingConfig

FAILS = []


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


CALLS = []


def fake_urlopen(req, timeout=None):
    CALLS.append(req)
    return Resp()


b.PUSH_RESULTS_FILE = str(TD / "push_results.jsonl")
b.PUSH_SENT_FILE = str(TD / "push_sent.json")
b.TRADE_OPEN_FILE = str(TD / "trade_ids.json")
b._PENDING_BUY_STATE_FILE = str(TD / "pending.json")
urllib.request.urlopen = fake_urlopen
b._push_topic = lambda: "test-topic"
b._charter_push = lambda event: False
b._popup_box = lambda *a, **k: None
b.popup_journal = lambda *a, **k: None

RESULT_LOG = TD / "push_results.jsonl"


def reset():
    CALLS.clear()
    RESULT_LOG.write_text("", encoding="utf-8")
    b._push_state["text"] = ""
    b._push_state["ts"] = 0.0
    b._PUSH_PAIR_STATE.clear()
    b._PUSH_SENT.clear()
    b._PUSH_SENT_LOADED["done"] = True
    b._TRADE_OPEN.clear()
    b._TRADE_OPEN_LOADED["done"] = True
    b._PENDING_BUY_POPUPS.clear()
    b._push_retry_q.clear()
    Path(b.PUSH_SENT_FILE).unlink(missing_ok=True)
    Path(b.TRADE_OPEN_FILE).unlink(missing_ok=True)
    b._TRADE_OPEN_LOADED["done"] = True


def rows():
    return [json.loads(x) for x in
            RESULT_LOG.read_text(encoding="utf-8").splitlines() if x.strip()]


def bug1():
    cfg_pairs = list(TradingConfig().trading_pairs)
    check("B1.1 contest coins come from the config trading_pairs list",
          list(sp.CONTEST_PAIRS) == cfg_pairs and len(cfg_pairs) == 54
          and len(sp.CONTEST_COINS) == 54,
          (len(sp.CONTEST_PAIRS), len(sp.CONTEST_COINS)))
    check("B1.2 PENGU/USD is a contest coin and passes the push coin gate",
          sp.is_contest_coin("PENGU/USD") and sp.is_contest_coin("PENGUUSD")
          and b._is_contest_push_coin("PENGU")
          and b._is_contest_push_coin("PENGUUSD"))
    check("B1.3 every direct contest pair passes the push coin gate",
          all(b._is_contest_push_coin(p) for p in cfg_pairs))
    check("B1.4 a coin outside the 54 fails the push coin gate",
          not sp.is_contest_coin("PEPE/USD")
          and not b._is_contest_push_coin("PEPE"))
    check("B1.5 scanner gate uses scout_push's shared list, not a second list",
          "_is_contest_push_coin" in (ROOT / "background_scanner.py").read_text(
              encoding="utf-8")
          and "is_contest_coin(coin)" in (ROOT / "background_scanner.py").read_text(
              encoding="utf-8"))
    # PENGU live buy push reaches the phone now.
    reset()
    res = b._push_to_phone("Buy PENGU Now", title="Scout Pro", signal_side="buy")
    check("B1.6 PENGU live buy push sends one phone push",
          len(CALLS) == 1 and res.get("ok") is True, res)
    # PENGU live exit push sends after its sent buy push.
    res = b._push_to_phone("GET OUT NOW — Sell PENGU!\nWHY: test stop",
                           title="Scout Pro", signal_side="exit")
    check("B1.7 PENGU live exit push sends after its buy push",
          len(CALLS) == 2 and res.get("ok") is True, res)
    # Non-contest coin still never pushes.
    reset()
    res = b._push_to_phone("Buy PEPE Now", title="Scout Pro", signal_side="buy")
    check("B1.8 non-contest coin PEPE still sends no phone push",
          len(CALLS) == 0 and res.get("skipped") == "not_contest_coin", res)
    # The 13-coin fast lane stays in collect_1m.py for scanning priority.
    src = (ROOT / "collect_1m.py").read_text(encoding="utf-8")
    check("B1.9 13-coin fast lane stays in collect_1m.py",
          "CONTEST_13" in src and "FAST_NAMES" in src
          and len(sp.CONTEST_COINS) == 54)


def bug2():
    now = time.time()
    # 2a. An old trade record with no buy-push flag: no exit push.
    reset()
    b._trade_open_load()
    b.TRADE_OPEN_FILE = str(TD / "trade_ids.json")
    b._TRADE_OPEN["BUY:SOL"] = {"id": "BUY:SOL-OLD-1", "ts": now - 3600,
                                "entry": 60.0}   # no "pushed" key at all
    b._TRADE_OPEN_LOADED["done"] = True
    res = b._push_to_phone("GET OUT NOW — Sell SOL!\nWHY: old trade",
                           title="Scout Pro", signal_side="exit")
    last = rows()[-1]
    check("B2.1 old trade with no buy-push flag sends no exit push",
          len(CALLS) == 0 and res.get("skipped") == "no_buy_push", res)
    check("B2.2 the held exit is recorded as no_buy_push",
          last["sent"] is False and last["phone_skipped"] == "no_buy_push",
          last)

    # 2b. No trade record at all: no exit push.
    reset()
    res = b._push_to_phone("GET OUT NOW — Sell SOL!\nWHY: no record",
                           title="Scout Pro", signal_side="exit")
    check("B2.3 exit with no trade record sends no exit push",
          len(CALLS) == 0 and res.get("skipped") == "no_buy_push", res)

    # 2c. A sent buy for trade 1, then a repeat Buy on the same coin that
    #     fails to send: trade 2's exit must stay quiet (no flag reuse).
    reset()

    def failing_send(text, prio, attempt, tag=None, attach_path=None,
                     title=None, kind="other", trade_key=None, **kw):
        CALLS.append({"text": str(text), "kind": kind, "trade_key": trade_key,
                      "failed": True})
        b._LAST_TRADE_KEY["k"] = trade_key
        b._record_push_result(kind, False, 500, "HTTP 500", attempt, title,
                              trade_key=trade_key)
        return False

    real_send = b._send_ntfy
    try:
        # Trade 1: buy push lands.
        res = b._push_to_phone("Buy SOL Now", title="Scout Pro", signal_side="buy")
        rec1 = dict(b._TRADE_OPEN.get("BUY:SOL") or {})
        check("B2.4 trade 1 buy push sends and is stamped for its own id",
              res.get("ok") is True and rec1.get("pushed") is True
              and rec1.get("pushed_id") == rec1.get("id"), rec1)
        tid1 = str(rec1.get("id"))
        # Trade 2 on the same coin, 20 minutes later, via the racer hook
        # (fresh record id, pushed False). Its buy push FAILS to send.
        b._send_ntfy = failing_send
        reset_sent = Path(b.PUSH_SENT_FILE).unlink(missing_ok=True)
        reset_sent
        b._PUSH_SENT.clear()
        b._push_state["text"] = ""
        b._push_state["ts"] = 0.0
        b._PUSH_PAIR_STATE.clear()
        tid2 = f"BUY:SOL-{int(now) + 1}"
        b.racer_trade_open("SOL/USD", tid2, 61.0, ts=now + 1)
        rec2 = dict(b._TRADE_OPEN.get("BUY:SOL") or {})
        check("B2.5 trade 2 opens a fresh record with pushed False",
              rec2.get("id") == tid2 and rec2.get("pushed") is False
              and tid2 != tid1, rec2)
        res2 = b._push_to_phone("Buy SOL Now", title="Scout Pro",
                                signal_side="buy", trade_key=tid2)
        check("B2.6 trade 2 buy push failed to send",
              res2.get("ok") is not True, res2)
        CALLS.clear()
        res3 = b._push_to_phone(
            "GET OUT NOW — Sell SOL!\nWHY: stop hit",
            title="Scout Pro", signal_side="exit", trade_key=f"{tid2}|stop")
        last3 = rows()[-1]
        check("B2.7 trade 2 exit sends no push after its buy failed",
              len(CALLS) == 0 and res3.get("skipped") == "no_buy_push", res3)
        check("B2.8 trade 2 exit is recorded as no_buy_push",
              last3["phone_skipped"] == "no_buy_push" and last3["sent"] is False,
              last3)
    finally:
        b._send_ntfy = real_send

    # 2d. The sent buy flag for trade 1 cannot unlock an exit for trade 2.
    reset()
    b._trade_open_load()
    b._TRADE_OPEN["BUY:SOL"] = {"id": "BUY:SOL-NEW", "ts": now - 60,
                                "pushed": False}
    b._TRADE_OPEN_LOADED["done"] = True
    gate = b._exit_push_gate("SELL:SOL", "BUY:SOL-OLD|stop")
    check("B2.9 exit trade id must match the record's trade id",
          gate == "no_buy_push", gate)

    # 2e. A flag stamped for a different trade id is refused.
    reset()
    b._trade_open_load()
    b._TRADE_OPEN["BUY:SOL"] = {"id": "BUY:SOL-2", "ts": now - 60,
                                "pushed": True, "pushed_id": "BUY:SOL-1",
                                "pushed_at": "2026-12-24T00:00:00-07:00"}
    b._TRADE_OPEN_LOADED["done"] = True
    gate = b._exit_push_gate("SELL:SOL", "BUY:SOL-2|stop")
    check("B2.10 flag stamped for another trade id is refused",
          gate == "no_buy_push", gate)

    # 2f. Matching trade id + sent stamp (new pushed_id or legacy pushed_at)
    #     still lets the exit push through.
    for label, rec in (
            ("pushed_id", {"id": "BUY:SOL-2", "ts": now - 60, "pushed": True,
                           "pushed_id": "BUY:SOL-2",
                           "pushed_at": "2026-12-24T00:00:00-07:00"}),
            ("legacy pushed_at", {"id": "BUY:SOL-2", "ts": now - 60,
                                  "pushed": True,
                                  "pushed_at": "2026-12-24T00:00:00-07:00"})):
        reset()
        b._trade_open_load()
        b._TRADE_OPEN["BUY:SOL"] = dict(rec)
        b._TRADE_OPEN_LOADED["done"] = True
        res = b._push_to_phone(
            "GET OUT NOW — Sell SOL!\nWHY: stop hit",
            title="Scout Pro", signal_side="exit", trade_key="BUY:SOL-2|stop")
        check(f"B2.11 matching sent buy ({label}) lets the exit push send",
              len(CALLS) == 1 and res.get("ok") is True, res)

    # 2g. A legacy pushed True flag with no send stamp is refused.
    reset()
    b._trade_open_load()
    b._TRADE_OPEN["BUY:SOL"] = {"id": "BUY:SOL-3", "ts": now - 60,
                                "pushed": True}
    b._TRADE_OPEN_LOADED["done"] = True
    gate = b._exit_push_gate("SELL:SOL", "BUY:SOL-3|stop")
    check("B2.12 pushed True with no send stamp is refused",
          gate == "no_buy_push", gate)


def main():
    bug1()
    bug2()
    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
