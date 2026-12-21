"""Item 11: manual-click lag for Funded forward sim, beside raw push price."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import contest_account as ca

FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    lag_default = ca.manual_click_lag_sec()
    check("11.1 default manual-click lag is between 15 and 30 seconds",
          15.0 <= lag_default <= 30.0, lag_default)
    os.environ["SCOUT_MANUAL_CLICK_LAG_SEC"] = "27"
    try:
        check("11.2 lag is configurable by env", ca.manual_click_lag_sec() == 27.0,
              ca.manual_click_lag_sec())
    finally:
        os.environ.pop("SCOUT_MANUAL_CLICK_LAG_SEC", None)
    os.environ["SCOUT_MANUAL_CLICK_LAG_SEC"] = "99"
    try:
        check("11.3 lag clamps to 15..30 seconds",
              ca.manual_click_lag_sec() == 30.0, ca.manual_click_lag_sec())
    finally:
        os.environ.pop("SCOUT_MANUAL_CLICK_LAG_SEC", None)

    tmp = Path(tempfile.mkdtemp(prefix="manual_lag_test_"))
    cache = tmp / "cache.db"
    con = sqlite3.connect(cache)
    con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                "high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    # Push 12:00:00Z, click +20s = 12:00:20Z; next 1m bar is 12:01:00Z.
    con.execute("INSERT INTO ohlcv1m VALUES ('SOLUSD', 1797854400, 1, 1, 1, 100.0, 1)")
    con.execute("INSERT INTO ohlcv1m VALUES ('SOLUSD', 1797854460, 1, 1, 1, 101.0, 1)")
    con.commit()
    con.close()
    push_ts = "2026-12-21T12:00:00+00:00"
    buy = ca.manual_click_fill("SOL/USD", 100.0, "buy", push_ts=push_ts,
                               cache_path=cache)
    check("11.4 buy fill uses next 1m bar plus half spread after lag",
          buy["available"] is True and buy["bar_close"] == 101.0
          and buy["lag_sec"] == 20.0 and buy["push_price"] == 100.0
          and buy["fill_price"] > buy["bar_close"]
          and buy["fill_source"] == "next_1m_bar_plus_spread", buy)
    sell = ca.manual_click_fill("SOL/USD", 100.0, "sell", push_ts=push_ts,
                                cache_path=cache)
    check("11.5 sell fill uses next 1m bar minus half spread",
          sell["available"] is True and sell["fill_price"] < sell["bar_close"]
          and sell["push_price"] == 100.0, sell)
    missing = ca.manual_click_fill("SOL/USD", 100.0, "buy", push_ts=push_ts,
                                   cache_path=tmp / "missing.db")
    check("11.6 missing cache falls back to raw push price",
          missing["available"] is False and missing["fill_price"] == 100.0
          and missing["fill_source"] == "push_price_fallback", missing)

    saved = (ca.STATE_FILE, ca.TRADES_FILE)
    ca.STATE_FILE = tmp / "contest_account.json"
    ca.TRADES_FILE = tmp / "contest_trades.jsonl"
    try:
        rec = ca.record_racer_entry(
            key="BUY:SOL-1", pair="SOL/USD", entry=100.0, size=25.0,
            entry_time=push_ts, push_ts=push_ts, cache_path=cache)
        check("11.7 entry record keeps raw push price beside manual fill",
              rec["push_price"] == 100.0 and rec["raw_push_price"] == 100.0
              and rec["manual_fill"]["fill_price"] != rec["entry"]
              and rec["manual_fill"]["bar_ts"] == 1797854460
              and "lag_sec" in rec["manual_fill"], rec)
        res = ca.record_racer_exit(
            key="BUY:SOL-1", pair="SOL/USD", entry=100.0, exit=101.0,
            size=25.0, sold_at=push_ts, push_ts=push_ts,
            push_price=101.0, cache_path=cache)
        row = res["row"]
        check("11.8 exit record keeps raw push price beside manual fill",
              row["push_price"] == 101.0 and row["raw_push_price"] == 101.0
              and row["manual_fill"]["available"] is True
              and row["manual_fill"]["fill_price"] < row["manual_fill"]["bar_close"],
              row)
    finally:
        ca.STATE_FILE, ca.TRADES_FILE = saved

    src = (BASE / "racer_live.py").read_text(encoding="utf-8")
    check("11.9 racer_live passes the entry push timestamp to the ledger",
          "push_ts=pos.get(\"buy_push_ts\")" in src, "missing push_ts")
    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
