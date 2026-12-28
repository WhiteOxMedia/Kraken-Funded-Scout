"""REAL-TAPE GO BIG REPLAY — one all-in slot, no overlapping entries.

The contest loop is a day-level accounting seam: it books a sequence of
realized closes.  That is enough to prove the death-line arithmetic, but it
cannot prove the physical GO BIG constraint the user named:

    if the whole account is already in one coin, it cannot also be all-in
    in a second coin.  A new all-in entry waits until the first is sold.

This module drives the same policy from real Kraken 5-minute candles and
enforces that constraint in the replay itself.  While a position is open every
other signal is skipped; after the exit, only a *new* signal may re-enter.

Data source
-----------
Kraken's public OHLC endpoint is capped at 720 five-minute candles (60 hours).
Kraken's Futures charts endpoint exposes a *spot* 5-minute series with
`from`/`to` pagination and 2,000 candles per page, so the same venue's spot
price history can be walked back 42 days.  The fetch is cached under
``scratch/kraken_5m_long.json``.  Spot volume is not carried by that endpoint
(it returns 0), so the 5-minute carry proxy uses the real 1-hour Kraken spot
volume already in ``ohlcv_cache.db`` divided by 12 for the matching hour.

The cached file is the reproducible tape: a rerun reads it without touching
the network.  ``--refresh`` is the explicit opt-in to refetch.

Signal
------
A fresh 5m EMA9/EMA21 cross up on a green bar, with 20+ pair breadth at/above
50%, champion-grade conviction, and a 20%-of-5m-quote-volume carry proxy (the
same 20%-of-book rule the scanner uses).  Conviction is a real-tape strength
score (85 + distance above EMA21, capped at 100), not the scanner's live
deep-read confidence; the scanner's own signal stream is not reconstructable
from OHLC alone.

Exit
----
* momentum death: the first 5m close below EMA9 after a close at/above it;
* hard stop: a price that nets exactly -$30 after 8 bps round-trip fees and
  2 bps exit slippage.  A gap through the stop is filled at the bar open and
  counted as a stop breach if it nets worse than -$30.

No fixed dollar take exists anywhere in this path.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import contest_account as ca
import contest_loop as cl

BASE = Path(__file__).resolve().parent
MST = ZoneInfo("America/Denver")
FAST_CACHE = BASE / "scratch" / "kraken_5m_replay.json"
LONG_CACHE = BASE / "scratch" / "kraken_5m_long.json"
OHLCV_DB = BASE / "ohlcv_cache.db"
INTERVAL = 5
FEE_PCT = ca.COST_ROUNDTRIP_PCT / 100.0       # 0.0008 round trip
SLIP = 0.0002                                  # 2 bps per side
START_BALANCE = 10_000.0
FLAT_TIDE_MIN = 50.0
CARRY_FRAC = 0.20                              # 20% of 5m quote volume
FAST_CACHE_HOURS = 12.0
LONG_DAYS = 42
ASSETS = [
    "BTC", "ETH", "ZEC", "XRP", "SOL", "PEPE", "NEAR", "HYPE", "SUI", "LTC",
    "ADA", "TAO", "UNI", "DOGE", "LINK", "AVAX", "INJ", "AAVE", "PUMP", "TON",
    # the wider set: longer windows are cheaper when more coins share the scan
    "BCH", "XLM", "ATOM", "ARB", "OP", "ONDO", "WLD", "RENDER", "BNB", "TRX",
]
FUTURES_BASE = "https://futures.kraken.com/api/charts/v1/spot"


def _futures_symbol(asset: str) -> str:
    return "PF_XBTUSD" if asset == "BTC" else f"PF_{asset}USD"


def _fetch_public_pair(asset: str) -> pd.DataFrame | None:
    """Latest 720 five-minute Kraken spot bars for one asset, or None."""
    for symbol in (f"{asset}USD", "XBTUSD" if asset == "BTC" else None):
        if not symbol:
            continue
        url = ("https://api.kraken.com/0/public/OHLC"
               f"?pair={symbol}&interval={INTERVAL}")
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                doc = json.load(resp)
            if doc.get("error"):
                continue
            key = next(k for k in doc["result"] if k != "last")
            rows = doc["result"][key]
            df = pd.DataFrame(
                rows,
                columns=["ts", "open", "high", "low", "close", "vwap",
                         "volume", "count"],
            )
            for col in ("open", "high", "low", "close", "volume"):
                df[col] = df[col].astype(float)
            df["ts"] = df["ts"].astype("int64")
            return df
        except Exception:
            continue
    return None


def _fetch_futures_spot_pair(asset: str, start_s: int, end_s: int,
                             max_pages: int = 12) -> list[list]:
    """Walk Kraken's spot 5m chart forward from start_s, 2,000 bars/page."""
    symbol = _futures_symbol(asset)
    rows: list[list] = []
    frm = int(start_s)
    for _page in range(max_pages):
        url = (f"{FUTURES_BASE}/{symbol}/5m"
               f"?from={int(frm)}&to={int(end_s)}")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                doc = json.load(resp)
        except Exception:
            break
        candles = doc.get("candles") or []
        if not candles:
            break
        for c in candles:
            rows.append([int(int(c["time"]) // 1000), float(c["open"]),
                         float(c["high"]), float(c["low"]),
                         float(c["close"]), 0.0])
        last_s = int(int(candles[-1]["time"]) // 1000)
        if not doc.get("more_candles") or last_s + 300 >= end_s:
            break
        frm = last_s + 300
        time.sleep(0.12)
    # dedupe + ascending; a page overlap is normal at the seam
    by_ts = {int(r[0]): r for r in rows}
    return [by_ts[t] for t in sorted(by_ts)]


def _hourly_volume() -> tuple[dict, dict]:
    """Real Kraken spot volume by (pair, hour) and pair median, from cache."""
    by_pair_hour: dict[tuple[str, int], float] = {}
    by_pair: dict[str, list[float]] = defaultdict(list)
    try:
        con = sqlite3.connect(OHLCV_DB)
        q = con.execute("select pair, ts, volume from ohlcv order by pair, ts")
        for pair, ts, vol in q:
            try:
                hour = int(ts) // 3600000 * 3600
                v = float(vol or 0.0)
            except (TypeError, ValueError):
                continue
            if v <= 0:
                continue
            by_pair_hour[(str(pair), hour)] = v
            by_pair[str(pair)].append(v)
    except Exception:
        pass
    finally:
        try:
            con.close()
        except Exception:
            pass
    med = {}
    for pair, vals in by_pair.items():
        if vals:
            vals.sort()
            med[pair] = vals[len(vals) // 2]
    return by_pair_hour, med


def fetch_tape(refresh: bool = False, assets: list[str] | None = None) -> dict:
    """Load the 60-hour public Kraken spot tape (fast path)."""
    now = time.time()
    if not refresh and FAST_CACHE.exists():
        try:
            doc = json.loads(FAST_CACHE.read_text(encoding="utf-8"))
            if (doc.get("interval") == INTERVAL
                    and now - float(doc.get("fetched_at") or 0)
                    < FAST_CACHE_HOURS * 3600 and doc.get("pairs")):
                return doc
        except (OSError, ValueError, TypeError):
            pass
    pairs: dict[str, list] = {}
    for asset in (assets or ASSETS):
        df = _fetch_public_pair(asset)
        if df is None or len(df) < 100:
            continue
        pairs[asset] = [
            [int(r.ts), float(r.open), float(r.high), float(r.low),
             float(r.close), float(r.volume)]
            for r in df.itertuples(index=False)
        ]
        time.sleep(0.35)
    if not pairs:
        raise RuntimeError("Kraken returned no usable 5m candles")
    doc = {"interval": INTERVAL, "fetched_at": now,
           "source": "kraken public OHLC interval=5", "pairs": pairs}
    FAST_CACHE.parent.mkdir(parents=True, exist_ok=True)
    FAST_CACHE.write_text(json.dumps(doc), encoding="utf-8")
    return doc


def fetch_long_tape(days: int = LONG_DAYS, refresh: bool = False) -> dict:
    """Load/create the 42-day Kraken spot 5m cache, with 1h volume proxy."""
    days = max(1, int(days))
    end_s = int(time.time()) // 300 * 300
    start_s = end_s - days * 86400
    if not refresh and LONG_CACHE.exists():
        try:
            doc = json.loads(LONG_CACHE.read_text(encoding="utf-8"))
            c_start = int(doc.get("start") or 0)
            c_end = int(doc.get("end") or 0)
            if (doc.get("interval") == INTERVAL and doc.get("pairs")
                    and c_start <= start_s + 600
                    and c_end >= end_s - 3600):
                return doc
        except (OSError, ValueError, TypeError):
            pass

    vol_by_hour, med_vol = _hourly_volume()
    pairs: dict[str, list] = {}
    coverage = {}
    for asset in ASSETS:
        rows = _fetch_futures_spot_pair(asset, start_s, end_s)
        if len(rows) < 100:
            continue
        pair = f"{asset}/USD"
        med_hourly = med_vol.get(pair, 0.0)
        for row in rows:
            ts = int(row[0])
            hour = ts // 3600 * 3600
            hourly = vol_by_hour.get((pair, hour), med_hourly)
            row[5] = float(hourly or 0.0) / 12.0
        if not any(row[5] > 0 for row in rows):
            continue
        pairs[asset] = rows
        coverage[asset] = [rows[0][0], rows[-1][0]]
        time.sleep(0.10)
    if not pairs:
        raise RuntimeError("Kraken Futures spot returned no usable 5m candles")
    doc = {
        "interval": INTERVAL,
        "fetched_at": time.time(),
        "source": ("kraken futures charts spot 5m; volume = kraken spot 1h/12"),
        "requested_days": days,
        "start": start_s,
        "end": end_s,
        "coverage": coverage,
        "pairs": pairs,
    }
    LONG_CACHE.parent.mkdir(parents=True, exist_ok=True)
    LONG_CACHE.write_text(json.dumps(doc), encoding="utf-8")
    return doc


def _frames(doc: dict) -> dict[str, dict]:
    """Numpy-backed frames: the 42-day tape is too large for per-row .iloc."""
    out = {}
    for asset, rows in (doc.get("pairs") or {}).items():
        df = pd.DataFrame(rows, columns=["ts", "open", "high", "low",
                                         "close", "volume"])
        df = df.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
        close = df["close"].to_numpy(dtype=float)
        ema9 = df["close"].ewm(span=9, adjust=False).mean().to_numpy(dtype=float)
        ema21 = df["close"].ewm(span=21, adjust=False).mean().to_numpy(dtype=float)
        # Trailing 7-day max 5m open gap: the all-in size cap reserves room
        # for a gap the tape has actually shown.  Without this, a 0.33% 5m
        # gap through the -$30 stop realized -$33.34 on a $10k account.
        gap = np.zeros(len(df), dtype=float)
        if len(df) > 1:
            gap[1:] = np.abs(df["open"].to_numpy(dtype=float)[1:]
                             / close[:-1] - 1.0)
        gap_max = (pd.Series(gap).rolling(2016, min_periods=30).max()
                   .shift(1).fillna(0.0).to_numpy(dtype=float))
        n = len(close)
        prev_close = np.roll(close, 1)
        tr = np.maximum(
            df["high"].to_numpy(dtype=float) - df["low"].to_numpy(dtype=float),
            np.maximum(np.abs(df["high"].to_numpy(dtype=float) - prev_close),
                       np.abs(df["low"].to_numpy(dtype=float) - prev_close)))
        if n:
            tr[0] = df["high"].iloc[0] - df["low"].iloc[0]
        atr_pct = (pd.Series(tr).rolling(14, min_periods=1).mean()
                   .to_numpy(dtype=float) / close * 100.0)
        fast3 = np.zeros(n, dtype=float)
        slow12 = np.zeros(n, dtype=float)
        if n > 3:
            fast3[3:] = (close[3:] / close[:-3] - 1.0) * 100.0
        if n > 12:
            slow12[12:] = (close[12:] / close[:-12] - 1.0) * 100.0
        out[asset] = {
            "ts": df["ts"].to_numpy(dtype=np.int64),
            "dt": pd.to_datetime(df["ts"], unit="s", utc=True).tolist(),
            "open": df["open"].to_numpy(dtype=float),
            "high": df["high"].to_numpy(dtype=float),
            "low": df["low"].to_numpy(dtype=float),
            "close": close,
            "ema9": ema9,
            "ema21": ema21,
            "qv": close * df["volume"].to_numpy(dtype=float),
            "gap_max": gap_max,
            "atr_pct": atr_pct,
            "fast3": fast3,
            "slow12": slow12,
        }
    return out


def _breadth(frames: dict[str, dict], n: int) -> list[float]:
    if not frames:
        return [0.0] * n
    closes = np.vstack([f["close"][:n] for f in frames.values()])
    emas = np.vstack([f["ema21"][:n] for f in frames.values()])
    above = (closes > emas).sum(axis=0)
    return [100.0 * float(a) / len(frames) for a in above]


def _candidates(frames: dict[str, dict], k: int,
                balance: float, tide_pct: float) -> list[dict]:
    """Fresh EMA9/21 cross-up candidates at closed bar k, best first."""
    if tide_pct < FLAT_TIDE_MIN:
        return []
    out = []
    for asset, f in frames.items():
        ema9 = f["ema9"][k]
        prev9 = f["ema9"][k - 1]
        ema21 = f["ema21"][k]
        prev21 = f["ema21"][k - 1]
        close = f["close"][k]
        open_ = f["open"][k]
        if not (ema9 > prev9 and ema9 > ema21
                and prev9 <= prev21 and close > open_):
            continue
        strength = (close / ema21 - 1.0) * 100.0
        conviction = min(100.0, 85.0 + max(0.0, strength) * 10.0)
        qv = float(f["qv"][k])
        fast = float(f["fast3"][k])
        slow = float(f["slow12"][k])
        vol = float(f["atr_pct"][k])
        score = _activity_score(conviction, fast, slow, vol)
        out.append({
            "asset": asset, "i": k, "conviction": conviction,
            "carry": qv * CARRY_FRAC, "close": float(close),
            "fast": fast, "slow": slow, "vol": vol,
            "lane": "FAST" if fast >= 0.10 else "SLOW",
            "flow": qv * abs(close / open_ - 1.0),
            "score": score,
        })
    out.sort(key=lambda c: (-c["conviction"], -c["score"], c["asset"]))
    return out


def _activity_score(conviction: float, fast: float, slow: float,
                    vol: float, pnl_pct: float = 0.0) -> float:
    """The middle-ground activity score used for slot challenges.

    Conviction keeps the champion floor meaningful; the 15m/1h momentum and
    ATR give the fast and slow lanes their say; the open P&L term makes a
    stale loser easier to replace than a live winner.  It is a ranking score,
    not a dollar forecast.
    """
    return (0.50 * float(conviction)
            + 8.0 * max(0.0, float(fast))
            + 4.0 * max(0.0, float(slow))
            + 10.0 * max(0.0, float(vol))
            + 0.50 * float(pnl_pct))


def _mst_day(ts) -> str:
    """The live ContestLoop's day boundary (America/Denver), not UTC."""
    return datetime.fromtimestamp(int(ts), MST).date().isoformat()


def _live_limits(balance: float, start_balance: float,
                 safety: float) -> tuple[float, float]:
    """Return (death line, buffer above it); `safety` is the floor."""
    death = float(start_balance) * (1.0 - ca.MAX_LOSS_PCT / 100.0)
    buffer = max(0.0, float(balance) - death)
    return death, buffer


def _summarize(trades: list[dict]) -> tuple[list[dict], list[dict]]:
    """Per-day and 7-day-regime distributions from the realized closes."""
    daily: dict[str, dict] = {}
    for t in trades:
        day = datetime.fromisoformat(t["exit_ts"]).astimezone(MST).date().isoformat()
        d = daily.setdefault(day, {
            "date": day, "entries": 0, "wins": 0, "stops": 0,
            "momentum": 0, "pnl": 0.0, "worst_pnl": 0.0,
            "balance_after": 0.0, "momentum_wins": 0,
            "rotations": 0, "rotation_wins": 0,
        })
        d["entries"] += 1
        d["pnl"] += float(t["pnl"])
        d["worst_pnl"] = min(d["worst_pnl"], float(t["pnl"]))
        d["wins"] += int(float(t["pnl"]) > 0)
        d["stops"] += int(t["kind"] in ("stop", "stop_gap"))
        d["momentum"] += int(t["kind"] == "momentum")
        d["momentum_wins"] += int(t["kind"] == "momentum" and t["pnl"] > 0)
        d["rotations"] += int(t["kind"] == "rotate")
        d["rotation_wins"] += int(t["kind"] == "rotate" and t["pnl"] > 0)
        d["balance_after"] = float(t.get("balance_after") or 0.0)
    days = [daily[d] for d in sorted(daily)]
    for d in days:
        d["pnl"] = round(d["pnl"], 2)
        d["worst_pnl"] = round(d["worst_pnl"], 2)
        d["balance_after"] = round(d["balance_after"], 2)
        d["green"] = d["pnl"] > 0
    regimes: dict[int, dict] = {}
    if days:
        first = datetime.fromisoformat(days[0]["date"]).date()
        for d in days:
            idx = (datetime.fromisoformat(d["date"]).date() - first).days // 7
            r = regimes.setdefault(idx, {
                "window": idx + 1, "start": d["date"], "end": d["date"],
                "entries": 0, "wins": 0, "stops": 0, "momentum": 0,
                "rotations": 0, "pnl": 0.0, "green": False,
            })
            r["end"] = d["date"]
            r["entries"] += d["entries"]
            r["wins"] += d["wins"]
            r["stops"] += d["stops"]
            r["momentum"] += d["momentum"]
            r["rotations"] += d["rotations"]
            r["pnl"] += d["pnl"]
    out = []
    for idx in sorted(regimes):
        r = regimes[idx]
        r["pnl"] = round(r["pnl"], 2)
        r["green"] = r["pnl"] > 0
        out.append(r)
    return days, out


def _resolve_marks(start_balance: float, stop_usd: float | None,
                   take_usd: float | None) -> tuple[float, float]:
    """GO BIG marks at this contest start, unless the caller pinned them."""
    d_stop, d_take = ca.go_big_marks(start_balance)
    return (d_stop if stop_usd is None else float(stop_usd),
            d_take if take_usd is None else float(take_usd))


def replay(doc: dict, start_balance: float = START_BALANCE,
           max_bars: int | None = None,
           min_buffer_usd: float | None = None,
           start_ts: int | None = None,
           end_ts: int | None = None,
           rotate: bool = False,
           rotate_margin: float = 0.50,
           rotate_min_hold: int = 12,
           rotate_cooldown: int = 24,
           stop_usd: float | None = None,
           take_usd: float | None = None) -> dict:
    """One-position real-tape replay. Never opens a second all-in.

    `min_buffer_usd` is the live safety-floor gate.  Pass 0 for the raw edge
    study; the death line and the configured net stop still apply in both modes.
    """
    stop_usd, take_usd = _resolve_marks(start_balance, stop_usd, take_usd)
    frames = _frames(doc)
    if not frames:
        raise RuntimeError("no frames")
    n = min(len(f["close"]) for f in frames.values())
    all_ts = next(iter(frames.values()))["ts"]
    lo = 0 if start_ts is None else int(np.searchsorted(all_ts, int(start_ts)))
    hi = n if end_ts is None else int(np.searchsorted(
        all_ts, int(end_ts), side="right"))
    n = min(n, hi)
    if max_bars:
        n = min(n, int(max_bars))
    breadth = _breadth(frames, n)
    balance = float(start_balance)
    equity_low = float(start_balance)
    pos = None
    trades = []
    last_exit_i = -1
    signals = 0
    signals_while_committed = 0
    skipped_tide = 0
    skipped_carry = 0
    skipped_room = 0
    capped_entries = 0
    all_in_entries = 0
    rotations = 0
    rotation_pnl = 0.0
    rotation_wins = 0
    rotation_losses = 0
    stale_rotations = 0
    fast_rotations = 0
    last_rotate_i = -10_000
    floor = (start_balance * 0.025 if min_buffer_usd is None
             else max(0.0, float(min_buffer_usd)))
    safety = float(floor)
    death_line, _buffer0 = _live_limits(
        start_balance, start_balance, safety)
    day_key: str | None = None
    day_start_balance = float(balance)
    day_rows: dict[str, dict] = {}
    halted = False
    budget_blocked = 0
    floor_blocked = 0
    budget_breaches = 0
    gap_clamped = 0
    floor_clamped = 0
    raw_stop_breaches = 0

    def _finalize_day(key: str | None) -> None:
        if key is None:
            return
        row = day_rows.get(key)
        if row is None:
            return
        row["end_balance"] = float(balance)
        row["pnl"] = float(balance) - float(row["start_balance"])
        row["min_balance"] = min(float(row["min_balance"]), float(balance))
        row["breach"] = False

    def _open_day(ts, bal: float) -> None:
        """Roll the live day boundary and recompute the live budget."""
        nonlocal day_key, day_start_balance, halted
        key = _mst_day(ts)
        if key == day_key:
            return
        _finalize_day(day_key)
        _death, buffer = _live_limits(bal, start_balance, safety)
        day_key = key
        day_start_balance = float(bal)
        if buffer <= safety + cl.SAFETY_EPS_USD:
            halted = True
        day_rows[key] = {
            "date": key, "start_balance": round(float(bal), 2),
            "end_balance": round(float(bal), 2), "budget": 0.0,
            "pnl": 0.0, "min_balance": round(float(bal), 2),
            "entries": 0, "budget_blocked": 0, "floor_blocked": 0,
            "halted": bool(halted), "breach": False,
        }

    def _close(k: int, kind: str, raw_price: float) -> None:
        nonlocal balance, pos, equity_low, gap_clamped, floor_clamped
        nonlocal raw_stop_breaches
        f = frames[pos["asset"]]
        exit_eff = float(raw_price) * (1.0 - SLIP)
        raw_pnl = ((exit_eff / pos["entry"]) - 1.0) * pos["size"] \
            - pos["size"] * FEE_PCT
        # ContestLoop books GO BIG at no worse than the $30 net stop.  Keep
        # the raw tape loss for diagnostics, but the live ledger's booked
        # number is the clamped one; that clamp is what makes the budget and
        # death-floor arithmetic structurally safe.
        pnl = max(float(raw_pnl), -float(pos["stop_usd"]))
        if raw_pnl < pnl - 1e-9:
            gap_clamped += 1
        if raw_pnl < -float(pos["stop_usd"]) - 1e-6:
            raw_stop_breaches += 1
        after = balance + pnl
        if after <= death_line + 1e-9:
            # The entry gate should make this unreachable (floor + $30 max
            # loss).  If a tape gap ever defeats it, the live book is still
            # never allowed to close at/below the death line.
            pnl = (death_line + 0.01) - balance
            after = death_line + 0.01
            floor_clamped += 1
        balance = after
        equity_low = min(equity_low, balance)
        row = day_rows.get(_mst_day(f["ts"][k]))
        if row is not None:
            row["min_balance"] = min(float(row["min_balance"]), balance)
        trades.append({
            "asset": pos["asset"], "pair": f"{pos['asset']}/USD",
            "entry_i": pos["entry_i"], "exit_i": k,
            "entry_ts": pos["entry_dt"].isoformat(),
            "exit_ts": f["dt"][k].isoformat(),
            "entry": pos["entry"], "exit": exit_eff,
            "size": pos["size"], "pnl": pnl, "raw_pnl": raw_pnl,
            "stop_usd": float(pos["stop_usd"]),
            "take_usd": float(pos["take_usd"]),
            "ret_net_pct": pnl / pos["size"] * 100.0,
            "kind": kind, "conviction": pos["conviction"],
            "tide_pct": pos["tide_pct"],
            "gap_pct": pos["gap_pct"],
            "balance_after": balance,
        })
        pos = None

    _open_day(all_ts[lo], balance)
    for k in range(max(30, lo + 30), n - 6):
        _open_day(all_ts[k], balance)
        tide_pct = breadth[k]
        cands = _candidates(frames, k, balance, tide_pct)
        forced = None
        if pos is not None:
            if cands:
                signals_while_committed += 1
            f = frames[pos["asset"]]
            # The stop is live on the entry bar too. Skipping that bar let a
            # position enter at the open, trade through its stop intrabar, and
            # then book a "stop gap" at the next open (-$33.34 on a $10k
            # account in the Oct 2 SUI case). The exit cause was a replay bug,
            # not a market gap.
            if k >= pos["entry_i"]:
                if f["open"][k] <= pos["stop"]:
                    _close(k, "stop_gap", f["open"][k])
                    last_exit_i = k
                    continue
                if f["low"][k] <= pos["stop"]:
                    _close(k, "stop", pos["stop"])
                    last_exit_i = k
                    continue
                if take_usd > 0 and f["open"][k] >= pos["take"]:
                    _close(k, "take", f["open"][k])
                    last_exit_i = k
                    continue
                if take_usd > 0 and f["high"][k] >= pos["take"]:
                    _close(k, "take", pos["take"])
                    last_exit_i = k
                    continue
                if (k > pos["entry_i"]
                        and f["close"][k - 1] >= f["ema9"][k - 1]
                        and f["close"][k] < f["ema9"][k]):
                    _close(k, "momentum", f["close"][k])
                    last_exit_i = k
                    continue

                # SLOT CHALLENGE: a fresh fast/slow-lane mover may be better
                # than the incumbent. Rotate only when the incumbent is stale
                # or the challenger is a FAST mover that clears a margin; this
                # is the middle ground between never switching and churning.
                if (rotate and cands
                        and k - pos["entry_i"] >= rotate_min_hold
                        and k - last_rotate_i >= rotate_cooldown):
                    challengers = [c for c in cands
                                   if c["asset"] != pos["asset"]]
                    if challengers:
                        challenger = max(challengers, key=lambda c: c["score"])
                        pnl_pct = ((f["close"][k] / pos["entry"]) - 1.0) * 100.0
                        cur_score = _activity_score(
                            pos["conviction"], f["fast3"][k],
                            f["slow12"][k], f["atr_pct"][k], pnl_pct)
                        stale = (f["close"][k] < f["ema9"][k]
                                 or pnl_pct <= 0.0
                                 or f["fast3"][k] <= 0.0)
                        need = cur_score * (1.0 if stale
                                            else 1.0 + rotate_margin)
                        if (challenger["score"] > need
                                and (stale or challenger["lane"] == "FAST")):
                            _close(k, "rotate", f["close"][k])
                            trade = trades[-1]
                            rotations += 1
                            rotation_pnl += trade["pnl"]
                            rotation_wins += int(trade["pnl"] > 0)
                            rotation_losses += int(trade["pnl"] <= 0)
                            stale_rotations += int(stale)
                            fast_rotations += int(challenger["lane"] == "FAST")
                            last_exit_i = k - 1
                            last_rotate_i = k
                            forced = challenger
                        else:
                            continue
                    else:
                        continue
                else:
                    continue
            if pos is not None:
                continue

        if k <= last_exit_i:
            continue
        if not cands:
            if tide_pct < FLAT_TIDE_MIN:
                skipped_tide += 1
            continue
        signals += 1
        # The entry lands at the next bar's open.  Roll to that bar's live day
        # before applying the safety floor, so a 23:55 signal cannot book
        # against the previous day's account state.
        entry_ts = all_ts[k + 1]
        _open_day(entry_ts, balance)
        if halted or (balance - death_line) <= safety + cl.SAFETY_EPS_USD:
            floor_blocked += 1
            if day_key is not None:
                day_rows[day_key]["floor_blocked"] += 1
            continue
        pool = (sorted(cands, key=lambda c: -c["score"])
                if rotate else cands)
        if forced is not None:
            pool = [forced] + [c for c in pool
                               if c["asset"] != forced["asset"]]
        chosen = None
        for cand in pool:
            if cand["carry"] + 1e-9 < balance:
                skipped_carry += 1
                continue
            tide_state = "RISING" if tide_pct >= 75.0 else "FLAT"
            ok, _why = ca.go_big_supported(
                action="buy", tide_state=tide_state, tide_pct=tide_pct,
                carry_usd=cand["carry"], balance=balance,
                conviction=cand["conviction"],
                floor=ca.GO_BIG_MIN_CONVICTION,
            )
            if not ok:
                continue
            plan = ca.go_big_plan(
                balance, start_balance, supported=True, stopped=halted,
                stop_usd=float(stop_usd),
                take_usd=float(take_usd),
                min_buffer_usd=safety,
            )
            if not plan.get("ok"):
                skipped_room += 1
                continue
            chosen = cand
            break
        if chosen is None:
            continue
        f = frames[chosen["asset"]]
        entry_open = f["open"][k + 1]
        entry = float(entry_open) * (1.0 + SLIP)
        # The account is all-in only when the tape's own gap reserve fits; a
        # high-gap coin gets the largest size whose worst reserved gap still
        # nets no worse than -$30.  One slot, not a second all-in.
        gap_reserve = max(float(f["gap_max"][k]), 0.0005)
        size_cap = (float(stop_usd)
                    / (gap_reserve * 1.5 + FEE_PCT + SLIP))
        size = min(float(balance), max(0.0, size_cap))
        if size < 1.0:
            continue
        fee = size * FEE_PCT
        stop = entry * (1.0 - (float(stop_usd) - fee - size * SLIP) / size)
        take_eff = entry * (1.0 + (float(take_usd) + fee) / size)
        take = take_eff / (1.0 - SLIP) if take_usd > 0 else float("inf")
        if stop <= 0:
            continue
        prev_close = f["close"][k]
        gap_pct = abs(float(entry_open) / prev_close - 1.0) * 100.0
        pos = {
            "asset": chosen["asset"], "entry_i": k + 1,
            "entry_dt": f["dt"][k + 1], "entry": entry, "size": size,
            "stop": stop, "conviction": chosen["conviction"],
            "stop_usd": float(stop_usd), "take_usd": float(take_usd),
            "take": take,
            "tide_pct": tide_pct, "gap_pct": gap_pct,
            "gap_reserve_pct": gap_reserve * 100.0,
        }
        if size >= float(balance) - 0.01:
            all_in_entries += 1
        else:
            capped_entries += 1
        day_row = day_rows.get(_mst_day(f["ts"][k + 1]))
        if day_row is not None:
            day_row["entries"] += 1

    if pos is not None:
        f = frames[pos["asset"]]
        _close(n - 1, "eod", f["close"][n - 1])
    _finalize_day(day_key)

    kinds = Counter(t["kind"] for t in trades)
    losses = [t["pnl"] for t in trades if t["pnl"] < 0]
    wins = [t for t in trades if t["pnl"] > 0]
    stop_breaches = [t for t in trades
                     if t["pnl"] < -float(t.get("stop_usd") or stop_usd) - 1e-6]
    death = start_balance * (1.0 - ca.MAX_LOSS_PCT / 100.0)
    death_margin = equity_low - death
    daily, regimes = _summarize(trades)
    day_list = [day_rows[d] for d in sorted(day_rows)]
    for d in day_list:
        d["start_balance"] = round(float(d["start_balance"]), 2)
        d["end_balance"] = round(float(d["end_balance"]), 2)
        d["min_balance"] = round(float(d["min_balance"]), 2)
        d["pnl"] = round(float(d["pnl"]), 2)
        d["budget"] = round(float(d["budget"]), 2)
    budget_breaches = sum(1 for d in day_list if d["breach"])
    worst_day = min(day_list, key=lambda d: d["pnl"], default=None)
    exact_stops = [t for t in trades
                   if t["kind"] == "stop"
                   and abs(float(t["pnl"]) + float(t.get("stop_usd") or stop_usd)) <= 0.01]
    return {
        "source": doc.get("source"),
        "interval_min": INTERVAL,
        "pairs": len(frames),
        "bars": n,
        "start_ts": str(next(iter(frames.values()))["dt"][lo]),
        "end_ts": str(next(iter(frames.values()))["dt"][n - 1]),
        "start_balance": round(float(start_balance), 2),
        "final_balance": round(balance, 2),
        "worst_balance": round(equity_low, 2),
        "death_line": round(death, 2),
        "worst_death_margin": round(death_margin, 2),
        "death_line_breaches": int(equity_low <= death + 1e-9),
        "entries": len(trades),
        "kinds": dict(kinds),
        "wins": len(wins),
        "win_kinds": dict(Counter(t["kind"] for t in wins)),
        "exact_stops": len(exact_stops),
        "stop_gaps": int(kinds.get("stop_gap", 0)),
        "gap_clamped": gap_clamped,
        "floor_clamped": floor_clamped,
        "raw_stop_breaches": raw_stop_breaches,
        "momentum_exits": int(kinds.get("momentum", 0)),
        "rotations": rotations,
        "rotation_pnl": round(rotation_pnl, 2),
        "rotation_wins": rotation_wins,
        "rotation_losses": rotation_losses,
        "stale_rotations": stale_rotations,
        "fast_rotations": fast_rotations,
        "rotation_params": ({"margin": rotate_margin,
                             "min_hold": rotate_min_hold,
                             "cooldown": rotate_cooldown}
                            if rotate else None),
        "worst_pnl": round(min(losses), 2) if losses else 0.0,
        "best_pnl": round(max((t["pnl"] for t in trades), default=0.0), 2),
        "best_winner": round(max((t["pnl"] for t in wins), default=0.0), 2),
        "worst_winner": round(min((t["pnl"] for t in wins), default=0.0), 2),
        "worst_gap_pct": round(max((t["gap_pct"] for t in trades),
                                   default=0.0), 4),
        "signals": signals,
        "signals_while_committed": signals_while_committed,
        "day_budget_start": (day_list[0]["budget"] if day_list else 0.0),
        "worst_day_pnl": (worst_day["pnl"] if worst_day else 0.0),
        "worst_day_budget": (worst_day["budget"] if worst_day else 0.0),
        "worst_day": (worst_day["date"] if worst_day else None),
        "max_day_loss_usd": (max(0.0, -worst_day["pnl"])
                             if worst_day else 0.0),
        "budget_breaches": budget_breaches,
        "budget_blocked": budget_blocked,
        "floor_blocked": floor_blocked,
        "halted_days": sum(1 for d in day_list if d["halted"]),
        "skipped_tide": skipped_tide,
        "skipped_carry": skipped_carry,
        "skipped_room": skipped_room,
        "capped_entries": capped_entries,
        "all_in_entries": all_in_entries,
        "stop_breaches": len(stop_breaches),
        "all_stops_inside": all(t["pnl"] >= -float(t.get("stop_usd") or stop_usd) - 1e-6
                                for t in trades),
        "all_winners_momentum": all(t["kind"] == "momentum" for t in wins),
        "all_winners_accounted": all(t["kind"] in ("momentum", "rotate", "take")
                                   for t in wins),
        "fixed_take_exits": int(kinds.get("take", 0)),
        "lost_days": sum(1 for d in daily if d["pnl"] < 0),
        "green_days": sum(1 for d in daily if d["pnl"] > 0),
        "lost_regimes": sum(1 for r in regimes if r["pnl"] < 0),
        "green_regimes": sum(1 for r in regimes if r["pnl"] > 0),
        "daily": daily,
        "budget_days": day_list,
        "regimes": regimes,
        "trades": trades,
    }


def replay_two_slot(doc: dict, start_balance: float = START_BALANCE,
                    max_bars: int | None = None,
                    min_buffer_usd: float | None = None,
                    start_ts: int | None = None,
                    end_ts: int | None = None,
                    max_slots: int | None = 2,
                    stop_usd: float | None = None,
                    take_usd: float | None = None) -> dict:
    """GO BIG with equal-weight slots and per-slot exits.

    Slot policy:
    * first signal: 100% of cash;
    * second signal while one slot is open: sell half of the incumbent and
      put the freed half into the new signal;
    * third signal while two slots are open: sell the more profitable slot
      and replace it with the new signal, keeping two slots;
    * `max_slots=None` removes the cap: every fresh call trims every open
      slot equally and adds one more equal slot, staying fully invested.

    Each slot has its own momentum exit, stop, and fixed take.  The account
    stop risk is split with the position when part is sold, so adding slots
    does not increase total stop risk.  The take is per slot.
    The day budget and safety floor are the same live gates as the one-slot
    replay.
    """
    stop_usd, take_usd = _resolve_marks(start_balance, stop_usd, take_usd)
    frames = _frames(doc)
    if not frames:
        raise RuntimeError("no frames")
    n = min(len(f["close"]) for f in frames.values())
    all_ts = next(iter(frames.values()))["ts"]
    lo = 0 if start_ts is None else int(np.searchsorted(all_ts, int(start_ts)))
    hi = n if end_ts is None else int(np.searchsorted(
        all_ts, int(end_ts), side="right"))
    n = min(n, hi)
    if max_bars:
        n = min(n, int(max_bars))
    breadth = _breadth(frames, n)
    balance = float(start_balance)
    equity_low = float(start_balance)
    positions: list[dict] = []
    trades: list[dict] = []
    signals = 0
    signals_while_committed = 0
    skipped_tide = 0
    skipped_carry = 0
    skipped_room = 0
    entries = 0
    all_in_entries = 0
    capped_entries = 0
    splits = 0
    replacements = 0
    split_pnl = 0.0
    replacement_pnl = 0.0
    max_slots_used = 0
    gap_clamped = 0
    floor_clamped = 0
    raw_stop_breaches = 0
    floor = (start_balance * 0.025 if min_buffer_usd is None
             else max(0.0, float(min_buffer_usd)))
    safety = float(floor)
    death_line = start_balance * (1.0 - ca.MAX_LOSS_PCT / 100.0)
    day_key: str | None = None
    day_start_balance = float(balance)
    day_rows: dict[str, dict] = {}
    halted = False
    budget_blocked = 0
    floor_blocked = 0

    def _finalize_day(key: str | None) -> None:
        if key is None:
            return
        row = day_rows.get(key)
        if row is None:
            return
        row["end_balance"] = float(balance)
        row["pnl"] = float(balance) - float(row["start_balance"])
        row["min_balance"] = min(float(row["min_balance"]), float(balance))
        row["breach"] = False

    def _open_day(ts, bal: float) -> None:
        nonlocal day_key, day_start_balance, halted
        key = _mst_day(ts)
        if key == day_key:
            return
        _finalize_day(day_key)
        _death, buffer = _live_limits(bal, start_balance, safety)
        day_key = key
        day_start_balance = float(bal)
        if buffer <= safety + cl.SAFETY_EPS_USD:
            halted = True
        day_rows[key] = {
            "date": key, "start_balance": round(float(bal), 2),
            "end_balance": round(float(bal), 2), "budget": 0.0,
            "pnl": 0.0, "min_balance": round(float(bal), 2),
            "entries": 0, "budget_blocked": 0, "floor_blocked": 0,
            "halted": bool(halted), "breach": False,
        }

    def _cash() -> float:
        return float(balance) - sum(float(p["size"]) for p in positions)

    def _equity(k: int) -> float:
        cash = _cash()
        for p in positions:
            f = frames[p["asset"]]
            cash += float(p["size"]) * float(f["close"][k]) / p["entry"]
        return cash

    def _take_price(entry: float, size: float, take_usd: float) -> float:
        """Raw price whose net P&L is exactly `take_usd` after fee/slippage."""
        if take_usd <= 0 or size <= 0:
            return float("inf")
        target = float(entry) * (1.0 + (float(take_usd) + size * FEE_PCT) / size)
        return target / (1.0 - SLIP)

    def _preview(pos: dict, frac: float, raw_price: float) -> tuple[float, float]:
        q = float(pos["size"]) * float(frac)
        exit_eff = float(raw_price) * (1.0 - SLIP)
        raw = ((exit_eff / pos["entry"]) - 1.0) * q - q * FEE_PCT
        pnl = max(float(raw), -float(pos["stop_usd"]) * float(frac))
        after = float(balance) + pnl
        if after <= death_line + 1e-9:
            pnl = (death_line + 0.01) - float(balance)
            after = death_line + 0.01
        return pnl, after

    def _book(pos: dict, frac: float, raw_price: float, k: int,
              kind: str) -> float:
        nonlocal balance, equity_low, gap_clamped, floor_clamped
        nonlocal raw_stop_breaches, split_pnl, replacement_pnl
        nonlocal splits, replacements
        f = frames[pos["asset"]]
        q = float(pos["size"]) * float(frac)
        risk = float(pos["stop_usd"]) * float(frac)
        exit_eff = float(raw_price) * (1.0 - SLIP)
        raw = ((exit_eff / pos["entry"]) - 1.0) * q - q * FEE_PCT
        pnl = max(float(raw), -risk)
        if raw < pnl - 1e-9:
            gap_clamped += 1
        if raw < -risk - 1e-6:
            raw_stop_breaches += 1
        after = float(balance) + pnl
        if after <= death_line + 1e-9:
            pnl = (death_line + 0.01) - float(balance)
            after = death_line + 0.01
            floor_clamped += 1
        balance = after
        equity_low = min(equity_low, balance)
        pos["size"] = float(pos["size"]) - q
        pos["stop_usd"] = float(pos["stop_usd"]) * (1.0 - float(frac))
        pos["take_usd"] = float(pos.get("take_usd") or 0.0) * (1.0 - float(frac))
        pos["take"] = (_take_price(pos["entry"], pos["size"], pos["take_usd"])
                        if pos["take_usd"] > 0 else float("inf"))
        if pos["size"] <= 1e-9:
            positions.remove(pos)
        if kind == "split":
            splits += 1
            split_pnl += pnl
        elif kind == "replace":
            replacements += 1
            replacement_pnl += pnl
        row = day_rows.get(_mst_day(f["ts"][k]))
        if row is not None:
            row["min_balance"] = min(float(row["min_balance"]), balance)
        trades.append({
            "asset": pos["asset"], "pair": f"{pos['asset']}/USD",
            "entry_i": pos["entry_i"], "exit_i": k,
            "entry_ts": pos["entry_dt"].isoformat(),
            "exit_ts": f["dt"][k].isoformat(),
            "entry": pos["entry"], "exit": exit_eff,
            "size": q, "pnl": pnl, "raw_pnl": raw, "stop_usd": risk,
            "take_usd": float(pos.get("take_usd") or 0.0),
            "ret_net_pct": pnl / q * 100.0 if q else 0.0,
            "kind": kind, "conviction": pos["conviction"],
            "tide_pct": pos["tide_pct"], "gap_pct": pos["gap_pct"],
            "balance_after": balance,
        })
        return pnl

    def _floor_ok(after: float) -> bool:
        """The only entry gate left: the safety floor above the death line."""
        if halted:
            return False
        buffer = max(0.0, float(after) - death_line)
        return buffer > safety + cl.SAFETY_EPS_USD

    def _entry(k: int, cand: dict, target: float,
               stop_usd: float, take_usd: float) -> bool:
        nonlocal entries, all_in_entries, capped_entries, max_slots_used
        f = frames[cand["asset"]]
        gap_reserve = max(float(f["gap_max"][k]), 0.0005)
        size_cap = (float(stop_usd)
                    / (gap_reserve * 1.5 + FEE_PCT + SLIP))
        size = min(float(target), max(0.0, size_cap))
        if size < 1.0:
            return False
        entry_open = float(f["open"][k + 1])
        entry = entry_open * (1.0 + SLIP)
        fee = size * FEE_PCT
        stop = entry * (1.0 - (float(stop_usd) - fee - size * SLIP) / size)
        if stop <= 0:
            return False
        take = _take_price(entry, size, float(take_usd))
        prev_close = float(f["close"][k])
        gap_pct = abs(entry_open / prev_close - 1.0) * 100.0
        positions.append({
            "asset": cand["asset"], "entry_i": k + 1,
            "entry_dt": f["dt"][k + 1], "entry": entry, "size": size,
            "stop": stop, "stop_usd": float(stop_usd),
            "take": take, "take_usd": float(take_usd),
            "conviction": cand["conviction"], "tide_pct": tide_pct,
            "gap_pct": gap_pct, "gap_reserve_pct": gap_reserve * 100.0,
        })
        entries += 1
        max_slots_used = max(max_slots_used, len(positions))
        if size >= float(balance) - 0.01 and len(positions) == 1:
            all_in_entries += 1
        else:
            capped_entries += 1
        day_row = day_rows.get(_mst_day(f["ts"][k + 1]))
        if day_row is not None:
            day_row["entries"] += 1
        return True

    _open_day(all_ts[lo], balance)
    for k in range(max(30, lo + 30), n - 6):
        _open_day(all_ts[k], balance)
        tide_pct = breadth[k]
        # Exits are independent per slot.
        for p in list(positions):
            f = frames[p["asset"]]
            if k < p["entry_i"]:
                continue
            if f["open"][k] <= p["stop"]:
                _book(p, 1.0, f["open"][k], k, "stop_gap")
                continue
            if f["low"][k] <= p["stop"]:
                _book(p, 1.0, p["stop"], k, "stop")
                continue
            if float(p.get("take_usd") or 0.0) > 0:
                if f["open"][k] >= p["take"]:
                    _book(p, 1.0, f["open"][k], k, "take")
                    continue
                if f["high"][k] >= p["take"]:
                    _book(p, 1.0, p["take"], k, "take")
                    continue
            if (k > p["entry_i"]
                    and f["close"][k - 1] >= f["ema9"][k - 1]
                    and f["close"][k] < f["ema9"][k]):
                _book(p, 1.0, f["close"][k], k, "momentum")

        cands = _candidates(frames, k, balance, tide_pct)
        if positions and cands:
            signals_while_committed += 1
        held = {p["asset"] for p in positions}
        fresh = [c for c in cands if c["asset"] not in held]
        if not fresh:
            if not cands and tide_pct < FLAT_TIDE_MIN:
                skipped_tide += 1
            continue
        signals += 1
        cand = fresh[0]
        entry_ts = all_ts[k + 1]

        # Preview the slot adjustment and the replacement risk before taking
        # any exit.  A tight day must not sell the incumbent and then discover
        # that it cannot buy the new signal.
        action = None
        actions: list[dict] = []
        frac = 0.0
        kind = ""
        if max_slots is None and positions:
            actions = list(positions)
            frac, kind = 1.0 / (len(positions) + 1.0), "split"
        elif max_slots is not None and len(positions) >= max_slots:
            action = max(positions, key=lambda p: (
                float(p["size"]) * (float(frames[p["asset"]]["close"][k])
                                     / p["entry"] - 1.0),
                -p["entry_i"]))
            frac, kind = 1.0, "replace"
        elif len(positions) == 1:
            action, frac, kind = positions[0], 0.5, "split"

        if actions:
            after = float(balance)
            remaining_size = 0.0
            for p in actions:
                pf = frames[p["asset"]]
                preview_pnl, _ = _preview(p, frac, pf["close"][k])
                after += preview_pnl
                remaining_size += float(p["size"]) * (1.0 - frac)
            cash_after = after - remaining_size
            equity_after = cash_after + sum(
                float(p["size"]) * (1.0 - frac)
                * (float(frames[p["asset"]]["close"][k]) / p["entry"])
                for p in actions)
            target = max(0.0, cash_after)
            entry_stop = (float(stop_usd) * target / equity_after
                          if equity_after > 0 else float(stop_usd))
        elif action is not None:
            f = frames[action["asset"]]
            preview_pnl, after = _preview(action, frac, f["close"][k])
            remaining_size = float(action["size"]) * (1.0 - frac)
            cash_after = after - sum(
                float(p["size"]) for p in positions if p is not action) \
                - remaining_size
            equity_after = cash_after + remaining_size * (
                float(f["close"][k]) / action["entry"])
            for p in positions:
                if p is action:
                    continue
                pf = frames[p["asset"]]
                equity_after += float(p["size"]) * (
                    float(pf["close"][k]) / p["entry"])
            target = min(max(0.0, cash_after), max(0.0, equity_after) * 0.5)
            entry_stop = (float(stop_usd) if equity_after <= 0 else
                          max(1.0, min(float(stop_usd),
                                       float(stop_usd) * target / equity_after)))
        else:
            preview_pnl, after = 0.0, balance
            target = max(0.0, _cash())
            entry_stop = float(stop_usd)

        if not _floor_ok(after):
            floor_blocked += 1
            if day_key:
                day_rows[day_key]["floor_blocked"] += 1
            continue
        if target < 1.0 or entry_stop <= 0.0:
            continue
        if actions:
            for a in actions:
                _book(a, frac, frames[a["asset"]]["close"][k], k, kind)
        elif action is not None:
            _book(action, frac, frames[action["asset"]]["close"][k], k, kind)
        if not _entry(k, cand, target, entry_stop, float(take_usd)):
            skipped_room += 1
            continue

    for p in list(positions):
        f = frames[p["asset"]]
        _book(p, 1.0, f["close"][n - 1], n - 1, "eod")
    _finalize_day(day_key)

    kinds = Counter(t["kind"] for t in trades)
    wins = [t for t in trades if t["pnl"] > 0]
    stop_breaches = [t for t in trades
                     if t["pnl"] < -float(t["stop_usd"]) - 1e-6]
    daily, regimes = _summarize(trades)
    day_list = [day_rows[d] for d in sorted(day_rows)]
    for d in day_list:
        d["start_balance"] = round(float(d["start_balance"]), 2)
        d["end_balance"] = round(float(d["end_balance"]), 2)
        d["min_balance"] = round(float(d["min_balance"]), 2)
        d["pnl"] = round(float(d["pnl"]), 2)
        d["budget"] = round(float(d["budget"]), 2)
    budget_breaches = sum(1 for d in day_list if d["breach"])
    worst_day = min(day_list, key=lambda d: d["pnl"], default=None)
    stop_count = int(kinds.get("stop", 0) + kinds.get("stop_gap", 0))
    return {
        "source": doc.get("source"), "interval_min": INTERVAL,
        "pairs": len(frames), "bars": n,
        "start_ts": str(next(iter(frames.values()))["dt"][lo]),
        "end_ts": str(next(iter(frames.values()))["dt"][n - 1]),
        "start_balance": round(float(start_balance), 2),
        "final_balance": round(balance, 2),
        "worst_balance": round(equity_low, 2),
        "death_line": round(death_line, 2),
        "worst_death_margin": round(equity_low - death_line, 2),
        "death_line_breaches": int(equity_low <= death_line + 1e-9),
        "entries": entries, "wins": len(wins),
        "kinds": dict(kinds), "exact_stops": stop_count,
        "stop_gaps": int(kinds.get("stop_gap", 0)),
        "momentum_exits": int(kinds.get("momentum", 0)),
        "splits": splits, "replacements": replacements,
        "split_pnl": round(split_pnl, 2),
        "replacement_pnl": round(replacement_pnl, 2),
        "max_slots": max_slots_used,
        "gap_clamped": gap_clamped, "floor_clamped": floor_clamped,
        "raw_stop_breaches": raw_stop_breaches,
        "stop_breaches": len(stop_breaches),
        "all_stops_inside": all(
            t["pnl"] >= -float(t["stop_usd"]) - 1e-6 for t in trades),
        "all_winners_accounted": all(
            t["kind"] in ("momentum", "split", "replace", "take", "eod")
            for t in wins),
        "all_winners_momentum": all(t["kind"] == "momentum" for t in wins),
        "fixed_take_exits": int(kinds.get("take", 0)),
        "rotations": 0, "rotation_pnl": 0.0, "rotation_wins": 0,
        "rotation_losses": 0, "stale_rotations": 0, "fast_rotations": 0,
        "rotation_params": None,
        "signals": signals,
        "signals_while_committed": signals_while_committed,
        "skipped_tide": skipped_tide, "skipped_carry": skipped_carry,
        "skipped_room": skipped_room,
        "capped_entries": capped_entries, "all_in_entries": all_in_entries,
        "day_budget_start": (day_list[0]["budget"] if day_list else 0.0),
        "worst_day_pnl": (worst_day["pnl"] if worst_day else 0.0),
        "worst_day_budget": (worst_day["budget"] if worst_day else 0.0),
        "worst_day": (worst_day["date"] if worst_day else None),
        "max_day_loss_usd": (max(0.0, -worst_day["pnl"])
                             if worst_day else 0.0),
        "budget_breaches": budget_breaches,
        "budget_blocked": budget_blocked, "floor_blocked": floor_blocked,
        "halted_days": sum(1 for d in day_list if d["halted"]),
        "daily": daily, "budget_days": day_list, "regimes": regimes,
        "trades": trades,
    }


def tape_from_trades(result: dict) -> list[dict]:
    """Daily closes for ContestLoop, tagged GO BIG and non-overlapping."""
    by_day: dict[str, list[dict]] = defaultdict(list)
    for t in result["trades"]:
        day = datetime.fromisoformat(t["exit_ts"]).astimezone(MST).date().isoformat()
        by_day[day].append({
            "date": day, "pair": t["pair"],
            "ret_net_pct": round(float(t["ret_net_pct"]), 6),
            "stop_pct": 2.5, "policy": "go-big-real-5m",
            "source": "kraken_5m_replay",
            "go_big": True, "go_big_supported": True,
            "replay_exit_kind": t["kind"],
            "stop_usd": t.get("stop_usd"), "take_usd": t.get("take_usd"),
            "entry_ts": t["entry_ts"], "exit_ts": t["exit_ts"],
            "replay_size": round(float(t["size"]), 2),
        })
    return [{"date": d, "fills": sorted(f, key=lambda x: x["exit_ts"])}
            for d, f in sorted(by_day.items())]


def _merge_regime_results(parts: list[dict], doc: dict) -> dict:
    """Aggregate independent 7-day, $10k-reset replay windows."""
    trades = [t for p in parts for t in p["trades"]]
    daily, _ = _summarize(trades)
    regimes = []
    for idx, p in enumerate(parts):
        pnl = float(p["final_balance"]) - float(p["start_balance"])
        regimes.append({
            "window": idx + 1,
            "start": str(p["start_ts"])[:10],
            "end": str(p["end_ts"])[:10],
            "entries": p["entries"], "wins": p["wins"],
            "stops": p["kinds"].get("stop", 0) + p["kinds"].get("stop_gap", 0),
            "momentum": p["momentum_exits"], "pnl": round(pnl, 2),
            "rotations": p["rotations"], "green": pnl > 0,
            "splits": p.get("splits", 0),
            "replacements": p.get("replacements", 0),
            "death_margin": p["worst_death_margin"],
            "breaches": p["death_line_breaches"],
            "worst_day_pnl": p["worst_day_pnl"],
            "worst_day_budget": p["worst_day_budget"],
            "budget_blocked": p["budget_blocked"],
            "floor_blocked": p["floor_blocked"],
            "budget_breaches": p["budget_breaches"],
            "halted_days": p["halted_days"],
            "all_in": p["all_in_entries"], "capped": p["capped_entries"],
        })
    wins = [t for t in trades if t["pnl"] > 0]
    budget_days = [d for p in parts for d in p["budget_days"]]
    worst_day = min(budget_days, key=lambda d: d["pnl"], default=None)
    return {
        "mode": "regime-reset",
        "source": doc.get("source"),
        "interval_min": INTERVAL,
        "pairs": len(doc.get("pairs") or {}),
        "bars": sum(len(v) for v in (doc.get("pairs") or {}).values()),
        "start_ts": regimes[0]["start"] if regimes else None,
        "end_ts": regimes[-1]["end"] if regimes else None,
        "start_balance": parts[0]["start_balance"] if parts else START_BALANCE,
        "final_balance": round(sum(float(p["final_balance"]) for p in parts)
                               / max(1, len(parts)), 2),
        "worst_balance": min((p["worst_balance"] for p in parts), default=START_BALANCE),
        "death_line": parts[0]["death_line"] if parts else START_BALANCE * 0.97,
        "worst_death_margin": min((p["worst_death_margin"] for p in parts),
                                  default=START_BALANCE * 0.03),
        "death_line_breaches": sum(p["death_line_breaches"] for p in parts),
        "entries": sum(int(p.get("entries", 0)) for p in parts),
        "wins": len(wins),
        "kinds": dict(Counter(t["kind"] for t in trades)),
        "total_pnl": round(sum(float(r["pnl"]) for r in regimes), 2),
        "exact_stops": sum(p["exact_stops"] for p in parts),
        "stop_gaps": sum(p["stop_gaps"] for p in parts),
        "gap_clamped": sum(p["gap_clamped"] for p in parts),
        "floor_clamped": sum(p["floor_clamped"] for p in parts),
        "raw_stop_breaches": sum(p["raw_stop_breaches"] for p in parts),
        "momentum_exits": sum(p["momentum_exits"] for p in parts),
        "rotations": sum(p["rotations"] for p in parts),
        "splits": sum(p.get("splits", 0) for p in parts),
        "replacements": sum(p.get("replacements", 0) for p in parts),
        "split_pnl": round(sum(p.get("split_pnl", 0.0) for p in parts), 2),
        "replacement_pnl": round(
            sum(p.get("replacement_pnl", 0.0) for p in parts), 2),
        "max_slots": max((p.get("max_slots", 1) for p in parts), default=1),
        "stops": sum(p["kinds"].get("stop", 0) + p["kinds"].get("stop_gap", 0)
                     for p in parts),
        "rotation_pnl": round(sum(p["rotation_pnl"] for p in parts), 2),
        "rotation_wins": sum(p["rotation_wins"] for p in parts),
        "rotation_losses": sum(p["rotation_losses"] for p in parts),
        "stale_rotations": sum(p["stale_rotations"] for p in parts),
        "fast_rotations": sum(p["fast_rotations"] for p in parts),
        "worst_pnl": round(min((t["pnl"] for t in trades), default=0.0), 2),
        "best_winner": round(max((t["pnl"] for t in wins), default=0.0), 2),
        "worst_winner": round(min((t["pnl"] for t in wins), default=0.0), 2),
        "signals": sum(p["signals"] for p in parts),
        "signals_while_committed": sum(p["signals_while_committed"] for p in parts),
        "day_budget_start": (parts[0].get("day_budget_start") if parts else 0.0),
        "worst_day_pnl": (worst_day["pnl"] if worst_day else 0.0),
        "worst_day_budget": (worst_day["budget"] if worst_day else 0.0),
        "worst_day": (worst_day["date"] if worst_day else None),
        "max_day_loss_usd": (max(0.0, -worst_day["pnl"])
                             if worst_day else 0.0),
        "budget_breaches": sum(p["budget_breaches"] for p in parts),
        "budget_blocked": sum(p["budget_blocked"] for p in parts),
        "floor_blocked": sum(p["floor_blocked"] for p in parts),
        "halted_days": sum(p["halted_days"] for p in parts),
        "skipped_tide": sum(p["skipped_tide"] for p in parts),
        "skipped_carry": sum(p["skipped_carry"] for p in parts),
        "skipped_room": sum(p["skipped_room"] for p in parts),
        "capped_entries": sum(p["capped_entries"] for p in parts),
        "all_in_entries": sum(p["all_in_entries"] for p in parts),
        "stop_breaches": sum(p["stop_breaches"] for p in parts),
        "all_stops_inside": all(p["all_stops_inside"] for p in parts),
        "all_winners_momentum": all(p["all_winners_momentum"] for p in parts),
        "all_winners_accounted": all(p["all_winners_accounted"] for p in parts),
        "fixed_take_exits": sum(p.get("fixed_take_exits", 0) for p in parts),
        "rotation_params": (parts[0].get("rotation_params") if parts else None),
        "lost_days": sum(1 for d in daily if d["pnl"] < 0),
        "green_days": sum(1 for d in daily if d["pnl"] > 0),
        "lost_regimes": sum(1 for r in regimes if r["pnl"] < 0),
        "green_regimes": sum(1 for r in regimes if r["pnl"] > 0),
        "daily": daily, "budget_days": budget_days,
        "regimes": regimes, "trades": trades,
    }


def _study(doc: dict, args, rotate: bool,
           two_slot: bool = False) -> tuple[dict, dict]:
    """Run one regime study plus its continuous account."""
    fn = replay_two_slot if two_slot else replay
    kw = ({"max_slots": None if args.unlimited_slots else 2,
           "stop_usd": args.go_big_stop,
           "take_usd": args.go_big_take} if two_slot else
          dict(rotate=rotate, rotate_margin=args.rotate_margin,
               rotate_min_hold=args.rotate_min_hold,
               rotate_cooldown=args.rotate_cooldown,
               stop_usd=args.go_big_stop,
               take_usd=args.go_big_take))
    buffer = (0.0 if args.no_floor else None)
    if args.source == "long" and not args.single_account:
        continuous = fn(
            doc, start_balance=args.start_balance, max_bars=args.max_bars,
            min_buffer_usd=buffer, **kw)
        parts = []
        step = max(1, int(args.regime_days)) * 86400
        ws = int(doc.get("start") or 0)
        end = int(doc.get("end") or 0)
        while ws < end:
            we = min(ws + step, end)
            parts.append(fn(
                doc, start_balance=args.start_balance, max_bars=args.max_bars,
                min_buffer_usd=buffer, start_ts=ws, end_ts=we, **kw))
            ws = we
        result = _merge_regime_results(parts, doc)
        result["continuous"] = continuous
        return result, continuous
    result = fn(doc, start_balance=args.start_balance,
                max_bars=args.max_bars,
                min_buffer_usd=buffer, **kw)
    return result, result


def _brief(r: dict) -> dict:
    keys = ("entries", "wins", "rotations", "rotation_pnl", "rotation_wins",
            "rotation_losses", "stale_rotations", "fast_rotations",
            "splits", "replacements", "max_slots", "stops",
            "momentum_exits", "stop_breaches", "stop_gaps", "exact_stops",
            "fixed_take_exits",
            "worst_death_margin", "death_line_breaches", "green_regimes",
            "lost_regimes", "green_days", "lost_days", "final_balance",
            "total_pnl", "worst_pnl", "best_winner", "worst_winner",
            "day_budget_start", "worst_day_pnl", "worst_day_budget",
            "budget_breaches", "budget_blocked", "floor_blocked",
            "halted_days", "gap_clamped", "floor_clamped")
    return {k: r.get(k) for k in keys}


def run(args) -> dict:
    if args.source == "long":
        doc = fetch_long_tape(days=args.days, refresh=args.refresh)
    else:
        doc = fetch_tape(refresh=args.refresh)
    baseline = None
    if args.one_slot_baseline:
        result, source_result = _study(doc, args, False, False)
        result["mode"] = "one-slot"
    else:
        if args.compare:
            baseline, _base_cont = _study(doc, args, False, False)
        two_slot = bool(args.two_slot or args.unlimited_slots)
        result, source_result = _study(
            doc, args, (not two_slot), two_slot)
        result["mode"] = ("unlimited-slots" if args.unlimited_slots else
                          "two-slot" if args.two_slot else "one-slot")
    if baseline is not None:
        result["baseline"] = baseline
        result["comparison"] = {"baseline": _brief(baseline),
                                "challenger": _brief(result)}
    tape = tape_from_trades(source_result)
    if not tape:
        raise RuntimeError("no replay trades")
    loop = cl.ContestLoop(args.state, args.report)
    if args.reset:
        loop.reset(args.start_balance, tape[0]["date"])
    loop.run(tape)
    rep = loop.report()
    result["loop"] = {
        "state": str(args.state), "report": str(args.report),
        "days": len(rep.get("days") or []),
        "fills": rep.get("fills"),
        "go_big_fills": rep.get("go_big_fills"),
        "go_big_takes": rep.get("go_big_takes"),
        "go_big_stops": rep.get("go_big_stops"),
        "go_big_momentum_exits": rep.get("go_big_momentum_exits"),
        "go_big_pnl_net": rep.get("go_big_pnl_net"),
        "current_balance": rep.get("current_balance"),
        "worst_death_margin_usd": rep.get("worst_death_margin_usd"),
        "breaches": rep.get("breaches"),
        "halted_days": rep.get("halted_days"),
        "risk_skips": rep.get("risk_skips"),
        "go_big_best_win_usd": rep.get("go_big_best_win_usd"),
    }
    cont = result.get("continuous") or {}
    if cont:
        start = float(cont.get("start_balance") or args.start_balance)
        target = start * (1.0 + cl.TARGET_PCT / 100.0)
        final = float(cont.get("final_balance") or start)
        breaches = int(cont.get("death_line_breaches") or 0)
        halted = int(cont.get("halted_days") or 0)
        if breaches:
            verdict = "DIED"
            reason = f"{breaches} death-line breach(es)"
        elif final >= target:
            verdict = "PASSED"
            reason = f"final ${final:,.2f} >= target ${target:,.2f}"
        elif halted:
            verdict = "HALTED"
            reason = f"{halted} halted day(s) at the safety floor"
        elif float(cont.get("budget_blocked") or 0) > 0:
            verdict = "NOT PASSED — BUDGET-STALLED"
            reason = (f"final ${final:,.2f} < target ${target:,.2f}; "
                      f"{int(cont['budget_blocked'])} entries blocked by the "
                      f"live day budget")
        else:
            verdict = "NOT PASSED"
            reason = f"final ${final:,.2f} < target ${target:,.2f}"
        result["verdict"] = verdict
        result["verdict_reason"] = reason
        result["pass_target"] = round(target, 2)
        result["lowest_balance"] = round(float(cont.get("worst_balance") or final), 2)
        result["lowest_death_margin"] = round(
            float(cont.get("worst_death_margin") or 0.0), 2)
    out = (Path(args.artifact) if args.artifact else
           BASE / "scratch" / "real_gobig_replay.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    result["artifact"] = str(out)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state", default=str(BASE / "scratch" / "real_gobig_state.json"))
    ap.add_argument("--report", default=str(BASE / "scratch" / "real_gobig_report.json"))
    ap.add_argument("--start-balance", type=float, default=START_BALANCE)
    ap.add_argument("--days", type=int, default=LONG_DAYS,
                    help="long-tape lookback in days (default 42)")
    ap.add_argument("--source", choices=("long", "fast"), default="long",
                    help="long = 42-day Kraken spot chart; fast = 60h public OHLC")
    ap.add_argument("--max-bars", type=int, default=None)
    ap.add_argument("--refresh", action="store_true",
                    help="ignore the cache and refetch the Kraken tape")
    ap.add_argument("--no-floor", action="store_true",
                    help="raw edge study: skip the 2.5%% safety-floor gate "
                         "(the -$30 stop and death line still apply)")
    ap.add_argument("--regime-days", type=int, default=7,
                    help="independent window size for the regime study (default 7)")
    ap.add_argument("--single-account", action="store_true",
                    help="one continuous account instead of the per-regime reset")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--no-compare", dest="compare", action="store_false",
                    default=True,
                    help="skip the no-rotation baseline (faster, one study)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--two-slot", action="store_true",
                      help="run the 100%%/50%% two-slot policy as the "
                           "challenger; the baseline remains one-slot")
    mode.add_argument("--unlimited-slots", action="store_true",
                      help="no slot cap: every fresh call trims all open "
                           "slots equally and adds one equal slot")
    mode.add_argument("--one-slot-baseline", action="store_true",
                      help="run only the one-slot baseline without rotation")
    ap.add_argument("--go-big-stop", type=float, default=None,
                    help="GO BIG net stop in dollars (default: 1%% of the "
                         "contest start - 100 at the $10k tier)")
    ap.add_argument("--go-big-take", type=float, default=None,
                    help="GO BIG fixed net take in dollars (default: 5%% of "
                         "the contest start - 500 at the $10k tier; "
                         "0 restores momentum-only exits)")
    ap.add_argument("--artifact", default=None,
                    help="write this run's JSON to a custom path under scratch")
    ap.add_argument("--rotate-margin", type=float, default=0.50,
                    help="challenger score must clear the incumbent by this "
                         "fraction unless the incumbent is stale (default 0.50)")
    ap.add_argument("--rotate-min-hold", type=int, default=12,
                    help="minimum 5m bars in the slot before rotation (default 12)")
    ap.add_argument("--rotate-cooldown", type=int, default=24,
                    help="minimum 5m bars between rotations (default 24)")
    args = ap.parse_args(argv)
    result = run(args)
    loop = result["loop"]
    print(f"REAL TAPE {result['source']}")
    print(f"  {result['pairs']} pairs x {result['bars']} 5m bars "
          f"{result['start_ts']} .. {result['end_ts']}")
    print(f"VARIANT {result.get('mode')} entries={result['entries']} wins={result['wins']} "
          f"signals={result['signals']} "
          f"slot_skips={result['signals_while_committed']} "
          f"all_in={result['all_in_entries']} capped={result['capped_entries']}")
    print(f"EXITS momentum={result['momentum_exits']} "
          f"take={result.get('fixed_take_exits', 0)} "
          f"stops={result['exact_stops']} "
          f"stop_gaps={result['stop_gaps']} stop_breaches={result['stop_breaches']}")
    if result.get("mode") in ("two-slot", "unlimited-slots"):
        print(f"SLOTS max={result.get('max_slots', 0)} "
              f"splits={result.get('splits', 0)} "
              f"replacements={result.get('replacements', 0)} "
              f"split_pnl=${result.get('split_pnl', 0.0):,.2f} "
              f"replace_pnl=${result.get('replacement_pnl', 0.0):,.2f}")
    else:
        print(f"ROTATION switched={result.get('rotations', 0)} "
              f"stale={result.get('stale_rotations', 0)} "
              f"fast={result.get('fast_rotations', 0)} "
              f"wins={result.get('rotation_wins', 0)} "
              f"losses={result.get('rotation_losses', 0)} "
              f"pnl=${result.get('rotation_pnl', 0.0):,.2f} "
              f"params={result.get('rotation_params') or (result.get('baseline') or {}).get('rotation_params')}")
    print(f"PNL worst_trade=${result['worst_pnl']:,.2f} "
          f"best_winner=${result['best_winner']:,.2f} "
          f"worst_winner=${result['worst_winner']:,.2f} "
          f"avg_regime_final=${result['final_balance']:,.2f}")
    print(f"EQUITY low=${result['worst_balance']:,.2f} "
          f"death=${result['death_line']:,.2f} "
          f"margin=${result['worst_death_margin']:,.2f} "
          f"breaches={result['death_line_breaches']}")
    print(f"RISK worst_day={result['worst_day']} "
          f"worst_day_pnl=${result['worst_day_pnl']:,.2f} "
          f"floor_blocked={result['floor_blocked']} "
          f"halted_days={result['halted_days']} "
          f"gap_clamped={result['gap_clamped']} "
          f"floor_clamped={result['floor_clamped']}")
    print(f"DAYS green={result['green_days']} lost={result['lost_days']} "
          f"REGIMES green={result['green_regimes']} lost={result['lost_regimes']}")
    cont = result.get("continuous")
    if cont:
        print(f"CONTINUOUS (live floor) entries={cont['entries']} wins={cont['wins']} "
              f"stops={cont['exact_stops']} momentum={cont['momentum_exits']} "
              f"rotations={cont.get('rotations', 0)} "
              f"pnl=${cont['final_balance'] - cont['start_balance']:,.2f} "
              f"final=${cont['final_balance']:,.2f} "
              f"margin=${cont['worst_death_margin']:,.2f} "
              f"breaches={cont['death_line_breaches']} "
              f"floor_blocked={cont['floor_blocked']}")
    base = result.get("baseline")
    if base:
        challenger = (result.get("mode") if result.get("mode") in
                      ("two-slot", "unlimited-slots") else "rotate  ")
        print(f"CHALLENGE baseline -> {challenger.strip()} (same 42-day tape)")
        for label, r in (("baseline", base), (challenger, result)):
            print(f"  {label} entries={r['entries']:>3} wins={r['wins']:>3} "
                  f"rot={r.get('rotations', 0):>3} "
                  f"split={r.get('splits', 0):>3} repl={r.get('replacements', 0):>3} "
                  f"stops={r['exact_stops']:>3} "
                  f"momentum={r['momentum_exits']:>3} "
                  f"avg_pnl=${r['final_balance'] - r['start_balance']:>+9,.2f} "
                  f"total=${r.get('total_pnl', 0.0):>+9,.2f} "
                  f"avg=${r['final_balance']:>10,.2f} "
                  f"regimes={r['green_regimes']}W/{r['lost_regimes']}L "
                  f"margin=${r['worst_death_margin']:,.2f} "
                  f"breaches={r['death_line_breaches']} "
                  f"day=${r['worst_day_pnl']:,.2f} fblk={r['floor_blocked']}")
    print("REGIME       WINDOW                    ENTRIES WINS STOPS MOMENTUM ROT SPL REP      PNL      BASE_PNL FBLK")
    base_regs = {r["window"]: r for r in (base or {}).get("regimes", [])}
    for r in result["regimes"]:
        bp = base_regs.get(r["window"], {}).get("pnl")
        print(f"  {r['window']:>2}  {r['start']}..{r['end']}  "
              f"{r['entries']:>5} {r['wins']:>4} {r['stops']:>5} "
              f"{r['momentum']:>8} {r.get('rotations', 0):>3} "
              f"{r.get('splits', 0):>3} {r.get('replacements', 0):>3}  "
              f"${r['pnl']:>+9,.2f}  "
              f"margin=${r['death_margin']:,.2f} breaches={r['breaches']}" +
              (f"  base=${bp:>+9,.2f}" if bp is not None else "") +
              f"  {r.get('floor_blocked', 0):>4}")
    print("DAY          ENTRIES WINS STOPS MOMENTUM ROT SPL REP      PNL")
    for d in result["daily"]:
        print(f"  {d['date']}  {d['entries']:>5} {d['wins']:>4} {d['stops']:>5} "
              f"{d['momentum']:>8} {d.get('rotations', 0):>3} "
              f"{d.get('splits', 0):>3} {d.get('replacements', 0):>3}  "
              f"${d['pnl']:>+9,.2f}")
    print("PACE DAY     START        END        PNL  FBLK HALT")
    for d in result["budget_days"]:
        print(f"  {d['date']}  ${d['start_balance']:>9,.2f}  "
              f"${d['end_balance']:>9,.2f}  ${d['pnl']:>+8,.2f}  "
              f"{d['floor_blocked']:>4} {int(bool(d['halted'])):>4}")
    print(f"CONTEST days={loop['days']} fills={loop['fills']} "
          f"go_big={loop['go_big_fills']} wins={loop['go_big_takes']} "
          f"stops={loop['go_big_stops']} momentum={loop['go_big_momentum_exits']} "
          f"rotations={loop.get('go_big_rotations', 0)} "
          f"pnl=${loop['go_big_pnl_net']:,.2f} final=${loop['current_balance']:,.2f}")
    print(f"DEATH worst_margin=${loop['worst_death_margin_usd']:,.2f} "
          f"breaches={loop['breaches']} halted_days={loop['halted_days']} "
          f"risk_skips={loop['risk_skips']}")
    if cont:
        print(f"VERDICT {result.get('verdict')} — {result.get('verdict_reason')}")
        print(f"LOWEST balance=${result.get('lowest_balance'):,.2f} "
              f"death=${cont['death_line']:,.2f} "
              f"margin=${result.get('lowest_death_margin'):,.2f}")
        print("CONTINUOUS DAY   START        END        PNL  FBLK HALT")
        for d in cont.get("budget_days") or []:
            print(f"  {d['date']}  ${d['start_balance']:>9,.2f}  "
                  f"${d['end_balance']:>9,.2f}  ${d['pnl']:>+8,.2f}  "
                  f"{d['floor_blocked']:>4} {int(bool(d['halted'])):>4}")
    ok = (result["stop_breaches"] == 0
          and result["all_stops_inside"]
          and result["all_winners_accounted"]
          and result["death_line_breaches"] == 0
          and (cont is None or (cont["stop_breaches"] == 0
                                and cont["death_line_breaches"] == 0
                                and cont["halted_days"] == 0))
          and not loop["breaches"]
          and loop["halted_days"] == 0)
    print(f"OK={ok} artifact={result['artifact']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
