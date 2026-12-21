"""The candle backfill: fixed anchors, the dip entry, the sell-high, the size.

Every test builds its own tiny tape, so nothing here reads the cache, the
capacity store, the live account or the ledger. The verdict always comes from
`contest_account.standing()`; these tests check that the replay feeds it a
state whose lines are the STARTING balance's, not the running balance's.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib

import numpy as np
import pandas as pd

import contest_account as ca
import contest_backfill as cb

START = 10_000.0
WIN = 11_200.0
DEATH = 9_700.0


def _frame(prices, start="2026-01-01"):
    """An hourly OHLC frame whose bar range is +-0.2% around the close."""
    ts = pd.date_range(start, periods=len(prices), freq="h", tz="UTC")
    close = np.asarray(prices, dtype=float)
    df = pd.DataFrame({
        "ts": (ts.astype("int64") // 10**6).to_numpy(),
        "open": close, "high": close * 1.002, "low": close * 0.998,
        "close": close, "volume": np.full(len(close), 1_000_000.0),
    })
    df.index = ts
    return df


def _table(cap=50_000.0, move=3.0, **coins):
    out = {"participation": 0.01,
           "coins": {"AAA": {"days": 9, "capacity_usd": cap,
                             "capacity_median_usd": cap,
                             "worst_move_pct": move}}}
    for sym, (c, m) in coins.items():
        out["coins"][sym] = {"days": 9, "capacity_usd": c,
                             "capacity_median_usd": c, "worst_move_pct": m}
    return out


def _sawtooth(cycles=12, down=0.010, up=0.013, base=100.0):
    """Falls 12 bars, then rises 12 bars, with a net upward drift."""
    px, out = base, []
    for _ in range(cycles):
        for _i in range(12):
            px *= (1 - down)
            out.append(px)
        for _i in range(12):
            px *= (1 + up)
            out.append(px)
    return out


def _falling(n=400, step=0.004, base=100.0):
    px, out = base, []
    for i in range(n):
        px *= (1 - step)
        out.append(px)
    return out


def test_the_lines_are_fixed_to_the_start_not_the_balance():
    """A touched win line is WON, a line 3% under the start is DEAD."""
    won = ca.standing({"start_balance": START, "current_balance": 11_150.0,
                       "peak_balance": 11_300.0,
                       "contest_id": "2026-11-01T00:00:00+00:00"})
    assert won["win_line"] == WIN and won["death_line"] == DEATH
    assert won["result"] == "WON"
    alive = ca.standing({"start_balance": START, "current_balance": 11_150.0,
                         "peak_balance": 11_150.0,
                         "contest_id": (datetime.now(ca.MST)
                                        - timedelta(days=3)).isoformat()})
    assert alive["result"] == "ALIVE"          # +11.5% is not +12%
    dead = ca.standing({"start_balance": START, "current_balance": 9_690.0,
                        "peak_balance": 10_200.0,
                        "contest_id": "2026-11-01T00:00:00+00:00"})
    assert dead["result"] == "DEAD"


def test_the_run_carries_the_start_lines():
    tape = cb.build_tape({"AAA": _frame(_sawtooth())})
    res = cb.simulate(tape, 48, start_balance=START, table=_table(),
                      cost_pct=0.0)
    assert res["win_line"] == WIN
    assert res["death_line"] == DEATH
    assert res["state"]["start_balance"] == START
    assert cb.grade(res)["win_line"] == WIN


def test_a_dip_that_never_turns_is_never_bought():
    """dip_turn needs the last bars UP: a pure slide has no signal at all."""
    tape = cb.build_tape({"AAA": _frame(_falling())})
    res = cb.simulate(tape, 48, start_balance=START, table=_table(),
                      cost_pct=0.0, entry_rule="dip_turn")
    assert res["trades"] == []
    assert res["balance_out"] == START


def _two(rise=0.004, n=600):
    """A faller plus a steady riser, so the faller has negative excess."""
    return {"AAA": _frame(_sawtooth(cycles=n // 24)), "BBB": _frame([100.0 * (1 + rise) ** i for i in range(n)])}


def test_buy_low_never_buys_the_top_of_the_range():
    """Every entry sits in the lower third of its own 24-bar range.

    The position is read back from the tape at the SIGNAL bar (the bar before
    the fill), which is the only bar the decision could see.
    """
    tape = cb.build_tape(_two())
    res = cb.simulate(tape, 48, start_balance=START, table=_table(),
                      cost_pct=0.0, entry_rule="dip_turn")
    assert res["trades"], "the sawtooth must produce dip entries"
    rows = tape["rows"]
    for t in res["trades"]:
        r = rows[t["pair"]]
        gi = int(np.searchsorted(r["ts"], t["entry_ts"])) - 1
        lo, hi = float(r["low24"][gi]), float(r["high24"][gi])
        pos = (float(r["close"][gi]) - lo) / (hi - lo)
        assert pos <= cb.ENTRY_MAX + 1e-9


def test_a_sell_high_is_never_a_loss():
    """The target is the ENTRY bar's range top, so it cannot ratchet down."""
    tape = cb.build_tape(_two())
    res = cb.simulate(tape, 48, start_balance=START, table=_table(),
                      cost_pct=0.0, entry_rule="dip_turn")
    sells = [t for t in res["trades"] if t["why"] == "sell_high"]
    assert sells, "the rising re-entry must reach a sell-high"
    assert all(t["ret_pct"] > 0 for t in sells)


def test_the_coin_capacity_caps_the_order_and_says_so():
    """A $200 book gets a $200 order, flagged over capacity, not silently cut."""
    tape = cb.build_tape(_two())
    table = _table(cap=200.0, move=3.0)
    res = cb.simulate(tape, 48, start_balance=START, table=table, cost_pct=0.0,
                      entry_rule="dip_turn")
    first = res["trades"][0]
    assert first["size_usd"] == 200.0
    assert first["limit"] == "capacity"
    assert first["capacity_usd"] == 200.0
    assert first["over_capacity"] is True
    assert first["goal_reachable"] is False
    assert first["goal_size_usd"] > first["capacity_usd"]


def test_a_stop_can_never_slice_through_the_death_line():
    """The headroom term sizes the order so a normal stop cannot cross it.

    This is the guarantee the 0.5 bar buys: on a slide with a 3% stop the run
    walks down to the line and the LAST order is shrunk until it cannot cross.
    """
    prices, px = [], 100.0
    for i in range(700):                       # 4 bars down, 4 bars up, lower
        px *= 0.975 if (i % 8) < 4 else 1.012
        prices.append(px)
    tape = cb.build_tape({"AAA": _frame(prices),
                          "BBB": _frame([100.0 * 1.004 ** i for i in range(700)])})
    res = cb.simulate(tape, 48, start_balance=START, table=_table(), cost_pct=0.0)
    assert res["trades"], "the slide must trade"
    assert res["balance_out"] > DEATH
    assert cb.grade(res)["result"] != "DEAD"


def test_a_gap_through_the_stop_is_DEAD_and_stops_the_run():
    """A 45% overnight gap fills far below the stop; that is a death, not a
    stop, and the replay must stop trading there."""
    prices, px = [], 100.0
    for i in range(400):
        px *= 0.975 if (i % 8) < 4 else 1.012
        prices.append(px)

    def _build(px_list):
        return cb.build_tape(
            {"AAA": _frame(px_list),
             "BBB": _frame([100.0 * 1.004 ** i for i in range(len(px_list))])})

    # find where the FIRST position actually opens, then gap the tape there
    first = cb.simulate(_build(prices), 48, start_balance=START,
                        table=_table(), cost_pct=0.0, max_entries=1)
    entry_ts = first["trades"][0]["entry_ts"]
    row = int(np.searchsorted(_build(prices)["rows"]["AAA"]["ts"], entry_ts))
    crash = prices[row] * 0.55                 # the bar AFTER the fill gaps down
    gapped = prices[:row + 1] + [crash] * 120
    tape = _build(gapped)
    res = cb.simulate(tape, 48, start_balance=START, table=_table(), cost_pct=0.0)
    assert res["ended"] == "death line"
    assert cb.grade(res)["result"] == "DEAD"
    assert res["balance_out"] <= DEATH
    after = [t for t in res["trades"] if t["balance_before"] <= DEATH]
    assert after == [], "no trade may open once the account is through the line"


def test_the_verdict_is_the_one_grader(monkeypatch):
    seen = {}

    def spy(state=None):
        seen["state"] = state
        return {"result": "ALIVE", "win_line": WIN, "death_line": DEATH,
                "buffer_usd": 1.0}

    monkeypatch.setattr(cb.ca, "standing", spy)
    tape = cb.build_tape(_two())
    res = cb.simulate(tape, 48, start_balance=START, table=_table(), cost_pct=0.0)
    assert cb.grade(res)["result"] == "ALIVE"
    assert seen["state"]["current_balance"] == res["balance_out"]
    assert seen["state"]["peak_balance"] == res["peak"]


def test_the_backfill_writes_no_account_and_no_ledger(tmp_path, monkeypatch):
    account = tmp_path / "contest_account.json"
    ledger = tmp_path / "contest_trades.jsonl"
    account.write_text('{"tier": 10000, "current_balance": 9982.77}',
                       encoding="utf-8")
    ledger.write_text('{"pair": "X/USD"}\n', encoding="utf-8")
    before = {p: hashlib.md5(p.read_bytes()).hexdigest() for p in (account, ledger)}
    monkeypatch.setattr(cb.ca, "STATE_FILE", account)
    tape = cb.build_tape(_two())
    cb.run_backfill(tape, start_balance=START, table=_table(), stride=120,
                    cost_pct=0.0)
    after = {p: hashlib.md5(p.read_bytes()).hexdigest() for p in before}
    assert after == before
