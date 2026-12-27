"""test_depth_gate.py — the depth gate must never lose its window (Dec 13).

The mistake this guards: a "5% of a bar" line applied when one side measured a
minute and the other measured an hour, so the number was wrong by 900 times and
nothing said so. The tests below fail if that can happen again.

  1. a line without depth_window_min is an error, not a guess;
  2. the capacity is the share of the WINDOW, not of one bar;
  3. a single huge bar cannot pass the gate on its own;
  4. only half of the admitted order is usable, and the boundary is exact;
  5. the window statistic is the one the config names (median or p10);
  6. minutes with no trades are dropped, and they never change the answer;
  7. a book with no line is not gated at all;
  8. too little tape refuses rather than guesses.

Run: python test_depth_gate.py
"""
import sqlite3
import tempfile
from pathlib import Path

import paper_books as pb

TMP = Path(tempfile.mkdtemp(prefix="depthgate_"))
CONS = []


def tape(rows):
    """A temp tape with the Scout's own schema: (ts, close, volume) rows."""
    p = TMP / f"tape{len(CONS)}.db"
    con = sqlite3.connect(p)
    con.execute("create table ohlcv1m (pair text, ts integer, open real, "
                "high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    con.executemany("insert into ohlcv1m values (?,?,?,?,?,?,?)",
                    [("FAKEUSD", ts, c, c, c, c, v) for ts, c, v in rows])
    con.commit()
    CONS.append(con)
    return con


def flat(now, minutes=700, dollars_per_min=100.0, price=100.0,
         skip=(), volume_override=None):
    """`minutes` minutes of the same dollar turnover, oldest first."""
    out = []
    for i in range(minutes):
        ts = now - (minutes - 1 - i) * 60
        if ts in skip:
            continue
        v = volume_override if volume_override is not None else dollars_per_min / price
        out.append((ts, price, v))
    return out


def check(name, fn):
    fn()
    print(f"PASS: {name}")


def test_window_is_required():
    print("== 1. a line must name its window ==")
    try:
        pb.depth_config({"title": "bad", "depth_line_pct": {1000: 0.05}})
    except ValueError as exc:
        print(f"  refused: {exc}")
    else:
        raise AssertionError("a depth line without a window must raise")
    conf = pb.depth_config(pb.BOOKS["H"])
    print(f"  H's gate: share={conf[0]} window={conf[1]} min "
          f"stat={conf[2]} safety={conf[3]}")
    assert conf == (0.05, 60, "p10", 0.5), "H runs 5% of the thin 60-minute hour"
    assert pb.BOOKS["H"]["depth_window_min"] == 60


def test_capacity_is_the_window():
    print("== 2 and 3. the capacity is the window's share, not one bar ==")
    now = 1797200000
    con = tape(flat(now))
    turnover, windows = pb.depth_turnover(con, "FAKEUSD", 60, "median", now)
    print(f"  60-minute median turnover ${turnover:,.2f} over {windows} windows")
    assert abs(turnover - 6000.0) < 1e-6, "100 dollars a minute is 6,000 an hour"
    cfg = {"title": "t", "depth_line_pct": {1000: 0.05},
           "depth_window_min": 60, "depth_window_stat": "median",
           "depth_safety": 0.5}
    gated, cap = pb.depth_capacity("FAKEUSD", cfg, 1000, con=con, now=now)
    print(f"  capacity ${cap:,.2f} = 5% of the hour x 0.5")
    assert gated and abs(cap - 150.0) < 1e-6

    # one huge bar must not carry the gate
    rows = flat(now)
    rows[-30] = (rows[-30][0], 100.0, 100000.0)     # $10,000,000 in one minute
    big = tape(rows)
    turnover, _ = pb.depth_turnover(big, "FAKEUSD", 60, "median")
    _, cap2 = pb.depth_capacity("FAKEUSD", cfg, 1000, con=big, now=now)
    single_bar_would_be = 10_000_000 * 0.05 * 0.5
    print(f"  with one $10,000,000 bar: hour ${turnover:,.0f} "
          f"capacity ${cap2:,.2f} (a single bar would give ${single_bar_would_be:,.0f})")
    assert cap2 < single_bar_would_be / 100, "a bar cannot pass the gate alone"


def test_half_the_order():
    print("== 4. only half the admitted order is usable ==")
    now = 1797200100
    con = tape(flat(now))
    cfg = {"title": "t", "depth_line_pct": {1000: 0.05},
           "depth_window_min": 60, "depth_window_stat": "median",
           "depth_safety": 0.5}
    ok_at, cap = pb.depth_ok("FAKEUSD", 150.0, cfg, 1000, con=con, now=now)
    ok_over, _ = pb.depth_ok("FAKEUSD", 150.01, cfg, 1000, con=con, now=now)
    ok_double, _ = pb.depth_ok("FAKEUSD", 300.0, cfg, 1000, con=con, now=now)
    print(f"  cap ${cap:,.2f}: $150 {'passes' if ok_at else 'fails'}, "
          f"$150.01 {'passes' if ok_over else 'fails'}, "
          f"$300 {'passes' if ok_double else 'fails'}")
    assert ok_at and not ok_over and not ok_double, "the safety share is exact"
    # without the safety share the same tape would admit $300
    cfg2 = dict(cfg, depth_safety=1.0)
    _, cap_no_safety = pb.depth_capacity("FAKEUSD", cfg2, 1000, con=con, now=now)
    print(f"  without the safety share the cap is ${cap_no_safety:,.2f}")
    assert abs(cap_no_safety - 300.0) < 1e-6


def test_stat_is_the_one_named():
    print("== 5. median and p10 are different numbers ==")
    now = 1797200200
    rows = []
    for i in range(600):
        price, v = 100.0, (10.0 if (i // 60) % 2 == 0 else 1.0)
        rows.append((now - (600 - 1 - i) * 60, price, v))
    con = tape(rows)
    med, _ = pb.depth_turnover(con, "FAKEUSD", 60, "median", now)
    p10, _ = pb.depth_turnover(con, "FAKEUSD", 60, "p10", now)
    print(f"  median hour ${med:,.2f}, thin hour ${p10:,.2f}")
    assert p10 < med, "the thin hour is the stricter number"
    bad = {"depth_line_pct": {1000: 0.05}, "depth_window_min": 60,
           "depth_window_stat": "average"}
    try:
        pb.depth_config(bad)
    except ValueError as exc:
        print(f"  refused an unknown stat: {exc}")
    else:
        raise AssertionError("an unknown window stat must raise")


def test_empty_minutes_are_dropped():
    print("== 6. empty minutes are dropped, and change nothing ==")
    now = 1797200300
    base = flat(now)
    con = tape(base)
    med_a, n_a = pb.depth_turnover(con, "FAKEUSD", 60, "median", now)
    padded = base + [(now + 60 * k, 100.0, 0.0) for k in range(1, 21)]
    con2 = tape(padded)
    med_b, n_b = pb.depth_turnover(con2, "FAKEUSD", 60, "median", now)
    print(f"  with 20 zero-volume minutes: ${med_b:,.2f} over {n_b} windows "
          f"(before ${med_a:,.2f} over {n_a})")
    assert abs(med_a - med_b) < 1e-6, "a minute with no trade is not a zero"


def test_no_line_is_not_gated():
    print("== 7. a book with no line keeps its old behaviour ==")
    for k in ("A", "B", "C", "D", "E", "F"):
        assert pb.depth_config(pb.BOOKS[k]) is None
        ok, cap = pb.depth_ok("XRPUSD", 10_000_000.0, pb.BOOKS[k])
        assert ok is True and cap is None, f"{k} must not be gated"
    print("  A to F: no line, no gate, no refusal")


def test_thin_tape_refuses():
    print("== 8. too little tape refuses, it does not guess ==")
    now = 1797200400
    con = tape(flat(now, minutes=30))
    cfg = {"title": "t", "depth_line_pct": {1000: 0.05},
           "depth_window_min": 60, "depth_window_stat": "median"}
    ok, cap = pb.depth_ok("FAKEUSD", 10.0, cfg, 1000, con=con, now=now)
    ok2, cap2 = pb.depth_ok("NOSUCHUSD", 10.0, cfg, 1000, con=con, now=now)
    print(f"  30 minutes of tape: cap ${cap:,.2f}, passes={ok}; "
          f"no tape for the coin: cap ${cap2:,.2f}, passes={ok2}")
    assert ok is False and ok2 is False, "no measure means no trade"


if __name__ == "__main__":
    check("a line must name its window", test_window_is_required)
    check("the capacity is the window, not a bar", test_capacity_is_the_window)
    check("only half the order is usable", test_half_the_order)
    check("the stat is the one named", test_stat_is_the_one_named)
    check("empty minutes are dropped", test_empty_minutes_are_dropped)
    check("no line, no gate", test_no_line_is_not_gated)
    check("a thin tape refuses", test_thin_tape_refuses)
    print("\nPASS: the depth gate keeps its window, its stat and its margin")
