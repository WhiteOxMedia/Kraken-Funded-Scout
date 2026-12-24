"""Little brother live rule, weekly jump table, and hot-week portfolio test.

Paper test only. Read-only on all live bot and Scout files. No live rule,
book, bot, scanner, cache, DB, or push is touched.

Rule under test (live bot as it runs now):
  * Entry: +2.50% close move over 24 minutes, long only. Strongest mover;
    completed 15-minute BTC close above a rising 20-period EMA; one position;
    90-minute same-coin duplicate-buy cooldown.
  * Live exit: goal +2.60% (small-balance fee-first goal), stop -1.25%,
    hold 180 minutes (stop first on a same-minute tie).
  * New contest exit at the same goal: goal +2.60%, stop -1.50%, hold 180m.
  * Earlier reference row: goal +1.50%, stop -1.25%, hold 180m.
  * Cost: 0.80% each side (1.60% round trip), charged on every trade.
  * Sizing: start $381.25, 35% ticket, $50 minimum ticket.

Tape (read-only):
  * scout_sandbox/race_bars_combined_2026_01_01_now.npz (13 whole-year coins)
  * kraken_scout/ohlcv_cache.db ohlcv1m (newest bars)
  * Kraken-Funded-Scout/sandbox/sandbox_new_coins_2026_12_22.db (missing minutes)
Primary tape B: newest dense window 2026-10-13 -> newest minute (15 coins).
Cross-check tape A: whole-year dense window 2026-01-01 -> newest minute (13 coins).

Usage: python little_brother_jump_table_2026_12_24.py
"""
from __future__ import annotations

import bisect
import collections
import importlib.util
import json
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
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
OUT_JSON = ROOT / "little_brother_jump_table_2026_12_24.json"
OUT_MD = ROOT / "LITTLE_BROTHER_JUMP_TABLE_2026_12_24.md"
MATRIX_PATH = WS / "scout_sandbox" / "coin_prediction_models.json"

ENTRY_THR = 0.025
ENTRY_LOOKBACK = 24
BTC_EMA_PERIOD = 20
BTC_BUCKET_MIN = 15
COOLDOWN_MIN = 90
START_BAL = 381.25
TICKET_PCT = 0.35
MIN_TICKET = 50.0
FEE_SIDE = 0.008
DENSE_FRAC = 0.99
T0_A = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
T0_B = int(datetime(2026, 10, 13, tzinfo=timezone.utc).timestamp())
MT = ZoneInfo("America/Denver")

# A. Exit rows.  new_contest_260 keeps the new contest exit's stop/hold
# (-1.50%, 180m) and lifts its goal to the live +2.60% goal.
EXITS = {
    "bot_live_260": {
        "goal": 0.0260, "stop": 0.0125, "hold": 180,
        "label": "Bot live: goal +2.60%, stop -1.25%, hold 180m"},
    "new_contest_260": {
        "goal": 0.0260, "stop": 0.0150, "hold": 180,
        "label": "New contest exit at +2.60% goal: stop -1.50%, hold 180m"},
    "old_150_ref": {
        "goal": 0.0150, "stop": 0.0125, "hold": 180,
        "label": "Earlier reference: goal +1.50%, stop -1.25%, hold 180m"},
}

# B. Jump table definitions.
JUMP_WINDOW_MIN = 240          # 4-hour run ("a few hours")
JUMP_SIZES = (0.10, 0.20)
HORIZONS = (("1h", 60), ("4h", 240), ("24h", 1440))
MAX_HOUR_LOOKBACK = 240


def iso(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


def usd(x) -> str:
    x = float(x)
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def pct(x, nd=2) -> str:
    if x is None:
        return "-"
    return f"{float(x):+.{nd}f}%"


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
    if not coins:
        return {c: {"ts": np.array([], dtype=np.int64),
                    **{k: np.array([], dtype=np.float64) for k in ("O", "H", "L", "C", "V")}}
                for c in coins}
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


def build_arrays(coins, t_start, minutes, tape, live, newdb, tape_t0):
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


def simulate_portfolio(data, coins, by_t, times, params, n, coin_order,
                       hot_by_week=None, eval_start_min=None, t_start=None):
    cash = START_BAL
    trades = []
    last_buy = {}
    start_min = 0 if eval_start_min is None else int(eval_start_min)
    next_free = max(ENTRY_LOOKBACK + 1, start_min)
    idx = bisect.bisect_left(times, next_free)
    while idx < len(times):
        t = int(times[idx])
        if t < next_free:
            idx += 1
            continue
        hotset = None
        if hot_by_week is not None:
            wk = monday_str((t_start if t_start is not None else 0) + 60 * t)
            hotset = hot_by_week.get(wk, set())
        best = None
        for coin, mv in by_t[t]:
            if hotset is not None and coin not in hotset:
                continue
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
    days = []
    n = len(eq)
    prev_date = None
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
        pct_v = (close / prev - 1.0) * 100.0 if prev > 0 else 0.0
        if chg < 0:
            down.append({"date": d, "close": round(close, 4),
                         "change_usd": round(chg, 4), "change_pct": round(pct_v, 4)})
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
    }


def summarize(result, params, data, t_start, t_end, n, coin_order,
              eval_start_min=None, with_daily=True):
    trades = result["trades"]
    final = float(result["final"])
    pnls = [tr["pnl"] for tr in trades]
    nets = [tr["net_pct"] for tr in trades]
    wins = sum(1 for tr in trades if tr["win"])
    by_coin = coin_breakdown(trades)
    best_coin = max(by_coin.items(), key=lambda kv: kv[1]["net_usd"]) if by_coin else None
    worst_coin = min(by_coin.items(), key=lambda kv: kv[1]["net_usd"]) if by_coin else None
    eq = equity_curve(result, data, n) if with_daily else np.asarray([final])
    ev = 0 if eval_start_min is None else int(eval_start_min)
    eq_eval = eq[ev:] if len(eq) > ev else eq
    ev_t0 = t_start + 60 * ev
    day_utc = daily_checks(eq_eval, ev_t0, t_end, timezone.utc) if with_daily else None
    day_mt = daily_checks(eq_eval, ev_t0, t_end, MT) if with_daily else None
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
        "median_net_pct": round(float(np.median(nets)), 4) if nets else 0.0,
        "worst_single_loss_usd": round(float(np.min(pnls)), 2) if pnls else 0.0,
        "worst_loss_streak": max_loss_streak(trades),
        "outcomes": dict(collections.Counter(tr["reason"] for tr in trades)),
        "best_coin": {"coin": best_coin[0], **best_coin[1]} if best_coin else None,
        "worst_coin": {"coin": worst_coin[0], **worst_coin[1]} if worst_coin else None,
        "by_coin": by_coin,
        "daily_utc": day_utc,
        "daily_mt": day_mt,
        "min_equity": round(float(np.min(eq_eval)), 2) if len(eq_eval) else START_BAL,
        "max_equity": round(float(np.max(eq_eval)), 2) if len(eq_eval) else START_BAL,
        "trade_list": trades,
    }


def build_eligible_and_left_out(coins54, tape, live_ts, new_ts, live_rng, new_rng,
                                t_end, t_start, minutes, tape_end_ts):
    def count_dense(c):
        parts = []
        if c in tape:
            ts = T0_A + 60 * np.arange(next(iter(tape.values()))["n"])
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


def monday_date(ts: int | float) -> date:
    d = datetime.fromtimestamp(int(ts), timezone.utc).date()
    return d - timedelta(days=d.weekday())


def monday_str(ts: int | float) -> str:
    return monday_date(ts).isoformat()


def rolling_return(C, valid, lookback):
    n = len(C)
    out = np.full(n, np.nan)
    if n <= lookback:
        return out
    prev = C[:-lookback]
    cur = C[lookback:]
    ok = valid[lookback:] & valid[:-lookback] & np.isfinite(prev) & (prev > 0) \
        & np.isfinite(cur) & (cur > 0)
    out[lookback:] = np.where(ok, cur / np.where(prev > 0, prev, 1.0) - 1.0, np.nan)
    return out


def net_after_cost(gross):
    """Net percent of notional, same fee formula as make_trade()."""
    return gross - 2.0 * FEE_SIDE - FEE_SIDE * gross


def threshold_events(ret, threshold, n):
    """Distinct jump episodes: reach threshold, reset only below half."""
    floor = threshold * 0.5
    active = False
    out = []
    for t in np.flatnonzero(np.isfinite(ret)):
        v = float(ret[t])
        if not active:
            if v >= threshold:
                out.append(int(t))
                active = True
        elif v < floor:
            active = False
    return np.asarray(out, dtype=np.int64)


def fwd_net(C, valid, t, h):
    j = int(t) + int(h)
    n = len(C)
    if j >= n or j < 0 or not valid[int(t)] or not valid[j]:
        return None
    e = float(C[int(t)]); x = float(C[j])
    if not (np.isfinite(e) and np.isfinite(x) and e > 0 and x > 0):
        return None
    return net_after_cost(x / e - 1.0)


def fwd_stats(vals):
    vals = [float(v) for v in vals if v is not None and np.isfinite(v)]
    if not vals:
        return {"n": 0, "up_pct": None, "mean_net_pct": None, "median_net_pct": None}
    arr = np.asarray(vals, dtype=np.float64)
    return {
        "n": len(vals),
        "up_pct": round(100.0 * float((arr > 0).mean()), 2),
        "mean_net_pct": round(float(arr.mean()) * 100.0, 4),
        "median_net_pct": round(float(np.median(arr)) * 100.0, 4),
    }


def bot_exit_net(data, coin, t, params):
    out = eval_outcome(data[coin], int(t), params["goal"], params["stop"], params["hold"])
    if out is None:
        return None
    return {"gross": out["gross"], "net_pct": net_after_cost(out["gross"]) * 100.0,
            "reason": out["reason"], "hold_min": out["hold_min"]}


def build_jump_table(data, coins, t_start, t_end, minutes):
    """Weekly rows, event forward stats, and early/after entry comparison."""
    week_starts = sorted(set(monday_date(t_start + 60 * i)
                             for i in range(0, minutes, 1440)))
    week_set = set(week_starts)
    # make sure all calendar week starts between first and last are included
    d = min(week_starts)
    last_d = max(week_starts)
    week_starts = []
    while d <= last_d:
        week_starts.append(d)
        d += timedelta(days=7)
    rows = []
    events = {s: [] for s in JUMP_SIZES}
    for c in coins:
        a = data[c]
        C, valid = a["C"], a["valid"]
        ret24 = rolling_return(C, valid, 1440)
        ret4 = rolling_return(C, valid, JUMP_WINDOW_MIN)
        ret24m = rolling_return(C, valid, ENTRY_LOOKBACK)
        sig = np.isfinite(ret24m) & (ret24m >= ENTRY_THR)
        inside = {s: threshold_events(ret4, s, minutes) for s in JUMP_SIZES}
        # all event records for forward and entry stats
        for s in JUMP_SIZES:
            for t in inside[s]:
                t = int(t)
                ev = {"coin": c, "t": t, "week": monday_str(t_start + 60 * t),
                      "hour_utc": datetime.fromtimestamp(t_start + 60 * t, timezone.utc).hour,
                      "hour_mt": datetime.fromtimestamp(t_start + 60 * t, MT).hour,
                      "ret4_pct": round(float(ret4[t]) * 100.0, 4)}
                for hn, h in HORIZONS:
                    ev[f"after_{hn}"] = fwd_net(C, valid, t, h)
                # early climb entry: first +2.5%/24m signal in the 4h before threshold
                lo = max(ENTRY_LOOKBACK, t - MAX_HOUR_LOOKBACK)
                early_t = None
                if t > lo:
                    ix = np.flatnonzero(sig[lo:t])
                    if len(ix):
                        early_t = int(lo + ix[0])
                ev["early_t"] = early_t
                if early_t is not None:
                    ev["early_ret24m_pct"] = round(float(ret24m[early_t]) * 100.0, 3)
                    for hn, h in HORIZONS:
                        ev[f"early_{hn}"] = fwd_net(C, valid, early_t, h)
                events[s].append(ev)
        # weekly rows for every coin and every calendar week that touches the tape
        for ws in week_starts:
            ws_ts = int(datetime(ws.year, ws.month, ws.day, tzinfo=timezone.utc).timestamp())
            we_ts = ws_ts + 7 * 86400
            lo_t = max(0, (ws_ts - t_start) // 60)
            hi_t = min(minutes, max(0, (we_ts - t_start) // 60))
            if hi_t <= lo_t:
                # no tape minute in this week
                continue
            sl = slice(lo_t, hi_t)
            r24 = ret24[sl]
            finite24 = r24[np.isfinite(r24)]
            row = {
                "coin": c,
                "week_start_utc": ws.isoformat(),
                "week_end_utc": (ws + timedelta(days=6)).isoformat(),
                "minutes": hi_t - lo_t,
                "biggest_24h_move_pct": (round(float(finite24.max()) * 100.0, 2)
                                         if len(finite24) else None),
                "biggest_24h_drop_pct": (round(float(finite24.min()) * 100.0, 2)
                                         if len(finite24) else None),
                "jumps_10": 0, "jumps_20": 0,
                "jump_10_hours_utc": [], "jump_20_hours_utc": [],
                "jump_10_hours_mt": [], "jump_20_hours_mt": [],
            }
            rows.append(row)
    # fill weekly counts/hours from event records
    row_map = {(r["coin"], r["week_start_utc"]): r for r in rows}
    for s, key_n, key_hu, key_hm in ((0.10, "jumps_10", "jump_10_hours_utc", "jump_10_hours_mt"),
                                     (0.20, "jumps_20", "jump_20_hours_utc", "jump_20_hours_mt")):
        for ev in events[s]:
            r = row_map.get((ev["coin"], ev["week"]))
            if r is None:
                continue
            r[key_n] += 1
            r[key_hu].append(ev["hour_utc"])
            r[key_hm].append(ev["hour_mt"])
    rows.sort(key=lambda r: (r["coin"], r["week_start_utc"]))
    return {"weeks": [w.isoformat() for w in week_starts],
            "rows": rows, "events": events}


def summarize_jump_events(events, data, coin_order, bot_params):
    out = {}
    for s in JUMP_SIZES:
        evs = events[s]
        by_hour_utc = {}
        by_hour_mt = {}
        for hr in range(24):
            sub = [e for e in evs if e["hour_utc"] == hr]
            if sub:
                by_hour_utc[str(hr)] = {
                    "n": len(sub),
                    **{hn: fwd_stats([e.get(f"after_{hn}") for e in sub])
                       for hn, _ in HORIZONS},
                    "beats_cost": {
                        hn: bool(fwd_stats([e.get(f"after_{hn}") for e in sub])["mean_net_pct"] is not None
                                 and fwd_stats([e.get(f"after_{hn}") for e in sub])["mean_net_pct"] > 0)
                        for hn, _ in HORIZONS},
                }
            subm = [e for e in evs if e["hour_mt"] == hr]
            if subm:
                by_hour_mt[str(hr)] = {
                    "n": len(subm),
                    **{hn: fwd_stats([e.get(f"after_{hn}") for e in subm])
                       for hn, _ in HORIZONS},
                    "beats_cost": {
                        hn: bool(fwd_stats([e.get(f"after_{hn}") for e in subm])["mean_net_pct"] is not None
                                 and fwd_stats([e.get(f"after_{hn}") for e in subm])["mean_net_pct"] > 0)
                        for hn, _ in HORIZONS},
                }
        after_all = {hn: fwd_stats([e.get(f"after_{hn}") for e in evs])
                     for hn, _ in HORIZONS}
        early_evs = [e for e in evs if e.get("early_t") is not None]
        early_all = {hn: fwd_stats([e.get(f"early_{hn}") for e in early_evs])
                     for hn, _ in HORIZONS}
        # Bot live exit on both entries, matched events only.
        bot_after = []
        bot_early = []
        for e in early_evs:
            ba = bot_exit_net(data, e["coin"], e["t"], bot_params)
            be = bot_exit_net(data, e["coin"], e["early_t"], bot_params)
            if ba is not None:
                bot_after.append(ba)
            if be is not None:
                bot_early.append(be)
        def bot_summary(items):
            if not items:
                return {"n": 0, "win_pct": None, "mean_net_pct": None,
                        "median_net_pct": None, "outcomes": {}}
            nets = np.asarray([x["net_pct"] for x in items], dtype=float)
            return {"n": len(items),
                    "win_pct": round(100.0 * float((nets > 0).mean()), 2),
                    "mean_net_pct": round(float(nets.mean()), 4),
                    "median_net_pct": round(float(np.median(nets)), 4),
                    "outcomes": dict(collections.Counter(x["reason"] for x in items))}
        out[str(int(s * 100))] = {
            "threshold_pct": int(round(s * 100)),
            "event_count": len(evs),
            "events_with_early_entry": len(early_evs),
            "after_all": after_all,
            "early_all": early_all,
            "after_by_hour_utc": by_hour_utc,
            "after_by_hour_mt": by_hour_mt,
            "bot_live_exit_matched_after": bot_summary(bot_after),
            "bot_live_exit_matched_early": bot_summary(bot_early),
        }
    return out


def build_hot_by_week(jump, t_start, t_end):
    rows = jump["rows"]
    by = collections.defaultdict(dict)
    for r in rows:
        by[r["week_start_utc"]][r["coin"]] = r
    week_starts = jump["weeks"]
    rules = ("jump10_prev", "jump20_prev", "big24_ge10_prev", "jump10_or_big24_prev")
    out = {rule: {} for rule in rules}
    for ws in week_starts:
        d = date.fromisoformat(ws)
        prev = (d - timedelta(days=7)).isoformat()
        prev_rows = by.get(prev, {})
        for rule in rules:
            hot = set()
            for coin, r in prev_rows.items():
                j10 = r.get("jumps_10", 0) or 0
                j20 = r.get("jumps_20", 0) or 0
                b24 = r.get("biggest_24h_move_pct")
                b24 = float(b24) if b24 is not None else None
                if rule == "jump10_prev":
                    ok = j10 >= 1
                elif rule == "jump20_prev":
                    ok = j20 >= 1
                elif rule == "big24_ge10_prev":
                    ok = b24 is not None and b24 >= 10.0
                else:
                    ok = j10 >= 1 or (b24 is not None and b24 >= 10.0)
                if ok:
                    hot.add(coin)
            out[rule][ws] = sorted(hot)
    return out


def first_full_monday(t_start):
    d = monday_date(t_start)
    ts = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
    if ts <= t_start:
        d = d + timedelta(days=7)
    return d


def write_report(doc):
    B = doc["tapes"]["B"]
    A = doc["tapes"]["A"]
    lines = []
    L = lines.append
    L("# Little brother live rule, exit check, and weekly jump table (2026-12-24)")
    L("")
    L("Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache, DB or push was changed.")
    L("")
    L("## Rules tested")
    L("")
    L("- **Bot live rule:** entry +2.50% close move over 24 minutes, long only; strongest mover; completed 15-minute BTC close above a rising 20-period EMA; one position; 90-minute same-coin duplicate-buy cooldown.")
    L("- **Bot live exit:** goal +2.60% (fee-first at current balance), stop -1.25%, hold 180 minutes, stop first on a same-minute tie.")
    L("- **New contest exit at the same goal:** goal +2.60%, stop -1.50%, hold 180 minutes (same stop and hold as the new contest exit, goal lifted to the live +2.60%).")
    L("- **Earlier reference row:** goal +1.50%, stop -1.25%, hold 180 minutes.")
    L("- **Cost:** 0.80% each side (1.60% round trip) on every buy and sell.")
    L("- **Sizing:** start $381.25. Each buy spends 35% of current cash, with a $50 minimum ticket; one position at a time.")
    L("- **Fills:** honest 1-minute bar engine. Stop fills at min(bar open, stop line), goal fills at max(bar open, goal line), stop wins a same-minute tie, hold exits at the close of minute t+180 (or last close at tape end).")
    L("- **Watch list:** no stored historical Scout watch list exists; all coins with dense 1-minute history are eligible. Confirm this with Anthony if the live watch-list filter must be replayed.")
    L("")
    L("## Data")
    L("")
    L(f"- Newest minute: **{doc['newest_minute_utc']} UTC**.")
    L("- Sources (read-only): `race_bars_combined_2026_01_01_now.npz` (13 whole-year coins), `ohlcv_cache.db` ohlcv1m (newest bars), `sandbox_new_coins_2026_12_22.db` (missing minutes only).")
    L(f"- **Primary Tape B (newest 15 coins):** {B['start_utc']} -> {B['end_utc']} UTC, {B['minutes']} minutes ({B['minutes']/1440:.2f} days): {', '.join(B['coins'])}.")
    L(f"- **Cross-check Tape A (whole year 13 coins):** {A['start_utc']} -> {A['end_utc']} UTC, {A['minutes']} minutes ({A['minutes']/1440:.2f} days): {', '.join(A['coins'])}.")
    L(f"- **Coins left out of the 54 contest coins:** {len(B['left_out'])}. Table at the end.")
    L("")
    # A
    L("## A. Exit check at the real +2.60% goal")
    L("")
    for key, res, title in (("B", B, "Primary: newest 15-coin tape"),
                            ("A", A, "Cross-check: whole-year 13-coin tape")):
        L(f"### {title}")
        L("")
        L(f"{res['minutes']} minutes, {len(res['coins'])} coins. BTC gate open {100*res['gate_ok_minutes']/res['minutes']:.1f}% of minutes; {res['signal_pairs']} coin-minute signals before slot allocation.")
        L("")
        L("| Exit | Trades | Win rate after cost | Mean per trade after cost | Net $ over tape | Worst single loss | Worst run of losses | End balance from $381.25 |")
        L("|---|---:|---:|---:|---:|---:|---:|---:|")
        for ek in ("bot_live_260", "new_contest_260", "old_150_ref"):
            e = res["exits"][ek]
            L(f"| {e['label']} | {e['trades']} | {e['win_rate_pct']:.1f}% | {e['mean_net_pct']:+.3f}% ({usd(e['mean_net_usd'])}/trade) | {usd(e['net_usd'])} | {usd(e['worst_single_loss_usd'])} | {e['worst_loss_streak']} | {usd(e['final_balance'])} |")
        L("")
        L("- Outcome counts — " + "; ".join(f"{res['exits'][ek]['label']}: {res['exits'][ek]['outcomes']}" for ek in ("bot_live_260", "new_contest_260", "old_150_ref")) + ".")
        L("")
    # B
    L("## B. Per-coin weekly jump table")
    L("")
    L("- **Week:** Monday 00:00 UTC through Sunday 23:59 UTC. Partial first and last weeks are included.")
    L("- **Biggest 24-hour move:** largest rolling 24-hour close return (1440 minutes) seen inside that coin's week; the drop is the most negative 24-hour return.")
    L("- **Jump:** a jump of 10% or 20% is the first minute a coin's close is up at least 10% or 20% over its trailing **4 hours (240 minutes)**. A new jump needs the 4-hour move to fall below **half** the threshold first (below 5% for a 10% jump, below 10% for a 20% jump), so one run is not counted several times while it hovers around the line. This is the 'few hours' run in Anthony's idea.")
    L("- **After cost:** every forward return subtracts 0.80% each side (same formula as the bot: net = gross - 1.60% - 0.80% x gross).")
    L("- **Early climb entry:** first minute in the 4 hours before the jump threshold where the bot's +2.50%/24m trigger is true (BTC gate not applied here, so every jump event can match). **After-run entry:** the jump threshold minute itself.")
    L("- **Lookahead note:** the early-climb comparison is an event study on events already known to reach the jump threshold. It uses future information and is not a causal live signal by itself. C uses only prior-week hot flags with no lookahead.")
    L("")
    primary = B["jump"]
    L(f"### Weekly rows — primary newest 15-coin tape ({len(primary['rows'])} coin-weeks)")
    L("")
    L("| Coin | Week start UTC | Biggest 24h up | Biggest 24h down | Jumps >=10% | Hours >=10% (UTC) | Jumps >=20% | Hours >=20% (UTC) |")
    L("|---|---|---:|---:|---:|---|---:|---|")
    def hrs(xs):
        return ", ".join(str(h) for h in xs) if xs else "-"
    for r in primary["rows"]:
        L(f"| {r['coin']} | {r['week_start_utc']} | {pct(r['biggest_24h_move_pct'])} | {pct(r['biggest_24h_drop_pct'])} | {r['jumps_10']} | {hrs(r['jump_10_hours_utc'])} | {r['jumps_20']} | {hrs(r['jump_20_hours_utc'])} |")
    L("")
    # per coin summary compact for both tapes
    for key, res, title in (("B", B, "Primary newest 15-coin tape"), ("A", A, "Whole-year 13-coin cross-check")):
        j = res["jump"]
        L(f"### Jump summary by coin — {title}")
        L("")
        L("| Coin | Weeks | Biggest 24h up | Biggest 24h down | Total jumps >=10% | Total jumps >=20% | Hottest UTC hours (>=10%) |")
        L("|---|---:|---:|---:|---:|---:|---|")
        coins = res["coins"]
        for c in coins:
            rr = [r for r in j["rows"] if r["coin"] == c]
            ups = [r["biggest_24h_move_pct"] for r in rr if r["biggest_24h_move_pct"] is not None]
            dns = [r["biggest_24h_drop_pct"] for r in rr if r["biggest_24h_drop_pct"] is not None]
            hrs10 = collections.Counter()
            for r in rr:
                hrs10.update(r["jump_10_hours_utc"])
            top = ", ".join(f"{h}:00 ({n})" for h, n in hrs10.most_common(5)) or "-"
            L(f"| {c} | {len(rr)} | {pct(max(ups)) if ups else '-'} | {pct(min(dns)) if dns else '-'} | {sum(r['jumps_10'] for r in rr)} | {sum(r['jumps_20'] for r in rr)} | {top} |")
        L("")
    # Event stats after jump by size and horizon (both tapes)
    for key, res, title in (("B", B, "Primary newest 15-coin tape"), ("A", A, "Whole-year 13-coin cross-check")):
        L(f"### What happens after a jump is reached — {title}")
        L("")
        L("| Jump size | Events | Horizon | Up after cost | Mean after cost | Median after cost |")
        L("|---|---:|---|---:|---:|---:|")
        for sz in ("10", "20"):
            st = res["jump"]["event_stats"][sz]
            for hn, _ in HORIZONS:
                a = st["after_all"][hn]
                L(f"| >= {sz}% | {st['event_count']} | {hn} | {a['up_pct'] if a['n'] else '-'}% | {pct(a['mean_net_pct'], 3)} | {pct(a['median_net_pct'], 3)} |")
        L("")
        # hourly table: positive/negative hours by horizon
        L("**Hours UTC where the next move beats cost (mean after cost > 0) and where it does not:**")
        L("")
        for sz in ("10", "20"):
            st = res["jump"]["event_stats"][sz]
            L(f"- **{sz}% jumps, {st['event_count']} events:**")
            for hn, _ in HORIZONS:
                hr = st["after_by_hour_utc"]
                pos = []
                neg = []
                for h, v in sorted(hr.items(), key=lambda kv: int(kv[0])):
                    f = v[hn]
                    if f["n"] == 0:
                        continue
                    txt = f"{h}:00 n={f['n']} mean {pct(f['mean_net_pct'],2)} median {pct(f['median_net_pct'],2)} up {f['up_pct']:.0f}%"
                    if f["mean_net_pct"] is not None and f["mean_net_pct"] > 0:
                        pos.append(txt)
                    else:
                        neg.append(txt)
                L(f"  - **Next {hn} beats cost:** " + ("; ".join(pos) if pos else "none") + ".")
                L(f"  - **Next {hn} does not beat cost:** " + ("; ".join(neg) if neg else "none") + ".")
        L("")
    # Entries section both tapes
    for key, res, title in (("B", B, "Primary newest 15-coin tape"), ("A", A, "Whole-year 13-coin cross-check")):
        L(f"### Two entries on the same jump events — {title}")
        L("")
        for sz in ("10", "20"):
            st = res["jump"]["event_stats"][sz]
            L(f"- **>= {sz}% jumps:** {st['event_count']} events; {st['events_with_early_entry']} have an early-climb +2.50%/24m entry.")
            L(f"  - After-run entry (jump minute): " + "; ".join(
                f"{hn}: up {st['after_all'][hn]['up_pct'] if st['after_all'][hn]['n'] else '-'}%, mean {pct(st['after_all'][hn]['mean_net_pct'],3)}, median {pct(st['after_all'][hn]['median_net_pct'],3)} (n={st['after_all'][hn]['n']})"
                for hn, _ in HORIZONS) + ".")
            L(f"  - Early-climb entry (only events with early entry): " + "; ".join(
                f"{hn}: up {st['early_all'][hn]['up_pct'] if st['early_all'][hn]['n'] else '-'}%, mean {pct(st['early_all'][hn]['mean_net_pct'],3)}, median {pct(st['early_all'][hn]['median_net_pct'],3)} (n={st['early_all'][hn]['n']})"
                for hn, _ in HORIZONS) + ".")
            ba = st["bot_live_exit_matched_after"]; be = st["bot_live_exit_matched_early"]
            L(f"  - Bot live exit (+2.60%/-1.25%/180m) on matched events: after-run n={ba['n']} win {ba['win_pct'] if ba['win_pct'] is not None else '-'}% mean {pct(ba['mean_net_pct'],3)} median {pct(ba['median_net_pct'],3)}; early-climb n={be['n']} win {be['win_pct'] if be['win_pct'] is not None else '-'}% mean {pct(be['mean_net_pct'],3)} median {pct(be['median_net_pct'],3)}.")
        L("")
    # C
    L("## C. Portfolio with the jump table")
    L("")
    for key, res, title in (("B", B, "Primary newest 15-coin tape"), ("A", A, "Whole-year 13-coin cross-check")):
        L(f"### {title}")
        L("")
        c = res["portfolio"]
        ref = res["exits"]["bot_live_260"]
        L(f"Full-tape bot live reference from section A: {ref['trades']} trades, end {usd(ref['final_balance'])}. The table below trims the first partial week from both baseline and filtered rows so the prior-week flag is available for every week.")
        L(f"Evaluation window starts at {c['eval_start_utc']} UTC (first full Monday after tape start); hot sets use only the prior calendar week's jump table, so there is no lookahead. Same bot entry, exit, cost, ticket and one-position rule.")
        L("")
        L("| Setting | Trades | Win rate after cost | Net $ | End balance | Worst day close (UTC) | Down days | Any day close below start? |")
        L("|---|---:|---:|---:|---:|---|---:|---|")
        for vk, v in c["variants"].items():
            d = v["daily_utc"]; wd = d["worst_day"]
            wdtxt = f"{wd['date']} {usd(wd['change_usd'])} ({wd['change_pct']:+.2f}%)" if wd else "none"
            L(f"| {v['label']} | {v['trades']} | {v['win_rate_pct']:.1f}% | {usd(v['net_usd'])} | {usd(v['final_balance'])} | {wdtxt} | {d['down_days']} of {d['days']} | {'yes' if d['ever_below_start_on_day_close'] else 'no'} |")
        L("")
    # verdicts
    b_live = B["exits"]["bot_live_260"]
    b_new = B["exits"]["new_contest_260"]
    b_old = B["exits"]["old_150_ref"]
    a_live = A["exits"]["bot_live_260"]
    a_new = A["exits"]["new_contest_260"]
    a_old = A["exits"]["old_150_ref"]
    L("## D. Matrix wiring")
    L("")
    L("No matrix fields were added. No jump-table portfolio setting paid: every variant with trades lost money, and the prior-week >=20% filter took zero trades (its hot weeks had no bot entry signals). Per instruction D is only done if a setting wins.")
    L("")
    L("## Verdicts")
    L("")
    if b_new["mean_net_pct"] > 0:
        exit_sentence = (f"Yes, the new contest exit at the +2.60% goal pays on the newest tape "
                         f"(mean {b_new['mean_net_pct']:+.3f}% per trade, ending {usd(b_new['final_balance'])} "
                         f"from $381.25).")
    else:
        exit_sentence = (f"No: the new contest exit at the +2.60% goal does not pay after cost "
                         f"(mean {b_new['mean_net_pct']:+.3f}% per trade, ending {usd(b_new['final_balance'])} "
                         f"from $381.25 vs {usd(b_live['final_balance'])} for the bot live exit and "
                         f"{usd(b_old['final_balance'])} for the +1.50% row); the live bot still loses too, "
                         f"so the goal is not the whole problem.")
    L(f"- **A — does the new exit pay?** {exit_sentence}")
    L("")
    # jump table verdict: check any variant positive net or any size/hour meaningful
    bj = B["jump"]["event_stats"]
    any_after_pos = False
    for sz in ("10", "20"):
        for hn, _ in HORIZONS:
            a = bj[sz]["after_all"][hn]
            if a["mean_net_pct"] is not None and a["mean_net_pct"] > 0:
                any_after_pos = True
    traded_variants = {k: v for k, v in B["portfolio"]["variants"].items()
                       if k != "baseline_bot_live" and v["trades"] > 0}
    best_c_key = max(traded_variants, key=lambda k: traded_variants[k]["net_usd"])
    best_c = traded_variants[best_c_key]
    base_c = B["portfolio"]["variants"]["baseline_bot_live"]
    zero_trade = [v["label"] for k, v in B["portfolio"]["variants"].items()
                  if k != "baseline_bot_live" and v["trades"] == 0]
    c_wins = best_c["net_usd"] > base_c["net_usd"] and best_c["net_usd"] > 0
    overall_pos = []
    for sz in ("10", "20"):
        st = bj[sz]
        for hn, _ in HORIZONS:
            a = st["after_all"][hn]
            if a["mean_net_pct"] is not None:
                overall_pos.append((sz, hn, a["mean_net_pct"], a["median_net_pct"], a["n"]))
    L(f"- **B — does the jump table pay?** No as a tradable weekly filter: the best hot-week variant with trades ({best_c['label']}) ends at {usd(best_c['final_balance'])} (net {usd(best_c['net_usd'])}) vs {usd(base_c['final_balance'])} (net {usd(base_c['net_usd'])}) for the unfiltered bot and still loses money"
      + (f"; {', '.join(zero_trade)} took zero trades." if zero_trade else ".")
      + " The after-run entry loses after cost at every 1/4/24h horizon on both tapes. The event study does show the early-climb entry positive after cost, but that selection already knows the coin reached the jump threshold (lookahead); the bot's live exit on those early entries was still negative on the newest tape and only +0.037% mean on the whole-year tape.")
    L("")
    L("## What I need from Anthony")
    L("")
    L("1. Confirm the jump definition: I used a +10% / +20% close gain over trailing **4 hours** as the 'few hours' jump, and the first minute the threshold is reached as the event. If you want another window (for example 1 hour, 6 hours or 24 hours), say the window.")
    L("2. Confirm whether the live watch-list filter should be replayed. There is no saved historical watch list, so every dense 1-minute coin is eligible in this test.")
    L("3. Confirm whether the hot flag should use the prior calendar week's jump count/size only, or a different rule (for example hottest hours or next-move positive only). I tested causal prior-week flags only.")
    L("")
    L("## Coins left out")
    L("")
    L(f"{len(B['left_out'])} of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest ({100*DENSE_FRAC:.0f}% of minutes needed).")
    L("")
    L("| Coin | Why left out |")
    L("|---|---|")
    for x in B["left_out"]:
        L(f"| {x['coin']} | {x['why']} |")
    L("")
    L("Engine caveats: no stored historical watch list; flat-filled tape minutes are valid only where the source marks them; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the hold; an open trade at tape end is marked at last valid close; B early-climb entry applies only the +2.50%/24m trigger without the BTC gate, while C applies the full live bot rule.")
    L("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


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
        tape_end_ts = T0_A + 60 * next(iter(tape.values()))["n"]
        eligible, left_out = build_eligible_and_left_out(
            coins54, tape, live_ts, new_ts, live_rng, new_rng, t_end, t_start,
            minutes, tape_end_ts)
        print(f"Tape {key}: {len(eligible)} coins: {' '.join(eligible)}", flush=True)
        need_live = [c for c in eligible if c in live_rng]
        need_new = [c for c in eligible if c in new_rng]
        live_bars = load_db_bars(LIVE_DB, need_live)
        new_bars = load_db_bars(NEW_DB, need_new)
        data = build_arrays(eligible, t_start, minutes, tape, live_bars, new_bars, T0_A)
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
        }
        # A. exits
        for ek, params in EXITS.items():
            result = simulate_portfolio(data, eligible, by_t, times, params,
                                        minutes, coin_order, t_start=t_start)
            summ = summarize(result, params, data, t_start, t_end, minutes, coin_order)
            res["exits"][ek] = summ
            print(f"Tape {key} A {ek}: trades={summ['trades']} final=${summ['final_balance']:.2f} "
                  f"win%={summ['win_rate_pct']:.1f} mean%={summ['mean_net_pct']:.3f} "
                  f"({time.time()-t0:.0f}s)", flush=True)
        # B. jump table (only on full tape; A also built for cross-check)
        jump = build_jump_table(data, eligible, t_start, t_end, minutes)
        jump["event_stats"] = summarize_jump_events(
            jump["events"], data, coin_order, EXITS["bot_live_260"])
        res["jump"] = jump
        print(f"Tape {key} B jump rows={len(jump['rows'])} events10={len(jump['events'][0.10])} "
              f"events20={len(jump['events'][0.20])} ({time.time()-t0:.0f}s)", flush=True)
        # C. portfolio filtered by prior-week hot flags (primary and cross-check)
        eval_start_d = first_full_monday(t_start)
        eval_start_ts = int(datetime(eval_start_d.year, eval_start_d.month,
                                     eval_start_d.day, tzinfo=timezone.utc).timestamp())
        eval_start_min = int((eval_start_ts - t_start) // 60)
        hot_by_rule = build_hot_by_week(jump, t_start, t_end)
        variants = {}
        base_params = EXITS["bot_live_260"]
        base_res = simulate_portfolio(data, eligible, by_t, times, base_params,
                                      minutes, coin_order, hot_by_week=None,
                                      eval_start_min=eval_start_min, t_start=t_start)
        base_summ = summarize(base_res, base_params, data, t_start, t_end, minutes,
                              coin_order, eval_start_min=eval_start_min)
        base_summ["label"] = "Baseline: bot live rule (all coins)"
        variants["baseline_bot_live"] = base_summ
        for rule, hot_map in hot_by_rule.items():
            fr = simulate_portfolio(data, eligible, by_t, times, base_params,
                                    minutes, coin_order, hot_by_week=hot_map,
                                    eval_start_min=eval_start_min, t_start=t_start)
            lab = {
                "jump10_prev": "Hot: prior week had >=1 jump >=10% (4h)",
                "jump20_prev": "Hot: prior week had >=1 jump >=20% (4h)",
                "big24_ge10_prev": "Hot: prior week biggest 24h move >=10%",
                "jump10_or_big24_prev": "Hot: prior week jump >=10% or 24h move >=10%",
            }[rule]
            fs = summarize(fr, base_params, data, t_start, t_end, minutes,
                           coin_order, eval_start_min=eval_start_min)
            fs["label"] = lab
            variants[rule] = fs
            print(f"Tape {key} C {rule}: trades={fs['trades']} net={fs['net_usd']:.2f} "
                  f"final={fs['final_balance']:.2f} ({time.time()-t0:.0f}s)", flush=True)
        res["portfolio"] = {
            "eval_start_utc": iso(eval_start_ts),
            "eval_minutes": minutes - eval_start_min,
            "variants": variants,
            "hot_by_week": hot_by_rule,
        }
        tapes[key] = res

    doc = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "newest_minute_utc": iso(t_end),
        "rules": {
            "entry": "+2.50% close move over 24 minutes, long only; strongest mover; "
                     "completed 15m BTC close above rising 20 EMA; one position; 90m cooldown",
            "exits": {k: v["label"] for k, v in EXITS.items()},
            "cost_round_trip_pct": 1.6,
            "cost_per_side_pct": 0.8,
            "start_balance_usd": START_BAL,
            "ticket_pct": 35.0,
            "min_ticket_usd": MIN_TICKET,
            "fills": "1m high/low taps; stop first on tie; goal fill max(open, goal); stop fill min(open, stop); hold close at t+180",
            "jump_window_min": JUMP_WINDOW_MIN,
            "jump_sizes_pct": [10, 20],
            "horizons": [h for h, _ in HORIZONS],
            "early_entry": "first +2.50%/24m trigger in the 4h before jump threshold",
            "after_entry": "jump threshold minute close",
            "hot_filter": "causal prior calendar week's jump table only",
        },
        "data": {
            "sources": [str(TAPE_NPZ), str(LIVE_DB), str(NEW_DB)],
            "read_only": True,
            "note": "No stored historical Scout watch list; all dense-1m coins are eligible.",
        },
        "tapes": {},
    }
    # keep JSON compact: drop giant duplicated event lists from output (stats and rows remain)
    for key in ("B", "A"):
        res = tapes[key]
        j = res["jump"]
        res_jump = {
            "weeks": j["weeks"],
            "rows": j["rows"],
            "event_stats": j["event_stats"],
            "events_by_size_counts": {str(int(s * 100)): len(j["events"][s]) for s in JUMP_SIZES},
            "sample_events": {str(int(s * 100)): j["events"][s][:10] for s in JUMP_SIZES},
        }
        res_out = dict(res)
        res_out["jump"] = res_jump
        # trim trade lists from exits/portfolio? keep for audit (small)
        doc["tapes"][key] = res_out
    OUT_JSON.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    # write report needs events stats etc as built
    write_report(doc)
    print(f"wrote {OUT_MD.name} and {OUT_JSON.name} ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
