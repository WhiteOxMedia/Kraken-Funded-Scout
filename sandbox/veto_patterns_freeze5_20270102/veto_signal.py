"""Change-of-character no-buy veto intervals for one coin tape.

Definitions used (paper study):
  * Swing low/high: confirmed 2-bar pivot.  A valid bar p is a swing low when
    low[p] is strictly lower than the lows of p-2,p-1,p+1,p+2; a swing high
    when high[p] is strictly greater than the highs of p-2,p-1,p+1,p+2.  Each
    pivot is confirmed two bars later at p+2.
  * Structure: latest confirmed swing low within the last 240 bars whose low
    is higher than the previous confirmed swing low.
  * Change of character: a bar closes below that higher low; the first later
    red bar (close < open) confirms it.  The veto is live from the next bar
    after the confirming red close.  If price closes back above the higher
    low before the red confirmation, the pending break is cancelled.
  * Rebuild: the veto ends after a new swing low (pivot centre after the
    confirming bar) forms that is higher than the previous swing low during
    the veto, and a later close is above the latest confirmed swing high.
    The veto covers bars from confirming_bar+1 through rebuild_bar inclusive
    (entry is allowed starting rebuild_bar+1).
Returns sorted half-open intervals [start, end) of local bar indexes.
"""
import numpy as np


def _tol(v):
    return 1e-12 * max(1.0, abs(float(v)))


def detect_veto_intervals(o, h, l, c):
    o = np.asarray(o, dtype=np.float64)
    h = np.asarray(h, dtype=np.float64)
    l = np.asarray(l, dtype=np.float64)
    c = np.asarray(c, dtype=np.float64)
    n = len(c)
    miss = (o <= 0) & (h <= 0) & (l <= 0) & (c <= 0)
    valid = (~miss) & (c > 0)
    intervals = []
    prev_ll = None
    last_hl = None
    last_hl_p = -10**9
    last_sh = None
    pending = False
    break_bar = -1
    veto = False
    veto_start = -1
    confirm_bar = -1
    veto_prev_low = None
    veto_new_hl = False
    veto_new_hl_level = None
    veto_new_hl_p = -10**9
    for t in range(4, n):
        if not valid[t]:
            continue
        sh_conf = None
        sl_conf = None
        p = t - 2
        if (valid[p] and valid[p - 2] and valid[p - 1] and valid[p + 1] and valid[p + 2]):
            lp = float(l[p]); hp = float(h[p])
            if lp > 0.0 and lp < l[p - 2] and lp < l[p - 1] and lp < l[p + 1] and lp < l[p + 2]:
                sl_conf = (p, lp)
            if hp > 0.0 and hp > h[p - 2] and hp > h[p - 1] and hp > h[p + 1] and hp > h[p + 2]:
                sh_conf = (p, hp)
        if sh_conf is not None:
            last_sh = sh_conf[1]
        if veto:
            if sl_conf is not None and sl_conf[0] > confirm_bar:
                lp = sl_conf[1]
                if veto_prev_low is not None and lp > veto_prev_low + _tol(veto_prev_low):
                    veto_new_hl = True
                    veto_new_hl_level = lp
                    veto_new_hl_p = sl_conf[0]
                veto_prev_low = lp
            if (veto_new_hl and last_sh is not None and
                    float(c[t]) > last_sh + _tol(last_sh)):
                intervals.append((int(veto_start), int(t + 1)))
                veto = False
                pending = False
                break_bar = -1
                last_hl = veto_new_hl_level
                last_hl_p = veto_new_hl_p
                prev_ll = veto_prev_low
                veto_new_hl = False
        else:
            if sl_conf is not None:
                lp = sl_conf[1]
                if prev_ll is not None and lp > prev_ll + _tol(prev_ll):
                    last_hl = lp
                    last_hl_p = sl_conf[0]
                prev_ll = lp
            if last_hl is not None and t - last_hl_p > 240:
                last_hl = None
                pending = False
            if pending:
                if last_hl is not None and float(c[t]) > last_hl + _tol(last_hl):
                    pending = False
                elif t > break_bar and float(c[t]) < float(o[t]):
                    veto = True
                    veto_start = t + 1
                    confirm_bar = t
                    veto_prev_low = last_hl
                    veto_new_hl = False
                    veto_new_hl_level = None
                    veto_new_hl_p = -10**9
            if (not veto and not pending and last_hl is not None and
                    float(c[t]) < last_hl - _tol(last_hl)):
                pending = True
                break_bar = t
    if veto and veto_start < n:
        intervals.append((int(veto_start), int(n)))
    return intervals
