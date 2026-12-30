"""Fetch real Kraken 1h OHLC bars for every contest coin.

Source: Kraken public OHLC API, interval=60. Each row stores the exchange
OHLC (open, high, low, close), base volume, and the trade count. The API
returns the latest 720 bars per pair, so the stored file records the real
coverage of every pair.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SB = Path(__file__).resolve().parent
OUT_NPZ = SB / "paper_twin_2026_12_29_kraken_1h_bars.npz"
OUT_JSON = SB / "paper_twin_2026_12_29_kraken_1h_bars_meta.json"

COINS = [
    "BTCUSD", "ETHUSD", "LINKUSD", "BCHUSD", "XDGUSD", "ARBUSD", "AAVEUSD",
    "AVAXUSD", "BNBUSD", "CRVUSD", "DOTUSD", "FILUSD", "GRASSUSD", "ADAUSD",
    "HBARUSD", "INJUSD", "KAITOUSD", "LDOUSD", "LTCUSD", "MOODENGUSD",
    "NEARUSD", "PNUTUSD", "SOLUSD", "SUSD", "TRUMPUSD", "UNIUSD", "WLDUSD",
    "XRPUSD", "ALGOUSD", "APTUSD", "ATOMUSD", "ETCUSD", "JTOUSD", "JUPUSD",
    "ONDOUSD", "OPUSD", "POLUSD", "POPCATUSD", "RENDERUSD", "STXUSD",
    "SUIUSD", "TAOUSD", "TIAUSD", "TRXUSD", "WIFUSD", "AIXBTUSD",
    "ASTERUSD", "FARTCOINUSD", "HYPEUSD", "PENGUUSD", "PUMPUSD",
    "VIRTUALUSD", "XPLUSD", "ZECUSD",
]
PAIRS = [
    "BTC/USD", "ETH/USD", "LINK/USD", "BCH/USD", "DOGE/USD", "ARB/USD",
    "AAVE/USD", "AVAX/USD", "BNB/USD", "CRV/USD", "DOT/USD", "FIL/USD",
    "GRASS/USD", "ADA/USD", "HBAR/USD", "INJ/USD", "KAITO/USD", "LDO/USD",
    "LTC/USD", "MOODENG/USD", "NEAR/USD", "PNUT/USD", "SOL/USD", "S/USD",
    "TRUMP/USD", "UNI/USD", "WLD/USD", "XRP/USD", "ALGO/USD", "APT/USD",
    "ATOM/USD", "ETC/USD", "JTO/USD", "JUP/USD", "ONDO/USD", "OP/USD",
    "POL/USD", "POPCAT/USD", "RENDER/USD", "STX/USD", "SUI/USD", "TAO/USD",
    "TIA/USD", "TRX/USD", "WIF/USD", "AIXBT/USD", "ASTER/USD",
    "FARTCOIN/USD", "HYPE/USD", "PENGU/USD", "PUMP/USD", "VIRTUAL/USD",
    "XPL/USD", "ZEC/USD",
]
ALIAS = {"BTC": "XBT", "DOGE": "XDG"}


def get_json(url: str, tries: int = 4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ScoutTwinBars/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))


def pair_ids():
    d = get_json("https://api.kraken.com/0/public/AssetPairs")["result"]
    ws = {(v.get("wsname") or ""): k for k, v in d.items()}
    alt = {(v.get("altname") or ""): k for k, v in d.items()}
    out = {}
    for pair in PAIRS:
        base, quote = pair.split("/")
        for cand in (pair, f"{ALIAS.get(base, base)}/{quote}", base + quote,
                     ALIAS.get(base, base) + quote):
            if cand in ws:
                out[pair] = ws[cand]
                break
            if cand in alt:
                out[pair] = alt[cand]
                break
        if pair not in out:
            raise RuntimeError(f"no Kraken pair id for {pair}")
    return out


def fetch_pair(item):
    coin, pair, pid = item
    # First fetch without since (returns the latest 720 bars), then try a
    # since earlier than the first bar in case Kraken has more history.
    url = f"https://api.kraken.com/0/public/OHLC?pair={pid}&interval=60"
    r = get_json(url)
    if r.get("error"):
        raise RuntimeError(f"{pair}: {r['error']}")
    res = r["result"]
    key = next(k for k in res if k != "last")
    rows = {int(x[0]): x for x in res[key]}
    for _ in range(6):
        first = min(rows) if rows else 0
        if not first:
            break
        r2 = get_json(url + f"&since={first - 720 * 3600}")
        if r2.get("error"):
            break
        res2 = r2["result"]
        key2 = next(k for k in res2 if k != "last")
        new = {int(x[0]): x for x in res2[key2]}
        before = len(rows)
        rows.update(new)
        if len(rows) == before:
            break
    arr = [rows[t] for t in sorted(rows)]
    ts = np.array([int(x[0]) for x in arr], dtype=np.int64)
    o = np.array([float(x[1]) for x in arr], dtype=np.float64)
    h = np.array([float(x[2]) for x in arr], dtype=np.float64)
    lo = np.array([float(x[3]) for x in arr], dtype=np.float64)
    c = np.array([float(x[4]) for x in arr], dtype=np.float64)
    v = np.array([float(x[6]) for x in arr], dtype=np.float64)
    n = np.array([int(x[7]) for x in arr], dtype=np.int64)
    return coin, pair, pid, ts, o, h, lo, c, v, n


def main():
    t0 = time.time()
    pids = pair_ids()
    tasks = [(c, p, pids[p]) for c, p in zip(COINS, PAIRS)]
    out = {}
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_pair, t): t for t in tasks}
        for fut in concurrent.futures.as_completed(futs):
            coin = futs[fut][0]
            try:
                out[coin] = fut.result()
            except Exception as exc:
                errors.append({"coin": coin, "error": str(exc)})
                print("ERROR", coin, exc, flush=True)
    if errors:
        raise SystemExit(f"fetch errors: {errors}")
    # Common arrays are saved per coin with variable length via object arrays
    # (npz allows each coin its own length).
    payload = {}
    meta = {
        "source": "Kraken public OHLC API https://api.kraken.com/0/public/OHLC?interval=60",
        "interval_minutes": 60,
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": ("Real exchange 1h OHLC including the current/forming candle and full "
                 "exchange volume. Kraken public OHLC serves at most the latest 720 "
                 "bars per call; older tape dates before the returned start are not "
                 "available from this endpoint."),
        "coins": {},
    }
    for coin in COINS:
        _, pair, pid, ts, o, h, lo, c, v, n = out[coin]
        payload[f"{coin}__ts"] = ts
        payload[f"{coin}__open"] = o
        payload[f"{coin}__high"] = h
        payload[f"{coin}__low"] = lo
        payload[f"{coin}__close"] = c
        payload[f"{coin}__volume"] = v
        payload[f"{coin}__trades"] = n
        meta["coins"][coin] = {
            "pair": pair, "kraken_pair_id": pid, "bars": int(len(ts)),
            "first_ts": int(ts[0]), "last_ts": int(ts[-1]),
            "first_utc": datetime.fromtimestamp(int(ts[0]), timezone.utc).isoformat(),
            "last_utc": datetime.fromtimestamp(int(ts[-1]), timezone.utc).isoformat(),
            "first_close": float(c[0]), "last_close": float(c[-1]),
        }
    np.savez_compressed(OUT_NPZ, **payload)
    OUT_JSON.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    h = hashlib.sha256(OUT_NPZ.read_bytes()).hexdigest()
    meta["npz_sha256"] = h
    meta["npz_bytes"] = OUT_NPZ.stat().st_size
    meta["seconds"] = round(time.time() - t0, 1)
    OUT_JSON.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    counts = [v["bars"] for v in meta["coins"].values()]
    print("wrote", OUT_NPZ, "bytes", meta["npz_bytes"], "sha256", h)
    print("bars min/max", min(counts), max(counts), "seconds", meta["seconds"])


if __name__ == "__main__":
    main()
