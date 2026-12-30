"""overwatch_percoin.py — per-coin, market-aware split push dial + cooldown (Dec 27).

SHADOW BY DEFAULT. This module computes and records what each coin's split push
move and cooldown SHOULD be, from that coin's own history and the current
Overwatch market regime. It never changes live execution: `SHADOW_ONLY` is True
and `suggest()` marks every record `applied: False`. Anthony approves any switch
to live separately.

The account-wide rules stay account-wide and are NOT per-coin here: survival
guard (advisory, 10% min size, 0.9% peak drawdown, 4h pause, 0.5x probe),
overnight no-buy 20:00-24:00 Denver, unfilled pick expiry 6h, exit-check wait
OFF, worth floor OFF.

PER-COIN SPLIT PUSH DIAL (push_move_pct):
  * anchor 0.05% for every coin (the proven winner in
    sandbox/ABLATION_COMBINED_STACK_20261227.md);
  * a coin does NOT move off 0.05% until it has MIN_SAMPLES (5) judged picks
    or trades in its history;
  * the coin's own history nudges the dial: unfilled/late-exit pressure and a
    high stop rate move it up (need more confirmation), clean wins and
    late-entry marks ease it down (get in sooner), plus the Overwatch market
    regime (TREND_UP eases, CHOP/HIGH_VOL/RISK_OFF add confirmation);
  * HARD CLAMP 0.03% to 0.08% — it can never drift toward 0.15% or 0.25%.

PER-COIN COOLDOWN (cooldown_min, racer repeat entries):
  * anchor 60 minutes;
  * below MIN_SAMPLES -> anchor 60;
  * after a stop-out or a choppy streak a coin stretches to 90-120 minutes;
  * a coin cleanly hitting goals with 5+ samples tightens to 30-45 minutes;
  * HARD CLAMP 30 to 120 minutes.

DATA THE DIAL READS (all read-only):
  * popup_to_push stats from scout_alert_times.jsonl via timing_audit/timing_tally
    (pushed, unfilled, unfilled_share, gap_s_median);
  * late-entry and late-exit marks and judged trade count from the timing tally
    by_coin rows;
  * per-coin wins/stops/outcomes folded into coin_history.json's `overwatch`
    record (`coin_history.observe_overwatch`);
  * closed trades in timing_live_state.json (recent win/stop rate);
  * the current market regime from Overwatch (market_regime regime log).
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

# ── per-coin split push dial ───────────────────────────────────────────────
PUSH_ANCHOR_PCT = 0.05       # every coin starts here (proven fixed winner)
PUSH_MIN_PCT = 0.03          # HARD clamp low — never below this
PUSH_MAX_PCT = 0.08          # HARD clamp high — never near 0.15 / 0.25
PUSH_NUDGE_PCT = 0.03        # maximum distance from anchor before the clamp
MIN_SAMPLES = 5              # judged picks or trades before moving off anchor

# ── per-coin cooldown (racer repeat entries) ───────────────────────────────
COOLDOWN_ANCHOR_MIN = 60
COOLDOWN_MIN_MIN = 30        # HARD clamp low
COOLDOWN_MAX_MIN = 120       # HARD clamp high
COOLDOWN_STRETCH_LO = 90     # stop-out / choppy range 90..120
COOLDOWN_TIGHTEN_HI = 45     # clean goal-hitter range 30..45

#: Shadow is the ONLY mode wired today. Live execution stays untouched until
#: Anthony approves a switch.
SHADOW_ONLY = True

REGIME_PUSH_NUDGE = {
    "TREND_UP": -0.20,       # easier fill in an uptrend
    "CHOP_RANGE": 0.15,      # a little more confirmation
    "HIGH_VOL": 0.35,        # whipsaw protection
    "RISK_OFF": 0.50,        # hardest confirmation
}
WIN_OUTCOMES = ("win", "goal", "trail", "take")
STOP_OUTCOMES = ("stop", "stopped")
MAX_RECENT = 10


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _safe_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _safe_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def shadow_default() -> bool:
    """Shadow is the default (and currently the only) mode."""
    return True


def coin_from_pair(pair: str | None) -> str:
    """'PNUT/USD' -> 'PNUT'; 'PNUTUSD' stays 'PNUTUSD' if no slash."""
    raw = str(pair or "").strip().upper()
    if not raw:
        return ""
    if "/" in raw:
        return raw.split("/")[0].strip().upper()
    return raw


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_stats(raw: dict | None, coin: str = "") -> dict:
    """One canonical stats shape from any caller (live matrix or replay)."""
    raw = raw if isinstance(raw, dict) else {}
    c = str(raw.get("coin") or coin or "").strip().upper()
    outcomes = [str(x).strip().lower()
                for x in (raw.get("outcomes") or raw.get("recent_outcomes") or [])
                if str(x).strip()][-MAX_RECENT:]
    wins = _safe_int(raw.get("wins"))
    stops = _safe_int(raw.get("stops"))
    wins_out = sum(1 for o in outcomes if o in WIN_OUTCOMES)
    stops_out = sum(1 for o in outcomes if o in STOP_OUTCOMES)
    wins = max(wins, wins_out)
    stops = max(stops, stops_out)
    pushed = _safe_int(raw.get("pushed"))
    unfilled = _safe_int(raw.get("unfilled"))
    trades = max(_safe_int(raw.get("trades")), len(outcomes), wins + stops)
    judged_raw = _safe_int(raw.get("judged_picks") or raw.get("judged"))
    judged = max(judged_raw, trades, pushed + unfilled)
    share = _safe_float(raw.get("unfilled_share"))
    if share is None and (pushed + unfilled) > 0:
        share = round(unfilled / (pushed + unfilled), 4)
    return {
        "coin": c,
        "judged": judged,
        "trades": trades,
        "wins": wins,
        "stops": stops,
        "outcomes": outcomes,
        "pushed": pushed,
        "unfilled": unfilled,
        "unfilled_share": share,
        "gap_s_median": _safe_float(raw.get("gap_s_median")),
        "late_entries": _safe_int(raw.get("late_entries")),
        "late_exits": _safe_int(raw.get("late_exits")),
        "regime": str(raw.get("regime") or "").upper() or None,
    }


def _rates(st: dict) -> tuple[float | None, float | None]:
    outcomes = st.get("outcomes") or []
    if outcomes:
        n = len(outcomes)
        win = sum(1 for o in outcomes if o in WIN_OUTCOMES) / n
        stop = sum(1 for o in outcomes if o in STOP_OUTCOMES) / n
        return win, stop
    trades = int(st.get("trades") or 0)
    if trades > 0:
        return (float(st.get("wins") or 0) / trades,
                float(st.get("stops") or 0) / trades)
    return None, None


def suggest_push_pct(stats: dict | None, regime: str | None = None) -> dict:
    """Per-coin push move percent, anchored at 0.05%, hard clamped 0.03-0.08."""
    st = normalize_stats(stats)
    judged = st["judged"]
    reg = str(regime or st.get("regime") or "UNKNOWN").upper()
    if judged < MIN_SAMPLES:
        return {
            "push_move_pct": PUSH_ANCHOR_PCT,
            "neutral": True, "score": 0.0, "clamped": False,
            "reason": (f"only {judged} judged picks/trades "
                       f"(needs {MIN_SAMPLES}) — anchor {PUSH_ANCHOR_PCT:.2f}%"),
        }
    share = st.get("unfilled_share")
    early = (_clamp((float(share) - 0.5) / 0.5, -1.0, 1.0)
             if share is not None else 0.0)
    trades = max(int(st.get("trades") or 0), 1)
    late_entry_rate = float(st.get("late_entries") or 0) / trades
    late_exit_rate = float(st.get("late_exits") or 0) / trades
    late_entry_caution = _clamp((late_entry_rate - 0.25) / 0.5, 0.0, 1.0)
    late_exit_caution = _clamp((late_exit_rate - 0.25) / 0.5, 0.0, 1.0)
    win_rate, stop_rate = _rates(st)
    win_edge = (_clamp((win_rate - 0.5) / 0.5, -1.0, 1.0)
                if win_rate is not None else 0.0)
    stop_pressure = (_clamp((stop_rate - 0.25) / 0.5, 0.0, 1.0)
                     if stop_rate is not None else 0.0)
    gap = st.get("gap_s_median")
    # popup_to_push gap: a slow coin (long median gap) eases slightly so it
    # still fills; a fast coin gets a small extra confirmation nudge.
    gap_nudge = (_clamp((float(gap) - 180.0) / 360.0, -1.0, 1.0)
                 if gap is not None else 0.0)
    reg_nudge = REGIME_PUSH_NUDGE.get(reg, 0.0)
    raw_score = (
        0.40 * early
        - 0.15 * late_entry_caution
        + 0.15 * late_exit_caution
        - 0.20 * win_edge
        + 0.15 * stop_pressure
        - 0.10 * gap_nudge
        + 0.25 * reg_nudge
    )
    score = _clamp(raw_score, -1.0, 1.0)
    raw = PUSH_ANCHOR_PCT + PUSH_NUDGE_PCT * score
    val = round(_clamp(raw, PUSH_MIN_PCT, PUSH_MAX_PCT), 4)
    clamped = bool(raw_score > 1.0 + 1e-12 or raw_score < -1.0 - 1e-12
                   or raw < PUSH_MIN_PCT - 1e-12
                   or raw > PUSH_MAX_PCT + 1e-12)
    share_txt = f"{float(share) * 100:.0f}%" if share is not None else "n/a"
    win_txt = f"{win_rate * 100:.0f}%" if win_rate is not None else "n/a"
    stop_txt = f"{stop_rate * 100:.0f}%" if stop_rate is not None else "n/a"
    gap_txt = f"{float(gap):.0f}s" if gap is not None else "n/a"
    reason = (f"{judged} judged samples; unfilled {share_txt}, gap median "
              f"{gap_txt}, late entry {late_entry_rate:.0%}, late exit "
              f"{late_exit_rate:.0%}, win {win_txt}, stop {stop_txt}, "
              f"regime {reg} -> push {val:.3f}%")
    return {
        "push_move_pct": val,
        "neutral": abs(val - PUSH_ANCHOR_PCT) < 1e-9,
        "score": round(score, 4), "clamped": clamped,
        "reason": reason,
    }


def suggest_cooldown_min(stats: dict | None) -> dict:
    """Per-coin cooldown, anchored at 60 min, hard clamped 30-120 min."""
    st = normalize_stats(stats)
    judged = st["judged"]
    if judged < MIN_SAMPLES:
        return {
            "cooldown_min": COOLDOWN_ANCHOR_MIN,
            "neutral": True, "clamped": False,
            "reason": (f"only {judged} judged picks/trades "
                       f"(needs {MIN_SAMPLES}) — anchor {COOLDOWN_ANCHOR_MIN} min"),
        }
    outcomes = st.get("outcomes") or []
    win_rate, stop_rate = _rates(st)
    last = outcomes[-1] if outcomes else None
    trailing_losses = 0
    for o in reversed(outcomes):
        if o in WIN_OUTCOMES:
            break
        trailing_losses += 1
    choppy = (last in STOP_OUTCOMES) or trailing_losses >= 2 or (
        stop_rate is not None and stop_rate >= 0.4)
    if choppy:
        bad = _clamp(
            0.5 * float(stop_rate or 0.0)
            + 0.5 * min(1.0, trailing_losses / 3.0)
            + (0.25 if last in STOP_OUTCOMES else 0.0),
            0.0, 1.0,
        )
        raw = COOLDOWN_STRETCH_LO + (COOLDOWN_MAX_MIN - COOLDOWN_STRETCH_LO) * bad
        val = int(round(_clamp(raw, COOLDOWN_MIN_MIN, COOLDOWN_MAX_MIN)))
        clamped = bool(raw < COOLDOWN_MIN_MIN - 1e-12
                       or raw > COOLDOWN_MAX_MIN + 1e-12)
        return {
            "cooldown_min": val, "neutral": False, "clamped": clamped,
            "reason": (f"stop-out/choppy: stop rate "
                       f"{float(stop_rate or 0.0) * 100:.0f}%, trailing losses "
                       f"{trailing_losses}, last {last or 'n/a'} -> cooldown "
                       f"{val} min"),
        }
    clean = (win_rate is not None and win_rate >= 0.6
             and float(stop_rate or 0.0) <= 0.2
             and last in WIN_OUTCOMES)
    if clean:
        clean_amt = (_clamp((win_rate - 0.5) / 0.5, 0.0, 1.0)
                     * _clamp((0.25 - float(stop_rate or 0.0)) / 0.25, 0.0, 1.0))
        raw = COOLDOWN_TIGHTEN_HI - (
            COOLDOWN_TIGHTEN_HI - COOLDOWN_MIN_MIN) * clean_amt
        val = int(round(_clamp(raw, COOLDOWN_MIN_MIN, COOLDOWN_MAX_MIN)))
        clamped = bool(raw < COOLDOWN_MIN_MIN - 1e-12
                       or raw > COOLDOWN_MAX_MIN + 1e-12)
        return {
            "cooldown_min": val, "neutral": False, "clamped": clamped,
            "reason": (f"clean goal hitter: win rate "
                       f"{win_rate * 100:.0f}%, stop rate "
                       f"{float(stop_rate or 0.0) * 100:.0f}%, last {last} -> "
                       f"cooldown {val} min"),
        }
    return {
        "cooldown_min": COOLDOWN_ANCHOR_MIN, "neutral": True, "clamped": False,
        "reason": f"neutral history -> anchor {COOLDOWN_ANCHOR_MIN} min",
    }


def suggest(pair: str | None, stats: dict | None = None, *,
            regime: str | None = None, shadow: bool | None = None,
            live_push_move_pct: float | None = None,
            live_cooldown_min: int | None = None) -> dict:
    """Full per-coin suggestion, shadow by default.

    While SHADOW_ONLY is True the result is always shadow: `applied` is False
    and `effective_*` stays the live value. Nothing here can move live orders.
    """
    coin = coin_from_pair(pair) or str((stats or {}).get("coin") or "").upper()
    st = normalize_stats(stats, coin)
    reg = str(regime or st.get("regime") or "UNKNOWN").upper()
    sh = True if SHADOW_ONLY else (
        shadow_default() if shadow is None else bool(shadow))
    p = suggest_push_pct(st, reg)
    c = suggest_cooldown_min(st)
    applied = not sh
    live_push = (PUSH_ANCHOR_PCT if live_push_move_pct is None
                 else float(live_push_move_pct))
    live_cd = (COOLDOWN_ANCHOR_MIN if live_cooldown_min is None
               else _safe_int(live_cooldown_min, COOLDOWN_ANCHOR_MIN))
    return {
        "coin": coin,
        "mode": "shadow" if sh else "live",
        "shadow": sh, "shadow_only": SHADOW_ONLY, "applied": applied,
        "push_move_pct": p["push_move_pct"],
        "cooldown_min": c["cooldown_min"],
        "shadow_push_move_pct": p["push_move_pct"],
        "shadow_cooldown_min": c["cooldown_min"],
        "effective_push_move_pct": live_push if sh else p["push_move_pct"],
        "effective_cooldown_min": live_cd if sh else c["cooldown_min"],
        "live_push_move_pct": round(live_push, 4),
        "live_cooldown_min": live_cd,
        "push_anchor_pct": PUSH_ANCHOR_PCT,
        "push_min_pct": PUSH_MIN_PCT, "push_max_pct": PUSH_MAX_PCT,
        "cooldown_anchor_min": COOLDOWN_ANCHOR_MIN,
        "cooldown_min_min": COOLDOWN_MIN_MIN,
        "cooldown_max_min": COOLDOWN_MAX_MIN,
        "min_samples": MIN_SAMPLES, "samples": st["judged"],
        "neutral": bool(p["neutral"] and c["neutral"]),
        "push_neutral": p["neutral"], "cooldown_neutral": c["neutral"],
        "push_clamped": bool(p.get("clamped")),
        "cooldown_clamped": bool(c.get("clamped")),
        "regime": reg,
        "push_score": p.get("score"),
        "push_reason": p["reason"], "cooldown_reason": c["reason"],
        "reason": p["reason"] + "; " + c["reason"],
    }


def state_path() -> Path:
    """scout_overwatch_percoin_state.json (env override for tests/runtime)."""
    p = os.environ.get("SCOUT_OVERWATCH_PERCOIN_STATE")
    if p:
        return Path(p)
    return Path(__file__).resolve().parent / "scout_overwatch_percoin_state.json"


def note(pair: str | None, suggestion: dict, path: Path | str | None = None) -> dict:
    """Record one coin's shadow suggestion atomically; returns the stored row."""
    sug = dict(suggestion or {})
    coin = str(sug.get("coin") or coin_from_pair(pair) or "").strip().upper()
    if not coin:
        return {}
    sug["coin"] = coin
    sug.setdefault("mode", "shadow")
    sug.setdefault("shadow", True)
    sug.setdefault("applied", False)
    p = Path(path) if path else state_path()
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            doc = {}
    except (OSError, ValueError):
        doc = {}
    by_coin = doc.get("by_coin")
    if not isinstance(by_coin, dict):
        by_coin = {}
    rec = dict(sug)
    rec["recorded_ts"] = _utc_now_iso()
    by_coin[coin] = rec
    doc.update({"mode": "shadow" if SHADOW_ONLY else rec.get("mode", "shadow"),
                "shadow_only": SHADOW_ONLY,
                "updated_ts": rec["recorded_ts"], "by_coin": by_coin})
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(p) + f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        os.replace(tmp, p)
    except OSError as exc:
        log.debug("overwatch percoin state write failed %s: %s", p, exc)
    return rec


def current_regime(regime_log: Path | str | None = None) -> str:
    """Current Overwatch market regime from the regime log (read-only, no wire)."""
    try:
        if regime_log is None:
            import market_regime as mr
            regime_log = getattr(mr, "REGIME_LOG", None)
        if not regime_log:
            return "UNKNOWN"
        p = Path(regime_log)
        if not p.exists():
            return "UNKNOWN"
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return "UNKNOWN"
        doc = json.loads(lines[-1])
        return str(doc.get("regime") or "UNKNOWN").upper()
    except Exception:
        return "UNKNOWN"


def _read_json(path: Path | str | None) -> dict:
    if not path:
        return {}
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def stats_for_coin(pair: str | None, *, tally: dict | None = None,
                   coin_history_table: dict | None = None,
                   closed_trades: list | None = None,
                   regime: str | None = None,
                   tally_path: Path | str | None = None,
                   history_path: Path | str | None = None,
                   timing_live_state_path: Path | str | None = None) -> dict:
    """Assemble one coin's own history from the existing per-coin matrix.

    Reads: popup_to_push stats + late-entry/late-exit marks from
    timing_tally.json, wins/stops/outcomes from coin_history.json's
    `overwatch` record and timing_live_state.json's closed trades. Missing or
    corrupt sources fail open to an empty history (anchor 0.05% / 60 min).
    """
    coin = coin_from_pair(pair)
    if not coin:
        return normalize_stats({}, "")
    if tally is None:
        tp = (tally_path if tally_path is not None else
              os.environ.get("SCOUT_PICK_TIMING_TALLY")
              or (Path(__file__).resolve().parent / "timing_audit" / "timing_tally.json"))
        tally = _read_json(tp)
    if coin_history_table is None:
        hp = (history_path if history_path is not None else
              os.environ.get("SCOUT_COIN_HISTORY")
              or (Path(__file__).resolve().parent / "coin_history.json"))
        coin_history_table = _read_json(hp)
    if closed_trades is None:
        lp = (timing_live_state_path if timing_live_state_path is not None else
              os.environ.get("SCOUT_TIMING_LIVE_STATE")
              or (Path(__file__).resolve().parent / "timing_live_state.json"))
        lt = _read_json(lp)
        closed_trades = lt.get("closed") if isinstance(lt.get("closed"), list) else []
    by_coin = (tally.get("by_coin") or {}).get(coin) or {}
    p2p = ((tally.get("popup_to_push_by_coin") or {}).get(coin)
           or by_coin.get("popup_to_push") or {})
    hist = ((((coin_history_table.get("coins") or {}).get(coin) or {})
             .get("overwatch")) or {})
    if not isinstance(hist, dict):
        hist = {}
    closed = [r for r in (closed_trades or [])
              if isinstance(r, dict)
              and coin_from_pair(r.get("pair") or r.get("coin") or "") == coin]
    closed_outcomes = []
    for r in closed:
        reason = str(r.get("reason") or "").lower()
        net_f = _safe_float(r.get("net_pct"))
        if net_f is None:
            net_f = 0.0
        if reason == "stop":
            closed_outcomes.append("stop")
        elif reason == "goal":
            closed_outcomes.append("goal")
        elif reason == "trail":
            closed_outcomes.append("trail")
        elif net_f > 0:
            closed_outcomes.append("win")
        else:
            closed_outcomes.append("loss")
    outcomes = list(hist.get("outcomes") or []) + closed_outcomes
    raw = {
        "coin": coin,
        "judged": max(_safe_int(hist.get("judged_picks") or hist.get("judged")),
                      _safe_int(hist.get("trades")),
                      _safe_int(by_coin.get("trades")),
                      len(closed)),
        "trades": max(_safe_int(hist.get("trades")),
                      _safe_int(by_coin.get("trades")), len(closed)),
        "wins": max(_safe_int(hist.get("wins")),
                    sum(1 for o in closed_outcomes if o in WIN_OUTCOMES)),
        "stops": max(_safe_int(hist.get("stops")),
                     sum(1 for o in closed_outcomes if o in STOP_OUTCOMES)),
        "outcomes": outcomes[-MAX_RECENT:],
        "pushed": p2p.get("pushed") or 0,
        "unfilled": p2p.get("unfilled") or 0,
        "unfilled_share": p2p.get("unfilled_share"),
        "gap_s_median": p2p.get("gap_s_median"),
        "late_entries": ((by_coin.get("late_entries") or {}).get("count") or 0),
        "late_exits": ((by_coin.get("late_exits") or {}).get("count") or 0),
        "regime": regime,
    }
    return normalize_stats(raw, coin)
