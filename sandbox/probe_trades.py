"""Probe Kraken /public/Trades retention and paging cost back to 2026-08-13."""
import json
import time
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.kraken.com/0/public/Trades"
START = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp() * 1_000_000_000)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout/sandbox-probe"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


for pair in ("XRPUSD", "XBTUSD", "ZECUSD"):
    try:
        doc = get(f"{BASE}?pair={pair}&since={START}&count=1000")
        res = doc["result"]
        key = next(k for k in res if k != "last")
        rows = res[key]
        print(f"{pair}: errors={doc['score'] if 'score' in doc else doc['error']} rows={len(rows)} "
              f"first={datetime.fromtimestamp(rows[0][2], timezone.utc):%Y-%m-%d %H:%M} "
              f"last={datetime.fromtimestamp(rows[-1][2], timezone.utc):%Y-%m-%d %H:%M} "
              f"sample={rows[0]}")
    except Exception as exc:  # noqa: BLE001
        print(f"{pair}: FAILED {exc}")
    time.sleep(1.0)
