"""Paper-only champion mover picks for the live pick-against-pick record.

Anthony's champion mover rule on closed 5-minute bars:
  up:  6h close-to-close move >= +2.0%, then 5m move >= +0.05%
  dip: 6h close-to-close move <= -2.0%, then 5m move <= -0.05%

This module only arms paper records in pick_vs_pick. It does not place an
order, open a contest position, change live config, or change racer_live
live entries. Picks use the same exit plan and size as racer picks through
racer_live's pick_vs_pick advance loop.

The live record uses the 1-minute cache resampled to closed 5-minute bars.
It scans each completed 5m bucket once and stores a cursor in the pvp state.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pick_vs_pick as pvp

T6 = 0.02
T5 = 0.0005
BUCKET_S = 300
LOOKBACK_BUCKETS = 72


def _contest_pairs():
    try:
        from config import TradingConfig
        return list(TradingConfig().trading_pairs)
    except Exception:
        return []


def _db_pair(pair: str) -> str:
    return str(pair or "").upper().replace("/", "").strip()


def _bucket_closes(con: sqlite3.Connection, dbpair: str,
                   first_bucket: int, last_bucket: int) -> dict[int, float]:
    """Last close in each completed 5m bucket in [first_bucket, last_bucket]."""
    lo = int(first_bucket) - 60
    hi = int(last_bucket) + BUCKET_S - 1
    rows = con.execute(
        "SELECT ts, close FROM ohlcv1m WHERE pair=? AND ts>=? AND ts<=? "
        "AND close>0 ORDER BY ts", (dbpair, lo, hi)).fetchall()
    out = {}
    for ts, close in rows:
        try:
            b = (int(ts) // BUCKET_S) * BUCKET_S
            out[b] = float(close)
        except Exception:
            continue
    return out


def scan_signals(con: sqlite3.Connection, state: dict, ts_now: float, *,
                 push_usd: float, slot_usd: float, rt_frac: float = 0.0008,
                 pairs=None, now=None) -> int:
    """Scan newly closed 5m buckets and arm paper champion mover picks.

    Returns the number of new picks armed. `ts_now` is the current wall clock
    or scan timestamp. Only buckets after the saved cursor are scanned.
    """
    if pairs is None:
        pairs = _contest_pairs()
    if not pairs:
        return 0
    ts_now = float(ts_now)
    closed_start = ((int(ts_now) // BUCKET_S) * BUCKET_S) - BUCKET_S
    if closed_start <= 0:
        return 0
    cursor = state.get("champion_mover_cursor")
    if cursor is None:
        buckets = [closed_start]
    else:
        try:
            prev = int(cursor)
        except Exception:
            prev = closed_start - BUCKET_S
        if prev >= closed_start:
            return 0
        buckets = list(range(prev + BUCKET_S, closed_start + BUCKET_S, BUCKET_S))[-4:]
    if not buckets:
        return 0
    first = buckets[0]
    last = buckets[-1]
    need_from = first - LOOKBACK_BUCKETS * BUCKET_S
    push_frac = (float(push_usd) + float(slot_usd) * float(rt_frac)) / max(1e-9, float(slot_usd))
    added = 0
    for pair in pairs:
        dbpair = _db_pair(pair)
        closes = _bucket_closes(con, dbpair, need_from, last)
        if not closes:
            continue
        for b in buckets:
            if b not in closes:
                continue
            c = closes[b]
            prev5 = closes.get(b - BUCKET_S)
            prev6h = closes.get(b - LOOKBACK_BUCKETS * BUCKET_S)
            if not prev5 or not prev6h or prev5 <= 0 or prev6h <= 0 or c <= 0:
                continue
            r5 = c / prev5 - 1.0
            r6 = c / prev6h - 1.0
            direction = None
            if r6 >= T6 - 1e-12 and r5 >= T5 - 1e-12:
                direction = "up"
            elif r6 <= -T6 + 1e-12 and r5 <= -T5 + 1e-12:
                direction = "dip"
            if direction is None:
                continue
            signal_ts = int(b + BUCKET_S)
            if signal_ts > ts_now + 60:
                continue
            trigger = float(c) * (1.0 + push_frac)
            rec = pvp.arm_champion_mover(
                state, pair, signal_ts=signal_ts, signal_px=float(c),
                trigger_px=trigger, move_6h=r6, move_5m=r5,
                direction=direction, expires_ts=signal_ts + 3600,
                now=now if now is not None else ts_now,
                source=f"champion_mover_{direction}")
            if rec and rec.get("pick_ts") == signal_ts:
                added += 1
    state["champion_mover_cursor"] = int(last)
    return added


def sync_pvp(state: dict, con: sqlite3.Connection, ts_now: float, *,
             push_usd: float, slot_usd: float, rt_frac: float = 0.0008,
             pairs=None, now=None) -> int:
    return scan_signals(con, state, ts_now, push_usd=push_usd,
                        slot_usd=slot_usd, rt_frac=rt_frac,
                        pairs=pairs, now=now)
