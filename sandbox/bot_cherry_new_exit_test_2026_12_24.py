"""Bot cherry-picker: old exit vs new exit on the newest 1-minute tape.

Paper test only.  Read-only on all live bot and Scout files.  No live rule,
book, bot, scanner, cache or push is touched.

Rule under test (live bot cherry picker, per Anthony's note):
  * Entry: +2.50% close move over 24 minutes, long only.  The live bot picks
    the strongest mover among the Scout watch-list pairs and requires the
    completed 15-minute BTC close to be above a rising 20-period EMA.
    There is no stored historical watch list, so this test treats every coin
    with dense 1-minute history as eligible (coin-by-coin and portfolio).
  * Old exit: goal +1.50%, stop -1.25%, hold 180 minutes (stop first on a tie).
  * New exit: goal +2.00%, stop -1.50%, hold 180 minutes (stop first on a tie).
  * Cost: 1.6% round trip on every trade, charged as 0.80% each side.
  * Sizing: start $381.25, 35% ticket, $50 minimum ticket.
  * One position at a time; 90-minute duplicate-buy cooldown per coin.
  * Honest 1m fills: high/low taps, stop fills at min(open, stop line), goal
    fills at max(open, goal line), stop wins a same-minute tie, hold exits at
    the close of minute t+180 (or last close if the tape ends first).

Tape (read-only, newest data on this machine):
  * scout_sandbox/race_bars_combined_2026_01_01_now.npz (13 whole-year coins)
  * kraken_scout/ohlcv_cache.db ohlcv1m (newest bars to 2026-12-24)
  * Kraken-Funded-Scout/sandbox/sandbox_new_coins_2026_12_22.db (fills gaps)
Primary tape: newest dense window 2026-10-13 -> newest minute (15 coins).
Cross-check: whole-year dense window 2026-01-01 -> newest minute (13 coins).

Usage: python bot_cherry_new_exit_test_2026_12_24.py
"""
from __future__ import annotations

import bisect
import collections
import importlib.util
import json
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parent
WS = Path(r"C:\Users\birds\Workspace")
SCOUT = WS / "kraken_scout"
CONFIG = SCOUT / "config.py"
TAPE_NPZ = WS / "scout_sandbox" / "race_bars_combined_2026_01_01_now.npz"
LIVE_DB = SCOUT / "ohlcv_cache.db"
NEW_DB = ROOT / "sandbox_new_coins_2026_12_22.db"

OUT_JSON = ROOT / "bot_cherry_new_exit_test_2026_12_24.json"
OUT_MD = ROOT / "BOT_CHERRY_NEW_EXIT_TEST_2026_12_24.md"

ENTRY_THR = 0.025
ENTRY_LOOKBACK = 24
BTC_EMA_PERIOD = 20
BTC_BUCKET_MIN = 15
COOLDOWN_MIN = 90
START_BAL = 381.25
TICKET_PCT = 0.35
MIN_TICKET = 50.0
FEE_SIDE = 0.008            # 0.80% per side = 1.60% round trip
DENSE_FRAC = 0.99
T0_A = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
T0_B = int(datetime(2026, 10, 13, tzinfo=timezone.utc).timestamp())
MT = ZoneInfo("America/Denver")

EXITS = {
    "old": {"goal": 0.0150, "stop": 0.0125, "hold": 180,
            "label": "Old exit: goal +1.50%, stop -1.25%, hold 180m"},
    "new": {"goal": 0.0200, "stop": 0.0150, "hold": 180,
            "label": "New exit: goal +2.00%, stop -1.50%, hold 180m"},
}


def iso(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


def usd(x) -> str:
    x = float(x)
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def contest_coins_54():
    spec = importlib.util.spec_from_file_location("scout_cfg_readonly", str(CONFIG))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scout_cfg_readonly"] = mod
    spec.loader.exec_module(mod)
    pairs = list(mod.TradingConfig().trading_pairs)
    return [str(p).replace("/", "").upper() for p in pairs]


def load_tape():
    z = np.load(str(TAPE_NPZ))
    syms = sorted(set(k.rsplit("_", 1)[0] for k in z.keys() if k.endswith("_C")))
    out = {}
    for s in syms:
        coin = s if s.endswith("USD") else s + "USD"
        n = len(z[s + "_C"])
        out[coin] = {
            "n": n,
            "O": z[s + "_O"].astype(np.float64),
            "H": z[s + "_H"].astype(np.float64),
            "L": z[s + "_L"].astype(np.float64),
            "C": z[s + "_C"].astype(np.float64),
            "V": z[s + "_V"].astype(np.float64) if s + "_V" in z.keys() else np.zeros(n),
            "OK": z[s + "_OK"].astype(bool) if s + "_OK" in z.keys() else np.ones(n, dtype=bool),
        }
    return out


def db_ranges(path):
    out = {}
    try:
        con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True, timeout=30)
        con.execute("PRAGMA query_only = ON")
        for pr, n, lo, hi in con.execute(
                "select pair, count(*), min(ts), max(ts) from ohlcv1m group by pair"):
            out[str(pr).upper()] = (int(n), int(lo), int(hi))
        con.close()
    except Exception:
        pass
    return out


def db_ts(path, coins):
    out = {c: np.array([], dtype=np.int64) for c in coins}
    try:
        con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True, timeout=30)
        con.execute("PRAGMA query_only = ON")
        for c in coins:
            rows = con.execute(
                "select ts from ohlcv1m where pair=? order by ts", (c,)).fetchall()
            out[c] = np.asarray([int(r[0]) for r in rows], dtype=np.int64)
        con.close()
    except Exception:
        pass
    return out


def load_db_bars(path, coins):
    out = {c: {"ts": [], "O": [], "H": [], "L": [], "C": [], "V": []} for c in coins}
    con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True, timeout=30)
    con.execute("PRAGMA query_only = ON")
    try:
        for c in coins:
            for ts, o, h, l, cl, v in con.execute(
                    "select ts, open, high, low, close, volume from ohlcv1m "
                    "where pair=? order by ts", (c,)):
                d = out[c]
                d["ts"].append(int(ts)); d["O"].append(float(o)); d["H"].append(float(h))
                d["L"].append(float(l)); d["C"].append(float(cl)); d["V"].append(float(v or 0.0))
    finally:
        con.close()
    for c in coins:
        d = out[c]
        d["ts"] = np.asarray(d["ts"], dtype=np.int64)
        for k in ("O", "H", "L", "C", "V"):
            d[k] = np.asarray(d[k], dtype=np.float64)
    return out


def dense_tail_start(ts: np.ndarray, max_ts: int, gap_min: int = 2):
    if len(ts) == 0:
        return None, 0
    m = ts[ts <= max_ts]
    if len(m) == 0:
        return None, 0
    gaps = np.diff(m)
    bad = np.flatnonzero(gaps > gap_min * 60)
    start = int(m[0]) if len(bad) == 0 else int(m[bad[-1] + 1])
    return start, int(len(m) - (int(bad[-1]) + 1 if len(bad) else 0))


def build_arrays(coins, t_start, minutes, tape, live, newdb, tape_end_ts, tape_t0):
    out = {}
    for c in coins:
        n = minutes
        O = np.full(n, np.nan); H = np.full(n, np.nan); L = np.full(n, np.nan)
        C = np.full(n, np.nan); V = np.zeros(n); valid = np.zeros(n, dtype=bool)

        def fill(ts, o, h, l, cl, v, mask=None):
            if len(ts) == 0:
                return
            idx = (ts - t_start) // 60
            good = (ts - t_start) % 60 == 0
            inw = (ts >= t_start) & (idx < n) & good
            if mask is not None:
                inw &= mask
            idx = idx[inw]; sl = np.flatnonzero(inw)
            if len(idx) == 0:
                return
            ok = np.isfinite(o[sl]) & (o[sl] > 0) & np.isfinite(h[sl]) & (h[sl] > 0) \
                & np.isfinite(l[sl]) & (l[sl] > 0) & np.isfinite(cl[sl]) & (cl[sl] > 0)
            idx = idx[ok]; sl = sl[ok]
            empt = ~valid[idx]
            idx = idx[empt]; sl = sl[empt]
            O[idx] = o[sl]; H[idx] = h[sl]; L[idx] = l[sl]; C[idx] = cl[sl]
            V[idx] = np.nan_to_num(v[sl], nan=0.0)
            valid[idx] = True

        if c in tape:
            t = tape[c]
            ts = tape_t0 + 60 * np.arange(t["n"])
            fill(ts, t["O"], t["H"], t["L"], t["C"], t["V"], mask=t["OK"])
        if c in newdb and len(newdb[c]["ts"]):
            d = newdb[c]
            fill(d["ts"], d["O"], d["H"], d["L"], d["C"], d["V"])
        if c in live and len(live[c]["ts"]):
            d = live[c]
            fill(d["ts"], d["O"], d["H"], d["L"], d["C"], d["V"])
        out[c] = {"O": O, "H": H, "L": L, "C": C, "V": V, "valid": valid,
                  "bars": int(valid.sum())}
    return out


def btc_gate_minute(btc_arr, n: int):
    """Completed 15m BTC close > rising 20-period EMA, per minute."""
    C, valid = btc_arr["C"], btc_arr["valid"]
    nb = n // BTC_BUCKET_MIN
    bclose = np.full(nb, np.nan)
    for b in range(nb):
        sl = slice(b * BTC_BUCKET_MIN, (b + 1) * BTC_BUCKET_MIN)
        vv = valid[sl]
        if vv.any():
            bclose[b] = C[sl][np.flatnonzero(vv)[-1]]
    ema = np.full(nb, np.nan)
    k = 2.0 / (BTC_EMA_PERIOD + 1.0)
    if nb >= BTC_EMA_PERIOD and np.isfinite(bclose[:BTC_EMA_PERIOD]).all():
        ema[BTC_EMA_PERIOD - 1] = bclose[:BTC_EMA_PERIOD].mean()
        for i in range(BTC_EMA_PERIOD, nb):
            if np.isfinite(bclose[i]):
                ema[i] = (bclose[i] - ema[i - 1]) * k + ema[i - 1]
    gate_b = np.zeros(nb, dtype=bool)
    gate_b[BTC_EMA_PERIOD:] = (
        np.isfinite(bclose[BTC_EMA_PERIOD:]) & np.isfinite(ema[BTC_EMA_PERIOD:])
        & (bclose[BTC_EMA_PERIOD:] > ema[BTC_EMA_PERIOD:])
        & (ema[BTC_EMA_PERIOD:] > ema[BTC_EMA_PERIOD - 1:-1]))
    last_b = (np.arange(n) + 1) // BTC_BUCKET_MIN - 1
    g = np.zeros(n, dtype=bool)
    ok = last_b >= BTC_EMA_PERIOD
    g[ok] = gate_b[last_b[ok]]
    return g


def candidate_events(data, coins, gate, n):
    """dict minute -> list of (coin, move) with move >= +2.50% and BTC gate on."""
    by_t = collections.defaultdict(list)
    for c in coins:
        a = data[c]
        C, valid = a["C"], a["valid"]
        move = np.full(n, np.nan)
        prev = C[:-ENTRY_LOOKBACK]
        ok = valid[ENTRY_LOOKBACK:] & valid[:-ENTRY_LOOKBACK] & (prev > 0)
        move[ENTRY_LOOKBACK:] = np.where(
            ok, C[ENTRY_LOOKBACK:] / np.where(prev > 0, prev, 1.0) - 1.0, np.nan)
        cand = np.flatnonzero(np.isfinite(move) & (move >= ENTRY_THR) & gate)
        cand = cand[cand >= ENTRY_LOOKBACK]
        for t in cand:
            by_t[int(t)].append((c, float(move[int(t)])))
    return by_t, sorted(by_t.keys())


def eval_outcome(a, t, goal, stop, hold):
    """Honest 1m bar-by-bar exit. Returns dict or None."""
    O, H, L, C, valid = a["O"], a["H"], a["L"], a["C"], a["valid"]
    n = len(C)
    entry = float(C[t])
    if not np.isfinite(entry) or entry <= 0:
        return None
    stop_px = entry * (1.0 - stop)
    goal_px = entry * (1.0 + goal)
    j0 = t + 1
    end = min(t + int(hold), n - 1)
    if j0 > end:
        return None
    sl = slice(j0, end + 1)
    vv = valid[sl]
    if not vv.any():
        return None
    hh = H[sl]; ll = L[sl]; cc = C[sl]; oo = O[sl]
    big = len(vv) + 1
    hs = vv & (ll <= stop_px + 1e-12)
    hg = vv & (hh >= goal_px - 1e-12)
    si = int(np.argmax(hs)) if hs.any() else big
    gi = int(np.argmax(hg)) if hg.any() else big
    full_hold = (t + int(hold)) <= (n - 1)
    if si < big and si <= gi:
        exit_j = j0 + si
        exit_px = min(float(oo[si]), stop_px)
        reason = "stop"
    elif gi < big:
        exit_j = j0 + gi
        exit_px = max(float(oo[gi]), goal_px)
        reason = "goal"
    else:
        vidx = np.flatnonzero(vv)
        jj = int(vidx[-1])
        exit_j = j0 + jj
        exit_px = float(cc[jj])
        reason = "time" if full_hold else "open_at_end"
    return {"entry_t": int(t), "exit_t": int(exit_j), "entry_px": entry,
            "exit_px": float(exit_px), "gross": float(exit_px / entry - 1.0),
            "reason": reason, "hold_min": int(exit_j - t)}


def make_trade(coin, t, out, params, cash, last_buy):
    entry = out["entry_px"]
    gross = out["gross"]
    spend = max(cash * TICKET_PCT, MIN_TICKET)
    # Need enough cash to pay the buy fee on the ticket.
    if cash < MIN_TICKET * (1.0 + FEE_SIDE) or spend > cash / (1.0 + FEE_SIDE):
        spend = min(spend, cash / (1.0 + FEE_SIDE))
        if spend < MIN_TICKET:
            return None, cash
    buy_cost = spend * (1.0 + FEE_SIDE)
    proceeds = spend * (1.0 + gross) * (1.0 - FEE_SIDE)
    new_cash = cash - buy_cost + proceeds
    pnl = new_cash - cash
    return {
        "coin": coin, "entry_t": int(t), "exit_t": int(out["exit_t"]),
        "entry_px": entry, "exit_px": out["exit_px"], "gross": gross,
        "reason": out["reason"], "hold_min": out["hold_min"],
        "spend": spend, "bill": buy_cost, "cash_before": cash,
        "cash_after_buy": cash - buy_cost, "cash_after": new_cash, "pnl": pnl,
        "net_pct": (pnl / spend) * 100.0 if spend > 0 else 0.0,
        "win": pnl > 0.0,
        "exit_goal": params["goal"], "exit_stop": params["stop"],
    }, new_cash


def simulate_portfolio(data, coins, by_t, times, params, n, coin_order):
    cash = START_BAL
    trades = []
    last_buy = {}
    next_free = ENTRY_LOOKBACK + 1
    idx = bisect.bisect_left(times, next_free)
    while idx < len(times):
        t = int(times[idx])
        if t < next_free:
            idx += 1
            continue
        best = None
        for coin, mv in by_t[t]:
            if t - last_buy.get(coin, -10**9) < COOLDOWN_MIN:
                continue
            if best is None or mv > best[1] or (
                    mv == best[1] and coin_order.get(coin, 999) < coin_order.get(best[0], 999)):
                best = (coin, mv)
        if best is None:
            idx += 1
            continue
        coin = best[0]
        out = eval_outcome(data[coin], t, params["goal"], params["stop"], params["hold"])
        if out is None:
            idx += 1
            continue
        tr, new_cash = make_trade(coin, t, out, params, cash, last_buy)
        if tr is None:
            break
        tr["move24"] = best[1]
        trades.append(tr)
        cash = new_cash
        last_buy[coin] = t
        next_free = out["exit_t"] + 1
        idx = bisect.bisect_left(times, next_free, idx)
    return {"trades": trades, "final": cash}


def simulate_single_coin(data, coin, by_t, times, params, n):
    cash = START_BAL
    trades = []
    last_buy_t = -10**9
    next_free = ENTRY_LOOKBACK + 1
    idx = bisect.bisect_left(times, next_free)
    while idx < len(times):
        t = int(times[idx])
        if t < next_free:
            idx += 1
            continue
        if t - last_buy_t < COOLDOWN_MIN:
            idx += 1
            continue
        out = eval_outcome(data[coin], t, params["goal"], params["stop"], params["hold"])
        if out is None:
            idx += 1
            continue
        tr, new_cash = make_trade(coin, t, out, params, cash, {coin: last_buy_t})
        if tr is None:
            break
        mv = None
        for c, m in by_t[t]:
            if c == coin:
                mv = m
                break
        tr["move24"] = mv
        trades.append(tr)
        cash = new_cash
        last_buy_t = t
        next_free = out["exit_t"] + 1
        idx = bisect.bisect_left(times, next_free, idx)
    return {"trades": trades, "final": cash}


def max_loss_streak(trades):
    best = cur = 0
    for tr in trades:
        if tr["pnl"] <= 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def coin_breakdown(trades):
    agg = collections.defaultdict(lambda: {"trades": 0, "wins": 0, "pnl": 0.0,
                                           "mean_pct": 0.0})
    for tr in trades:
        a = agg[tr["coin"]]
        a["trades"] += 1
        a["wins"] += 1 if tr["win"] else 0
        a["pnl"] += tr["pnl"]
        a["mean_pct"] += tr["net_pct"]
    out = {}
    for c, a in agg.items():
        out[c] = {
            "trades": a["trades"],
            "win_rate_pct": round(100.0 * a["wins"] / a["trades"], 2) if a["trades"] else 0.0,
            "mean_net_pct": round(a["mean_pct"] / a["trades"], 4) if a["trades"] else 0.0,
            "net_usd": round(a["pnl"], 4),
        }
    return out


def equity_curve(result, data, n):
    eq = np.full(n, START_BAL, dtype=np.float64)
    pos = 0
    cash = START_BAL
    for tr in result["trades"]:
        if tr["entry_t"] > pos:
            eq[pos:tr["entry_t"]] = cash
        spend = tr["spend"]
        entry = tr["entry_px"]
        exit_t = tr["exit_t"]
        # mark open minutes using close and an estimated sell fee
        for t in range(tr["entry_t"], exit_t):
            px = data[tr["coin"]]["C"][t]
            if np.isfinite(px) and px > 0:
                eq[t] = tr["cash_after_buy"] + spend * (px / entry) * (1.0 - FEE_SIDE)
            else:
                eq[t] = tr["cash_after_buy"] + spend * (1.0 - FEE_SIDE)
        eq[exit_t] = tr["cash_after"]
        cash = tr["cash_after"]
        pos = exit_t + 1
    if pos < n:
        eq[pos:] = cash
    return eq


def daily_checks(eq, t_start, t_end, tz=timezone.utc):
    """Day-close equity comparisons; first day compares to START_BAL."""
    days = []
    n = len(eq)
    # local date for each minute (cheap enough on sampled ends)
    prev_date = None
    last_close = None
    cur_day = None
    for i in range(n):
        ts = t_start + 60 * i
        d = datetime.fromtimestamp(ts, tz).date()
        if prev_date is not None and d != prev_date:
            days.append((str(prev_date), float(eq[i - 1])))
        prev_date = d
    if prev_date is not None:
        days.append((str(prev_date), float(eq[n - 1])))
    down = []
    min_close = START_BAL
    ever_below_start = False
    prev = START_BAL
    worst = None
    for d, close in days:
        chg = close - prev
        pct = (close / prev - 1.0) * 100.0 if prev > 0 else 0.0
        if chg < 0:
            down.append({"date": d, "close": round(close, 4),
                         "change_usd": round(chg, 4), "change_pct": round(pct, 4)})
            if worst is None or chg < worst["change_usd"]:
                worst = down[-1]
        min_close = min(min_close, close)
        if close < START_BAL - 1e-9:
            ever_below_start = True
        prev = close
    return {
        "days": len(days),
        "down_days": len(down),
        "worst_day": worst,
        "min_day_close": round(min_close, 2),
        "ever_below_start_on_day_close": ever_below_start,
        "day_closes": [{"date": d, "close": round(c, 4)} for d, c in days],
    }


def summarize(result, params, data, t_start, t_end, n, coin_order, with_daily=True):
    trades = result["trades"]
    final = float(result["final"])
    pnls = [tr["pnl"] for tr in trades]
    nets = [tr["net_pct"] for tr in trades]
    wins = sum(1 for tr in trades if tr["win"])
    by_coin = coin_breakdown(trades)
    best_coin = max(by_coin.items(), key=lambda kv: kv[1]["net_usd"]) if by_coin else None
    worst_coin = min(by_coin.items(), key=lambda kv: kv[1]["net_usd"]) if by_coin else None
    eq = equity_curve(result, data, n) if with_daily else np.asarray([final])
    day_utc = daily_checks(eq, t_start, t_end, timezone.utc) if with_daily else None
    day_mt = daily_checks(eq, t_start, t_end, MT) if with_daily else None
    return {
        "label": params["label"],
        "start_balance": START_BAL,
        "final_balance": round(final, 2),
        "net_usd": round(final - START_BAL, 2),
        "trades": len(trades),
        "wins": wins,
        "win_rate_pct": round(100.0 * wins / len(trades), 2) if trades else 0.0,
        "mean_net_pct": round(float(np.mean(nets)), 4) if nets else 0.0,
        "mean_net_usd": round(float(np.mean(pnls)), 4) if pnls else 0.0,
        "worst_single_loss_usd": round(float(np.min(pnls)), 2) if pnls else 0.0,
        "worst_loss_streak": max_loss_streak(trades),
        "outcomes": dict(collections.Counter(tr["reason"] for tr in trades)),
        "best_coin": {"coin": best_coin[0], **best_coin[1]} if best_coin else None,
        "worst_coin": {"coin": worst_coin[0], **worst_coin[1]} if worst_coin else None,
        "by_coin": by_coin,
        "daily_utc": day_utc,
        "daily_mt": day_mt,
        "min_equity": round(float(np.min(eq)), 2) if len(eq) else START_BAL,
        "max_equity": round(float(np.max(eq)), 2) if len(eq) else START_BAL,
        "trade_list": trades,
    }


def build_eligible_and_left_out(coins54, tape, live_ts, new_ts, live_rng, new_rng,
                                t_end, t_start, minutes):
    tape_n = next(iter(tape.values()))["n"]
    tape_end_ts = T0_A + 60 * tape_n  # exclusive

    def count_dense(c):
        parts = []
        if c in tape:
            ts = T0_A + 60 * np.arange(tape_n)
            m = (ts >= t_start) & (ts < t_start + 60 * minutes)
            parts.append(ts[m])
        if len(live_ts.get(c, [])):
            d = live_ts[c]
            m = (d >= t_start) & (d < t_start + 60 * minutes)
            if c in tape:
                m &= d >= tape_end_ts
            parts.append(d[m])
        if len(new_ts.get(c, [])):
            d = new_ts[c]
            m = (d >= t_start) & (d < t_start + 60 * minutes)
            if c in tape:
                m &= d >= tape_end_ts
            parts.append(d[m])
        if not parts:
            return 0.0
        allts = np.unique(np.concatenate(parts))
        return len(allts) / float(minutes)

    eligible = []
    left_out = []
    for c in coins54:
        frac = count_dense(c)
        if frac >= DENSE_FRAC:
            eligible.append(c)
            continue
        why = []
        live_info = live_rng.get(c)
        new_info = new_rng.get(c)
        if c in live_ts and len(live_ts[c]):
            tail_start, tail_n = dense_tail_start(live_ts[c], t_end)
            if tail_start:
                why.append(f"live cache dense only {tail_n/1440.0:.1f} days "
                           f"({iso(tail_start)} -> newest)")
        if live_info:
            why.append(f"live cache {live_info[0]} bars since {iso(live_info[1])}")
        else:
            why.append("no 1m bars in the live cache")
        if new_info:
            why.append(f"backfill {new_info[0]} bars "
                       f"{iso(new_info[1])}..{iso(new_info[2])} (sparse)")
        if c == "DOGEUSD":
            why.append("only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape")
        left_out.append({"coin": c, "why": "; ".join(why)})
    return eligible, left_out


def main():
    t0 = time.time()
    coins54 = contest_coins_54()
    assert len(coins54) == 54, len(coins54)
    tape = load_tape()
    live_rng = db_ranges(LIVE_DB)
    new_rng = db_ranges(NEW_DB)
    max_ts_all = max([v[2] for v in live_rng.values()]
                     + [T0_A + 60 * (next(iter(tape.values()))["n"] - 1)])
    t_end = ((max_ts_all // 60) - 2) * 60
    print(f"newest minute {iso(t_end)} UTC; loading ts ...", flush=True)

    live_ts = db_ts(LIVE_DB, coins54)
    new_ts = db_ts(NEW_DB, coins54)
    print(f"ts loaded ({time.time()-t0:.1f}s)", flush=True)

    tapes = {}
    for key, t_start in (("B", T0_B), ("A", T0_A)):
        minutes = int((t_end - t_start) // 60) + 1
        eligible, left_out = build_eligible_and_left_out(
            coins54, tape, live_ts, new_ts, live_rng, new_rng, t_end, t_start, minutes)
        print(f"Tape {key}: {len(eligible)} coins: {' '.join(eligible)}", flush=True)
        need_live = [c for c in eligible if c in live_rng]
        need_new = [c for c in eligible if c in new_rng]
        live_bars = load_db_bars(LIVE_DB, need_live)
        new_bars = load_db_bars(NEW_DB, need_new)
        data = build_arrays(eligible, t_start, minutes, tape, live_bars, new_bars,
                            T0_A + 60 * next(iter(tape.values()))["n"], T0_A)
        gate = btc_gate_minute(data["BTCUSD"], minutes)
        by_t, times = candidate_events(data, eligible, gate, minutes)
        coin_order = {c: i for i, c in enumerate(eligible)}
        res = {
            "key": key,
            "start_utc": iso(t_start),
            "end_utc": iso(t_end),
            "minutes": minutes,
            "coins": eligible,
            "left_out": left_out if key == "B" else None,
            "gate_ok_minutes": int(gate.sum()),
            "signal_minutes": len(times),
            "signal_pairs": sum(len(v) for v in by_t.values()),
            "exits": {},
            "single_coin": {},
        }
        for ek, params in EXITS.items():
            result = simulate_portfolio(data, eligible, by_t, times, params,
                                        minutes, coin_order)
            summ = summarize(result, params, data, t_start, t_end, minutes, coin_order)
            res["exits"][ek] = summ
            single = {}
            for c in eligible:
                # restrict candidates to this coin only
                ctimes = sorted(int(t) for t in by_t if any(x[0] == c for x in by_t[t]))
                sr = simulate_single_coin(data, c, by_t, ctimes, params, minutes)
                singles = summarize(sr, params, {c: data[c]},
                                    t_start, t_end, minutes, {c: 0}, with_daily=False)
                # Skip daily/eq overhead kept for portfolio only
                single[c] = {
                    "final_balance": singles["final_balance"],
                    "net_usd": singles["net_usd"],
                    "trades": singles["trades"],
                    "win_rate_pct": singles["win_rate_pct"],
                    "mean_net_pct": singles["mean_net_pct"],
                    "worst_single_loss_usd": singles["worst_single_loss_usd"],
                    "worst_loss_streak": singles["worst_loss_streak"],
                    "outcomes": singles["outcomes"],
                }
            res["single_coin"][ek] = single
            print(f"Tape {key} {ek}: trades={summ['trades']} final=${summ['final_balance']:.2f} "
                  f"win%={summ['win_rate_pct']:.1f} mean%={summ['mean_net_pct']:.3f} "
                  f"({time.time()-t0:.0f}s)", flush=True)
        # flip count standalone coin net
        flips = []
        for c in eligible:
            o = res["single_coin"]["old"][c]["net_usd"]
            nw = res["single_coin"]["new"][c]["net_usd"]
            if o < 0 and nw > 0:
                flips.append({"coin": c, "old_net_usd": o, "new_net_usd": nw})
        res["coin_flips_standalone"] = flips
        # portfolio contribution flips
        po = res["exits"]["old"]["by_coin"]
        pn = res["exits"]["new"]["by_coin"]
        pflips = []
        for c in set(list(po.keys()) + list(pn.keys())):
            o = po.get(c, {}).get("net_usd", 0.0)
            nw = pn.get(c, {}).get("net_usd", 0.0)
            if o < 0 and nw > 0:
                pflips.append({"coin": c, "old_net_usd": o, "new_net_usd": nw})
        res["coin_flips_portfolio"] = pflips
        tapes[key] = res

    doc = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "newest_minute_utc": iso(t_end),
        "rules": {
            "entry": "+2.50% close move over 24 minutes, long only; strongest mover; "
                     "BTC 15m close above rising 20 EMA; one position; 90m same-coin cooldown",
            "old": EXITS["old"]["label"],
            "new": EXITS["new"]["label"],
            "cost_round_trip_pct": 1.6,
            "cost_per_side_pct": 0.8,
            "start_balance_usd": START_BAL,
            "ticket_pct": 35.0,
            "min_ticket_usd": MIN_TICKET,
            "fills": "1m high/low taps; stop first on tie; goal fill max(open, goal); "
                     "stop fill min(open, stop); hold close at t+180",
        },
        "data": {
            "sources": [str(TAPE_NPZ), str(LIVE_DB), str(NEW_DB)],
            "read_only": True,
            "note": "No stored historical Scout watch list; all dense-1m coins are eligible.",
        },
        "tapes": tapes,
    }
    OUT_JSON.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    write_report(doc)
    print(f"wrote {OUT_MD.name} and {OUT_JSON.name} ({time.time()-t0:.0f}s)", flush=True)


def write_report(doc):
    tapes = doc["tapes"]
    B = tapes["B"]
    A = tapes["A"]
    lines = []
    A_ = lines.append
    A_("# Bot cherry-picker — old exit vs new exit on the newest 1-minute tape")
    A_("")
    A_("Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache or push was changed.")
    A_("")
    A_("## Rules tested")
    A_("")
    A_("- **Entry (bot cherry picker)**: +2.50% close move over 24 minutes, long only. Strongest mover wins. BTC gate: completed 15-minute close above a rising 20-period EMA. One position at a time. 90-minute same-coin duplicate-buy cooldown.")
    A_("- **Old exit**: goal +1.50%, stop -1.25%, hold 180 minutes (stop first on a same-minute tie).")
    A_("- **New exit**: goal +2.00%, stop -1.50%, hold 180 minutes (stop first on a same-minute tie).")
    A_("- **Cost**: 1.60% round trip on every trade, charged as 0.80% per side on both the buy and the sell. No extra spread added.")
    A_("- **Sizing**: start balance $381.25. Each buy spends 35% of current cash, with a $50 minimum ticket. One position at a time.")
    A_("- **Fills**: honest 1-minute bar engine. Stop fills at min(bar open, stop line); goal fills at max(bar open, goal line); high/low taps; stop wins a same-minute tie; hold exits at the close of minute t+180 (or last close if the tape ends).")
    A_("- **Watch list**: the live bot only scans pairs on the Scout watch list, but there is no stored historical watch list. This test treats every coin with dense 1-minute history as eligible, coin by coin and in the one-position portfolio.")
    A_("")
    A_("## Data")
    A_("")
    A_(f"- Newest minute: **{doc['newest_minute_utc']} UTC**.")
    A_("- Sources (all read-only): `race_bars_combined_2026_01_01_now.npz` (13 whole-year coins), `ohlcv_cache.db` ohlcv1m (newest bars), `sandbox_new_coins_2026_12_22.db` (fills only missing minutes).")
    A_(f"- **Newest 15-coin tape (primary)**: {B['start_utc']} -> {B['end_utc']} UTC, {B['minutes']} minutes ({B['minutes']/1440:.2f} days), {len(B['coins'])} coins: {', '.join(B['coins'])}.")
    A_(f"- **Whole-year 13-coin cross-check**: {A['start_utc']} -> {A['end_utc']} UTC, {A['minutes']} minutes ({A['minutes']/1440:.2f} days), {len(A['coins'])} coins: {', '.join(A['coins'])}.")
    A_(f"- Left out of the 54 contest coins (lack of dense 1-minute history over the newest window): **{len(B['left_out'])} coins**. Table at the end.")
    A_("")
    for key, res, title in (("B", B, "Primary: newest 15-coin tape"),
                            ("A", A, "Cross-check: whole-year 13-coin tape")):
        A_(f"## {title}")
        A_("")
        A_(f"{res['minutes']} minutes ({res['minutes']/1440:.2f} days), {len(res['coins'])} coins. BTC gate open {100*res['gate_ok_minutes']/res['minutes']:.1f}% of minutes; {res['signal_pairs']} coin-minute signals before slot allocation.")
        A_("")
        A_("| Exit | Trades | Win rate after cost | Mean per trade after cost | Net $ over tape | Worst single loss | Worst run of losses | Best coin by net | Worst coin by net | Coins flipping old-neg -> new-pos (standalone) |")
        A_("|---|---:|---:|---:|---:|---:|---:|---|---|---:|")
        flips = res["coin_flips_standalone"]
        flips_txt = ", ".join(f"{x['coin']} ({usd(x['old_net_usd'])} -> {usd(x['new_net_usd'])})" for x in flips) or "none"
        for ek in ("old", "new"):
            e = res["exits"][ek]
            bc = e["best_coin"]
            wc = e["worst_coin"]
            bcs = f"{bc['coin']} {usd(bc['net_usd'])}" if bc else "-"
            wcs = f"{wc['coin']} {usd(wc['net_usd'])}" if wc else "-"
            flip_cell = len(flips) if ek == "new" else "—"
            A_(f"| {e['label']} | {e['trades']} | {e['win_rate_pct']:.1f}% | {e['mean_net_pct']:+.3f}% "
               f"({usd(e['mean_net_usd'])}/trade) | {usd(e['net_usd'])} | {usd(e['worst_single_loss_usd'])} | "
               f"{e['worst_loss_streak']} | {bcs} | {wcs} | {flip_cell} |")
        A_("")
        A_(f"- Coin-by-coin standalone net: coins positive under the new exit that were negative under the old exit: **{len(flips)}**" + (f" ({flips_txt})" if flips else "") + ".")
        pf = res["coin_flips_portfolio"]
        A_(f"- In the one-position portfolio by coin net: {len(pf)} coin(s) flip from negative to positive" + (f": {', '.join(x['coin'] for x in pf)}" if pf else "") + ".")
        A_("- Outcome counts: old " + str(res["exits"]["old"]["outcomes"]) + "; new " + str(res["exits"]["new"]["outcomes"]) + ".")
        A_("")
        A_("### Balance and daily check")
        A_("")
        A_("| Exit | Start | Ending balance | Return | Min equity | Worst day close | Down days (UTC) | Any day close below start? |")
        A_("|---|---:|---:|---:|---:|---:|---:|---|")
        for ek in ("old", "new"):
            e = res["exits"][ek]
            d = e["daily_utc"]
            wd = d["worst_day"]
            wdtxt = f"{wd['date']} {usd(wd['change_usd'])} ({wd['change_pct']:+.2f}%)" if wd else "none"
            A_(f"| {e['label']} | {usd(START_BAL)} | {usd(e['final_balance'])} | "
               f"{100*(e['final_balance']/START_BAL-1):+.2f}% | {usd(e['min_equity'])} | {wdtxt} | "
               f"{d['down_days']} of {d['days']} | {'yes' if d['ever_below_start_on_day_close'] else 'no'} |")
        A_("")
        # Denver daily check too
        A_("Denver-day check (the bot's day_close timezone): " + "; ".join(
            f"{ek}: {res['exits'][ek]['daily_mt']['down_days']} down days of {res['exits'][ek]['daily_mt']['days']}, worst "
            + (usd(res['exits'][ek]['daily_mt']['worst_day']['change_usd']) if res['exits'][ek]['daily_mt']['worst_day'] else "none")
            + ", any day close below start: " + ("yes" if res["exits"][ek]["daily_mt"]["ever_below_start_on_day_close"] else "no")
            for ek in ("old", "new")) + ".")
        A_("")
        if key == "B":
            A_("### Coin-by-coin standalone runs (same $381.25 start, 35% ticket, $50 minimum)")
            A_("")
            A_("Each coin is run alone (one position, same entry, BTC gate and cooldown) to show what the coin itself did under each exit.")
            A_("")
            A_("| Coin | Old trades | Old win% | Old mean/trade | Old net $ | Old final | New trades | New win% | New mean/trade | New net $ | New final | Flip neg->pos |")
            A_("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
            for c in res["coins"]:
                o = res["single_coin"]["old"][c]
                nw = res["single_coin"]["new"][c]
                flip = o["net_usd"] < 0 and nw["net_usd"] > 0
                A_(f"| {c} | {o['trades']} | {o['win_rate_pct']:.1f}% | {o['mean_net_pct']:+.3f}% | {usd(o['net_usd'])} | "
                   f"{usd(o['final_balance'])} | {nw['trades']} | {nw['win_rate_pct']:.1f}% | {nw['mean_net_pct']:+.3f}% | "
                   f"{usd(nw['net_usd'])} | {usd(nw['final_balance'])} | {'yes' if flip else 'no'} |")
            A_("")
            A_("### One-position portfolio by coin net")
            A_("")
            A_("| Coin | Old trades | Old net $ | New trades | New net $ |")
            A_("|---|---:|---:|---:|---:|")
            allc = sorted(set(list(res["exits"]["old"]["by_coin"].keys())
                              + list(res["exits"]["new"]["by_coin"].keys())))
            for c in allc:
                o = res["exits"]["old"]["by_coin"].get(c, {"trades": 0, "net_usd": 0.0})
                nw = res["exits"]["new"]["by_coin"].get(c, {"trades": 0, "net_usd": 0.0})
                A_(f"| {c} | {o['trades']} | {usd(o['net_usd'])} | {nw['trades']} | {usd(nw['net_usd'])} |")
            A_("")
    # verdict
    old = B["exits"]["old"]
    new = B["exits"]["new"]
    pays = new["mean_net_pct"] > 0
    better = new["final_balance"] > old["final_balance"]
    A_("## One plain sentence")
    A_("")
    if pays:
        A_(f"The new exit pays on the bot's real 1.60% round-trip cost (mean {new['mean_net_pct']:+.3f}% per trade) "
           f"and ends at {usd(new['final_balance'])} vs {usd(old['final_balance'])} for the old exit, so it can replace the old exit.")
    else:
        A_(f"No: the new exit does not pay on the bot's real 1.60% round-trip cost (mean {new['mean_net_pct']:+.3f}% per trade, "
           f"ending at {usd(new['final_balance'])} from {usd(START_BAL)} vs {usd(old['final_balance'])} for the old exit), "
           f"and it should not replace the bot's current exit.")
    A_("")
    A_("## What I need from Anthony")
    A_("")
    A_("1. Confirm the old exit to compare: your note says +1.50% goal, but the live bot code now lifts the small-balance goal to +2.60% (round-trip fee 1.60% + 1.00% margin). I tested the +1.50% old exit exactly as you stated.")
    A_("2. Confirm whether the live watch-list filter should be replayed. There is no saved watch-list history, so I tested every coin with dense 1-minute history (15 coins) instead of only pairs that were on the watch list at each past minute.")
    A_("")
    A_("## Coins left out")
    A_("")
    A_(f"{len(B['left_out'])} of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest ({100*DENSE_FRAC:.0f}% of minutes needed).")
    A_("")
    A_("| Coin | Why left out |")
    A_("|---|---|")
    for x in B["left_out"]:
        A_(f"| {x['coin']} | {x['why']} |")
    A_("")
    A_("Engine caveats: no stored historical watch list; flat-filled tape minutes are included only where the source marks a bar valid; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the 180-minute hold; an open trade at the tape end is marked at the last valid close.")
    A_("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
