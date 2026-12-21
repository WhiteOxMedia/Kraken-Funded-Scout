"""test_push_phone.py — no paper book reaches the phone (Dec 19).

Every paper book writes its push line with sent false and reason
paper_not_pushed, and makes zero phone calls, whether push_phone is true or
false. The phone call is faked, so no real push goes out, and the live log and
the live books are not touched.
Run: python test_push_phone.py
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

# Keep every scanner runtime store in a temp folder: paper pushes now ride
# the shared Scout Pro path (Dec 19), so the live runtime files stay untouched.
_TD = Path(tempfile.mkdtemp(prefix="push_phone_env_"))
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

TMP = Path(tempfile.gettempdir()) / "push_phone"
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


def seed(key, trade_id):
    cfg = dict(pb.BOOKS[key])
    cfg["state"] = TMP / f"{key}_state.json"
    cfg["events"] = TMP / f"{key}_events.jsonl"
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
    pb.BOOKS[key] = cfg
    return cfg


def bar(close):
    """One bar that lifts the open trade past the $0.10 tier figure."""
    con = sqlite3.connect(":memory:")
    con.execute("create table ohlcv1m (pair text, ts int, open real, high real,"
                " low real, close real)")
    con.execute("insert into ohlcv1m values (?,?,?,?,?,?)",
                ("SOLUSD", T + 60, 1.0, close, 1.0, close))
    con.commit()
    h = Horizon(con)
    h.now = T + 60
    return h


def main():
    log = TMP / "paper_push.jsonl"
    log.write_text("", encoding="utf-8")
    pb.PUSH_LOG = log
    pb.PUSH_TOPIC = TMP / "push_topic.txt"
    pb.PUSH_TOPIC.write_text("test-topic\n", encoding="utf-8")
    pb._urlopen = fake_urlopen
    pb.cost = lambda p: 0.0
    pb.sb.pairs = lambda: ["SOLUSD"]

    print("push_phone by book: " + json.dumps(
        {k: pb.BOOKS[k].get("push_phone") for k in pb.BOOKS}))

    seed("A", "AAA-A1")
    pb.tick("A", bar(1.002), now=T + 60)          # +$2.00, past $0.10
    quiet = pb.load_pushes(log)[-1]
    print(f"A (push_phone=false): calls={len(CALLS)} line={json.dumps(quiet)}")
    assert quiet["sent"] is False, "A must write sent false"
    assert quiet["phone_skipped"] == "paper_not_pushed"
    assert quiet["trade_id"] == "AAA-A1", "A still records its trade"
    assert len(CALLS) == 0, "A must make no phone call"

    seed("F", "AAA-F1")
    pb.tick("F", bar(1.002), now=T + 60)          # +$2.00, past $0.10
    loud = pb.load_pushes(log)[-1]
    print(f"F (push_phone=true): calls={len(CALLS)} line={json.dumps(loud)}")
    assert loud["sent"] is False, "F must write sent false"
    assert loud["http"] is None, "F has no answer code without a call"
    assert loud["phone_skipped"] == "paper_not_pushed"
    assert len(CALLS) == 0, "F must make no phone call"

    print("PASS: A and F record paper_not_pushed with zero phone calls")


if __name__ == "__main__":
    main()
