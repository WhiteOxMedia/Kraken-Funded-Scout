"""Paper-only live pick against pick: racer own pick vs champion mover.

Every pick is a separate paper record with the same exit rules and the same
notional size for both sides. Picks enter as they fire, then pair FIFO with
the opposite side. The ledger stores pick_time, coin, confidence, entry,
exit and net. The score file holds the running pair count and net.

Sides: "racer" (racer own thrust entry) and "champion_mover" (Anthony's
champion mover entry, up or dip). Old scanner "champion" records stay in
the ledger as history but are not paired or scored on the new board.

No live order, book, push or contest ledger is touched. Every record carries
sent:false, phone_push:false and paper_only:true.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEDGER_NAME = "pick_vs_pick.jsonl"
SCORE_NAME = "pick_vs_pick_score.json"
STATE_NAME = "pick_vs_pick_state.json"
PICK_TTL_S = 3600


def _path(env_name: str, default_name: str) -> Path:
    explicit = os.environ.get(env_name)
    if explicit:
        return Path(explicit)
    runtime = os.environ.get("SCOUT_RUNTIME_DIR")
    if runtime:
        return Path(runtime) / default_name
    return ROOT / default_name


def ledger_path() -> Path:
    return _path("SCOUT_PICK_VS_PICK_LEDGER", LEDGER_NAME)


def score_path() -> Path:
    return _path("SCOUT_PICK_VS_PICK_SCORE", SCORE_NAME)


def state_path() -> Path:
    return _path("SCOUT_PICK_VS_PICK_STATE", STATE_NAME)


def _iso(ts=None) -> str:
    if ts is None:
        ts = datetime.now(timezone.utc).timestamp()
    if isinstance(ts, str):
        return ts
    return datetime.fromtimestamp(float(ts), timezone.utc).isoformat()


def _parse_ts(value, default=None):
    if isinstance(value, (int, float)):
        return float(value)
    if value:
        try:
            t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return t.timestamp()
        except Exception:
            pass
    return float(default if default is not None else datetime.now(timezone.utc).timestamp())


def _pair_norm(pair: str) -> str:
    p = str(pair or "").upper().strip()
    if "/" not in p and p.endswith("USD") and len(p) > 3:
        p = p[:-3] + "/USD"
    return p


def _coin(pair: str, coin=None) -> str:
    if coin:
        return str(coin).replace("/", "").replace("USD", "").upper()
    return str(pair or "").replace("/", "").replace("USD", "").upper()


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.replace(tmp, path)
    except PermissionError:
        # Windows can briefly deny the replace while another reader has the
        # score file open; wait once and retry the same temp file.
        time.sleep(0.2)
        os.replace(tmp, path)


def _default_state() -> dict:
    return {
        "version": 1,
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "records": [],
        "pending": [],
        "open": [],
        "champion_last": None,
        "champion_mover_cursor": None,
        "next_pick": 1,
        "next_pair": 1,
        "updated_at": _iso(),
    }


def load_state(path=None) -> dict:
    p = Path(path) if path else state_path()
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            base = _default_state()
            base.update(doc)
            base["records"] = list(base.get("records") or [])
            base["pending"] = list(base.get("pending") or [])
            base["open"] = list(base.get("open") or [])
            base["paper_only"] = True
            base["sent"] = False
            base["phone_push"] = False
            return base
    except Exception:
        pass
    return _default_state()


def _record(state: dict, pick_id: str):
    for rec in state.get("records") or []:
        if rec.get("pick_id") == pick_id:
            return rec
    return None


def _public_record(rec: dict) -> dict:
    out = dict(rec)
    out["sent"] = False
    out["paper_only"] = True
    out["phone_push"] = False
    return out


SIDES = ("racer", "champion_mover")
LEGACY_CHAMPION_SIDE = "champion"
OPPOSITE = {"racer": "champion_mover", "champion_mover": "racer"}


def _pair_context(state: dict, side: str):
    opposite = OPPOSITE.get(side)
    if opposite is None:
        return None
    for rec in state.get("records") or []:
        # Ignore records whose entry predates the pick (old catch-up bug).
        try:
            if (rec.get("entry_ts") is not None and rec.get("pick_ts") is not None
                    and int(rec.get("entry_ts")) < int(rec.get("pick_ts"))):
                continue
        except (TypeError, ValueError):
            pass
        if (rec.get("side") == opposite and rec.get("pair_id") is None
                and rec.get("status") != "expired"):
            return rec
    return None


def arm_pick(state: dict, side: str, *, pair: str, coin=None, confidence,
             pick_ts: float, trigger_px: float, expires_ts: float,
             strength=None, source=None, now=None) -> dict:
    """Add one pending paper pick.  Pairs FIFO with an unpaired opposite pick."""
    side = str(side).lower()
    if side not in SIDES + (LEGACY_CHAMPION_SIDE,):
        raise ValueError("side must be racer or champion_mover")
    pair_n = _pair_norm(pair)
    p_ts = int(float(pick_ts))
    pick_id = f"{side}:{pair_n}:{p_ts}"
    existing = _record(state, pick_id)
    if existing is not None:
        return existing
    rec = {
        "pick_id": pick_id,
        "pair_id": None,
        "side": side,
        "pick_time": _iso(p_ts),
        "pick_ts": p_ts,
        "coin": _coin(pair_n, coin),
        "pair": pair_n,
        "confidence": (round(float(confidence), 2)
                       if confidence is not None else None),
        "entry": None,
        "exit": None,
        "net": None,
        "status": "pending",
        "trigger_px": float(trigger_px),
        "signal_px": float(trigger_px),
        "strength": (float(strength) if strength is not None else None),
        "source": source,
        "expires_ts": int(float(expires_ts)),
        "size": None,
        "entry_time": None,
        "exit_time": None,
        "exit_legs": [],
        "steps_done": [],
        "plan": [],
        "close_kind": None,
        "sent": False,
        "phone_push": False,
        "paper_only": True,
        "created_at": _iso(now if now is not None else p_ts),
    }
    other = _pair_context(state, side)
    if other is not None:
        pid = f"P{int(state.get('next_pair') or 1):06d}"
        state["next_pair"] = int(state.get("next_pair") or 1) + 1
        other["pair_id"] = pid
        rec["pair_id"] = pid
    state["records"].append(rec)
    state["pending"].append(pick_id)
    return rec


def arm_racer(state: dict, pair: str, *, signal_ts: float, signal_px: float,
              trigger_px: float, strength: float, expires_ts: float,
              now=None, source="racer_thrust") -> dict:
    """Arm the racer's own pick.  Confidence is the signal strength in %."""
    confidence = round(abs(float(strength)) * 100.0, 2)
    return arm_pick(
        state, "racer", pair=pair, coin=_coin(pair),
        confidence=confidence, pick_ts=signal_ts,
        trigger_px=trigger_px, expires_ts=expires_ts,
        strength=strength, source=source, now=now)


def arm_champion_mover(state: dict, pair: str, *, signal_ts: float,
                       signal_px: float, trigger_px: float, move_6h: float,
                       move_5m: float, direction: str, expires_ts: float,
                       now=None, source=None) -> dict:
    """Arm one champion mover pick (Anthony's side).

    Up: 6h move >= +2.0%, then 5m move >= +0.05%. Dip mirrors it.
    Confidence is the 6h move in percent; direction and the two moves stay
    on the paper record.
    """
    pair_n = _pair_norm(pair)
    if not pair_n:
        raise ValueError("pair is required")
    direction = str(direction or "up").lower()
    if direction not in ("up", "dip"):
        raise ValueError("direction must be up or dip")
    confidence = round(abs(float(move_6h)) * 100.0, 2)
    rec = arm_pick(
        state, "champion_mover", pair=pair_n, coin=_coin(pair_n),
        confidence=confidence, pick_ts=signal_ts,
        trigger_px=trigger_px, expires_ts=expires_ts,
        strength=float(move_6h),
        source=source or f"champion_mover_{direction}", now=now)
    rec["direction"] = direction
    rec["move_6h_pct"] = round(float(move_6h) * 100.0, 3)
    rec["move_5m_pct"] = round(float(move_5m) * 100.0, 3)
    rec["signal_px"] = float(signal_px)
    return rec


def arm_champion(state: dict, champion: dict | None, now=None) -> dict | None:
    """Legacy scanner champion arm (kept for old episode records only).

    Legacy scanner champion records are not paired or scored on the new
    champion mover against racer board.
    """
    if not isinstance(champion, dict):
        return None
    if str(champion.get("action") or "buy").lower() != "buy":
        return None
    pair = _pair_norm(champion.get("pair"))
    if not pair:
        return None
    source = str(champion.get("source") or "MOMENTUM").upper()
    now_ts = float(now if now is not None
                   else datetime.now(timezone.utc).timestamp())
    champ_ts = _parse_ts(champion.get("ts"), default=now_ts)
    key = f"{pair}|{source}"
    last = state.get("champion_last") or {}
    if (last.get("key") == key
            and 0.0 <= now_ts - float(last.get("armed_ts") or 0.0) < PICK_TTL_S):
        return None
    trigger = champion.get("entry_price")
    if trigger in (None, ""):
        trigger = champion.get("price")
    if trigger in (None, "") or float(trigger) <= 0:
        return None
    rec = arm_pick(
        state, "champion", pair=pair, coin=_coin(pair),
        confidence=champion.get("confidence"), pick_ts=champ_ts,
        trigger_px=float(trigger), expires_ts=champ_ts + PICK_TTL_S,
        source=source, now=now_ts)
    state["champion_last"] = {
        "key": key, "armed_ts": now_ts, "pick_id": rec.get("pick_id"),
    }
    return rec


def _plan_steps(setting: dict) -> list[dict]:
    """Same executable partial + ladder plan as racer_live.plan_steps."""
    partial = str(setting.get("partial") or "none")
    ladder = str(setting.get("ladder") or "none")
    steps = []
    rest = 1.0
    partial_defs = {
        "half1": [(0.5, 0.010)],
        "half2": [(0.5, 0.020)],
        "half3": [(0.5, 0.030)],
    }
    ladder_defs = {
        "none": [],
        "2step": [(0.5, 0.020), (0.25, 0.050)],
        "3step": [(0.4, 0.010), (0.3, 0.030), (0.3, 0.060)],
        "trail2": [(0.5, 0.020)],
    }
    for i, (frac, lev) in enumerate(partial_defs.get(partial, []), 1):
        steps.append({"key": f"partial{i}", "level": float(lev),
                      "frac_of_orig": float(frac)})
        rest -= float(frac)
    rest = max(0.0, rest)
    for i, (frac, lev) in enumerate(ladder_defs.get(ladder, []), 1):
        steps.append({"key": f"ladder{i}", "level": float(lev),
                      "frac_of_orig": rest * float(frac)})
    return steps


def _net_usd(entry: float, exit_price: float, size: float, pair: str) -> float:
    try:
        import contest_account as ca
        _gross, _cost, net = ca.pnl_net_usd(
            float(entry), float(exit_price), float(size), _pair_norm(pair))
        return float(net)
    except Exception:
        return float(size) * (float(exit_price) / float(entry) - 1.0)


def _add_leg(rec: dict, frac: float, price: float, kind: str, ts: int) -> None:
    if frac <= 0:
        return
    rec.setdefault("exit_legs", []).append({
        "frac": float(frac), "price": float(price),
        "kind": str(kind), "ts": _iso(ts),
    })


def _close_record(rec: dict, close_kind: str, now, ts_bar: int) -> None:
    legs = rec.get("exit_legs") or []
    total_frac = sum(float(x.get("frac") or 0.0) for x in legs)
    if total_frac <= 0:
        return
    exit_px = (sum(float(x.get("price") or 0.0) * float(x.get("frac") or 0.0)
                   for x in legs) / total_frac)
    rec["exit"] = round(exit_px, 8)
    rec["net"] = round(_net_usd(float(rec["entry"]), exit_px,
                                float(rec.get("size") or 0.0), rec["pair"]), 2)
    rec["status"] = "closed"
    rec["close_kind"] = close_kind
    rec["exit_time"] = _iso(now)
    rec["closed_at"] = _iso(now)
    rec["remaining_frac"] = 0.0
    rec["last_bar_ts"] = int(ts_bar)


def _bar_for(bars_by_pair: dict, pair: str):
    """Find a bar whether the map uses HYPE/USD or HYPEUSD keys."""
    norm = _pair_norm(pair)
    for key in (pair, norm, norm.replace("/", ""),
                str(pair).replace("/", "")):
        if key in bars_by_pair:
            return bars_by_pair.get(key)
    return None


def advance(state: dict, bars_by_pair: dict, ts: int, *, setting: dict,
            size: float, now=None) -> None:
    """Trigger pending picks and advance open shadow positions one bar."""
    ts = int(ts)
    now_ts = now if now is not None else ts
    stop = float(setting.get("stop") or 0.05)
    hold_min = int(setting.get("hold") or 720)
    goal = setting.get("goal")
    goal = None if goal is None else float(goal)

    # 1) pending triggers
    keep_pending = []
    for pick_id in list(state.get("pending") or []):
        rec = _record(state, pick_id)
        if rec is None:
            continue
        # A catch-up replay can hand us bars older than the pick. Ignore them
        # so a fresh pick never fills or time-exits on past history.
        if ts < int(rec.get("pick_ts") or 0):
            keep_pending.append(pick_id)
            continue
        if ts > int(rec.get("expires_ts") or 0):
            rec["status"] = "expired"
            continue
        bar = _bar_for(bars_by_pair, rec["pair"])
        if bar is None:
            keep_pending.append(pick_id)
            continue
        _ts_b, op, hi, _lo, _cl, _v = bar
        if float(hi) >= float(rec["trigger_px"]):
            entry = max(float(op), float(rec["trigger_px"]))
            if entry <= 0:
                keep_pending.append(pick_id)
                continue
            rec.update({
                "entry": round(entry, 8),
                "entry_time": _iso(now_ts),
                "entry_ts": int(ts),
                "size": round(float(size), 2),
                "notional": round(float(size), 2),
                "status": "open",
                "remaining_frac": 1.0,
                "steps_done": [],
                "exit_legs": [],
                "plan": _plan_steps(setting),
                "stop_px": entry * (1.0 - stop),
            })
            state.setdefault("open", []).append(pick_id)
        else:
            keep_pending.append(pick_id)
    state["pending"] = keep_pending

    # 2) open exits, same order and rules as racer_live._advance_open
    keep_open = []
    for pick_id in list(state.get("open") or []):
        rec = _record(state, pick_id)
        if rec is None or rec.get("status") != "open":
            continue
        bar = _bar_for(bars_by_pair, rec["pair"])
        if bar is None:
            keep_open.append(pick_id)
            continue
        ts_bar, _op, hi, lo, cl, _v = bar
        ts_bar = int(ts_bar)
        if ts_bar <= int(rec.get("entry_ts") or 0):
            keep_open.append(pick_id)
            continue
        entry = float(rec["entry"])
        rem = float(rec.get("remaining_frac")
                    if rec.get("remaining_frac") is not None else 1.0)
        rem = max(0.0, min(1.0, rem))
        stop_px = float(rec.get("stop_px") or entry * (1.0 - stop))
        steps = rec.get("plan") or _plan_steps(setting)
        done = set(rec.get("steps_done") or [])
        goal_px = entry * (1.0 + goal) if goal is not None else None
        time_hit = ts_bar >= int(rec["entry_ts"]) + hold_min * 60
        closed = False
        close_kind = None
        if rem > 1e-9 and float(lo) <= stop_px:
            rec["remaining_frac"] = rem
            _add_leg(rec, rem, stop_px, "stop", ts_bar)
            rem = 0.0
            closed = True
            close_kind = "stop"
        elif rem > 1e-9 and goal is not None and float(hi) >= goal_px:
            rec["remaining_frac"] = rem
            _add_leg(rec, rem, goal_px, "goal", ts_bar)
            rem = 0.0
            closed = True
            close_kind = "goal"
        elif rem > 1e-9 and time_hit:
            rec["remaining_frac"] = rem
            _add_leg(rec, rem, float(cl), "time", ts_bar)
            rem = 0.0
            closed = True
            close_kind = "time"
        else:
            for st in steps:
                if st["key"] in done or rem <= 1e-9:
                    continue
                lvl_px = entry * (1.0 + float(st["level"]))
                if float(hi) >= lvl_px:
                    frac = min(float(st["frac_of_orig"]), rem)
                    rem = max(0.0, rem - frac)
                    done.add(st["key"])
                    rec["steps_done"] = sorted(done)
                    rec["remaining_frac"] = rem
                    _add_leg(rec, frac, lvl_px, st["key"], ts_bar)
            if rem <= 1e-9:
                closed = True
                close_kind = "all_sell_steps"
        if closed:
            _close_record(rec, close_kind or "close", now_ts, ts_bar)
        else:
            rec["remaining_frac"] = rem
            rec["last_bar_ts"] = ts_bar
            rec["last_px"] = float(cl)
            keep_open.append(pick_id)
    state["open"] = keep_open


def score_state(state: dict) -> dict:
    """Running score of racer picks against champion mover picks."""
    records = state.get("records") or []
    pairs = {}
    for rec in records:
        pid = rec.get("pair_id")
        if pid:
            pairs.setdefault(pid, {})[rec.get("side")] = rec
    racer_wins = cm_wins = ties = pairs_closed = pairs_open = 0
    racer_net = cm_net = 0.0
    scored_pairs = 0
    for sides in pairs.values():
        r = sides.get("racer")
        c = sides.get("champion_mover")
        if not r or not c:
            continue
        scored_pairs += 1
        if r.get("status") == "closed" and c.get("status") == "closed":
            pairs_closed += 1
            rn = float(r.get("net") or 0.0)
            cn = float(c.get("net") or 0.0)
            racer_net += rn
            cm_net += cn
            if rn > cn:
                racer_wins += 1
            elif cn > rn:
                cm_wins += 1
            else:
                ties += 1
        else:
            pairs_open += 1
    leader = ("racer" if racer_wins > cm_wins
              else "champion_mover" if cm_wins > racer_wins
              else "tie" if pairs_closed else None)
    legacy = [r for r in records if r.get("side") == LEGACY_CHAMPION_SIDE]
    return {
        "updated_at": _iso(),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "pairs_total": scored_pairs,
        "pairs_open": pairs_open,
        "pairs_closed": pairs_closed,
        "racer_wins": racer_wins,
        "champion_mover_wins": cm_wins,
        "champion_wins": cm_wins,
        "ties": ties,
        "racer_win_rate": (round(racer_wins / pairs_closed, 4)
                           if pairs_closed else None),
        "racer_net": round(racer_net, 2),
        "champion_mover_net": round(cm_net, 2),
        "champion_net": round(cm_net, 2),
        "net_diff": round(racer_net - cm_net, 2),
        "leader": leader,
        "picks_total": len(records),
        "racer_picks": sum(1 for r in records if r.get("side") == "racer"),
        "champion_mover_picks": sum(1 for r in records
                                    if r.get("side") == "champion_mover"),
        "champion_picks": sum(1 for r in records
                              if r.get("side") == "champion_mover"),
        "legacy_champion_picks": len(legacy),
        "open_picks": len(state.get("open") or []),
        "pending_picks": len(state.get("pending") or []),
    }


def _write_ledger(state: dict) -> None:
    path = ledger_path()
    lines = []
    for rec in state.get("records") or []:
        lines.append(json.dumps(_public_record(rec), sort_keys=True,
                                default=str))
    _atomic_write(path, ("\n".join(lines) + ("\n" if lines else "")))


def _write_score(state: dict) -> dict:
    sc = score_state(state)
    _atomic_write(score_path(), json.dumps(sc, indent=1, sort_keys=True) + "\n")
    return sc


def save_state(state: dict, path=None) -> dict:
    """Write state, ledger and running score atomically."""
    state["paper_only"] = True
    state["sent"] = False
    state["phone_push"] = False
    state["updated_at"] = _iso()
    _atomic_write(Path(path) if path else state_path(),
                  json.dumps(state, indent=1, default=str))
    _write_ledger(state)
    return _write_score(state)


def summary(path=None) -> dict:
    """Read the running score file for the console."""
    p = Path(path) if path else score_path()
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}
