"""paper_baseline_replay.py — the push baseline, before and after, on stored minutes.

Runs the real book code (paper_books.tick) through Sep 3 - Oct 3, 2026, once
with COUNT_FROM_PUSH = False (the old baseline: the set up fill) and once with
it True (the new baseline: the push price and the push minute). Every book A-G
runs the same code. Only four things are redirected: the state and event files
go to a temp folder, the phone stays off, the book may not dissolve at 20
trades or 30 days, and the newest bar is capped at the simulated minute.

September is the only dense month on the stored tape (1.12M of the 1.26M bars).

Usage:
    python paper_baseline_replay.py --book A --baseline setup
    python paper_baseline_replay.py --book G --baseline push --stop 1.50 --cooldown 15
"""
import argparse
import bisect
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
START = int(datetime(2026, 9, 3, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 10, 3, tzinfo=timezone.utc).timestamp())
TMP = Path(tempfile.gettempdir()) / "baseline_replay"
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


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class Tape:
    """The stored minute tape, loaded once, served in the exact rows the book's
    own query would return (ts > since, ts <= now, oldest first).

    This is only the connection. tick() is the live function, unchanged, and it
    gets the same rows in the same order. A live replay asks about 57,000 SQL
    queries per simulated day; this answers them from one sorted copy, so the
    measurement is minutes and not hours.
    """

    def __init__(self, con, start, end):
        self.con = con
        self.series = {}
        self.now = 0
        for pair, ts, o, h, l, c in con.execute(
                "select pair, ts, open, high, low, close from ohlcv1m "
                "where ts>? and ts<=? order by pair, ts",
                (start - 4 * 3600, end)):
            s = self.series.setdefault(pair, ([], []))
            s[0].append(ts)
            s[1].append((ts, o, h, l, c))

    def execute(self, sql, args=()):
        if "from ohlcv1m" not in sql or "pair=?" not in sql:
            return self.con.execute(sql, args)
        pair, since = args[0], args[1]
        s = self.series.get(pair)
        if not s:
            return _Rows([])
        i = bisect.bisect_right(s[0], since)      # ts > since
        j = bisect.bisect_right(s[0], self.now)   # ts <= now
        return _Rows(s[1][i:j])                    # the same tuples, no rebuild

    def close(self):
        self.con.close()


def check_tape(minutes=40) -> None:
    """Prove the tape answers exactly what the database answers."""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    tape = Tape(con, START, END)
    h = Horizon(con)
    import random
    random.seed(7)
    for t in random.sample(range(START + 600, END - 600, 60), minutes):
        for pair in pb.sb.pairs()[:6]:
            sql = ("select ts, open, high, low, close from ohlcv1m "
                   "where pair=? and ts>? order by ts", (pair, t - 4 * 3600))
            tape.now = t
            h.now = t
            assert tape.execute(*sql).fetchall() == h.execute(*sql).fetchall(), \
                f"the tape differs at {t} for {pair}"
    con.close()
    print(f"PASS: the tape matches the database for {minutes} sampled minutes")


def spread_snapshot() -> dict:
    """Each coin's newest measured round trip, the cost every trade is charged."""
    latest = {}
    for line in open("spreads.jsonl", encoding="utf-8"):
        row = json.loads(line)
        if row.get("pair"):
            latest[row["pair"]] = row
    return latest


def run(book: str, baseline: str, stop_usd=None, cooldown=None,
        out: str | None = None) -> dict:
    key = book.upper()
    cfg = dict(pb.BOOKS[key])                 # the live config, the live code
    if key == "G":
        if stop_usd is not None:
            cfg["stop"] = round(float(stop_usd) / 1000.0, 6)
        if cooldown is not None:
            cfg["cooldown"] = int(cooldown)
    tag = f"{key}_{baseline}"
    if key == "G":
        tag += f"_{cfg['stop'] * 1000:.2f}_{cfg['cooldown']:02d}"
    tag = tag.replace(".", "")
    cfg["state"] = TMP / f"{tag}_state.json"
    cfg["events"] = TMP / f"{tag}.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    cfg["state"].write_text(json.dumps(
        {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [], "open": None,
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0, "record": [],
         "started": START}), encoding="utf-8")
    pb.BOOKS[key] = cfg
    pb.PUSH_LOG = TMP / f"{tag}_push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    # The book's own answer, then the module switch for the books that leave it
    # open: this is how both baselines are measured with one code path.
    cfg["count_from_push"] = (baseline == "push")
    pb.COUNT_FROM_PUSH = (baseline == "push")
    # The dissolve is a separate, tested rule. It stays out of this sample.
    pb.END_TRADES = 10 ** 9
    pb.END_DAYS = 10 ** 6
    pb.beat = lambda k: None

    latest = spread_snapshot()
    pb.sb.round_trip = lambda pair, default=0.08: (
        latest[pair]["round_trip_pct"] if pair in latest else default)

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    h = Tape(con, START, END)
    t0 = time.time()
    for t in range(START + 300, END, 60):
        h.now = t
        pb.tick(key, h, now=t)
        if (t - START) % 86400 < 60:
            print(f"  {tag} {datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d} "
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
        "book": key,
        "baseline": baseline,          # "setup" = before, "push" = after
        "stop_usd": round(cfg["stop"] * 1000, 2),
        "cooldown_min": cfg["cooldown"],
        "closed_trades": len(nets),
        "net_pnl_usd": round(sum(nets), 2),
        "win_rate_pct": round(100.0 * len(wins) / len(nets), 1) if nets else 0.0,
        "biggest_loss_usd": round(min(nets), 2) if nets else 0.0,
        "avg_win_usd": round(avg_w, 2),
        "avg_loss_usd": round(avg_l, 2),
        "wins_needed_per_100": (round(100.0 * abs(avg_l) / span, 1) if span else None),
        "trades_changed": sum(1 for r in rows if r.get("push_px") is not None),
        "buy_pushes": sum(1 for r in rows if r.get("pushed") is True),
        "exits": dict(collections.Counter(r.get("cause") for r in rows)),
        "balance_left": round(float(s["balance"]), 2),
        "contests": (s.get("passes") or 0) + (s.get("fails") or 0),
        "window": {"start": START, "end": END},
        "secs": round(time.time() - t0, 1),
    }
    print(json.dumps(res), flush=True)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", default="A")
    ap.add_argument("--baseline", choices=("setup", "push"), default="push")
    ap.add_argument("--stop", type=float, default=None)
    ap.add_argument("--cooldown", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        check_tape()
    else:
        run(a.book, a.baseline, a.stop, a.cooldown, a.out)
