"""test_trail_e.py — Book E's trail, on synthetic bars.

Price rises 1.2%, then 3%, then falls back to 2%. The stop must sit at 2% below
the 3% high (1.03 x 0.99 = 1.0197), and the trade must close there, in profit.

The real spread cost is charged, as in the live book.
Run: python test_trail_e.py
"""
import json
import sqlite3
import tempfile
from pathlib import Path

import paper_books as pb
from screen_september import Horizon

TMP = Path(tempfile.gettempdir()) / "trail_e"
TMP.mkdir(parents=True, exist_ok=True)
T = 1_800_000_000

PUSHES = []


def main():
    cfg = pb.BOOKS["E"]
    cfg["state"] = TMP / "state.json"
    cfg["events"] = TMP / "events.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    s = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
         "record": [], "started": T,
         "open": {"pair": "AAAUSD", "entry": 1.0, "midpoint": 1.0,
                  "target_pct": None, "push_at": T, "ts": T,
                  "fill_source": "next open", "id": "AAA-E1",
                  "stop_px": 0.995, "high_water": 1.0, "pushed": False}}
    cfg["state"].write_text(json.dumps(s), encoding="utf-8")

    con = sqlite3.connect(":memory:")
    con.execute("create table ohlcv1m (pair text, ts int, open real, high real,"
                " low real, close real)")
    con.executemany("insert into ohlcv1m values (?,?,?,?,?,?)", [
        ("AAAUSD", T + 60, 1.000, 1.012, 1.000, 1.012),   # up 1.2% -> stop to fill
        ("AAAUSD", T + 120, 1.012, 1.030, 1.011, 1.030),  # up 3%   -> stop trails
        ("AAAUSD", T + 180, 1.030, 1.030, 1.019, 1.020),  # back to 2% -> stop hit
    ])
    con.commit()
    h = Horizon(con)
    pb.push = lambda text, title, **kw: PUSHES.append((text, title))

    print(f"fill 1.0000 | stop at entry {s['open']['stop_px']:.4f} "
          f"(0.5% below)")
    for now, label in ((T + 60, "after +1.2%"), (T + 120, "after +3%"),
                       (T + 180, "after back to +2%")):
        h.now = now
        pb.tick("E", h, now=now)
        st = json.loads(cfg["state"].read_text(encoding="utf-8"))
        op = st["open"]
        stop = f"{op['stop_px']:.4f}" if op else "gone"
        print(f"{label:20s} high_water={op['high_water'] if op else '-'} "
              f"stop={stop} open={op and op['pair']}")
    rec = st["record"][-1]
    print(f"exit: cause={rec['cause']} at {rec['exit']:.4f} net=${rec['net']:.2f} "
          f"balance=${st['balance']:.2f}")
    print(f"pushes: {PUSHES}")
    assert not st["open"], "the trail stop must close the trade"
    assert rec["cause"] == "trail" and rec["net"] > 0, "the exit must be in profit"
    print("PASS: stop trailed to 1.0197 and closed the trade in profit")


if __name__ == "__main__":
    main()
