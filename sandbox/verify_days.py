"""Verify sandbox 1-minute bars against Kraken 1-day OHLC for each UTC day.

The sandbox volume for a day must equal Kraken's own daily volume. A mismatch
means a page was counted twice (two collectors) or a gap was left.

Usage: python sandbox/verify_days.py 2026-08-13 2026-08-14
"""
import json
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
PAIRS = [("XRPUSD", "XRPUSD"), ("SOLUSD", "SOLUSD"), ("HYPEUSD", "HYPEUSD"),
         ("SUIUSD", "SUIUSD"), ("AVAXUSD", "AVAXUSD"), ("UNIUSD", "UNIUSD"),
         ("ADAUSD", "ADAUSD"), ("NEARUSD", "NEARUSD"), ("TAOUSD", "TAOUSD"),
         ("TRXUSD", "TRXUSD"), ("BTCUSD", "XBTUSD"), ("ETHUSD", "ETHUSD"),
         ("ZECUSD", "ZECUSD")]


def daily(pair: str, day: int) -> float | None:
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=1440&since={day}"
    req = urllib.request.Request(url, headers={"User-Agent": "scout-sandbox/verify"})
    with urllib.request.urlopen(req, timeout=25) as fh:
        doc = json.loads(fh.read().decode())
    res = doc["result"]
    key = next(k for k in res if k != "last")
    bar = next((x for x in res[key] if int(x[0]) == day), None)
    return float(bar[6]) if bar else None


def main() -> None:
    dates = sys.argv[1:] or [datetime.now(timezone.utc).strftime("%Y-%m-%d")]
    con = sqlite3.connect(SB)
    bad = 0
    for d in dates:
        day = int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
        for stored, wire in PAIRS:
            r = con.execute("SELECT sum(volume), count(*), sum(trade_count) FROM ohlcv1m "
                            "WHERE pair=? AND ts>=? AND ts<?",
                            (stored, day, day + 86400)).fetchone()
            try:
                k = daily(wire, day)
            except Exception as exc:  # noqa: BLE001
                print(f"{d} {stored:<8} kraken error {exc}")
                continue
            time.sleep(0.35)
            if not r or not r[0]:
                print(f"{d} {stored:<8} sandbox: no bars (kraken {k if k is None else f'{k:,.0f}'})")
                continue
            if k is None:
                print(f"{d} {stored:<8} sandbox {r[0]:,.4f} but kraken has no daily bar")
                continue
            diff = 100 * (r[0] / k - 1) if k else float("inf")
            flag = "" if abs(diff) < 0.01 else "  <-- MISMATCH"
            if flag:
                bad += 1
            print(f"{d} {stored:<8} bars={r[1]:<5} trades={r[2]:<7} "
                  f"vol={r[0]:,.4f} kraken={k:,.4f} diff={diff:+.4f}%{flag}")
    con.close()
    print(f"mismatches: {bad}")


if __name__ == "__main__":
    main()
