"""test_exit_gate.py — no buy push, no exit push (Dec 11).

Anthony's rule: if a trade never sent its buy push, its exit must not reach his
phone. The exit line is still written, sent false, and says why:
phone_skipped = "no_buy_push". A trade that did send its buy push sends its
exit as before.

Book F is the only book with push_phone true. The phone call is faked, so no
real push goes out, and the live log and the live books are not touched.
Run: python test_exit_gate.py
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

# Keep every scanner runtime store in a temp folder: paper pushes now ride
# the shared Scout Pro path (Dec 19), so the live runtime files stay untouched.
_TD = Path(tempfile.mkdtemp(prefix="exit_gate_env_"))
for _k, _f in (("SCOUT_RUNTIME_DIR", ""),
               ("SCOUT_PUSH_RESULTS_FILE", "push_results.jsonl"),
               ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
               ("SCOUT_TRADE_OPEN_FILE", "trade_ids.json"),
               ("SCOUT_PENDING_BUYS_FILE", "pending.json"),
               ("SCOUT_NOTICES_FILE", "notices.jsonl"),
               ("SCOUT_POPUPS_FILE", "popups.jsonl"),
               ("SCOUT_TRADE_LEDGER_FILE", "ledger.jsonl")):
    os.environ[_k] = str(_TD / _f) if _f else str(_TD)

import paper_books as pb
from screen_september import Horizon

TMP = Path(tempfile.gettempdir()) / "exit_gate"
TMP.mkdir(parents=True, exist_ok=True)
T = 1_800_000_000

CALLS = []


class FakeResp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_urlopen(req, timeout=0):
    CALLS.append(req.full_url)
    return FakeResp()


def seed(trade_id):
    """Book F with one open trade, stop at 0.995, no buy push yet."""
    cfg = dict(pb.BOOKS["F"])
    cfg["state"] = TMP / "f_state.json"
    cfg["events"] = TMP / "f_events.jsonl"
    st = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
          "open": {"pair": "SOLUSD", "entry": 1.0, "midpoint": 1.0,
                   "target_pct": 0.04, "push_at": T, "ts": T,
                   "fill_source": "next open", "id": trade_id,
                   "stop_px": 0.995, "high_water": 1.0,
                   "pushed": False, "last_ts": T},
          "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
          "record": [], "started": T}
    cfg["state"].write_text(json.dumps(st), encoding="utf-8")
    cfg["events"].write_text("", encoding="utf-8")
    pb.BOOKS["F"] = cfg
    return cfg


def bars(rows):
    con = sqlite3.connect(":memory:")
    con.execute("create table ohlcv1m (pair text, ts int, open real, high real,"
                " low real, close real)")
    con.executemany("insert into ohlcv1m values (?,?,?,?,?,?)",
                    [("SOLUSD",) + r for r in rows])
    con.commit()
    return Horizon(con)


def events(cfg):
    text = cfg["events"].read_text(encoding="utf-8")
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def main():
    log = TMP / "paper_push.jsonl"
    log.write_text("", encoding="utf-8")
    pb.PUSH_LOG = log
    pb.PUSH_TOPIC = TMP / "push_topic.txt"
    pb.PUSH_TOPIC.write_text("test-topic\n", encoding="utf-8")
    pb._urlopen = fake_urlopen
    pb.cost = lambda p: 0.0
    pb.sb.pairs = lambda: ["SOLUSD"]

    # 1. A trade that never reached +$0.10 stops out.
    #    The exit is written and recorded, but the phone is not called.
    cfg = seed("AAA-F-NOPUSH")
    h = bars([(T + 60, 1.0, 1.00004, 1.0, 1.00004),    # peaks at +$0.04
              (T + 120, 1.0, 1.0, 0.99, 0.99)])        # stop at 0.995
    h.now = T + 180
    pb.tick("F", h, now=T + 180)
    quiet = pb.load_pushes(log)[-1]
    ev = events(cfg)
    print(f"no buy push: calls={len(CALLS)} line={json.dumps(quiet)}")
    assert len(CALLS) == 0, "no buy push must mean no phone call on the exit"
    assert quiet["sent"] is False, "the exit line must write sent false"
    assert quiet["http"] is None, "no answer code without a call"
    assert quiet["phone_skipped"] == "paper_not_pushed", "paper never calls"
    assert quiet["trade_id"] == "AAA-F-NOPUSH", "the line still names its trade"
    assert quiet["pnl_usd"] is not None and quiet["pnl_usd"] < 0
    assert any(e.get("event") == "exit" and e.get("cause") == "stop"
               for e in ev), "the exit is still recorded in the book's events"
    rec = json.loads(cfg["state"].read_text(encoding="utf-8"))["record"][-1]
    assert rec["pushed"] is False and rec["cause"] == "stop"

    # 2. A trade that reached +$0.10 sends its buy push, then its exit push.
    cfg = seed("AAA-F-PUSH")
    h = bars([(T + 60, 1.0, 1.002, 1.0, 1.002)])       # +$2.00, past $0.10
    h.now = T + 60
    pb.tick("F", h, now=T + 60)
    buy = pb.load_pushes(log)[-1]
    assert len(CALLS) == 0, "the paper buy push makes zero calls"
    h = bars([(T + 60, 1.0, 1.002, 1.0, 1.002),
              (T + 120, 1.0, 1.0, 0.99, 0.99)])         # stop at 0.995
    h.now = T + 120
    pb.tick("F", h, now=T + 120)
    sent = pb.load_pushes(log)[-1]
    print(f"buy push  : line={json.dumps(buy)}")
    print(f"exit push : calls={len(CALLS)} line={json.dumps(sent)}")
    assert buy["text"].startswith("Buy"), "the first push is the buy call"
    assert buy["sent"] is False and buy["phone_skipped"] == "paper_not_pushed"
    assert sent["text"].startswith("Sell"), "the second push is the exit"
    assert sent["sent"] is False and sent["phone_skipped"] == "paper_not_pushed"
    assert sent["trade_id"] == "AAA-F-PUSH"
    assert len(CALLS) == 0, "paper never calls the phone"

    print("PASS: paper buy and exit record paper_not_pushed with zero calls")


if __name__ == "__main__":
    main()
