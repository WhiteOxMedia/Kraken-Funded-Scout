"""test_book_g.py — Book G, the calibrated book (Dec 13).

Anthony's rule: one slot, all in at $1,000. A coin enters only if its own round
trip is under a quarter of the $2.00 goal and the goal is at least five times
that cost. The buy push fires only while the price is rising over the last two
minutes; no rise, no push and no trade. The win is +$2.00 net and the loss
-$3.00 net, counted from the push price and the push minute. A win re-arms at
once; a loss waits 15 minutes. No buy push, no sell push.

Made-up bars, so every number is exact.
Run: python test_book_g.py
"""
import json
import sqlite3
import tempfile
from pathlib import Path

import paper_books as pb

TMP = Path(tempfile.gettempdir()) / "book_g_cal"
TMP.mkdir(parents=True, exist_ok=True)
T = 1_800_000_000

# A 0.04% round trip passes, 0.03% passes, 0.05% fails, 0.42% fails.
COSTS = {"AAAUSD": 0.04, "BBBUSD": 0.03, "CCCUSD": 0.05, "DDDUSD": 0.42}
CALLS = []


class Fake:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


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


def use_g(net_stop=3.00, pushes_real=False):
    cfg = dict(pb.BOOKS["G"])
    cfg["state"] = TMP / "state.json"
    cfg["events"] = TMP / "events.jsonl"
    cfg["net_stop"] = float(net_stop)
    cfg["push_phone"] = bool(pushes_real)
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    pb.BOOKS["G"] = cfg
    pb.PUSH_LOG = TMP / "push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    pb.beat = lambda key: None
    pb.COUNT_FROM_PUSH = True
    pb.sb.round_trip = lambda pair, default=0.08: COSTS.get(pair, default)
    cfg["state"].write_text(json.dumps(
        {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [], "open": None,
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0, "record": [],
         "started": T}), encoding="utf-8")
    return cfg


def state():
    return json.loads(pb.BOOKS["G"]["state"].read_text(encoding="utf-8"))


def events():
    p = pb.BOOKS["G"]["events"]
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]


def lines():
    if not pb.PUSH_LOG.exists():
        return []
    return [json.loads(l) for l in pb.PUSH_LOG.read_text(encoding="utf-8").splitlines()]


def seeded(**extra):
    """One open trade at the set up fill 1.0000, cost 0.04%, before any push."""
    o = {"pair": "AAAUSD", "entry": 1.0, "midpoint": 1.0, "usd": 1000.0,
         "target_pct": 0.0024, "stop_frac": 0.0026, "stop_px": 0.9974,
         "high_water": 1.0, "pushed": False, "last_ts": T, "push_at": T, "ts": T,
         "fill_source": "next open", "id": "AAA-G1"}
    o.update(extra)
    s = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
         "record": [], "started": T - 3600, "open": o}
    pb.BOOKS["G"]["state"].write_text(json.dumps(s), encoding="utf-8")
    return o


def test_cost_gate():
    print("== 1. the cost gate: a quarter of the goal, and five times the cost ==")
    cfg = use_g()
    rows = []
    for pair, cost in COSTS.items():
        ok = pb.cost_gate_ok(pair, 1000.0, cfg)
        print(f"  {pair} round trip {cost:.2f}% (${cost * 10:,.2f}) -> "
              f"{'PASS' if ok else 'SKIP'}")
        rows.append((pair, ok))
    assert dict(rows) == {"AAAUSD": True, "BBBUSD": True,
                          "CCCUSD": False, "DDDUSD": False}
    # $0.40 is the line: five times $0.40 is exactly the $2.00 goal.
    pb.sb.round_trip = lambda pair, default=0.08: 0.0401
    assert pb.cost_gate_ok("TESTUSD", 1000.0, cfg) is False, "0.0401% must fail"
    pb.sb.round_trip = lambda pair, default=0.08: COSTS.get(pair, default)

    # A set up on a costly coin opens nothing and says why on its own line.
    rows = [(T + 60 * i, 1.0, 1.0005, 0.9995, 1.0) for i in range(31)]
    rows.append((T + 60 * 31, 1.0, 1.010, 1.000, 1.006))
    rows.append((T + 60 * 32, 1.006, 1.007, 1.004, 1.005))
    rows.append((T + 60 * 33, 1.005, 1.006, 1.004, 1.005))
    con = Now(rows, pair="DDDUSD")
    con.now = T + 60 * 34
    pb.sb.pairs = lambda: ["DDDUSD"]
    pb.tick("G", con, now=con.now)
    skips = [e for e in events() if e["event"] == "skip_cost"]
    print(f"  costly coin: open={state()['open']} skip={skips}")
    assert state()["open"] is None, "a costly coin must not open"
    assert len(skips) == 1 and skips[0]["pair"] == "DDDUSD"
    assert skips[0]["round_trip_pct"] == 0.42 and skips[0]["goal_usd"] == 2.0
    print("PASS: only a coin with a round trip of 0.04% or less may trade")


def test_rise():
    print("== 2. the rising entry: no rise, no push and no trade ==")
    use_g()
    seeded()
    # The close two minutes back is higher, so the price is falling here.
    rows = [(T - 60, 1.0, 1.0012, 0.9998, 1.0010),
            (T + 60, 1.0008, 1.0009, 1.0003, 1.0008)]
    con = Now(rows)
    con.now = T + 120
    pb.tick("G", con, now=con.now)
    s = state()
    skips = [e for e in events() if e["event"] == "skip_rise"]
    print(f"  falling: open={s['open']} pushes={lines()} skip={skips}")
    assert s["open"] is None, "no rise means no trade"
    assert lines() == [], "no rise means no push"
    assert len(skips) == 1 and skips[0]["lookback_min"] == 2
    assert s["record"] == [], "a skipped set up is not a trade"

    # The close two minutes back is lower: the price is rising.
    use_g()
    seeded()
    rows = [(T - 60, 1.0, 1.0002, 0.9998, 1.0001),
            (T + 60, 1.0006, 1.0009, 1.0005, 1.0008)]
    con = Now(rows)
    con.now = T + 120
    pb.tick("G", con, now=con.now)
    s = state()
    o = s["open"]
    print(f"  rising: open={o and o['pair']} entry={o and o['entry']} "
          f"pushed={o and o['pushed']} pushes={[l['text'] for l in lines()]}")
    assert o and o["pushed"] is True, "a rising trigger opens the trade"
    assert o["entry"] == 1.0008, "the trade starts at the push price"
    assert o["entry_setup"] == 1.0
    assert lines() and lines()[0]["text"].startswith("Buy AAA Now — $1,000")
    print("PASS: the push fires only while the price is rising over two minutes")


def test_net_exits():
    print("== 3. +$2.00 net and -$3.00 net, from the push price ==")
    for stop_usd, bar, want_net, want_cd in (
            (3.00, (T + 60, 1.0006, 1.0040, 1.0005, 1.0038), 2.00, 0),
            (3.00, (T + 60, 1.0006, 1.0007, 0.9960, 0.9970), -3.00, 15),
            (1.50, (T + 60, 1.0006, 1.0007, 0.9960, 0.9970), -1.50, 15)):
        use_g(net_stop=stop_usd)
        seeded(entry=1.0006, entry_setup=1.0, push_px=1.0006, push_time=T,
               pushed=True, ts=T, last_ts=T,
               target_pct=0.002 + 0.0004,
               stop_frac=stop_usd / 1000.0 - 0.0004,
               stop_px=1.0006 * (1 - (stop_usd / 1000.0 - 0.0004)),
               high_water=1.0006)
        con = Now([bar])
        con.now = T + 120
        pb.tick("G", con, now=con.now)
        s = state()
        row = s["record"][-1]
        # The wait starts when the book sees the exit, which is this tick.
        wait = ((s["cooldown_until"] - (T + 120)) / 60
                if s["cooldown_until"] else 0)
        print(f"  stop -${stop_usd:.2f}: cause={row['cause']} "
              f"net=${row['net']:+.2f} wait={wait:.0f} min")
        assert abs(row["net"] - want_net) < 0.02, f"net should be {want_net}"
        assert wait == want_cd, "a win re-arms at once, a loss waits 15 minutes"
        assert row["entry"] == 1.0006, "counted from the push price"
    print("PASS: $2.00 win and $3.00 loss net, measured from the push price")


def test_no_push_no_trade():
    print("== 4. a set up that never lifted is dropped, not booked ==")
    cfg = use_g(pushes_real=True)
    CALLS.clear()
    pb._urlopen = lambda req, timeout=15: CALLS.append(req) or Fake()
    seeded()
    con = Now([(T + 60, 1.0, 1.0002, 0.9960, 0.9970)])
    con.now = T + 120
    pb.tick("G", con, now=con.now)
    s = state()
    skips = [e for e in events() if e["event"] == "skip_setup"]
    print(f"  open={s['open']} closed={s['record']} lines={lines()} "
          f"calls={len(CALLS)} skip={skips}")
    assert s["open"] is None and s["record"] == [], "no trade, no loss booked"
    assert lines() == [] and CALLS == [], "nothing to the phone"
    assert len(skips) == 1 and skips[0]["why"] == "stop"
    print("PASS: no buy push means no trade and no sell push")


def test_not_started():
    print("== 5. G waits for his word ==")
    cfg = use_g()
    live = [k for k in pb.BOOKS if pb.BOOKS[k].get("enabled", True)]
    print(f"  enabled={cfg['enabled']} push_phone={cfg['push_phone']} "
          f"books the runner trades={live}")
    assert cfg["enabled"] is False and cfg["push_phone"] is False
    assert live == ["A", "B", "C", "D", "E", "F", "H"]
    assert cfg["title"] == "Scout Paper G"
    print("PASS: Book G is built, silent, and not running")


if __name__ == "__main__":
    test_cost_gate()
    test_rise()
    test_net_exits()
    test_no_push_no_trade()
    test_not_started()
    print("\nPASS: Book G, the calibrated book")
