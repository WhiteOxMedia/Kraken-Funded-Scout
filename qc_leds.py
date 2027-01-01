"""Live source readers for the Quick Check warning LEDs.

Every LED reads the live state it is named for on each console refresh.
No reader falls back to the scan snapshot: when the source file is missing
or unreadable, the reader returns known=False with a plain reason so the
console shows a clear UNKNOWN state instead of an old value.

Read-only: nothing here changes a guard, gate, size or exit decision.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

MST = ZoneInfo("America/Denver")


def _unknown(reason: str, **extra) -> dict:
    out = {"known": False, "unknown": True,
           "reason": str(reason or "source missing")}
    out.update(extra)
    return out


def _known(**extra) -> dict:
    out = {"known": True, "unknown": False, "reason": ""}
    out.update(extra)
    return out


def _now_mst(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(MST)
    if now.tzinfo is None:
        return now.replace(tzinfo=MST)
    return now.astimezone(MST)


def read_tide(status_fn=None) -> dict:
    """Fleet tide state from its live source (candle cache)."""
    try:
        fn = status_fn
        if fn is None:
            import background_scanner as bs
            fn = getattr(bs, "_fleet_tide_status", None)
            if fn is None:
                return _unknown("tide source function missing")
        st = fn()
        if not isinstance(st, dict):
            return _unknown("tide source unreadable")
        if not st.get("fresh") or st.get("state") is None:
            return _unknown(st.get("reason") or "no fresh tide data",
                            state=None, pct=None,
                            age_min=st.get("age_min"))
        return _known(state=st.get("state"), pct=st.get("pct"),
                      age_min=st.get("age_min"))
    except Exception as exc:
        return _unknown(f"tide read failed: {exc}")


def read_rotation(asset: str, lock_path=None, confirm_window_min: float = 0.0,
                  gate_fn=None) -> dict:
    """Rotation / re-entry state read from rotation_lockout.json live."""
    try:
        if lock_path is None:
            import background_scanner as bs
            lock_path = getattr(bs, "ROTATION_LOCKOUT_FILE", None)
        if not lock_path:
            return _unknown("rotation_lockout.json path missing")
        p = Path(lock_path)
        if not p.exists():
            return _unknown(f"{p.name} missing", allowed=False,
                            reentry=False, fine=0.0)
        fn = gate_fn
        if fn is None:
            import background_scanner as bs
            fn = getattr(bs, "rotation_gate", None)
            if fn is None:
                return _unknown("rotation gate missing", allowed=False,
                                reentry=False, fine=0.0)
        allowed, reason, reentry, fine = fn(
            asset, confirm_window_min=confirm_window_min)
        return _known(allowed=bool(allowed), reason=str(reason or ""),
                      reentry=bool(reentry), fine=float(fine or 0.0))
    except Exception as exc:
        return _unknown(f"rotation read failed: {exc}", allowed=False,
                        reentry=False, fine=0.0)


def read_yesterday(pair: str, db_path=None, ctx_fn=None) -> dict:
    """Yesterday's same-hour context read from ohlcv_cache.db live."""
    try:
        if db_path is None:
            import background_scanner as bs
            db_path = getattr(bs, "_OHLCV_CACHE_PATH", None)
        if not db_path:
            return _unknown("ohlcv_cache.db path missing", context=None)
        p = Path(db_path)
        if not p.exists():
            return _unknown(f"{p.name} missing", context=None)
        fn = ctx_fn
        if fn is None:
            import background_scanner as bs
            fn = getattr(bs, "rotation_yesterday_context", None)
            if fn is None:
                return _unknown("yesterday source function missing",
                                context=None)
        ctx = fn(pair)
        if not isinstance(ctx, dict) or not ctx.get("shape"):
            return _unknown(f"no rows in {p.name}", context=None)
        return _known(context=ctx)
    except Exception as exc:
        return _unknown(f"yesterday read failed: {exc}", context=None)


def read_tidebar(tide_state: str | None, flips_path=None) -> dict:
    """Tide-bar flip state read from tide_bar_flips.json live."""
    try:
        if flips_path is None:
            import tidebar_weekly as tbw
            flips_path = getattr(tbw, "FLIP_FILE", None)
        if not flips_path:
            return _unknown("tide_bar_flips.json path missing",
                            flipped=False)
        p = Path(flips_path)
        if not p.exists():
            return _unknown(f"{p.name} missing", flipped=False)
        try:
            flips = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            return _unknown(f"{p.name} unreadable: {exc}", flipped=False)
        if not isinstance(flips, dict):
            return _unknown(f"{p.name} unreadable", flipped=False)
        if not tide_state:
            return _unknown("no tide state", flipped=False)
        if tide_state not in flips:
            return _unknown(f"{tide_state} not in {p.name}", flipped=False)
        rec = flips.get(tide_state) or {}
        return _known(flipped=bool(rec.get("flipped")
                                   if isinstance(rec, dict) else rec))
    except Exception as exc:
        return _unknown(f"tide bar read failed: {exc}", flipped=False)


def read_goal(kraken, pair: str, goal_fn=None) -> dict:
    """Market goal read live from the scanner goal engine."""
    try:
        fn = goal_fn
        if fn is None:
            import background_scanner as bs
            fn = getattr(bs, "_market_goal_pct", None)
            if fn is None:
                return _unknown("goal engine missing", goal_pct=None)
        val = fn(kraken, pair)
        g = float(val or 0.0)
        if g <= 0:
            return _unknown("goal engine returned no number", goal_pct=None)
        return _known(goal_pct=g)
    except Exception as exc:
        return _unknown(f"goal read failed: {exc}", goal_pct=None)


def read_raw_move(pair: str, now: datetime | None = None,
                  move_fn=None) -> dict:
    """Engine expected move read live from the volatility engine."""
    try:
        if move_fn is not None:
            val = move_fn(pair)
        else:
            import background_scanner as bs
            from volatility_engine import get_move_threshold
            _now = _now_mst(now)
            rw = getattr(bs, "_rotation_window", None)
            sd = getattr(bs, "_schedule_for_dow", None)
            if rw is None or sd is None:
                return _unknown("engine window source missing",
                                raw_move=None)
            win = rw(_now)
            rot_key = win[2] if win else "08-12"
            val = get_move_threshold(pair, rot_key,
                                     sd(_now.weekday()), level="standard")
        if val is None:
            return _unknown("engine returned no expected move",
                            raw_move=None)
        return _known(raw_move=float(val))
    except Exception as exc:
        return _unknown(f"engine expected-move read failed: {exc}",
                        raw_move=None)


def read_candles(kraken, pair: str, cfg, fetch_fn=None) -> dict:
    """Live candle read for the liquidity LED (24h quote volume)."""
    try:
        fn = fetch_fn
        if fn is None:
            import app as app_mod
            fn = getattr(app_mod, "fetch_df", None)
            if fn is None:
                return _unknown("candle source missing", df=None, px=None,
                                volume_usd=None)
        df = fn(kraken, pair, cfg)
        if df is None or len(df) == 0:
            return _unknown("candle source empty", df=None, px=None,
                            volume_usd=None)
        vol = df["volume"].tail(24) * df["close"].tail(24)
        qv = float(vol.sum())
        px = float(df["close"].iloc[-1])
        return _known(df=df, px=px, volume_usd=qv)
    except Exception as exc:
        return _unknown(f"candle read failed: {exc}", df=None, px=None,
                        volume_usd=None)


def read_carry(pair: str, spend: float, kraken=None, book_fn=None) -> dict:
    """Book carry read live from the order-book snapshot."""
    try:
        fn = book_fn
        if fn is None:
            from execution_tiers import liquidity_snapshot
            exchange = getattr(kraken, "exchange", kraken)
            fn = lambda: liquidity_snapshot(exchange, pair, float(spend))
        snap = fn()
        if not isinstance(snap, dict) or not snap.get("ok"):
            reason = (snap.get("reason") if isinstance(snap, dict)
                      else "book unavailable") or "book unavailable"
            return _unknown(reason, carry_usd=None)
        depth = float((snap.get("book") or {}).get("ask_tob") or 0.0)
        if depth <= 0:
            return _unknown("book ask depth missing", carry_usd=None)
        return _known(carry_usd=depth * 0.20)
    except Exception as exc:
        return _unknown(f"book read failed: {exc}", carry_usd=None)


def read_chase(kraken, pair: str, px: float, fetch15_fn=None) -> dict:
    """Chase distance read live from the last four 15m candles."""
    try:
        fn = fetch15_fn
        if fn is None:
            fn = getattr(kraken, "fetch_ohlcv", None)
            if fn is None:
                return _unknown("15m candle source missing", chase_pct=None)
        c15 = fn(pair, interval_minutes=15, limit=5)
        if not c15 or len(c15) < 1:
            return _unknown("15m candles missing", chase_pct=None)
        lows = [float(c[3]) for c in c15[-4:]]
        base = min(lows)
        if base <= 0:
            return _unknown("15m candle base missing", chase_pct=None)
        return _known(chase_pct=(float(px) - base) / base * 100.0)
    except Exception as exc:
        return _unknown(f"chase read failed: {exc}", chase_pct=None)


def read_trend(df, cfg, px: float, trend_fn=None) -> dict:
    """Trend state read live from the live candles and EMAs."""
    try:
        if df is None or len(df) == 0:
            return _unknown("candles missing", trend=None)
        if trend_fn is not None:
            val = trend_fn(df, cfg, px)
        else:
            from indicators import ema
            es = float(ema(df["close"], cfg.ema_short).iloc[-1])
            el = float(ema(df["close"], cfg.ema_long).iloc[-1])
            if es < el and float(px) < el:
                val = "FALLING"
            elif es > el:
                val = "UP"
            else:
                val = "BASING"
        return _known(trend=str(val))
    except Exception as exc:
        return _unknown(f"trend read failed: {exc}", trend=None)


def read_lone_wolf(kraken, pair: str, lw_fn=None) -> dict:
    """Lone-wolf context read live from the shared scanner test."""
    try:
        fn = lw_fn
        if fn is None:
            import background_scanner as bs
            fn = getattr(bs, "lone_wolf_discount", None)
            if fn is None:
                return _unknown("lone-wolf source missing", pts=0, note="")
        pts, note = fn(kraken, pair)
        return _known(pts=int(pts or 0), note=str(note or ""))
    except Exception as exc:
        return _unknown(f"lone-wolf read failed: {exc}", pts=0, note="")


def live_state(kraken, pair: str, cfg, asset: str, *,
               now: datetime | None = None, fetch_df_fn=None,
               tide_fn=None, rotation_fn=None, rotation_path=None,
               yesterday_fn=None, yesterday_path=None,
               tidebar_path=None, goal_fn=None, raw_move_fn=None,
               book_fn=None, chase_fn=None, trend_fn=None,
               lone_wolf_fn=None) -> dict:
    """Read every live LED source once for a console refresh.

    One failed source marks only its own LED unknown; all other LEDs
    still read live.
    """
    try:
        import background_scanner as _bs_conf
        _cwin = float(getattr(_bs_conf, "ROTATION_CONFIRM_WINDOW_MIN", 0.0)
                      or 0.0)
    except Exception:
        _cwin = 0.0
    tide = read_tide(tide_fn)
    rotation = read_rotation(
        asset, lock_path=rotation_path,
        confirm_window_min=_cwin,
        gate_fn=rotation_fn)
    yesterday = read_yesterday(pair, db_path=yesterday_path,
                               ctx_fn=yesterday_fn)
    candles = read_candles(kraken, pair, cfg, fetch_fn=fetch_df_fn)
    px = candles.get("px") if candles.get("known") else None
    tidebar = read_tidebar(tide.get("state") if tide.get("known") else None,
                           flips_path=tidebar_path)
    goal = read_goal(kraken, pair, goal_fn=goal_fn)
    raw_move = read_raw_move(pair, now=now, move_fn=raw_move_fn)
    carry = read_carry(pair, float(getattr(cfg, "challenge_balance", 0.0) or 0.0),
                       kraken=kraken, book_fn=book_fn)
    if px is None:
        chase = _unknown("candles missing", chase_pct=None)
        trend = _unknown("candles missing", trend=None)
    else:
        chase = read_chase(kraken, pair, px, fetch15_fn=chase_fn)
        trend = read_trend(candles.get("df"), cfg, px, trend_fn=trend_fn)
    lone_wolf = read_lone_wolf(kraken, pair, lw_fn=lone_wolf_fn)
    return {
        "candles": candles,
        "tide": tide,
        "rotation": rotation,
        "yesterday": yesterday,
        "tidebar": tidebar,
        "goal": goal,
        "raw_move": raw_move,
        "carry": carry,
        "chase": chase,
        "trend": trend,
        "lone_wolf": lone_wolf,
    }
