"""Paper-only passive limit-bid strategy on the same 13-coin 1m tape.

No live bot module imports or calls this file. It changes no live setting and
starts no process. It is a research module beside the cherry-picker.

Rule:
  * Every minute, while flat on a coin, keep one buy limit bid at X% below
    the previous minute's close. The bid moves each minute with the close.
  * The limit price is rounded down to the coin's Kraken tick size.
  * A fill counts only if the next minute's low trades at least one full tick
    through the bid: low <= bid - tick. A mere touch does not fill.
  * Buy limit fills at min(open, bid); if the minute opens below the bid the
    fill is at the open.
  * Sell at +target (limit; fills at max(open, target) when high reaches it)
    checked from the minute after entry, or at the close of the minute
    `hold` minutes after entry. There is no stop loss.
  * One-position version: one open trade at a time; while flat a bid rests on
    every coin, and the first fill in coin order is taken.
  * 3-slot version: up to 3 open trades at once on different coins, at most
    one per coin; each trade uses a $100 ticket (up to $300 capital in use).
  * Fees reported at 0.80% round trip (bot) and 0.40% round trip (contest).
    Total P&L is the sum of trade P&L on a fixed $100 ticket.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

BOT = Path(__file__).resolve().parent
WS = BOT.parent
TAPE = WS / "scout_sandbox" / "race_bars_combined_2026_01_01_now.npz"
CACHE = WS / "kraken_scout" / "ohlcv_cache.db"

COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
# Kraken AssetPairs tick_size, fetched read-only from the public API.
TICKS = {
    "ADAUSD": 0.000001, "AVAXUSD": 0.001, "BTCUSD": 0.1, "ETHUSD": 0.01,
    "HYPEUSD": 0.01, "NEARUSD": 0.0001, "SOLUSD": 0.01, "SUIUSD": 0.0001,
    "TAOUSD": 0.0001, "TRXUSD": 0.000001, "UNIUSD": 0.0001,
    "XRPUSD": 0.00001, "ZECUSD": 0.01,
}
T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
XS = [1.0, 1.5, 2.0, 2.5, 3.0]
TARGETS = [1.0, 1.5, 2.0, 2.5, 3.0]
HOLDS = [60, 120, 240, 480]
FEE_BOT_RT_PCT = 0.80
FEE_CONTEST_RT_PCT = 0.40
FIXED_TICKET = 100.0
MAX_SLOTS = 3
DAYS_PER_MONTH = 365.25 / 12.0


def load_tape():
    """Same combined full-year tape plus contiguous cache tail as the sweep."""
    z = np.load(TAPE)
    n0 = len(z[COINS[0] + "_C"])
    t_end0 = T0 + 60 * (n0 - 1)
    con = sqlite3.connect("file:" + CACHE.as_posix() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only = ON")
    tail = {}
    for c in COINS:
        rows = con.execute(
            "select ts, open, high, low, close, volume from ohlcv1m "
            "where pair=? and ts>? order by ts", (c, t_end0)).fetchall()
        if not rows:
            tail[c] = None
            continue
        ts = np.asarray([int(r[0]) for r in rows], dtype=np.int64)
        expect = np.arange(t_end0 + 60, t_end0 + 60 * (len(rows) + 1), 60)
        if not np.array_equal(ts, expect):
            raise RuntimeError(f"cache tail gap for {c}")
        tail[c] = {k: np.asarray([float(r[i]) for r in rows], dtype=np.float64)
                   for k, i in zip("OHLCV", (1, 2, 3, 4, 5))}
    con.close()
    data = {}
    lengths = set()
    for c in COINS:
        d = {k: np.concatenate([z[c + "_" + k].astype(np.float64),
                                tail[c][k]]) for k in "OHLC"}
        data[c] = d
        lengths.add(len(d["C"]))
    # Live cache tail can lag by a minute on a few pairs; keep the common
    # minute grid so every coin ends on the same closed minute.
    n = min(lengths)
    if max(lengths) - n > 5:
        raise RuntimeError(f"tape lengths differ too much: {lengths}")
    for c in COINS:
        data[c] = {k: v[:n] for k, v in data[c].items()}
    return data, n


def build_fill_events(data, n, x_pct):
    """All coin-minute limit fills at X% below previous close, sorted by
    (minute, coin index).  Entry price is min(open, tick-rounded bid)."""
    times = []
    coins = []
    entries = []
    for ci, c in enumerate(COINS):
        d = data[c]
        tick = TICKS[c]
        C, O, L = d["C"], d["O"], d["L"]
        raw_bid = C[:-1] * (1.0 - x_pct / 100.0)
        # Valid limit price on the tick grid, rounded down = at least X% below.
        bid = np.floor(raw_bid / tick + 1e-9) * tick
        tol = 1e-12 * np.maximum(1.0, np.abs(bid))
        ok = L[1:] <= (bid - tick + tol)
        idx = np.flatnonzero(ok) + 1  # minute t; bid came from close[t-1]
        if len(idx) == 0:
            continue
        fill_px = np.minimum(O[idx], bid[idx - 1])
        times.append(idx.astype(np.int64))
        coins.append(np.full(len(idx), ci, dtype=np.int16))
        entries.append(fill_px.astype(np.float64))
    if not times:
        return (np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int16),
                np.empty(0, dtype=np.float64))
    t = np.concatenate(times)
    ci = np.concatenate(coins)
    px = np.concatenate(entries)
    order = np.lexsort((np.arange(len(t)), ci, t))  # t, then coin order
    return t[order], ci[order], px[order]


def exit_for(d, t, entry_px, target_pct, hold_min, n, stop_pct=None):
    """Target limit sell from t+1 onward, optional stop, else close at t+hold.
    Stop is market at min(open, stop line); stop wins a same-minute tie."""
    last = min(t + int(hold_min), n - 1)
    tgt = entry_px * (1.0 + target_pct / 100.0)
    j0 = t + 1
    if j0 <= last:
        H = d["H"][j0:last + 1]
        L = d["L"][j0:last + 1]
        O = d["O"][j0:last + 1]
        tol = 1e-12 * np.maximum(1.0, np.abs(tgt))
        hits = np.isfinite(H) & (H >= tgt - tol)
        si = None
        if stop_pct is not None:
            stop_px = entry_px * (1.0 - stop_pct / 100.0)
            stol = 1e-12 * np.maximum(1.0, np.abs(stop_px))
            shits = np.isfinite(L) & (L <= stop_px + stol)
            if shits.any():
                si = j0 + int(np.argmax(shits))
        if hits.any():
            j = j0 + int(np.argmax(hits))
            if si is not None and si <= j:
                px = min(float(d["O"][si]), stop_px)
                return si, px, (px / entry_px - 1.0) * 100.0, "stop", si - t
            px = max(float(d["O"][j]), tgt)
            return j, px, (px / entry_px - 1.0) * 100.0, "target", j - t
        if si is not None:
            px = min(float(d["O"][si]), stop_px)
            return si, px, (px / entry_px - 1.0) * 100.0, "stop", si - t
    j = last
    px = float(d["C"][j])
    reason = "time" if last == t + int(hold_min) else "open_at_end"
    return j, px, (px / entry_px - 1.0) * 100.0, reason, j - t


def simulate(data, n, events, target_pct, hold_min, slots=1, stop_pct=None):
    """Run the passive bid strategy with 1 or up to 3 concurrent positions."""
    et, eci, epx = events
    trades = []
    if slots == 1:
        busy_until = -1
        for k in range(len(et)):
            t = int(et[k])
            if t <= busy_until:
                continue
            ci = int(eci[k])
            c = COINS[ci]
            entry_px = float(epx[k])
            out = exit_for(data[c], t, entry_px, target_pct, hold_min, n,
                           stop_pct=stop_pct)
            exit_t, exit_px, gross, reason, hold = out
            trades.append({
                "coin": c, "entry_t": t, "exit_t": int(exit_t),
                "entry_px": entry_px, "exit_px": float(exit_px),
                "gross_pct": float(gross), "hold_min": int(hold),
                "reason": reason, "slot": 0,
            })
            busy_until = int(exit_t)
        return trades

    open_by_coin = {}  # coin index -> exit_t of open position
    for k in range(len(et)):
        t = int(et[k])
        # A slot is free for a minute-t fill only if its prior trade exited
        # before minute t (new bid placed after that exit's close).
        if open_by_coin:
            open_by_coin = {ci: xt for ci, xt in open_by_coin.items()
                            if xt >= t}
        if len(open_by_coin) >= slots:
            continue
        ci = int(eci[k])
        if ci in open_by_coin:
            continue
        c = COINS[ci]
        entry_px = float(epx[k])
        out = exit_for(data[c], t, entry_px, target_pct, hold_min, n,
                       stop_pct=stop_pct)
        exit_t, exit_px, gross, reason, hold = out
        trades.append({
            "coin": c, "entry_t": t, "exit_t": int(exit_t),
            "entry_px": entry_px, "exit_px": float(exit_px),
            "gross_pct": float(gross), "hold_min": int(hold),
            "reason": reason, "slot": len(open_by_coin),
        })
        open_by_coin[ci] = int(exit_t)
    return trades


def day_pnl(trades, fee_rt_pct):
    """UTC-day net P&L on a $100 ticket, grouped by exit minute."""
    by_day = {}
    for tr in trades:
        day = int(tr["exit_t"]) // 1440
        net = tr["gross_pct"] - fee_rt_pct
        by_day[day] = by_day.get(day, 0.0) + net
    return by_day


def metrics_at_fee(trades, fee_rt_pct):
    n = len(trades)
    nets = [tr["gross_pct"] - fee_rt_pct for tr in trades]
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x <= 0]
    total = sum(nets)
    by_day = day_pnl(trades, fee_rt_pct)
    top5 = sorted(by_day.values(), reverse=True)[:5]
    top5_sum = sum(top5)
    return {
        "win_rate_pct": round(100.0 * len(wins) / n, 2) if n else 0.0,
        "avg_win_pct": round(statistics.mean(wins), 3) if wins else 0.0,
        "avg_loss_pct": round(statistics.mean(losses), 3) if losses else 0.0,
        "mean_pnl_pct": round(statistics.mean(nets), 3) if n else 0.0,
        "median_pnl_pct": round(statistics.median(nets), 3) if n else 0.0,
        "total_pnl_usd": round(sum(nets), 2),  # $100 ticket: 1% = $1
        "worst_trade_pct": round(min(nets), 3) if n else 0.0,
        "top5_day_sum_usd": round(top5_sum, 2),
        "top5_day_share_pct": (round(100.0 * top5_sum / total, 2)
                                if total != 0 else None),
        "days_with_trades": len(by_day),
    }


def summarize(trades, n_days, fee_bot=FEE_BOT_RT_PCT,
              fee_contest=FEE_CONTEST_RT_PCT):
    entries = len(trades)
    months = n_days / DAYS_PER_MONTH
    return {
        "entries": entries,
        "entries_per_month": round(entries / months, 2) if entries else 0.0,
        "longest_hold_min": max((tr["hold_min"] for tr in trades), default=0),
        "exit_reasons": {k: sum(1 for tr in trades if tr["reason"] == k)
                         for k in ("target", "time", "open_at_end", "stop") if any(tr["reason"] == k for tr in trades)},
        "at_080": metrics_at_fee(trades, fee_bot),
        "at_040": metrics_at_fee(trades, fee_contest),
    }


def run_grid(verbose=True):
    t_start = time.time()
    data, n = load_tape()
    days = (n - 1) / 1440.0
    if verbose:
        print(f"tape {n} minutes, {days:.2f} days", flush=True)
    rows = []
    for x_pct in XS:
        events = build_fill_events(data, n, x_pct)
        if verbose:
            print(f"X={x_pct:.1f}% fill events={len(events[0])}", flush=True)
        for target in TARGETS:
            for hold in HOLDS:
                for version, slots in (("one_position", 1),
                                       ("three_slots", MAX_SLOTS)):
                    trades = simulate(data, n, events, target, hold, slots)
                    s = summarize(trades, days)
                    s.update({
                        "version": version,
                        "slots": slots,
                        "x_pct": x_pct,
                        "target_pct": target,
                        "hold_min": hold,
                    })
                    rows.append(s)
    # Separate rankings by version, using mean at 0.80% (same order at 0.40%
    # because every row shifts by the same +0.40% per trade).
    ranked = []
    for version in ("one_position", "three_slots"):
        sub = [r for r in rows if r["version"] == version]
        sub.sort(key=lambda r: (-r["at_080"]["mean_pnl_pct"],
                                -r["at_080"]["total_pnl_usd"],
                                r["x_pct"], r["target_pct"], r["hold_min"]))
        for i, r in enumerate(sub, 1):
            r["rank"] = i
        ranked.extend(sub)
    doc = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tape": {
            "source": [str(TAPE), str(CACHE) + " (tail after combined tape)"],
            "coins": COINS,
            "ticks": TICKS,
            "minutes": n,
            "days": round(days, 3),
            "months_30_44d": round(days / DAYS_PER_MONTH, 3),
            "start_utc": datetime.fromtimestamp(T0, timezone.utc).isoformat(),
            "end_utc": datetime.fromtimestamp(
                T0 + 60 * (n - 1), timezone.utc).isoformat(),
        },
        "rule": {
            "bid_pct_below_prev_close": XS,
            "target_pct": TARGETS,
            "hold_min": HOLDS,
            "fill": "low <= tick-rounded bid - 1 tick; entry min(open, bid)",
            "target": "limit at entry*(1+target); checked from t+1; fills max(open,target) on high touch",
            "time_exit": "market at close of entry minute + hold",
            "fee_bot_rt_pct": FEE_BOT_RT_PCT,
            "fee_contest_rt_pct": FEE_CONTEST_RT_PCT,
            "ticket_usd": FIXED_TICKET,
            "versions": {
                "one_position": "one open trade at a time",
                "three_slots": "up to 3 open trades at once on different coins; up to $300 capital at $100 each",
            },
        },
        "rows": ranked,
        "positive_080": {
            v: [r["rank"] for r in ranked
                if r["version"] == v and r["at_080"]["mean_pnl_pct"] > 0]
            for v in ("one_position", "three_slots")},
        "positive_040": {
            v: [r["rank"] for r in ranked
                if r["version"] == v and r["at_040"]["mean_pnl_pct"] > 0]
            for v in ("one_position", "three_slots")},
        "elapsed_s": round(time.time() - t_start, 2),
    }
    return doc


if __name__ == "__main__":
    doc = run_grid()
    print(json.dumps({
        "rows": len(doc["rows"]),
        "positive_080": doc["positive_080"],
        "positive_040": doc["positive_040"],
        "elapsed_s": doc["elapsed_s"],
    }, indent=2))
