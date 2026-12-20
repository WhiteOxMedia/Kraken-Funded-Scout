"""Room to plug in small-account rules for the $50-$150 and $150-$500 rungs.

The $91 and $250 sleeves cannot clear the fee wall with the main catalog, so
those rungs stay in cash.  A small-account rule that passes can be added to
``paper_plan_loop/small_account_rules.json`` and the loop will test it in the
same walk-forward gate as every other plan.

File format ({"rules": [...]}); each rule is a plan without the fee/desc
fields, which are filled from the sleeve fee table:

    {"id": "91-zec-daily-dip", "sleeve": 91,
     "entry_spec": {"type": "dip", "ma_fast": 24, "ma_slow": 288, "dip_pct": 3.0},
     "exit_type": "target", "target_pct": 3.0, "stop_pct": 4.0,
     "hold_bars": 288, "tide": "none", "alloc_frac": 0.9,
     "desc": "ZEC daily 3% dip (paper test on Rocky)"}

Invalid rules are skipped and reported in the optional errors list.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config as C
from .plans import TIDES

ENTRY_TYPES = {"mom", "dip", "breakout", "breakout_flat", "trend", "above_ma",
               "drop", "mom_flat"}
SMALL_SLEEVES = (91, 250)


def plugin_path() -> Path:
    return Path(C.PAPER_SMALL_RULES)


def ensure_plugin_file(path=None) -> Path:
    """Create the empty plug-in file with a short note when it is missing."""
    p = Path(path or plugin_path())
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({
            "note": ("Plug small-account rules here when they pass the gate. "
                     "Empty now: $91 and $250 rungs stay in cash. "
                     "ZEC daily 3% dip is in paper test on Rocky."),
            "rules": [],
        }, indent=1), encoding="utf-8")
    return p


def validate_small_rule(raw: dict, errors: list[str] | None = None) -> dict | None:
    """Return a normalized plan dict, or None when the rule is not valid."""
    def bad(msg):
        if errors is not None:
            errors.append(f"{raw.get('id', '?') if isinstance(raw, dict) else '?'}: {msg}")
        return None

    if not isinstance(raw, dict):
        return bad("rule is not an object")
    rule_id = str(raw.get("id") or "").strip()
    if not rule_id:
        return bad("missing id")
    try:
        sleeve = int(raw.get("sleeve"))
    except (TypeError, ValueError):
        return bad("sleeve is not a number")
    if sleeve not in SMALL_SLEEVES:
        return bad(f"sleeve {sleeve} is not a small rung sleeve (91 or 250)")
    spec = raw.get("entry_spec")
    if not isinstance(spec, dict) or spec.get("type") not in ENTRY_TYPES:
        return bad(f"entry_spec type must be one of {sorted(ENTRY_TYPES)}")
    exit_type = str(raw.get("exit_type") or "target")
    if exit_type not in ("target", "fade"):
        return bad("exit_type must be target or fade")
    tide = str(raw.get("tide") or "none")
    if tide not in TIDES:
        return bad(f"unknown tide {tide!r}")
    try:
        target = float(raw.get("target_pct") or 0.0)
        stop = float(raw.get("stop_pct"))
        hold = int(raw.get("hold_bars"))
        alloc = float(raw.get("alloc_frac", 0.9))
    except (TypeError, ValueError):
        return bad("target/stop/hold/alloc must be numbers")
    if target < 0 or not (0 < stop <= 100) or hold <= 0 or not (0 < alloc <= 1):
        return bad("target/stop/hold/alloc out of range")
    fade_ma = raw.get("fade_ma")
    if exit_type == "fade" and not fade_ma:
        return bad("fade exit needs fade_ma")
    return {
        "id": rule_id,
        "sleeve": sleeve,
        "alloc_frac": alloc,
        "fee_side_pct": float(C.FEE_SIDE_PCT[sleeve]),
        "entry_spec": dict(spec),
        "stop_pct": stop,
        "hold_bars": hold,
        "tide": tide,
        "entry": str(spec.get("type")),
        "entry_desc": str(raw.get("desc") or "small-account rule"),
        "exit_type": exit_type,
        "target_pct": target,
        "fade_ma": int(fade_ma) if fade_ma else None,
        "tide_desc": TIDES[tide],
        "source": "small_account_plugin",
    }


def load_small_rules(path=None, errors: list[str] | None = None) -> list[dict]:
    """Read the plug-in file; missing or bad file returns an empty list."""
    p = Path(path or plugin_path())
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    raw_rules = doc.get("rules") if isinstance(doc, dict) else doc
    if not isinstance(raw_rules, list):
        return []
    out = []
    seen = set()
    for raw in raw_rules:
        rule = validate_small_rule(raw, errors)
        if rule is None:
            continue
        if rule["id"] in seen:
            if errors is not None:
                errors.append(f"{rule['id']}: duplicate id skipped")
            continue
        seen.add(rule["id"])
        out.append(rule)
    return out
