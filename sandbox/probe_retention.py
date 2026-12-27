"""Probe Kraken's public OHLC retention per interval. No key. Read-only."""
import json
import time
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.kraken.com/0/public/OHLC"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout/sandbox-probe"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def fmt(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


for interval in (1, 5, 15, 60, 240, 1440):
    url = f"{BASE}?pair=XBTUSD&interval={interval}"
    try:
        doc = get(url)
        res = doc["result"]
        key = next(k for k in res if k != "last")
        rows = res[key]
        span_min = (rows[-1][0] - rows[0][0]) / 60 if len(rows) > 1 else 0
        print(f"interval={interval:5d} rows={len(rows):4d} first={fmt(rows[0][0])} "
              f"last={fmt(rows[-1][0])} span_min={span_min:.0f} cols={len(rows[0])}")
    except Exception as exc:  # noqa: BLE001
        print(f"interval={interval:5d} FAILED {exc}")
    time.sleep(0.5)

# can `since` reach a fixed old date? 2026-08-13 00:00 UTC
target = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp())
for interval in (1, 5, 60, 240):
    try:
        doc = get(f"{BASE}?pair=XBTUSD&interval={interval}&since={target}")
        res = doc["result"]
        key = next(k for k in res if k != "last")
        rows = res[key]
        print(f"since-anchor interval={interval:5d}: rows={len(rows)} "
              f"first={fmt(rows[0][0])} last={fmt(rows[-1][0])}")
    except Exception as exc:  # noqa: BLE001
        print(f"since-anchor interval={interval:5d} FAILED {exc}")
    time.sleep(0.5)
