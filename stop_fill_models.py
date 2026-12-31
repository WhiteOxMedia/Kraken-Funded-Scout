"""Realistic stop-fill models for the paper twin (Dec 31, 2026).

Independent re-implementation for the Scout. No third-party bot code is copied.

Measured evidence:
  * STOP_FILL_ANALYSIS.md: six stopped-out closes had a breach-to-booking lag
    of 5 to 18 minutes, median 18 minutes (five at 18, one at 5). The paper
    ledger exit was the mark at decision time, so the stop-price fill is never
    assumed.
  * The exchange stop-market model has near-zero trigger-to-fill lag, but a
    market sell still pays slippage. The model charges the execution-tier
    10 bps spread assumption (0.10%) on top of the trigger price.

Two models:
  * polled stop: after the stop level is breached, the bot notices after a
    measured lag (5 or 18 minutes, sampled from the measured six rows) and
    sells at the market price at that later bar close.
  * exchange stop-market: the resting exchange order triggers on the breach
    bar and sells at the trigger price minus market slippage; a gap through
    the stop sells at the open minus slippage. It never fills at exactly the
    stop price.
"""
from __future__ import annotations

import hashlib
import random

# Six measured rows from STOP_FILL_ANALYSIS.md: 18, 18, 18, 18, 18, 5 min.
POLLED_LAG_SAMPLES_MIN = (18, 18, 18, 18, 18, 5)
POLLED_LAG_MIN_MIN = 5
POLLED_LAG_MAX_MIN = 18
POLLED_LAG_MEDIAN_MIN = 18

# Execution-tier spread assumption: 10 bps = 0.10%. Used for market sells.
EXCHANGE_STOP_SLIPPAGE_PCT = 0.10
MIN_STOP_SLIPPAGE_PCT = 0.0001  # guard so an exact stop-price fill is never used


def polled_lag_minutes(seed_text=None, rng=None) -> int:
    """Return a measured detection lag in minutes (5 or 18).

    With seed_text the pick is deterministic across runs and workers.
    With rng the caller supplies a seeded random.Random.
    Without either a module RNG is used (tests only).
    """
    if rng is not None:
        return int(rng.choice(POLLED_LAG_SAMPLES_MIN))
    if seed_text is not None:
        digest = hashlib.sha256(str(seed_text).encode("utf-8")).hexdigest()
        idx = int(digest[:8], 16) % len(POLLED_LAG_SAMPLES_MIN)
        return int(POLLED_LAG_SAMPLES_MIN[idx])
    return int(random.choice(POLLED_LAG_SAMPLES_MIN))


def stop_level_breached(bar_open, bar_low, stop_px) -> bool:
    """True when the bar opens or trades at/below the stop level."""
    try:
        o = float(bar_open)
        l = float(bar_low)
        s = float(stop_px)
    except (TypeError, ValueError):
        return False
    if s <= 0.0:
        return False
    return bool(o <= s or l <= s)


def polled_stop_fill_price(bar_close, stop_px, slippage_pct: float = 0.0) -> float:
    """Polled stop fills at the late detection bar's market price.

    The measured detection-to-exit slippage on the paper ledger was 0.00%;
    the fill is the bar close at the detection moment, not the stop level.
    If the close happens to equal the stop level, a tiny adverse nudge keeps
    the model from assuming an exact stop-price fill.
    """
    cl = float(bar_close)
    s = float(stop_px)
    if cl <= 0.0:
        return max(0.0, s * (1.0 - MIN_STOP_SLIPPAGE_PCT / 100.0))
    slip = max(0.0, float(slippage_pct or 0.0))
    if slip > 0.0:
        cl = cl * (1.0 - slip / 100.0)
    if s > 0.0 and abs(cl - s) <= max(1e-12, s * 1e-12):
        cl = s * (1.0 - MIN_STOP_SLIPPAGE_PCT / 100.0)
    return float(cl)


def exchange_stop_fill_price(bar_open, bar_high, bar_low, bar_close, stop_px,
                             slippage_pct: float = EXCHANGE_STOP_SLIPPAGE_PCT) -> float:
    """Exchange-held stop-market fill: trigger at stop (or gap open) minus slippage.

    Near-zero trigger-to-fill lag is same-bar. A gap below the stop fills from
    the bar open. The result is always below the trigger price, never the exact
    stop price.
    """
    o = float(bar_open)
    s = float(stop_px)
    if s <= 0.0:
        return 0.0
    slip = float(slippage_pct or 0.0)
    if slip < MIN_STOP_SLIPPAGE_PCT:
        slip = max(EXCHANGE_STOP_SLIPPAGE_PCT, MIN_STOP_SLIPPAGE_PCT)
    base = min(s, o) if (o > 0.0 and o <= s) else s
    fill = base * (1.0 - slip / 100.0)
    if abs(fill - s) <= max(1e-12, s * 1e-12):
        fill = s * (1.0 - MIN_STOP_SLIPPAGE_PCT / 100.0)
    return float(fill)


def is_exact_stop_fill(fill, stop_px) -> bool:
    """True when a modelled fill equals the stop price."""
    try:
        f = float(fill)
        s = float(stop_px)
    except (TypeError, ValueError):
        return False
    return bool(abs(f - s) <= max(1e-12, abs(s) * 1e-12))


def lag_stats_from_counters(counters) -> dict:
    """Summarise stop-exit lag from twin counters (minutes)."""
    hist = {}
    for k, v in (counters or {}).items():
        if not str(k).startswith("stop_lag_min_"):
            continue
        try:
            lag = int(str(k)[len("stop_lag_min_"):])
            cnt = int(v or 0)
        except (TypeError, ValueError):
            continue
        if cnt > 0:
            hist[lag] = hist.get(lag, 0) + cnt
    n = sum(hist.values())
    if n <= 0:
        return {"n": 0, "median_min": None, "min_min": None, "max_min": None,
                "histogram": {}}
    vals = []
    for lag, cnt in sorted(hist.items()):
        vals.extend([lag] * cnt)
    vals.sort()
    mid = n // 2
    if n % 2 == 1:
        med = float(vals[mid])
    else:
        med = (vals[mid - 1] + vals[mid]) / 2.0
    return {"n": n, "median_min": med, "min_min": min(vals),
            "max_min": max(vals), "histogram": {str(k): v for k, v in sorted(hist.items())}}
