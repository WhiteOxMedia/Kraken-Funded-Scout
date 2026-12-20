"""Live Kraken public daily and hourly prices for the paper watch.

Replaces the cached 5m tape in the paper watch.  Two public OHLC feeds:
  hourly (interval=60)  last 721 bars  -> entry/exit/stop/hold simulation
  daily  (interval=1440) last 721 bars -> the daily tide switch (BTC daily MA)

The raw feed is cached in paper_plan_loop/live_market.json.  When the network
fails, the loop falls back to the last cache and marks it stale.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import config as C
from .tape import Tape

KRAKEN_PAIR = {c: ("XBTUSD" if c == "BTC" else f"{c}USD") for c in C.LIVE_UNIVERSE}
HOURLY = 60
DAILY = 1440
MIN_HOURLY_BARS = 200
MIN_DAILY_BARS = 30


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch_ohlc(coin: str, interval: int, timeout: float = 15.0,
               now: float | None = None) -> list[list[float]]:
    """Fetch Kraken public OHLC rows [ts, open, high, low, close] for one coin."""
    pair = KRAKEN_PAIR.get(coin, f"{coin}USD")
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval={interval}"
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout-plan-loop/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        doc = json.load(resp)
    if doc.get("error"):
        raise RuntimeError(f"{pair}/{interval}: {doc['error']}")
    res = doc.get("result") or {}
    keys = [k for k in res if k != "last"]
    if not keys:
        raise RuntimeError(f"{pair}/{interval}: no rows")
    rows = [[int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])]
            for r in res[keys[0]]]
    now = time.time() if now is None else float(now)
    # Drop the still-open bar so a watch never reads an unfinished candle.
    if rows and rows[-1][0] + interval * 60 > now:
        rows = rows[:-1]
    return rows


def fetch_live_market(coins=None, now: float | None = None, timeout: float = 15.0,
                      workers: int = 8) -> dict:
    """Fetch hourly and daily bars for the live universe (parallel)."""
    coins = list(coins or C.LIVE_UNIVERSE)
    tasks = [(c, HOURLY) for c in coins] + [(c, DAILY) for c in coins]

    def job(task):
        coin, interval = task
        try:
            return coin, interval, fetch_ohlc(coin, interval, timeout=timeout, now=now), None
        except Exception as exc:  # one bad coin must not stop the feed
            return coin, interval, None, str(exc)

    raw = {"fetched_at": _now_iso(), "source": "kraken public OHLC 60 and 1440",
           "hourly": {}, "daily": {}, "errors": []}
    with ThreadPoolExecutor(max_workers=max(1, int(workers))) as ex:
        for coin, interval, rows, err in ex.map(job, tasks):
            key = "hourly" if interval == HOURLY else "daily"
            if rows:
                raw[key][coin] = rows
            else:
                raw["errors"].append(f"{coin}/{interval}: {err}")
    if "BTC" not in raw["hourly"] or "BTC" not in raw["daily"]:
        raise RuntimeError("live feed has no BTC bars: " + "; ".join(raw["errors"][:3]))
    return raw


def _spread_for(coins: list[str]) -> np.ndarray:
    out = np.full(len(coins), C.DEFAULT_SPREAD_PCT, dtype=np.float64)
    try:
        table = json.loads(Path(C.SPREAD_PATH).read_text(encoding="utf-8")).get("pairs") or {}
        for i, c in enumerate(coins):
            rec = table.get(c) or {}
            val = rec.get("avg_pct")
            if val is not None and 0.0 <= float(val) <= 5.0:
                out[i] = float(val)
    except (OSError, ValueError):
        pass
    return out


def _aligned_matrix(raw: dict, key: str, min_bars: int):
    """Align OHLC rows across coins on common timestamps."""
    feed = raw.get(key) or {}
    coins = [c for c in sorted(feed) if len(feed[c]) >= min_bars]
    if not coins:
        return None
    ts_sets = [set(int(r[0]) for r in feed[c]) for c in coins]
    common = sorted(set.intersection(*ts_sets))
    if len(common) < min_bars:
        return None
    by_coin = []
    for c in coins:
        m = {int(r[0]): r for r in feed[c]}
        by_coin.append([m[t] for t in common])
    p, t = len(coins), len(common)
    o = np.empty((p, t)); h = np.empty((p, t)); l = np.empty((p, t)); cl = np.empty((p, t))
    for i, rows in enumerate(by_coin):
        arr = np.asarray(rows, dtype=np.float64)
        o[i], h[i], l[i], cl[i] = arr[:, 1], arr[:, 2], arr[:, 3], arr[:, 4]
    return coins, np.asarray(common, dtype=np.int64), o, h, l, cl


def build_tapes(raw: dict) -> dict:
    """Build the hourly Tape (with daily tide info) from raw Kraken OHLC."""
    h = _aligned_matrix(raw, "hourly", MIN_HOURLY_BARS)
    if h is None:
        raise ValueError("hourly feed is too short or not aligned")
    coins, ts, o, hi, lo, cl = h
    spread = _spread_for(coins)
    d = _aligned_matrix(raw, "daily", MIN_DAILY_BARS)
    daily = None
    if d is not None:
        d_coins, d_ts, _do, _dh, _dl, d_cl = d
        daily = {"ts": d_ts, "pairs": d_coins, "close": d_cl}
    tape = Tape(coins, ts, o, hi, lo, cl, spread, daily=daily)
    return {
        "hourly": tape,
        "daily": daily,
        "coins": coins,
        "daily_coins": list(daily["pairs"]) if daily else [],
        "fetched_at": raw.get("fetched_at"),
        "source": raw.get("source"),
        "hourly_bars": int(len(ts)),
        "daily_bars": int(len(daily["ts"])) if daily else 0,
        "hourly_from_ts": int(ts[0]) if len(ts) else None,
        "hourly_to_ts": int(ts[-1]) if len(ts) else None,
        "errors": list(raw.get("errors") or []),
        "used_cache": False,
    }


def _write_raw(path: Path, raw: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(raw), encoding="utf-8")
    os.replace(tmp, path)


def load_live_market(coins=None, cache_path=None, fetch: bool = True,
                     now: float | None = None) -> dict:
    """Fetch fresh hourly+daily bars, fall back to the last cache on failure."""
    path = Path(cache_path or C.PAPER_LIVE_CACHE)
    raw = None
    if fetch:
        try:
            raw = fetch_live_market(coins=coins, now=now)
            _write_raw(path, raw)
        except Exception:
            raw = None
    if raw is None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            raise RuntimeError(f"no live market data: {exc}")
        out = build_tapes(raw)
        out["used_cache"] = True
        out["fetched_at"] = raw.get("fetched_at")
        return out
    out = build_tapes(raw)
    out["used_cache"] = False
    return out
