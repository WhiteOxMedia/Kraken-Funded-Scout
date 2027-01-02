"""Shared crash-bid entry and tide slot code (twin-freeze-5).

This is the single implementation used by both the live racer and the paper
twin.  The functions and tables are the twin-freeze-5 crash-bid rule and the
arm T tide slot table, moved here so live and twin call the exact same code.
"""
from __future__ import annotations

import math
import os

CRASH_BID_COINS = ("ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD",
                   "NEARUSD", "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD",
                   "UNIUSD", "XRPUSD", "ZECUSD")
# Kraken AssetPairs tick_size, same table as the crash-bid branch.
CRASH_BID_TICKS = {
    "ADAUSD": 0.000001, "AVAXUSD": 0.001, "BTCUSD": 0.1, "ETHUSD": 0.01,
    "HYPEUSD": 0.01, "NEARUSD": 0.0001, "SOLUSD": 0.01, "SUIUSD": 0.0001,
    "TAOUSD": 0.0001, "TRXUSD": 0.000001, "UNIUSD": 0.0001,
    "XRPUSD": 0.00001, "ZECUSD": 0.01,
}
CRASH_BID_DEFAULTS = {"x_pct": 3.0, "target_pct": 2.0, "hold_min": 480,
                      "ticket_usd": 100.0, "stop_pct": 0.0}
# Branch grid reports fees at 0.80% (bot) and 0.40% (contest) round trip.
# The twin is a contest account: charge the contest 0.40% round trip, half
# on entry and half on exit.
CRASH_BID_FEE_RT_PCT = 0.40

# Arm T tide-slot table: slots allowed per tide state.  Rows stay within the
# tier's saved slot shape.  $25k is the approved example: 2 RISING, 1 FLAT,
# 1 OUT.  Other rows keep the approved slot count until a study row changes
# them.
TIDE_SLOT_TABLE = {
    "1k": {"RISING": 2, "FLAT": 1, "OUT": 1},
    "10k": {"RISING": 1, "FLAT": 1, "OUT": 1},
    "25k": {"RISING": 2, "FLAT": 1, "OUT": 1},
    "100k": {"RISING": 8, "FLAT": 8, "OUT": 8},
}


def resolve_entry_mode(entry_mode=None):
    mode = str(entry_mode or os.environ.get("TWIN_ENTRY_MODE", "live")).strip().lower()
    if mode in ("", "live", "off", "none"):
        return "live"
    if mode in ("crash-bid", "crash_bid"):
        return "crash-bid"
    raise RuntimeError(f"bad entry mode: {entry_mode}")


def crash_bid_params(x_pct=None, target_pct=None, hold_min=None, ticket_usd=None,
                     stop_pct=None):
    d = CRASH_BID_DEFAULTS
    x = float(d["x_pct"] if x_pct is None else x_pct)
    t = float(d["target_pct"] if target_pct is None else target_pct)
    h = int(d["hold_min"] if hold_min is None else hold_min)
    u = float(d["ticket_usd"] if ticket_usd is None else ticket_usd)
    s = float(d["stop_pct"] if stop_pct is None else stop_pct)
    if not (x > 0.0):
        raise RuntimeError(f"bad crash-bid X: {x}")
    if not (t > 0.0):
        raise RuntimeError(f"bad crash-bid target: {t}")
    if not (h >= 1):
        raise RuntimeError(f"bad crash-bid hold: {h}")
    if not (u > 0.0):
        raise RuntimeError(f"bad crash-bid ticket: {u}")
    if not (s >= 0.0):
        raise RuntimeError(f"bad crash-bid stop: {s}")
    return {"x_pct": x, "target_pct": t, "hold_min": h, "ticket_usd": u,
            "stop_pct": s, "fee_rt_pct": CRASH_BID_FEE_RT_PCT}


def bar_is_missing(o, h, l, c):
    """True when all four OHLC values are zero or negative."""
    try:
        return (float(o) <= 0.0 and float(h) <= 0.0
                and float(l) <= 0.0 and float(c) <= 0.0)
    except Exception:
        return False


def crash_bid_bid(prev_close, x_pct, tick):
    """Buy limit bid X% below the previous close, rounded down to the tick."""
    raw = float(prev_close) * (1.0 - float(x_pct) / 100.0)
    return float(math.floor(raw / float(tick) + 1e-9) * float(tick))


def crash_bid_fill(prev_close, o, h, l, c, x_pct, tick):
    """Fill price or None. The next minute low must trade at least one tick
    through the bid (low <= bid - tick); a mere touch does not fill. The buy
    fills at min(open, bid)."""
    if bar_is_missing(o, h, l, c):
        return None
    bid = crash_bid_bid(prev_close, x_pct, tick)
    tol = 1e-12 * max(1.0, abs(bid))
    if float(l) <= bid - float(tick) + tol:
        return float(min(float(o), bid))
    return None


def crash_bid_exit(entry, entry_j, j, o, h, l, c, target_pct, hold_min,
                   stop_pct=0.0):
    """Return (kind, fill_price) for a crash-bid position bar, or None.

    The target sell limit is checked from the minute after entry, fills at
    max(open, target), and the time exit closes at the close of the minute
    hold_min minutes after entry.  Stop is off when stop_pct == 0.
    """
    tgt_px = float(entry) * (1.0 + float(target_pct) / 100.0)
    tol = 1e-12 * max(1.0, abs(tgt_px))
    stop_px = float(entry) * (1.0 - float(stop_pct) / 100.0)
    stol = 1e-12 * max(1.0, abs(stop_px))
    if float(stop_pct) > 0.0 and float(l) <= stop_px + stol:
        # Stop triggered: close at the minute's low, or at the stop price if
        # the minute opened below it, whichever is worse for us.
        stop_fill = float(l)
        if float(o) < stop_px:
            stop_fill = min(stop_fill, stop_px)
        return "stop", stop_fill
    if float(h) >= tgt_px - tol:
        return "target", float(max(float(o), tgt_px))
    if int(j) >= int(entry_j) + int(hold_min):
        return "time", float(c)
    return None


def tide_slot_limit(tier_key, state, table=None):
    """Slots for one tier and tide state from the arm T table."""
    src = table if isinstance(table, dict) and table else TIDE_SLOT_TABLE
    row = src.get(str(tier_key)) or {}
    st = str(state or "FLAT").upper()
    try:
        return max(1, int(row.get(st, row.get("FLAT", 1)) or 1))
    except (TypeError, ValueError):
        return 1


def effective_slots(tier_key, state, base_slots, table=None):
    """Open-slot limit after tide slots; saved tier shape caps the table."""
    base = max(1, int(base_slots or 1))
    return max(1, min(base, int(tide_slot_limit(tier_key, state, table))))
