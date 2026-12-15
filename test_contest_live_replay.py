"""The LIVE arm: the Scout's own champion gate in, the Scout's own getout out.

Each test builds its own tiny tape and its own per-bar live read, so nothing
here reads the candle cache, the capacity store, the live account or the
ledger. The point of these tests is that the replay cannot quietly become a
different strategy: a bar with no gated buy crowns nobody, an entry is always
the NEXT bar's open, and the death line is still the starting balance's.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

import contest_account as ca
import contest_backfill as cb
import contest_live_replay as cr

START = 10_000.0
WIN = 11_200.0
DEATH = 9_700.0
ROOT = Path(__file__).resolve().parent


def _frame(prices, start="2026-01-01", high=None, low=None, opens=None):
    ts = pd.date_range(start, periods=len(prices), freq="h", tz="UTC")
    close = np.asarray(prices, dtype=float)
    hi = close * 1.002 if high is None else np.asarray(high, dtype=float)
    lo = close * 0.998 if low is None else np.asarray(low, dtype=float)
    op = close if opens is None else np.asarray(opens, dtype=float)
    df = pd.DataFrame({
        "ts": (ts.astype("int64") // 10**6).to_numpy(),
        "open": op, "high": hi, "low": lo, "close": close,
        "volume": np.full(len(close), 1_000_000.0)})
    df.index = ts
    return df


def _tape(frames: dict):
    return cb.build_tape(frames)


def _table(cap=50_000.0, move=3.0, **coins):
    out = {"participation": 0.01,
           "coins": {"AAA": {"days": 9, "capacity_usd": cap,
                             "capacity_median_usd": cap,
                             "worst_move_pct": move}}}
    for sym, (c, m) in coins.items():
        out["coins"][sym] = {"days": 9, "capacity_usd": c,
                             "capacity_median_usd": c, "worst_move_pct": m}
    return out


def _read(tape, sym, buy=None, conf=None, eq=None, em=None):
    """The live read for one pair, aligned to its own bars."""
    r = tape["rows"][sym]
    n = len(r["ts"])
    return {"ts": r["ts"],
            "buy": np.full(n, False) if buy is None else np.asarray(buy, bool),
            "conf": np.full(n, np.nan) if conf is None else np.asarray(conf, float),
            "eq": np.full(n, np.nan) if eq is None else np.asarray(eq, float),
            "em": np.full(n, np.nan) if em is None else np.asarray(em, float)}


def _flat(n=40, px=100.0):
    return [px] * n


WARM = 15          # the engine's ATR warmup: entries can start here


def _buy_from(n, start=WARM):
    return [i >= start for i in range(n)]


def test_the_crown_is_the_gated_buy_not_the_loudest_ungated_one():
    """A 99% buy at the bottom of its range is not a champion; the 60% one is."""
    frames = {"AAA": _frame(_flat()), "BBB": _frame(_flat())}
    tape = _tape(frames)
    n = len(tape["grid"])
    tables = {"AAA": _read(tape, "AAA", buy=[True] * n, conf=[60.0] * n,
                           eq=[0.90] * n),
              "BBB": _read(tape, "BBB", buy=[True] * n, conf=[99.0] * n,
                           eq=[0.40] * n)}
    live = cr.build_live(tape, tables)
    si = int(live["crown"][5])
    assert tape["symbols"][si] == "AAA"


def test_a_bar_with_no_gated_buy_crowns_nobody():
    """No fallback to the second-best coin: the gate decides, and it may say no."""
    frames = {"AAA": _frame(_flat())}
    tape = _tape(frames)
    n = len(tape["grid"])
    low_gate = {"AAA": _read(tape, "AAA", buy=[True] * n, conf=[90.0] * n,
                             eq=[0.20] * n)}
    assert int(cr.build_live(tape, low_gate)["crown"][5]) == -1
    # a sell is never crowned either, however loud
    a_sell = {"AAA": _read(tape, "AAA", buy=[False] * n, conf=[100.0] * n,
                           eq=[0.99] * n)}
    assert int(cr.build_live(tape, a_sell)["crown"][5]) == -1


def test_the_entry_is_the_next_bars_open_and_the_exit_is_the_read_bars_close():
    """The scan reads bar k's close; the fill is bar k+1's open."""
    frames = {"AAA": _frame(_flat())}
    tape = _tape(frames)
    n = len(tape["grid"])
    em = np.full(n, np.nan)
    em[WARM + 2] = 0.9
    tables = {"AAA": _read(tape, "AAA", buy=_buy_from(n), conf=[70.0] * n,
                           eq=[0.95] * n, em=em)}
    live = cr.build_live(tape, tables)
    res = cr.simulate_live(tape, live, 0, start_balance=START,
                           table=_table(), cost_pct=0.0, max_entries=1)
    t = res["trades"][0]
    r = tape["rows"]["AAA"]
    assert t["entry"] == round(float(r["open"][WARM + 1]), 8)   # next bar's open
    assert t["why"] == "getout"
    assert t["exit"] == round(float(r["close"][WARM + 2]), 8)   # the read bar


def test_the_getout_books_the_read_bars_close_and_an_unreadable_watch_never_exits():
    """ExitMod is an opinion: above 0.35 it exits, NaN is not a vote."""
    n = 40
    frames = {"AAA": _frame(_flat())}
    tape = _tape(frames)
    em = np.full(len(tape["grid"]), np.nan)
    em[WARM + 2] = 0.50
    tables = {"AAA": _read(tape, "AAA", buy=_buy_from(len(tape["grid"])),
                           conf=[70.0] * len(tape["grid"]),
                           eq=[0.95] * len(tape["grid"]), em=em)}
    live = cr.build_live(tape, tables)
    res = cr.simulate_live(tape, live, 0, start_balance=START,
                           table=_table(), cost_pct=0.0, max_entries=1)
    assert res["trades"][0]["why"] == "getout"
    # the same tape with NO exit read: the position runs to the hold limit
    quiet = {"AAA": _read(tape, "AAA", buy=_buy_from(len(tape["grid"])),
                          conf=[70.0] * len(tape["grid"]),
                          eq=[0.95] * len(tape["grid"]))}
    live = cr.build_live(tape, quiet)
    res = cr.simulate_live(tape, live, 0, start_balance=START,
                           table=_table(), cost_pct=0.0, max_entries=1)
    assert res["trades"][0]["why"] == "hold"


def test_the_stop_wins_the_bar_it_touches_even_when_the_watch_also_says_getout():
    """A resting stop is an order in the book; it fills before the close read."""
    low = [100.0] * 40
    low[WARM + 2] = 90.0
    frames = {"AAA": _frame(_flat(), low=low)}
    tape = _tape(frames)
    n = len(tape["grid"])
    em = np.full(n, np.nan)
    em[WARM + 2] = 0.90
    tables = {"AAA": _read(tape, "AAA", buy=_buy_from(n), conf=[70.0] * n,
                           eq=[0.95] * n, em=em)}
    live = cr.build_live(tape, tables)
    res = cr.simulate_live(tape, live, 0, start_balance=START,
                           table=_table(), cost_pct=0.0, max_entries=1)
    t = res["trades"][0]
    assert t["why"] == "stop"
    assert t["exit"] < t["entry"]          # the resting stop filled under entry
    assert t["ret_pct"] < 0


def test_the_lines_come_from_the_start_and_a_gap_through_the_stop_dies():
    """A gap straight through the stop is a DEAD run, and it stops trading."""
    opens = [100.0] * 40
    opens[WARM + 2] = 80.0                  # the bar AFTER the fill gaps
    low = [100.0] * 40
    low[WARM + 2] = 79.0
    frames = {"AAA": _frame(_flat(), low=low, opens=opens)}
    tape = _tape(frames)
    n = len(tape["grid"])
    tables = {"AAA": _read(tape, "AAA", buy=_buy_from(n), conf=[70.0] * n,
                           eq=[0.95] * n)}
    live = cr.build_live(tape, tables)
    res = cr.simulate_live(tape, live, 0, start_balance=START,
                           table=_table(cap=50_000.0, move=3.0), cost_pct=0.0)
    assert res["win_line"] == WIN and res["death_line"] == DEATH
    assert cb.grade(res)["result"] == "DEAD"
    assert res["ended"] == "death line"
    assert len(res["trades"]) == 1


def test_the_sizing_is_the_same_go_big_order_as_the_dip_arm():
    """Both arms size with `go_big_week.biggest()`, and say when it falls short."""
    frames = {"AAA": _frame(_flat())}
    tape = _tape(frames)
    n = len(tape["grid"])
    em = np.full(n, np.nan)
    em[1] = 0.9
    tables = {"AAA": _read(tape, "AAA", buy=[True] * n, conf=[70.0] * n,
                           eq=[0.95] * n, em=em)}
    live = cr.build_live(tape, tables)
    res = cr.simulate_live(tape, live, 0, start_balance=START,
                           table=_table(cap=200.0, move=3.0), cost_pct=0.0,
                           max_entries=1)
    t = res["trades"][0]
    assert t["limit"] == "capacity"
    assert t["size_usd"] == 200.0
    assert t["over_capacity"] is True
    assert t["goal_reachable"] is False
    assert t["shortfall_usd"] > 0


def test_the_two_arms_reach_the_same_tape_through_different_rules():
    """dip_turn stays reachable: live trades carry the champion's gate, it does not."""
    px, v = [], 100.0
    for i in range(240):
        v *= (1 - 0.006) if (i // 12) % 2 == 0 else (1 + 0.008)
        px.append(v)
    frames = {"AAA": _frame(px)}
    tape = _tape(frames)
    n = len(tape["grid"])
    tables = {"AAA": _read(tape, "AAA", buy=[True] * n, conf=[70.0] * n,
                           eq=[0.95] * n)}
    live = cr.build_live(tape, tables)
    quiet = lambda *a, **k: None
    lv = cr.run_arm(tape, live, table=_table(), stride=120, limit=2,
                    arm="live", log=quiet)
    dp = cr.run_arm(tape, None, table=_table(), stride=120, limit=2,
                    arm="dip_turn", log=quiet)
    assert lv["arm"] == "live" and dp["arm"] == "dip_turn"
    lv_trades = [t for r in lv["rows"] for t in r["res"]["trades"]]
    dp_trades = [t for r in dp["rows"] for t in r["res"]["trades"]]
    assert lv_trades and all("conf" in t for t in lv_trades)
    assert all("conf" not in t for t in dp_trades)


def test_the_replay_writes_nothing_to_the_live_account_or_the_ledger():
    """The replay is paper: the live account and the journal are untouched."""
    def md5(name):
        p = ROOT / name
        return hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else None
    before = (md5("contest_account.json"), md5("contest_trades.jsonl"))
    frames = {"AAA": _frame(_flat())}
    tape = _tape(frames)
    n = len(tape["grid"])
    em = np.full(n, np.nan)
    em[2] = 0.8
    tables = {"AAA": _read(tape, "AAA", buy=[True] * n, conf=[70.0] * n,
                           eq=[0.95] * n, em=em)}
    live = cr.build_live(tape, tables)
    cr.simulate_live(tape, live, 0, start_balance=START, table=_table())
    cr.run_arm(tape, live, table=_table(), stride=120, limit=1, arm="live",
               log=lambda *a, **k: None)
    after = (md5("contest_account.json"), md5("contest_trades.jsonl"))
    assert before == after
