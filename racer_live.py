"""Live watcher for the Scout Racer active rule (Dec 16).

Reads racer_config.json's active_setting each scan. Implements the same
thrust entry, % risk sizing, stop, hold clock and exit plan as the clean
simulator, and sends hand-followable BUY / SELL pushes to the existing ntfy
topic through background_scanner._send_ntfy (or SCOUT_PUSH_DRY_RUN).

The first Buy push after a rule switch carries the full plan. Later Buy
pushes are short. Each sell push gives the coin, the exact step, the percent
of the position, and the dollar amount at the current entry size.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import scout_push as sp

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "racer_config.json"
STATE_PATH = ROOT / "racer_live_state.json"
DB_PATH = ROOT / "ohlcv_cache.db"
SPREAD_PATH = ROOT / "spread_table.json"
MST = ZoneInfo("America/Denver")

COINS = [
    "ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
    "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD",
]
PUSH_BUFFER = 0.0007
SCAN_INTERVAL_S = 15.0
PUSH_RETRY_S = 60.0
STATE_VERSION = 1

logger = logging.getLogger("racer_live")


def _state_path() -> Path:
    return Path(os.environ.get("SCOUT_RACER_STATE_FILE") or STATE_PATH)


def _config_path() -> Path:
    return Path(os.environ.get("SCOUT_RACER_CONFIG") or CONFIG_PATH)


def _now_iso(now: float | None = None) -> str:
    return datetime.fromtimestamp(now if now is not None else time.time(),
                                  timezone.utc).isoformat()


def _usd(x: float) -> str:
    return f"${float(x):,.2f}"


def _pct(x: float) -> str:
    return f"{float(x) * 100:.4f}".rstrip("0").rstrip(".") + "%"


def _coin_short(pair: str) -> str:
    return str(pair).replace("/", "").replace("USD", "").upper()


def _tier_key(cfg: dict, account: dict | None) -> str:
    tiers = cfg.get("tiers") or {}
    acct = account or {}
    try:
        contest_tier = int(acct.get("tier") or 0)
    except (TypeError, ValueError):
        contest_tier = 0
    table = {1000: "1k", 10000: "10k", 25000: "25k", 100000: "100k"}
    key = table.get(contest_tier)
    if key and key in tiers:
        return key
    bal = float(acct.get("current_balance") or 0.0)
    if tiers:
        return min(tiers, key=lambda k: abs(float((tiers[k] or {}).get("start") or 0) - bal))
    return "1k"


def _account_state() -> dict:
    try:
        import contest_account as ca
        st = ca.load_state()
        if isinstance(st, dict):
            return st
    except Exception:
        pass
    try:
        return json.loads((ROOT / "contest_account.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _load_spreads() -> dict:
    try:
        doc = json.loads(SPREAD_PATH.read_text(encoding="utf-8"))
        return doc.get("pairs") or {}
    except Exception:
        return {}


def _spread_pct(spreads: dict, pair: str) -> float:
    base = _coin_short(pair)
    ent = spreads.get(base) or spreads.get(base + "USD") or {}
    try:
        return float(ent.get("avg_pct") or 0.08)
    except (TypeError, ValueError):
        return 0.08


def _setting_hash(setting: dict) -> str:
    import hashlib
    raw = json.dumps(setting or {}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _load_config() -> dict:
    return json.loads(_config_path().read_text(encoding="utf-8"))


def _load_state() -> dict:
    try:
        doc = json.loads(_state_path().read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    except Exception:
        pass
    return {}


def _save_state(state: dict) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _connect_ro(db_path: Path | None = None) -> sqlite3.Connection:
    p = Path(db_path or DB_PATH).resolve()
    return sqlite3.connect(f"{p.as_uri()}?mode=ro", uri=True, timeout=5)


def _cutoff(now: float) -> int:
    """Latest closed 1-minute bar timestamp (bar open time)."""
    return int(now // 60) * 60 - 60


def _latest_closed_ts(con: sqlite3.Connection, pair: str, cutoff: int) -> int:
    row = con.execute(
        "SELECT MAX(ts) FROM ohlcv1m WHERE pair=? AND ts<=?", (pair, cutoff)
    ).fetchone()
    return int(row[0] or 0)


def _new_bars(con: sqlite3.Connection, pair: str, after_ts: int, cutoff: int):
    return con.execute(
        "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair=? AND ts>? AND ts<=? ORDER BY ts",
        (pair, int(after_ts), int(cutoff)),
    ).fetchall()


def _close_at(con: sqlite3.Connection, pair: str, ts: int):
    row = con.execute(
        "SELECT close FROM ohlcv1m WHERE pair=? AND ts=?", (pair, int(ts))
    ).fetchone()
    return float(row[0]) if row and row[0] is not None else None


# ── The plan (from the active setting's clean simulator definitions) ────
def plan_steps(setting: dict) -> list[dict]:
    """Executable hand plan.

    The simulator plan is ladder + partial with an 80% aggregate cap, so the
    raw fractions of half1 + 3step over-allocate if read literally. Anthony's
    rule in words is: sell half at +1%, then sell the rest in the 3-step
    ladder. This turns that into copyable steps without ever selling more than
    100%: the ladder percentages are taken against the rest left after the
    partial (the half), at the ladder levels +1%, +3%, +6%.
    """
    partial = str(setting.get("partial") or "none")
    ladder = str(setting.get("ladder") or "none")
    steps: list[dict] = []
    rest_frac = 1.0
    partial_defs = {
        "half1": [(0.5, 0.010, "HALF AT +1%")],
        "half2": [(0.5, 0.020, "HALF AT +2%")],
        "half3": [(0.5, 0.030, "HALF AT +3%")],
    }
    ladder_defs = {
        "none": [],
        "2step": [(0.5, 0.020), (0.25, 0.050)],
        "3step": [(0.4, 0.010), (0.3, 0.030), (0.3, 0.060)],
        "trail2": [(0.5, 0.020)],
    }
    for i, (frac, lev, label) in enumerate(partial_defs.get(partial, []), 1):
        steps.append({
            "key": f"partial{i}",
            "label": label,
            "level": float(lev),
            "frac_of_orig": float(frac),
            "basis": f"{_pct(frac)} of position",
            "desc": f"{_pct(frac)} of position",
        })
        rest_frac -= float(frac)
    rest_frac = max(0.0, rest_frac)
    ladder_rows = ladder_defs.get(ladder, [])
    for i, (frac, lev) in enumerate(ladder_rows, 1):
        frac_orig = rest_frac * float(frac)
        label = f"LADDER STEP {i}/{len(ladder_rows)} (+{_pct(lev)})"
        steps.append({
            "key": f"ladder{i}",
            "label": label,
            "level": float(lev),
            "frac_of_orig": float(frac_orig),
            "ladder_frac": float(frac),
            "basis": f"{_pct(frac)} of the rest ({_pct(frac_orig)} of position)",
            "desc": f"{_pct(frac)} of the rest ({_pct(frac_orig)} of position)",
        })
    return steps


def _risk_values(setting: dict, tier: dict, balance: float) -> tuple[float, float, float]:
    """Return (risk_dollars, notional, stop_fraction)."""
    stop = float(setting.get("stop") or 0.05)
    rv = float(setting.get("risk_value") or 0.05)
    mode = str(setting.get("risk_mode") or "percent")
    base_slot = float(tier.get("slot_usd") or tier.get("start") or 1000.0)
    if mode == "percent":
        risk_d = rv * max(0.0, float(balance))
        notional = min(base_slot, risk_d / stop) if stop > 0 else 0.0
    elif mode == "dollar":
        risk_d = rv * float(tier.get("unit") or 1.0)
        notional = min(base_slot, risk_d / stop) if stop > 0 else 0.0
    else:
        risk_d = rv * max(0.0, float(balance))
        notional = base_slot
    return risk_d, notional, stop


def _entry_rule_text(setting: dict) -> str:
    params = setting.get("params") or {}
    mins = int(params.get("mins") or 24)
    mv = float(params.get("mv") or 0.025)
    return (f"Thrust — +{_pct(mv)} move over {mins} min on any of the 13 coins")


def format_plan_lines(setting: dict, tier_key: str, tier: dict,
                      balance: float, notional: float, risk_d: float,
                      entry: float | None = None) -> list[str]:
    stop = float(setting.get("stop") or 0.05)
    hold = int(setting.get("hold") or 720)
    steps = plan_steps(setting)
    lines = [
        f"FULL PLAN — ${tier_key} contest · risk {_pct(float(setting.get('risk_value') or 0.05))} per trade = {_usd(risk_d)}",
        f"Entry: {_entry_rule_text(setting)}",
        f"Size: {_usd(notional)} (tier slot cap {_usd(float(tier.get('slot_usd') or 0))})",
    ]
    for i, st in enumerate(steps, 1):
        amt = notional * st["frac_of_orig"]
        lines.append(f"{i}. {st['label']}: sell {st['desc']} = {_usd(amt)}")
    stop_px = f" ({sp.px(entry * (1.0 - stop))})" if entry else ""
    lines.append(f"Stop: -{_pct(stop)}{stop_px} — sell 100% of what is left")
    lines.append(f"Hold limit: {hold} min ({hold / 60:g} h) — sell 100% of what is left")
    lines.append("Goal: none · Gate: none · No rotation")
    return lines


def format_buy_push(pair: str, entry: float, notional: float, risk_d: float,
                    balance: float, tier_key: str, tier: dict, setting: dict,
                    reasons: str, full_plan: bool, now: datetime | None = None) -> str:
    c = _coin_short(pair)
    goal = setting.get("goal")
    stop = float(setting.get("stop") or 0.05)
    hold = int(setting.get("hold") or 720)
    at = now or datetime.now(MST)
    out_by = at + timedelta(minutes=hold)
    goal_txt = ("none — sell half at +1%, then 3-step ladder +1%/+3%/+6%"
                if goal is None else f"+{_pct(float(goal))}")
    lines = [
        f"Buy {c} Now — {_usd(notional)}",
        f"in {sp.px(entry)} · stop {sp.px(entry * (1.0 - stop))} · goal {goal_txt}",
        f"get out by {out_by:%H:%M} MST ({hold} min) · risk {_pct(float(setting.get('risk_value') or 0.05))} ({_usd(risk_d)})",
        f"why: {reasons}",
    ]
    if full_plan:
        lines.append("")
        lines.extend(format_plan_lines(setting, tier_key, tier, balance,
                                       notional, risk_d, entry=entry))
    return "\n".join(lines)


def format_sell_step_push(pair: str, entry: float, notional: float,
                          kind: str, step: dict | None,
                          remaining_before: float, last_px: float | None = None,
                          reason: str | None = None) -> str:
    """A hand-copyable sell push for one step, stop or hold expiry."""
    c = _coin_short(pair)
    rem_usd = notional * max(0.0, remaining_before)
    if kind in ("stop", "time"):
        word = "STOP HIT (-5%)" if kind == "stop" else "HOLD LIMIT 12H (720 min)"
        head = f"SELL {c} NOW — {word}"
        lines = [head, f"Sell 100% of what is left = {_usd(rem_usd)}",
                 f"100% of your remaining position ({_usd(rem_usd)})"]
        if last_px:
            lines.append(f"last {sp.px(last_px)}")
    else:
        st = step or {}
        pct_level = float(st.get("level") or 0.0)
        amt = notional * float(st.get("frac_of_orig") or 0.0)
        rem_after = max(0.0, remaining_before - float(st.get("frac_of_orig") or 0.0))
        head = f"SELL {c} NOW — {st.get('label') or 'SELL STEP'}"
        lines = [head,
                 f"Sell {st.get('desc') or ''} = {_usd(amt)}",
                 f"Target price {sp.px(entry * (1.0 + pct_level))} (+{_pct(pct_level)} from entry {sp.px(entry)})"
                 + (f" · last {sp.px(last_px)}" if last_px else "")
                 + f" · after this {_usd(notional * rem_after)} left"]
    if reason:
        lines.append(f"why: {reason}")
    return "\n".join(lines)


def _spread_reason(pair: str, strength: float, setting: dict, notional: float,
                   spreads: dict, min_strength: float | None = None) -> str:
    params = setting.get("params") or {}
    mins = int(params.get("mins") or 24)
    mv = float(params.get("mv") or 0.025)
    spct = _spread_pct(spreads, pair)
    return (f"THRUST — +{_pct(strength)} move over {mins} min "
            f"(rule +{_pct(mv)}) on any of the 13 coins · "
            f"spread {spct:.3f}% (about {_usd(notional * spct / 100.0)} on this size)")


# ── State / scanning ────────────────────────────────────────────────────
def _default_send(text: str, prio: str, attempt: str, **kw) -> bool:
    import background_scanner as bs
    return bool(bs._send_ntfy(
        text, prio, attempt,
        title=kw.get("title"), kind=kw.get("kind") or "other",
        trade_key=kw.get("trade_key")))


def _queue_push(state: dict, text: str, kind: str, prio: str,
                trade_key: str, mark_plan: bool = False, now: float | None = None):
    ts = time.time() if now is None else float(now)
    item = {
        "id": f"{trade_key}-{kind}-{int(ts * 1000)}",
        "text": text,
        "title": "Scout Pro",
        "prio": prio,
        "kind": kind,
        "trade_key": trade_key,
        "attempts": 0,
        "next_ts": ts,
        "mark_plan": bool(mark_plan),
    }
    state.setdefault("push_queue", []).append(item)


def flush_pushes(state: dict, send_fn=None, now: float | None = None) -> int:
    """Send due pushes. Returns number accepted. Never uses real phone in tests."""
    ts = time.time() if now is None else float(now)
    fn = send_fn or _default_send
    sent = 0
    q = list(state.get("push_queue") or [])
    keep = []
    for item in q:
        if ts < float(item.get("next_ts") or 0.0):
            keep.append(item)
            continue
        attempts = int(item.get("attempts") or 0)
        if attempts >= 2:
            continue
        ok = False
        try:
            ok = bool(fn(item["text"], item["prio"], f"attempt {attempts + 1}/2",
                         title=item.get("title") or "Scout Pro",
                         kind=item.get("kind") or "other",
                         trade_key=item.get("trade_key")))
        except Exception as exc:
            logger.warning("racer live push error (%s): %s", item.get("trade_key"), exc)
        if ok:
            sent += 1
            if item.get("mark_plan"):
                state["plan_announced"] = True
        else:
            attempts += 1
            if attempts < 2:
                item["attempts"] = attempts
                item["next_ts"] = ts + PUSH_RETRY_S
                keep.append(item)
            else:
                logger.warning("racer live push FAILED twice: %s %s",
                               item.get("kind"), item.get("trade_key"))
    state["push_queue"] = keep
    return sent


def _ensure_state(state: dict, con: sqlite3.Connection, cutoff: int,
                  rule_hash: str, now: float) -> dict:
    fresh = (not state or int(state.get("version") or 0) != STATE_VERSION
             or state.get("rule_hash") != rule_hash)
    if fresh:
        old_q = state.get("push_queue") if isinstance(state, dict) else []
        state = {
            "version": STATE_VERSION,
            "rule_hash": rule_hash,
            "started_at": _now_iso(now),
            "plan_announced": False,
            "coin_cursor": {},
            "pending_signals": [],
            "open": [],
            "push_queue": old_q if isinstance(old_q, list) else [],
        }
        for pair in COINS:
            state["coin_cursor"][pair] = _latest_closed_ts(con, pair, cutoff)
    state.setdefault("coin_cursor", {})
    state.setdefault("pending_signals", [])
    state.setdefault("open", [])
    state.setdefault("push_queue", [])
    for pair in COINS:
        if pair not in state["coin_cursor"]:
            state["coin_cursor"][pair] = _latest_closed_ts(con, pair, cutoff)
    return state


def _queue_sell_step(state: dict, pos: dict, st: dict, remaining_before: float,
                     last_px: float, now: float):
    pair = pos["pair"]
    reason = f"{st.get('label')} — rule sell step at +{_pct(st.get('level') or 0)}"
    text = format_sell_step_push(
        pair, float(pos["entry_price"]), float(pos["notional"]),
        "step", st, remaining_before, last_px=last_px, reason=reason)
    key = f"BUY:{_coin_short(pair)}-{int(pos['entry_ts'])}|sell-{st['key']}"
    _queue_push(state, text, "exit", "urgent", key, now=now)


def _queue_sell_close(state: dict, pos: dict, why: str, last_px: float,
                      now: float, kind: str):
    pair = pos["pair"]
    rem = float(pos.get("remaining_frac") or 0.0)
    text = format_sell_step_push(
        pair, float(pos["entry_price"]), float(pos["notional"]),
        kind, None, rem, last_px=last_px,
        reason=("the -5% stop was hit" if kind == "stop" else "the 720 min hold limit was reached"))
    key = f"BUY:{_coin_short(pair)}-{int(pos['entry_ts'])}|{kind}"
    _queue_push(state, text, f"exit-{kind}", "urgent", key, now=now)


def _advance_open(state: dict, setting: dict, bars_by_pair: dict, ts: int,
                  now: float):
    """Check one minute's bar for every open position; queue sell pushes."""
    stop = float(setting.get("stop") or 0.05)
    hold_min = int(setting.get("hold") or 720)
    keep_open = []
    for pos in state.get("open") or []:
        pair = pos.get("pair")
        bar = bars_by_pair.get(pair)
        if bar is None:
            keep_open.append(pos)
            continue
        ts_bar, op, hi, lo, cl, _vol = [float(x) if i else int(x) for i, x in enumerate(bar)]
        if ts_bar <= int(pos.get("entry_ts") or 0):
            keep_open.append(pos)
            continue
        entry = float(pos["entry_price"])
        notional = float(pos["notional"])
        done = set(pos.get("steps_done") or [])
        steps = pos.get("plan") or plan_steps(setting)
        rem = float(pos.get("remaining_frac") if pos.get("remaining_frac") is not None else 1.0)
        # Profit steps first (same bar can hit half and ladder step 1 at +1%).
        for st in steps:
            if st["key"] in done or rem <= 1e-9:
                continue
            lvl_px = entry * (1.0 + float(st["level"]))
            if hi >= lvl_px:
                frac = min(float(st["frac_of_orig"]), rem)
                _queue_sell_step(state, pos, st, rem, cl, now)
                done.add(st["key"])
                rem = max(0.0, rem - frac)
                pos.setdefault("steps_done", []).append(st["key"])
        # Stop and hold-limit close whatever is left.
        stop_px = entry * (1.0 - stop)
        closed = False
        if rem > 1e-9 and lo <= stop_px:
            _queue_sell_close(state, pos, "stop", cl, now, "stop")
            rem = 0.0
            closed = True
            pos["closed_at"] = _now_iso(now)
            pos["close_kind"] = "stop"
        elif rem > 1e-9 and ts_bar >= int(pos["entry_ts"]) + hold_min * 60:
            _queue_sell_close(state, pos, "time", cl, now, "time")
            rem = 0.0
            closed = True
            pos["closed_at"] = _now_iso(now)
            pos["close_kind"] = "time"
        elif rem <= 1e-9:
            closed = True
            pos["closed_at"] = _now_iso(now)
            pos["close_kind"] = "all_sell_steps"
        pos["remaining_frac"] = rem
        pos["last_bar_ts"] = ts_bar
        pos["last_px"] = cl
        if not closed:
            keep_open.append(pos)
    state["open"] = keep_open


def _open_position(state: dict, pending: dict, bar: tuple, cfg: dict,
                   setting: dict, tier_key: str, tier: dict,
                   account: dict, spreads: dict, now: float) -> bool:
    pair = pending["pair"]
    slots = int(tier.get("slots") or tier.get("n_slots") or 1)
    if len(state.get("open") or []) >= slots:
        return False  # no_rotate: skip new signal while all slots are full
    ts_bar, op, hi, lo, cl, _vol = bar
    entry = max(float(op), float(pending["trigger_px"]))
    balance = float(account.get("current_balance") or tier.get("start") or 0.0)
    if balance <= 0:
        return False
    risk_d, notional, _stop = _risk_values(setting, tier, balance)
    if notional <= 0:
        return False
    steps = plan_steps(setting)
    pos = {
        "pair": pair,
        "coin": _coin_short(pair),
        "entry_ts": int(ts_bar),
        "entry_price": float(entry),
        "signal_ts": int(pending["signal_ts"]),
        "signal_px": float(pending["signal_px"]),
        "strength": float(pending.get("strength") or 0.0),
        "notional": float(notional),
        "risk_usd": float(risk_d),
        "balance_at_entry": balance,
        "remaining_frac": 1.0,
        "steps_done": [],
        "plan": steps,
        "opened_at": _now_iso(now),
    }
    full_plan = not bool(state.get("plan_announced"))
    reasons = _spread_reason(pair, pos["strength"], setting, notional, spreads)
    text = format_buy_push(pair, entry, notional, risk_d, balance, tier_key,
                           tier, setting, reasons, full_plan=full_plan)
    key = f"BUY:{_coin_short(pair)}-{int(ts_bar)}"
    _queue_push(state, text, "entry", "high", key,
                mark_plan=full_plan, now=now)
    state.setdefault("open", []).append(pos)
    logger.info("racer live BUY signal %s entry %.6f size $%.2f%s",
                _coin_short(pair), entry, notional,
                " (full plan)" if full_plan else "")
    return True


def scan_once(config_path: Path | None = None, state_path: Path | None = None,
              db_path: Path | None = None, now: float | None = None,
              send_fn=None) -> dict:
    """One live-rule scan: entries, exits and pending push delivery."""
    ts_now = time.time() if now is None else float(now)
    old_cfg = os.environ.get("SCOUT_RACER_CONFIG")
    old_state = os.environ.get("SCOUT_RACER_STATE_FILE")
    if config_path:
        os.environ["SCOUT_RACER_CONFIG"] = str(config_path)
    if state_path:
        os.environ["SCOUT_RACER_STATE_FILE"] = str(state_path)
    try:
        cfg = _load_config()
        setting = cfg.get("active_setting") or {}
        if str(setting.get("family") or "") != "thrust":
            logger.warning("racer live: active family %r is not thrust — skipped",
                           setting.get("family"))
            return _load_state()
        account = _account_state()
        tier_key = _tier_key(cfg, account)
        tier = (cfg.get("tiers") or {}).get(tier_key) or {}
        spreads = _load_spreads()
        rule_hash = _setting_hash(setting)
        cutoff = _cutoff(ts_now)
        con = _connect_ro(db_path)
        try:
            state = _ensure_state(_load_state(), con, cutoff, rule_hash, ts_now)
            new_by_pair = {}
            max_ts_by_pair = {}
            for pair in COINS:
                cursor = int((state.get("coin_cursor") or {}).get(pair) or 0)
                rows = _new_bars(con, pair, cursor, cutoff)
                new_by_pair[pair] = rows
                if rows:
                    max_ts_by_pair[pair] = int(rows[-1][0])
            by_ts: dict[int, dict[str, tuple]] = {}
            for pair, rows in new_by_pair.items():
                for row in rows:
                    by_ts.setdefault(int(row[0]), {})[pair] = row
            params = setting.get("params") or {}
            mins = int(params.get("mins") or 24)
            mv = float(params.get("mv") or 0.025)
            push_usd = float(setting.get("push_usd") or 0.1)
            slot_usd = float(tier.get("slot_usd") or tier.get("start") or 1000.0)
            frac = push_usd / slot_usd + PUSH_BUFFER
            for ts_bar in sorted(by_ts):
                bars_here = by_ts[ts_bar]
                # 1) exits first
                _advance_open(state, setting, bars_here, ts_bar, ts_now)
                # 2) expire old pending signals
                pend = []
                for p in state.get("pending_signals") or []:
                    if ts_bar > int(p.get("expires_ts") or 0):
                        continue
                    pend.append(p)
                # 3) pending entry triggers at this bar (COINS order)
                remaining_pend = []
                counters = {"entered": 0}
                for p in sorted(pend, key=lambda x: (COINS.index(x["pair"])
                                                     if x["pair"] in COINS else 99,
                                                     int(x.get("signal_ts") or 0))):
                    pair = p["pair"]
                    bar = bars_here.get(pair)
                    if bar is None:
                        remaining_pend.append(p)
                        continue
                    ts_b, op, hi, lo, cl, _v = bar
                    if int(ts_b) > int(p.get("expires_ts") or 0):
                        continue
                    if float(hi) >= float(p["trigger_px"]):
                        # consumed whether or not a slot was free
                        if _open_position(state, p, bar, cfg, setting, tier_key,
                                          tier, account, spreads, ts_now):
                            counters["entered"] += 1
                    else:
                        remaining_pend.append(p)
                # 4) new thrust signals from this closed bar
                for pair, bar in bars_here.items():
                    ts_b, op, hi, lo, cl, vol = bar
                    if not (float(cl) > float(op)):
                        continue
                    # ignore stale zero-volume filler bars for signal creation
                    if float(vol or 0.0) <= 0.0:
                        continue
                    prev_close = _close_at(con, pair, int(ts_b) - mins * 60)
                    if prev_close is None or prev_close <= 0:
                        continue
                    strength = float(cl) / prev_close - 1.0
                    if strength >= mv:
                        remaining_pend.append({
                            "pair": pair,
                            "signal_ts": int(ts_b),
                            "signal_px": float(cl),
                            "strength": strength,
                            "trigger_px": float(cl) * (1.0 + frac),
                            "expires_ts": int(ts_b) + 60 * 60,
                        })
                state["pending_signals"] = remaining_pend
            for pair, mts in max_ts_by_pair.items():
                state["coin_cursor"][pair] = mts
            flush_pushes(state, send_fn=send_fn, now=ts_now)
            state["last_scan_at"] = _now_iso(ts_now)
            _save_state(state)
            return state
        finally:
            con.close()
    finally:
        if config_path:
            if old_cfg is None:
                os.environ.pop("SCOUT_RACER_CONFIG", None)
            else:
                os.environ["SCOUT_RACER_CONFIG"] = old_cfg
        if state_path:
            if old_state is None:
                os.environ.pop("SCOUT_RACER_STATE_FILE", None)
            else:
                os.environ["SCOUT_RACER_STATE_FILE"] = old_state


def run_forever(interval: float = SCAN_INTERVAL_S):
    logger.info("racer live watcher started (active rule from racer_config.json)")
    while True:
        try:
            scan_once()
        except Exception as exc:
            logger.warning("racer live scan failed: %s", exc)
        time.sleep(max(5.0, float(interval)))
