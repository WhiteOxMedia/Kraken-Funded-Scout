"""diag_stores.py — inventory every local store, read-only (Dec 11).

For each database and jsonl in the live folder: tables, row counts, columns,
the first and last timestamp, and the time step of the price data. Nothing is
written. A store is "fine enough for a wick rule" only if its price data is
1-minute or finer.
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

HERE = Path(".")
TS_HINTS = ("ts", "time", "timestamp", "at", "date", "open_time", "close_time",
            "signal_time", "created_at", "logged_at")


def fmt(ts):
    try:
        x = float(ts)
        if x > 1e12:
            x /= 1000.0
        return datetime.fromtimestamp(x).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(ts)[:19]


def step_of(ts_list):
    if len(ts_list) < 3:
        return "?"
    diffs = [b - a for a, b in zip(ts_list, ts_list[1:]) if b > a]
    if not diffs:
        return "?"
    diffs.sort()
    d = diffs[len(diffs) // 2]
    if d > 1e9:
        return "?"
    if d <= 1:
        return "tick (<=1s)"
    if d <= 61:
        return f"{int(d)}s"
    if d <= 301:
        return f"{int(d/60)}-minute"
    if d <= 3700:
        return f"{int(d/60)}-minute"
    return f"{d/3600:.0f}-hour"


print("=== DATABASES ===")
for path in sorted(list(HERE.glob("*.db")) + list(HERE.glob("*.sqlite")) +
                   list(HERE.glob("*.sqlite3"))):
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        tabs = [r[0] for r in con.execute(
            "select name from sqlite_master where type='table'")]
    except Exception as exc:
        print(f"{path.name}: cannot open ({exc})")
        continue
    print(f"\n{path.name}  ({path.stat().st_size/1e6:.1f} MB, {len(tabs)} tables)")
    for t in tabs:
        try:
            n = con.execute(f'select count(*) from "{t}"').fetchone()[0]
            cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
        except Exception as exc:
            print(f"  {t}: unreadable ({exc})")
            continue
        ts_cols = [c for c in cols if c.lower() in TS_HINTS]
        first = last = step = "—"
        if ts_cols and n:
            c = ts_cols[0]
            try:
                vals = [r[0] for r in con.execute(
                    f'select "{c}" from "{t}" where "{c}" is not null '
                    f'order by "{c}" limit 500')]
                first, last = fmt(vals[0]), fmt(vals[-1])
                step = step_of([float(v) if float(v) < 1e12 else float(v)/1000
                                for v in vals[:200]])
            except Exception as exc:
                first = f"ts read failed ({exc})"
        print(f"  {t}: rows {n}  cols {', '.join(cols[:9])}"
              f"{' …' if len(cols) > 9 else ''}")
        print(f"      time: {first} -> {last}   step {step}")
    con.close()

print("\n=== JSONL FILES ===")
for path in sorted(HERE.glob("*.jsonl")):
    try:
        n = 0
        keys = set()
        first_ts = last_ts = None
        ts_vals = []
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                n += 1
                keys |= set(row.keys())
                for k in TS_HINTS:
                    if k in row:
                        if first_ts is None:
                            first_ts = row[k]
                        last_ts = row[k]
                        v = row[k]
                        try:
                            ts_vals.append(float(v) if not isinstance(v, str)
                                           else datetime.fromisoformat(
                                               str(v).replace("Z", "")).timestamp())
                        except Exception:
                            pass
                        break
        print(f"{path.name}: lines {n}  keys {', '.join(sorted(keys)[:8])}"
              f"{' …' if len(keys) > 8 else ''}")
        if first_ts is not None:
            print(f"   time: {str(first_ts)[:19]} -> {str(last_ts)[:19]}   "
                  f"step {step_of(ts_vals[:200]) if len(ts_vals) > 2 else '?'}")
    except Exception as exc:
        print(f"{path.name}: unreadable ({exc})")
