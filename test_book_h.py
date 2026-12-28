"""test_book_h.py — Book H, the trail book (Dec 14).

The calibrated entry with the trail taking the win: one slot, all in at $1,000.
The goal is the larger of $1.00 and five round trips of the coin, so the target
is never less than five times the cost; a coin enters only while its round trip
is at most half of the -$1.50 stop. A trade that does not pay its round trip in
the next minute leaves at that close and re-arms at once, but never below the
stop. A win books only when the 0.30% trail breaks. No buy push, no sell push.

Made-up bars, so every number is exact.
Run: python test_book_h.py
"""
import json
import sqlite3
import tempfile
from pathlib import Path

import paper_books as pb

TMP = Path(tempfile.gettempdir()) / "book_h_trail"
TMP.mkdir(parents=True, exist_ok=True)
T = 1_800_000_000

# A 0.04% round trip is $0.40 at $1,000 (passes), 0.001% is $0.01 (passes),
# 0.076% is $0.76 (over the $0.75 half-stop line), 0.80% is $8.00 (fails).
COSTS = {"AAAUSD": 0.04, "BBBUSD": 0.001, "CCCUSD": 0.076, "DDDUSD": 0.80}
LIVE = dict(pb.BOOKS["H"])        # the book as the runner would read it


class Now:
    """A connection that never returns a bar later than the minute asked."""

    def __init__(self, rows, pair="AAAUSD"):
        self.con = sqlite3.connect(":memory:")
        self.con.execute("create table ohlcv1m (pair text, ts int, open real,"
                         " high real, low real, close real)")
        self.con.executemany("insert into ohlcv1m values (?,?,?,?,?,?)",
                             [(pair, *r) for r in rows])
        self.con.commit()
        self.now = 0

    def execute(self, sql, args=()):
        if "from ohlcv1m" in sql and "ts>?" in sql:
            sql = sql.replace("order by ts", "and ts<=? order by ts")
            args = tuple(args) + (self.now,)
        return self.con.execute(sql, args)


def use_h():
    cfg = dict(pb.BOOKS["H"])
    # These bars use made-up coins (AAAUSD and the rest), and the tape has no
    # capacity for them, so the depth gate is off here: it has its own tests
    # (test_depth_line below, and test_depth_gate.py, which reads a tape).
    for k in ("depth_by_tier", "depth_pct", "depth_line_pct",
              "depth_window_min", "depth_window_stat", "depth_safety",
              "coins"):
        cfg.pop(k, None)
    cfg["state"] = TMP / "state.json"
    cfg["events"] = TMP / "events.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    pb.BOOKS["H"] = cfg
    pb.PUSH_LOG = TMP / "push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    pb.beat = lambda key: None
    pb.COUNT_FROM_PUSH = False        # H's own config says push: the book's word
    pb.sb.round_trip = lambda pair, default=0.08: COSTS.get(pair, default)
    cfg["state"].write_text(json.dumps(
        {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [], "open": None,
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0, "record": [],
         "started": T}), encoding="utf-8")
    return cfg


def state():
    return json.loads(pb.BOOKS["H"]["state"].read_text(encoding="utf-8"))


def events():
    p = pb.BOOKS["H"]["events"]
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]


def seeded(**extra):
    """One open trade at the push price 1.0000, cost 0.04%, already pushed."""
    o = {"pair": "AAAUSD", "entry": 1.0, "entry_setup": 0.999, "midpoint": 1.0,
         "usd": 1000.0, "target_pct": 0.0024, "stop_frac": 0.0011,
         "stop_px": 0.9989, "high_water": 1.0, "pushed": True,
         "push_px": 1.0, "push_time": T, "last_ts": T, "push_at": T, "ts": T,
         "fill_source": "next open", "id": "AAA-H1"}
    o.update(extra)
    s = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
         "record": [], "started": T - 3600, "open": o}
    pb.BOOKS["H"]["state"].write_text(json.dumps(s), encoding="utf-8")
    return o


def test_cost_line():
    print("== 1. the cost line: a round trip of half the stop at most ==")
    use_h()
    for pair, cost in COSTS.items():
        usd = cost * 1000 / 100.0
        ok = usd <= pb.BOOKS["H"]["cost_cap_usd"]
        print(f"  {pair} round trip {cost:.3f}% (${usd:,.2f}) -> "
              f"{'PASS' if ok else 'SKIP'}")
    assert 0.04 * 10 <= 0.75 and 0.001 * 10 <= 0.75
    assert 0.076 * 10 > 0.75, "a $0.76 round trip is over the $0.75 line"
    print("PASS: the stop can carry at most half of itself in costs")
    # A set up on a coin over the line opens nothing and says why.
    rows = [(T + 60 * i, 1.0, 1.0005, 0.9995, 1.0) for i in range(31)]
    rows.append((T + 60 * 31, 1.0, 1.010, 1.000, 1.006))
    rows.append((T + 60 * 32, 1.006, 1.007, 1.000, 1.005))
    rows.append((T + 60 * 33, 1.005, 1.006, 1.004, 1.005))
    con = Now(rows, pair="DDDUSD")
    con.now = T + 60 * 34
    pb.sb.pairs = lambda: ["DDDUSD"]
    pb.tick("H", con, now=con.now)
    skips = [e for e in events() if e["event"] == "skip_cost"]
    print(f"  costly coin: open={state()['open']} skip={skips}")
    assert state()["open"] is None, "a costly coin must not open"
    assert len(skips) == 1 and skips[0]["cost_usd"] == 8.0
    print("PASS: only a coin whose round trip is $0.75 or less may trade")


def test_five_times():
    print("== 2. the target is at least five round trips ==")
    for pair, want in (("AAAUSD", 1.005 * 1.0024),      # 5 x $0.40 = $2.00
                       ("BBBUSD", 1.005 * 1.00101)):    # under $1.00: the $1 goal
        use_h()
        pb.sb.pairs = lambda: [pair]
        rows = [(T + 60 * i, 1.0, 1.0005, 0.9995, 1.0) for i in range(31)]
        rows.append((T + 60 * 31, 1.0, 1.010, 1.000, 1.006))
        rows.append((T + 60 * 32, 1.006, 1.007, 1.000, 1.005))
        rows.append((T + 60 * 33, 1.005, 1.006, 1.004, 1.005))
        con = Now(rows, pair=pair)
        con.now = T + 60 * 34
        pb.tick("H", con, now=con.now)
        entry = [e for e in events() if e["event"] == "entry"]
        print(f"  {pair}: entry={entry[0]['entry'] if entry else None} "
              f"target={entry[0]['target'] if entry else None}")
        assert entry, "the set up must open a trade"
        assert abs(entry[0]["target"] - want) < 1e-6, f"{pair} target is 5x cost"
    print("PASS: the target is never less than five round trips")


def test_trail_takes_the_win():
    print("== 3. the trail takes the win, not a fixed target ==")
    use_h()
    seeded()
    # The price runs to 1.0060, so the stop lifts to 1.0060 * 0.997 = 1.002982.
    bars = [(T + 60, 1.0, 1.0060, 0.9998, 1.0050),
            (T + 120, 1.0050, 1.0055, 1.0020, 1.0030)]
    con = Now(bars)
    con.now = T + 180
    pb.tick("H", con, now=con.now)
    row = state()["record"][-1]
    wait = ((state()["cooldown_until"] - (T + 180)) / 60
            if state()["cooldown_until"] else 0)
    print(f"  cause={row['cause']} net=${row['net']:+.2f} hold={row['hold_min']} "
          f"min wait={wait:.0f} min")
    assert row["cause"] == "trail", "the trail is the exit, not the target"
    assert abs(row["net"] - 2.58) < 0.02, "0.2982% of $1,000 less the $0.40 cost"
    assert wait == 0, "a win re-arms at once"
    print("PASS: a win books when the trail breaks, and it re-arms at once")


def test_quick_fail():
    print("== 4. the quick fail re-arms, and it never beats the stop ==")
    use_h()
    seeded()
    con = Now([(T + 60, 1.0, 1.0002, 0.9995, 0.9999)])
    con.now = T + 120
    pb.tick("H", con, now=con.now)
    s = state()
    row = s["record"][-1]
    wait = ((s["cooldown_until"] - (T + 120)) / 60 if s["cooldown_until"] else 0)
    print(f"  a quiet candle: cause={row['cause']} net=${row['net']:+.2f} "
          f"wait={wait:.0f} min")
    assert row["cause"] == "quickfail" and abs(row["net"] + 0.50) < 0.02
    assert wait == 0, "the quick fail re-arms at once"

    use_h()
    seeded()
    con = Now([(T + 60, 1.0, 1.0002, 0.9950, 0.9960)])
    con.now = T + 120
    pb.tick("H", con, now=con.now)
    s = state()
    row = s["record"][-1]
    print(f"  a candle through the stop: cause={row['cause']} "
          f"net=${row['net']:+.2f} exit={row['exit']:.6f}")
    assert row["cause"] == "stop", "the stop fills first, not the close"
    assert abs(row["net"] + 1.50) < 0.02, "the loss stays at the -$1.50 stop"
    assert row["exit"] < 0.9990, "the exit is the stop level"
    print("PASS: the quick fail costs a small loss and never more than the stop")


def test_depth_gate():
    print("== 6. the depth gate: 5% of the thin 60-minute hour, half usable ==")
    cfg = LIVE
    conf = pb.depth_config(cfg, 1000)
    print(f"  share={conf[0]} window={conf[1]} min stat={conf[2]} "
          f"safety={conf[3]}")
    assert conf == (0.05, 60, "p10", 0.5), "5% of the thin hour, half usable"
    assert pb.depth_line(cfg, 1000) == 0.05
    assert pb.depth_line(cfg, 10000) is None, "a bigger tier sets its own line"
    assert cfg["coins"] == ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD",
                            "UNIUSD"], "five coins"
    assert "AVAXUSD" not in cfg["coins"], "AVAX is out"
    try:
        pb.depth_config({"title": "no window", "depth_line_pct": {1000: 0.05}})
    except ValueError:
        pass
    else:
        raise AssertionError("a line without a window must raise")
    import time as _time
    con = sqlite3.connect(":memory:")
    con.execute("create table ohlcv1m (pair text, ts integer, close real, volume real)")
    _now = int(_time.time())
    rows = [(coin, _now - i * 60, 100.0, 10.0)
            for coin in cfg["coins"] for i in range(180)]
    con.executemany("insert into ohlcv1m values (?,?,?,?)", rows)
    con.commit()
    caps = {p: round(pb.depth_capacity(p, cfg, 1000, con=con, now=_now)[1] or 0.0, 2)
            for p in cfg["coins"]}
    print(f"  capacity on a measured tape: {caps}")
    assert pb.depth_ok("NOSUCHUSD", 1000.0, cfg, 1000, con=con, now=_now)[0] is False, \
        "a coin with no measured hour is refused"
    assert abs(pb.push_figure(cfg, 1000.0) - 0.10) < 1e-9, "push still ten cents"
    print("PASS: the gate is a windowed line, AVAX is out, the push is still $0.10")


def test_started_and_silent():
    print("== 5. H runs, and its phone stays off ==")
    cfg = LIVE
    live = [k for k in pb.BOOKS if pb.BOOKS[k].get("enabled", True)]
    print(f"  enabled={cfg['enabled']} push_phone={cfg['push_phone']} "
          f"state={cfg['state'].name} title={cfg['title']!r} live={live}")
    # Dec 13: Anthony said "go live on H". The phone stays off: that was the
    # design, and it is not a size or tier rule.
    assert cfg["enabled"] is True and cfg["push_phone"] is False
    assert cfg["state"].name == "paper_h_state.json"
    assert cfg["title"] == "Scout Paper H"
    assert live == ["A", "B", "C", "D", "E", "F", "H"]
    print("PASS: Book H is running, and it never calls the phone")


if __name__ == "__main__":
    test_cost_line()
    test_five_times()
    test_trail_takes_the_win()
    test_quick_fail()
    test_started_and_silent()
    test_depth_gate()
    print("\nPASS: Book H, the trail book")
