"""Apply owner-approved candidate ID 71 as the live rule (Dec 16).

Sets active_setting.goal = 0.008 and updates live_rule_lock.setting_sha256
to match.  Keeps the rule locked.  Writes both the Overwatch-owned sandbox
config and the live kraken_scout config atomically, and verifies they agree.
Never sends pushes and never touches the $100 bot.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

SANDBOX_CFG = Path(__file__).resolve().parent / "racer_config.json"
LIVE_CFG = Path(__file__).resolve().parents[1] / "sandbox" / "racer_config.json"
LIVE_CFG = Path("C:/Users/owner/Workspace/kraken_scout/racer_config.json")


def setting_hash(setting: dict) -> str:
    raw = json.dumps(setting or {}, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def write_atomic(path: Path, cfg: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    sandbox = json.loads(SANDBOX_CFG.read_text(encoding="utf-8"))
    live = json.loads(LIVE_CFG.read_text(encoding="utf-8"))
    old = copy.deepcopy(sandbox["active_setting"])
    lock = sandbox.get("live_rule_lock") or {}
    old_hash = setting_hash(old)
    if lock.get("setting_sha256") != old_hash:
        raise SystemExit(
            f"refusing: lock hash {lock.get('setting_sha256')} does not match "
            f"current active_setting hash {old_hash}")
    if old.get("goal") is not None:
        raise SystemExit(f"refusing: current goal is {old.get('goal')!r}, expected null")
    new = copy.deepcopy(old)
    new["goal"] = 0.008
    new_hash = setting_hash(new)
    now = datetime.now(timezone.utc).isoformat()
    reason = ("owner approved candidate ID 71 live with raw live entry "
              "timing: thrust 24m +2.5%, fixed +0.8% goal, stop 5%, hold 720 "
              "min, half1 + 3step, risk percent 5%, no gate, no_rotate, all 13 "
              "coins. Do not change active_setting again without asking him.")
    for cfg in (sandbox, live):
        cfg["active_setting"] = copy.deepcopy(new)
        cfg["live_rule_lock"] = {
            "locked": True,
            "by": "owner",
            "at": now,
            "reason": reason,
            "setting_sha256": new_hash,
        }
        cfg["last_change"] = {
            "at": now,
            "by": "owner_approved_live_switch",
            "reason": reason,
            "changes": [{
                "field": "active_setting",
                "from": old,
                "to": copy.deepcopy(new),
            }],
        }
    write_atomic(SANDBOX_CFG, sandbox)
    write_atomic(LIVE_CFG, live)
    for path in (SANDBOX_CFG, LIVE_CFG):
        check = json.loads(path.read_text(encoding="utf-8"))
        got = setting_hash(check["active_setting"])
        assert got == new_hash, (path, got, new_hash)
        assert check["live_rule_lock"]["locked"] is True, path
        assert check["live_rule_lock"]["setting_sha256"] == new_hash, path
        assert check["active_setting"]["goal"] == 0.008, path
        print(f"OK {path} hash={got} locked={check['live_rule_lock']['locked']} "
              f"goal={check['active_setting']['goal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
