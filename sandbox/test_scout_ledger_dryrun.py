"""Dry-run proof for the Scout's own push ledger.

Runs test BUY/EXIT pushes through background_scanner._push_to_phone with
SCOUT_PUSH_DRY_RUN=1. No ntfy/phone send, no live push state file writes,
no production ledger writes: temp files only. Prints captured ledger rows,
exit math, summary, and audit checks.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

LIVE = Path(r"C:\Users\birds\Workspace\kraken_scout")
if str(LIVE) not in sys.path:
    sys.path.insert(0, str(LIVE))


def main():
    tmp = Path(tempfile.mkdtemp(prefix="scout_ledger_dryrun_"))
    ledger_file = tmp / "scout_trade_ledger.jsonl"
    os.environ["SCOUT_PUSH_DRY_RUN"] = "1"

    import scout_trade_ledger as stl
    production_ledger = str(stl.ledger_path())
    os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(ledger_file)

    import background_scanner as bs

    bs.PUSH_RESULTS_FILE = str(tmp / "push_results.jsonl")
    bs.PUSH_SENT_FILE = str(tmp / "push_sent.json")
    bs.TRADE_OPEN_FILE = str(tmp / "trade_ids.json")
    bs._PUSH_SENT_LOADED["done"] = False
    bs._TRADE_OPEN_LOADED["done"] = False
    bs._PUSH_SENT.clear()
    bs._TRADE_OPEN.clear()
    bs._PUSH_PAIR_STATE.clear()
    bs._push_state["text"] = ""
    bs._push_state["ts"] = 0.0

    pushes = [
        ("Buy SOL Now\nwhy: dry-run test entry SOL - breakout rule", "Scout Pro"),
        ("Buy ETH Now\nwhy: dry-run test entry ETH - mover rule", "Scout Pro"),
        ("GET OUT NOW - Sell SOL!\nWHY: dry-run test exit SOL - breakout reached", "Scout Pro"),
        ("GET OUT NOW - Sell ETH!\nWHY: dry-run test exit ETH - trend broke", "Scout Pro"),
        ("Buy BTC Now\nwhy: dry-run test entry BTC - champion rule (left open)", "Scout Pro"),
    ]
    for text, title in pushes:
        bs._push_to_phone(text, title=title)
        time.sleep(0.05)

    rows = stl.read_rows(ledger_file)
    doc = stl.summary(ledger_file)
    audit = stl.audit(ledger_file)
    out = {
        "dry_run": True,
        "phone_push_sent": False,
        "test_ledger_file": str(ledger_file),
        "production_ledger_file": production_ledger,
        "push_results": [json.loads(x) for x in
                         Path(bs.PUSH_RESULTS_FILE).read_text(encoding="utf-8").splitlines()
                         if x.strip()],
        "ledger_rows": rows,
        "summary": doc,
        "audit": audit,
    }
    print(json.dumps(out, indent=2))
    return 0 if (len(rows) == 5 and audit.get("ok")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
