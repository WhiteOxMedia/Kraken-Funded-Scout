"""One-shot: apply the tested exit winner to the live Scout rule (Dec 24, 2026).

Live rule source of truth = racer_config.json active_setting (kraken_scout,
mirrored to scout_sandbox for the Scout console).  New pushes only: open
positions keep the setting they were opened with (backfilled onto the two
open state rows).  Never touches the bot, the contest ledger or push snapshots.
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
PAPER_STATE = WS / "kraken_scout" / "paper_forward" / "rule71" / "racer_state.json"
LEDGER = WS / "kraken_scout" / "scout_trade_ledger.jsonl"
ZEC_PUSH_ID = "e-1798095634201-6da2817f"


def setting_hash(setting: dict) -> str:
    raw = json.dumps(setting or {}, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def write_atomic(path: Path, doc: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def zec_row_hash() -> str:
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("push_id") == ZEC_PUSH_ID:
            return hashlib.sha256(
                json.dumps(row, sort_keys=True).encode("utf-8")).hexdigest()
    return ""


def main() -> int:
    live = json.loads(LIVE_CFG.read_text(encoding="utf-8"))
    box = json.loads(SANDBOX_CFG.read_text(encoding="utf-8"))
    old = copy.deepcopy(live["active_setting"])
    if old != box["active_setting"]:
        raise SystemExit("refusing: live and sandbox active_setting differ")
    new = copy.deepcopy(old)
    new["goal"] = 0.02
    new["stop"] = 0.015
    new["hold"] = 180
    new["partial"] = "none"
    new["ladder"] = "none"
    new_hash = setting_hash(new)
    now = datetime.now(timezone.utc).isoformat()
    reason = ("Owner instruction 2026-12-24: apply the tested exit winner to "
              "the live contest Scout rule — goal +2.00%, stop -1.50%, hold "
              "180 min (24 of 72 contest starts vs 9 for the old exit), "
              "half/ladder steps off, entry unchanged. New pushes only; open "
              "pushes keep their own goal, stop and hold.")
    changes = [{"field": k, "from": old.get(k), "to": new.get(k)}
               for k in ("goal", "stop", "hold", "partial", "ladder")]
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
        print(f"OK {path} hash={new_hash[:12]} goal={got['active_setting']['goal']} "
              f"stop={got['active_setting']['stop']} hold={got['active_setting']['hold']} "
              f"partial={got['active_setting']['partial']} ladder={got['active_setting']['ladder']}")

    # Backfill the entry-time setting onto open positions (rule 1: open pushes
    # keep their own goal, stop and hold).  Nothing else in the state changes.
    for path in (LIVE_STATE, PAPER_STATE):
        doc = json.loads(path.read_text(encoding="utf-8"))
        n = 0
        for pos in doc.get("open") or []:
            if not isinstance(pos.get("setting"), dict) or not pos.get("setting"):
                pos["setting"] = copy.deepcopy(old)
                n += 1
        if n:
            write_atomic(path, doc)
        print(f"BACKFILL {path}: {n} open position(s) got the old setting "
              f"goal={old['goal']} stop={old['stop']} hold={old['hold']}")
    print("ZEC open push row sha256:", zec_row_hash())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
