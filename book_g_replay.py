"""book_g_replay.py — Book G's four versions on stored prices (Dec 13).

The code that trades is the code that runs live: paper_books.tick() with the
live BOOKS["G"] config. Nothing is re-implemented here. Only three things are
redirected: the state and event files go to a temp folder, the phone stays off,
and the book may not dissolve at 20 trades, so the sample can cover the stored
minutes of the last 30 days (Nov 13 - Dec 13, 2026) instead of one live day.

Four versions, the same +$2.00 win level:
    stop -$3.00, wait 15 min      (Anthony's words)
    stop -$3.00, no wait
    stop -$1.50, wait 15 min
    stop -$1.50, no wait

The stop and the win level are price moves on the $1,000 book (-0.30% / -0.15%
and +0.20%). The coin's round trip is charged on every trade, so a win lands
near +$1.20 and a -$3.00 loss near -$3.80 at 0.08%.

Usage:
    python book_g_replay.py --stop 3.00 --cooldown 15 --out scratch/g_3_15.json
"""
import argparse
import collections
import json
import sqlite3
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import paper_books as pb

DB = "ohlcv_cache.db"
# The stored minute tape is dense in one place only: September (1.12M of the
# 1.26M bars). October to December hold almost no minutes, so a run there
# measures a handful of trades on a broken tape, not the rule. Default window:
# the 30 dense days.
START = int(datetime(2026, 9, 3, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 10, 3, tzinfo=timezone.utc).timestamp())
TMP = Path(tempfile.gettempdir()) / "book_g_replay"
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


def spread_snapshot() -> dict:
    """Each coin's newest measured round trip, the cost every trade is charged."""
    latest = {}
    for line in open("spreads.jsonl", encoding="utf-8"):
        row = json.loads(line)
        if row.get("pair"):
            latest[row["pair"]] = row
    return latest


def run(stop_usd: float, cooldown_min: int, out: str | None = None,
        start: int = START, end: int = END) -> dict:
    tag = f"g{stop_usd:.2f}_{cooldown_min:02d}".replace(".", "")
    cfg = dict(pb.BOOKS["G"])                 # the live config, the live code
    cfg["stop"] = round(stop_usd / 1000.0, 6)
    cfg["cooldown"] = int(cooldown_min)
    cfg["state"] = TMP / f"{tag}_state.json"
    cfg["events"] = TMP / f"{tag}.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    cfg["state"].write_text(json.dumps(
        {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [], "open": None,
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0, "record": [],
         "started": start}), encoding="utf-8")
    pb.BOOKS["G"] = cfg
    pb.PUSH_LOG = TMP / f"{tag}_push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    # The dissolve is a separate, tested rule. It stays out of the sample.
    pb.END_TRADES = 10 ** 9
    pb.beat = lambda key: None

    latest = spread_snapshot()
    pb.sb.round_trip = lambda pair, default=0.08: (
        latest[pair]["round_trip_pct"] if pair in latest else default)

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    h = Horizon(con)
    t0 = time.time()
    for t in range(start + 300, end, 60):
        h.now = t
        pb.tick("G", h, now=t)
        if (t - start) % 86400 < 60:
            print(f"  g{stop_usd:.2f}/{cooldown_min:02d} "
                  f"{datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d} "
                  f"elapsed {time.time() - t0:.0f}s", flush=True)
    con.close()

    s = json.loads(cfg["state"].read_text(encoding="utf-8"))
    rows = [r for r in (s.get("record") or []) if "net" in r]
    nets = [float(r["net"]) for r in rows]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n <= 0]
    avg_w = statistics.mean(wins) if wins else 0.0
    avg_l = statistics.mean(losses) if losses else 0.0
    span = avg_w + abs(avg_l)
    res = {
        "version": {"stop_usd": stop_usd, "cooldown_min": cooldown_min,
                    "win_usd": 2.00, "start": start, "end": end},
        "closed_trades": len(nets),
        "net_pnl_usd": round(sum(nets), 2),
        "win_rate_pct": round(100.0 * len(wins) / len(nets), 1) if nets else 0.0,
        "biggest_loss_usd": round(min(nets), 2) if nets else 0.0,
        "biggest_win_usd": round(max(nets), 2) if nets else 0.0,
        "avg_win_usd": round(avg_w, 2),
        "avg_loss_usd": round(avg_l, 2),
        "wins_needed_per_100": (round(100.0 * abs(avg_l) / span, 1) if span else None),
        "buy_pushes": sum(1 for r in rows if r.get("pushed") is True),
        "exits": dict(collections.Counter(r.get("cause") for r in rows)),
        "balance_left": round(float(s["balance"]), 2),
        "contests": (s.get("passes") or 0) + (s.get("fails") or 0),
        "passes": s.get("passes") or 0,
        "fails": s.get("fails") or 0,
        "secs": round(time.time() - t0, 1),
    }
    print(json.dumps(res), flush=True)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stop", type=float, default=3.00)
    ap.add_argument("--cooldown", type=int, default=15)
    ap.add_argument("--out", default=None)
    ap.add_argument("--start", default=None, help="YYYY-MM-DD (UTC)")
    ap.add_argument("--end", default=None, help="YYYY-MM-DD (UTC)")
    a = ap.parse_args()
    start = (int(datetime.fromisoformat(a.start).replace(tzinfo=timezone.utc).timestamp())
             if a.start else START)
    end = (int(datetime.fromisoformat(a.end).replace(tzinfo=timezone.utc).timestamp())
           if a.end else END)
    run(a.stop, a.cooldown, a.out, start, end)
