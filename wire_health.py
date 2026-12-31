"""Wire health for the live Scout console, scanner and racer.

Every required input is checked for presence, readability, non-empty content
and freshness.  A gate that reads a dead input returns a neutral value for
that gate only and raises a loud wire alert (log + wire_alerts.jsonl).
Dials and switches are never turned off to hide a dead wire.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("wire-health")
ROOT = Path(__file__).resolve().parent

# (max_age_seconds, kind).  Freshness limits follow each writer's cadence.
REQUIRED_INPUTS = {
    "tide_bar_flips.json": (26 * 3600.0, "flips"),
    "discipline_state.json": (26 * 3600.0, "json_dict"),
    "racer_live_state.json": (15 * 60.0, "racer_state"),
    "artifacts/auto_adjust/telemetry.jsonl": (26 * 3600.0, "jsonl"),
    "overwatch_learning.json": (8 * 86400.0, "json_dict"),
    "overwatch_gate_rules.json": (8 * 86400.0, "gate_rules"),
    "weekly_projection.json": (6 * 3600.0, "json_dict"),
    "plate_cache_state.json": (30 * 60.0, "json_dict"),
    "profit_guard_state.json": (26 * 3600.0, "json_dict"),
}
EXTRA_INPUTS = {
    "hindsight_health.json": (15 * 60.0, "hindsight"),
}
ALERT_FILE = "wire_alerts.jsonl"
_LAST_ALERT: dict[tuple, float] = {}


def _root(root=None) -> Path:
    return Path(root) if root is not None else ROOT


def _now(now=None) -> float:
    return time.time() if now is None else float(now)


def _read_json(path: Path):
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError("empty file")
    return json.loads(raw)


def _age(path: Path, now_ts: float) -> float:
    try:
        return max(0.0, now_ts - path.stat().st_mtime)
    except OSError:
        return 0.0


def _check_one(name: str, max_age_s: float, kind: str, root: Path,
               now_ts: float) -> dict:
    p = root / name
    out = {"name": name, "ok": False, "age_s": None, "reason": "",
           "detail": ""}
    if not p.exists():
        out["reason"] = "missing"
        return out
    if not p.is_file():
        out["reason"] = "not a file"
        return out
    out["age_s"] = round(_age(p, now_ts), 1)
    if out["age_s"] > max_age_s:
        out["reason"] = f"stale {out['age_s']:.0f}s > {max_age_s:.0f}s"
        return out
    try:
        if kind == "jsonl":
            lines = [ln for ln in p.read_text(encoding="utf-8").splitlines()
                     if ln.strip()]
            if not lines:
                out["reason"] = "empty"
                return out
            for ln in lines[-20:]:
                try:
                    obj = json.loads(ln)
                except ValueError:
                    out["reason"] = "unreadable JSONL row"
                    return out
                if not isinstance(obj, dict):
                    out["reason"] = "non-object JSONL row"
                    return out
            out["detail"] = f"{len(lines)} rows"
        else:
            doc = _read_json(p)
            if not isinstance(doc, dict) or not doc:
                out["reason"] = "empty or non-object JSON"
                return out
            if kind == "flips":
                states = [s for s in ("OUT", "FLAT", "RISING") if s in doc]
                if not states:
                    out["reason"] = "no tide states"
                    return out
                st = doc.get("_status")
                if not isinstance(st, dict) or st.get("ok") is not True:
                    out["reason"] = "tide-bar pass status missing or failed"
                    return out
                out["detail"] = f"{len(states)} states"
            elif kind == "racer_state":
                if "open" not in doc or not isinstance(doc.get("open"), list):
                    out["reason"] = "no open list"
                    return out
                out["detail"] = f"{len(doc.get('open') or [])} open"
            elif kind == "gate_rules":
                if not isinstance(doc.get("rules"), dict):
                    out["reason"] = "no rules map"
                    return out
                out["detail"] = f"{len(doc.get('rules') or {})} rules"
            elif kind == "hindsight":
                if doc.get("ok") is not True:
                    out["reason"] = str(doc.get("error") or "not serving")
                    return out
                out["detail"] = str(doc.get("detail") or "serving")
            else:
                out["detail"] = "ok"
        out["ok"] = True
    except Exception as exc:
        out["reason"] = f"unreadable: {exc}"
    return out


def raise_alert(name: str, message: str, gate: str = "",
                root=None, now=None, throttle_s: float = 60.0) -> None:
    """Log loudly and append a JSONL alert; throttled per key."""
    root_p = _root(root)
    ts = _now(now)
    key = (str(name), str(gate), str(message)[:120])
    last = _LAST_ALERT.get(key)
    if last is not None and ts - last < throttle_s:
        return
    _LAST_ALERT[key] = ts
    line = f"WIRE ALERT [{gate or name}] {name}: {message}"
    logger.error(line)
    try:
        p = root_p / ALERT_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": ts, "at": datetime.fromtimestamp(ts, tz=timezone.utc)
               .isoformat(), "name": name, "gate": gate or name,
               "message": str(message)}
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    except Exception:
        pass


def gate_input(name: str, gate: str = "", root=None, now=None,
               max_age_s: float | None = None, kind: str | None = None) -> dict:
    """Read a required gate input.  Dead -> ok False + loud alert."""
    root_p = _root(root)
    spec = REQUIRED_INPUTS.get(name) or EXTRA_INPUTS.get(name)
    if spec is None:
        spec = (26 * 3600.0, "json_dict")
    lim = spec[0] if max_age_s is None else float(max_age_s)
    k = spec[1] if kind is None else kind
    check = _check_one(name, lim, k, root_p, _now(now))
    if not check["ok"]:
        raise_alert(name, check["reason"], gate=gate, root=root_p, now=now)
        return {"ok": False, "value": None, "reason": check["reason"],
                "name": name, "gate": gate or name}
    p = root_p / name
    try:
        if k == "jsonl":
            value = [json.loads(ln) for ln in
                     p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        else:
            value = _read_json(p)
    except Exception as exc:
        raise_alert(name, f"unreadable: {exc}", gate=gate, root=root_p,
                    now=now)
        return {"ok": False, "value": None, "reason": f"unreadable: {exc}",
                "name": name, "gate": gate or name}
    return {"ok": True, "value": value, "reason": "", "name": name,
            "gate": gate or name, "age_s": check.get("age_s")}


def wire_health_check(root=None, now=None, alert: bool = False) -> dict:
    """Check all required wires.  Missing/empty/stale is a loud failure."""
    root_p = _root(root)
    ts = _now(now)
    now_dt = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    inputs = []
    failures = []
    for bucket, required in ((REQUIRED_INPUTS, True), (EXTRA_INPUTS, False)):
        for name, (lim, kind) in bucket.items():
            c = _check_one(name, lim, kind, root_p, ts)
            c["required"] = required
            inputs.append(c)
            if not c["ok"]:
                failures.append(c)
                if alert:
                    raise_alert(name, c["reason"], gate="wire_health",
                                root=root_p, now=ts)
    return {
        "ok": not failures,
        "checked_at": now_dt,
        "checked_ts": ts,
        "inputs": inputs,
        "failures": failures,
        "failed_names": [f["name"] for f in failures],
        "required_count": len(REQUIRED_INPUTS),
        "alerts": [
            {"name": f["name"], "reason": f["reason"]}
            for f in failures
        ],
    }


def read_gate_rules(path=None, now=None, root=None) -> dict:
    """Read overwatch_gate_rules.json; dead -> neutral + loud alert."""
    root_p = _root(root)
    ts = _now(now)
    if path is not None:
        p = Path(path)
        spec_lim, spec_kind = REQUIRED_INPUTS["overwatch_gate_rules.json"]
        check = _check_one(p.name, spec_lim, spec_kind, p.parent, ts)
        if p.name != "overwatch_gate_rules.json":
            check = _check_one(p.name, spec_lim, "json_dict", p.parent, ts)
        if not check["ok"]:
            raise_alert("overwatch_gate_rules.json", check["reason"],
                        gate="gate_rules", root=root_p, now=ts)
            return {"ok": False, "rules": {}, "reason": check["reason"]}
        try:
            doc = _read_json(p)
            rules = doc.get("rules") if isinstance(doc, dict) else None
            if not isinstance(rules, dict):
                raise ValueError("no rules map")
            return {"ok": True, "rules": rules, "reason": "",
                    "updated_at": doc.get("updated_at")}
        except Exception as exc:
            raise_alert("overwatch_gate_rules.json", str(exc),
                        gate="gate_rules", root=root_p, now=ts)
            return {"ok": False, "rules": {}, "reason": str(exc)}
    got = gate_input("overwatch_gate_rules.json", gate="gate_rules",
                     root=root_p, now=ts)
    if not got["ok"]:
        return {"ok": False, "rules": {}, "reason": got["reason"]}
    doc = got["value"] or {}
    return {"ok": True, "rules": dict(doc.get("rules") or {}),
            "reason": "", "updated_at": doc.get("updated_at")}


def gate_rule_tune(now=None, root=None) -> dict:
    """Translate accepted gate rules into a neutral-safe entry bar shift.

    Missing/stale/empty input -> (bar_shift 0.0, neutral) for that gate and a
    loud alert; accepted rules loosen/tighten the entry bar by their own
    bar_delta (or 0.5 pt for climb factor rules).
    """
    got = read_gate_rules(now=now, root=root)
    if not got["ok"]:
        return {"ok": False, "bar_shift": 0.0, "size_mult": 1.0,
                "rules": {}, "reason": got["reason"]}
    bar_shift = 0.0
    applied = []
    for gate, rule in sorted((got["rules"] or {}).items()):
        if not isinstance(rule, dict):
            continue
        action = str(rule.get("action") or "").strip().lower()
        if action not in ("loosen", "tighten"):
            continue
        try:
            bd = rule.get("bar_delta")
            step = abs(float(bd)) if bd is not None else 0.5
        except (TypeError, ValueError):
            step = 0.5
        if step <= 0:
            step = 0.5
        delta = -step if action == "loosen" else step
        bar_shift += delta
        applied.append({"gate": gate, "action": action,
                        "bar_shift": round(delta, 3)})
    return {"ok": True, "bar_shift": round(bar_shift, 3),
            "size_mult": 1.0, "rules": got["rules"], "applied": applied,
            "reason": ""}
