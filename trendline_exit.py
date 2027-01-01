"""Trendline exit rule (Dec 31 2026) — live exit for open racer positions.

Rule (the whole exit rule, from SEQUENCE_PARKED_BIG_TIERS_RAMBO_REPORT.md
row 6, "Trendline exit row 3 on keeper entries"):
  exit when a 5-minute candle closes below the uptrend line's lower zone
  edge (line x 0.998).

The line is the same one measured in sequence_trendline_stoch_2026_12_23.py:
  * Swing low: 5m 2-bar fractal (low < the two bars before, <= the two bars
    after), confirmed two bars later.
  * Uptrend line: positive-slope line through two confirmed swing lows,
    using the last 30 confirmed swing lows.  A swing low touches the line
    when its low is within +/-0.2% of the line value at that swing bar.
    Most touches wins; ties go to the more recent second anchor, then the
    steeper normalised slope, then the higher line at the current bar.
  * The line is rebuilt only when a new swing low confirms.  A 5m close
    below the lower zone edge (line x 0.998) breaks the line; the line is
    then off until a new line is built.  No lookahead.

Pure functions only: no live files, no I/O, no clock reads.
"""
from __future__ import annotations

ZONE = 0.002
ZONE_EDGE = 1.0 - ZONE  # 0.998 — the lower zone edge
SWING_K = 2
MAX_SWINGS = 30
TF_MINUTES = 5
TF_SECONDS = TF_MINUTES * 60


def _ok(o, h, l, c) -> bool:
    try:
        return (float(o) > 0 and float(h) > 0 and float(l) > 0
                and float(c) > 0)
    except (TypeError, ValueError):
        return False


def resample_5m(rows):
    """Build valid 5m bars from 1-minute rows [(ts, o, h, l, c), ...].

    Same shape as the study's resample: buckets align to 300 seconds; a
    bucket with no valid 1m bar is skipped; open = first valid open,
    high = max high, low = min low, close = last valid close.
    Returns a sorted list of (bucket_ts, o, h, l, c).
    """
    buckets: dict[int, list] = {}
    for row in rows or []:
        try:
            ts = int(row[0])
            o, h, l, c = float(row[1]), float(row[2]), float(row[3]), float(row[4])
        except (TypeError, ValueError, IndexError):
            continue
        if not _ok(o, h, l, c):
            continue
        b = ts - (ts % TF_SECONDS)
        cur = buckets.get(b)
        if cur is None:
            buckets[b] = [o, h, l, c]
        else:
            cur[1] = max(cur[1], h)
            cur[2] = min(cur[2], l)
            cur[3] = c
    return [(int(b), v[0], v[1], v[2], v[3]) for b, v in sorted(buckets.items())]


def swing_lows(bars):
    """Confirmed 2-bar fractal swing lows: (bar, confirm_bar, low price)."""
    n = len(bars)
    k = SWING_K
    out = []
    for i in range(k, n - k):
        lo = float(bars[i][3])
        if (lo < float(bars[i - 1][3]) and lo < float(bars[i - 2][3])
                and lo <= float(bars[i + 1][3])
                and lo <= float(bars[i + 2][3])):
            out.append((i, i + k, lo))
    return out


def build_trendline(bars, max_swings: int = MAX_SWINGS):
    """Return (line_val, line_break, swings) over 5m bars.

    line_val[b] = the active uptrend line value at bar b (None when none).
    line_break[b] = True when the close at bar b is below the line that was
    active before bar b times 0.998.
    """
    n = len(bars)
    C = [float(b[4]) for b in bars]
    swings = swing_lows(bars)
    line_val: list[float | None] = [None] * n
    line_break = [False] * n
    active = None  # (x1, y1, slope)
    sw: list[tuple[int, float]] = []
    j = 0
    ns = len(swings)
    for b in range(n):
        old_cur = None
        if active is not None:
            x1, y1, m = active
            old_cur = y1 + m * (b - x1)
        added = False
        while j < ns and swings[j][1] <= b:
            i, _ci, p = swings[j]
            sw.append((i, p))
            if len(sw) > max_swings:
                sw.pop(0)
            j += 1
            added = True
        cb = C[b]
        if cb <= 0:
            continue
        if active is not None:
            cur = old_cur
            line_val[b] = cur
            if cb < cur * ZONE_EDGE:
                line_break[b] = True
                active = None
        if added:
            best = None
            best_key = None
            Lsw = len(sw)
            for ai in range(Lsw - 1):
                x1, y1 = sw[ai]
                for bi in range(ai + 1, Lsw):
                    x2, y2 = sw[bi]
                    if x2 <= x1 or y2 <= y1:
                        continue
                    m = (y2 - y1) / (x2 - x1)
                    cur = y1 + m * (b - x1)
                    if cur <= 0:
                        continue
                    if cur > cb * (1.0 + ZONE):
                        continue
                    touches = 0
                    for (x, y) in sw:
                        if x < x1:
                            continue
                        ly = y1 + m * (x - x1)
                        if abs(y - ly) <= ZONE * ly:
                            touches += 1
                    key = (touches, x2, m / y1, cur)
                    if best_key is None or key > best_key:
                        best_key = key
                        best = (x1, y1, m, touches)
            if best is not None:
                active = best[:3]
                line_val[b] = best[1] + best[2] * (b - best[0])
    return line_val, line_break, swings


def trendline_break_on_bars(bars, entry_ts: int, close_bucket_ts: int | None = None):
    """Check the last 5m bar for the trendline exit rule.

    bars: sorted complete 5m bars [(bucket_ts, o, h, l, c), ...].
    entry_ts: epoch seconds (the entry bar's open time).
    Returns a dict when the last bar's close is below the lower zone edge
    of the uptrend line active before that bar and the 5m close is after
    the entry; otherwise None.
    """
    if not bars:
        return None
    last = bars[-1]
    bucket = int(last[0])
    if close_bucket_ts is not None and bucket != int(close_bucket_ts):
        return None
    # The 5m close (last minute of the bucket) must be after the entry bar.
    if bucket + (TF_SECONDS - 60) <= int(entry_ts):
        return None
    line_val, line_break, swings = build_trendline(bars)
    if not line_break[-1]:
        return None
    line = line_val[-1]
    close = float(last[4])
    edge = (float(line) * ZONE_EDGE) if line is not None else None
    return {
        "bucket_ts": bucket,
        "close": close,
        "line": (float(line) if line is not None else None),
        "edge": edge,
        "swings": len(swings),
    }


def trendline_break_on_1m_rows(rows, ts_bar: int, entry_ts: int,
                               lookback_bars: int = 500):
    """Live racer seam: 1m rows up to ts_bar -> 5m bars -> break check.

    Only fires on a 5-minute close boundary (the 1m bar closing the 5m
    bucket: (ts_bar + 60) % 300 == 0).
    """
    ts_bar = int(ts_bar)
    if (ts_bar + 60) % TF_SECONDS != 0:
        return None
    keep = [r for r in (rows or []) if int(r[0]) <= ts_bar]
    if lookback_bars and lookback_bars > 0:
        keep = keep[-(int(lookback_bars) * TF_MINUTES):]
    bars = resample_5m(keep)
    if not bars:
        return None
    expected_bucket = ts_bar - (ts_bar % TF_SECONDS)
    return trendline_break_on_bars(bars, entry_ts,
                                   close_bucket_ts=expected_bucket)


def trendline_break_on_ohlcv(ohlcv, now_ts: int, entry_ts: int,
                             lookback_bars: int = 500):
    """Bot feed: ccxt OHLCV rows [[ts_ms, o, h, l, c, v], ...] -> 5m check.

    Uses only completed 5m candles (bucket close time <= now_ts).
    """
    if not ohlcv:
        return None
    bars = []
    for row in ohlcv:
        try:
            ts_ms = float(row[0])
            o, h, l, c = float(row[1]), float(row[2]), float(row[3]), float(row[4])
        except (TypeError, ValueError, IndexError):
            continue
        if not _ok(o, h, l, c):
            continue
        sec = int(ts_ms // 1000)
        bucket = sec - (sec % TF_SECONDS)
        # A 5m candle is complete once its bucket has fully closed.
        if bucket + TF_SECONDS > int(now_ts):
            continue
        bars.append((bucket, o, h, l, c))
    bars.sort(key=lambda b: b[0])
    if not bars:
        return None
    if lookback_bars and lookback_bars > 0:
        bars = bars[-int(lookback_bars):]
    return trendline_break_on_bars(bars, entry_ts, close_bucket_ts=bars[-1][0])
