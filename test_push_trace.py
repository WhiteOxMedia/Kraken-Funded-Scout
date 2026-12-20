"""test_push_trace.py — every buzz traces back to the trade that earned it.

A push fires; its line in paper_push.jsonl must hold the book title, the text,
the trade id, the PnL that fired it and the time. A line written before these
fields existed must load with trade_id None and pnl_usd None — unjudged, never
a trade that did not exist.

The test writes to a temp copy of the push log, so the live log is not touched.
Run: python test_push_trace.py
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

# Keep every scanner runtime store in a temp folder: paper pushes now ride
# the shared Scout Pro path (Dec 19), so the live runtime files stay untouched.
_TD = Path(tempfile.mkdtemp(prefix="push_trace_env_"))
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

TMP = Path(tempfile.gettempdir()) / "push_trace"
TMP.mkdir(parents=True, exist_ok=True)
T = 1_800_000_000


def main():
    log = TMP / "paper_push.jsonl"
    log.write_text(json.dumps({"at": "2026-12-10T09:00:00-07:00",
                               "title": "Scout Paper A", "text": "Buy AAA Now",
                               "http": 200}) + "\n", encoding="utf-8")
    pb.PUSH_LOG = log
    real_write = log

    cfg = pb.BOOKS["A"]
    cfg["state"] = TMP / "state.json"
    cfg["events"] = TMP / "events.jsonl"
    old = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
           "open": {"pair": "SOLUSD", "entry": 1.0, "midpoint": 1.0,
                    "target_pct": 0.015, "push_at": T, "ts": T,
                    "fill_source": "next open", "id": "AAA-T1",
                    "stop_px": 0.997, "high_water": 1.0, "pushed": False,
                    "last_ts": T},
           "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
           "record": [], "started": T}
    cfg["state"].write_text(json.dumps(old), encoding="utf-8")
    cfg["events"].write_text("", encoding="utf-8")

    con = sqlite3.connect(":memory:")
    con.execute("create table ohlcv1m (pair text, ts int, open real, high real,"
                " low real, close real)")
    con.execute("insert into ohlcv1m values (?,?,?,?,?,?)",
                ("SOLUSD", T + 60, 1.0, 1.0002, 1.0, 1.0002))   # +$0.20, past $0.10
    con.commit()
    h = Horizon(con)
    h.now = T + 60
    pb.cost = lambda p: 0.0
    pb.tick("A", h, now=T + 60)

    rows = pb.load_pushes(real_write)
    print(f"old line : trade_id={rows[0]['trade_id']!r} pnl_usd={rows[0]['pnl_usd']!r}")
    new = rows[-1]
    print("new line : " + json.dumps(new))
    assert rows[0]["trade_id"] is None and rows[0]["pnl_usd"] is None
    assert new["trade_id"] == "AAA-T1", "the push must name its trade"
    assert abs(float(new["pnl_usd"]) - 0.20) < 0.01, "the push must carry its PnL"
    assert new["at"] and new["title"] == "Scout Pro" and new["text"]
    assert new["book"] == "Scout Paper A" and new["mode"] == "paper"
    print("PASS: new line carries trade id, PnL and time; old line is unjudged")


if __name__ == "__main__":
    main()
