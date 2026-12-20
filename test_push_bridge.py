"""One path for phone push and bridge BUY row (Dec 15).

Hermetic: temp bridge DB, temp push state, stubbed ntfy, no phone, no order.
Run: .venv\\Scripts\\python.exe -X utf8 test_push_bridge.py
"""
import json
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import background_scanner as b
import signal_bridge as sb

checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail and not ok else ""))


tmp = Path(tempfile.mkdtemp(prefix="push_bridge_test_"))
saved = {
    "DB_PATH": sb.DB_PATH,
    "KILL": sb.KILL_SWITCH_FILE,
    "PUSH_RESULTS_FILE": b.PUSH_RESULTS_FILE,
    "PUSH_SENT_FILE": b.PUSH_SENT_FILE,
    "TRADE_OPEN_FILE": b.TRADE_OPEN_FILE,
    "PENDING_FILE": b._PENDING_BUY_STATE_FILE,
    "popup": b._popup_box,
    "journal": b.popup_journal,
    "send_ntfy": b._send_ntfy,
    "charter": b._charter_push,
    "topic": b._push_topic,
    "quiet": b.quiet_notice,
}
ledger_mod = sys.modules.get("scout_trade_ledger")
calls = []
send_ok = {"value": True}


def fake_ntfy(text, prio, attempt, tag=None, attach_path=None, title=None,
              kind="other", trade_key=None, **kw):
    calls.append({"text": str(text), "kind": kind, "title": title,
                  "trade_key": trade_key, "attempt": attempt})
    b._LAST_TRADE_KEY["k"] = trade_key
    b._record_push_result(kind, send_ok["value"], 200 if send_ok["value"] else 500,
                          None if send_ok["value"] else "stub failure",
                          attempt, title, trade_key=trade_key)
    return send_ok["value"]


def reset_push():
    b._push_state["text"] = ""
    b._push_state["ts"] = 0.0
    b._PUSH_PAIR_STATE.clear()
    b._PUSH_SENT.clear()
    b._PUSH_SENT_LOADED["done"] = True
    b._TRADE_OPEN.clear()
    b._TRADE_OPEN_LOADED["done"] = True
    b._PENDING_BUY_POPUPS.clear()
    b._PENDING_BUY_HISTORY.clear()
    b._push_retry_q.clear()
    calls.clear()


def payload():
    return {
        "confidence": 80.0, "entry_price": 100.0, "stop_loss": 97.0,
        "take_profit": 104.0, "risk_reward": 2.0, "position_size_usd": 100.0,
        "reasons": ["BREAKOUT test move"], "source": "scout_auto",
        "tide_state": "RISING", "tide_pct": 55.0,
    }


def bridge_rows():
    with sb._get_db() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM signals ORDER BY timestamp").fetchall()]


try:
    sb.DB_PATH = tmp / "signals.db"
    sb.KILL_SWITCH_FILE = tmp / "kill_switch.lock"
    sb.init_db()
    b.PUSH_RESULTS_FILE = str(tmp / "push_results.jsonl")
    b.PUSH_SENT_FILE = str(tmp / "push_sent.json")
    b.TRADE_OPEN_FILE = str(tmp / "trade_ids.json")
    b._PENDING_BUY_STATE_FILE = str(tmp / "pending.json")
    b._popup_box = lambda title, msg: None
    b.popup_journal = lambda *a, **k: None
    b._send_ntfy = fake_ntfy
    b._charter_push = lambda event: False
    b._push_topic = lambda: "test-topic-not-sent"
    b.quiet_notice = lambda *a, **k: None
    fake_ledger = types.ModuleType("scout_trade_ledger")
    fake_ledger.live_context = lambda: {}
    fake_ledger.record_push = lambda **k: None
    sys.modules["scout_trade_ledger"] = fake_ledger

    now = b._now_mst()
    stamp = {"profit_ts": now.isoformat(), "profit_pnl_usd": 1.0}
    w = {"entry": 100.0, "size": 100.0,
         "added": (now - __import__("datetime").timedelta(minutes=5)).isoformat()}

    # ── 1. successful buy push writes the bridge row with the same trade key ──
    reset_push()
    ok = b._hold_buy_popup("SOL/USD", "BUY NOW - SOL", "BUY SOL\nWHY: test",
                           "Buy SOL!", ref_price=100.0, size=100.0,
                           estimate_text="ESTIMATE ~$100",
                           rules=["BREAKOUT test move"], bridge_payload=payload())
    assert ok
    b._fire_pending_buy("SOL/USD", w, stamp, 100.0)
    rows = bridge_rows()
    check("1.1 confirmed buy push writes exactly one bridge BUY row", len(rows) == 1, rows)
    if rows:
        r = rows[0]
        tk = (b._TRADE_OPEN.get("BUY:SOL") or {}).get("id")
        check("1.2 bridge row carries the confirmed push_ts", r["push_ts"] == w.get("push_ts"), r.get("push_ts"))
        check("1.3 phone push and bridge row share one trade_key",
              r["trade_key"] == tk == calls[0]["trade_key"],
              (r.get("trade_key"), tk, calls[0].get("trade_key")))
        check("1.4 bridge timestamp is the confirmed push time", r["timestamp"] == w.get("push_ts"))
        check("1.5 no bridge write happened before confirmation (status still pending)", r["status"] == "pending")

    # ── 2. failed buy push writes NO bridge row; retry writes it when confirmed ──
    with sb._get_db() as conn:
        conn.execute("DELETE FROM signals")
        conn.commit()
    reset_push()
    send_ok["value"] = False
    w2 = {"entry": 50.0, "size": 100.0,
          "added": (now - __import__("datetime").timedelta(minutes=5)).isoformat()}
    ok = b._hold_buy_popup("ETH/USD", "BUY NOW - ETH", "BUY ETH\nWHY: test",
                           "Buy ETH!", ref_price=50.0, size=100.0,
                           estimate_text="ESTIMATE ~$100",
                           rules=["BREAKOUT test move"], bridge_payload=payload())
    assert ok
    b._fire_pending_buy("ETH/USD", w2, stamp, 50.0)
    rows = bridge_rows()
    check("2.1 failed buy push writes NO bridge row", len(rows) == 0, rows)
    check("2.2 failed buy push is queued for retry with payload",
          len(b._push_retry_q) == 1 and b._push_retry_q[0].get("pair") == "ETH/USD",
          b._push_retry_q)
    check("2.3 watch row has no push_ts before confirmation", "push_ts" not in w2, w2)
    first_key = calls[0]["trade_key"]
    send_ok["value"] = True
    b._push_retry_q[0]["due"] = 0
    b._process_push_retries()
    rows = bridge_rows()
    check("2.4 confirmed retry writes the bridge row", len(rows) == 1, rows)
    if rows:
        r = rows[0]
        retry_key = calls[-1]["trade_key"]
        check("2.5 retry reuses one trade_key for push and bridge",
              r["trade_key"] == retry_key == first_key,
              (r.get("trade_key"), retry_key, first_key))
        check("2.6 retry row uses the confirmed retry push time",
              r["push_ts"] == w2.get("push_ts") and r["push_ts"] is not None,
              (r.get("push_ts"), w2.get("push_ts")))
        check("2.7 retry bridge timestamp equals push_ts", r["timestamp"] == r["push_ts"])
finally:
    sb.DB_PATH = saved["DB_PATH"]
    sb.KILL_SWITCH_FILE = saved["KILL"]
    b.PUSH_RESULTS_FILE = saved["PUSH_RESULTS_FILE"]
    b.PUSH_SENT_FILE = saved["PUSH_SENT_FILE"]
    b.TRADE_OPEN_FILE = saved["TRADE_OPEN_FILE"]
    b._PENDING_BUY_STATE_FILE = saved["PENDING_FILE"]
    b._popup_box = saved["popup"]
    b.popup_journal = saved["journal"]
    b._send_ntfy = saved["send_ntfy"]
    b._charter_push = saved["charter"]
    b._push_topic = saved["topic"]
    b.quiet_notice = saved["quiet"]
    if ledger_mod is None:
        sys.modules.pop("scout_trade_ledger", None)
    else:
        sys.modules["scout_trade_ledger"] = ledger_mod
    shutil.rmtree(tmp, ignore_errors=True)

fails = [c for c in checks if not c[1]]
print(f"\nRESULT: {len(checks) - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
