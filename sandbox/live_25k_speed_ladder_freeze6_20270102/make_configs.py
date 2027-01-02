"""Build per-row settings files from the tagged live console_tier_settings.json.

Only the $25k crash-bid ticket, target and hold (and the matching sizing slot
dollars) change.  Every other setting is a value copy of the tagged live $25k
block and the other tiers.

The 12 base configs are ticket $6,000 / $7,500 / $10,000 / $12,500 x goal
+2% / +3% / +4% at hold 240 minutes.  The hold-480 configs are added for the
11 base rows that beat the live shape on median days to pass (the live shape
median is 547.69 days; $12,500 / +4% passed 0 starts so it is not included).
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
LIVE = ROOT / "console_tier_settings.json"
CFG_DIR = BASE / "configs"
TICKETS = (6000, 7500, 10000, 12500)
GOALS = (2, 3, 4)


def make(ticket, goal, hold):
    doc = json.loads(LIVE.read_text(encoding="utf-8"))
    blk = doc["blocks"]["25k"]
    blk["crash_bid"]["ticket_usd"] = float(ticket)
    blk["crash_bid"]["target_pct"] = float(goal)
    blk["crash_bid"]["hold_min"] = int(hold)
    blk["sizing"]["slot_usd"] = float(ticket)
    blk["sizing"]["money_cap_usd"] = float(ticket) * float(blk["sizing"]["slots"])
    name = f"t{int(ticket)}_g{int(goal)}_h{int(hold)}.json"
    CFG_DIR.mkdir(parents=True, exist_ok=True)
    out = CFG_DIR / name
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return name


def main():
    names = []
    for ticket in TICKETS:
        for goal in GOALS:
            names.append(make(ticket, goal, 240))
    for ticket in TICKETS:
        for goal in GOALS:
            if (ticket, goal) == (12500, 4):
                continue
            names.append(make(ticket, goal, 480))
    print("\n".join(names))


if __name__ == "__main__":
    main()
