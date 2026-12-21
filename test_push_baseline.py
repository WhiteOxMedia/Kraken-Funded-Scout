"""test_push_baseline.py — every book counts from its push (Dec 13).

Anthony's rule: the +$0.10 buy push still fires from the set up entry, but from
the minute it fires, the push price and the push minute are the trade's entry.
The target, the stop, the trail, the get-out clock and the net PnL all run from
there. A trade whose push never fires keeps the set up fill and stays silent.

These bars are made up, so every number is exact (0.08% round trip).
Run: python test_push_baseline.py
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

# Keep every scanner runtime store in a temp folder: paper pushes now ride
# the shared Scout Pro path (Dec 19), so the live runtime files stay untouched.
_TD = Path(tempfile.mkdtemp(prefix="push_baseline_env_"))
for _k, _f in (("SCOUT_RUNTIME_DIR", ""),
               ("SCOUT_PUSH_RESULTS_FILE", "push_results.jsonl"),
               ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
               ("SCOUT_TRADE_OPEN_FILE", "trade_ids.json"),
               ("SCOUT_PENDING_BUYS_FILE", "pending.json"),
               ("SCOUT_NOTICES_FILE", "notices.jsonl"),
               ("SCOUT_POPUPS_FILE", "popups.jsonl"),
               ("SCOUT_TRADE_LEDGER_FILE", "ledger.jsonl")):
    os.environ[_k] = str(_TD / _f) if _f else str(_TD)

import paper_books as pb

TMP = Path(tempfile.gettempdir()) / "push_baseline"
TMP.mkdir(parents=True, exist_ok=True)
T = 1_800_000_000

CALLS = []


class Fake:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Now:
    """A connection that never returns a bar later than the minute asked."""

    def __init__(self, con, rows):
        self.con, self.now = con, 0
        con.execute("create table ohlcv1m (pair text, ts int, open real, high real,"
                    " low real, close real)")
        con.executemany("insert into ohlcv1m values (?,?,?,?,?,?)",
                        [("AAAUSD", *r) for r in rows])
        con.commit()

    def execute(self, sql, args=()):
        if "from ohlcv1m" in sql and "ts>?" in sql:
            sql = sql.replace("order by ts", "and ts<=? order by ts")
            args = tuple(args) + (self.now,)
        return self.con.execute(sql, args)


def book(pushes_real=False):
    cfg = dict(pb.BOOKS["A"])            # A: the plain wick book, 1.5%/0.3%
    cfg["state"] = TMP / "state.json"
    cfg["events"] = TMP / "events.jsonl"
    cfg["push_phone"] = bool(pushes_real)
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    pb.BOOKS["A"] = cfg
    pb.PUSH_LOG = TMP / "push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    pb.beat = lambda key: None
    pb.COUNT_FROM_PUSH = True
    pb.cost = lambda p: 0.0008
    pb.push_topic = ""
    return cfg


def seeded(pushed=False):
    s = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
         "record": [], "started": T - 3600,
         "open": {"pair": "AAAUSD", "entry": 1.0, "midpoint": 1.0,
                  "usd": 1000.0, "target_pct": 0.015,
                  "stop_px": 0.997, "high_water": 1.0, "pushed": bool(pushed),
                  "last_ts": T, "push_at": T, "ts": T,
                  "fill_source": "next open", "id": "AAA-B1"}}
    if pushed:
        s["open"].update({"push_px": 1.0010, "push_time": T,
                          "entry_setup": 1.0, "entry": 1.0010})
    pb.BOOKS["A"]["state"].write_text(json.dumps(s), encoding="utf-8")
    return s


def state():
    return json.loads(pb.BOOKS["A"]["state"].read_text(encoding="utf-8"))


def lines():
    if not pb.PUSH_LOG.exists():
        return []
    return [json.loads(l) for l in pb.PUSH_LOG.read_text(encoding="utf-8").splitlines()]


def test_baseline_moves():
    print("== 1. the push price and the push minute become the entry ==")
    book()
    seeded()
    # bar 1: close 1.0010 = +$0.20 net -> the push fires here
    # bar 2: high 1.0025 would have hit the OLD 1.5% target (1.0150)? no: it
    #        would have hit a 0.15% level, so build the check with a 0.20% test
    #        below in book G. Here A's target is 1.5%, so use the net numbers.
    rows = [(T + 60, 1.0000, 1.0020, 0.9998, 1.0010),
            (T + 120, 1.0010, 1.0015, 1.0008, 1.0012),
            (T + 180, 1.0012, 1.0018, 1.0010, 1.0015)]
    con = Now(sqlite3.connect(":memory:"), rows)
    con.now = T + 240
    pb.tick("A", con, now=con.now)
    o = state()["open"]
    print(f"entry={o['entry']} entry_setup={o['entry_setup']} "
          f"push_px={o['push_px']} push_time={o['push_time']} "
          f"ts={o['ts']} stop={o['stop_px']:.6f}")
    assert o["entry"] == 1.0010, "the working entry is the push price"
    assert o["entry_setup"] == 1.0, "the set up fill is kept"
    assert o["push_px"] == 1.0010 and o["push_time"] == T + 60
    assert o["ts"] == T + 60, "the clock starts at the push minute"
    assert abs(o["stop_px"] - 1.0010 * 0.997) < 1e-9, "the stop runs from the push price"
    assert abs(o["high_water"] - 1.0010) < 1e-9
    buy = [l for l in lines() if l["text"].startswith("Buy")]
    assert len(buy) == 1, "one buy push"
    print(f"buy line: {buy[0]['text']!r}")
    print("PASS: the trade is measured from the push price and the push minute")


def test_target_from_push():
    print("== 2. the target and the net are counted from the push price (G) ==")
    cfg = dict(pb.BOOKS["G"])
    cfg["state"] = TMP / "g_state.json"
    cfg["events"] = TMP / "g_events.jsonl"
    cfg["push_phone"] = False
    # This test is about the push baseline only: the calibrated book's cost
    # gate and rising rule are off here so the bars below decide the exit.
    cfg["cost_gate"] = False
    cfg["rise_lookback"] = 0
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    pb.BOOKS["G"] = cfg
    pb.PUSH_LOG = TMP / "g_push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    s = {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [],
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0,
         "record": [], "started": T - 3600,
         "open": {"pair": "AAAUSD", "entry": 1.0, "midpoint": 1.0, "usd": 1000.0,
                  "target_pct": 0.002, "stop_px": 0.997, "high_water": 1.0,
                  "pushed": False, "last_ts": T, "push_at": T, "ts": T,
                  "fill_source": "next open", "id": "AAA-G1"}}
    cfg["state"].write_text(json.dumps(s), encoding="utf-8")
    rows = [(T + 60, 1.0000, 1.0012, 0.9998, 1.0010),     # push at 1.0010
            (T + 120, 1.0010, 1.0025, 1.0008, 1.0024),    # old target 1.002: no longer the level
            (T + 180, 1.0024, 1.0040, 1.0022, 1.0038)]    # new target 1.003002 hit
    con = Now(sqlite3.connect(":memory:"), rows)
    con.now = T + 240
    pb.tick("G", con, now=con.now)
    st = json.loads(cfg["state"].read_text(encoding="utf-8"))
    row = st["record"][-1]
    print(f"cause={row['cause']} entry={row['entry']} exit={row['exit']} "
          f"net={row['net']} push_px={row['push_px']}")
    assert row["cause"] == "target"
    assert row["entry"] == 1.0010 and row["entry_setup"] == 1.0
    assert row["exit"] == 1.0010 * 1.002, "the target is 0.20% above the push price"
    assert abs(row["net"] - 1.20) < 0.01, "the net is charged from the push price"
    print("PASS: +0.20% from the push price, $1.20 net after the 0.08% round trip")


def test_clock_from_push():
    print("== 3. the get-out clock starts at the push minute ==")
    book()
    seeded()
    rows = [(T + 60, 1.0000, 1.0011, 1.0009, 1.0010)]
    rows += [(T + 60 + 1800 * k, 1.0010, 1.0011, 1.0009, 1.0010) for k in range(1, 5)]
    con = Now(sqlite3.connect(":memory:"), rows)
    con.now = T + 60 + 119 * 60          # the set up is 120 minutes old here
    pb.tick("A", con, now=con.now)
    s = state()
    print(f"set up +120 min: open={s['open'] and s['open']['pair']}")
    assert s["open"], "the clock has not run out: it started at the push"
    con.now = T + 60 + 120 * 60          # 120 minutes after the push
    pb.tick("A", con, now=con.now)
    s = state()
    row = s["record"][-1]
    print(f"push +120 min: cause={row['cause']} net={row['net']}")
    assert s["open"] is None and row["cause"] == "clock"
    assert abs(row["net"] + 0.80) < 0.01, "flat from the push price costs the round trip"
    print("PASS: a trade gets its full time, counted from the push minute")


def test_no_push_keeps_old_baseline():
    print("== 4. no push: the set up fill stays the entry, and no sell ==")
    book(pushes_real=True)
    import background_scanner as _bs
    _bs._push_state["text"] = ""
    _bs._push_state["ts"] = 0.0
    _bs._PUSH_PAIR_STATE.clear()
    CALLS.clear()
    pb._urlopen = lambda req, timeout=15: CALLS.append(req) or Fake()
    seeded()
    rows = [(T + 60, 1.0, 1.0001, 0.9999, 1.0),          # net -$0.80: no push
            (T + 120, 1.0, 1.0, 0.9968, 0.9970)]          # stop
    con = Now(sqlite3.connect(":memory:"), rows)
    con.now = T + 180
    pb.tick("A", con, now=con.now)
    row = state()["record"][-1]
    print(f"cause={row['cause']} entry={row['entry']} push_px={row['push_px']} "
          f"net={row['net']}")
    assert row["cause"] == "stop" and row["entry"] == 1.0
    assert row["push_px"] is None and row["entry_setup"] is None
    assert abs(row["net"] + 3.80) < 0.01
    got = lines()
    print(f"lines={[(l['text'], l.get('phone_skipped'), l['sent']) for l in got]} "
          f"calls={len(CALLS)}")
    assert [l for l in got if l["text"].startswith("Buy")] == [], "no buy push"
    assert len(got) == 1 and got[0]["text"].startswith("Sell AAA Now")
    assert got[0]["phone_skipped"] == "paper_not_pushed" and got[0]["sent"] is False
    assert CALLS == [], "the phone must not ring"
    print("PASS: an unpushed trade keeps the set up fill and sends nothing")


def test_switch_off_is_the_old_way():
    print("== 5. the switch off is the old baseline (the before run) ==")
    book()
    pb.COUNT_FROM_PUSH = False
    seeded()
    rows = [(T + 60, 1.0000, 1.0012, 0.9998, 1.0010),     # push at 1.0010
            (T + 120, 1.0010, 1.0155, 1.0008, 1.0150)]    # A's 1.5% target from 1.0
    con = Now(sqlite3.connect(":memory:"), rows)
    con.now = T + 180
    pb.tick("A", con, now=con.now)
    row = state()["record"][-1]
    print(f"cause={row['cause']} entry={row['entry']} exit={row['exit']} "
          f"push_px={row['push_px']}")
    assert row["cause"] == "target" and row["entry"] == 1.0, "old entry kept"
    assert row["exit"] == 1.015, "old target level"
    assert row["push_px"] is None, "no rebase when the switch is off"
    pb.COUNT_FROM_PUSH = True
    print("PASS: with the switch off the trade still counts from the set up fill")


if __name__ == "__main__":
    # THE LIVE RULE (Dec 13, Anthony said "do that"): A to F count from the set
    # up fill again. G and H count from their push price; both are off.
    for k in ("A", "B", "C", "D", "E", "F"):
        assert not pb.BOOKS[k].get("count_from_push",
                                   k in pb.COUNT_FROM_PUSH_BOOKS), k
    for k in ("G", "H"):
        assert pb.BOOKS[k].get("count_from_push",
                               k in pb.COUNT_FROM_PUSH_BOOKS) is True, k
    # Dec 13: Anthony said "go live on H", so H is started and G is not.
    assert pb.BOOKS["H"]["enabled"] is True
    assert pb.BOOKS["G"]["enabled"] is False
    print("live rule: A to F count from the set up fill; G and H count from "
          "their push; G is off, H runs with its phone off")
    test_baseline_moves()
    test_target_from_push()
    test_clock_from_push()
    test_no_push_keeps_old_baseline()
    test_switch_off_is_the_old_way()
    print("\nPASS: every book counts from its push")
