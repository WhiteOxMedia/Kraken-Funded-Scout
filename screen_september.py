"""screen_september.py — SCREEN ONLY. This is not a trading run and not a result.

It drives today's book code (paper_books.tick) through the September minute tape,
one book at a time, with a fresh $1,000 start. The same functions that run live
run here; the only additions are a time horizon on the query (a live database
never holds a bar from the future) and no phone push.

The target and stop come from BOOKS exactly as they run now: A 1.5%/0.3%,
B 4%/0.5%, C max(5x spread, 1.5%)/0.3%, D A's entry with the quick-fail exit.

Usage:
  python screen_september.py --book A            (one book)
  python screen_september.py --book A --days 2   (speed probe)
  python screen_september.py --book A --out scratch/screen_A.json
"""
import argparse
import json
import sqlite3
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import paper_books as pb

DB = "ohlcv_cache.db"
SEP_START = int(datetime(2026, 9, 1, tzinfo=timezone.utc).timestamp())
SEP_END = int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp())
TMP = Path(tempfile.gettempdir()) / "screen_september"
TMP.mkdir(parents=True, exist_ok=True)


class Horizon:
    """A live connection never returns a bar later than 'now'. This proxy keeps
    that property during a replay, so no bar from the future can be used."""

    def __init__(self, con):
        self.con = con
        self.now = 0

    def execute(self, sql, args=()):
        if "from ohlcv1m" in sql and "ts>?" in sql:
            sql = sql.replace("order by ts", "and ts<=? order by ts")
            args = tuple(args) + (self.now,)
        return self.con.execute(sql, args)

    def close(self):
        self.con.close()


def fresh_state(start):
    return {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
            "open": None, "trades": 0, "passes": 0, "fails": 0,
            "cooldown_until": 0, "record": [], "started": start}


def run(book, days=None, out=None):
    key = book.upper()
    # BOOK F lives here, not in the live module: it is B with a late trail.
    # The cap holds until a trade passes +3%; then the stop lifts to +2.5% and
    # trails 1% under the high, only up. No clock change, no target above 4%.
    pb.BOOKS.setdefault("F", {
        "title": "Scout Paper F", "thrust": 0.02, "target": 0.04,
        "stop": 0.005, "clock": 120, "cooldown": 120, "trail": True,
        "trail_pct": 0.01, "trail_after": 0.03, "stop_at": 0.025,
        "state": TMP / "screen_F_state.json",
        "events": TMP / "screen_F.jsonl",
    })
    cfg = pb.BOOKS[key]
    cfg["state"] = TMP / f"screen_{key}_state.json"
    cfg["events"] = TMP / f"screen_{key}.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    cfg["state"].write_text(json.dumps(fresh_state(SEP_START)), encoding="utf-8")

    pb.push = lambda *a, **k: None          # a screen makes no phone call

    # Real spread per coin: the newest round trip each coin has in the spread
    # file. Today's file is 0.17%-0.32% on most coins; the code's fallback is a
    # flat 0.08%, which would understate every cost.
    latest = {}
    try:
        for line in open("spreads.jsonl", encoding="utf-8"):
            row = json.loads(line)
            if row.get("pair"):
                latest[row["pair"]] = row
    except OSError:
        pass
    if latest:
        pb.sb.round_trip = lambda pair, default=0.08: (
            latest[pair]["round_trip_pct"] if pair in latest else default)
        print(f"spread snapshot {max(r['at'] for r in latest.values())}, "
              f"{len(latest)} coins", flush=True)

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    h = Horizon(con)
    end = SEP_END if days is None else min(SEP_END, SEP_START + days * 86400)
    t0 = time.time()
    step = 60
    for t in range(SEP_START + 300, end, step):
        h.now = t
        pb.tick(key, h, now=t)      # the book must think it is that minute
        if (t - SEP_START) % 86400 == 0:
            print(f"  {key} {datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d} "
                  f"elapsed {time.time()-t0:.0f}s", flush=True)
    h.close()

    s = json.loads(cfg["state"].read_text(encoding="utf-8"))
    rec = [r for r in (s.get("record") or [])]
    nets = [float(r.get("net") or 0) for r in rec]
    wins = sum(1 for n in nets if n > 0)
    contests = (s.get("passes") or 0) + (s.get("fails") or 0)
    res = {
        "book": key, "from": SEP_START, "to": end, "trades": len(nets),
        "mean": round(statistics.mean(nets), 2) if nets else 0.0,
        "median": round(statistics.median(nets), 2) if nets else 0.0,
        "total": round(sum(nets), 2),
        "win_rate": round(100 * wins / len(nets), 1) if nets else 0.0,
        "passes": s.get("passes") or 0, "fails": s.get("fails") or 0,
        "contests": contests,
        "pass_rate": round(100 * (s.get("passes") or 0) / contests, 1) if contests else 0.0,
        "best": round(max(nets), 2) if nets else 0.0,
        "worst": round(min(nets), 2) if nets else 0.0,
        "balance": round(float(s["balance"]), 2),
        "secs": round(time.time() - t0, 1),
    }
    print(json.dumps(res), flush=True)
    if out:
        Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def costs():
    """The round-trip cost of every coin, as the books charge it."""
    rows = [(p, pb.cost(p)) for p in pb.sb.pairs()]
    rows.sort(key=lambda r: -r[1])
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", default=None)
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--costs", action="store_true")
    a = ap.parse_args()
    if a.costs:
        for p, c in costs():
            print(f"{p:<12} {100*c:.3f}%")
    else:
        if not a.book:
            ap.error("--book is required")
        run(a.book, a.days, a.out)
