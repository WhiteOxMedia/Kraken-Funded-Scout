"""Whale / order-block entry rule for the twin 1m tape.

Exact working definitions (paper study, Jan 2 2027):
  * Push: at bar t, close[t] >= close[t-N] * (1 + X/100), all bars t-N..t valid,
    and the same condition was false at t-1 (a new push crossing). Push start
    is s = t-N. Push high = max high[s..t].
  * Order block: the last down candle (close < open) strictly before s, found
    within 120 bars before s. Block low/high are that candle's low/high.
  * After the push, wait up to 480 minutes for price to pull back into the block
    (a bar whose low <= block high and high >= block low).
  * Rejection: a bar from the pullback start onward that touches the block
    (low <= block high) and closes back above the block low (close > block low).
  * Last swing high before the pullback: the latest confirmed 2-bar swing high
    strictly below the push high, with centre before the first pullback bar.
    A 2-bar swing high is a valid bar whose high is strictly above the two
    bars before it and the two bars after it; it is confirmed two bars later.
    The search goes back up to 120 bars before the push start. If none exists,
    the setup is skipped.
  * Entry: first bar after rejection whose close is strictly above that swing
    high. Same bar may be the rejection bar.
  * Stop: block low * (1 - 0.003), i.e. 0.3% just below the block low.
  * Unmitigated level: a push high not exceeded (high > level) by any later
    bar since that push. At entry, the goal is the nearest active unmitigated
    level above the entry close (the push's own level if it is still active).
    If no such level exists, the trade has no price goal and uses the 480m cap.
  * Time cap: 480 minutes after entry for every trade (fixed-goal row uses a
    fixed +2% price goal; stop and 480m cap unchanged).
  * Missing bars: a missing bar (O=H=L=C=0) breaks validity; push windows need
    every bar valid; order-block/swing bars must be valid.
"""
import numpy as np

OB_LOOKBACK = 120
SWING_WIDTH = 2
SETUP_WAIT_MIN = 480
STOP_BUFFER = 0.003


def detect_entries(o, h, l, c, X, N, limit=None,
                   ob_lookback=OB_LOOKBACK, swing_width=SWING_WIDTH,
                   setup_wait=SETUP_WAIT_MIN, stop_buffer=STOP_BUFFER,
                   block_lookback=None, swing_lookback=None,
                   max_block_below_entry_pct=None):
    """Return entry dicts for one coin on one contiguous tape.

    o,h,l,c are 1D float arrays of equal length. Entries are limited to
    entry index < limit when limit is given (default len(c)).
    """
    o = np.asarray(o, dtype=np.float64)
    h = np.asarray(h, dtype=np.float64)
    l = np.asarray(l, dtype=np.float64)
    c = np.asarray(c, dtype=np.float64)
    n = len(c)
    if limit is None or limit > n:
        limit = n
    miss = (o <= 0) & (h <= 0) & (l <= 0) & (c <= 0)
    valid = (~miss) & (c > 0)
    down = valid & (c < o)
    cond = np.zeros(n, dtype=bool)
    if n > N:
        prev = c[:-N]
        pref_inv = np.r_[0, np.cumsum((~valid).astype(np.int64))]
        win_all_valid = (pref_inv[N + 1:] - pref_inv[:-N - 1]) == 0
        ratio = np.where(prev > 0, c[N:] / np.where(prev > 0, prev, 1.0) - 1.0, -1.0)
        cond[N:] = win_all_valid & (prev > 0) & valid[N:] & (ratio >= X / 100.0)
    cross = cond & ~np.r_[False, cond[:-1]]
    cand_ts = np.flatnonzero(cross & (np.arange(n) < limit)).tolist()
    entries = []
    levels = []  # [level_high, push_end_t]
    for t in cand_ts:
        s = t - N
        push_hi = float(np.max(h[s:t + 1]))
        if not (push_hi > 0.0):
            continue
        # Prune older active levels already traded above, then add this push.
        keep = []
        for lh, lt in levels:
            if lt < t and float(np.max(h[lt + 1:t + 1])) > lh + 1e-12:
                continue
            keep.append([lh, lt])
        levels = keep
        levels.append([push_hi, t])
        _bl = ob_lookback if block_lookback is None else int(block_lookback)
        _sl = ob_lookback if swing_lookback is None else int(swing_lookback)
        b0 = max(0, s - _bl)
        downs = np.flatnonzero(down[b0:s])
        if len(downs) == 0:
            continue
        b = b0 + int(downs[-1])
        blo = float(l[b]); bhi = float(h[b])
        if not (blo > 0.0 and bhi > blo):
            continue
        end = min(n, t + 1 + setup_wait)
        j_pb = None
        rejected = False
        swing_hi = None
        entry = None
        j = t + 1
        while j < end:
            hj = float(h[j])
            if hj > 0.0:
                # remove levels mitigated by this bar
                levels = [lv for lv in levels if not (hj > lv[0] + 1e-12)]
            if j_pb is None:
                if l[j] <= bhi and hj >= blo:
                    j_pb = j
                    p_lo = max(swing_width, s - _sl)
                    p_hi = j_pb - swing_width  # p + swing_width <= pullback start
                    for p in range(p_hi, p_lo - 1, -1):
                        if not valid[p]:
                            continue
                        hp = float(h[p])
                        if hp >= push_hi - 1e-12:
                            continue
                        ok = True
                        for q in range(p - swing_width, p + swing_width + 1):
                            if q == p:
                                continue
                            if (not valid[q]) or not (hp > h[q]):
                                ok = False
                                break
                        if ok:
                            swing_hi = hp
                            break
            if j_pb is not None and swing_hi is not None:
                if l[j] <= bhi and c[j] > blo:
                    rejected = True
                if rejected and c[j] > swing_hi:
                    entry = j
                    break
            j += 1
        if entry is None:
            continue
        entry_px = float(c[entry])
        if max_block_below_entry_pct is not None:
            _min_lo = entry_px * (1.0 - float(max_block_below_entry_pct) / 100.0)
            if blo < _min_lo - 1e-12:
                continue
        cand_levels = [lv[0] for lv in levels if lv[0] > entry_px + 1e-12]
        target_px = min(cand_levels) if cand_levels else None
        stop_px = blo * (1.0 - stop_buffer)
        entries.append({
            'entry_j': int(entry),
            'entry_px': entry_px,
            'target_px': target_px,
            'stop_px': stop_px,
            'block_lo': blo,
            'block_hi': bhi,
            'push_high': push_hi,
            'swing_hi': float(swing_hi),
            'push_t': int(t),
            'pullback_j': int(j_pb),
            'reject_j': int(j),
        })
    return entries


def detect_support_entries(o, h, l, c, X, N, limit=None,
                           range_lookback=120, swing_lookback=240,
                           swing_width=2, setup_wait=SETUP_WAIT_MIN,
                           stop_buffer=STOP_BUFFER):
    """First-support variant after a push.

    Support candidates below push-end close: (a) prior range edge = highest
    high of the 120 bars before push start, (b) latest higher swing low before
    push start (2-bar swing lows confirmed before push start, searched back 240
    bars, higher than the previous swing low in that sequence).  The first
    support is the higher candidate (nearer to push-end close).  Entry is the
    first bar after the push whose low touches the support and whose close is
    back above support; entry price is that close.  Stop is max(entry*0.985,
    support*0.997) applied in the runner via stop cap 1.5% and structural stop.
    Goal is the push high, else 480m cap.
    """
    o = np.asarray(o, dtype=np.float64)
    h = np.asarray(h, dtype=np.float64)
    l = np.asarray(l, dtype=np.float64)
    c = np.asarray(c, dtype=np.float64)
    n = len(c)
    if limit is None or limit > n:
        limit = n
    miss = (o <= 0) & (h <= 0) & (l <= 0) & (c <= 0)
    valid = (~miss) & (c > 0)
    cond = np.zeros(n, dtype=bool)
    if n > N:
        prev = c[:-N]
        pref_inv = np.r_[0, np.cumsum((~valid).astype(np.int64))]
        win_all_valid = (pref_inv[N + 1:] - pref_inv[:-N - 1]) == 0
        ratio = np.where(prev > 0, c[N:] / np.where(prev > 0, prev, 1.0) - 1.0, -1.0)
        cond[N:] = win_all_valid & (prev > 0) & valid[N:] & (ratio >= X / 100.0)
    cross = cond & ~np.r_[False, cond[:-1]]
    cand_ts = np.flatnonzero(cross & (np.arange(n) < limit)).tolist()
    entries = []
    for t in cand_ts:
        s = t - N
        push_hi = float(np.max(h[s:t + 1]))
        close_t = float(c[t])
        if not (push_hi > 0.0 and close_t > 0.0):
            continue
        b0 = max(0, s - int(range_lookback))
        edge = None
        if s > b0:
            wv = valid[b0:s]
            wh = h[b0:s]
            if np.any(wv):
                edge = float(np.max(wh[wv]))
                if not (edge > 0.0 and edge < close_t - 1e-12 and
                        edge <= push_hi + 1e-12):
                    edge = None
        # Swing lows fully confirmed before push start.
        sw_lo = max(2, s - int(swing_lookback))
        sw_hi = s - 3
        lows = []
        for p in range(sw_lo, sw_hi + 1):
            if not valid[p]:
                continue
            lp = float(l[p])
            if lp <= 0.0:
                continue
            ok = True
            for q in range(p - swing_width, p + swing_width + 1):
                if q == p:
                    continue
                if (not valid[q]) or not (lp < l[q]):
                    ok = False
                    break
            if ok:
                lows.append((p, lp))
        hl = None
        for idx in range(1, len(lows)):
            lp = lows[idx][1]
            prev_lp = lows[idx - 1][1]
            if lp > prev_lp + 1e-12:
                if lp < close_t - 1e-12 and lp <= push_hi + 1e-12:
                    hl = lp
        cands = [v for v in (edge, hl) if v is not None]
        if not cands:
            continue
        level = float(max(cands))
        j = t + 1
        end = min(n, t + 1 + int(setup_wait))
        entry = None
        touch_j = None
        while j < end:
            if valid[j]:
                if float(l[j]) <= level + 1e-12:
                    if touch_j is None:
                        touch_j = j
                    if float(c[j]) > level + 1e-12:
                        entry = j
                        break
            j += 1
        if entry is None:
            continue
        entry_px = float(c[entry])
        stop_px = level * (1.0 - stop_buffer)
        target_px = push_hi if push_hi > entry_px + 1e-12 else None
        entries.append({
            'entry_j': int(entry), 'entry_px': entry_px,
            'target_px': target_px, 'stop_px': stop_px,
            'block_lo': level, 'block_hi': level,
            'push_high': push_hi, 'swing_hi': level,
            'push_t': int(t),
            'pullback_j': int(touch_j if touch_j is not None else entry),
            'reject_j': int(entry),
        })
    return entries


def detect_gap_entries(o, h, l, c, range_min=30, range_lookback=120,
                       limit=None, setup_wait=SETUP_WAIT_MIN,
                       stop_buffer=STOP_BUFFER):
    """Gap breakout variant.

    Range high X = highest high of the prior 120 valid bars.  Price must have
    ranged under X for at least 30 minutes: the highest high of the last 30
    bars before t is strictly below X (so the range high X was last set at
    least 30 bars ago and price stayed under it).  Break bar t closes above X
    and leaves a gap when its low is strictly above the high of the candle two
    bars before it (gap low=h[t-2], gap top=l[t]).  First later bar
    overlapping the gap (low<=gap top and high>=gap low) enters at the gap top
    (or the bar open if that is lower).  If price first trades completely
    below gap low, the gap setup dies.  Stop is gap low * 0.997.  Target is
    entry + 2*(entry-stop).  Setup wait 480m.
    """
    o = np.asarray(o, dtype=np.float64)
    h = np.asarray(h, dtype=np.float64)
    l = np.asarray(l, dtype=np.float64)
    c = np.asarray(c, dtype=np.float64)
    n = len(c)
    if limit is None or limit > n:
        limit = n
    if n <= range_lookback + 2:
        return []
    miss = (o <= 0) & (h <= 0) & (l <= 0) & (c <= 0)
    valid = (~miss) & (c > 0)
    rb = int(range_lookback)
    rm = int(range_min)
    win_h = np.lib.stride_tricks.sliding_window_view(h, rb)
    X = np.full(n, np.nan)
    X[rb:] = win_h[:n - rb].max(axis=1)
    win30 = np.lib.stride_tricks.sliding_window_view(h, rm)
    R = np.full(n, np.nan)
    R[rm:] = win30[:n - rm].max(axis=1)
    inv = (~valid).astype(np.int64)
    pref = np.r_[0, np.cumsum(inv)]
    prior_valid = np.zeros(n, dtype=bool)
    prior_valid[rb:] = (pref[rb:n] - pref[0:n - rb]) == 0
    cond = np.zeros(n, dtype=bool)
    cond[rb:] = (prior_valid[rb:] & valid[rb:] & valid[rb - 2:n - 2] &
                 (c[rb:] > X[rb:]) &
                 (R[rb:] < X[rb:] - 1e-12) &
                 (l[rb:] > h[rb - 2:n - 2] + 1e-12))
    cand_ts = np.flatnonzero(cond & (np.arange(n) < limit)).tolist()
    entries = []
    for t in cand_ts:
        gap_low = float(h[t - 2])
        gap_top = float(l[t])
        if not (gap_low > 0.0 and gap_top > gap_low):
            continue
        j = t + 1
        end = min(n, t + 1 + int(setup_wait))
        entry = None
        entry_px = None
        while j < end:
            if valid[j]:
                if float(h[j]) < gap_low - 1e-12:
                    break
                if float(l[j]) <= gap_top + 1e-12:
                    entry = j
                    oj = float(o[j]) if o[j] > 0 else gap_top
                    entry_px = min(oj, gap_top)
                    break
            j += 1
        if entry is None:
            continue
        stop_px = gap_low * (1.0 - stop_buffer)
        target_px = entry_px + 2.0 * (entry_px - stop_px)
        entries.append({
            'entry_j': int(entry), 'entry_px': float(entry_px),
            'target_px': float(target_px), 'stop_px': float(stop_px),
            'block_lo': gap_low, 'block_hi': gap_top,
            'push_high': gap_top, 'swing_hi': gap_low,
            'push_t': int(t),
            'pullback_j': int(entry), 'reject_j': int(entry),
        })
    return entries
