"""test_pro_push_gate.py — Scout Pro: no buy push, no exit push.

Two trades are built from the stored 1-minute prices (ohlcv_cache.db, read only):

  A) a trade that reaches +$0.10 net: one buy push goes out, its text carries the
     coin, the entry, the size, the stop and the rule that fired; the exit after
     it sends.
  B) a trade that never reaches +$0.10: no buy push, and no exit push either —
     the exit is still written to the push record with phone_skipped
     "no_buy_push".

The test never calls ntfy: the send is stubbed and the record files point at a
temp folder, so the live log and the live scanner state are not touched.
Run: python test_pro_push_gate.py
"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.gettempdir()) / "pro_push_gate"
TMP.mkdir(parents=True, exist_ok=True)
_ENV = Path(tempfile.mkdtemp(prefix="pro_push_gate_env_"))
for _k, _f in (("SCOUT_RUNTIME_DIR", ""),
               ("SCOUT_PUSH_RESULTS_FILE", "push_results.jsonl"),
               ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
               ("SCOUT_TRADE_OPEN_FILE", "trade_ids.json"),
               ("SCOUT_PENDING_BUYS_FILE", "pending.json"),
               ("SCOUT_NOTICES_FILE", "notices.jsonl"),
               ("SCOUT_POPUPS_FILE", "popups.jsonl"),
               ("SCOUT_TRADE_LEDGER_FILE", "ledger.jsonl"),
               ("SCOUT_CONTEST_ACCOUNT_FILE", "contest_account.json"),
               ("SCOUT_CONTEST_TRADES_FILE", "contest_trades.jsonl")):
    os.environ[_k] = str(_ENV / _f) if _f else str(_ENV)
(_ENV / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
    "contest_id": "test-contest", "updated_at": "2026-12-27T00:00:00-07:00",
}), encoding="utf-8")
(_ENV / "contest_trades.jsonl").write_text("", encoding="utf-8")

import background_scanner as b
import contest_account as ca
import spread_book as sb


def last_close(pair: str) -> float:
    db = TMP / "ohlcv_cache.db"
    con = sqlite3.connect(db)
    try:
        con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
                    "open real, high real, low real, close real, volume real)")
        if not con.execute("select 1 from ohlcv1m where pair=? limit 1",
                           (pair,)).fetchone():
            con.execute("insert into ohlcv1m values (?,?,?,?,?,?,?)",
                        (pair, 1800000000, 100.0, 100.0, 100.0, 100.0, 10.0))
            con.commit()
        row = con.execute("select close from ohlcv1m where pair=? "
                          "order by ts desc limit 1", (pair,)).fetchone()
    finally:
        con.close()
    assert row, f"no stored price for {pair}"
    return float(row[0])


def reset() -> None:
    """A fresh day for the push machinery: no throttle, no claims, no rows."""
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


def main():
    _old_cwd = os.getcwd()
    os.chdir(TMP)
    results = TMP / "push_results.jsonl"
    results.write_text("", encoding="utf-8")
    calls = []

    def fake_ntfy(text, prio, attempt, tag=None, attach_path=None,
                  title=None, kind="other", trade_key=None, **kw):
        calls.append({"text": str(text), "title": title, "kind": kind,
                      "trade_key": trade_key})
        b._LAST_TRADE_KEY["k"] = trade_key
        b._record_push_result(kind, True, 200, None, attempt, title,
                              trade_key=trade_key)
        return True

    # nothing here may reach the phone or the user's desktop
    b._send_ntfy = fake_ntfy
    b._charter_push = lambda event: False
    b._push_topic = lambda: "test-topic-not-sent"
    b._popup_box = lambda title, message: None
    b.popup_journal = lambda *a, **k: None
    b.PUSH_RESULTS_FILE = str(results)
    b.PUSH_SENT_FILE = str(TMP / "push_sent.json")
    b.TRADE_OPEN_FILE = str(TMP / "trade_ids.json")
    b._PENDING_BUY_STATE_FILE = str(TMP / "pending.json")
    Path(b.PUSH_SENT_FILE).unlink(missing_ok=True)
    Path(b.TRADE_OPEN_FILE).unlink(missing_ok=True)

    now = time.time()
    size = 1000.0

    # ── A: a trade that reaches the tier figure ────────────────────────
    reset()
    pair_a = "SOL/USD"
    entry_a = last_close("SOLUSD")
    cost_a = size * sb.round_trip(pair_a, 0.08) / 100.0
    live_a = entry_a * (1.0 + (0.10 + cost_a) / size)
    gross_a, cost_a_chk, net_a = ca.pnl_net_usd(entry_a, live_a, size, pair_a)
    print(f"A: {pair_a} entry {entry_a:.4f} -> {live_a:.4f} | gross "
          f"${gross_a:+.4f} - cost ${cost_a_chk:.4f} = net ${net_a:+.4f}")
    assert net_a >= 0.10, "the priced move must reach the tier figure"
    assert abs(net_a - (gross_a - cost_a_chk)) < 1e-9
    assert net_a < gross_a, "the figure must be net, not gross"

    w_a = {"entry": entry_a, "size": size,
           "added": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now - 300))}
    assert b._hold_buy_popup(pair_a, "BUY NOW - SOL", "BUY SOL\nWHY: x", "Buy SOL!",
                             ref_price=entry_a, size=size,
                             estimate_text="ESTIMATE ~$1,000",
                             rules=["🔥 BREAKOUT — breakout — +2.1% move with 3.4x volume",
                                    "Regime: trend (volatility rank 40/100)"])
    stamp = b._scout_pro_profit_stamp(w_a, pair_a, live_a)
    assert stamp and float(stamp["profit_pnl_usd"]) >= 0.10, stamp
    print(f"   bar ${b._scout_push_usd():.2f} | stamped net "
          f"${float(stamp['profit_pnl_usd']):.2f}")
    b._fire_pending_buy(pair_a, w_a, stamp, live_a)
    assert len(calls) == 1, f"exactly one buy push, got {len(calls)}"
    buy = calls[0]
    print("   buy push -> " + json.dumps(buy["text"]))
    assert buy["kind"] == "entry" and buy["title"] == "Scout Pro"
    low = buy["text"].lower()
    assert low.startswith("buy sol now"), buy["text"]
    assert "why:" in low and "breakout" in low and "spread" in low
    assert "3.4x volume" in buy["text"], "the move size and volume must ride along"
    rec = b._TRADE_OPEN.get("BUY:SOL") or {}
    assert rec.get("pushed") is True, rec

    b._push_to_phone(f"GET OUT NOW — Sell SOL!\nWHY: the stop was hit",
                     title="Scout Pro")
    assert len(calls) == 2, f"the exit after a buy push must send, got {len(calls)}"
    exit_text = calls[1]["text"]
    assert exit_text.upper().startswith("GET OUT NOW"), exit_text
    assert "why:" in exit_text.lower() and "goal +" in exit_text.lower()
    assert "hold limit" in exit_text.lower(), exit_text
    print("   exit push -> " + json.dumps(exit_text))
    print("PASS A: buy push with reasons, then the exit push")

    # ── B: a trade that never reaches the tier figure ──────────────────
    reset()
    pair_b = "LTC/USD"
    entry_b = last_close("LTCUSD")
    live_b = entry_b * 0.999        # below the bar even before the spread
    calls.clear()
    results.write_text("", encoding="utf-8")
    w_b = {"entry": entry_b, "size": size,
           "added": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now - 300))}
    assert b._hold_buy_popup(pair_b, "BUY NOW - LTC", "BUY LTC\nWHY: x", "Buy LTC!",
                             ref_price=entry_b, size=size,
                             estimate_text="ESTIMATE ~$1,000",
                             rules=["🔥 BREAKOUT — breakout — +1.4% move"])
    stamp_b = b._scout_pro_profit_stamp(w_b, pair_b, live_b)
    assert stamp_b is None, stamp_b
    assert pair_b in b._PENDING_BUY_POPUPS, "the hold stays armed, un-fired"
    print(f"B: {pair_b} entry {entry_b:.4f} -> {live_b:.4f} | net "
          f"${b._net_pnl_usd(entry_b, live_b, size, pair_b):+.2f} | no buy push")
    assert calls == [], "a trade below the bar must not buzz for the buy"

    b._push_to_phone("GET OUT NOW — Sell LTC!\nWHY: time is up", title="Scout Pro")
    assert calls == [], "an exit with no buy push must not reach the phone"
    lines = [json.loads(x) for x in results.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert lines, "the held-back exit must still be recorded"
    last = lines[-1]
    print("   exit record -> " + json.dumps(last))
    assert last["phone_skipped"] == "no_buy_push", last
    assert last["ok"] is False and last["http_code"] is None
    assert last["title"] == "Scout Pro" and "LTC" in str(last["trade_key"]).upper()
    assert (b._TRADE_OPEN.get("BUY:LTC") or {}).get("pushed") is False
    print("PASS B: no buy push, no exit push, exit recorded with phone_skipped")

    # ── C: a buy held across a restart (the live case) ─────────────────
    reset()
    calls.clear()
    results.write_text("", encoding="utf-8")
    b._PENDING_BUY_POPUPS["XRP/USD"] = {"epoch": now, "size": size,
                                        "ts": "restored", "title": "BUY NOW"}
    b._push_to_phone("GET OUT NOW — Sell XRP!\nWHY: time is up", title="Scout Pro")
    assert calls == [], "a restored hold with no buy push means a silent exit"
    last_c = json.loads(results.read_text(encoding="utf-8").splitlines()[-1])
    assert last_c["phone_skipped"] == "no_buy_push", last_c
    print("PASS C: a buy still held after a restart keeps its exit quiet")

    # ── D: the exit that closes a HELD buy (the live ALGO leak) ───────
    reset()
    calls.clear()
    results.write_text("", encoding="utf-8")
    assert b._hold_buy_popup("DOT/USD", "BUY NOW - DOT", "BUY DOT\nWHY: x",
                             "Buy DOT!", ref_price=40.0, size=size)
    b._drop_held_buy("DOT/USD", "the GET OUT call closed the position", force=True)
    b._push_to_phone("GET OUT NOW — Sell DOT!\nWHY: time is up", title="Scout Pro")
    assert calls == [], "the exit that closes a held buy must not reach the phone"
    last_d = json.loads(results.read_text(encoding="utf-8").splitlines()[-1])
    assert last_d["phone_skipped"] == "no_buy_push", last_d
    print("PASS D: the exit that closes a held buy stays quiet")

    # ── E: the push type follows the signal, not words in the body ────
    reset()
    calls.clear()
    results.write_text("", encoding="utf-8")
    buy_body = ("Buy SOL Now — $1,000\n"
                "in 100 · out 100.5 · stop 99.25\n"
                "why: TEST — body says get out by 18:05 but this is a BUY signal")
    b._push_to_phone(buy_body, title="Scout Pro", signal_side="buy")
    assert len(calls) == 1, calls
    assert calls[0]["kind"] == "entry", calls[0]
    assert calls[0]["text"].lower().startswith("buy sol now"), calls[0]["text"]
    assert "get out by 18:05" in calls[0]["text"].lower(), (
        "the buy body must keep its expected-time text", calls[0]["text"])
    assert (b._TRADE_OPEN.get("BUY:SOL") or {}).get("pushed") is True, b._TRADE_OPEN
    print("   buy push with 'get out by 18:05' in body -> kind entry")
    b._push_to_phone(
        "Buy SOL Now — $1,000\nwhy: test body says Buy, signal is exit",
        title="Scout Pro", signal_side="exit")
    assert len(calls) == 2 and calls[1]["kind"] == "exit", calls
    assert calls[1]["text"].upper().startswith("GET OUT NOW"), calls[1]["text"]
    print("PASS E: the push type follows signal_side; body words cannot flip it")

    print("PASS: the Scout Pro gate is green")
    os.chdir(_old_cwd)


if __name__ == "__main__":
    main()
