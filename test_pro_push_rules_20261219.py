"""test_pro_push_rules_20261219.py — Scout Pro one phone path + contest coins.

Checks Anthony's Dec 19 phone-push rules, hermetically:
  1. One phone path, named "Scout Pro", for live and paper pushes.
  2. Only the 13 contest coins send buy/exit phone pushes (live only).
  3. Non-contest live coins send no phone push (record says not_contest_coin).
  4. Manual-action alerts still reach the phone.
  5. Paper and live records use the same name and fields. mode is only a label.
  6. One record list holds both paper and live pushes; totals include both.
  7. Paper never calls the phone on any route; it records paper_not_pushed.
No real phone push is sent. Run: python test_pro_push_rules_20261219.py
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TD = Path(tempfile.mkdtemp(prefix="pro_push_rules_"))
os.environ["SCOUT_RUNTIME_DIR"] = str(TD)
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(TD / "push_results.jsonl")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(TD / "push_sent.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(TD / "trade_ids.json")
os.environ["SCOUT_NOTICES_FILE"] = str(TD / "notice.jsonl")
os.environ["SCOUT_POPUPS_FILE"] = str(TD / "popups.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(TD / "ledger.jsonl")

import background_scanner as b
import paper_books as pb
import scout_push as sp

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
CHARTER_CALLS = []


def fake_urlopen(req, timeout=None):
    CALLS.append(req)
    return Resp()


RESULT_LOG = TD / "push_results.jsonl"
b.PUSH_RESULTS_FILE = str(RESULT_LOG)
b.PUSH_SENT_FILE = str(TD / "push_sent.json")
b.TRADE_OPEN_FILE = str(TD / "trade_ids.json")
b._PENDING_BUY_STATE_FILE = str(TD / "pending.json")
import urllib.request
urllib.request.urlopen = fake_urlopen
b._push_topic = lambda: "test-topic"


def fake_charter(event):
    CHARTER_CALLS.append(event)
    return True


b._charter_push = fake_charter
b._popup_box = lambda *a, **k: None
b.popup_journal = lambda *a, **k: None

pb.PUSH_LOG = RESULT_LOG
pb.PUSH_TOPIC = TD / "push_topic.txt"
pb.PUSH_TOPIC.write_text("test-topic\n", encoding="utf-8")
pb._urlopen = fake_urlopen


def reset():
    CALLS.clear()
    CHARTER_CALLS.clear()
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


def title_of(req):
    return req.headers.get("Title") or req.headers.get("title")


def main():
    # 1. Contest list is the 54-pair Kraken Funded contest list in config.py.
    from config import TradingConfig
    cfg_pairs = list(TradingConfig().trading_pairs)
    check("1.1 contest coin list is the config 54-pair list",
          list(sp.CONTEST_PAIRS) == cfg_pairs and len(cfg_pairs) == 54
          and len(sp.CONTEST_COINS) == 54
          and set(sp.CONTEST_COINS) == {sp.coin_name(p) for p in cfg_pairs},
          (len(sp.CONTEST_PAIRS), len(sp.CONTEST_COINS)))
    check("1.2 helper accepts pair and coin forms",
          sp.is_contest_coin("SOL/USD") and sp.is_contest_coin("SOLUSD")
          and sp.is_contest_coin("PENGU/USD") and sp.is_contest_coin("ARBUSD")
          and not sp.is_contest_coin("PEPE/USD")
          and not sp.is_contest_coin("PEPEUSD"))

    # 2. Live contest buy push sends through Scout Pro.
    reset()
    res = b._push_to_phone("Buy SOL Now", title="Scout Pro", signal_side="buy")
    check("2.1 contest live buy sends one phone push",
          len(CALLS) == 1 and res.get("ok") is True, res)
    check("2.2 live push title is Scout Pro",
          CALLS and title_of(CALLS[0]) == "Scout Pro",
          title_of(CALLS[0]) if CALLS else "")
    r = rows()[-1]
    check("2.3 live record has title Scout Pro, mode live and full fields",
          r["title"] == "Scout Pro" and r["mode"] == "live"
          and r["ok"] is True and r.get("phone_skipped") is None
          and r["sent"] is True and r["http"] == 200 and r["at"]
          and r["trade_id"] and "pnl_usd" in r and "book" in r, r)

    # 3. Live contest exit push sends after its buy push.
    res = b._push_to_phone("GET OUT NOW — Sell SOL!\nWHY: test stop",
                           title="Scout Pro", signal_side="exit")
    check("3.1 contest live exit sends after buy push",
          len(CALLS) == 2 and res.get("ok") is True, res)
    r = rows()[-1]
    check("3.2 live exit record has mode live, kind exit and full fields",
          r["mode"] == "live" and r["kind"].startswith("exit")
          and r["ok"] is True and r["sent"] is True and r["http"] == 200
          and r["trade_id"], r)

    # 4. Non-contest live buy sends NO phone push.
    reset()
    res = b._push_to_phone("Buy PEPE Now", title="Scout Pro", signal_side="buy")
    check("4.1 non-contest live buy sends no phone push", len(CALLS) == 0, len(CALLS))
    check("4.2 non-contest live buy returns not_contest_coin",
          isinstance(res, dict) and res.get("skipped") == "not_contest_coin", res)
    r = rows()[-1]
    check("4.3 non-contest buy is still recorded, skipped",
          r["title"] == "Scout Pro" and r["mode"] == "live"
          and r["phone_skipped"] == "not_contest_coin"
          and r["ok"] is False and r["http_code"] is None, r)

    # 5. Non-contest live exit sends NO phone push, even with a pushed trade.
    reset()
    b._trade_open_load()
    b.TRADE_OPEN_FILE = str(TD / "trade_ids.json")
    import time as _time
    b._TRADE_OPEN["BUY:PEPE"] = {"id": "PEPE-LIVE-1", "ts": _time.time() - 60, "pushed": True,
                                  "pushed_id": "PEPE-LIVE-1",
                                  "pushed_at": "2026-12-24T00:00:00-07:00"}
    b._TRADE_OPEN_LOADED["done"] = True
    res = b._push_to_phone("GET OUT NOW — Sell PEPE!\nWHY: test stop",
                           title="Scout Pro", signal_side="exit")
    check("5.1 non-contest live exit sends no phone push", len(CALLS) == 0, len(CALLS))
    r = rows()[-1]
    check("5.2 non-contest exit record says not_contest_coin",
          r["phone_skipped"] == "not_contest_coin" and r["mode"] == "live", r)

    # 6. Manual-action alert still reaches the phone.
    reset()
    ok = b._send_ntfy("Manual action needed — stuck sell on LTC",
                      "high", "manual", title="Scout Pro", kind="manual")
    check("6.1 manual-action alert sends one phone push",
          ok is True and len(CALLS) == 1, (ok, len(CALLS)))
    r = rows()[-1]
    check("6.2 manual-action record has kind manual and mode live",
          r["kind"] == "manual" and r["mode"] == "live" and r["ok"] is True, r)

    # 7. Paper contest buy + exit use the SAME Scout Pro path, name and
    #    record, but NEVER call the phone.
    reset()
    pb.push("Buy SOL Now", "Scout Paper F", trade_id="SOL-P1", pnl=0.25,
            phone=True)
    check("7.1 paper contest buy makes zero phone calls on every route",
          len(CALLS) == 0 and len(CHARTER_CALLS) == 0
          and len(b._push_retry_q) == 0,
          (len(CALLS), len(CHARTER_CALLS), len(b._push_retry_q)))
    r = rows()[-1]
    check("7.2 paper record is name Scout Pro, mode paper, paper_not_pushed",
          r["mode"] == "paper" and r["book"] == "Scout Paper F"
          and r["title"] == "Scout Pro" and r["sent"] is False
          and r["http"] is None and r["trade_id"] == "SOL-P1"
          and r["phone_skipped"] == "paper_not_pushed"
          and abs(float(r["pnl_usd"]) - 0.25) < 1e-9, r)
    pb.push("Sell SOL Now", "Scout Paper F", trade_id="SOL-P1", pnl=0.30,
            phone=True)
    check("7.3 paper contest exit makes zero phone calls on every route",
          len(CALLS) == 0 and len(CHARTER_CALLS) == 0
          and len(b._push_retry_q) == 0,
          (len(CALLS), len(CHARTER_CALLS), len(b._push_retry_q)))
    r2 = rows()[-1]
    check("7.4 paper exit record is mode paper and paper_not_pushed",
          r2["mode"] == "paper" and r2["book"] == "Scout Paper F"
          and r2["sent"] is False and r2["http"] is None
          and r2["kind"] == "exit"
          and r2["phone_skipped"] == "paper_not_pushed", r2)

    # 8. Paper non-contest coin also sends NO phone push.
    reset()
    pb.push("Buy PEPE Now", "Scout Paper F", trade_id="PEPE-P1", pnl=0.25,
            phone=True)
    check("8.1 non-contest paper buy sends no phone push",
          len(CALLS) == 0 and len(CHARTER_CALLS) == 0, len(CALLS))
    r = rows()[-1]
    check("8.2 paper record says paper_not_pushed and mode paper",
          r["phone_skipped"] == "paper_not_pushed" and r["mode"] == "paper"
          and r["book"] == "Scout Paper F" and r["title"] == "Scout Pro"
          and r["sent"] is False, r)
    pb.push("Sell PEPE Now", "Scout Paper F", trade_id="PEPE-P1", pnl=-0.10,
            phone=True)
    check("8.3 non-contest paper exit sends no phone push",
          len(CALLS) == 0 and len(CHARTER_CALLS) == 0, len(CALLS))

    # 9. Paper book with phone off records only; no call, same record shape.
    reset()
    pb.push("Buy SOL Now", "Scout Paper A", trade_id="SOL-A1", pnl=0.20,
            phone=False)
    check("9.1 paper book phone off makes no phone call", len(CALLS) == 0)
    r = rows()[-1]
    check("9.2 paper book phone off still records mode paper, sent false",
          r["mode"] == "paper" and r["book"] == "Scout Paper A"
          and r["title"] == "Scout Pro" and r["sent"] is False
          and r["http"] is None, r)

    # 9b. Live and paper rows have the same keys; mode is only a label.
    reset()
    b._push_to_phone("Buy SOL Now", title="Scout Pro", signal_side="buy")
    live_row = rows()[-1]
    reset()
    pb.push("Buy SOL Now", "Scout Paper F", trade_id="SOL-F1", pnl=0.25,
            phone=True)
    paper_row = rows()[-1]
    check("9b.1 live and paper rows have the same fields",
          set(live_row) == set(paper_row), (set(live_row), set(paper_row)))
    check("9b.2 same name Scout Pro in both rows",
          live_row["title"] == paper_row["title"] == "Scout Pro")
    check("9b.3 mode only labels the row",
          live_row["mode"] == "live" and paper_row["mode"] == "paper")

    # 9c. One record list holds both; totals count both.
    reset()
    b._push_to_phone("Buy SOL Now", title="Scout Pro", signal_side="buy")
    pb.push("Buy SOL Now", "Scout Paper F", trade_id="SOL-F2", pnl=0.25,
            phone=True)
    all_rows = rows()
    check("9c.1 one record list holds live and paper",
          len(all_rows) == 2
          and {x["mode"] for x in all_rows} == {"live", "paper"},
          all_rows)
    check("9c.2 totals include both rows",
          len(all_rows) == 2
          and sum(1 for x in all_rows if x["sent"] is True) == 1
          and sum(1 for x in all_rows if x["sent"] is False) == 1
          and {x["title"] for x in all_rows} == {"Scout Pro"},
          all_rows)

    # 10. Warning text still never pushes.
    reset()
    res = b._push_to_phone("Warning! SOL is moving fast! Get out or hold!",
                           title="Scout Pro")
    check("10.1 warning still makes no phone push",
          len(CALLS) == 0 and res.get("skipped") == "warning", res)

    # 11. Structural proof: paper paths use the one scanner path, not ntfy.
    pb_src = (ROOT / "paper_books.py").read_text(encoding="utf-8")
    wp_src = (ROOT / "wick_paper.py").read_text(encoding="utf-8")
    bs_src = (ROOT / "background_scanner.py").read_text(encoding="utf-8")
    check("11.1 paper_books sends through _push_to_phone, not ntfy directly",
          "_push_to_phone(" in pb_src and "ntfy.sh" not in pb_src)
    check("11.2 wick_paper sends through _push_to_phone, not ntfy directly",
          "_push_to_phone(" in wp_src and "ntfy.sh" not in wp_src
          and "wick_paper_push.jsonl" not in wp_src)
    check("11.3 scanner has one _push_to_phone definition",
          bs_src.count("def _push_to_phone(") == 1)

    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
