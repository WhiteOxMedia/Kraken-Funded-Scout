"""Item 10: all 18 plate dials print with state and why; all stay ON."""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import plate_wiring as pw

FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    check("10.1 exactly 18 dials are defined", len(pw.DIALS) == 18,
          len(pw.DIALS))
    rows = pw.dial_table()
    check("10.2 table lists all 18 dials with state and why",
          len(rows) == 18
          and [r["name"] for r in rows] == list(pw.DIALS)
          and all(isinstance(r["state"], bool) and r["why"] for r in rows))
    check("10.3 all 18 wired dials are ON (Anthony: keep them ON)",
          all(r["state"] is True for r in rows),
          [r["name"] for r in rows if not r["state"]])
    table = pw.format_dial_table(rows)
    check("10.4 table text shows DIAL, STATE, WHY header and total",
          "DIAL" in table and "STATE" in table and "WHY" in table
          and "TOTAL: 18 dials, 18 ON, 0 OFF" in table, table)
    key = pw.DIALS[0]
    os.environ[key.upper()] = "0"
    try:
        why = pw.dial_why(key)
        check("10.5 env override is shown in why and turns OFF",
              "env " in why and pw.dial_on(key) is False, why)
    finally:
        os.environ.pop(key.upper(), None)
    check("10.6 missing dial file explains default OFF",
          "default OFF" in pw.dial_why("nonexistent_dial") or
          "unknown dial" in pw.dial_why("nonexistent_dial"))
    print(f"\nRESULT: {'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + str(FAILS)}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
