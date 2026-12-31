"""THE KNOB REGISTRY AND THE PER-TRADE KNOB LOG (live + twin, Dec 31 2026).

One place that says what every knob is, its hard min/max and its max step
per update, plus the before/after snapshot the per-trade log records.

Every learner calls enforce_step() before it writes a knob, so no single
update can jump a knob further than its step, or past its rails. The
switches (plate dials) are recorded too, and stay ON.

The state files are resolved through the same env overrides the twin and
rule71 set (SCOUT_OVERWATCH_STATE, SCOUT_PROFIT_GUARD_STATE, ...), so a
sandboxed process logs the sandboxed knobs, never the live file.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# name -> hard rails and the largest move ONE update may make.
KNOB_LIMITS = {
    "overwatch.confidence_bias_points": {"min": -5.0, "max": 5.0, "max_step": 1.0},
    "overwatch.goal_bias_pct": {"min": -0.50, "max": 0.50, "max_step": 0.05},
    "overwatch.size_mult": {"min": 0.50, "max": 1.50, "max_step": 0.10},
    "profit_guard.factor": {"min": 0.5, "max": 2.0, "max_step": 0.10},
    "meta.sal_adjust": {"min": 0.5, "max": 1.25, "max_step": 0.20},
    "meta.discipline_penalty_extra": {"min": 0.0, "max": 3.0, "max_step": 0.50},
    "discipline.weight.missed": {"min": 0.25, "max": 2.5, "max_step": 0.25},
    "discipline.weight.giveback": {"min": 0.25, "max": 2.5, "max_step": 0.25},
    "discipline.weight.missed_exit": {"min": 0.25, "max": 2.5, "max_step": 0.25},
    "discipline.weight.early_exit": {"min": 0.25, "max": 2.5, "max_step": 0.25},
    "discipline.weight.system_burial": {"min": 0.25, "max": 2.5, "max_step": 0.25},
    # the guard's cooldown reset zeroes the streak (a reset, not a step)
    "survival_guard.loss_streak": {"min": 0, "max": 99, "max_step": 1,
                                     "reset_ok": True},
    "survival_guard.paused": {"min": 0, "max": 1, "max_step": 1},
}

_DISC_DEFAULT_WEIGHTS = {
    "missed": 1.0, "giveback": 0.9, "missed_exit": 1.25,
    "early_exit": 0.5, "system_burial": 1.0,
}


def _path(env_name: str, default_name: str) -> Path:
    value = os.environ.get(env_name)
    return Path(value) if value else (ROOT / default_name)


def _read(path: Path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _num(value, default):
    try:
        if value is None or isinstance(value, bool):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def limits_for(name: str) -> dict | None:
    """Rails + max step for a knob name (None = unknown knob, no clamp)."""
    if name in KNOB_LIMITS:
        return KNOB_LIMITS[name]
    if name.startswith("gate_rule.") and name.endswith(".bar_delta"):
        return {"min": -5.0, "max": 5.0, "max_step": 2.0}
    if name.startswith("gate_rule.") and name.endswith(".factor"):
        return {"min": 0.5, "max": 1.5, "max_step": 0.10}
    if name.startswith("switch."):
        return {"min": 1, "max": 1, "max_step": 0}
    return None


def enforce_step(name: str, before, proposed):
    """Clamp one update to its max step and its hard rails."""
    lim = limits_for(name)
    if lim is None:
        return proposed
    b = float(before or 0.0)
    try:
        p = float(proposed)
    except (TypeError, ValueError):
        p = b
    if name.startswith("switch."):
        # every dial stays ON: never allow a switch to move to False
        return int(1) if (b or lim["min"]) else int(0)
    step = float(lim["max_step"])
    if step > 0:
        p = max(b - step, min(b + step, p))
    p = max(float(lim["min"]), min(float(lim["max"]), p))
    if isinstance(before, int) and not isinstance(before, bool):
        return int(round(p))
    return round(p, 6)


def snapshot() -> dict:
    """Every knob, dial and switch as it stands in the resolved state files."""
    out: dict = {}
    ow = _read(_path("SCOUT_OVERWATCH_STATE", "overwatch_state.json"))
    out["overwatch.confidence_bias_points"] = _num(
        ow.get("confidence_bias_points"), 0.0)
    out["overwatch.goal_bias_pct"] = _num(ow.get("goal_bias_pct"), 0.0)
    out["overwatch.size_mult"] = _num(ow.get("size_mult"), 1.0)
    pg = _read(_path("SCOUT_PROFIT_GUARD_STATE", "profit_guard_state.json"))
    out["profit_guard.factor"] = _num(pg.get("factor"), 1.0)
    ml = _read(_path("SCOUT_META_STATE", "meta_layers_state.json"))
    out["meta.sal_adjust"] = _num(ml.get("sal_adjust"), 1.0)
    out["meta.discipline_penalty_extra"] = _num(
        ml.get("discipline_penalty_extra"), 0.0)
    ds = _read(_path("SCOUT_DISCIPLINE_STATE", "discipline_state.json"))
    w = ds.get("weights") if isinstance(ds.get("weights"), dict) else {}
    for key, dflt in _DISC_DEFAULT_WEIGHTS.items():
        out[f"discipline.weight.{key}"] = _num(w.get(key), dflt)
    sg = _read(_path("SCOUT_SURVIVAL_GUARD_STATE", "survival_guard_state.json"))
    out["survival_guard.loss_streak"] = int(_num(sg.get("loss_streak"), 0))
    out["survival_guard.paused"] = 1 if sg.get("paused_until") else 0
    gr = _read(_path("SCOUT_GATE_RULES", "overwatch_gate_rules.json"))
    rules = gr.get("rules") if isinstance(gr.get("rules"), dict) else {}
    for gate, rule in sorted(rules.items()):
        if not isinstance(rule, dict):
            continue
        for field in ("bar_delta", "factor"):
            if rule.get(field) is not None:
                out[f"gate_rule.{gate}.{field}"] = _num(rule.get(field), 0.0)
    try:
        import plate_wiring as pw
        states = pw.dial_states() or {}
        for key in sorted(states):
            out[f"switch.{key}"] = 1 if states.get(key) else 0
    except Exception:
        pass
    return out


def _diff(before: dict, after: dict, learner: str) -> dict:
    changed = {}
    for key in sorted(set(before) | set(after)):
        b = before.get(key)
        a = after.get(key)
        if b != a:
            changed[key] = {"from": b, "to": a, "moved_by": learner}
    return changed


def log_trade(trade_id: str, result: dict | None, before: dict, after: dict,
              stages: list | None = None, source: str = "live",
              path: Path | str | None = None) -> dict:
    """Append one per-trade knob row: before, after, and who moved what."""
    stages = stages or []
    changed: dict = {}
    for name, b, a in stages:
        changed.update(_diff(b or {}, a or {}, str(name)))
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": str(source),
        "trade_id": str(trade_id or ""),
        "result": dict(result or {}),
        "before": before,
        "after": after,
        "changed": changed,
        "learners": [str(name) for name, _b, _a in stages],
    }
    target = Path(path) if path else _path("SCOUT_KNOB_LOG", "knob_log.jsonl")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, separators=(",", ":"), default=str) + "\n")
    except OSError:
        pass
    return row


def limit_violations(before: dict, after: dict, stages: list | None = None) -> list:
    """Every knob move in the staged snapshots that broke its step/rails."""
    out = []
    stages = stages or []
    for name, b, a in stages:
        for key, row in _diff(b or {}, a or {}, str(name)).items():
            lim = limits_for(key)
            if lim is None:
                continue
            old, new = row["from"], row["to"]
            try:
                if old is None or new is None:
                    continue
                if (abs(float(new) - float(old)) > float(lim["max_step"]) + 1e-6
                        and not (lim.get("reset_ok") and float(new) == 0.0
                                 and float(lim["min"]) == 0.0)):
                    out.append({"knob": key, "from": old, "to": new,
                                "learner": str(name), "why": "max_step"})
                if not (float(lim["min"]) - 1e-6 <= float(new)
                        <= float(lim["max"]) + 1e-6):
                    out.append({"knob": key, "from": old, "to": new,
                                "learner": str(name), "why": "rails"})
            except (TypeError, ValueError):
                continue
    return out
