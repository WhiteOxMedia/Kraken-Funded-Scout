"""Fleet tide: share of tracked coins above their own 1h trend line.

One shared computation for the live scanner and the paper twin.  The tide is
the percentage of tracked coins whose latest hourly close is above their own
EMA21 on hourly closes.  RISING is 75% or more, OUT is 35% or less, and the
rest is FLAT.  A stale or missing reading fails closed with state None.

The caller supplies hourly closes per coin.  The live scanner reads its
hourly candle cache.  The paper twin builds hourly closes from the tape's 1m
closes.  Both pass the result through compute_tide() below.
"""
from __future__ import annotations

from typing import Mapping, Sequence

TIDE_RISING_MIN = 75.0
TIDE_OUT_MAX = 35.0
TIDE_EMA_PERIOD = 21
TIDE_MIN_BARS = 25
TIDE_MIN_PAIRS = 10


def tide_state(pct: float) -> str:
    """Return RISING, OUT or FLAT for a fleet breadth percentage."""
    if pct >= TIDE_RISING_MIN:
        return "RISING"
    if pct <= TIDE_OUT_MAX:
        return "OUT"
    return "FLAT"


def ema_last(closes: Sequence[float], period: int = TIDE_EMA_PERIOD) -> float:
    """Last EMA value on a close series (pandas ewm adjust=False formula)."""
    vals = [float(v) for v in closes]
    alpha = 2.0 / (float(period) + 1.0)
    one_minus = 1.0 - alpha
    out = vals[0]
    for v in vals[1:]:
        out = one_minus * out + alpha * v
    return out


def compute_tide(hourly_closes: Mapping[str, Sequence[float]],
                 *, min_bars: int = TIDE_MIN_BARS,
                 min_pairs: int = TIDE_MIN_PAIRS) -> dict:
    """Compute fleet breadth from hourly closes per coin.

    Returns {"pct", "state", "fresh", "above", "total", "reason"}.  Coins
    with fewer than min_bars hourly closes are skipped.  Fewer than min_pairs
    usable coins returns fresh False with pct/state None.
    """
    above = 0
    total = 0
    for _pair, closes in (hourly_closes or {}).items():
        vals = [float(v) for v in (closes or [])
                if v is not None and float(v) > 0.0]
        if len(vals) < int(min_bars):
            continue
        trend = ema_last(vals, TIDE_EMA_PERIOD)
        total += 1
        if vals[-1] > trend:
            above += 1
    if total < int(min_pairs):
        return {"pct": None, "state": None, "fresh": False,
                "above": above, "total": total,
                "reason": f"only {total} pairs (need >= {int(min_pairs)})"}
    pct = 100.0 * above / total
    return {"pct": float(pct), "state": tide_state(pct), "fresh": True,
            "above": int(above), "total": int(total), "reason": ""}
