"""Shared entry-drift and small-profit exit guards.

Re-implemented independently for the Scout; no third-party bot code is copied.

Owner rules:
  * entry drift compares the current price with the signal price and skips
    only when price has moved UP by more than the configured percentage;
  * small-profit exit floor blocks only a non-stop / non-death-line exit with
    gain > 0 and gain < round-trip cost;
  * spot round trip is 0.3385%; contest round trip is 0% (no trading fees).
"""
from __future__ import annotations

import os

SPOT_ROUND_TRIP_COST_PCT = 0.3385
CONTEST_ROUND_TRIP_COST_PCT = 0.0


def entry_drift_pct(signal_px, current_px) -> float | None:
    """Percent move from signal price to current price; None if unusable."""
    try:
        sig = float(signal_px or 0.0)
        cur = float(current_px or 0.0)
    except (TypeError, ValueError):
        return None
    if sig <= 0.0 or cur <= 0.0:
        return None
    return (cur / sig - 1.0) * 100.0


def entry_drift_blocked(signal_px, current_px, max_pct) -> tuple[bool, float | None]:
    """True when current price is more than max_pct above the signal price."""
    drift = entry_drift_pct(signal_px, current_px)
    try:
        cap = float(max_pct)
    except (TypeError, ValueError):
        cap = 0.0
    if drift is None or cap < 0.0:
        return False, drift
    return bool(drift > cap + 1e-12), drift


def _is_stop_or_death_line(exit_kind="", reason="", is_stop=False,
                           is_death_line=False) -> bool:
    if is_stop or is_death_line:
        return True
    kind = str(exit_kind or "").strip().lower()
    if any(tok in kind for tok in ("stop", "death", "watch", "floor")):
        return True
    r = str(reason or "").strip().lower()
    return r.startswith((
        "stopped out", "stop hit", "hard stop", "break-even stop",
        "death-line", "death line", "watch lost", "get out — death-line",
        "get out - death-line",
    ))


def small_profit_exit_blocked(gain_pct, round_trip_pct, *,
                              exit_kind="", reason="",
                              is_stop=False, is_death_line=False) -> bool:
    """Block only a non-stop, non-death-line exit at a profit below cost.

    Stops, the death-line watch and exits that cut a loss (gain <= 0) are
    never blocked.
    """
    if _is_stop_or_death_line(exit_kind, reason, is_stop, is_death_line):
        return False
    try:
        gain = float(gain_pct)
        cost = float(round_trip_pct)
    except (TypeError, ValueError):
        return False
    return bool(gain > 1e-12 and cost > 0.0 and gain < cost - 1e-12)


def round_trip_cost_pct(obj=None, env_name="SCOUT_EXIT_FLOOR_RT_PCT") -> float:
    """Spot 0.3385%, contest 0%, unless an explicit test/operator override."""
    override = os.environ.get(env_name)
    if override not in (None, ""):
        try:
            return float(override)
        except (TypeError, ValueError):
            pass
    venue = ""
    if isinstance(obj, dict):
        venue = str(obj.get("venue") or obj.get("account") or
                    obj.get("market") or "").lower()
    venue_env = str(os.environ.get("SCOUT_VENUE") or "").lower()
    venue = venue or venue_env
    if "spot" in venue:
        return SPOT_ROUND_TRIP_COST_PCT
    return CONTEST_ROUND_TRIP_COST_PCT
