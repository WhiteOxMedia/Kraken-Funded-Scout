"""Before/after backtest: current live exits vs. the faster-to-+12% candidate.

Read-only. Uses the Console's cached public Kraken 1h candles
(ohlcv_cache.db, opened mode=ro). No keys, no account calls, no orders.

Entries (identical for both): strategy.evaluate_strategy on a rolling window,
buy signals with confidence >= config.min_confidence.

Exits:
  BEFORE (live rule): stop = entry - ATR14 * atr_multiplier,
                      target = entry + (entry - stop) * risk_reward_ratio.
  AFTER  (candidate): stop = entry * (1 - 2.0%), target = entry * (1 + 3.0%).
  Inside one candle, the stop is assumed to fill before the target (pessimistic).
  A gap past a level fills at that candle's open.

Sizing (identical): TRADE_FRACTION of the running balance per trade, one open
position at a time, one shared account across all pairs.
Run ends when balance >= start * 1.12 (win) or <= start * 0.97 (death line).

Usage: python -X utf8 backtest_12pct_compare.py
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

import survival_guard as sg
from config import TradingConfig
from strategy import evaluate_strategy

ROOT = Path(__file__).resolve().parent
DB = ROOT / "ohlcv_cache.db"
OUT = ROOT / "backtest_12pct_compare_report.json"

START = 1000.0
WIN_PCT = 12.0
DEATH_PCT = 3.0
TRADE_FRACTION = 0.10
WARMUP = 60
MAX_HOLD = 24 * 14          # forced exit after 14 days (1h candles)
CAND_STOP_PCT = 2.0
CAND_TARGET_PCT = 3.0
WINDOWS = [("2026-08-17", "2026-09-18"), ("2026-09-18", "2026-10-19"),
           ("2026-10-19", "2026-11-10")]   # non-overlapping, UTC, end-exclusive


def load_pairs(con: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    pairs = [r[0] for r in con.execute("select distinct pair from ohlcv order by pair")]
    for p in pairs:
        df = pd.read_sql_query(
            "select ts, open, high, low, close, volume from ohlcv where pair=? order by ts",
            con, params=(p,))
        if len(df) < WARMUP + 10:
            continue
        df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
        out[p] = df[["open", "high", "low", "close", "volume"]].astype(float)
    return out


def atr14(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - prev).abs(),
                    (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(14).mean()


def live_levels(entry: float, a: float, cfg: TradingConfig) -> tuple[float, float] | None:
    stop = entry - a * cfg.atr_multiplier
    risk = entry - stop
    if risk <= 0:
        return None
    return stop, entry + risk * cfg.risk_reward_ratio


def candidate_levels(entry: float, a: float, cfg: TradingConfig) -> tuple[float, float] | None:
    return entry * (1 - CAND_STOP_PCT / 100), entry * (1 + CAND_TARGET_PCT / 100)


def _scan_pair(p: str) -> list:
    """Worker: entry signals for one pair, read-only from the cache."""
    cfg = TradingConfig()
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    df = pd.read_sql_query(
        "select ts, open, high, low, close, volume from ohlcv where pair=? order by ts",
        con, params=(p,))
    con.close()
    df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df[["open", "high", "low", "close", "volume"]].astype(float)
    out = []
    for i in range(WARMUP, len(df) - 1):
        sig = evaluate_strategy(df.iloc[: i + 1], cfg)
        if sig.action == "buy" and (sig.confidence or 0) >= cfg.min_confidence:
            out.append((str(df.index[i]), p, i))
    return out


def collect_entries(pair_frames: dict[str, pd.DataFrame], cfg: TradingConfig) -> list:
    import multiprocessing as mp
    pairs = list(pair_frames)
    events = []
    with mp.Pool(processes=max(1, (mp.cpu_count() or 2) - 1)) as pool:
        for n, res in enumerate(pool.imap_unordered(_scan_pair, pairs), 1):
            events.extend(res)
            print(f"scanned {n}/{len(pairs)} pairs", flush=True)
    events = [(pd.Timestamp(t), p, i) for t, p, i in events]
    events.sort(key=lambda e: e[0])
    return events


_ARR_CACHE: dict = {}
_TRADE_CACHE: dict = {}


def _arrays(pair_frames):
    """Numpy views of each pair frame (same values, far less per-candle overhead
    than df[col].iloc[j] in the inner stop/target loop)."""
    key = id(pair_frames)
    hit = _ARR_CACHE.get(key)
    if hit is not None and hit[0] is pair_frames:
        return hit[1]
    out = {}
    for p, df in pair_frames.items():
        out[p] = (df["open"].to_numpy(dtype=float),
                  df["low"].to_numpy(dtype=float),
                  df["high"].to_numpy(dtype=float),
                  df["close"].to_numpy(dtype=float),
                  df.index)
    _ARR_CACHE.clear()
    _ARR_CACHE[key] = (pair_frames, out)
    return out


def simulate(pair_frames, events, atrs, levels_fn, cfg: TradingConfig, end=None,
             start: int = 0, guard=None, *, size_fn=None, exit_fn=None,
             cost_pct: float = 0.0, start_balance: float | None = None,
             win_pct: float | None = None, death_pct: float | None = None,
             reselect_fn=None, max_trades: int | None = None) -> dict:
    """One chronological account. `guard` (survival_guard.Guard, in-memory)
    is the SAME brake the live entry gate uses: a pause armed by a closed
    trade skips new entries until its cooldown expires, and the first entries
    after the reset carry the probe size. `guard=None` is the no-guard
    baseline the report keeps for comparison.

    The walk is shared with the contest engines (they used to carry their own
    copy of it). Three OPTIONAL seams carry a different policy without a
    second walk, and the defaults are byte-for-byte the shipped behaviour:

      * `size_fn(pair, balance, entry, ctx)` -> {"usd": ..., "ok": bool,
        **meta}. Absent: `TRADE_FRACTION` of the balance, as before.
      * `exit_fn(pair, i, entry, size_usd, ctx)` -> {"px", "row", "why",
        "extra"?, "hold_expired"?}. Absent: `levels_fn`'s stop/target scan.
        A path-dependent exit (the exit watch's getout) cannot be a pair of
        levels, which is why this seam exists at all.
      * `cost_pct`: the round trip charged on the notional. Default 0.0 is
        the shipped harness, which books no fee.
      * `reselect_fn(ctx)` -> (pair, bar, fill) or None: the POLICY owns which
        coin to buy at this decision, instead of the precomputed event list.
        This is what a balance-dependent choice needs (the contest picker
        ranks candidates by the dollars THIS balance can place), and it is
        why the contest engines used to carry their own walk.
    """
    start_bal = float(START if start_balance is None else start_balance)
    balance = start_bal
    win_line = start_bal * (1 + (WIN_PCT if win_pct is None else win_pct) / 100)
    death_line = start_bal * (1 - (DEATH_PCT if death_pct is None else death_pct) / 100)
    busy_until = None
    trades = []
    outcome, end_time = "open", None
    first_time = events[start][0] if len(events) > start else None
    min_bal = start_bal
    max_bal = start_bal
    entries_blocked = 0
    # the guard decision is CACHED: it can only change when a trade closes or
    # a pause expires, so asking it per event would cost microseconds for a
    # verdict that cannot have moved
    gate = None
    gate_expires = None

    for pos in range(start, len(events)):
        ev = events[pos]
        t, p, i = ev[0], ev[1], ev[2]
        if end is not None and t >= end:
            break
        if busy_until is not None and t < busy_until:
            continue
        size_mult = 1.0
        if guard is not None:
            if gate is None or (gate["blocked"] and gate_expires is not None
                                and t >= gate_expires):
                gate = guard.assess(balance, START, now=t, persist=False)
                gate_expires = (datetime.fromisoformat(gate["paused_until"])
                                if gate.get("paused_until") else None)
            if gate["blocked"]:
                entries_blocked += 1
                continue
            size_mult = float(gate["size_multiplier"] or 1.0)
        chosen = None
        if reselect_fn is not None:
            chosen = reselect_fn({"t": t, "i": i, "balance": balance,
                                  "start": start_bal,
                                  "win_line": win_line,
                                  "death_line": death_line})
            if not chosen:
                continue
            p, i, chosen = chosen[0], int(chosen[1]), chosen
        op_a, lo_a, hi_a, cl_a, idx = _arrays(pair_frames)[p]
        n_bars = len(cl_a)
        if i >= n_bars or i < 0:
            continue
        # an event may carry its own fill price (a 4th element): the contest
        # policy fills at the NEXT bar's open, this harness at the signal
        # bar's close. Without the 4th element nothing changes.
        if chosen is not None and len(chosen) > 2 and chosen[2] is not None:
            entry = float(chosen[2])
        else:
            entry = float(ev[3]) if len(ev) > 3 else float(cl_a[i])
        a = atrs[p].iloc[i]
        if not (a and a > 0):
            continue
        size_usd = None
        if size_fn is not None:
            sized = size_fn(p, balance, entry, {"i": i, "frame": pair_frames[p]})
            if not sized or not sized.get("ok", True):
                continue
            size_usd = float(sized.get("usd") or 0.0)
            if not size_usd > 0:
                continue
        extra: dict = {}
        pre = None
        if exit_fn is not None:
            ex = exit_fn(p, i, entry, size_usd, {"frame": pair_frames[p]})
            if ex is None:
                continue
            exit_price, exit_i, reason = (float(ex["px"]), int(ex["row"]),
                                          str(ex["why"]))
            hold_expired = bool(ex.get("hold_expired", False))
            extra = dict(ex.get("extra") or {})
        else:
            lv = levels_fn(entry, a, cfg)
            if lv is None:
                continue
            stop, tp = lv
            # The exit of a trade depends only on the entry candle and the
            # stop/target, never on the balance, so it can be resolved once per
            # (entry, levels).
            tkey = (p, i, stop, tp, end)
            pre = _TRADE_CACHE.get(tkey)
            if pre is None:
                exit_price, exit_i, reason = None, None, None
                lim = min(n_bars, i + 1 + MAX_HOLD)
                if end is not None:
                    lim = min(lim, int(idx.searchsorted(end)))
                if i + 1 >= lim:
                    # no later candles for this pair
                    continue
                for j in range(i + 1, lim):
                    op = op_a[j]
                    lo = lo_a[j]
                    hi = hi_a[j]
                    if op <= stop:
                        exit_price, exit_i, reason = op, j, "stop"; break
                    if op >= tp:
                        exit_price, exit_i, reason = op, j, "target"; break
                    if lo <= stop:
                        exit_price, exit_i, reason = stop, j, "stop"; break
                    if hi >= tp:
                        exit_price, exit_i, reason = tp, j, "target"; break
                hold_expired = False
                if exit_price is None:
                    j = lim - 1
                    exit_price, exit_i, reason = cl_a[j], j, "time"
                    hold_expired = (i + 1 + MAX_HOLD) <= lim  # full hold fit in data/window
                pre = (float(exit_price), exit_i, reason, hold_expired)
                _TRADE_CACHE[tkey] = pre
            exit_price, exit_i, reason, hold_expired = pre
        qty = ((size_usd / entry) if size_usd is not None
               else (balance * TRADE_FRACTION * size_mult) / entry)
        notional = qty * entry
        net_pnl = qty * (exit_price - entry) - (notional * cost_pct / 100.0
                                                if cost_pct else 0.0)
        balance += net_pnl
        exit_time = idx[exit_i]
        if guard is not None:
            # the trade REALLY closed: the guard judges a booked outcome only
            guard.on_trade(net_pnl, balance, START, now=exit_time, persist=False)
            gate = None  # a booked outcome may have armed a pause

        busy_until = exit_time
        min_bal = min(min_bal, balance)
        max_bal = max(max_bal, balance)
        trades.append({"pair": p, "entry": str(t), "exit": str(exit_time),
                       "reason": reason, "hold_expired": hold_expired,
                       "size": size_usd, "notional": round(notional, 2),
                       "pnl": round(net_pnl, 2),
                       "balance_after": round(balance, 2),
                       "entry_i": i, "exit_i": exit_i,
                       "meta": extra or None,
                       "ret_pct": (exit_price - entry) / entry * 100})
        if max_trades is not None and len(trades) >= int(max_trades):
            break
        if balance >= win_line:
            outcome, end_time = "won", exit_time
            break
        if balance <= death_line:
            outcome, end_time = "deathline", exit_time
            break

    days_to = None
    if outcome == "won" and first_time is not None:
        days_to = (end_time - first_time).total_seconds() / 86400
    rets = [x["ret_pct"] for x in trades]
    return {
        "entries_considered": len(events),
        "last_hold_expired": bool(trades and trades[-1]["hold_expired"]),
        "trades": len(trades),
        "outcome": outcome,
        "final_balance": round(balance, 2),
        "start_balance": round(start_bal, 2),
        "min_balance": round(min_bal, 2),
        "max_balance": round(max_bal, 2),
        "trade_log": trades,
        "exit_reasons": {r: sum(1 for x in trades if x["reason"] == r)
                         for r in ("stop", "target", "time")},
        "mean_trade_ret_pct": round(sum(rets) / len(rets), 3) if rets else None,
        "first_entry": str(first_time) if first_time is not None else None,
        "end_time": str(end_time) if end_time is not None else None,
        "days_to_win": None if days_to is None else round(days_to, 2),
        "guard_blocks": entries_blocked,
        "guard_pauses": (int((guard.state or {}).get("pauses") or 0)
                         if guard is not None else 0),
    }


def _pctile(xs: list, q: float):
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


def independent_starts(pairs, events, atrs, levels_fn, cfg, guard_factory=None,
                       *, anchors=None, sim_kw=None) -> dict:
    """Each entry is its own account at START, sizing and exits unchanged,
    run until +WIN_PCT, the deathline, or the data end. Overlapping starts
    share market history, so they are NOT independent samples.

    `anchors` (optional) is a list of timestamps: each anchor starts its own
    account at the first entry at or after it, which is the "fresh account on
    day X" question the contest engines ask. Without it every entry is a start,
    exactly as shipped. `sim_kw` forwards the `simulate` seams (size_fn,
    exit_fn, cost_pct, start_balance, win_pct, death_pct).
    """
    days, wins, deaths, holds, ends = [], 0, 0, 0, 0
    pauses = blocks = 0
    if anchors is None:
        starts = list(range(len(events)))
    else:
        times = [ev[0] for ev in events]
        starts = []
        for t0 in anchors:
            j = next((k for k, t in enumerate(times) if t >= t0), None)
            if j is not None:
                starts.append(j)
    for k in starts:
        ev = events[k]
        # the account opens at this start and runs forward through every later
        # entry (sized off its own balance); one trade at a time, as live
        r = simulate(pairs, events, atrs, levels_fn, cfg, start=k,
                     guard=(guard_factory() if guard_factory else None),
                     **(sim_kw or {}))
        if r["outcome"] == "won":
            wins += 1
            days.append(r["days_to_win"])
        elif r["outcome"] == "deathline":
            deaths += 1
        elif r["last_hold_expired"]:
            holds += 1
        else:
            ends += 1
        pauses += int(r.get("guard_pauses") or 0)
        blocks += int(r.get("guard_blocks") or 0)
    n = len(starts)
    assert wins + deaths + holds + ends == n
    return {
        "starts": n,
        "won": wins,
        "deathline": deaths,
        "hold_expired": holds,
        "data_end": ends,
        "win_rate_pct": round(100 * wins / n, 2) if n else None,
        "deathline_rate_pct": round(100 * deaths / n, 2) if n else None,
        "days_to_win_median": _pctile(days, 0.5),
        "days_to_win_p25": _pctile(days, 0.25),
        "days_to_win_p75": _pctile(days, 0.75),
        "days_to_win_p90": _pctile(days, 0.90),
        "pauses": pauses,
        "blocks": blocks,
    }


def guard_params_note() -> dict:
    """The parameters this evidence was measured under (config-backed)."""
    p = sg.params(TradingConfig())
    return {
        "module": "survival_guard.py",
        "live_gate": "background_scanner.send_alert -> survival_guard.entry_gate",
        "live_record": "background_scanner getout + app.py SOLD -> survival_guard.record_close",
        "state_file": "survival_guard_state.json (atomic replace, restart-safe)",
        "params": p,
        "rule": ("trips are evaluated only when a trade CLOSES; a trip pauses new "
                 "entries (open positions keep their exits); when the cooldown "
                 "expires the guard resumes by itself at probe_fraction x size "
                 "and restores full size on the first win"),
    }


MIN_WINS_FOR_SPREAD = 20
MIN_WIN_RATE_PCT_FOR_SPREAD = 5.0


def resolve_events(pairs, events):
    """Rebuild each event's candle position from its timestamp.

    The cached entries store a position, but 163 of them no longer match the
    pair frame (the frame is shorter than the position), which made any
    per-start run that began on one of them raise IndexError. The timestamp is
    authoritative, so resolve it and drop anything absent from the frame."""
    pos = {p: {ts: i for i, ts in enumerate(df.index)} for p, df in pairs.items()}
    out, dropped = [], 0
    for t, p, _i in events:
        j = pos.get(p, {}).get(t)
        if j is None:
            dropped += 1
            continue
        out.append((t, p, j))
    if dropped:
        print(f"resolve_events: dropped {dropped} entries with no matching candle")
    return out


def spread_block(label: str, status: str, stats: dict) -> dict:
    """Per-config view of one independent_starts() result, with the breakdown
    proven to sum to the sample size and the percentiles marked usable or not."""
    if "error" in stats:
        return {"label": label, "status": status, "error": stats["error"]}
    if "skipped" in stats:
        return {"label": label, "status": status, "skipped": stats["skipped"]}
    n = stats["starts"]
    won, dead = stats["won"], stats["deathline"]
    holds, ends = stats["hold_expired"], stats["data_end"]
    reliable = (won >= MIN_WINS_FOR_SPREAD
                and stats["win_rate_pct"] >= MIN_WIN_RATE_PCT_FOR_SPREAD)
    if won < MIN_WINS_FOR_SPREAD:
        note = f"only {won} win(s): percentile figures are not a usable spread"
    elif not reliable:
        note = (f"near-zero win rate ({stats['win_rate_pct']}%): {won} wins over "
                f"{n} starts is too few a fraction to quote as a spread")
    else:
        note = "usable spread"
    return {
        "label": label,
        "status": status,
        "sample_size": n,
        "reached_12pct": won,
        "win_rate_pct": stats["win_rate_pct"],
        "time_to_12pct_days": {
            "wins_used": won,
            "median": stats["days_to_win_median"],
            "p25": stats["days_to_win_p25"],
            "p75": stats["days_to_win_p75"],
            "p90": stats["days_to_win_p90"],
            "reliable": reliable,
            "note": note,
        },
        "deathline": {"count": dead, "rate_pct": stats["deathline_rate_pct"]},
        "outcome_breakdown": {
            "reached_12pct": won,
            "deathline_hit": dead,
            "hold_expired": holds,
            "data_end": ends,
            "total": n,
            "sums_to_sample_size": (won + dead + holds + ends) == n,
        },
    }


def _guard_effect(windows, windows_guarded, verdict, per_config, per_config_guarded,
                  base_verdict, guarded_verdict) -> dict:
    """The measured answer, window by window: did the guard remove the
    deathline, and what did it cost in passes and in days to +12%?"""
    rows = []
    for w, wg in zip(windows, windows_guarded):
        b, bg = w["before"], wg["before"]
        rows.append({
            "window": f"{w['start']} -> {w['end']}",
            "no_guard": {"outcome": b["outcome"], "final_balance": b["final_balance"],
                         "min_balance": b["min_balance"], "trades": b["trades"],
                         "days_to_win": b["days_to_win"]},
            "with_guard": {"outcome": bg["outcome"], "final_balance": bg["final_balance"],
                           "min_balance": bg["min_balance"], "trades": bg["trades"],
                           "days_to_win": bg["days_to_win"],
                           "guard_blocks": bg.get("guard_blocks", 0),
                           "guard_pauses": bg.get("guard_pauses", 0)},
            "deathline_removed": (b["outcome"] == "deathline"
                                  and bg["outcome"] != "deathline"),
            "still_deathline": bg["outcome"] == "deathline",
        })

    def _count(rows_, key, want):
        return sum(1 for r in rows_ if r[key]["outcome"] == want)

    deaths_before = _count(rows, "no_guard", "deathline")
    deaths_after = _count(rows, "with_guard", "deathline")
    won_before = _count(rows, "no_guard", "won")
    won_after = _count(rows, "with_guard", "won")
    base_days = per_config["before"]["time_to_12pct_days"]["median"]
    guard_days = per_config_guarded["before"]["time_to_12pct_days"]["median"]
    base_rate = per_config["before"]["win_rate_pct"]
    guard_rate = per_config_guarded["before"]["win_rate_pct"]
    if deaths_after == 0:
        head = (f"the guard removes every deathline window ({deaths_before} -> 0) "
                f"across all {len(rows)} chronological windows")
    else:
        still = [r["window"] for r in rows if r["still_deathline"]]
        head = (f"the guard reduces deathline windows {deaths_before} -> {deaths_after}; "
                f"still breaching: {', '.join(still)}")
    return {
        "windows_total": len(rows),
        "deathline_windows_no_guard": deaths_before,
        "deathline_windows_with_guard": deaths_after,
        "passed_windows_no_guard": won_before,
        "passed_windows_with_guard": won_after,
        "per_window": rows,
        "cost": {
            "per_entry_win_rate_pct_no_guard": base_rate,
            "per_entry_win_rate_pct_with_guard": guard_rate,
            "per_entry_median_days_to_12pct_no_guard": base_days,
            "per_entry_median_days_to_12pct_with_guard": guard_days,
            "per_entry_deathline_rate_pct_no_guard":
                per_config["before"]["deathline"]["rate_pct"],
            "per_entry_deathline_rate_pct_with_guard":
                per_config_guarded["before"]["deathline"]["rate_pct"],
        },
        "verdict_no_guard": base_verdict,
        "verdict_with_guard": guarded_verdict,
        "summary": (head + f"; contest passes {won_before} -> {won_after} of {len(rows)} "
                    f"windows; per-entry win rate {base_rate}% -> {guard_rate}%, median "
                    f"days to +{WIN_PCT:g}% {base_days} -> {guard_days}"),
    }


def _verdict(per_config: dict) -> dict:
    """Plain-language read of the two blocks, so nobody has to infer whether the
    candidate's percentiles are worth quoting."""
    out = {}
    for name, blk in per_config.items():
        if "error" in blk:
            out[name] = {"usable_spread": False, "summary": f"simulation failed: {blk['error']}"}
            continue
        if "skipped" in blk:
            out[name] = {"usable_spread": False, "skipped": True, "summary": blk["skipped"]}
            continue
        spread_ok = bool(blk["time_to_12pct_days"]["reliable"])
        out[name] = {
            "status": blk["status"],
            "reached_12pct": blk["reached_12pct"],
            "win_rate_pct": blk["win_rate_pct"],
            "deathline_rate_pct": blk["deathline"]["rate_pct"],
            "usable_spread": spread_ok,
            "summary": (
                f"{blk['reached_12pct']} of {blk['sample_size']} starts reached +{WIN_PCT:g}% "
                f"({blk['win_rate_pct']}%); deathline hit {blk['deathline']['rate_pct']}%; "
                + ("percentiles are a usable spread" if spread_ok else
                   "wins are too rare to quote a time-to-target spread")),
        }
    return out


def main() -> int:
    if not DB.exists():
        print(f"missing candle cache: {DB}")
        return 1
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    pairs = load_pairs(con)
    con.close()
    first = min(df.index.min() for df in pairs.values())
    last = max(df.index.max() for df in pairs.values())
    atrs = {p: atr14(df) for p, df in pairs.items()}

    cfg = TradingConfig()
    import pickle
    # (events are resolved to real candle positions right after loading)
    import tempfile
    cache = Path(tempfile.gettempdir()) / "kraken_scout_entries.pkl"
    if cache.exists():
        events = pickle.loads(cache.read_bytes())
    else:
        events = collect_entries(pairs, cfg)
        cache.write_bytes(pickle.dumps(events))
    events = sorted(resolve_events(pairs, events), key=lambda e: e[0])
    guard_factory = lambda: sg.Guard(cfg=cfg, path=None, state=sg._blank(START))
    before = simulate(pairs, events, atrs, live_levels, cfg)
    after = simulate(pairs, events, atrs, candidate_levels, cfg)
    before_guarded = simulate(pairs, events, atrs, live_levels, cfg, guard=guard_factory())
    after_guarded = simulate(pairs, events, atrs, candidate_levels, cfg, guard=guard_factory())

    windows, windows_guarded = [], []
    for ws, we in WINDOWS:
        t0, t1 = pd.Timestamp(ws, tz="UTC"), pd.Timestamp(we, tz="UTC")
        ev = [e for e in events if t0 <= e[0] < t1]
        windows.append({
            "start": ws, "end": we,
            "before": simulate(pairs, ev, atrs, live_levels, cfg, t1),
            "after": simulate(pairs, ev, atrs, candidate_levels, cfg, t1)})
        windows_guarded.append({
            "start": ws, "end": we,
            "before": simulate(pairs, ev, atrs, live_levels, cfg, t1,
                               guard=guard_factory()),
            "after": simulate(pairs, ev, atrs, candidate_levels, cfg, t1,
                              guard=guard_factory())})

    try:
        spread = {
            "before": independent_starts(pairs, events, atrs, live_levels, cfg),
            "after": independent_starts(pairs, events, atrs, candidate_levels, cfg),
        }
        # measured where the guard will actually run: the live exits. The
        # -2%/+3% candidate stays unapplied, so replaying 38,746 guarded
        # starts on it would report a rule nobody is running.
        spread_guarded = {
            "before": independent_starts(pairs, events, atrs, live_levels, cfg,
                                         guard_factory=guard_factory),
            "after": {"skipped": "not replayed: the candidate exits are PROPOSAL "
                                  "ONLY and unapplied; the guard is measured on "
                                  "the live config"},
        }
    except Exception as ex:
        spread = {
            "before": {"error": str(ex)},
            "after": {"error": str(ex)},
        }
        spread_guarded = {
            "before": {"error": str(ex)},
            "after": {"error": str(ex)},
        }

    per_config = {
        "before": spread_block("current live exits", "LIVE (unchanged)",
                               spread.get("before", {})),
        "after": spread_block("candidate -2%/+3%", "PROPOSAL ONLY - NOT APPLIED",
                              spread.get("after", {})),
    }
    verdict = _verdict(per_config)
    per_config_guarded = {
        "before": spread_block("current live exits + survivability guard", "LIVE (guard on)",
                               spread_guarded.get("before", {})),
        "after": spread_block("candidate -2%/+3% + survivability guard",
                              "PROPOSAL ONLY - NOT APPLIED (guard measured, exits unapplied)",
                              spread_guarded.get("after", {})),
    }
    for _blk, _st in ((per_config_guarded["before"], spread_guarded.get("before", {})),
                      (per_config_guarded["after"], spread_guarded.get("after", {}))):
        if "starts" in _st:
            _blk["mean_pauses_per_start"] = (round(_st.get("pauses", 0) / _st["starts"], 2)
                                             if _st["starts"] else None)
    verdict_guarded = _verdict(per_config_guarded)
    guard_effect = _guard_effect(windows, windows_guarded, verdict, per_config,
                                 per_config_guarded, verdict, verdict_guarded)

    report = {
        "source": "Console cache ohlcv_cache.db = public Kraken 1h OHLC (opened mode=ro). No keys, no account or order calls.",
        "date_range_utc": [str(first), str(last)],
        "interval": "1h",
        "pairs": len(pairs),
        "start_balance": START,
        "win_pct": WIN_PCT,
        "death_pct": DEATH_PCT,
        "trade_fraction": TRADE_FRACTION,
        "same_entries_and_sizing": True,
        "windows": windows,
        "independent_per_entry_spread": spread,
        "per_config": per_config,
        "guard": guard_params_note(),
        "windows_with_guard": windows_guarded,
        "independent_per_entry_spread_with_guard": spread_guarded,
        "per_config_guarded": per_config_guarded,
        "guard_effect": guard_effect,
        "verdict_guarded": verdict_guarded,
        "before": {"label": "current live exits",
                   "stop": f"ATR14 x {cfg.atr_multiplier}",
                   "target": f"stop distance x {cfg.risk_reward_ratio}",
                   "result": before},
        "after": {"label": "candidate faster-to-+12%",
                  "stop": f"-{CAND_STOP_PCT}%",
                  "target": f"+{CAND_TARGET_PCT}%",
                  "result": after},
        "verdict": verdict,
        "caveats": [
            "overlapping starts share candles and are not independent samples",
            "no fees or slippage are modelled",
            "intra-candle order is pessimistic: the stop is assumed to fire before the target",
            "the -2%/+3% candidate is a proposal that is NOT applied to config.py and NOT validated against live per-trade exits",
        ],
        "limits": "per-entry independent starts: each entry time opens its own account at START and runs "
                  "forward through later entries on its own balance; no walk-forward or multi-seed; "
                  "windows and the full-history rows above are single chronological accounts; "
                  "candidate is not applied to config.py",
    }
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
