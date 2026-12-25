"""One-shot: apply the approved rank 1 entry/exit rule to the live Scout rule.

Live rule source of truth = racer_config.json active_setting (kraken_scout,
mirrored to scout_sandbox for the Scout console).  New pushes only: open
positions keep the setting they were opened with.  Never touches the bot,
the paper books, the racer simulator or the contest balance.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

WS = Path("C:/Users/birds/Workspace")
LIVE_CFG = WS / "kraken_scout" / "racer_config.json"
SANDBOX_CFG = WS / "scout_sandbox" / "racer_config.json"
LIVE_STATE = WS / "kraken_scout" / "racer_live_state.json"

NEW_PARAMS = {
    "mins": 24,
    "mv": 0.02601,
}
NEW_FILTERS = {
    "avg_1h": "above",
    "trend_5m": "down",
    "spread_cap_pct": 2.5,
    "cooldown_min": 14,
    "hour_start": 0,
    "hour_len": 24,
}
NEW_GOAL = 0.03022
NEW_STOP = 0.02671
NEW_HOLD = 1127


def setting_hash(setting: dict) -> str:
    raw = json.dumps(setting or {}, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def write_atomic(path: Path, doc: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    live = json.loads(LIVE_CFG.read_text(encoding="utf-8"))
    box = json.loads(SANDBOX_CFG.read_text(encoding="utf-8"))
    old = copy.deepcopy(live["active_setting"])
    if old != box["active_setting"]:
        raise SystemExit("refusing: live and sandbox active_setting differ")
    new = copy.deepcopy(old)
    new["family"] = "thrust"
    new["params"] = copy.deepcopy(NEW_PARAMS)
    new.pop("filters", None)
    new["filters"] = copy.deepcopy(NEW_FILTERS)
    new["goal"] = NEW_GOAL
    new["stop"] = NEW_STOP
    new["hold"] = NEW_HOLD
    new["partial"] = "none"
    new["ladder"] = "none"
    new_hash = setting_hash(new)
    now = datetime.now(timezone.utc).isoformat()
    reason = (
        "Owner instruction 2026-12-24 (Anthony approved go live): apply the "
        "rank 1 contest setting to the live contest Scout rule — entry "
        "momentum >= 2.601% over 24 min, price above 1h average, 5m trend "
        "down, spread <= 2.50%, same-coin cooldown 14 min, all hours; exit "
        "goal +3.022%, stop -2.671%, hold 1127 min; 54 contest pairs from "
        "config.py. New pushes only; open pushes keep their own goal, stop "
        "and hold."
    )
    changes = [
        {"field": "params", "from": old.get("params"), "to": new.get("params")},
        {"field": "filters", "from": old.get("filters"), "to": new.get("filters")},
        {"field": "goal", "from": old.get("goal"), "to": new.get("goal")},
        {"field": "stop", "from": old.get("stop"), "to": new.get("stop")},
        {"field": "hold", "from": old.get("hold"), "to": new.get("hold")},
    ]
    for cfg in (live, box):
        cfg["active_setting"] = copy.deepcopy(new)
        lock = dict(cfg.get("live_rule_lock") or {})
        lock["setting_sha256"] = new_hash
        lock["at"] = now
        lock["reason"] = reason
        cfg["live_rule_lock"] = lock
        cfg["last_change"] = {
            "at": now,
            "by": "owner_instruction_2026_12_24",
            "reason": reason,
            "changes": changes,
        }
    write_atomic(SANDBOX_CFG, box)
    write_atomic(LIVE_CFG, live)
    for path in (SANDBOX_CFG, LIVE_CFG):
        got = json.loads(path.read_text(encoding="utf-8"))
        assert got["active_setting"] == new, path
        assert setting_hash(got["active_setting"]) == new_hash, path
        assert got["live_rule_lock"]["setting_sha256"] == new_hash, path
        assert got["live_rule_lock"]["locked"] is False, path
        print(f"OK {path} hash={new_hash[:12]} "
              f"mv={got['active_setting']['params']['mv']} "
              f"goal={got['active_setting']['goal']} "
              f"stop={got['active_setting']['stop']} "
              f"hold={got['active_setting']['hold']}")

    state = json.loads(LIVE_STATE.read_text(encoding="utf-8"))
    for pos in state.get("open") or []:
        snap = pos.get("setting") or {}
        print(f"OPEN {pos.get('pair')} {pos.get('trade_id')} keeps "
              f"goal={snap.get('goal')} stop={snap.get('stop')} "
              f"hold={snap.get('hold')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
