"""THE CONTEST BACKFILL - every candle in the cache, fixed anchors, one account.

WHY THIS EXISTS (user rule, Nov 19). The forward-sim contract reads the
Scout's own fired closes from `contest_trades.jsonl`; inside one live window
that is 25 decisions over 8 days, which cannot say what the win rate is or how
fast +12% is reachable. The contest has been passed before, so the measurement
has to run over the WHOLE candle cache (`ohlcv_cache.db`: 1h bars, ~85 days,
every contest pair) instead of a week of ledger rows.

WHAT IT MEASURES
    For each START ANCHOR (one per day of cached history) a fresh paper
    account opens at the tier's start balance and trades forward only:

        * WIN   - the balance TOUCHES start x 1.12   (`contest_account.win_line`)
        * DEATH - the balance reaches start x 0.97   (`contest_account.death_line`)
        * OPEN  - the cache ends first

    Both lines are FIXED to the starting balance and never move with the
    running balance, which is the contest's rule and the reason a run that
    gives profit back is not a pass. Every verdict is
    `contest_account.standing()` itself; no contest rule is re-implemented.

THE DECISION (buy low, sell high, champion mover)
    At each closed 1h bar, across the contest pairs whose own 24-bar range is
    measurable:
        leader   - the cross-sectional 24h return is positive EXCESS against
                   that same bar's field (a mover, not a laggard);
        buy low  - the close sits in the lower `ENTRY_MAX` of the pair's own
                   trailing 24-bar range, so the buy is near the low of the
                   move rather than the top of it;
        champion - by default the DEEPEST such dip whose last `TURN_BARS`
                   bars are already up (a dip that has stopped falling), and
                   among those the coin whose own market takes the biggest
                   compliant order. `--entry leader_low` restores the leader
                   version. Both are measured on the cache: dip-then-turn
                   earns +0.206% per 24 bars against a -0.168% drift, the
                   leader version +0.162%.
    Entry is the NEXT bar's open (a decision at a close cannot fill in that
    close). Exit is the first of: the price stop, the plan's dollar take, the
    upper `EXIT_MIN` of the ENTRY bar's own range (sell high, fixed - a
    rolling top is not a sell-high), or `MAX_HOLD_BARS` of hold. Inside a bar
    the stop is checked before the target.

THE SIZE (GO BIG, per coin and per market)
    Every entry asks `go_big_week.biggest()` for the order: the smallest of the
    balance, the coin's measured capacity (1% of its median bar dollars over
    the whole backfilled history), the size its measured move needs to earn the
    dollars still missing to +12%, and the death-line headroom. A coin that
    cannot take what the goal needs is still traded at the biggest ticket its
    market allows, and the row says `over_capacity` / `goal_reachable: false` -
    never a silent arbitrary cap.

ADVISORY ONLY: reads the cache and the capacity store; writes no account
state, no ledger row, no order. The one file it may write is
`coin_history.json`, and only when `--backfill-history` is passed.

    python contest_backfill.py --backfill-history   rebuild capacity from cache
    python contest_backfill.py                      every anchor, real stores
    python contest_backfill.py --json               the same result as JSON
    python contest_backfill.py --stride 12          anchor every 12 bars
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import backtest_12pct_compare as bt
import coin_history as chist
import contest_account as ca
import go_big_week as gw
from config import TradingConfig
from spread_table import _clean

ROOT = Path(__file__).resolve().parent
DB = ROOT / "ohlcv_cache.db"

RANGE_BARS = 24          # 1 day of 1h bars: the range and the momentum window
ENTRY_MAX = 0.35         # buy only in the lower third of the pair's own range
EXIT_MIN = 0.90          # sell only in the TOP TENTH of the entry range
MAX_HOLD_BARS = 72       # 3 days: measured best on the cache (sweep in scratch)
MIN_BARS = RANGE_BARS * 2
ANCHOR_STRIDE = 24       # one start anchor per day of history
STOP_PCT_CAP = 0.50      # a dollar stop further than this cannot bind intraday
TAKE_PCT_CAP = 1.00
STOP_MAX_PCT = 3.0       # the price stop actually rested, as % of entry
R_MULT = 0.0             # 0 = no extra R floor; the range top is the sell
ENTRY_RULE = "dip_turn"  # measured on the cache: see scratch/_cb_entry_study.py
TURN_BARS = 3            # the recovery bar count a dip must be turning on


def contest_pairs() -> list[str]:
    """The challenge's assets, cleaned to the cache's bare-symbol form."""
    out: list[str] = []
    for p in TradingConfig().trading_pairs:
        c = _clean(p)
        if c and c not in out:
            out.append(c)
    return out


def load_cache(db: Path | str = DB,
               symbols: list[str] | None = None) -> dict[str, pd.DataFrame]:
    """Every cached 1h bar for the contest pairs, read-only, oldest first."""
    want = {s.upper() for s in (symbols or [])}
    con = sqlite3.connect(f"file:{Path(db).resolve()}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "select pair, ts, open, high, low, close, volume from ohlcv "
            "order by pair, ts").fetchall()
    finally:
        con.close()
    by_pair: dict[str, list] = {}
    for pair, ts, o, h, l, c, v in rows:
        sym = _clean(pair)
        if not sym or (want and sym not in want):
            continue
        if None in (o, h, l, c):
            continue
        by_pair.setdefault(sym, []).append(
            (int(ts), float(o), float(h), float(l), float(c), float(v or 0.0)))
    out: dict[str, pd.DataFrame] = {}
    for sym, recs in by_pair.items():
        if len(recs) < MIN_BARS:
            continue
        df = pd.DataFrame(recs, columns=["ts", "open", "high", "low", "close",
                                         "volume"])
        df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
        out[sym] = df[["ts", "open", "high", "low", "close",
                       "volume"]].astype(float)
    return out


def build_tape(frames: dict[str, pd.DataFrame]) -> dict:
    """One aligned view: per-pair arrays plus the cross-section at each bar.

    A pair that was not listed yet is NaN at those bars and is simply not a
    candidate. It is never back-filled, which would invent history.
    """
    grid = np.array(sorted({int(t) for df in frames.values()
                            for t in df["ts"].to_numpy(np.int64)}),
                    dtype=np.int64)
    pos_of = {int(t): i for i, t in enumerate(grid)}
    n = len(grid)
    syms = sorted(frames)
    tape = {"grid": grid, "symbols": syms, "frames": frames, "rows": {},
            "r24": np.full((len(syms), n), np.nan),
            "r3": np.full((len(syms), n), np.nan),
            "pos": np.full((len(syms), n), np.nan)}
    for si, sym in enumerate(syms):
        df = frames[sym]
        close = df["close"].to_numpy(float)
        high = df["high"].to_numpy(float)
        low = df["low"].to_numpy(float)
        low24 = pd.Series(low).rolling(RANGE_BARS,
                                       min_periods=RANGE_BARS).min().to_numpy(float)
        high24 = pd.Series(high).rolling(RANGE_BARS,
                                         min_periods=RANGE_BARS).max().to_numpy(float)
        r24 = close / np.roll(close, RANGE_BARS) - 1.0
        r24[:RANGE_BARS] = np.nan
        turn = close / np.roll(close, TURN_BARS) - 1.0
        turn[:TURN_BARS] = np.nan
        span = high24 - low24
        with np.errstate(divide="ignore", invalid="ignore"):
            where = np.where(span > 0, (close - low24) / span, np.nan)
        ts_ms = df["ts"].to_numpy(np.int64)
        gp = np.array([pos_of[int(t)] for t in ts_ms], dtype=np.int64)
        tape["rows"][sym] = {
            "ts": ts_ms, "open": df["open"].to_numpy(float), "high": high,
            "low": low, "close": close, "low24": low24, "high24": high24,
            "gpos": gp,
        }
        tape["r24"][si, gp] = r24
        tape["r3"][si, gp] = turn
        tape["pos"][si, gp] = where
    return tape


def candidates(tape: dict, k: int, *, entry_max: float = ENTRY_MAX,
               rule: str | None = None) -> list[dict]:
    """Movers that are also near their own low, strongest excess first."""
    r = tape["r24"][:, k]
    p = tape["pos"][:, k]
    ok = ~np.isnan(r)
    if not ok.any():
        return []
    xs = np.where(ok, r - float(np.nanmedian(r)), np.nan)
    turn = tape["r3"][:, k]
    if str(rule) == "dip_turn":
        # BUY LOW means the dip, not the leader: the coin is DOWN against the
        # field over the day, sits in the bottom of its own range, and has
        # already turned up over the last `TURN_BARS` bars. Measured on the
        # cache this carries the best forward return of the rules tested
        # (+0.206% per 24 bars against a -0.168% market drift).
        keep = ok & (xs < 0.0) & (p <= float(entry_max)) & (turn > 0.0)
    elif str(rule) == "leader_low":
        keep = ok & (xs > 0.0) & (p <= float(entry_max))
    else:
        raise ValueError(f"unknown entry rule {rule!r}")
    live = np.where(keep)[0]
    out = [{"symbol": tape["symbols"][int(si)], "side": int(si),
            "xs24": float(xs[si]), "pos": float(p[si])} for si in live]
    # strongest first; for a dip the deepest (most negative excess) is first
    out.sort(key=lambda c: c["xs24"] if str(rule or ENTRY_RULE) == "dip_turn"
             else -c["xs24"])
    return out


def _capacity_map(table: dict | None) -> dict[str, tuple[float, float]]:
    """{symbol: (capacity_usd, worst_move_pct)} from the backfilled store."""
    out: dict[str, tuple[float, float]] = {}
    for sym, rec in ((table or {}).get("coins") or {}).items():
        try:
            cap = float(rec.get("capacity_median_usd") or
                        rec.get("capacity_usd") or 0.0)
            move = float(rec.get("worst_move_pct") or 0.0)
        except (TypeError, ValueError):
            continue
        if cap > 0:
            out[str(sym).upper()] = (cap, move)
    return out


def pick(tape: dict, k: int, *, entry_max: float = ENTRY_MAX,
         caps: dict | None = None, balance: float | None = None,
         goal_usd: float | None = None, death_usd: float | None = None,
         rule: str | None = None) -> dict | None:
    """The champion mover that is ALSO near its own low, or None.

    WHEN THE GOAL NEEDS AN ORDER THE COIN CANNOT TAKE, that coin is not the
    champion for this contest. Among the qualifying movers the first one whose
    OWN market can absorb the order the missing dollars need wins, and only
    when no coin can is the strongest mover taken at whatever its market
    allows (the caller then records `over_capacity`). Without this the run
    churns $150 tickets on thin names while a $1,200 goal needs a liquid book.
    """
    cands = candidates(tape, k, entry_max=entry_max, rule=rule)
    if not cands:
        return None
    if not caps or not balance:
        return cands[0]
    room = (float(balance) - float(death_usd)) if death_usd is not None else None
    best, best_order = None, -1.0
    for c in cands[:16]:
        cap, move = caps.get(c["symbol"].upper(), (0.0, 0.0))
        order = _order_hint(cap, move, float(balance), goal_usd, room)
        if order > best_order:
            best, best_order = c, order
        if c is cands[0] and best is None:
            best = c
    return best or cands[0]


def _order_hint(cap: float, move: float, balance: float,
                goal_usd: float | None,
                headroom_usd: float | None) -> float:
    """The order `go_big_week.biggest()` would place, in closed form.

    Only the RANKING uses this: the order actually placed is always the one
    `biggest()` returns. Same four terms - balance, capacity, goal, headroom -
    so the coin picked is the one whose market takes the biggest compliant
    ticket, which is the most dollars per trade at one measured move.
    """
    if not (cap and cap > 0):
        return 0.0
    terms = [float(balance or 0.0), float(cap)]
    if goal_usd and goal_usd > 0 and move > 0:
        terms.append(float(goal_usd) / (move / 100.0))
    if headroom_usd is not None and move > 0:
        terms.append(max(0.0, float(headroom_usd) * 0.5 / (move / 100.0)))
    return min(terms)


def _stop_price(entry: float, size_usd: float, stop_usd: float) -> float | None:
    """The price at which the position has lost the plan's dollar stop."""
    if not (size_usd and size_usd > 0 and stop_usd and stop_usd > 0):
        return None
    frac = float(stop_usd) / float(size_usd)
    return entry * (1.0 - frac) if frac < STOP_PCT_CAP else None


def _take_price(entry: float, size_usd: float, take_usd: float) -> float | None:
    """The price at which the position has banked the plan's dollar take."""
    if not (size_usd and size_usd > 0 and take_usd and take_usd > 0):
        return None
    frac = float(take_usd) / float(size_usd)
    return entry * (1.0 + frac) if frac < TAKE_PCT_CAP else None


def sell_high_target(tape: dict, symbol: str, row: int, entry: float,
                     exit_min: float = EXIT_MIN) -> float:
    """The price the buy was timed against - FIXED at the entry bar.

    A rolling range top is not a sell-high: as the pair falls the trailing
    range follows it down, so a bounce inside the NEW range "sells high" at a
    loss. The target is the upper `exit_min` of the range the buy was judged
    in, and it never moves afterwards.
    """
    r = tape["rows"][symbol]
    lo, hi = float(r["low24"][row]), float(r["high24"][row])
    if np.isnan(lo) or np.isnan(hi) or hi <= lo:
        return max(float(entry), float(r["high"][row]))
    top = lo + float(exit_min) * (hi - lo)
    return max(top, float(entry) * 1.001)


def resolve_exit(tape: dict, symbol: str, row: int, *, entry: float,
                 size_usd: float, stop_usd: float, take_usd: float,
                 worst_move_pct: float | None = None,
                 exit_min: float = EXIT_MIN,
                 max_hold: int = MAX_HOLD_BARS) -> dict:
    """The first exit the position actually gets, scanning from `row`.

    `row` is the entry bar; exits can only happen after it. Inside one bar the
    stop is checked first, so a bar that touches both levels books the loss.

    THE STOP IS THE TIGHTER OF TWO PRICES. The plan's dollar stop is the
    account's own limit, but on a capacity-sized order (say $164 against a
    $100 stop) it sits 60% below entry and can never fill, which is how a run
    gives back 8.8% on one name. The coin's own measured adverse move is the
    exposure the headroom term already reserved for, so it stands in as the
    price stop whenever the dollar stop is the looser of the two - the worst
    case stays `size x worst_move`, which is the number `biggest()` reserved.
    """
    r = tape["rows"][symbol]
    stop_px = _stop_price(entry, size_usd, stop_usd)
    try:
        move = float(worst_move_pct) if worst_move_pct else None
    except (TypeError, ValueError):
        move = None
    stop_frac = min(float(move or 0.0), STOP_MAX_PCT) if move else STOP_MAX_PCT
    if stop_frac > 0:
        measured_px = entry * (1.0 - stop_frac / 100.0)
        stop_px = measured_px if stop_px is None else max(stop_px, measured_px)
    take_px = _take_price(entry, size_usd, take_usd)
    target = sell_high_target(tape, symbol, row, entry, exit_min=exit_min)
    # A range top a stop-width away is not a sell-high, it is a coin flip that
    # pays less than it risks. The resting sell sits at least R_MULT stops up.
    if stop_frac > 0:
        target = max(target, entry * (1.0 + R_MULT * stop_frac / 100.0))
    last = min(len(r["close"]) - 1, int(row) + int(max_hold))
    for j in range(int(row) + 1, last + 1):
        if stop_px is not None and r["low"][j] <= stop_px:
            return {"row": j, "px": min(float(r["open"][j]), stop_px),
                    "why": "stop", "ts": int(r["ts"][j])}
        if take_px is not None and r["high"][j] >= take_px:
            return {"row": j, "px": max(float(r["open"][j]), take_px),
                    "why": "take", "ts": int(r["ts"][j])}
        if r["high"][j] >= target:
            return {"row": j, "px": float(target), "why": "sell_high",
                    "ts": int(r["ts"][j])}
    j = last
    return {"row": j, "px": float(r["close"][j]), "why": "hold",
            "ts": int(r["ts"][j])}


def _frames_atrs(tape: dict) -> tuple[dict, dict]:
    """The frames the shared walk indexes, plus the ATR column its signature
    asks for on every event (our exits never read it)."""
    frames = tape.get("frames")
    if frames is None:
        raise RuntimeError("tape has no frames - build it with build_tape()")
    atrs = tape.get("_atrs")
    if atrs is None:
        atrs = {p: bt.atr14(df) for p, df in frames.items()}
        tape["_atrs"] = atrs
    return frames, atrs


def _bar_events(tape: dict) -> list:
    """One decision point per bar: the policy picks the coin, not the clock."""
    return [(pd.Timestamp(int(t), unit="ms", tz="UTC"), "", k)
            for k, t in enumerate(tape["grid"])]


def simulate(tape: dict, anchor_k: int, *, start_balance: float = 10_000.0,
             table: dict | None = None, contest_id: str | None = None,
             entry_max: float = ENTRY_MAX, exit_min: float = EXIT_MIN,
             max_hold: int = MAX_HOLD_BARS, max_entries: int | None = None,
             cost_pct: float | None = None,
             entry_rule: str | None = None, live: dict | None = None,
             exit_policy=None) -> dict:
    """One account from one anchor, forward only, never through a line.

    THE WALK IS NOT OURS ANY MORE: `backtest_12pct_compare.simulate` owns the
    chronological account (one trade at a time, the anchored win/death lines).
    This function supplies the POLICY through that engine's seams - who to buy
    (`reselect_fn`), how big (`size_fn`, the Go Big order), when to sell
    (`exit_fn`) - and re-shapes the engine's trade log into this record.
    """
    start = float(start_balance)
    win = round(start * (1.0 + ca.PROFIT_TARGET_PCT / 100.0), 2)
    death = round(start * (1.0 - ca.MAX_LOSS_PCT / 100.0), 2)
    stop_usd, take_usd = ca.go_big_marks(start)
    cost = float(ca.COST_ROUNDTRIP_PCT if cost_pct is None else cost_pct)
    caps = _capacity_map(table)
    rule = str(entry_rule or ENTRY_RULE)
    frames, atrs = _frames_atrs(tape)
    skips: list[dict] = []
    sized: dict = {}
    blocked = {"row": -1}

    def reselect(ctx):
        k = int(ctx["i"])
        if k < 0 or k >= len(tape["grid"]):
            return None
        # the bar that closed a trade cannot also open the next one: the exit
        # books at that bar's close, so the next signal has a later bar (the
        # rule this study was measured under)
        if k <= blocked["row"]:
            return None
        if rule == "live":
            si = int(live["crown"][k]) if live is not None else -1
            if si < 0:
                return None
            sym = tape["symbols"][si]
        else:
            sig = pick(tape, k, entry_max=entry_max, caps=caps,
                       balance=ctx["balance"],
                       goal_usd=max(0.0, win - ctx["balance"]),
                       death_usd=death, rule=rule)
            if sig is None:
                return None
            sym = sig["symbol"]
        r = tape["rows"][sym]
        ts = int(tape["grid"][k])
        gi = int(np.searchsorted(r["ts"], ts))
        if (gi >= len(r["ts"]) or int(r["ts"][gi]) != ts
                or gi + 1 >= len(r["close"])):
            return None
        return (sym, gi + 1, float(r["open"][gi + 1]))

    def size(pair, balance, entry, ctx):
        sz = gw.biggest(pair, balance, table, headroom_usd=balance - death,
                        goal_usd=max(0.0, win - balance))
        if not sz.get("ok"):
            skips.append({"ts": int(tape["grid"][int(ctx["i"])]),
                          "pair": pair, "limit": sz.get("limit"),
                          "why": str(sz.get("why") or "")[:200]})
            return {"ok": False}
        sized[pair] = sz
        return {"ok": True, "usd": float(sz["usd"]),
                "limit": sz.get("limit"),
                "capacity_usd": sz.get("capacity_usd"),
                "goal_usd": sz.get("goal_usd"),
                "goal_size_usd": sz.get("goal_size_usd"),
                "goal_reachable": bool(sz.get("goal_reachable")),
                "over_capacity": bool(sz.get("over_capacity")),
                "shortfall_usd": sz.get("shortfall_usd")}

    def exit_at(pair, row, entry, size_usd, ctx):
        sz = sized.get(pair) or {}
        move = sz.get("worst_move_pct")
        if exit_policy is not None:
            ex = exit_policy(tape, pair, row, entry=entry,
                             size_usd=size_usd, stop_usd=stop_usd,
                             take_usd=take_usd, worst_move_pct=move,
                             max_hold=max_hold)
        else:
            ex = resolve_exit(tape, pair, row, entry=entry,
                              size_usd=size_usd, stop_usd=stop_usd,
                              take_usd=take_usd, worst_move_pct=move,
                              exit_min=exit_min, max_hold=max_hold)
        # the engine's seam key is "extra"; it lands on the trade as "meta"
        blocked["row"] = int(ex["row"])
        # the sizing belongs to THIS trade, not to the pair: a coin that is
        # bought twice at different balances must not report the later order
        return {"px": ex["px"], "row": int(ex["row"]), "why": ex["why"],
                "extra": {"entry_px": entry, "exit_px": float(ex["px"]),
                          "worst_move_pct": move,
                          "size_usd": float(size_usd),
                          "limit": sz.get("limit"),
                          "capacity_usd": sz.get("capacity_usd"),
                          "goal_usd": sz.get("goal_usd"),
                          "goal_size_usd": sz.get("goal_size_usd"),
                          "goal_reachable": bool(sz.get("goal_reachable")),
                          "over_capacity": bool(sz.get("over_capacity")),
                          "shortfall_usd": sz.get("shortfall_usd")}}

    run = bt.simulate(frames, _bar_events(tape), atrs, None, None,
                      start=int(anchor_k), reselect_fn=reselect,
                      size_fn=size, exit_fn=exit_at, cost_pct=cost,
                      start_balance=start, win_pct=ca.PROFIT_TARGET_PCT,
                      death_pct=ca.MAX_LOSS_PCT, max_trades=max_entries)

    trades: list[dict] = []
    low_stress = start
    for tr in run.get("trade_log") or []:
        m = tr.get("meta") or {}
        size_usd = float(m.get("size_usd") or tr.get("size") or 0.0)
        pnl = float(tr.get("pnl") or 0.0)
        before = float(tr.get("balance_after") or start) - pnl
        move = m.get("worst_move_pct")
        try:
            stress = (before - min(stop_usd, size_usd * abs(float(move)) / 100.0)
                      if move else before - stop_usd)
        except (TypeError, ValueError):
            stress = before - stop_usd
        low_stress = min(low_stress, stress)
        entry_px = float(m.get("entry_px") or 0.0)
        exit_px = float(m.get("exit_px") or 0.0)
        sz = m or sized.get(tr["pair"]) or {}
        rows = tape["rows"][tr["pair"]]
        ei = int(tr.get("entry_i", 0))
        xi = int(tr.get("exit_i", ei))
        rec = {
            # the FILL bar and the EXIT bar, not the signal bar: the engine
            # stamps the event's own time, and the fill is one bar later
            "entry_ts": int(rows["ts"][ei]) if ei < len(rows["ts"]) else 0,
            "exit_ts": int(rows["ts"][xi]) if xi < len(rows["ts"]) else 0,
            "pair": tr["pair"], "side": None, "size_usd": round(size_usd, 2),
            "limit": sz.get("limit"), "capacity_usd": sz.get("capacity_usd"),
            "goal_usd": sz.get("goal_usd"),
            "goal_size_usd": sz.get("goal_size_usd"),
            "goal_reachable": bool(sz.get("goal_reachable")),
            "over_capacity": bool(sz.get("over_capacity")),
            "shortfall_usd": sz.get("shortfall_usd"),
            "entry": round(entry_px, 8), "exit": round(exit_px, 8),
            "why": tr.get("reason"),
            "ret_pct": round((exit_px / entry_px - 1.0) * 100.0 - cost, 4)
            if entry_px else None,
            "pnl_usd": round(pnl, 2), "balance_before": round(before, 2),
            "balance_after": round(float(tr.get("balance_after") or 0.0), 2),
            "held_bars": int(tr.get("exit_i", 0)) - int(tr.get("entry_i", 0)),
        }
        if rule == "live" and live is not None:
            sig_k = max(0, ei - 1)
            si = int(live["crown"][sig_k]) if sig_k < len(live["crown"]) else -1
            if si >= 0:
                c = live["conf"][si][sig_k]
                q = live["eq"][si][sig_k]
                rec["conf"] = None if np.isnan(c) else round(float(c), 2)
                rec["eq"] = None if np.isnan(q) else round(float(q), 4)
        trades.append(rec)

    outcome = str(run.get("outcome") or "open")
    end_ts = (run.get("end_time") or
              pd.Timestamp(int(tape["grid"][-1]), unit="ms", tz="UTC"))
    if outcome == "won":
        ended = "win line"
    elif outcome == "deathline":
        ended = "death line"
    else:
        ended = "tape end"
    final = float(run.get("final_balance") or start)
    state = {"tier": int(round(start)),
             # the owner's name for the contest start; legacy key kept readable
             "contest_size": round(start, 2), "start_balance": start,
             "current_balance": round(final, 2),
             "contest_high": round(float(run.get("max_balance") or start), 2),
             "peak_balance": round(float(run.get("max_balance") or start), 2),
             "contest_high_at": str(end_ts),
             "contest_id": contest_id or _iso(int(tape["grid"][int(anchor_k)])),
             "updated_at": str(end_ts)}
    return {"state": state, "trades": trades, "skips": skips,
            "balance_in": start,             "balance_out": round(final, 2),
            "contest_high": round(float(run.get("max_balance") or start), 2),
            "peak": round(float(run.get("max_balance") or start), 2),
            "low": round(float(run.get("min_balance") or start), 2),
            "low_stress": round(low_stress, 2), "win_line": win,
            "death_line": death, "ended": ended,
            "anchor_ts": int(tape["grid"][int(anchor_k)]),
            "days": round((pd.Timestamp(end_ts).value / 10**6
                           - int(tape["grid"][int(anchor_k)])) / 86_400_000.0, 2)}


def grade(result: dict) -> dict:
    """The ONE grader - no contest rule is re-implemented here."""
    return ca.standing(result["state"])


def run_backfill(tape: dict, *, start_balance: float = 10_000.0,
                 table: dict | None = None, stride: int = ANCHOR_STRIDE,
                 limit: int | None = None, **kw) -> dict:
    """Every anchor in the cached history, one fresh account each."""
    n = len(tape["grid"])
    starts = list(range(MIN_BARS, max(MIN_BARS, n - 2), max(1, int(stride))))
    if limit:
        starts = starts[:int(limit)]
    rows = []
    for k in starts:
        res = simulate(tape, k, start_balance=start_balance, table=table, **kw)
        st = grade(res)
        rows.append({
            "anchor": _iso(res["anchor_ts"]), "result": st["result"],
            "ended": res["ended"], "days": res["days"],
            "balance_out": res["balance_out"], "contest_high": res["contest_high"],
            "low": res["low"], "low_stress": res["low_stress"],
            "buffer_usd": st["buffer_usd"], "entries": len(res["trades"]),
            "skips": len(res["skips"]),
            "over_capacity": sum(1 for t in res["trades"] if t["over_capacity"]),
            "goal_unreachable": sum(1 for t in res["trades"]
                                    if not t["goal_reachable"]),
        })
    won = [r for r in rows if r["result"] == "WON"]
    dead = [r for r in rows if r["result"] == "DEAD"]
    days = sorted(r["days"] for r in won)
    return {
        "anchors": len(rows), "rows": rows, "won": len(won), "dead": len(dead),
        "open": len(rows) - len(won) - len(dead),
        "win_rate_pct": round(100.0 * len(won) / len(rows), 2) if rows else None,
        "death_rate_pct": round(100.0 * len(dead) / len(rows), 2) if rows else None,
        "days_to_win_median": _pct(days, 0.50),
        "days_to_win_p25": _pct(days, 0.25),
        "days_to_win_p75": _pct(days, 0.75),
        "days_to_win_best": days[0] if days else None,
        "entries_median": _pct(sorted(r["entries"] for r in rows), 0.50),
        "trades": sum(r["entries"] for r in rows),
        "skips": sum(r["skips"] for r in rows),
        "over_capacity": sum(r["over_capacity"] for r in rows),
        "goal_unreachable": sum(r["goal_unreachable"] for r in rows),
        "worst_low_stress": min((r["low_stress"] for r in rows), default=None),
        "worst_buffer_usd": min((r["buffer_usd"] for r in rows), default=None),
        "start_balance": float(start_balance),
        "win_line": round(float(start_balance)
                          * (1.0 + ca.PROFIT_TARGET_PCT / 100.0), 2),
        "death_line": round(float(start_balance)
                            * (1.0 - ca.MAX_LOSS_PCT / 100.0), 2),
        "tape": {"bars": n, "pairs": len(tape["symbols"]),
                 "first": _iso(int(tape["grid"][0])),
                 "last": _iso(int(tape["grid"][-1]))},
    }


def compare(arms: list) -> str:
    """One line per arm, so two rules on the same tape are read side by side."""
    hdr = (f"{'arm':<10}{'anchors':>8}{'WON':>5}{'DEAD':>5}{'OPEN':>6}"
           f"{'avg out':>11}{'median':>11}{'best high':>12}{'worst low':>12}"
           f"{'trades':>8}")
    out = [hdr, "-" * len(hdr)]
    for name, res in arms:
        outs = [r["balance_out"] for r in res["rows"]]
        highs = [r["contest_high"] for r in res["rows"]]
        lows = [r["low"] for r in res["rows"]]
        out.append(
            f"{name:<10}{res['anchors']:>8}{res['won']:>5}{res['dead']:>5}"
            f"{res['open']:>6}{sum(outs) / len(outs):>11,.2f}"
            f"{float(np.median(outs)):>11,.2f}{max(highs):>12,.2f}"
            f"{min(lows):>12,.2f}{res['trades']:>8}")
    return "\n".join(out)


def report(res: dict) -> str:
    t = res["tape"]
    lines = []
    add = lines.append
    add("CONTEST BACKFILL - every cached 1h bar, fixed anchors, one account each")
    add(f"tape: {t['pairs']} pairs x {t['bars']} bars   {t['first']} .. {t['last']}")
    add(f"anchors: {res['anchors']} fresh ${res['start_balance']:,.0f} accounts")
    add(f"lines : win ${res['win_line']:,.2f} (+12%)  death "
        f"${res['death_line']:,.2f} (-3%)  BOTH FIXED TO THE START")
    add("")
    add(f"WON   {res['won']:>4}  ({res['win_rate_pct']}%)")
    add(f"DEAD  {res['dead']:>4}  ({res['death_rate_pct']}%)")
    add(f"OPEN  {res['open']:>4}  (cache ended first)")
    add("")
    add(f"days to +12% : median {res['days_to_win_median']}  "
        f"p25 {res['days_to_win_p25']}  p75 {res['days_to_win_p75']}  "
        f"best {res['days_to_win_best']}")
    add(f"entries/run  : median {res['entries_median']}  total "
        f"{res['trades']}  skips {res['skips']}")
    add(f"sizing       : {res['over_capacity']} entries over the coin's capacity, "
        f"{res['goal_unreachable']} short of the goal")
    add(f"low-water    : worst measured mark ${res['worst_low_stress']:,.2f} "
        f"(buffer ${res['worst_buffer_usd']:,.2f} vs the death line)")
    add("")
    add("  anchor            result  ended        days        out  entries")
    for r in res["rows"]:
        add(f"  {r['anchor'][:16]}  {r['result']:<7} {r['ended'][:11]:<11} "
            f"{r['days']:>6.2f}  ${r['balance_out']:>9,.2f} {r['entries']:>6}")
    add("")
    add("graded by contest_account.standing() - no rule re-implemented here")
    return "\n".join(lines)


def backfill_history(days: int = 0, db: Path | str = DB) -> dict:
    """Rebuild `coin_history.json` from the WHOLE candle cache (user rule)."""
    frames = load_cache(db)
    if not frames:
        return chist.load()
    # Costs ride along from the shipped `spread_table.cost_gate` (the same
    # measurement the live gate reads), so a capacity rebuild never leaves a
    # coin's toll blank.
    costs = {}
    try:
        import spread_table as st
        for sym in frames:
            g = st.cost_gate(sym)
            costs[sym] = {"rt_pct": g.get("rt_pct"),
                          "verdict": g.get("verdict"),
                          "measured": g.get("measured")}
    except Exception:
        costs = {}
    return chist.backfill(frames, costs=costs, days=int(days or 0),
                          source="ohlcv_cache")


def _iso(ts_ms: int) -> str:
    return datetime.fromtimestamp(int(ts_ms) / 1000.0,
                                  timezone.utc).isoformat(timespec="seconds")


def _pct(xs: list, q: float):
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--start", type=float, default=None,
                    help="anchor balance (default: the live tier's start)")
    ap.add_argument("--stride", type=int, default=ANCHOR_STRIDE,
                    help="bars between anchors (24 = one per day)")
    ap.add_argument("--limit", type=int, default=None, help="first N anchors")
    ap.add_argument("--entry-max", type=float, default=ENTRY_MAX)
    ap.add_argument("--entry", choices=("dip_turn", "leader_low"),
                    default=ENTRY_RULE, help="the entry rule to replay")
    ap.add_argument("--arm", choices=("dip_turn", "leader_low", "live", "both"),
                    default=None,
                    help="live = the Scout's champion + getout (contest_live_"
                         "replay); both = live beside dip_turn")
    ap.add_argument("--precompute", action="store_true",
                    help="rebuild the live read cache before the live arm")
    ap.add_argument("--force", action="store_true",
                    help="force the live read cache rebuild")
    ap.add_argument("--exit-min", type=float, default=EXIT_MIN)
    ap.add_argument("--backfill-history", action="store_true",
                    help="rebuild coin_history.json from the whole cache first")
    ap.add_argument("--days", type=int, default=0,
                    help="history days for --backfill-history (0 = all cached)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.backfill_history:
        table = backfill_history(args.days)
        print(f"coin_history rebuilt from the cache: "
              f"{len(table.get('coins') or {})} coins, "
              f"{table.get('days_seen')} days, participation "
              f"{float(table.get('participation') or 0):.0%}")

    try:
        table = chist.load()
    except Exception:
        table = None
    start = args.start
    if start is None:
        _standing = ca.standing()
        start = float(_standing.get("start_balance")
                      or _standing.get("contest_size") or 0.0)
    frames = load_cache(symbols=contest_pairs())
    if not frames:
        print("no cached candles for the contest pairs", file=sys.stderr)
        return 1
    tape = build_tape(frames)
    kw = dict(start_balance=float(start), table=table, stride=args.stride,
              limit=args.limit, entry_max=args.entry_max,
              exit_min=args.exit_min)
    arms: list[tuple[str, dict]] = []
    want = args.arm or args.entry
    if want in ("live", "both"):
        import contest_live_replay as cr
        if args.precompute:
            cr.precompute(tape["symbols"], force=args.force)
        tables = cr.load_tables(tape["symbols"])
        if not tables:
            print("no live read cache - run with --precompute", file=sys.stderr)
            return 2
        live = cr.build_live(tape, tables)
        def _exit_policy(t, pair, row, **x):
            return cr.live_exit(t, live, pair, row, **x)

        arms.append(("live", run_backfill(tape, entry_rule="live",
                                          live=live,
                                          exit_policy=_exit_policy,
                                          **kw)))
    if want in ("both", "dip_turn", "leader_low"):
        rule = "dip_turn" if want == "both" else want
        arms.append((rule, run_backfill(tape, entry_rule=rule, **kw)))
    res = arms[0][1]
    if args.json:
        print(json.dumps({name: r for name, r in arms}, indent=1, default=str))
    else:
        print(f"OHLCV {res['tape']['pairs']} pairs x {res['tape']['bars']} bars")
        for name, r in arms:
            print()
            print(f"== {name} ==")
            print(report(r))
        if len(arms) > 1:
            print()
            print(compare(arms))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
