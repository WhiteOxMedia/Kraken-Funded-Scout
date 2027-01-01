"""Six live contest rules for the Scout scanner and racer paths (2026-12-29).

Each rule has its own switch in console_state.json (all ON by default) and on
the console:

  1. cushion_sizing    risk 20% of (equity - contest floor) per trade;
                       stop distance x size = 20% of the cushion; never above
                       the current slot size or existing caps.
  2. coast_to_finish   when one goal hit reaches the target, size only enough
                       to reach the target, never more.
  3. breakeven_stop    after a trade trades +2.5% above entry, move its stop
                       to entry + 0.34% (the round-trip cost).  Stops stay
                       instant.
  4. streak_breaker    after 2 stop exits in a row, pause real entries and
                       paper-track the next picks; resume real entries when a
                       paper pick hits its goal.
  5. coin_market       skip coins with poor results after 5+ judged picks in
                       the coin matrix; skip new entries while BTC's 1h trend
                       is down (EMA20 < EMA50 on hourly closes).
  6. one_open          up to the tier's saved slot count open at once across
                       scanner + racer (10k 1, 25k 2, 100k 8; 1k switch).

Every decision is appended to contest_rules6_journal.jsonl with the rule, the
path and trade/pick, the numbers used, and what it decided, so Hindsight can
grade it.  The module never sends phone pushes and never places orders.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("contest_rules6")

ROOT = Path(__file__).resolve().parent

# rule number -> (console_state key, short name)
RULE_SWITCHES = {
    1: ("rule1_cushion_on", "cushion_sizing"),
    2: ("rule2_coast_on", "coast_to_finish"),
    3: ("rule3_breakeven_on", "breakeven_stop"),
    4: ("rule4_streak_on", "streak_breaker"),
    5: ("rule5_filter_on", "coin_market_filter"),
    6: ("rule6_one_open_on", "one_open_across_paths"),
}

CUSHION_RISK_FRAC = 0.40
BREAKEVEN_TRIGGER_FRAC = 0.025
ROUND_TRIP_COST_FRAC = 0.0034
STREAK_STOPS = 2
MIN_JUDGED_PICKS = 5
BTC_EMA_FAST = 20
BTC_EMA_SLOW = 50

_LOCK = threading.RLock()
_STATE_LOCK_TIMEOUT_S = 8.0
_STATE_LOCK_STALE_S = 30.0
_BTC_CACHE = {"ts": 0.0, "key": None, "res": None}


# ── paths (env overrides keep tests isolated from live files) ────────────
def _path(env: str, default: str) -> Path:
    # Read-only live inputs keep their live path unless an env pins them:
    # the ohclv cache and the live console switch file (tests rely on the
    # live switch defaults; rules6 never writes console_state.json).
    if default in ("ohlcv_cache.db", "console_state.json"):
        return Path(os.environ.get(env) or (ROOT / default))
    from live_state_guard import resolve_path
    return resolve_path(env, default)


def console_state_path() -> Path:
    return _path("SCOUT_CONSOLE_STATE", "console_state.json")


def journal_path() -> Path:
    return _path("SCOUT_RULES6_JOURNAL", "contest_rules6_journal.jsonl")


def state_path() -> Path:
    return _path("SCOUT_RULES6_STATE", "contest_rules6_state.json")


def watch_path() -> Path:
    return _path("SCOUT_CONTEST_WATCH_FILE", "contest_watch.json")


def racer_state_path() -> Path:
    return _path("SCOUT_RACER_STATE_FILE", "racer_live_state.json")


def db_path() -> Path:
    return _path("SCOUT_DB_PATH", "ohlcv_cache.db")


def _now_iso(now: float | None = None) -> str:
    return datetime.fromtimestamp(
        time.time() if now is None else float(now), timezone.utc
    ).isoformat()


# ── switches ─────────────────────────────────────────────────────────────
def switches() -> dict[int, bool]:
    """All six switches; missing key means ON (the required default)."""
    doc: dict = {}
    try:
        raw = console_state_path().read_text(encoding="utf-8")
        doc = json.loads(raw) if raw.strip() else {}
        if not isinstance(doc, dict):
            doc = {}
    except Exception:
        doc = {}
    out: dict[int, bool] = {}
    for no, (key, _name) in RULE_SWITCHES.items():
        val = doc.get(key, True)
        out[no] = bool(val) if not isinstance(val, str) else val.strip().lower() not in (
            "0", "false", "off", "no", ""
        )
    return out


def switch_on(no: int) -> bool:
    return bool(switches().get(int(no), True))


def switch_status() -> list[dict]:
    """Console/test friendly list of the six switches."""
    sw = switches()
    return [
        {"rule": no, "key": key, "name": name, "on": bool(sw.get(no, True))}
        for no, (key, name) in RULE_SWITCHES.items()
    ]


# ── decision journal ─────────────────────────────────────────────────────
def log_decision(rule: int, action: str, *, path: str | None = None,
                 pair: str | None = None, trade_id: str | None = None,
                 inputs: dict | None = None, decision: str | None = None,
                 now: float | None = None, **extra) -> dict:
    """Append one rule decision row for Hindsight. Never raises."""
    key, name = RULE_SWITCHES.get(int(rule), (f"rule{rule}", "rule"))
    row = {
        "ts": time.time() if now is None else float(now),
        "at": _now_iso(now),
        "rule": int(rule),
        "rule_key": key,
        "rule_name": name,
        "action": str(action),
        "path": path,
        "pair": pair,
        "trade_id": trade_id,
        "inputs": dict(inputs or {}),
        "decision": decision,
        "source": "contest_rules6",
    }
    if extra:
        row.update(extra)
    try:
        p = journal_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(row, separators=(",", ":"), default=str)
        with _LOCK:
            for attempt in range(4):
                try:
                    with open(p, "a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
                    break
                except OSError:
                    if attempt == 3:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        logger.info("RULES6 R%d %s %s %s -> %s", rule, name, path or "",
                    pair or trade_id or "", decision or action)
    except Exception as exc:
        logger.debug("contest rules6 journal write failed: %s", exc)
    return row


# ── shared state (rule 4 streak/pause/paper picks) ───────────────────────
def _empty_state() -> dict:
    return {
        "version": 1,
        "stop_streak": 0,
        "paused": False,
        "paused_at": None,
        "pause_reason": None,
        "last_stop": None,
        "paper_picks": [],
        "events": [],
    }


def _read_state() -> dict:
    try:
        raw = state_path().read_text(encoding="utf-8")
        doc = json.loads(raw) if raw.strip() else {}
        if isinstance(doc, dict):
            base = _empty_state()
            base.update(doc)
            return base
    except Exception:
        pass
    return _empty_state()


def _write_state(doc: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, p)


@contextmanager
def _state_lock():
    lock = Path(str(state_path()) + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    got = False
    start = time.time()
    while time.time() - start < _STATE_LOCK_TIMEOUT_S:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.close(fd)
            got = True
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > _STATE_LOCK_STALE_S:
                    lock.unlink()
                    continue
            except OSError:
                pass
            time.sleep(0.02)
    try:
        yield got
    finally:
        if got:
            try:
                lock.unlink()
            except OSError:
                pass


# ── rule 1: cushion-based sizing ─────────────────────────────────────────
def cushion_size(equity: float, floor: float, stop_frac: float,
                 size: float) -> dict:
    """Return size capped so stop_frac * size <= 20% of (equity - floor)."""
    eq = float(equity or 0.0)
    fl = float(floor or 0.0)
    st = float(stop_frac or 0.0)
    sz = max(0.0, float(size or 0.0))
    cushion = max(0.0, eq - fl)
    risk_budget = CUSHION_RISK_FRAC * cushion
    if st <= 0.0:
        return {"size": sz, "action": "keep_invalid_stop", "equity": eq,
                "floor": fl, "cushion": cushion, "risk_budget": risk_budget,
                "stop_frac": st, "size_before": sz, "size_after": sz,
                "risk_frac": CUSHION_RISK_FRAC, "max_by_cushion": None}
    max_by_cushion = risk_budget / st
    new_size = min(sz, max_by_cushion)
    action = "cut" if new_size < sz - 1e-9 else "keep"
    if new_size <= 0.0:
        action = "blocked_no_cushion"
    return {
        "size": max(0.0, new_size), "action": action, "equity": eq,
        "floor": fl, "cushion": cushion, "risk_budget": risk_budget,
        "risk_frac": CUSHION_RISK_FRAC, "stop_frac": st,
        "max_by_cushion": max_by_cushion, "size_before": sz,
        "size_after": max(0.0, new_size),
    }


# ── rule 2: coast near the finish ────────────────────────────────────────
def coast_size(equity: float, target: float, goal_frac: float,
               size: float) -> dict:
    """When one goal hit reaches target, size only to reach target."""
    eq = float(equity or 0.0)
    tg = float(target or 0.0)
    gf = float(goal_frac or 0.0)
    sz = max(0.0, float(size or 0.0))
    one_goal_eq = eq * (1.0 + gf) if gf > 0 else eq
    close_enough = bool(eq > 0 and tg > 0 and gf > 0 and one_goal_eq >= tg - 1e-12)
    needed = max(0.0, tg - eq)
    max_to_target = (needed / gf) if (close_enough and gf > 0) else None
    if not close_enough:
        return {"size": sz, "action": "keep", "equity": eq, "target": tg,
                "goal_frac": gf, "one_goal_equity": one_goal_eq,
                "close_enough": False, "needed_usd": needed,
                "max_size_to_target": None, "size_before": sz,
                "size_after": sz}
    new_size = min(sz, max(0.0, needed / gf))
    action = "coast" if new_size < sz - 1e-9 else "keep"
    if new_size <= 0.0:
        action = "blocked_target_reached"
    return {
        "size": max(0.0, new_size), "action": action, "equity": eq,
        "target": tg, "goal_frac": gf, "one_goal_equity": one_goal_eq,
        "close_enough": True, "needed_usd": needed,
        "max_size_to_target": max(0.0, needed / gf), "size_before": sz,
        "size_after": max(0.0, new_size),
    }


def apply_entry_sizing(*, path: str, pair: str, trade_id: str | None,
                       equity: float, floor: float, target: float,
                       goal_pct: float, stop_pct: float, size: float,
                       now: float | None = None) -> dict:
    """Apply rules 1 and 2 in order.  goal_pct/stop_pct are percent points."""
    sw = switches()
    goal_frac = float(goal_pct or 0.0) / 100.0
    stop_frac = float(stop_pct or 0.0) / 100.0
    cur = max(0.0, float(size or 0.0))
    out: dict = {"size": cur, "rule1": None, "rule2": None, "blocked": False}
    if sw.get(1):
        d1 = cushion_size(equity, floor, stop_frac, cur)
        cur = float(d1["size"])
        out["rule1"] = d1
        log_decision(1, "size", path=path, pair=pair, trade_id=trade_id,
                     inputs={k: d1[k] for k in (
                         "equity", "floor", "cushion", "risk_frac",
                         "risk_budget", "stop_frac", "size_before",
                         "max_by_cushion")},
                     decision=d1["action"], size_after=d1["size_after"],
                     now=now)
        if cur <= 0.0:
            out["blocked"] = True
    if sw.get(2):
        d2 = coast_size(equity, target, goal_frac, cur)
        cur = float(d2["size"])
        out["rule2"] = d2
        log_decision(2, "size", path=path, pair=pair, trade_id=trade_id,
                     inputs={k: d2[k] for k in (
                         "equity", "target", "goal_frac", "one_goal_equity",
                         "close_enough", "needed_usd", "max_size_to_target",
                         "size_before")},
                     decision=d2["action"], size_after=d2["size_after"],
                     now=now)
        if cur <= 0.0:
            out["blocked"] = True
    out["size"] = max(0.0, cur)
    return out


# ── rule 3: break-even stop ──────────────────────────────────────────────
def breakeven_stop_update(entry_px: float, high_px: float,
                          current_stop_px: float | None = None,
                          *, path: str | None = None, pair: str | None = None,
                          trade_id: str | None = None,
                          log: bool = True,
                          now: float | None = None) -> dict:
    """Move stop to entry + 0.34% once high is +2.5% above entry.

    Monotonic: never lowers an existing stop.  Returns moved/stop_px.
    """
    entry = float(entry_px or 0.0)
    high = float(high_px or 0.0)
    cur = None if current_stop_px is None else float(current_stop_px)
    if entry <= 0.0 or high <= 0.0:
        return {"moved": False, "stop_px": cur, "trigger_px": None,
                "new_stop_px": None, "action": "no_data"}
    trigger_px = entry * (1.0 + BREAKEVEN_TRIGGER_FRAC)
    if high < trigger_px - 1e-12:
        return {"moved": False, "stop_px": cur, "trigger_px": trigger_px,
                "new_stop_px": None, "action": "not_triggered"}
    new_stop = entry * (1.0 + ROUND_TRIP_COST_FRAC)
    moved = cur is None or new_stop > cur + 1e-12
    if moved:
        if log:
            log_decision(
                3, "move_stop", path=path, pair=pair, trade_id=trade_id,
                inputs={"entry_px": entry, "high_px": high,
                        "trigger_pct": BREAKEVEN_TRIGGER_FRAC * 100.0,
                        "trigger_px": trigger_px,
                        "round_trip_cost_pct": ROUND_TRIP_COST_FRAC * 100.0,
                        "old_stop_px": cur, "new_stop_px": new_stop},
                decision="stop_moved_to_breakeven", now=now)
        return {"moved": True, "stop_px": new_stop, "trigger_px": trigger_px,
                "new_stop_px": new_stop, "action": "stop_moved"}
    return {"moved": False, "stop_px": cur, "trigger_px": trigger_px,
            "new_stop_px": new_stop, "action": "already_at_or_above"}


def scanner_breakeven_update(w: dict, *, pair: str, entry: float,
                             high: float, trade_id: str | None = None,
                             now: float | None = None) -> dict:
    """Scanner watch-row wrapper for rule 3.  Sets w['be_stop_px']."""
    if not switch_on(3):
        return {"moved": False, "stop_px": w.get("be_stop_px")}
    cur = w.get("be_stop_px")
    if cur is None:
        try:
            sp = float(w.get("stop_pct") or 0.0)
        except (TypeError, ValueError):
            sp = 0.0
        if sp > 0 and entry > 0:
            cur = float(entry) * (1.0 - sp / 100.0)
    res = breakeven_stop_update(
        entry, high, cur, path="scanner", pair=pair,
        trade_id=trade_id or w.get("trade_id"), now=now)
    if res.get("moved"):
        w["be_stop_px"] = float(res["stop_px"])
        w["be_stop_ts"] = _now_iso(now)
        w["be_stop_high"] = float(high)
    return res


# ── rule 4: losing-streak breaker ────────────────────────────────────────
def is_stop_exit(closed_by: str | None = None, reason: str | None = None) -> bool:
    cb = str(closed_by or "").lower()
    r = str(reason or "").lower()
    if "stop" in cb:
        return True
    for phrase in ("stopped out", "stop hit", "the stop was hit",
                   "break-even stop", "the push's own"):
        if phrase in r:
            return True
    return False


def record_exit(*, path: str, pair: str, closed_by: str | None = None,
                reason: str | None = None, trade_id: str | None = None,
                pnl_net: float | None = None, exit_px: float | None = None,
                is_stop: bool | None = None, now: float | None = None) -> dict:
    """Record one real exit for the consecutive-stop breaker."""
    sw = switch_on(4)
    stop = is_stop_exit(closed_by, reason) if is_stop is None else bool(is_stop)
    with _LOCK:
        with _state_lock() as held:
            st = _read_state()
            before_streak = int(st.get("stop_streak") or 0)
            was_paused = bool(st.get("paused"))
            if sw:
                if stop:
                    if not was_paused:
                        st["stop_streak"] = before_streak + 1
                    st["last_stop"] = {
                        "path": path, "pair": pair, "trade_id": trade_id,
                        "at": _now_iso(now), "pnl_net": pnl_net,
                        "exit_px": exit_px,
                    }
                    if (not was_paused
                            and int(st.get("stop_streak") or 0) >= STREAK_STOPS):
                        st["paused"] = True
                        st["paused_at"] = _now_iso(now)
                        st["pause_reason"] = (
                            f"{st['stop_streak']} stop exits in a row "
                            f"(last {path} {pair})"
                        )
                        log_decision(
                            4, "pause_entries", path=path, pair=pair,
                            trade_id=trade_id,
                            inputs={"stop_streak_before": before_streak,
                                    "stop_streak_after": st["stop_streak"],
                                    "last_stop": st["last_stop"]},
                            decision="pause_real_entries_paper_track_next_picks",
                            now=now)
                    else:
                        log_decision(
                            4, "stop_counted", path=path, pair=pair,
                            trade_id=trade_id,
                            inputs={"stop_streak_before": before_streak,
                                    "stop_streak_after": st.get("stop_streak"),
                                    "paused": was_paused},
                            decision="paused" if was_paused else "count_stop",
                            now=now)
                else:
                    if before_streak > 0 and not was_paused:
                        st["stop_streak"] = 0
                        log_decision(
                            4, "streak_reset", path=path, pair=pair,
                            trade_id=trade_id,
                            inputs={"stop_streak_before": before_streak,
                                    "closed_by": closed_by, "reason": reason},
                            decision="reset_streak_on_non_stop_exit", now=now)
            if held:
                _write_state(st)
            return {
                "enabled": sw, "is_stop": stop,
                "stop_streak": int(st.get("stop_streak") or 0),
                "paused": bool(st.get("paused")), "held": held,
            }


# ── rule 5: coin matrix + BTC 1h trend filter ────────────────────────────
def _coin_of(pair: str | None) -> str:
    raw = str(pair or "").strip().upper()
    if "/" in raw:
        c = raw.split("/")[0]
    elif raw.endswith("USD") and len(raw) > 3:
        c = raw[:-3]
    else:
        c = raw
    return "DOGE" if c == "XDG" else c


def is_coin_poor(stats: dict | None) -> dict:
    """Poor after 5+ judged picks: fewer than half of judged outcomes are wins."""
    st = stats if isinstance(stats, dict) else {}
    outcomes = [str(x).strip().lower() for x in (st.get("outcomes") or []) if str(x).strip()]
    wins_list = ("win", "goal", "trail", "take")
    wins_out = sum(1 for o in outcomes if o in wins_list)
    losses_out = sum(1 for o in outcomes if o not in wins_list)
    try:
        wins = max(int(st.get("wins") or 0), wins_out)
        stops = max(int(st.get("stops") or 0),
                    sum(1 for o in outcomes if o in ("stop", "stopped", "loss")))
        judged = int(st.get("judged") or st.get("judged_picks") or 0)
    except (TypeError, ValueError):
        wins, stops, judged = 0, 0, 0
    judged = max(judged, len(outcomes), wins + stops,
                 int(st.get("trades") or 0))
    if outcomes:
        losses = max(losses_out, stops)
    else:
        losses = max(stops, max(0, judged - wins))
    poor = bool(judged >= MIN_JUDGED_PICKS and losses > wins)
    return {"coin": st.get("coin") or "", "judged": judged, "wins": wins,
            "stops": stops, "losses": losses, "min_judged": MIN_JUDGED_PICKS,
            "poor": poor,
            "reason": (f"judged {judged} < {MIN_JUDGED_PICKS}" if judged < MIN_JUDGED_PICKS
                       else f"wins {wins} vs losses {losses}")}


def coin_matrix_stats(pair: str) -> dict:
    """Read the live coin matrix (coin_history overwatch + closed trades)."""
    try:
        import overwatch_percoin as _op
        _pair = str(pair or "").strip().upper()
        if "/" not in _pair and _pair.endswith("USD") and len(_pair) > 3:
            _pair = _pair[:-3] + "/USD"
        if _pair.startswith("XDG/"):
            _pair = "DOGE/" + _pair.split("/", 1)[1]
        st = _op.stats_for_coin(_pair)
        if isinstance(st, dict):
            return st
    except Exception as exc:
        logger.debug("coin matrix stats unavailable for %s: %s", pair, exc)
    return {"coin": _coin_of(pair), "judged": 0, "wins": 0, "stops": 0,
            "outcomes": []}


def _ema_last(values: list[float], span: int) -> float | None:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    alpha = 2.0 / (float(span) + 1.0)
    out = vals[0]
    for v in vals[1:]:
        out = alpha * v + (1.0 - alpha) * out
    return out


def btc_trend_from_hourly(closes: list[float]) -> dict:
    """BTC 1h trend: down when EMA20 < EMA50 on hourly closes."""
    vals = [float(v) for v in (closes or []) if v is not None and float(v) > 0]
    if len(vals) < BTC_EMA_SLOW:
        return {"available": False, "down": False, "bars": len(vals),
                "ema20": None, "ema50": None,
                "reason": f"only {len(vals)} hourly bars (need {BTC_EMA_SLOW})"}
    e20 = _ema_last(vals[-200:], BTC_EMA_FAST)
    e50 = _ema_last(vals[-200:], BTC_EMA_SLOW)
    down = bool(e20 is not None and e50 is not None and e20 < e50)
    return {"available": True, "down": down, "bars": len(vals),
            "ema20": e20, "ema50": e50,
            "reason": f"EMA20 {e20:.4f} {'<' if down else '>='} EMA50 {e50:.4f}"}


def _read_btc_hourly_closes(now: float | None = None) -> list[float]:
    """Hourly BTC closes from the local 1m cache (causal, cached 60s)."""
    key = str(db_path())
    ts_now = time.time() if now is None else float(now)
    if (_BTC_CACHE.get("key") == key
            and ts_now - float(_BTC_CACHE.get("ts") or 0.0) < 60.0
            and _BTC_CACHE.get("res") is not None):
        return list(_BTC_CACHE["res"])
    closes: list[float] = []
    p = db_path()
    if p.exists():
        con = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        try:
            rows = con.execute(
                "SELECT ts, close FROM ohlcv1m WHERE pair IN ('BTCUSD','BTC/USD') "
                "AND close>0 AND ts<=? ORDER BY ts DESC LIMIT 24000",
                (int(ts_now),),
            ).fetchall()
        finally:
            con.close()
        by_hour: dict[int, float] = {}
        for ts, cl in rows:
            by_hour[int(ts) // 3600] = float(cl)
        closes = [by_hour[h] for h in sorted(by_hour)]
    _BTC_CACHE.update(ts=ts_now, key=key, res=closes)
    return closes


def btc_1h_trend_down(now: float | None = None) -> dict:
    try:
        closes = _read_btc_hourly_closes(now)
    except Exception as exc:
        return {"available": False, "down": False, "ema20": None,
                "ema50": None, "reason": f"read failed: {exc}"}
    return btc_trend_from_hourly(closes)


# ── rule 6: one open trade across scanner + racer ────────────────────────
def _norm_pair_key(pair: str | None) -> str:
    raw = str(pair or "").strip().upper().replace("/", "")
    if raw.startswith("DOGE"):
        raw = "XDG" + raw[4:]
    return raw


def open_trades(ignore_watch_pair: str | None = None) -> list[dict]:
    """All open trades from racer state and scanner watch, deduped.

    ignore_watch_pair skips the scanner watch row for one pair (used when a
    pending BUY pick is confirming its own push and must not count itself).
    """
    out: dict[str, dict] = {}
    _ign = _norm_pair_key(ignore_watch_pair) if ignore_watch_pair else ""
    try:
        raw = racer_state_path().read_text(encoding="utf-8")
        doc = json.loads(raw) if raw.strip() else {}
        for pos in (doc.get("open") or []) if isinstance(doc, dict) else []:
            if not isinstance(pos, dict):
                continue
            tid = str(pos.get("trade_id") or f"racer|{pos.get('pair')}|{pos.get('entry_ts')}")
            out[tid] = {"source": "racer_live_state", "trade_id": tid,
                        "pair": pos.get("pair"), "key": tid}
    except Exception:
        pass
    try:
        raw = watch_path().read_text(encoding="utf-8")
        doc = json.loads(raw) if raw.strip() else {}
        if isinstance(doc, dict):
            for pair, row in doc.items():
                if not isinstance(row, dict):
                    continue
                if row.get("pick_pending"):
                    continue
                if _ign and _norm_pair_key(pair) == _ign:
                    continue
                if not (row.get("entry") and row.get("size")):
                    continue
                tid = str(row.get("racer_trade_id") or row.get("trade_id")
                          or row.get("ledger_trade_id") or pair)
                if tid in out:
                    out[tid]["also_watch"] = pair
                    continue
                out[tid] = {"source": "scanner_watch", "trade_id": tid,
                            "pair": pair, "key": tid,
                            "watch_source": row.get("source")}
    except Exception:
        pass
    return list(out.values())


def open_trade_count(ignore_watch_pair: str | None = None) -> int:
    return len(open_trades(ignore_watch_pair=ignore_watch_pair))


def current_open_limit() -> int:
    """Open-trade limit for the current contest tier (its saved slot count).

    Saved shapes: $10k one slot; $25k two slots; $100k eight slots; $1k
    switches one/two by balance.  Rule 6 counts across scanner and racer.
    """
    key = None
    bal = None
    try:
        import tier_settings as _ts
        try:
            import contest_account as _ca
            _acct = _ca.load_state() or {}
            key = _ts.tier_key(_acct.get("tier"))
            _b = _acct.get("current_balance") or _acct.get("contest_size")
            bal = float(_b) if _b is not None else None
        except Exception:
            try:
                raw = console_state_path().read_text(encoding="utf-8")
                key = _ts.tier_key((json.loads(raw) or {}).get("tier"))
            except Exception:
                key = None
        if key is not None:
            return max(1, int(_ts.slot_shape_for_tier(
                key, balance=bal).get("slots") or 1))
    except Exception:
        pass
    return 1


# ── entry gate (rules 5, 4, 6) ───────────────────────────────────────────
def entry_gate(*, path: str, pair: str, price: float, goal_pct: float,
               stop_pct: float, hold_min: float = 240.0,
               trade_id: str | None = None, now: float | None = None,
               ignore_watch_pair: str | None = None,
               max_open: int | None = None) -> dict:
    """Gate a new real entry.  Returns allowed/reason/paper_tracked."""
    sw = switches()
    out: dict = {"allowed": True, "reason": None, "rule": None,
                 "paper_tracked": False}

    if sw.get(5):
        st = coin_matrix_stats(pair)
        verdict = is_coin_poor(st)
        log_decision(5, "coin_filter", path=path, pair=pair, trade_id=trade_id,
                     inputs={k: verdict[k] for k in
                             ("coin", "judged", "wins", "stops", "losses",
                              "min_judged")},
                     decision=("skip_poor_coin" if verdict["poor"] else "allow"),
                     now=now)
        if verdict["poor"]:
            out.update(allowed=False, rule=5,
                       reason=f"coin matrix poor: {verdict['reason']}")
            return out
        btc = btc_1h_trend_down(now)
        log_decision(5, "btc_trend_filter", path=path, pair=pair,
                     trade_id=trade_id,
                     inputs={"available": btc.get("available"),
                             "ema20": btc.get("ema20"),
                             "ema50": btc.get("ema50"),
                             "bars": btc.get("bars")},
                     decision=("skip_btc_1h_down" if btc.get("down") else "allow"),
                     now=now)
        if btc.get("down"):
            out.update(allowed=False, rule=5,
                       reason=f"BTC 1h trend down: {btc.get('reason')}")
            return out

    if sw.get(4):
        paused = False
        with _LOCK:
            with _state_lock() as held:
                st = _read_state()
                paused = bool(st.get("paused"))
                if paused:
                    pid = f"PAPER:{_coin_of(pair)}-{int((now or time.time()) * 1000)}"
                    pick = {
                        "id": pid, "path": path, "pair": pair,
                        "picked_at": _now_iso(now), "picked_ts": time.time() if now is None else float(now),
                        "entry_px": float(price or 0.0),
                        "goal_pct": float(goal_pct or 0.0),
                        "stop_pct": float(stop_pct or 0.0),
                        "hold_min": float(hold_min or 0.0),
                        "status": "open", "trade_id": trade_id,
                    }
                    picks = list(st.get("paper_picks") or [])
                    picks.append(pick)
                    st["paper_picks"] = picks[-100:]
                    log_decision(
                        4, "paper_track_pick", path=path, pair=pair,
                        trade_id=pid,
                        inputs={"paused": True, "picked_entry_px": pick["entry_px"],
                                "goal_pct": pick["goal_pct"],
                                "stop_pct": pick["stop_pct"],
                                "hold_min": pick["hold_min"],
                                "stop_streak": st.get("stop_streak")},
                        decision="block_real_entry_and_paper_track_pick", now=now)
                    if held:
                        _write_state(st)
        if paused:
            out.update(allowed=False, rule=4, paper_tracked=True,
                       reason="losing-streak breaker paused; pick paper-tracked")
            return out

    if sw.get(6):
        limit = max(1, int(max_open if max_open is not None
                           else current_open_limit()))
        opens = open_trades(ignore_watch_pair=ignore_watch_pair)
        cnt = len(opens)
        log_decision(6, "one_open_check", path=path, pair=pair,
                     trade_id=trade_id,
                     inputs={"open_count": cnt, "open_limit": limit,
                             "open": opens[:5]},
                     decision=("skip_one_open" if cnt >= limit else "allow"),
                     now=now)
        if cnt >= limit:
            reason = (f"rule 6: {cnt} open trade(s) across scanner+racer"
                      if limit <= 1 else
                      f"rule 6: {cnt} open trade(s) at limit {limit} "
                      f"across scanner+racer")
            out.update(allowed=False, rule=6, reason=reason)
            return out
    return out


# ── paper-pick tracking and resume (rule 4) ──────────────────────────────
def _pair_keys(pair: str | None) -> list[str]:
    raw = str(pair or "").strip().upper()
    keys = [raw]
    if "/" in raw:
        base = raw.split("/")[0]
        keys.extend([base + "USD", base + "/USD"])
    elif raw.endswith("USD"):
        keys.extend([raw[:-3] + "/USD"])
    return keys


def tick_paper_picks(prices: dict, *, now: float | None = None) -> dict:
    """Resolve open paper picks from price dict {pair: {high, low, last}}."""
    if not switch_on(4):
        return {"enabled": False}
    if not isinstance(prices, dict):
        prices = {}
    ts_now = time.time() if now is None else float(now)
    resolved: list[dict] = []
    with _LOCK:
        with _state_lock() as held:
            st = _read_state()
            picks = list(st.get("paper_picks") or [])
            open_n = 0
            for pick in picks:
                if not isinstance(pick, dict) or pick.get("status") != "open":
                    continue
                open_n += 1
                pair = str(pick.get("pair") or "")
                quote = None
                for k in _pair_keys(pair):
                    if k in prices and isinstance(prices[k], dict):
                        quote = prices[k]
                        break
                if quote is None:
                    continue
                entry = float(pick.get("entry_px") or 0.0)
                if entry <= 0:
                    continue
                goal_frac = float(pick.get("goal_pct") or 0.0) / 100.0
                stop_frac = float(pick.get("stop_pct") or 0.0) / 100.0
                hold = float(pick.get("hold_min") or 0.0)
                hi = quote.get("high")
                lo = quote.get("low")
                last = quote.get("last")
                if hi is None:
                    hi = last
                if lo is None:
                    lo = last
                goal_px = entry * (1.0 + goal_frac) if goal_frac > 0 else None
                stop_px = entry * (1.0 - stop_frac) if stop_frac > 0 else None
                age_min = (ts_now - float(pick.get("picked_ts") or ts_now)) / 60.0
                status = None
                if stop_px is not None and lo is not None and float(lo) <= stop_px:
                    status = "paper_stop"
                elif goal_px is not None and hi is not None and float(hi) >= goal_px:
                    status = "paper_goal"
                elif hold > 0 and age_min >= hold:
                    status = "paper_expired"
                if status is None:
                    continue
                pick["status"] = status
                pick["resolved_at"] = _now_iso(ts_now)
                pick["resolved_px"] = {"high": hi, "low": lo, "last": last}
                resolved.append(pick)
                if status == "paper_goal":
                    was = bool(st.get("paused"))
                    st["paused"] = False
                    st["stop_streak"] = 0
                    st["resumed_at"] = _now_iso(ts_now)
                    log_decision(
                        4, "paper_pick_resolved", path=pick.get("path"),
                        pair=pair, trade_id=pick.get("id"),
                        inputs={"entry_px": entry,
                                "goal_px": goal_px, "stop_px": stop_px,
                                "high": hi, "low": lo, "last": last,
                                "age_min": round(age_min, 3),
                                "was_paused": was},
                        decision="resume_real_entries_paper_hit_goal", now=ts_now)
                else:
                    log_decision(
                        4, "paper_pick_resolved", path=pick.get("path"),
                        pair=pair, trade_id=pick.get("id"),
                        inputs={"entry_px": entry,
                                "goal_px": goal_px, "stop_px": stop_px,
                                "high": hi, "low": lo, "last": last,
                                "age_min": round(age_min, 3)},
                        decision=f"stay_paused_{status}", now=ts_now)
            if resolved and held:
                _write_state(st)
            return {"enabled": True, "open_before": open_n,
                    "resolved": resolved, "paused": bool(st.get("paused")),
                    "stop_streak": int(st.get("stop_streak") or 0)}
    return {"enabled": True, "open_before": 0, "resolved": [],
            "paused": False, "stop_streak": 0}


def tick_paper_picks_live(exchange=None, *, now: float | None = None) -> dict:
    """Fetch ticker prices for open paper picks and tick them (scanner path)."""
    if not switch_on(4):
        return {"enabled": False}
    st = _read_state()
    picks = [p for p in (st.get("paper_picks") or [])
             if isinstance(p, dict) and p.get("status") == "open"]
    if not picks or exchange is None:
        return {"enabled": True, "open_before": len(picks), "resolved": []}
    prices: dict = {}
    for p in picks:
        pair = str(p.get("pair") or "")
        for k in _pair_keys(pair):
            if "/" not in k and k.endswith("USD"):
                k = k[:-3] + "/USD"
            try:
                tkr = exchange.fetch_ticker(k) or {}
                last = float(tkr.get("last") or 0.0)
                if last > 0:
                    for al in _pair_keys(pair):
                        prices[al] = {"high": last, "low": last, "last": last}
                    break
            except Exception:
                continue
    if not prices:
        return {"enabled": True, "open_before": len(picks), "resolved": []}
    return tick_paper_picks(prices, now=now)


def tick_paper_picks_from_db(*, now: float | None = None) -> dict:
    """Resolve paper picks from recent 1m bars in ohlcv_cache.db (racer path)."""
    if not switch_on(4):
        return {"enabled": False}
    st = _read_state()
    picks = [p for p in (st.get("paper_picks") or [])
             if isinstance(p, dict) and p.get("status") == "open"]
    if not picks:
        return {"enabled": True, "open_before": 0, "resolved": []}
    p = db_path()
    if not p.exists():
        return {"enabled": True, "open_before": len(picks), "resolved": []}
    ts_now = time.time() if now is None else float(now)
    prices: dict = {}
    try:
        con = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        try:
            for pick in picks:
                pair = str(pick.get("pair") or "")
                dbp = pair.replace("/", "").upper()
                if dbp == "DOGEUSD":
                    dbp = "XDGUSD"
                since = int(float(pick.get("picked_ts") or 0))
                row = con.execute(
                    "SELECT MAX(high), MIN(low) FROM ohlcv1m WHERE pair=? "
                    "AND ts>=? AND ts<=? AND close>0",
                    (dbp, since, int(ts_now)),
                ).fetchone()
                if row and row[0] is not None and row[1] is not None:
                    lastrow = con.execute(
                        "SELECT close FROM ohlcv1m WHERE pair=? AND ts<=? "
                        "AND close>0 ORDER BY ts DESC LIMIT 1",
                        (dbp, int(ts_now)),
                    ).fetchone()
                    last = float(lastrow[0]) if lastrow else None
                    for k in _pair_keys(pair):
                        prices[k] = {"high": float(row[0]), "low": float(row[1]),
                                     "last": last}
        finally:
            con.close()
    except Exception as exc:
        logger.debug("paper pick db tick failed: %s", exc)
    if not prices:
        return {"enabled": True, "open_before": len(picks), "resolved": []}
    return tick_paper_picks(prices, now=now)


def btc_trend_from_minute_bars(bars: list[tuple]) -> list[float]:
    """Build causal hourly closes from (ts, close) minute bars."""
    by_hour: dict[int, float] = {}
    for ts, cl in bars or []:
        try:
            if cl is not None and float(cl) > 0:
                by_hour[int(ts) // 3600] = float(cl)
        except (TypeError, ValueError):
            continue
    return [by_hour[h] for h in sorted(by_hour)]
