"""h_refusals.py — what H saw, what it refused, and why (Dec 13).

Reads H's own event log and state, and writes a short note for the next day:

  * set-ups seen (every set-up that reached a skip or an entry);
  * how many it refused, by reason, per coin and per hour;
  * whether any trade opened.

The book writes one event per set-up: `skip_depth` (the gate refused it, with
the capacity and the window), `skip_cost`, `skip_rise`, `skip_late`,
`skip_setup`, or `entry`. Nothing here writes to the book.

Usage: python h_refusals.py [--hours 24] [--write]
"""
import argparse
import collections
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVENTS = ROOT / "paper_h.jsonl"
STATE = ROOT / "paper_h_state.json"
NOTE = ROOT / "logs" / "h_day_note.txt"

WHY = {
    "skip_depth": "the depth gate refused it",
    "skip_cost": "the round trip was too dear",
    "skip_rise": "the price did not rise before the push",
    "skip_late": "the bar was too old",
    "skip_setup": "the clock ended it before a push",
    "skip_coin_busy": "the coin already held a trade",
}


def load_events():
    out = []
    try:
        for line in EVENTS.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("event"):
                out.append(e)
    except OSError:
        pass
    return out


def hour_of(e):
    t = e.get("at") or e.get("ts")
    if isinstance(t, str):                  # the book stamps an ISO string
        try:
            return datetime.fromisoformat(t).strftime("%m-%d %H:00")
        except ValueError:
            return "?"
    try:
        return datetime.fromtimestamp(float(t)).strftime("%m-%d %H:00")
    except (TypeError, ValueError, OSError):
        return "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24.0)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    events = load_events()
    notes = []
    if not events:
        notes.append("H: no set-up has reached the book yet, so there is "
                     "nothing to refuse and no trade to report.")
    else:
        setups = [e for e in events if str(e["event"]).startswith("skip")
                  or e["event"] == "entry"]
        entries = [e for e in events if e["event"] == "entry"]
        by_why = collections.Counter(e["event"] for e in setups)
        by_coin = collections.Counter(e.get("pair", "?") for e in setups)
        by_hour = collections.Counter(hour_of(e) for e in setups)
        notes.append(f"H: {len(setups)} set-up(s) seen, {len(entries)} trade(s) "
                     f"opened, {len(setups) - len(entries)} refused.")
        notes.append("")
        notes.append("by reason:")
        for k, v in by_why.most_common():
            notes.append(f"  {v:>4}  {WHY.get(k, k)}")
        notes.append("")
        notes.append("by coin:")
        for k, v in by_coin.most_common():
            notes.append(f"  {v:>4}  {k}")
        notes.append("")
        notes.append("by hour:")
        for h, v in sorted(by_hour.items()):
            notes.append(f"  {h}  {v:>4}")
        depth = [e for e in events if e["event"] == "skip_depth"]
        if depth:
            notes.append("")
            notes.append("depth refusals, last 10:")
            for e in depth[-10:]:
                notes.append(f"  {e.get('pair')} order ${e.get('order_usd')} "
                             f"capacity ${e.get('capacity_usd')} "
                             f"({e.get('window_min')}-min {e.get('window_stat')}, "
                             f"safety {e.get('safety')})")

    try:
        s = json.loads(STATE.read_text(encoding="utf-8"))
        notes.append("")
        notes.append(f"state: {len(s.get('record') or [])} closed trade(s), "
                     f"open={'yes' if s.get('open') else 'no'}, "
                     f"balance ${float(s.get('balance') or 0):,.2f}")
        if s.get("open"):
            o = s["open"]
            notes.append(f"  open: {o.get('pair')} entry {o.get('entry')} "
                         f"pushed={o.get('pushed')}")
    except (OSError, ValueError):
        notes.append("state: not readable")

    text = "\n".join(notes) + "\n"
    print(text)
    if a.write:
        NOTE.parent.mkdir(parents=True, exist_ok=True)
        NOTE.write_text(text, encoding="utf-8")
        print(f"wrote {NOTE}")


if __name__ == "__main__":
    main()
