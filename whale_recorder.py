"""Read-only whale recorder for the 54 contest coins.

What it records:
  * Kraken public WebSocket v2 trade prints (time, side, price, size);
  * top-of-book depth snapshots (best bid, best ask, size at each) sampled
    every 5 seconds per coin from the live book;
  * a per-minute rollup for every coin, so a minute can be read without
    scanning the raw prints.

Files under whale_data/ (UTC day rotation; old files are kept forever):
  whale_raw_YYYY-MM-DD.jsonl      one row per print or depth snapshot
  whale_minutes_YYYY-MM-DD.jsonl  one row per coin per UTC minute
  whale_flags.json                latest readout (see whale_readout.py)

Rate limits:
  * Public WebSocket v2 only. No REST calls, so the Scout's public REST
    counter (1 call/sec/IP for Trades/OHLC) is not touched.
  * Cap: 60 subscriptions per connection, 2 connections (one trade, one book;
    54 + 54 = 108 subscriptions for the 54 coins).
  * Reconnect backoff starts at 5 seconds and doubles to 300 seconds.

This file is separate from the live decision path. It imports no scanner,
racer, paper-book or bot code; it places no order and sends no push. It only
reads public market data and writes files in whale_data/. If it stops, the
Scout does not care. It uses websockets from the existing .venv; the live
Scout does not import this file.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from whale_readout import (
    BASELINE_MINUTES,
    MIN_BASELINE_MINUTES,
    MIN_ELAPSED_S,
    WHALE_MULT,
    compute_readout,
    load_baselines,
    minute_epoch,
    minute_key_from_epoch,
    parse_utc,
    utc_iso,
)

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"
HEARTBEAT_FILE = LOGS / "whale_recorder.hb"
PID_FILE = ROOT / "whale_recorder.pid"
DEFAULT_DATA_DIR = ROOT / "whale_data"

WS_URL = "wss://ws.kraken.com/v2"
MAX_SUBSCRIPTIONS_PER_CONNECTION = 60
MAX_CONNECTIONS = 2
BOOK_DEPTH = 10

DEPTH_SAMPLE_S = 5.0
READOUT_EVERY_S = 2.0
HEARTBEAT_EVERY_S = 5.0
ROLL_MINUTE_GRACE_S = 2.0
RECONNECT_MIN_S = 5.0
RECONNECT_MAX_S = 300.0


def log(msg: str) -> None:
    print(f"{utc_iso(time.time())} {msg}", flush=True)


def load_pairs() -> list[str]:
    """The 54 contest coins, from the existing config; read-only."""
    try:
        from config import TradingConfig
        raw = list(TradingConfig().trading_pairs)
    except Exception:
        raw = []
    out = []
    seen = set()
    for pair in raw:
        pair = str(pair)
        if pair and pair not in seen:
            seen.add(pair)
            out.append(pair)
    return out


def subscription_plan(pairs) -> list[tuple[str, list[str]]]:
    """One connection per channel, each capped at 60 subscriptions."""
    symbols = list(dict.fromkeys(str(p) for p in pairs if p))
    if len(symbols) > MAX_SUBSCRIPTIONS_PER_CONNECTION:
        dropped = symbols[MAX_SUBSCRIPTIONS_PER_CONNECTION:]
        symbols = symbols[:MAX_SUBSCRIPTIONS_PER_CONNECTION]
        log(f"WARN subscription cap {MAX_SUBSCRIPTIONS_PER_CONNECTION}: "
            f"not subscribing {len(dropped)} pairs")
    plan = [(channel, list(symbols)) for channel in ("trade", "book")]
    return plan[:MAX_CONNECTIONS]


def _num(value, nd: int = 8):
    if value is None:
        return None
    try:
        return round(float(value), nd)
    except (TypeError, ValueError):
        return None


@dataclass
class PairStats:
    trades: int = 0
    volume_base: float = 0.0
    volume_usd: float = 0.0
    buy_usd: float = 0.0
    sell_usd: float = 0.0
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    depth_n: int = 0
    spread_bps_sum: float = 0.0
    bid_size_sum: float = 0.0
    ask_size_sum: float = 0.0
    bid: float | None = None
    bid_size: float | None = None
    ask: float | None = None
    ask_size: float | None = None

    def add_trade(self, side: str, price: float, size: float) -> None:
        usd = price * size
        self.trades += 1
        self.volume_base += size
        self.volume_usd += usd
        if side == "buy":
            self.buy_usd += usd
        else:
            self.sell_usd += usd
        if self.open is None:
            self.open = price
        self.high = price if self.high is None else max(self.high, price)
        self.low = price if self.low is None else min(self.low, price)
        self.close = price

    def add_depth(self, bid: float, bid_size: float,
                  ask: float, ask_size: float) -> None:
        mid = (bid + ask) / 2.0
        spread_bps = ((ask - bid) / mid * 10000.0) if mid > 0 else 0.0
        self.depth_n += 1
        self.spread_bps_sum += spread_bps
        self.bid_size_sum += bid_size
        self.ask_size_sum += ask_size
        self.bid = bid
        self.bid_size = bid_size
        self.ask = ask
        self.ask_size = ask_size


def build_rollup_row(minute_iso: str, pair: str, s: PairStats) -> dict:
    vwap = (s.volume_usd / s.volume_base) if s.volume_base > 0 else None
    return {
        "minute": minute_iso,
        "pair": pair,
        "trades": s.trades,
        "volume_usd": _num(s.volume_usd),
        "volume_base": _num(s.volume_base),
        "buy_usd": _num(s.buy_usd),
        "sell_usd": _num(s.sell_usd),
        "open": _num(s.open),
        "high": _num(s.high),
        "low": _num(s.low),
        "close": _num(s.close),
        "vwap": _num(vwap),
        "depth_n": s.depth_n,
        "spread_bps_avg": _num(
            s.spread_bps_sum / s.depth_n if s.depth_n else None, 4),
        "bid_size_avg": _num(
            s.bid_size_sum / s.depth_n if s.depth_n else None),
        "ask_size_avg": _num(
            s.ask_size_sum / s.depth_n if s.depth_n else None),
        "bid": _num(s.bid),
        "bid_size": _num(s.bid_size),
        "ask": _num(s.ask),
        "ask_size": _num(s.ask_size),
    }


class WhaleWriter:
    """Append-only daily JSONL writer. Rotates by UTC day; never deletes."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._raw_day: str | None = None
        self._raw_fh = None

    def raw_path(self, day: str) -> Path:
        return self.data_dir / f"whale_raw_{day}.jsonl"

    def rollup_path(self, day: str) -> Path:
        return self.data_dir / f"whale_minutes_{day}.jsonl"

    def append_raw_many(self, rows: list[dict]) -> None:
        if not rows:
            return
        by_day: dict[str, list[dict]] = {}
        for row in rows:
            by_day.setdefault(str(row["ts"])[:10], []).append(row)
        for day in sorted(by_day):
            if self._raw_day != day:
                self._close_raw()
                self._raw_fh = open(self.raw_path(day), "a",
                                    encoding="utf-8", newline="\n")
                self._raw_day = day
            for row in by_day[day]:
                self._raw_fh.write(json.dumps(
                    row, ensure_ascii=False, separators=(",", ":")) + "\n")
            self._raw_fh.flush()

    def append_raw(self, row: dict) -> None:
        self.append_raw_many([row])

    def append_rollups(self, rows: list[dict]) -> None:
        if not rows:
            return
        by_day: dict[str, list[dict]] = {}
        for row in rows:
            by_day.setdefault(str(row["minute"])[:10], []).append(row)
        for day in sorted(by_day):
            with open(self.rollup_path(day), "a", encoding="utf-8",
                      newline="\n") as fh:
                for row in by_day[day]:
                    fh.write(json.dumps(
                        row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def _close_raw(self) -> None:
        if self._raw_fh is not None:
            try:
                self._raw_fh.close()
            except OSError:
                pass
        self._raw_fh = None
        self._raw_day = None

    def close(self) -> None:
        self._close_raw()


def _atomic_write_json(path: Path, doc: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:
            transient = (getattr(exc, "winerror", None) in (5, 32)
                         or getattr(exc, "errno", None) in (13, 32))
            if not transient or attempt == 4:
                raise
            time.sleep(0.05 * (2 ** attempt))


class WhaleRecorder:
    """Pure recorder state: raw rows, book top, minute rollups, readout."""

    def __init__(self, pairs, data_dir: Path, start_epoch: float | None = None,
                 whale_mult: float = WHALE_MULT,
                 baseline_minutes: int = BASELINE_MINUTES):
        self.pairs = list(dict.fromkeys(str(p) for p in pairs))
        self.data_dir = Path(data_dir)
        self.writer = WhaleWriter(self.data_dir)
        self.whale_mult = float(whale_mult)
        self.baseline_minutes = int(baseline_minutes)
        self.books: dict[str, dict] = {
            p: {"bids": {}, "asks": {}} for p in self.pairs}
        self.buckets: dict[int, dict[str, PairStats]] = {}
        self.flushed: set[int] = set()
        start = time.time() if start_epoch is None else float(start_epoch)
        self.baselines = load_baselines(
            self.data_dir, start, pairs=self.pairs,
            lookback_minutes=self.baseline_minutes)

    def _bucket(self, minute: int) -> dict[str, PairStats] | None:
        if minute in self.flushed:
            return None
        bucket = self.buckets.get(minute)
        if bucket is None:
            bucket = {p: PairStats() for p in self.pairs}
            self.buckets[minute] = bucket
        return bucket

    def record_trade(self, pair: str, side: str, price: float, size: float,
                     trade_id=None, ts_epoch: float | None = None) -> dict | None:
        pair = str(pair)
        side = str(side).lower()
        if pair not in self.books or side not in ("buy", "sell"):
            return None
        try:
            price = float(price)
            size = float(size)
            ts = time.time() if ts_epoch is None else float(ts_epoch)
        except (TypeError, ValueError):
            return None
        if not (math.isfinite(price) and math.isfinite(size)
                and price > 0 and size > 0 and math.isfinite(ts)):
            return None
        row = {
            "ts": utc_iso(ts),
            "kind": "print",
            "pair": pair,
            "side": side,
            "price": price,
            "size": size,
            "trade_id": trade_id,
        }
        self.writer.append_raw(row)
        bucket = self._bucket(minute_epoch(ts))
        if bucket is not None:
            bucket[pair].add_trade(side, price, size)
        return row

    def ingest_trade_message(self, msg: dict, recv_epoch: float | None = None) -> int:
        n = 0
        for d in msg.get("data") or []:
            if not isinstance(d, dict):
                continue
            pair = d.get("symbol")
            if pair not in self.books:
                continue
            side = str(d.get("side") or "").lower()
            if side not in ("buy", "sell"):
                continue
            try:
                price = float(d.get("price"))
                size = float(d.get("qty"))
            except (TypeError, ValueError):
                continue
            try:
                ts = parse_utc(d.get("timestamp"))
                if ts <= 0:
                    raise ValueError("timestamp")
            except (TypeError, ValueError):
                ts = time.time() if recv_epoch is None else float(recv_epoch)
            row = self.record_trade(pair, side, price, size,
                                    d.get("trade_id"), ts_epoch=ts)
            if row is not None:
                n += 1
        return n

    def _update_side(self, levels: dict, entries) -> None:
        for lvl in entries or []:
            if not isinstance(lvl, dict):
                continue
            try:
                price = float(lvl.get("price"))
                qty = float(lvl.get("qty"))
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(price) and math.isfinite(qty) and price > 0):
                continue
            if qty <= 0:
                levels.pop(price, None)
            else:
                levels[price] = qty

    def ingest_book_message(self, msg: dict) -> None:
        is_snapshot = str(msg.get("type") or "") == "snapshot"
        for d in msg.get("data") or []:
            if not isinstance(d, dict):
                continue
            pair = d.get("symbol")
            if pair not in self.books:
                continue
            book = self.books[pair]
            if is_snapshot:
                book["bids"].clear()
                book["asks"].clear()
            self._update_side(book["bids"], d.get("bids"))
            self._update_side(book["asks"], d.get("asks"))
            # Kraken does not send qty=0 for levels that fall out of the
            # subscribed depth. Truncate to the top 10 after every update.
            if len(book["bids"]) > BOOK_DEPTH:
                keep = sorted(book["bids"], reverse=True)[:BOOK_DEPTH]
                book["bids"] = {p: book["bids"][p] for p in keep}
            if len(book["asks"]) > BOOK_DEPTH:
                keep = sorted(book["asks"])[:BOOK_DEPTH]
                book["asks"] = {p: book["asks"][p] for p in keep}

    def top_of_book(self, pair: str):
        book = self.books.get(pair)
        if not book or not book["bids"] or not book["asks"]:
            return None
        bid = max(book["bids"])
        ask = min(book["asks"])
        if bid <= 0 or ask <= 0:
            return None
        return bid, float(book["bids"][bid]), ask, float(book["asks"][ask])

    def sample_depth(self, now_epoch: float) -> int:
        now = float(now_epoch)
        ts = utc_iso(now)
        bucket = self._bucket(minute_epoch(now))
        rows = []
        for pair in self.pairs:
            top = self.top_of_book(pair)
            if top is None:
                continue
            bid, bid_size, ask, ask_size = top
            rows.append({
                "ts": ts,
                "kind": "depth",
                "pair": pair,
                "bid": bid,
                "bid_size": bid_size,
                "ask": ask,
                "ask_size": ask_size,
            })
            if bucket is not None:
                bucket[pair].add_depth(bid, bid_size, ask, ask_size)
        if rows:
            self.writer.append_raw_many(rows)
        return len(rows)

    def flush_due(self, now_epoch: float) -> int:
        now = float(now_epoch)
        due = sorted(m for m in list(self.buckets)
                     if m + 60.0 + ROLL_MINUTE_GRACE_S <= now)
        for m in due:
            bucket = self.buckets.pop(m)
            minute_iso = minute_key_from_epoch(m)
            rows = []
            for pair in self.pairs:
                row = build_rollup_row(minute_iso, pair, bucket[pair])
                rows.append(row)
                self.baselines[pair].append((minute_iso, float(
                    row.get("volume_usd") or 0.0)))
            self.writer.append_rollups(rows)
            self.flushed.add(m)
        return len(due)

    def tick(self, now_epoch: float) -> int:
        return self.flush_due(now_epoch)

    def write_readout(self, now_epoch: float) -> dict:
        now = float(now_epoch)
        current = minute_epoch(now)
        bucket = self.buckets.get(current)
        vols = {p: (bucket[p].volume_usd if bucket and p in bucket else 0.0)
                for p in self.pairs}
        trades = {p: (bucket[p].trades if bucket and p in bucket else 0)
                  for p in self.pairs}
        doc = compute_readout(
            self.pairs, vols, trades, self.baselines, now,
            whale_mult=self.whale_mult,
            min_baseline=MIN_BASELINE_MINUTES,
            min_elapsed_s=MIN_ELAPSED_S)
        _atomic_write_json(self.data_dir / "whale_flags.json", doc)
        return doc

    def close(self) -> None:
        self.writer.close()


def _claim_pid() -> bool:
    try:
        old = int(PID_FILE.read_text(encoding="ascii").strip())
        # A venv/trampoline parent can be written into the pid file by the
        # launcher before this child starts; it is our own parent, not a
        # competing recorder.
        if old and old != os.getpid() and old != os.getppid():
            out = os.popen(f'tasklist /FI "PID eq {old}" /NH').read().lower()
            if str(old) in out and "python" in out:
                log(f"another whale recorder is running (pid {old}); exiting")
                return False
    except Exception:
        pass
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass
    return True


def beat() -> None:
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        HEARTBEAT_FILE.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


async def _channel_loop(ws_module, rec: WhaleRecorder, channel: str,
                        symbols: list[str]) -> None:
    backoff = RECONNECT_MIN_S
    while True:
        connected_at = None
        acked = 0
        try:
            async with ws_module.connect(
                    WS_URL, open_timeout=15, close_timeout=5,
                    ping_interval=20, ping_timeout=20,
                    max_size=8 * 1024 * 1024) as sock:
                connected_at = time.time()
                params = {"channel": channel, "symbol": symbols}
                if channel == "book":
                    params["depth"] = BOOK_DEPTH
                    params["snapshot"] = True
                else:
                    params["snapshot"] = False
                await sock.send(json.dumps({"method": "subscribe",
                                            "params": params}))
                log(f"{channel}: connected; subscribe {len(symbols)} symbols "
                    f"(cap {MAX_SUBSCRIPTIONS_PER_CONNECTION}/connection)")
                while True:
                    raw = await sock.recv()
                    now = time.time()
                    try:
                        msg = json.loads(raw)
                    except (TypeError, ValueError):
                        continue
                    if msg.get("method") == "subscribe":
                        if msg.get("success"):
                            acked += 1
                            if acked == len(symbols):
                                log(f"{channel}: all {acked} subscriptions acked")
                        else:
                            log(f"{channel}: subscribe failed: "
                                f"{msg.get('error')}")
                        continue
                    ch = msg.get("channel")
                    if ch == "trade" and channel == "trade":
                        rec.ingest_trade_message(msg, now)
                    elif ch == "book" and channel == "book":
                        rec.ingest_book_message(msg)
                    if (connected_at is not None
                            and now - connected_at >= 60.0
                            and backoff != RECONNECT_MIN_S):
                        backoff = RECONNECT_MIN_S
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log(f"{channel}: connection error: "
                f"{type(exc).__name__}: {str(exc)[:200]}")
        if connected_at is not None and (time.time() - connected_at) >= 60.0:
            backoff = RECONNECT_MIN_S
        delay = backoff
        backoff = min(backoff * 2.0, RECONNECT_MAX_S)
        log(f"{channel}: reconnect in {delay:.0f}s")
        await asyncio.sleep(delay)


async def _run(data_dir: Path, duration: float | None = None) -> None:
    import websockets  # existing in .venv; lazy so non-WS tests need no import

    pairs = load_pairs()
    if not pairs:
        raise RuntimeError("contest coin list is empty; check config.py")
    plan = subscription_plan(pairs)
    rec = WhaleRecorder(pairs, data_dir, start_epoch=time.time())
    log(f"read-only whale recorder starting: {len(pairs)} coins, "
        f"{len(plan)} WS connections, cap {MAX_SUBSCRIPTIONS_PER_CONNECTION} "
        f"subscriptions/connection, depth sample every {DEPTH_SAMPLE_S:.0f}s, "
        f"data dir {data_dir}")
    tasks = [asyncio.create_task(_channel_loop(websockets, rec, ch, syms))
             for ch, syms in plan]
    started = time.time()
    next_depth = started
    next_flags = started
    next_beat = started
    try:
        while True:
            now = time.time()
            if duration is not None and now - started >= duration:
                break
            rec.tick(now)
            if now >= next_depth:
                rec.sample_depth(now)
                next_depth = now + DEPTH_SAMPLE_S
            if now >= next_flags:
                rec.write_readout(now)
                next_flags = now + READOUT_EVERY_S
            if now >= next_beat:
                beat()
                next_beat = now + HEARTBEAT_EVERY_S
            await asyncio.sleep(0.2)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        rec.flush_due(time.time())
        rec.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only whale recorder for the 54 contest coins.")
    ap.add_argument("--loop", action="store_true",
                    help="run until stopped (the job uses this)")
    ap.add_argument("--seconds", type=float, default=0.0,
                    help="run for N seconds then exit (smoke test)")
    ap.add_argument("--data-dir", default="",
                    help="default: WHALE_DATA_DIR or ./whale_data")
    args = ap.parse_args(argv)
    if not args.loop and args.seconds <= 0:
        ap.error("use --loop (or --seconds N for a smoke run)")
    data_dir = (Path(args.data_dir) if args.data_dir else
                Path(os.environ["WHALE_DATA_DIR"]) if os.environ.get(
                    "WHALE_DATA_DIR") else DEFAULT_DATA_DIR)
    if not _claim_pid():
        return 3
    beat()
    try:
        asyncio.run(_run(data_dir, args.seconds if args.seconds > 0 else None))
    except KeyboardInterrupt:
        log("stopped")
    except Exception as exc:
        log(f"FATAL: {type(exc).__name__}: {exc}")
        return 1
    finally:
        try:
            if PID_FILE.read_text(encoding="ascii").strip() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
