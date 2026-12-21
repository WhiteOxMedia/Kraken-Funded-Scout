"""Anthony's growth ladder: balance rungs with plans and a no-flap buffer.

Rungs:
  $50-$150      -> sleeve $91 loop plan (or small-account rule); cash if none
  $150-$500     -> sleeve $250 loop plan (or small-account rule); cash if none
  $500-$1,000   -> sleeve $1,000 loop plan
  $1,000-$10,000-> Scout's own live plan for the 1k tier
  $10,000-$25k  -> Scout's live plan for the 10k tier
  $25,000-$100k -> Scout's live plan for the 25k tier
  $100,000+     -> Scout's live plan for the 100k tier

Move up one rung when the realized balance crosses the rung TOP with the
buffer (top * (1 + buffer)).  Move down one rung when it falls below the rung
BOTTOM with the buffer (bottom * (1 - buffer)).  Inside that band the rung
stays put, so the balance cannot flap at a line.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config as C

RUNG_DEFS = (
    {"id": "rung_50_150", "label": "$50-$150", "low": 50.0, "high": 150.0,
     "kind": "loop", "sleeve": 91},
    {"id": "rung_150_500", "label": "$150-$500", "low": 150.0, "high": 500.0,
     "kind": "loop", "sleeve": 250},
    {"id": "rung_500_1000", "label": "$500-$1,000", "low": 500.0, "high": 1000.0,
     "kind": "loop", "sleeve": 1000},
    {"id": "scout_1k", "label": "$1,000-$10,000", "low": 1000.0, "high": 10000.0,
     "kind": "scout", "tier": "1k"},
    {"id": "scout_10k", "label": "$10,000-$25,000", "low": 10000.0, "high": 25000.0,
     "kind": "scout", "tier": "10k"},
    {"id": "scout_25k", "label": "$25,000-$100,000", "low": 25000.0, "high": 100000.0,
     "kind": "scout", "tier": "25k"},
    {"id": "scout_100k", "label": "$100,000+", "low": 100000.0, "high": None,
     "kind": "scout", "tier": "100k"},
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_scout_plans(path=None) -> dict:
    """Read Scout's own live plan (racer_config.json active_setting + tiers)."""
    p = Path(path or C.SCOUT_CONFIG)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    active = doc.get("active_setting") if isinstance(doc, dict) else None
    tiers = doc.get("tiers") if isinstance(doc, dict) else None
    if not isinstance(active, dict):
        return {}
    if not isinstance(tiers, dict):
        tiers = {}
    out = {}
    for tier in ("1k", "10k", "25k", "100k"):
        t = tiers.get(tier) if isinstance(tiers.get(tier), dict) else {}
        rec = {
            "kind": "scout",
            "plan_id": f"scout-{tier}",
            "tier": tier,
            "family": active.get("family"),
            "params": active.get("params"),
            "goal": active.get("goal"),
            "stop": active.get("stop"),
            "trail": active.get("trail"),
            "hold": active.get("hold"),
            "partial": active.get("partial"),
            "ladder": active.get("ladder"),
            "risk_mode": active.get("risk_mode"),
            "risk_value": active.get("risk_value"),
            "gate": active.get("gate"),
            "floor_lock": active.get("floor_lock"),
            "no_rotate": active.get("no_rotate"),
            "setting_push_usd": active.get("push_usd"),
            "tier_start": t.get("start"),
            "tier_target": t.get("target"),
            "tier_floor": t.get("floor"),
            "slots": t.get("slots"),
            "slot_usd": t.get("slot_usd"),
            "push_usd": t.get("push_usd"),
            "depth_usd": t.get("depth_usd"),
            "source": "racer_config.json active_setting + tiers",
        }
        out[tier] = rec
    return out


def build_rungs(state: dict | None = None, scout_plans: dict | None = None) -> list[dict]:
    """Rung table: loop rungs carry the current sleeve champion (or cash)."""
    if scout_plans is None:
        scout_plans = load_scout_plans()
    sleeves = (state or {}).get("sleeves") or {}
    out = []
    for d in RUNG_DEFS:
        r = dict(d)
        if d["kind"] == "loop":
            sleeve = d["sleeve"]
            sl = sleeves.get(str(sleeve)) or {}
            ch = sl.get("champion")
            plan = ch.get("plan") if isinstance(ch, dict) else None
            if plan:
                r["status"] = "plan"
                r["plan_id"] = plan.get("id")
                r["plan"] = {
                    "rule": plan.get("entry"),
                    "entry": plan.get("entry_desc"),
                    "tide": plan.get("tide"),
                    "tide_switch": plan.get("tide_desc"),
                    "exit": plan.get("exit_type"),
                    "target_pct": plan.get("target_pct"),
                    "stop_pct": plan.get("stop_pct"),
                    "hold_bars": plan.get("hold_bars"),
                    "alloc_frac": plan.get("alloc_frac"),
                    "source": plan.get("source", "loop_catalog"),
                }
            else:
                r["status"] = "cash"
                r["plan_id"] = None
                r["plan"] = None
                r["note"] = "in cash: no plan passes the unseen gate at this fee"
        else:
            sp = scout_plans.get(d["tier"])
            if sp:
                r["status"] = "scout"
                r["plan_id"] = sp["plan_id"]
                r["plan"] = sp
            else:
                r["status"] = "scout_unconfigured"
                r["plan_id"] = None
                r["plan"] = None
                r["note"] = "racer_config.json not readable"
        out.append(r)
    return out


def initial_rung_id(rungs: list[dict], balance: float) -> str:
    for r in rungs:
        hi = r["high"]
        if balance >= float(r["low"]) and (hi is None or balance < float(hi)):
            return r["id"]
    if balance < float(rungs[0]["low"]):
        return rungs[0]["id"]
    return rungs[-1]["id"]


def check_rung_change(rungs: list[dict], current_id: str, balance: float,
                      buffer_frac: float | None = None) -> tuple[str, list[dict]]:
    """Return (new_rung_id, steps).  Steps are one-rung moves with the numbers."""
    buf = C.LADDER_BUFFER_FRAC if buffer_frac is None else float(buffer_frac)
    ids = [r["id"] for r in rungs]
    if current_id not in ids:
        return initial_rung_id(rungs, balance), []
    i = ids.index(current_id)
    steps: list[dict] = []
    # Up: realized balance crosses the rung top with the buffer.
    while i < len(rungs) - 1 and rungs[i]["high"] is not None:
        top = float(rungs[i]["high"])
        need = top * (1.0 + buf)
        if balance >= need:
            steps.append({"from": ids[i], "to": ids[i + 1], "direction": "up",
                          "boundary": top, "need": round(need, 2),
                          "balance": round(float(balance), 2)})
            i += 1
        else:
            break
    # Down: realized balance falls below the rung bottom with the buffer.
    while i > 0:
        bottom = float(rungs[i]["low"])
        need = bottom * (1.0 - buf)
        if balance < need:
            steps.append({"from": ids[i], "to": ids[i - 1], "direction": "down",
                          "boundary": bottom, "need": round(need, 2),
                          "balance": round(float(balance), 2)})
            i -= 1
        else:
            break
    return ids[i], steps


def _plan_summary(rung: dict | None) -> tuple[str | None, str]:
    if not rung:
        return None, "unknown"
    return rung.get("plan_id"), str(rung.get("status"))


def step_ladder(state: dict, realized_balance: float, mode: str = "paper",
                scout_plans: dict | None = None, log_fn=None) -> list[dict]:
    """Check the ladder against a realized balance and log every rung change."""
    rungs = build_rungs(state, scout_plans)
    by_id = {r["id"]: r for r in rungs}
    lad = state.setdefault("ladder", {})
    if not lad.get("rung"):
        start_bal = float(lad.get("balance", realized_balance))
        lad["rung"] = initial_rung_id(rungs, start_bal)
        lad["balance"] = round(start_bal, 6)
        lad["last_realized"] = round(start_bal, 6)
        lad["since"] = _now()
        lad["buffer_frac"] = C.LADDER_BUFFER_FRAC
        lad["start_balance"] = C.LADDER_START_BALANCE
        return []
    old_id = lad["rung"]
    new_id, steps = check_rung_change(rungs, old_id, float(realized_balance))
    entries = []
    for st in steps:
        from_r = by_id.get(st["from"]) or {}
        to_r = by_id.get(st["to"]) or {}
        from_plan, from_status = _plan_summary(from_r)
        to_plan, to_status = _plan_summary(to_r)
        buf_pct = C.LADDER_BUFFER_FRAC * 100.0
        if st["direction"] == "up":
            action = "rung_up"
            reason = (f"realized balance ${st['balance']:.2f} crossed the "
                      f"${st['boundary']:.0f} rung top with the {buf_pct:.1f}% buffer "
                      f"(need >= ${st['need']:.2f})")
        else:
            action = "rung_down"
            reason = (f"realized balance ${st['balance']:.2f} fell below the "
                      f"${st['boundary']:.0f} rung bottom with the {buf_pct:.1f}% buffer "
                      f"(need < ${st['need']:.2f})")
        entry = {
            "mode": mode,
            "action": action,
            "sleeve": to_r.get("sleeve"),
            "plan_id": to_plan,
            "from_plan_id": from_plan,
            "rung": st["to"],
            "from_rung": st["from"],
            "reason": reason,
            "numbers": {
                "realized_balance": st["balance"],
                "boundary": st["boundary"],
                "buffer_frac": C.LADDER_BUFFER_FRAC,
                "need": st["need"],
                "from_status": from_status,
                "to_status": to_status,
                "from_plan_id": from_plan,
                "to_plan_id": to_plan,
            },
        }
        if log_fn is not None:
            entry = log_fn(entry)
        entries.append(entry)
    lad["rung"] = new_id
    lad["last_realized"] = round(float(realized_balance), 6)
    lad["buffer_frac"] = C.LADDER_BUFFER_FRAC
    if steps:
        # The realized balance at the crossing becomes the new rung's base.
        lad["balance"] = round(float(realized_balance), 6)
        lad["since"] = _now()
    return entries


def ladder_table(rungs: list[dict] | None = None, state: dict | None = None) -> list[dict]:
    """Compact rung table for settings and status output."""
    if rungs is None:
        rungs = build_rungs(state)
    out = []
    for r in rungs:
        row = {
            "id": r["id"],
            "label": r["label"],
            "low": r["low"],
            "high": r["high"],
            "kind": r["kind"],
            "sleeve": r.get("sleeve"),
            "tier": r.get("tier"),
            "status": r.get("status"),
            "plan_id": r.get("plan_id"),
        }
        if r["kind"] == "scout" and r.get("plan"):
            sp = r["plan"]
            row["scout"] = {
                "family": sp.get("family"), "params": sp.get("params"),
                "goal": sp.get("goal"), "stop": sp.get("stop"),
                "hold": sp.get("hold"), "risk_mode": sp.get("risk_mode"),
                "risk_value": sp.get("risk_value"), "partial": sp.get("partial"),
                "ladder": sp.get("ladder"), "tier_start": sp.get("tier_start"),
                "tier_target": sp.get("tier_target"),
                "tier_floor": sp.get("tier_floor"), "slots": sp.get("slots"),
                "slot_usd": sp.get("slot_usd"), "push_usd": sp.get("push_usd"),
            }
        elif r["kind"] == "loop" and r.get("plan"):
            row["plan"] = r["plan"]
        elif r.get("note"):
            row["note"] = r["note"]
        out.append(row)
    return out
